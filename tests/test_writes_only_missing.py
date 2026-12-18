"""``init``, ``migrate`` and ``agents`` write only what a project lacks (CR-MDB-139).

Two features, each driven through its pure functions and through the three verbs:

- **No whole-suite bun entry beside bun-test tier suites** (items 1 and 2). A bun-test tier is a
  ``crucible.targets`` entry whose key starts ``test:`` and whose framework is ``bun-test``,
  already in ``package.json`` or declared by the same run. Beside one, neither the plain ``test``
  script nor the script an older ``crucible.testScript`` names (when it is not a ``test:`` tier)
  is declared, and no entry is marked ``"test": true``; an entry the project marked is left as it
  is. Tiers under another framework do not count. A ``test`` script left unmarked that passes
  arguments to ``bun test`` gets one follow-up naming them.
- **The ``.gitignore`` block holds only what the file lacks** (item 3). A block line is held when
  a line outside the block, its line ending and trailing whitespace stripped, equals it exactly,
  and no later line outside the block negates it or a path under it. The block carries only the
  lines not held; with none missing there is no block, unless it records an opt-out. An opt-out
  the project's own lines undo is warned about.

Every verb runs in process against its own sandbox (a temporary ``$HOME`` holding the
declaration schema fixture, a Pi agent dir, a Model B home and the project), with an input seam
that fails the test when read; one ``migrate`` runs as the ``modelb-axi`` command in a
subprocess with the same sandbox in its environment. Outputs are asserted exactly: the bytes of
``package.json`` and ``.gitignore``, the envelope's ``declaration`` and ``gitignore`` keys; a
follow-up or warning by its count and the names it must carry.
"""

import argparse
import builtins
import contextlib
import io
import json
import os
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from modelb_axi import declaration, scaffold
from tests._helpers import (
    GITIGNORE_BLOCK_END,
    GITIGNORE_BLOCK_START,
    declaration_schema_fixture,
    decode_axi,
    gitignore_block,
    run_module,
    write_declaration_manifest,
    write_install_toml,
)
from tests.pi_capability_sandbox import (
    AGENT_DIR_ENV,
    NM_HOME_ENV,
    make_agent_dir,
    make_home,
    shared_empty_nm_home,
)

TOKEN = "writesonly"
STREAM = {"codec": "crucible-events", "path": "env:CRUCIBLE_STREAM"}
BUN_TEST = {"framework": "bun-test", "junit": "flag"}
BUN_TEST_MARKED = {**BUN_TEST, "coverage": "lcov", "test": True}
VITEST = {"framework": "vitest", "stream": STREAM}
PLAYWRIGHT = {"framework": "playwright", "stream": STREAM}
PLAYWRIGHT_BDD = {"framework": "playwright-bdd", "stream": STREAM}

#: Crucible's own scripts (#1861): the whole suite, and its two tiers.
CRUCIBLE_SCRIPTS = {"test": "bun test", "test:unit": "bun test tests/unit",
                    "test:integration": "bun test tests/integration"}
#: Both tiers declared under ``bun-test``, the plain ``test`` script not declared.
CRUCIBLE_TIERS = {"test:unit": BUN_TEST, "test:integration": BUN_TEST}

#: ``init``'s own ``.gitignore`` lines, appended after a blank line (CR-MDB-094 §S1.4).
OWN_LINES = ".env.local\n.worktrees/\n__pycache__/\ntest-reports/\n"
#: A ``.gitignore`` holding every block line, beside a line of the project's own.
ALL_HELD = "node_modules/\n/.pi\n/.lean-ctx.toml\n/.lean-ctx/\n.env\n"
#: Every block line and every one of ``init``'s own lines.
OWN_AND_ALL_HELD = OWN_LINES + "/.pi\n/.lean-ctx.toml\n/.lean-ctx/\n.env\n"


#: ``str.translate`` table giving every line the ending ``\\r\\n``.
CRLF = str.maketrans({"\n": "\r\n"})


def block(*lines: str) -> str:
    """Model B's managed block holding exactly ``lines`` between its markers, LF endings."""
    return "\n".join([GITIGNORE_BLOCK_START, *lines, GITIGNORE_BLOCK_END]) + "\n"


def strings_in(value) -> list[str]:
    """Every string a result holds, at any depth (its keys' values, lists flattened)."""
    if isinstance(value, str):
        return [value]
    if isinstance(value, dict):
        return [s for item in value.values() for s in strings_in(item)]
    if isinstance(value, (list, tuple)):
        return [s for item in value for s in strings_in(item)]
    return []


class _Sandbox(unittest.TestCase):
    """A temporary ``$HOME`` (the declaration schema written by :meth:`with_schema`), a Pi agent
    dir, a Model B home with an install, and the project, all under one temporary root."""

    def setUp(self):
        self.root = Path(tempfile.mkdtemp(prefix="modelb-writes-only-missing-",
                                          dir=tempfile.gettempdir())).resolve()
        self.addCleanup(shutil.rmtree, self.root, ignore_errors=True)
        self.home = make_home(self.root / "home", crucible_manifest=False)
        self.agent_dir = make_agent_dir(self.root / "pi-agent", packages=[], on_disk=())
        self.modelb_home = self.root / "modelb-home"
        write_install_toml(str(self.modelb_home))
        self.xdg = self.root / "xdg"
        self.xdg.mkdir()
        self.target = self.root / "proj"

    # ----------------------------------------------------------------- fixtures ----

    @staticmethod
    def pkg(data: dict) -> str:
        """``data`` in ``package.json``'s standard form: two-space indent, final newline."""
        return json.dumps(data, indent=2, ensure_ascii=False) + "\n"

    def with_schema(self) -> None:
        write_declaration_manifest(self.home, declaration_schema_fixture())

    def write(self, rel: str, text: str) -> None:
        """``text`` at ``rel`` under the project, its bytes exactly (no newline translation)."""
        path = self.target / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(text.encode("utf-8"))

    def raw(self, rel: str) -> str:
        return (self.target / rel).read_bytes().decode("utf-8")

    def tree(self) -> dict:
        """Every file under the project (its bytes), ``.git`` left out."""
        return {path.relative_to(self.target).as_posix(): path.read_bytes()
                for path in sorted(self.target.rglob("*"))
                if path.is_file() and ".git" not in path.relative_to(self.target).parts}

    # ------------------------------------------------------------------ the verbs ----

    def _env(self) -> dict:
        return {"HOME": str(self.home), AGENT_DIR_ENV: str(self.agent_dir),
                NM_HOME_ENV: shared_empty_nm_home(), "MODELB_HOME": str(self.modelb_home),
                "XDG_DATA_HOME": str(self.xdg)}

    @staticmethod
    def _refuse_input(*_args, **_kwargs):
        raise AssertionError("the verb read standard input")

    def _run(self, call) -> tuple[int, dict, str]:
        out, err = io.StringIO(), io.StringIO()
        with (
            mock.patch.dict(os.environ, self._env()),
            mock.patch("sys.stdin", io.StringIO("")),
            mock.patch.object(builtins, "input", self._refuse_input),
            contextlib.redirect_stdout(out), contextlib.redirect_stderr(err),
        ):
            rc = call()
        return rc, decode_axi(out.getvalue()), err.getvalue()

    def _ok(self, verb: str, result: tuple[int, dict, str]) -> dict:
        rc, axi, err = result
        self.assertEqual((rc, axi.get("ok")), (0, True), f"{verb} succeeds; axi={axi!r} {err}")
        return axi

    def init_ok(self, stacks: str = "bun", **fields) -> dict:
        """``scaffold.run_init`` in process (solo, ``--no-commit``) into the project."""
        args = argparse.Namespace(
            name="Writes Only Missing", token=TOKEN, acronym="WOM", mode="solo",
            repo_shape="standalone", stacks=stacks, owner="tester", target=str(self.target),
            dry_run=False, no_commit=True, register=False, force_managed=False)
        for key, value in fields.items():
            setattr(args, key, value)
        return self._ok("init", self._run(lambda: scaffold.run_init(args, self.modelb_home)))

    def agents_ok(self) -> dict:
        args = argparse.Namespace(stacks=None, force_managed=False)
        return self._ok("agents", self._run(lambda: scaffold.run_agents(
            args, self.modelb_home, project_root=self.target)))

    def migrate_ok(self) -> dict:
        """``scaffold.run_migrate`` in process with ``--yes``; its seams never ask."""
        args = argparse.Namespace(target=str(self.target), force_managed=False, dry_run=False,
                                  yes=True, mode=None)
        return self._ok("migrate", self._run(lambda: scaffold.run_migrate(
            args, self.modelb_home, confirm=lambda _prompt, _interactive: True,
            ask=lambda _prompt, _interactive: "")))

    def scaffold(self) -> None:
        """A bun project ``init`` scaffolded with no schema installed, so it declared nothing; a
        test then writes its own files and the schema before running ``migrate`` or ``agents``."""
        self.init_ok("bun")

    # -------------------------------------------------------------------- asserts ----

    def assert_declaration(self, axi: dict, *, written=(), unchanged=()) -> list[str]:
        """``declaration``'s ``written`` and ``unchanged`` exactly; returns its follow-ups."""
        found = axi.get("declaration")
        if not isinstance(found, dict):
            self.fail(f"the envelope carries declaration; {axi!r}")
        self.assertEqual((sorted(found.get("written") or []), sorted(found.get("unchanged") or [])),
                         (sorted(written), sorted(unchanged)), f"declaration paths; {found!r}")
        return list(found.get("followups") or [])

    def naming(self, lines: list[str], *parts: str) -> list[str]:
        return [line for line in lines if all(part in line for part in parts)]


# =============================================== item 1: the declaration step, unit ====

class _PlanCase(_Sandbox):
    """``declaration.plan`` over the project's ``package.json``, the schema installed."""

    def setUp(self):
        super().setUp()
        self.target.mkdir()
        self.with_schema()

    def plan(self, verb: str, data: dict) -> dict:
        self.write("package.json", self.pkg(data))
        return declaration.plan(self.target, ["bun"], verb=verb, crucible_toml=None,
                                home=self.home)

    def planned(self, verb: str, data: dict) -> dict | None:
        """The ``package.json`` the step would write, parsed, or ``None`` when it writes none."""
        text = self.plan(verb, data)["texts"].get("package.json")
        return None if text is None else json.loads(text)

    def assert_left(self, verb: str, data: dict) -> dict:
        """The step leaves ``package.json`` as it is and lists it unchanged; returns the plan."""
        result = self.plan(verb, data)
        self.assertNotIn("package.json", result["texts"],
                         f"{verb}: package.json is not rewritten; {result['texts']!r}")
        self.assertEqual((result["declaration"]["written"], result["declaration"]["unchanged"]),
                         ([], ["package.json"]), f"{verb}: {result['declaration']!r}")
        return result


class NoWholeSuiteEntryBesideBunTiersTest(_PlanCase):
    """Item 1: beside bun-test tiers, declared or declared by the same run, no whole-suite entry
    is added and no entry is marked."""

    def test_init_and_migrate_declare_the_two_tiers_and_no_test_entry(self):
        for verb in ("init", "migrate"):
            with self.subTest(verb=verb):
                self.assertEqual(self.planned(verb, {"scripts": CRUCIBLE_SCRIPTS}),
                                 {"scripts": CRUCIBLE_SCRIPTS,
                                  "crucible": {"targets": CRUCIBLE_TIERS}})

    def test_tiers_already_declared_leave_package_json_as_it_is(self):
        for verb in ("init", "migrate", "agents"):
            with self.subTest(verb=verb):
                result = self.assert_left(verb, {"scripts": CRUCIBLE_SCRIPTS,
                                                 "crucible": {"targets": CRUCIBLE_TIERS}})
                self.assertEqual(result["declaration"]["followups"], [],
                                 "a bare `bun test` gives no follow-up")

    def test_an_unmarked_test_entry_the_project_declared_stays_unmarked(self):
        data = {"scripts": CRUCIBLE_SCRIPTS,
                "crucible": {"targets": {"test": BUN_TEST, **CRUCIBLE_TIERS}}}
        for verb in ("migrate", "agents"):
            with self.subTest(verb=verb):
                self.assert_left(verb, data)

    def test_an_older_test_script_naming_a_non_tier_script_is_neither_declared_nor_marked(self):
        scripts = {"test": "bun test", "test:unit": "bun test tests/unit",
                   "ci": "bun test --bail"}
        for verb in ("migrate", "agents"):
            with self.subTest(verb=verb):
                self.assertEqual(
                    self.planned(verb, {"scripts": scripts, "crucible": {
                        "testScript": "ci", "targets": {"test:unit": BUN_TEST}}}),
                    {"scripts": scripts, "crucible": {"targets": {"test:unit": BUN_TEST}}})

    def test_an_older_test_script_naming_a_tier_declares_that_tier_unmarked(self):
        planned = self.planned("agents", {"scripts": CRUCIBLE_SCRIPTS, "crucible": {
            "testScript": "test:unit", "targets": {"test:integration": BUN_TEST}}})
        self.assertEqual(planned, {"scripts": CRUCIBLE_SCRIPTS,
                                   "crucible": {"targets": CRUCIBLE_TIERS}})

    def test_a_tier_the_project_marked_keeps_its_mark_and_no_test_entry_is_added(self):
        marked = {**BUN_TEST, "test": True}
        planned = self.planned("migrate", {"scripts": CRUCIBLE_SCRIPTS, "crucible": {
            "targets": {"test:unit": marked}}})
        self.assertEqual(planned, {"scripts": CRUCIBLE_SCRIPTS, "crucible": {
            "targets": {"test:unit": marked, "test:integration": BUN_TEST}}})

    def test_a_test_entry_the_project_marked_is_left_byte_for_byte(self):
        self.assert_left("migrate", {"scripts": CRUCIBLE_SCRIPTS, "crucible": {
            "targets": {"test": BUN_TEST_MARKED, **CRUCIBLE_TIERS}}})

    def test_one_bun_test_tier_beside_a_playwright_tier_still_counts(self):
        scripts = {"test": "bun test", "test:unit": "bun test tests/unit",
                   "test:e2e": "playwright test"}
        self.assertEqual(self.planned("migrate", {"scripts": scripts}),
                         {"scripts": scripts, "crucible": {"targets": {
                             "test:unit": BUN_TEST, "test:e2e": PLAYWRIGHT}}})


class WholeSuiteEntryWithoutBunTiersTest(_PlanCase):
    """Item 1's other half: a project with no bun-test tier keeps today's declare-and-mark of
    ``test``, a project whose tiers all run under another framework included."""

    def test_a_lone_test_script_is_declared_and_marked(self):
        for verb in ("init", "migrate"):
            with self.subTest(verb=verb):
                scripts = {"test": "bun test"}
                self.assertEqual(self.planned(verb, {"scripts": scripts}),
                                 {"scripts": scripts,
                                  "crucible": {"targets": {"test": BUN_TEST_MARKED}}})

    def test_playwright_tiers_leave_test_declared_and_marked(self):
        scripts = {"test": "bun test", "test:e2e": "playwright test",
                   "test:bdd": "bddgen && playwright test"}
        self.assertEqual(self.planned("migrate", {"scripts": scripts}),
                         {"scripts": scripts, "crucible": {"targets": {
                             "test": BUN_TEST_MARKED, "test:e2e": PLAYWRIGHT,
                             "test:bdd": PLAYWRIGHT_BDD}}})

    def test_vitest_tier_leaves_test_declared_and_marked(self):
        scripts = {"test": "bun test", "test:unit": "vitest run"}
        self.assertEqual(self.planned("init", {"scripts": scripts}),
                         {"scripts": scripts, "crucible": {"targets": {
                             "test": BUN_TEST_MARKED, "test:unit": VITEST}}})


class UnpassedBunTestFlagsFollowupTest(_PlanCase):
    """Item 2: a ``test`` script left unmarked beside bun-test tiers whose ``bun test`` carries
    arguments gets one follow-up naming ``package.json``'s ``test`` script and the arguments."""

    PRELOAD = {**CRUCIBLE_SCRIPTS, "test": "bun test --preload ./setup.ts"}

    def assert_names_the_flags(self, followups: list[str]) -> None:
        hits = self.naming(followups, "package.json", "--preload ./setup.ts")
        self.assertEqual(len(hits), 1, f"one follow-up names the flags; {followups!r}")
        self.assertIn("test", hits[0].replace("--preload ./setup.ts", ""),
                      f"the follow-up names the test script; {hits[0]!r}")

    def test_undeclared_test_script_with_flags_is_named_when_tiers_are_declared_by_the_run(self):
        for verb in ("init", "migrate"):
            with self.subTest(verb=verb):
                result = self.plan(verb, {"scripts": self.PRELOAD})
                self.assertEqual(json.loads(result["texts"]["package.json"]),
                                 {"scripts": self.PRELOAD,
                                  "crucible": {"targets": CRUCIBLE_TIERS}})
                self.assert_names_the_flags(result["declaration"]["followups"])

    def test_undeclared_test_script_with_flags_is_named_beside_declared_tiers(self):
        for verb in ("migrate", "agents"):
            with self.subTest(verb=verb):
                result = self.assert_left(verb, {"scripts": self.PRELOAD,
                                                 "crucible": {"targets": CRUCIBLE_TIERS}})
                self.assert_names_the_flags(result["declaration"]["followups"])

    def test_an_unmarked_test_entry_with_flags_is_named(self):
        result = self.assert_left("agents", {"scripts": self.PRELOAD, "crucible": {
            "targets": {"test": BUN_TEST, **CRUCIBLE_TIERS}}})
        self.assert_names_the_flags(result["declaration"]["followups"])

    def test_a_bare_bun_test_gets_no_flags_followup(self):
        result = self.plan("migrate", {"scripts": CRUCIBLE_SCRIPTS})
        self.assertEqual(result["declaration"]["followups"], [])

    def test_a_marked_test_entry_with_flags_gets_no_flags_followup(self):
        result = self.assert_left("migrate", {"scripts": self.PRELOAD, "crucible": {
            "targets": {"test": BUN_TEST_MARKED, **CRUCIBLE_TIERS}}})
        self.assertEqual(self.naming(result["declaration"]["followups"], "--preload"), [])


# ================================================ item 1/2: the three verbs, end to end ====

class CrucibleShapedProjectVerbsTest(_Sandbox):
    """The acceptance criteria's Crucible-shaped project through the verbs: ``migrate`` and
    ``agents`` leave ``package.json`` unchanged and a second run writes nothing; ``init`` and
    ``migrate`` of the same scripts undeclared declare the two tiers and no whole-suite entry."""

    def declared_project(self) -> str:
        self.scaffold()
        text = self.pkg({"name": "crucible", "scripts": CRUCIBLE_SCRIPTS,
                         "crucible": {"targets": CRUCIBLE_TIERS}})
        self.write("package.json", text)
        self.with_schema()
        return text

    def test_migrate_leaves_package_json_unchanged_and_a_second_run_writes_nothing(self):
        before = self.declared_project()
        axi = self.migrate_ok()
        self.assertEqual(self.raw("package.json"), before)
        self.assertEqual(self.assert_declaration(axi, unchanged=["package.json"]), [])
        tree = self.tree()
        again = self.migrate_ok()
        self.assertEqual(self.tree(), tree, "a second migrate writes nothing")
        self.assertEqual(self.assert_declaration(again, unchanged=["package.json"]), [])

    def test_agents_leaves_package_json_unchanged_and_a_second_run_writes_nothing(self):
        before = self.pkg({"name": "crucible", "scripts": CRUCIBLE_SCRIPTS,
                           "crucible": {"targets": {"test": BUN_TEST, **CRUCIBLE_TIERS}}})
        self.scaffold()
        self.write("package.json", before)
        self.with_schema()
        axi = self.agents_ok()
        self.assertEqual(self.raw("package.json"), before,
                         "an unmarked test entry beside bun-test tiers stays unmarked")
        self.assert_declaration(axi, unchanged=["package.json"])
        tree = self.tree()
        self.agents_ok()
        self.assertEqual(self.tree(), tree, "a second agents writes nothing")

    def test_init_declares_the_two_tiers_and_no_whole_suite_entry(self):
        self.write("package.json", self.pkg({"name": "crucible", "scripts": CRUCIBLE_SCRIPTS}))
        self.with_schema()
        axi = self.init_ok("bun")
        self.assertEqual(self.raw("package.json"), self.pkg({
            "name": "crucible", "scripts": CRUCIBLE_SCRIPTS,
            "crucible": {"targets": CRUCIBLE_TIERS}}))
        self.assertEqual(self.assert_declaration(axi, written=["package.json"]), [])

    def test_migrate_declares_the_two_tiers_and_no_whole_suite_entry(self):
        self.scaffold()
        self.write("package.json", self.pkg({"name": "crucible", "scripts": CRUCIBLE_SCRIPTS}))
        self.with_schema()
        axi = self.migrate_ok()
        self.assertEqual(self.raw("package.json"), self.pkg({
            "name": "crucible", "scripts": CRUCIBLE_SCRIPTS,
            "crucible": {"targets": CRUCIBLE_TIERS}}))
        self.assertEqual(self.assert_declaration(axi, written=["package.json"]), [])

    def test_migrate_names_the_preload_flags_the_gate_will_not_pass(self):
        self.scaffold()
        scripts = {**CRUCIBLE_SCRIPTS, "test": "bun test --preload ./setup.ts"}
        before = self.pkg({"scripts": scripts, "crucible": {"targets": CRUCIBLE_TIERS}})
        self.write("package.json", before)
        self.with_schema()
        axi = self.migrate_ok()
        self.assertEqual(self.raw("package.json"), before)
        followups = self.assert_declaration(axi, unchanged=["package.json"])
        self.assertEqual(len(self.naming(followups, "package.json", "--preload ./setup.ts")), 1,
                         f"one follow-up names the flags; {followups!r}")

    def test_the_migrate_command_leaves_package_json_unchanged_twice(self):
        before = self.declared_project()
        env = self._env()
        runs = []
        for _ in range(2):
            proc = run_module("migrate", "--yes", "--target", str(self.target),
                              "--modelb-home", str(self.modelb_home),
                              env_overrides=env, timeout=120)
            axi = decode_axi(proc.stdout)
            self.assertEqual((proc.returncode, axi.get("ok")), (0, True),
                             f"modelb-axi migrate succeeds; {proc.stdout} {proc.stderr}")
            runs.append((self.tree(), axi))
        self.assertEqual(self.raw("package.json"), before)
        self.assertEqual(runs[1][0], runs[0][0], "a second modelb-axi migrate writes nothing")
        for _tree, axi in runs:
            self.assertEqual(self.assert_declaration(axi, unchanged=["package.json"]), [])


# ===================================================== item 3: the .gitignore block ====

class _GitignoreFileCase(_Sandbox):
    """``scaffold.apply_gitignore_block`` on a ``.gitignore`` the test writes."""

    def setUp(self):
        super().setUp()
        self.target.mkdir()

    def apply(self, text: str, tracked=(), *, dry_run: bool = False) -> tuple[dict, str]:
        """``(result, the file's text after)``."""
        self.write(".gitignore", text)
        result = scaffold.apply_gitignore_block(self.target, list(tracked), dry_run=dry_run)
        self.assertEqual(result.get("path"), ".gitignore", f"{result!r}")
        return result, self.raw(".gitignore")

    def assert_applied(self, text: str, expected: str, action: str, tracked=()) -> dict:
        result, after = self.apply(text, tracked)
        self.assertEqual(after, expected)
        self.assertEqual(result["action"], action, f"{result!r}")
        return result


class GitignoreHeldLinesTest(_GitignoreFileCase):
    """Item 3: the block carries only the lines the file does not hold; a held line is the same
    pattern outside the block, ending and trailing whitespace ignored, with no later negation."""

    def test_a_file_holding_every_line_gets_no_block(self):
        self.assert_applied(ALL_HELD, ALL_HELD, "unchanged")

    def test_a_crlf_file_holding_every_line_gets_no_block(self):
        self.assert_applied(ALL_HELD.translate(CRLF), ALL_HELD.translate(CRLF), "unchanged")

    def test_trailing_whitespace_does_not_stop_a_line_being_held(self):
        text = "/.pi  \t\n/.lean-ctx.toml\n/.lean-ctx/ \n.env\n"
        self.assert_applied(text, text, "unchanged")

    def test_a_file_holding_some_lines_gains_a_block_with_only_the_others(self):
        text = "node_modules/\n/.pi\n"
        self.assert_applied(text, text + "\n" + block("/.lean-ctx.toml", "/.lean-ctx/", ".env"),
                            "added")

    def test_a_crlf_file_holding_some_lines_gains_a_crlf_block_with_only_the_others(self):
        text = "node_modules/\n/.pi\n".translate(CRLF)
        added = "\n" + block("/.lean-ctx.toml", "/.lean-ctx/", ".env")
        self.assert_applied(text, text + added.translate(CRLF), "added")

    def test_slash_env_does_not_hold_env(self):
        text = "/.env\n/.pi\n/.lean-ctx.toml\n/.lean-ctx/\n"
        self.assert_applied(text, text + "\n" + block(".env"), "added")

    def test_bare_pi_does_not_hold_slash_pi(self):
        text = ".pi\n/.lean-ctx.toml\n/.lean-ctx/\n.env\n"
        self.assert_applied(text, text + "\n" + block("/.pi"), "added")

    def test_a_leading_space_stops_a_line_being_held(self):
        text = " /.pi\n/.lean-ctx.toml\n/.lean-ctx/\n.env\n"
        self.assert_applied(text, text + "\n" + block("/.pi"), "added")

    def test_a_comment_holds_nothing(self):
        text = "# /.pi\n/.lean-ctx.toml\n/.lean-ctx/\n.env\n"
        self.assert_applied(text, text + "\n" + block("/.pi"), "added")

    def test_a_line_negated_later_is_still_added(self):
        text = "/.pi\n/.lean-ctx.toml\n/.lean-ctx/\n.env\n!/.pi\n"
        self.assert_applied(text, text + "\n" + block("/.pi"), "added")

    def test_a_line_whose_path_is_negated_beneath_it_later_is_still_added(self):
        text = "/.pi\n/.lean-ctx.toml\n/.lean-ctx/\n.env\n!/.pi/agents/red.md\n"
        self.assert_applied(text, text + "\n" + block("/.pi"), "added")

    def test_a_negation_before_the_line_does_not_unhold_it(self):
        text = "!/.pi\n/.pi\n/.lean-ctx.toml\n/.lean-ctx/\n.env\n"
        self.assert_applied(text, text, "unchanged")

    def test_negating_another_pattern_does_not_unhold_a_line(self):
        text = "/.pi\n/.lean-ctx.toml\n/.lean-ctx/\n.env\n!.env.example\n"
        self.assert_applied(text, text, "unchanged")

    def test_a_second_run_writes_nothing(self):
        self.apply("node_modules/\n/.pi\n")
        after = self.raw(".gitignore")
        result = scaffold.apply_gitignore_block(self.target, [])
        self.assertEqual((result["action"], self.raw(".gitignore")), ("unchanged", after))


class GitignoreExistingBlockTest(_GitignoreFileCase):
    """Item 3: an existing block sheds the lines the file holds elsewhere, and is removed when
    nothing is left and it records no opt-out; a recorded opt-out survives each case."""

    def test_a_block_repeating_held_lines_is_reduced_to_the_rest(self):
        head = "/.pi\n.env\n\n"
        self.assert_applied(head + gitignore_block(),
                            head + block("/.lean-ctx.toml", "/.lean-ctx/"), "updated")

    def test_a_block_whose_every_line_is_held_is_removed_with_its_blank_line(self):
        held = "/.pi\n/.lean-ctx.toml\n/.lean-ctx/\n.env\n"
        self.assert_applied(held + "\n" + gitignore_block(), held, "removed")

    def test_a_crlf_block_whose_every_line_is_held_is_removed(self):
        held = "/.pi\n/.lean-ctx.toml\n/.lean-ctx/\n.env\n".translate(CRLF)
        self.assert_applied(held + ("\n" + gitignore_block()).translate(CRLF), held, "removed")

    def test_lines_inside_the_block_hold_nothing(self):
        text = "node_modules/\n\n" + gitignore_block()
        self.assert_applied(text, text, "unchanged")

    def test_a_recorded_opt_out_survives_a_reduced_block(self):
        head = "/.pi\n\n"
        self.assert_applied(head + gitignore_block([".env"]),
                            head + block("# tracked: .env", "/.lean-ctx.toml", "/.lean-ctx/"),
                            "updated", tracked=[".env"])

    def test_a_recorded_opt_out_keeps_an_otherwise_empty_block(self):
        head = "/.pi\n/.lean-ctx.toml\n/.lean-ctx/\n\n"
        self.assert_applied(head + gitignore_block([".env"]), head + block("# tracked: .env"),
                            "updated", tracked=[".env"])
        self.assertEqual(scaffold.read_gitignore_tracked(self.target), [".env"])

    def test_an_opt_out_with_every_other_line_held_gets_a_block_of_the_marker_alone(self):
        text = "/.pi\n/.lean-ctx.toml\n/.lean-ctx/\n"
        self.assert_applied(text, text + "\n" + block("# tracked: .env"), "added",
                            tracked=[".env"])

    def test_a_dry_run_reports_the_removal_and_writes_nothing(self):
        text = "/.pi\n/.lean-ctx.toml\n/.lean-ctx/\n.env\n\n" + gitignore_block()
        result, after = self.apply(text, dry_run=True)
        self.assertEqual((result["action"], after), ("removed", text))


class GitignoreOptOutUndoneTest(_GitignoreFileCase):
    """Item 3: an opt-out the project's own lines undo (a line outside the block is the opted-out
    path's block pattern) is reported as a warning naming the path."""

    def test_an_undone_opt_out_is_warned_about_naming_the_path(self):
        text = "/.lean-ctx.toml\n/.pi\n/.lean-ctx/\n.env\n"
        result = self.assert_applied(text, text + "\n" + block("# tracked: .lean-ctx.toml"),
                                     "added", tracked=[".lean-ctx.toml"])
        self.assertEqual(len(self.naming(strings_in(result), ".lean-ctx.toml")), 1,
                         f"one warning names the path; {result!r}")

    def test_an_undone_opt_out_in_an_existing_block_is_warned_about(self):
        text = "/.lean-ctx.toml\n\n" + gitignore_block([".lean-ctx.toml"])
        result, after = self.apply(text, [".lean-ctx.toml"])
        self.assertEqual(after, text)
        self.assertEqual(len(self.naming(strings_in(result), ".lean-ctx.toml")), 1,
                         f"one warning names the path; {result!r}")

    def test_an_opt_out_no_line_undoes_gets_no_warning(self):
        text = "/.pi\n/.lean-ctx/\n.env\n"
        result = self.assert_applied(text, text + "\n" + block("# tracked: .lean-ctx.toml"),
                                     "added", tracked=[".lean-ctx.toml"])
        self.assertEqual(self.naming(strings_in(result), ".lean-ctx.toml"), [])


class InitGitignoreRenderTest(unittest.TestCase):
    """``init`` over an existing ``.gitignore`` adds only its own missing lines and the block of
    the lines the file lacks (``scaffold._render_gitignore``)."""

    def test_a_file_holding_every_block_line_gains_only_inits_own_lines(self):
        self.assertEqual(scaffold._render_gitignore((), ALL_HELD), ALL_HELD + "\n" + OWN_LINES)

    def test_a_crlf_file_holding_every_block_line_gains_only_inits_own_crlf_lines(self):
        self.assertEqual(scaffold._render_gitignore((), ALL_HELD.translate(CRLF)),
                         (ALL_HELD + "\n" + OWN_LINES).translate(CRLF))

    def test_a_file_holding_every_line_is_kept_byte_for_byte(self):
        self.assertEqual(scaffold._render_gitignore((), OWN_AND_ALL_HELD), OWN_AND_ALL_HELD)

    def test_a_file_holding_some_block_lines_gains_a_block_with_only_the_others(self):
        self.assertEqual(scaffold._render_gitignore((), "/.pi\n"),
                         "/.pi\n\n" + OWN_LINES + "\n"
                         + block("/.lean-ctx.toml", "/.lean-ctx/", ".env"))


class GitignoreVerbsTest(_Sandbox):
    """Item 3 through ``init``, ``migrate`` and ``agents``: a ``.gitignore`` already holding every
    block line, LF or CRLF, keeps its lines with no block; a block of held lines is removed; an
    opt-out survives; an undone opt-out reaches the envelope's warnings."""

    def run_verb(self, verb: str) -> dict:
        return self.migrate_ok() if verb == "migrate" else self.agents_ok()

    def test_init_over_a_file_holding_every_line_adds_only_its_own_lines(self):
        for name, text in (("lf", ALL_HELD), ("crlf", ALL_HELD.translate(CRLF))):
            with self.subTest(eol=name):
                shutil.rmtree(self.target, ignore_errors=True)
                self.write(".gitignore", text)
                self.init_ok("bun")
                added = "\n" + OWN_LINES
                expected = text + (added if name == "lf" else added.translate(CRLF))
                self.assertEqual(self.raw(".gitignore"), expected)

    def test_migrate_and_agents_leave_a_file_holding_every_line_as_it_is(self):
        self.scaffold()
        for verb in ("migrate", "agents"):
            for name, text in (("lf", OWN_AND_ALL_HELD),
                               ("crlf", OWN_AND_ALL_HELD.translate(CRLF))):
                with self.subTest(verb=verb, eol=name):
                    self.write(".gitignore", text)
                    axi = self.run_verb(verb)
                    self.assertEqual(self.raw(".gitignore"), text)
                    self.assertEqual(axi.get("gitignore", {}).get("action"), "unchanged",
                                     f"{axi.get('gitignore')!r}")

    def test_migrate_and_agents_give_a_partial_file_a_block_of_the_rest(self):
        self.scaffold()
        for verb in ("migrate", "agents"):
            with self.subTest(verb=verb):
                text = OWN_LINES + "/.env\n/.pi\n"
                self.write(".gitignore", text)
                self.run_verb(verb)
                self.assertEqual(self.raw(".gitignore"), text + "\n" + block(
                    "/.lean-ctx.toml", "/.lean-ctx/", ".env"))

    def test_migrate_removes_a_block_of_held_lines_and_a_second_run_writes_nothing(self):
        self.scaffold()
        self.write(".gitignore", OWN_AND_ALL_HELD + "\n" + gitignore_block())
        axi = self.migrate_ok()
        self.assertEqual(self.raw(".gitignore"), OWN_AND_ALL_HELD)
        self.assertEqual(axi.get("gitignore", {}).get("action"), "removed",
                         f"{axi.get('gitignore')!r}")
        tree = self.tree()
        self.migrate_ok()
        self.assertEqual(self.tree(), tree, "a second migrate writes nothing")

    def test_migrate_and_agents_keep_a_recorded_opt_out_in_a_reduced_block(self):
        self.scaffold()
        for verb in ("migrate", "agents"):
            with self.subTest(verb=verb):
                head = OWN_LINES + "/.pi\n\n"
                self.write(".gitignore", head + gitignore_block([".env"]))
                self.run_verb(verb)
                self.assertEqual(self.raw(".gitignore"), head + block(
                    "# tracked: .env", "/.lean-ctx.toml", "/.lean-ctx/"))
                self.assertEqual(scaffold.read_gitignore_tracked(self.target), [".env"])

    def test_migrate_and_agents_warn_of_an_opt_out_the_projects_lines_undo(self):
        self.scaffold()
        for verb in ("migrate", "agents"):
            for undone in (True, False):
                with self.subTest(verb=verb, undone=undone):
                    own = OWN_LINES + ("/.lean-ctx.toml\n" if undone else "")
                    self.write(".gitignore", own + "\n" + gitignore_block([".lean-ctx.toml"]))
                    axi = self.run_verb(verb)
                    warned = self.naming(list(axi.get("warnings") or []), ".lean-ctx.toml")
                    self.assertEqual(len(warned), 1 if undone else 0,
                                     f"warnings: {axi.get('warnings')!r}")

    def test_init_warns_of_an_opt_out_the_projects_lines_undo(self):
        for undone in (True, False):
            with self.subTest(undone=undone):
                shutil.rmtree(self.target, ignore_errors=True)
                self.write(".gitignore", "/.lean-ctx.toml\n" if undone else "node_modules/\n")
                axi = self.init_ok("bun", tracked_renders=".lean-ctx.toml")
                warned = self.naming(list(axi.get("warnings") or []), ".lean-ctx.toml")
                self.assertEqual(len(warned), 1 if undone else 0,
                                 f"warnings: {axi.get('warnings')!r}")


# ====================================================== FIX: VERIFY's findings N1–N3 ====

class FlagsFollowupVerbatimTest(_PlanCase):
    """Item 2: the follow-up names the ``test`` script's ``bun test`` arguments verbatim, as
    ``package.json`` writes them, quotes included."""

    def test_a_quoted_argument_keeps_its_quotes(self):
        for script, flags in (
                ('bun test --timeout "5 000" --preload ./setup.ts',
                 '--timeout "5 000" --preload ./setup.ts'),
                ("tsc && NODE_ENV=test bun test --timeout '5 000'", "--timeout '5 000'")):
            with self.subTest(script=script):
                result = self.assert_left("migrate", {
                    "scripts": {**CRUCIBLE_SCRIPTS, "test": script},
                    "crucible": {"targets": CRUCIBLE_TIERS}})
                followups = result["declaration"]["followups"]
                hits = self.naming(followups, "package.json", f"passes {flags} to `bun test`")
                self.assertEqual(len(hits), 1, f"one follow-up names {flags}; {followups!r}")


class SkippedTestScriptFollowupsTest(_PlanCase):
    """Item 1: a plain ``test`` script skipped beside bun-test tiers is still not declared, and
    the follow-ups its detection gave are kept."""

    def test_a_skipped_test_script_keeps_its_detection_followups(self):
        for verb in ("init", "migrate"):
            for script, why in (("bun test --watch", "runs in watch or UI mode"),
                                ("echo no tests", "runs no test command the declaration "
                                                  "recognises")):
                with self.subTest(verb=verb, script=script):
                    scripts = {**CRUCIBLE_SCRIPTS, "test": script}
                    result = self.plan(verb, {"scripts": scripts})
                    self.assertEqual(json.loads(result["texts"]["package.json"]),
                                     {"scripts": scripts,
                                      "crucible": {"targets": CRUCIBLE_TIERS}})
                    followups = result["declaration"]["followups"]
                    self.assertEqual(len(self.naming(followups, "package.json", why)), 1,
                                     f"detection's follow-up is kept; {followups!r}")


class GitignoreRemovedAdviceTest(_Sandbox):
    """Item 3: a ``migrate`` or ``agents`` that removes the block tells the user to commit
    ``.gitignore``, as for any other write to it."""

    def test_migrate_and_agents_removing_the_block_say_to_commit_it(self):
        self.scaffold()
        runs = {
            "migrate": lambda: scaffold.run_migrate(
                argparse.Namespace(target=str(self.target), force_managed=False, dry_run=False,
                                   yes=True, mode=None),
                self.modelb_home, confirm=lambda _prompt, _interactive: True,
                ask=lambda _prompt, _interactive: ""),
            "agents": lambda: scaffold.run_agents(
                argparse.Namespace(stacks=None, force_managed=False), self.modelb_home,
                project_root=self.target),
        }
        for verb, call in runs.items():
            with self.subTest(verb=verb):
                self.write(".gitignore", OWN_AND_ALL_HELD + "\n" + gitignore_block())
                result = self._run(call)
                axi = self._ok(verb, result)
                self.assertEqual(axi.get("gitignore", {}).get("action"), "removed",
                                 f"{axi.get('gitignore')!r}")
                err = result[2]
                notes = self.naming(err.splitlines(), "modelb-axi: note: ",
                                    ".gitignore's modelb-axi block was removed; commit it")
                self.assertEqual(len(notes), 1, f"stderr: {err!r}")


if __name__ == "__main__":
    unittest.main()
