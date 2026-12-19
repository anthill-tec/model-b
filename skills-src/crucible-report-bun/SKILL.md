---
name: crucible-report-bun
description: Run Bun or TypeScript tests through Crucible's bun client, which runs them and records the run (a JUnit report or the client's event stream, lcov coverage, type and load errors). Use for every Bun test run — RED, GREEN, VERIFY or regression.
---

# Bun tests through Crucible

The client is `~/.crucible/clients/bun-crucible.py`; its `--help`, and each verb's, is the reference. Every run
goes through it, under your agent id, from the package directory.

```bash
python3 ~/.crucible/clients/bun-crucible.py test --tests tests/my-feature.test.ts --agent <id>
```

What the help does not say about a Model B project:

- **What runs** is declared in `package.json`'s `crucible.targets`: the entry marked `"test": true`, else Bun's own
  runner. The older `crucible.testScript`, `crucible.reportPath` and `crucible.rawReport` keys are refused.
- **The narrowest selection** is `test --tests` with paths relative to the package directory, and `--name` for a
  test's name; an integration script narrows only through the arguments its `integration` verb passes it.
- **Coverage** (lcov) is measured only by the orchestrator's full, green run.
- **A suite that fails to load** is recorded as compile errors, not as failed tests.
- **Never run `bun test` directly:** the runner hook blocks it.
