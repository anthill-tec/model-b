# CR-MDB-122 — Model B's TOON codec decodes every shape Crucible's envelopes use

**Status:** COMPLETED (plan 295, cycles 452–455; VERIFY 454 FIX_REQUIRED, F1, F2, S1, S2, N3 and N4 fixed by the
user's ruling in FIX cycle 455; editable-install run and pre-merge gate 6004 tests, 16,971 results, 0 failed, 1 skip;
empty `HOME` 5994 tests, 18 skips, the home left empty; clean runner 5928 tests, 0 failed, 34 skips; coverage
9966/10714, 93.0%; merge approved by the user 2026-12-12). Specified 2026-12-12 from the seed filed the same day (the user's ruling on Crucible's #1851).
Pre-review: ran — it rewrites the decoder every Model B tool reads envelopes with (FOLD-FIRST; P1–P10 folded
2026-12-12, no new ruling: R1 covers them).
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
- **R5:** 5 points (the pre-review confirms 5 with its findings folded).

## Scope

### §S1 — Quoted keys (decode)

A key written in double quotes ends at its closing quote, so a colon, bracket, brace or comma inside it belongs to
the key. This holds for a scalar field, a nested object, an inline or empty array, an array header with a length
marker, a table header, a table's quoted field names, and the first field on a list-item hyphen line.

Quoted keys and quoted values use the spec's escapes (§7.1: `\\`, `\"`, `\n`, `\r`, `\t`, `\uXXXX` outside the
surrogate range). Any other escape, and any character after a closing quote, raises `ValueError`. Colons and headers
are found outside quoted spans.

### §S2 — Lists of objects (decode)

An array whose items are written `- ` lines decodes each item:
- `- key: value` opens an object: its first field sits on the hyphen line; its other fields are at the item's
  indent plus two; a scope the first field opens (a nested object, an array, a table) is at the item's indent plus
  four;
- a bare `-` is an empty object;
- `- <token>` with no unquoted colon and no header is a primitive item, so `- "a:b"` is the string `a:b` and
  `- "a:b": 1` an object;
- `- [M]: v,…` is an inline inner array, and `- []` and `- [0]:` are empty inner arrays;
- `- [M]:` with nothing after the colon opens an inner list whose items sit at the item's indent plus two; its items
  follow these rules recursively;
- extra spaces after the hyphen (spec 4.4) are tolerated;
- a line at exactly the item indent with no hyphen stays a scalar item, as today (a recorded deviation, §S6).

The declared length counts items, not lines.

### §S3 — Unsupported forms raise

Each of these raises `ValueError` naming the line, instead of decoding to something else:
- a bracket segment declaring another delimiter (`[N|]`, `[N<TAB>]`); a `|` inside a quoted value does not raise;
- a keyed table (`[N:]`, `[N:|]`, `[N:<TAB>]`);
- a nested field group;
- a `#` comment line: a line whose first character after leading spaces is `#`;
- a root array, a root keyless header, or a root primitive (`decode` returns a dict);
- a line indented deeper than its scope allows;
- a duplicate sibling key.

### §S4 — Quoted keys (encode)

The encoder quotes, with JSON string escapes, every key outside `[A-Za-z_][A-Za-z0-9_.]*`: a field key, an array or
table key, and a table column name. `key[0]:` stays the empty-array form (R4).

The encoder writes only §7.1's escapes, in keys and values alike: any other control character is written `\uXXXX`,
so everything it emits decodes back (found at GREEN 452: `json.dumps` writes `\b` and `\f`; moved to cycle 2).

### §S5 — `scope-probe.py` decodes through the codec

The tool decodes the envelope's `axi:` block (from the last line that begins `axi:` to the first line after it that is
not indented) with the codec. Its answers:

| The decoded envelope | Answer |
|---|---|
| the codec raises | `ERROR:decode: <message>` |
| `scopeSelection` present but not a non-empty object | `ERROR:decode: <what is wrong>` |
| `scope: full` with a reason | `FULL:<reason>` |
| `scope: full` with no reason | `ERROR:decode: <what is wrong>` |
| `scope: scoped` with `suites` | the sorted keys of `suites` |
| `scope: scoped` with no `suites` or an empty one | `ERROR:decode: <what is wrong>` |
| any other scope | `ERROR:decode: unreadable scope '<scope>'` |
| no `scopeSelection`, a truthy `error` | `ERROR:<error>` |
| no `scopeSelection`, no `error`, a first warning | `ERROR:<its code>` for an object, `ERROR:<it>` for a string |
| none of these | `ERROR:no-selection` |

Its own reader and the comments naming the codec gap go.

### §S6 — The codec's documentation

The codec's module docstring and `contracts/crucible-envelope.md` say the decoder reads the spec shapes Crucible's
envelopes use and name the forms that raise. They record Model B's deviations: `key[0]:` as the empty-array form it
emits, and the bare-item list (a scalar item at the item indent with no hyphen) it still decodes. They state the risk
the pre-review measured: TOON 4.1 (§9.3, §9.5) requires an encoder to write a keyed table or a nested field group
where the data fits; such a Crucible payload is refused, not misread, and supporting it is a later CR. A whole-envelope
decode in `scope-probe.py` then answers `ERROR:decode`. `scripts/toon.py` is regenerated with
`generator/build.py build`.

## Acceptance criteria

- **AC1:** each of the five `tests/fixtures/scope-probe/*.envelope` decodes to its committed
  `<name>.expected.json`, the reference decoder's output, and, where Crucible's installed decoder is present, to
  what it decodes. Asserted.
- **AC2:** unit cases for each §S1 and §S2 shape (escapes and the primitive-or-object hyphen line included), and the
  empty block and `key: []` as regression cases. Asserted.
- **AC3:** each §S3 form, a bad escape and a character after a closing quote raise `ValueError` naming the line; a
  `|` in a quoted value does not. Asserted.
- **AC4:** a dict with a non-identifier key, in each §S4 position, encodes to text that decodes back to the same
  dict through Model B's decoder and through Crucible's installed decoder. Asserted.
- **AC5:** every existing `test_scope_probe` behaviour holds; each row of §S5's table has a case; one envelope only a
  real decoder reads (a suite key holding an escaped quote, or a colon and a bracket) gives its suite. Asserted.
- **AC6 (prose, reviewed):** the reader is gone from `scope-probe.py`; §S6's docstring and contract wording;
  `generator/build.py --check` clean.

## Test scope

`test_toon_codec`, `test_scope_probe`, `test_suite_hermeticity`, `test_contracts`, `test_tooling_detachment`,
`test_tooling_adoption`, `test_deployed_script_rendering`, `test_deployed_script_invocation`, `test_scaffold`,
`test_installer`, `test_installer_correctness`, `test_init_register`, `test_worktree_flow`, `test_worktree_flow_axi`,
`test_worktree_flow_dbless`, `test_hooks`, `test_client_verb_sweep`, `test_skill_bundle_guards`,
`test_ambient_status_contract`, `test_ambient_manifest_discovery`, `test_orchestration_rules_from_crucible`,
`test_pi_agent_definitions`, the doc-gate modules `AGENTS.md` names, and `test_suite_hygiene`.

New tests go in existing modules (the module count stays). AC1's and AC4's checks against Crucible's installed
decoder join the existing oracle-gated classes in `test_toon_codec`, so the skip counts stay as they are.

## Cycles

1. The decoder and the encoder (§S1–§S4; AC1–AC4).
2. `scope-probe.py` and the documentation (§S5, §S6; AC5, AC6).
3. VERIFY.
