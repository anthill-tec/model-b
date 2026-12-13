# Installing Model B

Model B is a set of agent skills, sub-agent definitions, lifecycle hooks and workflow scripts
for the Pi coding agent, delivered by one installer,
`modelb-axi`. This guide takes you from a fresh machine to a working install and a first
project. You do not need to know anything about how Model B is built to follow it.

Every command below is run in an ordinary shell. Lines the installer prints go to the terminal
(standard error); the one machine-readable summary it prints at the end goes to standard output.

<!-- install-guide:begin quick-start -->
## Quick start

If you already have Pi and the `modelb-axi` command (see [Prerequisites](#prerequisites), step
5), the whole install is:

```sh
pi install npm:@gotgenes/pi-subagents
pi install npm:pi-lean-ctx
pi install npm:@anthill-tec/sandesh-pi
pi install npm:@gotgenes/pi-permission-system
pi install npm:@mjakl/pi-processes
pi install npm:@ollama/pi-web-search
modelb-axi --yes --harnesses pi --target-root ~ --stacks python
```

Replace `python` with the stacks you work in (see [Choosing stacks](#choosing-stacks)). The
rest of this guide explains each step, every line the installer prints, and what to do when a
line is not what you expected.
<!-- install-guide:end quick-start -->

<!-- install-guide:begin prerequisites -->
## Prerequisites

Install these in the order given; no step relies on one that comes after it.

1. **Pi.** The `pi` command must be on your `PATH`. Install it by Pi's own instructions.
   Model B deploys into Pi's reach; it does not install Pi.
2. **Pi's packages.** Model B's assets rely on seven Pi packages (plus `code-intelligence`, step 8). Install them with Pi's own
   command (the installer can also offer to run these for you, see
   [Install offers](#install-offers)):
   - `dispatch` — required: `pi install npm:@gotgenes/pi-subagents`
   - `lean-ctx` — required: `pi install npm:pi-lean-ctx`
   - `permissions` — recommended: `pi install npm:@gotgenes/pi-permission-system`
   - `worktree` — recommended, Model B's own package: `pi install npm:@anthill-tec/modelb-pi`
   - `sandesh-pi` — required, Sandesh's own Pi extension, the wake path: `pi install npm:@anthill-tec/sandesh-pi`
   - `processes` — recommended, third-party, supervises the orchestration skills' long runs:
     `pi install npm:@mjakl/pi-processes`
   - `web-search` — recommended, third-party, gives gap analysis and spec review the web; it
     needs a local Ollama, running and signed in: `pi install npm:@ollama/pi-web-search`
3. **`uv`** — required. It installs the installer itself:
   `curl -LsSf https://astral.sh/uv/install.sh | sh`
4. **`git`** — required to create a project: every project `modelb-axi init` creates is a
   git repository. Install it from your operating system's package manager.
5. **The installer.** Model B's installer, the `modelb-axi` command, is installed from PyPI
   with `uv`:

   ```sh
   uv tool install --python 3.14 modelb-axi
   modelb-axi --version
   ```

   To update later, run `uv tool upgrade --python 3.14 modelb-axi`.

   From a source copy of Model B, run `uv tool install --python 3.14 .` from the root of that
   copy instead; to update, run `uv tool install --reinstall --python 3.14 .` from a newer copy.

   `--python 3.14` makes uv build the installer's environment on Python 3.14: without it, a
   fresh install takes uv's preferred interpreter, and an update keeps the one the environment
   was built with.
6. **`sandesh`** — required, version 0.4.0 or later: Sandesh's Pi extension refuses a missing
   or older CLI. Install it with `uv tool install sandesh-relay` (the installer offers to run
   this for you); an older one is reported `outdated`: run `uv tool upgrade sandesh-relay`.
7. **`python3`** — required: a Python 3.14 interpreter, the `python3` on your `PATH`, else one
   uv provides (`uv python find --system '>=3.14'`). A virtual environment does not count.
   Install one with `uv python install 3.14`, which adds `python3.14` to your `PATH`;
   `uv python install --default 3.14` adds `python3` as well. The installer records the
   interpreter it found, and the deployed tool and hook scripts run on it. Every stack's
   Crucible client runs on the `python3` on your `PATH`, so the installer also checks that one
   for each stack you choose.
8. **Recommended tools.** The install goes ahead without them, but some assets will not work
   (see [Warnings: what stops working](#warnings-what-stops-working)):
   - `crucible` — Crucible's released clients, installed with Crucible's own installer; the
     installer looks for their manifest at `~/.crucible/crucible-clients.json`;
   - `bash` and `jq` — from your operating system's package manager;
   - `gh` — the GitHub CLI, from https://cli.github.com;
   - `git-flow` — git-flow (AVH Edition), from your operating system's package manager. It
     provides the `git flow` commands the git-workflow skill gives; `modelb-axi init` runs
     `git flow init -d` in a new project when the installer found it;
   - `direnv` — from your operating system's package manager, with its shell hook:
     `direnv hook fish | source` in fish, or `eval "$(direnv hook bash)"` in bash. It loads a
     project's `.env` through the `.envrc` that `modelb-axi init` writes; run `direnv allow` in
     each directory with an `.envrc`. The installer checks only that `direnv` is on your `PATH`,
     never the hook;
   - `code-intelligence` — recommended, third-party: the pi-lens extension for Pi gives sessions
     code navigation; install it with `pi install npm:pi-lens`;
   - `no-mistakes-output` — recommended, checked only where no-mistakes runs with agent `pi`:
     your global Pi permission policy must allow no-mistakes' output tool;
     add "no_mistakes_output": "allow" to the permission block of
     `~/.pi/agent/extensions/pi-permission-system/config.json`.
<!-- install-guide:end prerequisites -->

<!-- install-guide:begin choosing-stacks -->
## Choosing stacks

A *stack* is a language toolchain you write and test code in. The installer supports six:
`arduino`, `bun`, `python`, `quarkus`, `rust` and `java`.

Choose them with `--stacks`, comma-separated, for example `--stacks python,rust`. Without
`--stacks`, an interactive run asks you (press Enter for all of them); a run with `--yes` takes
all six. An unknown name stops the run before anything is checked or written, with the
outcome `stacks_rejected` and the list of supported stacks.

For each stack you choose, the installer:

- checks the stack's toolchain and its Crucible client, one `stack <name>:` line each (see
  [Reading the pre-flight](#reading-the-pre-flight));
- records the choice in `install.toml`.

A stack does not install its toolchain: a missing tool is reported, and where the tool's own
installer can run without elevated privileges the installer offers to run it — nothing more.
For a missing `python3`, which every stack's client runs on, it offers
`uv python install --default 3.14`. It does not install Crucible's clients either. The
installer deploys the same user-scope skills, hook scripts and workflow scripts whatever stacks
you choose.

A project's own stacks are chosen when you create it with `modelb-axi init --stacks`. `init`
and `modelb-axi agents` render into the project's `.agents/skills/` each stack's test-reporting
skill, `crucible-report-<stack>` (`quarkus` and `java` share `crucible-report-java`), and for
`rust` the `code-health` skill. They are committed with the project.

The python stack checks only `python3` here. A python project's own interpreter (its `.venv`,
its Python version and its `coverage`) is checked when Model B's bootstrap runs in that
project, never by the installer. Its route runs in the project: `uv venv --python 3.14`, then
`uv pip install coverage`.
<!-- install-guide:end choosing-stacks -->

<!-- install-guide:begin reading-the-pre-flight -->
## Reading the pre-flight

Before it writes anything, the installer checks the machine and prints one line per group. A
typical run with `--stacks python` prints:

```text
harness: dispatch=detected lean-ctx=detected permissions=detected worktree=detected sandesh-pi=detected processes=detected web-search=detected code-intelligence=detected
deps: uv=detected sandesh=detected crucible=detected
python3: /usr/bin/python3 (3.14.0)
stack python: python3=detected client=detected
```

- `harness:` — the seven Pi packages (plus `code-intelligence`, step 8). A package counts as `detected` only when Pi would load
  it: it is listed in `packages` in `~/.pi/agent/settings.json` (not switched off with
  `"extensions": []`) and it is present under `~/.pi/agent/npm/node_modules/`. If you keep
  Pi's settings elsewhere, set `PI_CODING_AGENT_DIR` and the installer looks there instead.
- `deps:` — `uv`, `sandesh` and `crucible`. `sandesh` is judged by `sandesh --version`: below
  0.4.0 it is `outdated`, reported like `absent` with `uv tool upgrade sandesh-relay`. Crucible is judged by its clients' manifest,
  `~/.crucible/crucible-clients.json`, never by a running server.
- `python3:` — the Python 3.14 interpreter the installer records: its path and version. When
  none is found, the line names the verdict, the reason and the remedy instead, for example:

  ```text
  modelb-axi: error: python3=outdated — python3 on PATH (/usr/bin/python3) is 3.12.3, below the 3.14 floor, and `uv python find --system '>=3.14'` found none; install it with: uv python install 3.14
  ```
- `stack <name>:` — one line per chosen stack: each toolchain tool, then `client=` for that
  stack's Crucible client, looked up in the same manifest. The tools checked are:
  `python` — `python3`; `rust` — `python3`, `cargo`,
  `cargo-nextest`, `cargo-llvm-cov`; `bun` — `python3`, `bun`, `node`; `arduino` —
  `python3`, `arduino-cli`, `g++`; `quarkus` and `java` — `python3`, `mvn`, `java`.
  Nothing is imported: a python project's tests run under its own `.venv` when it has one, and
  that interpreter is checked when Model B's bootstrap runs in the project.

`stack <name>: python3=` is a `PATH` presence check for that stack's Crucible client, which is a
Python script run by the `python3` on your `PATH`. It is distinct from the `python3:` line, the
interpreter the deployed tool and hook scripts run on, which may be one uv provides. On a uv-only
machine the two lines can disagree: `python3:` shows uv's 3.14 while the `stack` line shows
`python3=absent`; `uv python install --default 3.14` puts a `python3` on your `PATH`.

Each check ends in one of these verdicts:

- `detected` — present and usable.
- `absent` — not found. What that costs is in
  [Warnings: what stops working](#warnings-what-stops-working).
- `unknown` — the installer could not tell: Pi's settings file cannot be read or lists a
  package from a source other than npm; or the Crucible manifest does not parse. The installer
  warns and carries on.
- `outdated` — for `sandesh`: older than 0.4.0. It counts as `absent`; upgrade it with
  `uv tool upgrade sandesh-relay`. A version that cannot be read is `outdated` too: the floor
  cannot be confirmed, so upgrade it, or reinstall it with
  `uv tool install --reinstall sandesh-relay`.
  For `python3`, `outdated` means a `python3` below 3.14 and no other interpreter found; it
  stops the install (see the `python3:` line above).
- `installed` — was absent, you accepted an offer to install it, and a second check found it.
  After a Sandesh install you see a second line, `deps: uv=detected sandesh=installed ...`;
  other `installed` verdicts are recorded in `install.toml`.

All warnings are printed after these lines, so the lines always show what was found before
anything was changed.
<!-- install-guide:end reading-the-pre-flight -->

<!-- install-guide:begin warnings -->
## Warnings: what stops working

Each warning names the missing piece, what will not work without it, and the command that
provides it. By requirement:

| Requirement | If it is missing |
|---|---|
| `dispatch` | the agent definitions and the orchestration skills are inert: nothing can start a sub-agent. Required — see [Missing capabilities](#missing-capabilities). |
| `lean-ctx` | the agent definitions and the tool scripts are inert: they call its tools. Required — see [Missing capabilities](#missing-capabilities). |
| `permissions` | the agent definitions' permission: frontmatter is ignored, so sub-agents run without their declared tool limits, and a project's permission policy has nothing to enforce it. |
| `worktree` | the orchestration skills lose worktree isolation: a sub-agent cannot be started in its CR's worktree. |
| `sandesh-pi` | the bootstrap and shutdown skills lose Sandesh's own Pi extension, the wake path: nothing wakes the session when a message arrives. Required — see [Missing capabilities](#missing-capabilities). |
| `processes` | the orchestration skills' supervised long runs are lost: a long test or build run cannot be started and watched in the background. |
| `web-search` | the research in gap analysis and spec review cannot search or fetch the web. |
| `code-intelligence` | agent sessions' code navigation is lost: pi-lens's read-only tools (symbol search, outlines, diagnostics) are not there; `pi install npm:pi-lens`. |
| `no-mistakes-output` | the no-mistakes gate cannot finish a pipeline step: your global Pi permission policy does not allow `no_mistakes_output`, and the step has no UI to answer `ask`; add "no_mistakes_output": "allow" to the permission block of ~/.pi/agent/extensions/pi-permission-system/config.json. Checked only where no-mistakes runs with agent `pi`. |
| `uv` | the modelb-axi installer cannot be installed or updated and the Sandesh install cannot run; the pre-flight stops at once. |
| `sandesh` | the bootstrap and shutdown skills cannot send or watch for messages. Required — see [Missing capabilities](#missing-capabilities). |
| `crucible` | the crucible skills and the crucible-report-* skill bundles have no client to report test runs through. |
| `crucible-client` | that stack's `crucible-report-<stack> skill bundle` has no client (a `stack <name>:` line shows `client=absent`). |
| `python3` | the tool scripts and hook scripts, which are Python, will not run. |
| `bash` | the tool scripts (gate-lock.sh) will not run. |
| `gh` | the git-workflow skill cannot reach GitHub (pull requests, releases). |
| `git-flow` | the git-workflow skill's git flow commands, and so every flow branch, are unavailable, and the block-raw-git-flow hook still blocks the raw git forms they replace. |
| `jq` | the tool scripts that call it will not run. |
| `direnv` | the project .envrc, which loads .env into the environment, never runs: a session started in the project does not get its Sandesh identity (`SANDESH_ADDRESS`, `SANDESH_PROJECT`) from the environment. |
| `toolchain` | that stack's tests cannot run on this machine, so its agent definitions cannot carry out test-first work there; shown as `<tool>=absent` on the `stack <name>:` line. A python project's own interpreter is not checked here: it is checked when Model B's bootstrap runs in the project. |

Only `uv`, `dispatch`, `lean-ctx`, `sandesh-pi`, `sandesh` and `python3` stop an install. Every other warning is recorded and the
install continues, so you can fix it later and re-run.
<!-- install-guide:end warnings -->

<!-- install-guide:begin install-offers -->
## Install offers

When something is missing and there is a command that would provide it, an interactive run can
offer to run that command for you:

- **Pi's packages.** For each absent package, and only when `pi` is on your `PATH`:
  ``dispatch=absent — run Pi's own `pi install npm:@gotgenes/pi-subagents`? [y/N]``.
  Pi installs the package and updates its own settings; Model B never edits Pi's settings.
  These offers come before the required-package check, so accepting them can turn a failing
  pre-flight into a passing one.
- **Toolchain installers.** For a missing tool whose own installer needs no elevated
  privileges, and when the command that installer starts with is on your `PATH`, for example ``Run `curl -fsSL https://bun.sh/install | bash` to install bun for
  stack bun? [y/N]``. The same installer is offered once even when it provides several tools:
  `uv python install --default 3.14`, for a missing `python3`, is offered once for all the
  stacks you choose. Tools that need elevated privileges (`mvn`, `java`, `node`, `g++`) are only
  named, never run.

A python project's interpreter is never offered, because its route runs in each python
project: in the project, `uv venv --python 3.14`, then `uv pip install coverage`. It is checked
when Model B's bootstrap runs in the project.

These offers need an explicit `y` or `yes`; pressing Enter declines, and a decline is recorded
as a warning. A command you accept runs in your terminal, so you see its output and answer its
own prompts. Afterwards the tool is checked again: `installed` if it is now found, otherwise
`absent` with a warning saying where it was expected (for example `~/.cargo/bin`, which must
be on your `PATH`).

`--yes` never confirms these offers. It makes the run non-interactive: it never reads the
keyboard, accepts the defaults (proceed; all stacks unless `--stacks` is given; the detected
harnesses unless `--harnesses` is given), and skips every offer above, leaving its warning. A
run whose input is not a terminal behaves the same way.

The installs `--yes` does accept are Model B's own. When `sandesh` is absent the installer
asks ``Sandesh not found — install via `uv tool install sandesh-relay`? [Y/n]``. When `pi` is
among the harnesses you install for and Model B's own Pi package is absent, it asks
``worktree=absent — install Model B's own Pi package via `pi install npm:@anthill-tec/modelb-pi`? [Y/n]``.
In both, Enter means yes and a decline is recorded as a warning. Under `--yes`, and in a run
whose input is not a terminal, they run without asking. The command runs in your terminal and
the package is checked again afterwards, exactly as for the offers above.
<!-- install-guide:end install-offers -->

<!-- install-guide:begin missing-capabilities -->
## Missing capabilities

`dispatch`, `lean-ctx` and `sandesh-pi` are required. If any of them is `absent`, the installer prints an error
naming what would be inert and the `pi install` command that provides it, then stops with the
outcome `preflight_failed`. Nothing is deployed and no `install.toml` is written. Install the
package and run the installer again.

The `sandesh` CLI is required too, because Sandesh's Pi extension refuses a missing or older
one. If it is still `absent` after the installer's offer to install it, or `outdated` (older
than 0.4.0, or a version that cannot be read), the pre-flight stops the same way, with
`preflight_failed`.

To install anyway — for example on a machine where you will add the packages later — add
`--allow-missing-capabilities`:

```sh
modelb-axi --yes --harnesses pi --target-root ~ --stacks python --allow-missing-capabilities
```

The same messages become warnings, the install completes, the assets that depend on the
missing package stay inert until you install it, and `install.toml` records that the override
was used.

A required package reported `unknown` does not stop the install; it is a warning, because the
installer cannot prove the package is missing. `permissions`, `worktree`, `processes`,
`web-search` and `code-intelligence` are recommended rather than required: when any of them is absent you get a
warning, never a failure.
<!-- install-guide:end missing-capabilities -->

<!-- install-guide:begin install-outcomes -->
## Install outcomes

Every run ends with one summary on standard output, whose `outcome` is one of:

| Outcome | Meaning | Exit code |
|---|---|---|
| `installed` | The assets were deployed and `install.toml` written. The summary lists the target root, the number of managed files, and any files it left alone. | 0 |
| `deploy_skipped` | The checks ran, but no `--target-root` (or `MODELB_TARGET_ROOT`) was given, so no assets and no `install.toml` were written (a `sandesh` install the checks made still happened). See [Installing into your home directory](#installing-into-your-home-directory). | 0 |
| `already_installed` | `install.toml` already exists and `--reinstall` was not given. Nothing is deployed; the summary reports the state of what is deployed (below). | 0 |
| `preflight_failed` | `uv` is missing, or a required Pi package or the `sandesh` CLI is missing (or `sandesh` is `outdated`) without `--allow-missing-capabilities`, or no Python 3.14 interpreter is found (which `--allow-missing-capabilities` does not override). Nothing was written. | 1 |
| `stacks_rejected` | `--stacks` (or your answer to the stacks question) named an unsupported stack. Nothing was written. | 1 |
| `harness_rejected` | `--harnesses` named something other than `pi`, or `install.toml` records a harness this version no longer supports (one an older install targeted). Nothing was written. The error prints the re-run that replaces it, with your values: `modelb-axi --reinstall --modelb-home <home> --target-root <dir> --stacks <stacks> --harnesses pi` (plus `--allow-missing-capabilities` if the old install used it). | 1 |
| `aborted` | You answered no to "Proceed with installation?" or to the detected-harness question. Nothing was written. | 1 |
| `deploy_failed` | Copying the assets failed (for example a directory could not be written). No `install.toml` is written, and an existing one is left as it was. | 1 |

The summary also carries every warning printed, the `deps` verdicts and the selected harnesses.

**Files the installer leaves alone.** A file at a path the installer deploys to that it did not
put there is reported as `unmanaged` and never overwritten. A file it deployed that you have
since edited is reported as skipped and left as you edited it, unless you re-run with
`--force-managed`.

**Files the installer removes.** A `--reinstall` removes each file it deployed earlier and no
longer deploys (a skill of a stack you dropped, or one no longer shipped) when the file is
unchanged, and any directory that leaves empty. The `installed` summary lists those paths in
`removed`, and in `kept` the ones it left in place because you edited them. A kept file is
warned about, stays recorded in `install.toml`, and is reported again by every later run until
you restore or delete it; `--force-managed` never removes an edited file.

An install into your home directory, or any install (with `--target-root`) while
`PI_CODING_AGENT_DIR` is set, also removes
the agent definitions an earlier Model B release put in Pi's agent directory (`agents/` under
`PI_CODING_AGENT_DIR`, else `~/.pi/agent/agents/`): only the `<stack>-<role>-agent.md` names
that release shipped, and no other file. Each is first copied into a new backup directory
under `MODELB_HOME`. The `installed` summary lists them in `historical_removed`, names the
backup directory in `historical_backup`, and lists in `historical_kept` any it could not back
up, with a warning. An interactive run names them before it asks to proceed.

If `install.toml` records a different target root from this run's `--target-root`, nothing is
removed: the files under the old target root are left in place and are no longer managed, so
no later run updates or removes them. The run warns, naming the old root.

**The `already_installed` report.** Running `modelb-axi` on a machine that already has an
install compares what is deployed with what the installed package ships. `freshness` is
`current` when everything matches, `outdated` when one of these lists is not empty:

- `stale` — unchanged since it was deployed, but the package now ships a newer version:
  re-run with `--reinstall` (and your `--target-root`, `--stacks` and `--harnesses`, plus
  `--modelb-home` if you used one).
- `hand_modified` — edited since it was deployed: keep it, or re-run with `--reinstall` and
  `--force-managed` to replace it.
- `retired` — deployed earlier, but no longer deployed (no longer shipped, or its stack is no
  longer selected): re-run with `--reinstall` (the command the report prints), which removes
  them.
- `kept` — no longer deployed, and left in place because you edited it: restore or delete it,
  then re-run with `--reinstall` (the command the report prints).
- `historical` — agent definitions an earlier release left in Pi's agent directory: re-run
  with `--reinstall` (the command the report prints), which backs them up and removes them.

When the interpreter `install.toml` records is gone or below 3.14, the deployed scripts cannot
run: `freshness` is `outdated` whatever the lists hold, and the report carries `interpreter`, an
object with the recorded `path` and the `reason` it is rejected. Install Python 3.14 and re-run
with `--reinstall`.

An `install.toml` written by an older version records no target root; the report is then
`freshness: unknown` with a warning telling you to re-run with `--reinstall --target-root`.
<!-- install-guide:end install-outcomes -->

<!-- install-guide:begin installing-into-your-home-directory -->
## Installing into your home directory

The installer deploys into your home directory only when you say so. Pass the target
explicitly:

```sh
modelb-axi --yes --harnesses pi --target-root ~ --stacks python
```

With `--target-root ~` it writes:

- the skills to `~/.agents/skills/`, where Pi finds them;
- the hook scripts to `~/.agents/hooks/scripts/`;
- the workflow scripts to `~/.agents/scripts/`;
- the record of the install, `install.toml`, to `~/.local/share/modelb/` (or
  `$XDG_DATA_HOME/modelb`; override with `--modelb-home` or `MODELB_HOME`).

It deploys no agent definitions and no per-project skill: each project renders its own.

**After upgrading Model B,** re-run the installer with `--reinstall` first, then run
`modelb-axi migrate` from the root of each project, so the project renders its own agent
definitions, skills and hook wiring from the installed Model B. Add `--dry-run` first to see
what it would change without writing anything.

Without `--target-root` (and without `MODELB_TARGET_ROOT` set), every check still runs but no
asset and no `install.toml` is written, and the outcome is `deploy_skipped`. That is not
quite a dry run: the checks' install offers still act on your machine, whatever the target.
If `sandesh` is missing, a run with `--yes`, or one whose input is not a terminal, installs it
into your home directory (`uv tool install sandesh-relay`) before it ends; an interactive run
installs it unless you answer no, and runs any other offer you accept. For a run that changes
nothing, have `sandesh` installed first and answer no to every offer.

To try a full install without touching your home directory's Model B files, point both
locations at a scratch directory (the same caveat about `sandesh` applies):

```sh
modelb-axi --yes --harnesses pi --stacks python --target-root /tmp/modelb-trial --modelb-home /tmp/modelb-trial/state
```
<!-- install-guide:end installing-into-your-home-directory -->

<!-- install-guide:begin adding-stacks-later -->
## Adding stacks later

The installer does not remember your earlier stack choice when you run it again, so name every
stack you want, not only the new one. Once installed, re-running needs `--reinstall`:

```sh
modelb-axi --yes --harnesses pi --target-root ~ --reinstall --stacks python,rust
```

This runs the new `stack <name>:` checks and records the new list in `install.toml`. A
`--reinstall` under `--yes` without `--stacks` selects all six stacks.

A project keeps its own list of stacks. To change it, run from the project's root:

```sh
modelb-axi agents --stacks python,rust
```

This re-renders the project's agent definitions and its stacks' skills for the new list and
records it in the project's `.env`. Files you have edited are left alone.

The project's release workflow is built from the same list, so run this next:

```sh
modelb-axi release-workflow
```

This re-renders the release workflow under `.github/` for the project's stacks and release
targets. Add `--release-targets` to change the targets too, or `--visibility public` or
`--visibility private` when the repository's visibility changes: a public project's workflow
also runs the tests on every develop push. Files you have edited are left alone.

Before a release, check what the project still lacks. From the project's root, run:

```sh
modelb-axi release-check
```

This reports the release readiness: each item is `ready`, `missing` or `unknown`. It reads the
rendered workflow, the version sources and, through `gh`, the repository's environments and
secrets. For an origin on an SSH host alias it asks `ssh` which host the alias is, and for an
`npm` target it asks `npm` whether the package is published yet. It writes nothing to the
project, and exits non-zero while anything is missing.
<!-- install-guide:end adding-stacks-later -->

<!-- install-guide:begin project-trust -->
## Project trust

Pi loads a project's own settings, extensions, skills, prompts and themes (`.pi/settings.json`,
`.pi/extensions`, `.pi/skills`, `.pi/prompts`, `.pi/themes`), and the project's own skills
under `.agents/skills/` (its stack skills), only once the project is *trusted*. `.pi/agents` is not covered by trust.

A project created with `modelb-axi init` depends on these files under `.pi/extensions`:

- its hooks, the `.ts` files that run Model B's checks at points in a Pi session;
- with lean-ctx installed, `.pi/extensions/modelb-no-bash.ts`, which removes Pi's `bash` from
  the session, so lean-ctx's shell is the only one;
- its permission policy, `.pi/extensions/pi-permission-system/config.json`, read by the
  `pi-permission-system` package: anything not listed is asked about (`"*": "ask"`); the
  workflow's tools and skills are allowed; the process tool and the web tools are allowed too;
  SoL-Pi's `update_plan` and `obs_recall` are allowed, and so are Pi's `codemode`,
  `tool_search` and MCP resource tools (`list_mcp_resources`, `list_mcp_resource_templates`,
  `read_mcp_resource`); an MCP server's own tools ask;
  the Sandesh extension's tools are allowed, except archiving and unarchiving a project, which
  ask; reads of `~/.agents`, `~/.crucible`, `~/.pi/agent`, `~/.pi-lens`,
  `~/.local/share/lean-ctx/archives` and `/tmp` are allowed, each folder itself and everything
  in it, and so are reads of `~/.bun/install` when the `pi` on your `PATH` was installed with
  bun (Pi's own code); reads of the project's own `.pi` folder, its `.lean-ctx.toml` and every
  `.env` under it are allowed, so a worktree reads them through its links; writes outside the
  project are allowed only under `/tmp/*`. The policy checks lean-ctx's `ctx_shell` and the
  process tool as shells, so their commands meet the same folder checks, and treats `python3`
  as a command that only reads. It allows `bash`, which the project's
  `.pi/extensions/modelb-no-bash.ts` removes from the session, and asks about `ctx_call`,
  `lean_ctx` and `ctx_execute`.

Until the project is trusted, Pi does not load any of them: the hooks do not run and the
policy does not apply. If a saved decision says the project is untrusted, Pi skips them without
asking. Only your global policy,
`~/.pi/agent/extensions/pi-permission-system/config.json`, applies then.

**Trusting a project.** Open Pi in the project's root and run `/trust`. Pi saves the decision
in `~/.pi/agent/trust.json`. A saved decision applies to a directory and everything below it,
and the closest one wins: if you once declined trust for your home directory, every project
under it is untrusted until you run `/trust` in that project.

**What `init`, `modelb-axi agents` and `modelb-axi migrate` do.** `init`, `modelb-axi agents`
and `modelb-axi migrate` record the project root as trusted in `~/.pi/agent/trust.json` unless Pi already trusts it.

A saved `false` for that exact root is left, and reported with a warning, unless you pass
`--force-managed`.

A locked or unreadable `trust.json` is left as it is, with a warning.

**What the summary tells you.** The summary reports `trust` and `trust_write`. `trust` is Pi's
saved decision for the project after the step: `trusted`, `untrusted`, `ask` (no saved
decision, so Pi will ask) or `unknown` (Pi's files could not be read). `trust_write` is what
the step did: `written`, `unchanged`, `left`, `refused`, or `planned` under `--dry-run`. This is
Pi's saved decision only; starting Pi with `--approve`, or an extension, can decide differently
for one session.

For the cases left alone, run `/trust` in Pi from the project root.

**Where workflow permissions come from.** Workflow permissions come from each project's policy,
loaded once the project is trusted, by `init`, `modelb-axi agents`, `modelb-axi migrate` or
`/trust`.

The installer reads your global policy only for the `no_mistakes_output` verdict, where
no-mistakes runs with agent `pi`, and never writes it.

**Updating an existing project's policy.** Run `modelb-axi migrate` from the project's root to
re-render its agent definitions and its policy, for example after upgrading Model B. A policy
you have edited is left alone unless you pass `--force-managed`.

**Not committed.** The hooks, the policy and the rest of `.pi`, `.lean-ctx.toml`, `.lean-ctx/`
(lean-ctx's cache) and every `.env` are machine-specific: the project's `.gitignore` ignores them, so they are not
committed. A project can keep any of them committed with `init --tracked-renders`, or with the
`# tracked:` line in Model B's block in `.gitignore`. A CR's worktree does not get them from
its checkout. `worktree-flow.py start` links each one the main tree has into the new worktree
(`.pi` to `../../.pi`), so the worktree reaches the main tree's hooks and policy through the
link. A worktree started from a base whose
`.gitignore` does not ignore them gets no links; run `modelb-axi agents` (or `migrate`), commit
`.gitignore`, then start the worktree again.

**A fresh clone.** A clone has none of these files. Recreate each `.env` by hand, with the
same keys as the original, until a migrate step can do it. Once the `.env` exists,
`modelb-axi migrate` renders `.pi` again, the hook wiring included, and `.lean-ctx.toml`.

**lean-ctx's project config.** `init` also writes `.lean-ctx.toml`, lean-ctx's project config:
the knowledge store's fact cap and automatic consolidation off. It needs no `lean-ctx trust`,
which is lean-ctx's decision and not Pi's `/trust`. `modelb-axi agents` re-renders it; one you
have edited is left alone unless you pass `--force-managed`.

**Creating a project.** For example:

```sh
modelb-axi init --name "My Project" --token myproject --acronym MYP --mode solo --repo-shape standalone --stacks python --release-targets pypi --owner your-github-name --target ~/code/myproject
```

`--release-targets` names where a release publishes (`pypi[:<dir>]`, `npm[:<dir>]`,
`crates[:<dir>]`, `maven-central[:<dir>]`, `arduino:<file>:<MACRO>`, `github-assets`, or none);
`init` builds the project's release workflow from it and the stacks.

The project records its visibility, `public` or `private`. A fresh project usually has no
GitHub remote yet, so it records `private` unless you pass `--visibility public`.

Add `--dry-run` to see what would be written without writing anything.
<!-- install-guide:end project-trust -->

## Marked regions

Release notes link to this guide; they never repeat its text. Each section above sits between
two marker lines, and those regions feed the generated Pi package README, unchanged:

- a region opens with `<!-- install-guide:begin <name> -->` on a line of its own;
- a region closes with `<!-- install-guide:end <name> -->` on a line of its own, with the same
  name.

Names are lower-case words joined by hyphens, each name is used once, regions are never
nested and never empty. This section is outside every region and is not copied. To change the
install instructions, edit this file; the package README is generated from it.

The PyPI project page shows the whole guide, this file unchanged, as the package readme.
