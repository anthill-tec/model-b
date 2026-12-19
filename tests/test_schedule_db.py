"""``scripts/schedule_db.py`` -- the TRANSITIONAL ChangeSet store, shipped to ``~/.agents/scripts/``.

The script has no command line: it is a library (no ``main``, no ``__name__`` guard; ``--help``
prints nothing and exits 0) that its consumers import from beside themselves --
``scripts/rust-code-health.py`` puts ``scripts/`` on ``sys.path`` and runs ``import schedule_db``
for its board-to-ledger true-up. So these tests load the real file the same way, as a fresh
module per test class (bytecode writing off, so no ``__pycache__`` lands under ``scripts/``), and
drive each public decision it makes:

- where the database lives (the neutral name; a legacy database copied once, never moved);
- the git reads (the main tree from a worktree, a CR merged into develop on a CR boundary, the
  live feature worktrees) and the ``.env`` reader;
- the store (schema and the additive migration, upsert, ``set_state``'s refusal and its
  maintenance-only ledger mirror, which never fails the caller);
- scheduling (the trigger DSL, ``depends_on``, the hold reason, the track's next row) and the
  reconcile against git.

Hermetic: every repository and database is under a temp directory; git runs with the host's
global and system configuration excluded; the ledger mirror's child process is a mock, so no
test runs ``rust-code-health.py``. Stdlib only.
"""

import importlib.util
import os
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from tests._helpers import (
    GIT_ISOLATION_ENV,
    REPO_ROOT,
    git_commit_all,
    git_merge_no_ff,
    git_repo,
    repo_git,
)

SCHEDULE_DB = REPO_ROOT / "scripts" / "schedule_db.py"


def _load():
    """A fresh module from the real ``scripts/schedule_db.py``, not entered in ``sys.modules``."""
    spec = importlib.util.spec_from_file_location("schedule_db_under_test", SCHEDULE_DB)
    if spec is None or spec.loader is None:
        raise ImportError(f"could not build a module spec for {SCHEDULE_DB}")
    module = importlib.util.module_from_spec(spec)
    saved = sys.dont_write_bytecode
    sys.dont_write_bytecode = True
    try:
        spec.loader.exec_module(module)
    finally:
        sys.dont_write_bytecode = saved
    return module


class _ScheduleDbCase(unittest.TestCase):
    """A temp work area, git's configuration isolated for the module's own ``git`` calls."""

    @classmethod
    def setUpClass(cls):
        cls.sdb = _load()

    def setUp(self):
        self.work = Path(tempfile.mkdtemp(prefix="modelb-schedule-db-")).resolve()
        self.addCleanup(shutil.rmtree, self.work, ignore_errors=True)
        patcher = mock.patch.dict(os.environ, GIT_ISOLATION_ENV)
        patcher.start()
        self.addCleanup(patcher.stop)

    def connect(self, repo=None):
        con = self.sdb.connect(str(repo or self.work))
        self.addCleanup(con.close)
        return con

    def add(self, con, cr, **fields):
        state = fields.pop("state", None)
        self.sdb.upsert(con, cr, **fields)
        if state:
            con.execute("UPDATE changeset SET state=? WHERE cr=?", (state, cr))
            con.commit()


class ScheduleDbAsAScriptTest(unittest.TestCase):
    """Run as a script, the file is a library: it does nothing, writes nothing and exits 0."""

    def test_running_it_with_help_prints_nothing_and_writes_nothing(self):
        work = Path(tempfile.mkdtemp(prefix="modelb-schedule-db-run-"))
        self.addCleanup(shutil.rmtree, work, ignore_errors=True)
        result = subprocess.run([sys.executable, "-B", str(SCHEDULE_DB), "--help"], cwd=work,
                                capture_output=True, text=True, timeout=30)
        self.assertEqual((result.returncode, result.stdout, result.stderr), (0, "", ""))
        self.assertEqual(list(work.iterdir()), [])


class DbPathTest(_ScheduleDbCase):
    """``db_path``: the neutral ``.wf-schedule.db``; a legacy ``.nai-schedule.db`` alone is
    COPIED to the neutral name once (the legacy kept, a note on stderr); with both present the
    neutral one is used and nothing is copied."""

    def test_the_neutral_name_when_no_database_exists(self):
        self.assertEqual(self.sdb.db_path(str(self.work)), str(self.work / ".wf-schedule.db"))
        self.assertEqual(list(self.work.iterdir()), [], "naming the path creates nothing")

    def test_a_legacy_database_alone_is_copied_to_the_neutral_name_and_kept(self):
        legacy = self.work / ".nai-schedule.db"
        legacy.write_bytes(b"legacy state")
        with mock.patch("sys.stderr") as stderr:
            path = self.sdb.db_path(str(self.work))
        self.assertEqual(path, str(self.work / ".wf-schedule.db"))
        self.assertEqual(Path(path).read_bytes(), b"legacy state")
        self.assertEqual(legacy.read_bytes(), b"legacy state", "the legacy file is kept")
        written = "".join(call.args[0] for call in stderr.write.call_args_list)
        self.assertIn("migrated .nai-schedule.db -> .wf-schedule.db", written)

    def test_with_both_present_the_neutral_database_is_used_and_nothing_copied(self):
        (self.work / ".nai-schedule.db").write_bytes(b"legacy state")
        (self.work / ".wf-schedule.db").write_bytes(b"neutral state")
        path = self.sdb.db_path(str(self.work))
        self.assertEqual(Path(path).read_bytes(), b"neutral state")


class SlugifyAndEnvTest(_ScheduleDbCase):
    """``slugify`` (a heading's branch-safe kebab, capped at 60) and ``read_env`` (an exact-key
    ``.env`` read: inline comments and quotes stripped, the default when absent)."""

    def test_slugify_rows(self):
        rows = [
            (None, ""), ("", ""),
            ("Board -> Ledger: Auto-link!", "board-ledger-auto-link"),
            ("  --Already-Kebab--  ", "already-kebab"),
            ("x" * 70, "x" * 60),
        ]
        for heading, slug in rows:
            with self.subTest(heading=heading):
                self.assertEqual(self.sdb.slugify(heading), slug)

    def test_read_env_rows(self):
        (self.work / ".env").write_text(
            "# a comment\n"
            "\n"
            "NOT A PAIR\n"
            "FOO_BAR=wrong\n"
            "FOO = 'quoted'  # inline comment\n"
            'DOUBLE="two words"\n'
            "EMPTY=\n",
            encoding="utf-8")
        rows = [("FOO", "quoted"), ("FOO_BAR", "wrong"), ("DOUBLE", "two words"),
                ("EMPTY", ""), ("MISSING", "the default")]
        for key, value in rows:
            with self.subTest(key=key):
                self.assertEqual(self.sdb.read_env(str(self.work), key, "the default"), value)
        with self.subTest(file="absent"):
            self.assertEqual(self.sdb.read_env(str(self.work / "nowhere"), "FOO", "d"), "d")


class GitReadsTest(_ScheduleDbCase):
    """The git reads: the main tree from a worktree; a CR merged into develop, on a CR boundary
    and in the finish direction only; the live feature worktrees."""

    def setUp(self):
        super().setUp()
        self.repo = git_repo(self.work / "repo", {"README.md": "fixture\n"}, branch="develop")

    def _merge_feature(self, branch, message=None, into=None):
        repo_git(self.repo, "checkout", "-q", "-b", branch)
        (self.repo / f"{branch.replace('/', '_')}.txt").write_text("x\n", encoding="utf-8")
        git_commit_all(self.repo, f"work on {branch}")
        repo_git(self.repo, "checkout", "-q", into or "develop")
        git_merge_no_ff(self.repo, branch,
                        message or f"Merge branch '{branch}' into {into or 'develop'}")

    def test_main_repo_root_from_a_worktree_and_outside_any_repository(self):
        repo_git(self.repo, "worktree", "add", "-q", "-b", "feature/CR-X-1",
                 ".worktrees/CR-X-1", "develop")
        self.assertEqual(self.sdb.main_repo_root(str(self.repo / ".worktrees" / "CR-X-1")),
                         str(self.repo))
        loose = self.work / "loose"
        loose.mkdir()
        with self.assertRaises(RuntimeError) as ctx:
            self.sdb.main_repo_root(str(loose))
        self.assertEqual(str(ctx.exception), "not inside a git repository")

    def test_is_merged_rows(self):
        self._merge_feature("feature/CR-X-10-later")
        self._merge_feature("feature/CR-X-2")
        self._merge_feature("feature/CR-X-3", "Merge branch 'feature/CR-X-3' into master")
        rows = [
            ("CR-X-10", True),   # 'feature/CR-X-10-later': the slug form
            ("CR-X-2", True),    # 'feature/CR-X-2': the bare form
            ("CR-X-1", False),   # CR-X-10's merge is not CR-X-1's (the CR boundary)
            ("CR-X-3", False),   # its merge names another target branch than develop
            ("CR-X-4", False),   # never merged
        ]
        for cr, merged in rows:
            with self.subTest(cr=cr):
                self.assertIs(self.sdb.is_merged(str(self.repo), cr), merged)

    def test_is_merged_reads_the_git_flow_develop_branch_and_a_missing_one_is_false(self):
        repo_git(self.repo, "branch", "-m", "develop", "dev")
        self._merge_feature("feature/CR-X-5", into="dev")
        self.assertIs(self.sdb.is_merged(str(self.repo), "CR-X-5"), False,
                      "no develop branch: nothing is merged")
        repo_git(self.repo, "config", "gitflow.branch.develop", "dev")
        self.assertIs(self.sdb.is_merged(str(self.repo), "CR-X-5"), True)

    def test_live_feature_worktrees_lists_each_worktree_but_the_main_tree(self):
        self.assertEqual(self.sdb.live_feature_worktrees(str(self.repo)), [])
        for cr in ("CR-X-1", "CR-X-2"):
            repo_git(self.repo, "worktree", "add", "-q", "-b", f"feature/{cr}",
                     f".worktrees/{cr}", "develop")
        self.assertEqual(sorted(self.sdb.live_feature_worktrees(str(self.repo))),
                         ["CR-X-1", "CR-X-2"])
        loose = self.work / "loose"
        loose.mkdir()
        self.assertEqual(self.sdb.live_feature_worktrees(str(loose)), [])


class StoreTest(_ScheduleDbCase):
    """``connect`` (the database at ``db_path``, every column, an older table migrated in
    place), ``upsert`` and ``set_state``."""

    def test_connect_creates_the_database_at_its_path_with_every_column(self):
        con = self.connect()
        self.assertTrue((self.work / ".wf-schedule.db").is_file())
        columns = {r["name"] for r in con.execute("PRAGMA table_info(changeset)")}
        self.assertTrue({"cr", "state", "spec_path", "close_note", "weight_done",
                         "weight_total", "cr_type"} <= columns, columns)

    def test_connect_migrates_an_older_table_keeping_its_rows(self):
        old = sqlite3.connect(self.work / ".wf-schedule.db")
        old.execute("CREATE TABLE changeset (cr TEXT PRIMARY KEY, track TEXT, seq INTEGER, "
                    "state TEXT NOT NULL DEFAULT 'PENDING', trigger TEXT, wave TEXT, "
                    "depends_on TEXT, heading TEXT, note TEXT, "
                    "created_at TEXT, updated_at TEXT)")
        old.execute("INSERT INTO changeset (cr, state) VALUES ('CR-OLD-1', 'COMPLETED')")
        old.commit()
        old.close()
        con = self.connect()
        row = self.sdb.get(con, "CR-OLD-1")
        self.assertEqual(row["state"], "COMPLETED")
        for column in ("spec_path", "close_note", "weight_done", "weight_total", "cr_type"):
            with self.subTest(column=column):
                self.assertIsNone(row[column])
        self.connect()  # a second connect finds every column and changes nothing
        self.assertEqual(self.sdb.get(con, "CR-OLD-1")["state"], "COMPLETED")

    def test_upsert_inserts_then_updates_only_the_fields_given(self):
        con = self.connect()
        self.sdb.upsert(con, "CR-X-1", track="Track 1", seq=2, heading="First")
        row = self.sdb.get(con, "CR-X-1")
        self.assertEqual((row["track"], row["seq"], row["heading"], row["state"]),
                         ("Track 1", 2, "First", "PENDING"))
        self.sdb.upsert(con, "CR-X-1", seq=5, heading=None)
        row = self.sdb.get(con, "CR-X-1")
        self.assertEqual((row["track"], row["seq"], row["heading"]), ("Track 1", 5, "First"))
        self.assertIsNone(self.sdb.get(con, "CR-X-2"))
        self.assertEqual(len(self.sdb.all_rows(con)), 1)

    def test_set_state_refuses_a_state_outside_the_set_and_changes_nothing(self):
        con = self.connect()
        self.add(con, "CR-X-1")
        for bad in ("DONE", "completed", ""):
            with self.subTest(state=bad):
                with self.assertRaises(ValueError) as ctx:
                    self.sdb.set_state(con, "CR-X-1", bad)
                self.assertIn(f"bad state {bad!r}", str(ctx.exception))
                self.assertEqual(self.sdb.get(con, "CR-X-1")["state"], "PENDING")

    def test_set_state_mirrors_only_a_maintenance_changeset_to_the_ledger(self):
        con = self.connect()
        self.add(con, "CR-F-1")
        self.add(con, "CR-M-1", cr_type="maintenance")
        done = subprocess.CompletedProcess([], 0, stdout="", stderr="")
        with mock.patch.object(self.sdb.subprocess, "run", return_value=done) as run:
            self.sdb.set_state(con, "CR-F-1", "IN_PROGRESS")
            run.assert_not_called()
            self.sdb.set_state(con, "CR-M-1", "COMPLETED")
        self.assertEqual(self.sdb.get(con, "CR-F-1")["state"], "IN_PROGRESS")
        self.assertEqual(self.sdb.get(con, "CR-M-1")["state"], "COMPLETED")
        run.assert_called_once()
        self.assertEqual(run.call_args.args[0], [
            sys.executable, str(REPO_ROOT / "scripts" / "rust-code-health.py"), "ledger", "sync",
            "--slice", "CR-M-1", "--db-state", "COMPLETED", "--project-dir", str(self.work)])

    def test_a_failing_ledger_mirror_warns_and_never_fails_the_state_change(self):
        con = self.connect()
        self.add(con, "CR-M-1", cr_type="maintenance")
        rows = [
            ("the tool exits non-zero",
             {"return_value": subprocess.CompletedProcess([], 3, stdout="", stderr="boom")},
             "ledger sync exited 3 for CR-M-1"),
            ("the tool cannot run", {"side_effect": OSError("no python")},
             "ledger hook failed for CR-M-1"),
        ]
        for state, (label, run_kwargs, warning) in zip(("IN_PROGRESS", "ABORTED"), rows,
                                                       strict=True):
            with self.subTest(row=label):
                with mock.patch.object(self.sdb.subprocess, "run", **run_kwargs), \
                        mock.patch("sys.stderr") as stderr:
                    self.sdb.set_state(con, "CR-M-1", state)
                self.assertEqual(self.sdb.get(con, "CR-M-1")["state"], state)
                written = "".join(call.args[0] for call in stderr.write.call_args_list)
                self.assertIn(warning, written)


class SchedulingTest(_ScheduleDbCase):
    """The scheduling reads, all from the database: the trigger DSL, ``depends_on``, the hold
    reason, a track's next row, and ``pct_complete``."""

    def setUp(self):
        super().setUp()
        self.con = self.connect()
        self.add(self.con, "CR-DONE-1", state="COMPLETED")
        self.add(self.con, "CR-PEND-1")
        self.add(self.con, "CR-BUSY-1", state="IN_PROGRESS")

    def test_trigger_rows(self):
        rows = [
            (None, None, True, ""),
            ("", None, True, ""),
            ("merged:CR-DONE-1", None, True, ""),
            ("merged:CR-PEND-1", None, False, "not completed: CR-PEND-1"),
            ("merged:CR-NONE-1", None, False, "not completed: CR-NONE-1(no changeset)"),
            ("merged: CR-DONE-1 , CR-PEND-1", None, False, "not completed: CR-PEND-1"),
            ("quiet", None, False, "in progress: CR-BUSY-1"),
            ("quiet", "CR-BUSY-1", True, ""),
            ("quiet", ["CR-BUSY-1", "CR-OTHER-1"], True, ""),
            ("merged:CR-DONE-1;quiet", None, False, "in progress: CR-BUSY-1"),
            ("merged:CR-PEND-1; quiet", None, False,
             "not completed: CR-PEND-1 | in progress: CR-BUSY-1"),
            ("someday", None, False, ""),
        ]
        for trigger, except_cr, met, reason in rows:
            with self.subTest(trigger=trigger, except_cr=except_cr):
                self.assertIs(self.sdb.trigger_met(self.con, trigger, except_cr), met)
                self.assertEqual(self.sdb.trigger_unmet_reason(self.con, trigger, except_cr),
                                 reason)

    def test_depends_on_rows(self):
        rows = [
            (None, True, []),
            ("", True, []),
            ("CR-DONE-1", True, []),
            ("CR-DONE-1, CR-PEND-1", False, ["CR-PEND-1"]),
            ("CR-NONE-1,", False, ["CR-NONE-1(no changeset)"]),
        ]
        for depends_on, met, unmet in rows:
            with self.subTest(depends_on=depends_on):
                self.assertIs(self.sdb.deps_met(self.con, depends_on), met)
                self.assertEqual(self.sdb.deps_unmet(self.con, depends_on), unmet)

    def test_hold_reason_joins_unmet_dependencies_and_an_unmet_trigger(self):
        self.add(self.con, "CR-H-1", depends_on="CR-PEND-1", trigger="quiet")
        self.add(self.con, "CR-H-2", depends_on="CR-DONE-1", trigger="merged:CR-DONE-1")
        self.add(self.con, "CR-BUSY-2", state="IN_PROGRESS", trigger="quiet")
        rows = [
            ("CR-H-1", "deps not complete: CR-PEND-1 | in progress: CR-BUSY-1, CR-BUSY-2"),
            ("CR-H-2", ""),
            ("CR-BUSY-2", "in progress: CR-BUSY-1"),  # its own row is excepted from `quiet`
        ]
        for cr, reason in rows:
            with self.subTest(cr=cr):
                self.assertEqual(self.sdb.hold_reason(self.con, self.sdb.get(self.con, cr)),
                                 reason)

    def test_next_for_track_rows(self):
        track = "Track 1"
        self.assertEqual(self.sdb.next_for_track(self.con, track), ("DRAINED", None))
        self.add(self.con, "CR-T-0", track=track, seq=0, state="DRAFT", wave="1")
        self.add(self.con, "CR-T-1", track=track, seq=1)  # PENDING with no wave: deferred
        self.add(self.con, "CR-T-9", track=track, seq=9, state="COMPLETED", wave="1")
        self.assertEqual(self.sdb.next_for_track(self.con, track), ("DRAINED", None))
        self.add(self.con, "CR-T-5", track=track, seq=5, wave="1", depends_on="CR-PEND-1")
        self.add(self.con, "CR-T-7", track=track, seq=7, wave="1")
        self.add(self.con, "CR-T-X", track=track, wave="1")  # no seq: ordered last
        self.add(self.con, "CR-O-1", track="Track 2", seq=1, wave="1")
        decision, row = self.sdb.next_for_track(self.con, track)
        self.assertEqual((decision, row["cr"]), ("HOLD", "CR-T-5"))
        self.sdb.upsert(self.con, "CR-T-5", depends_on="CR-DONE-1", trigger="quiet")
        decision, row = self.sdb.next_for_track(self.con, track)
        self.assertEqual((decision, row["cr"]), ("HOLD", "CR-T-5"), "quiet is unmet")
        self.sdb.set_state(self.con, "CR-BUSY-1", "COMPLETED")
        decision, row = self.sdb.next_for_track(self.con, track)
        self.assertEqual((decision, row["cr"]), ("NEXT", "CR-T-5"))
        self.assertEqual([r["cr"] for r in self.sdb.by_track(self.con, track)],
                         ["CR-T-0", "CR-T-1", "CR-T-5", "CR-T-7", "CR-T-9", "CR-T-X"])

    def test_pct_complete_rows(self):
        rows = [((None, None), None), ((3, 0), None), ((None, 4), 0), ((1, 3), 33),
                ((3, 3), 100), ((5, 3), 100), ((-1, 3), 0)]
        for (done, total), pct in rows:
            with self.subTest(done=done, total=total):
                self.assertEqual(
                    self.sdb.pct_complete({"weight_done": done, "weight_total": total}), pct)


class ReconcileTest(_ScheduleDbCase):
    """``reconcile`` lists each row whose state git contradicts (merged -> COMPLETED, a live
    worktree -> IN_PROGRESS, else PENDING), skips the human states (DRAFT, ABORTED,
    SUPERSEDED), and writes nothing."""

    def test_reconcile_lists_only_the_disagreements_and_writes_nothing(self):
        repo = git_repo(self.work / "repo", {"README.md": "fixture\n"}, branch="develop")
        repo_git(repo, "checkout", "-q", "-b", "feature/CR-M-1")
        git_commit_all(repo, "work")
        repo_git(repo, "checkout", "-q", "develop")
        git_merge_no_ff(repo, "feature/CR-M-1", "Merge branch 'feature/CR-M-1' into develop")
        repo_git(repo, "worktree", "add", "-q", "-b", "feature/CR-L-1", ".worktrees/CR-L-1",
                 "develop")
        con = self.connect(repo)
        states = {
            "CR-M-1": "PENDING",       # merged -> COMPLETED: listed
            "CR-L-1": "PENDING",       # live worktree -> IN_PROGRESS: listed
            "CR-P-1": "IN_PROGRESS",   # neither -> PENDING: listed
            "CR-P-2": "PENDING",       # agrees: not listed
            "CR-D-1": "DRAFT",         # human states: never listed
            "CR-A-1": "ABORTED",
            "CR-S-1": "SUPERSEDED",
        }
        for cr, state in states.items():
            self.add(con, cr, state=state)
        issues = self.sdb.reconcile(con, str(repo))
        self.assertEqual(sorted(issues), [("CR-L-1", "PENDING", "IN_PROGRESS"),
                                          ("CR-M-1", "PENDING", "COMPLETED"),
                                          ("CR-P-1", "IN_PROGRESS", "PENDING")])
        self.assertEqual({r["cr"]: r["state"] for r in self.sdb.all_rows(con)}, states)


if __name__ == "__main__":
    unittest.main()
