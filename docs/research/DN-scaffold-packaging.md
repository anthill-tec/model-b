# DN — Model B packaging, installation & setup (`modelb-axi`)

> **Frozen as history, 2026-12-19.** Model B's purpose, goals and rules are in [`docs/architecture.md`](../architecture.md), and its words in [`docs/dictionary.md`](../dictionary.md). This document takes no further amendments; a new ruling is dated in the architecture document's History, and a new design gets a design note.

**Status:** ACTIVE (design record for CR-MDB-014 → CR-MDB-013)
**Scope (per PRD §D10):** release → install → setup — packaging form, install channel, version/update flow, relation to the legacy chezmoi-managed user space.
**Settled by user (lavish review 2026-07-22);** Q5 upgrade story proposed here for ratification.

## 1. Decisions (user-settled)

| # | Decision |
|---|---|
| T | **Technology:** Python package installed via **uv/pipx** — `uv tool install modelb-axi` → isolated venv + globally exported bin. Model proven by Sandesh (`sandesh-relay` uv tool). npx REJECTED (no global CLI export; tooling incl. generators is Python). |
| U | **UX:** ONE adaptive **TUI** CLI (à la the Vercel skill installer). On launch it DETECTS ecosystem state: not set up ⇒ INSTALLER flow; set up ⇒ SCAFFOLD-GENERATOR flow (013). Sensible defaults throughout; the scaffold subsystem runs off this TUI. |
| D | **Dependency orchestration:** installer pre-flight checks ALL dependant tooling — `uv` itself, Sandesh, Crucible — and proactively installs what is missing via each provider's OWN install method. Model B never mirrors provider assets. |
| C | **Config home:** `$MODELB_HOME`, Linux user-home (XDG) conventions per uv/pipx userspace defaults. |
| H | **Initial harness roster:** Claude Code, Hermes, pi (pi.dev), OpenCode. Per-harness support is a FEATURE; additional harnesses are future work. |
| S | **Sequencing:** 014 before 013 — the scaffold flow runs off the installed base. |
| K | **Skills:** deploy ONCE user-scope by the installer; scaffold only references (skill-freeze gating). |
| R | **Repo-local authoring (D9 amended):** all deployable artifacts are authored in this repo; **no CR writes `~/.claude`** — the installer is the ONLY deployment channel. |

## 2. Package shape

- `pyproject.toml` at repo root: package `modelb-axi` (module `modelb_axi/`), console script `modelb-axi`. Installable with `uv tool install .` (dev) — PyPI publication is a later, separate decision; the v1 channel is path/git install.
- **Package assets** (shipped as package data): skill bundles (`skills-src/*` — Vercel-standard layout), memory templates (`skills-src/memory-templates/`), generator (`generator/templates|stacks|build.py`), Model B scripts (`worktree-flow.py`, wrapper template), hook scripts + neutral schema (015 seam), `contracts/`.
- **Generator retarget (deferred from 011):** `build.py` emits into package/repo assets; the chezmoi-source output target is removed.
- **Skill-source imports:** Model B-owned skills still living only in the deployed user space (`model-b`, `cr-authoring`, `git-workflow`, `chezmoi`, `bootstrap`, `shutdown`) are imported into `skills-src/` as assets — a READ-ONLY copy from the deployed state (reading `~/.claude` is allowed; writing never).

## 3. Config seam — `$MODELB_HOME/install.toml`

`$MODELB_HOME` defaults to `${XDG_DATA_HOME:-~/.local/share}/modelb`. Schema (v1):

```toml
[install]
version = "0.1.0"          # package version that performed the deploy
harnesses = ["claude-code", "hermes", "pi", "opencode"]
asset_root = "…"            # resolved package-data root at deploy time

[deps]                      # provider presence recorded at pre-flight
uv = "…"
sandesh = "sandesh-relay/x.y.z (uv tool)"
crucible = "…"              # their installer's report, or "absent"

[files]                     # managed-file manifest: every deployed path + hash
```

Scaffold (013) READS this file via `$MODELB_HOME` → package data → repo fallback; `--harnesses` is a dev-only override; nothing re-asks harnesses per project.

## 4. Flows

TUI form: interactive prompt sequence in the Vercel-skill-installer style (v1: `rich`-based prompts with detected defaults; full-screen TUI not required), every prompt skippable via flags.

**Installer flow** (no `install.toml` found): TUI → (1) dependency pre-flight — `uv` present? Sandesh installed (`uv tool list` / `sandesh` bin)? Crucible installed? Missing ⇒ propose + install via the provider's own method (Sandesh: `uv tool install sandesh-relay`; Crucible: invoke THEIR installer CLI when shipped — until then WARN with instructions, never hand-deploy their assets); (2) harness targeting — probe roster binaries, propose, user confirms (non-interactive flags for CI); (3) deploy — manifest-driven copy of package assets into each selected harness's user-local locations; (4) write `install.toml`. Re-run = upgrade (below).

**Scaffold flow** (`install.toml` present): the TUI adapts and operates as the project scaffold generator — CR-MDB-013's charter, out of 014's scope.

## 5. Upgrade story (Q5 — proposal)

`uv tool upgrade modelb-axi` upgrades the CLI; re-running it re-enters the installer flow **idempotently**: files in the `[files]` manifest are overwritten from package assets (hash-checked; user-modified managed files are listed and confirmed before overwrite — no silent clobber, no three-way merge in v1); files outside the manifest are never touched; the manifest also enables clean uninstall. Scaffolded projects are never touched by upgrades.

## 6. Legacy chezmoi space

At first deploy, paths that chezmoi currently manages become installer-managed: the installer deploys its copy, records it in the manifest, and PRINTS the list of now-superseded chezmoi source paths for the user to retire deliberately (`chezmoi forget`/`destroy` — user-driven, never automatic). The 6 stale `~/.claude/scripts/*crucible*` copies and the 23 agent/hook/memory referencers repoint at deployment time (agents regenerate from package assets; hooks land via 015).

## 7. Testing rule (binds all 014/013 cycles)

Installer/scaffold tests deploy ONLY into throwaway sandbox roots (tmp dirs via env override — `$MODELB_HOME` + per-harness target overrides). The live `~/.claude` is read-only forever in CR work.

## 8. Capability contract and stack selection (2026-09-22 — implements PRD D11)

§4's installer flow checks three PATH binaries (`uv`, `sandesh`, `crucible`) and stops there.
Measurement in wave 2 showed that leaves the installation's most consequential dependencies
unchecked, and the failure is silent: deploying is only writing files, so a harness that cannot
execute the assets accepts every one of them and reports success.

**The pre-flight becomes tier-aware.** Same policy vocabulary as §4 (FAIL / install-on-confirm /
WARN), three new things to say:

| Tier | Probed how | Absence costs |
|---|---|---|
| Harness capabilities (Pi extensions) | the resolved harness config — a package must be in `settings.json` `packages[]`, not merely present on disk | the whole installation is inert |
| Model B's own tools (Sandesh, Crucible clients + server, bundled scripts) | PATH + known install roots | one named capability |
| Per-stack toolchains | `command -v` of the SELECTED stacks only | one stack's agents cannot test |

**Presence is not capability.** The probe reads what the harness will actually load. The
cautionary case is real: `@pi-archimedes/` exists on this machine as an EMPTY directory, absent
from `packages[]`, and was nonetheless named as the dispatch provider in a shipped ruling. A
directory check would have called that healthy.

**Stack selection enters the installer.** `init` has `--stacks`; the installer did not, and
`deploy.py` was stack-blind. The installer gains the same flag with the same vocabulary,
defaulting to all stacks. Selection decides **what is deployed** (a stack's agent definitions and
its `crucible-report-*` bundle; stack-neutral assets always deploy) and **what is probed** — which
is where the cost saving lives. It persists in `install.toml`, so widening later is a re-run, not
a reinstall.

**Probe cost is a design constraint, not an afterthought.** Resolution, not execution: measured,
`command -v` across five toolchains costs ~1 ms while a single `mvn -version` costs ~227 ms
because it spawns a JVM. Version checks run only where a minimum version is genuinely required.

**Remediation keeps §4's boundary.** Model B installs nothing on the user's behalf beyond what
§4 already allowed (Sandesh via `uv`, on confirm). For a missing SDK it names the provider's own
installer and offers to run that, on explicit confirmation; declining is a first-class outcome
that records `absent` and continues. Model B never installs a language toolchain silently, and
never edits the harness config without saying so.

## 9. The install experience is documented for USERS, not just specified

Everything above is a contributor-facing specification. The person running `modelb-axi` on a
fresh machine needs a different document: what to install first, what the stack choice means,
what each pre-flight verdict is telling them, and what to do about a WARN. That guide is a
deliverable of CR-MDB-036 (§S9), not an afterthought — a feature whose whole purpose is to stop
silent failure fails its purpose if its own diagnostics need a spec to interpret.

The guide is authored ONCE and every publishing surface derives from it: the GitHub release
notes, the Pi package README (CR-MDB-029), and the repo README. Four hand-maintained copies of
install instructions is four drifts waiting, and the copy a user follows after it stopped being
true is the expensive one. Extraction is mechanical and gated.

**Reviewing the documentation is a RELEASE step, not a CR gate** (user ruling 2026-09-22) — the
same boundary-event reasoning that keeps the release itself out of the queue. The CR makes the
guide exist and keeps the copies mechanically identical; the release decides whether the doc set
still tells the truth.

## 10. `init` takes new projects; `migrate` brings existing ones in (2026-10-03 — implements PRD D10, amended)

**The measurement.** Run on a repository that already held a hand-written `AGENTS.md` and a `.env`
with an extra key (a `/tmp` sandbox, 2026-10-03), `init` exited 0, replaced both files — the
hand-written rules and the extra key were lost — and committed, with no warning. The ownership rules
(managed markers) protect only the files `init` renders with a marker: the agent definitions, the
hook wiring and the permission policy. Model B itself had to be brought up to the scaffold by hand
(its `docs/memory/INDEX.md` and `KNOWLEDGE_CATEGORY`, 2026-10-03), and every project that predates
the generated setup is in the same position.

**The rulings (user, 2026-10-03):**
1. **`init` is for new projects and refuses on collision.** Before any write, `init` refuses a target
   where any file it would write already exists, and names `migrate` in the refusal. A target holding
   only files `init` does not write — a fresh repository with `.git`, a README or a LICENSE — is
   still accepted. (CR-MDB-050.)
2. **`migrate` brings an existing project in, adding and never replacing.** It inventories the project
   against the schema and the scaffolded files; appends only the missing registry keys; adds the
   sections `init` renders to the existing `AGENTS.md` without touching hand-written text; seeds
   `docs/memory/` where absent; renders the agents, hooks and permission policy under the ownership
   rules; and lists what it cannot move — `~/.claude` notes and `ORCHESTRATOR-` notes, README queue
   rows to file on the board (never `queue-file`), Claude-era hook wiring. Model B never writes
   `~/.claude`. (CR-MDB-055.)
3. **`migrate` takes `init`'s flags and its write mode.** The identity and shape flags (`--name`,
   `--token`, `--acronym`, `--owner`, `--sandesh-project`, `--knowledge-category`, `--mode`,
   `--repo-shape`, `--stacks`) supply only values the project does not already record — a value the
   project records wins. `--dry-run` prints the plan and writes nothing, as for `init`; `--no-commit`,
   `--yes`, `--force-managed` and `--modelb-home` behave as they do for `init`.
4. **The project is the current directory, `--target DIR` overrides it** — for `init`, `migrate` and
   `agents` alike. A verb run from inside the project folder needs no location flag; one run from
   anywhere else passes `--target`. (Today `init` requires `--target` and `agents` takes none; the
   CR that ships `migrate` aligns all three.)

Model B is `migrate`'s first project: the additions it received by hand are the acceptance check.

**`migrate` also keeps a governed project current (user rulings, 2026-10-19).** A project Model B
already governs had no way to catch up with a newer Model B as a whole: `agents` re-renders the agent
definitions and the permission policy, `release-workflow` the release workflow, and nothing re-renders
the hook wiring after `init`. One verb now does both jobs:
5. **`migrate` on a governed project brings it up to the installed Model B.** A project whose `.env`
   holds the registry is governed. On it, `migrate` re-renders everything Model B owns at the installed
   version — the agent definitions and the permission policy, the hook wiring, the release workflow,
   and every later Model B-owned artifact (the dependency-services scripts of DN-multi-harness §D25
   join the list) — under the ownership rules: a marked file is Model B's, a hand-modified one is
   skipped unless `--force-managed`, an unmarked one is never written. `--dry-run` prints the plan. It
   reports each file changed, skipped or left. There is no separate `update` verb; `agents` and
   `release-workflow` stay as single-artifact verbs. Release 1.0.0 (CR-MDB-082); the adoption half of
   ruling 2, for a project Model B does not yet govern, stays in CR-MDB-055.
6. **A project records the Model B version that last rendered it,** in its registry. `migrate` reports
   the move from that version to the installed one and records the new one; `bootstrap` says when the
   installed Model B is newer than the project's recorded version and names `migrate`. (Ruling 9 makes this
   "differs".)

**`migrate` on a governed project, scoped (user rulings, 2026-12-09, at CR-MDB-082's gap analysis):**
7. **Release 1.0.0's `migrate` re-renders the files Model B owns, not the prose it scaffolded.** The
   `AGENTS.md` Setup section, the capability contract with its skill-freeze refresh, and `crucible.toml`'s
   generated comment move to CR-MDB-055 (release 1.1.0), and projects keep that prose until then. The
   per-project skill bundles stay with `migrate`, which runs `agents`' renders. (CR-MDB-082 is 13 points.)
8. **`migrate` owns the hook wiring.** Every hook file carries a first-line ownership marker, `init`'s too. A
   file with Model B's earlier generated header is Model B's: `migrate` rewrites it and reports it `adopted`.
   A Model B hook the project's stacks and mode no longer select is removed; a project's own file never is.
   A hand-modified marked file is skipped unless `--force-managed`.
9. **The version is `MODELB_VERSION`, in the root `.env`,** a derived row `init` and `migrate` write. The
   `.env` is gitignored, so the record is per clone, and a missing key reads as behind. `bootstrap` names
   `migrate` when the installed version differs from the recorded one, or none is recorded: versions are
   compared for equality, never ordered.
10. **What `migrate` does not do.** Only `migrate` takes `--target` (ruling 4 is not delivered for `init`,
    `agents` or `release-workflow`). It derives no missing registry key except the two it owns, never
    recreates `.env` from the board, and refuses a directory with no `.env`, naming `init` and recreation by
    hand. It makes no SoL-Pi call (CR-MDB-098).
11. **`migrate` stays offline.** After renaming `ORCHESTRATOR_LABEL` to `WORKFLOW_ORCHESTRATOR` it prints the
    two `project-meta` commands (`--set` of the new key, `--unset` of the old), and `bootstrap` runs them after
    it registers, when the board still holds the old key.
12. **The orchestration mode is inferred, and `migrate` never commits.** A `vidushi-` orchestrator prefix
    means solo and `Mainline-` multi; the compiled hooks are a secondary signal. An interactive run confirms
    the inference; under `--yes` a clear one is written and reported and an unclear one is refused unless
    `--mode` is given.

**`migrate` on a governed project, refined (user rulings, 2026-12-09, at CR-MDB-082's spec pre-review):**
13. **`MODELB_VERSION` never reaches the board.** It is a fact of one clone, so it is never mirrored to the
    project's board metadata: `init`'s Setup task mirrors the root `.env`'s keys except `CRUCIBLE_PROJECT_KEY` and
    `MODELB_VERSION`.
14. **A multi inference is never written without its count.** Nothing records the `<N>` of `multi:<N>`, so a
    `Mainline-` project is not a clear inference: under `--yes` it is refused unless `--mode multi:<N>` is given, an
    interactive run asks for N, and no path writes a guessed count. Only a `solo` inference is clear.
