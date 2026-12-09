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

Those build their own project tree and schema (``tests._helpers.declaration_schema_fixture``,
``write_declaration_manifest``) under a ``tempfile`` directory; none reads the real home.
"""

import shutil
import tempfile
import tomllib
import unittest
from pathlib import Path

from modelb_axi import declaration
from tests._helpers import declaration_schema_fixture, write_declaration_manifest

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


if __name__ == "__main__":
    unittest.main()
