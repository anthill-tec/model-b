"""The ``package.json`` and ``crucible.toml`` declaration writers (CR-MDB-099 §S2; AC1, AC5).

``modelb_axi.declaration`` holds one writer per file, pure over text: it takes the file's text,
the intended declaration and the schema, and returns ``{"text", "warnings", "followups"}`` —
``text`` the new text (the input itself when nothing changes), or ``None`` when the file must not
be written. The callers write it atomically (§S2.1).

Class map:

- ``PackageJsonRewriteTest`` — §S2.2: the file is written back with ``json.dumps(…,
  ensure_ascii=False)`` and the default separators, at its detected indent (spaces or a tab), with
  its line ending and its final newline, key order kept; a new ``crucible`` key last at the top
  level and a new ``targets`` key last inside it; the refused package keys removed; ``scripts``
  and every other key unchanged; non-ASCII round-trips.
- ``PackageJsonEntryMergeTest`` — §S1.6/§S2.4/§S2.5: an existing entry keeps the fields the
  writer does not know; a new key goes last; another stack's entry is left alone with a warning;
  an entry the step creates that fails its check is not written.
- ``PackageJsonRefusalTest`` — §S2.2 (AC5): every malformed file (not JSON, a byte order mark, a
  top-level value, ``crucible`` or ``crucible.targets`` that is not an object) and a file with its
  own formatting is not rewritten, and a follow-up names it and gives the declaration to add.
- ``CrucibleTomlTargetsTest`` — §S2.3/§S2.5: ``[targets.<key>]`` appended, or a key added,
  replaced or removed inside it, nothing outside it changed; another stack's key left alone.
- ``CrucibleTomlGateAndBunTest`` — §S2.3: ``[gate]`` ``skip`` added only when absent; ``[bun]``
  ``package_dir`` added, or an existing different one kept with a warning.
- ``CrucibleTomlRefusalTest`` — §S2.3 (AC5): a file that does not parse is not edited; an edit
  whose re-parse is not the intended data (dotted keys, an inline table, a sub-table apart from
  its parent) writes nothing, with a follow-up giving the entry to add.
- ``CrucibleTomlPerStackTest`` — CR-MDB-110 §S2.6 (AC5's writer half): ``write_crucible_toml``'s
  ``target_stacks`` keyword maps a ``[targets.*]`` key to the stack whose step declared it (a key it
  does not name is rust's); each entry is checked and upgraded against its own stack, the
  another-stack's-framework rule applies per stack, and an arduino entry with a ``stream``
  sub-table leaves the whole file unwritten with a follow-up.

Isolation: every schema is ``tests._helpers.declaration_schema_fixture``; no file is read.

Stdlib only.
"""

import unittest

from modelb_axi import declaration
from tests._helpers import declaration_schema_fixture

BUN_TEST_ENTRY = {"framework": "bun-test", "junit": "flag", "coverage": "lcov", "test": True}
BUN_TEST_SNIPPET = ('"crucible": {"targets": {"test": {"framework": "bun-test", "junit": "flag", '
                    '"coverage": "lcov", "test": true}}}')

STANDARD_PACKAGE = """\
{
  "name": "shop",
  "version": "1.2.0",
  "scripts": {
    "test": "bun test",
    "build": "bun build ./src/index.ts"
  },
  "devDependencies": {
    "@types/bun": "latest"
  }
}
"""

STANDARD_PACKAGE_DECLARED = """\
{
  "name": "shop",
  "version": "1.2.0",
  "scripts": {
    "test": "bun test",
    "build": "bun build ./src/index.ts"
  },
  "devDependencies": {
    "@types/bun": "latest"
  },
  "crucible": {
    "targets": {
      "test": {
        "framework": "bun-test",
        "junit": "flag",
        "coverage": "lcov",
        "test": true
      }
    }
  }
}
"""


def _written(text):
    return {"text": text, "warnings": [], "followups": []}


class _WriterCase(unittest.TestCase):
    def setUp(self):
        self.schema = declaration_schema_fixture()

    def package(self, text, targets, **kwargs):
        return declaration.write_package_json(text, targets, self.schema, **kwargs)

    def toml(self, text, decl):
        return declaration.write_crucible_toml(text, decl, self.schema)


class PackageJsonRewriteTest(_WriterCase):
    """§S2.2 — the file's own parameters kept; only ``crucible`` changes."""

    def test_two_space_file_gets_crucible_targets_appended_last(self):
        self.assertEqual(self.package(STANDARD_PACKAGE, {"test": dict(BUN_TEST_ENTRY)}),
                         _written(STANDARD_PACKAGE_DECLARED))

    def test_tab_indented_file_is_written_back_with_tabs(self):
        before = '{\n\t"name": "shop",\n\t"scripts": {\n\t\t"test": "bun test"\n\t}\n}\n'
        after = ('{\n\t"name": "shop",\n\t"scripts": {\n\t\t"test": "bun test"\n\t},\n'
                 '\t"crucible": {\n\t\t"targets": {\n\t\t\t"test": {\n'
                 '\t\t\t\t"framework": "bun-test",\n\t\t\t\t"junit": "flag",\n'
                 '\t\t\t\t"coverage": "lcov",\n\t\t\t\t"test": true\n'
                 '\t\t\t}\n\t\t}\n\t}\n}\n')
        self.assertEqual(self.package(before, {"test": dict(BUN_TEST_ENTRY)}), _written(after))

    def test_four_space_file_is_written_back_at_four_spaces(self):
        before = '{\n    "name": "shop",\n    "scripts": {\n        "test": "bun test"\n    }\n}\n'
        after = ('{\n    "name": "shop",\n    "scripts": {\n        "test": "bun test"\n    },\n'
                 '    "crucible": {\n        "targets": {\n            "test:unit": {\n'
                 '                "framework": "vitest",\n                "stream": {\n'
                 '                    "codec": "crucible-events",\n'
                 '                    "path": "env:CRUCIBLE_STREAM"\n'
                 '                }\n            }\n        }\n    }\n}\n')
        targets = {"test:unit": {"framework": "vitest", "stream": dict(declaration.BUN_STREAM)}}
        self.assertEqual(self.package(before, targets), _written(after))

    def test_crlf_file_keeps_its_line_ending(self):
        before = STANDARD_PACKAGE.replace("\n", "\r\n")
        self.assertEqual(self.package(before, {"test": dict(BUN_TEST_ENTRY)}),
                         _written(STANDARD_PACKAGE_DECLARED.replace("\n", "\r\n")))

    def test_file_without_final_newline_gets_none(self):
        before = STANDARD_PACKAGE.rstrip("\n")
        self.assertEqual(self.package(before, {"test": dict(BUN_TEST_ENTRY)}),
                         _written(STANDARD_PACKAGE_DECLARED.rstrip("\n")))

    def test_non_ascii_file_in_the_standard_form_is_rewritten_unescaped(self):
        before = STANDARD_PACKAGE.replace('"version": "1.2.0",',
                                          '"version": "1.2.0",\n  "description": "Pâtisserie — '
                                          'crème brûlée ✓",')
        after = STANDARD_PACKAGE_DECLARED.replace('"version": "1.2.0",',
                                                  '"version": "1.2.0",\n  "description": '
                                                  '"Pâtisserie — crème brûlée ✓",')
        self.assertEqual(self.package(before, {"test": dict(BUN_TEST_ENTRY)}), _written(after))

    def test_refused_package_keys_are_removed_and_targets_written(self):
        before = STANDARD_PACKAGE.replace(
            '"@types/bun": "latest"\n  }\n',
            '"@types/bun": "latest"\n  },\n  "crucible": {\n    "testScript": "test",\n'
            '    "reportPath": "junit.xml",\n    "rawReport": true\n  }\n')
        self.assertEqual(self.package(before, {"test": dict(BUN_TEST_ENTRY)}),
                         _written(STANDARD_PACKAGE_DECLARED))

    def test_existing_crucible_keeps_its_other_keys_and_targets_go_last_inside_it(self):
        before = STANDARD_PACKAGE.replace(
            '"@types/bun": "latest"\n  }\n',
            '"@types/bun": "latest"\n  },\n  "crucible": {\n    "notes": "kept"\n  }\n')
        after = STANDARD_PACKAGE_DECLARED.replace('"crucible": {\n    "targets"',
                                                  '"crucible": {\n    "notes": "kept",\n    "targets"')
        self.assertEqual(self.package(before, {"test": dict(BUN_TEST_ENTRY)}), _written(after))

    def test_followup_names_the_file_given(self):
        result = self.package('{"name": ', {"test": dict(BUN_TEST_ENTRY)}, rel="web/package.json")
        self.assertEqual(result["followups"],
                         ["web/package.json is not valid JSON, so it was not rewritten; add this "
                          f"declaration by hand: {BUN_TEST_SNIPPET}"])
        self.assertIsNone(result["text"])


class PackageJsonEntryMergeTest(_WriterCase):
    """§S1.6, §S2.4, §S2.5 — existing entries, new keys, another stack's entry, a failing check."""

    BEFORE = """\
{
  "name": "shop",
  "scripts": {
    "test": "bun test",
    "test:e2e": "playwright test"
  },
  "crucible": {
    "targets": {
      "test:e2e": {
        "stream": {
          "codec": "crucible-events",
          "path": "env:CRUCIBLE_STREAM"
        },
        "shard": 2
      }
    }
  }
}
"""

    def test_existing_entry_keeps_unknown_fields_and_a_new_key_goes_last(self):
        after = """\
{
  "name": "shop",
  "scripts": {
    "test": "bun test",
    "test:e2e": "playwright test"
  },
  "crucible": {
    "targets": {
      "test:e2e": {
        "stream": {
          "codec": "crucible-events",
          "path": "env:CRUCIBLE_STREAM"
        },
        "shard": 2,
        "framework": "playwright"
      },
      "test": {
        "framework": "bun-test",
        "junit": "flag",
        "coverage": "lcov",
        "test": true
      }
    }
  }
}
"""
        targets = {"test:e2e": {"framework": "playwright"}, "test": dict(BUN_TEST_ENTRY)}
        self.assertEqual(self.package(self.BEFORE, targets), _written(after))

    def test_another_stacks_entry_is_left_as_it_is_with_a_warning(self):
        before = self.BEFORE.replace('"shard": 2', '"framework": "nextest"')
        self.assertEqual(self.package(before, {"test:e2e": {"framework": "playwright",
                                                            "junit": "flag"}}),
                         {"text": before,
                          "warnings": ['package.json: crucible.targets.test:e2e holds another '
                                       'stack\'s entry (framework "nextest"), so it was left as '
                                       'it is'],
                          "followups": []})

    def test_created_entry_that_fails_its_check_is_not_written(self):
        self.assertEqual(self.package(STANDARD_PACKAGE, {"test": {"framework": "jest",
                                                                  "junit": "flag"}}),
                         {"text": STANDARD_PACKAGE,
                          "warnings": ['bun entry "test" not written: framework "jest" is not one '
                                       'of ["bun-test", "vitest", "playwright", '
                                       '"playwright-bdd"]'],
                          "followups": []})

    def test_entry_already_declared_leaves_the_text_unchanged(self):
        self.assertEqual(self.package(STANDARD_PACKAGE_DECLARED, {"test": dict(BUN_TEST_ENTRY)}),
                         _written(STANDARD_PACKAGE_DECLARED))


class PackageJsonRefusalTest(_WriterCase):
    """§S2.2 (AC5) — not written; a follow-up names the fault and gives the declaration."""

    def assertNotRewritten(self, text, reason):
        self.assertEqual(self.package(text, {"test": dict(BUN_TEST_ENTRY)}),
                         {"text": None, "warnings": [],
                          "followups": [f"package.json {reason}, so it was not rewritten; add "
                                        f"this declaration by hand: {BUN_TEST_SNIPPET}"]})

    def test_invalid_json(self):
        self.assertNotRewritten('{\n  "name": "shop",\n}\n', "is not valid JSON")

    def test_byte_order_mark(self):
        self.assertNotRewritten("\ufeff" + STANDARD_PACKAGE, "starts with a byte order mark")

    def test_top_level_value_not_an_object(self):
        self.assertNotRewritten('[\n  "shop"\n]\n', "has a top-level value that is not an object")

    def test_crucible_not_an_object(self):
        self.assertNotRewritten('{\n  "name": "shop",\n  "crucible": "bun test"\n}\n',
                                "has a crucible key that is not an object")

    def test_crucible_targets_not_an_object(self):
        self.assertNotRewritten('{\n  "name": "shop",\n  "crucible": {\n    "targets": []\n  }\n}\n',
                                "has a crucible.targets key that is not an object")

    def test_file_that_does_not_reserialise_byte_for_byte(self):
        cases = {
            "compact separators": STANDARD_PACKAGE.replace('"name": "shop"', '"name":"shop"'),
            "inline array": STANDARD_PACKAGE.replace('"version": "1.2.0",',
                                                     '"version": "1.2.0",\n  "files": ["dist"],'),
            "escaped non-ASCII": STANDARD_PACKAGE.replace('"shop"', '"caf\\u00e9"'),
            "mixed indent": STANDARD_PACKAGE.replace('    "build"', '\t"build"'),
        }
        for label, text in cases.items():
            with self.subTest(label):
                self.assertNotRewritten(text, "has its own formatting")


class CrucibleTomlTargetsTest(_WriterCase):
    """§S2.3, §S2.5 — table-scoped edits to ``[targets.<key>]``."""

    MODEL_B_LIKE = """\
# Crucible client configuration (read from the repository root).
#
# [gate] skip: the steps gate-run never runs here.
[gate]
skip = ["push", "pr", "ci"]  # never push from the gate

[targets.unit]
framework = "pytest"
start_dir = "tests/unit"
"""

    def test_empty_file_gets_the_entry(self):
        self.assertEqual(self.toml("", {"targets": {"default": {"framework": "nextest"}}}),
                         _written('[targets.default]\nframework = "nextest"\n'))

    def test_new_entries_are_appended_and_everything_else_kept(self):
        after = self.MODEL_B_LIKE + ('\n[targets.default]\nframework = "nextest"\n'
                                     '\n[targets.ci]\nframework = "nextest"\n')
        decl = {"targets": {"default": {"framework": "nextest"}, "ci": {"framework": "nextest"}}}
        self.assertEqual(self.toml(self.MODEL_B_LIKE, decl), _written(after))

    def test_missing_field_is_added_inside_the_table_and_unknown_fields_kept(self):
        before = ('[targets.default]\n# nextest streams on stdout\n'
                  'stream = { codec = "nextest", path = "stdout" }\nretries = 2\n'
                  '\n[gate]\nskip = ["ci"]\n')
        after = ('[targets.default]\n# nextest streams on stdout\n'
                 'stream = { codec = "nextest", path = "stdout" }\nretries = 2\n'
                 'framework = "nextest"\n\n[gate]\nskip = ["ci"]\n')
        self.assertEqual(self.toml(before, {"targets": {"default": {"framework": "nextest"}}}),
                         _written(after))

    def test_existing_value_is_replaced_in_place(self):
        before = ('[targets.ci]\nframework = "nextest"\n'
                  'stream = { codec = "nextest", path = "stderr" }\n\n[gate]\nskip = ["ci"]\n')
        after = ('[targets.ci]\nframework = "nextest"\n'
                 'stream = { codec = "nextest", path = "stdout" }\n\n[gate]\nskip = ["ci"]\n')
        decl = {"targets": {"ci": {"stream": {"codec": "nextest", "path": "stdout"}}}}
        self.assertEqual(self.toml(before, decl), _written(after))

    def test_field_given_as_none_is_removed(self):
        before = '[targets.ci]\nframework = "nextest"\njunit = "flag"\nretries = 2\n'
        after = '[targets.ci]\nframework = "nextest"\nretries = 2\n'
        self.assertEqual(self.toml(before, {"targets": {"ci": {"junit": None}}}), _written(after))

    def test_entry_already_declared_leaves_the_text_unchanged(self):
        before = '# kept\n[targets.default]\nframework = "nextest"\n'
        self.assertEqual(self.toml(before, {"targets": {"default": {"framework": "nextest"}}}),
                         _written(before))

    def test_another_stacks_key_is_left_as_it_is_with_a_warning(self):
        self.assertEqual(self.toml(self.MODEL_B_LIKE, {"targets": {"unit": {"framework": "nextest"}}}),
                         {"text": self.MODEL_B_LIKE,
                          "warnings": ['crucible.toml: [targets.unit] holds another stack\'s '
                                       'entry (framework "pytest"), so it was left as it is'],
                          "followups": []})

    def test_created_entry_that_fails_its_check_is_not_written(self):
        decl = {"targets": {"ci": {"framework": "nextest", "junit": "flag"}}}
        self.assertEqual(self.toml(self.MODEL_B_LIKE, decl),
                         {"text": self.MODEL_B_LIKE,
                          "warnings": ['rust entry "ci" not written: junit is refused'],
                          "followups": []})


class CrucibleTomlGateAndBunTest(_WriterCase):
    """§S2.3 — ``[gate]`` ``skip`` only when absent; ``[bun]`` ``package_dir`` kept when it
    differs."""

    SKIP = {"gate": {"skip": ["push", "pr", "ci"]}}

    def test_absent_gate_is_appended(self):
        before = '[targets.default]\nframework = "nextest"\n'
        self.assertEqual(self.toml(before, self.SKIP),
                         _written(before + '\n[gate]\nskip = ["push", "pr", "ci"]\n'))

    def test_gate_without_skip_gets_it_and_keeps_its_keys(self):
        before = '[gate]\nci_timeout = 900\n\n[targets.default]\nframework = "nextest"\n'
        after = ('[gate]\nci_timeout = 900\nskip = ["push", "pr", "ci"]\n'
                 '\n[targets.default]\nframework = "nextest"\n')
        self.assertEqual(self.toml(before, self.SKIP), _written(after))

    def test_gate_with_skip_is_left_as_it_is(self):
        before = '[gate]\nskip = ["ci"]\nci_timeout = 900\n'
        self.assertEqual(self.toml(before, self.SKIP), _written(before))

    def test_absent_bun_table_is_appended(self):
        before = '[gate]\nskip = ["ci"]\n'
        self.assertEqual(self.toml(before, {"bun": {"package_dir": "web"}}),
                         _written(before + '\n[bun]\npackage_dir = "web"\n'))

    def test_same_package_dir_is_left_as_it_is(self):
        before = '[bun]\npackage_dir = "web"\n'
        self.assertEqual(self.toml(before, {"bun": {"package_dir": "web"}}), _written(before))

    def test_different_package_dir_is_kept_with_a_warning(self):
        before = '[bun]\npackage_dir = "app"\n\n[gate]\nskip = ["ci"]\n'
        self.assertEqual(self.toml(before, {"bun": {"package_dir": "web"}}),
                         {"text": before,
                          "warnings": ['crucible.toml: [bun] package_dir is "app", not "web", the '
                                       'directory holding package.json; it was kept'],
                          "followups": []})


class CrucibleTomlRefusalTest(_WriterCase):
    """§S2.3 (AC5) — no edit when the file does not parse, or the edit would not read back."""

    def test_file_that_does_not_parse_is_not_edited(self):
        self.assertEqual(self.toml('[gate\nskip = ["ci"]\n',
                                   {"targets": {"default": {"framework": "nextest"}}}),
                         {"text": None,
                          "warnings": ["crucible.toml does not parse, so the test declaration "
                                       "was not written to it"],
                          "followups": []})

    def assertNotEdited(self, before, decl, key, fields):
        self.assertEqual(self.toml(before, decl),
                         {"text": None, "warnings": [],
                          "followups": [f"crucible.toml: an edit to [targets.{key}] would not read "
                                        f"back as intended, so the file was not written; add to "
                                        f"[targets.{key}] by hand: {fields}"]})

    def test_entry_written_with_dotted_keys(self):
        self.assertNotEdited('[targets]\ndefault.stream = { codec = "nextest", path = "stdout" }\n',
                             {"targets": {"default": {"framework": "nextest"}}},
                             "default", 'framework = "nextest"')

    def test_entry_written_as_an_inline_table(self):
        self.assertNotEdited(
            '[targets]\ndefault = { stream = { codec = "nextest", path = "stdout" } }\n',
            {"targets": {"default": {"framework": "nextest"}}},
            "default", 'framework = "nextest"')

    def test_sub_table_apart_from_its_parent(self):
        self.assertNotEdited(
            '[targets.default]\nframework = "nextest"\n\n[gate]\nskip = ["ci"]\n'
            '\n[targets.default.stream]\ncodec = "nextest"\n',
            {"targets": {"default": {"stream": {"codec": "nextest", "path": "stdout"}}}},
            "default", 'stream = { codec = "nextest", path = "stdout" }')


class CrucibleTomlPerStackTest(_WriterCase):
    """CR-MDB-110 §S2.6 — each stack checks its own ``[targets.*]`` entries in one file."""

    KEY = "tests/native/junit"
    HEADER = '[targets."tests/native/junit"]'
    STREAM = {"codec": "crucible-events", "path": "env:CRUCIBLE_STREAM"}
    ENTRY = {"framework": "arduino-native", "stream": STREAM}
    FIELDS = ('framework = "arduino-native"\n'
              'stream = { codec = "crucible-events", path = "env:CRUCIBLE_STREAM" }\n')

    def toml_by_stack(self, text, decl, stacks):
        return declaration.write_crucible_toml(text, decl, self.schema, target_stacks=stacks)

    def test_a_new_arduino_entry_is_checked_as_arduinos_and_appended(self):
        self.assertEqual(self.toml_by_stack("", {"targets": {self.KEY: dict(self.ENTRY)}},
                                            {self.KEY: "arduino"}),
                         {"text": self.HEADER + "\n" + self.FIELDS, "warnings": [],
                          "followups": []})

    def test_a_new_arduino_entry_failing_arduinos_check_is_not_written(self):
        self.assertEqual(self.toml_by_stack("[gate]\n",
                                            {"targets": {self.KEY: {"framework": "arduino-native"}}},
                                            {self.KEY: "arduino"}),
                         {"text": "[gate]\n",
                          "warnings": [f'arduino entry "{self.KEY}" not written: stream is '
                                       f'required'],
                          "followups": []})

    def test_an_existing_arduino_entry_is_upgraded_in_place(self):
        before = self.HEADER + '\nframework = "arduino-native"\njunit = "flag"\n'
        decl = {"targets": {self.KEY: {"junit": None, "stream": dict(self.STREAM)}}}
        self.assertEqual(self.toml_by_stack(before, decl, {self.KEY: "arduino"}),
                         {"text": self.HEADER + "\n" + self.FIELDS, "warnings": [],
                          "followups": []})

    def test_rust_and_arduino_entries_are_each_checked_by_their_own_stack(self):
        decl = {"targets": {"default": {"framework": "nextest"}, self.KEY: dict(self.ENTRY)}}
        self.assertEqual(self.toml_by_stack("", decl, {self.KEY: "arduino"}),
                         {"text": '[targets.default]\nframework = "nextest"\n\n'
                                  + self.HEADER + "\n" + self.FIELDS,
                          "warnings": [], "followups": []})

    def test_another_stacks_entry_is_left_by_each_stack(self):
        before = (self.HEADER + '\nframework = "nextest"\n\n'
                  '[targets.default]\nframework = "arduino-native"\n')
        decl = {"targets": {"default": {"framework": "nextest"}, self.KEY: dict(self.ENTRY)}}
        self.assertEqual(self.toml_by_stack(before, decl, {self.KEY: "arduino"}),
                         {"text": before,
                          "warnings": [
                              "crucible.toml: [targets.default] holds another stack's entry "
                              '(framework "arduino-native"), so it was left as it is',
                              f"crucible.toml: {self.HEADER} holds another stack's entry "
                              '(framework "nextest"), so it was left as it is'],
                          "followups": []})

    def test_an_arduino_entry_with_a_stream_sub_table_leaves_the_file_unwritten(self):
        before = (self.HEADER + '\nframework = "arduino-native"\n\n'
                  '[targets."tests/native/junit".stream]\ncodec = "junit-xml"\n'
                  'path = "env:CRUCIBLE_STREAM"\n')
        decl = {"targets": {self.KEY: {"stream": dict(self.STREAM)}}}
        result = self.toml_by_stack(before, decl, {self.KEY: "arduino"})
        self.assertIsNone(result["text"])
        self.assertEqual(len(result["followups"]), 1, result["followups"])
        self.assertIn(self.HEADER, result["followups"][0])
        self.assertIn('stream = { codec = "crucible-events", path = "env:CRUCIBLE_STREAM" }',
                      result["followups"][0])


if __name__ == "__main__":
    unittest.main()
