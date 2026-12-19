---
name: crucible-report-rust
description: Run Rust tests through Crucible's rust client, which runs them with nextest and records the run (llvm-cov for coverage; rustc errors to the compile panel). Use for every cargo test or check run — RED, GREEN, VERIFY or regression.
---

# Rust tests through Crucible

The client is `~/.crucible/clients/rust-crucible.py`; its `--help`, and each verb's, is the reference. Every run
goes through it, under your agent id, from the workspace root.

```bash
python3 ~/.crucible/clients/rust-crucible.py test --crate <crate> --agent <id>
```

What the help does not say about a Model B project:

- **The runner** is cargo-nextest; the client refuses one older than it supports. A crate that does not compile is
  recorded as compile errors, not as failed tests.
- **The narrowest selection** is `test --crate` with `--test` or `--filter`; the `unit` and `integration` verbs
  narrow only with `--crate`.
- **Coverage** is measured only by the orchestrator's full, green run; one failing test in any crate means none.
- **`auto-ingest` is recovery only,** for a run whose ingest failed.
- **Never run `cargo test` or `cargo nextest` directly:** the runner hook blocks it.
