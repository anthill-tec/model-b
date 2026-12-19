# DN — The multi-harness deploy model: one neutral source, per-harness targets

> **Frozen as history, 2026-12-19.** Model B's purpose, goals and rules are in [`docs/architecture.md`](../architecture.md), and its words in [`docs/dictionary.md`](../dictionary.md). This document takes no further amendments; a new ruling is dated in the architecture document's History, and a new design gets a design note.

**Status:** ADOPTED (user-ruled 2026-09-18; §D16 added 2026-09-21)
**Drives:** CR-MDB-025 (Pi agent definitions), CR-MDB-020 (client-path anchoring), CR-MDB-018 (discovery
capture), CR-MDB-014 (universal installer — the flow this extends), CR-MDB-019 (hook runtime)
**Supersedes in part:** CR-MDB-025's claim that "skills already work on OMP — no work required"
(user correction 2026-09-18; see §D2)
**Measurement date:** 2026-09-18, this workstation, all figures measured not recalled

> **Reading order (added 2026-09-21).** The decisions below are a dated record and are kept in
> full so an overruled position is never re-derived. Rulings on 2026-09-18 (§D13, §D14) and
> 2026-09-21 (§D16; OMP not a target at all) supersede the earlier OMP/Claude-Code plan:
> **§D2, §D5, §D6, §D7, §D10, §D11, §D12 are SUPERSEDED in full; §D1 (byte-identity clause) and
> §D8 (OMP clause) in part.** Read §D13–§D16 first; the Consequences table below is current.
> Still binding unchanged: §D1 (neutral source + emitters), §D3, §D4, §D8 (except the OMP
> clause), §D9.

## Why this note exists

Model B ships three artifact families — skill bundles, generated agent definitions, tool
scripts — plus portable hooks, and it deploys them through one installer. Until now the deploy
model was implicit and assumed a single shared user-scope store. Two things broke that
assumption in the same session:

1. **OMP does not consume the shared store.** It has its own agent-definition format, its own
   skills location, and a plugin/extension-based hook subsystem in TypeScript — where Model B's
   hooks are python scripts.
2. **Agent definitions were never an installer asset class at all**, on ANY harness. Both
   `~/.claude/agents/` and `~/.omp/agent/agents/` hold hand-placed files today.

A deploy decision spanning five harnesses and four CRs does not belong inside one CR's scope,
which is why this is a DN and the CRs cite it.

## Measured topology

| Surface | Measured state (2026-09-18) |
|---|---|
| Harnesses present locally | **five** — `~/.claude`, `~/.omp/agent`, `~/.pi`, `~/.hermes`, `~/.config/opencode` |
| Shared store `~/.agents/` | `skills/` 21 bundles · `hooks/` 7 files · `.skill-lock.json` · **no `scripts/`** |
| `~/.claude/agents/` | 29 files — **0 symlinks, 29 real hand-placed files** (not installer-managed) |
| `~/.omp/agent/agents/` | 29 hand-modelled files |
| `~/.omp/agent/skills/` | exists, **0 entries** |
| `~/.omp/agent/managed-skills/` | exists, **0 entries** |
| `~/.omp/agent/hooks/` | **absent** — no Model B hook reaches OMP today |
| OMP deploy config | `~/.omp/agent/config.yml` — carries `modelRoles` (10 aliases) plus theme, browser, providers, astEdit, symbolPreset… i.e. the user's whole harness config |
| `install.toml` | `~/.local/share/modelb/install.toml`, version `0.1.0.dev0`, 41 managed files: 26 `agents/skills` + 7 `agents/hooks/scripts` + **0 `agents/scripts`** |

**The 29 definitions, by ownership** (identical roster on both harnesses):

| Set | Count | Owner |
|---|---|---|
| arduino/bun/python/quarkus × {red,green,verify,fix} | 16 | **Model B — generated** |
| rust × 4 | 4 | **Model B — generated** (CR-MDB-024) |
| vscode × 4 | 4 | **Model B — generated** as an editor overlay (§D4) |
| electronics × 4 | 4 | **NOT Model B** — PRD §D7 excludes them (anthill-forge dead) |
| `inbox-analyst` | 1 | **NOT Model B** — a personal assistant agent, not a stack |

So the installer will own **20 of 29** (24 once vscode lands) and must leave **5** strictly alone.

## Decisions

### D1 — One neutral agent-definition source, per-harness emitters
> *2026-09-21: the "Claude Code output must stay byte-identical" clause is RETIRED by §D14; with
> one target there is ONE emitter, `_emit_pi()` (§D16). The neutral-source principle stands.*

Agent definitions become an installer asset class with the same shape hooks already use: a
neutral declaration is authored once, and per-harness emitters render it into each harness's own
frontmatter contract. Claude Code and OMP are both emitters; neither is the source. **Claude Code
output must stay byte-identical** across this change — it is the only currently-working target,
so any diff there is a regression, not an improvement.

### D2 — OMP is served by its OWN copies, never by `~/.agents/`
> *SUPERSEDED 2026-09-21 — OMP is not a target. Pi reads the shared `~/.agents/` store natively
> (§D15.1, §D16); no per-harness copy exists.*
User ruling 2026-09-18: **OMP is the one harness that does not work with the shared `~/.agents`
set — it has its own agents and skills definitions.** Therefore OMP receives:

- agent definitions → `<agentDir>/agents/*.md`, OMP frontmatter
- skill bundles → `<agentDir>/skills/<name>/` as an **OMP-local copy**, installer-owned
- tool scripts → an **OMP-local copy**, not a reference into `~/.agents/scripts`
- hooks → TS/JS factories per §D5

This note records honestly that a measurement pointed the other way: this session's own skill
injections were stamped `[Skill directory: /home/antonyj/.agents/skills/<name>]` while both
OMP-local skill directories were empty, which is why CR-MDB-025 had recorded "skills already work
on OMP, no work required". That conclusion is WITHDRAWN by user ruling. Whatever resolution
produced those paths is treated as incidental and **must not be relied on**; the deploy model
gives OMP its own copies so correctness does not depend on it.

The other four harnesses (claude-code, pi, hermes, opencode) continue to consume the shared
`~/.agents/` store, wired the way each prefers — Claude via per-skill symlinks (19 measured).

### D3 — The installer owns ONLY what it generates, by name
Per-file ownership, recorded in the `install.toml` sha256 manifest, which already skips
hand-modified destinations rather than clobbering them. Consequences, stated so no implementer
"improves" on them:

- electronics × 4 and `inbox-analyst` are **never written and never deleted** on any harness.
- A file absent from the manifest is not Model B's, regardless of its name or location.
- "Clean up the agents directory" is not a licence to delete; removal is only ever of a file this
  installer itself previously wrote, and only when the manifest says so.

**One exception, by the user's ruling of 2026-12-07 (CR-MDB-120 §S3).** The installer removes the
frozen historical set from Pi's global agent directory: `<stack>-<role>-agent.md` for arduino, bun,
python, quarkus and rust × red, green, verify and fix, the 20 hand-made definitions no manifest
records. It acts only for the home target root or an explicit `PI_CODING_AGENT_DIR`, copies each
file into a per-run backup under `MODELB_HOME` first, and checks those names alone. The set is a
constant, never derived from the stacks, so no later stack's names and no other file
(`inbox-analyst` among them) are ever touched.

### D4 — VS Code is owned as an editor overlay, not a stack
> **SUPERSEDED (user ruling 2026-09-22, CR-MDB-024 §S3).** VS Code is an editor, not a stack —
> so there is no editor overlay either. The four `vscode-*` definitions are retired outright, not
> regenerated: a VS Code extension is TypeScript tested with vitest/mocha, which is the bun stack.
> The `crucible-report-vscode` bundle, its reference router and `vscode` as a selectable
> `--stacks` id are deleted with them. The text below is kept as the superseded record.

User ruling: VS Code is an **editor**, not a language stack. The four `vscode-*` definitions are
generated from the **bun/TypeScript** stack plus an editor-overlay layer (npm, vitest,
`@vscode/test-electron`). **No `generator/stacks/vscode.toml` is created** — that would re-assert
it as a stack. This closes the drift those four currently carry (the retired `--phase` flag and
`~/.claude` skill paths) by regenerating them rather than hand-patching.

### D5 — OMP hooks are plugin/extension modules in TypeScript, and the layout is load-bearing
> *SUPERSEDED 2026-09-21 — no OMP target. The Pi hook runtime is CR-MDB-030; the "silent
> ineffectiveness" failure mode named here remains the rule to design against.*
Measured from `omp://hooks.md` and `omp://extension-loading.md`:

- A hook module **default-exports a factory** `(pi: HookAPI) => void`, registering handlers via
  `pi.on("tool_call" | "tool_result" | "session_start" | …)`.
- Native discovery scans **only** `<agentDir>/hooks/pre/*.{ts,js}` and `…/hooks/post/*.{ts,js}`
  (project: `<cwd>/.omp/hooks/pre|post/`). **A factory placed directly in `hooks/` loads nothing
  and reports no error** — silent ineffectiveness, the failure mode to fear.
- Load order is: native extension modules → JS/TS hook factories → **installed plugin entries**
  (package `omp.extensions` / legacy `pi.extensions`) → explicitly configured paths. Dedupe is by
  absolute path, first-seen wins. A non-empty declared manifest array is **authoritative** and
  suppresses index/scan fallback.
- Only `.ts`/`.js` are auto-discovered; plugin manifest entries additionally accept `.mjs`/`.cjs`.
- **`fail_direction: closed` IS honourable**: a `tool_call` handler returning `{block: true}`
  stops execution, and a handler that THROWS makes the wrapper fail closed. So security-class
  hooks must NOT be refused for OMP (contrast: the opencode emitter's refusal rule).
- Extensions are **not sandboxed** — same process, one shared `EventBus`.

Model B's seven hooks are **python3 stdin/exit-code scripts** (`exit 0` allow, `exit 2` +
`{"decision":"block","reason":…}` block). They therefore cannot be dropped in as-is. The OMP
emitter writes a thin **TS factory per hook** into `hooks/pre|post/` that invokes the python
script (`pi.exec`), maps exit 2 + the block payload onto `{block: true, reason}`, and lets a
non-zero-other or a throw fail closed for security-class hooks. The python scripts stay the
single implementation; the factory is a per-harness adapter, exactly as the neutral hook schema
already intends.

### D6 — The OMP agent directory is RESOLVED, never hardcoded
> *SUPERSEDED 2026-09-21 — no OMP target. The Pi target directory is `~/.agents/agents/` (§D16); corrected 2026-09-23 to the project's `.pi/agents/`, rendered by `init` (§D17).*
`~/.omp/agent` is only the default. `omp --profile <name>` moves it to
`~/.omp/profiles/<name>/agent/`, and `PI_CODING_AGENT_DIR` overrides it outright. Every OMP path
this model writes — agents, skills, tools, hooks — resolves the active agent directory first. A
hardcoded `~/.omp/agent` is a defect that silently deploys into an inactive profile.

### D7 — `config.yml` is the USER's file: verify, never write
> *SUPERSEDED 2026-09-21 — no OMP target. The equivalent Pi rule: `~/.pi/agent/settings.json` is
> the user's file; the installer never edits it (CR-MDB-029 §S4 uses `pi install`).*
`~/.omp/agent/config.yml` carries `modelRoles` **and** the user's whole harness configuration
(theme, browser relay, provider search order, astEdit, symbolPreset, composer shape…).
Overwriting or rewriting it would destroy unrelated user state. The installer therefore:

- **never writes `config.yml`**;
- **verifies** that every `@role` alias the emitted definitions reference exists in `modelRoles`
  (measured aliases: `designer`, `smol`, `plan`, `task`, `vision`, `slow`, `advisor`, `tiny`,
  `commit`, `default`; the hand-modelled definitions use `model: "@task"`);
- **reports** a missing alias as a warning naming the alias and the file to edit, and proceeds.

This is the same "orchestrate and verify, never own another tool's config" rule §D8 applies to
Crucible and Sandesh.

### D8 — External tools are orchestrated and verified, never vendored
Unchanged from PRD §D10, restated because the tool surface grew:

- **Crucible clients** live at the install's own `clients/` directory, default
  `~/.crucible/clients/`, discovered through `crucible-clients.json` (measured six keys:
  `clients`, `version`, `status`, `config`, `server_config`, `shipped_config`). Installed by
  `crucible-axi install`. Model B reads the manifest and reports unresolved; it never vendors,
  copies, patches, or invokes their installer. **Never a personal checkout of the Crucible
  project** — a checkout carries its own `crucible.toml` and will bind a client to a development
  board (CR-MDB-020 §S0).
- **Sandesh** is a uv-installed tool on PATH, used through its CLI verbs only.
- Model B's OWN tools (`worktree-flow.py`, `toon.py`, `gate-lock.sh`, `schedule_db.py`,
  `skill-release-gate.py`, `rust-{code-health,crate-map,dead-scan}.py`) are Model B's to deploy:
  shared store for the four sharing harnesses, OMP-local copy for OMP (§D2).

### D9 — Adding an asset class does not retro-deploy; a re-run is required
Measured: this machine's `install.toml` records 41 managed files with **zero** `agents/scripts`
entries, although the current code deploys all eight tool scripts correctly (verified by a
sandboxed `MODELB_HOME=… modelb-axi --target-root …` run). The install simply predates
CR-MDB-022. So a newly added asset class reaches a machine only when the installer runs again —
and the installer flow is selected by whether `$MODELB_HOME/install.toml` exists, so
`--target-root` alone does **not** force installer mode. Any CR adding an asset class states this
rather than assuming existing installs gain it.

### D10 — OMP's plugin/marketplace system is the RIGHT distribution vehicle, and it is cheap
> *SUPERSEDED by §D15.2 — the Pi package system (CR-MDB-029) replaces the OMP marketplace.*

User direction 2026-09-18: *"OMP has an extensions and plugin API… bundling our Model B
definitions and tools as extensions may be useful."* Researched from `omp://extensions.md`,
`omp://marketplace.md`, `omp://extension-loading.md` plus public sources (upstream
`can1357/oh-my-pi`, `omp.sh/docs/extension-authoring`, and a live third-party example,
`erikh3/omp-marketplace`). The conclusion is stronger than "may be useful":

**A marketplace plugin is exactly Model B's payload.** Per `omp://marketplace.md`, a plugin is
"a directory containing Claude/OMP plugin content such as **skills, commands, agents, rules,
hooks, tools**, MCP servers, or LSP servers" — every artifact family this project ships, in one
installable, versioned unit.

**And the format is Claude-Code-compatible, which collapses two targets into one.** The catalog
lives at `.omp-plugin/marketplace.json` (preferred) or `.claude-plugin/marketplace.json`
(Claude Code fallback), and **a repository may ship BOTH — omp reads the `.omp-plugin/` copy,
Claude Code reads the `.claude-plugin/` copy, same catalog format either way.** So one Model B
marketplace repo can serve BOTH harnesses that matter, by publication rather than by file-copying
into two private directories.

**No build toolchain is required — the decisive cost finding.** OMP imports `.ts` directly
through Bun (`loadLegacyPiModule`, with an `?mtime` cache-buster), so hook/extension factories
ship as SOURCE. There is no bundler, no compile step, and no npm publish in the loop. The
`@oh-my-pi/pi-coding-agent` dependency is a **dev-only** dep for types and editor completion
(`bun add --dev`), not a runtime requirement. This matters because Model B is stdlib-only Python
with zero runtime dependencies and no JS toolchain; a plugin that needed a build would be a
genuine architectural change, and it does not.

**What this buys over copying files:** versioned installs (`omp plugin install
name@marketplace`), upgrades (`omp plugin marketplace update` → `omp plugin upgrade`),
enable/disable per scope, user-vs-project scoping, and a dev loop (`omp plugin link`) that
symlinks `~/.omp/plugins/node_modules/<name>` at a working checkout so edits load live.

**Constraints recorded so nobody designs against them:**

- **npm sources are NOT installable.** The installer rejects them: "npm plugin sources are not
  yet supported". Distribution must be GitHub shorthand, URL, git-subdir, or a relative path.
  Model B's PyPI wheel does not help here, and a `git-subdir` source is the natural fit for
  publishing out of this repo (or the Roundhouse umbrella) without a second repository.
- **A session restart is required** for newly installed tools, hooks, or extension modules.
  `/reload-plugins` refreshes only skills, slash commands and MCP servers. A release note that
  says "run `/reload-plugins`" would be wrong for our payload.
- **Naming is constrained:** lowercase alphanumerics, hyphens and dots, start/end alphanumeric,
  ≤64 chars; the `name@marketplace` id ≤128. `model-b` is valid; `Model_B` is not.
- **Extensions are not sandboxed** and share one `EventBus`; a raw `setInterval`/detached
  promise that throws is a process-level `uncaughtException` that **tears down the whole
  session**. Any periodic work must use `ctx.setInterval`/`ctx.setTimeout`, which contain the
  throw and are cleared on `session_shutdown`.
- **Hooks are the LEGACY surface.** `omp://extensions.md` is explicit: extensions are the
  unified system, and "if you need one package that owns policy, tools, command UX, and
  rendering together, use extensions." Our python hook scripts remain the implementation; the
  `.ts` factory is the adapter (§D5), and it may equally register as an extension module.

**Adopted position.** The OMP target is delivered as a **plugin**, not as a directory copy: one
Model B marketplace carrying skills, agent definitions, tool scripts and hook/extension
factories, with dual catalogs so Claude Code can consume the same repo. §D2's OMP-local copies
remain the fallback contract for a machine that installs nothing — but the plugin is the
intended path, and it changes CR-MDB-025 from "write files into `~/.omp/agent/`" to "publish a
plugin and let the harness install it". §D3's ownership rule survives unchanged and gets easier:
a plugin only ever owns its own package tree, so electronics and `inbox-analyst` are untouchable
by construction rather than by manifest discipline.

**Deliberately still open:** whether the marketplace lives in this repo (`git-subdir` source),
in the Roundhouse umbrella, or in a dedicated `model-b-marketplace` repo. Publication location
is a user decision with release-process consequences, not a technical one.

### D11 — Stay on OMP; neutralize its decision layer by configuration; "our own harness" is a NON-GOAL
> *SUPERSEDED by §D13 (target = Pi). The NON-GOAL half — never build our own harness — stands.*

Raised 2026-09-18: since Roundhouse exists to build routing on switchyard + lemonade, would
targeting **Pi** (which OMP extends) be better, given OMP's own model-switching layer convolutes
the requirement? **The problem is real; the remedy is not a harness change.**

**The problem, measured and sharper than first stated.** OMP does not merely indirect models — it
runs a per-request classifier of its own. `defaultThinkingLevel: auto` is set here, and per
`omp://models.md` the `tiny` role drives "`auto`-thinking difficulty classification". Switchyard's
`[routes.smart]` is `type = "llm_classifier"`, `classifier_target = "weak"` — a small model
inspecting each request. **Two classifiers, one layer apart, no shared signal**, deciding different
dimensions (effort vs target) that can contradict silently. That question is escalated to the root
as a design CR (drafted: `CR-RND-001`, the effort-vs-route dimension), because it is PRD/contract
territory and no layer owns it.

**Why not Pi.** Three measured objections. (1) **Pi is not installed** — no `pi` on PATH, only
`omp` (18.2.5, which moved from 18.2.1 *during this session*); `~/.pi` is legacy-compat residue
(`agent/` 10 entries, `skills/` 1). Targeting it means adopting a harness we neither run nor have
verified. (2) **OMP IS Pi plus the parts we just chose to depend on** — the compat layer is
pervasive (`legacy-pi-compat.ts`, `@mariozechner/*`/`@earendil-works/*` specifier rewrites, the
legacy `pi.extensions` manifest key, `PI_CODING_AGENT_DIR`), and dropping to base Pi most likely
forfeits the plugin/marketplace vehicle §D10 just established as the cheapest distribution path.
(3) **Owning the harness buys nothing for routing.** PRD D1 already makes Switchyard the only
endpoint harnesses talk to, and it is OpenAI-compatible; `omp://models.md` documents our exact
case as first-class config (`baseUrl` + `auth: none` + `api: openai-completions` +
`discovery.type: openai-models-list`). Routing is won by configuration, on any harness.

**The convolution is disableable, not inherent.** Three config moves collapse OMP's layer to a
passthrough: set `defaultThinkingLevel` explicit rather than `auto` (kills the second classifier);
point every `modelRoles` alias at the one switchyard route; scope `enabledModels` to that provider
so discovery and `contextPromotionTarget` cannot reach around it. A config edit, versus a harness
migration.

**"Build our own harness" is a NON-GOAL.** Switchyard + Lemonade are the differentiated parts;
the harness is commodity. OMP's documentation alone runs to 132 files covering provider
transports, per-model-family tool conversion (`toolconv/` × 13), compaction, session trees,
RPC/ACP, natives, approval and TUI — and it ships several patch versions a day. Reimplementing
that means owning the churn forever in exchange for capability the base-URL seam already gives.
Revisit only if something proves that seam insufficient — the same falsifiable-test discipline
`contracts/switchyard-routes.md` applies to merging the trees.

**What this decision buys:** the harness choice stays REVERSIBLE. §D1's neutral source plus
per-harness emitters means a future harness is a new emitter, not a rewrite — which is the real
hedge, and the reason not to couple the workflow to any one harness's execution model.

### D12 — The real axis is CONSUME vs FORK, not OMP vs Pi. Consume for 1.0.0; fork stays costed and live.
> *SUPERSEDED by §D13 as to the harness. The consume-vs-fork axis is reused by CR-MDB-027 for
> the dispatch provider (§D16 (5)).*

Raised 2026-09-18, after D11 was (rightly) challenged for answering "is Pi installed" when the
question was "what should we target going forward". Installation is reversible and irrelevant; the
strategy is not. Restated properly, with evidence from OMP's own backport guide
(`omp://porting-from-pi-mono.md`).

**OMP is a FORK of pi-mono, and it enumerates what it added.** Upstream is `@mariozechner/*` /
`@earendil-works/*` pi-mono; last recorded sync `b21b42d`, 2026-03-22. §15 "Features We Added
(Preserve These)" therefore doubles as a list of what upstream pi LACKS:

- **Capability-based discovery** — `defineCapability`, `registerProvider`, `loadCapability`,
  **`skillCapability`**
- Multi-credential auth with session affinity + round-robin (`agent.db`/bun:sqlite, vs upstream's
  `auth.json` + `proper-lockfile`)
- MCP / Exa / SSH integrations, LSP writethrough, bash interception
- Native Bun `import()` for TS extension loading (upstream uses `jiti`); `pkg.omp` manifest
  preferred over `pkg.pi`

The first bullet is decisive for this DN: **capability-based discovery is the machinery this whole
deploy model targets** — the `agents` skills provider at priority 70 (§D2), the `hookCapability`
`pre|post` discovery (§D5), and the plugin/extension load pipeline (§D10). If it is an OMP
addition, targeting upstream pi means §D2/§D5/§D10's contracts may not exist there at all, and the
plugin/marketplace vehicle almost certainly does not. On features the direction is unambiguous:
**OMP ⊇ pi.**

**So the four real strategies, costed:**

| | Strategy | Gets | Pays |
|---|---|---|---|
| **A** | Consume OMP via extensions/plugins | Everything; zero maintenance; this DN as written | OMP's decision layer exists — neutralized by config (§D11) |
| **B** | Consume upstream Pi | Fewer features; may lack the discovery contracts specified here | A migration cost AND keeps the convolution — the only option that pays twice |
| **C** | **Fork OMP into Roundhouse** | Full control: DELETE the competing decision layer instead of configuring around it, keeping every capability | The merge treadmill — OMP's own §11 "regression trap list" and §12 "detect and handle reworked code" exist because blind backporting silently loses features |
| **D** | Build from scratch | Total control | 132 docs of surface: provider transports, 13 `toolconv/` families, compaction, session trees, RPC/ACP, natives, approval, TUI. NON-GOAL (§D11) |

**C is the honest path to "our own dedicated agentic harness", and it is not exotic — it is
precisely what OMP did to pi.** Its cost is measurable rather than theoretical: OMP shipped
**18.2.1 → 18.2.5 during a single working session** on 2026-09-18.

**Adopted position: A for 1.0.0; C stays live and costed, gated on ONE measurement.**
`CR-RND-001`'s probe decides it. If Switchyard forwards `reasoning_effort` verbatim, the two
decision layers compose and there is nothing to fork away from. If it strips or rejects the field,
there is a concrete measured reason to own the harness — and the move would be to fork OMP, never
to adopt a less-featured upstream. **Deciding to fork BEFORE that probe would pay the treadmill
cost for a problem that may not exist.** B is rejected on current evidence.

**Deliberately unmeasured, and flagged rather than assumed:** upstream pi's own skills/agents/
plugin surface. The backport guide establishes what OMP added, which is evidence pi lacks those
specific things, but NOT that pi has no story of its own in a different shape. Any move toward B
requires that measurement first — recorded here because this session twice reasoned from partial
observation and twice had to retract.

### D13 — SUPERSEDES §D11/§D12's adopted position: the target harness is PI, by user ruling

**User ruling 2026-09-18, made against a contrary recommendation and with the measurement in
hand.** Strategy A (consume OMP) was adopted in §D12 and is now WITHDRAWN. The target is upstream
**Pi** (`earendil-works/pi`, formerly `badlogic/pi-mono`; npm `@mariozechner/pi-coding-agent`).
The stated driver is "reasons beyond the switching layer" — recorded as such rather than guessed;
§D14 is reserved for it once stated, because the spec should optimise for the real driver.

**This section exists so the ruling is not "corrected" back by a later session that re-derives
§D12.** It was overruled deliberately, after the following was put in writing.

**What the measurement established, and what it did NOT.** Pi's own docs show the effort layer is
Pi's in origin, not OMP's: a unified **`ThinkingLevel`**, `defaultThinkingLevel` over the
*identical* seven values (`off|minimal|low|medium|high|xhigh|max`), per-role `thinkingLevel` and
`modelTier` in team-mode role frontmatter, and a six-step resolution order whose fifth step is
"a **legacy** `:<thinking>` model suffix such as `gpt-5.4:high`" — i.e. OMP's
`anthropic/claude-opus-5:xhigh` is an inherited Pi convention. **So the move does not remove
harness-side model/effort switching; it relocates it into a deeper resolution chain.** The
double-classifier conflict is fixed by one setting (`defaultThinkingLevel` explicit rather than
`auto`), available in BOTH harnesses. That objection was raised, considered and overruled; it is
not re-openable without new evidence.

**Measured consequences the re-spec must absorb:**

| Surface | OMP (previous target) | Pi (new target) |
|---|---|---|
| Core tools | large set incl. `hub`, `task`, `lsp`, `ast_edit` | **four**: `read`, `write`, `edit`, `bash` |
| Sub-agent definitions | task agents, `~/.omp/agent/agents/*.md` | **not core** — a separate package; `pi-mono-team-mode` was the one found on 2026-09-18; **→ §D16: `pi-archimedes`, `~/.agents/agents/`** |
| Skills | capability discovery, `agents` provider @70 | implements the **Agent Skills standard** ("warns about most violations but remains lenient"); roots to be measured |
| Extensions | unified extension API + plugin/marketplace | extensions register commands/skills; **plugin/marketplace presence UNMEASURED** |
| Distribution | dual-catalog plugin (§D10) | **unknown — §D10's vehicle may not exist**, in which case distribution reverts to installer file-deploy |
| Modes | interactive/RPC/ACP/print | interactive, print/JSON, RPC, SDK |

**Three consequences that are not cosmetic:**

1. **§D10 (the plugin/marketplace distribution decision) is provisionally void.** It rested on
   OMP's marketplace and its Claude-Code-compatible dual catalogs. Whether Pi has an equivalent
   is unmeasured. If it does not, distribution falls back to the installer writing files — which
   is what §D2/§D3's ownership boundary already describes, so nothing is lost except the cheap
   versioned-install story.
2. **The emitter count goes from two to THREE.** Pi's teammate contract
   (`modelTier`/`thinkingLevel`/`needsWorktree`/`hasMemory`) is a third shape beside Claude Code's
   agent frontmatter and OMP's task-agent fields. §D1's neutral-source design is what makes this
   affordable — this is exactly the reversibility it was adopted for, now being spent.
3. **CR-MDB-026's watcher mechanism needs a Pi equivalent.** It standardised the Sandesh wake
   watcher on a supervised named process with `restart: on-failure` — delivered by OMP's `hub`,
   which Pi does not have among its four tools. Pi's supervised-process story must be measured
   before 026 can be implemented, or the watcher regresses to the backgrounded-shell-job defect
   026 exists to fix.

**Required before CR-MDB-025 can be rewritten (measure, do not infer — this DN has twice recorded
the cost of inferring):** *— ANSWERED: all five in §D15.1–§D15.5 and §D16 (2026-09-18/21).*

- Pi's skill discovery roots, and whether `~/.agents/skills` is among them.
- Whether Pi has a plugin/marketplace mechanism, or only extension entry points.
- Pi's supervised-process / background-job facility, for the CR-026 watcher.
- Whether `pi-mono-team-mode` is the sanctioned sub-agent path or an unofficial package, since the
  whole Model B fleet depends on it.
- Pi's own model-role/tier vocabulary, to map Tier-1 route ids onto (PRD §D4 named
  `generator/stacks/*.toml` `model:` as the seam; the seam survives, the target vocabulary changes).

**Unchanged by this ruling:** §D1 (neutral source + per-harness emitters), §D3 (own only what you
generate; never touch electronics ×4 or `inbox-analyst`), §D4 (vscode as a bun/TS editor overlay),
§D8 (external tools orchestrated, never vendored), §D9 (asset classes do not retro-deploy). §D11's
"build our own harness is a NON-GOAL" also stands — this is a change of which upstream to consume,
not a decision to write one.

### D14 — Claude Code is DROPPED as a target; local + cloud mix; the Max subscription is retained

**User ruling 2026-09-18:** move away from Claude Code because it is a closed garden, use LOCAL
models for specific coding tasks alongside cloud providers, and keep using the owned Claude Max
subscription. This is the driver §D13 reserved space for, and it reframes the harness decision:
the move is not OMP→Pi for its own sake, it is **away from vendor-locked harnesses toward one
that can mix local and cloud lanes** — which is the same thesis Roundhouse itself is built on
(switchyard routing + lemonade serving).

**Consequence for this DN: the emitter count DROPS rather than rises.** §D13 worried about a third
emitter. With Claude Code dropped, the target set is Pi alone. (This section first read "OMP
transitional, since the orchestrator runs on it today" — **overtaken 2026-09-21 by user ruling:
OMP is NOT a target, not even transitional**; the orchestrator now runs on Pi 0.86.1 with
`pi-archimedes`.) §D1's "Claude Code output must stay byte-identical" constraint is
RETIRED — it existed because Claude Code was the only working target. The 29 `~/.claude/agents/`
files become unowned legacy under §D3: never written, never deleted.

**The Max requirement is satisfiable on Pi — measured, not assumed.** Pi's quickstart documents
built-in subscription logins via `/login` including **Claude Pro/Max** (also ChatGPT Plus/Pro,
GitHub Copilot, Gemini CLI), with tokens in `~/.pi/agent/auth.json` and auto-refresh. Independently
confirmed by the user for OMP, and corroborated locally: `~/.omp/agent/agent.db` holds exactly one
credential, `provider=anthropic`, `credential_type=oauth`, not disabled, with usage windows
labelled "Claude 5 Hour" / "Claude 7 Day". So the subscription is ALREADY decoupled from Claude
Code today.

**RISK, flagged and unresolved — it is the user's billing and ToS exposure, not ours to decide.**
Two sources disagree with the assumption that Max is free in a third-party harness:

1. Pi's own `providers.md`: "Anthropic subscription auth is active for Claude Pro/Max accounts.
   **Third-party harness usage draws from extra usage and is billed per token, not against Claude
   plan limits.**"
2. An Anthropic policy change prohibiting subscription OAuth for third-party products — banning
   Free/Pro/Max OAuth tokens outside Claude Code and Claude.ai. Pi carries a matching open issue
   (#3372, "`pi` can apparently no longer work with Claude subscription").

These contradict the local measurement (5-hour / 7-day window labels look like PLAN limits, not
per-token extra usage), and this session cannot tell which is actually billing. **Escalated to the
user to verify against their Anthropic usage page.**

**Why it matters beyond Model B — it hits the PRD's cost premise.** `switchyard/routes.toml` and
PRD D2 state: "keep 'strong' a NON-Claude model. Claude is already free via your Max, so paying
for Claude through OpenRouter here would just duplicate what Max gives you." If Max via a
third-party harness bills per token as extra usage — or is disallowed — then **"Claude is already
free via Max" is false and the assessment's economics change**, including which target belongs in
`[targets.strong]`. That is a ROOT finding for the PRD, not a layer one, and it belongs beside
`CR-RND-001` as a second thing to settle before the routing assessment is trusted.

### D15 — The five Pi measurements, run 2026-09-18. Four answers change the plan.

Run against Pi's own published docs (`earendil-works/pi`, `packages/coding-agent/docs/*`), not
inferred. Item 3 was answered by user ruling ("we can create an extension") rather than measured.

**1. Skills — ANSWERED, and it REVERSES §D2's cost.** Pi loads skills from `~/.pi/agent/skills/`
**and `~/.agents/skills/`** (global), plus `.pi/skills/` and **`.agents/skills/`** in cwd and
ancestors (project, after trust), plus package `skills/` dirs, plus a settings `skills` array, plus
`--skill`. Directories containing `SKILL.md` are discovered **recursively**, so Model B's
`<name>/SKILL.md` bundles work unmodified. Pi even relaxes the Agent-Skills name-matching rule
explicitly because it "is suboptimal for **shared skill directories used across multiple agent
harnesses**". **Pi is designed for the shared store that OMP refused** — so the per-harness skill
copies §D2 was forced into are NOT needed on Pi, and that cost disappears. (Caveat to honour: under
`~/.agents/skills/`, root `.md` files are IGNORED; only `SKILL.md` dirs and nested declared `.md`
are found. Our layout complies.)

**2. Packages/plugins — ANSWERED, and BETTER than OMP's marketplace.** Pi has a first-class
package system: `pi install npm:@scope/pkg@1.2.3`, `git:github.com/user/repo@v1` (pinned tag or
commit), plain `https://`/`ssh://`, and local absolute/relative paths (added to settings WITHOUT
copying — the dev loop). A package bundles **extensions, skills, prompts, themes** via a
`package.json` `pi` manifest or convention directories, where `skills/` recursively finds
`SKILL.md` folders. `pi config` enables/disables individual resources; project entries override
global; project packages auto-install on startup after trust; `pi-package` keyword lists in the
gallery at `pi.dev/packages`. Crucially **npm sources ARE installable**, which OMP's marketplace
refuses ("npm plugin sources are not yet supported"). **§D10 is NOT void — it is better served.**
Pi core packages must be `peerDependencies` at `"*"` and not bundled (`@earendil-works/pi-ai`,
`-pi-agent-core`, `-pi-coding-agent`, `-pi-tui`, `typebox`).

**3. Supervised process for the CR-026 watcher — USER RULING: we build it as a Pi extension.**
Not measured; decided. Pi has no `hub` equivalent among its built-ins, so the supervised named
process with `restart: on-failure` that CR-MDB-026 standardised becomes Model-B-owned code shipped
in our Pi package's `extensions/`. This is now a deliverable, not a dependency — and it must
preserve 026's three-exit taxonomy (mail / timeout / lock-conflict) or the watcher regresses to the
very defect 026 exists to fix.

**4. Sub-agents — ANSWERED, and it is the BIGGEST RISK in the whole move.** **Pi core has no
sub-agent dispatch.** Two independent confirmations: `packages.md` lists exactly four package
resource types (extensions, skills, prompts, themes) with **no agents/teammates**; and
`settings.md`'s `defaultTools` enumerates the available built-ins as `read`, `bash`, `powershell`,
`edit`, `write`, `grep`, `find`, `ls` — **no `task` tool**. Sub-agents exist only in
`pi-mono-team-mode`, a SEPARATE community npm package reading `.pi/teammates/<role>.md` (or
`.claude/teammates/<role>.md`) with frontmatter `name`/`description`/`needsWorktree`/`hasMemory`/
`modelTier`/`thinkingLevel`/`tools`.

Model B's entire workflow IS dispatched sub-agents (RED→GREEN→VERIFY→FIX, each registering with
Crucible under its own agent id). So this is the foundation, not a convenience. Three routes were
tabled here; a fourth was found and chosen on 2026-09-21 (§D16):

| | Route | Consequence |
|---|---|---|
| i | Depend on `pi-mono-team-mode` | The core of our workflow rests on a third-party package we do not control and whose maintenance status is unmeasured |
| **i′** | **Depend on `pi-archimedes` (`@pi-archimedes/subagent`) — CHOSEN 2026-09-21** | Same third-party class as (i), but already installed, measured (CR-MDB-027 §S1.1), and reading the shared `~/.agents/agents/` store — so the emitter target is one directory, not a per-harness copy |
| ii | Build dispatch as a Model B Pi extension | Consistent with the §D15.3 ruling; full control; materially bigger than the watcher extension — it needs session spawning, per-agent tool grants, model selection and result capture |
| iii | Change the workflow | Rejected by default: the sub-agent split IS Model B's design (PRD §D6), not an implementation detail |

**5. Model roles / Tier-1 seam — ANSWERED, and it HELPS D4.** Pi core has **no `modelRoles` alias
indirection**: the settings are `defaultProvider`, `defaultModel`, `defaultThinkingLevel`,
`modelThinkingLevels` (per-model, keyed `provider/modelId`) and `thinkingBudgets`. The role-alias
layer the user objected to in OMP therefore **does not exist in Pi core** — it lives in team-mode's
`modelTier`/`roleTiers`. So PRD §D4's seam gets SIMPLER, not harder: declare Switchyard as a custom
provider (Pi supports custom providers and llama.cpp natively, with `models.json` + `baseUrl`), and
a definition's model becomes a concrete **`switchyard/<route-id>`** — no alias to resolve, no second
vocabulary. `generator/stacks/*.toml` `model:` remains the physical seam exactly as D4 says.

**BILLING/ToS — now settled from Pi's own docs, and it falsifies a PRD premise.** Pi ships
`warnings.anthropicExtraUsage` (default **`true`**): "Show a warning when Anthropic subscription
auth **may use paid extra usage**", and `providers.md` states third-party harness usage "draws from
extra usage and is billed per token, **not against Claude plan limits**". Pi builds a warning in for
precisely this. Therefore PRD D2 / `routes.toml`'s "Claude is already free via your Max" is **FALSE
for any third-party harness**, which changes what belongs in `[targets.strong]` and the whole
assessment's economics. Escalated to the user (verify at `claude.ai/settings/usage`) and to the root
PRD beside `CR-RND-001`.

**What this ruling does NOT change:** the local lane was always the point (PRD D16's right-sized
local serving model, Lemonade on `127.0.0.1:13305`), so "local models for specific coding tasks"
is the existing design rather than a new requirement. What changes is that the HARNESS must reach
both lanes — which any OpenAI-compatible-capable harness does through switchyard (PRD D1), and
which is exactly why owning the harness remains a NON-GOAL (§D11).

### D16 — Sub-agent dispatch on Pi is provided by `pi-archimedes`; the emitter target is `~/.agents/agents/`

> *SUPERSEDED IN PART 2026-09-23 by §D17.* The dispatcher and the emitter target below no longer
> hold: the live dispatcher is `@gotgenes/pi-subagents` (measured 2026-09-22, CR-MDB-025
> amendment), which does not read `~/.agents/agents/` at all, and agent definitions are rendered
> per project (§D17). Consequences 1 and 3 are superseded; 2, 4 and 5 are re-read against §D17.

**User ruling 2026-09-21**, closing CR-MDB-027. Measurement in CR-MDB-027 §S1.1 (sources: the
installed package's `package.json`/`README.md`/`src/spawn.ts`/`src/agents.ts` and the npm
registry — mechanism read from source, not inferred from this session working).

**What was measured, in one line each.** `pi-archimedes` 2.8.0, unaffiliated single maintainer,
23 releases in 11 weeks, peer-dep `pi-coding-agent >=0.1.0` (no upper bound; runs on the local
0.86.1). Its `@pi-archimedes/subagent` component dispatches each task as a **separate `pi`
process** — `pi --mode json --no-session -p --model … --thinking … --tools <csv> --exclude-tools
subagent --system-prompt <body> <task>` in a per-call `cwd` — blocking, parallel via `tasks[]`, no
nested dispatch. Agent files: `.md` + frontmatter `name`/`description` (required), `model`,
`tools` (CSV), `thinking`; unknown keys preserved. Scopes: project `.pi/agents/` → user
`~/.pi/agent/agents/` → **global `~/.agents/agents/`**.

**How the three CR-027 §S4 properties are provided:**

| Property | Mechanism | Strength vs Claude Code baseline |
|---|---|---|
| Own Crucible identity per phase | Own process + own `bash`; agent id/`--role`/`--cycle` arrive in the task prompt exactly as `sub-agent-procedure.md` already specifies | Equal (prompt-carried, as today) |
| Worktree write boundary, VERIFY read-only | (1) `tools` allowlist is **harness-enforced** via `--tools`; (2) the child is a full `pi` in `cwd`, so CR-015's `.pi/extensions/block-write-outside-worktree` applies | Stronger — (1) has no Claude Code equivalent |
| Context isolation | Separate process, `--no-session`, own `childSessionId` | Stronger |

**Consequences.**

1. **The emitter target is `~/.agents/agents/<name>.md`** — archimedes' global scope and the same
   shared store §D15.1 credits Pi for on skills. The per-harness agent-definition copy §D2/§D6
   forced for OMP is NOT needed on Pi; the installer asset class CR-MDB-025 §S4 introduces
   deploys once, user-scope, no symlink (the `.agents/skills` and `.agents/scripts` shape).
2. **`_emit_pi()` is the ONE emitter in the CR-025 re-spec** (no `_emit_omp()`, no
   `_emit_claude_code()` — §D14 retired byte-identity): `tools` CSV of Pi core names
   through an explicit translation map (drop-with-reason, never a plausible rename); `model` is a
   concrete `switchyard/<route-id>` per §D15.5 or omitted for `inherit` (archimedes passes it
   literally as `--model`, so `sonnet` today resolves to nothing); `effort` → `thinking`;
   `color`/`maxTurns`/`skills` dropped as inert.
3. **The ownership boundary §D3 now applies to `~/.agents/agents/`**: 25 hand-placed files today;
   Model B generates 20 (24 with the vscode overlay §D4) and never writes or deletes
   `inbox-analyst`.
4. **One caveat is carried, not closed:** whether `-p` mode honours or skips the project-trust
   prompt for a fresh worktree's `.pi/` (`modelb_axi/hooks.py:320`). If it skips silently, the
   extension half of the write boundary is absent and only the `tools` allowlist holds. The 025
   rewrite's integration gate measures it with a real dispatch into a fresh worktree.
5. **Risk accepted and bounded:** a single unaffiliated maintainer, the same class as route (i).
   Accepted because the dependency surface is four frontmatter keys plus one directory, and
   §D1 makes the provider an emitter target — a later swap to route (i) or (ii) is one emitter.

**Release scope, ruled 2026-09-21:** CR-MDB-027 and its implementation (the CR-MDB-025 re-spec)
are both in release 1.0.0; 025 stays on CR-MDB-012's dependency list.

### D17 — Agent definitions are rendered per project, per harness, by `init`

**User ruling 2026-09-23.** Supersedes §D16 consequences 1 and 3.

**Why.** An agent definition is harness-specific in two ways at once: its **format** (each
harness supports its own frontmatter — the generator exists to tailor definitions to that) and
its **location** (each harness discovers agents in its own directories). It also carries
**project** facts — the project's stacks, acronym and orchestrator label, its agent-id
conventions, which Crucible client it runs. One global fleet can express none of the project
facts, and there is no location every harness reads.

**Measured, 2026-09-23** (`@gotgenes/pi-subagents` `docs/configuration.md`): Pi discovers agents
in exactly two places — `<project>/.pi/agents/<name>.md` (priority 1) and
`~/.pi/agent/agents/<name>.md` (priority 2) — and a project definition overrides a global one of
the same name. `~/.agents/agents/` is not read; the fleet placed there has had no effect since
pi-archimedes was replaced.

**The rule — agents follow the hooks model (PRD D10.7).** Behaviour ships once; configuration is
per project:

| Asset | Shipped once (installed package / user scope) | Per project (written by `init`) |
|---|---|---|
| Hooks | protocol scripts in `~/.agents/hooks/scripts/` | instances + per-harness wiring (`.pi/extensions/`, `.claude/settings.json`) |
| **Agents** | neutral stack × role definitions + one emitter per harness | rendered definitions in each targeted harness's project directory (Pi: `.pi/agents/`) for the project's stacks |
| Skills, tool scripts | the shared workflow skills in `~/.agents/skills/`; `~/.agents/scripts/` | the stack bundles (`crucible-report-<stack>`, `code-health` for rust) and stack skills, rendered into `.agents/skills/` by `init`/`agents` (CR-MDB-120); all selected by the project's `AGENTS.md` (PRD D10.3) |

**Consequences.**

1. The installer deploys **no** agent definitions. CR-MDB-025 §S4 is redirected accordingly.
2. `init` renders agents for the project's stacks × the installation's harnesses, and a re-render
   command exists for an already-initialised project (a template change reaches a project only
   when it re-renders).
3. The global fleet is legacy. **`~/.agents/agents/`** — read by no harness Model B targets — had
   its 20 Model B definitions **removed** 2026-09-23 (user direction: it only pollutes; backup in
   `~/.cache/`), leaving `inbox-analyst.md`, which is not Model B's (§D3). **`~/.pi/agent/agents/`**
   — Pi's global scope — is left in place and never written by Model B, so projects not yet
   re-rendered keep working.
4. Stack scoping of agents follows the project's stacks, not an installer selection; CR-MDB-036
   §S7's selector scopes skills and report bundles only.
   *Amended 2026-12-07 (CR-MDB-120):* the selector now scopes the toolchain probes only; skills and
   report bundles follow the project's stacks too.
5. Model B dog-foods this first: `model-b/.pi/agents/` holds its python agents (hand-made in the
   interim, 2026-09-23; rendered once CR-MDB-025 lands).

**AMENDED 2026-12-07 (user ruling; PRD D6).** Consequence 3's "left in place" ends at release 1.0.0.
Apart from the orchestrator's definition and a few skills every project shares, Model B's agent
definitions **and skills** are generated into the target project, every time, filtered by its
settings; only those few ship at user scope, so the table's skills row narrows to them. The
historical user-scope set (the 20 Model B definitions in `~/.pi/agent/agents/`, and the bundles in
`~/.agents/skills/` that belong per project) is overwritten or removed by the release: CR-MDB-120,
which decides the user-scope set at its gap analysis. **Done by CR-MDB-120 (merged 2026-12-07):** the user-scope set is
`model-b`, `bootstrap`, `shutdown`, `crucible`, `crucible-register`, `cr-authoring`, `gap-analysis`,
`git-workflow` and `chrome-ui-relay`; the rest is rendered per project and committed, so worktrees
carry it; the historical definitions are removed under §D3's exception.

### D18 — A shared skill names capabilities and CLIs, never a harness's own tools

**User ruling 2026-09-23: options A + D below.** Skills describe the capability ("record it in
your task list"); where the exact invocation is load-bearing they name the harness-neutral CLI
(`sandesh send --to … --project …`, a Crucible client verb), never a harness's own tool or
tool wrapper (`TaskUpdate`, `todo`, `sandesh_send`). CR-MDB-020 §S5's tool contract (D) keeps
harness-specific names from returning; CR-MDB-031 applies the rule to `skills-src/`. Option C
(per-harness skill rendering) is held in reserve should A prove too vague in practice.

*The analysis as drafted for review:*

**The problem, measured.** Skills are shipped once, user-scope, and read by every targeted harness
(§D15.1). Their text nevertheless instructs tools only one harness has. In `skills-src/` today:
`TaskList`/`TaskUpdate`/`TaskStop` (Claude Code's task tools — Pi's is `todo`) ×3, and the
`sandesh_send`/`sandesh_fetch`/`sandesh_register`/`sandesh_addressbook`/`sandesh_inbox` MCP verbs
×20 — on Pi, Sandesh is reached through its CLI and no such tools exist. An agent following the
skill literally calls a tool that is not there; one that improvises may improvise wrongly. §D17
answered this for agent definitions (render per harness); skills were left harness-neutral by
§D2/§D15.1, so the same question now stands for them.

**Options.**

| | What a skill says | What makes it concrete | Cost |
|---|---|---|---|
| **A. Capability words** | "record it in your task list", "send it via Sandesh" — never a tool name | The harness's own tool set; agent definitions (rendered per harness, §D17) carry the tool names in their `tools:` allowlist and body | Cheapest; one text pass. Loses precision where the exact verb matters (Sandesh flags, Crucible verbs) |
| **B. Per-harness blocks** | The neutral instruction plus a short "On Pi: … / On Claude Code: …" block | The skill itself, read by every harness | Each block is prose that drifts; every new harness edits every skill |
| **C. Render skills per harness** | Template placeholders (`{task_tool}`, `{sandesh_send}`) filled per harness | The same emitter model as agents (§D17), writing per-harness skill copies | Contradicts §D15.1's one shared store; per-harness skill directories return (what §D2 removed for OMP) |
| **D. Tool contract only** | Unchanged | CR-MDB-020 §S5's tool contract fails any skill naming a tool the target harness lacks | Detects, does not resolve — pairs with A, B or C |

**Recommendation (adopted 2026-09-23): A + D.** Skills describe the capability; where an exact
invocation is load-bearing — a CLI with flags, like `sandesh send --to … --project …` or a Crucible
client verb — the skill names the **CLI**, which is harness-neutral by construction, rather than a
harness's tool wrapper around it. The tool contract (D) keeps harness-specific tool names from
creeping back. C is held back because it reopens the per-harness skill copies §D15.1 closed; it
becomes the answer only if A proves too vague in practice.

**Owner:** CR-MDB-031, widened 2026-09-23 to cover the Sandesh MCP verbs and to state the rule
once in `skills-src`, gated by CR-MDB-020 §S5.

### D19 — Worktree isolation on Pi: one Pi session per orchestrator; dispatches routed by CR

**User ruling 2026-09-25**, at CR-MDB-039's gap analysis.

**The session model.** Parallel execution means several Pi sessions on one repository: one
Mainline orchestrator and one per Track, each its own Pi process, however launched — separate
terminals, or panes of a multiplexer such as tmux (a recommendation for watching them side by side,
never a requirement). Mainline keeps its view of every Track through Crucible (the board, plans,
cycles, runs) and Sandesh (requests, directives, replies), never through a shared process. A Track
creates a worktree per CR (`.worktrees/<cr>`, `contracts/worktree-layout.md`) so that the writes of
the sub-agents it dispatches for that CR are isolated from the main tree and from the other Tracks.

**Measured 2026-09-25** (Pi 0.87.1, `@gotgenes/pi-subagents` 21.7.6). A Pi session's working
directory is fixed at launch, and the dispatch tool has no working-directory parameter. But:

1. pi-subagents exposes a **workspace seam**: `getSubagentsService()` (on `globalThis`, key
   `Symbol.for("@gotgenes/pi-subagents:service")`) offers `registerWorkspaceProvider`, one provider
   per process, whose `prepare({agentId, agentType, baseCwd})` returns the child's directory. The
   child's record — including the dispatch `description` — is registered before `prepare` runs.
2. A relocated child is created **rooted there**: its session cwd, its shell (`ctx?.cwd || cwd`),
   its file tools, its `.pi/agents` and its project extensions — including the write-boundary hook,
   which derives the worktree from the child's cwd — all follow.
3. Children share the parent's process, and hook scripts are spawned with the process environment,
   so `WF_WORKTREE_ROOT` set inside the process reaches every later hook run.

**The rule.** The Model B Pi package provides worktree isolation:

- **Dispatches are routed by CR.** A workspace provider relocates each dispatched agent whose
  description opens with a CR id (`CR-<ACRONYM>-<NNN>`) that has a registered `.worktrees/<cr>`
  worktree into that worktree. When no worktree is entered, the hook confines the agent by its own
  cwd. No state is held per dispatch, so two CRs dispatched from one session each land in their own
  worktree. The provider reads records from the service instance it registered with. Each child
  session loads pi-subagents too, and a child republishes, then deletes, the global service entry,
  so a lookup through `globalThis` finds nothing after the first child ends.
- **A spec pre-review stays in the main tree** (amended 2026-10-02, CR-MDB-046). A dispatch whose
  description opens with a spec pre-review id (`CR-<ACRONYM>-<NNN>-SPEC-REVIEW`) is never routed into
  a worktree, neither by its CR id nor because a root is entered. It runs read-only in the
  repository's main worktree, a rerun after re-scoping included.
- **Entering confines the orchestrator.** `modelb_worktree_enter` sets `WF_WORKTREE_ROOT` in the
  orchestrator's process, so the hook blocks the orchestrator's own writes outside its CR's worktree
  (its session cwd stays the main tree; reads, `git -C` and test runs in the worktree are
  unaffected), and it is the routing fallback for a dispatch whose description names no CR.
  `modelb_worktree_exit` lifts it. The hook prefers `WF_WORKTREE_ROOT` over the cwd, and the
  variable is process-wide, so while a worktree is entered every child is confined to it. A
  dispatch routed to a different CR's worktree is therefore refused, not relocated. An entered Track
  works one CR.
- The worktree's files remain the orchestrator's to read by path: `.worktrees/` lives inside the
  repository. It is gitignored, so a gitignore-aware listing does not show it; explicit paths do.

**Consequences.**

1. The per-dispatch `cd` + `git rev-parse --show-toplevel` check stays as the agent's own first
   check, no longer the boundary itself.
2. The mechanism does not require one orchestrator per session — routing by CR also works in a
   single session dispatching for several CRs. The workflow model still runs one orchestrator per
   session (DN-model-b-language: Mainline and Track orchestrators); collapsing them into one session
   would be a change to that ontology, not to this mechanism.
3. Implementation: CR-MDB-039. It ships in `@anthill-tec/modelb-pi`; publishing that package is a
   release step.
4. **Limits, measured 2026-09-25 (CR-MDB-039 VERIFY):**
   - pi-subagents refuses to resume a relocated child once it has completed, because its workspace
     is disposed. Asking the parent a question during the run still works.
   - A child with no `tools:` allowlist inherits the two worktree tools, and its `exit` would lift
     the orchestrator's boundary. Model B's generated agents list their tools explicitly.
   - The hook governs file-tool writes. A write made by a shell command is not blocked.
   - A child session loads project extensions regardless of the saved trust decision, because
     pi-subagents creates its settings with project trust on. So the hook runs in a worktree whose
     `.pi/extensions` is tracked, as scaffolded projects' are.

### D20 — Sandesh's own Pi extension is every project's wake loop; the project environment is loaded by direnv

**User ruling 2026-09-27**, with a proposal from the Sandesh project that the user approved.

**The wake loop.** `@anthill-tec/sandesh-pi` (0.3.6 measured) arms a background `sandesh notify` for
`$SANDESH_ADDRESS` in `$SANDESH_PROJECT` at Pi session start. When mail arrives, it injects a turn,
and it re-arms itself after every wake. It stops at session shutdown, or when the address is
unregistered: Sandesh tombstones a live watcher, and the loop treats that as terminal, as it does an
eviction or a duplicate. It is every Model B project's wake loop:
- Model B's own watcher (the `sandesh-watcher` extension and `/watcher` in `@anthill-tec/modelb-pi`)
  is retired;
- the orchestrator no longer relaunches a watcher after a wake;
- shutdown ends by unregistering its address;
- the installer requires `sandesh-pi` (tier 1).

**The process environment is the contract.** Every tool reads the process environment and never
parses `.env`: sandesh-pi, modelb-pi, `modelb-axi`, Crucible's clients, `gh`. Loading happens once, at
the shell boundary, and Model B owns it through direnv:
- **`init`** writes an `.envrc` containing `dotenv` next to the `.env` it already writes. The
  `.envrc` is committed, since it holds no secrets. The `.env` is handled as `init` already handles
  it, and every value in it that contains whitespace is quoted, so direnv's dotenv parser accepts it.
- **The registry** carries `SANDESH_ADDRESS`, the Mainline address by default.
- **Loading.** `cd` into the project exports the registry, and Pi, every extension, every sub-agent
  shell and every CLI inherit it. `cd` out unloads it.
- **A Track** launches with its own address in the real environment, which wins:
  `env SANDESH_ADDRESS="Track <N> - <Project>" pi`.
- **The user's steps.** Installing direnv, its shell hook, and `direnv allow` are the user's steps,
  named by the installer and the Sandesh setup task in the root `AGENTS.md`'s Setup section
  (CR-MDB-048). `direnv allow` is a trust decision, like
  Pi's `/trust`.
- **Sandesh's side.** Sandesh ships a diagnostic, not a loader: at session start, if the identity is
  in `./.env` but not exported, sandesh-pi says so.

**Measured by Sandesh 2026-09-27** (fish 4.9.3, `/usr/bin/direnv`, hook in
`~/.config/fish/conf.d/direnv.fish`):
- all registry keys are exported on `cd`, a space-containing `SANDESH_ADDRESS` intact;
- child processes see them, and `cd /tmp` unloads them;
- the fish hook is prompt-driven, so `fish -c '…'` one-liners do not load it, while interactive shells
  and a Pi launched from one do.

**AMENDED 2026-09-27 (user ruling, after Sandesh 0.4.0 shipped; measured read-only on the CLI and
`@anthill-tec/sandesh-pi` 0.4.0):**
- **Started by a tool, not at session start.** sandesh-pi 0.4.0 starts its wake watcher by a tool
  call, with start, status and stop verbs that default to `$SANDESH_ADDRESS` and `$SANDESH_PROJECT`.
  It arms at session start only under `SANDESH_AUTOSTART=1`. Model B leaves that unset.
- **Bootstrap starts it.** Bootstrap registers the role's address, then starts the watcher for it,
  passing the address explicitly, then confirms it is listening from the toon addressbook.
- **sandesh-pi supervises the watcher:**
  - after mail, it injects a turn naming the ids and relaunches;
  - it retries once when the watcher is already running elsewhere;
  - it stops with a notice on exit 1, 3 (tombstoned) or 4 (evicted).

  The orchestrator only fetches. On a stop notice it re-checks its liveness from the toon
  addressbook, and either starts the watcher again or reports why it can't.
- **Shutdown** stops the watcher by its address, then unregisters it.
- **Liveness is read from machine output:**
  - an orchestrator reads its own liveness, and others', from `sandesh addressbook --format toon
    --fields address,status,listening`, for the role's address passed explicitly. `sandesh status`
    follows `$SANDESH_ADDRESS`, which direnv sets to the Mainline address in every session started from
    the directory, so a Track can't use it for its own liveness;
  - never from the human table.
- **Version floor.** sandesh-pi refuses a `sandesh` CLI older than 0.4.0, so the installer's
  `sandesh` probe carries that floor, with `uv tool upgrade sandesh-relay` as the remediation.
- **No `sandesh init` on a fresh machine.** `sandesh setup --project` then `register` work on a fresh
  store without it.

Implemented by CR-MDB-047.

### D21 — Crucible 0.3.0: the connection is project configuration, and every test run goes through the client

**User rulings 2026-10-13**, at the gap analyses of CR-MDB-057 and CR-MDB-056, after Crucible 0.3.0
(released 2026-10-10, Crucible #1432) was installed and measured through its clients' own `--help`
and envelopes.

**The connection and the gate are configuration.** Crucible 0.3.0's clients no longer read
`$CRUCIBLE_URL` (or arduino's `$CRUCIBLE_BASE`); a client reaches the board `[client] url` names in the
first `crucible.toml` declaring a non-empty one — the project's, then the install's — and refuses to run
when neither declares one: there is no default board (Crucible #1445; restated for Crucible 0.5.0 by
CR-MDB-108, Crucible #1619).
`gate-run` reads the steps a project never runs from `crucible.toml` `[gate] skip`; an explicit `--skip`
replaces the declaration.
- **`init` writes one `crucible.toml`**, at the root beside the root `.env`, declaring
  `[gate] skip = ["push", "pr", "ci"]` (a monorepo sub-project gets none: the client resolves the project directory
  to the repository root, which holds the project's only `CRUCIBLE_PROJECT_KEY`, measured 2026-10-13): `push` would push
  the branch the gate runs on (a release branch's push fires the release rehearsal); `pr` would open a pull request, which
  a git-flow project that merges directly never has; and `ci` watches that pull request's checks, so the gate would block
  until `ci_timeout` (CR-MDB-104 §S2). It writes no `[client]` table, so the project's
  board is the one the install's `crucible.toml` declares. Model B's own repository tracks one too.
- **Model B never steers a client through the environment,** in a skill, a scaffolded file or a test.
  A test that needs a stub board writes the stub's address into the project's `crucible.toml`.
  *Amended 2026-12-08 (user ruling, CR-MDB-084's pre-review):* a client's own toolchain and
  project-directory keys, set in the project's `.env` and loaded by direnv, may be named by a stack and
  by `init`'s Setup section (the arduino client's `ARDUINO_FQBN`, `ARDUINO_CLI` and
  `ARDUINO_CRUCIBLE_PROJECT_DIR`, §D25's 2026-12-08 amendment). The board's address and every other
  connection setting stay out of the environment.
- **The project metadata map** (`project-meta`, a copy of the project's `.env` facts on the board) is
  kept current by a setup task in the root `AGENTS.md`'s Setup section: once the key is filled, the
  orchestrator mirrors the registry keys with `project-meta --set`, and re-runs it when `.env` changes.

**Every test run goes through the stack's client, the orchestrator's included.** A targeted iteration,
a single file, a one-test filter, a regression and the pre-merge gate's own runs (empty `HOME`, a second
interpreter through `--python`) are client runs. Never a runner invoked directly; a runner the client
cannot drive is a client gap raised with the orchestrator; a brief that says otherwise is refused and
escalated. The blocking hooks keep an escape hatch, `ALLOW_RAW_<RUNNER>=1`, as the cargo and mvn hooks
already do; an agent uses it only with the orchestrator's approval. The hooks are a deterrent, not a
boundary: the permission policy is the boundary (CR-MDB-049).

**The raw-HTTP text in the Crucible skill bundles** is retired in two parts: the register, unregister
and board-inspection `curl` examples become client verbs (CR-MDB-057); the hand-run-and-ingest path —
run a runner, then post its report through inline `urllib` — is removed with the test-run rule
(CR-MDB-056).

**AMENDED 2026-10-13 (user rulings at CR-MDB-056's gap analysis):**
- **The raw-runner guard is strict.** It flags a runner invocation in any code span or fenced block,
  except on a line that states a prohibition (never, do not, not). A text that describes what a
  client runs says so in plain words, not in a code span.
- **The guard's reach** is the skills (the `crucible-report-*` bundles included), the contracts,
  `AGENTS.md`, the generator's templates and stack files, and the rendered definitions. The memory
  templates are outside it: CR-MDB-060 turns them into knowledge facts and carries the rule for the
  java references.
- **Model B's own hooks.** Model B's installation is rebuilt from the canonical tree (a development
  install, `uv tool install --reinstall <canonical model-b>` then `modelb-axi --reinstall` — the user's
  steps; nothing is released) so the deployed hook scripts and skills are the current ones. Model B's
  own project wiring (`.pi/extensions/`) is then compiled for its stack and committed as a chore,
  holding only hooks whose scripts are deployed: a `closed` hook whose script is missing blocks every
  shell call. After any CR that changes a hook script or adds one merges, the user redeploys and the
  wiring is recompiled, before the next session in the repository.

**AMENDED again 2026-10-13 (user rulings at CR-MDB-056's spec pre-review):**
- **The prohibition exemption is narrowed.** A guarded line escapes the raw-runner guard only when a
  whole-word prohibition ("never", "do not", "must not", "not") governs the runner span — earlier in
  the same sentence. A fenced-block line is judged on its own.
- **`auto-ingest` is for recovery only:** re-ingesting a report a client run produced when that run's
  ingest failed. It is never the second half of a run made outside the client.
- **The rule's reach.** It binds agents and the orchestrator. A CI workflow and the no-mistakes gate's
  own test step run outside any agent session and are outside it. The client gaps it exposes — the
  python client drives `unittest` only; `bun-crucible.py test` takes no test-name filter — are raised
  with Crucible.
- **The change is split by the 13-point cap:** CR-MDB-056 (the rule, the stack files, the skills, the
  hand-run path, the guard), CR-MDB-062 (the python and bun blocking hooks, `init` refusing a hook
  whose script is not deployed), CR-MDB-063 (the test-interpreter probe).

Implemented by CR-MDB-057 and CR-MDB-056.

**AMENDED again 2026-10-13 (user rulings at CR-MDB-062's gap analysis):**
- **Where a blocking hook applies.** A test-runner hook blocks only inside a project of its stack. That
  is when one of the stack's markers sits in one of three places:
  - the shell call's working directory;
  - a parent of it, up to and including its git root;
  - a directory a few levels below that git root.

  Without a git root, the working directory and its parents are checked. Measured case: Sandesh's bun
  package sits in `integrations/pi/`, and a Pi shell call's working directory is the session root, so
  a check of the working directory and its parents alone would never fire. The rule is the same for
  all four runner hooks: python, bun, cargo and mvn. It never loosens what the cargo and mvn hooks
  blocked before (wording corrected at CR-MDB-062's spec pre-review, F3).
- **The runner set grows by three python forms**, in the guard and the hooks alike, which stay in
  parity:
  - an attached `-m` (`python3 -munittest`);
  - `uv run python …`;
  - a test file run directly (`python3 tests/test_x.py`, the incident form).

  `make test`, `mvn install`, `vitest` and `jest`, and indented code blocks, stay outside it (`vitest`: §D25 brings
  it in for bun projects; CR-MDB-066).
- **All four runner hooks share one convention:**
  - a command position past `VAR=value`, `env` and its options, `timeout`, `nice` and `time`;
  - the marker rule above;
  - a block reason naming Crucible's manifest, the stack's client and its run verbs, the escape hatch
    (used only with the orchestrator's approval) and the client's known gaps, with no stale reference.

  Each hook stays a self-contained script, as CR-MDB-015 made them; a parity test keeps their
  verdicts in step with the guard's.
- **`init` refuses** to emit any hook whose script is not in the deployed store, before the first
  write, naming `modelb-axi --reinstall`.

Implemented by CR-MDB-062.

**AMENDED 2026-10-14 (user rulings at CR-MDB-063's gap analysis):**
- **A python project's test interpreter is its own `.venv`.** The python client runs tests under
  `$PY_CRUCIBLE_PYTHON`, else `<project>/.venv/bin/python`, else the `python3` running it, and that
  interpreter needs `xmlrunner` (and `coverage` for `--coverage`) (superseded by CR-MDB-117, 2026-12-07:
  Crucible 0.5.0's client streams unittest itself, so the interpreter needs Python 3.12 or later and
  `coverage` only for the coverage runs; the route installs `coverage` alone, and the installer probes
  only the `PATH` `python3`). A system or uv-managed interpreter
  refuses a package install (PEP 668, measured on Arch and on uv's own interpreters, `--user`
  included), so the route is a virtual environment in the project: `uv venv --python 3.14`, then
  `uv pip install unittest-xml-reporting coverage`. The installer names that route and no longer
  offers a `pip install` into the `PATH` `python3`; `init`'s Setup section carries it as a task for a
  python project.
- **The test interpreter is checked at bootstrap, not at install.** The installer runs from any
  directory, so a per-project `$PY_CRUCIBLE_PYTHON` is not its to judge. Bootstrap, in a python
  project, resolves the interpreter as the client does and reports a missing module with the route.
- **Every stack's client needs `python3` on `PATH`.** Each Crucible client is a Python script run as
  `python3 <client>`, so the `PATH` `python3` check covers every selected stack, not only python. Its
  remediation is `uv python install --default 3.14`, which also puts `python3` on `PATH`;
  `uv python install 3.14` alone adds only `python3.14`. The `python3` interpreter that §D22 records
  for the deployed scripts is a separate check.
- **A dead recorded interpreter makes the install outdated.** When the interpreter `install.toml`
  records is missing or no longer accepted, the `already_installed` envelope's `freshness` reads
  `outdated` and an `interpreter` field names the recorded path and why it was rejected.


**AMENDED 2026-10-30 (user rulings at CR-MDB-066's gap analysis):**
- **More command positions,** in the guard and all four runner hooks alike: past `!`, `{`, `if`, `then`,
  `else`, `elif`, `while`, `until` and `do`; past `command` (with `-p`) and `time -p`; an unquoted backquote
  opens a command position (a quoted argument is still never one); an arithmetic `$((…))` or bare `((…))` is
  skipped before the heredoc check.
- **The package managers' test script** is a runner in a bun project: npm `test`/`tst`/`t` and
  `run`/`run-script test`, pnpm `test`/`run test`, yarn `test`/`run test`, each `run` form also with
  `test:<name>`. Only `bun run --filter <pkg>` (any number of filters) is caught as the workspace form.
- **Vitest** is a runner in a bun project: bare or by path, and after `bunx`, `bun x` or `npx` (`--bun` allowed
  after `bunx`/`bun x`). The bun hook's block reason tells a project whose runner is not `bun test` to run its
  suites with the client's tier verbs; the client's `regression` gap for such projects is raised with Crucible.
- **The marker walk** reads one directory listing per directory in all four hooks, with a by-name fallback for
  a directory that can be searched but not listed.
- **A source-identity check** keeps the four hooks' hand-kept parser copies identical, beside the verdict
  parity test; each hook stays a self-contained script.
- **The other `block-*` hooks** harden their payload check as the runner hooks do, and the stale
  `ORCHESTRATOR-RULES.md §5` reference names the `model-b` skill's close-out instead.
- **A shared installer's offer** names every stack it covers, and a stack whose tool the shared install
  provided gets no `absent` warning; all of it stays in one CR (no split).

Implemented by CR-MDB-066.

### D22 — The published Python floor is 3.14

**User ruling 2026-10-13.** `modelb-axi` declares `requires-python = ">=3.14"` from release 1.0.0
(it declared `>=3.11`, set for `tomllib`). The floor is a public contract: pip and uv install the
package only on an interpreter that meets it, and the hook scripts run under the user's own
`python3`. With the floor equal to the development default, the pre-merge gate needs no
second-interpreter run.

**The floor reaches the scripts through a recorded interpreter (user ruling, same day).** The hook and
tool scripts are not run by `modelb-axi`'s interpreter: they carry `#!/usr/bin/env python3`, and the
Pi shim and the skills run them directly, so they get whatever `python3` comes first on `PATH` — on a
long-term-support distribution often 3.11 or 3.12. So:
- the installer records an interpreter that meets the floor — `python3` on `PATH` when it does, else
  `uv python find 3.14` — and fails preflight, naming `uv python install 3.14`, when there is none;
- the deploy step writes that interpreter into the shebang of every deployed script whose first line
  is the python shebang, and the manifest records the rendered bytes' hash;
- every documented invocation runs a deployed script directly, never through `python3`.
- the interpreter is required: with none that meets the floor the installer refuses, and
  `--allow-missing-capabilities` does not override it (scripts deployed unrendered would bring the
  problem back); a virtual environment is never recorded (user ruling at CR-MDB-064's pre-review).
- the verdict when no candidate is accepted stays in the four-value vocabulary: `outdated` only when
  `python3` on `PATH` runs and reports a version below the floor; `absent` otherwise — no `python3`,
  a `python3` that cannot report its version, or one at or above the floor that is rejected (a
  virtual environment, whitespace or an over-long path) — with the reason naming the rejection
  (orchestrator rulings during CR-MDB-064, confirmed at its VERIFY).

Implemented by CR-MDB-064.

### D23 — Browser handling is a global skill; a frontend project's services skill is generated

**User rulings 2026-10-15, on Crucible #1456, #1457 and #1458.** They supersede CR-MDB-061's shape of
2026-10-10 (a Pi-package tool plus a Chrome extension, with a `Model B - {project}` tab group).

- **The browser handling is one global skill,** deployed like every Model B skill. It drives
  `chrome-devtools-axi` attached to the user's running Chrome (auto-connect, its bridge on `:9224`),
  never a cold-started Chrome. There is no Pi-package tool, no Chrome extension and no tab group.
  The omp-era CDP relay must not run under Pi: it holds `:9224` and breaks the bridge.
- **It serves frontend projects only:** a node or bun server with a browser UI, alongside Lavish
  design docs. Their services skill calls it for every tab.
- **The project type is a registry key, `PROJECT_TYPE`** (`frontend` or `backend`), asked at `init`
  and `migrate`.
- **A frontend project's services skill is generated** by the scaffold from project parameters
  (the dev server, its pages, Lavish, what to leave alone, the teardown order), and regenerated by
  `migrate`.
- **A backend project's services skill is its own,** written by hand. The scaffold neither generates
  nor manages it, and leaves it alone at `init` and `migrate`.
- **Placement:** the global skill in release 1.0.0 (CR-MDB-061); the project type and the generator
  in release 1.1.0 (CR-MDB-074), beside `init` (CR-MDB-050) and `migrate` (CR-MDB-055).

**User rulings 2026-10-16, at CR-MDB-061's gap analysis:**

- **The skill is `chrome-ui-relay`** (display title Chrome-UI-Relay). It is not the omp-era CDP relay,
  which must still never run under Pi.
- **One `chrome-devtools-axi` session per project:** `CHROME_DEVTOOLS_AXI_SESSION` is the project's
  `PROJECT_TOKEN`, so each project gets its own bridge, port and state, and one project's `stop` never
  ends another's bridge.
- **The browser is detected at run time only.** The installer gains no Chrome requirement row. The
  skill treats a bridge that cannot attach (no browser, remote debugging off, a held port) as its
  browser steps skipped, naming the cause and the fix. This supersedes the 2026-10-10 ruling that the
  installer detects the browser.
- **No valid session name, no browser steps.** With `PROJECT_TOKEN` absent, invalid for the tool
  (`[A-Za-z0-9._-]{1,64}`) or `default`, the skill skips its browser steps and asks for the token. It
  never falls back to the shared default session.
- **A tab is the skill's only if it opened it through the current bridge,** recorded from the ids its
  before/after `pages` lists show as new. Tab ids reset with every bridge, so after a restart a tab on
  a project URL is not opened again and is never selected or closed; shutdown reports it for the user
  to close. The user's tabs are never touched, whatever their URL.
- **Waiting for Chrome's connection prompt (user ruling 2026-10-16, Crucible #1467).** Chrome asks
  the user to accept each new remote-debugging connection. `chrome-devtools-axi` waits for its bridge
  to attach for `CHROME_DEVTOOLS_AXI_BRIDGE_TIMEOUT_MS` (30 s by default), then answers
  `BRIDGE_NOT_READY` ("the attached CDP target appears to have gone away"); the next call kills that
  bridge and opens a new connection, which raises a new prompt. So the skill never retries: it warns
  the user before the first call and runs every call with a 2-minute bridge wait, one connection and
  one prompt. A call that still fails skips the browser steps, as before.
  Rulings at CR-MDB-076's pre-review (2026-10-16): `chrome-devtools-mcp` abandons a pending connection
  after 60 s and opens a new one, so the warning asks the user to accept within about a minute, and
  to accept again if Chrome asks again; and after a `BRIDGE_NOT_READY` skip, and at a shutdown whose
  bootstrap skipped, the skill runs `stop` once (it never starts a bridge), so no stray bridge raises
  a late prompt.
  At CR-MDB-076's VERIFY (2026-10-16): the shutdown `stop` follows only a `BRIDGE_NOT_READY` skip —
  with no valid session name shutdown runs no call, since a `stop` would reach the shared default
  session's bridge; and the warning goes before a shutdown only when it runs a call other than `stop`.

### D24 — The Sandesh extension's tools are allowed in the generated permission policy

**User ruling 2026-10-16, after a shutdown hung.** The generated per-project policy
(`modelb_axi/permission_policy.py`) allowed no Sandesh tool, so each first use per session raised a
permission prompt (`"*": "ask"`). An unattended shutdown waited on the prompt for `sandesh_notify_stop`
until the session was force-quit (pi-permission-system log, 2026-10-16 00:13:28 → 00:28:11 UTC;
Sandesh #1472). The policy allows the Sandesh extension's tools by exact name, derived from the `sandesh-pi`
requirement row as `dispatch` and `lean-ctx` already are; `sandesh_archive` and `sandesh_unarchive`
keep asking. Implemented by CR-MDB-077.

**User rulings 2026-10-16, at CR-MDB-077's gap analysis:**

- **The row lists what the extension supplies.** The `sandesh-pi` row's `tools` names all sixteen
  tools the extension registers, archive and unarchive included, because the field means "the tool
  names the provider supplies". The policy allows the row's tools minus an explicit ask-set that
  `modelb_axi/permission_policy.py` names.
- **`modelb-axi agents` re-renders the policy.** An existing project gets a changed policy from the
  verb that already re-renders its Pi agent definitions, under the same ownership rules; `init`
  must never be re-run on an existing project. Without it, only new projects would get a policy
  change.

### D25 — Stacks carry build, test and packaging only; a project's own services are its own

**User rulings 2026-10-18, on Arduino App Lab's proposal** (`PROPOSAL-go-stack-and-bun-frontend-generality.md`:
a Go backend in a Wails desktop shell, a Bun/TypeScript browser frontend, and backend services the
frontend consumes).

- **Model B's scope in a stack is build, test and packaging.** A stack file carries what holds for
  every project on that runner. Frameworks (React, VanJS, Wails) and one project's architecture are
  out of it: they live in that project's `AGENTS.md` or knowledge store. Crucible works at the same
  level — test results and coverage, never the framework.
- **One `frontend` project type, never split by stack combination or framework.** Three settings stay
  independent: `PROJECT_STACKS` (runners, clients, hooks, agents — a list, so combinations need no
  new type), `PROJECT_TYPE` (whether bootstrap and shutdown run a dev server with a browser UI) and
  `RELEASE_TARGETS` (packaging). What varies between frontends — the dev-server command, where its
  port comes from, the packaging — is a parameter or a release target. A Go + Bun + Wails project is
  `PROJECT_STACKS=go,bun`, `PROJECT_TYPE=frontend`; Wails is a shell with no test runner, so it is not a
  stack (the 2026-09-22 VS Code ruling, §D16).
- **`go` becomes a generated stack.** Its Crucible client, `go-crucible.py`, is Crucible's to author
  first: Model B ships, vendors and maintains no client. The client runs Go's tests and translates
  their output, compile errors and coverage into what Crucible ingests; the Model B `go` CR waits on it.
- **`bun.toml` holds only what holds for every Bun project.** Its Sandesh-specific text (the `sandesh`
  CLI shim, `pi.exec` mocks, argv mapping, the `integrations/pi/` default) leaves Model B entirely and
  lives in Sandesh's own project — never in a memory template, which `init` copies into every project
  of the stack. Crucible's rendered bun agents carry that text today; they are corrected when Crucible
  re-renders with `modelb-axi agents`. The stack presumes no test runner: a project may declare
  another runner on the Bun runtime (Vitest under Bun), and the stack names the runner the project
  declares. Release 1.0.0.
- **In a bun project the bun hook stops direct Vitest runs and the workspace-filter forms**
  (`bun run --filter <pkg> test`, `vitest`, `bunx vitest`, `bun x vitest`): they bypass the client.
  `vitest` leaves CR-MDB-062's non-goals for bun projects. Release 1.0.0 (CR-MDB-066).
- **The generated services skill starts one dev server.** A frontend project's other services — its
  own backends, services it consumes, the backends its integration tests need — are project-specific.
  The integration rule is unchanged: a seam crossing a network or vendor boundary is proven against the
  real backend, which the project's own services bring up.
- **A project's dependency services are declared, and Model B runs them** (user ruling 2026-10-19, on
  a shared tool that had absorbed one project's database teardown). The services a project depends on
  are the project orchestrator's to define, never hoisted into a shared skill, stack, template or tool.
  Nearly every project has dependency services to bring up, so the mechanism is expected in every
  project, of either type, and is not an option: bootstrap and shutdown always run its start and stop
  steps, and an empty section starts nothing. Model B provides the means, generic to every project: a section of the project's configuration
  where its orchestrator declares each service it needs started or stopped, with a description of what
  it is for and the commands (or the described action) that start and stop it; and utility scripts
  that register a service, remove one, and run the declared start and stop sequences, which bootstrap
  and shutdown call. The orchestrator registers and removes services through those scripts at any
  point in the project's life. The scripts are Model B's but live in the project's own folder: `init`
  drops them in at scaffold time (and `migrate` into an existing project), beside the configuration
  section, created empty; a re-run updates Model B's scripts and never the declarations. Living in the
  project is what keeps them free of permission prompts: the project's rendered permission policy
  allows its own scripts by path, so starting and stopping services asks nothing and no global
  allowance is widened (the strict per-project policy of CR-MDB-049 names them). This replaces
  hand-written skill-and-script pairs as the way a project brings up its own services. Crucible's
  hand-written `crucible-bootstrap-services` stays the precedent for the split: one dev server is the
  generated skill's, the rest are the project's declarations. A shared tool that needs a project's
  service at its teardown runs the project's own command and names no project. Release 1.1.0
  (CR-MDB-074).
- **`migrate` changes existing files incrementally.** For every file it touches (`.env`, `.envrc`,
  `.gitignore`, `AGENTS.md`) it only adds: Model B's lines sit in a marked managed block that a re-run
  updates and nothing else; a project's own lines are never altered or removed (an `.envrc` that loads
  the project's own environment keeps it, with `dotenv` added only when missing); a key present with a
  different value is reported, never overwritten; a secret already in `.env` stays where it is, with
  a note that Model B keeps secrets in `.env.local`.
- **Placement:** the `bun.toml` change in release 1.0.0 (CR-MDB-079); the `go` stack in 1.1.0
  (CR-MDB-080), beside the project type (CR-MDB-074) and `migrate` (CR-MDB-055), which App Lab's
  onboarding needs.

**AMENDED 2026-10-30 (user rulings at CR-MDB-079's gap analysis):**
- **No stack file names one project.** A guard over every `generator/stacks/*.toml` keeps project-specific
  terms out; `arduino.toml` and `quarkus.toml` are named exceptions until CR-MDB-084 and CR-MDB-087 make
  them general, and both move into release 1.0.0, wave 2, after CR-MDB-079. An exception whose text is
  already gone fails the guard, so the list cannot go stale.
- **The workflow's own tools are its vocabulary, never a project's.** Sandesh (messaging) and Crucible
  (test reporting and the board) are Model B's own tools, built to work with every kind of Model B
  project; with lean-ctx and the Pi extensions Model B relies on (pi-permission-system, pi-subagents,
  pi-lens, the process and web-search packages, sandesh-pi) they meet the workflow's context-management
  and security requirements and provide the functionality Model B projects need — sub-agent dispatch and
  worktree isolation, supervised background processes, the wake path, the permission policy. Their names, CLIs, environment variables and tools stay named in any stack,
  skill or template that needs them, and the guard never flags them — Pi itself and its extension API
  (`pi.exec`, `registerTool`, `ExtensionAPI`) included. What leaves `bun.toml` is one project's
  architecture — the Sandesh Pi extension's own test design — and the guard flags only the terms that are
  that project's (the CLI-mapping table and exact-argv assertions, TypeBox schemas, Sandesh-core, a named
  default package dir such as `integrations/pi/`).
- **The bun stack is runner-neutral and names the client's 0.4.0 surface:** `test` runs the project's
  declared `crucible.testScript`, else Bun's own runner; a Vitest target declares
  `crucible.reportPath.<target>`; a workspace package's `module` run is `--package-dir <package>` running
  its declared `test:module`. The stack names `crucible.toml` for the package dir but not its key (the
  key is Crucible's), and no environment variable (Model B never steers a client through the
  environment, §D21). Bun's process-wide module-mock leak stays out: it belongs to one runner.
- **The bun hook's reason** takes Crucible's interim line (#1500): "`test` runs the project's declared
  test script (`crucible.testScript`), else `bun test`; `regression` runs `bun test`. A project whose
  runner is another runs its suites with the tier verbs." The 0.4.0 doc-sync CR rewords the `regression`
  half once CR-CRU-222 ships.

Implemented by CR-MDB-079.

**AMENDED 2026-11-18 (user rulings, on the projects the arduino and quarkus stacks were written from):**
- **Agent definitions and skills are stack- and tool-oriented, and name no project.** Every agent
  definition, skill, stack file, template and generated file Model B ships speaks of a stack (its
  runner, client, build and packaging) and of the workflow's tools, never of a particular project. The
  tools are Crucible, Sandesh and lean-ctx, and the Pi plugins Model B relies on: SoL-Pi (§D28),
  pi-permission-system, pi-subagents, pi-lens, the process and web-search packages and sandesh-pi
  (§D25's 2026-10-30 amendment). Naming them is never naming a project. What one project needs is the job of that project's own orchestrator, within
  that project's scope, once Model B has set it up or scaffolded it: its `AGENTS.md`, its registry and
  configuration, its knowledge store. This holds for every CR, a stack Model B builds from another
  project's material included (CR-MDB-102's electronics stack among them).
- **Model B owns no part of a project a stack was written from.** The firmware project behind
  `arduino.toml` was a template for Arduino firmware development and for the electronics stack and
  workflow, used as guidance only; the Java project behind `java-stack` and `quarkus.toml` stands the same
  way.
- **No agent, skill, stack file, template or generated definition names such a project or hardcodes
  anything of it:** its name, directory, change-request ids, design documents, libraries, constants or
  architecture. Its specifics leave Model B and go nowhere: they are not carried into that project's
  `AGENTS.md` or knowledge store, and the project is not told. An example a stack needs is generic.
- **The stack-file guard flags such a project's terms** once CR-MDB-084 and CR-MDB-087 have made those
  stacks general; the same holds for the electronics stack (CR-MDB-102).

**AMENDED 2026-12-08 (user rulings, CR-MDB-084's gap analysis):**
- **A stack's per-project toolchain settings are its Crucible client's own environment keys.** The arduino
  stack names `ARDUINO_FQBN`, `ARDUINO_CLI` and `ARDUINO_CRUCIBLE_PROJECT_DIR`; a project sets them in its
  root `.env`, which direnv loads. They are Crucible client configuration, not Model B registry keys: no
  schema row and nothing asked at `init`, which only adds a Setup task naming them. §D21's rule against
  steering a client through the environment is amended for them (2026-12-08).
- **An Arduino project's version source is the release target `arduino:<file>:<MACRO>`**, the one
  `#define <MACRO> "X.Y.Z"` line of `<file>`: versioned and checked against the tag like every versioned
  target, publishing nothing and never stamped.

**AMENDED 2026-12-09 (user rulings, CR-MDB-087's gap analysis and spec pre-review):**
- **A stack skill's references may teach the technologies commonly used on its stack**, each stated as what
  to do when the project uses it (reactive Mutiny, MongoDB or Hibernate with Panache, Redis and RediSearch, a
  schema registry, Kafka, SSE on the Java stacks). The references are read on demand; what they teach is never a
  requirement on a project that does not use the technology.
- **A stack file carries build, test and packaging, and the stack's own framework, but no third-party
  technology.** It is rendered into every agent of every project on the stack, so it holds only what binds them
  all: for `quarkus.toml`, Quarkus itself (CDI, configuration, REST, Panache, Mutiny, never blocking an event-loop
  thread); MongoDB, `@BsonProperty`, Redis and Kafka leave it for the references. This is the bun rule: React and
  a DOM environment stay out of `bun.toml`, and a bun stack skill could teach them conditionally.
- **One project's architecture leaves both**, as amended 2026-11-18: its classes, services, data model,
  endpoints, conventions and helpers go nowhere, and the generality guard reads every stack file, stack skill,
  template and rendered definition.

### D26 — Each role runs the tests its phase needs; only the gate measures coverage

**User rulings 2026-10-28**, on wide test runs by phase agents in every project that adopts the
workflow.

- **RED, GREEN and FIX run only their own tests:** the cycle's RED tests and the tests of the files
  they change, with the narrowest selection the stack's Crucible client offers. Never the whole suite,
  with or without coverage: a wider run adds nothing that VERIFY and the gate do not already do.
- **A whole build unit is not a phase agent's scope** — a crate, a Maven module, a package — even when
  the cycle changes its public API. A break elsewhere in it is VERIFY's to find.
- **VERIFY runs the whole suite without coverage,** in branch verification only; its spec pre-review
  still runs nothing. It is the independent cross-check of the branch: a break outside the cycle's own
  tests shows there, before the gate.
- **The orchestrator's pre-merge gate stays the only coverage run,** and the only run that gates the
  merge.
- **A brief never widens a phase agent's runs.** A wider run is an extra proof step, which a brief
  never adds, and a brief names no test list: the agent's definition chooses its tests.
- **Each rung's verbs come from the stack's Crucible client.** Where a client cannot narrow a phase
  agent's run, the stack file says so as a client gap and the agent runs the narrowest selection there
  is; Crucible owns closing the gap.

**AMENDED 2026-11-27 (user rulings, relayed by Crucible #1704; superseding this section where they
differ): the gate and VERIFY are scoped per CR, and the full regression runs on a cadence.** Not in force
until the user approves the rule once Crucible's side is specified; CR-MDB-115 carries it.

- **The per-CR gate is scoped:** it always runs the type check, lint and unit-check, plus the suites the
  project's path-to-suite map selects from the CR's changed paths. A CR that touches shared code (core
  modules, shared client modules, test harnesses, dependency manifests and lockfiles, CI, project
  configuration) gets the full gate instead.
- **VERIFY runs the same scoped set** the gate would, the whole suite only for shared code (user,
  2026-11-27), so a CR runs the whole suite only at a full regression.
- **The full regression runs** at wave close, before a release, and on a cadence set by the project's
  visibility: for a public project, CI's full suite on every develop push; for a private project, a local
  full regression after every N scoped merges (N = 3 to start). **When to run a full regression is the
  project orchestrator's decision, and it keeps the count of N itself; the board keeps no count and never
  warns or refuses** (user, 2026-11-27, Crucible #1706, correcting #1704).
- **Coverage moves to the full regressions** (user, 2026-11-27): measured, and checked against the
  baseline, at wave close, before a release and at the cadence run; a scoped gate measures no coverage.
- **Develop may go red briefly; it is fixed forward.** A test-only break is a chore, a production break a new
  CR, and nothing merges while develop is red.
- **Visibility is recorded at `init`, in Model B's project configuration only** (never `crucible.toml`;
  only the orchestrator uses it, to choose the cadence; Crucible #1706). A public
  project's rendered workflow gains a test job on every develop push; a private project keeps the release
  workflow, whose test job runs on release, hotfix and master pushes, and uses the local cadence (user,
  2026-11-27). Bootstrap compares the recorded value with the repository and stops on a mismatch.

**AMENDED 2026-11-30 (user rulings, CR-MDB-108's gap analysis): the gate takes its coverage source from the
project.** Crucible 0.4.0's `pre-merge-gate` reads the coverage source from the project's own coverage config
when `--cov-source` is omitted, and its python client erases stale coverage data before a coverage run, so
Model B's gate passes no `--cov-source` and clears no `.coverage*` by hand. The `crucible-report-*` bundles,
Model B's to maintain, follow each Crucible release in its doc-sync CR and name no project (§D25).

**AMENDED 2026-12-06 (user rulings on Crucible 0.5.0, #1839 §3, §6 and §10; superseding the 2026-11-27
amendment where they differ): the pre-merge gate stays full; scoping moves to the phase agents' runs.**

- **The pre-merge gate is one full step.** Crucible 0.5.0's `cr-close` refuses a CR whose only gate run was
  scoped, so a scoped run is the agents' and VERIFY's tool, never the merge gate's. The 2026-11-27 scoped
  per-CR gate and VERIFY's scoped set are withdrawn; the regression cadence by visibility, coverage at the
  full regressions, fix-forward and visibility at `init` stand. CR-MDB-115 is rescoped to them.
- **Each cycle tests only what it needs** (#1839 §10): RED, GREEN and FIX test the specification at hand,
  never whole tiers; VERIFY is limited to the feature's scope and its criteria, superseding "VERIFY runs the
  whole suite without coverage"; the full regression at the gate, the release and CI is the backstop.
  CR-MDB-083 carries it.
- **When a project starts scoping, and how it is designed for it** (#1839 §6): scoping pays once the system
  under test has grown; module boundaries drawn at design (domain-driven, one bounded context per module)
  are what make a path-to-suite map hold. CR-MDB-115 carries the guidance.
- **Scope probing** (#1839 §4): a project probes a declared path-to-suite map, checking which suites each path
  actually reaches, and declares its cross-stack couplings: a draft map is committed to develop as a chore,
  probed, and fixed forward. CR-MDB-119 carries it. Amended 2026-12-11 by the user's ruling R5 (CR-MDB-119):
  commit, then probe; a draft map is never probed before it is committed.

**AMENDED 2026-12-11 (user rulings R1–R4, CR-MDB-115's gap analysis; superseding the amendments above where they
differ): no every-N count.** Every pre-merge gate is full and measures coverage, so a private project already runs a
full regression on every merge: the every-N count and its storage are dropped. A public project's release workflow adds
`develop` to its push branches, so a develop push runs only the test jobs. Visibility comes from `--visibility`, else
`gh`, else `private`; bootstrap compares it through `gh` and skips the check when `gh` cannot answer.

## Consequences per CR

| CR | What this DN changes |
|---|---|
| **025** (Pi agent definitions) | Re-specced 2026-09-21 as `CR-MDB-025-pi-agent-definitions.md` against §D13/§D14/§D16; the OMP spec is git history. Delivery: one neutral dict, `_emit_pi()`, structured `[roles.<role>]` TOML, explicit tool map, `model:` verbatim-or-omitted (values empty until the Tier-1 `CR-RND`), asset class `.agents/agents` once user-scope. On Pi skills need no work for the MEASURED reason §D15.1 gives. §D3 boundary applies to `~/.agents/agents/`. No Claude Code emitter (§D14). Roster and hooks unchanged (`pi` present; `_emit_pi` hooks since 015). |
| **020** (client paths) | §D8's never-a-checkout rule is its §S0; the anchor is now real, not aspirational. |
| **018** (discovery) | The manifest exists with six keys; resolution SUCCEEDS, so the unresolved degrade is no longer the expected outcome. |
| **019** (hook runtime) | Re-scoped 2026-09-21: §S3 (opencode emitter) struck; keeps the status-contract re-pin and the arduino marker. The Pi emitter's runtime is CR-MDB-030. |
| **024** (rust) | Its four definitions are generated into `generator/agents/` and reach Pi the way every stack's do — rendered per project by `init` into `.pi/agents/` (§D17); nothing under `~/.claude/agents/` is superseded (§D14). |
| **014** (installer) | Deploys **no** agent-definition class (§D17 — agents are rendered per project by `init`, superseding the CR-025 §S4 asset class this row once named); gains `pi install` orchestration for the package (CR-029 §S4). CR-033 fixes `target_root`, atomic writes and the unmanaged-file clobber first. |
| **012** (release) | The release gate must prove Pi resolves an emitted definition by name (`list_agents` via archimedes). §D15.2 adds a publication step for the Pi package (extensions + skills): tag, `pi install …@<version>` (CR-029 §S5). No byte-identity gate (§D14). |
| **NEW CR — CR-MDB-029** | Authoring the Pi package itself per §D15.2: `package.json` `pi` manifest, `extensions/` (the CR-026 watcher per §D15.3; hooks currently emitted per-project by 015), `skills/`. **Agent definitions cannot ride it** — Pi packages carry only extensions/skills/prompts/themes — so the split is: package = extensions + skills; installer = tool scripts; `init` = agents, per project (§D17). (The number 027 this row once reserved was consumed by the dispatch decision CR.) |
| **039** (worktree isolation) | §D19: the Model B Pi package routes each dispatch into its CR's worktree through pi-subagents' workspace seam, and `modelb_worktree_enter`/`_exit` confine the orchestrator's own writes via `WF_WORKTREE_ROOT`. |
| **057** (Crucible 0.3.0 doc-sync) | §D21: `init` writes `crucible.toml` with `[gate] skip`; no client is steered through the environment; the `project-meta` setup task; the register and board-inspection `curl` text becomes client verbs. |
| **056** (test runs through the client) | §D21: the rule binds agents and the orchestrator; blocking hooks keep the `ALLOW_RAW_<RUNNER>=1` escape hatch; the hand-run-and-ingest path is removed. |
| **062** (blocking hooks) | §D21 amended: python and bun hooks; `init` refuses a hook whose script is not deployed. |
| **063** (test-interpreter probe) | §D21 amended (2026-10-14): the project `.venv` route, the bootstrap check, `python3` on `PATH` for every stack's client, and `freshness` with a dead recorded interpreter. |
| **064** (Python floor) | §D22: `requires-python >=3.14`. |
| **074** (project type) | §D25: one `frontend` type; the generated skill starts one dev server (its port in a config key or pinned on the command); a project's dependency services are declared in its configuration by its orchestrator, registered and removed through Model B utility scripts that `init` drops into the project, which bootstrap and shutdown call to start and stop them. |
| **055** (`migrate`) | §D25: every touched file changes incrementally, Model B's lines in a managed block. |
| **NEW — CR-MDB-079** | §D25: `bun.toml` general to every Bun project. |
| **NEW — CR-MDB-080** | §D25: the `go` generated stack, after Crucible's `go-crucible.py`. |
| **NEW — CR-MDB-083** | §D26: the test-scope ladder in the sub-agent procedure, the generated definitions, the stack files, the `crucible` skill and the brief rules; each stack's verbs from its Crucible client. |
| **NEW — CR-MDB-115** | §D26 amended 2026-11-27: the scoped gate and VERIFY, the regression cadence by visibility, coverage at the full regressions, visibility recorded at `init`, CI on develop pushes for a public project. Rescoped 2026-12-06: no scoped gate or VERIFY set; gains when to start scoping and design for module boundaries. Rescoped 2026-12-11 (R1–R4): no every-N count; visibility settled from `--visibility`, else `gh`, else private; `develop` added to a public project's release workflow; bootstrap's visibility check; fix-forward. |
| **083** (amended 2026-12-06) | §D26: each cycle tests only what it needs; VERIFY limited to the feature and its criteria. |
| **NEW — CR-MDB-119** | §D26 amended 2026-12-06: scope probing of a declared path-to-suite map (amended 2026-12-11, R5: committed as a chore, probed, fixed forward). R7: every agent learns a tool by running it, never by reading its source. |

## Open, deliberately not decided here

- Whether `hermes`/`opencode` should also receive agent definitions. (`pi` is now decided — §D17.)
  They are present on this machine but Model B has never emitted definitions for them, and
  nothing yet establishes their frontmatter contracts. Out of scope until a CR needs it — and
  CR-MDB-031 removes them from the roster until one does.

### D27 — The process tool and the read-only web tools are allowed in the generated permission policy

**User rulings 2026-10-29, after a research sub-agent raised a run of permission prompts.** The
generated per-project policy (`modelb_axi/permission_policy.py`) allows tools by exact name and asks
about the rest (`"*": "ask"`). Three tools the workflow uses were not in it: `process`, which
supervises long runs (full test suites, the pre-merge gate, builds), and `web_fetch` and
`web_search`, which read the web during research. Each first use per session raised a prompt.

- **Permissions are set per project, never globally.** The change goes into the policy Model B
  generates for each project, never into the user's global
  `~/.pi/agent/extensions/pi-permission-system/config.json`, which Model B does not write
  (CR-MDB-038 §S3).
- **Every project gets them, at scaffold and at migration.** `init` renders the policy for a new
  project. `modelb-axi agents` re-renders it for an existing one (§D24). Any later migration verb
  renders it through the same function.
- **The tools come from requirement rows.** As for `dispatch`, `lean-ctx` and `sandesh-pi` (§D24),
  the policy allows the tools of declared requirement rows and never restates a tool name. `process`
  is supplied by `@mjakl/pi-processes`, and `web_fetch` and `web_search` by `@ollama/pi-web-search`.
  Both are third-party Pi packages: the installer names their remediation and never installs them.
- **`bash` is allowed, and removed from a lean-ctx project's session** (amended 2026-12-12, CR-MDB-121
  R3/R6; was "`bash` stays on ask"). The policy allows `bash`, so the `bash` rules decide the commands of
  the shells it gates (`ctx_shell`, the process tool). A project extension, `.pi/extensions/modelb-no-bash.ts`,
  removes Pi's `bash` from a lean-ctx project's session, so `ctx_shell` stays the only shell. CR-MDB-049
  keeps only `bash`'s by-command rules.

Implemented by CR-MDB-089. Amended by CR-MDB-121 (2026-12-12): the policy gates every allowed shell
(`shellTools`), declares `python3` a reader (`commandEffects`), allows `bash` and asks about `ctx_call`,
`lean_ctx` and `ctx_execute`.

**AMENDED 2026-10-30 (user rulings; CR-MDB-095):**
- **Every tool that provides the workflow's functionality is allowed by default** in the generated
  per-project policy. Two gaps close: the `worktree` row's tools (`modelb_worktree_enter`,
  `modelb_worktree_exit`, Model B's own Pi package) join the allowed rows, and pi-lens becomes a
  recommended third-party requirement row (code intelligence) whose tools the policy allows. The installer
  names its remediation and never installs it. `bash` stays on ask (superseded 2026-12-12 by CR-MDB-121: see
  the first bullet).
- **Model B trusts the project root it renders into, on Pi.** `init` and `agents` record
  `"<project root>": true` in Pi's `trust.json`: an atomic write that leaves every other entry as it is;
  an existing `false` for that exact root is reported and left unless `--force-managed`. A closer
  ancestor's `false` (the `/home/<user>` shape) is overridden by the root's own entry, as Pi resolves the
  closest entry first. Worktrees under `.worktrees/` inherit it. This reverses CR-MDB-037 §S4's "Model B
  never edits `trust.json`"; the read-only resolver and its warning stay for the cases Model B does not
  write.

**Ruled 2026-10-30 (user, at CR-MDB-095's gap analysis; Pi 1.4.0 and pi-lens 4.4.7 measured):**
- **Only pi-lens's read-only tools are allowed.** Of its 13 Pi tools, three can write to the project:
  `ast_grep_replace` (a structural rewrite), `lsp_navigation` (its rename) and `lens_diagnostic_mark` (an
  inline ignore comment). The worktree write-boundary hook gates only the `write` and `edit` classes, so
  an allowed pi-lens write would pass the boundary unchecked. Those three stay on ask; the other ten are
  allowed (`symbol_search`, `module_report`, `project_report`, `read_symbol`, `read_enclosing`,
  `effective_config`, `lens_diagnostics`, `ast_grep_search`, `ast_grep_outline`,
  `pi_lens_activate_tools`).
- **Model B writes trust only where Pi would not already trust the root.** When Pi's own resolution for
  the root is already `trusted` (an ancestor's `true`, or `defaultProjectTrust` `always`), nothing is
  written and the run reports it unchanged.
- **The write fails safe.** It takes Pi's own lock (proper-lockfile's directory lock,
  `<agent-dir>/trust.json.lock`) with a few short retries. When the lock stays held, or `trust.json`
  cannot be parsed or holds a value other than `true`, `false` or `null`, Model B writes nothing, warns,
  and names `/trust` as the remedy. It never removes a lock it did not take and never overwrites a file
  it cannot read.

**Ruled 2026-11-11 (user, on SoL-Pi #1597, folded into CR-MDB-095):** no-mistakes' pipeline starts `pi` for
each step in its own worktree (`~/.no-mistakes/worktrees/<repo>/<run>/`), and every step must end by
calling `no_mistakes_output`. With no interactive UI, a policy whose default is `ask` refuses that call,
and the gate loops without an outcome ("pi missing output tool" in the step log). That `pi` reads the
user's **global** policy, not the project's. So the generated project policy allows `no_mistakes_output`,
and Model B **reports, and does not write,** the global one: where no-mistakes is present with agent `pi`
and the global policy's default is not `allow` and it lacks `no_mistakes_output`, the verdict is
`missing`, with the one-line remedy (`"no_mistakes_output": "allow"` in its `permission` block) for the
user to apply. The gate guidance names the symptom, so an orchestrator aborts and fixes rather than
reattaching.

**Ruled 2026-11-11 (user, second ruling of the day; CR-MDB-105, placed right after CR-MDB-095):** the
generated project policy also allows SoL-Pi's `update_plan` and `obs_recall` (moved from CR-MDB-098 so they
land in 1.0.0), Pi's built-in `codemode` — each tool a script calls still checked against the policy, which
the CR measures — and the tools of Pi's built-in MCP support: `tool_search`, `list_mcp_resources`,
`list_mcp_resource_templates` and `read_mcp_resource`. A server's own tools (`mcp__<server>__<tool>`) stay
on ask. The one exception is the eda stack (CR-MDB-102, release 1.1.0): an eda project's generated policy
allows the tools of the MCP servers the stack registers in its `.pi/mcp.json` — Perfboard Studio, and
Konnect KiCad for a PCB project — because laying the board out through them is the agents' work.
pi-add-dir's and pi-studio's tools are not added. pi-mcp-extension is no longer used: it replaced Pi's
built-in MCP support.

**AMENDED 2026-11-27 (user rulings, CR-MDB-095's spec pre-review): the `no_mistakes_output` verdict is
reported only where it applies, and it counts toward release readiness.** Where no-mistakes is absent or runs
with an agent other than `pi`, the verdict's row is skipped entirely: no recorded verdict, no capability
contract line, no `init` note. Where it applies, `modelb-axi release-check` reports it as a `local` item, and
a missing one makes the check exit 1, because a gate run under that policy cannot finish.

**AMENDED 2026-11-27 (user ruling): the policy also lets the workflow read the folders its tools read outside
the project, never write there.** The extension's path check asks for every access outside the project folder
that the user's global policy does not allow, and Model B's policy said nothing about paths: in Crucible's
sessions, reads of the installed clients (`~/.crucible/clients/`) and of pi-lens's cache (`~/.pi-lens/`)
prompted. The project policy allows reading `~/.crucible`, `~/.pi-lens` and `~/.agents`; writing outside the
project stays on ask. lean-ctx's read tools (`ctx_read`, `ctx_grep`, …) are extension tools, which the
extension checks in both directions, so allowing the read direction alone does not silence them: how they are
let read there without letting any tool write there is measured at gap analysis. CR-MDB-105 carries it.

**AMENDED 2026-12-07 (user rulings on the permission investigation): the workflow reads outside the project
with Pi's built-in read tools, and Model B asks upstream for a per-tool direction.** The extension's review
log showed that a trusted project's policy does load and is applied: the tools only it allows never asked.
The asks came from four gaps:

- **Model B's own rendered policy was stale.** It was not re-rendered after CR-MDB-095, so the pi-lens,
  worktree and `no_mistakes_output` tools still asked.
- **Tools missing from the policy:** `codemode`, `update_plan` and `obs_recall`.
- **A folder pattern does not match the folder itself:** `/tmp/*` does not match a search rooted at
  `/tmp`, and `~/.crucible/*` does not match one rooted at `~/.crucible`.
- **lean-ctx's tools are checked in both directions,** so they asked even where reading was allowed.

What the user ruled:

- **Reading outside the project:** the workflow's material does it with the built-in `read` and `grep`,
  which are checked in the read direction only. Writing outside the project stays on ask, for every tool.
- **Upstream:** Model B asks pi-permission-system for a way to declare an extension tool's direction
  (lean-ctx's `ctx_read` reads).
- **Order:** CR-MDB-105 runs next, before CR-MDB-117.
- **Model B's own policy** was re-rendered the same day. It is left uncommitted under the CR-MDB-094 rule.

**Further rulings the same day, on CR-MDB-105's spec pre-review (P3, P8):**

- **The upstream request is one, and config-side.** pi-permission-system is asked for a policy declaration of a
  tool's direction, in the spirit of its `commandEffects` (`toolEffects`), with Pi's unverified `readOnlyHint`
  named as an alternative. Nothing is asked of lean-ctx. Filed 2026-12-07 on the user's sign-off of
  CR-MDB-105: gotgenes/pi-packages#1170.
- **lean-ctx's shell is not path-checked, a known gap.** The extension checks a shell-like extension tool as a
  shell only when its `shellTools` setting names it, and no policy names `ctx_shell`. So "for every tool"
  above holds for the file tools only. CR-MDB-105 states the gap, and CR-MDB-121 measures a `shellTools` entry
  for `ctx_shell` and what it would prompt. Closed by CR-MDB-121 (2026-12-12): `ctx_shell` and `process` are
  named in `shellTools`; `python3` is declared a reader; `ctx_call`, `lean_ctx` and `ctx_execute` are asked
  about.

### D28 — SoL-Pi is a Model B prerequisite, reached through its installed entry point

**User rulings 2026-11-04.** SoL-Pi (Pi's context and tool-efficiency extensions; upstream NVlabs/SoL-Pi,
the user's fork anthill-tec/SoL-Pi) manages a project's local configuration, `<project>/.pi/sol-pi.json`,
through its own setup script. Pi loads that file only in a trusted project, so it builds on §D27's trust
write. SoL-Pi is another project: it owns its installer, its checks and its configuration; Model B owns
only the call.

- **SoL-Pi is a prerequisite of every Model B project on Pi.** `init` and `modelb-axi agents` call
  SoL-Pi's per-project setup for the target project; any later migration verb (CR-MDB-055, CR-MDB-082)
  calls it through the same function.
- **Model B reaches SoL-Pi as it reaches Crucible: through what SoL-Pi's installer puts on the machine,
  never a checkout.** SoL-Pi ships an installed, versioned entry point with a light per-project mode
  (`--install <project dir>`; since SoL-Pi #1554, 2026-11-08, `sol-pi-axi setup <project dir>`, the tool
installed with `uv tool install sol-pi-axi`) that writes only the project's configuration: no dependency install, checks
  or audit, no user-wide `pi install`, no backup file left in the project, and distinct exit codes for
  written or unchanged, failed and cancelled. SoL-Pi's full setup stays a one-time step the user runs.
  Model B probes the entry point as a requirement row whose remediation is SoL-Pi's install command, and
  never installs it.
- **Interactive when the user is.** A run without `--yes` passes the terminal through, so the user answers
  SoL-Pi's own prompts. A `--yes` run calls it non-interactively, with SoL-Pi's defaults; Model B never
  prompts on SoL-Pi's behalf.
- **It fails safe.** When the entry point is absent or the call fails, `init` and `agents` warn, report the
  step's outcome in their envelope, and keep their `ok` and exit code.
- **No repository commits its `.pi/sol-pi.json`, Model B's own included** (user 2026-11-11, superseding the
  dogfooding exception of CR-MDB-094 and PRD D5's "Model B commits its own" `.lean-ctx.toml`): `.pi/` and
  `.lean-ctx.toml` are machine-specific, rendered per project by Model B's scaffold (`init`, `agents`) and
  SoL-Pi's setup once a release is installed, and gitignored. In Model B's repository, CR-MDB-094 first moves
  the tests that read or pin the tracked copies; a chore then gitignores and untracks both, once that CR
  closes.

**AMENDED 2026-12-09 (user rulings at CR-MDB-094's gap analysis; reverses CR-MDB-030 §S6's tracked `.pi/`):**
- **The ignored set is the machine-specific renders:** `.pi`, `.lean-ctx.toml` and `.env` (`.env.local` was
  already ignored), with lean-ctx's `.lean-ctx/` cache (added at the pre-review). `init` and `agents` keep them in a marked managed block of the project's `.gitignore`. The
  stack skills under `.agents/skills/`, `crucible.toml` and the release workflow stay committed: the same on every
  machine, and carried by git to every clone and worktree.
- **A worktree gets them by link.** Pi reads a project's extensions, settings, permission policy and
  `.agents/skills` only from the agent's own directory, never a parent's, so a sub-agent rooted in
  `.worktrees/<cr>` would otherwise run without the hooks and the policy. `worktree-flow.py start` links each one
  present in the main tree into the new worktree, relative symlinks, so an `agents` re-render reaches every
  worktree at once. The agent definitions need no link: pi-subagents reads them from the parent session's
  directory.
- **A project that already tracks one is told, never changed:** `agents` names each tracked path the block now
  covers, with the `git rm -r --cached` command that untracks it, and never touches the git index.
- **The opt-out lives in the committed block** (ruled at the pre-review, replacing a `.env` key, which would be
  machine-local once `.env` is ignored): a `# tracked: <path>, …` marker line, seeded by `init --tracked-renders`,
  names the paths Model B leaves out of its block and its report, the same on every clone.
- **`.env` stays ignored** (ruled at the pre-review): a clone recreates it by hand until `migrate` (CR-MDB-082) can;
  the untrack advice says to back `.env` up first and to untrack on `master` and `develop` together, since a
  checkout of a branch that still tracks a file overwrites, then deletes, the local copy.
- **The rendered policy allows reads of the main tree's linked files** (ruled at the pre-review): pi-permission-
  system judges a path once resolved, so a native read through a worktree's link would otherwise ask.

- **SoL-Pi's status is a Model B skill** (user 2026-11-08, relayed as SoL-Pi #1556): SoL-Pi registers no
  status command. A `sol-pi-status` skill reads SoL-Pi's installed surface (its home view) and reports to
  the user; like every Model B surface it never installs or registers SoL-Pi.

The entry point and its project mode are SoL-Pi's to build; Model B's CR waits for them. Pending:
CR-MDB-098 (release 1.1.0) and CR-MDB-101, the status skill (release 1.1.0).

### D29 — Every project verb declares the project's test tools to Crucible, per modality

**User rulings 2026-11-04 (a suggestion the user made to Crucible, relayed as Crucible #1528 and confirmed
with the user).** From Crucible 0.4.0 the client reads a project's test declaration on every run: for a bun
project, the `crucible.targets` table in `package.json`, keyed by script (a tier is a `test:<tier>`
script), each entry naming its `framework` and its report form. Crucible names a codec by the test
framework or format it parses, never by the stack (Crucible's ruling 2026-10-31), so a project's
declaration follows the tool it runs for each modality.

- **`init`, `modelb-axi agents` and `migrate` each run a test-tool step** for the project's stacks: for
  each modality — unit, regression, BDD where the project needs it (mostly front-end projects, e.g.
  playwright-bdd), coverage — the tool the project uses, written as the project's declaration
  (`crucible.targets` on the bun stack). `init` writes it fresh; `migrate` detects the tools and the
  declarations already there, older keys included, and proposes the table; `agents` brings an older
  declaration up to the current shape when Crucible's requirements change.
- **Interactive when the user is.** A run without `--yes` asks; a `--yes` run takes what it detects and the
  defaults, and never prompts.
- ~~**Model B keeps the vocabulary.** The valid frameworks, report forms and fields per stack are held in
  Model B's own code, updated when Crucible announces a change; Model B does not read them from the
  client at run time.~~ *Superseded 2026-11-08 (below).*
- **Stack by stack.** The bun stack first (Crucible 0.4.0, CR-CRU-225/226). Python, maven, rust and
  arduino follow as Crucible's own CRs give them the same framework-named vocabulary; the step is built
  so their entries can be added.

**AMENDED 2026-12-18 (user ruling, CR-MDB-139; from Crucible #1861):** on the bun stack, when a project declares
tier suites that run under `bun-test`, the regression modality is not declared as a marked whole-suite entry; it is
left to the client's whole-suite fallback. A marked entry beside them made the gate run every bun test twice.

**AMENDED 2026-11-08 (user rulings of 2026-11-06, relayed as Crucible #1546, and the user's answers of
2026-11-08): one shared definition, owned by Crucible.**

- **Model B's scaffold and Crucible's installer write a project's Crucible declaration through one shared
  definition,** so the two cannot drift: Model B's `init`, `migrate` and `agents` on one side, Crucible's
  installer, pointed at a project, on the other.
- **Crucible owns the schema; Model B reads it at run time.** Crucible's clients read the declaration, so
  Crucible defines it. Its installer ships a machine-readable schema beside the clients, listed in
  `~/.crucible/crucible-clients.json`, and Model B's writer reads that file when it runs. When the file
  is absent, the step refuses with Crucible's install command as the remediation and keeps the verb's
  `ok`, as other requirement steps do. Model B holds no copy of the vocabulary. The interface is recorded
  in a Model B contract, `contracts/crucible-declaration.md`, as `crucible-envelope.md` records the
  client's envelope.
- **Every stack Crucible supports, as Crucible ships it.** The declaration is `package.json`
  `crucible.targets` on bun and the project's `crucible.toml` `[targets.*]` tables on the other stacks.
  CR-MDB-099 builds the writer and its first two stacks, bun and rust (both in Crucible 0.4.0, so a rust
  project is upgraded through the scaffold, not by hand). Arduino, maven, python and go each
  get a small CR, filed when their Crucible release notes arrive.
- **The file and the version rule (user rulings 2026-11-08, Crucible #1550).** Crucible's CR-CRU-238
  (0.4.0, wave 8) ships `crucible-declaration.schema.json` beside the clients, listed in
  `crucible-clients.json` with its path and version: a top-level `version`, and a `stacks` map giving
  per stack where its declaration lives, how an entry's key is formed, each field with its allowed values
  and default, the refused fields, and the reserved frameworks. Every schema change bumps `version`.
  **A schema newer than Model B's writer never blocks a verb:** the writer writes the stacks and fields
  it knows, warns naming the schema version it does not fully know, and never removes a field it does
  not know.

**User rulings 2026-12-09 (CR-MDB-099's gap analysis).**

- **Only `migrate` asks.** `init` and `agents` write what they detect, or the defaults, and never prompt.
  `migrate` shows the proposed declaration and asks unless `--yes`. This narrows "interactive when the user is"
  to the verb with something to confirm.
- **A fresh bun project gets a minimal `package.json`** from `init`, declaring its `test` script.
- **The step wires Vitest's reporter** into `vitest.config.*` when the file has the one recognised shape;
  otherwise it reports the line to add.
- **Python's `[targets]` table moves to CR-MDB-112,** the python declaration CR. CR-MDB-099 covers bun and rust.

**User rulings 2026-12-09 (CR-MDB-110's gap analysis, the arduino declaration).**

- **An arduino target is declared only when its Makefile writes the stream.** A declared target whose
  harness writes no `CRUCIBLE_STREAM` still runs, but warns on every run and loses its live per-test
  progress; so the step declares a target only when its Makefile mentions `CRUCIBLE_STREAM`, and otherwise
  gives a follow-up naming the entry and what the Makefile must do first.
- **Model B ships no arduino harness.** Each project's Makefile and Unity runner are its own; the arduino
  agent definitions and stack skill state the stream rule, and no harness file is rendered.
- **The firmware's own `crucible.toml`.** When the firmware lives in a sub-project, the step writes that
  sub-project's `crucible.toml`, its keys relative to the sub-project, which is the file the client reads;
  a missing file gets a follow-up giving the entry.
- **An existing arduino entry is upgraded whatever its Makefile** (the user's ruling on the pre-review's P4). An
  entry in an old shape, which the client refuses today, is brought to the stream shape even when its Makefile
  does not write the stream, with the same follow-up; the Makefile condition governs only the entries the step adds.

**User rulings 2026-12-10 (CR-MDB-111's gap analysis, the maven declaration).**

- **A Maven project declares the tiers it can run.** `init` and `migrate` declare unit, module, integration and
  regression always, and e2e and bdd when the Maven directory's `pom.xml` declares a profile with that id: the
  tiers the maven client can run on the project. A declared tier changes only the console the client captures.
- **A framework-less tier entry is Maven's when rust is not a stack.** A rust project with a Maven back end is
  rare; the usual pairing is a bun front end with a Maven back end. So, in a project whose stacks do not include
  rust, an existing `[targets.<tier>]` entry with no `framework` is Maven's and is brought to the Maven shape;
  with rust among the stacks it stays rust's, as the schema's skip rule says.

**User rulings 2026-12-10 (CR-MDB-112's gap analysis, the python declaration; Crucible #1847).**

- **The runner is declared from pytest's own configuration.** A `pytest.ini`, a pytest table or section in
  `pyproject.toml`, `setup.cfg` or `tox.ini`, or a `conftest.py` makes the step write `[python] runner = "pytest"`;
  pytest named only as a dependency does not. A unittest project gets no `[python]` line (unittest is the client's
  default), and an existing runner is never changed.
- **A suite is declared only when nothing is left out of the gate.** Following Crucible's advice (#1847), each
  `tests/<pkg>/<tier>` directory that holds a test is declared, but only when no test file would fall outside the
  declared suites: declaring any suite makes the gate run only the declared suites. Otherwise the step proposes the
  entries in a follow-up.
- **A python suite's key is always `<tier>/<pkg>`.** It never meets the bare tier keys Maven declares, and it
  covers several packages.
- **Python suites are proposed, never written** (the user's ruling on CR-MDB-112's pre-review, amending the suite
  ruling above). A declared suite changes what the gate runs. The pre-review found that writing suites can silently
  drop tests or turn a passing gate red: the gate never runs e2e, pytest's own collection settings decide what it
  collects, unittest discovery needs `__init__.py`, and relative imports break in a suite run alone. So `init` and
  `migrate` give one follow-up proposing the `tests/<pkg>/<tier>` suites they find, and the project adds them by
  hand.

Shipped: CR-MDB-099 (2026-12-09), CR-MDB-110 (arduino) and CR-MDB-111 (maven), 2026-12-10. Pending: CR-MDB-112
(python), release 1.0.0.

### D30 — Context optimisation: lean-ctx and SoL-Pi are used together, and every rule set and brief says how

**User rulings 2026-11-08** (Crucible #1536, sent at the user's direction, and the user's answers to it).
lean-ctx cuts what each read or search costs; SoL-Pi cuts what the conversation carries. Crucible's
orchestrator drifted during a gap analysis (2026-11-08): it read files with `sed -n` and `grep -n` through
`ctx_shell`, grepped for callers by hand, skipped `ctx_compose`, and ran SoL-Pi with two coarse plan steps.
Using one extension without the other leaves most of the saving unused.

- **One practice, in every rule set Model B ships**, for a project whose harness loads both pi-lean-ctx and
  SoL-Pi: the orchestration references (common, Mainline, Track; a Solo orchestrator follows Mainline), the
  sub-agent brief template (`sub-agent-procedure.md`), the bootstrap skill, the generated agent definitions
  and the scaffolded `AGENTS.md` (its "Workflow tools" section, §D28). The practice:
  - **lean-ctx for every repo read and search.** Orient first (`ctx_compose`, `ctx_explore`), then
    targeted reads (`ctx_read` ranges, map or signatures; `read_symbol`) and lookups (`ctx_search`,
    `ctx_callgraph` for every caller); `ctx_shell` only for side effects (builds, tests, git, the Crucible
    client, scratch proofs), never to read a file. A path lean-ctx refuses (`/tmp`) is read with the
    harness's plain `read`.
  - **The plan is the compaction schedule, and it is mandatory** (Crucible #1540, user-directed
    2026-11-04). The orchestrator keeps `update_plan` current at every milestone (each dispatch, agent
    report, user ruling and commit), one small step per milestone, each completion carrying its evidence; a large output already in hand is recalled by id (`obs_recall`),
    never produced again by re-running or re-reading.
  - **Durable artefacts live in files:** sub-agent reports, gap analyses and briefs; the orchestrator reads
    the summary and recalls the rest.
- **The practice, never the usage.** The rules say which tool to use when, and how the plan is kept; how
  each tool works stays in its own registration, which the harness puts in the system prompt (§D28,
  CR-MDB-098 item 6). No Model B text restates a tool's modes or parameters.
- **The rules live in the skills.** They are persisted in the repository's skills and loaded at bootstrap
  Step 0.5. The knowledge store stays execution knowledge (§ Memory); no rule is kept there as a fact.
- **Envelopes are narrowed, and still read whole.** A client call may narrow its envelope with `--fields`;
  the narrowed envelope is written to a file and read whole from its last `axi:` line (CR-MDB-072), never
  parsed or filtered by a script. An AXI command runs with `raw=true`: an envelope is a case where the
  exact bytes matter.
- **Each phase agent runs only the tests it touches** (§D26); every brief says so.
- **Until the installed SoL-Pi is 0.1.1 or later,** no plan step is completed while a background sub-agent runs or
  is queued (Crucible #1540): progress may be updated and steps added, and steps are completed before the
  dispatch or after the agent reports. A step completion is a SoL-Pi safe point; a compaction there aborts
  the orchestrator's turn, which pi-subagents takes as the user's ESC and stops every background agent
  (seen twice in Crucible, 2026-11-04). CR-SLP-006 shipped in 0.1.0 without arming its deferral on a
  normally started session (SoL-Pi #1608); 0.1.1 (CR-SLP-011, released 2026-11-11, #1609) fixes it.
  CR-MDB-098's gap analysis drops the rule where the requirement row's probe requires 0.1.1.

Pending: CR-MDB-098 (release 1.1.0), which takes this in (user 2026-11-08).

### D31 — SUPERSEDES §D14's target set: Pi, Claude Code, OpenAI Codex and the Google Antigravity CLI

**User ruling 2026-12-13, after release 1.0.1.** Model B supports four harnesses: Pi stays, and Claude Code,
the OpenAI Codex CLI and the Google Antigravity CLI join it. §D14's "Claude Code is dropped" is reversed;
§D13's choice of Pi as a target stands.

- **Full workflow parity:** a supported harness gets every part of the workflow it can carry: agent
  definitions, sub-agent dispatch, hooks, the permission policy and worktree isolation.
- **Project roots only:** each harness's files are rendered into the project (CR-MDB-128), as §D17 already
  renders agent definitions per project and per harness. §D18's harness-neutral skills stand.
- **Research first:** a design note measures each harness's surfaces (agents and sub-agents, hooks and their
  payloads, permissions, skills, MCP, project configuration, worktrees) from its published documentation and
  its own CLI help. The user rules on the design, and the work is filed as CRs of 13 points or fewer.
- **Release 1.1.0, after CR-MDB-128.**

Researched in DN-four-harnesses (2026-12-13); its open decisions ruled there (§7.1, R1–R13); filed as CR-MDB-129
to CR-MDB-138 in release 1.1.0.
