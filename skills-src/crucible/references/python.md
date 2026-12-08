# Crucible — Python stack (thin router)

**Authority:** the Model-B-owned bundled skill `crucible-report-python`
(in the project's `.agents/skills/crucible-report-python/`, rendered by `modelb-axi init` or `modelb-axi agents`)
— the full verb surface (`test --tests <dotted.path>`, `regression
[--coverage]`, `check`, `auto-ingest` (recovery only), gates), endpoint routing,
venv/interpreter rules, and report locations live THERE. Read it before
running anything.

Model B deltas only:

- Client: `~/.crucible/clients/python-crucible.py` — Crucible's installed
  client, listed in `~/.crucible/crucible-clients.json`; a project runs the
  installed client (see the `crucible` skill).
- Agent naming: `CR-<ACRONYM>-NNN-<cycle id>-<ROLE>` for TDD-role agents;
  the project's `$WORKFLOW_ORCHESTRATOR` for orchestrators. Pass `--agent` and
  `--project-dir` explicitly.
- Runner: a unittest run streams its results through the client's own runner,
  which sends them to the board as it works: it writes no `TEST-*.xml` report
  and prints no `ingest junit:` line. A pytest project declares
  `[python] runner = "pytest"` in its `crucible.toml`; a pytest run still
  writes its JUnit report, which the client sends with the run.
- Tier dispatch: the gate runs a unittest discover script over
  `<dir>/<tier>` as that tier's verb, without a top-level directory, so a test
  module imports the project's own test package and never puts its own
  directory on `sys.path`.
- Coverage: the client's default coverage source is the project's coverage
  config (`[tool.coverage.run]` in `pyproject.toml`, or `.coveragerc`); with
  nothing declared there it measures the project root and warns
  `coverage-source-undeclared`.
- Subprocesses: scripts the tests run as subprocesses are measured only with
  coverage.py 7.14 or later and `patch = ["subprocess"]` in the project's
  coverage config, and only in a child whose interpreter has coverage.py and
  inherits the environment.
- Stale data: the client erases the previous run's coverage data itself
  before a coverage run.
- Declared suites: a project declares its suites in `crucible.toml`'s
  `[targets]` table, one `[targets."<tier>"]` or `[targets."<tier>/<label>"]`
  entry each, naming `framework` (unittest or pytest), `start_dir` and,
  optionally, `pattern`. `pre-merge-gate` composes them: each runs alone under
  its key's tier, `e2e` excluded, and a malformed entry is refused before
  anything runs. A project that declares none keeps its one whole-suite gate.
