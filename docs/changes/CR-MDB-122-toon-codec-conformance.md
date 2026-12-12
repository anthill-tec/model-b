# CR-MDB-122 — Model B's TOON codec decodes every shape Crucible's envelopes use

**Status:** PENDING. Specified 2026-12-12 from the seed filed the same day (the user's ruling on Crucible's #1851).
Pre-review: due — it rewrites the decoder every Model B tool reads envelopes with.
**Type:** fix (the shared TOON codec)
**Priority:** P1 — release 1.0.0, wave 2 (board-authoritative: read `queue`).
**Depends on:** CR-MDB-119 (its envelope fixtures).
**Labels:** toon, axi, crucible
**Points:** 5 (the user's ruling at the gap analysis, 2026-12-12; 3 at filing).
**Design reference:** CR-MDB-022 (the codec as the spec-conformant port); Crucible #1849–#1851; the TOON
specification, version 4.1 as implemented by its reference decoder `@toon-format/toon` 4.1.1 (identical output under
4.4.0 for every fixture here); `contracts/crucible-envelope.md`.

## Context

CR-MDB-119 found that Model B's codec (`modelb_axi/toon.py`, and `scripts/toon.py` generated from it) cannot read
Crucible 0.5.0's `pre-merge-gate --scope` envelopes, so its tool reads `scopeSelection` with a line reader of its own.
Crucible checked the five envelopes with the reference decoder (#1851): each decodes cleanly. The user's ruling
lifts the standing "the codec is never changed" rule for this CR only.

## Gap analysis (2026-12-12)

Measured on develop `7347d75`; the reference decoder run in a scratch directory; the expected values kept in
`~/.cache/mdb122/expected/`.

- **The seed's three shapes:** an empty nested block (`suites:` → `{}`) and `key: []` already decode correctly.
  Quoted keys do not: `"test:unit"[1]: tests/unit/**` decodes silently to `{'"test': 'unit"[1]: …'}`; in
  `map-scoped-bun` two suite lines collapse onto one key and a suite is lost.
- **A shape the seed missed:** a list of objects (`suites[5]:` with `- suite: …` items and further fields beneath),
  including an item field that opens a table (`coverageRuns[1]` → `files[10]{…}`). `full-all-ignored` raises
  ``declares [5] items but carries 49``.
- **Already matching:** `graph-mvn-upstream` and `graph-rust-ranwhole`.
- **Silently misread, not used by the fixtures:** nested field groups, `|` and tab delimiters, keyed tables
  (`[N:]`), and `#` comment lines.
- **The encoder** writes every key bare; a key outside `[A-Za-z_][A-Za-z0-9_.]*` comes back wrong or is refused by
  the reference. It also writes the legacy empty-array header `key[0]:`, which every decoder accepts.
- **A production reader:** `init` decodes Crucible's `project-create` envelope with this codec; these gaps make such
  an envelope read as unreadable.

**Rulings (user, 2026-12-12).**
- **R1:** the decoder covers the whole quoted-key family and the whole list-item family; any other form it does not
  support raises instead of being misread.
- **R2:** the encoder quotes a key that is not a plain identifier.
- **R3:** `scope-probe.py` reads the envelope through the codec and drops its own reader.
- **R4:** `key[0]:` stays as Model B's empty-array form, a recorded deviation.
- **R5:** 5 points.

## Scope

### §S1 — Quoted keys (decode)

A key written in double quotes is read with the JSON string rules (escapes unescaped) and ends at its closing quote,
so a colon, bracket or brace inside it belongs to the key. This holds for a scalar field, a nested object, an inline
or empty array, an array header with a length marker, a table header, and a table's quoted field names.

### §S2 — Lists of objects (decode)

An array whose items are written `- ` lines decodes each item:
- `- key: value` opens an object: its first field sits on the hyphen line; its other fields are at the item's
  indent plus two; a scope the first field opens (a nested object, an array, a table) is at the item's indent plus
  four;
- a bare `-` is an empty object;
- `- [M]: …` is an inner array;
- a line at exactly the item indent with no hyphen stays a scalar item, as today.

The declared length counts items, not lines.

### §S3 — Unsupported forms raise

A header with a delimiter other than the comma, a keyed table (`[N:]`), a nested field group, or a `#` comment line
raises `ValueError` naming the line, instead of decoding to something else.

### §S4 — Quoted keys (encode)

The encoder quotes, with JSON string escapes, every key outside `[A-Za-z_][A-Za-z0-9_.]*`: a field key, an array or
table key, and a table column name. `key[0]:` stays the empty-array form (R4).

### §S5 — `scope-probe.py` decodes through the codec

The tool decodes the envelope's `axi:` block (from the last line that begins `axi:` to the first line after it that is
not indented) with the codec, and takes the selection from `scopeSelection` (`scope`, `reason`, the keys of `suites`)
and the failure from `error`, else the first warning's `code`. A decode error answers `ERROR:decode: <message>`, as
today. Its own reader and the comments naming the codec gap go.

### §S6 — The codec's documentation

The codec's module docstring and `contracts/crucible-envelope.md` say the decoder reads the spec shapes Crucible's
envelopes use, name the forms that raise, and record `key[0]:` as Model B's deviation. `scripts/toon.py` is
regenerated with `generator/build.py build`.

## Acceptance criteria

- **AC1:** each of the five `tests/fixtures/scope-probe/*.envelope` decodes to its committed
  `<name>.expected.json`, the reference decoder's output, and, where Crucible's installed decoder is present, to
  what it decodes. Asserted.
- **AC2:** unit cases for each §S1 and §S2 shape, and the empty block and `key: []` as regression cases. Asserted.
- **AC3:** each §S3 form raises `ValueError` naming its line. Asserted.
- **AC4:** a dict with a non-identifier key, in each §S4 position, encodes to text that decodes back to the same
  dict through Model B's decoder and through Crucible's installed decoder. Asserted.
- **AC5:** every existing `test_scope_probe` behaviour holds with the line reader gone; no function of the reader
  remains. Asserted by the behaviour suite and a check that `scripts/scope-probe.py` defines no TOON reader.
- **AC6 (prose, reviewed):** §S6's docstring and contract wording; `generator/build.py --check` clean.

## Test scope

`test_toon_codec`, `test_scope_probe`, `test_suite_hermeticity`, `test_contracts`, `test_tooling_detachment`,
`test_tooling_adoption`, `test_deployed_script_rendering`, `test_deployed_script_invocation`, `test_scaffold`,
`test_installer`, `test_installer_correctness`, `test_worktree_flow`, `test_orchestration_rules_from_crucible`,
`test_pi_agent_definitions`, the docs gate and `test_suite_hygiene`.

## Cycles

1. The decoder and the encoder (§S1–§S4; AC1–AC4).
2. `scope-probe.py` and the documentation (§S5, §S6; AC5, AC6).
3. VERIFY.
