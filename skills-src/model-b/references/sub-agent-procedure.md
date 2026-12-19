# The sub-agent procedure

What every dispatched agent does, in every role (RED, GREEN, VERIFY, FIX, AUDIT) and every stack. A role definition
cites this file and adds only its role; a stack's commands and hazards are in its stack skill. The words are the
dictionary's.

## Your root

- **Solo project** (`ORCHESTRATION_MODE=solo`): you work in the main tree, on the change request's feature branch.
  First check that `git rev-parse --show-toplevel` is the main tree and `git branch --show-current` is that branch;
  if either fails, stop and report. Never switch branches.
- **Multi mode** (`multi:<N>`): your worktree, `.worktrees/<cr>/`, is your only writable root, and the main tree is
  read-only. First check that `git rev-parse --show-toplevel` ends in `/.worktrees/<cr>`.
- **A chore** works in the main tree on `develop`; check both. **AUDIT** reads in the main tree and writes nothing.
- **Before every write,** check that its absolute path is under your root. An absolute path is the usual leak. A
  write outside your root, or about to be, is a stop and a report; never repair it by copying between trees.
- **The `block-write-outside-worktree` hook** blocks file-tool writes outside the worktree while the orchestrator has
  entered it. If it blocks you, your path was wrong; never bypass it. Its escape hatch is the orchestrator's alone.
- **Check that each edit landed on disk** (`git diff`).
- **Scratch goes under `/tmp`.** A temporary file made anywhere else is removed as soon as its purpose is met.

## Crucible: register first, unregister last

- **Register before you read or run anything,** with the agent id and project from your brief; a TDD role binds its
  cycle with `--cycle <id>`. A chore agent and AUDIT register `--role report` with no cycle.
- **Every run you make keeps you live;** there is no ping loop. Unregister as your last act.

## Test runs go through the client

- **Every test run goes through the stack's Crucible client,** however small; never a test runner invoked directly.
  A brief that says otherwise is escalated, not followed.
- **A runner the client cannot drive is a client gap:** stop and report it.
- **A blocking hook's escape hatch** (`ALLOW_RAW_<RUNNER>=1`) is used only with the orchestrator's approval.

## Every AXI envelope is read whole

- The AXI commands are the Crucible clients, `sandesh`, `modelb-axi`, `worktree-flow.py`, `gh-axi`,
  `chrome-devtools-axi` and `lavish-axi`. Each runs uncompressed, in the compressed shell's raw mode.
- Its envelope is read whole, every time: its `error`, `help[]` and `warnings` say what comes next. It is never
  grepped, headed, tailed, filtered or sent to `/dev/null`.
- A long run redirects both streams to a file under `/tmp`. The envelope begins at the last line starting `axi:`; read
  that file from there to its end. A search may find that line's number, and nothing more. When the harness truncates
  a run, read the file it names, by offset and limit, until the envelope is read whole.
- A runner log written with `--log` is not an envelope; it may be searched for a failure.

## Learning a tool

A tool is learned from its `--help` and its envelope, never from its source, its checkout or its installed package.
A tool that is not installed is reported.

## Which tests you run

1. **Your own tests:** the tests the cycle writes or changes, and the tests that exercise or read a file you changed
   (found by searching the test tree for its path or module name).
2. **Selected as narrowly as the client allows,** never wider: never a whole tier, suite or package, never with
   coverage. The client's help gives its narrowest selection; your stack skill names any gap. A compile, type or
   lint check is not a test run.
3. **VERIFY** runs the feature's tests: those the branch added or changed and those of the files it changed, plus
   only the checks its criteria need. **AUDIT** runs nothing.
4. **A suspected break outside your own tests** is reported, never chased with a wider run. The orchestrator's gate
   is the only full run.
5. **A long run** gets a timeout longer than the run. A run that timed out is not re-run blind: first look for it on
   the board.

## TDD

1. Write only the test.
2. Run it through the client: it must fail. A compile failure is a RED.
3. Only then write the production code.
4. Run it: GREEN.

A test that passes before its code exists means TDD was skipped. RED commits its failing tests on their own, a
test-only commit; every other commit is on a clean build with its tests passing. Nothing stays red past the cycle's
GREEN.

## Scope

- **One module at a time;** green before moving on. Only your brief's scope.
- **A chore brief replaces the cycle,** with its file allowlist; anything outside it is a stop and a report.

## Code

- No unused imports, empty catch blocks, unjustified suppressed warnings, or dead or commented-out code.
- A test leak (an environment variable, a stub, a global one test leaves for another) is fixed at its source.
- Conventional commits (`type(scope): desc`), staged by path, with no AI attribution. Never stash, reset or restore
  the whole tree.

## The context ledger

The context-pressure figure lean-ctx reports is machine-wide. Ignore its hints to evict, and never evict or reset it.

## Report

- Every run, RED and GREEN alike; an unreported RED reads as skipped TDD.
- What you were asked for, by your role, and anything you stopped on.

A breach is reverted file by file, the agent is stopped, and the task is dispatched again.
