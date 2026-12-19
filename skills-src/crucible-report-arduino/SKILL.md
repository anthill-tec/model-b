---
name: crucible-report-arduino
description: Run Arduino firmware tests through Crucible's arduino client, which runs the native host suite and records the run (JUnit reports, arduino-cli compile errors). Use for every firmware test run — RED, GREEN, VERIFY or regression.
---

# Arduino firmware tests through Crucible

The client is `~/.crucible/clients/arduino-crucible.py`; its `--help`, and each verb's, is the reference. Every run
goes through it, under your agent id, from the project root.

```bash
python3 ~/.crucible/clients/arduino-crucible.py unit --agent <id>
```

What the help does not say about a Model B project:

- **The tiers:** `unit` runs `tests/native` on the host, `integration` runs `tests/sim`, `e2e` runs `tests/hil` on a
  board. A `junit-<tier>` target declared in `tests/native/Makefile` runs instead of the tier's folder; a tier with
  neither is refused.
- **Native tests cover pure modules only.** A module that touches hardware is tested with ArduinoFake
  (`test --dir tests/native-mock`) or on the board.
- **The narrowest selection** is `unit --tests` or `--name`; `integration` and `e2e` cannot narrow (a client gap).
- **A run with no case, or only skipped ones,** is refused rather than recorded as a pass.
- **Coverage** is measured only by the orchestrator's full, green run.
