"""Model B's one hand-maintained TOON codec (CR-MDB-022 §S2/§S3).

``scripts/toon.py`` is GENERATED from this module by ``generator/build.py``
and is the self-contained copy that ships beside the deployed tooling (a
deployed ``worktree-flow.py`` runs on the recorded interpreter, which cannot reach
``modelb_axi``, so it cannot be a re-export). This file is the only place the
codec is edited.

Model B does NOT implement the TOON spec — the official ecosystem
(toonformat.dev / github.com/toon-format) does, and that spec, not any
private note, is the wire contract. This module ENCODES a documented, valid
SUBSET of it and DECODES the spec shapes Crucible's envelopes use. Conformance
is PROVEN rather than asserted: ``tests/test_toon_codec.py`` round-trips the
encoder's output through Crucible's spec-conformant port OUT OF PROCESS
(subprocess only, never an import), and decodes recorded Crucible envelopes
to what the spec's reference decoder reads. ``contracts/crucible-envelope.md``
records the subset, this quoting rule and what the decoder reads.

The subset emitted here:

    1. Scalar line          ``key: <scalar>``
    2. Nested object        ``key:`` + 2-space-indented child lines
    3. Empty array          ``key[0]:``
    4. Scalar array         ``key[N]: <item>,<item>`` — the canonical INLINE
       form a spec-conformant encoder emits. A ``[N]`` header followed by
       BARE indented items is NOT valid TOON: a conformant decoder counts an
       item line only when it starts with ``- ``, so bare items are read as
       zero items against a declared count.
    5. Uniform object table ``key[N]{col,…}:`` + one comma-joined row per item

QUOTING RULE — the wire rule and the type-preservation fix in one. A string
is written BARE only when it is non-empty, has no leading or trailing
whitespace (Unicode's included), is not ``true``/``false``/``null``, is not numeric-looking, holds none of
``:`` ``"`` ``\\`` ``[`` ``]`` ``{`` ``}``, no control character, not the
``,`` delimiter, and does not start with ``-`` or ``#``. Otherwise it is
quoted, written with the spec's escapes only (TOON §7.1): ``\\\\`` ``\\"``
``\\n`` ``\\r`` ``\\t``, and ``\\uXXXX`` for any other control character. A key
that is not a plain identifier (``[A-Za-z_][A-Za-z0-9_.]*``) is quoted the
same way. So ``"4"``, ``"42"``, ``"true"``, ``"null"``, ``""`` and
``"  indented  "`` are all quoted and survive the round trip as the strings
they were, and the decoder never re-types a quoted scalar. A plain em dash
is not special and stays bare.

WHAT THE DECODER READS. Scalar fields, nested objects (an empty one
included), inline and empty arrays (``key: []`` and ``key[0]:``), uniform
tables, lists of ``- `` items (primitives, objects whose first field sits on
the hyphen line, inner arrays), and quoted keys anywhere a key appears, with
the §7.1 escapes. Any form it does not support raises ``ValueError`` naming
the line instead of being misread: another delimiter (``[N|]``, a tab), a
keyed table (``[N:]``), a nested field group, a ``#`` comment line, a root
array or primitive, a line indented deeper than its scope allows, a duplicate
key, a bad escape, or a character after a closing quote.

DEVIATIONS from the spec, both recorded: Model B writes ``key[0]:`` as its
empty-array form, and still decodes the legacy bare-item list (a scalar item
at the item indent with no hyphen) so an older deployed copy's output stays
readable.

THE RISK. TOON 4.1 (§9.3, §9.5) requires an encoder to write a keyed table
or a nested field group where the data fits. A Crucible payload in such a
shape is refused, not misread; supporting it is later work. Until then a
``scope-probe.py`` run, which decodes the gate's whole envelope, answers
``ERROR:decode`` for it.

Stdlib only and self-contained by construction.
"""

import re
from typing import Any

#: The only delimiter Model B emits (the spec default).
_DELIMITER = ","
_INDENT = "  "

_BOOL_NULL = frozenset({"true", "false", "null"})

#: EMIT test — deliberately WIDER than :data:`_NUMBER`: anything a decoder
#: could plausibly read as a number is quoted, so ``"+7"`` survives too.
_NUMERIC_LIKE = re.compile(r"[+-]?\d+(?:\.\d+)?(?:e[+-]?\d+)?", re.IGNORECASE)
#: DECODE test — exactly the JSON number literal a BARE token is promoted to.
_NUMBER = re.compile(r"-?(?:0|[1-9]\d*)(?:\.\d+)?(?:e[+-]?\d+)?", re.IGNORECASE)
_CONTROL = re.compile(r"[\x00-\x1f]")

#: Characters that force a string to be quoted: structural or ambiguous.
_UNSAFE_BARE = ':"\\[]{}'

#: A key written BARE (CR-MDB-122 §S4); every other key is JSON-quoted.
_BARE_KEY = re.compile(r"[A-Za-z_][A-Za-z0-9_.]*")

#: The escapes a quoted key or value may use (TOON §7.1), beside ``\uXXXX``.
_ESCAPES = {"\\": "\\", '"': '"', "n": "\n", "r": "\r", "t": "\t"}
_HEX4 = re.compile(r"[0-9A-Fa-f]{4}")
#: The character each §7.1 short escape is written for, when encoding.
_ESCAPE_TEXT = {char: "\\" + name for name, char in _ESCAPES.items()}
#: The characters the encoder escapes inside quotes.
_CONTROL_OR_QUOTE = re.compile(r'[\x00-\x1f"\\]')
#: A bracket segment's length marker; anything after the digits is a form
#: this decoder refuses (CR-MDB-122 §S3).
_LENGTH = re.compile(r"(\d+)(.*)", re.DOTALL)

#: The canonical EMPTY array form a spec-conformant encoder emits. Model B
#: emits ``key[0]:`` instead (§S3/AC3 — the form its tooling has always
#: written), but decoding this one costs two lines and stops the codec
#: silently reading a conformant peer's empty array as the string "[]".
_EMPTY_ARRAY = "[]"


# ---------------------------------------------------------------------------
# encode
# ---------------------------------------------------------------------------
def _is_scalar(value: Any) -> bool:
    return value is None or isinstance(value, (str, int, float, bool))


def _is_safe_bare(value: str) -> bool:
    """The spec's unquoted-string rule."""
    if not value:
        return False
    if value != value.strip():  # whitespace at either end, Unicode's included
        return False
    if value in _BOOL_NULL or _NUMERIC_LIKE.fullmatch(value):
        return False
    if _CONTROL.search(value):  # tab, newline, carriage return and friends
        return False
    if any(char in value for char in _UNSAFE_BARE):
        return False
    if _DELIMITER in value:
        return False
    return not value.startswith(("-", "#"))


def _scalar_text(value: Any) -> str:
    if isinstance(value, bool):  # before int — bool subclasses int
        return "true" if value else "false"
    if value is None:
        return "null"
    if isinstance(value, str):
        return value if _is_safe_bare(value) else _quote(value)
    return str(value)


def _quote(text: str) -> str:
    r"""``text`` in double quotes, written with TOON §7.1's escapes only: ``\\``,
    ``\"``, ``\n``, ``\r``, ``\t``, and ``\uXXXX`` for any other control character.
    Every other character, an em dash included, is written as itself."""
    return '"' + _CONTROL_OR_QUOTE.sub(_escape_char, text) + '"'


def _escape_char(match: re.Match) -> str:
    char = match.group()
    return _ESCAPE_TEXT.get(char) or f"\\u{ord(char):04x}"


def _is_uniform_table(items: list) -> bool:
    """True when ``items`` is the uniform-object-table construct: plain
    objects sharing one order-identical, non-empty, scalar-only key set."""
    first = items[0]
    if not isinstance(first, dict):
        return False
    cols = list(first)
    if not cols:
        return False
    for item in items:
        if not isinstance(item, dict) or list(item) != cols:
            return False
        for col in cols:
            if not _is_scalar(item[col]):
                return False
    return True


def _key_text(key: Any) -> str:
    """A key bare when it is a plain identifier, JSON-quoted otherwise (§S4)."""
    key = str(key)
    return key if _BARE_KEY.fullmatch(key) else _quote(key)


def _encode_array(pad: str, key: str, items: list, lines: list) -> None:
    """Write one array; ``key`` arrives already in its wire form."""
    if not items:
        lines.append(f"{pad}{key}[0]:")
        return
    if _is_uniform_table(items):
        cols = list(items[0])
        header = _DELIMITER.join(_key_text(col) for col in cols)
        lines.append(f"{pad}{key}[{len(items)}]{{{header}}}:")
        for row in items:
            cells = _DELIMITER.join(_scalar_text(row[col]) for col in cols)
            lines.append(f"{pad}{_INDENT}{cells}")
        return
    for item in items:
        if not _is_scalar(item):
            raise TypeError(
                f"TOON array '{key}' is outside the subset Model B emits: it "
                f"must hold scalars only, or plain objects sharing one "
                f"order-identical scalar key set; got "
                f"{type(item).__name__}"
            )
    lines.append(
        f"{pad}{key}[{len(items)}]: "
        f"{_DELIMITER.join(_scalar_text(item) for item in items)}"
    )


def _encode_into(obj: dict, indent: int, lines: list) -> None:
    pad = _INDENT * indent
    for raw_key, value in obj.items():
        key = _key_text(raw_key)
        if _is_scalar(value):
            lines.append(f"{pad}{key}: {_scalar_text(value)}")
        elif isinstance(value, list):
            _encode_array(pad, key, value, lines)
        elif isinstance(value, dict):
            lines.append(f"{pad}{key}:")
            _encode_into(value, indent + 1, lines)
        else:
            raise TypeError(
                f"unsupported TOON value for '{raw_key}': {type(value).__name__}"
            )


def encode(obj: dict) -> str:
    """Serialize ``obj`` to TOON text in the subset documented above."""
    if not isinstance(obj, dict):
        raise TypeError(
            f"encode expects a dict at the top level, got {type(obj).__name__}"
        )
    lines: list[str] = []
    _encode_into(obj, 0, lines)
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# decode
# ---------------------------------------------------------------------------
# The decoder reads TOON 4.1's comma-delimited shapes (CR-MDB-122 §S1/§S2) and
# refuses, with a ``ValueError`` naming the line, every form it does not
# support (§S3), so nothing outside them is ever misread. A line is a
# ``(number, indent, content)`` triple; ``pos`` is a one-item list holding the
# index of the next unread line.
def _fail(number: int, message: str) -> ValueError:
    """The ``ValueError`` every decode failure raises, naming its line."""
    return ValueError(f"TOON line {number}: {message}")


def _read_quoted(text: str, start: int, number: int) -> tuple:
    """Decode the quoted string opening at ``text[start]`` with the spec's
    escapes (§7.1); return it and the index just past its closing quote."""
    out: list[str] = []
    index = start + 1
    length = len(text)
    while index < length:
        char = text[index]
        if char == '"':
            return "".join(out), index + 1
        if char != "\\":
            out.append(char)
            index += 1
            continue
        code = text[index + 1:index + 2]
        if code in _ESCAPES:
            out.append(_ESCAPES[code])
            index += 2
            continue
        digits = text[index + 2:index + 6]
        if code == "u" and _HEX4.fullmatch(digits):
            point = int(digits, 16)
            if 0xD800 <= point <= 0xDFFF:
                raise _fail(number, f"escape \\u{digits} is a surrogate, outside the TOON spec")
            out.append(chr(point))
            index += 6
            continue
        raise _fail(number, f"escape \\{code} is outside the TOON spec (§7.1)")
    raise _fail(number, f"unterminated quoted string: {text[start:]!r}")


def _parse_scalar(token: str, number: int) -> Any:
    """Type one wire token.

    The boundary trim is STRUCTURAL and matches the reference port exactly
    (``k: value  `` reads as ``"value"`` there too). Whitespace that MEANS
    something is inside the quotes the encoder put there, so it is never
    touched: a quoted token is unescaped and NEVER promoted, which is what
    keeps ``"4"``, ``"42"``, ``"true"``, ``"null"``, ``""`` and
    ``"  indented  "`` the strings they were.
    """
    token = token.strip()
    if token.startswith('"'):
        value, end = _read_quoted(token, 0, number)
        if token[end:]:
            raise _fail(number, f"{token[end:]!r} follows a closing quote")
        return value
    if token == "true":
        return True
    if token == "false":
        return False
    if token == "null":
        return None
    if _NUMBER.fullmatch(token):
        return float(token) if any(char in token for char in ".eE") else int(token)
    return token


def _skip_quoted(raw: str, index: int) -> int:
    """The index just past the quoted span opening at ``raw[index]`` (no unescaping)."""
    index += 1
    while index < len(raw):
        if raw[index] == "\\":
            index += 2
            continue
        if raw[index] == '"':
            return index + 1
        index += 1
    return index


def _find_unquoted(raw: str, target: str) -> int:
    """The index of the first ``target`` outside a quoted span, or -1."""
    index = 0
    while index < len(raw):
        if raw[index] == '"':
            index = _skip_quoted(raw, index)
        elif raw[index] == target:
            return index
        else:
            index += 1
    return -1


def _split_delimited(raw: str) -> list:
    """Split ``raw`` on delimiters that are not inside a quoted token."""
    tokens: list[str] = []
    start = index = 0
    while index < len(raw):
        if raw[index] == '"':
            index = _skip_quoted(raw, index)
        elif raw[index] == _DELIMITER:
            tokens.append(raw[start:index])
            index += 1
            start = index
        else:
            index += 1
    tokens.append(raw[start:])
    return tokens


def _length(segment: str, number: int) -> int:
    """The declared length of a ``[N]`` segment; any other bracket form raises."""
    match = _LENGTH.fullmatch(segment)
    if not match:
        raise _fail(number, f"bracket segment [{segment}] declares no length")
    extra = match.group(2)
    if extra.startswith(":"):
        raise _fail(number, f"keyed table [{segment}] is not supported")
    if extra:
        raise _fail(number, f"bracket segment [{segment}] declares a delimiter other than ','")
    return int(match.group(1))


def _field_name(token: str, number: int) -> str:
    token = token.strip()
    if not token.startswith('"'):
        return token
    name, end = _read_quoted(token, 0, number)
    if token[end:]:
        raise _fail(number, f"{token[end:]!r} follows the closing quote of field {name!r}")
    return name


def _read_fields(content: str, index: int, number: int) -> tuple:
    """The table's field names from the ``{…}`` opening at ``content[index]``,
    and the index just past its closing brace. A nested group or a repeated
    field name raises."""
    tokens: list[str] = []
    start = cursor = index + 1
    while cursor < len(content):
        char = content[cursor]
        if char == '"':
            cursor = _skip_quoted(content, cursor)
            continue
        if char == "{":
            raise _fail(number, f"nested field group is not supported: {content!r}")
        if char == "}":
            tokens.append(content[start:cursor])
            names = [] if tokens == [""] else [_field_name(t, number) for t in tokens]
            repeated = sorted({name for name in names if names.count(name) > 1})
            if repeated:
                raise _fail(number, f"duplicate field name {repeated[0]!r}: {content!r}")
            return names, cursor + 1
        if char == _DELIMITER:
            tokens.append(content[start:cursor])
            start = cursor + 1
        cursor += 1
    raise _fail(number, f"unclosed field list: {content!r}")


def _parse_header(content: str, number: int) -> tuple:
    """Split a key line into ``(key, length, fields, tail)``: ``key`` is None for
    a keyless header, ``length`` None without a bracket segment, ``fields``
    None outside a table, and ``tail`` is what follows the colon. Colons and
    brackets are found outside quoted spans."""
    if content.startswith('"'):
        key, index = _read_quoted(content, 0, number)
        if index >= len(content):
            raise _fail(number, f"quoted key {key!r} has no colon: {content!r}")
        if content[index] not in ":[":
            raise _fail(number, f"{content[index:]!r} follows the closing quote of key {key!r}")
    else:
        index = next((i for i, char in enumerate(content) if char in ":["), -1)
        if index < 0:
            raise _fail(number, f"neither a key line nor an array header: {content!r}")
        key = content[:index].strip() or None
    length = fields = None
    if content[index] == "[":
        close = content.find("]", index)
        if close < 0:
            raise _fail(number, f"unclosed bracket segment: {content!r}")
        length = _length(content[index + 1:close], number)
        index = close + 1
        if content[index:index + 1] == "{":
            fields, index = _read_fields(content, index, number)
        if content[index:index + 1] != ":":
            raise _fail(number, f"array header has no colon: {content!r}")
    return key, length, fields, content[index + 1:]


def _parse_table(lines: list, pos: list, row_indent: int, header: tuple) -> list:
    number, label, length, cols = header
    rows: list[dict] = []
    while pos[0] < len(lines):
        row_number, depth, content = lines[pos[0]]
        if depth < row_indent:
            break
        if depth > row_indent:
            raise _fail(row_number, f"indented deeper than its scope allows: {content!r}")
        cells = _split_delimited(content)
        if len(cells) != len(cols):
            raise _fail(
                row_number,
                f"TOON table row for '{label}' carries {len(cells)} cells, expected {len(cols)}",
            )
        rows.append({col: _parse_scalar(cell, row_number) for col, cell in zip(cols, cells)})
        pos[0] += 1
    if len(rows) != length:
        raise _fail(number, f"TOON table '{label}' declares [{length}] rows but carries {len(rows)}")
    return rows


def _parse_value(lines: list, pos: list, child: int, header: tuple) -> Any:
    """The value a parsed header line opens; its scope sits at ``child``."""
    number, label, length, fields, tail = header
    rest = tail.strip()
    if length is None:
        if rest == _EMPTY_ARRAY:
            return []
        if rest == "":
            # A `key:` header with an empty tail is a NESTED OBJECT, exactly
            # as the reference port reads it; an empty STRING is `key: ""`.
            return _parse_object(lines, pos, child)
        return _parse_scalar(rest, number)
    if fields is not None:
        if rest:
            raise _fail(number, f"table header carries {rest!r} after its colon")
        return _parse_table(lines, pos, child, (number, label, length, fields))
    if rest:
        inline = tail[1:] if tail.startswith(" ") else tail
        items = [_parse_scalar(token, number) for token in _split_delimited(inline)]
    else:
        items = _parse_items(lines, pos, child)
    if len(items) != length:
        raise _fail(number, f"TOON array '{label}' declares [{length}] items but carries {len(items)}")
    return items


def _parse_field(lines: list, pos: list, content: str, number: int, child: int, obj: dict) -> None:
    """Parse the key line ``content`` (and the scope it opens, at ``child``) into ``obj``."""
    key, length, fields, tail = _parse_header(content, number)
    if key is None:
        raise _fail(number, f"a keyless header is only a list item: {content!r}")
    if key in obj:
        raise _fail(number, f"duplicate key {key!r}")
    pos[0] += 1
    obj[key] = _parse_value(lines, pos, child, (number, key, length, fields, tail))


def _opens_object(rest: str, number: int) -> bool:
    """True when a hyphen line's ``rest`` is an object's first field: an
    unquoted colon or a header follows its first token."""
    if not rest.startswith('"'):
        return _find_unquoted(rest, ":") >= 0
    _, end = _read_quoted(rest, 0, number)
    after = rest[end:]
    if after[:1] in (":", "["):
        return True
    if after.strip():
        raise _fail(number, f"{after!r} follows a closing quote")
    return False


def _parse_list_item(lines: list, pos: list, number: int, indent: int, rest: str) -> Any:
    """One `- ` item at ``indent``; ``rest`` follows the hyphen."""
    if rest in ("", _EMPTY_ARRAY):
        pos[0] += 1
        return {} if rest == "" else []
    if rest.startswith("["):
        _, length, fields, tail = _parse_header(rest, number)
        pos[0] += 1
        return _parse_value(lines, pos, indent + len(_INDENT), (number, "-", length, fields, tail))
    if not _opens_object(rest, number):
        pos[0] += 1
        return _parse_scalar(rest, number)
    obj: dict = {}
    _parse_field(lines, pos, rest, number, indent + 2 * len(_INDENT), obj)
    return _parse_object(lines, pos, indent + len(_INDENT), obj)


def _parse_items(lines: list, pos: list, indent: int) -> list:
    """The items of a list whose lines sit at ``indent``."""
    items: list = []
    while pos[0] < len(lines):
        number, depth, content = lines[pos[0]]
        if depth < indent:
            break
        if depth > indent:
            raise _fail(number, f"indented deeper than its scope allows: {content!r}")
        if content == "-" or content.startswith("- "):
            items.append(_parse_list_item(lines, pos, number, indent, content[1:].lstrip(" ")))
        else:
            # A BARE item is the legacy form the pre-CR-MDB-022 tooling
            # emitted; it is still ACCEPTED so an older deployed copy's output
            # stays readable, and never WRITTEN any more (see `_encode_array`).
            items.append(_parse_scalar(content, number))
            pos[0] += 1
    return items


def _parse_object(lines: list, pos: list, indent: int, obj: dict | None = None) -> dict:
    """The fields whose lines sit at ``indent``, added to ``obj`` (a new dict when None)."""
    obj = {} if obj is None else obj
    while pos[0] < len(lines):
        number, depth, content = lines[pos[0]]
        if depth < indent:
            break
        if depth > indent:
            raise _fail(number, f"indented deeper than its scope allows: {content!r}")
        _parse_field(lines, pos, content, number, indent + len(_INDENT), obj)
    return obj


def decode(text: str) -> dict:
    """Parse TOON text into a Python dict."""
    lines: list[tuple] = []
    for number, raw in enumerate(text.split("\n"), 1):
        if not raw.strip():
            continue
        content = raw.lstrip(" ")
        if content.startswith("\t"):
            raise _fail(number, f"a tab in indentation is not TOON: {raw.strip()!r}")
        if content.startswith("#"):
            raise _fail(number, f"a '#' comment line is not TOON: {raw.strip()!r}")
        lines.append((number, len(raw) - len(content), content.rstrip()))
    if not lines:
        return {}
    pos = [0]
    obj = _parse_object(lines, pos, lines[0][1])
    if pos[0] < len(lines):
        number, _, content = lines[pos[0]]
        raise _fail(number, f"indented shallower than the first line: {content!r}")
    return obj
