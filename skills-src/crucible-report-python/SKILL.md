---
name: crucible-report-python
description: Run Python tests through Crucible's python client, which runs them and records the run (unittest streamed through the client's own runner, or pytest's JUnit report; coverage.py). Use for every Python test run — RED, GREEN, VERIFY or regression.
---

# Python tests through Crucible

The client is `~/.crucible/clients/python-crucible.py`; its `--help`, and each verb's, is the reference. Every run
goes through it, under your agent id, from the project root.

```bash
python3 ~/.crucible/clients/python-crucible.py test --tests tests.test_<module> --agent <id> --project-dir "$PWD"
```

What the help does not say about a Model B project:

- **The runner:** unittest by default, streamed through the client's own runner, which writes no JUnit report. A
  pytest project declares `[python] runner = "pytest"` in its `crucible.toml`.
- **The narrowest selection** is `test --tests` with dotted paths: a module, a class or a method.
- **The interpreter** is the project's `.venv` when it has one; another is chosen with `--python`.
- **The gate** (`pre-merge-gate`, the orchestrator's) runs the suites `crucible.toml`'s `[targets]` table declares,
  or the whole suite with coverage when it declares none.
- **Coverage** measures what the project's `[tool.coverage.run]` declares; scripts the tests run as subprocesses
  are measured only with `patch = ["subprocess"]` there.
- **A test module never edits `sys.path`:** the suite runs from the project root and imports the project's own
  test package.
- **`auto-ingest` is recovery only,** for a pytest run whose ingest failed.
