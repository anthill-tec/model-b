# CR-MDB-106 — `init --register` registers the project on the board

**Status:** PENDING. Filed 2026-11-13 as a seed, by the user's ruling answering Crucible #1611.
Specified 2026-12-11 from the gap analysis and the user's ruling R1, recorded in PRD D3.1.
Pre-review: due. The CR builds on another project's surface, Crucible's `project-create`, and its gap analysis
needed the user's ruling.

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
   the initial commit. `--dry-run` calls nothing.
2. **The client.** The first stack in `--stacks` order whose entry the installed manifest
   (`~/.crucible/crucible-clients.json`) lists, with the file present; java and quarkus use the `mvn` entry.
   - Model B resolves the manifest as its other installed-client reads do.
   - A missing manifest, entry or file means no call. The verb gives one warning, with Crucible's remediation.
3. **The arguments.** The call is run as a subprocess with the project's own `python3`, from the target:
   - `project-create --project-dir <target> --name <PROJECT_NAME> --token <PROJECT_TOKEN>`
   - `--acronym <PROJECT_ACRONYM> --agent <WORKFLOW_ORCHESTRATOR> --write-env`
   - one `--set KEY=VALUE` for each other non-empty registry key `init` wrote, in the registry's order.
     `CRUCIBLE_PROJECT_KEY`, `MODELB_VERSION`, `PROJECT_TOKEN` and `PROJECT_ACRONYM` are left out.

   No `--type` is given (project types are CR-MDB-074's), so the board's default applies.
4. **Reading the answer.** The client's stdout is decoded as a TOON envelope with `modelb_axi.toon.decode`.

### §S2 — The outcome

1. **Registered.** The envelope is `ok: true`, and its `envWritten` is `written` or `already-set`. Then:
   - the `init` envelope carries `registration`: `{projectKey, created, envWritten}`, from the client's envelope;
   - the Setup section's registration and `project-meta` tasks are rendered done (`- [x]`, dated);
   - the `CRUCIBLE_PROJECT_KEY` row is left out of `setup_required`.
2. **Not registered is a warning, never a failure.** This covers an `ok: false` envelope, output that does not decode,
   a client that cannot be run, or `envWritten` that is neither `written` nor `already-set`.
   - `init` keeps `ok: true` and exit 0.
   - It gives one warning naming `project-create` and carrying the client's `error`, when there is one.
   - It gives one follow-up for each `help` line the client gave.
   - `registration` is `{error: <the client's code, or "unreadable">}`.
   - `.env` stays as `project-create` left it.
   - The Setup section keeps its manual tasks, as §S3 renders them.
3. **The `.env` key.** `init` does not write `CRUCIBLE_PROJECT_KEY` itself; `project-create --write-env` does. `.env`
   is gitignored, so the initial commit is unaffected.
4. **The order of writes.** The Setup section, and the `AGENTS.md` it lives in, are rendered for the outcome before
   the initial commit. So the committed `AGENTS.md` holds the Setup section that matches the board.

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

## Acceptance criteria

- **AC1 (§S1.1–§S1.3): the call.** In a sandbox where the manifest names a stub client, which records its argv and
  prints a fixed envelope, `init --register` runs the stub once, from the target:
  - the argv is exactly `project-create --project-dir <target> --name … --token … --acronym … --agent
    <WORKFLOW_ORCHESTRATOR> --write-env`, plus one `--set` per expected key, in registry order;
  - none of the four left-out keys is set, and no `--set` has an empty value;
  - for a `quarkus` project the `mvn` entry is used;
  - `--dry-run --register` runs nothing.
- **AC2 (§S1.2): no client.** With no manifest, no entry or no file, `init --register` keeps `ok: true` and exit 0,
  gives one warning with Crucible's remediation, and leaves the manual Setup tasks.
- **AC3 (§S2.1): registered.** The stub returns `ok: true`, `envWritten: written`, and writes the key into `.env` as
  the real verb does. Then:
  - the envelope's `registration` is `{projectKey, created, envWritten}`;
  - the Setup section's registration and `project-meta` tasks are checked;
  - `setup_required` has no `CRUCIBLE_PROJECT_KEY` row;
  - there is no "manual" stderr note;
  - the initial commit's `AGENTS.md` holds the checked tasks.
- **AC4 (§S2.2): not registered.** For each of these, `init` keeps `ok: true`, exit 0 and the manual tasks:
  - an `ok: false` envelope with `project-token-mismatch`, `error` and two `help` lines gives one warning carrying
    the error, two follow-ups, and `registration` `{error: "project-token-mismatch"}`;
  - output that does not decode gives one warning and `{error: "unreadable"}`;
  - a stub that exits without output does the same.
- **AC5 (§S3): the words.**
  - The Setup section without `--register` names `init --register` and `project-create`, and says nothing of
    "manual in scaffold v1" or of pasting a key.
  - The stderr note, and `project_schema.toml`'s step, do the same.
  - The `--register` help is the §S3.3 text.
  - In multi mode, the Sandesh task names bootstrap as registering the address.
- **AC6 (guards): the old refusal is gone.** `RegisterHonestNoOpTest` is replaced by AC1–AC4. The tests that pin the
  old registration wording are updated in place to the new wording: `test_project_registry_schema`'s Setup text and
  `test_project_setup_section`'s stderr-note test.
- **AC7 (conformance): the real client's surface.** A test loads the installed python client through the manifest,
  and checks that its `project-create` parser accepts the exact argv `init` builds. It uses `--help`, or the parser
  without running the verb, and never touches a board. It skips, naming the manifest, when the manifest is absent.

## Non-goals

- Sandesh registration (R1).
- `--type` and project types (CR-MDB-074).
- Registering an existing project through `migrate`. The Setup section names `project-create` for it.
