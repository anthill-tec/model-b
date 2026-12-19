---
name: crucible-report-java
description: Run Quarkus or Java tests through Crucible's maven client, which runs them with Maven and records the run (surefire and failsafe reports, JaCoCo coverage, compile errors). Use for every Maven test run — RED, GREEN, VERIFY or regression.
---

# Java tests through Crucible

The client is `~/.crucible/clients/mvn-crucible.py`, shared by the quarkus and java stacks; its `--help`, and each
verb's, is the reference. Every run goes through it, under your agent id, from the project root.

```bash
python3 ~/.crucible/clients/mvn-crucible.py unit --test MyServiceTest --module <module> --agent <id>
```

What the help does not say about a Model B project:

- **The narrowest selection** is `unit --test <Class>`; an `*IT` class runs through
  `integration --system-prop it.test=<Class>IT`.
- **The tiers:** `module` needs `--module` or a declared profile; `integration` runs `verify` and files failsafe's
  reports; `e2e` runs only the project's declared `e2e` profile. A tier with nothing declared is refused, never
  replaced by another.
- **Coverage** (JaCoCo) is measured only by the orchestrator's full, green run.
- **A compile failure** is recorded as compile errors, not as failed tests.
- **Never run `mvn test` or `mvn verify` directly:** the runner hook blocks it.
