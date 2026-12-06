# CR-MDB-117 — The installer, `init` and the scaffold follow Crucible 0.5.0: no xmlrunner, no default board, python's `[targets]` table

**Status:** PENDING — **SEED, not the finished spec** (filed 2026-11-30 by the user's ruling on CR-MDB-108's
spec pre-review, its findings P1 and P2: the code side of the 0.4.0 doc-sync). Gap analysis and the spec happen in
order when this CR starts. Pre-review: due (it changes the installer and what `init` writes into every project,
and the user's ruling was needed). **Retargeted to Crucible 0.5.0 (user, 2026-12-06, on Crucible's #1839):** item 3
adds python's `[targets]` table; 5 points become 8; any further split is decided at the gap analysis.
**Type:** fix (installer, scaffold)
**Priority:** P1 — release 1.0.0, wave 2, right after CR-MDB-108 (board-authoritative: read `queue`).
**Depends on:** CR-MDB-108 (the texts it points to). Off the board: Crucible 0.5.0 installed locally.
**Labels:** installer, scaffold, crucible, python
**Design reference:** CR-MDB-108; Crucible's requests #1520 (CR-CRU-224) and #1613/#1619 (CR-CRU-252/259);
PRD-model-b-rationalization D7.

## Context

Crucible 0.4.0's python client runs unittest through its own streamed runner (no xmlrunner), and a client whose
project and install `crucible.toml` name no `[client] url` refuses rather than using a shipped default board.
CR-MDB-108's spec pre-review found that both reach Model B's code, not only its texts. Crucible 0.5.0's declaration
schema (version 13) makes the python stack's `crucible.toml` entry a `[targets."<tier>[/<label>]"]` table, which a
project `init` scaffolds for python must carry.

## Scope (seed)

1. **No xmlrunner** (P1): `modelb_axi/requirements.py`'s `PYTHON_VENV_ROUTE` installs `coverage` only
   (`uv venv --python 3.14`, `uv pip install coverage`); the installer drops its `xmlrunner` module probe
   (`requirements.py`, `toolchains.py`) and its `python.xmlrunner` verdict key; `init`'s Setup task, the install
   guide (and its mirror) and the bootstrap skill's Step 0.7 (`import coverage`, which takes its remediation from
   `PYTHON_VENV_ROUTE`) follow.
2. **No default board** (P2): the `crucible.toml` that `modelb-axi init` writes (`scaffold.py`'s
   `CRUCIBLE_TOML_TEXT`) no longer says it keeps the project on a shipped default board; it says the client reaches
   the board the project's or the install's `crucible.toml` declares in `[client] url`, and refuses when neither does.
3. **Python's `[targets]` table** (Crucible 0.5.0, declaration schema v13): the `crucible.toml` that `init` writes
   for a python project declares its suite as a `[targets."<tier>"]` table with `framework` (`unittest` or
   `pytest`), `start_dir` and, where it differs from the default, `pattern`; `migrate` and `agents` follow where they
   write that file.
4. **The guards move with it:** `tests.test_bootstrap_shutdown_registry`, `tests.test_init_tool_verdicts`,
   `tests.test_project_tools_setup`, `tests.test_installer_stack_selection`, `tests.test_install_guide`,
   `tests.test_crucible_project_config`, `tests.test_scaffold`, and every module reading a file it changes.

## To measure at gap analysis

- Every reader of `PYTHON_VENV_ROUTE` and of the `xmlrunner` probe; what `install.toml` records today and how an
  older record without the key reads.
- The score (8 points, user 2026-12-06; 5 filed before) and the behaviour units; whether item 3 splits out.
- What the installed 0.5.0 python client does with a project that declares no `[targets]` table, and what `init`
  writes for a project whose tests are not under `tests/`.
