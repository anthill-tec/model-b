"""What the test-declaration step detects (CR-MDB-099 §S3.1, §S5).

The three pure functions the step is built on, each asserted on its own output:

- :func:`modelb_axi.declaration.parse_script` — ``parse_script(body) -> list[list[str]] | None``:
  a script body split into commands on ``&&``, ``||``, ``;`` and ``|``, each command split with
  ``shlex``, its leading environment assignments dropped and then one runner prefix (``bunx``,
  ``npx``, ``bun x``, ``bun run``, ``pnpm exec``, ``yarn``) (§S3.1 "Parsing"). ``None`` when a
  command does not split.
- :func:`modelb_axi.declaration.detect_script` — ``detect_script(name, body, *,
  rel="package.json") -> {"entry", "followups"}``: the bun entry §S3.1's table yields for one
  script, or ``entry`` ``None`` (§S3.1's precedence, bun-test-last, watch and not-recognised
  rules). A follow-up names the script and the file ``rel``.
- :func:`modelb_axi.declaration.wire_vitest` — ``wire_vitest(text) -> str | None``: a
  ``vitest.config.*`` text with Crucible's reporter line inserted when it has §S5.4's one
  recognised shape; the text itself when it already names ``vitest-crucible.ts`` (§S5.3);
  ``None`` for any other shape (§S5.5).

Nothing those three read is a schema or a file: every input is a string (§S9 hermetic).

The arduino declaration (CR-MDB-110 §S1, §S2), asserted on the step's own output:

- :func:`modelb_axi.declaration.firmware_directory` — ``firmware_directory(root, value) ->
  {"directory", "followups"}``: the firmware directory the root ``.env``'s
  ``ARDUINO_CRUCIBLE_PROJECT_DIR`` value names, relative to ``root`` (``""`` the root itself), or
  ``directory`` ``None`` with one follow-up naming the value (§S1; AC1). ``FirmwareDirectoryTest``.
- :func:`modelb_axi.declaration.plan` with ``"arduino"`` among its stacks, and its
  ``arduino_project_dir`` keyword (the ``.env`` value, ``None`` when unset): the
  ``[targets."<place>/<target>"]`` entries it writes into ``crucible.toml``, its follow-ups and its
  warnings. ``ArduinoFirmwareStepTest`` (§S1 at the step; AC1), ``ArduinoDetectionTest`` (§S2.1–
  §S2.2; AC2), ``ArduinoStreamRuleTest`` (§S2.3, R1; AC3), ``ArduinoReadAndSchemaGapTest``
  (§S2.4–§S2.5; AC4) and ``ArduinoBesideRustTest`` (§S2.6; AC5's writer half).

The Maven declaration (CR-MDB-111 §S1), for the stacks ``java`` and ``quarkus``: ``plan``'s
``crucible.toml`` text, ``declaration`` and warnings, with its ``maven_dir`` keyword carrying the
root ``.env``'s ``CRUCIBLE_MAVEN_DIR`` value (``None`` when unset). ``MavenDirectoryTest`` (§S1.1;
AC1), ``MavenTierDetectionTest`` (§S1.2, R1; AC1), ``MavenSchemaEntryTest`` (§S1.3; AC2),
``MavenKeyOwnershipTest`` (§S1.4–§S1.5, R2; AC3) and ``MavenUpgradeTest`` (§S2.2 at the step;
AC4).

The python declaration (CR-MDB-112 §S1, §S2), for the stack ``python``: ``plan``'s ``crucible.toml``
text (the ``[python] runner`` it writes), ``declaration`` and warnings, and the one follow-up that
proposes the project's ``[targets."<tier>/<pkg>"]`` suites, never writing them (R4).
``PythonRunnerSignalTest`` (§S1.1–§S1.2, R1; AC1), ``PythonRunnerLeftTest`` (§S1.2; AC1),
``PythonRunnerReadFaultTest`` (§S1.1; AC1), ``PythonSchemaGapTest`` (§S1.3, §S2.3; AC3's step half),
``PythonSuiteProposalTest`` (§S2.1–§S2.5, R2–R4; AC2) and ``PythonSuiteOwnershipTest`` (§S2.4,
R3; AC2).

Those build their own project tree and schema (``tests._helpers.declaration_schema_fixture``,
``write_declaration_manifest``) under a ``tempfile`` directory; none reads the real home.
"""

import re
import shutil
import tempfile
import tomllib
import unittest
from pathlib import Path

from modelb_axi import declaration
from tests._helpers import (
    declaration_schema_fixture,
    proposed_toml,
    write_declaration_manifest,
)

#: The stream form every non-bun-test bun entry declares (§S1.4).
STREAM = {"codec": "crucible-events", "path": "env:CRUCIBLE_STREAM"}
BUN_TEST = {"framework": "bun-test", "junit": "flag"}
VITEST = {"framework": "vitest", "stream": STREAM}
PLAYWRIGHT = {"framework": "playwright", "stream": STREAM}
PLAYWRIGHT_BDD = {"framework": "playwright-bdd", "stream": STREAM}

#: §S5.4: the line the step inserts, verbatim.
VITEST_LINE = ('reporters: process.env.CRUCIBLE_REPORTERS ? ["default", '
               '`${process.env.CRUCIBLE_REPORTERS}/vitest-crucible.ts`] : ["default"],')


class ScriptParseTest(unittest.TestCase):
    """§S3.1 "Parsing": separators, environment assignments, runner prefixes."""

    def test_single_command_is_split_with_shlex(self):
        self.assertEqual(declaration.parse_script("bun test"), [["bun", "test"]])

    def test_quoted_argument_stays_one_word(self):
        self.assertEqual(declaration.parse_script('vitest run "src/a b.test.ts"'),
                         [["vitest", "run", "src/a b.test.ts"]])

    def test_each_separator_splits_commands(self):
        for body, expected in (
            ("tsc --noEmit && vitest run", [["tsc", "--noEmit"], ["vitest", "run"]]),
            ("lint || vitest run", [["lint"], ["vitest", "run"]]),
            ("build; bun test", [["build"], ["bun", "test"]]),
            ("bun test | tee out.txt", [["bun", "test"], ["tee", "out.txt"]]),
            ("a && b || c ; d | e", [["a"], ["b"], ["c"], ["d"], ["e"]]),
        ):
            with self.subTest(body=body):
                self.assertEqual(declaration.parse_script(body), expected)

    def test_leading_environment_assignments_are_dropped(self):
        self.assertEqual(
            declaration.parse_script("CI=1 NODE_OPTIONS=--max-old-space-size=4096 vitest run"),
            [["vitest", "run"]])

    def test_an_assignment_after_the_executable_is_an_argument(self):
        self.assertEqual(declaration.parse_script("vitest run MODE=ci"),
                         [["vitest", "run", "MODE=ci"]])

    def test_each_runner_prefix_is_dropped(self):
        for body, expected in (
            ("bunx vitest run", ["vitest", "run"]),
            ("npx playwright test", ["playwright", "test"]),
            ("bun x bddgen", ["bddgen"]),
            ("bun run vitest run", ["vitest", "run"]),
            ("pnpm exec vitest", ["vitest"]),
            ("yarn vitest run", ["vitest", "run"]),
        ):
            with self.subTest(body=body):
                self.assertEqual(declaration.parse_script(body), [expected])

    def test_assignments_are_dropped_before_the_prefix(self):
        self.assertEqual(declaration.parse_script("CI=1 npx vitest run"), [["vitest", "run"]])

    def test_only_one_runner_prefix_is_dropped(self):
        self.assertEqual(declaration.parse_script("npx bunx vitest"), [["bunx", "vitest"]])

    def test_bun_test_is_not_a_runner_prefix(self):
        self.assertEqual(declaration.parse_script("bun test --bail"), [["bun", "test", "--bail"]])

    def test_a_command_that_does_not_split_gives_none(self):
        self.assertIsNone(declaration.parse_script('vitest run "unclosed'))


class _DetectCase(unittest.TestCase):

    def detect(self, body: str, name: str = "test", rel: str = "package.json") -> dict:
        return declaration.detect_script(name, body, rel=rel)

    def assert_one_followup(self, result: dict, *parts: str) -> None:
        followups = result["followups"]
        self.assertEqual(len(followups), 1, f"exactly one follow-up; got {followups!r}")
        for part in parts:
            self.assertIn(part, followups[0], f"the follow-up names {part!r}; got {followups!r}")


class ScriptTableRowsTest(_DetectCase):
    """§S3.1: each row of the table yields its entry, with no follow-up."""

    def test_each_row_yields_its_entry(self):
        for body, entry in (
            ("bun test", BUN_TEST),
            ("bun test --coverage src", BUN_TEST),
            ("tsc --noEmit && bun test", BUN_TEST),
            ("vitest", VITEST),
            ("vitest run", VITEST),
            ("npx vitest run --coverage", VITEST),
            ("CI=1 bunx vitest run", VITEST),
            ("playwright test", PLAYWRIGHT),
            ("bunx playwright test --project=chromium", PLAYWRIGHT),
            ("bddgen", PLAYWRIGHT_BDD),
            ("playwright-bdd", PLAYWRIGHT_BDD),
        ):
            with self.subTest(body=body):
                self.assertEqual(self.detect(body)["entry"], entry)

    def test_a_redirect_is_part_of_its_command(self):
        # §S3.1 "Parsing": ``&`` is not a separator, so ``2>&1`` leaves bun test the last command.
        self.assertEqual(self.detect("bun test 2>&1"), {"entry": BUN_TEST, "followups": []})

    def test_bun_test_and_vitest_rows_draw_no_followup(self):
        for body in ("bun test", "vitest run"):
            with self.subTest(body=body):
                self.assertEqual(self.detect(body)["followups"], [])


class ScriptPrecedenceTest(_DetectCase):
    """§S3.1 "Precedence": bddgen with playwright test is playwright-bdd; any other two
    different recognised commands are not declared."""

    def test_bddgen_then_playwright_test_is_playwright_bdd(self):
        for body in ("bddgen && playwright test", "npx bddgen && npx playwright test --headed",
                     "playwright-bdd && playwright test"):
            with self.subTest(body=body):
                self.assertEqual(self.detect(body)["entry"], PLAYWRIGHT_BDD)

    def test_two_different_frameworks_are_not_declared(self):
        for body in ("vitest run && playwright test", "playwright test; vitest run"):
            with self.subTest(body=body):
                self.assertIsNone(self.detect(body)["entry"])


class BunTestLastTest(_DetectCase):
    """§S3.1 "bun-test only last": the client appends its report flags to the end."""

    def test_bun_test_before_another_command_is_not_declared_with_a_followup(self):
        result = self.detect("bun test && echo done", name="test:unit")
        self.assertIsNone(result["entry"])
        self.assert_one_followup(result, '"test:unit"', "package.json")

    def test_the_followup_names_the_file_given(self):
        result = self.detect("bun test | tee log.txt", name="test", rel="web/package.json")
        self.assertIsNone(result["entry"])
        self.assert_one_followup(result, '"test"', "web/package.json")


class WatchModeTest(_DetectCase):
    """§S3.1 "No watch mode": ``--watch``, ``vitest watch``, ``vitest dev`` and ``--ui``."""

    def test_watch_and_ui_scripts_are_not_declared(self):
        for body in ("vitest --watch", "vitest watch", "vitest dev", "bunx vitest dev --port 1",
                     "bun test --watch", "playwright test --ui", "vitest --ui"):
            with self.subTest(body=body):
                self.assertIsNone(self.detect(body)["entry"])


class NotRecognisedTest(_DetectCase):
    """§S3.1 "Not recognised": no recognised command, no entry, a follow-up naming the script."""

    def test_unrecognised_script_gets_a_followup_naming_it(self):
        for body in ("jest", "echo no tests", "bun run test:unit", 'vitest run "unclosed'):
            with self.subTest(body=body):
                result = self.detect(body, name="test:legacy")
                self.assertIsNone(result["entry"])
                self.assert_one_followup(result, '"test:legacy"', "package.json")


# ----------------------------------------------------------------------------- §S5 ----

class VitestWiringTest(unittest.TestCase):
    """§S5.3–§S5.5: the one recognised shape gets the line, at the next non-blank line's
    indentation, as the first line inside ``test: {``."""

    RECOGNISED = (
        'import { defineConfig } from "vitest/config";\n'
        "\n"
        "export default defineConfig({\n"
        "  plugins: [],\n"
        "  test: {\n"
        '    include: ["src/**/*.test.ts"],\n'
        "    environment: \"node\",\n"
        "  },\n"
        "});\n"
    )

    def test_recognised_shape_gets_the_line_first_inside_test(self):
        expected = self.RECOGNISED.replace(
            "  test: {\n", "  test: {\n    " + VITEST_LINE + "\n", 1)
        self.assertEqual(declaration.wire_vitest(self.RECOGNISED), expected)

    def test_indentation_is_the_next_non_blank_lines(self):
        before = ("export default defineConfig({\n"
                  "\ttest: {\n"
                  "\n"
                  "\t\t\tglobals: true,\n"
                  "\t},\n"
                  "})\n")
        after = ("export default defineConfig({\n"
                 "\ttest: {\n"
                 "\t\t\t" + VITEST_LINE + "\n"
                 "\n"
                 "\t\t\tglobals: true,\n"
                 "\t},\n"
                 "})\n")
        self.assertEqual(declaration.wire_vitest(before), after)

    def test_already_wired_file_is_returned_unchanged(self):
        wired = self.RECOGNISED.replace(
            "  test: {\n", '  test: {\n    reporters: ["default", "./vitest-crucible.ts"],\n', 1)
        self.assertEqual(declaration.wire_vitest(wired), wired)

    def test_already_wired_file_of_another_shape_is_returned_unchanged(self):
        wired = 'export default { test: { reporters: ["vitest-crucible.ts"] } }\n'
        self.assertEqual(declaration.wire_vitest(wired), wired)

    def test_empty_test_block_is_another_shape(self):
        text = "export default defineConfig({\n  test: {\n\n  },\n});\n"
        self.assertIsNone(declaration.wire_vitest(text))

    def test_existing_reporters_line_is_another_shape(self):
        text = self.RECOGNISED.replace(
            "    environment: \"node\",\n", "    reporters: [\"verbose\"],\n", 1)
        self.assertIsNone(declaration.wire_vitest(text))

    def test_two_define_config_lines_are_another_shape(self):
        text = self.RECOGNISED + "export const other = defineConfig({\n  test: {\n    a: 1,\n  },\n});\n"
        self.assertIsNone(declaration.wire_vitest(text))

    def test_no_test_block_is_another_shape(self):
        text = "export default defineConfig({\n  plugins: [],\n});\n"
        self.assertIsNone(declaration.wire_vitest(text))

    def test_test_block_before_define_config_is_another_shape(self):
        text = ("const base = {\n  test: {\n    globals: true,\n  },\n};\n"
                "export default defineConfig({\n  ...base,\n});\n")
        self.assertIsNone(declaration.wire_vitest(text))

    def test_config_without_define_config_is_another_shape(self):
        text = "export default {\n  test: {\n    globals: true,\n  },\n};\n"
        self.assertIsNone(declaration.wire_vitest(text))


# ------------------------------------------------------- the arduino declaration (CR-MDB-110) ----

#: The entry the installed schema's arduino part names (§S2.5), as the fixture models it.
ARDUINO = {"framework": "arduino-native", "stream": dict(STREAM)}
#: That entry's fields as the writer renders them inside its ``[targets."<key>"]`` table.
ARDUINO_FIELDS = ('framework = "arduino-native"\n'
                  'stream = { codec = "crucible-events", path = "env:CRUCIBLE_STREAM" }\n')
#: A ``crucible.toml`` the step starts from.
GATE_TOML = '[gate]\nskip = ["push", "pr", "ci"]\n'


def arduino_makefile(*rules: str, stream: bool = True) -> str:
    """A firmware place's ``Makefile`` declaring each of ``rules`` at the start of a line; with
    ``stream`` its recipes hand the binary the file ``CRUCIBLE_STREAM`` names."""
    recipe = ('\t./build/host_tests --events "$(CRUCIBLE_STREAM)"\n' if stream
              else "\t./build/host_tests\n")
    return ".PHONY: " + " ".join(rules) + "\n\n" + "".join(f"{rule}:\n{recipe}" for rule in rules)


def target_header(key: str) -> str:
    """The ``[targets."<key>"]`` header the writer gives a place key."""
    return f'[targets."{key}"]'


class _ArduinoProject(unittest.TestCase):
    """A project root and a home under one temporary directory; the schema is the fixture's,
    written to the home's Crucible manifest when the step runs, so a test may change it first."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="mdb-arduino-declaration-")).resolve()
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.home = self.tmp / "home"
        self.root = self.tmp / "proj"
        self.root.mkdir()
        self.schema = declaration_schema_fixture()

    def place(self, rel: str, content: str | bytes = "") -> Path:
        path = self.root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        if isinstance(content, bytes):
            path.write_bytes(content)
        else:
            path.write_text(content, encoding="utf-8")
        return path

    def step(self, *, verb: str = "init", stacks=("arduino",), text: str | None = GATE_TOML,
             **kwargs) -> dict:
        write_declaration_manifest(self.home, self.schema)
        return declaration.plan(self.root, list(stacks), verb=verb, crucible_toml=text,
                                home=self.home, **kwargs)

    def targets(self, result: dict) -> dict:
        self.assertIsNotNone(result["crucible_toml"],
                             f"the step left crucible.toml as it is: {result['declaration']}, "
                             f"{result['warnings']}")
        return tomllib.loads(result["crucible_toml"]).get("targets", {})

    def followups(self, result: dict) -> list:
        return result["declaration"]["followups"]


class FirmwareDirectoryTest(_ArduinoProject):
    """§S1 (AC1): the firmware directory the ``.env`` value names, normalised, and each value that
    names no usable one refused with exactly one follow-up naming it."""

    def resolve(self, value):
        return declaration.firmware_directory(self.root, value)

    def assert_refused(self, value: str) -> None:
        result = self.resolve(value)
        self.assertIsNone(result["directory"])
        self.assertEqual(len(result["followups"]), 1, result["followups"])
        self.assertIn(value, result["followups"][0])

    def test_an_unset_value_is_the_project_root(self):
        self.assertEqual(self.resolve(None), {"directory": "", "followups": []})

    def test_empty_dot_and_dot_slash_are_the_project_root(self):
        for value in ("", ".", "./"):
            with self.subTest(value=value):
                self.assertEqual(self.resolve(value), {"directory": "", "followups": []})

    def test_a_sub_project_holding_an_env_is_the_firmware_directory(self):
        self.place("fw/.env", "PROJECT_ACRONYM=FW\n")
        self.assertEqual(self.resolve("fw"), {"directory": "fw", "followups": []})

    def test_a_trailing_slash_is_dropped(self):
        self.place("fw/.env", "PROJECT_ACRONYM=FW\n")
        self.assertEqual(self.resolve("fw/"), {"directory": "fw", "followups": []})

    def test_a_missing_directory_is_refused(self):
        self.assert_refused("fw")

    def test_a_path_naming_a_file_is_refused(self):
        self.place("fw", "not a directory\n")
        self.assert_refused("fw")

    def test_a_path_resolving_outside_the_root_is_refused(self):
        outside = self.tmp / "fw"
        outside.mkdir()
        (outside / ".env").write_text("PROJECT_ACRONYM=FW\n", encoding="utf-8")
        self.assert_refused("../fw")

    def test_a_directory_whose_name_starts_with_two_dots_inside_the_root_is_accepted(self):
        self.place("..fw/.env", "PROJECT_ACRONYM=FW\n")
        self.assertEqual(self.resolve("..fw"), {"directory": "..fw", "followups": []})

    def test_an_absolute_path_is_refused_even_inside_the_root(self):
        self.place("fw/.env", "PROJECT_ACRONYM=FW\n")
        self.assert_refused(str(self.root / "fw"))

    def test_a_sub_project_with_no_env_is_refused(self):
        (self.root / "fw").mkdir()
        self.assert_refused("fw")


class ArduinoFirmwareStepTest(_ArduinoProject):
    """§S1 at the step (AC1): the root is the firmware directory when the value is unset, ``.`` or
    ``./``; a value naming no usable directory gives exactly one follow-up naming it and declares
    nothing arduino, though the root's own Makefile writes the stream."""

    def setUp(self):
        super().setUp()
        self.place("tests/native/Makefile", arduino_makefile("junit"))

    def test_the_root_is_the_firmware_directory_for_an_unset_dot_or_dot_slash_value(self):
        for value in (None, ".", "./"):
            with self.subTest(value=value):
                result = self.step(arduino_project_dir=value)
                self.assertEqual(self.targets(result), {"tests/native/junit": ARDUINO})
                self.assertEqual(self.followups(result), [])

    def test_a_value_naming_no_usable_directory_declares_nothing_arduino(self):
        self.place("afile", "not a directory\n")
        self.place("noenv/tests/native/Makefile", arduino_makefile("junit"))
        outside = self.tmp / "fw"
        outside.mkdir()
        (outside / ".env").write_text("PROJECT_ACRONYM=FW\n", encoding="utf-8")
        self.place("inside/.env", "PROJECT_ACRONYM=FW\n")
        for value in ("missing", "afile", "../fw", str(self.root / "inside"), "noenv"):
            with self.subTest(value=value):
                result = self.step(arduino_project_dir=value)
                self.assertIsNone(result["crucible_toml"])
                self.assertEqual(len(self.followups(result)), 1, self.followups(result))
                self.assertIn(value, self.followups(result)[0])
                self.assertEqual(result["warnings"], [])


class ArduinoDetectionTest(_ArduinoProject):
    """§S2.1–§S2.2 (AC2): a place's ``junit`` rule and ``tests/native``'s ``junit-<tier>`` rules,
    for the five tiers whose verbs run one, each yield one key holding exactly the schema's
    entry; any other rule, a place with no Makefile and a Makefile with no such rule yield none."""

    def test_places_and_tier_targets_yield_exactly_their_keys(self):
        self.place("tests/native/Makefile",
                   arduino_makefile("junit", "junit-module", "junit-regression", "junit-foo"))
        self.place("tests/hil/Makefile", arduino_makefile("junit"))
        result = self.step()
        self.assertEqual(self.targets(result), {"tests/native/junit": ARDUINO,
                                                "tests/native/junit-module": ARDUINO,
                                                "tests/hil/junit": ARDUINO})
        self.assertTrue(result["crucible_toml"].startswith(GATE_TOML), result["crucible_toml"])
        self.assertEqual(self.followups(result), [])
        self.assertEqual(result["warnings"], [])

    def test_one_key_is_appended_as_its_own_table(self):
        self.place("tests/native/Makefile", arduino_makefile("junit"))
        result = self.step()
        self.assertEqual(result["crucible_toml"],
                         GATE_TOML + "\n" + target_header("tests/native/junit") + "\n"
                         + ARDUINO_FIELDS)

    def test_each_tier_whose_verb_runs_a_declared_target_yields_a_native_key(self):
        tiers = ("unit", "module", "integration", "e2e", "bdd")
        self.place("tests/native/Makefile", arduino_makefile(*(f"junit-{t}" for t in tiers)))
        result = self.step()
        self.assertEqual(self.targets(result),
                         {f"tests/native/junit-{t}": ARDUINO for t in tiers})

    def test_the_sim_place_yields_its_junit_key(self):
        self.place("tests/sim/Makefile", arduino_makefile("junit"))
        self.assertEqual(self.targets(self.step()), {"tests/sim/junit": ARDUINO})

    def test_a_tier_rule_outside_tests_native_and_a_makefile_with_no_junit_yield_no_key(self):
        self.place("tests/native/Makefile", arduino_makefile("junit"))
        self.place("tests/sim/Makefile", arduino_makefile("all", "junit-unit"))
        self.place("tests/hil/Makefile", arduino_makefile("flash"))
        result = self.step()
        self.assertEqual(self.targets(result), {"tests/native/junit": ARDUINO})
        self.assertEqual(self.followups(result), [])
        self.assertEqual(result["warnings"], [])

    def test_a_place_with_no_makefile_yields_no_key(self):
        self.place("tests/native/main.cpp", "int main() { return 0; }\n")
        self.place("tests/hil/Makefile", arduino_makefile("junit"))
        result = self.step()
        self.assertEqual(self.targets(result), {"tests/hil/junit": ARDUINO})
        self.assertEqual(self.followups(result), [])

    def test_a_rule_is_a_line_beginning_with_its_target_then_a_colon(self):
        self.place("tests/native/Makefile",
                   ".PHONY: junit junit-module\n# junit: runs the host tests\n  junit:\n"
                   'junit-module :\n\t./build/host_tests --events "$(CRUCIBLE_STREAM)"\n')
        self.assertEqual(self.targets(self.step()), {"tests/native/junit-module": ARDUINO})


class ArduinoStreamRuleTest(_ArduinoProject):
    """§S2.3, R1 (AC3): a detected key is added only when its place's Makefile mentions
    ``CRUCIBLE_STREAM``; otherwise one follow-up per key gives its entry, the stream rule and
    ``modelb-axi migrate``. The verdict is per Makefile, and an ``include``d file is not read."""

    def assert_stream_followup(self, followups: list, key: str) -> None:
        named = [f for f in followups if target_header(key) in f]
        self.assertEqual(len(named), 1, followups)
        for name in ("arduino-native", "CRUCIBLE_STREAM", "test-end", "modelb-axi migrate"):
            self.assertIn(name, named[0])

    def test_a_makefile_without_the_stream_adds_no_entry_and_one_followup_per_key(self):
        self.place("tests/native/Makefile", arduino_makefile("junit", "junit-unit", stream=False))
        result = self.step()
        self.assertIsNone(result["crucible_toml"])
        self.assertEqual(len(self.followups(result)), 2, self.followups(result))
        self.assert_stream_followup(self.followups(result), "tests/native/junit")
        self.assert_stream_followup(self.followups(result), "tests/native/junit-unit")
        self.assertEqual(result["warnings"], [])

    def test_the_verdict_is_each_makefiles_own(self):
        self.place("tests/native/Makefile", arduino_makefile("junit", stream=False))
        self.place("tests/hil/Makefile", arduino_makefile("junit"))
        result = self.step()
        self.assertEqual(self.targets(result), {"tests/hil/junit": ARDUINO})
        self.assertEqual(len(self.followups(result)), 1, self.followups(result))
        self.assert_stream_followup(self.followups(result), "tests/native/junit")

    def test_an_included_makefile_is_not_followed(self):
        self.place("tests/native/Makefile",
                   "include stream.mk\n\n" + arduino_makefile("junit", stream=False))
        self.place("tests/native/stream.mk", 'EVENTS := "$(CRUCIBLE_STREAM)"\n')
        result = self.step()
        self.assertIsNone(result["crucible_toml"])
        self.assertEqual(len(self.followups(result)), 1, self.followups(result))
        self.assert_stream_followup(self.followups(result), "tests/native/junit")


class ArduinoReadAndSchemaGapTest(_ArduinoProject):
    """§S2.4–§S2.5 (AC4): an unreadable Makefile is warned and none of its keys added; the
    entry's values come from the schema, and a schema with no arduino part, or a ``framework``,
    ``stream.codec`` or ``stream.path`` not naming exactly one value, declares nothing arduino with
    one warning."""

    def arduino_fields(self) -> dict:
        return self.schema["stacks"]["arduino"]["entry"]["fields"]

    def test_an_unreadable_makefile_is_warned_and_its_keys_are_not_added(self):
        self.place("tests/native/Makefile",
                   b"junit:\n\t./build/host_tests \xff\xfe $(CRUCIBLE_STREAM)\n")
        self.place("tests/hil/Makefile", arduino_makefile("junit"))
        result = self.step()
        self.assertEqual(self.targets(result), {"tests/hil/junit": ARDUINO})
        self.assertEqual(len(result["warnings"]), 1, result["warnings"])
        self.assertIn("tests/native/Makefile", result["warnings"][0])
        self.assertEqual(self.followups(result), [])

    def test_a_schema_with_no_arduino_part_declares_nothing_arduino(self):
        self.place("tests/native/Makefile", arduino_makefile("junit"))
        del self.schema["stacks"]["arduino"]
        result = self.step()
        self.assertIsNone(result["crucible_toml"])
        self.assertEqual(len(result["warnings"]), 1, result["warnings"])
        self.assertIn("arduino", result["warnings"][0])
        self.assertEqual(self.followups(result), [])

    def test_a_value_the_schema_does_not_name_exactly_once_declares_nothing_arduino(self):
        self.place("tests/native/Makefile", arduino_makefile("junit"))
        cases = {
            "two frameworks": lambda f: f["framework"].update(
                values=["arduino-native", "arduino-sim"]),
            "two codecs": lambda f: f["stream"]["fields"]["codec"].update(
                values=["crucible-events", "crucible-events-v2"]),
            "a board-listed codec": lambda f: f["stream"]["fields"]["codec"].update(
                values={"board-listed": "codecs.stream"}),
            "two paths": lambda f: f["stream"]["fields"]["path"].update(
                values=["env:CRUCIBLE_STREAM", "env:OTHER_STREAM"]),
        }
        for label, cut in cases.items():
            with self.subTest(label):
                self.schema = declaration_schema_fixture()
                cut(self.arduino_fields())
                result = self.step()
                self.assertIsNone(result["crucible_toml"])
                self.assertEqual(len(result["warnings"]), 1, result["warnings"])
                self.assertIn("arduino", result["warnings"][0])
                self.assertEqual(self.followups(result), [])

    def test_a_different_single_codec_is_the_one_written(self):
        self.place("tests/native/Makefile", arduino_makefile("junit"))
        self.arduino_fields()["stream"]["fields"]["codec"]["values"] = ["crucible-events-v2"]
        result = self.step()
        self.assertEqual(self.targets(result), {"tests/native/junit": {
            "framework": "arduino-native",
            "stream": {"codec": "crucible-events-v2", "path": "env:CRUCIBLE_STREAM"}}})
        self.assertEqual(result["warnings"], [])


class ArduinoBesideRustTest(_ArduinoProject):
    """§S2.6 (AC5's writer half): with the firmware at the root and stacks ``rust,arduino``, one
    ``crucible.toml`` holds both stacks' entries — a ``<place>/<target>`` key is arduino's and
    rust's step skips it, any other key stays rust's, and an existing rust entry is unchanged.
    An existing entry the writer cannot edit in place leaves the whole file unwritten."""

    def test_agents_gives_each_stack_its_own_entries_in_one_file(self):
        self.place("tests/native/Makefile", arduino_makefile("junit"))
        text = ('[targets.default]\nframework = "nextest"\n\n'
                '[targets."tests/native/junit"]\njunit = "flag"\n\n'
                '[targets.ci]\njunit = "flag"\n')
        result = self.step(verb="agents", stacks=("rust", "arduino"), text=text)
        self.assertEqual(result["crucible_toml"],
                         '[targets.default]\nframework = "nextest"\n\n'
                         '[targets."tests/native/junit"]\n' + ARDUINO_FIELDS + "\n"
                         '[targets.ci]\nframework = "nextest"\n')
        self.assertEqual(self.followups(result), [])
        self.assertEqual(result["warnings"], [])

    def test_init_declares_both_stacks_into_one_file(self):
        self.place("tests/native/Makefile", arduino_makefile("junit"))
        result = self.step(stacks=("rust", "arduino"))
        self.assertEqual(self.targets(result), {"default": {"framework": "nextest"},
                                                "tests/native/junit": ARDUINO})
        self.assertTrue(result["crucible_toml"].startswith(GATE_TOML), result["crucible_toml"])

    def test_without_arduino_among_the_stacks_a_place_key_stays_rusts(self):
        text = '[targets."tests/native/junit"]\njunit = "flag"\n'
        result = self.step(verb="agents", stacks=("rust",), text=text)
        self.assertEqual(result["crucible_toml"],
                         '[targets."tests/native/junit"]\nframework = "nextest"\n')

    def test_with_the_firmware_in_a_sub_project_the_roots_place_key_stays_rusts(self):
        self.place("fw/.env", "PROJECT_ACRONYM=FW\n")
        self.place("fw/tests/native/Makefile", arduino_makefile("junit"))
        text = '[targets."tests/native/junit"]\njunit = "flag"\n'
        result = self.step(verb="agents", stacks=("rust", "arduino"), text=text,
                           arduino_project_dir="fw")
        self.assertEqual(result["crucible_toml"],
                         '[targets."tests/native/junit"]\nframework = "nextest"\n')

    def test_an_entry_with_a_stream_sub_table_leaves_the_file_unwritten(self):
        self.place("tests/native/Makefile", arduino_makefile("junit"))
        self.place("tests/hil/Makefile", arduino_makefile("junit"))
        text = ('[targets."tests/hil/junit"]\njunit = "flag"\n\n'
                '[targets."tests/native/junit"]\nframework = "arduino-native"\n\n'
                '[targets."tests/native/junit".stream]\ncodec = "junit-xml"\n'
                'path = "env:CRUCIBLE_STREAM"\n')
        result = self.step(verb="agents", text=text)
        self.assertIsNone(result["crucible_toml"])
        self.assertEqual(len(self.followups(result)), 1, self.followups(result))
        self.assertIn(target_header("tests/native/junit"), self.followups(result)[0])


# --------------------------------------------------------- the maven declaration (CR-MDB-111) ----

#: The entry the installed schema's maven part names (§S1.3), as the fixture models it.
MAVEN = {"framework": "surefire", "console": "surefire-console"}
#: R1: the tiers every Maven project gets, with or without a pom.
FOUR_TIERS = {tier: MAVEN for tier in ("unit", "module", "integration", "regression")}
#: The entry rust's step declares (CR-MDB-099 §S3.7).
NEXTEST = {"framework": "nextest"}

#: A real Quarkus ``pom.xml``: the Maven POM namespace decorates every tag, and it declares the
#: profiles ``e2e``, ``bdd`` and ``native`` (AC1).
NAMESPACED_POM = """\
<?xml version="1.0" encoding="UTF-8"?>
<project xmlns="http://maven.apache.org/POM/4.0.0"
         xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance"
         xsi:schemaLocation="http://maven.apache.org/POM/4.0.0 https://maven.apache.org/xsd/maven-4.0.0.xsd">
  <modelVersion>4.0.0</modelVersion>
  <groupId>org.acme</groupId>
  <artifactId>shop</artifactId>
  <version>1.0.0-SNAPSHOT</version>
  <properties>
    <quarkus.platform.version>3.15.1</quarkus.platform.version>
  </properties>
  <build>
    <plugins>
      <plugin>
        <artifactId>maven-surefire-plugin</artifactId>
        <version>3.5.0</version>
      </plugin>
    </plugins>
  </build>
  <profiles>
    <profile>
      <id>e2e</id>
      <properties>
        <skipITs>false</skipITs>
      </properties>
    </profile>
    <profile>
      <id>bdd</id>
    </profile>
    <profile>
      <id>native</id>
      <activation>
        <property>
          <name>native</name>
        </property>
      </activation>
      <properties>
        <quarkus.native.enabled>true</quarkus.native.enabled>
      </properties>
    </profile>
  </profiles>
</project>
"""


def pom(*profile_ids: str, extra: str = "") -> str:
    """A plain ``pom.xml`` (no namespace) declaring a ``<profile>`` for each of ``profile_ids``,
    with ``extra`` inside ``<project>``."""
    profiles = "".join(f"    <profile>\n      <id>{profile}</id>\n    </profile>\n"
                       for profile in profile_ids)
    block = f"  <profiles>\n{profiles}  </profiles>\n" if profile_ids else ""
    return ("<project>\n  <modelVersion>4.0.0</modelVersion>\n  <artifactId>shop</artifactId>\n"
            f"{extra}{block}</project>\n")


_TOML_LINE = re.compile(r'^(?:\[.*\]|[A-Za-z0-9_"-]+ = .*)$')


def toml_in(followup: str) -> dict:
    """The TOML a follow-up holds: its lines from the first ``[targets.`` header up to the first
    line that is no header and no ``key = value`` line, parsed (``{}`` when it holds none)."""
    lines = followup.splitlines()
    start = next((i for i, line in enumerate(lines) if line.startswith("[targets.")), None)
    if start is None:
        return {}
    block = []
    for line in lines[start:]:
        if not _TOML_LINE.match(line):
            break
        block.append(line)
    return tomllib.loads("\n".join(block) + "\n")


class _MavenProject(_ArduinoProject):
    """The same temporary project and home, the step run for a Maven stack (``quarkus`` unless a
    test names another). The root ``.env``'s ``CRUCIBLE_MAVEN_DIR`` value reaches the step as
    ``plan``'s ``maven_dir`` keyword (``None`` when unset), as ``arduino_project_dir`` does for
    arduino."""

    def step(self, *, verb: str = "init", stacks=("quarkus",), text: str | None = GATE_TOML,
             **kwargs) -> dict:
        return super().step(verb=verb, stacks=stacks, text=text, **kwargs)

    def assert_left(self, result: dict) -> None:
        """The step leaves ``crucible.toml`` as it is, listed in ``unchanged``, with no message."""
        self.assertIsNone(result["crucible_toml"])
        self.assertEqual(result["declaration"]["unchanged"], ["crucible.toml"])
        self.assertEqual(result["declaration"]["written"], [])
        self.assertEqual(self.followups(result), [])
        self.assertEqual(result["warnings"], [])


class MavenDirectoryTest(_MavenProject):
    """§S1.1 (AC1): the Maven directory is the one the root ``.env``'s ``CRUCIBLE_MAVEN_DIR``
    names, relative to the root, else the root; a refused value gives exactly one follow-up
    naming it, holding the ``e2e`` and ``bdd`` entries to add by hand, and no pom is read."""

    def setUp(self):
        super().setUp()
        self.place("pom.xml", pom("bdd"))
        self.place("backend/pom.xml", pom("e2e"))

    def test_an_unset_or_empty_value_reads_the_roots_pom(self):
        for value in (None, ""):
            with self.subTest(value=value):
                result = self.step(maven_dir=value)
                self.assertEqual(self.targets(result), FOUR_TIERS | {"bdd": MAVEN})
                self.assertEqual(self.followups(result), [])
                self.assertEqual(result["warnings"], [])

    def test_a_relative_value_reads_only_that_directorys_pom(self):
        result = self.step(maven_dir="backend")
        self.assertEqual(self.targets(result), FOUR_TIERS | {"e2e": MAVEN})
        self.assertEqual(self.followups(result), [])
        self.assertEqual(result["warnings"], [])

    def test_each_refused_value_declares_only_the_four_tiers_and_gives_e2e_and_bdd_by_hand(self):
        self.place("afile", "not a directory\n")
        self.place('"backend"/pom.xml', pom("e2e", "bdd"))
        outside = self.tmp / "elsewhere"
        outside.mkdir()
        (outside / "pom.xml").write_text(pom("e2e", "bdd"), encoding="utf-8")
        cases = {
            "an absolute value, though inside the root": str(self.root / "backend"),
            "a value resolving outside the root": "../elsewhere",
            "a value naming a missing directory": "nowhere",
            "a value naming a file": "afile",
            "a value in double quotes": '"backend"',
        }
        for label, value in cases.items():
            with self.subTest(label, value=value):
                result = self.step(maven_dir=value)
                self.assertEqual(self.targets(result), FOUR_TIERS)
                followups = self.followups(result)
                self.assertEqual(len(followups), 1, followups)
                self.assertIn("CRUCIBLE_MAVEN_DIR", followups[0])
                self.assertIn(value.strip('"'), followups[0])
                self.assertEqual(toml_in(followups[0]),
                                 {"targets": {"e2e": MAVEN, "bdd": MAVEN}})
                self.assertEqual(result["warnings"], [])


class MavenTierDetectionTest(_MavenProject):
    """§S1.2, R1 (AC1): ``unit``, ``module``, ``integration`` and ``regression`` always; ``e2e`` and
    ``bdd`` only for a ``<profile>`` whose ``<id>`` is the tier, the pom parsed as XML whatever its
    namespace; a pom that cannot be read or does not parse is warned once and adds nothing. Both
    Maven stacks, ``java`` and ``quarkus``, run the step."""

    def test_with_no_pom_each_maven_stack_gets_the_four_tiers(self):
        for stacks in (("quarkus",), ("java",)):
            with self.subTest(stacks=stacks):
                result = self.step(stacks=stacks)
                self.assertEqual(self.targets(result), FOUR_TIERS)
                self.assertTrue(result["crucible_toml"].startswith(GATE_TOML),
                                result["crucible_toml"])
                self.assertEqual(result["declaration"]["written"], ["crucible.toml"])
                self.assertEqual(self.followups(result), [])
                self.assertEqual(result["warnings"], [])

    def test_a_namespaced_pom_with_e2e_bdd_and_native_profiles_gives_exactly_six_tiers(self):
        self.place("pom.xml", NAMESPACED_POM)
        for stacks in (("quarkus",), ("java",)):
            with self.subTest(stacks=stacks):
                result = self.step(stacks=stacks)
                self.assertEqual(self.targets(result),
                                 FOUR_TIERS | {"e2e": MAVEN, "bdd": MAVEN})
                self.assertEqual(result["warnings"], [])

    def test_each_profile_adds_only_its_own_tier(self):
        for profile in ("e2e", "bdd"):
            with self.subTest(profile=profile):
                self.place("pom.xml", pom(profile, "native"))
                result = self.step()
                self.assertEqual(self.targets(result), FOUR_TIERS | {profile: MAVEN})

    def test_a_pom_without_those_profiles_gives_the_four_tiers(self):
        cases = {
            "no profiles": pom(),
            "other profiles": pom("native", "dev"),
            "the ids only in a comment": pom(extra="  <!-- <profiles><profile><id>e2e</id>"
                                                   "</profile></profiles> -->\n"),
            "the ids on what is not a profile": pom(
                extra="  <repositories>\n    <repository>\n      <id>e2e</id>\n"
                      "    </repository>\n  </repositories>\n  <modules>\n"
                      "    <module>bdd</module>\n  </modules>\n"),
        }
        for label, text in cases.items():
            with self.subTest(label):
                self.place("pom.xml", text)
                result = self.step()
                self.assertEqual(self.targets(result), FOUR_TIERS)
                self.assertEqual(result["warnings"], [])

    def test_a_pom_that_does_not_parse_is_warned_once_and_adds_nothing(self):
        self.place("pom.xml", "<project>\n  <profiles>\n    <profile><id>e2e</id>\n")
        result = self.step()
        self.assertEqual(self.targets(result), FOUR_TIERS)
        self.assertEqual(len(result["warnings"]), 1, result["warnings"])
        self.assertIn("pom.xml", result["warnings"][0])
        self.assertEqual(self.followups(result), [])

    def test_a_directory_named_pom_xml_is_warned_once_and_adds_nothing(self):
        (self.root / "pom.xml").mkdir()
        result = self.step()
        self.assertEqual(self.targets(result), FOUR_TIERS)
        self.assertEqual(len(result["warnings"]), 1, result["warnings"])
        self.assertIn("pom.xml", result["warnings"][0])
        self.assertEqual(self.followups(result), [])

    def test_an_unparsable_pom_in_the_maven_directory_is_named_by_its_path(self):
        self.place("backend/pom.xml", "<project><profiles>")
        result = self.step(maven_dir="backend")
        self.assertEqual(self.targets(result), FOUR_TIERS)
        self.assertEqual(len(result["warnings"]), 1, result["warnings"])
        self.assertIn("backend/pom.xml", result["warnings"][0])

    def test_migrate_detects_as_init_does(self):
        self.place("pom.xml", NAMESPACED_POM)
        result = self.step(verb="migrate")
        self.assertEqual(self.targets(result), FOUR_TIERS | {"e2e": MAVEN, "bdd": MAVEN})

    def test_agents_adds_no_tier_and_lists_the_file_unchanged(self):
        self.place("pom.xml", NAMESPACED_POM)
        self.assert_left(self.step(verb="agents"))


class MavenSchemaEntryTest(_MavenProject):
    """§S1.3 (AC2): ``framework`` and ``console`` are each the one value the schema's maven part
    lists; with no maven part, or a field that does not list exactly one value, one warning and
    nothing Maven."""

    def maven_fields(self) -> dict:
        return self.schema["stacks"]["maven"]["entry"]["fields"]

    def assert_nothing_maven(self, result: dict) -> None:
        self.assertIsNone(result["crucible_toml"])
        self.assertEqual(len(result["warnings"]), 1, result["warnings"])
        self.assertIn("maven", result["warnings"][0])
        self.assertEqual(self.followups(result), [])

    def test_a_schema_with_no_maven_part_declares_nothing_maven(self):
        del self.schema["stacks"]["maven"]
        self.assert_nothing_maven(self.step())

    def test_a_field_the_schema_does_not_list_exactly_once_declares_nothing_maven(self):
        cases = {
            "two consoles": lambda f: f["console"].update(
                values=["surefire-console", "surefire-console-v2"]),
            "two frameworks": lambda f: f["framework"].update(values=["surefire", "failsafe"]),
            "a board-listed console": lambda f: f["console"].update(
                values={"board-listed": "codecs.view"}),
            "no console field": lambda f: f.pop("console"),
        }
        for label, cut in cases.items():
            with self.subTest(label):
                self.schema = declaration_schema_fixture()
                cut(self.maven_fields())
                self.assert_nothing_maven(self.step())

    def test_a_different_single_console_is_the_one_written(self):
        self.maven_fields()["console"]["values"] = ["surefire-console-v2"]
        result = self.step()
        entry = {"framework": "surefire", "console": "surefire-console-v2"}
        self.assertEqual(self.targets(result),
                         {tier: entry for tier in ("unit", "module", "integration", "regression")})
        self.assertEqual(result["warnings"], [])


class MavenKeyOwnershipTest(_MavenProject):
    """§S1.4–§S1.5, R2 (AC3): a tier key holding another stack's entry, or one rust's step adds in
    the same run, is left and never passed to the writer — ``init`` and ``migrate`` name the tier
    and the stack in one follow-up, ``agents`` says nothing. A framework-less entry under a tier key
    is Maven's without rust among the stacks and rust's with it; any other framework-less entry is
    left. Every key Maven passes to the writer is mapped to maven beside arduino's keys."""

    NEXTEST_INTEGRATION = '[targets.integration]\nframework = "nextest"\n'
    CONSOLE_ONLY_UNIT = '[targets.unit]\nconsole = "surefire-console"\n'

    def test_init_and_migrate_leave_another_stacks_tier_and_name_it_once(self):
        text = GATE_TOML + "\n" + self.NEXTEST_INTEGRATION
        for verb in ("init", "migrate"):
            with self.subTest(verb=verb):
                result = self.step(verb=verb, text=text)
                self.assertEqual(self.targets(result), {"integration": NEXTEST, "unit": MAVEN,
                                                        "module": MAVEN, "regression": MAVEN})
                self.assertIn(self.NEXTEST_INTEGRATION, result["crucible_toml"])
                followups = self.followups(result)
                self.assertEqual(len(followups), 1, followups)
                self.assertIn("integration", followups[0])
                self.assertIn("rust", followups[0])
                self.assertEqual(result["warnings"], [])

    def test_the_followup_names_the_stack_whose_framework_holds_the_tier(self):
        for framework, stack in (("pytest", "python"), ("bun-test", "bun"),
                                 ("arduino-native", "arduino")):
            with self.subTest(framework=framework):
                held = f'[targets.unit]\nframework = "{framework}"\n'
                result = self.step(text=GATE_TOML + "\n" + held)
                self.assertEqual(self.targets(result)["unit"], {"framework": framework})
                self.assertIn(held, result["crucible_toml"])
                followups = self.followups(result)
                self.assertEqual(len(followups), 1, followups)
                self.assertIn("unit", followups[0])
                self.assertIn(stack, followups[0])
                self.assertEqual(result["warnings"], [])

    def test_agents_leaves_another_stacks_tier_with_no_message(self):
        self.assert_left(self.step(verb="agents", text=self.NEXTEST_INTEGRATION))

    def test_without_rust_a_framework_less_tier_entry_becomes_the_maven_entry(self):
        result = self.step(verb="agents", text=self.CONSOLE_ONLY_UNIT)
        self.assertEqual(self.targets(result), {"unit": MAVEN})
        self.assertEqual(result["declaration"]["written"], ["crucible.toml"])
        self.assertEqual(self.followups(result), [])
        self.assertEqual(result["warnings"], [])

    def test_with_rust_a_framework_less_tier_entry_stays_rusts_under_agents(self):
        # A regression pin (R2's rust half): it passes before Maven's step exists, and fails the
        # moment Maven claims a framework-less tier key with rust among the stacks.
        result = self.step(verb="agents", stacks=("rust", "quarkus"), text=self.CONSOLE_ONLY_UNIT)
        self.assertEqual(result["crucible_toml"], '[targets.unit]\nframework = "nextest"\n')
        self.assertEqual(self.followups(result), [])
        self.assertEqual(result["warnings"], [])

    def test_with_rust_init_leaves_that_tier_to_rust_names_it_and_adds_the_others(self):
        result = self.step(stacks=("rust", "quarkus"),
                           text=GATE_TOML + "\n" + self.CONSOLE_ONLY_UNIT)
        self.assertEqual(self.targets(result), {"unit": NEXTEST, "default": NEXTEST,
                                                "module": MAVEN, "integration": MAVEN,
                                                "regression": MAVEN})
        followups = self.followups(result)
        self.assertEqual(len(followups), 1, followups)
        self.assertIn("unit", followups[0])
        self.assertIn("rust", followups[0])
        self.assertEqual(result["warnings"], [])

    def test_a_nextest_profile_named_like_a_tier_stays_rusts_under_init(self):
        self.place(".config/nextest.toml", "[profile.integration]\n")
        result = self.step(stacks=("rust", "quarkus"))
        self.assertEqual(self.targets(result), {"default": NEXTEST, "integration": NEXTEST,
                                                "unit": MAVEN, "module": MAVEN,
                                                "regression": MAVEN})
        followups = self.followups(result)
        self.assertEqual(len(followups), 1, followups)
        self.assertIn("integration", followups[0])
        self.assertIn("rust", followups[0])
        self.assertEqual(result["warnings"], [])

    def test_a_framework_less_default_entry_is_left_byte_for_byte(self):
        default = '[targets.default]\njunit = "flag"\n'
        self.assertIsNone(self.step(verb="agents", text=default)["crucible_toml"])
        result = self.step(text=GATE_TOML + "\n" + default)
        self.assertEqual(self.targets(result), FOUR_TIERS | {"default": {"junit": "flag"}})
        self.assertIn(default, result["crucible_toml"])
        self.assertEqual(self.followups(result), [])
        self.assertEqual(result["warnings"], [])

    def test_with_the_firmware_at_the_root_agents_brings_both_stacks_entries_to_shape(self):
        self.place("tests/native/Makefile", arduino_makefile("junit"))
        text = ('[targets."tests/native/junit"]\njunit = "flag"\n\n'
                '[targets.unit]\nframework = "surefire"\njunit = "flag"\n')
        result = self.step(verb="agents", stacks=("arduino", "quarkus"), text=text)
        self.assertEqual(self.targets(result), {"tests/native/junit": ARDUINO, "unit": MAVEN})
        self.assertEqual(self.followups(result), [])
        self.assertEqual(result["warnings"], [])

    def test_with_the_firmware_at_the_root_init_declares_both_stacks_into_one_file(self):
        self.place("tests/native/Makefile", arduino_makefile("junit"))
        result = self.step(stacks=("arduino", "quarkus"))
        self.assertEqual(self.targets(result), FOUR_TIERS | {"tests/native/junit": ARDUINO})
        self.assertEqual(self.followups(result), [])
        self.assertEqual(result["warnings"], [])


class MavenUpgradeTest(_MavenProject):
    """§S2.2 at the step (AC4): ``agents`` brings every Maven entry to the schema's entry — the
    refused fields removed, a wrong or missing ``framework`` or ``console`` set — adds no entry,
    and leaves an entry already right byte for byte; ``migrate`` upgrades as ``agents`` does."""

    REFUSED = ('[targets.regression]\nframework = "surefire"\njunit = "flag"\n'
               'stream = { codec = "nextest", path = "stdout" }\ncoverage = "jacoco"\n')

    def test_agents_rewrites_an_entry_with_refused_fields_to_the_schemas_entry(self):
        result = self.step(verb="agents", text=self.REFUSED)
        self.assertEqual(self.targets(result), {"regression": MAVEN})
        self.assertEqual(result["declaration"]["written"], ["crucible.toml"])
        self.assertEqual(self.followups(result), [])
        self.assertEqual(result["warnings"], [])

    def test_agents_sets_a_wrong_framework_and_console(self):
        result = self.step(verb="agents",
                           text='[targets.unit]\nframework = "junit5"\nconsole = "plain"\n')
        self.assertEqual(self.targets(result), {"unit": MAVEN})
        self.assertEqual(result["warnings"], [])

    def test_an_entry_already_right_is_left_byte_for_byte(self):
        text = ('[targets.unit]\n# the fast tier\nframework = "surefire"\n'
                'console = "surefire-console"\n')
        self.assert_left(self.step(verb="agents", text=text))

    def test_migrate_upgrades_as_agents_does_and_adds_the_missing_tiers(self):
        result = self.step(verb="migrate", text=GATE_TOML + "\n" + self.REFUSED)
        self.assertEqual(self.targets(result), FOUR_TIERS)
        self.assertEqual(self.followups(result), [])
        self.assertEqual(result["warnings"], [])


# -------------------------------------------------------- the python declaration (CR-MDB-112) ----

#: The table §S1.2 writes for a pytest project, as the writer renders it.
PYTEST_TABLE = '[python]\nrunner = "pytest"\n'

#: §S1.1: each signal alone, as ``(file, content)`` at the project root.
PYTEST_SIGNALS = {
    "pytest.toml": ("pytest.toml", '[pytest]\nminversion = "9.0"\n'),
    ".pytest.toml": (".pytest.toml", '[pytest]\nminversion = "9.0"\n'),
    "pytest.ini": ("pytest.ini", "[pytest]\naddopts = -q\n"),
    ".pytest.ini": (".pytest.ini", "[pytest]\naddopts = -q\n"),
    "pyproject.toml [tool.pytest]": (
        "pyproject.toml", '[project]\nname = "shop"\n\n[tool.pytest]\nminversion = "9.0"\n'),
    "pyproject.toml [tool.pytest.ini_options]": (
        "pyproject.toml", '[project]\nname = "shop"\n\n[tool.pytest.ini_options]\naddopts = "-q"\n'),
    "tox.ini [pytest]": ("tox.ini", "[tox]\nenvlist = py314\n\n[pytest]\naddopts = -q\n"),
    "setup.cfg [tool:pytest]": ("setup.cfg",
                                "[metadata]\nname = shop\n\n[tool:pytest]\naddopts = -q\n"),
    "a root conftest.py": ("conftest.py", "import pytest\n"),
    "tests/conftest.py": ("tests/conftest.py", "import pytest\n"),
}

#: A ``pyproject.toml`` naming pytest only as a dependency (R1: no signal).
PYTEST_DEPENDENCY_PYPROJECT = (
    '[project]\nname = "shop"\ndependencies = ["requests"]\n\n'
    '[project.optional-dependencies]\ntest = ["pytest>=9", "pytest-cov"]\n\n'
    '[dependency-groups]\ndev = ["pytest"]\n\n'
    '[tool.ruff]\nline-length = 100\n'
)


def suite(framework: str, start_dir: str) -> dict:
    """A proposed python suite's entry (§S2.3)."""
    return {"framework": framework, "start_dir": start_dir}


class _PythonProject(_ArduinoProject):
    """The same temporary project and home, the step run for the ``python`` stack unless a test
    names others."""

    def step(self, *, verb: str = "init", stacks=("python",), text: str | None = GATE_TOML,
             **kwargs) -> dict:
        return super().step(verb=verb, stacks=stacks, text=text, **kwargs)

    def fresh_root(self) -> None:
        """An empty project root again, for the next sub-test."""
        shutil.rmtree(self.root)
        self.root.mkdir()

    def proposing(self, result: dict) -> list[str]:
        """The follow-ups that propose suites: those holding a ``[targets.<key>]`` block."""
        return [followup for followup in self.followups(result) if proposed_toml(followup)]

    def proposal(self, result: dict) -> tuple[str, dict]:
        """The one follow-up proposing suites (§S2.5), and the TOML it holds, parsed."""
        proposing = self.proposing(result)
        self.assertEqual(len(proposing), 1, self.followups(result))
        return proposing[0], tomllib.loads(proposed_toml(proposing[0]))

    def assert_runner_written(self, result: dict, text: str = GATE_TOML) -> None:
        """``[python] runner = "pytest"`` written into ``text`` and nothing else changed, with
        exactly one follow-up saying the interpreter must import pytest (§S1.2)."""
        self.assertIsNotNone(result["crucible_toml"],
                             f"the step wrote no runner: {result['declaration']}, "
                             f"{result['warnings']}")
        self.assertEqual(tomllib.loads(result["crucible_toml"]),
                         tomllib.loads(text) | {"python": tomllib.loads(text).get("python", {})
                                                | {"runner": "pytest"}})
        self.assertEqual(result["declaration"]["written"], ["crucible.toml"])
        runner_followups = [followup for followup in self.followups(result)
                            if not proposed_toml(followup)]
        self.assertEqual(len(runner_followups), 1, self.followups(result))
        self.assertIn("pytest", runner_followups[0])
        self.assertIn("interpreter", runner_followups[0])

    def assert_nothing_python(self, result: dict) -> None:
        """No ``[python]`` table and no suite written, and nothing proposed."""
        self.assertIsNone(result["crucible_toml"])
        self.assertEqual(result["declaration"]["written"], [])
        self.assertEqual(self.followups(result), [])


class PythonRunnerSignalTest(_PythonProject):
    """§S1.1–§S1.2, R1 (AC1): each of pytest's own signals at the root, alone, makes ``init`` and
    ``migrate`` write exactly ``[python]`` / ``runner = "pytest"`` with one follow-up about the
    interpreter; a package's ``conftest.py`` and pytest named only as a dependency are no signal;
    ``agents`` writes no runner."""

    def test_each_signal_alone_makes_init_and_migrate_write_the_pytest_runner(self):
        for verb in ("init", "migrate"):
            for label, (rel, content) in PYTEST_SIGNALS.items():
                with self.subTest(label, verb=verb):
                    self.fresh_root()
                    self.place(rel, content)
                    result = self.step(verb=verb)
                    self.assert_runner_written(result)
                    self.assertTrue(result["crucible_toml"].startswith(GATE_TOML))
                    self.assertIn(PYTEST_TABLE, result["crucible_toml"])
                    self.assertEqual(len(self.followups(result)), 1, self.followups(result))
                    self.assertEqual(result["warnings"], [])

    def test_agents_writes_no_runner_whatever_the_signals(self):
        for rel, content in PYTEST_SIGNALS.values():
            if rel != "pyproject.toml":
                self.place(rel, content)
        self.place("pyproject.toml", PYTEST_SIGNALS["pyproject.toml [tool.pytest]"][1])
        result = self.step(verb="agents")
        self.assert_nothing_python(result)
        self.assertEqual(result["declaration"]["unchanged"], ["crucible.toml"])
        self.assertEqual(result["warnings"], [])

    def test_a_packages_own_conftest_alone_is_no_signal(self):
        self.place("tests/shop/conftest.py", "import pytest\n")
        result = self.step()
        self.assert_nothing_python(result)
        self.assertEqual(result["declaration"]["unchanged"], ["crucible.toml"])
        self.assertEqual(result["warnings"], [])

    def test_pytest_named_only_as_a_dependency_is_no_signal(self):
        self.place("pyproject.toml", PYTEST_DEPENDENCY_PYPROJECT)
        result = self.step()
        self.assert_nothing_python(result)
        self.assertEqual(result["declaration"]["unchanged"], ["crucible.toml"])
        self.assertEqual(result["warnings"], [])

    def test_configuration_files_without_a_pytest_section_are_no_signal(self):
        self.place("tox.ini", "[tox]\nenvlist = py314\n\n[testenv]\ncommands = pytest\n")
        self.place("setup.cfg", "[metadata]\nname = shop\n\n[flake8]\nmax-line-length = 100\n")
        self.place("tests/shop/unit/conftest.py", "import pytest\n")
        result = self.step()
        self.assert_nothing_python(result)
        self.assertEqual(result["declaration"]["unchanged"], ["crucible.toml"])
        self.assertEqual(result["warnings"], [])


class PythonRunnerLeftTest(_PythonProject):
    """§S1.2 (AC1): an existing ``runner`` is never changed, whatever its value, and gives no
    message; an existing ``[python]`` table keeps its other keys when the runner is added."""

    def test_an_existing_runner_is_left_byte_for_byte_with_no_message(self):
        self.place("conftest.py", "import pytest\n")
        for verb in ("init", "migrate"):
            for value in ("unittest", "pytest", "nose"):
                with self.subTest(verb=verb, runner=value):
                    result = self.step(verb=verb,
                                       text=GATE_TOML + f'\n[python]\nrunner = "{value}"\n')
                    self.assert_nothing_python(result)
                    self.assertEqual(result["declaration"]["unchanged"], ["crucible.toml"])
                    self.assertEqual(result["warnings"], [])

    def test_an_existing_runner_off_the_frameworks_is_named_when_suites_are_found(self):
        self.place("tests/shop/unit/test_a.py", "")
        result = self.step(text=GATE_TOML + '\n[python]\nrunner = "nose"\n')
        self.assert_nothing_python(result)
        self.assertEqual(result["warnings"], [
            'crucible.toml: [python] runner "nose" is not one of ["unittest", "pytest"], so no '
            "python suite was proposed"])

    def test_an_existing_python_table_keeps_its_other_keys(self):
        self.place("conftest.py", "import pytest\n")
        kept = '[python]\n# the runner settings, kept as written\nlegacy = "kept"\n'
        text = GATE_TOML + "\n" + kept
        result = self.step(text=text)
        self.assert_runner_written(result, text)
        self.assertEqual(tomllib.loads(result["crucible_toml"])["python"],
                         {"legacy": "kept", "runner": "pytest"})
        self.assertTrue(result["crucible_toml"].startswith(text.rstrip("\n")))
        self.assertEqual(result["warnings"], [])


class PythonRunnerReadFaultTest(_PythonProject):
    """§S1.1 (AC1): a configuration file that cannot be read, or does not parse, gives one warning
    naming it and counts as no signal, though its text names pytest's section."""

    UNPARSED = {
        "pyproject.toml": '[project]\nname = "shop"\n\n[tool.pytest]\nminversion =\n',
        "tox.ini": "addopts = -q\n[pytest]\naddopts = -q\n",
        "setup.cfg": "name = shop\n[tool:pytest]\naddopts = -q\n",
    }

    def assert_warned_no_signal(self, result: dict, rel: str) -> None:
        self.assert_nothing_python(result)
        self.assertEqual(len(result["warnings"]), 1, result["warnings"])
        self.assertIn(rel, result["warnings"][0])

    def test_a_file_that_does_not_parse_is_warned_once_and_is_no_signal(self):
        for rel, content in self.UNPARSED.items():
            with self.subTest(rel):
                self.fresh_root()
                self.place(rel, content)
                self.assert_warned_no_signal(self.step(), rel)

    def test_a_pyproject_that_cannot_be_read_is_warned_once_and_is_no_signal(self):
        self.place("pyproject.toml", b'[tool.pytest]\nminversion = "9.0"\n# \xff\xfe\n')
        self.assert_warned_no_signal(self.step(), "pyproject.toml")

    def test_an_existing_runner_reads_no_configuration_file_and_warns_of_none(self):
        for verb in ("init", "migrate"):
            for rel, content in self.UNPARSED.items():
                with self.subTest(rel, verb=verb):
                    self.fresh_root()
                    self.place(rel, content)
                    result = self.step(verb=verb,
                                       text=GATE_TOML + '\n[python]\nrunner = "unittest"\n')
                    self.assert_nothing_python(result)
                    self.assertEqual(result["warnings"], [])

    def test_another_signal_still_writes_the_runner_beside_the_warning(self):
        self.place("pyproject.toml", self.UNPARSED["pyproject.toml"])
        self.place("tests/conftest.py", "import pytest\n")
        result = self.step()
        self.assert_runner_written(result)
        self.assertEqual(len(result["warnings"]), 1, result["warnings"])
        self.assertIn("pyproject.toml", result["warnings"][0])


class PythonSchemaGapTest(_PythonProject):
    """§S1.3, §S2.3 (AC3's step half): the schema decides — with no python part the step warns once
    and declares nothing python; without ``pytest`` among the runner's values it warns and writes
    no runner; a framework the schema does not list is warned and nothing is proposed."""

    def setUp(self):
        super().setUp()
        self.place("conftest.py", "import pytest\n")
        self.place("tests/shop/unit/test_a.py", "")

    def python_part(self) -> dict:
        return self.schema["stacks"]["python"]

    def test_a_schema_with_no_python_part_warns_once_and_declares_nothing_python(self):
        del self.schema["stacks"]["python"]
        result = self.step()
        self.assert_nothing_python(result)
        self.assertEqual(len(result["warnings"]), 1, result["warnings"])
        self.assertIn("python", result["warnings"][0])

    def test_a_runner_field_without_pytest_warns_and_writes_no_runner(self):
        shutil.rmtree(self.root / "tests")
        self.python_part()["stack_table"]["fields"]["runner"]["values"] = ["unittest"]
        result = self.step()
        self.assert_nothing_python(result)
        self.assertEqual(len(result["warnings"]), 1, result["warnings"])
        self.assertIn("pytest", result["warnings"][0])

    def test_a_framework_field_without_the_runner_warns_and_proposes_nothing(self):
        self.python_part()["entry"]["fields"]["framework"]["values"] = ["unittest"]
        result = self.step()
        self.assert_runner_written(result)
        self.assertEqual(self.proposing(result), [])
        self.assertEqual(len(self.followups(result)), 1, self.followups(result))
        self.assertEqual(len(result["warnings"]), 1, result["warnings"])
        self.assertIn("pytest", result["warnings"][0])


class PythonSuiteProposalTest(_PythonProject):
    """§S2.1–§S2.5, R2–R4 (AC2): each ``tests/<pkg>/<tier>`` directory holding, at any depth, a
    test file of the runner's default names is proposed as ``[targets."<tier>/<pkg>"]`` with
    ``framework`` and ``start_dir``, in exactly one follow-up that says the gate then runs only the
    declared suites, leaving e2e out; no suite is ever written, and ``agents`` proposes nothing.
    The framework is the existing runner, else pytest on a signal, else unittest."""

    def test_a_unittest_project_gets_its_suites_proposed_and_nothing_written(self):
        self.place("tests/shop/unit/test_a.py", "")
        self.place("tests/shop/integration/test_b.py", "")
        result = self.step()
        self.assert_proposed_only(result, {
            "unit/shop": suite("unittest", "tests/shop/unit"),
            "integration/shop": suite("unittest", "tests/shop/integration")})
        self.assertIsNone(result["crucible_toml"])
        self.assertEqual(result["declaration"]["written"], [])
        self.assertEqual(result["warnings"], [])

    def assert_proposed_only(self, result: dict, targets: dict) -> None:
        """Exactly one follow-up, proposing exactly ``targets``, naming the gate and e2e."""
        self.assertEqual(len(self.followups(result)), 1, self.followups(result))
        followup, proposed = self.proposal(result)
        self.assertEqual(proposed, {"targets": targets})
        self.assertIn("gate", followup)
        self.assertIn("e2e", followup)

    def test_a_pytest_project_proposes_pytest_suites_counting_its_test_suffix_files(self):
        self.place("conftest.py", "import pytest\n")
        self.place("tests/shop/unit/a_test.py", "")
        result = self.step()
        self.assert_runner_written(result)
        self.assertNotIn("targets", tomllib.loads(result["crucible_toml"]))
        self.assertEqual(len(self.followups(result)), 2, self.followups(result))
        followup, proposed = self.proposal(result)
        self.assertEqual(proposed, {"targets": {"unit/shop": suite("pytest", "tests/shop/unit")}})
        self.assertIn("e2e", followup)
        self.assertEqual(result["warnings"], [])

    def test_an_existing_pytest_runner_sets_the_framework_without_a_signal(self):
        self.place("tests/shop/unit/a_test.py", "")
        result = self.step(text=GATE_TOML + "\n" + PYTEST_TABLE)
        self.assert_proposed_only(result, {"unit/shop": suite("pytest", "tests/shop/unit")})
        self.assertIsNone(result["crucible_toml"])
        self.assertEqual(result["warnings"], [])

    def test_an_existing_unittest_runner_outranks_a_signal(self):
        self.place("conftest.py", "import pytest\n")
        self.place("tests/shop/unit/a_test.py", "")
        self.place("tests/shop/integration/test_b.py", "")
        result = self.step(text=GATE_TOML + '\n[python]\nrunner = "unittest"\n')
        self.assert_proposed_only(
            result, {"integration/shop": suite("unittest", "tests/shop/integration")})
        self.assertIsNone(result["crucible_toml"])
        self.assertEqual(result["warnings"], [])

    def test_a_unittest_project_does_not_count_test_suffix_files(self):
        self.place("tests/shop/unit/a_test.py", "")
        self.place("tests/shop/integration/test_b.py", "")
        result = self.step()
        self.assert_proposed_only(
            result, {"integration/shop": suite("unittest", "tests/shop/integration")})
        self.assertIsNone(result["crucible_toml"])
        self.assertEqual(result["warnings"], [])

    def test_only_tier_directories_holding_a_test_at_any_depth_are_proposed(self):
        (self.root / "tests/shop/e2e").mkdir(parents=True)
        self.place("tests/shop/bdd/notes.md", "# the bdd suite, to come\n")
        self.place("tests/shop/bdd/test_steps.txt", "")
        self.place("tests/shop/helpers/test_helpers.py", "")
        self.place("tests/shop/regression/test_r.py", "")
        self.place("tests/shop/unit/deep/test_a.py", "")
        result = self.step()
        self.assert_proposed_only(result, {"unit/shop": suite("unittest", "tests/shop/unit")})
        self.assertEqual(result["warnings"], [])

    def test_two_packages_give_one_entry_per_package_and_tier(self):
        self.place("tests/shop/unit/test_a.py", "")
        self.place("tests/cart/unit/test_c.py", "")
        self.place("tests/cart/integration/test_d.py", "")
        result = self.step()
        self.assert_proposed_only(result, {
            "unit/shop": suite("unittest", "tests/shop/unit"),
            "unit/cart": suite("unittest", "tests/cart/unit"),
            "integration/cart": suite("unittest", "tests/cart/integration")})
        self.assertEqual(result["warnings"], [])

    def test_a_flat_tests_directory_gets_no_followup(self):
        self.place("tests/__init__.py", "")
        self.place("tests/test_a.py", "")
        result = self.step()
        self.assert_nothing_python(result)
        self.assertEqual(result["declaration"]["unchanged"], ["crucible.toml"])
        self.assertEqual(result["warnings"], [])

    def test_migrate_proposes_as_init_does(self):
        self.place("tests/shop/unit/test_a.py", "")
        result = self.step(verb="migrate")
        self.assert_proposed_only(result, {"unit/shop": suite("unittest", "tests/shop/unit")})
        self.assertIsNone(result["crucible_toml"])
        self.assertEqual(result["warnings"], [])

    def test_agents_proposes_nothing(self):
        self.place("conftest.py", "import pytest\n")
        self.place("tests/shop/unit/test_a.py", "")
        self.place("tests/shop/integration/b_test.py", "")
        result = self.step(verb="agents")
        self.assert_nothing_python(result)
        self.assertEqual(result["declaration"]["unchanged"], ["crucible.toml"])
        self.assertEqual(result["warnings"], [])

    def test_beside_quarkus_maven_writes_its_bare_tiers_and_python_suites_are_proposed(self):
        self.place("tests/shop/unit/test_a.py", "")
        self.place("tests/shop/integration/test_b.py", "")
        result = self.step(stacks=("python", "quarkus"))
        self.assertEqual(self.targets(result), FOUR_TIERS)
        self.assertNotIn("python", tomllib.loads(result["crucible_toml"]))
        self.assert_proposed_only(result, {
            "unit/shop": suite("unittest", "tests/shop/unit"),
            "integration/shop": suite("unittest", "tests/shop/integration")})
        self.assertEqual(result["warnings"], [])


class PythonSuiteOwnershipTest(_PythonProject):
    """§S2.4, R3 (AC2): a found suite is proposed only when its key is absent and no existing
    python entry has its ``start_dir``; an existing python entry is never changed; a key another
    stack holds is not proposed, and the follow-up names it and the stack."""

    def setUp(self):
        super().setUp()
        self.place("tests/shop/unit/test_a.py", "")
        self.place("tests/shop/integration/test_b.py", "")

    def assert_only_integration_proposed(self, result: dict) -> str:
        self.assertIsNone(result["crucible_toml"])
        self.assertEqual(len(self.followups(result)), 1, self.followups(result))
        followup, proposed = self.proposal(result)
        self.assertEqual(proposed, {"targets": {
            "integration/shop": suite("unittest", "tests/shop/integration")}})
        return followup

    def test_an_existing_entry_under_the_key_stops_its_proposal_and_is_left(self):
        for framework in ("unittest", "pytest"):
            with self.subTest(framework=framework):
                text = (GATE_TOML + '\n[targets."unit/shop"]\n'
                        f'framework = "{framework}"\nstart_dir = "tests/shop/unit"\n')
                result = self.step(text=text)
                self.assert_only_integration_proposed(result)
                self.assertEqual(result["warnings"], [])

    def test_a_python_entry_with_the_same_start_dir_under_another_key_stops_its_proposal(self):
        text = (GATE_TOML + '\n[targets."unit/main"]\n'
                'framework = "unittest"\nstart_dir = "tests/shop/unit"\n')
        result = self.step(text=text)
        self.assert_only_integration_proposed(result)
        self.assertEqual(result["warnings"], [])

    def test_a_key_held_by_another_stack_is_not_proposed_and_the_followup_says_why(self):
        text = (GATE_TOML + '\n[targets."unit/shop"]\n' + ARDUINO_FIELDS)
        result = self.step(text=text)
        followup = self.assert_only_integration_proposed(result)
        self.assertIn("unit/shop", followup)
        self.assertIn("arduino", followup)
        self.assertEqual(result["warnings"], [])


if __name__ == "__main__":
    unittest.main()
