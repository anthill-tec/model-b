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

Nothing here writes a file, runs a process or opens a connection. Stdlib only (PRD D10).
"""

import copy
import json
import re
import tomllib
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

#: Why a stack table's field holds the value it does, for the kept-value warning (§S2.3).
_STACK_TABLE_FIELD_MEANING = {("bun", "package_dir"): "the directory holding package.json"}

_PLACEHOLDER = re.compile(r"(<[^<>]+>)")
_VARIABLE_NAME = r"[A-Za-z_][A-Za-z0-9_]*"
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


def write_crucible_toml(text: str, declaration: dict, schema: dict) -> dict:
    """``{"text", "warnings", "followups"}`` for ``crucible.toml`` with ``declaration`` —
    ``{"targets": {key: entry}, "gate": {...}, "<stack>": {...}}`` — written as table-scoped
    text edits (§S2.3). A new ``[targets.<key>]`` entry is checked first (§S2.4); another stack's
    entry is left as it is (§S2.5); ``[gate]`` keeps its keys, and a stack table's differing value
    is kept with a warning. A file that does not parse, or an edit that would not read back as the
    intended data, is not written (``text`` ``None``)."""
    try:
        data = tomllib.loads(text)
    except tomllib.TOMLDecodeError:
        return {"text": None, "warnings": ["crucible.toml does not parse, so the test declaration "
                                           "was not written to it"], "followups": []}
    warnings: list[str] = []
    edits: list[tuple[list[str], dict | None]] = []
    for section, body in declaration.items():
        if section == "targets":
            edits.extend(_toml_target_edits(data, body, schema, warnings))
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
    """A ``pattern`` template as a regex: ``<NAME>`` stands for a variable name."""
    parts = _PLACEHOLDER.split(template)
    return re.compile("".join(_VARIABLE_NAME if _PLACEHOLDER.fullmatch(part) else re.escape(part)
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

def _toml_target_edits(data: dict, targets: dict, schema: dict,
                       warnings: list[str]) -> list[tuple[list[str], dict | None]]:
    declared = data.get("targets", {})
    if not isinstance(declared, dict):
        warnings.append("crucible.toml: targets is not a table, so no entry was written to it")
        return []
    edits = []
    for key, intended in targets.items():
        existing = declared.get(key, _MISSING)
        other = _other_framework(schema, _TOML_TARGETS_STACK, existing)
        header = _toml_header(["targets", key])
        if other is not None:
            warnings.append(f"crucible.toml: {header} holds another stack's entry (framework "
                            f"{_show(other)}), so it was left as it is")
        elif intended is None:
            if existing is not _MISSING:
                edits.append((["targets", key], None))
        elif existing is _MISSING:
            checked = check_entry(schema, _TOML_TARGETS_STACK, key, _without_none(intended))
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
