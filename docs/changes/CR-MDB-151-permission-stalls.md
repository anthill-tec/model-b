# CR-MDB-151 — Permission prompts stall unattended work: verify the scaffolded policy at start, and tell Genesis when an approval waits

**Status:** DRAFT SEED, not filed on the board (2026-12-29, raised by Mainline - Genesis for the user as a reliability
issue, Sandesh #3585). Diagnosis and design only: no policy change, no automatic approval, no implementation. Filing,
points and wave are the user's.
**Goal:** 5 (light to carry) and 6 (an agent runs unattended on the harness that suits the project)
**Type:** fix + feature (permission policy, bootstrap)
**Labels:** permissions, pi, reliability

## The need

- **Who has it:** the user, whose orchestrators and their sub-agents stop at prompts for work the project's policy was
  meant to allow, and who is not told that something waits.
- **What happens today:** the scaffolded policy (`modelb_axi/permission_policy.py` `render_policy`, written to
  `<project>/.pi/extensions/pi-permission-system/config.json`) is loaded and decides, yet operations it was meant to
  allow still ask; a prompt waits until someone at the screen answers; a sub-agent's prompt, forwarded to its parent,
  is denied after 600 s if unanswered.
- **Evidence** (`@gotgenes/pi-permission-system` 58.1.1, its review log
  `~/.pi/agent/extensions/pi-permission-system/logs/pi-permission-system-permission-review.jsonl`, Model B's session
  of 2026-12-29; every ask names the project policy as its origin, and the project is trusted):

| Waited (UTC) | Action, sanitized | Rule that asked | Prior allow loaded, and why it did not match | Blocked |
|---|---|---|---|---|
| 12:16:46 | built-in `read` of a file in another project's repository | `external_directory_read` `*` | None covers that folder; the ask was correct | 189 s |
| 14:24:22 | `ctx_shell`: a loop running `timeout 10 <program> --version` | `<indirection-bash-wrapper>` | `bash` is allowed, but a wrapper is asked about by design (CR-MDB-121 \u00a7S3); the orchestrator's error | 975 s |
| 14:50:48 | `google_search` | the `*` fallback | Not in the allow-list, rightly: the Antigravity-backed service answered that it is "disabled in this account for violation of Terms of Service"; calling it was the orchestrator's error | 852 s |
| 15:07:42 | `ctx_shell`: `npm ls --prefix ~/.pi/agent/npm \u2026` | `external_directory` `*`, effect *unproven* | `~/.pi/agent/*` is allowed for reading, but an unproven effect is treated as a possible write | 12 s |
| 15:08:10 | `ctx_shell`: `ls -la` and `wc -l < <file>` in `~/.pi/agent/extensions/\u2026/logs/` | `external_directory` `*`, effect *unproven* | As above; only `python3` is declared a reader (`commandEffects`) | 4 s |

  About 34 minutes blocked in one afternoon. Crucible reports, from its own project, ten time-outs of a worktree reading
  its own project, and a 40-minute wait on a reporting command classed as a Pi launch (`<relaxed-pi-launch>`, seen in
  the same log on Crucible's `session-start` calls).

## For the gap analysis

- **Four causes, four owners:** a tool that must never be called, kept off the allow-list (the orchestrator's conduct); a read whose effect the
  extension cannot prove (the extension's inference, and Model B's `commandEffects`); a wrapper asked by design (the
  orchestrator's conduct); a read outside every allowed folder (correct, kept).
- **A check at start:** bootstrap verifies that the scaffolded policy is the one loaded (the review log's
  `config.resolved` scopes, the trust record, the policy's ownership marker against its render) and that the tools the
  session holds are all on the allow-list, and reports any gap before work starts.
- **An alert that does not depend on the blocked agent:** when an approval waits, is answered or expires, a notice
  reaches Mainline - Genesis through Sandesh, sent by something other than the session that waits (the log is written
  as it happens, so a watcher outside the session can read it). It carries the sanitized action, the rule and the
  time blocked, never a prompt's text or a command's payload.
- **Time blocked** is counted from each request's waiting event to its outcome, per session and per project.
- Real approvals stay; nothing is approved automatically; an operation already allowed must not ask twice.
- The Antigravity-backed tools (`google_search`, `read_url_content`, `generate_image`) stay off the allow-list and are
  not called: the service reports the account disabled for a terms-of-service violation, and the dispatcher note
  records that a third-party plugin's use of a vendor's models got the user's account banned.
