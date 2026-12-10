# Contract — Crucible's stack declaration schema

**Owner:** CRUCIBLE project (upstream tool provider).
**Status:** CONSUMED — Model B's declaration writer (CR-MDB-099), `modelb_axi/declaration.py`, reads the schema
Crucible installs and writes a bun, rust, arduino, java or quarkus project's test declaration through it. This document records the interface
the writer depends on; it never forks the schema. The schema is Crucible's: when this document and the installed
schema disagree, the schema is right and this document is out of date.

## Where the schema is found

Crucible's installer records the schema in its manifest, `~/.crucible/crucible-clients.json`, under the
`declaration_schema` key: `path`, the schema file's absolute path (beside the clients, as
`crucible-declaration.schema.json`), and `version`, an integer. The writer finds the manifest through the same home
the preflight reads (`crucible_manifest_path`, in `modelb_axi/capabilities.py`), then reads the file the manifest names.
The version the writer reports is the manifest's.

Model B holds no copy of the schema's vocabulary. A frameworks list, a field name or a value read from the schema is
never restated in Model B's code, except the one constant below.

**No schema.** When the manifest is absent, has no `declaration_schema` key, names a file that is absent, or names
one that does not parse, the writer writes no declaration. The verb's `ok` is unchanged, and one warning names the
cause and the remediation: install Crucible's released clients with Crucible's own installer.

## The parts the writer reads

For each of the four schema stacks it covers (bun, rust, arduino and maven, the last for a java or quarkus project),
the writer reads, under `stacks.<stack>`:

- `location`: the file and the table the declaration lives in;
- `entry.key`: bun's `gate` (the `test:<tier>` template, the marked entry exempt) and `marker` (the field `test`, its
  values `[true]`, `at_most` 1, its script present with a body);
- `entry.requires.one_of`, `entry.open`, `entry.other_stacks` and `entry.shape`;
- `entry.fields`, each with its `values`, `default`, `required`, `excludes`, `requires` and `when`, and nested
  `fields` where a field holds a table (bun's and rust's `stream`);
- `entry.refused`, the fields an entry may not carry;
- bun's `package.refused`, the package keys a bun project may no longer declare;
- bun's `stack_table`, the `[bun]` table of `crucible.toml`, with its fields and its `shape`.

It also reads the schema's top-level `reserved_frameworks`, the frameworks each stack owns, to tell another stack's
entry from its own.

## The value shapes it checks

A field's `values` is checked by its shape:

- **a list:** the value is one of its items, a boolean never equal to a number;
- **`pattern`:** a list of templates; the value matches one in full, where a `<NAME>` placeholder stands for a
  variable name (a letter or underscore, then letters, digits and underscores). bun's `junit` takes `flag` or
  `env:<VAR>`;
- **`path`** with `holds`: the value names a directory, relative to the project, that holds the file named
  (`package.json` for `[bun] package_dir`);
- **`board-listed`:** the value is a non-empty string. The writer is offline, so it never reads the board's codec list.

Any other shape is one the writer does not know. A field with such a shape is left out of the entry, and a warning names
the field and the shape.

An entry is checked field by field in the schema's order. A missing `required` field, a value off its shape, a nested
field's fault, an `excludes` partner present, an unmet `requires` or `when` rule refuses it, and so do a `refused`
field, a marker value off its list and a `requires.one_of` not met exactly once. With several faults, the first in the
schema's field order is the one named.

## The one constant

The schema's bun `stream.codec` is board-listed and names no value. The stream form the writer declares for a bun
entry, `{"codec": "crucible-events", "path": "env:CRUCIBLE_STREAM"}`, takes its codec from Model B's one constant,
`BUN_STREAM` in `modelb_axi/declaration.py`.

Crucible's answer (#1847): schema version 14 (CR-CRU-300) gives bun's `stream.codec` a default of `crucible-events`.
The constant goes once a released schema carries that default, and the writer then reads the codec from the schema.

## The writer rules

- **The version it was built against** is 13. A newer schema is read: the writer writes the stacks and fields it
  knows, keeps every field it does not know in an existing entry, and warns naming the schema's version. It never
  blocks the verb. An older schema is read without a warning.
- **What the schema lacks** — a stack, a field, a value shape — is skipped, and a warning names it.
- **Validation before writing.** An entry the writer creates is checked first; one that fails is not written, and a
  warning names the entry and its first fault. An existing entry is kept: the fields the writer intends are set in
  it, its other fields are kept, and a field given no value is removed.
- **Another stack's entry** — one whose `framework` another stack reserves — is left as it is, with a warning naming
  the key, or for maven a follow-up under `init` and `migrate` and no message under `agents` (see maven below).
  Each stack checks its own entries: in `crucible.toml`, an entry with no framework is rust's, with two
  exceptions. One whose key has arduino's `<place>/<target>` form while the stacks include arduino and the
  firmware is the project root is arduino's (see arduino below). One whose key is one of maven's six tiers while
  the stacks include java or quarkus but not rust is maven's (see maven below).
- **`package.json`** is read as JSON and written back with the file's own indent (spaces or a tab), line ending and
  final newline, key order kept and non-ASCII text unescaped. Only `crucible.targets` and the refused package keys
  change; a new `crucible` goes last at the top level and a new `targets` last inside it. A file that is not valid
  JSON, starts with a byte order mark, is not an object at the top, has a `crucible` or `crucible.targets` that is
  not an object, or does not re-serialise byte for byte, is not rewritten; a follow-up gives the declaration to add.
- **`crucible.toml`** is edited one table at a time: a `[targets.<key>]`, `[gate]` or `[bun]` table is appended, or a
  key is added, replaced or removed inside it, and nothing outside the table changes. After each edit the text is
  parsed again; when it does not read back as the intended data (an entry written with dotted keys, an inline table,
  or a sub-table apart from its parent), the file is not written and a follow-up gives the entry to add. A file that
  does not parse is not edited, with a warning. An existing `[gate]` keeps its keys and gets `skip` only when it has
  none; an existing `[bun] package_dir` that differs from the one found is kept, with a warning.

## The stacks

- **bun** declares its targets in `package.json`, under `crucible.targets`, one entry per script: a `framework`,
  one of the four the schema lists for bun, and exactly one of `stream` or `junit`. At most one entry is
  marked `"test": true`; `coverage = "lcov"` goes only on a `bun-test` entry with `junit = "flag"`. `[bun]
  package_dir` in `crucible.toml` names the directory holding `package.json` when it is not the project directory.
- **rust** declares its targets in `crucible.toml`, one `[targets.<profile>]` entry per nextest profile, with
  `framework = "nextest"`. `junit`, `console` and `coverage` are refused, and a profile with no entry runs as if it
  declared the defaults.
- **arduino** declares its targets in the firmware's own `crucible.toml`: the file in the directory the root
  `.env`'s `ARDUINO_CRUCIBLE_PROJECT_DIR` names, relative to the project root, or the root's own file when it is
  unset. A firmware in a sub-project is declared in that sub-project's file, which the writer edits but never
  creates: a missing file gets a follow-up holding the entries, then `modelb-axi migrate`. Each entry is a
  `[targets."<place>/<target>"]` table, `<place>` one of `tests/native`, `tests/sim` and `tests/hil`, and
  `<target>` a `junit` rule in that place's `Makefile` or, in `tests/native`, a `junit-<tier>` rule for a tier whose
  verb runs one. Its fields are the schema's: `framework`, its one arduino value (`arduino-native`), and `stream`,
  its one `codec` and one `path` value (`crucible-events`, `env:CRUCIBLE_STREAM`). `junit`, `console` and
  `coverage` are refused. A key is added only when its place's `Makefile` contains the text `CRUCIBLE_STREAM`; one
  that does not gets a follow-up instead, naming the entry, the stream the Makefile must write, and
  `modelb-axi migrate`. An existing arduino entry is brought to the schema's entry whatever its Makefile, with that
  follow-up when the Makefile does not mention the stream.
- **maven**, for a java or quarkus project, declares its targets in the root `crucible.toml`, the client's project
  directory: one `[targets.<tier>]` entry per tier, its key the bare tier. Its fields are the schema's:
  `framework = "surefire"` and `console = "surefire-console"`, each the one value the schema lists. `junit`,
  `stream` and `coverage` are refused. `init` and `migrate` declare `unit`, `module`, `integration` and
  `regression` always, plus `e2e` and `bdd` when the Maven directory's `pom.xml` declares a `<profile>` with that
  `<id>`; the pom is parsed as XML, namespace-agnostic, and no other pom is read. The Maven directory is the one
  the root `.env`'s `CRUCIBLE_MAVEN_DIR` names, relative to the project root, or the root when it is unset or
  empty; the client's own flag and environment variable are not visible to the writer. A value that is absolute,
  resolves outside the project root, names no directory, or is in double quotes (which the client reads as part
  of the path) is refused, because a committed `crucible.toml` must not depend on a machine-local path: one
  follow-up names the value and gives the `e2e` and `bdd` entries to add by hand, and only the four tiers are
  declared. `init` carries a non-empty `CRUCIBLE_MAVEN_DIR` over into the `.env` it writes and never adds one.
  A tier key another stack's entry holds, or rust's step adds in the same run, is left; `init` and `migrate` give
  one follow-up naming the tier and the stack. An entry with no `framework` under one of the six tier keys is
  maven's when the stacks do not include rust, and is brought to maven's shape; with rust among the stacks it
  stays rust's, as the schema's skip rule says. `agents` brings every maven entry to the schema's shape and adds
  none.

The python stack's declaration is not written by this writer, and its entries are never touched.

## When the schema changes

Each Crucible release's notes carry a "Stack declaration changes" section saying what changed in the schema. That
section is what a Model B change to the writer, or to this document, starts from.
