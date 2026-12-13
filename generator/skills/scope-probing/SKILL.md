---
name: scope-probing
description: Check a project's declared gate-scope map against known changes, by running the scoped pre-merge gate on each and comparing the suites it selects with the expected ones. The orchestrator's skill. Use after the map is committed or changed, after tests move between suites, or when a module, package or suite appears.
---

# Scope probing

A scoped pre-merge gate runs only the suites a change selects through the project's `[gate.scope]`
map. A map that is too narrow silently skips tests that matter; one that is too broad saves nothing.
Neither shows until a scoped gate runs on a known change. A probe is that run: a known change, the
selection expected for it, and the selection the gate makes.

## When to probe

- After the map is committed or changed on develop. A draft map is committed as a chore, probed,
  and fixed forward; a map is never probed before it is committed.
- After tests move between suites, and when a module, package or suite appears.
- Only when no plan cycle is active, under the orchestrator's own unbound registration, so no probe
  files under a CR. While a cycle is active the board refuses an unbound run
  (`unattributed-run-refused`), and the tool reports that refusal as `ERROR:`.

## What to probe

- One probe per suite's own tests.
- One per shared source area, and one per declared cross-stack coupling.
- One ignored-only change (`FULL:all-ignored`) and one new path no glob covers (`FULL:unmapped`).
- On rust and Maven with no table, every declared suite is selected, so only `FULL:` probes
  discriminate. There, probe what the build graph cannot see and a `full` glob must cover:
  `build.rs`, fixtures read across units, resources, CI and config files.

Keep the set small: every probe is a real gate on the project's board.

## Where the probe set lives

`scope-probes.tsv` at the project root, committed, and matched by an `ignore` glob in the map. One
probe per line, tab-separated; `#` comments and blank lines are skipped:

```text
<name>	<expected>	<path> [<path> ...]
```

`<expected>` is a comma-separated suite list, or `FULL:<reason>` with the reason one of
`full-glob`, `unmapped`, `all-ignored` or `no-narrowable-suite`.

## Cost

- Each probe is a real gate; a `FULL:` probe is a full gate.
- Pass `-- --skip-lint --skip-unit-check` (add `--skip-check` where the stack's client has it).
- Re-run one probe with `--only <name>`.
- Rust probes may share one `CARGO_TARGET_DIR` (a scoped gate runs no `cargo clean`). A `FULL:`
  probe cleans it unless `--keep-target` is passed after `--`.

## Safety

- Each probe runs in a temporary detached worktree at the map's base; nothing is committed or
  pushed, and the worktree is removed after every probe, also on Ctrl+C.
- Each probe files a gate milestone with no CR on the project's board.
- A rust probe waits on, and holds, the repository's gate lock.

## Reading a MISMATCH

- A suite missing from the actual selection: the map is too narrow. Add the glob or the coupling.
- An extra suite: the map is too broad.
- `unmapped`: names a path no glob covers.
- A `full` glob wins over `ignore`.

## The tool

```sh
~/.agents/scripts/scope-probe.py --spec PROBES [--stack STACK] [--project-dir DIR] \
    [--agent ID] [--out DIR] [--only NAME] [-- GATE_ARGS ...]
```

Run it as shown, never through `python3`. Its `--help` is the authority.

- `--spec PROBES`: the probe set.
- `--stack STACK`: python, bun, rust, quarkus or java (default: the project's `PROJECT_STACKS`).
- `--project-dir DIR`: the project's git top level (default: that of the cwd).
- `--agent ID`: the agent id (default: `WORKFLOW_ORCHESTRATOR`).
- `--out DIR`: the output directory (default: a new temp directory).
- `--only NAME`: run only this probe.
- Arguments after `--` are passed to every gate run.

Output: `<out>/summary.tsv` (`probe`, `expected`, `actual`, `verdict`, `secs`), each gate's
stdout and stderr as `<out>/<probe>.envelope` and `<out>/<probe>.stderr`, and an AXI envelope on
stdout. Progress goes to stderr.

Verdicts: `MATCH`, `MISMATCH`, `ERROR`. Exit codes: 0 every probe matched; 1 a probe mismatched or
errored; 2 usage error (no gate ran); 130 interrupted (after cleanup).
