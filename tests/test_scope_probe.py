"""Behaviour of ``scripts/scope-probe.py``, the scope-probing tool (CR-MDB-119 §S1; AC1-AC4).

Every test runs the tool as a subprocess on the test's own interpreter, in a temp git
repository: ``develop`` carries a committed ``crucible.toml`` with the ``[gate.scope]`` table and
a ``.gitignore`` ignoring ``.env``; the checked-out branch is ``feature/x``, one commit ahead, so
the main tree's ``HEAD`` is never ``base``; the main tree's gitignored ``.env`` holds
``CRUCIBLE_PROJECT_KEY``, ``PROJECT_STACKS`` and ``WORKFLOW_ORCHESTRATOR``, and the main tree also
holds an ignored ``.venv``, ``node_modules`` and ``target``.

The client is a stub. The sandboxed ``HOME`` holds ``.crucible/crucible-clients.json``, whose
``clients`` entry points each of ``python``, ``bun``, ``rust`` and ``mvn`` at a stub script.
The stub logs its argv, its cwd, and, in the ``--project-dir`` it was given, ``git status
--porcelain``, ``HEAD``, whether ``HEAD`` is detached, the text of every changed file, the
``.env`` and which of ``.venv``, ``node_modules`` and ``target`` exist, plus the
``PY_CRUCIBLE_PYTHON`` it was run with. Then it prints some run output, which holds an earlier,
decoy ``axi:`` block answering ``FULL:unmapped``, so only the last ``axi:`` line can start the
envelope. Then it prints the chosen envelope and exits with the chosen code. The envelopes are
Crucible 0.5.0's recorded ``--scope`` envelopes (R6), copied byte for byte into
``tests/fixtures/scope-probe/``; the ``FULL:unmapped``, ``full-glob`` and
``no-narrowable-suite`` ones are derived in this module by editing a copy of
``full-all-ignored`` (see :func:`_full_envelope`), and the refusal envelope is built here. No
test runs a real gate or reaches a board.

``HOME``, ``MODELB_HOME``, ``XDG_DATA_HOME`` and ``PI_CODING_AGENT_DIR`` are sandboxed; ``PATH``
is :func:`tests._helpers.tool_bin_dir` (the host's ``git`` and ``tar``) plus a ``python3`` link
to the test's interpreter; git's host configuration is excluded (``GIT_ISOLATION_ENV``).
"""

import json
import os
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

from modelb_axi import toon
from tests._helpers import (
    REPO_ROOT,
    TOOL_SCRIPTS_DIR,
    decode_envelope,
    git_commit_all,
    git_repo,
    repo_git,
    tool_bin_dir,
    tool_env,
    use_private_tmpdir,
    write_executable,
    write_files,
)

SCOPE_PROBE = TOOL_SCRIPTS_DIR / "scope-probe.py"
FIXTURES = REPO_ROOT / "tests" / "fixtures" / "scope-probe"

#: The manifest's client keys the tool drives (§S1: ``quarkus``/``java`` -> ``mvn``).
STUB_CLIENTS = ("python", "bun", "rust", "mvn")
PROJECT_KEY = "key-0001"
AGENT_IN_ENV_FILE = "vidushi-fixture"
ENV_TEXT = (
    f"CRUCIBLE_PROJECT_KEY={PROJECT_KEY}\n"
    "PROJECT_STACKS=python\n"
    f"WORKFLOW_ORCHESTRATOR={AGENT_IN_ENV_FILE}\n"
)
GITIGNORE = ".env\n.venv/\nnode_modules/\ntarget/\n*.log\n"
#: The gate args every probe run passes after ``--``.
GATE_ARGS = ("--skip-lint", "--skip-unit-check")
#: The flags the tool owns: a gate arg repeating one is a usage error (§S1).
OWNED_FLAGS = ("--scope", "--agent", "--project-dir", "--reports", "--log", "--suites",
               "--release", "--cycle")
SUMMARY_HEADER = "probe\texpected\tactual\tverdict\tsecs"
ENVELOPE_KEYS = {"verb", "ok", "probes", "matched", "mismatched", "errors", "out", "warnings"}
PROBE_KEYS = {"probe", "expected", "actual", "verdict", "secs"}

#: The committed project files. Each probe path below is one of them, or a missing path.
BASE_FILES = {
    "src/app.py": "VALUE = 1\n",
    "Makefile": "all:\n\ttrue\n",
    "web/app.ts": "export const value = 1;\n",
    "crates/core/src/lib.rs": "pub fn core() {}\n",
    "docs/guide.md": "# Guide\n",
    "config/settings.json": "{}\n",
    "Cargo.lock": "version = 3\n",
    "assets/logo.dat": "logo\n",
    "sub/dir/keep.txt": "keep\n",
    "tests/client/unit/test_client.py": "CLIENT = 1\n",
}
#: The map's suites: the bun fixture's two and the graph fixtures' two.
DEFAULT_SUITES = {
    "test:unit": ["src/**", "web/**"],
    "test:client-unit": ["tests/client/unit/**"],
    "unit": ["crates/**"],
    "integration": ["tests/integration/**"],
}
NO_TABLE_TOML = "# no scope map is declared here\n"

#: Run output printed before the envelope. It holds an earlier ``axi:`` block whose
#: ``scopeSelection`` answers ``FULL:unmapped``: a tool reading anything but the LAST ``axi:``
#: line onwards answers that instead of the fixture's selection.
PRE_OUTPUT = (
    "running the declared suites\n"
    "axi:\n"
    "  verb: test\n"
    "  ok: true\n"
    "  scopeSelection:\n"
    "    scope: full\n"
    "    reason: unmapped\n"
    "    suites:\n"
    "    full: []\n"
    "    unmapped[1]: decoy/path.py\n"
    "ran 3 tests\n"
)
STUB_STDERR = "stub: the gate ran\n"

#: Built here (the brief allows it): a board refusal, ``ok: false`` with an ``error`` and no
#: ``scopeSelection``.
REFUSAL_ENVELOPE = (
    "axi:\n"
    "  verb: pre-merge-gate\n"
    "  ok: false\n"
    "  error: unattributed-run-refused\n"
    "  help[1]: register --agent <agentId> --cycle <cycleId>\n"
    "  context:\n"
    "    agentId: vidushi-fixture\n"
    "  warnings[0]:\n"
)

#: The cause each pre-probe refusal must name. None of them may appear in the output of a
#: plain argument error (``ScopeProbePreflightTest.test_a_plain_argument_error_names_none_of_the_causes``),
#: so finding one in a refusal's output is evidence, not an echo of a usage line.
CAUSE_TOKENS = ("dup-probe", "nope", "ghost-probe", "/etc/passwd", "../outside.py", ".git/config",
                "nosuchbranch", "gate.scope", "test:ghost", "test:feature-only", ".env",
                "CRUCIBLE_PROJECT_KEY", "crucible-clients.json", "sub/dir", "--scope",
                "--reports", "--log", "--suites", "--release", "--cycle", "nested/probe",
                ".hidden-probe", "nul\\x00probe")


def _fixture(name: str) -> str:
    """The recorded Crucible 0.5.0 envelope ``tests/fixtures/scope-probe/<name>.envelope``."""
    return (FIXTURES / f"{name}.envelope").read_text(encoding="utf-8")


def _replace_once(text: str, old: str, new: str) -> str:
    """``text`` with its one occurrence of ``old`` replaced; a fixture that no longer holds
    ``old`` exactly once fails here, so a derived envelope never silently equals its source."""
    if text.count(old) != 1:
        raise AssertionError(f"fixture: {old!r} occurs {text.count(old)} times, not once")
    return text.replace(old, new)


def _full_envelope(reason: str) -> str:
    """A ``scope: full`` envelope for ``reason``. ``all-ignored`` is the recorded envelope; the
    other reasons are DERIVED by editing a copy of it: its ``reason`` line, plus its
    ``unmapped`` list for ``unmapped`` and its ``full`` list for ``full-glob``."""
    text = _fixture("full-all-ignored")
    if reason == "all-ignored":
        return text
    text = _replace_once(text, "    reason: all-ignored\n", f"    reason: {reason}\n")
    if reason == "unmapped":
        text = _replace_once(text, "    unmapped: []\n", "    unmapped[1]: newdir/new.py\n")
    if reason == "full-glob":
        text = _replace_once(text, "    full: []\n", "    full[1]: crucible.toml\n")
    return text


def _without_scope_selection(text: str) -> str:
    """``text`` with its ``scopeSelection:`` block (the header and every deeper line) cut."""
    lines = text.splitlines(keepends=True)
    start = lines.index("  scopeSelection:\n")
    end = start + 1
    while end < len(lines) and lines[end].startswith("   "):
        end += 1
    return "".join(lines[:start] + lines[end:])


def _undecodable_envelope() -> str:
    """The bun envelope with its ``scopeSelection`` ``scope`` line broken (no colon): a block
    whose ``scope`` the tool cannot read."""
    return _replace_once(_fixture("map-scoped-bun"), "    scope: scoped\n", "    scope scoped\n")


#: A suite name only a real TOON decoder reads back from a quoted key: it holds an escaped
#: quote, a colon and brackets (CR-MDB-122 §S5, AC5).
ODD_SUITE = 'test:"odd"[x]'


def _gate_envelope(*body: str) -> str:
    """A small ``pre-merge-gate`` envelope built here: ``verb`` and ``ok``, then each line of
    ``body`` indented one level under ``axi:``, then a ``context`` block. Every line is valid
    TOON unless a test says otherwise, so the whole block decodes through the codec."""
    lines = ["axi:", "  verb: pre-merge-gate", "  ok: true"]
    lines += [f"  {line}" for line in body]
    lines += ["  context:", "    agentId: vidushi-fixture"]
    return "\n".join(lines) + "\n"


def _codec_message(text: str) -> str:
    """The message Model B's TOON codec raises on ``text``; a text it decodes fails here, so a
    test meant to make the codec raise never silently feeds it a readable envelope."""
    try:
        toon.decode(text)
    except ValueError as exc:
        return str(exc)
    raise AssertionError(f"fixture: the codec decodes this envelope:\n{text}")


def _crucible_toml(*, base=None, suites=None) -> str:
    """A ``crucible.toml`` carrying the ``[gate.scope]`` table: ``base`` when given, a ``full``
    and an ``ignore`` glob, and ``suites`` (default :data:`DEFAULT_SUITES`)."""
    lines = ["[gate.scope]"]
    if base is not None:
        lines.append(f'base = "{base}"')
    lines += ['full = ["crucible.toml"]', 'ignore = ["docs/**"]', "", "[gate.scope.suites]"]
    for name, globs in (DEFAULT_SUITES if suites is None else suites).items():
        lines.append(f"{json.dumps(name)} = {json.dumps(globs)}")
    return "\n".join(lines) + "\n"


def _stub_source(key: str, log: Path, control: Path) -> str:
    """The stub client for manifest key ``key``: log one JSON line to ``log``, then answer the
    next reply of ``control`` (the Nth call takes the Nth reply, the last repeating)."""
    return "\n".join([
        f"#!{sys.executable}",
        "import json, os, subprocess, sys, time",
        f"KEY, LOG, CONTROL = {key!r}, {str(log)!r}, {str(control)!r}",
        "argv = sys.argv[1:]",
        "with open(CONTROL, encoding='utf-8') as fh:",
        "    replies = json.load(fh)['replies']",
        "calls = 0",
        "if os.path.exists(LOG):",
        "    with open(LOG, encoding='utf-8') as fh:",
        "        calls = sum(1 for _ in fh)",
        "reply = replies[min(calls, len(replies) - 1)]",
        "project = argv[argv.index('--project-dir') + 1] if '--project-dir' in argv else os.getcwd()",
        "def git(*args):",
        "    done = subprocess.run(['git', '-C', project, *args], capture_output=True, text=True)",
        "    return done.stdout if done.returncode == 0 else None",
        "changed = {}",
        "for rel in (git('ls-files', '-m', '-o', '--exclude-standard') or '').splitlines():",
        "    with open(os.path.join(project, rel), encoding='utf-8') as fh:",
        "        changed[rel] = fh.read()",
        "env_file = os.path.join(project, '.env')",
        "env_text = None",
        "if os.path.isfile(env_file):",
        "    with open(env_file, encoding='utf-8') as fh:",
        "        env_text = fh.read()",
        "record = {",
        "    'key': KEY, 'argv': argv, 'cwd': os.getcwd(), 'project': project,",
        "    'status': (git('status', '--porcelain', '--untracked-files=all') or '').splitlines(),",
        "    'head': (git('rev-parse', 'HEAD') or '').strip(),",
        "    'branch': git('symbolic-ref', '-q', 'HEAD'),",
        "    'changed': changed,",
        "    'env_file': env_text,",
        "    'present': sorted(n for n in ('.venv', 'node_modules', 'target')",
        "                      if os.path.lexists(os.path.join(project, n))),",
        "    'py_crucible_python': os.environ.get('PY_CRUCIBLE_PYTHON'),",
        "}",
        "with open(LOG, 'a', encoding='utf-8') as fh:",
        "    fh.write(json.dumps(record) + '\\n')",
        "if '--reports' in argv:",
        "    os.makedirs(argv[argv.index('--reports') + 1], exist_ok=True)",
        "if '--log' in argv:",
        "    with open(argv[argv.index('--log') + 1], 'w', encoding='utf-8') as fh:",
        "        fh.write('stub log\\n')",
        "sys.stdout.write(reply['stdout'])",
        "sys.stdout.flush()",
        "sys.stderr.write(reply['stderr'])",
        "sys.stderr.flush()",
        "if reply.get('hold'):",
        "    deadline = time.monotonic() + 30",
        "    while not os.path.exists(reply['hold']) and time.monotonic() < deadline:",
        "        time.sleep(0.05)",
        "sys.exit(reply['exit'])",
        "",
    ])


class _ScopeProbeCase(unittest.TestCase):
    """The temp repository, the sandbox, the stub clients and the run helpers."""

    maxDiff = None

    def setUp(self):
        self.work = Path(tempfile.mkdtemp(prefix="scope-probe-test-")).resolve()
        self.addCleanup(shutil.rmtree, self.work, ignore_errors=True)
        self.tmpdir = use_private_tmpdir(self, self.work)
        self.home = self.work / "home"
        self.home.mkdir()
        self.sandbox = {"HOME": str(self.home)}
        for name in ("MODELB_HOME", "XDG_DATA_HOME", "PI_CODING_AGENT_DIR"):
            path = self.work / name.lower()
            path.mkdir()
            self.sandbox[name] = str(path)
        self.bin_dir = tool_bin_dir(self.work / "bin")
        os.symlink(sys.executable, self.bin_dir / "python3")
        self.log = self.work / "stub-calls.jsonl"
        self.control = self.work / "stub-control.json"
        self.release = self.work / "stub-release"
        clients_dir = self.home / ".crucible" / "clients"
        clients_dir.mkdir(parents=True)
        self.manifest = self.home / ".crucible" / "crucible-clients.json"
        self._write_manifest({
            key: str(write_executable(clients_dir, f"{key}-crucible.py",
                                      _stub_source(key, self.log, self.control)))
            for key in STUB_CLIENTS
        })
        self.out = self.work / "out"
        self.out.mkdir()
        self.repo = self._build_repo()
        self.develop = repo_git(self.repo, "rev-parse", "develop")
        self._respond(self._reply(_fixture("map-scoped-bun")))

    # ------------------------------------------------------------------ fixture builders

    def _write_manifest(self, clients: dict) -> None:
        self.manifest.write_text(
            json.dumps({"clients": clients, "version": "0.5.0"}, indent=2) + "\n",
            encoding="utf-8")

    def _build_repo(self, name="proj", *, toml=None, gitignore=GITIGNORE, base_branch=None,
                    feature_files=None) -> Path:
        """The fixture repository at ``work/<name>``: ``develop`` (optionally a ``base_branch``
        off it), then ``feature/x`` checked out one commit ahead (plus ``feature_files``), then
        the main tree's uncommitted ``.env``, ``.venv``, ``node_modules`` and ``target``."""
        repo = self.work / name
        files = {**BASE_FILES, ".gitignore": gitignore,
                 "crucible.toml": _crucible_toml() if toml is None else toml}
        git_repo(repo, files, branch="develop", message="develop")
        if base_branch is not None:
            repo_git(repo, "checkout", "-q", "-b", base_branch)
            write_files(repo, {f"src/{base_branch}.py": "BASE = 1\n"})
            git_commit_all(repo, base_branch)
        repo_git(repo, "checkout", "-q", "-b", "feature/x")
        write_files(repo, {"src/feature.py": "FEATURE = 1\n", **(feature_files or {})})
        git_commit_all(repo, "feature")
        write_files(repo, {".env": ENV_TEXT, ".venv/bin/python": "#!/bin/sh\n",
                           "node_modules/pkg/index.js": "module.exports = 1;\n",
                           "target/debug/app": "binary\n"})
        return repo

    def _reply(self, envelope: str, *, exit_code=0, hold=False) -> dict:
        return {"stdout": PRE_OUTPUT + envelope, "stderr": STUB_STDERR, "exit": exit_code,
                "hold": str(self.release) if hold else None}

    def _respond(self, *replies) -> None:
        self.control.write_text(json.dumps({"replies": list(replies)}), encoding="utf-8")

    def _spec(self, *rows) -> Path:
        """The probe set: a comment line and a blank line (both skipped), then one
        tab-separated line per row."""
        spec = self.work / "probes.tsv"
        spec.write_text("# the probe set\n\n" + "".join("\t".join(row) + "\n" for row in rows),
                        encoding="utf-8")
        return spec

    def _set_env_file(self, text: str) -> None:
        (self.repo / ".env").write_text(text, encoding="utf-8")

    # ------------------------------------------------------------------ running the tool

    def _env(self, env=None) -> dict:
        run_env = tool_env(self.bin_dir, {**self.sandbox, **(env or {})})
        for name in ("WORKFLOW_ORCHESTRATOR", "PY_CRUCIBLE_PYTHON", "PROJECT_STACKS"):
            if name not in (env or {}):
                run_env.pop(name, None)
        return run_env

    def _argv(self, rows, *, stack=None, out=True, gate_args=GATE_ARGS, extra=()) -> list:
        argv = [sys.executable, str(SCOPE_PROBE), "--spec", str(self._spec(*rows))]
        if stack is not None:
            argv += ["--stack", stack]
        if out:
            argv += ["--out", str(self.out)]
        argv += [str(arg) for arg in extra]
        if gate_args:
            argv += ["--", *gate_args]
        return argv

    def _require_tool(self) -> None:
        self.assertTrue(SCOPE_PROBE.is_file(),
                        f"§S1: {SCOPE_PROBE.relative_to(REPO_ROOT)} does not exist")

    def _run_argv(self, argv, *, cwd=None, env=None) -> subprocess.CompletedProcess:
        self._require_tool()
        return subprocess.run(argv, capture_output=True, text=True, timeout=180,
                              cwd=str(cwd or self.repo), env=self._env(env),
                              stdin=subprocess.DEVNULL)

    def _probe(self, *rows, cwd=None, env=None, **options) -> subprocess.CompletedProcess:
        return self._run_argv(self._argv(rows, **options), cwd=cwd, env=env)

    # ------------------------------------------------------------------ reading results

    def _calls(self) -> list:
        if not self.log.is_file():
            return []
        return [json.loads(line) for line in self.log.read_text(encoding="utf-8").splitlines()]

    def _one_call(self, result) -> dict:
        calls = self._calls()
        self.assertEqual(len(calls), 1, f"exactly one gate run expected; stdout={result.stdout!r} "
                                        f"stderr={result.stderr!r}")
        return calls[0]

    def _summary(self, out=None) -> list:
        """The ``summary.tsv`` rows after its header, which is asserted exactly; each row's
        ``secs`` is asserted a non-negative number."""
        lines = ((out or self.out) / "summary.tsv").read_text(encoding="utf-8").splitlines()
        self.assertEqual(lines[0], SUMMARY_HEADER)
        rows = [line.split("\t") for line in lines[1:]]
        for row in rows:
            self.assertEqual(len(row), 5, f"a summary row has five fields: {row!r}")
            self.assertGreaterEqual(float(row[4]), 0.0)
        return rows

    def _verdicts(self, out=None) -> list:
        return [row[:4] for row in self._summary(out)]

    def _axi(self, result) -> dict:
        decoded = decode_envelope(result.stdout)
        self.assertEqual(list(decoded), ["axi"], f"stdout holds one envelope: {result.stdout!r}")
        return decoded["axi"]

    def _output(self, result) -> str:
        return result.stdout + result.stderr

    def _worktrees(self) -> list:
        listing = repo_git(self.repo, "worktree", "list", "--porcelain")
        return [line[len("worktree "):] for line in listing.splitlines()
                if line.startswith("worktree ")]

    def _main_state(self) -> dict:
        """The main tree's ``HEAD``, refs, index, status and the bytes of every file outside
        ``.git`` (ignored ones included)."""
        files = {}
        for path in sorted(self.repo.rglob("*")):
            rel = path.relative_to(self.repo)
            if rel.parts[0] == ".git" or not path.is_file():
                continue
            files[rel.as_posix()] = path.read_bytes()
        return {
            "head": repo_git(self.repo, "rev-parse", "HEAD"),
            "symbolic": repo_git(self.repo, "symbolic-ref", "HEAD"),
            "refs": repo_git(self.repo, "for-each-ref", "--format=%(refname) %(objectname)"),
            "index": repo_git(self.repo, "ls-files", "--stage"),
            "status": repo_git(self.repo, "status", "--porcelain", "--ignored",
                               "--untracked-files=all"),
            "files": files,
        }

    def _assert_no_worktree_left(self) -> None:
        self.assertEqual(self._worktrees(), [str(self.repo)])
        registry = self.repo / ".git" / "worktrees"
        self.assertEqual(sorted(p.name for p in registry.iterdir()) if registry.is_dir() else [],
                         [], "the worktree registration is pruned")
        for call in self._calls():
            self.assertFalse(Path(call["project"]).exists(),
                             f"the probe's worktree {call['project']} is removed")

    def _assert_clean(self, before: dict) -> None:
        self._assert_no_worktree_left()
        self.assertEqual(self._main_state(), before)


# ====================================================================== AC1: the gate's argv


class ScopeProbeGateArgvTest(_ScopeProbeCase):
    """§S1 step 4: ``<client> pre-merge-gate --scope --agent <agent> --project-dir <tmp> [gate
    args]``, plus ``--reports <out>/<name>.reports --log <out>/<name>.log`` on python and bun."""

    def _assert_gate_argv(self, call, *, agent, name=None):
        argv = call["argv"]
        self.assertEqual(argv[:5], ["pre-merge-gate", "--scope", "--agent", agent,
                                    "--project-dir"])
        self.assertEqual(argv[5], call["project"])
        rest = list(argv[6:])
        if name is None:
            self.assertEqual(rest, list(GATE_ARGS))
            return
        owned = {}
        for flag in ("--reports", "--log"):
            self.assertEqual(rest.count(flag), 1, f"{flag} once in {argv!r}")
            at = rest.index(flag)
            owned[flag] = rest[at + 1]
            del rest[at:at + 2]
        self.assertEqual(owned, {"--reports": str(self.out / f"{name}.reports"),
                                 "--log": str(self.out / f"{name}.log")})
        self.assertEqual(rest, list(GATE_ARGS))

    def test_python_gate_carries_scope_agent_project_dir_gate_args_reports_and_log(self):
        result = self._probe(("app", "test:client-unit,test:unit", "src/app.py"))
        call = self._one_call(result)
        self.assertEqual(call["key"], "python")
        self._assert_gate_argv(call, agent=AGENT_IN_ENV_FILE, name="app")

    def test_bun_gate_carries_reports_and_log(self):
        result = self._probe(("web", "test:client-unit,test:unit", "web/app.ts"), stack="bun")
        call = self._one_call(result)
        self.assertEqual(call["key"], "bun")
        self._assert_gate_argv(call, agent=AGENT_IN_ENV_FILE, name="web")

    def test_a_relative_out_gives_the_gate_absolute_reports_and_log_that_survive_the_probe(self):
        for stack, name, path in (("python", "app", "src/app.py"), ("bun", "web", "web/app.ts")):
            with self.subTest(stack=stack):
                self.log.unlink(missing_ok=True)
                out = self.work / f"rel-{stack}"
                argv = self._argv([(name, "test:client-unit,test:unit", path)], stack=stack,
                                  out=False, extra=("--out", out.name, "--project-dir", self.repo))
                result = self._run_argv(argv, cwd=self.work)
                self.assertEqual(result.returncode, 0, result.stderr)
                gate = self._one_call(result)["argv"]
                self.assertEqual(gate[gate.index("--reports") + 1], str(out / f"{name}.reports"))
                self.assertEqual(gate[gate.index("--log") + 1], str(out / f"{name}.log"))
                self.assertTrue((out / f"{name}.reports").is_dir(), "the reports survive")
                self.assertEqual((out / f"{name}.log").read_text(encoding="utf-8"), "stub log\n")
                self.assertEqual(self._axi(result)["out"], str(out))

    def test_rust_gate_carries_no_reports_and_no_log(self):
        self._respond(self._reply(_fixture("graph-rust-ranwhole")))
        result = self._probe(("core", "integration,unit", "crates/core/src/lib.rs"),
                             stack="rust")
        call = self._one_call(result)
        self.assertEqual(call["key"], "rust")
        self._assert_gate_argv(call, agent=AGENT_IN_ENV_FILE)

    def test_quarkus_and_java_run_the_mvn_client_with_no_reports_and_no_log(self):
        self._respond(self._reply(_fixture("graph-mvn-upstream")))
        for stack in ("quarkus", "java"):
            with self.subTest(stack=stack):
                self.log.unlink(missing_ok=True)
                result = self._probe(("core", "integration,unit", "crates/core/src/lib.rs"),
                                     stack=stack)
                call = self._one_call(result)
                self.assertEqual(call["key"], "mvn")
                self._assert_gate_argv(call, agent=AGENT_IN_ENV_FILE)

    def test_agent_comes_from_the_environment_before_the_env_file(self):
        result = self._probe(("app", "test:client-unit,test:unit", "src/app.py"),
                             env={"WORKFLOW_ORCHESTRATOR": "vidushi-from-env"})
        self._assert_gate_argv(self._one_call(result), agent="vidushi-from-env", name="app")

    def test_agent_flag_wins_over_the_environment_and_the_env_file(self):
        result = self._probe(("app", "test:client-unit,test:unit", "src/app.py"),
                             extra=("--agent", "probe-agent"),
                             env={"WORKFLOW_ORCHESTRATOR": "vidushi-from-env"})
        self._assert_gate_argv(self._one_call(result), agent="probe-agent", name="app")

    def test_stdout_and_stderr_of_each_gate_are_saved_under_the_probe_name(self):
        result = self._probe(("app", "test:client-unit,test:unit", "src/app.py"))
        self._one_call(result)
        self.assertEqual((self.out / "app.envelope").read_text(encoding="utf-8"),
                         PRE_OUTPUT + _fixture("map-scoped-bun"))
        self.assertEqual((self.out / "app.stderr").read_text(encoding="utf-8"), STUB_STDERR)


# ====================================================================== AC1: the worktree


class ScopeProbeWorktreeTest(_ScopeProbeCase):
    """§S1 steps 1-3: a detached worktree at ``base``, the ``.env`` copied in and nothing else,
    each probe path changed by one line its type tolerates."""

    def test_the_gate_runs_in_a_detached_worktree_at_develop_by_default(self):
        self.assertNotEqual(repo_git(self.repo, "rev-parse", "HEAD"), self.develop)
        result = self._probe(("app", "test:client-unit,test:unit", "src/app.py"))
        call = self._one_call(result)
        self.assertEqual(call["head"], self.develop)
        self.assertIsNone(call["branch"], "HEAD is detached in the probe's worktree")
        project = Path(call["project"]).resolve()
        self.assertNotEqual(project, self.repo)
        self.assertNotIn(self.repo, project.parents)

    def test_base_is_the_committed_gate_scope_base(self):
        self.repo = self._build_repo("trunk-proj", toml=_crucible_toml(base="trunk"),
                                     base_branch="trunk")
        trunk = repo_git(self.repo, "rev-parse", "trunk")
        self.assertNotEqual(trunk, repo_git(self.repo, "rev-parse", "develop"))
        result = self._probe(("app", "test:client-unit,test:unit", "src/app.py"))
        call = self._one_call(result)
        self.assertEqual(call["head"], trunk)
        self.assertIsNone(call["branch"])

    def test_an_uncommitted_base_in_the_working_copy_does_not_steer_the_base(self):
        (self.repo / "crucible.toml").write_text(_crucible_toml(base="nowhere"), encoding="utf-8")
        result = self._probe(("app", "test:client-unit,test:unit", "src/app.py"))
        self.assertEqual(result.returncode, 0, self._output(result))
        self.assertEqual(self._one_call(result)["head"], self.develop)
        self.assertEqual(len(self._axi(result)["warnings"]), 1, "the drifted map is warned about")

    def test_only_the_env_file_is_copied_into_the_worktree(self):
        result = self._probe(("app", "test:client-unit,test:unit", "src/app.py"))
        call = self._one_call(result)
        self.assertEqual(call["env_file"], ENV_TEXT)
        self.assertEqual(call["present"], [], "no .venv, node_modules or target in the worktree")
        self.assertEqual(call["status"], [" M src/app.py"], "the copied .env is no change")

    def test_each_path_gets_one_line_its_type_tolerates_and_a_missing_path_is_created(self):
        paths = ["src/app.py", "Makefile", "web/app.ts", "crates/core/src/lib.rs",
                 "docs/guide.md", "config/settings.json", "Cargo.lock", "assets/logo.dat",
                 "new/deep/mod.py", "src/block.py", "web/clock.ts", "go.sum", "pnpm-lock.yaml"]
        result = self._probe(("table", "test:client-unit,test:unit", *paths))
        call = self._one_call(result)
        self.assertEqual(sorted(call["status"]),
                         sorted(f" M {p}" if p in BASE_FILES else f"?? {p}" for p in paths))
        changed = call["changed"]
        self.assertEqual(sorted(changed), sorted(paths))

        def appended(rel):
            original = BASE_FILES.get(rel, "")
            self.assertTrue(changed[rel].startswith(original), f"{rel} keeps its content")
            extra = changed[rel][len(original):]
            self.assertEqual(extra.count("\n"), 1, f"{rel} gains one line: {extra!r}")
            self.assertTrue(extra.endswith("\n"), f"{rel} gains one line: {extra!r}")
            return extra[:-1]

        hashed = [appended(rel) for rel in ("src/app.py", "Makefile", "new/deep/mod.py",
                                            "src/block.py")]
        for line in hashed:
            self.assertTrue(line.startswith("#"), line)
        tag = hashed[0][1:].strip()
        self.assertNotEqual(tag, "")
        for line in hashed:
            self.assertEqual(line[1:].strip(), tag)
        for rel in ("web/app.ts", "crates/core/src/lib.rs", "web/clock.ts"):
            line = appended(rel)
            self.assertTrue(line.startswith("//"), line)
            self.assertEqual(line[2:].strip(), tag)
        markup = re.fullmatch(r"<!--\s*(.*?)\s*-->", appended("docs/guide.md"))
        if markup is None:
            self.fail(f"docs/guide.md gains a markup comment: {changed['docs/guide.md']!r}")
        self.assertEqual(markup.group(1), tag)
        for rel in ("config/settings.json", "Cargo.lock", "go.sum", "pnpm-lock.yaml"):
            self.assertEqual(appended(rel), "", f"{rel} gains a bare newline")
        self.assertEqual(appended("assets/logo.dat"), tag, "any other type gains the tag alone")

    def test_project_dir_defaults_to_the_git_top_level_of_the_cwd(self):
        result = self._run_argv(self._argv([("app", "test:client-unit,test:unit",
                                             "src/app.py")]),
                                cwd=self.repo / "sub" / "dir")
        call = self._one_call(result)
        self.assertEqual(call["head"], self.develop)
        self.assertEqual(call["env_file"], ENV_TEXT)
        self.assertEqual(call["status"], [" M src/app.py"])


# ====================================================================== AC1: the answers


class ScopeProbeAnswerTest(_ScopeProbeCase):
    """§S1 step 5: the answer is read from the envelope that starts at the stdout's LAST
    ``axi:`` line (every reply here is preceded by a decoy answering ``FULL:unmapped``), from
    its ``scopeSelection`` block; the client's exit code and ``ok`` never decide it."""

    def test_a_map_based_selection_matches_and_mismatches(self):
        self._respond(self._reply(_fixture("map-scoped-bun")))
        result = self._probe(("map-match", "test:client-unit,test:unit", "src/app.py"),
                             ("map-mismatch", "test:unit", "src/app.py"))
        self.assertEqual(self._verdicts(), [
            ["map-match", "test:client-unit,test:unit", "test:client-unit,test:unit", "MATCH"],
            ["map-mismatch", "test:unit", "test:client-unit,test:unit", "MISMATCH"],
        ])
        self.assertEqual(result.returncode, 1, result.stderr)

    def test_a_rust_graph_selection_matches_and_mismatches(self):
        self._respond(self._reply(_fixture("graph-rust-ranwhole")))
        self._probe(("graph-match", "integration,unit", "crates/core/src/lib.rs"),
                    ("graph-mismatch", "unit", "crates/core/src/lib.rs"), stack="rust")
        self.assertEqual(self._verdicts(), [
            ["graph-match", "integration,unit", "integration,unit", "MATCH"],
            ["graph-mismatch", "unit", "integration,unit", "MISMATCH"],
        ])

    def test_a_maven_graph_selection_matches_and_mismatches(self):
        self._respond(self._reply(_fixture("graph-mvn-upstream")))
        self._probe(("graph-match", "integration,unit", "crates/core/src/lib.rs"),
                    ("graph-mismatch", "integration", "crates/core/src/lib.rs"), stack="java")
        self.assertEqual(self._verdicts(), [
            ["graph-match", "integration,unit", "integration,unit", "MATCH"],
            ["graph-mismatch", "integration", "integration,unit", "MISMATCH"],
        ])

    def test_each_full_reason_matches_and_mismatches(self):
        reasons = ("all-ignored", "unmapped", "full-glob", "no-narrowable-suite")
        rows, replies, expected = [], [], []
        for reason in reasons:
            other = reasons[(reasons.index(reason) + 1) % len(reasons)]
            rows += [(f"{reason}-match", f"FULL:{reason}", "docs/guide.md"),
                     (f"{reason}-mismatch", f"FULL:{other}", "docs/guide.md")]
            replies += [self._reply(_full_envelope(reason))] * 2
            expected += [[f"{reason}-match", f"FULL:{reason}", f"FULL:{reason}", "MATCH"],
                         [f"{reason}-mismatch", f"FULL:{other}", f"FULL:{reason}", "MISMATCH"]]
        self._respond(*replies)
        self._probe(*rows)
        self.assertEqual(self._verdicts(), expected)

    def test_a_gate_stopped_at_its_lint_stage_still_answers_its_selection(self):
        self._respond(self._reply(_fixture("lint-failed-scoped"), exit_code=1))
        result = self._probe(("lint", "test:client-unit", "tests/client/unit/test_client.py"))
        self.assertEqual(self._verdicts(),
                         [["lint", "test:client-unit", "test:client-unit", "MATCH"]])
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_a_failing_client_exit_code_does_not_decide_the_answer(self):
        self._respond(self._reply(_fixture("map-scoped-bun"), exit_code=3))
        result = self._probe(("app", "test:client-unit,test:unit", "src/app.py"))
        self.assertEqual(self._verdicts(), [
            ["app", "test:client-unit,test:unit", "test:client-unit,test:unit", "MATCH"]])
        self.assertEqual(result.returncode, 0, result.stderr)


class ScopeProbeDecodedAnswerTest(_ScopeProbeCase):
    """CR-MDB-122 §S5 (AC5): the tool decodes the envelope's ``axi:`` block with the TOON codec
    and answers by the table §S5 gives, one case per row. Every reply is still preceded by
    the decoy answering ``FULL:unmapped``."""

    DECODE_ERROR = r"^ERROR:decode: \S"

    def _answers(self, *envelopes, expected="test:unit") -> list:
        """Run one probe per envelope (probe ``p<N>`` takes the Nth reply) and return each
        summary row's ``actual`` and ``verdict``."""
        self._respond(*(self._reply(envelope) for envelope in envelopes))
        self._probe(*((f"p{n}", expected, "src/app.py") for n in range(1, len(envelopes) + 1)))
        rows = self._verdicts()
        self.assertEqual([row[0] for row in rows],
                         [f"p{n}" for n in range(1, len(envelopes) + 1)])
        return [row[2:] for row in rows]

    def _assert_decode_errors(self, answers) -> None:
        for actual, verdict in answers:
            self.assertRegex(actual, self.DECODE_ERROR)
            self.assertEqual(verdict, "ERROR")

    # -- the codec raises

    def test_an_envelope_the_codec_refuses_answers_the_codecs_message(self):
        """A ``#`` comment line outside ``scopeSelection`` (§S3 makes the codec raise on it):
        the whole block is decoded, so a readable selection does not rescue it."""
        envelope = _gate_envelope(
            "scopeSelection:", "  scope: scoped", "  reason: null", "  suites:",
            '    "test:unit"[1]: src/**', "# a comment line the codec refuses")
        message = _codec_message(envelope)
        self.assertEqual(self._answers(envelope),
                         [[f"ERROR:decode: {message}", "ERROR"]])

    # -- scopeSelection present but not a non-empty object

    def test_a_selection_that_is_empty_a_scalar_or_an_array_answers_a_decode_error(self):
        answers = self._answers(
            _gate_envelope("scopeSelection:"),
            _gate_envelope("scopeSelection: full"),
            _gate_envelope("scopeSelection[1]: scoped"),
        )
        self.assertEqual(len(answers), 3)
        self._assert_decode_errors(answers)

    # -- scope: full

    def test_a_full_scope_with_a_quoted_reason_answers_full_and_its_reason(self):
        envelope = _gate_envelope(
            "scopeSelection:", "  scope: full", '  reason: "no-narrowable-suite"',
            "  suites:", "  full: []")
        self.assertEqual(self._answers(envelope, expected="FULL:no-narrowable-suite"),
                         [["FULL:no-narrowable-suite", "MATCH"]])

    def test_a_full_scope_with_a_null_or_absent_reason_answers_a_decode_error(self):
        answers = self._answers(
            _gate_envelope("scopeSelection:", "  scope: full", "  reason: null", "  full: []"),
            _gate_envelope("scopeSelection:", "  scope: full", "  full: []"),
            expected="FULL:unmapped")
        self.assertEqual(len(answers), 2)
        self._assert_decode_errors(answers)

    # -- scope: scoped

    def _odd_suite_repo(self) -> None:
        self.repo = self._build_repo(
            "odd", toml=_crucible_toml(suites={**DEFAULT_SUITES, ODD_SUITE: ["odd/**"]}))

    def test_a_suite_key_with_an_escaped_quote_a_colon_and_brackets_is_read_whole(self):
        self._odd_suite_repo()
        envelope = _gate_envelope(
            "scopeSelection:", "  scope: scoped", "  reason: null", "  suites:",
            '    "test:\\"odd\\"[x]"[1]: odd/**', '    "test:unit"[1]: src/**', "  full: []")
        self.assertEqual(toon.decode(envelope)["axi"]["scopeSelection"]["suites"],
                         {ODD_SUITE: ["odd/**"], "test:unit": ["src/**"]})
        self.assertEqual(self._answers(envelope, expected=f"test:unit,{ODD_SUITE}"),
                         [[f"{ODD_SUITE},test:unit", "MATCH"]])

    def test_a_suite_whose_value_only_a_real_decoder_reads_gives_that_suite(self):
        """The odd suite's value is a table whose quoted column name holds a brace: a reader
        that is not a TOON decoder cannot find the header's end, the codec can."""
        self._odd_suite_repo()
        envelope = _gate_envelope(
            "scopeSelection:", "  scope: scoped", "  reason: null", "  suites:",
            '    "test:\\"odd\\"[x]"[1]{"glob}"}:', "      odd/**", '    "test:unit": []',
            "  full: []")
        self.assertEqual(toon.decode(envelope)["axi"]["scopeSelection"]["suites"],
                         {ODD_SUITE: [{"glob}": "odd/**"}], "test:unit": []})
        self.assertEqual(self._answers(envelope, expected=f"test:unit,{ODD_SUITE}"),
                         [[f"{ODD_SUITE},test:unit", "MATCH"]])

    def test_a_scoped_scope_with_no_suites_or_an_empty_one_answers_a_decode_error(self):
        answers = self._answers(
            _gate_envelope("scopeSelection:", "  scope: scoped", "  reason: null", "  full: []"),
            _gate_envelope(
                "scopeSelection:", "  scope: scoped", "  reason: null", "  suites:",
                "  full: []"),
        )
        self.assertEqual(len(answers), 2)
        self._assert_decode_errors(answers)

    # -- any other scope

    def test_any_other_scope_answers_unreadable_scope(self):
        envelope = _gate_envelope(
            "scopeSelection:", "  scope: partial", "  reason: null", "  suites:")
        self.assertEqual(self._answers(envelope),
                         [["ERROR:decode: unreadable scope 'partial'", "ERROR"]])

    # -- no scopeSelection

    def test_no_selection_and_a_truthy_error_answers_the_error(self):
        envelope = _gate_envelope('error: "refused: \\"x\\" unattributed"', "warnings[0]:")
        self.assertEqual(self._answers(envelope),
                         [['ERROR:refused: "x" unattributed', "ERROR"]])

    def test_no_selection_and_no_error_answers_the_first_warnings_code_or_text(self):
        """The first warning: an object answers its ``code``, a string answers itself; a
        null ``error`` is no error."""
        answers = self._answers(
            _gate_envelope("warnings[2]{detail,code}:", '  "d, one",first-code',
                           "  d2,second-code"),
            _gate_envelope("error: null", "warnings[1]{code,detail}:", "  null-error,d"),
            _gate_envelope('warnings[2]: "a, b",second'),
            _gate_envelope("warnings[2]:", "  - plain-text", "  - other"),
        )
        self.assertEqual(answers, [
            ["ERROR:first-code", "ERROR"],
            ["ERROR:null-error", "ERROR"],
            ["ERROR:a, b", "ERROR"],
            ["ERROR:plain-text", "ERROR"],
        ])

    def test_a_first_warning_object_in_list_form_answers_its_code_wherever_it_sits(self):
        envelope = _gate_envelope(
            "warnings[2]:", "  - detail: the gate stopped", "    code: listed-code",
            "  - code: second-code")
        self.assertEqual(self._answers(envelope), [["ERROR:listed-code", "ERROR"]])

    def test_no_selection_no_error_and_no_warning_answers_no_selection(self):
        answers = self._answers(
            _gate_envelope("warnings[0]:"),
            _gate_envelope('error: ""', "warnings[0]:"),
        )
        self.assertEqual(answers, [["ERROR:no-selection", "ERROR"]] * 2)


# ====================================================================== AC2: cleanup


class ScopeProbeCleanupTest(_ScopeProbeCase):
    """§S1 step 6 and AC2: after every outcome no worktree remains, and the main tree's
    ``HEAD``, branches, index, status and file bytes are as before."""

    def test_a_match_leaves_no_worktree_and_the_main_tree_unchanged(self):
        before = self._main_state()
        result = self._probe(("app", "test:client-unit,test:unit", "src/app.py", "new/x.py"))
        self.assertEqual(result.returncode, 0, result.stderr)
        self._one_call(result)
        self._assert_clean(before)

    def test_a_mismatch_leaves_no_worktree_and_the_main_tree_unchanged(self):
        before = self._main_state()
        result = self._probe(("app", "test:unit", "src/app.py"))
        self.assertEqual(result.returncode, 1, result.stderr)
        self._one_call(result)
        self._assert_clean(before)

    def test_a_failing_client_leaves_no_worktree_and_the_main_tree_unchanged(self):
        self._respond(self._reply(_fixture("lint-failed-scoped"), exit_code=1))
        before = self._main_state()
        result = self._probe(("lint", "test:client-unit", "src/app.py"))
        self._one_call(result)
        self._assert_clean(before)

    def test_a_decode_failure_leaves_no_worktree_and_the_main_tree_unchanged(self):
        self._respond(self._reply(_undecodable_envelope()))
        before = self._main_state()
        result = self._probe(("app", "test:client-unit,test:unit", "src/app.py"))
        self.assertEqual(result.returncode, 1, result.stderr)
        self._one_call(result)
        self._assert_clean(before)

    def test_a_path_that_is_no_change_leaves_no_worktree_and_the_main_tree_unchanged(self):
        before = self._main_state()
        result = self._probe(("ignored", "test:unit", "build.log"))
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertEqual(self._calls(), [])
        self._assert_clean(before)

    def test_an_interrupt_removes_the_worktree_and_exits_130(self):
        self._respond(self._reply(_fixture("map-scoped-bun"), hold=True))
        before = self._main_state()
        self._require_tool()
        proc = subprocess.Popen(self._argv([("held", "test:client-unit,test:unit",
                                             "src/app.py")]),
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                                cwd=str(self.repo), env=self._env(), stdin=subprocess.DEVNULL)
        try:
            deadline = time.monotonic() + 60
            while time.monotonic() < deadline and proc.poll() is None and not (
                    self.log.is_file() and self.log.read_text(encoding="utf-8").endswith("\n")):
                time.sleep(0.05)
            self.assertEqual(len(self._calls()), 1, "the gate was reached before the interrupt")
            self.assertTrue(Path(self._calls()[0]["project"]).is_dir(),
                            "the worktree exists while the gate runs")
            os.kill(proc.pid, signal.SIGINT)
            _, stderr = proc.communicate(timeout=60)
        finally:
            self.release.touch()
            if proc.poll() is None:
                proc.kill()
                proc.communicate()
        self.assertEqual(proc.returncode, 130, stderr)
        self._assert_clean(before)


# ====================================================================== AC3: the checks


class ScopeProbePreflightTest(_ScopeProbeCase):
    """§S1's checks before any probe, and a gate arg repeating an owned flag: each exits 2 with
    no gate run and no worktree, naming its cause in the tool's output."""

    def _assert_refused(self, result, *causes):
        self.assertEqual(result.returncode, 2, f"stdout={result.stdout!r} "
                                               f"stderr={result.stderr!r}")
        self.assertEqual(self._calls(), [], "no gate runs")
        self.assertEqual(self._worktrees(), [str(self.repo)], "no worktree is made")
        for cause in causes:
            self.assertIn(cause, self._output(result))

    def test_a_plain_argument_error_names_none_of_the_causes(self):
        # The control for every cause asserted below: a run with no --spec is a usage error
        # whose output holds none of them, so a refusal that names one did not echo usage.
        result = self._run_argv([sys.executable, str(SCOPE_PROBE), "--out", str(self.out)])
        self.assertEqual(result.returncode, 2, result.stderr)
        self.assertEqual(self._calls(), [])
        self.assertEqual([c for c in CAUSE_TOKENS if c in self._output(result)], [])

    def test_a_malformed_line_is_refused(self):
        result = self._probe(("app", "test:unit", "src/app.py"), ("lonely", "test:unit"))
        self._assert_refused(result)
        output = self._output(result)
        self.assertTrue("lonely" in output or re.search(r"\bline\s*4\b", output),
                        f"the malformed line is named: {output!r}")

    def test_a_repeated_name_is_refused(self):
        result = self._probe(("dup-probe", "test:unit", "src/app.py"),
                             ("dup-probe", "test:unit", "web/app.ts"))
        self._assert_refused(result, "dup-probe")

    def test_a_name_unsafe_as_a_file_name_is_refused(self):
        for name, cause in (("nested/probe", "nested/probe"), (".hidden-probe", ".hidden-probe"),
                            ("nul\0probe", "nul\\x00probe")):
            with self.subTest(name=cause):
                result = self._probe(("app", "test:unit", "src/app.py"), (name, "test:unit", "web/app.ts"))
                self._assert_refused(result, cause)

    def test_an_unknown_full_reason_is_refused(self):
        result = self._probe(("odd", "FULL:nope", "src/app.py"))
        self._assert_refused(result, "nope")

    def test_only_naming_no_probe_is_refused(self):
        result = self._probe(("app", "test:unit", "src/app.py"), extra=("--only", "ghost-probe"))
        self._assert_refused(result, "ghost-probe")

    def test_an_absolute_probe_path_is_refused(self):
        result = self._probe(("abs", "test:unit", "/etc/passwd"))
        self._assert_refused(result, "/etc/passwd")

    def test_a_probe_path_holding_dot_dot_is_refused(self):
        for path in ("../outside.py", "src/../../outside.py"):
            with self.subTest(path=path):
                result = self._probe(("up", "test:unit", path))
                self._assert_refused(result, path)

    def test_a_probe_path_under_dot_git_is_refused(self):
        result = self._probe(("git", "test:unit", ".git/config"))
        self._assert_refused(result, ".git/config")

    def test_a_base_that_does_not_resolve_is_refused(self):
        self.repo = self._build_repo("no-base", toml=_crucible_toml(base="nosuchbranch"))
        result = self._probe(("app", "test:unit", "src/app.py"))
        self._assert_refused(result, "nosuchbranch")

    def test_no_gate_scope_table_on_base_is_refused_for_python_and_bun(self):
        self.repo = self._build_repo("no-table", toml=NO_TABLE_TOML)
        for stack in ("python", "bun"):
            with self.subTest(stack=stack):
                result = self._probe(("app", "test:unit", "src/app.py"), stack=stack)
                self._assert_refused(result, "gate.scope")

    def test_no_gate_scope_table_on_base_runs_for_rust_and_mvn(self):
        self.repo = self._build_repo("no-table", toml=NO_TABLE_TOML)
        self._respond(self._reply(_fixture("graph-rust-ranwhole")))
        for stack in ("rust", "java"):
            with self.subTest(stack=stack):
                self.log.unlink(missing_ok=True)
                result = self._probe(("core", "integration,unit", "crates/core/src/lib.rs"),
                                     stack=stack)
                self.assertEqual(self._one_call(result)["head"],
                                 repo_git(self.repo, "rev-parse", "develop"))
                self.assertEqual(self._verdicts(), [
                    ["core", "integration,unit", "integration,unit", "MATCH"]])

    def test_an_expected_suite_missing_from_the_map_is_refused(self):
        for stack in ("python", "rust"):
            with self.subTest(stack=stack):
                result = self._probe(("app", "test:ghost,test:unit", "src/app.py"), stack=stack)
                self._assert_refused(result, "test:ghost")

    def test_the_expected_suites_are_checked_against_bases_map_not_the_main_trees(self):
        suites = {**DEFAULT_SUITES, "test:feature-only": ["feature/**"]}
        del suites["test:client-unit"]
        self.repo = self._build_repo(
            "drifted", feature_files={"crucible.toml": _crucible_toml(suites=suites)})
        result = self._probe(("feature", "test:feature-only", "src/app.py"))
        self._assert_refused(result, "test:feature-only")
        result = self._probe(("client", "test:client-unit,test:unit", "src/app.py"))
        self.assertEqual(self._one_call(result)["head"],
                         repo_git(self.repo, "rev-parse", "develop"))

    def test_a_missing_env_file_is_refused(self):
        (self.repo / ".env").unlink()
        result = self._probe(("app", "test:unit", "src/app.py"))
        self._assert_refused(result, ".env")

    def test_an_env_file_git_does_not_ignore_is_refused(self):
        self.repo = self._build_repo("unignored", gitignore=".venv/\nnode_modules/\ntarget/\n")
        result = self._probe(("app", "test:unit", "src/app.py"))
        self._assert_refused(result, ".env")

    def test_an_empty_project_key_is_refused(self):
        self._set_env_file(ENV_TEXT.replace(f"={PROJECT_KEY}", "="))
        result = self._probe(("app", "test:unit", "src/app.py"))
        self._assert_refused(result, "CRUCIBLE_PROJECT_KEY")

    def test_a_missing_manifest_is_refused(self):
        self.manifest.unlink()
        result = self._probe(("app", "test:unit", "src/app.py"))
        self._assert_refused(result, "crucible-clients.json")

    def test_a_manifest_with_no_entry_for_the_client_is_refused(self):
        clients = json.loads(self.manifest.read_text(encoding="utf-8"))["clients"]
        del clients["python"]
        self._write_manifest(clients)
        result = self._probe(("app", "test:unit", "src/app.py"))
        self._assert_refused(result, "crucible-clients.json", "python")

    def test_a_manifest_entry_naming_a_missing_file_is_refused(self):
        missing = self.work / "gone" / "python-crucible.py"
        clients = json.loads(self.manifest.read_text(encoding="utf-8"))["clients"]
        clients["python"] = str(missing)
        self._write_manifest(clients)
        result = self._probe(("app", "test:unit", "src/app.py"))
        self._assert_refused(result, str(missing))

    def test_a_sub_directory_as_project_dir_is_refused(self):
        result = self._probe(("app", "test:unit", "src/app.py"),
                             extra=("--project-dir", self.repo / "sub" / "dir"))
        self._assert_refused(result, "sub/dir")

    def test_a_gate_arg_repeating_an_owned_flag_is_refused(self):
        tool_flags = ("--agent", "--project-dir")  # also the tool's own flags: no cause check
        for flag in OWNED_FLAGS:
            with self.subTest(flag=flag):
                gate_args = (flag,) if flag == "--scope" else (flag, "value")
                result = self._probe(("app", "test:unit", "src/app.py"), gate_args=gate_args)
                self._assert_refused(result, *(() if flag in tool_flags else (flag,)))

    def test_a_gate_arg_abbreviating_an_owned_flag_is_refused(self):
        # The clients' argparse takes any unambiguous prefix of a long flag (their
        # pre-merge-gate --help reports "--skip" as an ambiguous option).
        for gate_args, abbr, flag in ((("--project", "/elsewhere"), "--project", "--project-dir"),
                                      (("--age", "someone"), "--age", "--agent"),
                                      (("--rep=x",), "--rep", "--reports"),
                                      (("--sco",), "--sco", "--scope")):
            with self.subTest(arg=gate_args[0]):
                result = self._probe(("app", "test:unit", "src/app.py"), gate_args=gate_args)
                self._assert_refused(result, f"{abbr} (an abbreviation of {flag})")

    def test_a_gate_arg_abbreviating_no_owned_flag_is_passed_through(self):
        result = self._probe(("app", "test:client-unit,test:unit", "src/app.py"),
                             gate_args=("--skip-l",))
        self.assertEqual(self._one_call(result)["argv"][-1], "--skip-l")


# ====================================================================== AC3: --stack


class ScopeProbeStackResolutionTest(_ScopeProbeCase):
    """§S1 ``--stack``: given, it picks the client; omitted, ``PROJECT_STACKS`` decides when it
    names exactly one client among python, bun, rust and quarkus/java (both ``mvn``)."""

    def _stacks(self, value):
        self._set_env_file(ENV_TEXT.replace("PROJECT_STACKS=python", f"PROJECT_STACKS={value}"))

    def test_quarkus_and_java_together_resolve_to_the_one_mvn_client(self):
        self._stacks("quarkus,java")
        self._respond(self._reply(_fixture("graph-mvn-upstream")))
        result = self._probe(("core", "integration,unit", "crates/core/src/lib.rs"))
        self.assertEqual(self._one_call(result)["key"], "mvn")

    def test_an_uncovered_stack_beside_one_covered_stack_resolves_to_it(self):
        self._stacks("go,python")
        result = self._probe(("app", "test:client-unit,test:unit", "src/app.py"))
        self.assertEqual(self._one_call(result)["key"], "python")

    def test_the_stack_flag_wins_over_project_stacks(self):
        self._respond(self._reply(_fixture("graph-rust-ranwhole")))
        result = self._probe(("core", "integration,unit", "crates/core/src/lib.rs"),
                             stack="rust")
        self.assertEqual(self._one_call(result)["key"], "rust")

    def test_two_covered_clients_are_refused(self):
        self._stacks("python,bun")
        result = self._probe(("app", "test:unit", "src/app.py"))
        self.assertEqual(result.returncode, 2, result.stderr)
        self.assertEqual(self._calls(), [])
        self.assertIn("bun", self._output(result))

    def test_no_project_stacks_and_no_stack_flag_is_refused(self):
        self._set_env_file(f"CRUCIBLE_PROJECT_KEY={PROJECT_KEY}\n"
                           f"WORKFLOW_ORCHESTRATOR={AGENT_IN_ENV_FILE}\n")
        result = self._probe(("app", "test:unit", "src/app.py"))
        self.assertEqual(result.returncode, 2, result.stderr)
        self.assertEqual(self._calls(), [])
        self.assertIn("PROJECT_STACKS", self._output(result))

    def test_project_stacks_naming_only_uncovered_stacks_is_refused(self):
        for value, named in (("go", "go"), ("arduino,eda", "arduino")):
            with self.subTest(stacks=value):
                self._stacks(value)
                result = self._probe(("app", "test:unit", "src/app.py"))
                self.assertEqual(result.returncode, 2, result.stderr)
                self.assertEqual(self._calls(), [])
                self.assertRegex(self._output(result), rf"\b{named}\b")

    def test_an_uncovered_stack_flag_is_refused(self):
        for stack in ("go", "arduino", "eda"):
            with self.subTest(stack=stack):
                result = self._probe(("app", "test:unit", "src/app.py"), stack=stack)
                self.assertEqual(result.returncode, 2, result.stderr)
                self.assertEqual(self._calls(), [])
                self.assertRegex(self._output(result), rf"\b{stack}\b")


# ====================================================================== AC4: the output


class ScopeProbeOutputTest(_ScopeProbeCase):
    """§S1 Output: ``summary.tsv``, the AXI envelope, the exit codes, the ``ERROR:`` forms, the
    ``crucible.toml`` warning and ``PY_CRUCIBLE_PYTHON``."""

    def _three_outcomes(self):
        self._respond(self._reply(_fixture("map-scoped-bun")))
        return self._probe(("match", "test:client-unit,test:unit", "src/app.py"),
                           ("mismatch", "test:unit", "src/app.py"),
                           ("ignored", "test:unit", "build.log"))

    def test_summary_tsv_holds_the_header_then_one_row_per_probe_in_spec_order(self):
        self._three_outcomes()
        self.assertEqual(self._verdicts(), [
            ["match", "test:client-unit,test:unit", "test:client-unit,test:unit", "MATCH"],
            ["mismatch", "test:unit", "test:client-unit,test:unit", "MISMATCH"],
            ["ignored", "test:unit", "ERROR:path-not-a-change build.log", "ERROR"],
        ])

    def test_the_envelope_carries_every_field_and_the_counts(self):
        result = self._three_outcomes()
        self.assertEqual(result.returncode, 1, result.stderr)
        axi = self._axi(result)
        self.assertEqual(set(axi), ENVELOPE_KEYS)
        self.assertEqual(axi["verb"], "scope-probe")
        self.assertIs(axi["ok"], False)
        self.assertEqual((axi["matched"], axi["mismatched"], axi["errors"]), (1, 1, 1))
        self.assertEqual(axi["out"], str(self.out))
        self.assertEqual(axi["warnings"], [])
        for probe in axi["probes"]:
            self.assertEqual(set(probe), PROBE_KEYS)
            self.assertIsInstance(probe["secs"], (int, float))
            self.assertGreaterEqual(probe["secs"], 0)
        self.assertEqual(
            [[p["probe"], p["expected"], p["actual"], p["verdict"]] for p in axi["probes"]],
            self._verdicts())

    def test_every_probe_matching_exits_0_with_ok_true(self):
        result = self._probe(("one", "test:client-unit,test:unit", "src/app.py"),
                             ("two", "test:client-unit,test:unit", "web/app.ts"))
        self.assertEqual(result.returncode, 0, result.stderr)
        axi = self._axi(result)
        self.assertIs(axi["ok"], True)
        self.assertEqual((axi["matched"], axi["mismatched"], axi["errors"]), (2, 0, 0))

    def test_a_mismatch_alone_exits_1_with_ok_false(self):
        result = self._probe(("one", "test:client-unit,test:unit", "src/app.py"),
                             ("two", "test:unit", "web/app.ts"))
        self.assertEqual(result.returncode, 1, result.stderr)
        axi = self._axi(result)
        self.assertIs(axi["ok"], False)
        self.assertEqual((axi["matched"], axi["mismatched"], axi["errors"]), (1, 1, 0))

    def test_an_error_alone_exits_1_with_ok_false(self):
        self._respond(self._reply(_fixture("map-scoped-bun")),
                      self._reply(REFUSAL_ENVELOPE, exit_code=1))
        result = self._probe(("one", "test:client-unit,test:unit", "src/app.py"),
                             ("two", "test:client-unit,test:unit", "web/app.ts"))
        self.assertEqual(result.returncode, 1, result.stderr)
        axi = self._axi(result)
        self.assertIs(axi["ok"], False)
        self.assertEqual((axi["matched"], axi["mismatched"], axi["errors"]), (1, 0, 1))

    def test_a_refusal_envelope_answers_error_with_its_error(self):
        self._respond(self._reply(REFUSAL_ENVELOPE, exit_code=1))
        self._probe(("refused", "test:unit", "src/app.py"))
        self.assertEqual(self._verdicts(), [
            ["refused", "test:unit", "ERROR:unattributed-run-refused", "ERROR"]])

    def test_an_envelope_with_no_selection_and_no_error_answers_its_first_warning_code(self):
        envelope = _without_scope_selection(_fixture("lint-failed-scoped"))
        self.assertNotIn("scopeSelection", envelope)
        self._respond(self._reply(envelope, exit_code=1))
        self._probe(("lint", "test:client-unit", "src/app.py"))
        self.assertEqual(self._verdicts(), [
            ["lint", "test:client-unit", "ERROR:lint-gate-abort", "ERROR"]])

    def test_a_path_that_is_no_change_answers_error_and_runs_no_gate(self):
        self._respond(self._reply(_fixture("map-scoped-bun")))
        result = self._probe(("ignored", "test:unit", "build.log"),
                             ("app", "test:client-unit,test:unit", "src/app.py"))
        self.assertEqual(self._verdicts(), [
            ["ignored", "test:unit", "ERROR:path-not-a-change build.log", "ERROR"],
            ["app", "test:client-unit,test:unit", "test:client-unit,test:unit", "MATCH"]])
        self.assertEqual(self._one_call(result)["status"], [" M src/app.py"])

    def test_an_unreadable_selection_answers_a_decode_error_and_keeps_the_raw_envelope(self):
        self._respond(self._reply(_undecodable_envelope()))
        self._probe(("app", "test:client-unit,test:unit", "src/app.py"))
        [row] = self._verdicts()
        self.assertEqual(row[:2], ["app", "test:client-unit,test:unit"])
        self.assertRegex(row[2], r"^ERROR:decode: \S")
        self.assertEqual(row[3], "ERROR")
        self.assertEqual((self.out / "app.envelope").read_text(encoding="utf-8"),
                         PRE_OUTPUT + _undecodable_envelope())

    def test_a_crucible_toml_differing_from_bases_is_warned_about_once(self):
        suites = {**DEFAULT_SUITES, "test:feature-only": ["feature/**"]}
        self.repo = self._build_repo(
            "drifted", feature_files={"crucible.toml": _crucible_toml(suites=suites)})
        result = self._probe(("one", "test:client-unit,test:unit", "src/app.py"),
                             ("two", "test:client-unit,test:unit", "web/app.ts"))
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(len(self._axi(result)["warnings"]), 1)

    def test_a_crucible_toml_equal_to_bases_is_not_warned_about(self):
        result = self._probe(("one", "test:client-unit,test:unit", "src/app.py"),
                             ("two", "test:client-unit,test:unit", "web/app.ts"))
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self._axi(result)["warnings"], [])

    def test_only_runs_the_one_named_probe(self):
        result = self._probe(("one", "test:client-unit,test:unit", "src/app.py"),
                             ("two", "test:client-unit,test:unit", "web/app.ts"),
                             extra=("--only", "two"))
        self.assertEqual(self._one_call(result)["status"], [" M web/app.ts"])
        self.assertEqual(self._verdicts(), [
            ["two", "test:client-unit,test:unit", "test:client-unit,test:unit", "MATCH"]])

    def test_out_defaults_to_a_new_temp_directory(self):
        result = self._probe(("app", "test:client-unit,test:unit", "src/app.py"), out=False)
        self.assertEqual(result.returncode, 0, result.stderr)
        out = Path(self._axi(result)["out"]).resolve()
        self.assertIn(self.tmpdir.resolve(), out.parents)
        self.assertNotIn(self.repo, out.parents)
        self.assertEqual(self._verdicts(out), [
            ["app", "test:client-unit,test:unit", "test:client-unit,test:unit", "MATCH"]])

    def test_py_crucible_python_is_set_from_the_main_trees_venv_when_unset(self):
        result = self._probe(("app", "test:client-unit,test:unit", "src/app.py"))
        self.assertEqual(self._one_call(result)["py_crucible_python"],
                         str(self.repo / ".venv" / "bin" / "python"))

    def test_py_crucible_python_already_set_is_kept(self):
        result = self._probe(("app", "test:client-unit,test:unit", "src/app.py"),
                             env={"PY_CRUCIBLE_PYTHON": "/opt/custom/python3"})
        self.assertEqual(self._one_call(result)["py_crucible_python"], "/opt/custom/python3")

    def test_py_crucible_python_stays_unset_with_no_venv_interpreter(self):
        shutil.rmtree(self.repo / ".venv")
        result = self._probe(("app", "test:client-unit,test:unit", "src/app.py"))
        self.assertIsNone(self._one_call(result)["py_crucible_python"])

    def test_py_crucible_python_stays_unset_for_a_stack_other_than_python(self):
        result = self._probe(("web", "test:client-unit,test:unit", "web/app.ts"), stack="bun")
        self.assertIsNone(self._one_call(result)["py_crucible_python"])


if __name__ == "__main__":
    unittest.main()
