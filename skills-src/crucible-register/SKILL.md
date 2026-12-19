---
name: crucible-register
description: Register agent with Crucible on start, keep liveness through run ingests, unregister on completion.
---

# Crucible: register first, unregister last

1. **Register before anything else,** with the id and project your brief gives:
   `python3 ~/.crucible/clients/<stack>-crucible.py register --agent <id> --role RED --cycle <cycle id> --project-dir "$PWD"`,
   with your own role.
   - A TDD role (RED, GREEN, FIX, VERIFY) binds its cycle with `--cycle <id>`; the board refuses it unbound.
   - A chore agent and AUDIT register `--role report`, with no cycle.
   - The role is declared, never read from the id. The id is the dispatcher's, never one you make up.
2. **Every run you make through the client keeps you live.** There is no ping loop.
3. **Unregister as your last act:** `unregister --agent <id> --project-dir "$PWD"`.

The client's `register --help` and its envelope are the reference; a refusal says what to fix.
