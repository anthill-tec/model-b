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

Nothing here reads a schema or a file: every input is a string (§S9 hermetic).
"""

import unittest

from modelb_axi import declaration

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


if __name__ == "__main__":
    unittest.main()
