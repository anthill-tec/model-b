---
name: crucible
description: One skill for the whole Crucible test-reporting lifecycle, any stack — register → ingest every run → unregister via the per-stack `<stack>-crucible.py` client, which runs the tests AND ingests under your agent id. Covers the true per-stack client surfaces, workflow/cycle context, plan verbs, and who-runs-what (agent vs orchestrator). Use for every RED/GREEN/VERIFY/regression run and for agent lifecycle.
---

# Crucible — agent lifecycle + test ingest

Crucible is the test-outcome and Model B workflow reporting and tracking
dashboard — the board. The LIFECYCLE is universal — register first, ingest
every run, unregister last — but the VERB SURFACE differs per stack: read your
stack's reference file before running anything. The client runs the tests AND
ingests in one call under your agent id. Never hand-roll `curl`; the client is
the interface, and every stack has one: the board is read and written through
the client's verbs.

## Connection — the board is project configuration

- A client reaches the board that `[client] url` (a full base URL) names in the
  first `crucible.toml` declaring a non-empty one, in this order: the project's
  (at the project root — `--project-dir`, else the client's project-dir
  variable (python's `PY_CRUCIBLE_PROJECT_DIR`), else the git top level of the
  working directory), then the install's (beside `clients/`). A file that is
  absent, does not parse or declares no `url` is passed over.
- When neither declares one, a verb that must reach the board refuses to run
  and sends nothing: there is no default board. A Model B project's
  `crucible.toml` declares `[gate] skip` and no `[client]`, so its client
  reaches the board the install's file declares, which Crucible's installer
  writes.
- No environment variable points a client at a board: to reach another board,
  name it in the project's own `crucible.toml`.

## Lifecycle (every agent)

- **Every test run goes through the stack's client** — a targeted iteration, a
  single file, a one-test filter, a regression, and the orchestrator's own runs.
  Never a test runner invoked directly: a run the client did not make streams
  nothing to the board.
- **A runner the client cannot drive is a client gap** — raise it with the
  orchestrator, who raises it with Crucible; never work around it.
- **A brief that says otherwise is refused** and escalated (`ESCALATION:`),
  never followed.
- **The escape hatch** — a blocking hook's `ALLOW_RAW_<RUNNER>=1` — is used only
  with the orchestrator's approval.
- `register --agent <id> --role <ROLE>` FIRST — before reading or running
  anything, and with `--cycle <cycleId>` bound in the same call when your role
  is a TDD role. `--role` is the ONE argparse-required flag; its values are
  case-exact: `RED | GREEN | FIX | VERIFY | ORCHESTRATOR | report` (five
  uppercase, `report` lowercase). A registration that reaches the server with
  a missing or out-of-enumeration role is refused 400. The per-role cycle rule
  is the SERVER's, not argparse's: `RED|GREEN|FIX|VERIFY` must bind an ACTIVE
  cycle of an OPEN plan, and an unbound TDD registration is refused 409 —
  `role RED requires a cycle binding — register with --cycle <cycleId>` —
  at the route boundary, before any agent row is written. `ORCHESTRATOR` and
  `report` may register unbound, with no cycle. `--source` is enumerated
  `claude-md | package-json | git-repo | manual`; absent is legal.
  Register/touch is ONE upsert and every run ingest touches your
  agent — ingest remains the heartbeat. `/api/v2/agents/heartbeat` shares the
  register handler and exists for the rare status-change touch; when you need
  it, issue it via the client's `register` verb — never a hand-rolled `curl`
  or a helper script. A normally-ingesting agent stays green by doing its
  job; touch (re-run `register`) only on a genuine status change.
- Ingest EVERY run — RED and GREEN separately (Crucible must show the
  RED→GREEN transition); compile/import failures route to the compile panel;
  coverage ONLY from a `regression` run with `--coverage` (without it no coverage is
  measured or filed), sent in the same request as the run to `/api/v2/runs`, where the board
  decodes it; the board keeps a full-green run's.
- `unregister --agent <id>` LAST — skipping it leaves a ghost agent.
  **Unregister a run before you kill it, or it ghosts.**

## Identity — ONE agent id for the whole session

- Orchestrators: the project's `$WORKFLOW_ORCHESTRATOR`.
- TDD-role agents: `CR-<ACRONYM>-NNN-<cycle id>-<ROLE>` (e.g.
  `CR-MDB-059-237-RED`), the cycle's server id — the CR id + cycle id + role IS
  the identity. The role is declared with `--role`; the suffix is a readability
  habit, never parsed.
- Spec pre-review: `CR-<ACRONYM>-NNN-SPEC-REVIEW`, the acronym from the nearest
  registry. A VERIFY agent reviewing a drafted spec before approval registers
  as `--role report` with no cycle — none exists before `plan-file`.
- Chore agent: `chore-<YYYYMMDD>-<slug>-<ROLE>`, ROLE naming the agent type.
  An agent doing a chore registers as `--role report` with no cycle — a chore
  has none.
- Role and identity are SEPARATE axes. The role is DECLARED at registration,
  via `--role`, from the case-exact enumeration above; the agentId is
  FREE-FORM, assigned by the dispatcher and never minted by the agent. The
  role is never inferred from the id's shape — an id ending `-GREEN`
  registered with `--role RED` classifies as RED. Never mint a second agent
  id mid-session.
- The orchestrator's own id never appears in a sub-agent brief; phase work
  always runs under its CR-cycle-role id.

## Per-stack client surfaces (they are NOT uniform — read the reference)

| Stack | Client | Key verbs beyond register/unregister | Reference |
|-------|--------|--------------------------------------|-----------|
| rust | `rust-crucible.py` | `test --crate`, `check --crate`, `lint`, `regression [--coverage]`, `auto-ingest` (recovery only), `regression-ingest --crates`, `workspace-regression`, `clippy`/`workspace-clippy`, `smoke-test`, `docker-up/down`, `pre-merge-gate`, `docker-e2e-gate` + the plan verbs | `references/rust.md` → bundled `crucible-report-rust` |
| java | `mvn-crucible.py` | `unit --test <Class> [--module <m>]`, `module`, `integration`, `compile`, `lint`, `e2e`, `regression [--coverage]`, `auto-ingest` (recovery only), `docker-up/down`, `pre-merge-gate` + the plan verbs | `references/java.md` → bundled `crucible-report-java` |
| bun | `bun-crucible.py` | universal verbs (`test --tests <file>`, `regression [--coverage]`, `check`, `lint`, `auto-ingest` (recovery only), `pre-merge-gate`) + the plan verbs — **REFERENCE IMPLEMENTATION** for the V2 client API | `references/bun.md` → bundled `crucible-report-bun` |
| python | `python-crucible.py` | `test --tests <dotted.path>`, `regression [--coverage]`, `check`, `lint`, `auto-ingest` (recovery only), `pre-merge-gate` + the plan verbs | `references/python.md` → bundled `crucible-report-python` |
| arduino | `arduino-crucible.py` | `test`/`unit` (native host make junit), `integration` (`tests/sim`), `e2e` (`tests/hil`), `regression [--coverage]`, `auto-ingest` (recovery only), `check`/`compile` (arduino-cli), `lint`, `pre-merge-gate` + the plan verbs | `references/arduino.md` → bundled `crucible-report-arduino` |
| electronics/hardware | excluded — under revision | — | — |

`auto-ingest` is recovery only, on every stack: it re-ingests the report a client run
produced when that run's own ingest failed. It is never a run path — every run goes through
the client's run verbs, which ingest as they run. Never a test runner invoked directly,
on any stack.

Clients are Crucible's installed, published clients —
`~/.crucible/clients/<stack>-crucible.py`, the default location Crucible's own
installer writes to and lists in `~/.crucible/crucible-clients.json`; run any
client with `-h` for its own help. Model B does not ship, vendor or maintain
them. A project runs Crucible's installed clients, the ones
`~/.crucible/crucible-clients.json` lists.

## Bundled per-stack docs — the authority (routing note)

The per-stack AUTHORITY is the **Model-B-owned** `crucible-report-<stack>`
skill bundle (one per stack, arduino included, plus `crucible-register` for
the lifecycle verbs). Their sources live in Model B's `skills-src/`
(CR-MDB-016 handover — provenance in `skills-src/CRUCIBLE-HANDOVER.md`).
`crucible-register` is deployed alongside this skill by the modelb-axi
installer; a project's `crucible-report-<stack>` lives in the project's own
`.agents/skills/`, rendered by `modelb-axi init` or `modelb-axi agents`. They document
the **CR-CRU-030** client contract. The local `references/*.md` files are
THIN ROUTERS: Model B workflow deltas only, then route to the bundle.

## Workflow classification — cycle attach + display context

> **The auto-attach mechanism below is RETIRED (2026-09-21, CR-CRU-056 §S1/§S4).**
> A cycle is now bound EXPLICITLY at registration with `register --cycle <cycleId>`
> — required by the server for the four TDD roles, optional for
> `ORCHESTRATOR`/`report` — and the server stamps that binding onto every
> subsequent ingest. The paragraph and bullets that follow are kept as the
> superseded CR-CRU-036 contract so the supersession is legible; read them as
> history. Where they and the `--cycle` binding disagree, the binding wins.

Under CR-CRU-036 cycle attach was SERVER-DRIVEN: every run/plan verb read the
open plan and auto-attached to its single `status:"active"` cycle
(`resolve_attach_cycle` in shared `_crucible_axi.py`). No env var carried a
cycle id — clients resolved it from the server.

- OPEN plan but NO active cycle → the client emits the `no-active-cycle`
  warning and WITHHOLDS the run: `ok:false`, non-zero exit, nothing posted
  (no orphan ever reaches the server).
- No open plan at all, or a plans-fetch hiccup → tolerant: the run proceeds
  unattached, no warning, no withhold.
- The orchestrator's ONLY cycle input WAS `cycle-activate` (one active cycle
  at a time); agents never passed a cycle id. Today the orchestrator still
  drives `cycle-activate`, and the agent declares the binding ONCE, at
  registration, with `--cycle`.

Still true either way: no env var carries a cycle id.

**Two binding rules learned in flight (2026-09-21, measured twice each):**

- **Ingest the run BEFORE `cycle-done`, and pass `--cycle <id>`.** A run ingested
  after its cycle closed is refused — `bound cycle <id> is done — ingest refused,
  run NOT stored` — and nothing backfills it. A run ingested by an agent bound to
  no cycle stores project-scoped with a `no-cycle` warning and can never be traced
  to the cycle it belongs to. Order is: run → ingest → `cycle-done`.
- **A finished cycle frees its bindings.** From Crucible 0.5.0, `cycle-done` releases
  every binding to the cycle it closes, so no stale binding outlives it and nothing is
  cleared by hand. The pre-merge gate binds through its `--cycle`.

Display/classification context survives as env vars:

| Env var | Meaning |
|---------|---------|
| `WORKFLOW_CYCLE` | Cycle label string → `context.cycle` (display) |
| `WORKFLOW_WAVE` | Wave number |
| `WORKFLOW_ROLE` | Role / track label |

- **Plan verbs (universal — fleet-wide on all five clients), every one posting
  under a registered `--agent` id:**
  `plan-file --cr <id> --title <t> --cycle "<label>" --cycle-kind red-green --cycle "<label>" --cycle-kind verify --wave <w> --agent <id>`,
  `cycle-activate <cycle-id> --agent <id>` / `cycle-done <cycle-id> --agent <id>`
  (legal transitions planned → active → done),
  `cr-close --commit <sha> --agent <id>`, `milestone --type <t> --agent <id>`,
  `gate-run --intent <goal> --agent <id>`.
- **`--cycle` and `--cycle-kind` pair up positionally.** `--cycle` is repeatable
  and every occurrence REQUIRES its own `--cycle-kind` from `red-green | verify |
  fix`: the Nth kind is the Nth cycle's. A kind count that does not match the
  cycle count, or a cycle left without one, is refused **before anything posts** —
  nothing partial is ever filed. The legacy comma-split `--cycles` form is refused
  for filing.
- **`--agent` is REQUIRED on every workflow verb, with no fallback:** the identity
  is declared or the verb fails, and an unregistered id is refused 409 by the
  server — it is never silently downgraded. The free-text `--orchestrator` label
  is retired; the registered `--agent` id IS the plan's orchestrator.
- **`plan-file … --release <label> --agent <id>`** also REGISTERS the CR in the queue
  in the same call (which makes `--wave` and `--title` required); omitted, the plan
  is filed and nothing is claimed on the roadmap.
- **Gate verb — `gate-run`, which replaces the legacy `gate-report`.**
  `gate-run --intent <goal> --agent <id>` STREAMS the no-mistakes pipeline. The
  intent tells the gate not to stop any server it did not start. The
  retired one-shot `gate-report` still answers but emits a `prefer-gate-run`
  discouragement warning (Crucible #1369). The steps a project never runs are
  declared in its `crucible.toml` as `[gate] skip` (a Model B project declares
  `skip = ["push", "pr", "ci"]`), and the gate applies that declaration when no `--skip`
  is given. The declaration exists because `push` would push the branch the gate runs on
  (a release branch's push fires the release rehearsal), `pr` would open a pull request,
  which a git-flow project that merges directly never has, and `ci` watches that pull
  request's checks, so a gate that ran it would block until `ci_timeout`. An explicit
  `--skip <steps>` replaces the declaration (forwarded VERBATIM to
  `no-mistakes axi run --skip`), and `--skip ""` skips nothing.
  `gate-run --intent <goal> --release <label> --agent <id>` names the release a gate gates
  (a gate naming one is exempt from pruning until that release records) — omit it unless the gate really gates a release.
- **`project-meta` — the project's metadata map.** A read, `project-meta` alone,
  takes no `--agent`: it posts nothing. A write, `project-meta --set KEY=VALUE …
  --agent <id>` or `project-meta --unset KEY --agent <id>`, posts as a registered
  ORCHESTRATOR; an unregistered id is refused 409. A Model B project mirrors its
  root registry's keys there, all but `CRUCIBLE_PROJECT_KEY` and `MODELB_VERSION`, and re-runs the write
  whenever that registry changes (the project's Setup section carries the task).

## Queue verbs — the board holds the queue

The Crucible board holds the project's CR queue and its execution state; the spec files in
`docs/changes/` hold the CRs' content. These verbs are how a CR reaches the queue and how its
place in it changes.

- **Read verbs — `queue` and `next`, run without `--agent`:** they post nothing, so they need
  no registered caller. `queue` lists the CRs registered on the board.
- **`next` answers one decision — `NEXT`, `HOLD` or `DRAINED`:** the CR that is actionable
  now, a hold on what blocks it, or a drained queue. `--track <n>` is required once the
  project declares more than one track, and optional before that; `--release` and `--wave`
  narrow the answer.
- **Write verbs are the orchestrator's only** (Mainline in multi mode), and each posts under a
  registered `--agent` id like every other workflow verb:
  - `cr-plan --cr <id> --title <t> --release <label> --wave <w> --points <n> --agent <id>`
    records the CR's title, release, wave and story points.
  - `cr-depends --cr <id> --on <cr,cr> --agent <id>` declares what the CR depends on
    (`--on ""` declares that it depends on nothing).
  - `wave-sequence --release <label> --wave <w> --crs <cr,cr> --agent <id>` orders a wave;
    `--track <n>` on the same call assigns the wave's CRs to that lane.
  - `cr-supersede --cr <id> --by <successor> --agent <id>` moves a CR's work to its successor.
  - `cr-void --cr <id> --reason <why> --agent <id>` ends a CR whose work is not happening.
  - `release-propose --label <version> --target <date> --agent <id>` proposes a release with
    its target date; a revision retires its predecessor.
- **`cr-plan` never guesses:** without `--release` it lists the live release proposals, and
  without `--wave` the waves already planned, then exits 2 — declare both and run it again.
- **`cr-depends` and `wave-sequence` each replace the whole set**, never a delta: adding a CR
  to a wave re-sends the wave's full order, and changing one dependency re-sends every one.
- **`plan-file` with `--release` is the same registration as `cr-plan`**, made by the filing
  call itself (it then requires `--wave` and `--title`); the two are not rival filing paths.
  Without `--release` the plan is filed and nothing is claimed on the queue.
- **`queue-file` is retired from the workflow and is never run:** it replaces the whole board
  queue from a Markdown file, wiping every CR the verbs above recorded.

## The 0.3.0 verb surface — on all five clients

Crucible 0.3.0 put these verbs and flags on all five clients: `history`, `landings`,
`project-meta`, `cycle-skip` and `gate-respond`, story points on `cr-plan`, the `queue` field
selection and full view, and a cycle and a release flag on the run verbs. Where a client's
`--help` differs, the exception is named below; read `<verb> --help` before using a flag this
skill does not show.

- **The run verbs** — `test`, the tier verbs (`unit`, `module`, `integration`, `e2e`, `bdd`),
  `regression` and `pre-merge-gate` — take `--cycle` and `--release <label>`; not
  `auto-ingest`. `test --cycle <id> --agent <id>` binds the run's agent to an active cycle
  when it did not register bound.
- **`regression --release <label> --agent <id>`** files the run as release verification under
  a release the roadmap declares, instead of a cycle; `--release` is never given beside
  `--cycle`.
- **`history`** lists past releases: a release appears once it has shipped or has a completed
  CR, so planned releases are read with `queue --fields release,seq,points,dependsOn`.
- **`queue --full`** shows every column, including `warning`.
- **`status`** shows the work in flight (status contract 3.0.0: the open plans, `count`,
  `filed` and `lastClosedCr`).
- **`landings`** lists each closed CR's merge commit.
- **Story points:** `cr-plan --cr <id> --title <t> --release <label> --wave <w> --points <n> --agent <id>`
  takes a story-point score on the scale 1, 2, 3, 5, 8, 13.
- **Re-sending a CR's current title, release and wave** with `--points` changes only its points.
- **`cycle-add`:** a `fix` append, `cycle-add <label> --cr <id> --kind fix --agent <id>`, needs
  nothing more. An insert,
  `cycle-add <label> --cr <id> --before <cycle id> --reason <why> --cause spec-design --spec-ref <ref> --agent <id>`,
  or any other kind, is a recorded plan change, and needs `--reason`, `--cause` (`spec-design`
  or `gap-analysis`) and `--spec-ref`.
- **Skipping a cycle:**
  `cycle-skip <cycle id> --reason <why> --cause gap-analysis --spec-ref <ref> --agent <id>`
  takes the same three flags; a skipped cycle is recorded as a failure.
- **`gate-run`** gives each run its own board identity, `<caller>·gate·<run>`, removed when the
  run ends; the decision stays the caller's (Crucible #1432).
- **`gate-respond`** answers a held step with
  `gate-respond --action approve|fix|skip --agent <id>`; a decision the tool accepted is
  recorded even when the wait elapses. It has no `--release`.
- **After a wait that elapsed while a step was still running,** check `status` and reattach
  with `gate-run --intent <goal> --agent <id>` (Crucible #1432).
- **A gate run stuck in `review`** is the exception to that reattach rule. When its step log
  (`~/.no-mistakes/logs/<run>/review.log`) says "pi missing output tool", the global policy
  refused the `no_mistakes_output` call. Cancel the run with `no-mistakes axi abort` (never the
  Crucible client's `abort`, which aborts the open CR plan), apply the `no-mistakes-output`
  remedy (allow `no_mistakes_output` in the global policy) and start a new run, rather than
  reattaching (SoL-Pi #1597).
- **Client output goes to a file:** a client run's output, both streams, goes to a file under
  `/tmp` through a redirect; `--log <path>`, where the verb takes it, keeps a runner log beside it
  and does not take the output off the console; the client's envelope, in the file or on stdout,
  is read whole, never filtered.
- **Where `--log` is absent:** `regression` on the rust client, and `pre-merge-gate` on the
  arduino, mvn and rust clients — redirect their output to a file instead.

## The 0.5.0 verbs — on all five clients

Crucible 0.5.0 added these to every client; read `<verb> --help` for the flags.

- **`lint --agent <id>`** runs the linter the project's `crucible.toml` `[lint]` table declares
  and files the result (without `--agent` it runs and posts nothing). The gate runs the same
  table as its `lint` stage, after the check stage; a project that declares no `[lint]` table
  has the stage skipped with a `lint-not-declared` warning.
- **`regression` measures coverage only with `--coverage`:** without it the whole suite runs
  coverage-free and no coverage is measured or filed. The python client's coverage source,
  named by no flag, is the project's coverage config (`[tool.coverage.run]`), and the client
  erases stale coverage data itself before a coverage run.
- **`runs --cycle <id>`** (or `runs --release <label>`) lists a cycle's or a release's stored
  runs; **`run <event-id>`** shows one of them, by the `event` column `runs` lists.
- **`pre-merge-gate --suites <targets>`** scopes a gate to the named declared suites (comma
  separated, no spaces), after its first step; the outcome is recorded as a scoped gate.
- **`release-notes --release <label>`** drafts that release's notes section from the board.
- **`pre-merge-gate --scope`** scopes a gate by the project's `[gate.scope]` map: only the
  declared suites the change's paths select run, each on its own and without coverage, and the
  envelope states the answer as `scopeSelection`. Without `--scope` the gate runs in full and,
  when the project declares the map, states what it would select as `wouldScope`. `--scope` is
  refused beside `--suites` or `--release`.
- **`--hermetic`** on the run verbs and the gate runs the tests inside an unprivileged user and
  network namespace (loopback only, all capabilities dropped), with an empty `HOME`.
- **A gate whose only run fails answers `ok: false`**, with a `gate-suite-failed` warning, or
  `gate-suite-unreported` for a run filed with no counts; the gate's exit code is unchanged.
- **A tier verb runs only what the project declares for it.** A tier the stack cannot run
  without a declaration it lacks is refused with `tier-run-undeclared`, and a tier run that
  selects no test is refused with `tier-selection-empty`. What each tier verb runs on each
  stack is in that stack's reference and bundle.
- **`plan-file` for a second CR on a lane** that already holds an open plan is refused with
  HTTP 409, `code: in-flight`; the envelope names the holding plan as `openCr` and
  `openPlanId`.

## Envelope — TOON-AXI on stdout (shipped fleet-wide)

The client contract shipped via Crucible **CR-CRU-030**: every client verb
emits exactly one TOON envelope on stdout — `{axi:{verb, ok, …result fields…,
context, warnings[]}}` — through the shared `_crucible_axi.py`. The human
line AND the test output go to stderr; `warnings[]` is always present (empty
when clean); `pre-merge-gate` STREAMS its progress. Parse stdout as the
machine channel. The board answers the clients in compact TOON, with `help`
hints naming the next step: that is what the clients receive, and the envelope
carries it to you.

- **The envelope is read whole, every time** — its `warnings[]`, `help[]` and `error` carry
  what you need next. The client's output is never grepped, headed, tailed, otherwise filtered or
  narrowed with `jq`, and never summarised by pattern. The rule binds every agent, orchestrators
  included.
- **Its output is never redirected away:** neither its stdout nor its stderr goes to `/dev/null`.
- **Every AXI command runs uncompressed:** through the project's compressed shell in its raw
  mode, as the agent definition or the project's `AGENTS.md` names it, so no compression step
  cuts or reshapes its envelope.
- **A run the harness truncates names the file that holds its full output.** This is the
  fallback for a run that was not redirected. The envelope is near the end of the output, and its
  first line is the **last** line that begins `axi:` (under a JSON output format the envelope is
  one JSON line). When the output shown does not reach back to the envelope's first line, that
  file is read in windows, by line offset and limit, until the envelope has been read whole. It is
  never filtered to fit.
- **A long run redirects both its streams to a file under `/tmp`, outside the tree, so the
  envelope is read whole:** that file is read with the harness's plain file read from the
  envelope's first line to its end; a search that only locates that line's number is allowed, and
  the envelope itself is never searched or filtered (PRD D5, ruled 2026-10-29).
- **The runner log a client writes with `--log` is not an envelope:** searching it for a failure
  stays allowed. `--log` keeps that runner log beside the run, and does not take the run's output
  off the console.

## Who runs what (roles — the boundary the output can't tell you)

- **RED / GREEN / FIX agents** — run ONLY their own tests, as the sub-agent
  procedure's § Test scope defines them, with the stack's narrowest selection
  (FIX: per finding), FOREGROUND (400000 ms timeout); never a whole tier, suite
  or build unit, never with coverage, never run in the background. RED ingests the failing run (a compile
  failure IS a RED); GREEN ingests the passing run.
- **VERIFY agent** — registers + REVIEWS (ACs, wiring, coverage adequacy,
  quality). In branch verification it runs the feature's tests, as the
  sub-agent procedure's § Test scope defines them, never the regression.
  - Its spec pre-review (design phase, before `plan-file`) is also a VERIFY-agent
    duty when the CR meets a trigger (`gap-analysis` Rule 21), with no runs and no ingest: it registers `report`, reads, reports
    findings, unregisters.
- **Chore agent** — a `report` actor bound to no cycle, under its
  `chore-<YYYYMMDD>-<slug>-<ROLE>` id: registers, runs its tests through the
  client, which ingests them under that id, and unregisters last.
- **ORCHESTRATOR** — runs the pre-merge gate itself: `regression` (with
  coverage) PLUS the e2e suite, under its OWN identity, in the plan's last cycle,
  bound with `--cycle` — then the user-gated merge. (sub-agent procedure —
  `~/.agents/skills/model-b/references/sub-agent-procedure.md` — TDD step 6:
  the full suite is orchestrator-owned.)
- **The ORCHESTRATOR's own runs** — a baseline, the pre-merge gate's
  empty-`HOME` run, a run under another interpreter through the client's
  `--python` — go through the client like every other run; never a test
  runner invoked directly.
