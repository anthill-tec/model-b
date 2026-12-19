---
name: bootstrap
description: Start-of-run bootstrap for a Model-B orchestrator session (Mainline or Track). Registers the session's Sandesh address and starts Sandesh's wake watcher through the harness's Sandesh extension, reloads the in-flight work from the Crucible board (the plan, its active cycle, `next`), and loads the last-held implementation-queue status. A Mainline session reads the implementation queue from Crucible and reports to the USER; a Track session just enables its notifier, reloads any in-flight cycle, informs MAINLINE of its status, and waits for instructions. The orchestrator ROLE is passed as the argument — `/bootstrap mainline` (the single per-project coordinator) or `/bootstrap track <N>` (a numbered worker, N = 1, 2, 3, …). Use when the user types "/bootstrap", or says "bootstrap", "new run starting", "start of day", or "boot the orchestrator".
---

# Bootstrap

Brings one orchestrator session online: its rules, its identity, its wake, its in-flight work. Mainline (or Solo)
then reports to the user; a Track reports to Mainline. Bootstrap starts no work: it reports and waits.

## Step 0 — The role

Take it from the argument: `mainline` (or `main`) is Mainline; `track <N>` or a bare `<N>` is Track N. With no
argument, take it from the carried session context or its Sandesh address; if still unclear, or the argument is
malformed, ask the user once. Never assume a role.

## Step 1 — Read the rules and the identity

1. **The mode:** `ORCHESTRATION_MODE` in the project's `.env` (read `.env` with the harness's own file read). `solo`
   reads the Mainline rules and has no worktrees; `multi:<N>` reads the role's rules, with a worktree per change
   request. With no key, a Track (or an orchestrator id starting `track`) is multi; else solo; tell the user that
   `modelb-axi migrate` writes the key.
2. **The rules,** before acting: `~/.agents/skills/model-b/references/orchestration-common.md`, the role's file
   (`orchestration-mainline.md`, or `orchestration-track.md`), `sandesh.md`, and the project's `AGENTS.md`. The
   role's rules win over this skill.
3. **The goals:** the project's `docs/architecture.md` and `docs/dictionary.md`. Tell the user when either is
   missing.
4. **The identity,** from `.env` by key:
   - `SANDESH_PROJECT` is `<Project>`; the address is `Mainline - <Project>` or `Track <N> - <Project>`.
   - `$WORKFLOW_ORCHESTRATOR` is the Crucible id, read from the environment only. Stop, registering nothing, when
     `.env` lacks it (`modelb-axi migrate` renames the old key), when the shell lacks it (`direnv allow`, or start
     the session from the project), or when a Track's is not `track<N>-<PROJECT_TOKEN>` (relaunch with the Track's
     line).
   - The client `<client>` is the `~/.crucible/crucible-clients.json` entry for a stack in `PROJECT_STACKS` (quarkus
     and java share `mvn`).
   - An empty `CRUCIBLE_PROJECT_KEY` means the project is not on the board yet: do the Setup section of its
     `AGENTS.md` first.
   - Another key missing: take it from `AGENTS.md`, else ask the user once.
5. **Checks that report and continue:**
   - `MODELB_VERSION` absent or not equal to `modelb-axi --version`: tell the user to run `modelb-axi migrate`.
   - `PROJECT_VISIBILITY` absent: the same. Present: compare it with
     `gh repo view "$(git remote get-url origin)" --json visibility --jq .visibility` (`PUBLIC` is public; `PRIVATE`
     and `INTERNAL` are private; no answer is a skipped check). A mismatch with `RELEASE_TARGETS` recorded stops
     bootstrap: tell the user to run `modelb-axi release-workflow --visibility <the repository's>` and commit it.
   - A public project: read the latest develop run, `gh-axi run list --workflow release.yml --branch develop
     --limit 1`; a red one is told to the user before any merge.
   - A python project: the interpreter the client will use (`$PY_CRUCIBLE_PYTHON`, else the project's
     `.venv/bin/python`, else `python3`) is 3.12 or later (`<interpreter> -c "import sys; sys.exit(sys.version_info < (3, 12))"`)
     and imports coverage (`<interpreter> -c "import coverage"`); else tell the user to run
     `uv venv --python 3.14` and `uv pip install coverage` at the project root.
6. **The stack skills' orchestrator references:** `references/orchestration.md` in each `.agents/skills/<name>/`
   that has one. A project with a `docs/memory/` and no rendered stack skills is told to run `modelb-axi migrate`.

## Step 2 — The knowledge store

Load the category `.env` names in `KNOWLEDGE_CATEGORY` (`orchestration-common` § Memory). Mainline or Solo restores
the category's archived facts, lists it whole, reconciles it against the board and the repository, and reports how
many facts it holds and what changed. A Track lists it only, writes nothing, and raises overtaken facts to Mainline.
A missing key or store is reported, and bootstrap continues.

## Step 3 — The wake and the registration

1. **Check before setting up:** `sandesh addressbook --project <Project> --format toon --fields
   address,status,listening`. Run `sandesh setup --project <Project>` only if the project is unknown, and
   `sandesh register --project <Project> --address "<address>"` only if the address is absent or inactive.
2. **Start Sandesh's wake watcher** through the harness's Sandesh extension, for the address and project, passed
   explicitly; the start is idempotent. Without the extension there is no wake: say so (install `sandesh-pi`) and
   continue. When `$SANDESH_ADDRESS` names another address than the role's, say so, and pass the role's address.
3. **Confirm** the address is `active` and listening in the addressbook.
4. **Register on Crucible:** `python3 <client> register --agent "$WORKFLOW_ORCHESTRATOR" --role ORCHESTRATOR`, with
   no cycle. It stays registered until `/shutdown`.
5. **Mainline or Solo:** read `python3 <client> project-meta`; if it still holds `ORCHESTRATOR_LABEL`, set
   `WORKFLOW_ORCHESTRATOR` to the `.env` value and unset `ORCHESTRATOR_LABEL`, both with `--agent
   "$WORKFLOW_ORCHESTRATOR"`.

After a wake, only fetch the ids it names; never relaunch anything.

## Step 4 — The in-flight work

From the board: `python3 <client> plans` (each plan's active cycle), then `python3 <client> next`. A Track with an
in-flight change request enters its worktree again (`modelb_worktree_enter`, `.worktrees/<cr>`) and reads
`~/.agents/scripts/worktree-flow.py status`; a Solo orchestrator checks out the feature branch and reads `git status` and `git log`.
Never resume from a todo list.

## Step 5 — Report, then wait

**Mainline or Solo** reports to the user: the queue (in progress, ready, held), the Tracks the addressbook shows
listening, any in-flight cycle, mail waiting in `sandesh inbox`, and the checks of Step 1. Then it waits for the
user's word.

**A Track** reads Mainline's record in the addressbook, then sends Mainline its status with `sandesh send --project
<Project> --from "<address>" --to "Mainline - <Project>" --kind request`: the change request it is resuming, or
idle, and the checks of Step 1. Then it waits on its watcher, never polling. Mainline is its only contact.

## Never at bootstrap

- Start change request work, dispatch agents, schedule or merge.
- Launch `sandesh notify` by hand, or loop on `sleep`.
- Kill processes machine-wide to clear a stale watcher.
