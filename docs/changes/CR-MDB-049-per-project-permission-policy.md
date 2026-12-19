# CR-MDB-049 — The permission renderer allows the lean-ctx tools `ctx_call`, `ctx_execute` and `lean_ctx`

**Status:** PENDING — **SEED, not the finished spec** (filed 2026-10-02 into release 1.1.0, wave 3; re-scoped
2026-12-19 by the user's ruling, DN-restructuring-plan). The gap analysis writes the spec when this CR starts.
**Type:** fix (permission policy)
**Priority:** P2 — release 1.1.0, wave 3 (board-authoritative: read `queue`).
**Depends on:** none (board-authoritative: read `queue`, not this line)
**Labels:** permissions, pi, lean-ctx

## Re-scope (Override / Rationale)

- **Override:** this seed's earlier scope, "a strict per-project permission policy: one shell tool, named commands
  allowed, the rest asks" (user ruling 2026-10-01).
- **Rationale:** CR-MDB-121 delivered the shell-tool part (`ctx_shell` and `process` are path-checked as shells). The
  rest is not taken up. The user consented on 2026-12-19.

## The need

- **Who has it:** every orchestrator session in a project Model B renders the permission policy for.
- **What happens today:** `modelb_axi.permission_policy.render_policy` leaves `ctx_call`, `ctx_execute` and
  `lean_ctx` off the allow list, so each use of them asks the user.
- **Evidence:** on 2026-12-19 a fresh render of Model B's own policy dropped the three allows. The user ruled that
  they stay allowed, and they were added to the rendered file by hand. That file now reads as hand-modified, so a
  later render skips it, and a forced render would drop them again.
- **The goal it serves:** goal 5, light to carry.
