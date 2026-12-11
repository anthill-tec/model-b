# CR-MDB-106 — `init --register` registers the project on the board

**Status:** COMPLETED (plan 287, cycles 417–420; VERIFY 419 approved with S1 and N1–N6, of which S1, N1–N3 and N5–N6
were fixed by the user's ruling in FIX cycle 420; editable-install run and pre-merge gate 5667 tests, 14,726 results, 0
failed, 1 pending; empty `HOME` 5657 tests, 18 skips, the home left empty; clean runner 5593 tests, 0 failed, 33 skips;
coverage 9152/9838, 93.0%, no drop; merge approved by the user 2026-12-11). Filed 2026-11-13 as a seed, by the user's ruling answering Crucible #1611.
Specified 2026-12-11 from the gap analysis and the user's ruling R1, recorded in PRD D3.1.
Pre-review: ran (CR-MDB-106-SPEC-REVIEW, FOLD-FIRST, P1–P14, all folded 2026-12-11). The CR builds on another
project's surface, Crucible's `project-create`, and its gap analysis needed the user's ruling.

**Type:** feature (`modelb-axi init`)
**Priority:** P1 — release 1.0.0, wave 2 (the board is authoritative: read `queue`).
**Points:** 5. Re-measured at gap analysis; unchanged.
**Depends on:** Crucible 0.4.0 or later in production (CR-CRU-230, `project-create`). 0.5.0 is installed.
**Labels:** init, scaffold, crucible, registry

**Design reference:**
- PRD-model-b-rationalization D3.1: the registry, amended by CR-MDB-043 and on 2026-12-11.
- CR-MDB-043 §S2: `CRUCIBLE_PROJECT_KEY` is empty until the project is registered.
- CR-MDB-057 §S3: the `project-meta` Setup task.
- CR-MDB-118: `WORKFLOW_ORCHESTRATOR`.
- Model B's request #1517 and Crucible's answer #1611.
- The installed 0.5.0 `project-create`, through the shared `_crucible_project.py`.

## Context

A new project cannot add itself to the board through Model B today.

- `modelb-axi init --register` parses, but refuses before any write: `run_init` raises `ScaffoldError` ("live
  registration is not implemented in scaffold v1").
- The scaffolded `AGENTS.md` Setup section tells the user to register the project in Crucible and paste the key into
  `.env` by hand, then register the orchestrator and mirror `.env` with `project-meta --set`.
- `init`'s stderr note and the `setup_required` note say "registrations are manual".

Every installed client has the same `project-create`:

```text
<stack>-crucible.py project-create --project-dir <root> --name <name> --token <token> \
  --agent <id> [--acronym <ACRO>] [--type backend|frontend] [--set KEY=VALUE ...] [--write-env]
```

**What it does, in order:**
1. It refuses bad arguments before any request:
   - the project directory is not a directory;
   - the name is empty;
   - the token or acronym does not match;
   - a `--set` key is not an env-var name, or is `CRUCIBLE_PROJECT_KEY`;
   - a `--set` of `PROJECT_TOKEN` or `PROJECT_ACRONYM` differs from its flag.
2. It finds or creates the project:
   - when `.env` already holds a key, that project is used;
   - otherwise the token's uuid5 key is created, so a re-run finds the same project.
3. It registers `--agent` as the project's ORCHESTRATOR.
4. It writes the token, the acronym and each `--set` as the project's metadata.
5. With `--write-env`, it writes the key into an empty or missing `CRUCIBLE_PROJECT_KEY` line of `<root>/.env`, keeping
   every other byte. A key already set is never replaced.

**What it returns:**
- **On success:** `projectKey`, `created`, `source`, `name`, `metadata` and `envWritten` (`written`, `already-set` or
  `not-asked`).
- **On failure:** an `ok: false` envelope, exit 1, with `error`, `help` and a code. The codes are `argument-refused`,
  `project-key-unknown`, `project-key-archived`, `project-key-malformed`, `project-token-mismatch`,
  `project-archived` and `agent-role-conflict`. A board that cannot be reached is one too.

The board is the one the project's `crucible.toml` names, which `init` writes.

## Ruling (user, 2026-12-11)

- **R1 — `--register` registers with Crucible only.** Bootstrap already registers the project's Sandesh address
  and starts its watcher in every session, so `init` does not repeat that. The `--register` help says it registers
  the project on the Crucible board.

## Scope

### §S1 — The call

1. **When.** With `--register`, after every file `init` writes (including `.env` and `crucible.toml`), and before
   the initial commit.
   - **One registration, at the root.** `--project-dir` is the target. A monorepo's sub-project `.env` files get
     no key, because the schema scopes `CRUCIBLE_PROJECT_KEY` to the root (CR-MDB-043).
   - **Under `--dry-run`, nothing is called.**
     - The envelope's `registration` is `{planned: <argv>}`, the exact argv §S1.4 would run, the whole argv as one
       flat list.
     - §S1.3's no-client warning is still given.
2. **Refused before the first write.** Under `--register`, `init` refuses as it does for any other flag error: exit 2,
   with nothing written. That applies when:
   - `PROJECT_TOKEN` does not match `^[a-z0-9][a-z0-9-]*$`;
   - or `PROJECT_ACRONYM` does not match `^[A-Z][A-Z0-9]*$`.

   These are the client's own rules, which its parser cannot check, so a scaffold is never left that can never be
   registered.
3. **The client.** The first stack in `--stacks` order whose entry the installed manifest
   (`~/.crucible/crucible-clients.json`) lists, with the file present; java and quarkus use the `mvn` entry.
   - Model B resolves the manifest as its other installed-client reads do.
   - A missing manifest, entry or file means no call. The verb gives one warning, with Crucible's remediation.
4. **The arguments.** The call is run as a subprocess, `[sys.executable, <client>, …]`, from the target, as an argv
   list (never through a shell), with a bounded timeout of 60 seconds:
   - `project-create --project-dir <target> --name <PROJECT_NAME> --token <PROJECT_TOKEN>`
   - `--acronym <PROJECT_ACRONYM> --agent <WORKFLOW_ORCHESTRATOR> --write-env`
   - one `--set KEY=VALUE` for each other non-empty registry key `init` resolved, in the registry's order. Values are
     taken from the resolved registry, unquoted, never read back from `.env`'s text, so `SANDESH_ADDRESS=Mainline -
     X` arrives as one item. `CRUCIBLE_PROJECT_KEY`, `MODELB_VERSION`, `PROJECT_TOKEN` and `PROJECT_ACRONYM` are left
     out. So are the carried non-registry keys (`ARDUINO_CRUCIBLE_PROJECT_DIR`, `CRUCIBLE_MAVEN_DIR`).

   No `--type` is given (project types are CR-MDB-074's), so the board's default applies.
5. **Reading the answer.** The client's stdout is decoded as a TOON envelope with `modelb_axi.toon.decode`.

### §S2 — The outcome

1. **Registered.** The envelope is `ok: true`, and its `envWritten` is `written` or `already-set`. Then:
   - the `init` envelope carries `registration`: `{projectKey, created, envWritten}`, from the client's envelope;
   - the Setup section's registration and `project-meta` tasks are rendered done (`- [x]`, dated);
   - the `CRUCIBLE_PROJECT_KEY` row is left out of `setup_required`;
   - the orchestrator `project-create` registered is left registered. Bootstrap registers it again (an upsert) in the
     project's first session, and shutdown unregisters it.
2. **Not registered is a warning, never a failure.** This covers:
   - an `ok: false` envelope, whatever the client's exit code;
   - output that does not decode;
   - a client that cannot be run, or does not finish within the timeout;
   - `envWritten` that is neither `written` nor `already-set`.
   - `init` keeps `ok: true` and exit 0.
   - It gives one warning naming `project-create` and carrying the client's `error`, when there is one.
   - It gives one follow-up for each `help` line the client gave.
   - `registration` is `{error: <code>}`, plus `projectKey` and `envWritten` whenever the client's envelope gives
     them. The code is:
     - the first warning's `code` in the client's envelope;
     - else `"refused"` for an `ok: false` envelope without one, such as an unreachable board;
     - else `"key-not-written"` for an `ok: true` envelope whose `envWritten` is neither `written` nor
       `already-set`;
     - `"unreadable"` for output that does not decode;
     - `"timeout"` when the client does not finish.
   - `.env` stays as `project-create` left it.
   - **The key task and the `setup_required` row follow `.env` after the call.**
     - `init` re-reads `.env`. When it holds a non-empty key (a refusal after the project was settled still writes
       the key), the registration task is rendered done and the row is left out.
     - The `project-meta` task stays unchecked.
     - Otherwise the Setup section keeps its tasks, as §S3 renders them.
3. **The `.env` key.**
   - `init` does not write a new `CRUCIBLE_PROJECT_KEY` itself; `project-create --write-env` does.
   - On an existing target whose root `.env` already holds a non-empty key, `init` carries that key over into the
     `.env` it writes, as it carries `ARDUINO_CRUCIBLE_PROJECT_DIR` and `CRUCIBLE_MAVEN_DIR`. So `project-create`
     finds the project by that key (`source: env`, `envWritten: already-set`), and never creates a second one. This
     applies with or without `--register`.
   - `.env` is gitignored by default, so the initial commit holds no key. A project that tracks `.env`
     (`--tracked-renders .env`) commits it holding the key, which is the project's choice.
4. **The order of writes.** The Setup section, and the `AGENTS.md` it lives in, are rendered for the outcome before
   the initial commit. So the committed `AGENTS.md` holds the Setup section that matches the board. `emitted` lists
   `AGENTS.md` once.

### §S3 — The words

1. **The registration task**, when not registered (no `--register`, or a failed registration):
   - it no longer says "paste the key … manual step (registrations are manual in scaffold v1)";
   - it names the route: `modelb-axi init --register` for a new project, or `project-create … --write-env` with the
     project's client.
   - The `project-meta` task stays as it is.
2. **The notes.** `init`'s stderr note and `project_schema.toml`'s `CRUCIBLE_PROJECT_KEY` step, which feeds
   `setup_required`'s note, name the same routes instead of "manual in scaffold v1". The stderr note is given only
   when the project is not registered.
3. **The help.** `--register`: "register the project on the Crucible board with its client's project-create (default:
   the Setup section lists the step)".
4. **The multi-mode Sandesh task** keeps its words, apart from "manual step (registrations are manual in scaffold
   v1)". Bootstrap registers the address, and the task's wording says that instead (R1).
5. **The Workflow-rules bullet** in the scaffolded `AGENTS.md` ("Registrations are manual in scaffold v1 — complete
   them from the Setup section below") names `init --register` and the Setup section instead.

## Acceptance criteria

- **AC1 (§S1.1–§S1.4): the call.** In a sandbox where the manifest names a stub client, which records its argv and
  prints a fixed envelope, `init --register` runs the stub once, from the target:
  - the argv is exactly `project-create --project-dir <target> --name … --token … --acronym … --agent
    <WORKFLOW_ORCHESTRATOR> --write-env`, plus one `--set` per expected key, in registry order;
  - none of the four left-out keys is set, and no `--set` has an empty value;
  - the argv list holds `SANDESH_ADDRESS=Mainline - <Project>` as one item, unquoted, and the stub was run with
    `sys.executable`;
  - for a `quarkus` project the `mvn` entry is used;
  - a monorepo `init` runs the stub once, with `--project-dir <target>`;
  - `--dry-run --register` runs nothing, and its envelope's `registration` is `{planned: <that argv>}`, the whole
    argv as one flat list;
  - `init --register --token my_proj`, or `--acronym Foo`, exits 2 with nothing written and nothing run.
- **AC2 (§S1.3): no client.** With no manifest, no entry or no file, `init --register` keeps `ok: true` and exit 0,
  gives one warning with Crucible's remediation, and leaves the manual Setup tasks.
- **AC3 (§S2.1): registered.** The stub returns `ok: true`, `envWritten: written`, and writes the key into `.env` as
  the real verb does. Then:
  - the envelope's `registration` is `{projectKey, created, envWritten}`;
  - the Setup section's registration and `project-meta` tasks are checked;
  - `setup_required` has no `CRUCIBLE_PROJECT_KEY` row;
  - there is no "manual" stderr note;
  - the initial commit's `AGENTS.md` holds the checked tasks, and `emitted` lists `AGENTS.md` once.
  - A target whose `.env` already holds a key, run again with `--register`, gives the stub a `.env` that holds that
    key. The key is unchanged afterwards. Without `--register`, a re-run of `init` keeps the key too.
- **AC4 (§S2.2): not registered.** For each of these, `init` keeps `ok: true`, exit 0 and the manual tasks:
  - an `ok: false` envelope with `project-token-mismatch`, `error` and two `help` lines gives one warning carrying
    the error, two follow-ups, and `registration` `{error: "project-token-mismatch"}`;
  - output that does not decode gives one warning and `{error: "unreadable"}`;
  - a stub that exits without output does the same;
  - an `ok: false` envelope with no warnings (an unreachable board) gives `{error: "refused"}`;
  - an `ok: true` envelope with `envWritten: not-asked` gives one warning and `{error: "key-not-written"}`;
  - a stub that outlives a patched timeout gives `{error: "timeout"}`;
  - `ok: false` with `envWritten: written`, where the stub also writes the key, gives a checked registration task,
    no `CRUCIBLE_PROJECT_KEY` row, and an unchecked `project-meta` task.
- **AC5 (§S3): the words.**
  - The Setup section without `--register` names `init --register` and `project-create`, and says nothing of
    "manual in scaffold v1" or of pasting a key.
  - The stderr note, and `project_schema.toml`'s step, do the same.
  - The `--register` help is the §S3.3 text.
  - In multi mode, the Sandesh task names bootstrap as registering the address.
  - The Workflow-rules bullet names `init --register` and the Setup section, with no "manual in scaffold v1".
- **AC6 (guards): the old refusal is gone.** `RegisterHonestNoOpTest` is replaced by AC1–AC4. The tests that pin the
  old registration wording are updated in place to the new wording: `test_project_registry_schema`'s Setup text and
  `test_project_setup_section`'s stderr-note test and its Workflow-rules check, and the retired-rule list in
  `test_project_registry_schema`.
- **AC7 (conformance): the real client's surface.** A test loads the installed python client through the manifest
  with `importlib`, and replaces its module-level `cmd_project_create` with a recorder.
  - It sets `sys.argv` to the argv `init` builds, calls the client's `main()`, and catches `SystemExit`.
  - It asserts exit 0, and that the recorder got the parsed flags and `--set` pairs.
  - Nothing reaches a board. AC7 proves parsing only; §S1.2's refusals cover the client's own value rules.
  - It skips, naming the manifest, when the manifest or the client is absent.

## Non-goals

- Sandesh registration (R1).
- `--type` and project types (CR-MDB-074).
- Registering an existing project through `migrate`. The Setup section names `project-create` for it.
