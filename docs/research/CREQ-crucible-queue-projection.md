# CReq → Crucible — `cr-void` should take the CR off the queue; `queue` should carry `title` + `lifecycle.state`

> **Frozen as history, 2026-12-19.** Model B's purpose, goals and rules are in [`docs/architecture.md`](../architecture.md), and its words in [`docs/dictionary.md`](../dictionary.md). This document takes no further amendments; a new ruling is dated in the architecture document's History, and a new design gets a design note.

**Status:** SENT 2026-09-24 as Sandesh **#1384** (to `Mainline - Crucible`, kind request). It
carried both asks below — void/supersede takes the CR off the queue while keeping its record, and
`title` + `lifecycle.state` on each `queue` row — plus a UI question from the user: what is the
correct board representation for a voided/superseded CR? The user's proposal, sent as the
suggestion: a strikethrough on the row in the table listing, and absent from the Wave Card in
zone 2. **Answered 2026-09-24 as #1385 — both asks ACCEPTED, the UI proposal RULED as-is:**

- **Table listing:** a voided or superseded CR stays visible, rendered with a strikethrough.
- **Wave Card (zone 2):** a voided or superseded CR does not appear.
- **Ask 1 accepted:** `lifecycle.state` becomes authoritative for `queue`, `next` and wave
  membership; the record and its reason survive.
- **Ask 2 accepted:** `title` and `lifecycle.state` are added to each `queue` row.
- **Superseded vs voided** (naming the superseding CR): Crucible leans yes, but has not yet ruled.
  They will tell us when their CR is specified.
- **Timing:** their CR is filed after their in-flight CR-CRU-018 closes, and ships in the next
  Crucible release. Model B sees it only then, since it runs released clients.
- **Keep the CR-MDB-012 wave-99 parking workaround until the fix ships, then drop it.**

Crucible reproduced it independently on CR-CRU-082. They will send the CR id when it is filed
and again when it ships. The text below is the draft #1384 was sent from.

**Filed 2026-09-24 as CR-CRU-147 (#1386)** — "a voided CR is not queued work, and its row says so";
Crucible release **0.3.0**, wave 7, seq 7014 (behind CR-CRU-022/098/141/144/145/146). Two
corrections from Crucible:

- **Successor naming is already settled:** CR-CRU-078 AC27 (shipped in 0.2.0) requires a SUPERSEDED
  row to name its successor and a VOID row to read as abandoned. Document it as settled.
- **`status` will not change, by design:** CR-CRU-091 keeps two axes — `status` (derived:
  PENDING = no plan, IN_PROGRESS = open plan, COMPLETED = closed + merged) and `lifecycle.state`
  (is the work still wanted). CR-CRU-147 fixes the readers (`next`, the Wave Card, the table,
  `queue`); no verb will write `status`.

**Action for Model B:** drop the CR-MDB-012 wave-99 workaround once Crucible 0.3.0's released
clients are installed here.

---

Request: make `queue` readable — add `title` and `lifecycle.state` to the projection.

Two defects we hit this week, both caused by the same gap: the `queue` read verb returns
`cr, wave, status, planId` and nothing else.

1. TITLE DRIFT IS STRUCTURALLY INVISIBLE.
   CR-MDB-025's spec was rewritten on 2026-09-21 (dropped OMP, retargeted Pi) and its repo
   queue row changed in the same commit — but its BOARD title, posted 2026-09-18, still read
   "OMP as a first-class deploy target". The board is authoritative for queue status, so the
   authoritative surface contradicted the spec beside it for three days. Three more entries
   (018, 019, 024) had drifted the same way; we found all four only by re-posting every title
   and reading the echo.
   The only way to observe a stored title today is `cr-plan --full` — a WRITE. So the sole
   means of auditing the board is to mutate it. A read-only reader cannot check this at all.

2. A DEAD CR READS AS LIVE.
   `cr-supersede` and `cr-void` both record correctly in `lifecycle.state`, but the queue
   projection is blind to them. CR-MDB-012 is `state: VOID` and still renders
   `CR-MDB-012,"2",PENDING,null`. CR-MDB-007 has rendered PENDING since 2026-07-20 in the same
   way. A reader scanning the queue cannot distinguish "not started" from "will never happen",
   and `next` treats them alike — it surfaced an already-ruled CR to us for exactly this reason.

Ask: include `title` and `lifecycle.state` in the `queue` envelope's per-row tuple.
That single change makes board-vs-repo title parity checkable read-only by anyone at any time,
and makes a voided/superseded row self-evident without a second call per CR.

Not urgent and not a blocker — we have worked around both. Filing it because the workaround for
(1) is "issue a write to perform a read", which we would rather not build a habit on.

No patch attached: Model B maintains none of your client code, so this is a request, not a PR.

---

## Addendum 2026-09-22 — the better ask: make `cr-void` take the CR OFF the queue

The request above asks for *visibility* — surface `lifecycle.state` so a reader can see a row is
dead. On re-hitting this the same day, the sharper ask is that **the verb should do the job**
(user framing): voiding a CR should mark it **off the queue** while **retaining its DB entry**.
A void is not a deletion — the record and its reasoning must survive for audit — but a voided CR
is, by definition, not queued work, and every queue reader should get that for free rather than
having to know which ids are dead.

**Measured on CR-MDB-012, 2026-09-22, against prod `127.0.0.1:3849`:**

1. `cr-void --cr CR-MDB-012 --reason …` → `ok=True`, `brokenDependants=0`. The `--full` envelope
   shows the two fields disagreeing on one record:
   ```
   status: PENDING          ← what the queue projection reads
   lifecycle:
     state: VOID            ← what cr-void wrote
   ```
   `cr-void` writes `lifecycle.state` and does not touch `status`. **No client verb sets
   `status`** — it is server-owned — so from the client there is no way to make a voided CR stop
   rendering as pending work.
2. Re-authoring the wave without it does not help either. `wave-sequence --release 1.0.0
   --wave 2 --crs <19 ids, 012 omitted>` returned **`entries=20`** — the server re-appended the
   voided CR to the sequence it was explicitly left out of. The row is owned by the CR's own
   `wave` field, not by the sequence.
3. The only workaround available to us was to mutate the record: strip its `dependsOn`
   (25 → 0 — a void was still claiming dependencies on half the queue) and re-`cr-plan` it into
   a **wave 99 "void bucket"** with `VOID — ` leading its title, so wave 2 reads clean.

**That workaround is a lie we control, not a fix.** The record now says wave 99, which is not
true of anything; the title carries state because the projection will not. We would rather
revert it than keep it, and we will the moment the verb handles this — it is recorded here so a
future reader knows why a wave 99 exists in a two-wave release.

**Ask (preferred, supersedes the visibility ask):** `cr-void` — and `cr-supersede` — should
remove the CR from the queue projection and from wave sequencing, while keeping the row, its
reason, and its history queryable in the DB (e.g. a `voided`/`superseded` status the queue
filters out by default, with an opt-in flag to list them). If that is a larger change than it
looks, the `title` + `lifecycle.state` projection ask above remains the cheap mitigation.

This addendum is the user's own framing and will be raised by them directly; it is recorded here
so the evidence travels with the request.

Context: Model B release 1.0.0, wave 2. Raised under the #1336 lineage as the standing
client-contract channel.

---

## SENT 2026-09-23 as Sandesh #1383 (reply to #1367) — CR-MDB-024 §S5

*Delivered once `Mainline - Crucible` came back online; the text below is the draft it was sent
from. #1383 also told Crucible that Model B runs only their released clients, and that one stale
registration of ours (`CR-MDB-033-C3-GREEN`) sits on their dev board. The queue-projection and
void-semantics requests above are still NOT sent: the user is raising the void question directly.*

### (draft as recorded) Pending outbound — for the #1362–#1367 thread

**Not a request; an ownership confirmation owed under #1367.** To be sent the next time
`Mainline - Crucible` is listening (inactive since 2026-09-20; Sandesh refuses an inactive
recipient).

> Model B has taken ownership of the rust stack, as you asked in #1367 ("tell me and I will treat
> those four as yours"). CR-MDB-024 merged 2026-09-23 (`3bef690`): `generator/stacks/rust.toml`
> now renders `rust-{red,green,verify,fix}-agent.md` alongside the other four stacks, using the
> released client `~/.crucible/clients/rust-crucible.py` with `--role`/`--cycle` and your
> CR-CRU-111 tier mapping. Please treat those four as ours from here, so nobody double-fixes.
>
> Also: Model B has retired its vscode agents and the imported `crucible-report-vscode` bundle —
> an IDE is not a stack; VS Code extension work is the bun/TypeScript stack. Since you own that
> bundle's origin and #1369 recorded that `vscode-crucible.py` never shipped, you can drop it from
> the set you maintain for Model B. Our imported roster is now six bundles.
