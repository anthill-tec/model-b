"""The test declaration: the schema reader, the entry checks and the two file writers
(CR-MDB-099 §S1/§S2).

- :func:`read_schema` reads the declaration schema Crucible installs beside its clients. Its
  path and version come from Crucible's manifest, found through the preflight's home seam
  (:func:`modelb_axi.capabilities.crucible_manifest_path`); Model B holds no copy of the
  schema's vocabulary (§S1.1). With no schema it returns none and one warning naming the cause
  and the remediation (§S1.5); a newer schema is read, with a warning naming its version (§S1.6).
- :func:`check_entry` and :func:`check_stack_table` check an entry, or bun's ``[bun]`` table,
  against the schema's fields, value shapes and rules (§S1.2/§S1.3/§S2.4). The first fault, in
  the schema's field order, refuses it; what the schema lacks is left out, with a warning (§S1.7).
- :func:`write_package_json` and :func:`write_crucible_toml` are the writers, one per file and
  pure over text (§S2.2/§S2.3): each takes the file's text, the intended declaration and the
  schema, and returns ``{"text", "warnings", "followups"}``. ``text`` is the new text (the input
  itself when nothing changes), or ``None`` when the file must not be written. A value of
  ``None`` in the intended declaration removes that key. The callers write ``text`` atomically.
- :func:`firmware_directory` resolves an arduino project's firmware directory, and
  :func:`plan` detects its native test targets beside bun's and rust's (CR-MDB-110 §S1/§S2).
- :func:`maven_directory` resolves a Maven project's directory, and :func:`plan` declares the
  ``java`` and ``quarkus`` stacks' tiers from its ``pom.xml`` (CR-MDB-111 §S1).
- :func:`plan` writes a pytest project's ``[python] runner`` and proposes, never writes, its
  ``tests/<pkg>/<tier>`` suites in one follow-up (CR-MDB-112 §S1/§S2).

Nothing here writes a file, runs a process or opens a connection. Stdlib only (PRD D10).
"""

import configparser
import copy
import fnmatch
import json
import posixpath
import re
import shlex
import tomllib
import xml.etree.ElementTree as ET
from pathlib import Path

from modelb_axi.capabilities import crucible_manifest_path
from modelb_axi.requirements import requirement

#: The declaration-schema version this writer was built against (§S1.6).
SCHEMA_VERSION = 13

#: The one constant Model B holds: the stream form a bun entry declares. The schema's bun
#: ``stream.codec`` is board-listed and names no value (§S1.4).
BUN_STREAM = {"codec": "crucible-events", "path": "env:CRUCIBLE_STREAM"}

#: The remediation the ``crucible`` requirement already gives (§S1.5).
NO_SCHEMA_REMEDIATION = requirement("crucible")["remediation"]

#: The stack whose entries ``package.json`` holds, and the one whose ``[targets.*]`` entries
#: this writer creates in ``crucible.toml``.
_PACKAGE_STACK = "bun"
_TOML_TARGETS_STACK = "rust"

#: The arduino stack, its test places under the firmware directory, and the tiers whose verbs
#: run a declared ``junit-<tier>`` target in ``tests/native`` (CR-MDB-110 §S2.1/§S2.2).
_ARDUINO_STACK = "arduino"
_ARDUINO_PLACES = ("tests/native", "tests/sim", "tests/hil")
_ARDUINO_TIER_PLACE = "tests/native"
_ARDUINO_TIERS = ("unit", "module", "integration", "e2e", "bdd")
#: The text a place's Makefile mentions when it writes the stream (CR-MDB-110 §S2.3, R1).
_ARDUINO_STREAM_VARIABLE = "CRUCIBLE_STREAM"
#: The ``.env`` variable naming the firmware directory (CR-MDB-110 §S1).
ARDUINO_DIR_VARIABLE = "ARDUINO_CRUCIBLE_PROJECT_DIR"

#: The schema's Maven part, the stacks it serves, the tiers every Maven project gets, and the
#: ones it gets only for a pom profile of the same id (CR-MDB-111 §S1.2, R1).
_MAVEN_STACK = "maven"
_MAVEN_STACKS = ("java", "quarkus")
_MAVEN_TIERS = ("unit", "module", "integration", "e2e", "bdd", "regression")
_MAVEN_PROFILE_TIERS = ("e2e", "bdd")
#: The ``.env`` variable naming the Maven directory (CR-MDB-111 §S1.1).
MAVEN_DIR_VARIABLE = "CRUCIBLE_MAVEN_DIR"

#: The python stack; pytest's own configuration files at the project root, and the ``conftest.py``
#: places, each a signal by its presence alone; and each runner's default test-file names
#: (CR-MDB-112 §S1.1, §S2.1, R1/R2).
_PYTHON_STACK = "python"
_PYTEST = "pytest"
_START_DIR = "start_dir"
_PYTEST_FILES = ("pytest.toml", ".pytest.toml", "pytest.ini", ".pytest.ini", "conftest.py",
                 "tests/conftest.py")
_PYTEST_INI_SECTIONS = (("tox.ini", "pytest"), ("setup.cfg", "tool:pytest"))
_TEST_FILE_NAMES = {"unittest": ("test_*.py",), "pytest": ("test_*.py", "*_test.py")}
#: The follow-up of a ``[python] runner = "pytest"`` written (CR-MDB-112 §S1.2).
_PYTEST_INTERPRETER_FOLLOWUP = (
    'crucible.toml: [python] runner = "pytest" is declared, as the project configures pytest; '
    "the interpreter the python client runs must import pytest, or every run is refused")

#: Why a stack table's field holds the value it does, for the kept-value warning (§S2.3).
_STACK_TABLE_FIELD_MEANING = {("bun", "package_dir"): "the directory holding package.json"}

_PLACEHOLDER = re.compile(r"(<[^<>]+>)")
_VARIABLE_NAME = r"[A-Za-z_][A-Za-z0-9_]*"
#: A placeholder standing for other than a variable name: ``<PATTERN>`` is a file-name glob,
#: any text that is not blank, as the python client reads it.
_PLACEHOLDER_FORMS = {"<PATTERN>": r"[\s\S]*\S[\s\S]*"}
_BARE_KEY = re.compile(r"[A-Za-z0-9_-]+")
_TOML_HEADER = re.compile(r"^\s*\[\[?\s*(?P<name>[^\[\]]+?)\s*\]\]?\s*(?:#.*)?$")
_TOML_KEY_PART = re.compile(
    r"\s*(?:\"(?P<basic>(?:[^\"\\]|\\.)*)\"|'(?P<literal>[^']*)'|(?P<bare>[A-Za-z0-9_-]+))\s*")
_MISSING = object()


# ----------------------------------------------------------------------------- the schema ----

def read_schema(home: Path | None = None) -> dict:
    """``{"schema", "version", "warnings"}`` from the manifest under ``home`` (``$HOME`` when
    ``None``) (§S1.1/§S1.5/§S1.6). With no schema, ``schema`` and ``version`` are ``None`` and
    the one warning names the cause and the remediation."""
    manifest_path = crucible_manifest_path(home)
    if not manifest_path.is_file():
        return _no_schema(f"{manifest_path} is absent")
    parsed, manifest = _load_json(manifest_path)
    if not parsed:
        return _no_schema(f"{manifest_path} does not parse")
    entry = _table(manifest, "declaration_schema")
    path = entry.get("path")
    if not isinstance(path, str) or not path:
        return _no_schema(f"{manifest_path} has no declaration_schema key")
    schema_path = Path(path)
    if not schema_path.is_absolute():
        schema_path = manifest_path.parent / schema_path
    if not schema_path.is_file():
        return _no_schema(f"the declaration schema {schema_path} is absent")
    parsed, schema = _load_json(schema_path)
    if not parsed or not isinstance(schema, dict):
        return _no_schema(f"the declaration schema {schema_path} does not parse")
    version = entry.get("version")
    if not _is_int(version):
        version = schema.get("version") if _is_int(schema.get("version")) else None
    warnings = []
    if version is not None and version > SCHEMA_VERSION:
        warnings.append(f"Crucible's declaration schema is version {version}, newer than the "
                        f"{SCHEMA_VERSION} this writer was built against; it writes only the "
                        f"stacks and fields it knows")
    return {"schema": schema, "version": version, "warnings": warnings}


def check_entry(schema: dict, stack: str, key: str, entry: dict) -> dict:
    """``{"entry", "warnings"}``: ``entry`` checked against ``stack``'s entry in ``schema``
    (§S1.2/§S1.3/§S2.4). A field the schema lacks, or gives a value shape this writer does not
    know, is left out with a warning (§S1.7); the first fault, in the schema's field order,
    refuses the entry (``entry`` ``None``) with a warning naming it."""
    label = f'{stack} entry "{key}"'
    part = _stack_part(schema, stack)
    if part is None:
        return {"entry": None, "warnings": [
            f"the declaration schema has no {stack} stack, so {label} was not written"]}
    spec = _table(part, "entry")
    fields = _table(spec, "fields")
    if not fields:
        return {"entry": None, "warnings": [
            f"the declaration schema has no {stack} entry fields, so {label} was not written"]}
    refused = _list(spec, "refused")
    marker = _table(_table(spec, "key"), "marker")
    marker_field = marker.get("field")

    known = set(fields) | set(refused) | ({marker_field} if marker_field else set())
    kept, warnings = _strip_unknown(fields, entry, known, None,
                                    lambda name: f"{stack} field {name}", label)
    fault = _fields_fault(fields, kept, "", None)
    if fault is None:
        fault = next((f"{name} is refused" for name in refused if name in kept), None)
    marker_values = marker.get("values")
    if (fault is None and marker_field in kept and isinstance(marker_values, list)
            and not _one_of(kept[marker_field], marker_values)):
        fault = f"{marker_field} {_show(kept[marker_field])} is not one of {_show(marker_values)}"
    if fault is None:
        one_of = _list(_table(spec, "requires"), "one_of")
        if one_of and sum(name in kept for name in one_of) != 1:
            fault = f"exactly one of {', '.join(one_of)} is required"
    if fault is not None:
        return {"entry": None, "warnings": warnings + [f"{label} not written: {fault}"]}
    return {"entry": kept, "warnings": warnings}


def check_stack_table(schema: dict, stack: str, table: dict, project: Path) -> dict:
    """``{"table", "warnings"}``: ``stack``'s table in ``crucible.toml`` (bun's ``[bun]``)
    checked against the schema's ``stack_table``; a ``path`` value is resolved against
    ``project`` (§S1.3). A fault refuses the table (``table`` ``None``) with a warning."""
    part = _stack_part(schema, stack)
    spec = _table(part, "stack_table")
    fields = _table(spec, "fields")
    if not fields:
        return {"table": None, "warnings": [
            f"the declaration schema has no {stack} stack table, so [{stack}] was not written"]}
    table_name = spec.get("table")
    name = table_name if isinstance(table_name, str) else stack
    label = f"[{name}]"
    kept, warnings = _strip_unknown(fields, table, set(fields), project,
                                    lambda field: f"{label} field {field}", label)
    fault = _fields_fault(fields, kept, "", project)
    if fault is not None:
        return {"table": None, "warnings": warnings + [f"{label} not written: {fault}"]}
    return {"table": kept, "warnings": warnings}


# ---------------------------------------------------------------------------- the writers ----

def write_package_json(text: str, targets: dict, schema: dict, *,
                       rel: str = "package.json") -> dict:
    """``{"text", "warnings", "followups"}`` for ``package.json`` with ``targets`` declared under
    ``crucible.targets`` and the schema's refused package keys removed (§S2.2). ``rel`` names
    the file in warnings and follow-ups. A malformed file, or one with its own formatting, is not
    rewritten (``text`` ``None``) and a follow-up gives the declaration to add."""
    snippet = '"crucible": ' + _show({"targets": targets})

    def refuse(reason: str) -> dict:
        return {"text": None, "warnings": [],
                "followups": [f"{rel} {reason}, so it was not rewritten; add this declaration "
                              f"by hand: {snippet}"]}

    if text.startswith("\ufeff"):
        return refuse("starts with a byte order mark")
    try:
        data = json.loads(text)
    except json.JSONDecodeError:
        return refuse("is not valid JSON")
    if not isinstance(data, dict):
        return refuse("has a top-level value that is not an object")
    if "crucible" in data and not isinstance(data["crucible"], dict):
        return refuse("has a crucible key that is not an object")
    if "targets" in data.get("crucible", {}) and not isinstance(data["crucible"]["targets"], dict):
        return refuse("has a crucible.targets key that is not an object")
    form = _json_form(text)
    if _dump_json(data, *form) != text:
        return refuse("has its own formatting")

    warnings: list[str] = []
    for dotted in _refused_package_keys(schema):
        _pop_path(data, dotted.split("."))
    had_crucible = "crucible" in data
    crucible = data.get("crucible", {})
    had_targets = "targets" in crucible
    declared = crucible.get("targets", {})
    for key, intended in targets.items():
        existing = declared.get(key, _MISSING)
        other = _other_framework(schema, _PACKAGE_STACK, existing)
        if other is not None:
            warnings.append(f"{rel}: crucible.targets.{key} holds another stack's entry "
                            f"(framework {_show(other)}), so it was left as it is")
        elif intended is None:
            declared.pop(key, None)
        elif existing is _MISSING:
            checked = check_entry(schema, _PACKAGE_STACK, key, _without_none(intended))
            warnings.extend(checked["warnings"])
            if checked["entry"] is not None:
                declared[key] = checked["entry"]
        elif not isinstance(existing, dict):
            warnings.append(f"{rel}: crucible.targets.{key} is not an object, so it was left as "
                            f"it is")
        else:
            _merge(existing, intended)
    if declared or had_targets:
        crucible["targets"] = declared
    if crucible or had_crucible:
        data["crucible"] = crucible
    return {"text": _dump_json(data, *form), "warnings": warnings, "followups": []}


def write_crucible_toml(text: str, declaration: dict, schema: dict, *,
                        target_stacks: dict[str, str] | None = None) -> dict:
    """``{"text", "warnings", "followups"}`` for ``crucible.toml`` with ``declaration`` —
    ``{"targets": {key: entry}, "gate": {...}, "<stack>": {...}}`` — written as table-scoped
    text edits (§S2.3). A new ``[targets.<key>]`` entry is checked first (§S2.4); another stack's
    entry is left as it is (§S2.5); ``[gate]`` keeps its keys, and a stack table's differing value
    is kept with a warning. A file that does not parse, or an edit that would not read back as the
    intended data, is not written (``text`` ``None``).

    ``target_stacks`` maps a ``[targets.*]`` key to the stack whose step declared it; each entry
    is checked, and another stack's entry recognised, against that stack, and a key the map does
    not name is rust's (CR-MDB-110 §S2.6)."""
    try:
        data = tomllib.loads(text)
    except tomllib.TOMLDecodeError:
        return {"text": None, "warnings": [_unparsed(_CRUCIBLE_TOML)], "followups": []}
    warnings: list[str] = []
    edits: list[tuple[list[str], dict | None]] = []
    for section, body in declaration.items():
        if section == "targets":
            edits.extend(_toml_target_edits(data, body, schema, warnings,
                                            target_stacks or {}))
        else:
            edits.extend(_toml_table_edits(data, section, body, warnings))
    newline = "\r\n" if "\r\n" in text else "\n"
    for path, fields in edits:
        new_text = _edit_toml_table(text, path, fields, newline)
        expected = _expected_toml(data, path, fields)
        if new_text == text:
            continue
        try:
            reread = tomllib.loads(new_text)
        except tomllib.TOMLDecodeError:
            reread = _MISSING
        if not isinstance(reread, dict) or reread != expected:
            header = _toml_header(path)
            wanted = ", ".join(f"{_toml_key(k)} = {_toml_value(v)}" if v is not None
                               else f"remove {_toml_key(k)}" for k, v in (fields or {}).items())
            return {"text": None, "warnings": warnings,
                    "followups": [f"crucible.toml: an edit to {header} would not read back as "
                                  f"intended, so the file was not written; add to {header} by "
                                  f"hand: {wanted}"]}
        text, data = new_text, reread
    return {"text": text, "warnings": warnings, "followups": []}


# -------------------------------------------------------------------------- detection ----

#: The runner prefixes a command loses before it is matched, one at most (§S3.1 "Parsing").
_RUNNER_PREFIXES = (("bun", "x"), ("bun", "run"), ("pnpm", "exec"), ("bunx",), ("npx",),
                    ("yarn",))
_ASSIGNMENT = re.compile(r"[A-Za-z_][A-Za-z0-9_]*=")
_SEPARATORS = frozenset({"&&", "||", ";", "|"})

#: The line the step adds to a recognised ``vitest.config.*`` (§S5.4).
VITEST_LINE = ('reporters: process.env.CRUCIBLE_REPORTERS ? ["default", '
               '`${process.env.CRUCIBLE_REPORTERS}/vitest-crucible.ts`] : ["default"],')
_VITEST_WIRED = "vitest-crucible.ts"
_VITEST_CONFIGS = ("vitest.config.ts", "vitest.config.mts", "vitest.config.js",
                   "vitest.config.mjs")
_PLAYWRIGHT_CONFIGS = ("playwright.config.ts", "playwright.config.mts", "playwright.config.js",
                       "playwright.config.mjs")

#: Playwright's reporter, which the step names and never adds itself (§S3.6).
PLAYWRIGHT_REPORTER = "$CRUCIBLE_REPORTERS/playwright-crucible.ts"
_PLAYWRIGHT_FRAMEWORKS = ("playwright", "playwright-bdd")


def parse_script(body: str) -> list[list[str]] | None:
    """``body`` split into commands on ``&&``, ``||``, ``;`` and ``|``, each split with
    ``shlex``, its leading environment assignments dropped and then one runner prefix
    (§S3.1 "Parsing"); ``None`` when the body does not split."""
    lexer = shlex.shlex(body, posix=True, punctuation_chars=";&|")
    lexer.whitespace_split = True
    try:
        tokens = list(lexer)
    except ValueError:
        return None
    commands: list[list[str]] = [[]]
    for token in tokens:
        if token in _SEPARATORS:
            commands.append([])
        else:
            commands[-1].append(token)
    parsed = []
    for command in commands:
        command = command[_command_start(command):]
        if command:
            parsed.append(command)
    return parsed


def _command_start(command: list[str]) -> int:
    """The index of ``command``'s first word once its leading environment assignments and then
    one runner prefix are dropped (§S3.1 "Parsing")."""
    start = 0
    while start < len(command) and _ASSIGNMENT.match(command[start]):
        start += 1
    for prefix in _RUNNER_PREFIXES:
        if tuple(command[start:start + len(prefix)]) == prefix:
            return start + len(prefix)
    return start


def _raw_words(body: str) -> list[tuple[int, int]] | None:
    """The ``(start, end)`` spans in ``body`` of the words :func:`parse_script`'s lexer splits
    it into, quotes and escapes kept as written: whitespace splits, a run of ``;``, ``&`` and
    ``|`` is a word of its own, and an unquoted ``#`` ends the line; ``None`` when the body does
    not split (CR-MDB-139 item 2)."""
    spans: list[tuple[int, int]] = []
    index, size = 0, len(body)
    while index < size:
        char = body[index]
        if char.isspace():
            index += 1
            continue
        if char == "#":
            index = body.find("\n", index)
            index = size if index < 0 else index + 1
            continue
        start = index
        if char in ";&|":
            while index < size and body[index] in ";&|":
                index += 1
            spans.append((start, index))
            continue
        quote = None
        while index < size:
            char = body[index]
            if quote is None and (char.isspace() or char in ";&|#"):
                break
            if char == "\\" and quote != "'":
                if index + 1 >= size:
                    return None
                index += 1
            elif char == quote:
                quote = None
            elif quote is None and char in "'\"":
                quote = char
            index += 1
        if quote is not None:
            return None
        spans.append((start, index))
    return spans


def detect_script(name: str, body: str, *, rel: str = "package.json") -> dict:
    """``{"entry", "followups"}``: the bun entry §S3.1's table yields for the script ``name``
    of ``rel``, or ``entry`` ``None`` with a follow-up naming the script and the file (the
    precedence, bun-test-last, watch and not-recognised rules)."""
    label = f"{rel}: script {_show(name)}"

    def undeclared(why: str) -> dict:
        return {"entry": None, "followups": [f"{label} {why}, so it was not declared"]}

    commands = (parse_script(body) if isinstance(body, str) else None) or []
    found = [(index, _recognise(command)) for index, command in enumerate(commands)]
    found = [(index, match) for index, match in found if match is not None]
    if not found:
        return undeclared("runs no test command the declaration recognises; declare it by "
                          "hand under crucible.targets")
    if any(watch for _index, (_framework, watch) in found):
        return undeclared("runs in watch or UI mode")
    frameworks = {framework for _index, (framework, _watch) in found}
    if "playwright-bdd" in frameworks and frameworks <= {"playwright-bdd", "playwright"}:
        frameworks = {"playwright-bdd"}
    if len(frameworks) > 1:
        return undeclared(f"runs more than one test framework ({', '.join(sorted(frameworks))}); "
                          f"give each its own script")
    framework = frameworks.pop()
    if framework == "bun-test":
        if found[-1][0] != len(commands) - 1:
            return undeclared("runs bun test before another command, and the client appends "
                              "its report flags to the end of the script; make bun test its "
                              "last command")
        return {"entry": {"framework": "bun-test", "junit": "flag"}, "followups": []}
    return {"entry": {"framework": framework, "stream": dict(BUN_STREAM)}, "followups": []}


def wire_vitest(text: str) -> str | None:
    """``text`` with :data:`VITEST_LINE` as the first line inside ``test: {`` when it has §S5.4's
    one recognised shape; ``text`` itself when it already names ``vitest-crucible.ts`` (§S5.3);
    ``None`` for any other shape (§S5.5)."""
    if _VITEST_WIRED in text:
        return text
    lines = text.splitlines(keepends=True)
    defines = [index for index, line in enumerate(lines) if "defineConfig({" in line]
    if len(defines) != 1:
        return None
    blocks = [index for index in range(defines[0] + 1, len(lines))
              if lines[index].rstrip().endswith("test: {")]
    if len(blocks) != 1:
        return None
    start = blocks[0]
    first = next((index for index in range(start + 1, len(lines)) if lines[index].strip()), None)
    if first is None or lines[first].lstrip().startswith("}"):
        return None
    depth = 1
    for index in range(start + 1, len(lines)):
        line = lines[index]
        depth += line.count("{") - line.count("}")
        if depth <= 0:
            break
        if line.lstrip().startswith("reporters:"):
            return None
    else:
        return None
    first_line = lines[first]
    indent = first_line[:len(first_line) - len(first_line.lstrip(" \t"))]
    ending = lines[start][len(lines[start].rstrip("\r\n")):] or "\n"
    lines.insert(start + 1, indent + VITEST_LINE + ending)
    return "".join(lines)


# ---------------------------------------------------------------------------- the step ----

def firmware_directory(root: Path, value: str | None) -> dict:
    """``{"directory", "followups"}``: the firmware directory the root ``.env``'s
    ``ARDUINO_CRUCIBLE_PROJECT_DIR`` ``value`` names, relative to ``root`` (``""`` the root
    itself), normalised; or ``directory`` ``None`` with one follow-up naming the value and why
    it names no usable firmware directory (CR-MDB-110 §S1)."""
    if value is None:
        return {"directory": "", "followups": []}
    if Path(value).is_absolute():
        return _refused_firmware(value, "is an absolute path")
    normalised = posixpath.normpath(value) if value else "."
    if normalised == ".":
        return {"directory": "", "followups": []}
    base = root.resolve()
    path = (root / normalised).resolve()
    if not path.is_relative_to(base):
        return _refused_firmware(value, "resolves outside the project root")
    if not path.exists():
        return _refused_firmware(value, "names no directory: it is missing")
    if not path.is_dir():
        return _refused_firmware(value, "names a file, not a directory")
    if not (path / ".env").is_file():
        return _refused_firmware(value, "names a directory holding no .env, which the arduino "
                                        "client refuses as a project directory")
    return {"directory": normalised, "followups": []}


def maven_directory(root: Path, value: str | None) -> dict:
    """``{"directory", "why"}``: the Maven directory the root ``.env``'s ``CRUCIBLE_MAVEN_DIR``
    ``value`` names, relative to ``root`` (``""`` the root itself, for an unset or empty value),
    normalised; or ``directory`` ``None`` with ``why`` the value names no usable one — an absolute
    value, one outside the root, one naming no directory, or one in double quotes, which the maven
    client reads as part of the path (CR-MDB-111 §S1.1)."""
    if not value:
        return {"directory": "", "why": None}
    if len(value) >= 2 and value[0] == value[-1] == '"':
        return {"directory": None, "why": "is in double quotes, which the maven client reads as "
                                          "part of the path"}
    if Path(value).is_absolute():
        return {"directory": None, "why": "is an absolute path"}
    normalised = posixpath.normpath(value)
    if normalised == ".":
        return {"directory": "", "why": None}
    path = (root / normalised).resolve()
    if not path.is_relative_to(root.resolve()):
        return {"directory": None, "why": "resolves outside the project root"}
    if not path.exists():
        return {"directory": None, "why": "names no directory: it is missing"}
    if not path.is_dir():
        return {"directory": None, "why": "names a file, not a directory"}
    return {"directory": normalised, "why": None}


def plan(root: Path, stacks: list[str], *, verb: str, crucible_toml: str | None,
         sub_projects: list[str] | tuple = (), token: str | None = None,
         home: Path | None = None, arduino_project_dir: str | None = None,
         maven_dir: str | None = None) -> dict:
    """The declaration step for ``verb`` (``init``, ``agents`` or ``migrate``) over the project at
    ``root``
    (§S3/§S4/§S5/§S7). It reads the schema, detects, validates and renders; it writes nothing.

    ``crucible_toml`` is the text of the project's ``crucible.toml`` the step starts from (for
    ``init``, the one it is about to write), or ``None`` when there is none. Returns
    ``{"declaration", "warnings", "texts", "crucible_toml", "followups_if_written"}``: the
    envelope's ``declaration`` key, the verb's warnings, ``{relative path: new text}`` for every
    other file to write, ``crucible.toml``'s new text (``None`` when the step leaves it as it
    is), and ``{relative path: [follow-up]}`` for the follow-ups among the declaration's that
    hold only once that file is written (a caller leaving it unwritten drops them).

    ``init`` declares every recognised script and profile, and creates a standalone bun
    project's minimal ``package.json``; ``agents`` brings existing entries to the current shape
    and adds none but the one an older ``crucible.testScript`` names (§S4.2); ``migrate``
    detects as ``init`` does but creates no file, giving a follow-up for each missing one
    (§S6.4). ``sub_projects`` are the monorepo's sub-project directories (§S3.5, §S3.7).

    With ``"arduino"`` among ``stacks``, ``arduino_project_dir`` is the root ``.env``'s
    ``ARDUINO_CRUCIBLE_PROJECT_DIR`` value (``None`` when unset): it names the firmware directory
    whose test places are detected and whose ``[targets."<place>/<target>"]`` entries are
    declared and upgraded (CR-MDB-110 §S1/§S2). A firmware in a sub-project is declared in that
    directory's own ``crucible.toml``: edited when it exists (its new text among ``texts``, keyed
    by its project-relative path), else given a follow-up holding the entries (§S3, R3).

    With ``"java"`` or ``"quarkus"`` among ``stacks``, ``maven_dir`` is the root ``.env``'s
    ``CRUCIBLE_MAVEN_DIR`` value as written (``None`` when unset): its ``pom.xml``'s profiles add
    the ``e2e`` and ``bdd`` tiers to the four every Maven project gets, each a ``[targets.<tier>]``
    entry in the root ``crucible.toml``; a tier key another stack holds, or rust's step adds in the
    same run, is left (CR-MDB-111 §S1, R1/R2)."""
    read = read_schema(home)
    state = {"written": [], "unchanged": [], "followups": [], "warnings": list(read["warnings"]),
             "texts": {}}
    result = {"declaration": {"schema_version": read["version"], "written": state["written"],
                              "unchanged": state["unchanged"],
                              "followups": state["followups"]},
              "warnings": state["warnings"], "texts": state["texts"], "crucible_toml": None,
              "followups_if_written": {}}
    schema = read["schema"]
    if schema is None:
        return result
    toml_data = _parse_toml(crucible_toml)
    toml_decl: dict = {}
    # CR-MDB-110 §S2.6: with the firmware at the root, the root file holds arduino's entries too.
    arduino_here = False
    if _ARDUINO_STACK in stacks:
        firmware = firmware_directory(root, arduino_project_dir)
        state["followups"].extend(firmware["followups"])
        arduino_here = firmware["directory"] == ""
        if firmware["directory"]:
            _plan_firmware_file(root, firmware["directory"], schema, state, verb=verb)
    if "bun" in stacks:
        bun_table = _plan_bun(root, schema, state, verb=verb, toml_data=toml_data,
                              sub_projects=list(sub_projects), token=token)
        if bun_table:
            toml_decl["bun"] = bun_table
    if "rust" in stacks:
        targets = _plan_rust(root, schema, state, verb=verb, toml_data=toml_data,
                             dirs=[""] + list(sub_projects), skip_arduino_keys=arduino_here)
        if targets:
            toml_decl["targets"] = targets
    target_stacks: dict[str, str] = {}
    if arduino_here:
        targets = _plan_arduino(root, "", schema, state, verb=verb, toml_data=toml_data)
        if targets:
            toml_decl.setdefault("targets", {}).update(targets)
            target_stacks = dict.fromkeys(targets, _ARDUINO_STACK)
    maven_here = any(stack in stacks for stack in _MAVEN_STACKS)
    if maven_here:
        targets = _plan_maven(root, schema, state, verb=verb, toml_data=toml_data,
                              maven_dir=maven_dir, rust_here="rust" in stacks,
                              rust_keys=set(toml_decl.get("targets", {})) - set(target_stacks))
        if targets:
            toml_decl.setdefault("targets", {}).update(targets)
            target_stacks.update(dict.fromkeys(targets, _MAVEN_STACK))
    python_here = _PYTHON_STACK in stacks
    python_at = len(state["followups"])
    if python_here:
        planned = {key: target_stacks.get(key, _TOML_TARGETS_STACK)
                   for key in toml_decl.get("targets", {})}
        python_table = _plan_python(root, schema, state, verb=verb, toml_data=toml_data,
                                    planned=planned, crucible_toml=crucible_toml)
        if python_table:
            toml_decl["python"] = python_table
    listed = "rust" in stacks or arduino_here or maven_here or python_here
    result["crucible_toml"] = _plan_root_file(crucible_toml, toml_decl, schema, state,
                                              target_stacks=target_stacks, listed=listed,
                                              bun_here="bun" in stacks)
    _add_runner_followup(result, state, toml_decl, at=python_at)
    return result


def _add_runner_followup(result: dict, state: dict, toml_decl: dict, *, at: int) -> None:
    """The interpreter follow-up, at ``at`` among the follow-ups, only when the root file's new
    text holds the ``[python] runner = "pytest"`` this step declared (CR-MDB-112 §S1.2); it
    holds only once that file is written."""
    text = result["crucible_toml"]
    table = _parse_toml(text).get("python") if text is not None else None
    if "python" in toml_decl and isinstance(table, dict) and table.get("runner") == _PYTEST:
        state["followups"].insert(at, _PYTEST_INTERPRETER_FOLLOWUP)
        result["followups_if_written"][_CRUCIBLE_TOML] = [_PYTEST_INTERPRETER_FOLLOWUP]


def _plan_root_file(crucible_toml: str | None, toml_decl: dict, schema: dict, state: dict, *,
                    target_stacks: dict[str, str], listed: bool, bun_here: bool) -> str | None:
    """The root ``crucible.toml``'s new text, or ``None`` when the step leaves it as it is,
    with the file listed in ``written`` or ``unchanged``. A missing file gets the declaration as
    a follow-up; with nothing to declare, the file is listed unchanged for a stack that declares
    there (``listed``), and for bun only when it does not parse."""
    if crucible_toml is None:
        if toml_decl:
            state["followups"].append(
                f"{_CRUCIBLE_TOML} is missing, and this step creates none, so this declaration "
                f"was not written; add the file by hand, holding:\n{_toml_tables(toml_decl)}")
        return None
    if not toml_decl:
        # Bun reads the file only for its [bun] table, so it lists the file only when it does
        # not parse: one warning, as for the stacks that declare their targets there.
        unparsed = not parses(crucible_toml)
        if listed or (bun_here and unparsed):
            if unparsed:
                state["warnings"].append(_unparsed(_CRUCIBLE_TOML))
            state["unchanged"].append(_CRUCIBLE_TOML)
        return None
    written = write_crucible_toml(crucible_toml, toml_decl, schema, target_stacks=target_stacks)
    state["warnings"].extend(written["warnings"])
    state["followups"].extend(written["followups"])
    if written["text"] is not None and written["text"] != crucible_toml:
        state["written"].append(_CRUCIBLE_TOML)
        return written["text"]
    state["unchanged"].append(_CRUCIBLE_TOML)
    return None


def minimal_package_json(token: str) -> str:
    """A fresh standalone bun project's ``package.json`` before its declaration (§S4.1, R2/R5)."""
    return _dump_json({"name": token, "version": "0.1.0", "scripts": {"test": "bun test"}},
                      "  ", "\n", True)


# ------------------------------------------------------------------------ the step's helpers ----

_CRUCIBLE_TOML = "crucible.toml"
_PACKAGE_JSON = "package.json"
_OLD_TEST_SCRIPT = "testScript"
#: The verbs that add an entry for each recognised script and profile (§S4.1, §S6).
_DETECTING_VERBS = ("init", "migrate")


def _recognise(command: list[str]) -> tuple[str, bool] | None:
    """``(framework, watch)`` for a recognised command (§S3.1's table), else ``None``."""
    head, rest = command[0], command[1:]
    flags = {arg.split("=", 1)[0] for arg in rest if arg.startswith("-")}
    watch = bool(flags & {"--watch", "--ui"})
    if head == "bun" and rest[:1] == ["test"]:
        return "bun-test", watch
    if head == "vitest":
        if not rest or rest[0] == "run" or rest[0].startswith("-"):
            return "vitest", watch
        if rest[0] in ("watch", "dev"):
            return "vitest", True
        return None
    if head == "playwright" and rest[:1] == ["test"]:
        return "playwright", watch
    if head in ("bddgen", "playwright-bdd"):
        return "playwright-bdd", watch
    return None


def _rel(directory: str, name: str) -> str:
    return f"{directory}/{name}" if directory else name


def _read_text(path: Path, rel: str, state: dict) -> str | None:
    """The file's text with its line endings kept, or ``None`` with a warning."""
    try:
        return path.read_bytes().decode("utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        state["warnings"].append(f"{rel} cannot be read ({exc}), so the step left it as it is")
        return None


def parses(text: str) -> bool:
    """Whether ``text`` parses as TOML: the one test of a ``crucible.toml`` that does not."""
    try:
        tomllib.loads(text)
    except tomllib.TOMLDecodeError:
        return False
    return True


def _unparsed(rel: str) -> str:
    """The warning for the ``crucible.toml`` at ``rel`` that does not parse."""
    return f"{rel} does not parse, so the test declaration was not written to it"


def _parse_toml(text: str | None) -> dict:
    if text is None:
        return {}
    try:
        return tomllib.loads(text)
    except tomllib.TOMLDecodeError:
        return {}


def _package_data(text: str) -> dict | None:
    """``package.json``'s data when the writer could rewrite it, else ``None`` (§S2.2)."""
    if text.startswith("\ufeff"):
        return None
    try:
        data = json.loads(text)
    except json.JSONDecodeError:
        return None
    if not isinstance(data, dict):
        return None
    crucible = data.get("crucible", {})
    if not isinstance(crucible, dict) or not isinstance(crucible.get("targets", {}), dict):
        return None
    return data


def _plan_bun(root: Path, schema: dict, state: dict, *, verb: str, toml_data: dict,
              sub_projects: list[str], token: str | None) -> dict:
    """Plan every ``package.json`` the step acts on (§S3.1–§S3.5); returns the ``[bun]`` table
    to declare, or ``{}``."""
    dirs = [d for d in [""] + sub_projects if (root / d / _PACKAGE_JSON).is_file()]
    if verb == "init":
        if not dirs and not sub_projects:
            _plan_package(root, "", schema, state, verb=verb,
                          created=minimal_package_json(token or root.name))
            return {}
        if not dirs:
            state["followups"].append(
                f"no {_PACKAGE_JSON} at the root or in a sub-project, and init cannot tell which "
                f"sub-project is bun's; add one there, then run `modelb-axi agents`")
            return {}
    else:
        table = toml_data.get("bun")
        package_dir = table.get("package_dir") if isinstance(table, dict) else None
        if (isinstance(package_dir, str) and package_dir and package_dir not in dirs
                and (root / package_dir / _PACKAGE_JSON).is_file()):
            dirs.append(package_dir)
        if not dirs and verb == "migrate":
            where = " at the root or in a sub-project" if sub_projects else ""
            state["followups"].append(
                f"no {_PACKAGE_JSON}{where}, and migrate creates none; add one, then run "
                f"`modelb-axi migrate` again to declare its test scripts")
            return {}
    for directory in dirs:
        _plan_package(root, directory, schema, state, verb=verb)
    if len(dirs) > 1:
        names = ", ".join(_rel(d, _PACKAGE_JSON) for d in dirs)
        state["warnings"].append(f"several package.json files were declared ({names}); "
                                 f"Crucible's bun client reads one")
        return {}
    if verb in _DETECTING_VERBS and dirs and dirs[0]:
        checked = check_stack_table(schema, _PACKAGE_STACK, {"package_dir": dirs[0]}, root)
        state["warnings"].extend(checked["warnings"])
        return checked["table"] or {}
    return {}


def _plan_package(root: Path, directory: str, schema: dict, state: dict, *, verb: str,
                  created: str | None = None) -> None:
    """Plan one ``package.json``: detect, mark, upgrade, then Playwright's follow-ups and
    Vitest's wiring (§S3.1–§S3.4, §S3.6, §S5)."""
    rel = _rel(directory, _PACKAGE_JSON)
    if created is None:
        text = _read_text(root / rel, rel, state)
        if text is None:
            return
    else:
        text = created
    data = _package_data(text)
    if data is None:
        refused = write_package_json(text, {}, schema, rel=rel)
        state["warnings"].extend(refused["warnings"])
        state["followups"].extend(refused["followups"])
        state["unchanged"].append(rel)
        return
    raw_scripts = data.get("scripts")
    scripts: dict = raw_scripts if isinstance(raw_scripts, dict) else {}
    crucible = data.get("crucible", {})
    existing = crucible.get("targets", {})
    desired: dict = {}
    entries: dict = {}

    def body(name: object) -> str | None:
        value = scripts.get(name) if isinstance(name, str) else None
        return value if isinstance(value, str) and value.strip() else None

    for key, entry in existing.items():
        if not isinstance(entry, dict) or _other_framework(schema, _PACKAGE_STACK, entry):
            continue
        upgraded = _upgrade_bun_entry(entry, key, body(key), rel, state)
        entries[key] = upgraded
        if upgraded != entry:
            desired[key] = upgraded
    if verb in _DETECTING_VERBS:
        found = {name: detect_script(name, scripts[name], rel=rel) for name in scripts
                 if (name == "test" or name.startswith("test:")) and name not in existing
                 and isinstance(scripts[name], str)}
        # CR-MDB-139 item 1: beside bun-test tiers, declared or declared here, the plain
        # `test` script is not declared.
        tiered = _has_bun_tier({**entries, **{name: detected["entry"]
                                              for name, detected in found.items()}})
        for name, detected in found.items():
            # A skipped `test` script keeps the follow-ups its detection gave.
            state["followups"].extend(detected["followups"])
            if name == "test" and tiered:
                continue
            if detected["entry"] is not None:
                desired[name] = entries[name] = detected["entry"]
    old = crucible.get(_OLD_TEST_SCRIPT)
    # CR-MDB-139 item 1: beside bun-test tiers, only a `test:` tier an older testScript names
    # is declared.
    if (isinstance(old, str) and old not in entries
            and (old.startswith("test:") or not _has_bun_tier(entries))):
        old_body = body(old)
        detected = (detect_script(old, old_body, rel=rel) if old_body is not None
                    else {"entry": None})
        if detected["entry"] is not None:
            desired[old] = entries[old] = detected["entry"]
        else:
            state["followups"].append(
                f"{rel}: the older crucible.{_OLD_TEST_SCRIPT} named {_show(old)}, a script the "
                f"step could not declare; declare the project's test script by hand")
    _mark(entries, desired, old, body)
    _unpassed_flags_followup(entries, body("test"), rel, state)

    refused_present = any(_has_path(data, key.split(".")) for key in _refused_package_keys(schema))
    final_targets = existing
    if desired or refused_present:
        written = write_package_json(text, desired, schema, rel=rel)
        state["warnings"].extend(written["warnings"])
        state["followups"].extend(written["followups"])
        if written["text"] is not None and (created is not None or written["text"] != text):
            state["written"].append(rel)
            state["texts"][rel] = written["text"]
            final_targets = {**existing, **{key: entries[key] for key in desired
                                            if key in entries}}
        else:
            state["unchanged"].append(rel)
    elif created is None:
        state["unchanged"].append(rel)
    else:
        return
    package_dir = root / directory
    for key, entry in final_targets.items():
        if not isinstance(entry, dict):
            continue
        if entry.get("framework") in _PLAYWRIGHT_FRAMEWORKS:
            config = next((name for name in _PLAYWRIGHT_CONFIGS
                           if (package_dir / name).is_file()), _PLAYWRIGHT_CONFIGS[0])
            state["followups"].append(
                f"{rel}: entry {_show(key)} is a {entry['framework']} entry; add Crucible's "
                f"reporter {PLAYWRIGHT_REPORTER} to the reporters of "
                f"{_rel(directory, config)} (the step never edits a Playwright config)")
    vitest_scripts = [body(key) for key, entry in final_targets.items()
                      if isinstance(entry, dict) and entry.get("framework") == "vitest"]
    seen: set = set()
    for script in vitest_scripts:
        _plan_vitest(root, directory, script, state, seen)


def _has_path(data: dict, parts: list[str]) -> bool:
    table: object = data
    for part in parts:
        if not isinstance(table, dict) or part not in table:
            return False
        table = table[part]
    return True


def _upgrade_bun_entry(entry: dict, key: str, script: str | None, rel: str,
                       state: dict) -> dict:
    """An existing bun entry with only a missing ``framework`` and a missing record added, as
    its script would declare them (§S3.3)."""
    has_record = "junit" in entry or "stream" in entry
    if "framework" in entry and has_record:
        return entry
    detected = (detect_script(key, script, rel=rel) if script is not None
                else {"entry": None, "followups": []})
    found = detected["entry"]
    upgraded = dict(entry)
    if "framework" not in upgraded:
        if found is None:
            state["followups"].append(
                f"{rel}: entry {_show(key)} has no framework, and the step could not tell its "
                f"script's; add its framework by hand")
            return entry
        upgraded["framework"] = found["framework"]
    if not has_record:
        if found is not None and found["framework"] == upgraded["framework"]:
            record = {name: value for name, value in found.items() if name != "framework"}
        elif upgraded["framework"] == "bun-test":
            record = {"junit": "flag"}
        else:
            record = {"stream": dict(BUN_STREAM)}
        upgraded.update(record)
    return upgraded


def _has_bun_tier(entries: dict) -> bool:
    """Whether ``entries`` hold a bun-test tier: a ``test:`` key under ``bun-test``
    (CR-MDB-139 item 1)."""
    return any(name.startswith("test:") and isinstance(entry, dict)
               and entry.get("framework") == "bun-test" for name, entry in entries.items())


def _unpassed_flags_followup(entries: dict, script: str | None, rel: str, state: dict) -> None:
    """The follow-up naming, verbatim, the arguments the ``test`` script passes to ``bun test`` when it
    is left undeclared or unmarked beside bun-test tiers: the gate's whole-suite fallback runs
    a bare ``bun test`` (CR-MDB-139 item 2)."""
    test_entry = entries.get("test")
    if script is None or not _has_bun_tier(entries) or (
            isinstance(test_entry, dict) and test_entry.get("test") is True):
        return
    spans = _raw_words(script) or []
    commands: list[list[tuple[int, int]]] = [[]]
    for start, end in spans:
        if script[start:end] in _SEPARATORS:
            commands.append([])
        else:
            commands[-1].append((start, end))
    for command in commands:
        words = ["".join(shlex.split(script[start:end])) for start, end in command]
        first = _command_start(words)
        if words[first:first + 2] == ["bun", "test"] and len(words) > first + 2:
            # The arguments exactly as the script writes them, quotes included.
            flags = script[command[first + 2][0]:command[-1][1]]
            state["followups"].append(
                f"{rel}: the test script passes {flags} to `bun test`, but beside the bun-test "
                f"tier suites it is not the whole-suite run, and the gate's whole-suite fallback "
                f"runs a bare `bun test` without {flags}; put them in bunfig.toml or in each "
                f"tier's script")
            return


def _mark(entries: dict, desired: dict, old: object, body) -> None:
    """At most one entry marked: an existing mark, else the older ``testScript``'s script, else
    ``test``; a bun-test entry the step marks also gets ``coverage`` (§S3.2). Beside a bun-test
    tier nothing is marked (CR-MDB-139 item 1)."""
    if any(entry.get("test") is True for entry in entries.values()) or _has_bun_tier(entries):
        return
    candidates = [old, "test"] if isinstance(old, str) else ["test"]
    chosen = next((name for name in candidates if name in entries and body(name) is not None),
                  None)
    if chosen is None:
        return
    entry = dict(entries[chosen])
    if (entry.get("framework") == "bun-test" and entry.get("junit") == "flag"
            and "coverage" not in entry):
        entry["coverage"] = "lcov"
    entry["test"] = True
    desired[chosen] = entries[chosen] = entry


def _vitest_flags(script: str | None) -> tuple[str | None, bool]:
    """The config file a vitest command names with ``--config`` or ``-c``, and whether it
    passes ``--root`` (§S5.1/§S5.2)."""
    config, root = None, False
    for command in parse_script(script or "") or []:
        if command[0] != "vitest":
            continue
        for index, arg in enumerate(command):
            name, _sep, value = arg.partition("=")
            if name in ("--root", "-r", "--dir"):
                root = True
            elif name in ("--config", "-c"):
                if value:
                    config = value
                elif index + 1 < len(command):
                    config = command[index + 1]
    return config, root


def _plan_vitest(root: Path, directory: str, script: str | None, state: dict,
                 seen: set) -> None:
    """Wire one vitest entry's config, or give the line to add (§S5)."""
    named, passes_root = _vitest_flags(script)
    package_dir = root / directory
    if named is not None:
        config = named
    else:
        config = next((name for name in _VITEST_CONFIGS if (package_dir / name).is_file()), None)
    rel = _rel(directory, config or _VITEST_CONFIGS[0])
    if rel in seen:
        return
    seen.add(rel)
    line = f"add this line as the first line inside its test block: {VITEST_LINE}"
    if passes_root:
        state["followups"].append(f"{rel}: the script passes --root, so the step edited no "
                                  f"Vitest config; {line}")
        return
    if config is None or not (package_dir / config).is_file():
        state["followups"].append(f"{rel}: no such Vitest config, so the step edited none; "
                                  f"create it and {line}")
        return
    text = _read_text(package_dir / config, rel, state)
    if text is None:
        return
    wired = wire_vitest(text)
    if wired is None:
        state["followups"].append(f"{rel}: not a shape the step edits, so it was left as it "
                                  f"is; {line}")
        state["unchanged"].append(rel)
    elif wired == text:
        state["unchanged"].append(rel)
    else:
        state["written"].append(rel)
        state["texts"][rel] = wired


def _plan_rust(root: Path, schema: dict, state: dict, *, verb: str, toml_data: dict,
               dirs: list[str], skip_arduino_keys: bool = False) -> dict:
    """The ``[targets.*]`` declaration for rust (§S3.7): every existing rust entry upgraded and,
    for ``init`` and ``migrate``, one entry per nextest profile. With ``skip_arduino_keys``, a
    ``<place>/<target>`` key is arduino's and is skipped (CR-MDB-110 §S2.6)."""
    part = _stack_part(schema, _TOML_TARGETS_STACK)
    if part is None:
        state["warnings"].append("the declaration schema has no rust stack, so no rust entry "
                                 "was written")
        return {}
    spec = _table(part, "entry")
    fields = _table(spec, "fields")
    refused = [name for name in _list(spec, "refused") if isinstance(name, str)]
    framework_spec = _table(fields, "framework")
    framework = framework_spec.get("default")
    if not isinstance(framework, str):
        values = framework_spec.get("values")
        framework = values[0] if isinstance(values, list) and values else None
    if framework is None:
        state["warnings"].append("the declaration schema names no rust framework, so no rust "
                                 "entry was written")
        return {}
    sources: dict[str, list[str]] = {"default": []}
    for directory in dirs:
        rel = _rel(directory, ".config/nextest.toml")
        if not (root / rel).is_file():
            continue
        text = _read_text(root / rel, rel, state)
        if text is None:
            continue
        try:
            profiles = tomllib.loads(text).get("profile", {})
        except tomllib.TOMLDecodeError:
            state["warnings"].append(f"{rel} does not parse, so its profiles were not declared")
            continue
        for name in profiles if isinstance(profiles, dict) else {}:
            sources.setdefault(name, []).append(directory or ".")
    existing = toml_data.get("targets", {})
    existing = existing if isinstance(existing, dict) else {}
    plain = {"framework": framework}
    targets: dict = {}
    for key, entry in existing.items():
        if not isinstance(entry, dict) or _other_framework(schema, _TOML_TARGETS_STACK, entry):
            continue
        if skip_arduino_keys and _is_arduino_key(key):
            continue
        header = _toml_header(["targets", key])
        changes: dict[str, object] = {name: None for name in refused if name in entry}
        if "framework" not in entry:
            changes["framework"] = framework
        after = dict(entry)
        _merge(after, changes)
        # A refused field is refused for every sub-project alike, so a shared key still loses
        # it; only what differs once it is gone is kept, with the warning.
        shared = sorted(set(sources.get(key, [])))
        if len(shared) > 1 and after != plain:
            state["warnings"].append(f"{_CRUCIBLE_TOML}: {header} differs from the entry the "
                                     f"sub-projects {', '.join(shared)} share; it was kept")
        fault = _fields_fault(fields, after, "", None)
        if fault is not None:
            state["warnings"].append(f"{_CRUCIBLE_TOML}: {header} {fault}; it was kept")
        if changes:
            targets[key] = changes
    if verb in _DETECTING_VERBS:
        for key in sources:
            if key not in existing and not (skip_arduino_keys and _is_arduino_key(key)):
                targets[key] = dict(plain)
    return targets


def _plan_arduino(root: Path, directory: str, schema: dict, state: dict, *, verb: str,
                  toml_data: dict) -> dict:
    """The ``[targets.*]`` declaration for arduino in the firmware ``directory``'s file
    (CR-MDB-110 §S2): every existing arduino entry brought to the schema's entry whatever its
    Makefile (R4) and, for ``init`` and ``migrate``, one entry per detected key whose Makefile
    writes the stream (R1); a key whose Makefile does not gets R1's follow-up."""
    entry = _arduino_entry(schema)
    if entry is None:
        state["warnings"].append(
            "the declaration schema's arduino part does not name exactly one framework, stream "
            "codec and stream path, so no arduino entry was written")
        return {}
    refused = [name for name in _list(_table(_stack_part(schema, _ARDUINO_STACK), "entry"),
                                      "refused") if isinstance(name, str)]
    makefiles: dict[str, tuple[str, str | None]] = {}
    unreadable: set[str] = set()
    for place in _ARDUINO_PLACES:
        rel = _rel(directory, f"{place}/Makefile")
        text = None
        if (root / rel).is_file():
            text = _read_text(root / rel, rel, state)
            if text is None:
                unreadable.add(place)
        makefiles[place] = (rel, text)

    def stream_followup(key: str) -> None:
        place = key.rpartition("/")[0]
        rel, text = makefiles[place]
        if place in unreadable or _ARDUINO_STREAM_VARIABLE in (text or ""):
            return
        why = "is missing" if text is None else f"does not mention {_ARDUINO_STREAM_VARIABLE}"
        state["followups"].append(
            f"{rel} {why}, so the entry "
            f"{_toml_header(['targets', key])} is not declared as a stream it writes; the "
            f"Makefile must first write one test-end line per test to the file "
            f"{_ARDUINO_STREAM_VARIABLE} names, then run `modelb-axi migrate` for the entry:\n"
            f"{_toml_tables({'targets': {key: entry}})}")

    existing = toml_data.get("targets", {})
    existing = existing if isinstance(existing, dict) else {}
    targets: dict = {}
    for key, current in existing.items():
        if (not _is_arduino_key(key) or not isinstance(current, dict)
                or _other_framework(schema, _ARDUINO_STACK, current)):
            continue
        changes: dict[str, object] = {name: None for name in refused if name in current}
        for name, value in entry.items():
            if current.get(name, _MISSING) != value:
                changes[name] = copy.deepcopy(value)
        if changes:
            targets[key] = changes
        stream_followup(key)
    if verb in _DETECTING_VERBS:
        for key in _arduino_keys(makefiles):
            if key in existing:
                continue
            if _ARDUINO_STREAM_VARIABLE in (makefiles[key.rpartition("/")[0]][1] or ""):
                targets[key] = copy.deepcopy(entry)
            else:
                stream_followup(key)
    return targets


def _plan_firmware_file(root: Path, directory: str, schema: dict, state: dict, *,
                        verb: str) -> None:
    """The arduino declaration for a firmware in the sub-project ``directory``, in that
    directory's own ``crucible.toml`` (CR-MDB-110 §S3, R3): an existing file is edited and named
    by its project-relative path in ``written`` or ``unchanged``; a missing one is created by no
    verb and gets one follow-up holding the entries; one that cannot be read is warned and
    left."""
    rel = _rel(directory, _CRUCIBLE_TOML)
    path = root / rel
    if not path.is_file():
        targets = _plan_arduino(root, directory, schema, state, verb=verb, toml_data={})
        if targets:
            state["followups"].append(
                f"{rel} is missing, and this step creates none, so this declaration was not "
                f"written; add the file, holding:\n{_toml_tables({'targets': targets})}"
                f"then run `modelb-axi migrate`")
        return
    text = _read_text(path, rel, state)
    if text is None:
        return
    targets = _plan_arduino(root, directory, schema, state, verb=verb,
                            toml_data=_parse_toml(text))
    if not targets:
        if not parses(text):
            state["warnings"].append(_unparsed(rel))
        state["unchanged"].append(rel)
        return
    written = write_crucible_toml(text, {"targets": targets}, schema,
                                  target_stacks=dict.fromkeys(targets, _ARDUINO_STACK))
    # The writer names the file plain crucible.toml; this one is named by its path (AC8).
    state["warnings"].extend(_named(message, rel) for message in written["warnings"])
    state["followups"].extend(_named(message, rel) for message in written["followups"])
    if written["text"] is not None and written["text"] != text:
        state["written"].append(rel)
        state["texts"][rel] = written["text"]
    else:
        state["unchanged"].append(rel)


def _named(message: str, rel: str) -> str:
    """``message`` with a leading ``crucible.toml`` replaced by the file's path ``rel``."""
    if message.startswith(_CRUCIBLE_TOML):
        return rel + message[len(_CRUCIBLE_TOML):]
    return message


def _arduino_keys(makefiles: dict[str, tuple[str, str | None]]) -> list[str]:
    """The keys the readable Makefiles' rules yield: a place's ``junit`` rule, and each
    ``junit-<tier>`` rule in ``tests/native`` (CR-MDB-110 §S2.1/§S2.2)."""
    keys = []
    for place, (_rel_path, text) in makefiles.items():
        if text is None:
            continue
        targets = ["junit"] + ([f"junit-{tier}" for tier in _ARDUINO_TIERS]
                               if place == _ARDUINO_TIER_PLACE else [])
        keys.extend(f"{place}/{target}" for target in targets if _makefile_rule(text, target))
    return keys


def _makefile_rule(text: str, target: str) -> bool:
    """Whether ``text`` holds a rule for ``target``: a line matching ``^<target>\\s*:``, the
    arduino client's own reading (CR-MDB-110 §S2.1)."""
    return re.search(rf"^{re.escape(target)}\s*:", text, re.MULTILINE) is not None


def _is_arduino_key(key: str) -> bool:
    """Whether ``key`` has the form ``<place>/<target>`` for a test place (CR-MDB-110 §S2.6)."""
    place, _sep, target = key.rpartition("/")
    return place in _ARDUINO_PLACES and bool(target)


def _arduino_entry(schema: dict) -> dict | None:
    """The arduino entry the schema names — its one ``framework``, ``stream.codec`` and
    ``stream.path`` value — or ``None`` when it has no arduino part or any of the three does not
    name exactly one value (CR-MDB-110 §S2.5)."""
    fields = _table(_table(_stack_part(schema, _ARDUINO_STACK), "entry"), "fields")
    stream_fields = _table(_table(fields, "stream"), "fields")
    framework = _single_value(_table(fields, "framework"))
    codec = _single_value(_table(stream_fields, "codec"))
    path = _single_value(_table(stream_fields, "path"))
    if framework is None or codec is None or path is None:
        return None
    return {"framework": framework, "stream": {"codec": codec, "path": path}}


def _plan_maven(root: Path, schema: dict, state: dict, *, verb: str, toml_data: dict,
                maven_dir: str | None, rust_here: bool, rust_keys: set[str]) -> dict:
    """The ``[targets.<tier>]`` declaration for the Maven stacks (CR-MDB-111 §S1): every existing
    Maven entry brought to the schema's entry and, for ``init`` and ``migrate``, one entry per
    tier the project can run (R1). A tier key holding another stack's entry, a framework-less one
    with rust among the stacks (R2), or one rust's step adds in this run (``rust_keys``) is left;
    a detecting verb names it in one follow-up (§S1.4–§S1.5)."""
    entry = _maven_entry(schema)
    if entry is None:
        state["warnings"].append(
            "the declaration schema's maven part does not name exactly one framework and one "
            "console, so no maven entry was written")
        return {}
    refused = [name for name in _list(_table(_stack_part(schema, _MAVEN_STACK), "entry"),
                                      "refused") if isinstance(name, str)]
    detecting = verb in _DETECTING_VERBS
    wanted = _maven_tiers(root, entry, state, maven_dir) if detecting else []
    existing = toml_data.get("targets", {})
    existing = existing if isinstance(existing, dict) else {}
    targets: dict = {}
    for tier in _MAVEN_TIERS:
        current = existing.get(tier, _MISSING)
        holder = _tier_holder(schema, tier, current, rust_here=rust_here, rust_keys=rust_keys)
        if holder is not None:
            if tier in wanted:
                state["followups"].append(
                    f"{_CRUCIBLE_TOML}: {_toml_header(['targets', tier])} holds the {holder} "
                    f"stack's entry, so the Maven tier {tier} was not declared there; a tier "
                    f"key holds one stack's entry")
            continue
        if current is _MISSING or not isinstance(current, dict):
            # A key that is not a table is passed on, so the writer names it; agents passes
            # nothing on, so it names the key itself, in the writer's words.
            if tier in wanted:
                targets[tier] = dict(entry)
            elif current is not _MISSING and not detecting:
                state["warnings"].append(f"{_CRUCIBLE_TOML}: {_toml_header(['targets', tier])} "
                                         "is not a table, so it was left as it is")
            continue
        changes: dict[str, object] = {name: None for name in refused if name in current}
        for name, value in entry.items():
            if current.get(name, _MISSING) != value:
                changes[name] = value
        if changes:
            targets[tier] = changes
    return targets


def _maven_entry(schema: dict) -> dict | None:
    """The Maven entry the schema names — its one ``framework`` and ``console`` value — or
    ``None`` when it has no maven part or either does not name exactly one value (CR-MDB-111
    §S1.3)."""
    fields = _table(_table(_stack_part(schema, _MAVEN_STACK), "entry"), "fields")
    framework = _single_value(_table(fields, "framework"))
    console = _single_value(_table(fields, "console"))
    if framework is None or console is None:
        return None
    return {"framework": framework, "console": console}


def _maven_tiers(root: Path, entry: dict, state: dict, value: str | None) -> list[str]:
    """The tiers the project can run (R1): the four every Maven project gets, and ``e2e`` and
    ``bdd`` for a profile of that id in the Maven directory's ``pom.xml``. A refused
    ``CRUCIBLE_MAVEN_DIR`` reads no pom and gets one follow-up holding those two entries; a pom
    that cannot be read or does not parse is warned and adds nothing (§S1.1–§S1.2)."""
    tiers = [tier for tier in _MAVEN_TIERS if tier not in _MAVEN_PROFILE_TIERS]
    resolved = maven_directory(root, value)
    if resolved["directory"] is None:
        by_hand = {"targets": dict.fromkeys(_MAVEN_PROFILE_TIERS, entry)}
        state["followups"].append(
            f"the root .env's {MAVEN_DIR_VARIABLE} {_show(value)} {resolved['why']}, so no "
            f"pom.xml was read and the e2e and bdd tiers were not looked for; set it to the Maven "
            f"directory, relative to the project root, or unset it when that is the project "
            f"root, or add by hand each of these tiers the pom declares a profile for:\n"
            f"{_toml_tables(by_hand)}")
        return tiers
    rel = _rel(resolved["directory"], "pom.xml")
    path = root / rel
    if not path.exists():
        return tiers
    try:
        # pi-lens-ignore: opengrep:python.lang.security.use-defused-xml-parse.use-defused-xml-parse, Semgrep:python.lang.security.use-defused-xml-parse.use-defused-xml-parse — parses the project's own pom.xml; Model B is stdlib-only
        pom = ET.parse(path).getroot()  # noqa: S314
    except OSError as error:
        state["warnings"].append(f"{rel} cannot be read ({error}), so the e2e and bdd tiers "
                                 f"were not looked for")
        return tiers
    except ET.ParseError as error:
        state["warnings"].append(f"{rel} does not parse ({error}), so the e2e and bdd tiers "
                                 f"were not looked for")
        return tiers

    def local(tag: object) -> str:
        return tag.rsplit("}", 1)[-1] if isinstance(tag, str) else ""

    profiles = {(child.text or "").strip()
                for element in pom.iter() if local(element.tag) == "profile"
                for child in element if local(child.tag) == "id"}
    return tiers + [tier for tier in _MAVEN_PROFILE_TIERS if tier in profiles]


def _tier_holder(schema: dict, tier: str, current: object, *, rust_here: bool,
                 rust_keys: set[str]) -> str | None:
    """The stack other than Maven holding the tier key, else ``None`` (CR-MDB-111 §S1.4–§S1.5,
    R2): the one whose framework the entry names, rust for a framework-less entry with rust among
    the stacks, and rust for a key rust's step adds in this run."""
    if tier in rust_keys:
        return _TOML_TARGETS_STACK
    if current is _MISSING or not isinstance(current, dict):
        return None
    if "framework" not in current:
        return _TOML_TARGETS_STACK if rust_here else None
    return _framework_holder(schema, _MAVEN_STACK, current)


def _framework_holder(schema: dict, stack: str, entry: object) -> str | None:
    """The stack other than ``stack`` whose reserved framework ``entry`` names (``"another"``
    when no stack's list names it), else ``None``."""
    other = _other_framework(schema, stack, entry)
    if other is None:
        return None
    reserved = _table(schema, "reserved_frameworks")
    return next((name for name, names in reserved.items()
                 if name != stack and isinstance(names, list) and other in names), "another")


def _plan_python(root: Path, schema: dict, state: dict, *, verb: str, toml_data: dict,
                 planned: dict[str, str], crucible_toml: str | None) -> dict:
    """The ``[python]`` table for ``init`` and ``migrate`` (CR-MDB-112 §S1): ``runner =
    "pytest"`` for a pytest project with no ``runner`` yet, which is never changed once there, and
    the found suites proposed in one follow-up (§S2, R4). ``agents`` declares and proposes nothing,
    and checks the existing python entries and ``[python]`` against the schema (§S3.2).
    ``planned`` maps each ``[targets.*]`` key another stack's step declares in this run to that
    stack. ``crucible_toml`` is the root file's text: one that does not parse gets no suite
    proposed, as the suites it may declare cannot be read."""
    part = _stack_part(schema, _PYTHON_STACK)
    if part is None:
        state["warnings"].append("the declaration schema has no python stack, so nothing python "
                                 "was declared")
        return {}
    if verb not in _DETECTING_VERBS:
        _check_python(root, schema, part, state, toml_data)
        return {}
    table = toml_data.get("python")
    current = table.get("runner") if isinstance(table, dict) else None
    # §S1.2: an existing runner is never changed, so its project's signal is not looked for.
    signal = current is None and _pytest_signal(root, state)
    declared: dict = {}
    if signal:
        values = _table(_table(_table(part, "stack_table"), "fields"), "runner").get("values")
        if isinstance(values, list) and _PYTEST in values:
            declared["runner"] = _PYTEST
        else:
            state["warnings"].append("the declaration schema's python runner values do not "
                                     "include pytest, so no [python] runner was written")
    runner = current if current is not None else (_PYTEST if signal else "unittest")
    if crucible_toml is not None and not parses(crucible_toml):
        return declared
    _propose_python_suites(root, part, schema, state, runner=runner, toml_data=toml_data,
                           planned=planned, declared=current is not None)
    return declared


def _check_python(root: Path, schema: dict, part: dict, state: dict, toml_data: dict) -> None:
    """``agents``' check (CR-MDB-112 §S3.2): one warning per fault in each existing python entry,
    one whose ``framework`` is python's, and in ``[python]``; it writes nothing. Another stack's
    entry, and a framework-less one, is never checked as python's. ``start_dir`` is checked
    against the project at ``root``."""
    entry_spec = _table(part, "entry")
    key_spec = _table(entry_spec, "key")
    tiers = [tier for tier in _list(key_spec, "tiers") if isinstance(tier, str)]
    fields = _table(entry_spec, "fields")
    frameworks = _table(schema, "reserved_frameworks").get(_PYTHON_STACK)
    frameworks = frameworks if isinstance(frameworks, list) else []
    targets = toml_data.get("targets")
    for key, entry in (targets.items() if isinstance(targets, dict) else ()):
        if not (isinstance(entry, dict) and _one_of(entry.get("framework", _MISSING), frameworks)):
            continue
        label = f'{_CRUCIBLE_TOML}: python entry {_toml_header(["targets", key])}'
        tier, slash, rest = key.partition("/")
        if tiers and tier not in tiers:
            state["warnings"].append(f"{label}: its tier {tier} is not one of python's tiers "
                                     f"({', '.join(tiers)})")
        elif slash and not rest:
            state["warnings"].append(f"{label}: its label after / is empty")
        fault = _fields_fault(fields, entry, "", None) or _start_dir_fault(root, entry)
        if fault is not None:
            state["warnings"].append(f"{label}: {fault}")
    table = toml_data.get("python")
    if isinstance(table, dict):
        fault = _fields_fault(_table(_table(part, "stack_table"), "fields"), table, "", None)
        if fault is not None:
            state["warnings"].append(f"{_CRUCIBLE_TOML}: [python]: {fault}")


def _start_dir_fault(root: Path, entry: dict) -> str | None:
    """A python entry's ``start_dir`` as the python client reads it: a non-empty string naming
    a directory, one that may not exist yet; an absent ``start_dir`` is the fields' check's."""
    if _START_DIR not in entry:
        return None
    value = entry[_START_DIR]
    if not (isinstance(value, str) and value):
        return f"{_START_DIR} {_show(value)} is not a non-empty string"
    path = root / value
    if path.exists() and not path.is_dir():
        return f"{_START_DIR} {_show(value)} is not a directory"
    return None


def _pytest_signal(root: Path, state: dict) -> bool:
    """Whether the project root holds pytest's own configuration or a ``conftest.py`` (R1). A
    configuration file that cannot be read or does not parse is warned once and is no signal."""
    signals = [(root / rel).is_file() for rel in _PYTEST_FILES]
    text = _config_text(root, "pyproject.toml", state)
    if text is not None:
        try:
            tool = tomllib.loads(text).get("tool")
        except tomllib.TOMLDecodeError as error:
            state["warnings"].append(_unread_config("pyproject.toml", f"does not parse ({error})"))
        else:
            signals.append(isinstance(tool, dict) and isinstance(tool.get("pytest"), dict))
    for rel, section in _PYTEST_INI_SECTIONS:
        text = _config_text(root, rel, state)
        if text is None:
            continue
        parser = configparser.ConfigParser(interpolation=None, strict=False, allow_no_value=True)
        try:
            parser.read_string(text, source=rel)
        except configparser.Error:
            state["warnings"].append(_unread_config(rel, "does not parse"))
        else:
            signals.append(parser.has_section(section))
    return any(signals)


def _config_text(root: Path, rel: str, state: dict) -> str | None:
    """A root configuration file's text, or ``None`` when it is absent or, warned, unreadable."""
    path = root / rel
    if not path.is_file():
        return None
    try:
        return path.read_bytes().decode("utf-8-sig")
    except (OSError, UnicodeDecodeError) as error:
        state["warnings"].append(_unread_config(rel, f"cannot be read ({error})"))
        return None


def _unread_config(rel: str, fault: str) -> str:
    return f"{rel} {fault}, so it was not looked in for pytest's configuration"


def _propose_python_suites(root: Path, part: dict, schema: dict, state: dict, *, runner: object,
                           toml_data: dict, planned: dict[str, str], declared: bool) -> None:
    """One follow-up proposing ``[targets."<tier>/<pkg>"]`` for each ``tests/<pkg>/<tier>`` the
    project runs and does not declare (§S2, R2–R4); nothing is written. A suite whose key exists,
    or whose ``start_dir`` an existing python entry has, is not proposed; a key another stack
    holds is named, with the stack, in the same follow-up. ``declared``: ``runner`` is the
    project's own ``[python] runner``, named in the warning when it is no python framework."""
    entry = _table(part, "entry")
    tiers = [tier for tier in _list(_table(entry, "key"), "tiers") if isinstance(tier, str)]
    names = _TEST_FILE_NAMES.get(runner if isinstance(runner, str) else "",
                                 _TEST_FILE_NAMES["unittest"])
    found = _python_suites(root, tiers, names)
    if not found:
        return
    frameworks = _table(_table(entry, "fields"), "framework").get("values")
    fault = _runner_framework_fault(frameworks, runner, declared=declared)
    if fault is not None:
        state["warnings"].append(f"{fault}, so no python suite was proposed")
        return
    existing = toml_data.get("targets", {})
    existing = existing if isinstance(existing, dict) else {}
    taken = _python_start_dirs(schema, existing)
    proposed: dict = {}
    lines: list[str] = []
    for key, start_dir in found:
        current = existing.get(key, _MISSING)
        holder = planned.get(key) or _framework_holder(schema, _PYTHON_STACK, current)
        if holder is not None:
            lines.append(f"{_CRUCIBLE_TOML}: {_toml_header(['targets', key])} holds the {holder} "
                         f"stack's entry, so the suite {start_dir} was not proposed under it; a "
                         f"key holds one stack's entry")
        elif current is _MISSING and start_dir not in taken:
            proposed[key] = {"framework": runner, "start_dir": start_dir}
    if proposed:
        lines.append(
            f"{_CRUCIBLE_TOML}: these python suites are found and not declared. Once any suite is "
            f"declared, the pre-merge gate runs only the declared suites, each alone, and leaves "
            f"e2e out; to declare them, add to {_CRUCIBLE_TOML}:\n"
            f"{_toml_tables({'targets': proposed})}")
    if lines:
        state["followups"].append("\n".join(lines).rstrip("\n"))


def _runner_framework_fault(frameworks: object, runner: object, *, declared: bool) -> str | None:
    """Why ``runner`` cannot be a proposed suite's ``framework``, or ``None``: the project's own
    ``[python] runner`` is named when it is off the schema's list (``declared``), else the
    schema, whose list lacks the runner found (§S2.3)."""
    if isinstance(frameworks, list) and runner in frameworks:
        return None
    if declared and isinstance(frameworks, list):
        return f"{_CRUCIBLE_TOML}: [python] runner {_show(runner)} is not one of {_show(frameworks)}"
    return (f"the declaration schema's python framework values do not include the runner "
            f"{_show(runner)}")


def _python_start_dirs(schema: dict, existing: dict) -> set[str]:
    """The ``start_dir`` of every existing python entry: one naming a framework no other stack
    reserves (§S2.4)."""
    return {posixpath.normpath(value["start_dir"]) for value in existing.values()
            if isinstance(value, dict) and isinstance(value.get("framework"), str)
            and isinstance(value.get("start_dir"), str)
            and _other_framework(schema, _PYTHON_STACK, value) is None}


def _python_suites(root: Path, tiers: list[str], names: tuple[str, ...]) -> list[tuple[str, str]]:
    """``(key, start_dir)`` for each ``tests/<pkg>/<tier>`` holding, at any depth, a file of one
    of ``names`` (§S2.1–§S2.2), packages in name order, tiers in the schema's order."""
    tests = root / "tests"
    if not tests.is_dir():
        return []
    found = []
    for package in sorted(path for path in tests.iterdir() if path.is_dir()):
        for tier in tiers:
            directory = package / tier
            if directory.is_dir() and any(
                    path.is_file() and any(fnmatch.fnmatchcase(path.name, name) for name in names)
                    for path in directory.rglob("*")):
                found.append((f"{tier}/{package.name}", f"tests/{package.name}/{tier}"))
    return found


def _single_value(spec: dict) -> str | None:
    values = spec.get("values")
    if isinstance(values, list) and len(values) == 1 and isinstance(values[0], str):
        return values[0]
    return None


def _refused_firmware(value: str, why: str) -> dict:
    return {"directory": None, "followups": [
        f"the root .env's {ARDUINO_DIR_VARIABLE} {_show(value)} {why}, so nothing arduino was "
        f"declared; set it to the firmware directory, relative to the project root, or unset it "
        f"when the firmware is the project root"]}


# --------------------------------------------------------------------- the checks' helpers ----

def _no_schema(cause: str) -> dict:
    return {"schema": None, "version": None,
            "warnings": [f"no test declaration written: {cause} — {NO_SCHEMA_REMEDIATION}"]}


def _load_json(path: Path) -> tuple[bool, object]:
    try:
        return True, json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError):
        return False, None


def _table(mapping: object, key: str) -> dict:
    """``mapping[key]`` when both are dicts, else an empty dict."""
    value = mapping.get(key) if isinstance(mapping, dict) else None
    return value if isinstance(value, dict) else {}


def _list(mapping: dict, key: str) -> list:
    """``mapping[key]`` when it is a list, else an empty list."""
    value = mapping.get(key)
    return value if isinstance(value, list) else []


def _is_int(value: object) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def _show(value: object) -> str:
    return json.dumps(value, ensure_ascii=False)


def _stack_part(schema: dict, stack: str) -> dict | None:
    stacks = schema.get("stacks") if isinstance(schema, dict) else None
    part = stacks.get(stack) if isinstance(stacks, dict) else None
    return part if isinstance(part, dict) else None


def _one_of(value: object, values: list) -> bool:
    """``value`` is one of ``values``, a boolean never equal to a number."""
    return any(type(value) is type(candidate) and value == candidate for candidate in values)


def _unknown_shape(values: object, project: Path | None) -> str | None:
    """The name of a ``values`` shape this writer does not know, else ``None`` (§S1.3)."""
    if values is None or isinstance(values, list):
        return None
    if isinstance(values, dict) and len(values) == 1:
        (shape, form), = values.items()
        if shape == "pattern" and isinstance(form, list):
            return None
        if shape == "board-listed":
            return None
        if (shape == "path" and project is not None and isinstance(form, dict)
                and set(form) == {"holds"}):
            return None
    if isinstance(values, dict):
        return ", ".join(values) or "an empty table"
    return type(values).__name__


def _strip_unknown(fields: dict, entry: dict, known: set, project: Path | None,
                   field_label, label: str) -> tuple[dict, list[str]]:
    """``entry`` without the fields the schema lacks or gives an unknown value shape, and a
    warning naming each one (§S1.7)."""
    warnings = []
    kept = {}
    for name, value in entry.items():
        if name in known:
            kept[name] = value
        else:
            warnings.append(f"the declaration schema has no {field_label(name)}, so it was left "
                            f"out of {label}")
    for name, spec in fields.items():
        if name not in kept or not isinstance(spec, dict):
            continue
        shape = _unknown_shape(spec.get("values"), project)
        if shape is not None:
            del kept[name]
            warnings.append(f"the declaration schema gives {field_label(name)} a value shape this "
                            f"writer does not know ({shape}), so it was left out of {label}")
    return kept, warnings


def _fields_fault(fields: dict, container: dict, prefix: str, project: Path | None) -> str | None:
    """The first fault in ``container``, in the schema's field order, or ``None``."""
    for name, spec in fields.items():
        if not isinstance(spec, dict):
            continue
        path = prefix + name
        if name not in container:
            if spec.get("required"):
                return f"{path} is required"
            continue
        fault = _field_fault(path, spec, container[name], container, project)
        if fault is not None:
            return fault
    return None


def _field_fault(path: str, spec: dict, value: object, container: dict,
                 project: Path | None) -> str | None:
    """One field's fault: its value shape, its nested fields, ``excludes``, ``requires`` and
    ``when`` (§S1.2/§S1.3)."""
    fault = _value_fault(path, spec.get("values"), value, project)
    if fault is not None:
        return fault
    if isinstance(spec.get("fields"), dict):
        if not isinstance(value, dict):
            return f"{path} {_show(value)} is not an object"
        fault = _fields_fault(spec["fields"], value, path + ".", project)
        if fault is not None:
            return fault
    for other in spec.get("excludes") or []:
        if other in container:
            return f"{path} excludes {other}"
    fault = _requires_fault(path, spec.get("requires"), container)
    if fault is not None:
        return fault
    when = spec.get("when")
    if isinstance(when, dict) and isinstance(value, str) and isinstance(when.get(value), dict):
        return _requires_fault(f"{path} {_show(value)}", when[value].get("requires"), container)
    return None


def _requires_fault(subject: str, requires: object, container: dict) -> str | None:
    if not isinstance(requires, dict):
        return None
    for other, allowed in requires.items():
        if allowed is True:
            if other not in container:
                return f"{subject} requires {other}"
        elif isinstance(allowed, list) and not _one_of(container.get(other, _MISSING), allowed):
            return f"{subject} requires {other} {' or '.join(_show(v) for v in allowed)}"
    return None


def _value_fault(path: str, values: object, value: object, project: Path | None) -> str | None:
    """The fault of ``value`` against a known ``values`` shape (§S1.3), or ``None``."""
    if isinstance(values, list):
        if not _one_of(value, values):
            return f"{path} {_show(value)} is not one of {_show(values)}"
        return None
    if not isinstance(values, dict) or len(values) != 1:
        return None
    (shape, form), = values.items()
    if shape == "pattern" and isinstance(form, list):
        if not (isinstance(value, str) and any(_pattern(p).fullmatch(value) for p in form)):
            return f"{path} {_show(value)} does not match {' or '.join(form)}"
    elif shape == "board-listed":
        if not (isinstance(value, str) and value):
            return f"{path} {_show(value)} is not a non-empty string"
    elif shape == "path" and project is not None and isinstance(form, dict):
        holds = form.get("holds")
        if isinstance(holds, str) and not (isinstance(value, str) and value
                                           and (project / value / holds).is_file()):
            return f"{path} {_show(value)} does not hold {holds}"
    return None


def _pattern(template: str) -> re.Pattern:
    """A ``pattern`` template as a regex: ``<NAME>`` stands for a variable name, and a
    placeholder ``_PLACEHOLDER_FORMS`` names for its own form."""
    parts = _PLACEHOLDER.split(template)
    return re.compile("".join(_PLACEHOLDER_FORMS.get(part, _VARIABLE_NAME)
                              if _PLACEHOLDER.fullmatch(part) else re.escape(part)
                              for part in parts))


def _other_framework(schema: dict, stack: str, entry: object) -> str | None:
    """The framework of an entry held by another stack (§S2.5), else ``None``."""
    if not isinstance(entry, dict) or not isinstance(entry.get("framework"), str):
        return None
    framework = entry["framework"]
    reserved = schema.get("reserved_frameworks") if isinstance(schema, dict) else None
    if not isinstance(reserved, dict) or framework in (reserved.get(stack) or []):
        return None
    for other, names in reserved.items():
        if other != stack and isinstance(names, list) and framework in names:
            return framework
    return None


def _without_none(entry: dict) -> dict:
    return {name: value for name, value in entry.items() if value is not None}


def _merge(existing: dict, intended: dict) -> None:
    """Set each intended field in place (a new one last), and remove each one given ``None``."""
    for name, value in intended.items():
        if value is None:
            existing.pop(name, None)
        else:
            existing[name] = value


# -------------------------------------------------------------------- package.json helpers ----

def _refused_package_keys(schema: dict) -> list[str]:
    part = _stack_part(schema, _PACKAGE_STACK)
    package = part.get("package") if part is not None else None
    refused = package.get("refused") if isinstance(package, dict) else None
    return [key for key in refused if isinstance(key, str)] if isinstance(refused, list) else []


def _pop_path(data: dict, parts: list[str]) -> None:
    table: object = data
    for part in parts[:-1]:
        table = table.get(part) if isinstance(table, dict) else None
    if isinstance(table, dict):
        table.pop(parts[-1], None)


def _json_form(text: str) -> tuple[str, str, bool]:
    """The file's indent (the first indented line's), line ending and final newline (§S2.2)."""
    newline = "\r\n" if "\r\n" in text else "\n"
    indent = "  "
    for line in text.split(newline)[1:]:
        stripped = line.lstrip(" \t")
        if stripped and stripped != line:
            indent = line[:len(line) - len(stripped)]
            break
    return indent, newline, text.endswith(newline)


def _dump_json(data: object, indent: str, newline: str, final: bool) -> str:
    body = json.dumps(data, ensure_ascii=False, indent=indent)
    if newline != "\n":
        body = body.replace("\n", newline)
    return body + (newline if final else "")


# ------------------------------------------------------------------- crucible.toml helpers ----

def _toml_target_edits(data: dict, targets: dict, schema: dict, warnings: list[str],
                       target_stacks: dict[str, str]) -> list[tuple[list[str], dict | None]]:
    declared = data.get("targets", {})
    if not isinstance(declared, dict):
        warnings.append("crucible.toml: targets is not a table, so no entry was written to it")
        return []
    edits = []
    for key, intended in targets.items():
        stack = target_stacks.get(key, _TOML_TARGETS_STACK)
        existing = declared.get(key, _MISSING)
        other = _other_framework(schema, stack, existing)
        header = _toml_header(["targets", key])
        if other is not None:
            warnings.append(f"crucible.toml: {header} holds another stack's entry (framework "
                            f"{_show(other)}), so it was left as it is")
        elif intended is None:
            if existing is not _MISSING:
                edits.append((["targets", key], None))
        elif existing is _MISSING:
            checked = check_entry(schema, stack, key, _without_none(intended))
            warnings.extend(checked["warnings"])
            if checked["entry"] is not None:
                edits.append((["targets", key], checked["entry"]))
        elif not isinstance(existing, dict):
            warnings.append(f"crucible.toml: {header} is not a table, so it was left as it is")
        else:
            changes = {name: value for name, value in intended.items()
                       if (name in existing if value is None
                           else existing.get(name, _MISSING) != value)}
            if changes:
                edits.append((["targets", key], changes))
    return edits


def _toml_table_edits(data: dict, section: str, body: dict,
                      warnings: list[str]) -> list[tuple[list[str], dict | None]]:
    """``[gate]`` keeps every key it has; a stack table keeps a differing value, warned."""
    existing = data.get(section, _MISSING)
    if existing is _MISSING:
        fields = _without_none(body)
        return [([section], fields)] if fields else []
    if not isinstance(existing, dict):
        warnings.append(f"crucible.toml: {section} is not a table, so it was left as it is")
        return []
    additions = {}
    for name, value in body.items():
        if value is None or name not in existing:
            if value is not None:
                additions[name] = value
        elif section != "gate" and existing[name] != value:
            meaning = _STACK_TABLE_FIELD_MEANING.get((section, name))
            why = f", {meaning}" if meaning else ""
            warnings.append(f"crucible.toml: [{section}] {name} is {_show(existing[name])}, not "
                            f"{_show(value)}{why}; it was kept")
    return [([section], additions)] if additions else []


def _expected_toml(data: dict, path: list[str], fields: dict | None) -> dict:
    expected = copy.deepcopy(data)
    table = expected
    for part in path[:-1]:
        table = table.setdefault(part, {})
    if fields is None:
        table.pop(path[-1], None)
        return expected
    table = table.setdefault(path[-1], {})
    _merge(table, fields)
    return expected


def _edit_toml_table(text: str, path: list[str], fields: dict | None, newline: str) -> str:
    """``text`` with the table at ``path`` edited in place, appended when absent, or removed when
    ``fields`` is ``None``; nothing outside the table changes."""
    lines = text.splitlines(keepends=True)
    start = _find_toml_table(lines, path)
    if start is None:
        if not fields:
            return text
        body = "".join(f"{_toml_key(k)} = {_toml_value(v)}{newline}" for k, v in fields.items()
                       if v is not None)
        if text and not text.endswith("\n"):
            text += newline
        return text + (newline if text else "") + f"{_toml_header(path)}{newline}" + body
    end = next((i for i in range(start + 1, len(lines)) if _header_name(lines[i]) is not None),
               len(lines))
    if fields is None:
        del lines[start:end]
        return "".join(lines)
    for name, value in fields.items():
        line_pattern = _toml_key_line(name)
        found = next((i for i in range(start + 1, end) if line_pattern.match(lines[i])), None)
        if found is not None and value is None:
            del lines[found]
            end -= 1
        elif found is not None:
            ending = lines[found][len(lines[found].rstrip("\r\n")):]
            lines[found] = f"{_toml_key(name)} = {_toml_value(value)}{ending}"
        elif value is not None:
            at = next((i + 1 for i in range(end - 1, start, -1)
                       if lines[i].strip() and not lines[i].lstrip().startswith("#")), start + 1)
            if not lines[at - 1].endswith("\n"):
                lines[at - 1] += newline
            lines.insert(at, f"{_toml_key(name)} = {_toml_value(value)}{newline}")
            end += 1
    return "".join(lines)


def _find_toml_table(lines: list[str], path: list[str]) -> int | None:
    for index, line in enumerate(lines):
        if not line.lstrip().startswith("[["):
            name = _header_name(line)
            if name is not None and _split_toml_key(name) == path:
                return index
    return None


def _header_name(line: str) -> str | None:
    match = _TOML_HEADER.match(line.rstrip("\r\n"))
    return match["name"] if match else None


def _split_toml_key(name: str) -> list[str] | None:
    """A dotted TOML key's parts, or ``None`` when it is not one this reader follows."""
    parts = []
    position = 0
    while True:
        match = _TOML_KEY_PART.match(name, position)
        if match is None:
            return None
        if match["basic"] is not None:
            try:
                parts.append(json.loads(f'"{match["basic"]}"'))
            except json.JSONDecodeError:
                return None
        else:
            parts.append(match["literal"] if match["literal"] is not None else match["bare"])
        position = match.end()
        if position == len(name):
            return parts
        if name[position] != ".":
            return None
        position += 1


def _toml_key_line(name: str) -> re.Pattern:
    quoted = re.escape(json.dumps(name, ensure_ascii=False))
    return re.compile(rf"^\s*(?:{re.escape(name)}|{quoted}|'{re.escape(name)}')\s*=")


def _toml_key(name: str) -> str:
    return name if _BARE_KEY.fullmatch(name) else json.dumps(name, ensure_ascii=False)


def _toml_header(path: list[str]) -> str:
    return "[" + ".".join(_toml_key(part) for part in path) + "]"


def _toml_tables(declaration: dict) -> str:
    """``declaration`` — ``{"targets": {key: entry}, "<stack>": {...}}`` — as TOML tables, one
    header per entry or stack table, each field on its own line."""
    lines: list[str] = []
    for section, body in declaration.items():
        tables = ([([section, key], fields) for key, fields in body.items()]
                  if section == "targets" else [([section], body)])
        for path, fields in tables:
            lines.append(_toml_header(path))
            lines.extend(f"{_toml_key(name)} = {_toml_value(value)}"
                         for name, value in fields.items() if value is not None)
    return "".join(line + "\n" for line in lines)


def _toml_value(value: object) -> str:
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, (int, float)):
        return repr(value)
    if isinstance(value, str):
        return json.dumps(value, ensure_ascii=False)
    if isinstance(value, list):
        return "[" + ", ".join(_toml_value(item) for item in value) + "]"
    if isinstance(value, dict):
        if not value:
            return "{}"
        return "{ " + ", ".join(f"{_toml_key(k)} = {_toml_value(v)}"
                                for k, v in value.items()) + " }"
    raise TypeError(f"a {type(value).__name__} has no TOML form here")
