"""Worktree layout — worktrees live at ``.worktrees/<cr>`` inside the repository, and the real
hook and ``worktree-flow.py`` honour it (CR-MDB-031 §S3).

- ``WorktreeLayoutBehaviourTest`` — the real ``block-write-outside-worktree`` hook, self-gating from
  its cwd (no ``$WF_WORKTREE_ROOT``), allows a write inside ``<repo>/.worktrees/<cr>/`` and blocks
  one outside; a legacy ``.claude/worktrees/<cr>`` cwd is not a worktree context; the real
  ``worktree-flow.py start`` creates ``<main>/.worktrees/<cr>`` and the hook enforces that tree,
  and ``--dry-run`` plans it and creates nothing.
- ``WorktreeFlowEnterExitHintTest`` — the real ``worktree-flow.py start`` names
  ``modelb_worktree_enter`` with the worktree path, and ``finish`` and ``abort`` remind the
  orchestrator to exit.
- ``WorktreeFlowStatusCycleFieldTest`` — the real ``worktree-flow.py status`` puts no ``cycle``
  field in any row of its envelope.

The hook runner comes from ``tests/test_hooks.py``, the ``worktree-flow.py`` runner and fixture repo
from ``tests/test_worktree_flow_dbless.py``. Sandbox: every repository lives under a temp dir;
nothing reads or writes the real home. Stdlib only.
"""

import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from tests._helpers import decode_envelope
from tests.test_hooks import _run_script
from tests.test_worktree_flow_dbless import _dbless_project, _run_wf

# ------------------------------------------------------------------ §S3 constants ----

#: The one worktree string §S0.1 rules and ``contracts/worktree-layout.md`` declares.
DECLARED_WORKTREE = ".worktrees/<cr>"
#: Its directory segment, as the two code consumers spell it.
DECLARED_SUBDIR = ".worktrees"


#: A write target no test ever creates; outside every tmp root, so the hook's scratch allow
#: (``/tmp``, ``$TMPDIR``) cannot spare it.
OUTSIDE_TARGET = "/etc/modelb-c3-outside-worktree-fixture.txt"
#: Neutralise the hook's explicit signal and escape hatch so only cwd derivation (b) is exercised.
NO_DISPATCH_SIGNAL = {"WF_WORKTREE_ROOT": "", "ALLOW_WRITE_OUTSIDE_WORKTREE": ""}


# ------------------------------------------------------------------ git fixtures ----


def _git_c3(cwd: Path, *argv) -> subprocess.CompletedProcess:
    """Run git hermetically-enough for a throwaway fixture repo (identity + no hooks)."""
    return subprocess.run(
        ["git", "-c", "user.name=CR-MDB-031-C3", "-c", "user.email=cr-mdb-031@example.invalid",
         "-c", "core.hooksPath=/dev/null", *argv],
        cwd=cwd, capture_output=True, text=True, timeout=60, stdin=subprocess.DEVNULL,
    )


def _registered_worktrees(main: Path) -> list:
    """The absolute paths ``git worktree list --porcelain`` reports for ``main``."""
    out = _git_c3(main, "worktree", "list", "--porcelain").stdout
    return [line.split(" ", 1)[1] for line in out.splitlines() if line.startswith("worktree ")]


def _write_payload(target: str, cwd: Path) -> dict:
    """The neutral write payload the hook reads on stdin (tests/test_hooks.py's shape)."""
    return {"tool_name": "write", "tool_input": {"path": target, "paths": [target]}, "cwd": str(cwd)}

# =================================================================== §S3 ====


class WorktreeLayoutBehaviourTest(unittest.TestCase):
    """AC (behavioural) — the hook, self-gating from its cwd, enforces ``<repo>/.worktrees/<cr>/``;
    ``worktree-flow.py``'s computed worktree is ``<main>/.worktrees/<cr>``."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="mdb-031-c3-wt-")).resolve()
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.main = _dbless_project(self.tmp)  # a git repo on `main` with one commit

    def _add_worktree(self, rel: str, branch: str) -> Path:
        path = self.main / rel
        result = _git_c3(self.main, "worktree", "add", "-b", branch, str(path), "main")
        self.assertEqual(result.returncode, 0, f"precondition: git worktree add {rel}: {result.stderr}")
        return path.resolve()

    def _hook(self, target: str, cwd: Path):
        return _run_script("block-write-outside-worktree", _write_payload(target, cwd),
                           env_overrides=NO_DISPATCH_SIGNAL)

    def assert_blocked_naming_root(self, result, root: Path, what: str):
        self.assertEqual(result.returncode, 2,
                         f"§S3: {what} must be BLOCKED (exit 2) — the hook must recognise a "
                         f"`{DECLARED_WORKTREE}` cwd as a worktree context; got exit "
                         f"{result.returncode}, stdout={result.stdout!r}, stderr={result.stderr!r}")
        payload = json.loads(result.stdout)
        self.assertEqual(payload.get("decision"), "block")
        self.assertIn(f"worktree root: {root}", payload.get("reason", ""),
                      "the block names the derived worktree root")

    def test_hook_blocks_outside_and_allows_inside_from_a_dot_worktrees_cwd(self):
        wt = self._add_worktree(".worktrees/CR-XYZ-001", "feature/CR-XYZ-001")
        (wt / "src").mkdir()
        self.assert_blocked_naming_root(self._hook(OUTSIDE_TARGET, wt), wt,
                                        "an absolute write outside the worktree")
        self.assert_blocked_naming_root(self._hook(OUTSIDE_TARGET, wt / "src"), wt,
                                        "the same write from a nested cwd")
        for target in (str(wt / "src" / "main.py"), "src/rel.py"):
            with self.subTest(target=target):
                inside = self._hook(target, wt)
                self.assertEqual(inside.returncode, 0,
                                 f"a write inside the worktree must be allowed; got exit "
                                 f"{inside.returncode}, stdout={inside.stdout!r}")
                self.assertEqual(inside.stdout.strip(), "", "an allow prints no block payload")

    def test_hook_treats_a_legacy_dot_claude_worktrees_cwd_as_no_worktree_context(self):
        # `.worktrees/` is the ONLY worktree segment: under the retired layout the hook self-gates
        # off (a strict no-op), exactly as for any non-Model-B cwd.
        legacy = self._add_worktree(".claude/worktrees/CR-XYZ-002", "feature/CR-XYZ-002")
        result = self._hook(OUTSIDE_TARGET, legacy)
        self.assertEqual((result.returncode, result.stdout.strip()), (0, ""),
                         f"§S3: `.claude/worktrees/<cr>` is no longer a worktree segment — the hook "
                         f"must be a no-op there; got exit {result.returncode}, stdout={result.stdout!r}")

    def test_worktree_flow_dry_run_plans_main_dot_worktrees_cr_and_creates_nothing(self):
        result = _run_wf("start", "--cr", "CR-XYZ-003", "--base", "main",
                         "--project-dir", str(self.main), "--dry-run", cwd=self.tmp)
        self.assertEqual(result.returncode, 0, f"precondition: dry-run start exits 0: {result.stderr}")
        expected = self.main / DECLARED_SUBDIR / "CR-XYZ-003"
        self.assertIn(f"would create worktree {expected} on feature/CR-XYZ-003", result.stdout,
                      f"§S3: the computed worktree dir must be <main>/{DECLARED_WORKTREE}; "
                      f"stdout={result.stdout!r}")
        self.assertEqual(sorted(p.name for p in self.main.iterdir()), [".git"],
                         "--dry-run creates nothing")

    def test_worktree_flow_start_creates_the_worktree_the_hook_enforces(self):
        result = _run_wf("start", "--cr", "CR-XYZ-004", "--base", "main",
                         "--project-dir", str(self.main), cwd=self.tmp)
        self.assertEqual(result.returncode, 0, f"precondition: start exits 0: {result.stderr}")
        expected = self.main / DECLARED_SUBDIR / "CR-XYZ-004"
        registered = _registered_worktrees(self.main)
        self.assertEqual(registered, [str(self.main), str(expected)],
                         f"§S3: `worktree-flow.py start` must create exactly <main>/{DECLARED_WORKTREE}; "
                         f"git registers {registered}")
        self.assertIn(f"worktree={expected} ", result.stdout)
        self.assertFalse((self.main / ".claude").exists(), "no `.claude/` tree is created in the repo")
        self.assert_blocked_naming_root(self._hook(OUTSIDE_TARGET, expected), expected,
                                        "a write outside the worktree-flow worktree")
        inside = self._hook(str(expected / "notes.md"), expected)
        self.assertEqual(inside.returncode, 0, f"inside the worktree-flow worktree is allowed: {inside.stdout!r}")

# ---- worktree-flow.py's own output (moved here 2026-12-19 from two test modules deleted that day:
# WorktreeFlowEnterExitHintTest from test_worktree_isolation_text, CR-MDB-039's, and
# WorktreeFlowStatusCycleFieldTest from test_orchestration_rules_from_crucible) ----

ENTER_TOOL = "modelb_worktree_enter"
EXIT_TOOL = "modelb_worktree_exit"
#: The fixture CR every worktree-flow run of WorktreeFlowEnterExitHintTest uses.
FIXTURE_CR = "CR-XYZ-039"


class WorktreeFlowEnterExitHintTest(unittest.TestCase):
    """CR-MDB-039 §S2 — ``worktree-flow.py start`` names ``modelb_worktree_enter`` with the worktree
    path; ``finish`` and ``abort`` remind the orchestrator to exit."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="mdb-039-c2-wf-")).resolve()
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.main = _dbless_project(self.tmp)  # a git repo on `main` with one commit
        # `finish` merges into the gitflow develop branch; the fixture's is `main`. The merge
        # needs an identity, and a nested worktree must not dirty the integration tree.
        for key, value in (("gitflow.branch.develop", "main"),
                           ("user.name", "CR-MDB-039-C2"),
                           ("user.email", "cr-mdb-039@example.invalid"),
                           ("core.hooksPath", "/dev/null")):
            _git_c3(self.main, "config", key, value)
        exclude = self.main / ".git" / "info" / "exclude"
        exclude.parent.mkdir(parents=True, exist_ok=True)
        with exclude.open("a", encoding="utf-8") as fh:
            fh.write(".worktrees/\n")
        self.wt_dir = self.main / ".worktrees" / FIXTURE_CR

    def _start(self):
        result = _run_wf("start", "--cr", FIXTURE_CR, "--base", "main",
                         "--project-dir", str(self.main), cwd=self.tmp)
        self.assertEqual(result.returncode, 0,
                         f"precondition: start exits 0: stdout={result.stdout!r} stderr={result.stderr!r}")
        self.assertIn(str(self.wt_dir), _registered_worktrees(self.main),
                      "precondition: start registers <main>/.worktrees/<cr>")
        return result

    def test_start_prints_exactly_one_line_naming_modelb_worktree_enter_with_the_worktree_path(self):
        result = self._start()
        lines = [ln for ln in result.stdout.splitlines() if ENTER_TOOL in ln]
        self.assertEqual(len(lines), 1,
                         f"§S2: `start` (plain output, stdout) must print exactly one line naming "
                         f"`{ENTER_TOOL}`; stdout={result.stdout!r}")
        self.assertIn(str(self.wt_dir), lines[0],
                      f"§S2: the enter instruction must name the worktree path {self.wt_dir}; "
                      f"got {lines[0]!r}")

    def test_finish_reminds_on_stderr_to_exit_with_modelb_worktree_exit_and_keeps_a_pure_envelope(self):
        self._start()
        (self.wt_dir / "work.txt").write_text("done\n", encoding="utf-8")
        for argv in (("add", "-A"), ("commit", "-q", "-m", "work")):
            done = _git_c3(self.wt_dir, *argv)
            self.assertEqual(done.returncode, 0, f"precondition: git {argv}: {done.stderr}")
        result = _run_wf("finish", "--cr", FIXTURE_CR, "--project-dir", str(self.main), cwd=self.tmp)
        self.assertEqual(result.returncode, 0,
                         f"precondition: finish exits 0: stdout={result.stdout!r} stderr={result.stderr!r}")
        reminders = [ln for ln in result.stderr.splitlines() if EXIT_TOOL in ln]
        self.assertEqual(len(reminders), 1,
                         f"§S2: `finish` (AXI verb: stderr is the human channel) must print exactly "
                         f"one reminder naming `{EXIT_TOOL}`; stderr={result.stderr!r}")
        envelope = decode_envelope(result.stdout).get("axi", {})
        self.assertEqual((envelope.get("verb"), envelope.get("ok"), envelope.get("cr")),
                         ("finish", True, FIXTURE_CR),
                         f"stdout stays one decodable finish envelope; stdout={result.stdout!r}")

    def test_abort_reminds_on_stdout_to_exit_with_modelb_worktree_exit(self):
        self._start()
        result = _run_wf("abort", "--cr", FIXTURE_CR, "--reason", "fixture",
                         "--project-dir", str(self.main), cwd=self.tmp)
        self.assertEqual(result.returncode, 0,
                         f"precondition: abort exits 0: stdout={result.stdout!r} stderr={result.stderr!r}")
        self.assertNotIn(str(self.wt_dir), _registered_worktrees(self.main),
                         "precondition: abort removed the worktree")
        reminders = [ln for ln in result.stdout.splitlines() if EXIT_TOOL in ln]
        self.assertEqual(len(reminders), 1,
                         f"§S2: `abort` (plain output, stdout) must print exactly one reminder "
                         f"naming `{EXIT_TOOL}`; stdout={result.stdout!r}")


class WorktreeFlowStatusCycleFieldTest(unittest.TestCase):
    """CR-MDB-059 §S4 — ``worktree-flow.py status`` parses no ``C<n>`` from a commit subject: no
    ``cycle`` field in the envelope, no cycle on the human board. Drives the real script on a
    throwaway repo with one CR worktree whose latest commit subject holds ``C1``."""

    SUBJECT = "test(CR-FOO-001 C1): RED — write the failing tests"

    def setUp(self):
        base = Path(tempfile.mkdtemp(prefix="modelb-wf-cycle-")).resolve()
        self.addCleanup(shutil.rmtree, base, ignore_errors=True)
        self.repo = base / "repo"
        self.repo.mkdir()
        self.worktree = self.repo / ".worktrees" / "CR-FOO-001"
        for cwd, argv in (
                (self.repo, ("init", "-q", "-b", "develop", ".")),
                (self.repo, ("-c", "commit.gpgsign=false", "commit", "-q", "--allow-empty",
                             "-m", "init")),
                (self.repo, ("worktree", "add", "-q", "-b", "feature/CR-FOO-001-labels",
                             str(self.worktree))),
                (self.worktree, ("-c", "commit.gpgsign=false", "commit", "-q", "--allow-empty",
                                 "-m", self.SUBJECT))):
            proc = _git_c3(cwd, *argv)
            self.assertEqual(proc.returncode, 0, f"fixture git {argv}: {proc.stderr}")
        self.result = _run_wf("status", "--project-dir", str(self.repo))
        self.assertEqual(self.result.returncode, 0, self.result.stderr)

    def _row(self) -> dict:
        axi = decode_envelope(self.result.stdout)["axi"]
        rows = [r for r in axi["worktrees"] if r.get("cr") == "CR-FOO-001"]
        self.assertEqual(len(rows), 1, axi["worktrees"])
        return rows[0]

    def test_the_status_envelope_row_carries_no_cycle_field(self):
        row = self._row()
        self.assertEqual(row["last_subject"], self.SUBJECT, "the board still reads the branch")
        self.assertEqual(row["phase"], "RED", "the phase parse is not §S4's to remove")
        self.assertNotIn("cycle", row)
        # Folded in: no row of the envelope (the main tree's and the CR's) carries one.
        axi = decode_envelope(self.result.stdout)["axi"]
        self.assertEqual(len(axi["worktrees"]), 2, axi["worktrees"])
        self.assertEqual([sorted(r) for r in axi["worktrees"] if "cycle" in r], [])


if __name__ == "__main__":
    unittest.main()
