"""What ``init`` and ``agents`` declare to Crucible (CR-MDB-099 §S3–§S5, §S7).

Every test runs the verb in process against its own sandbox: a temporary ``$HOME`` whose
Crucible manifest names a schema built by :func:`tests._helpers.declaration_schema_fixture`
(or holds none), a Pi agent dir, a Model B home, and a target project (§S9 hermetic). Every run
happens with a standard input that fails the test when read, so neither verb ever reads stdin or
prompts (R1, AC7).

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
    declaration_schema_fixture,
    decode_axi,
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
        self.assertEqual(crucible, {"targets": {"test:unit": {**BUN_TEST, "test": True},
                                                "test": BUN_TEST}})

    def test_the_script_test_script_named_is_marked(self):
        crucible = self.declared({
            "scripts": {"test": "bun test", "test:ci": "bun test --bail"},
            "crucible": {"testScript": "test:ci"}})
        self.assertEqual(crucible, {"targets": {"test": BUN_TEST, "test:ci": BUN_TEST_MARKED}})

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

    def test_python_init_keeps_the_file_reads_no_schema_and_has_no_declaration_key(self):
        # §S1.8 / AC1: a manifest naming an absent schema would draw a warning if it were read.
        crucible = self.home / ".crucible"
        crucible.mkdir(parents=True, exist_ok=True)
        (crucible / "crucible-clients.json").write_text(json.dumps({
            "clients": {}, "declaration_schema": {"path": str(crucible / "absent.json"),
                                                  "version": 13}}), encoding="utf-8")
        self.write("crucible.toml", self.EXISTING)
        axi = self.init_ok("python")
        self.assertEqual(self.text("crucible.toml"),
                         self.EXISTING + 'skip = ["push", "pr", "ci"]\n')
        self.assertNotIn("declaration", axi)
        self.assertEqual([w for w in axi.get("warnings") or [] if "absent.json" in w], [])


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


class AgentsHelpNamesTheOwnershipExceptionTest(unittest.TestCase):
    """§S4.3 (P11): the ``agents`` help says its declaration edits to the project's own
    ``package.json``, ``crucible.toml`` and ``vitest.config.*`` are the exception to the marker
    rule, and that ``--force-managed`` has no effect on them — read from the real ``--help``."""

    def test_agents_help_names_the_three_files_and_force_managed_in_one_sentence(self):
        result = run_module("agents", "--help")
        self.assertEqual(result.returncode, 0, result.stderr)
        flat = " ".join(result.stdout.split())
        sentences = [s for s in flat.split(". ") if "package.json" in s]
        hits = [s for s in sentences
                if all(name in s for name in ("crucible.toml", "vitest.config", "--force-managed"))]
        self.assertEqual(len(hits), 1, f"§S4.3: one sentence names the exception; {flat!r}")


if __name__ == "__main__":
    unittest.main()
