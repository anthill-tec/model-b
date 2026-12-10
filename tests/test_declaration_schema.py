"""The declaration schema reader and the entry checks (CR-MDB-099 §S1, §S2.4, §S9; AC1, AC10).

Model B's verbs write a project's test declaration through the schema Crucible installs beside its
clients. ``modelb_axi.declaration`` reads it (``read_schema``) through the preflight's home seam,
``capabilities.crucible_manifest_path``, and checks an entry against it (``check_entry``,
``check_stack_table``) before any write.

Class map:

- ``SchemaReaderTest`` — §S1.1/§S1.5/§S1.6 (AC1): the schema and its version from the manifest
  under the given home; with no schema (no manifest, no ``declaration_schema`` key, no file, a file
  that does not parse) none, and one warning naming the cause and the remediation; a newer
  version is read, with a warning naming it.
- ``EntryValueShapeTest`` — §S1.3/§S2.4: each value shape (a list, ``pattern``,
  ``board-listed``) accepts a good value and refuses a bad one, the refused entry named.
- ``EntryRuleTest`` — §S1.2/§S2.4: ``required``, ``requires.one_of``, a field's ``requires`` and
  ``when``, the entry's ``refused`` fields and the marker's values.
- ``SchemaGapTest`` — §S1.3/§S1.7: a schema lacking a stack, a field or a value shape the writer
  needs: what cannot be checked is skipped, and a warning names it.
- ``StackTablePathShapeTest`` — §S1.3: the ``path`` shape of bun's ``[bun] package_dir``.
- ``InstalledSchemaConformanceTest`` — §S9: the one check that reads the installed schema; it
  skips, naming the manifest, when the manifest or the file is absent.
- ``InstalledArduinoClientConformanceTest`` — CR-MDB-110 AC11: the installed arduino client,
  found through ``~/.crucible/crucible-clients.json``, runs its own entry check
  (``_targets_fault``), key form (``_declared_key``) and rule reading (``_makefile_declares``) on
  each entry the step writes for an arduino project, in a separate interpreter; it skips, naming
  the manifest, when the manifest, its arduino entry, the client file or the schema is absent.
- ``InstalledMavenClientConformanceTest`` — CR-MDB-111 AC10: the installed maven client, found
  through the manifest's ``mvn`` entry, runs its own entry check (``_targets_fault``), declared-entry
  read (``_declared_entry``) and profile read (``_profile_ids``) on each entry the step writes for
  a ``quarkus`` project, in a separate interpreter; it skips, naming the manifest, when the
  manifest, its ``mvn`` entry, the client file or the schema is absent.
- ``InstalledPythonClientConformanceTest`` — CR-MDB-112 AC8: the installed python client, found
  through the manifest's ``python`` entry, reads the ``[python] runner`` the step writes with its
  own runner reader, without the interpreter probe (``_declared_runner``), and accepts every suite
  the step's follow-up proposes, once added to the file, with its own suite reader
  (``_declared_suites``), in a separate interpreter; it skips, naming the manifest, when the
  manifest, its ``python`` entry, the client file or the schema is absent.

Isolation: every test but the conformance checks builds its schema and manifest under a
``tempfile`` home (``tests._helpers.declaration_schema_fixture``, ``write_declaration_manifest``).

Stdlib only.
"""

import json
import subprocess
import sys
import tempfile
import tomllib
import unittest
from pathlib import Path

from modelb_axi import declaration
from tests._helpers import (
    CRUCIBLE_MANIFEST_SPELLING,
    declaration_schema_fixture,
    installed_crucible_file,
    proposed_toml,
    write_declaration_manifest,
)

REMEDIATION = "install Crucible's released clients with Crucible's own installer"

#: §S4.1's marked bun entry, the one ``init`` declares for a fresh bun project.
BUN_TEST_ENTRY = {"framework": "bun-test", "junit": "flag", "coverage": "lcov", "test": True}
#: §S1.4's stream form, as a vitest entry carries it.
VITEST_ENTRY = {"framework": "vitest",
                "stream": {"codec": "crucible-events", "path": "env:CRUCIBLE_STREAM"}}
BUN_FRAMEWORKS = '["bun-test", "vitest", "playwright", "playwright-bdd"]'


class _TempHome(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory(prefix="mdb-declaration-")
        self.addCleanup(self._tmp.cleanup)
        self.home = Path(self._tmp.name)
        self.manifest = self.home / ".crucible" / "crucible-clients.json"


class SchemaReaderTest(_TempHome):
    """§S1.1, §S1.5, §S1.6 (AC1)."""

    def no_schema_warning(self, cause: str) -> str:
        return f"no test declaration written: {cause} — {REMEDIATION}"

    def test_reads_the_schema_and_version_the_manifest_names(self):
        schema = declaration_schema_fixture()
        write_declaration_manifest(self.home, schema)
        self.assertEqual(declaration.read_schema(self.home),
                         {"schema": schema, "version": 13, "warnings": []})

    def test_version_is_the_manifests_declaration_schema_version(self):
        schema = declaration_schema_fixture()
        write_declaration_manifest(self.home, schema, version=12)
        result = declaration.read_schema(self.home)
        self.assertEqual(result["version"], 12)
        self.assertEqual(result["schema"], schema)

    def test_newer_schema_is_read_and_warned_naming_its_version(self):
        schema = declaration_schema_fixture(version=14)
        schema["stacks"]["bun"]["entry"]["fields"]["shard"] = {"values": ["auto"], "default": None,
                                                              "required": False}
        write_declaration_manifest(self.home, schema)
        self.assertEqual(declaration.read_schema(self.home), {
            "schema": schema,
            "version": 14,
            "warnings": ["Crucible's declaration schema is version 14, newer than the 13 this "
                         "writer was built against; it writes only the stacks and fields it "
                         "knows"],
        })

    def test_no_manifest_is_no_schema_with_the_remediation(self):
        self.assertEqual(declaration.read_schema(self.home), {
            "schema": None,
            "version": None,
            "warnings": [self.no_schema_warning(f"{self.manifest} is absent")],
        })

    def test_manifest_without_declaration_schema_key_is_no_schema(self):
        write_declaration_manifest(self.home, declaration_schema_fixture())
        data = json.loads(self.manifest.read_text(encoding="utf-8"))
        del data["declaration_schema"]
        self.manifest.write_text(json.dumps(data), encoding="utf-8")
        self.assertEqual(declaration.read_schema(self.home), {
            "schema": None,
            "version": None,
            "warnings": [self.no_schema_warning(f"{self.manifest} has no declaration_schema key")],
        })

    def test_missing_schema_file_is_no_schema(self):
        schema_path = write_declaration_manifest(self.home, declaration_schema_fixture())
        schema_path.unlink()
        self.assertEqual(declaration.read_schema(self.home), {
            "schema": None,
            "version": None,
            "warnings": [self.no_schema_warning(f"the declaration schema {schema_path} is absent")],
        })

    def test_schema_file_that_does_not_parse_is_no_schema(self):
        schema_path = write_declaration_manifest(self.home, declaration_schema_fixture())
        schema_path.write_text('{"version": 13, "stacks": {', encoding="utf-8")
        self.assertEqual(declaration.read_schema(self.home), {
            "schema": None,
            "version": None,
            "warnings": [self.no_schema_warning(
                f"the declaration schema {schema_path} does not parse")],
        })

    def test_reads_only_under_the_given_home(self):
        # A second home holding a schema is never consulted: the seam is the argument.
        other = Path(self._tmp.name) / "other-home"
        write_declaration_manifest(other, declaration_schema_fixture())
        self.assertIsNone(declaration.read_schema(self.home)["schema"])
        self.assertEqual(declaration.read_schema(other)["version"], 13)


class _CheckCase(unittest.TestCase):
    def setUp(self):
        self.schema = declaration_schema_fixture()

    def assertAccepted(self, stack, key, entry):
        self.assertEqual(declaration.check_entry(self.schema, stack, key, dict(entry)),
                         {"entry": entry, "warnings": []})

    def assertRefused(self, stack, key, entry, fault):
        self.assertEqual(declaration.check_entry(self.schema, stack, key, entry),
                         {"entry": None, "warnings": [f'{stack} entry "{key}" not written: {fault}']})


class EntryValueShapeTest(_CheckCase):
    """§S1.3 — a list, ``pattern`` and ``board-listed``, each both ways (§S2.4)."""

    def test_list_shape_accepts_a_listed_framework(self):
        self.assertAccepted("bun", "test", BUN_TEST_ENTRY)

    def test_list_shape_refuses_an_unlisted_framework(self):
        self.assertRefused("bun", "test:unit", {"framework": "jest", "junit": "flag"},
                           f'framework "jest" is not one of {BUN_FRAMEWORKS}')

    def test_list_shape_in_a_nested_field_refuses_an_unlisted_value(self):
        self.assertRefused("rust", "ci",
                           {"framework": "nextest", "stream": {"codec": "nextest", "path": "stderr"}},
                           'stream.path "stderr" is not one of ["stdout"]')

    def test_pattern_shape_accepts_flag_and_an_env_variable(self):
        self.assertAccepted("bun", "test:e2e", {"framework": "playwright", "junit": "flag"})
        self.assertAccepted("bun", "test:e2e", {"framework": "playwright",
                                                "junit": "env:PLAYWRIGHT_JUNIT_OUTPUT_NAME"})

    def test_pattern_shape_refuses_what_is_neither_flag_nor_env_variable(self):
        for value in ("report.xml", "env:", "env:1ST", "flags"):
            with self.subTest(junit=value):
                self.assertRefused("bun", "test:e2e", {"framework": "playwright", "junit": value},
                                   f'junit "{value}" does not match flag or env:<VAR>')

    def test_board_listed_shape_accepts_a_non_empty_string(self):
        self.assertAccepted("bun", "test:unit", VITEST_ENTRY)
        self.assertAccepted("bun", "test:unit", {"framework": "vitest",
                                                 "stream": {"codec": "any-codec-the-board-lists",
                                                            "path": "env:CRUCIBLE_STREAM"}})

    def test_board_listed_shape_refuses_an_empty_or_non_string_value(self):
        for value, shown in (("", '""'), (7, "7")):
            with self.subTest(codec=value):
                self.assertRefused("bun", "test:unit",
                                   {"framework": "vitest",
                                    "stream": {"codec": value, "path": "env:CRUCIBLE_STREAM"}},
                                   f"stream.codec {shown} is not a non-empty string")


class EntryRuleTest(_CheckCase):
    """§S1.2 — the entry's and the fields' rules (§S2.4)."""

    def test_required_framework_missing_is_refused(self):
        self.assertRefused("bun", "test", {"junit": "flag"}, "framework is required")

    def test_required_nested_field_missing_is_refused(self):
        self.assertRefused("bun", "test:unit", {"framework": "vitest",
                                                "stream": {"codec": "crucible-events"}},
                           "stream.path is required")

    def test_neither_stream_nor_junit_is_refused_by_one_of(self):
        self.assertRefused("bun", "test", {"framework": "bun-test"},
                           "exactly one of stream, junit is required")

    def test_coverage_requires_junit_flag(self):
        self.assertRefused("bun", "test", {"framework": "bun-test", "junit": "env:JUNIT_PATH",
                                           "coverage": "lcov"},
                           'coverage requires junit "flag"')

    def test_coverage_requires_framework_bun_test(self):
        self.assertRefused("bun", "test:unit", {"framework": "vitest", "junit": "flag",
                                                "coverage": "lcov"},
                           'coverage requires framework "bun-test"')

    def test_console_value_with_a_when_rule_requires_its_framework(self):
        self.assertAccepted("bun", "test", {"framework": "bun-test", "junit": "flag",
                                            "console": "bun-console"})
        self.assertRefused("bun", "test:unit", {"framework": "vitest", "junit": "flag",
                                                "console": "bun-console"},
                           'console "bun-console" requires framework "bun-test"')

    def test_marker_takes_only_its_listed_values(self):
        self.assertRefused("bun", "test", dict(BUN_TEST_ENTRY, test=False),
                           "test false is not one of [true]")

    def test_rust_refused_field_is_refused(self):
        for field, value in (("junit", "flag"), ("console", "nextest"), ("coverage", "lcov")):
            with self.subTest(field=field):
                self.assertRefused("rust", "ci", {"framework": "nextest", field: value},
                                   f"{field} is refused")

    def test_rust_entry_with_framework_alone_is_accepted(self):
        self.assertAccepted("rust", "default", {"framework": "nextest"})


class SchemaGapTest(_CheckCase):
    """§S1.3/§S1.7 — what the schema lacks is skipped, and a warning names it."""

    def test_schema_without_the_stack_writes_no_entry_and_names_the_stack(self):
        del self.schema["stacks"]["rust"]
        self.assertEqual(declaration.check_entry(self.schema, "rust", "default",
                                                 {"framework": "nextest"}),
                         {"entry": None,
                          "warnings": ['the declaration schema has no rust stack, so rust entry '
                                       '"default" was not written']})

    def test_schema_without_a_field_leaves_that_field_out_and_names_it(self):
        del self.schema["stacks"]["bun"]["entry"]["fields"]["coverage"]
        self.assertEqual(declaration.check_entry(self.schema, "bun", "test", dict(BUN_TEST_ENTRY)),
                         {"entry": {"framework": "bun-test", "junit": "flag", "test": True},
                          "warnings": ['the declaration schema has no bun field coverage, so it '
                                       'was left out of bun entry "test"']})

    def test_unknown_value_shape_leaves_that_field_out_and_names_the_shape(self):
        self.schema["stacks"]["bun"]["entry"]["fields"]["console"]["values"] = {
            "enum-ref": "codecs.view"}
        entry = {"framework": "bun-test", "junit": "flag", "console": "bun-console"}
        self.assertEqual(declaration.check_entry(self.schema, "bun", "test", entry),
                         {"entry": {"framework": "bun-test", "junit": "flag"},
                          "warnings": ['the declaration schema gives bun field console a value '
                                       'shape this writer does not know (enum-ref), so it was '
                                       'left out of bun entry "test"']})


class StackTablePathShapeTest(unittest.TestCase):
    """§S1.3 — ``path``: the path exists and holds what the schema names."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory(prefix="mdb-declaration-project-")
        self.addCleanup(self._tmp.cleanup)
        self.project = Path(self._tmp.name)
        self.schema = declaration_schema_fixture()

    def test_directory_holding_package_json_is_accepted(self):
        (self.project / "web").mkdir()
        (self.project / "web" / "package.json").write_text("{}\n", encoding="utf-8")
        self.assertEqual(declaration.check_stack_table(self.schema, "bun", {"package_dir": "web"},
                                                       self.project),
                         {"table": {"package_dir": "web"}, "warnings": []})

    def test_directory_without_package_json_or_absent_is_refused(self):
        (self.project / "api").mkdir()
        for value in ("api", "missing"):
            with self.subTest(package_dir=value):
                self.assertEqual(
                    declaration.check_stack_table(self.schema, "bun", {"package_dir": value},
                                                  self.project),
                    {"table": None,
                     "warnings": [f'[bun] not written: package_dir "{value}" does not hold '
                                  f'package.json']})


class InstalledSchemaConformanceTest(unittest.TestCase):
    """§S9 — the one check that reads the installed schema: the parts §S1.2 names exist, and the
    entries the step writes check clean against it."""

    @classmethod
    def setUpClass(cls):
        manifest = Path.home() / ".crucible" / "crucible-clients.json"
        if not manifest.is_file():
            raise unittest.SkipTest(f"{CRUCIBLE_MANIFEST_SPELLING} is absent ({manifest})")
        try:
            data = json.loads(manifest.read_text(encoding="utf-8"))
        except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise unittest.SkipTest(f"{CRUCIBLE_MANIFEST_SPELLING} is unreadable ({exc})") from exc
        entry = data.get("declaration_schema") if isinstance(data, dict) else None
        path = entry.get("path") if isinstance(entry, dict) else None
        if not isinstance(path, str) or not Path(path).is_file():
            raise unittest.SkipTest(f"{CRUCIBLE_MANIFEST_SPELLING} names no installed "
                                    f"declaration_schema file")
        cls.result = declaration.read_schema()

    def test_installed_schema_is_read(self):
        self.assertIsInstance(self.result["schema"], dict)
        self.assertIsInstance(self.result["version"], int)

    def test_parts_the_reader_uses_exist(self):
        schema = self.result["schema"]
        self.assertIn("bun", schema["reserved_frameworks"])
        self.assertIn("rust", schema["reserved_frameworks"])
        for stack in ("bun", "rust"):
            with self.subTest(stack=stack):
                part = schema["stacks"][stack]
                self.assertIn("file", part["location"])
                self.assertIn("table", part["location"])
                for key in ("open", "other_stacks", "shape", "fields", "refused"):
                    self.assertIn(key, part["entry"])
                self.assertIn("framework", part["entry"]["fields"])
        bun = schema["stacks"]["bun"]
        self.assertEqual(bun["entry"]["key"]["gate"]["template"], "test:<tier>")
        marker = bun["entry"]["key"]["marker"]
        self.assertEqual((marker["field"], marker["values"], marker["at_most"], marker["script"]),
                         ("test", [True], 1, "present-with-body"))
        self.assertEqual(sorted(bun["entry"]["requires"]["one_of"]), ["junit", "stream"])
        self.assertIn("crucible.testScript", bun["package"]["refused"])
        self.assertIn("package_dir", bun["stack_table"]["fields"])
        self.assertIn("shape", bun["stack_table"])

    def test_the_entries_the_step_writes_check_clean(self):
        schema = self.result["schema"]
        for stack, key, entry in (("bun", "test", BUN_TEST_ENTRY),
                                  ("bun", "test:unit", VITEST_ENTRY),
                                  ("bun", "test:e2e", {"framework": "playwright",
                                                       "stream": dict(VITEST_ENTRY["stream"])}),
                                  ("rust", "default", {"framework": "nextest"})):
            with self.subTest(stack=stack, key=key):
                self.assertEqual(declaration.check_entry(schema, stack, key, dict(entry)),
                                 {"entry": entry, "warnings": []})


#: Executed by a SEPARATE interpreter (``-B``: no bytecode beside the installed client), never
#: imported here. Loads the client named by argv[1]; for each ``{key: entry}`` on stdin prints the
#: client's own entry fault, the key it forms from the key's place and target, and whether the
#: Makefile under the project dir argv[2] declares that target.
_ARDUINO_CLIENT_PROGRAM = (
    "import argparse, importlib.util, json, sys\n"
    "spec = importlib.util.spec_from_file_location('arduino_client_conformance', sys.argv[1])\n"
    "client = importlib.util.module_from_spec(spec)\n"
    "spec.loader.exec_module(client)\n"
    "answers = {}\n"
    "for key, entry in json.loads(sys.stdin.read()).items():\n"
    "    place, _, target = key.rpartition('/')\n"
    "    answers[key] = {'fault': client._targets_fault(entry),\n"
    "                    'key': client._declared_key(argparse.Namespace(dir=place), target),\n"
    "                    'declared': client._makefile_declares(sys.argv[2], place, target)}\n"
    "sys.stdout.write(json.dumps(answers))\n"
)


class InstalledArduinoClientConformanceTest(unittest.TestCase):
    """CR-MDB-110 AC11: every arduino entry the step writes — added by ``init``, upgraded by
    ``agents`` — passes the installed arduino client's own check, under the key the client forms,
    for a target the client reads in the Makefile. The schema is the installed one, copied into a
    temporary home; the client runs out of process."""

    TIER_TARGETS = ("junit-unit", "junit-module", "junit-integration", "junit-e2e", "junit-bdd")

    @classmethod
    def setUpClass(cls):
        client, reason = installed_crucible_file("arduino")
        if client is None:
            raise unittest.SkipTest(reason)
        cls.client = client
        manifest = Path.home() / ".crucible" / "crucible-clients.json"
        read = declaration.read_schema()
        if read["schema"] is None:
            raise unittest.SkipTest(f"{CRUCIBLE_MANIFEST_SPELLING} names no installed "
                                    f"declaration_schema file ({manifest})")
        cls.schema = read["schema"]

    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="mdb-arduino-conformance-")
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name).resolve()
        self.home = self.tmp / "home"
        write_declaration_manifest(self.home, self.schema)
        self.project = self.tmp / "proj"
        recipe = '\t./build/host_tests --events "$(CRUCIBLE_STREAM)"\n'
        places = {"tests/native": ("junit",) + self.TIER_TARGETS, "tests/sim": ("junit",),
                  "tests/hil": ("junit",)}
        for place, rules in places.items():
            makefile = self.project / place / "Makefile"
            makefile.parent.mkdir(parents=True)
            makefile.write_text("".join(f"{rule}:\n{recipe}" for rule in rules), encoding="utf-8")

    def client_answers(self, entries: dict) -> dict:
        result = subprocess.run(
            [sys.executable, "-B", "-c", _ARDUINO_CLIENT_PROGRAM, str(self.client),
             str(self.project)],
            input=json.dumps(entries), capture_output=True, text=True, timeout=60, cwd=self.tmp)
        self.assertEqual(result.returncode, 0, result.stderr)
        return json.loads(result.stdout)

    def written_targets(self, verb: str, text: str) -> dict:
        step = declaration.plan(self.project, ["arduino"], verb=verb, crucible_toml=text,
                                home=self.home)
        self.assertIsNotNone(step["crucible_toml"],
                             f"the step wrote no arduino entry: {step['declaration']}, "
                             f"{step['warnings']}")
        return tomllib.loads(step["crucible_toml"])["targets"]

    def test_every_entry_init_writes_passes_the_clients_own_check(self):
        targets = self.written_targets("init", '[gate]\nskip = ["push", "pr", "ci"]\n')
        expected = ({"tests/native/junit", "tests/sim/junit", "tests/hil/junit"}
                    | {f"tests/native/{target}" for target in self.TIER_TARGETS})
        self.assertEqual(set(targets), expected)
        answers = self.client_answers(targets)
        for key in sorted(expected):
            with self.subTest(key=key):
                self.assertEqual(answers[key], {"fault": None, "key": key, "declared": True})

    def test_an_entry_agents_upgrades_passes_the_clients_own_check(self):
        targets = self.written_targets(
            "agents", '[targets."tests/native/junit"]\njunit = "flag"\nframework = "x"\n')
        self.assertEqual(list(targets), ["tests/native/junit"])
        self.assertEqual(self.client_answers(targets)["tests/native/junit"],
                         {"fault": None, "key": "tests/native/junit", "declared": True})


#: Executed by a SEPARATE interpreter (``-B``), never imported here. Loads the client named by
#: argv[1]; for each ``{key: entry}`` on stdin prints the client's own entry fault and whether it
#: reads the key as declared in the ``crucible.toml`` at argv[2] (a refusal printed as its repr),
#: and the profile ids it reads from the pom at argv[3].
_MAVEN_CLIENT_PROGRAM = (
    "import importlib.util, json, sys\n"
    "spec = importlib.util.spec_from_file_location('maven_client_conformance', sys.argv[1])\n"
    "client = importlib.util.module_from_spec(spec)\n"
    "spec.loader.exec_module(client)\n"
    "answers = {}\n"
    "for key, entry in json.loads(sys.stdin.read()).items():\n"
    "    try:\n"
    "        declared = client._declared_entry(sys.argv[2], key)\n"
    "    except Exception as error:\n"
    "        declared = repr(error)\n"
    "    answers[key] = {'fault': client._targets_fault(entry), 'declared': declared}\n"
    "sys.stdout.write(json.dumps({'entries': answers,\n"
    "                             'profiles': sorted(client._profile_ids(sys.argv[3]))}))\n"
)

#: A Quarkus pom in the Maven POM namespace, declaring the profiles ``e2e``, ``bdd`` and ``native``.
_MAVEN_POM = (
    '<?xml version="1.0" encoding="UTF-8"?>\n'
    '<project xmlns="http://maven.apache.org/POM/4.0.0">\n'
    "  <modelVersion>4.0.0</modelVersion>\n  <artifactId>shop</artifactId>\n  <profiles>\n"
    "    <profile><id>e2e</id></profile>\n    <profile><id>bdd</id></profile>\n"
    "    <profile><id>native</id></profile>\n  </profiles>\n</project>\n"
)


class InstalledMavenClientConformanceTest(unittest.TestCase):
    """CR-MDB-111 AC10: every Maven entry the step writes — added by ``init`` for a ``quarkus``
    project, upgraded by ``agents`` — passes the installed maven client's own check
    (``_targets_fault``) and is read by it as declared (``_declared_entry``); the ``e2e`` and
    ``bdd`` tiers the step declares are the client's own profile ids (``_profile_ids``). The
    client is found through ``~/.crucible/crucible-clients.json``'s ``mvn`` entry and runs out of
    process; the schema is the installed one, copied into a temporary home."""

    @classmethod
    def setUpClass(cls):
        client, reason = installed_crucible_file("mvn")
        if client is None:
            raise unittest.SkipTest(reason)
        cls.client = client
        manifest = Path.home() / ".crucible" / "crucible-clients.json"
        read = declaration.read_schema()
        if read["schema"] is None:
            raise unittest.SkipTest(f"{CRUCIBLE_MANIFEST_SPELLING} names no installed "
                                    f"declaration_schema file ({manifest})")
        cls.schema = read["schema"]

    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="mdb-maven-conformance-")
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name).resolve()
        self.home = self.tmp / "home"
        write_declaration_manifest(self.home, self.schema)
        self.project = self.tmp / "proj"
        self.project.mkdir()
        (self.project / "pom.xml").write_text(_MAVEN_POM, encoding="utf-8")

    def written(self, verb: str, text: str) -> tuple[dict, dict]:
        """The targets the step writes, and the client's answers on the file it wrote."""
        step = declaration.plan(self.project, ["quarkus"], verb=verb, crucible_toml=text,
                                home=self.home)
        self.assertIsNotNone(step["crucible_toml"],
                             f"the step wrote no maven entry: {step['declaration']}, "
                             f"{step['warnings']}")
        path = self.project / "crucible.toml"
        path.write_text(step["crucible_toml"], encoding="utf-8")
        targets = tomllib.loads(step["crucible_toml"])["targets"]
        result = subprocess.run(
            [sys.executable, "-B", "-c", _MAVEN_CLIENT_PROGRAM, str(self.client), str(path),
             str(self.project / "pom.xml")],
            input=json.dumps(targets), capture_output=True, text=True, timeout=60, cwd=self.tmp)
        self.assertEqual(result.returncode, 0, result.stderr)
        return targets, json.loads(result.stdout)

    def test_every_entry_init_writes_passes_the_clients_own_check(self):
        targets, answers = self.written("init", '[gate]\nskip = ["push", "pr", "ci"]\n')
        expected = {"unit", "module", "integration", "e2e", "bdd", "regression"}
        self.assertEqual(set(targets), expected)
        self.assertEqual(set(targets) & {"e2e", "bdd"},
                         set(answers["profiles"]) & {"e2e", "bdd"})
        for key in sorted(expected):
            with self.subTest(key=key):
                self.assertEqual(answers["entries"][key], {"fault": None, "declared": True})

    def test_an_entry_agents_upgrades_passes_the_clients_own_check(self):
        targets, answers = self.written(
            "agents", '[targets.regression]\nframework = "surefire"\njunit = "flag"\n'
                      'stream = { codec = "nextest", path = "stdout" }\ncoverage = "jacoco"\n')
        self.assertEqual(list(targets), ["regression"])
        self.assertEqual(answers["entries"]["regression"], {"fault": None, "declared": True})


#: Executed by a SEPARATE interpreter (``-B``), never imported here. Loads the client named by
#: argv[1] and prints, for the project at argv[2], the runner its own reader reads from the
#: project's ``crucible.toml`` (never the interpreter probe) and the suites its own suite reader
#: accepts (a refusal printed as its repr).
_PYTHON_CLIENT_PROGRAM = (
    "import importlib.util, json, sys\n"
    "spec = importlib.util.spec_from_file_location('python_client_conformance', sys.argv[1])\n"
    "client = importlib.util.module_from_spec(spec)\n"
    "spec.loader.exec_module(client)\n"
    "runner = client._declared_runner(sys.argv[2])[0]\n"
    "try:\n"
    "    suites = {suite.key: suite._asdict() for suite in client._declared_suites(sys.argv[2])}\n"
    "except Exception as error:\n"
    "    suites = repr(error)\n"
    "sys.stdout.write(json.dumps({'runner': runner, 'suites': suites}))\n"
)


class InstalledPythonClientConformanceTest(unittest.TestCase):
    """CR-MDB-112 AC8: the ``[python] runner`` the step writes is the one the installed python
    client's own reader reads (``_declared_runner``, no interpreter probe), and every suite the
    step's follow-up proposes, once added to ``crucible.toml`` with its start directory real and
    holding a test, is accepted by the client's own suite reader (``_declared_suites``) with no
    refusal. The client is found through ``~/.crucible/crucible-clients.json``'s ``python`` entry
    and runs out of process; the schema is the installed one, copied into a temporary home."""

    @classmethod
    def setUpClass(cls):
        client, reason = installed_crucible_file("python")
        if client is None:
            raise unittest.SkipTest(reason)
        cls.client = client
        manifest = Path.home() / ".crucible" / "crucible-clients.json"
        read = declaration.read_schema()
        if read["schema"] is None:
            raise unittest.SkipTest(f"{CRUCIBLE_MANIFEST_SPELLING} names no installed "
                                    f"declaration_schema file ({manifest})")
        cls.schema = read["schema"]

    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="mdb-python-conformance-")
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name).resolve()
        self.home = self.tmp / "home"
        write_declaration_manifest(self.home, self.schema)
        self.project = self.tmp / "proj"
        for rel in ("tests/shop/unit/test_a.py", "tests/shop/integration/test_b.py"):
            (self.project / rel).parent.mkdir(parents=True, exist_ok=True)
            (self.project / rel).write_text("", encoding="utf-8")

    def declared(self, start: str) -> tuple[dict, dict]:
        """Run ``init`` on the project from ``start``; write the step's ``crucible.toml`` (or
        ``start`` when it wrote none) with the proposed suites added; return the proposed targets
        and the client's answers on that file."""
        step = declaration.plan(self.project, ["python"], verb="init", crucible_toml=start,
                                home=self.home)
        blocks = [proposed_toml(followup) for followup in step["declaration"]["followups"]
                  if proposed_toml(followup)]
        self.assertEqual(len(blocks), 1, f"the step proposed no suites in one follow-up: "
                                         f"{step['declaration']}, {step['warnings']}")
        text = (step["crucible_toml"] or start) + "\n" + blocks[0]
        (self.project / "crucible.toml").write_text(text, encoding="utf-8")
        result = subprocess.run(
            [sys.executable, "-B", "-c", _PYTHON_CLIENT_PROGRAM, str(self.client),
             str(self.project)],
            capture_output=True, text=True, timeout=60, cwd=self.tmp)
        self.assertEqual(result.returncode, 0, result.stderr)
        return tomllib.loads(blocks[0])["targets"], json.loads(result.stdout)

    def expected_suites(self, framework: str) -> dict:
        return {f"{tier}/shop": {"key": f"{tier}/shop", "tier": tier, "framework": framework,
                                 "start_dir": f"tests/shop/{tier}", "pattern": None}
                for tier in ("unit", "integration")}

    def test_a_pytest_projects_runner_and_proposed_suites_are_the_clients_own(self):
        (self.project / "conftest.py").write_text("import pytest\n", encoding="utf-8")
        start = '[gate]\nskip = ["push", "pr", "ci"]\n'
        targets, answers = self.declared(start)
        self.assertEqual(set(targets), {"unit/shop", "integration/shop"})
        self.assertEqual(answers["runner"], "pytest")
        self.assertEqual(answers["suites"], self.expected_suites("pytest"))

    def test_a_unittest_projects_proposed_suites_are_the_clients_own(self):
        start = '[gate]\nskip = ["push", "pr", "ci"]\n'
        targets, answers = self.declared(start)
        self.assertEqual(set(targets), {"unit/shop", "integration/shop"})
        self.assertIsNone(answers["runner"])
        self.assertEqual(answers["suites"], self.expected_suites("unittest"))


if __name__ == "__main__":
    unittest.main()
