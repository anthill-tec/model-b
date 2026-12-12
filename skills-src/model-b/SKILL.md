---
name: model-b
description: Model B workflow model — the canonical home. Load for orchestration roles (mainline/track/solo), waves, the CR queue (held on the Crucible board), cycle plans, and the universal sub-agent procedure. Use for model b, orchestration, mainline, track, solo, wave, CR queue, sub-agent procedure.
---

# Model B — the canonical workflow model

## 1. The model in one sentence + Crucible

> **Model B is a flow of ACTIONS triggered by ACTORS with specific ROLES.**

Ontology (LOCKED): Model B's `docs/research/DN-model-b-language.md` (a frozen import) — cite it, never fork it. Summary (≤10 lines):

- Multi-track (parallel) and single-track (sequential) execution differ ONLY in which actor roles are present and how actions are scheduled — the model itself is uniform.
- Crucible is the TRACKING system fronting this workflow: it tracks the actors and their actions without ever being an actor in it.
- Every level is an agent to Crucible (registers, heartbeats, carries a runtime, tombstones).
- Workflow-state env vars are `WORKFLOW_*`; the `CRUCIBLE_*` prefix is reserved for the tool's own configuration — Crucible never lends its name to workflow concepts.
- A solo project and a five-track project are the same schema with different actors present; every degradation is graceful (planless = inferred pairing; `track` absent = implicit solo lane).

## 2. Role hierarchy + labels

| Role | Scope | Authority |
|---|---|---|
| **MAINLINE ORCHESTRATOR** (solo alias: **vidushi**) | whole project workflow | spawns track orchestrators; allocates CRs to lanes from the depends-on graph; launches waves; files plans (solo); wave-boundary gates |
| **ORCHESTRATOR** (track) | one lane's CR queue | files/drives the cycle plan; activates + confirms cycles; closes the CR on merge; verifies agents deliver accurately |
| **RED / GREEN / VERIFY / FIX** (phase agents) | one phase of one cycle | execute and report: test runs, compile failures, heartbeats, register/unregister |
| **Spec pre-review** (a VERIFY agent, design phase) | one drafted spec, before approval, when a trigger applies (`gap-analysis` Rule 21) | reviews and reports findings — a `report` actor on the board, outside any cycle; no runs, no ingest |
| **Chore agent** (a red or verify agent under a chore brief) | one chore on develop, outside any CR | a `report` actor with no cycle, id `chore-<YYYYMMDD>-<slug>-<ROLE>`; runs its tests through the client, which ingests them |

**The orchestrator's id is the project's `$WORKFLOW_ORCHESTRATOR`** (naming registry, no other renderings may be minted):

- Solo (single-orchestrator, the default) and the multi-track mainline: the value the project's `.env` holds.
- Each track orchestrator: the value its launch sets, `track<N>-<PROJECT_TOKEN>`.
- **Id ≠ wire value.** The `WORKFLOW_ROLE` wire value stays per the ontology: `track-<n>`, ABSENT in solo.

## 3. Containment chain + execution vocabulary

```text
Project → Mainline → [Track 1..N] → CR → Cycle → runs
```

- **Cycle** — one step in a CR's execution. Kinds `red-green | verify | fix` — ALL under identical rules. A cycle's span completes ONLY when the orchestrator confirms (`done`) — a passing run alone never closes anything.
- **CR** — groups cycles; always executed within a track (implicit solo lane when no tracks). **Closes on feature merge.**
- **Track** — a numbered lane; transient within a wave; wire `track-<n>`.
- **Wave** — a grouping of CRs marking an execution boundary: redesign point (solo) / sync boundary (multi) — all lanes pause when their queues complete; the next wave launches after design review. **Setup tasks and releases are NOT waves.**
- **Plan** — the DECLARED workflow filed with Crucible (server-assigned cycle ids). **Gate** — a no-mistakes pipeline run at a wave boundary, ingested as evidence. **Milestone** — lightweight workflow event (workspace timeline only). **Run** — a test/compile event by a phase agent, linked to its cycle via context.

## 4. Universal conventions (PRD §D3 — every project instantiates these)

1. **Naming registry + static init:** one canonical token + one acronym per project; derived forms are fixed — CR ids `CR-<ACRONYM>-NNN`, Crucible agentId the project's `$WORKFLOW_ORCHESTRATOR` for an orchestrator and `CR-<ACRONYM>-NNN-<cycle id>-<ROLE>` for a TDD-role agent (e.g. `CR-MDB-059-237-RED`; ONE identity per session; the role is declared with `--role`, and the role suffix in a TDD id is a readability habit, never parsed), Sandesh `<Project>` / `Mainline - <Project>`, repo dir kebab-case. Declared ONCE in `.env` at the project root: `PROJECT_NAME`, `PROJECT_TOKEN`, `PROJECT_ACRONYM`, `ORCHESTRATION_MODE` (the orchestration mode, `solo` or `multi:<N>`, asked by `init --mode`), `WORKFLOW_ORCHESTRATOR` (the orchestrator's id, mode-aware, derived from `ORCHESTRATION_MODE` and `PROJECT_TOKEN`; a Track overrides it at launch), `REPO_OWNER` (remote owner, read by wave-boundary gates), `PROJECT_STACKS` (the project's stacks, read by `modelb-axi agents`), `RELEASE_TARGETS` (the project's release targets, read by `modelb-axi release-workflow`), `PROJECT_VISIBILITY` (`public` or `private`, the repository's visibility, which the release workflow is rendered by; set by `--visibility`, else read from GitHub, else `private`), `CRUCIBLE_PROJECT_KEY` (captured at Crucible registration), `SANDESH_PROJECT` (the Sandesh project id, derived from `PROJECT_NAME` with every character outside letters, digits and `_` removed, and starting with a letter — Sandesh's rule `[A-Za-z][A-Za-z0-9_]*` — unless `init --sandesh-project` sets it), `KNOWLEDGE_CATEGORY` (every project carries it: the knowledge-store category of the project's execution knowledge, derived as `<PROJECT_TOKEN>-workflow` unless `init --knowledge-category` sets it), `SANDESH_ADDRESS` (the Mainline Sandesh address, derived as `Mainline - <SANDESH_PROJECT>`; `init` writes an `.envrc` beside each `.env` so direnv exports it, and a Track overrides it at launch), `PRODUCTION_BRANCH` (the root `.env`'s production branch, the one the release workflow releases from: git flow's `gitflow.branch.master`, else `main` when a `main` branch exists and `master` does not, else `master`; written by `modelb-axi init` and added by `modelb-axi migrate`), `MODELB_VERSION` (the root `.env`'s record of the Model B version that last rendered the clone, written by `modelb-axi init` and `modelb-axi migrate`, and never mirrored to the board). The registry is schema-driven (PRD §D3.1) — its instantiation path is the scaffold: `modelb-axi init` generates `.env` from Model B's project-settings schema, correct-by-construction; `.env.local` is the gitignored overlay for local-only values and carries no registry key; clients, wrappers, and orchestrators READ the registry from there instead of re-deriving it. **Monorepos:** each sub-project carries its own qualifying `.env` at its sub-project root; tools resolve the nearest sub-project dir, never the repo root's registry on a sub-project's behalf.
2. **Queue idiom:** the Crucible board holds the queue and the execution state: each CR's title, release, wave, dependencies and order (`cr-plan`, `cr-depends`, `wave-sequence`), its plan, cycles, milestones and close-out. The specs live in `docs/changes/`, one file per CR. Live status is DERIVED on the board, never hand-maintained in a file.
3. **Plan/cycle idiom:** full plan filed at CR start — `plan-file --cr <id> --title <t> --cycle "<label>" --cycle-kind red-green --cycle "<label>" --cycle-kind verify --wave <n> --agent <registered-id>`; `--cycle` repeats once per cycle and each one carries its own `--cycle-kind` (`red-green|verify|fix`), the registered `--agent` id IS the plan's orchestrator (the free-text label flag is retired); server-assigned cycle ids only; cycle labels `<label> (§S…)`; a cycle closes only on orchestrator confirm; every ingest carries `WORKFLOW_*` context.
4. **Docs model:** `docs/changes/` + `docs/research/` everywhere; no ad-hoc folders (`plans/` etc.).
5. **Releases:** a wave is never a release, and a release is not a CR. A release is a boundary event: the wave carrying it drains its queue on the board, a human approves starting it, it is executed per the `git-workflow` skill, and only then recorded. Work a release genuinely needs is an ordinary CR in the wave. Every release carries a test-hygiene CR, sequenced last in its final wave: while it is open the wave has not drained, so the release does not start.

## 5. Role routing

Load the reference for YOUR role (references/, this skill dir):

- Every orchestrator: `references/orchestration-common.md` (incl. the MODE-MAP).
- Mainline (or solo vidushi): + `references/orchestration-mainline.md`.
- Track worker: + `references/orchestration-track.md`.
- Mainline↔Track messaging: `references/sandesh.md`.
- Dispatched sub-agents (RED/GREEN/VERIFY/FIX): `references/sub-agent-procedure.md`.

## 6. Electronics stack

Electronics (anthill-forge / hw tooling / electronics agents+skills) is EXCLUDED from Model B — under revision; revisit when that revision lands.

## 7. Operating rules (every role)

- **The Crucible board is the task list.** The cycle plan is filed complete in Crucible at feature start; no separate todo list is kept — resume from the board.
- **Confirm destructive operations** before executing them; delegate super-user operations to the user.
- **Do exactly what is asked** — parse instructions literally; take the complete fix, never the path of least resistance, and leave no legacy shadow or duplicate helper behind.
- **Never read another project's working tree without the user's permission** — cross-project input comes through Sandesh messages, published artefacts (packages, installed clients, deployed skills) and this repository.
- **Report in plain words** — a failure is stated as one, never softened into a euphemism. Keep reports concise, and never restate board state (cycle tables, progress) the user can already see.
- **Never pipe user feedback, poll output or AXI output through head, tail or grep** — read it whole: an AXI envelope is never piped, filtered or redirected away.
- **Never kill a user-visible process** — describe what and why, and let the user kill it.
- **Edit files with the harness's file-edit capability or ast-grep, never `sed`**; if a bulk text edit seems to need `sed`, surface it first.
- **Prefer the project's cached reads and compressed shell** (and its ranked search and tree), where its `AGENTS.md` names them, over the harness's native equivalents — except that an AXI command runs uncompressed, in the shell's raw mode.
