"""What ``init``, ``agents`` and ``migrate`` declare to Crucible (CR-MDB-099 §S3–§S7).

Every test runs the verb in process against its own sandbox: a temporary ``$HOME`` whose
Crucible manifest names a schema built by :func:`tests._helpers.declaration_schema_fixture`
(or holds none), a Pi agent dir, a Model B home, and a target project (§S9 hermetic). Every run
happens with a standard input that fails the test when read, so neither ``init`` nor ``agents``
ever reads stdin or prompts (R1, AC7); ``migrate`` asks only through its ``confirm`` and ``ask``
seams, scripted by :class:`_Prompts` (§S6).

Asserted exactly: the bytes of ``package.json``, ``crucible.toml`` and ``vitest.config.*`` the
verbs write or leave, and the envelope's ``declaration`` key — ``schema_version``, ``written``
and ``unchanged`` (project-relative paths; ``crucible.toml`` counts only when the step declares
something into it: a ``[targets.*]`` entry or bun's ``[bun]`` table), and ``followups``. A
follow-up or warning is asserted by its count and by the names the spec says it carries (the
script, the old value, the file, the reporter, the line), never by its prose.
"""

import argparse
import builtins
import contextlib
import io
import json
import os
import shutil
import tempfile
import tomllib
import unittest
from pathlib import Path
from unittest import mock

from modelb_axi import scaffold
from modelb_axi.requirements import requirement
from tests._helpers import (
    REPO_ROOT,
    declaration_schema_fixture,
    decode_axi,
    help_description,
    proposed_toml,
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

TOKEN = "declproj"
STREAM = {"codec": "crucible-events", "path": "env:CRUCIBLE_STREAM"}
BUN_TEST = {"framework": "bun-test", "junit": "flag"}
BUN_TEST_MARKED = {"framework": "bun-test", "junit": "flag", "coverage": "lcov", "test": True}
BUN_STREAM_CODEC = STREAM["codec"]
VITEST = {"framework": "vitest", "stream": STREAM}
PLAYWRIGHT = {"framework": "playwright", "stream": STREAM}
PLAYWRIGHT_BDD = {"framework": "playwright-bdd", "stream": STREAM}

#: §S4.1: the minimal ``package.json`` of a fresh standalone bun project, byte for byte (R2, R5).
MINIMAL_PACKAGE_JSON = (
    "{\n"
    f'  "name": "{TOKEN}",\n'
    '  "version": "0.1.0",\n'
    '  "scripts": {\n'
    '    "test": "bun test"\n'
    "  },\n"
    '  "crucible": {\n'
    '    "targets": {\n'
    '      "test": {\n'
    '        "framework": "bun-test",\n'
    '        "junit": "flag",\n'
    '        "coverage": "lcov",\n'
    '        "test": true\n'
    "      }\n"
    "    }\n"
    "  }\n"
    "}\n"
)

#: §S5.4: the reporter line, verbatim.
VITEST_LINE = ('reporters: process.env.CRUCIBLE_REPORTERS ? ["default", '
               '`${process.env.CRUCIBLE_REPORTERS}/vitest-crucible.ts`] : ["default"],')
VITEST_CONFIG = (
    'import { defineConfig } from "vitest/config";\n'
    "\n"
    "export default defineConfig({\n"
    "  test: {\n"
    '    include: ["src/**/*.test.ts"],\n'
    "  },\n"
    "});\n"
)
VITEST_CONFIG_WIRED = VITEST_CONFIG.replace("  test: {\n", "  test: {\n    " + VITEST_LINE + "\n", 1)

PLAYWRIGHT_REPORTER = "$CRUCIBLE_REPORTERS/playwright-crucible.ts"
NO_SCHEMA_REMEDIATION = requirement("crucible")["remediation"]

TARGETS_DEFAULT = '\n[targets.default]\nframework = "nextest"\n'

#: A Crucible project key a target's ``.env`` holds -- a key ``init`` carries over (CR-MDB-106).
_HELD_PROJECT_KEY = "019f0000-0000-7000-8000-0000000000d1"

#: The firmware sub-project's own ``.env`` before ``init``: a firmware directory holds one
#: (CR-MDB-110 §S1), and it holds only a key ``init`` carries over (CR-MDB-123 §S2).
_FIRMWARE_ENV = f"CRUCIBLE_PROJECT_KEY={_HELD_PROJECT_KEY}\n"


def pkg(data: dict) -> str:
    """``data`` in ``package.json``'s standard form: two-space indent, final newline."""
    return json.dumps(data, indent=2, ensure_ascii=False) + "\n"


class _StdinRead(BaseException):
    """Raised by any read of standard input — a ``BaseException`` so no handler swallows it."""


class _NoStdin(io.TextIOBase):
    """A terminal-looking standard input that fails the test when read."""

    def isatty(self):
        return True

    def readable(self):
        return True

    def read(self, *_args):
        raise _StdinRead("the verb read standard input")

    def readline(self, *_args):
        raise _StdinRead("the verb read standard input")


def _no_input(*_args, **_kwargs):
    raise _StdinRead("the verb prompted with input()")


class _Prompts:
    """``migrate``'s two prompt seams, scripted (§S6.2). A seam called with
    ``interactive=False`` answers as ``cli``'s seams do (``confirm`` yes, ``ask`` empty) and
    asks nothing. An interactive call is one question: it is recorded with the file its prompt
    names (the one of ``files`` it contains, ``None`` when it names none or several), the text
    shown since the previous question (stderr so far, plus the prompt) and the project's tree
    at that moment; it is answered from ``answers`` (file → bool, default yes), as ``yes`` /
    ``no`` through ``ask``. ``interrupt`` raises ``KeyboardInterrupt`` at the first question."""

    def __init__(self, case: _DeclarationSandbox, files=(), answers=None, *,
                 interrupt: bool = False):
        self.case = case
        self.files = tuple(files)
        self.answers = dict(answers or {})
        self.interrupt = interrupt
        self.calls: list[tuple[str, str, bool]] = []  # (seam, prompt, interactive)
        self.questions: list[dict] = []
        self._shown = 0

    def _question(self, prompt: str) -> bool:
        shown = self.case.err_stream.getvalue()
        named = [rel for rel in self.files if rel in prompt]
        self.questions.append({"file": named[0] if len(named) == 1 else None,
                               "prompt": prompt,
                               "window": shown[self._shown:] + prompt,
                               "tree": self.case.tree()})
        self._shown = len(shown)
        if self.interrupt:
            raise KeyboardInterrupt
        return self.answers.get(self.questions[-1]["file"], True)

    def confirm(self, prompt: str, interactive: bool) -> bool:
        self.calls.append(("confirm", prompt, interactive))
        return self._question(prompt) if interactive else True

    def ask(self, prompt: str, interactive: bool) -> str:
        self.calls.append(("ask", prompt, interactive))
        if not interactive:
            return ""
        return "yes" if self._question(prompt) else "no"

    def interactive_calls(self) -> list[tuple[str, str, bool]]:
        return [call for call in self.calls if call[2]]


class _DeclarationSandbox(unittest.TestCase):
    """A temporary ``$HOME`` (its Crucible manifest written by :meth:`with_schema`), a Pi
    agent dir, a Model B home with an install, and a target project under one root."""

    def setUp(self):
        self.root = Path(tempfile.mkdtemp(prefix="modelb-declaration-")).resolve()
        self.addCleanup(shutil.rmtree, self.root, ignore_errors=True)
        self.home = make_home(self.root / "home", crucible_manifest=False)
        self.agent_dir = make_agent_dir(self.root / "pi-agent", packages=[], on_disk=())
        self.modelb_home = self.root / "modelb-home"
        write_install_toml(str(self.modelb_home))
        self.xdg = self.root / "xdg"
        self.xdg.mkdir()
        self.target = self.root / "proj"

    # ----------------------------------------------------------------- fixtures ----

    def with_schema(self, version: int | None = None) -> dict:
        schema = (declaration_schema_fixture() if version is None
                  else declaration_schema_fixture(version))
        write_declaration_manifest(self.home, schema)
        return schema

    def write(self, rel: str, text: str) -> Path:
        path = self.target / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        return path

    def text(self, rel: str) -> str:
        return (self.target / rel).read_text(encoding="utf-8")

    # ------------------------------------------------------------------ the verbs ----

    def _environ(self):
        return mock.patch.dict(os.environ, {
            "HOME": str(self.home), AGENT_DIR_ENV: str(self.agent_dir),
            NM_HOME_ENV: shared_empty_nm_home(), "MODELB_HOME": str(self.modelb_home),
            "XDG_DATA_HOME": str(self.xdg)})

    def _run(self, call):
        out, err = io.StringIO(), io.StringIO()
        self.err_stream = err  # what the run has shown so far, read by :class:`_Prompts`
        with (
            self._environ(),
            mock.patch("sys.stdin", _NoStdin()),
            mock.patch.object(builtins, "input", _no_input),
            contextlib.redirect_stdout(out), contextlib.redirect_stderr(err),
        ):
            rc = call()
        return rc, decode_axi(out.getvalue()), err.getvalue()

    def init(self, stacks: str, **fields):
        """``scaffold.run_init`` in process (solo, ``--no-commit``); ``(rc, axi, stderr)``."""
        args = argparse.Namespace(
            name="Declaration Project", token=TOKEN, acronym="DCL", mode="solo",
            repo_shape="standalone", stacks=stacks, owner="tester", target=str(self.target),
            dry_run=False, no_commit=True, register=False, force_managed=False)
        for key, value in fields.items():
            setattr(args, key, value)
        return self._run(lambda: scaffold.run_init(args, self.modelb_home))

    def init_ok(self, stacks: str, **fields) -> dict:
        rc, axi, err = self.init(stacks, **fields)
        self.assertEqual((rc, axi.get("ok")), (0, True), f"init succeeds; axi={axi!r} {err}")
        return axi

    def agents(self, stacks: str | None = None):
        args = argparse.Namespace(stacks=stacks, force_managed=False)
        return self._run(lambda: scaffold.run_agents(args, self.modelb_home,
                                                     project_root=self.target))

    def agents_ok(self) -> dict:
        rc, axi, err = self.agents()
        self.assertEqual((rc, axi.get("ok")), (0, True), f"agents succeeds; axi={axi!r} {err}")
        return axi

    def scaffold_project(self, stacks: str, **fields) -> None:
        """A project ``init`` scaffolded with no schema installed, so it declared nothing; a
        test then writes its fixture files and its schema before running ``agents``."""
        self.init_ok(stacks, **fields)

    def migrate(self, *flags: str, prompts: _Prompts | None = None):
        """``scaffold.run_migrate`` in process on the project, ``flags`` among ``--yes`` and
        ``--dry-run``, its prompt seams ``prompts``' (a fresh :class:`_Prompts` when ``None``,
        kept as ``self.prompts``); ``(rc, axi, stderr)``. Standard input is a TTY that fails
        the test when read, so a run with neither flag is interactive (§S6.2)."""
        args = argparse.Namespace(target=str(self.target), force_managed=False,
                                  dry_run="--dry-run" in flags, yes="--yes" in flags, mode=None)
        self.prompts = prompts if prompts is not None else _Prompts(self)
        return self._run(lambda: scaffold.run_migrate(
            args, self.modelb_home, confirm=self.prompts.confirm, ask=self.prompts.ask))

    def migrate_ok(self, *flags: str, prompts: _Prompts | None = None) -> dict:
        rc, axi, err = self.migrate(*flags, prompts=prompts)
        self.assertEqual((rc, axi.get("ok")), (0, True), f"migrate succeeds; axi={axi!r} {err}")
        return axi

    def tree(self) -> dict:
        """Every file under the project (its bytes), ``.git`` left out."""
        return {path.relative_to(self.target).as_posix(): path.read_bytes()
                for path in sorted(self.target.rglob("*"))
                if path.is_file() and ".git" not in path.relative_to(self.target).parts}

    # -------------------------------------------------------------------- asserts ----

    def declaration(self, axi: dict) -> dict:
        self.assertIn("declaration", axi, f"§S7: the envelope carries declaration; {axi!r}")
        return axi["declaration"]

    def assert_declaration(self, axi: dict, *, version: int | None = 13, written=(), unchanged=(),
                           followups: int = 0) -> list[str]:
        """``declaration``'s three path lists exactly (sorted), and its follow-up count;
        returns the follow-ups."""
        found = self.declaration(axi)
        self.assertEqual(sorted(found), ["followups", "schema_version", "unchanged", "written"],
                         f"§S7: exactly the four keys; {found!r}")
        self.assertEqual(found["schema_version"], version, f"§S7 schema_version; {found!r}")
        self.assertEqual(sorted(found["written"]), sorted(written), f"§S7 written; {found!r}")
        self.assertEqual(sorted(found["unchanged"]), sorted(unchanged),
                         f"§S7 unchanged; {found!r}")
        self.assertEqual(len(found["followups"]), followups, f"§S7 followups; {found!r}")
        for item in found["followups"]:
            self.assertIsInstance(item, str, f"§S7: followups is a scalar array; {found!r}")
        return found["followups"]

    def assert_no_schema_declaration(self, axi: dict) -> None:
        """§S1.5 / §S7: with no schema, ``schema_version`` is null and nothing is written or
        followed up (the warning carries the cause); whether the step read a file first, and so
        lists it ``unchanged``, the spec leaves open."""
        found = self.declaration(axi)
        self.assertEqual((found.get("schema_version"), found.get("written"), found.get("followups")),
                         (None, [], []), f"§S1.5: no declaration written; {found!r}")

    def assert_one_naming(self, lines: list[str], *parts: str) -> str:
        """Exactly one of ``lines`` names every one of ``parts``; returns it."""
        hits = [line for line in lines if all(part in line for part in parts)]
        self.assertEqual(len(hits), 1, f"exactly one line names {parts!r}; got {lines!r}")
        return hits[0]


# ======================================================================== §S4.1 init ====

class InitFreshBunProjectTest(_DeclarationSandbox):
    """§S4.1 (R2, R5) / AC2: a fresh standalone bun project gets the minimal package.json."""

    def test_fresh_standalone_bun_project_gets_the_minimal_package_json_byte_for_byte(self):
        self.with_schema()
        axi = self.init_ok("bun")
        self.assertEqual(self.text("package.json"), MINIMAL_PACKAGE_JSON)
        self.assert_declaration(axi, written=["package.json"])

    def test_dry_run_plans_the_package_json_and_writes_nothing(self):
        self.with_schema()
        axi = self.init_ok("bun", dry_run=True)
        self.assertFalse((self.target / "package.json").exists(), "§S4.4: --dry-run writes nothing")
        self.assert_declaration(axi, written=["package.json"])

    def test_monorepo_gets_no_package_json_and_a_followup(self):
        self.with_schema()
        axi = self.init_ok("bun", repo_shape="monorepo:web,api")
        for rel in ("package.json", "web/package.json", "api/package.json"):
            self.assertFalse((self.target / rel).exists(), f"§S4.1: no {rel} in a monorepo")
        followups = self.assert_declaration(axi, followups=1)
        self.assertIn("package.json", followups[0])


class InitDetectsBunScriptsTest(_DeclarationSandbox):
    """§S3.1/§S3.2 / AC4 through ``init``: an existing package.json's scripts are declared."""

    def test_each_recognised_script_is_declared_and_the_test_script_marked(self):
        self.with_schema()
        scripts = {
            "build": "tsc", "lint": "eslint .",
            "test": "bun test", "test:unit": "vitest run", "test:e2e": "playwright test",
            "test:bdd": "bddgen && playwright test", "test:watch": "vitest --watch",
            "test:ui": "playwright test --ui", "test:mixed": "vitest run && playwright test",
            "test:legacy": "jest", "test:early": "bun test && echo done",
        }
        before = {"name": "app", "private": True, "scripts": scripts}
        self.write("package.json", pkg(before))
        self.init_ok("bun")
        after = json.loads(self.text("package.json"))
        self.assertEqual(after, {**before, "crucible": {"targets": {
            "test": BUN_TEST_MARKED, "test:unit": VITEST, "test:e2e": PLAYWRIGHT,
            "test:bdd": PLAYWRIGHT_BDD}}})
        self.assertEqual(list(after), ["name", "private", "scripts", "crucible"],
                         "§S2.2: a new crucible key goes last; scripts and other keys kept")

    def test_unrecognised_and_early_bun_test_scripts_each_get_a_followup_naming_them(self):
        self.with_schema()
        self.write("package.json", pkg({"scripts": {
            "test": "bun test", "test:legacy": "jest", "test:early": "bun test && echo done"}}))
        axi = self.init_ok("bun")
        followups = self.assert_declaration(axi, written=["package.json"], followups=2)
        self.assert_one_naming(followups, '"test:legacy"')
        self.assert_one_naming(followups, '"test:early"')

    def test_a_package_json_with_nothing_to_declare_is_unchanged(self):
        self.with_schema()
        before = pkg({"scripts": {"test": "jest"}})
        self.write("package.json", before)
        axi = self.init_ok("bun")
        self.assertEqual(self.text("package.json"), before)
        followups = self.assert_declaration(axi, unchanged=["package.json"], followups=1)
        self.assertIn('"test"', followups[0])

    def test_dry_run_leaves_an_existing_package_json_as_it_is(self):
        self.with_schema()
        before = pkg({"scripts": {"test": "bun test"}, "crucible": {"testScript": "test"}})
        self.write("package.json", before)
        axi = self.init_ok("bun", dry_run=True)
        self.assertEqual(self.text("package.json"), before, "§S4.4: --dry-run writes nothing")
        self.assert_declaration(axi, written=["package.json"])


class InitMarkerOrderTest(_DeclarationSandbox):
    """§S3.2 / AC4: at most one entry marked — an existing mark, then ``testScript``, then
    ``test``; a bun-test entry the step marks also gets ``coverage = "lcov"``."""

    def declared(self, before: dict) -> dict:
        self.with_schema()
        self.write("package.json", pkg(before))
        self.init_ok("bun")
        return json.loads(self.text("package.json"))["crucible"]

    def test_an_existing_marked_entry_is_kept_and_nothing_else_marked(self):
        crucible = self.declared({
            "scripts": {"test": "bun test", "test:unit": "bun test src"},
            "crucible": {"targets": {"test:unit": {**BUN_TEST, "test": True}}}})
        # CR-MDB-139 item 1: beside a bun-test tier the plain `test` script is not declared.
        self.assertEqual(crucible, {"targets": {"test:unit": {**BUN_TEST, "test": True}}})

    def test_the_script_test_script_named_is_marked(self):
        # CR-MDB-139 item 1: a `test:` script is a bun-test tier, beside which nothing is
        # marked, so the older testScript names a script outside the tiers.
        crucible = self.declared({
            "scripts": {"test": "bun test", "ci": "bun test --bail"},
            "crucible": {"testScript": "ci"}})
        self.assertEqual(crucible, {"targets": {"test": BUN_TEST, "ci": BUN_TEST_MARKED}})

    def test_failing_both_the_test_script_is_marked(self):
        crucible = self.declared({"scripts": {"test:unit": "vitest run", "test": "bun test"}})
        self.assertEqual(crucible, {"targets": {"test:unit": VITEST, "test": BUN_TEST_MARKED}})

    def test_a_marked_vitest_entry_gets_no_coverage(self):
        crucible = self.declared({"scripts": {"test": "vitest run"}})
        self.assertEqual(crucible, {"targets": {"test": {**VITEST, "test": True}}})


class InitExistingBunEntryTest(_DeclarationSandbox):
    """§S3.3 / AC4: an existing entry keeps its fields; only a missing framework and a missing
    record are added."""

    def test_existing_entry_keeps_its_fields_and_gains_only_its_framework(self):
        self.with_schema()
        self.write("package.json", pkg({
            "scripts": {"test:unit": "bun test unit"},
            "crucible": {"targets": {"test:unit": {"junit": "env:BUN_JUNIT", "retries": 2}}}}))
        self.init_ok("bun")
        self.assertEqual(self.text("package.json"), pkg({
            "scripts": {"test:unit": "bun test unit"},
            "crucible": {"targets": {"test:unit": {"junit": "env:BUN_JUNIT", "retries": 2,
                                                   "framework": "bun-test"}}}}))

    def test_existing_entry_without_a_record_gains_the_one_its_script_declares(self):
        self.with_schema()
        self.write("package.json", pkg({
            "scripts": {"test:unit": "vitest run"},
            "crucible": {"targets": {"test:unit": {"framework": "vitest"}}}}))
        self.init_ok("bun")
        self.assertEqual(self.text("package.json"), pkg({
            "scripts": {"test:unit": "vitest run"},
            "crucible": {"targets": {"test:unit": VITEST}}}))


class InitOlderBunKeysTest(_DeclarationSandbox):
    """§S3.4 / AC4: ``testScript``, ``reportPath`` and ``rawReport`` are removed; the script
    ``testScript`` named is declared and marked, or a follow-up names the old value."""

    def test_older_keys_are_removed_and_their_script_declared_and_marked(self):
        self.with_schema()
        self.write("package.json", pkg({
            "name": "app", "scripts": {"test": "bun test"},
            "crucible": {"testScript": "test", "reportPath": "junit.xml", "rawReport": True}}))
        axi = self.init_ok("bun")
        self.assertEqual(self.text("package.json"), pkg({
            "name": "app", "scripts": {"test": "bun test"},
            "crucible": {"targets": {"test": BUN_TEST_MARKED}}}))
        self.assert_declaration(axi, written=["package.json"])

    def test_a_test_script_that_cannot_be_declared_gets_a_followup_naming_the_old_value(self):
        self.with_schema()
        self.write("package.json", pkg({
            "scripts": {"test": "bun test"}, "crucible": {"testScript": "test:gone"}}))
        axi = self.init_ok("bun")
        self.assertEqual(json.loads(self.text("package.json"))["crucible"],
                         {"targets": {"test": BUN_TEST_MARKED}})
        followups = self.assert_declaration(axi, written=["package.json"], followups=1)
        self.assertIn("test:gone", followups[0])


class InitPlaywrightFollowupTest(_DeclarationSandbox):
    """§S3.6 / AC6: every playwright entry gets a follow-up naming the reporter and the config;
    the Playwright config is never edited."""

    def test_playwright_entry_gets_a_followup_and_its_config_is_untouched(self):
        self.with_schema()
        config = "export default { reporter: 'list' };\n"
        self.write("playwright.config.ts", config)
        self.write("package.json", pkg({"scripts": {"test:e2e": "playwright test"}}))
        axi = self.init_ok("bun")
        followups = self.declaration(axi)["followups"]
        self.assert_one_naming(followups, PLAYWRIGHT_REPORTER, "playwright.config.ts")
        self.assertEqual(len(followups), 1, f"one follow-up; {followups!r}")
        self.assertEqual(self.text("playwright.config.ts"), config)

    def test_a_kept_playwright_bdd_entry_gets_the_followup_too(self):
        self.with_schema()
        self.write("playwright.config.ts", "export default {};\n")
        self.write("package.json", pkg({
            "scripts": {"test:bdd": "bddgen && playwright test"},
            "crucible": {"targets": {"test:bdd": PLAYWRIGHT_BDD}}}))
        axi = self.init_ok("bun")
        self.assert_one_naming(self.declaration(axi)["followups"], PLAYWRIGHT_REPORTER,
                               "playwright.config.ts")


class InitBunMonorepoTest(_DeclarationSandbox):
    """§S3.5: in a monorepo the step acts on each package.json at the root or in a sub-project;
    exactly one in a sub-project gives ``[bun] package_dir``; several draw a warning."""

    def test_one_sub_project_package_json_is_declared_and_named_by_package_dir(self):
        self.with_schema()
        self.write("web/package.json", pkg({"scripts": {"test": "bun test"}}))
        axi = self.init_ok("bun", repo_shape="monorepo:web,api")
        self.assertEqual(self.text("web/package.json"), pkg({
            "scripts": {"test": "bun test"}, "crucible": {"targets": {"test": BUN_TEST_MARKED}}}))
        self.assertEqual(self.text("crucible.toml"),
                         scaffold.CRUCIBLE_TOML_TEXT + '\n[bun]\npackage_dir = "web"\n')
        self.assertFalse((self.target / "package.json").exists())
        found = self.declaration(axi)
        self.assertEqual(sorted(found["written"]), ["crucible.toml", "web/package.json"])

    def test_several_package_json_files_draw_one_warning_and_no_package_dir(self):
        self.with_schema()
        self.write("package.json", pkg({"scripts": {"test": "bun test"}}))
        self.write("web/package.json", pkg({"scripts": {"test": "vitest run"}}))
        axi = self.init_ok("bun", repo_shape="monorepo:web,api")
        self.assert_one_naming(axi.get("warnings") or [], "web/package.json")
        self.assertNotIn("[bun]", self.text("crucible.toml"))
        self.assertEqual(json.loads(self.text("package.json"))["crucible"],
                         {"targets": {"test": BUN_TEST_MARKED}})
        self.assertEqual(json.loads(self.text("web/package.json"))["crucible"],
                         {"targets": {"test": {**VITEST, "test": True}}})


# ======================================================================= §S5 vitest ====

class InitVitestWiringTest(_DeclarationSandbox):
    """§S5 (R3) / AC6 through ``init``: the config the script names, else
    ``vitest.config.{ts,mts,js,mjs}`` beside package.json, gets the reporter line."""

    def test_recognised_config_beside_package_json_gets_the_line(self):
        self.with_schema()
        self.write("package.json", pkg({"scripts": {"test": "vitest run"}}))
        self.write("vitest.config.ts", VITEST_CONFIG)
        axi = self.init_ok("bun")
        self.assertEqual(self.text("vitest.config.ts"), VITEST_CONFIG_WIRED)
        self.assert_declaration(axi, written=["package.json", "vitest.config.ts"])

    def test_each_config_extension_is_looked_for(self):
        for name in ("vitest.config.mts", "vitest.config.js", "vitest.config.mjs"):
            with self.subTest(name=name):
                shutil.rmtree(self.target, ignore_errors=True)
                self.with_schema()
                self.write("package.json", pkg({"scripts": {"test": "vitest run"}}))
                self.write(name, VITEST_CONFIG)
                self.init_ok("bun")
                self.assertEqual(self.text(name), VITEST_CONFIG_WIRED)

    def test_config_named_by_the_script_is_the_one_wired(self):
        for flag in ("--config", "-c"):
            with self.subTest(flag=flag):
                shutil.rmtree(self.target, ignore_errors=True)
                self.with_schema()
                self.write("package.json", pkg({"scripts": {
                    "test": f"vitest run {flag} config/vitest.unit.ts"}}))
                self.write("config/vitest.unit.ts", VITEST_CONFIG)
                self.write("vitest.config.ts", VITEST_CONFIG)
                self.init_ok("bun")
                self.assertEqual(self.text("config/vitest.unit.ts"), VITEST_CONFIG_WIRED)
                self.assertEqual(self.text("vitest.config.ts"), VITEST_CONFIG)

    def test_root_flag_edits_nothing_and_gives_the_line(self):
        self.with_schema()
        self.write("package.json", pkg({"scripts": {"test": "vitest run --root app"}}))
        self.write("vitest.config.ts", VITEST_CONFIG)
        axi = self.init_ok("bun")
        self.assertEqual(self.text("vitest.config.ts"), VITEST_CONFIG)
        self.assert_one_naming(self.declaration(axi)["followups"], VITEST_LINE)

    def test_no_config_file_edits_nothing_and_gives_the_line(self):
        self.with_schema()
        self.write("package.json", pkg({"scripts": {"test": "vitest run"}}))
        axi = self.init_ok("bun")
        self.assert_one_naming(self.declaration(axi)["followups"], VITEST_LINE)
        self.assertEqual(sorted(p.name for p in self.target.glob("vitest.config.*")), [])

    def test_another_shape_is_not_edited_and_gets_the_line_and_the_file(self):
        self.with_schema()
        other = "export default {\n  test: {\n    globals: true,\n  },\n};\n"
        self.write("package.json", pkg({"scripts": {"test": "vitest run"}}))
        self.write("vitest.config.ts", other)
        axi = self.init_ok("bun")
        self.assertEqual(self.text("vitest.config.ts"), other)
        self.assert_one_naming(self.declaration(axi)["followups"], VITEST_LINE, "vitest.config.ts")

    def test_already_wired_config_is_left_alone(self):
        self.with_schema()
        self.write("package.json", pkg({"scripts": {"test": "vitest run"}}))
        self.write("vitest.config.ts", VITEST_CONFIG_WIRED)
        axi = self.init_ok("bun")
        self.assertEqual(self.text("vitest.config.ts"), VITEST_CONFIG_WIRED)
        self.assert_declaration(axi, written=["package.json"], unchanged=["vitest.config.ts"])


# ========================================================================= rust init ====

class InitRustTest(_DeclarationSandbox):
    """§S3.7, §S4.1 / AC2: ``[targets.default]`` plus one entry per nextest profile."""

    def test_fresh_rust_project_gets_targets_default(self):
        self.with_schema()
        axi = self.init_ok("rust")
        self.assertEqual(self.text("crucible.toml"), scaffold.CRUCIBLE_TOML_TEXT + TARGETS_DEFAULT)
        self.assert_declaration(axi, written=["crucible.toml"])

    def test_each_nextest_profile_gets_an_entry(self):
        self.with_schema()
        nextest = ("[profile.default]\nretries = 1\n\n[profile.ci]\nfail-fast = false\n\n"
                   "[profile.ci.junit]\npath = \"junit.xml\"\n\n[profile.nightly]\nretries = 3\n")
        self.write(".config/nextest.toml", nextest)
        self.init_ok("rust")
        self.assertEqual(self.text("crucible.toml"), scaffold.CRUCIBLE_TOML_TEXT + TARGETS_DEFAULT
                         + '\n[targets.ci]\nframework = "nextest"\n'
                         + '\n[targets.nightly]\nframework = "nextest"\n')
        self.assertEqual(self.text(".config/nextest.toml"), nextest)

    def test_dry_run_writes_no_crucible_toml(self):
        self.with_schema()
        axi = self.init_ok("rust", dry_run=True)
        self.assertFalse((self.target / "crucible.toml").exists())
        self.assert_declaration(axi, written=["crucible.toml"])

    def test_monorepo_profiles_sharing_a_key_are_written_once(self):
        self.with_schema()
        self.write("api/.config/nextest.toml", "[profile.ci]\nretries = 1\n")
        self.write("core/.config/nextest.toml", "[profile.ci]\nretries = 2\n\n[profile.bench]\n")
        self.init_ok("rust", repo_shape="monorepo:api,core")
        text = self.text("crucible.toml")
        self.assertEqual(text.count("[targets.ci]"), 1, text)
        self.assertEqual(tomllib.loads(text)["targets"], {
            "default": {"framework": "nextest"}, "ci": {"framework": "nextest"},
            "bench": {"framework": "nextest"}})


class InitKeepsCrucibleTomlTest(_DeclarationSandbox):
    """§S4.1 / AC3: an existing ``crucible.toml`` keeps its tables and comments; ``[gate]``
    ``skip`` is added only when missing (replacing today's overwrite)."""

    EXISTING = ("# my board\n[client]\nurl = \"http://127.0.0.1:3849\"\n\n"
                "[gate]\nci_timeout = 900\n")

    def test_rust_init_keeps_the_file_and_adds_skip_and_the_entry(self):
        self.with_schema()
        self.write("crucible.toml", self.EXISTING)
        self.init_ok("rust")
        self.assertEqual(self.text("crucible.toml"),
                         self.EXISTING + 'skip = ["push", "pr", "ci"]\n' + TARGETS_DEFAULT)

    def test_an_existing_skip_is_kept(self):
        self.with_schema()
        existing = '[gate]\nskip = ["ci"]\n'
        self.write("crucible.toml", existing)
        self.init_ok("rust")
        self.assertEqual(self.text("crucible.toml"), existing + TARGETS_DEFAULT)

    def test_python_init_keeps_the_file_and_warns_once_of_the_absent_schema(self):
        # CR-MDB-112 §S3.4 / AC6 (was §S1.8's no declaration key): python reads the schema, so a
        # manifest naming an absent one draws its one warning, and the envelope carries it.
        crucible = self.home / ".crucible"
        crucible.mkdir(parents=True, exist_ok=True)
        (crucible / "crucible-clients.json").write_text(json.dumps({
            "clients": {}, "declaration_schema": {"path": str(crucible / "absent.json"),
                                                  "version": 13}}), encoding="utf-8")
        self.write("crucible.toml", self.EXISTING)
        axi = self.init_ok("python")
        self.assertEqual(self.text("crucible.toml"),
                         self.EXISTING + 'skip = ["push", "pr", "ci"]\n')
        self.assert_no_schema_declaration(axi)
        self.assert_one_naming(axi.get("warnings") or [], "absent.json")

    def test_a_crucible_toml_that_does_not_parse_is_left_warned_once_and_listed_unchanged(self):
        # §S3.4 / AC6: the file is handed to the step as it is, never called missing.
        broken = "[targets\nx = \n"
        self.with_schema()
        cases = {"rust": [], "bun": ["package.json"]}
        for stacks, written in cases.items():
            with self.subTest(stacks=stacks):
                shutil.rmtree(self.target, ignore_errors=True)
                self.write("crucible.toml", broken)
                axi = self.init_ok(stacks)
                self.assertEqual((self.target / "crucible.toml").read_bytes(), broken.encode())
                followups = self.assert_declaration(axi, written=written,
                                                    unchanged=["crucible.toml"])
                self.assertEqual([w for w in axi.get("warnings") or [] if "does not parse" in w],
                                 [UNPARSED_WARNING.format(file="crucible.toml")])
                self.assertEqual([f for f in followups if "is missing" in f], [])


# ===================================================================== AC1 schema ====

class InitSchemaStatesTest(_DeclarationSandbox):
    """§S1.5/§S1.6 / AC1 through ``init``."""

    def test_no_schema_writes_no_declaration_keeps_ok_and_warns_with_the_remediation(self):
        axi = self.init_ok("bun")
        self.assertFalse((self.target / "package.json").exists())
        self.assert_no_schema_declaration(axi)
        self.assert_one_naming(axi.get("warnings") or [], NO_SCHEMA_REMEDIATION)

    def test_a_newer_schema_still_writes_and_warns_naming_its_version(self):
        self.with_schema(14)
        axi = self.init_ok("bun")
        self.assertEqual(self.text("package.json"), MINIMAL_PACKAGE_JSON)
        self.assert_declaration(axi, version=14, written=["package.json"])
        self.assert_one_naming(axi.get("warnings") or [], "version 14")


# ====================================================================== §S4.2 agents ====

class AgentsBunTest(_DeclarationSandbox):
    """§S4.2 / AC4, AC7: ``agents`` brings an existing declaration up to the current shape, adds
    no entry and never prompts."""

    def setUp(self):
        super().setUp()
        self.scaffold_project("bun")

    def test_an_existing_entry_is_upgraded_and_no_new_entry_added(self):
        self.write("package.json", pkg({
            "scripts": {"test": "bun test", "test:e2e": "playwright test"},
            "crucible": {"targets": {"test": {"test": True}}}}))
        self.with_schema()
        axi = self.agents_ok()
        self.assertEqual(self.text("package.json"), pkg({
            "scripts": {"test": "bun test", "test:e2e": "playwright test"},
            "crucible": {"targets": {"test": {"test": True, **BUN_TEST}}}}))
        self.assert_declaration(axi, written=["package.json"])

    def test_older_keys_are_upgraded_without_a_prompt(self):
        self.write("package.json", pkg({
            "scripts": {"test": "bun test"},
            "crucible": {"testScript": "test", "reportPath": "junit.xml"}}))
        self.with_schema()
        axi = self.agents_ok()
        self.assertEqual(self.text("package.json"), pkg({
            "scripts": {"test": "bun test"}, "crucible": {"targets": {"test": BUN_TEST_MARKED}}}))
        self.assert_declaration(axi, written=["package.json"])

    def test_a_package_json_with_no_declaration_gets_none(self):
        before = pkg({"scripts": {"test": "bun test", "test:unit": "vitest run"}})
        self.write("package.json", before)
        self.with_schema()
        axi = self.agents_ok()
        self.assertEqual(self.text("package.json"), before)
        self.assert_declaration(axi, unchanged=["package.json"])

    def test_a_crucible_toml_that_does_not_parse_is_warned_once_left_and_listed_unchanged(self):
        # §S3.4 / AC6: under agents as under init.
        before = pkg({"scripts": {"test": "bun test"}})
        broken = "[targets\nx = \n"
        self.write("package.json", before)
        self.write("crucible.toml", broken)
        self.with_schema()
        axi = self.agents_ok()
        self.assertEqual((self.target / "crucible.toml").read_bytes(), broken.encode())
        self.assert_declaration(axi, unchanged=["package.json", "crucible.toml"])
        self.assertEqual([w for w in axi.get("warnings") or [] if "does not parse" in w],
                         [UNPARSED_WARNING.format(file="crucible.toml")])

    def test_an_existing_vitest_entry_gets_its_config_wired(self):
        before = pkg({"scripts": {"test": "vitest run"},
                      "crucible": {"targets": {"test": {**VITEST, "test": True}}}})
        self.write("package.json", before)
        self.write("vitest.config.ts", VITEST_CONFIG)
        self.with_schema()
        axi = self.agents_ok()
        self.assertEqual(self.text("vitest.config.ts"), VITEST_CONFIG_WIRED)
        self.assertEqual(self.text("package.json"), before)
        self.assert_declaration(axi, written=["vitest.config.ts"], unchanged=["package.json"])

    def test_no_schema_leaves_the_file_keeps_ok_and_warns_with_the_remediation(self):
        before = pkg({"scripts": {"test": "bun test"}, "crucible": {"testScript": "test"}})
        self.write("package.json", before)
        axi = self.agents_ok()
        self.assertEqual(self.text("package.json"), before)
        self.assert_no_schema_declaration(axi)
        self.assert_one_naming(axi.get("warnings") or [], NO_SCHEMA_REMEDIATION)


class AgentsRustTest(_DeclarationSandbox):
    """§S3.7 (P16), §S4.2: an existing rust entry loses its refused fields, gains a missing
    framework and keeps the rest; another fault is warned; no entry is added."""

    def setUp(self):
        super().setUp()
        self.scaffold_project("rust")
        self.write(".config/nextest.toml", "[profile.ci]\n\n[profile.nightly]\nretries = 3\n")

    def test_existing_entries_are_upgraded_and_no_profile_gains_an_entry(self):
        before = (scaffold.CRUCIBLE_TOML_TEXT
                  + '\n[targets.default]\njunit = "flag"\nretries = 2\n'
                  + '\n[targets.ci]\nframework = "nextest"\n'
                  + 'stream = { codec = "nextest", path = "stderr" }\n')
        self.write("crucible.toml", before)
        self.with_schema()
        axi = self.agents_ok()
        self.assertEqual(self.text("crucible.toml"), before.replace(
            '[targets.default]\njunit = "flag"\nretries = 2\n',
            '[targets.default]\nretries = 2\nframework = "nextest"\n'))
        self.assert_one_naming(axi.get("warnings") or [], "targets.ci", "stream")
        self.assert_declaration(axi, written=["crucible.toml"])

    def test_a_crucible_toml_with_no_entry_gets_none(self):
        before = self.text("crucible.toml")
        self.with_schema()
        axi = self.agents_ok()
        self.assertEqual(self.text("crucible.toml"), before)
        self.assert_declaration(axi, unchanged=["crucible.toml"])


class AgentsRustSharedKeyTest(_DeclarationSandbox):
    """§S3.7 (P9, P16) / AC4: a key several sub-projects' nextest profiles share still loses its
    refused fields and gains a missing framework; only what differs once they are gone is kept,
    with a warning naming the sub-projects."""

    def setUp(self):
        super().setUp()
        self.scaffold_project("rust", repo_shape="monorepo:api,core")
        self.write("api/.config/nextest.toml", "[profile.ci]\nretries = 1\n")
        self.write("core/.config/nextest.toml", "[profile.ci]\nretries = 2\n")
        self.toml_before = self.text("crucible.toml")

    def test_a_shared_key_loses_its_refused_field_and_draws_no_warning(self):
        self.write("crucible.toml", self.toml_before + '\n[targets.ci]\njunit = "flag"\n')
        self.with_schema()
        axi = self.agents_ok()
        self.assertEqual(self.text("crucible.toml"),
                         self.toml_before + '\n[targets.ci]\nframework = "nextest"\n')
        self.assertEqual([w for w in axi.get("warnings") or [] if "targets.ci" in w], [])
        self.assert_declaration(axi, written=["crucible.toml"])

    def test_a_shared_key_keeps_what_else_differs_with_the_warning(self):
        self.write("crucible.toml",
                   self.toml_before + '\n[targets.ci]\njunit = "flag"\nretries = 2\n')
        self.with_schema()
        axi = self.agents_ok()
        self.assertEqual(self.text("crucible.toml"), self.toml_before
                         + '\n[targets.ci]\nretries = 2\nframework = "nextest"\n')
        self.assertEqual([w for w in axi.get("warnings") or [] if "targets.ci" in w],
                         ["crucible.toml: [targets.ci] differs from the entry the sub-projects "
                          "api, core share; it was kept"])
        self.assert_declaration(axi, written=["crucible.toml"])


# ===================================================================== §S6 migrate ====

#: A bun project's older declaration: its ``test`` script, a vitest run, named by
#: ``crucible.testScript``. Every reading of §S3.4 declares it and marks it the same way.
OLDER_VITEST_PACKAGE = pkg({"scripts": {"test": "vitest run"}, "crucible": {"testScript": "test"}})
#: §S3.1/§S3.2/§S3.4: the same package.json, its declaration brought up to shape.
DECLARED_VITEST_PACKAGE = pkg({"scripts": {"test": "vitest run"},
                               "crucible": {"targets": {"test": {**VITEST, "test": True}}}})
OLDER_BUN_PACKAGE = pkg({"scripts": {"test": "bun test"}, "crucible": {"testScript": "test"}})
DECLARED_BUN_PACKAGE = pkg({"scripts": {"test": "bun test"},
                            "crucible": {"targets": {"test": BUN_TEST_MARKED}}})
BUN_FILES = ("package.json", "vitest.config.ts")
#: §S3.7: a rust entry carrying the refused ``junit``, and the entry brought up to shape.
OLDER_RUST_ENTRY = '\n[targets.default]\njunit = "flag"\n'


class _MigrateBunCase(_DeclarationSandbox):
    """A bun project ``init`` scaffolded with no schema, then given an older declaration and a
    recognised ``vitest.config.ts``, and a schema: ``migrate`` would change both files."""

    def setUp(self):
        super().setUp()
        self.scaffold_project("bun")
        self.write("package.json", OLDER_VITEST_PACKAGE)
        self.write("vitest.config.ts", VITEST_CONFIG)
        self.with_schema()

    def bun_prompts(self, answers=None, **kwargs) -> _Prompts:
        return _Prompts(self, BUN_FILES, answers, **kwargs)

    def drop_agent_renders(self) -> list[str]:
        """Delete the rendered agent definitions, so ``migrate`` has files of its own to write
        before the step's (§S6.1); returns them."""
        renders = sorted(rel for rel in self.tree() if rel.startswith(".pi/agents/"))
        self.assertNotEqual(renders, [], "fixture: init rendered agent definitions")
        for rel in renders:
            (self.target / rel).unlink()
        return renders


class MigrateAsksBeforeTheFirstWriteTest(_MigrateBunCase):
    """§S6.1 (P10): the schema read, detection, validation, rendering and every question come
    before ``migrate``'s first write; the step's writes run after the ``.gitignore`` block and
    before the trust step."""

    def test_every_question_is_asked_while_the_project_is_still_unwritten(self):
        self.drop_agent_renders()
        before = self.tree()
        prompts = self.bun_prompts()
        self.migrate_ok(prompts=prompts)
        self.assertEqual(len(prompts.questions), 2, f"§S6.2: {prompts.calls!r}")
        for question in prompts.questions:
            self.assertEqual(question["tree"], before,
                             f"§S6.1: nothing is written before {question['prompt']!r}")
        self.assertEqual(self.text("package.json"), DECLARED_VITEST_PACKAGE)

    def test_an_interrupt_at_the_first_question_leaves_every_file_unwritten(self):
        self.drop_agent_renders()
        before = self.tree()
        prompts = self.bun_prompts(interrupt=True)
        with contextlib.suppress(KeyboardInterrupt):
            self.migrate(prompts=prompts)
        self.assertEqual(len(prompts.questions), 1, f"§S6.2: asked; {prompts.calls!r}")
        self.assertEqual(self.tree(), before, "§S6.1: an interrupt leaves the files unwritten")

    def test_the_steps_writes_follow_the_gitignore_block_and_precede_the_trust_step(self):
        real_gitignore, real_trust = scaffold.apply_gitignore_block, scaffold._pi_trust_fields
        seen: dict = {}

        def gitignore(*args, **kwargs):
            result = real_gitignore(*args, **kwargs)
            seen["after the .gitignore block"] = self.text("package.json")
            return result

        def trust(*args, **kwargs):
            seen["at the trust step"] = self.text("package.json")
            return real_trust(*args, **kwargs)

        with (mock.patch.object(scaffold, "apply_gitignore_block", side_effect=gitignore),
              mock.patch.object(scaffold, "_pi_trust_fields", side_effect=trust)):
            self.migrate_ok("--yes")
        self.assertEqual(seen, {"after the .gitignore block": OLDER_VITEST_PACKAGE,
                                "at the trust step": DECLARED_VITEST_PACKAGE},
                         "§S6.1: the step writes after the .gitignore block, before the trust step")


class MigrateInteractiveTest(_MigrateBunCase):
    """§S6.2 / AC7: interactive, ``migrate`` asks once per file the step would change, showing
    the declaration it adds, changes or removes; a "no" leaves that file and records a
    follow-up naming it."""

    def test_one_question_per_file_showing_its_declaration_then_both_are_written(self):
        prompts = self.bun_prompts()
        axi = self.migrate_ok(prompts=prompts)
        self.assertEqual(sorted(q["file"] for q in prompts.questions), sorted(BUN_FILES),
                         f"§S6.2: one question per file, each naming it; {prompts.calls!r}")
        shown = {q["file"]: q["window"] for q in prompts.questions}
        for part in ("testScript", BUN_STREAM_CODEC):
            self.assertIn(part, shown["package.json"],
                          "§S6.2: package.json's question shows what it removes and adds")
        self.assertIn("vitest-crucible.ts", shown["vitest.config.ts"],
                      "§S6.2: vitest.config.ts's question shows the reporter it adds")
        self.assertEqual((self.text("package.json"), self.text("vitest.config.ts")),
                         (DECLARED_VITEST_PACKAGE, VITEST_CONFIG_WIRED))
        self.assert_declaration(axi, written=BUN_FILES)

    def test_a_no_leaves_that_file_and_records_a_followup_naming_it(self):
        prompts = self.bun_prompts({"vitest.config.ts": False})
        axi = self.migrate_ok(prompts=prompts)
        self.assertEqual(len(prompts.questions), 2, f"§S6.2: {prompts.calls!r}")
        self.assertEqual((self.text("package.json"), self.text("vitest.config.ts")),
                         (DECLARED_VITEST_PACKAGE, VITEST_CONFIG))
        followups = self.assert_declaration(axi, written=["package.json"],
                                            unchanged=["vitest.config.ts"], followups=1)
        self.assert_one_naming(followups, "vitest.config.ts")

    def test_a_package_json_already_in_shape_draws_no_question(self):
        (self.target / "vitest.config.ts").unlink()
        self.write("package.json", DECLARED_BUN_PACKAGE)
        prompts = self.bun_prompts()
        axi = self.migrate_ok(prompts=prompts)
        self.assertEqual(prompts.interactive_calls(), [], "§S6.2: nothing to change, no question")
        self.assertEqual(self.text("package.json"), DECLARED_BUN_PACKAGE)
        self.assert_declaration(axi, unchanged=["package.json"])


class MigrateRustInteractiveTest(_DeclarationSandbox):
    """§S6.2 for rust's ``crucible.toml``: one question; yes brings the entry up to shape
    (§S3.7), no leaves the file and records a follow-up naming it."""

    def setUp(self):
        super().setUp()
        self.scaffold_project("rust")
        self.before = self.text("crucible.toml") + OLDER_RUST_ENTRY
        self.write("crucible.toml", self.before)
        self.with_schema()

    def test_yes_brings_the_entry_up_to_shape(self):
        prompts = _Prompts(self, ("crucible.toml",))
        axi = self.migrate_ok(prompts=prompts)
        self.assertEqual([q["file"] for q in prompts.questions], ["crucible.toml"])
        self.assertEqual(self.text("crucible.toml"),
                         self.before.replace(OLDER_RUST_ENTRY, TARGETS_DEFAULT))
        self.assert_declaration(axi, written=["crucible.toml"])

    def test_no_leaves_the_file_and_records_a_followup_naming_it(self):
        prompts = _Prompts(self, ("crucible.toml",), {"crucible.toml": False})
        axi = self.migrate_ok(prompts=prompts)
        self.assertEqual([q["file"] for q in prompts.questions], ["crucible.toml"])
        self.assertEqual(self.text("crucible.toml"), self.before)
        followups = self.assert_declaration(axi, unchanged=["crucible.toml"], followups=1)
        self.assert_one_naming(followups, "crucible.toml")


class MigrateYesAndDryRunTest(_MigrateBunCase):
    """§S6.3 / AC7: ``--yes`` writes without asking; ``--dry-run`` writes nothing and lists the
    files it would write."""

    def test_yes_writes_both_files_without_a_question(self):
        axi = self.migrate_ok("--yes")
        self.assertEqual(self.prompts.interactive_calls(), [], "§S6.3: --yes never asks")
        self.assertEqual((self.text("package.json"), self.text("vitest.config.ts")),
                         (DECLARED_VITEST_PACKAGE, VITEST_CONFIG_WIRED))
        self.assert_declaration(axi, written=BUN_FILES)

    def test_dry_run_writes_nothing_and_lists_the_planned_files(self):
        before = self.tree()
        axi = self.migrate_ok("--dry-run")
        self.assertEqual(self.prompts.interactive_calls(), [], "§S6.3: --dry-run never asks")
        self.assertEqual(self.tree(), before, "§S6.3: --dry-run writes nothing")
        self.assert_declaration(axi, written=BUN_FILES)


class MigrateCreatesNoFilesTest(_DeclarationSandbox):
    """§S6.4 (P15) / AC7: ``migrate`` creates no ``package.json`` and no ``crucible.toml``;
    each missing one gets a follow-up naming it."""

    def test_a_bun_project_without_package_json_gets_none_and_a_followup(self):
        self.scaffold_project("bun")
        self.assertFalse((self.target / "package.json").exists(), "fixture: no package.json")
        self.with_schema()
        axi = self.migrate_ok("--yes")
        self.assertFalse((self.target / "package.json").exists(), "§S6.4: none created")
        followups = self.assert_declaration(axi, followups=1)
        self.assert_one_naming(followups, "package.json")

    def test_a_rust_project_without_crucible_toml_gets_none_and_a_followup(self):
        self.scaffold_project("rust")
        (self.target / "crucible.toml").unlink()
        self.with_schema()
        axi = self.migrate_ok("--yes")
        self.assertFalse((self.target / "crucible.toml").exists(), "§S6.4: none created")
        self.assertEqual(self.assert_declaration(axi, followups=1), [
            "crucible.toml is missing, and this step creates none, so this declaration was not "
            "written; add the file by hand, holding:\n" + TARGETS_DEFAULT.lstrip("\n")])


class MigrateWriteErrorTest(_MigrateBunCase):
    """§S6.5: an I/O error in the step's writes exits 3, as ``migrate``'s other write errors
    do, and the envelope's ``declaration`` lists exactly the files already written."""

    def test_a_failed_write_exits_3_listing_the_files_already_written(self):
        real_replace = os.replace

        def replace(src, dst, *args, **kwargs):
            if str(dst).endswith("vitest.config.ts"):
                raise PermissionError(13, "Permission denied", str(dst))
            return real_replace(src, dst, *args, **kwargs)

        with mock.patch("os.replace", side_effect=replace):
            rc, axi, err = self.migrate("--yes")
        self.assertEqual((rc, axi.get("ok")), (3, False), f"§S6.5: exit 3; {axi!r} {err}")
        self.assertEqual(self.text("vitest.config.ts"), VITEST_CONFIG)
        package = self.text("package.json")
        self.assertIn(package, (OLDER_VITEST_PACKAGE, DECLARED_VITEST_PACKAGE))
        already = ["package.json"] if package == DECLARED_VITEST_PACKAGE else []
        self.assertEqual(sorted(self.declaration(axi).get("written") or []), already,
                         "§S6.5: declaration lists the files already written")


class MigrateEnvelopeTest(_DeclarationSandbox):
    """§S7 / §S1.8 / AC1, AC8 for ``migrate``: a python project carries ``declaration`` too
    (CR-MDB-112 §S3.4); with no schema, no declaration written, ``ok`` kept and the remediation
    warned."""

    def test_a_python_project_carries_the_declaration_key_with_a_schema(self):
        self.scaffold_project("python")
        self.with_schema()
        axi = self.migrate_ok("--yes")
        self.assert_declaration(axi, unchanged=["crucible.toml"])

    def test_no_schema_leaves_the_file_keeps_ok_and_warns_with_the_remediation(self):
        self.scaffold_project("bun")
        self.write("package.json", OLDER_BUN_PACKAGE)
        axi = self.migrate_ok("--yes")
        self.assertEqual(self.text("package.json"), OLDER_BUN_PACKAGE)
        self.assert_no_schema_declaration(axi)
        self.assert_one_naming(axi.get("warnings") or [], NO_SCHEMA_REMEDIATION)


# ============================================================ §S3.5 sub-projects ====

class SubProjectPackagesTest(_DeclarationSandbox):
    """§S3.5 for ``agents`` and ``migrate`` in a monorepo: each acts on every sub-project's
    ``package.json`` (a sub-project being a directory holding a sub-project ``.env``, as
    ``migrate`` finds them); an existing declaration there is brought up to shape, and with
    more than one ``package.json`` one warning names them and no ``[bun] package_dir`` is
    written."""

    def setUp(self):
        super().setUp()
        self.scaffold_project("bun", repo_shape="monorepo:web,api")
        self.assertEqual(scaffold._sub_project_envs(self.target), ["api/.env", "web/.env"],
                         "fixture: two sub-projects")
        self.toml_before = self.text("crucible.toml")

    def assert_both_sub_projects_brought_up_to_shape(self, axi: dict) -> None:
        self.assertEqual((self.text("web/package.json"), self.text("api/package.json")),
                         (DECLARED_BUN_PACKAGE, DECLARED_BUN_PACKAGE))
        self.assert_one_naming(axi.get("warnings") or [], "web/package.json", "api/package.json")
        self.assertEqual(self.text("crucible.toml"), self.toml_before,
                         "§S3.5: several package.json files, no [bun] package_dir")
        self.assert_declaration(axi, written=["api/package.json", "web/package.json"])

    def plant_older_declarations(self) -> None:
        self.write("web/package.json", OLDER_BUN_PACKAGE)
        self.write("api/package.json", OLDER_BUN_PACKAGE)
        self.with_schema()

    def test_agents_brings_each_sub_projects_declaration_up_to_shape(self):
        self.plant_older_declarations()
        self.assert_both_sub_projects_brought_up_to_shape(self.agents_ok())

    def test_migrate_brings_each_sub_projects_declaration_up_to_shape(self):
        self.plant_older_declarations()
        self.assert_both_sub_projects_brought_up_to_shape(self.migrate_ok("--yes"))

    def test_agents_reads_a_sub_projects_package_json_and_adds_no_entry(self):
        before = pkg({"scripts": {"test": "bun test"}})
        self.write("web/package.json", before)
        self.with_schema()
        axi = self.agents_ok()
        self.assertEqual(self.text("web/package.json"), before)
        found = self.declaration(axi)
        self.assertIn("web/package.json", found.get("unchanged") or [],
                      f"§S3.5/§S7: the sub-project's package.json was read; {found!r}")
        self.assertNotIn("web/package.json", found.get("written") or [])


# ============================================== CR-MDB-110 the arduino declaration (§S3–§S5) ====

#: The schema's arduino entry (CR-MDB-110 §S2.5), as :func:`declaration_schema_fixture` models it.
ARDUINO = {"framework": "arduino-native", "stream": STREAM}
#: That entry's fields as the writer renders them inside its ``[targets."<key>"]`` table.
ARDUINO_FIELDS = ('framework = "arduino-native"\n'
                  'stream = { codec = "crucible-events", path = "env:CRUCIBLE_STREAM" }\n')
NATIVE_KEY = "tests/native/junit"
NATIVE_HEADER = f'[targets."{NATIVE_KEY}"]'
#: The table the step appends for ``tests/native/junit`` (§S2.1, §S2.5).
NATIVE_TABLE = "\n" + NATIVE_HEADER + "\n" + ARDUINO_FIELDS
#: A test place's ``Makefile`` with a ``junit`` rule whose binary is handed the stream file (R1).
STREAM_MAKEFILE = 'junit:\n\t./build/host_tests --events "$(CRUCIBLE_STREAM)"\n'
#: The same rule, its Makefile not mentioning the stream (R1's follow-up, no new entry).
PLAIN_MAKEFILE = "junit:\n\t./build/host_tests\n"
#: §S3.2 / AC5: an older arduino entry the client refuses today — a refused field, a wrong
#: framework and no stream.
OLDER_ARDUINO_ENTRY = f'\n{NATIVE_HEADER}\njunit = "flag"\nframework = "x"\n'
#: A sub-project firmware's own ``crucible.toml`` before the step (R3).
FIRMWARE_TOML = "# the firmware's own client settings\n"
FIRMWARE_FILE = "fw/crucible.toml"
#: The root ``.env`` key naming the firmware directory (§S1.1).
FIRMWARE_DIR_KEY = "ARDUINO_CRUCIBLE_PROJECT_DIR"
#: §S3.4 / AC7: the one warning for a ``crucible.toml`` that does not parse, naming it.
UNPARSED_WARNING = "{file} does not parse, so the test declaration was not written to it"
#: §S5 (R2): the stream rule, as the rendered arduino stack text states it — from its subject on,
#: so the render may open it with ``When`` or after a label. Compared with whitespace collapsed,
#: so a wrapped line still reads as the one sentence.
STREAM_RULE = (
    "`CRUCIBLE_STREAM` is set, the Makefile's test binaries write one `test-end` line per test "
    "to that file, written and flushed as the test ends, with no `run-start` or `run-end` line; "
    "when it is unset they write nothing; and a target is declared in `crucible.toml` only once "
    "its Makefile does this.")
ARDUINO_ROLES = ("red", "green", "verify", "fix")


class _ArduinoCase(_DeclarationSandbox):
    """The arduino declaration through the verbs (CR-MDB-110 §S3): the firmware directory the
    root ``.env`` names, its test places' Makefiles and its own ``crucible.toml``."""

    def set_firmware_dir(self, value: str) -> None:
        """The root ``.env``'s ``ARDUINO_CRUCIBLE_PROJECT_DIR`` set to ``value``, any earlier
        line for it replaced (§S1.1)."""
        path = self.target / ".env"
        lines = (path.read_text(encoding="utf-8").splitlines() if path.is_file() else [])
        kept = [line for line in lines if not line.startswith(f"{FIRMWARE_DIR_KEY}=")]
        path.write_text("\n".join(kept + [f"{FIRMWARE_DIR_KEY}={value}"]) + "\n",
                        encoding="utf-8")

    def sub_project_firmware(self) -> None:
        """A monorepo whose sub-project ``fw`` is the firmware: ``init`` scaffolded it with no
        schema, the root ``.env`` names ``fw``, ``fw/tests/native/Makefile`` writes the stream;
        then the schema. ``fw/crucible.toml`` is missing, as ``init`` leaves it."""
        self.scaffold_project("arduino", repo_shape="monorepo:fw")
        self.assertTrue((self.target / "fw" / ".env").is_file(), "fixture: fw is a sub-project")
        self.assertFalse((self.target / FIRMWARE_FILE).exists(), "fixture: no fw/crucible.toml")
        self.set_firmware_dir("fw")
        self.write("fw/tests/native/Makefile", STREAM_MAKEFILE)
        self.with_schema()

    def targets(self, rel: str) -> dict:
        return tomllib.loads(self.text(rel)).get("targets", {})

    def assert_stream_followup(self, followups: list[str], key: str) -> None:
        """R1's follow-up for ``key``: exactly one names its entry, the stream and the verb."""
        self.assert_one_naming(followups, f'[targets."{key}"]', "CRUCIBLE_STREAM", "test-end",
                               "modelb-axi migrate")

    def assert_missing_file_followup(self, followups: list[str]) -> None:
        """§S3.1 / AC6: the missing firmware file's follow-up holds the entry as TOML, names
        the file and ``modelb-axi migrate``."""
        self.assert_one_naming(followups, FIRMWARE_FILE, NATIVE_HEADER + "\n" + ARDUINO_FIELDS,
                               "modelb-axi migrate")


class ArduinoFirmwareDirectoryVerbsTest(_ArduinoCase):
    """§S1, §S3.1–§S3.3 / AC1: each verb reads ``ARDUINO_CRUCIBLE_PROJECT_DIR`` from the root
    ``.env``, declares into that directory's ``crucible.toml`` with keys relative to it, and
    uses the root when it is unset; ``init`` reads the target's ``.env`` as it was before
    ``init`` writes it."""

    def test_init_reads_the_targets_env_as_it_was_and_declares_into_the_firmwares_file(self):
        self.write(".env", f"{FIRMWARE_DIR_KEY}=fw\n")
        # MIGRATED at CR-MDB-123 (§S2): fw/.env held PROJECT_ACRONYM=FW, a key init does not
        # carry over, so init now refuses the sub-project's .env; the firmware directory still
        # holds a .env, now one holding only a carried key.
        self.write("fw/.env", _FIRMWARE_ENV)
        self.write(FIRMWARE_FILE, FIRMWARE_TOML)
        self.write("fw/tests/native/Makefile", STREAM_MAKEFILE)
        self.with_schema()
        axi = self.init_ok("arduino", repo_shape="monorepo:fw")
        self.assertEqual(self.text(FIRMWARE_FILE), FIRMWARE_TOML + NATIVE_TABLE)
        self.assertEqual(self.text("crucible.toml"), scaffold.CRUCIBLE_TOML_TEXT,
                         "§S1.1: the root is not the firmware directory, so no entry there")
        self.assert_declaration(axi, written=[FIRMWARE_FILE])

    def test_init_keeps_the_firmware_directory_in_the_env_it_rewrites_for_a_later_migrate(self):
        # MIGRATED at CR-MDB-123 (§S2): the root .env held PROJECT_ACRONYM=OLD too, a key init
        # does not carry over, so init now refuses it; the .env holds the carried key alone.
        self.write(".env", f"{FIRMWARE_DIR_KEY}=fw\n")
        # MIGRATED at CR-MDB-123 (§S2): fw/.env held PROJECT_ACRONYM=FW, which init now refuses
        # in a sub-project's .env; it holds only a carried key.
        self.write("fw/.env", _FIRMWARE_ENV)
        self.write("fw/tests/native/Makefile", STREAM_MAKEFILE)
        self.with_schema()
        self.init_ok("arduino", repo_shape="monorepo:fw")
        lines = self.text(".env").splitlines()
        self.assertEqual([line for line in lines if FIRMWARE_DIR_KEY in line],
                         [f"{FIRMWARE_DIR_KEY}=fw"], lines)
        self.assertIn("PROJECT_ACRONYM=DCL", lines, "the registry is rewritten as before")
        self.write(FIRMWARE_FILE, FIRMWARE_TOML)
        axi = self.migrate_ok("--yes")
        self.assertEqual(self.text(FIRMWARE_FILE), FIRMWARE_TOML + NATIVE_TABLE)
        self.assert_declaration(axi, written=[FIRMWARE_FILE])

    def test_init_adds_no_firmware_directory_to_an_env_that_held_none_or_an_empty_one(self):
        # MIGRATED at CR-MDB-123 (§S2): the .env that held none held PROJECT_ACRONYM=OLD, which
        # init now refuses; it holds another carried key instead.
        for before in (f"CRUCIBLE_PROJECT_KEY={_HELD_PROJECT_KEY}\n", f"{FIRMWARE_DIR_KEY}=\n"):
            with self.subTest(before=before):
                shutil.rmtree(self.target, ignore_errors=True)
                self.write(".env", before)
                self.init_ok("arduino")
                self.assertNotIn(FIRMWARE_DIR_KEY, self.text(".env"))

    def test_init_on_a_target_with_no_env_declares_into_the_roots_file(self):
        self.write("tests/native/Makefile", STREAM_MAKEFILE)
        self.with_schema()
        axi = self.init_ok("arduino")
        self.assertEqual(self.text("crucible.toml"), scaffold.CRUCIBLE_TOML_TEXT + NATIVE_TABLE)
        self.assert_declaration(axi, written=["crucible.toml"])

    def test_agents_upgrades_the_entry_in_the_firmware_directory_the_root_env_names(self):
        self.sub_project_firmware()
        self.write(FIRMWARE_FILE, FIRMWARE_TOML + OLDER_ARDUINO_ENTRY)
        root_before = self.text("crucible.toml") + OLDER_ARDUINO_ENTRY
        self.write("crucible.toml", root_before)
        self.write("tests/native/Makefile", STREAM_MAKEFILE)
        axi = self.agents_ok()
        self.assertEqual(self.targets(FIRMWARE_FILE), {NATIVE_KEY: ARDUINO})
        self.assertTrue(self.text(FIRMWARE_FILE).startswith(FIRMWARE_TOML), self.text(FIRMWARE_FILE))
        self.assertEqual(self.text("crucible.toml"), root_before,
                         "§S1.1: the root's file is not the firmware's, so it is left")
        self.assert_declaration(axi, written=[FIRMWARE_FILE])

    def test_migrate_adds_the_entry_to_the_firmware_directory_the_root_env_names(self):
        self.sub_project_firmware()
        self.write(FIRMWARE_FILE, FIRMWARE_TOML)
        root_before = self.text("crucible.toml")
        self.write("tests/native/Makefile", STREAM_MAKEFILE)
        axi = self.migrate_ok("--yes")
        self.assertEqual(self.text(FIRMWARE_FILE), FIRMWARE_TOML + NATIVE_TABLE)
        self.assertEqual(self.text("crucible.toml"), root_before)
        self.assert_declaration(axi, written=[FIRMWARE_FILE])

    def test_a_trailing_slash_names_the_same_firmware_file(self):
        self.sub_project_firmware()
        self.set_firmware_dir("fw/")
        self.write(FIRMWARE_FILE, FIRMWARE_TOML)
        axi = self.migrate_ok("--yes")
        self.assertEqual(self.text(FIRMWARE_FILE), FIRMWARE_TOML + NATIVE_TABLE)
        self.assert_declaration(axi, written=[FIRMWARE_FILE])

    def test_a_value_naming_no_usable_directory_gives_one_followup_and_declares_nothing(self):
        self.scaffold_project("arduino")
        root_before = self.text("crucible.toml") + OLDER_ARDUINO_ENTRY
        self.write("crucible.toml", root_before)
        self.write("tests/native/Makefile", STREAM_MAKEFILE)
        self.write("afile", "not a directory\n")
        (self.target / "noenv").mkdir()
        self.write("inside/.env", "PROJECT_ACRONYM=FW\n")
        outside = self.root / "fw"
        outside.mkdir()
        (outside / ".env").write_text("PROJECT_ACRONYM=FW\n", encoding="utf-8")
        self.with_schema()
        for value in ("missing", "afile", "../fw", str(self.target / "inside"), "noenv"):
            with self.subTest(value=value):
                self.set_firmware_dir(value)
                axi = self.agents_ok()
                found = self.declaration(axi)
                self.assertEqual(len(found["followups"]), 1, found)
                self.assertIn(value, found["followups"][0])
                self.assertEqual(found["written"], [], found)
                self.assertEqual(self.text("crucible.toml"), root_before,
                                 "§S1.2: nothing arduino is declared, the root's entry included")


class ArduinoInitDetectionTest(_ArduinoCase):
    """§S2–§S3.1, §S3.4 / AC2–AC4, AC7 through ``init`` with the firmware at the root: a
    Makefile without the stream adds nothing and gives R1's follow-up; ``--dry-run`` writes
    nothing and lists the file; a schema gap or an unreadable Makefile warns and keeps ``ok``."""

    def test_every_detected_key_is_declared(self):
        self.write("tests/native/Makefile",
                   STREAM_MAKEFILE + 'junit-module:\n\t./build/host_tests "$(CRUCIBLE_STREAM)"\n'
                   + "junit-regression:\n\t./build/host_tests\n")
        self.write("tests/hil/Makefile", STREAM_MAKEFILE)
        self.with_schema()
        axi = self.init_ok("arduino")
        self.assertEqual(self.targets("crucible.toml"), {
            NATIVE_KEY: ARDUINO, "tests/native/junit-module": ARDUINO,
            "tests/hil/junit": ARDUINO})
        self.assert_declaration(axi, written=["crucible.toml"])

    def test_a_makefile_without_the_stream_adds_no_entry_and_gives_the_followup(self):
        self.write("tests/native/Makefile", PLAIN_MAKEFILE)
        self.with_schema()
        axi = self.init_ok("arduino")
        self.assertEqual(self.text("crucible.toml"), scaffold.CRUCIBLE_TOML_TEXT)
        followups = self.assert_declaration(axi, unchanged=["crucible.toml"], followups=1)
        self.assert_stream_followup(followups, NATIVE_KEY)

    def test_dry_run_writes_no_crucible_toml_and_lists_it(self):
        self.write("tests/native/Makefile", STREAM_MAKEFILE)
        self.with_schema()
        axi = self.init_ok("arduino", dry_run=True)
        self.assertFalse((self.target / "crucible.toml").exists())
        self.assert_declaration(axi, written=["crucible.toml"])

    def test_a_schema_with_no_arduino_part_warns_keeps_ok_and_declares_nothing(self):
        self.write("tests/native/Makefile", STREAM_MAKEFILE)
        schema = declaration_schema_fixture()
        del schema["stacks"]["arduino"]
        write_declaration_manifest(self.home, schema)
        axi = self.init_ok("arduino")
        self.assertEqual(self.text("crucible.toml"), scaffold.CRUCIBLE_TOML_TEXT)
        self.assertEqual(self.declaration(axi)["written"], [])
        self.assert_one_naming(axi.get("warnings") or [], "arduino", "schema")

    def test_an_unreadable_makefile_warns_naming_it_and_keeps_ok(self):
        (self.target / "tests" / "native").mkdir(parents=True)
        (self.target / "tests" / "native" / "Makefile").write_bytes(
            b"junit:\n\t./build/host_tests \xff\xfe $(CRUCIBLE_STREAM)\n")
        self.write("tests/hil/Makefile", STREAM_MAKEFILE)
        self.with_schema()
        axi = self.init_ok("arduino")
        self.assertEqual(self.targets("crucible.toml"), {"tests/hil/junit": ARDUINO})
        self.assert_one_naming(axi.get("warnings") or [], "tests/native/Makefile")
        self.assert_declaration(axi, written=["crucible.toml"])


class ArduinoAgentsUpgradeTest(_ArduinoCase):
    """§S2.6, §S3.2 (R4) / AC5 through ``agents``, the firmware at the root: an older entry is
    brought to exactly the schema's entry whatever its Makefile, with R1's follow-up when the
    Makefile lacks the stream; an entry already right, and another stack's, are left byte for
    byte; no entry is added; an entry the writer cannot edit in place leaves the file unwritten;
    beside rust, each stack keeps its own entries in the one file."""

    def setUp(self):
        super().setUp()
        self.scaffold_project("arduino")
        self.base = self.text("crucible.toml")

    def test_an_older_entry_becomes_exactly_the_schemas_entry(self):
        self.write("tests/native/Makefile", STREAM_MAKEFILE)
        self.write("crucible.toml", self.base + OLDER_ARDUINO_ENTRY)
        self.with_schema()
        axi = self.agents_ok()
        self.assertEqual(self.targets("crucible.toml"), {NATIVE_KEY: ARDUINO})
        self.assertTrue(self.text("crucible.toml").startswith(self.base))
        self.assert_declaration(axi, written=["crucible.toml"])

    def test_an_older_entry_is_upgraded_without_the_stream_and_gets_the_followup(self):
        self.write("tests/native/Makefile", PLAIN_MAKEFILE)
        self.write("crucible.toml", self.base + OLDER_ARDUINO_ENTRY)
        self.with_schema()
        axi = self.agents_ok()
        self.assertEqual(self.targets("crucible.toml"), {NATIVE_KEY: ARDUINO})
        followups = self.assert_declaration(axi, written=["crucible.toml"], followups=1)
        self.assert_stream_followup(followups, NATIVE_KEY)

    def test_an_older_entry_whose_place_has_no_makefile_gets_the_followup_naming_it_missing(self):
        self.write("crucible.toml", self.base + OLDER_ARDUINO_ENTRY)
        self.with_schema()
        axi = self.agents_ok()
        self.assertEqual(self.targets("crucible.toml"), {NATIVE_KEY: ARDUINO})
        followups = self.assert_declaration(axi, written=["crucible.toml"], followups=1)
        self.assert_stream_followup(followups, NATIVE_KEY)
        self.assertTrue(followups[0].startswith(
            f"tests/native/Makefile is missing, so the entry {NATIVE_HEADER} is not declared as "
            f"a stream it writes; "), followups)

    def test_an_entry_already_right_is_left_byte_for_byte(self):
        self.write("tests/native/Makefile", STREAM_MAKEFILE)
        before = self.base + NATIVE_TABLE
        self.write("crucible.toml", before)
        self.with_schema()
        axi = self.agents_ok()
        self.assertEqual(self.text("crucible.toml"), before)
        self.assert_declaration(axi, unchanged=["crucible.toml"])

    def test_an_entry_naming_another_stacks_framework_is_left(self):
        self.write("tests/native/Makefile", STREAM_MAKEFILE)
        before = self.base + f'\n{NATIVE_HEADER}\nframework = "nextest"\njunit = "flag"\n'
        self.write("crucible.toml", before)
        self.with_schema()
        axi = self.agents_ok()
        self.assertEqual(self.text("crucible.toml"), before)
        self.assert_declaration(axi, unchanged=["crucible.toml"])

    def test_a_detected_key_with_no_entry_gets_none(self):
        self.write("tests/native/Makefile", STREAM_MAKEFILE)
        self.with_schema()
        axi = self.agents_ok()
        self.assertEqual(self.text("crucible.toml"), self.base)
        self.assert_declaration(axi, unchanged=["crucible.toml"])

    def test_a_crucible_toml_that_does_not_parse_is_warned_once_and_left(self):
        self.write("tests/native/Makefile", STREAM_MAKEFILE)
        broken = "[targets\nframework = \n"
        self.write("crucible.toml", broken)
        self.with_schema()
        axi = self.agents_ok()
        self.assertEqual(self.text("crucible.toml"), broken)
        self.assert_declaration(axi, unchanged=["crucible.toml"])
        self.assertEqual([w for w in axi.get("warnings") or [] if "does not parse" in w],
                         [UNPARSED_WARNING.format(file="crucible.toml")])

    def test_an_entry_with_a_stream_sub_table_leaves_the_file_unwritten(self):
        self.write("tests/native/Makefile", STREAM_MAKEFILE)
        self.write("tests/hil/Makefile", STREAM_MAKEFILE)
        before = (self.base + '\n[targets."tests/hil/junit"]\njunit = "flag"\n'
                  + f'\n{NATIVE_HEADER}\nframework = "arduino-native"\n'
                  + '\n[targets."tests/native/junit".stream]\ncodec = "junit-xml"\n'
                  + 'path = "env:CRUCIBLE_STREAM"\n')
        self.write("crucible.toml", before)
        self.with_schema()
        axi = self.agents_ok()
        self.assertEqual(self.text("crucible.toml"), before, "§S3.4: the whole file is unwritten")
        found = self.declaration(axi)
        self.assertEqual(found["written"], [], found)
        self.assert_one_naming(found["followups"], NATIVE_HEADER)


class ArduinoBesideRustAgentsTest(_ArduinoCase):
    """§S2.6 / AC5 through ``agents``, stacks ``rust,arduino``. With the firmware at the root, a
    place key with no framework becomes arduino's entry, a profile key with none rust's, and an
    existing rust entry is unchanged (a regression pin: cycle 405's step already does this when
    the verb passes it both stacks). With the firmware in ``fw``, the root's place key stays
    rust's and ``fw/crucible.toml``'s entry becomes arduino's."""

    def test_with_the_firmware_in_a_sub_project_each_stack_upgrades_its_own_file(self):
        self.scaffold_project("rust,arduino", repo_shape="monorepo:fw")
        self.set_firmware_dir("fw")
        base = self.text("crucible.toml")
        self.write("tests/native/Makefile", STREAM_MAKEFILE)
        self.write("fw/tests/native/Makefile", STREAM_MAKEFILE)
        self.write("crucible.toml", base + f'\n{NATIVE_HEADER}\njunit = "flag"\n')
        self.write(FIRMWARE_FILE, FIRMWARE_TOML + OLDER_ARDUINO_ENTRY)
        self.with_schema()
        axi = self.agents_ok()
        self.assertEqual(self.text("crucible.toml"),
                         base + f'\n{NATIVE_HEADER}\nframework = "nextest"\n')
        self.assertEqual(self.targets(FIRMWARE_FILE), {NATIVE_KEY: ARDUINO})
        self.assert_declaration(axi, written=["crucible.toml", FIRMWARE_FILE])

    def test_each_stack_upgrades_its_own_entries_in_the_one_file(self):
        self.scaffold_project("rust,arduino")
        base = self.text("crucible.toml")
        self.write("tests/native/Makefile", STREAM_MAKEFILE)
        self.write("crucible.toml", base + TARGETS_DEFAULT
                   + f'\n{NATIVE_HEADER}\njunit = "flag"\n' + '\n[targets.ci]\njunit = "flag"\n')
        self.with_schema()
        axi = self.agents_ok()
        self.assertEqual(self.text("crucible.toml"),
                         base + TARGETS_DEFAULT + NATIVE_TABLE
                         + '\n[targets.ci]\nframework = "nextest"\n')
        self.assert_declaration(axi, written=["crucible.toml"])


class ArduinoSubProjectFileTest(_ArduinoCase):
    """R3, §S3.1, §S3.3–§S3.5 / AC6–AC8 with the firmware in the sub-project ``fw``: a missing
    ``fw/crucible.toml`` is created by no verb and gets a follow-up holding the entries; an
    existing one is edited only after ``migrate``'s question (or ``--yes``); ``--dry-run``,
    a refusal and an unreadable file leave it; the envelope names it ``fw/crucible.toml``."""

    def test_init_creates_no_missing_firmware_file_and_gives_the_entries_as_toml(self):
        self.write(".env", f"{FIRMWARE_DIR_KEY}=fw\n")
        # MIGRATED at CR-MDB-123 (§S2): fw/.env held PROJECT_ACRONYM=FW, which init now refuses
        # in a sub-project's .env; it holds only a carried key.
        self.write("fw/.env", _FIRMWARE_ENV)
        self.write("fw/tests/native/Makefile", STREAM_MAKEFILE)
        self.with_schema()
        axi = self.init_ok("arduino", repo_shape="monorepo:fw")
        self.assertFalse((self.target / FIRMWARE_FILE).exists(), "§S3.1: init creates none")
        self.assert_missing_file_followup(self.assert_declaration(axi, followups=1))

    def test_migrate_creates_no_missing_firmware_file_and_gives_the_entries_as_toml(self):
        self.sub_project_firmware()
        axi = self.migrate_ok("--yes")
        self.assertFalse((self.target / FIRMWARE_FILE).exists(), "§S3.3: migrate creates none")
        self.assert_missing_file_followup(self.assert_declaration(axi, followups=1))

    def test_migrate_asks_before_editing_the_firmware_file_and_a_yes_writes_it(self):
        self.sub_project_firmware()
        self.write(FIRMWARE_FILE, FIRMWARE_TOML)
        prompts = _Prompts(self, (FIRMWARE_FILE,))
        axi = self.migrate_ok(prompts=prompts)
        self.assertEqual([q["file"] for q in prompts.questions], [FIRMWARE_FILE])
        self.assertEqual(prompts.questions[0]["tree"][FIRMWARE_FILE], FIRMWARE_TOML.encode(),
                         "§S3.4: the question comes before the write")
        self.assertEqual(self.text(FIRMWARE_FILE), FIRMWARE_TOML + NATIVE_TABLE)
        self.assert_declaration(axi, written=[FIRMWARE_FILE])

    def test_a_no_leaves_the_firmware_file_and_lists_it_unchanged(self):
        self.sub_project_firmware()
        self.write(FIRMWARE_FILE, FIRMWARE_TOML)
        prompts = _Prompts(self, (FIRMWARE_FILE,), {FIRMWARE_FILE: False})
        axi = self.migrate_ok(prompts=prompts)
        self.assertEqual([q["file"] for q in prompts.questions], [FIRMWARE_FILE])
        self.assertEqual(self.text(FIRMWARE_FILE), FIRMWARE_TOML)
        followups = self.assert_declaration(axi, unchanged=[FIRMWARE_FILE], followups=1)
        self.assert_one_naming(followups, FIRMWARE_FILE)

    def test_yes_writes_the_firmware_file_unasked(self):
        self.sub_project_firmware()
        self.write(FIRMWARE_FILE, FIRMWARE_TOML)
        axi = self.migrate_ok("--yes")
        self.assertEqual(self.prompts.interactive_calls(), [], "§S3.3: --yes never asks")
        self.assertEqual(self.text(FIRMWARE_FILE), FIRMWARE_TOML + NATIVE_TABLE)
        self.assert_declaration(axi, written=[FIRMWARE_FILE])

    def test_dry_run_writes_nothing_and_lists_the_planned_firmware_file(self):
        self.sub_project_firmware()
        self.write(FIRMWARE_FILE, FIRMWARE_TOML)
        before = self.tree()
        axi = self.migrate_ok("--dry-run")
        self.assertEqual(self.tree(), before, "§S3.4: --dry-run writes nothing")
        self.assert_declaration(axi, written=[FIRMWARE_FILE])

    def test_a_firmware_file_that_does_not_parse_is_left_and_listed_unchanged(self):
        self.sub_project_firmware()
        broken = "[targets\nframework = \n"
        self.write(FIRMWARE_FILE, broken)
        for verb, run in (("agents", self.agents_ok), ("migrate", lambda: self.migrate_ok("--yes"))):
            with self.subTest(verb=verb):
                axi = run()
                self.assertEqual(self.text(FIRMWARE_FILE), broken,
                                 "§S3.4: a refusal writes nothing")
                found = self.declaration(axi)
                self.assertEqual((found["written"], found["unchanged"]), ([], [FIRMWARE_FILE]),
                                 found)
                self.assertEqual(
                    [w for w in axi.get("warnings") or [] if "does not parse" in w],
                    [UNPARSED_WARNING.format(file=FIRMWARE_FILE)])

    def test_the_writers_followup_names_the_firmware_file_by_its_path(self):
        self.sub_project_firmware()
        before = (FIRMWARE_TOML + f'\n{NATIVE_HEADER}\nframework = "arduino-native"\n'
                  + f'\n[targets."{NATIVE_KEY}".stream]\ncodec = "junit-xml"\n'
                  + 'path = "env:CRUCIBLE_STREAM"\n')
        self.write(FIRMWARE_FILE, before)
        axi = self.agents_ok()
        self.assertEqual(self.text(FIRMWARE_FILE), before)
        followups = self.assert_declaration(axi, unchanged=[FIRMWARE_FILE], followups=1)
        self.assertTrue(followups[0].startswith(
            f"{FIRMWARE_FILE}: an edit to {NATIVE_HEADER} would not read back as intended, so "
            f"the file was not written; add to {NATIVE_HEADER} by hand: "), followups)

    def test_a_firmware_file_that_cannot_be_read_is_warned_and_left(self):
        self.sub_project_firmware()
        unreadable = b"# \xff\xfe not UTF-8\n"
        (self.target / FIRMWARE_FILE).write_bytes(unreadable)
        axi = self.agents_ok()
        self.assertEqual((self.target / FIRMWARE_FILE).read_bytes(), unreadable)
        self.assertEqual(self.declaration(axi)["written"], [])
        self.assert_one_naming(axi.get("warnings") or [], FIRMWARE_FILE)


class ArduinoStreamRuleTextTest(_ArduinoCase):
    """§S5 (R2) / AC10: the stream rule is stated once in each rendered arduino agent definition
    and once in the ``arduino-stack`` skill ``init`` renders into a project."""

    @staticmethod
    def collapsed(text: str) -> str:
        return " ".join(text.split())

    def test_each_rendered_arduino_agent_definition_states_the_stream_rule(self):
        agents_dir = REPO_ROOT / "generator" / "agents"
        for role in ARDUINO_ROLES:
            with self.subTest(role=role):
                text = (agents_dir / f"arduino-{role}-agent.md").read_text(encoding="utf-8")
                self.assertEqual(self.collapsed(text).count(STREAM_RULE), 1)

    def test_the_arduino_stack_skill_init_renders_states_the_stream_rule(self):
        self.init_ok("arduino")
        skill = self.target / ".agents" / "skills" / "arduino-stack"
        files = sorted(path for path in skill.rglob("*.md") if path.is_file())
        self.assertNotEqual(files, [], "precondition: init rendered arduino-stack")
        texts = "\n".join(path.read_text(encoding="utf-8") for path in files)
        self.assertEqual(self.collapsed(texts).count(STREAM_RULE), 1)


# ================================================ CR-MDB-111 the maven declaration (§S2) ====

#: The schema's maven entry (CR-MDB-111 §S1.3), as :func:`declaration_schema_fixture` models it.
MAVEN = {"framework": "surefire", "console": "surefire-console"}
#: R1: the tiers every Maven project gets, with or without a pom.
MAVEN_FOUR_TIERS = {tier: MAVEN for tier in ("unit", "module", "integration", "regression")}
#: R1: the four, and ``e2e`` and ``bdd`` for the pom's profiles of those ids.
MAVEN_SIX_TIERS = MAVEN_FOUR_TIERS | {"e2e": MAVEN, "bdd": MAVEN}
#: That entry's fields as the writer renders them inside its ``[targets.<tier>]`` table.
MAVEN_FIELDS = 'framework = "surefire"\nconsole = "surefire-console"\n'
#: §S2.3 / AC5: the existing missing-file follow-up, holding the four tiers as TOML.
MAVEN_MISSING_FOLLOWUP = (
    "crucible.toml is missing, and this step creates none, so this declaration was not "
    "written; add the file by hand, holding:\n"
    + "".join(f"[targets.{tier}]\n{MAVEN_FIELDS}"
              for tier in ("unit", "module", "integration", "regression")))
#: The root ``.env`` key naming the Maven directory (§S1.1).
MAVEN_DIR_KEY = "CRUCIBLE_MAVEN_DIR"
#: A ``pom.xml`` in the Maven POM namespace, its ``<profiles>`` holding ``{profiles}``.
POM_TEMPLATE = ('<?xml version="1.0" encoding="UTF-8"?>\n'
                '<project xmlns="http://maven.apache.org/POM/4.0.0">\n'
                "  <modelVersion>4.0.0</modelVersion>\n"
                "  <artifactId>shop</artifactId>\n"
                "  <profiles>\n{profiles}  </profiles>\n"
                "</project>\n")
PROFILE_TEMPLATE = "    <profile>\n      <id>{}</id>\n    </profile>\n"
#: AC1: a Quarkus pom declaring the profiles ``e2e``, ``bdd`` and ``native``.
QUARKUS_POM = POM_TEMPLATE.format(profiles="".join(
    PROFILE_TEMPLATE.format(profile) for profile in ("e2e", "bdd", "native")))
#: A pom declaring only ``native``: no profile a tier is named after.
NATIVE_POM = POM_TEMPLATE.format(profiles=PROFILE_TEMPLATE.format("native"))
#: A pom declaring only ``e2e``, and one declaring only ``bdd``: which pom was read shows.
E2E_POM = POM_TEMPLATE.format(profiles=PROFILE_TEMPLATE.format("e2e"))
BDD_POM = POM_TEMPLATE.format(profiles=PROFILE_TEMPLATE.format("bdd"))
#: §S1.4 / AC3: an ``integration`` entry naming rust's framework.
NEXTEST_INTEGRATION = '\n[targets.integration]\nframework = "nextest"\n'


class _MavenCase(_DeclarationSandbox):
    """The Maven declaration through the verbs (CR-MDB-111 §S2): the Maven directory the root
    ``.env``'s ``CRUCIBLE_MAVEN_DIR`` names, its ``pom.xml`` and the root ``crucible.toml``."""

    def set_maven_dir(self, value: str) -> None:
        """The root ``.env``'s ``CRUCIBLE_MAVEN_DIR`` set to ``value`` exactly as written, any
        earlier line for it replaced (§S1.1)."""
        path = self.target / ".env"
        lines = (path.read_text(encoding="utf-8").splitlines() if path.is_file() else [])
        kept = [line for line in lines if not line.startswith(f"{MAVEN_DIR_KEY}=")]
        path.write_text("\n".join(kept + [f"{MAVEN_DIR_KEY}={value}"]) + "\n", encoding="utf-8")

    def targets(self) -> dict:
        return tomllib.loads(self.text("crucible.toml")).get("targets", {})

    def assert_declared(self, axi: dict, tiers: dict, *, base: str) -> None:
        """``crucible.toml`` is ``base`` with exactly ``tiers`` added, listed in ``written``,
        with no follow-up."""
        self.assertTrue(self.text("crucible.toml").startswith(base), self.text("crucible.toml"))
        self.assertEqual(self.targets(), tiers)
        self.assert_declaration(axi, written=["crucible.toml"])


class MavenInitTiersTest(_MavenCase):
    """§S2.1, §S1.2 (R1) / AC1, AC3, AC6, AC7 through ``init``: the root ``crucible.toml`` gets
    ``unit``, ``module``, ``integration`` and ``regression``, plus ``e2e`` and ``bdd`` for the
    pom's profiles of those ids, for ``java`` as for ``quarkus``; ``--dry-run`` writes nothing; a
    ``crucible.toml`` that does not parse is left. Standard input fails the test when read."""

    def test_a_quarkus_pom_with_e2e_bdd_and_native_profiles_gets_exactly_the_six_tiers(self):
        self.write("pom.xml", QUARKUS_POM)
        self.with_schema()
        axi = self.init_ok("quarkus")
        self.assert_declared(axi, MAVEN_SIX_TIERS, base=scaffold.CRUCIBLE_TOML_TEXT)
        self.assertEqual(self.text("pom.xml"), QUARKUS_POM, "the pom is only read")

    def test_a_java_project_is_declared_like_a_quarkus_one(self):
        self.write("pom.xml", QUARKUS_POM)
        self.with_schema()
        axi = self.init_ok("java")
        self.assert_declared(axi, MAVEN_SIX_TIERS, base=scaffold.CRUCIBLE_TOML_TEXT)

    def test_no_pom_or_a_pom_without_those_profiles_gets_exactly_the_four_tiers(self):
        self.with_schema()
        for pom_text in (None, NATIVE_POM):
            with self.subTest(pom=pom_text):
                shutil.rmtree(self.target, ignore_errors=True)
                if pom_text is not None:
                    self.write("pom.xml", pom_text)
                axi = self.init_ok("quarkus")
                self.assert_declared(axi, MAVEN_FOUR_TIERS, base=scaffold.CRUCIBLE_TOML_TEXT)

    def test_a_pom_that_does_not_parse_or_cannot_be_read_warns_once_naming_it(self):
        self.with_schema()
        for case in ("does not parse", "a directory"):
            with self.subTest(case):
                shutil.rmtree(self.target, ignore_errors=True)
                if case == "a directory":
                    (self.target / "pom.xml").mkdir(parents=True)
                else:
                    self.write("pom.xml", "<project>\n  <profiles>\n")
                axi = self.init_ok("quarkus")
                self.assert_declared(axi, MAVEN_FOUR_TIERS, base=scaffold.CRUCIBLE_TOML_TEXT)
                self.assert_one_naming(axi.get("warnings") or [], "pom.xml")

    def test_stacks_bun_and_quarkus_write_the_bun_table_and_the_four_tiers_in_one_file(self):
        self.with_schema()
        self.write("web/package.json", pkg({"scripts": {"test": "bun test"}}))
        axi = self.init_ok("bun,quarkus", repo_shape="monorepo:web,api")
        text = self.text("crucible.toml")
        self.assertTrue(text.startswith(scaffold.CRUCIBLE_TOML_TEXT), text)
        data = tomllib.loads(text)
        self.assertEqual((data.get("bun"), data.get("targets")),
                         ({"package_dir": "web"}, MAVEN_FOUR_TIERS), text)
        self.assertEqual(text.count("[bun]"), 1, text)
        self.assert_declaration(axi, written=["crucible.toml", "web/package.json"])

    def test_dry_run_writes_no_crucible_toml_and_lists_it(self):
        self.write("pom.xml", QUARKUS_POM)
        self.with_schema()
        axi = self.init_ok("quarkus", dry_run=True)
        self.assertFalse((self.target / "crucible.toml").exists(), "§S2.4: nothing written")
        self.assert_declaration(axi, written=["crucible.toml"])

    def test_a_crucible_toml_that_does_not_parse_is_warned_once_left_and_listed_unchanged(self):
        broken = "[targets\nframework = \n"
        self.write("crucible.toml", broken)
        self.with_schema()
        axi = self.init_ok("quarkus")
        self.assertEqual(self.text("crucible.toml"), broken)
        self.assert_declaration(axi, unchanged=["crucible.toml"])
        self.assertEqual([w for w in axi.get("warnings") or [] if "does not parse" in w],
                         [UNPARSED_WARNING.format(file="crucible.toml")])


class MavenDirectoryVerbsTest(_MavenCase):
    """§S1.1 / AC1 through the verbs: ``init`` and ``migrate`` read ``CRUCIBLE_MAVEN_DIR`` from
    the root ``.env`` and read only that directory's ``pom.xml``; ``init`` reads the target's
    ``.env`` as it was before ``init`` writes it, and carries a non-empty value over into the
    ``.env`` it writes, after the registry keys, adding none where there was none; a refused
    value gives one follow-up naming it, and only the four tiers are declared."""

    def test_init_reads_the_targets_env_as_it_was_and_only_the_maven_directorys_pom(self):
        self.write(".env", f"{MAVEN_DIR_KEY}=backend\n")
        self.write("pom.xml", BDD_POM)
        self.write("backend/pom.xml", E2E_POM)
        self.with_schema()
        axi = self.init_ok("quarkus")
        self.assert_declared(axi, MAVEN_FOUR_TIERS | {"e2e": MAVEN},
                             base=scaffold.CRUCIBLE_TOML_TEXT)

    def test_the_last_line_naming_the_maven_directory_is_the_one_read(self):
        # As the maven client reads its .env: the first value names no directory, so reading
        # it would give a follow-up and no e2e tier.
        self.write(".env", f"{MAVEN_DIR_KEY}=nowhere\n{MAVEN_DIR_KEY}=backend\n")
        self.write("backend/pom.xml", E2E_POM)
        self.with_schema()
        axi = self.init_ok("quarkus")
        self.assert_declared(axi, MAVEN_FOUR_TIERS | {"e2e": MAVEN},
                             base=scaffold.CRUCIBLE_TOML_TEXT)

    def test_init_carries_the_maven_directory_into_the_env_it_writes_after_the_registry(self):
        # MIGRATED at CR-MDB-123 (§S2): the .env held PROJECT_ACRONYM=OLD too, a key init does
        # not carry over, so init now refuses it; it holds the carried key alone.
        self.write(".env", f"{MAVEN_DIR_KEY}=backend\n")
        self.write("backend/pom.xml", E2E_POM)
        self.with_schema()
        self.init_ok("quarkus")
        lines = self.text(".env").splitlines()
        carried = [line for line in lines if MAVEN_DIR_KEY in line]
        self.assertEqual(carried, [f"{MAVEN_DIR_KEY}=backend"], lines)
        self.assertIn("PROJECT_ACRONYM=DCL", lines, "the registry is rewritten as before")
        self.assertGreater(lines.index(carried[0]), lines.index("PROJECT_ACRONYM=DCL"), lines)

    def test_init_adds_no_maven_directory_to_an_env_that_held_none_or_an_empty_one(self):
        # A regression pin on §S1.1's "it never adds the variable": an init that wrote the key
        # for every Maven project, or carried an empty value, fails it.
        self.with_schema()
        # MIGRATED at CR-MDB-123 (§S2): the .env that held none held PROJECT_ACRONYM=OLD, which
        # init now refuses; it holds another carried key instead.
        for before in (f"CRUCIBLE_PROJECT_KEY={_HELD_PROJECT_KEY}\n", f"{MAVEN_DIR_KEY}=\n"):
            with self.subTest(before=before):
                shutil.rmtree(self.target, ignore_errors=True)
                self.write(".env", before)
                self.init_ok("quarkus")
                self.assertNotIn(MAVEN_DIR_KEY, self.text(".env"))

    def test_migrate_reads_the_maven_directory_from_the_root_env(self):
        self.scaffold_project("quarkus")
        base = self.text("crucible.toml")
        self.set_maven_dir("backend")
        self.write("pom.xml", BDD_POM)
        self.write("backend/pom.xml", E2E_POM)
        self.with_schema()
        axi = self.migrate_ok("--yes")
        self.assert_declared(axi, MAVEN_FOUR_TIERS | {"e2e": MAVEN}, base=base)

    def test_each_refused_value_gives_one_followup_naming_it_and_only_the_four_tiers(self):
        self.scaffold_project("quarkus")
        base = self.text("crucible.toml")
        # Every pom a wrong reading could reach declares both profiles, so reading one shows.
        self.write("pom.xml", QUARKUS_POM)
        self.write("backend/pom.xml", QUARKUS_POM)
        outside = self.root / "backend"
        outside.mkdir()
        (outside / "pom.xml").write_text(QUARKUS_POM, encoding="utf-8")
        self.with_schema()
        cases = {
            "an absolute value, though inside the root": str(self.target / "backend"),
            "a value resolving outside the root": "../backend",
            "a value naming no directory": "nowhere",
            "a value in double quotes": '"backend"',
        }
        for label, value in cases.items():
            with self.subTest(label, value=value):
                self.write("crucible.toml", base)
                self.set_maven_dir(value)
                axi = self.migrate_ok("--yes")
                self.assertEqual(self.targets(), MAVEN_FOUR_TIERS)
                followups = self.assert_declaration(axi, written=["crucible.toml"], followups=1)
                self.assertIn(MAVEN_DIR_KEY, followups[0])
                self.assertIn(value.strip('"'), followups[0])

    def test_init_refuses_a_quoted_value_with_one_followup_naming_it(self):
        self.write(".env", f'{MAVEN_DIR_KEY}="backend"\n')
        self.write("backend/pom.xml", QUARKUS_POM)
        self.with_schema()
        axi = self.init_ok("quarkus")
        self.assertEqual(self.targets(), MAVEN_FOUR_TIERS)
        followups = self.assert_declaration(axi, written=["crucible.toml"], followups=1)
        self.assertIn(MAVEN_DIR_KEY, followups[0])
        self.assertIn("backend", followups[0])


class MavenAgentsTest(_MavenCase):
    """§S2.2 / AC3, AC4, AC6 through ``agents``, stacks ``quarkus``: every existing Maven entry
    is brought to exactly the schema's entry; an entry already right, and another stack's, are
    left byte for byte with no message; no entry is added; nothing to change, or a file that
    does not parse, lists ``crucible.toml`` in ``unchanged``. Standard input fails the test
    when read, so ``agents`` never asks."""

    def setUp(self):
        super().setUp()
        self.scaffold_project("quarkus")
        self.base = self.text("crucible.toml")

    def test_an_entry_with_refused_fields_and_no_console_becomes_exactly_the_schemas_entry(self):
        self.write("crucible.toml", self.base
                   + '\n[targets.regression]\nframework = "surefire"\njunit = "flag"\n'
                   + 'stream = { codec = "nextest", path = "stdout" }\ncoverage = "jacoco"\n')
        self.with_schema()
        axi = self.agents_ok()
        self.assert_declared(axi, {"regression": MAVEN}, base=self.base)

    def test_an_entry_already_right_is_left_byte_for_byte_and_no_tier_is_added(self):
        before = (self.base + '\n[targets.unit]\n# the fast tier\n' + MAVEN_FIELDS)
        self.write("crucible.toml", before)
        self.write("pom.xml", QUARKUS_POM)
        self.with_schema()
        axi = self.agents_ok()
        self.assertEqual(self.text("crucible.toml"), before)
        self.assert_declaration(axi, unchanged=["crucible.toml"])

    def test_nothing_to_change_lists_crucible_toml_unchanged(self):
        self.with_schema()
        axi = self.agents_ok()
        self.assertEqual(self.text("crucible.toml"), self.base)
        self.assert_declaration(axi, unchanged=["crucible.toml"])

    def test_another_stacks_tier_entry_is_left_with_no_message(self):
        before = self.base + NEXTEST_INTEGRATION
        self.write("crucible.toml", before)
        self.with_schema()
        axi = self.agents_ok()
        self.assertEqual(self.text("crucible.toml"), before)
        self.assert_declaration(axi, unchanged=["crucible.toml"])
        self.assertEqual([w for w in axi.get("warnings") or [] if "integration" in w], [])

    def test_without_rust_a_console_only_tier_entry_becomes_exactly_the_maven_entry(self):
        self.write("crucible.toml", self.base + '\n[targets.unit]\nconsole = "surefire-console"\n')
        self.with_schema()
        axi = self.agents_ok()
        self.assert_declared(axi, {"unit": MAVEN}, base=self.base)

    def test_a_crucible_toml_that_does_not_parse_is_warned_once_and_left(self):
        broken = "[targets\nframework = \n"
        self.write("crucible.toml", broken)
        self.with_schema()
        axi = self.agents_ok()
        self.assertEqual(self.text("crucible.toml"), broken)
        self.assert_declaration(axi, unchanged=["crucible.toml"])
        self.assertEqual([w for w in axi.get("warnings") or [] if "does not parse" in w],
                         [UNPARSED_WARNING.format(file="crucible.toml")])

    def test_a_tier_key_that_is_not_a_table_is_warned_once_and_left(self):
        # The maven client refuses it; agents names it once, as migrate's writer does.
        before = self.base + "\n[targets]\nunit = 3\n"
        self.write("crucible.toml", before)
        self.with_schema()
        expected = ["crucible.toml: [targets.unit] is not a table, so it was left as it is"]
        axi = self.agents_ok()
        self.assertEqual(self.text("crucible.toml"), before)
        self.assert_declaration(axi, unchanged=["crucible.toml"])
        self.assertEqual([w for w in axi.get("warnings") or [] if "not a table" in w], expected)
        axi = self.migrate_ok("--yes")
        self.assertEqual(tomllib.loads(self.text("crucible.toml"))["targets"]["unit"], 3)
        self.assertEqual([w for w in axi.get("warnings") or [] if "not a table" in w], expected)


class MavenMigrateTest(_MavenCase):
    """§S2.3, §S2.4 / AC5, AC6 through ``migrate``, stacks ``quarkus``: it detects as ``init``
    does, asks before editing the existing ``crucible.toml`` (a "no" leaves it, listed
    ``unchanged``), writes unasked under ``--yes``, writes nothing under ``--dry-run`` and
    creates no missing file, giving its entries as TOML."""

    def setUp(self):
        super().setUp()
        self.scaffold_project("quarkus")
        self.base = self.text("crucible.toml")
        self.with_schema()

    def test_it_asks_before_editing_and_a_yes_writes_the_four_tiers(self):
        prompts = _Prompts(self, ("crucible.toml",))
        axi = self.migrate_ok(prompts=prompts)
        self.assertEqual([q["file"] for q in prompts.questions], ["crucible.toml"])
        self.assertEqual(prompts.questions[0]["tree"]["crucible.toml"], self.base.encode(),
                         "§S2.4: the question comes before the write")
        self.assert_declared(axi, MAVEN_FOUR_TIERS, base=self.base)

    def test_a_no_leaves_the_file_and_lists_it_unchanged(self):
        prompts = _Prompts(self, ("crucible.toml",), {"crucible.toml": False})
        axi = self.migrate_ok(prompts=prompts)
        self.assertEqual([q["file"] for q in prompts.questions], ["crucible.toml"])
        self.assertEqual(self.text("crucible.toml"), self.base)
        followups = self.assert_declaration(axi, unchanged=["crucible.toml"], followups=1)
        self.assert_one_naming(followups, "crucible.toml")

    def test_yes_writes_without_asking(self):
        self.write("pom.xml", QUARKUS_POM)
        axi = self.migrate_ok("--yes")
        self.assertEqual(self.prompts.interactive_calls(), [], "§S2.3: --yes never asks")
        self.assert_declared(axi, MAVEN_SIX_TIERS, base=self.base)

    def test_dry_run_writes_nothing_and_lists_the_planned_file(self):
        before = self.tree()
        axi = self.migrate_ok("--dry-run")
        self.assertEqual(self.prompts.interactive_calls(), [], "--dry-run never asks")
        self.assertEqual(self.tree(), before, "§S2.4: --dry-run writes nothing")
        self.assert_declaration(axi, written=["crucible.toml"])

    def test_a_missing_crucible_toml_is_not_created_and_gets_the_entries_as_toml(self):
        (self.target / "crucible.toml").unlink()
        axi = self.migrate_ok("--yes")
        self.assertFalse((self.target / "crucible.toml").exists(), "§S2.3: none created")
        self.assertEqual(self.assert_declaration(axi, followups=1), [MAVEN_MISSING_FOLLOWUP])


class MavenSchemaStatesVerbsTest(_MavenCase):
    """§S1.3 / AC2 through each verb: with no schema at all, a ``quarkus`` project's verb gives
    the remediation warning once, carries ``declaration``, declares nothing and keeps ``ok``."""

    def test_init_with_no_schema_warns_carries_declaration_and_keeps_ok(self):
        axi = self.init_ok("quarkus")
        self.assertEqual(self.text("crucible.toml"), scaffold.CRUCIBLE_TOML_TEXT)
        self.assert_no_schema_declaration(axi)
        self.assert_one_naming(axi.get("warnings") or [], NO_SCHEMA_REMEDIATION)

    def test_agents_with_no_schema_warns_carries_declaration_and_keeps_ok(self):
        self.scaffold_project("quarkus")
        before = self.text("crucible.toml") + '\n[targets.unit]\njunit = "flag"\n'
        self.write("crucible.toml", before)
        axi = self.agents_ok()
        self.assertEqual(self.text("crucible.toml"), before)
        self.assert_no_schema_declaration(axi)
        self.assert_one_naming(axi.get("warnings") or [], NO_SCHEMA_REMEDIATION)

    def test_migrate_with_no_schema_warns_carries_declaration_and_keeps_ok(self):
        self.scaffold_project("quarkus")
        before = self.text("crucible.toml")
        axi = self.migrate_ok("--yes")
        self.assertEqual(self.text("crucible.toml"), before)
        self.assert_no_schema_declaration(axi)
        self.assert_one_naming(axi.get("warnings") or [], NO_SCHEMA_REMEDIATION)


class MavenJavaEnvelopeTest(_MavenCase):
    """§S2.5 / AC7 for ``java``: each verb's envelope carries ``declaration``, and ``agents``
    and ``migrate`` treat a ``java`` project as a ``quarkus`` one."""

    def setUp(self):
        super().setUp()
        self.scaffold_project("java")
        self.base = self.text("crucible.toml")
        self.with_schema()

    def test_agents_carries_declaration_and_lists_crucible_toml_unchanged(self):
        axi = self.agents_ok()
        self.assert_declaration(axi, unchanged=["crucible.toml"])

    def test_agents_upgrades_a_java_projects_entry(self):
        self.write("crucible.toml", self.base + '\n[targets.unit]\nframework = "junit5"\n')
        axi = self.agents_ok()
        self.assert_declared(axi, {"unit": MAVEN}, base=self.base)

    def test_migrate_declares_the_four_tiers(self):
        axi = self.migrate_ok("--yes")
        self.assert_declared(axi, MAVEN_FOUR_TIERS, base=self.base)


# =============================================== CR-MDB-112 the python declaration (§S3) ====

#: The table CR-MDB-112 §S1.2 writes for a pytest project, parsed.
PYTEST_RUNNER = {"python": {"runner": "pytest"}}
#: One of R1's signals: pytest's own configuration file at the project root (§S1.1).
PYTEST_INI = ("pytest.ini", "[pytest]\naddopts = -q\n")


#: The proposed entries (CR-MDB-112 §S2.3) of a unittest project's ``tests/shop/<tier>`` suites.
UNIT_SHOP = {"framework": "unittest", "start_dir": "tests/shop/unit"}
INTEGRATION_SHOP = {"framework": "unittest", "start_dir": "tests/shop/integration"}


def python_table_in(followup: str) -> dict:
    """The ``[python]`` table a follow-up holds as TOML: its lines from the ``[python]`` header
    alone on its line, while each is a header, a ``key = value`` line or blank, parsed (``{}``
    when it holds none)."""
    lines = [line.strip() for line in followup.splitlines()]
    if "[python]" not in lines:
        return {}
    block = []
    for line in lines[lines.index("[python]"):]:
        if line and not (line.startswith("[") or " = " in line):
            break
        block.append(line)
    return tomllib.loads("\n".join(block) + "\n")


class _PythonCase(_DeclarationSandbox):
    """The python declaration through the verbs (CR-MDB-112 §S3): the root ``crucible.toml``'s
    ``[python] runner`` and the suites proposed for ``tests/<pkg>/<tier>``."""

    def toml(self) -> dict:
        return tomllib.loads(self.text("crucible.toml"))

    def proposals(self, followups: list[str]) -> list[str]:
        """The follow-ups proposing suites: those holding a ``[targets.<key>]`` block."""
        return [followup for followup in followups if proposed_toml(followup)]

    def assert_proposed(self, followups: list[str], targets: dict) -> None:
        """Exactly one follow-up proposes suites, exactly ``targets``, naming the gate and e2e
        (§S2.5)."""
        proposing = self.proposals(followups)
        self.assertEqual(len(proposing), 1, f"§S2.5: one proposal follow-up; {followups!r}")
        self.assertEqual(tomllib.loads(proposed_toml(proposing[0])), {"targets": targets})
        self.assertIn("gate", proposing[0])
        self.assertIn("e2e", proposing[0])

    def assert_runner_followup(self, followups: list[str]) -> None:
        """Exactly one follow-up says the interpreter must import pytest (§S1.2)."""
        self.assert_one_naming(followups, "pytest", "interpreter")

    def python_warnings(self, axi: dict, *names: str) -> list[str]:
        """The envelope's warnings naming any of ``names``."""
        return [warning for warning in axi.get("warnings") or []
                if any(name in warning for name in names)]


class PythonInitTest(_PythonCase):
    """CR-MDB-112 §S3.1 / AC1, AC2, AC6 through ``init``, stacks ``python``: a pytest signal
    writes ``[python] runner = "pytest"`` into the root ``crucible.toml`` with the interpreter
    follow-up; found suites are proposed in one follow-up and never written; beside ``quarkus``,
    Maven's four bare tiers are written and python's labelled suites proposed. Standard input
    fails the test when read."""

    def test_a_pytest_signal_writes_the_pytest_runner_with_the_interpreter_followup(self):
        self.write(*PYTEST_INI)
        self.with_schema()
        axi = self.init_ok("python")
        self.assertTrue(self.text("crucible.toml").startswith(scaffold.CRUCIBLE_TOML_TEXT),
                        self.text("crucible.toml"))
        self.assertEqual(self.toml(),
                         tomllib.loads(scaffold.CRUCIBLE_TOML_TEXT) | PYTEST_RUNNER)
        followups = self.assert_declaration(axi, written=["crucible.toml"], followups=1)
        self.assert_runner_followup(followups)
        self.assertEqual(self.text("pytest.ini"), PYTEST_INI[1], "the signal is only read")
        self.assertEqual(self.python_warnings(axi, "pytest", "python", "crucible.toml"), [])

    def test_found_suites_get_one_proposal_followup_and_no_targets_written(self):
        self.write("tests/shop/unit/test_a.py", "")
        self.write("tests/shop/integration/test_b.py", "")
        self.with_schema()
        axi = self.init_ok("python")
        self.assertEqual(self.text("crucible.toml"), scaffold.CRUCIBLE_TOML_TEXT,
                         "R4: no suite is ever written, and no [python] for unittest")
        followups = self.assert_declaration(axi, unchanged=["crucible.toml"], followups=1)
        self.assert_proposed(followups, {
            "unit/shop": UNIT_SHOP, "integration/shop": INTEGRATION_SHOP})
        self.assertEqual(self.python_warnings(axi, "python", "crucible.toml", "suite"), [])

    def test_beside_quarkus_maven_four_tiers_are_written_and_python_suites_proposed(self):
        self.write("tests/shop/unit/test_a.py", "")
        self.with_schema()
        axi = self.init_ok("python,quarkus")
        self.assertEqual(self.toml().get("targets"), MAVEN_FOUR_TIERS)
        self.assertNotIn("python", self.toml())
        followups = self.assert_declaration(axi, written=["crucible.toml"], followups=1)
        self.assert_proposed(followups, {"unit/shop": UNIT_SHOP})

    def test_a_crucible_toml_that_does_not_parse_is_left_warned_once_and_listed_unchanged(self):
        broken = "[targets\nx = \n"
        self.write("crucible.toml", broken)
        self.with_schema()
        axi = self.init_ok("python")
        self.assertEqual((self.target / "crucible.toml").read_bytes(), broken.encode())
        self.assert_declaration(axi, unchanged=["crucible.toml"])
        self.assertEqual(self.python_warnings(axi, "does not parse"),
                         [UNPARSED_WARNING.format(file="crucible.toml")])

    def test_init_runs_no_agents_check_on_a_hand_written_python_entry(self):
        # Reading: §S3.2's check is ``agents``'s; ``init`` runs §S1 and §S2 only (§S3.1).
        existing = ('[gate]\nskip = ["push", "pr", "ci"]\n\n[python]\nrunner = "nose"\n\n'
                    '[targets."unit/shop"]\nframework = "pytest"\n')
        self.write("crucible.toml", existing)
        self.with_schema()
        axi = self.init_ok("python")
        self.assertEqual(self.text("crucible.toml"), existing)
        self.assert_declaration(axi, unchanged=["crucible.toml"])
        self.assertEqual(self.python_warnings(axi, "unit/shop", "start_dir", "nose", "[python]"),
                         [])


class PythonMigrateTest(_PythonCase):
    """CR-MDB-112 §S3.1, §S3.3 / AC5, AC6 through ``migrate``, stacks ``python``: it asks before
    writing the runner into the existing ``crucible.toml`` (a "no" leaves it, listed
    ``unchanged``), writes unasked under ``--yes``, writes nothing under ``--dry-run``, creates no
    missing file (its follow-up holds ``[python]`` as TOML), leaves a file that does not parse,
    and proposes found suites without asking or writing."""

    def setUp(self):
        super().setUp()
        self.scaffold_project("python")
        self.base = self.text("crucible.toml")
        self.with_schema()

    def assert_runner_written(self, axi: dict) -> None:
        self.assertTrue(self.text("crucible.toml").startswith(self.base),
                        self.text("crucible.toml"))
        self.assertEqual(self.toml(), tomllib.loads(self.base) | PYTEST_RUNNER)
        self.assert_runner_followup(
            self.assert_declaration(axi, written=["crucible.toml"], followups=1))

    def test_it_asks_before_writing_and_a_yes_writes_the_runner(self):
        self.write(*PYTEST_INI)
        prompts = _Prompts(self, ("crucible.toml",))
        axi = self.migrate_ok(prompts=prompts)
        self.assertEqual([q["file"] for q in prompts.questions], ["crucible.toml"])
        self.assertEqual(prompts.questions[0]["tree"]["crucible.toml"], self.base.encode(),
                         "§S3.3: the question comes before the write")
        self.assert_runner_written(axi)

    def test_a_no_leaves_the_file_and_lists_it_unchanged(self):
        self.write(*PYTEST_INI)
        prompts = _Prompts(self, ("crucible.toml",), {"crucible.toml": False})
        axi = self.migrate_ok(prompts=prompts)
        self.assertEqual([q["file"] for q in prompts.questions], ["crucible.toml"])
        self.assertEqual(self.text("crucible.toml"), self.base)
        found = self.declaration(axi)
        self.assertEqual((found["written"], found["unchanged"]), ([], ["crucible.toml"]),
                         f"§S3.3: a no lists the file unchanged; {found!r}")
        # §S1.2: no runner was written, so no interpreter follow-up.
        self.assertEqual(found["followups"], [
            "crucible.toml was left as it is, as answered; run `modelb-axi migrate` again to "
            "write its test declaration"])

    def test_yes_writes_without_asking(self):
        self.write(*PYTEST_INI)
        axi = self.migrate_ok("--yes")
        self.assertEqual(self.prompts.interactive_calls(), [], "§S3.1: --yes never asks")
        self.assert_runner_written(axi)

    def test_dry_run_writes_nothing_and_lists_the_planned_file(self):
        self.write(*PYTEST_INI)
        before = self.tree()
        axi = self.migrate_ok("--dry-run")
        self.assertEqual(self.prompts.interactive_calls(), [], "--dry-run never asks")
        self.assertEqual(self.tree(), before, "§S3.3: --dry-run writes nothing")
        self.assert_runner_followup(
            self.assert_declaration(axi, written=["crucible.toml"], followups=1))

    def test_a_missing_crucible_toml_is_not_created_and_gets_the_python_table_as_toml(self):
        self.write(*PYTEST_INI)
        (self.target / "crucible.toml").unlink()
        axi = self.migrate_ok("--yes")
        self.assertFalse((self.target / "crucible.toml").exists(), "§S3.1: none created")
        found = self.declaration(axi)
        self.assertEqual((found["written"], found["unchanged"]), ([], []), found)
        # §S1.2: no runner was written, so the missing-file follow-up stands alone.
        self.assertEqual(found["followups"], [
            "crucible.toml is missing, and this step creates none, so this declaration was not "
            'written; add the file by hand, holding:\n[python]\nrunner = "pytest"\n'])
        self.assertEqual(python_table_in(found["followups"][0]), PYTEST_RUNNER)

    def test_a_crucible_toml_that_does_not_parse_is_left_warned_once_and_listed_unchanged(self):
        broken = "[python\nrunner = \n"
        self.write("crucible.toml", broken)
        axi = self.migrate_ok("--yes")
        self.assertEqual((self.target / "crucible.toml").read_bytes(), broken.encode())
        self.assert_declaration(axi, unchanged=["crucible.toml"])
        self.assertEqual(self.python_warnings(axi, "does not parse"),
                         [UNPARSED_WARNING.format(file="crucible.toml")])

    def test_a_pytest_signal_beside_a_crucible_toml_that_does_not_parse_gives_no_followup(self):
        broken = "[python\nrunner = \n"
        self.write("crucible.toml", broken)
        self.write(*PYTEST_INI)
        axi = self.migrate_ok("--yes")
        self.assertEqual((self.target / "crucible.toml").read_bytes(), broken.encode())
        self.assert_declaration(axi, unchanged=["crucible.toml"])
        self.assertEqual(self.python_warnings(axi, "does not parse"),
                         [UNPARSED_WARNING.format(file="crucible.toml")])

    def test_found_suites_beside_a_crucible_toml_that_does_not_parse_are_not_proposed(self):
        broken = '[targets."unit/shop"\nframework = "unittest"\n'
        self.write("crucible.toml", broken)
        self.write("tests/shop/unit/test_a.py", "")
        axi = self.migrate_ok("--yes")
        self.assertEqual((self.target / "crucible.toml").read_bytes(), broken.encode())
        self.assert_declaration(axi, unchanged=["crucible.toml"])
        self.assertEqual(self.python_warnings(axi, "crucible.toml", "python", "suite"),
                         [UNPARSED_WARNING.format(file="crucible.toml")])

    def test_found_suites_are_proposed_without_asking_and_nothing_written(self):
        self.write("tests/shop/unit/test_a.py", "")
        axi = self.migrate_ok()
        self.assertEqual(self.prompts.interactive_calls(), [], "nothing to write, nothing asked")
        self.assertEqual(self.text("crucible.toml"), self.base)
        followups = self.assert_declaration(axi, unchanged=["crucible.toml"], followups=1)
        self.assert_proposed(followups, {"unit/shop": UNIT_SHOP})


class PythonAgentsCheckTest(_PythonCase):
    """CR-MDB-112 §S3.2 / AC4, AC6 through ``agents``, stacks ``python``: it writes and proposes
    nothing, and checks each existing python entry (one whose ``framework`` is python's) and
    ``[python] runner`` against the schema, one warning per fault naming the key or table and
    what is wrong; another stack's entry is never checked as python's. Standard input fails the
    test when read."""

    def setUp(self):
        super().setUp()
        self.scaffold_project("python")
        self.base = self.text("crucible.toml")
        self.with_schema()

    def agents_leaving(self, text: str) -> dict:
        """``agents`` over ``crucible.toml`` holding ``text``: the file is left byte for byte,
        listed ``unchanged``, with no follow-up; returns the envelope."""
        self.write("crucible.toml", text)
        axi = self.agents_ok()
        self.assertEqual((self.target / "crucible.toml").read_bytes(), text.encode(),
                         "§S3.2: agents writes nothing for python")
        self.assert_declaration(axi, unchanged=["crucible.toml"])
        return axi

    def test_a_pytest_project_with_suites_gets_nothing_written_and_nothing_proposed(self):
        self.write("conftest.py", "import pytest\n")
        self.write("tests/shop/unit/test_a.py", "")
        axi = self.agents_leaving(self.base)
        self.assertEqual(self.python_warnings(axi, "python", "pytest", "crucible.toml"), [])

    def test_a_valid_file_gives_no_warning(self):
        self.write("tests/shop/unit/test_a.py", "")
        axi = self.agents_leaving(
            self.base + '\n[python]\nrunner = "pytest"\n\n[targets."unit/shop"]\n'
            'framework = "pytest"\nstart_dir = "tests/shop/unit"\n\n'
            '[targets.integration]\nframework = "unittest"\nstart_dir = "tests/integration"\n')
        self.assertEqual(self.python_warnings(
            axi, "python", "runner", "unit/shop", "integration", "start_dir", "crucible.toml"),
            [])

    def test_a_valid_entry_with_a_file_name_pattern_gives_no_warning(self):
        axi = self.agents_leaving(
            self.base + '\n[targets."unit/shop"]\nframework = "unittest"\n'
            'start_dir = "tests/shop/unit"\npattern = "test_*.py"\n')
        self.assertEqual(axi.get("warnings") or [], [])

    def test_a_blank_pattern_gives_one_warning_naming_the_key_and_pattern(self):
        axi = self.agents_leaving(
            self.base + '\n[targets."unit/shop"]\nframework = "unittest"\n'
            'start_dir = "tests/shop/unit"\npattern = " "\n')
        self.assertEqual(axi.get("warnings") or [], [
            'crucible.toml: python entry [targets."unit/shop"]: pattern " " does not match '
            '<PATTERN>'])

    def test_an_entry_without_start_dir_gives_one_warning_naming_the_key_and_start_dir(self):
        axi = self.agents_leaving(
            self.base + '\n[targets."unit/shop"]\nframework = "pytest"\n')
        self.assert_one_naming(axi.get("warnings") or [], "unit/shop", "start_dir")
        self.assertEqual(len(self.python_warnings(axi, "unit/shop")), 1)

    def test_an_unusable_start_dir_gives_one_warning_naming_the_key_and_start_dir(self):
        self.write("tests/shop/unit/test_a.py", "")
        cases = {
            "5": 'start_dir 5 is not a non-empty string',
            '""': 'start_dir "" is not a non-empty string',
            '"tests/shop/unit/test_a.py"':
                'start_dir "tests/shop/unit/test_a.py" is not a directory',
        }
        for value, fault in cases.items():
            with self.subTest(start_dir=value):
                axi = self.agents_leaving(
                    self.base + '\n[targets."unit/shop"]\nframework = "unittest"\n'
                    f'start_dir = {value}\n')
                self.assertEqual(axi.get("warnings") or [], [
                    f'crucible.toml: python entry [targets."unit/shop"]: {fault}'])

    def test_a_start_dir_not_yet_there_gives_no_warning(self):
        axi = self.agents_leaving(
            self.base + '\n[targets."unit/shop"]\nframework = "unittest"\n'
            'start_dir = "tests/shop/unit"\n')
        self.assertEqual(axi.get("warnings") or [], [])

    def test_a_key_outside_the_python_tiers_or_with_an_empty_label_gives_one_warning(self):
        cases = {
            "regression": '\n[targets.regression]\nframework = "unittest"\nstart_dir = "tests"\n',
            "unit/": '\n[targets."unit/"]\nframework = "unittest"\n'
                     'start_dir = "tests/shop/unit"\n',
        }
        for key, entry in cases.items():
            with self.subTest(key=key):
                axi = self.agents_leaving(self.base + entry)
                self.assertEqual(len(self.python_warnings(axi, key)), 1,
                                 f"§S3.2: one warning naming {key}; {axi.get('warnings')!r}")

    def test_an_unknown_runner_gives_one_warning_naming_the_python_table_and_runner(self):
        axi = self.agents_leaving(self.base + '\n[python]\nrunner = "nose"\n')
        self.assert_one_naming(axi.get("warnings") or [], "[python]", "runner")
        self.assertEqual(len(self.python_warnings(axi, "runner")), 1)

    def test_another_stacks_entries_are_never_checked_as_pythons(self):
        # Maven's entry under a python tier, with no start_dir; rust's framework-less entry under
        # a key outside python's tiers: either would fault, if checked as python's.
        axi = self.agents_leaving(
            self.base + '\n[targets.integration]\nframework = "surefire"\n'
            'console = "surefire-console"\n\n[targets.regression]\n'
            'stream = { codec = "nextest", path = "stdout" }\n')
        self.assertEqual(self.python_warnings(axi, "integration", "regression", "start_dir"), [])


class PythonSchemaStatesVerbsTest(_PythonCase):
    """CR-MDB-112 §S1.3 / AC3, AC6 through each verb: with no schema at all, a ``python``
    project's verb gives the remediation warning once, carries ``declaration``, declares nothing
    and keeps ``ok``."""

    def test_init_with_no_schema_warns_carries_declaration_and_keeps_ok(self):
        self.write(*PYTEST_INI)
        axi = self.init_ok("python")
        self.assertEqual(self.text("crucible.toml"), scaffold.CRUCIBLE_TOML_TEXT)
        self.assert_no_schema_declaration(axi)
        self.assert_one_naming(axi.get("warnings") or [], NO_SCHEMA_REMEDIATION)

    def test_agents_with_no_schema_warns_carries_declaration_and_keeps_ok(self):
        self.scaffold_project("python")
        before = self.text("crucible.toml") + '\n[python]\nrunner = "nose"\n'
        self.write("crucible.toml", before)
        axi = self.agents_ok()
        self.assertEqual(self.text("crucible.toml"), before)
        self.assert_no_schema_declaration(axi)
        self.assert_one_naming(axi.get("warnings") or [], NO_SCHEMA_REMEDIATION)

    def test_migrate_with_no_schema_warns_carries_declaration_and_keeps_ok(self):
        self.scaffold_project("python")
        self.write(*PYTEST_INI)
        before = self.text("crucible.toml")
        axi = self.migrate_ok("--yes")
        self.assertEqual(self.text("crucible.toml"), before)
        self.assert_no_schema_declaration(axi)
        self.assert_one_naming(axi.get("warnings") or [], NO_SCHEMA_REMEDIATION)


class AgentsHelpNamesTheOwnershipExceptionTest(unittest.TestCase):
    """§S4.3 (P11): the ``agents`` help says its declaration edits to the project's own
    ``package.json``, ``crucible.toml`` and ``vitest.config.*`` are the exception to the marker
    rule, and that ``--force-managed`` has no effect on them — in the description the real
    ``--help`` prints at 80 columns, no flag or file name split across a line.

    MIGRATED at CR-MDB-126 (§S1): was the whole description pinned byte for byte; CR-MDB-126
    §S1 makes the description name everything the verb renders, so the ownership exception is
    now asserted by its words (whitespace folded), and the hand-wrap by each flag and file name
    sitting whole on one line."""

    EXCEPTION = (
        "For a bun, rust, arduino, java, quarkus or python project it also brings the test "
        "declaration up to the current shape. The one exception to the marker rule is that "
        "declaration: its edits to the project's own package.json, crucible.toml and "
        "vitest.config.* touch only the declaration's keys and lines, and --force-managed has "
        "no effect on them.")
    WHOLE_ON_ONE_LINE = ("--force-managed", "package.json", "crucible.toml", "vitest.config.*")

    def test_agents_help_prints_the_ownership_exception(self):
        result = run_module("agents", "--help", env_overrides={"COLUMNS": "80"})
        self.assertEqual(result.returncode, 0, result.stderr)
        description = help_description(result.stdout)
        self.assertIn(self.EXCEPTION, " ".join(description.split()))
        lines = description.splitlines()
        for name in self.WHOLE_ON_ONE_LINE:
            with self.subTest(name=name):
                self.assertTrue(any(name in line for line in lines),
                                f"{name} split across a line:\n{description}")


if __name__ == "__main__":
    unittest.main()
