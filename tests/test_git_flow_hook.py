"""The git flow hook, ``block-raw-git-flow``, run for real on payloads — CR-MDB-100 §S1, §S7.1.

Contract: ``docs/changes/CR-MDB-100-git-flow-commands-enforced.md``. Every test runs the REAL
script ``hooks-src/scripts/block-raw-git-flow`` (``tests._helpers.run_hook``) on the neutral
payload (``tool_name``, ``tool_input.command``, ``cwd``), under ``tests._helpers.tool_env``: the
host's git configuration excluded, ``PATH`` a link to the host's ``git`` plus, where a case needs
it, a stub ``git-flow`` (or neither). The script process runs in a directory outside every
repository, so a verdict that depends on the payload's ``cwd`` proves the hook reads that, never
its own.

The fixtures are temporary repositories, built once for the module with ``git init``, a commit,
``develop`` and flow branches, git flow initialised by ``git config`` alone
(``tests._helpers.init_git_flow``): the flow repository with worktrees on a feature branch, on
the production branch and detached; a second repository for ``cd`` and ``-C``; and the variants
— no ``bugfix`` prefix, a custom feature prefix, a renamed develop, an unset production branch
(``master`` and ``main`` both production), and not initialised.

A verdict is exit 0 (allow) or exit 2 with ``{"decision": "block", "reason": …}`` on stdout; a
traceback on stderr fails the test, because a ``closed`` hook that raises blocks every shell
call. A block reason is read with its whitespace normalised; it starts ``⛔ BLOCKED:``, names the
git flow command to use (§S1.6), names the escape hatch ``ALLOW_RAW_GIT_FLOW=1`` "only with the
user's approval" (§S1.9), and carries §S1.8's not-initialised and not-installed texts exactly when
they apply.

What the module covers:

- **The forbidden forms (§S1.6):** making a flow branch (every checkout, switch, branch and
  worktree form, the attached and ``=`` values, ``--orphan``); merging on develop or a production
  branch; rewriting develop or a production branch (ruling R5); tagging by hand; deleting a flow
  branch.
- **Positions and directories (§S1.2, §S1.3):** compound commands, ``$(…)`` and backquotes,
  wrappers and assignments, a path to ``git``, git's global options, ``cd``, ``git -C`` (cumulative)
  and ``env -C``, a checkout earlier in the command, a path checkout, a detached HEAD.
- **The allowed forms (§S1.7)** and every list or verify form (§S1.5).
- **git flow's names (§S1.4)** read from the configuration, and the defaults when not initialised.
- **The messages (§S1.8)**, **the fail-open cases (§S1.1)**, **the escape hatch (§S1.9)** and
  **laziness (§S1.1):** a command with no forbidden-shaped invocation runs no git query, proved by
  a stub ``git`` that logs every call and then runs the real one.

Stdlib only.
"""

import json
import shutil
import tempfile
import unittest
from pathlib import Path

from tests._helpers import (
    GIT_FLOW_DEFAULT_PREFIXES,
    HOOK_SCRIPTS_DIR,
    git_commit_all,
    git_repo,
    init_git_flow,
    repo_git,
    run_hook,
    tool_bin_dir,
    tool_env,
    write_files,
)

HOOK = "block-raw-git-flow"
SCRIPT = HOOK_SCRIPTS_DIR / HOOK

#: §S1.8's two texts, exactly.
NOT_INITIALISED = (
    "git flow is not initialised here: run `git flow init` first (`git flow init -d` takes its "
    "defaults when they match the repository's branches)"
)
NOT_INSTALLED = "git-flow is not installed: install it, then run the git flow command"
#: §S1.9: every block reason names the escape hatch.
ESCAPE_HATCH = "ALLOW_RAW_GIT_FLOW=1"
APPROVAL = "only with the user's approval"
#: §S1.11: the reason's first line.
BLOCKED_PREFIX = "⛔ BLOCKED:"

#: The git flow commands a merge reason names (§S1.6.2) besides the finish.
PULL_FF_ONLY = "git pull --ff-only"
#: A tag is made by a release or hotfix finish (§S1.6.4).
TAG_COMMANDS = ("git flow release finish", "git flow hotfix finish")
#: A rewrite of develop or production moves only through a finish, or a pull (§S1.6.3).
REWRITE_NAMES = ("git flow", "finish", PULL_FF_ONLY)

#: A stand-in ``git-flow``: present on ``PATH``, never run (initialisation is by ``git config``).
GIT_FLOW_STUB = "#!/bin/sh\nexit 0\n"

#: The module's fixture, built once by ``setUpModule``.
FIX: dict = {}


def _flow_repo(root: Path, *, first: str = "master", develop: str = "develop") -> Path:
    """A repository with one commit on ``first``, then ``develop`` checked out, a non-flow
    ``topic`` branch and a file ``f``."""
    repo = git_repo(root, {"f": "x\n"}, branch=first)
    repo_git(repo, "checkout", "-q", "-b", develop)
    repo_git(repo, "branch", "topic")
    return repo


def setUpModule():
    root = Path(tempfile.mkdtemp(prefix="modelb-git-flow-hook-")).resolve()
    FIX["root"] = root
    plain = root / "plain"
    plain.mkdir()
    FIX["plain"] = plain

    flow = _flow_repo(root / "flow")
    for branch in ("feature/existing", "release/1.0", "hotfix/1.0.1"):
        repo_git(flow, "branch", branch)
    repo_git(flow, "tag", "v0.9")
    repo_git(flow, "update-ref", "refs/remotes/origin/develop", "develop")
    repo_git(flow, "update-ref", "refs/remotes/origin/feature/remote", "develop")
    init_git_flow(flow)
    repo_git(flow, "worktree", "add", "-q", str(root / "flow-feature"), "feature/existing")
    repo_git(flow, "worktree", "add", "-q", str(root / "flow-master"), "master")
    repo_git(flow, "worktree", "add", "-q", "--detach", str(root / "flow-detached"), "develop")
    FIX.update(flow=flow, feature=root / "flow-feature", master=root / "flow-master",
               detached=root / "flow-detached")

    other = _flow_repo(root / "other")
    init_git_flow(other)
    FIX["other"] = other

    nobugfix = _flow_repo(root / "nobugfix")
    init_git_flow(nobugfix, prefixes={k: v for k, v in GIT_FLOW_DEFAULT_PREFIXES.items()
                                      if k != "bugfix"})
    FIX["nobugfix"] = nobugfix

    custom = _flow_repo(root / "custom")
    init_git_flow(custom, prefixes={**GIT_FLOW_DEFAULT_PREFIXES, "feature": "feat/"})
    FIX["custom"] = custom

    devname = _flow_repo(root / "devname", develop="dev")
    init_git_flow(devname, develop="dev")
    FIX["devname"] = devname

    mainprod = _flow_repo(root / "mainprod", first="main")
    init_git_flow(mainprod, master=None)
    repo_git(mainprod, "checkout", "-q", "main")
    FIX["mainprod"] = mainprod

    uninit = _flow_repo(root / "uninit")
    write_files(uninit, {"g": "y\n"})
    git_commit_all(uninit, "develop work")
    FIX["uninit"] = uninit

    FIX["bin_flow"] = tool_bin_dir(root / "bin-flow", {"git-flow": GIT_FLOW_STUB})
    FIX["bin_noflow"] = tool_bin_dir(root / "bin-noflow")
    bin_nogit = root / "bin-nogit"
    bin_nogit.mkdir()
    FIX["bin_nogit"] = bin_nogit
    FIX["bin_failing"] = tool_bin_dir(
        root / "bin-failing",
        {"git": "#!/bin/sh\necho 'fatal: broken' >&2\nexit 128\n", "git-flow": GIT_FLOW_STUB},
    )
    host_git = shutil.which("git")
    if host_git is None:
        raise RuntimeError("fixture: git is not on the host PATH")
    FIX["real_git"] = Path(host_git).resolve()


def tearDownModule():
    shutil.rmtree(FIX.get("root", ""), ignore_errors=True)


class _GitFlowHookCase(unittest.TestCase):
    """Runs the hook and reads its verdict."""

    def run_git_flow_hook(self, command, cwd, *, bin_dir=None, tool_name="bash", payload=None,
                          hook_env=None):
        self.assertTrue(SCRIPT.is_file(), f"CR-MDB-100 §S1: the hook script {SCRIPT} must exist")
        if payload is None:
            payload = {"tool_name": tool_name, "tool_input": {"command": command},
                       "cwd": str(cwd)}
        result = run_hook(HOOK, payload, cwd=FIX["plain"],
                          env=tool_env(bin_dir or FIX["bin_flow"], hook_env))
        self.assertNotIn("Traceback", result.stderr,
                         f"the hook must not raise on {command!r}: {result.stderr}")
        return result

    def blocked_reason(self, command, cwd, **kwargs) -> str:
        """Assert ``command`` in ``cwd`` blocks; return its reason, whitespace normalised."""
        result = self.run_git_flow_hook(command, cwd, **kwargs)
        detail = f"{command!r} in {cwd}: exit {result.returncode}, stdout {result.stdout!r}"
        self.assertEqual(result.returncode, 2, f"must block: {detail}")
        try:
            verdict = json.loads(result.stdout)
        except ValueError:
            self.fail(f"a block writes one JSON object on stdout: {detail}")
        self.assertEqual(verdict.get("decision"), "block", detail)
        reason = verdict.get("reason") or ""
        self.assertTrue(reason.startswith(BLOCKED_PREFIX),
                        f"§S1.11: the reason's first line starts {BLOCKED_PREFIX!r}: {reason!r}")
        normalised = " ".join(reason.split())
        self.assertIn(ESCAPE_HATCH, normalised, f"§S1.9: the escape hatch: {reason!r}")
        self.assertIn(APPROVAL, normalised, f"§S1.9: only with approval: {reason!r}")
        return normalised

    def assert_blocks_naming(self, command, cwd, names, **kwargs) -> str:
        reason = self.blocked_reason(command, cwd, **kwargs)
        for name in names:
            self.assertIn(name, reason, f"{command!r}: the reason names {name!r}: {reason!r}")
        return reason

    def assert_blocks_initialised(self, command, cwd, names, **kwargs) -> str:
        """Blocks in an initialised repository with git-flow installed: neither §S1.8 text."""
        reason = self.assert_blocks_naming(command, cwd, names, **kwargs)
        self.assertNotIn(NOT_INITIALISED, reason, f"{command!r}: initialised here")
        self.assertNotIn(NOT_INSTALLED, reason, f"{command!r}: git-flow is on PATH")
        return reason

    def assert_allows(self, command, cwd, **kwargs):
        result = self.run_git_flow_hook(command, cwd, **kwargs)
        self.assertEqual(result.returncode, 0,
                         f"{command!r} in {cwd} must be allowed: exit {result.returncode}, "
                         f"stdout {result.stdout!r}, stderr {result.stderr!r}")
        self.assertNotIn('"block"', result.stdout, f"{command!r}: no block decision")


class MakingFlowBranchesTest(_GitFlowHookCase):
    """§S1.6.1 — making a flow branch blocks, naming ``git flow <kind> start``."""

    CASES = (
        ("git checkout -b feature/new", "feature"),
        ("git checkout -B feature/new", "feature"),
        ("git checkout --orphan feature/new", "feature"),
        ("git checkout -bfeature/new", "feature"),
        ("git checkout -q -b bugfix/new develop", "bugfix"),
        ("git switch -c release/2.0", "release"),
        ("git switch -C hotfix/1.0.2", "hotfix"),
        ("git switch --create feature/new", "feature"),
        ("git switch --create=feature/new", "feature"),
        ("git switch --force-create feature/new", "feature"),
        ("git switch --orphan support/1.x", "support"),
        ("git switch -csupport/1.x", "support"),
        ("git branch feature/new", "feature"),
        ("git branch feature/new develop", "feature"),
        ("git branch -f feature/new", "feature"),
        ("git branch --track feature/new origin/develop", "feature"),
        ("git branch -m topic feature/new", "feature"),
        ("git branch -M topic feature/new", "feature"),
        ("git branch -c topic feature/new", "feature"),
        ("git branch -C topic feature/new", "feature"),
        ("git branch --move topic feature/new", "feature"),
        ("git branch --copy topic feature/new", "feature"),
        ("git branch -m release/2.0", "release"),
        ("git worktree add ../wt -b feature/new", "feature"),
        ("git worktree add -b feature/new ../wt develop", "feature"),
        ("git worktree add -B hotfix/1.0.2 ../wt", "hotfix"),
        ("git worktree add --lock --reason why -b bugfix/new ../wt", "bugfix"),
    )

    def test_each_making_form_blocks_naming_its_kinds_start(self):
        for command, kind in self.CASES:
            with self.subTest(command=command):
                self.assert_blocks_initialised(command, FIX["flow"], [f"git flow {kind} start"])


class MergingOnDevelopOrProductionTest(_GitFlowHookCase):
    """§S1.6.2 — a merge on develop or a production branch blocks, naming the finish and
    ``git pull --ff-only``."""

    def test_merging_a_flow_branch_on_develop_blocks_naming_its_finish(self):
        for command in ("git merge feature/existing", "git merge --no-ff feature/existing",
                        "git merge -m 'merge it' feature/existing"):
            with self.subTest(command=command):
                self.assert_blocks_initialised(
                    command, FIX["flow"], ["git flow feature finish", PULL_FF_ONLY])

    def test_merging_a_release_or_hotfix_on_the_production_branch_blocks_naming_its_finish(self):
        for command, kind in (("git merge --no-ff release/1.0", "release"),
                              ("git merge hotfix/1.0.1", "hotfix")):
            with self.subTest(command=command):
                self.assert_blocks_initialised(
                    command, FIX["master"], [f"git flow {kind} finish", PULL_FF_ONLY])

    def test_merging_a_remote_flow_branch_on_develop_names_its_kinds_finish(self):
        # CR-MDB-100 VERIFY F4: the `<remote>/` part is stripped before the kind is looked up.
        for command in ("git merge origin/feature/remote",
                        "git merge --no-ff refs/remotes/origin/feature/remote",
                        "git merge remotes/origin/feature/remote"):
            with self.subTest(command=command):
                reason = self.assert_blocks_initialised(
                    command, FIX["flow"], ["git flow feature finish", PULL_FF_ONLY])
                self.assertNotIn("<kind>", reason, f"{command!r}: {reason!r}")

    def test_merging_the_remote_develop_on_develop_blocks_naming_the_ff_only_pull(self):
        self.assert_blocks_initialised("git merge origin/develop", FIX["flow"],
                                       ["finish", PULL_FF_ONLY])

    def test_abort_continue_and_quit_are_allowed_on_develop_and_production(self):
        for cwd in ("flow", "master"):
            for flag in ("--abort", "--continue", "--quit"):
                with self.subTest(cwd=cwd, flag=flag):
                    self.assert_allows(f"git merge {flag}", FIX[cwd])

    def test_merging_develop_into_a_feature_branch_is_allowed(self):
        for command in ("GIT_MERGE_AUTOEDIT=no git merge -q origin/develop",
                        "git merge develop"):
            with self.subTest(command=command):
                self.assert_allows(command, FIX["feature"])

    def test_a_merge_on_a_detached_head_is_allowed(self):
        self.assert_allows("git merge feature/existing", FIX["detached"])


class RewritingDevelopOrProductionTest(_GitFlowHookCase):
    """§S1.6.3 (ruling R5) — making or renaming onto develop or a production branch blocks."""

    CASES = (
        "git checkout -B develop",
        "git checkout -B master origin/develop",
        "git switch -C develop",
        "git switch --force-create master",
        "git switch --force-create=develop",
        "git branch -f develop feature/existing",
        "git branch --force master HEAD",
        "git branch -M topic develop",
        "git branch -C topic master",
        "git branch -m topic develop",
        "git branch -c topic master",
        "git branch --move topic develop",
        "git branch --copy topic master",
    )

    def test_each_rewrite_form_blocks_naming_the_finish_and_the_ff_only_pull(self):
        for command in self.CASES:
            with self.subTest(command=command):
                self.assert_blocks_initialised(command, FIX["feature"], REWRITE_NAMES)

    def test_creating_the_production_branch_without_force_is_allowed(self):
        self.assert_allows("git branch master", FIX["flow"])


class TaggingByHandTest(_GitFlowHookCase):
    """§S1.6.4 — ``git tag``'s creating form and ``-d``/``--delete`` block, naming the release
    and hotfix finishes."""

    CASES = (
        "git tag v1.0",
        "git tag v1.0 HEAD",
        "git tag -a v1.0 -m 'release 1.0'",
        "git tag -m msg v1.0",
        "git tag -s -m msg v1.0",
        "git tag -f v1.0",
        "git tag -u KEYID v1.0",
        "git tag -F notes.txt v1.0",
        "git tag --cleanup=strip -a v1.0",
        "git tag -d v0.9",
        "git tag --delete v0.9",
    )

    def test_each_tagging_form_blocks_naming_the_release_and_hotfix_finish(self):
        for cwd in ("flow", "feature"):
            for command in self.CASES:
                with self.subTest(cwd=cwd, command=command):
                    self.assert_blocks_initialised(command, FIX[cwd], TAG_COMMANDS)


class DeletingFlowBranchTest(_GitFlowHookCase):
    """§S1.6.5 — deleting a flow branch blocks, naming the working ``git flow <kind> delete -f
    <name>``, with the branch's own name short of its prefix (CR-MDB-100 VERIFY F2)."""

    CASES = (
        ("git branch -d feature/existing", "`git flow feature delete -f existing`"),
        ("git branch -D release/1.0", "`git flow release delete -f 1.0`"),
        ("git branch --delete hotfix/1.0.1", "`git flow hotfix delete -f 1.0.1`"),
        ("git branch -d topic feature/existing", "`git flow feature delete -f existing`"),
        ("git branch -D bugfix/old", "`git flow bugfix delete -f old`"),
    )

    def test_each_delete_form_blocks_naming_its_kinds_delete(self):
        for command, use in self.CASES:
            with self.subTest(command=command):
                reason = self.assert_blocks_initialised(command, FIX["flow"], [use])
                self.assertNotIn("delete <name>", reason, f"{command!r}: {reason!r}")

    def test_the_reason_says_the_name_is_the_branch_without_its_prefix(self):
        reason = self.assert_blocks_initialised("git branch -D feature/x", FIX["flow"],
                                                ["`git flow feature delete -f x`"])
        self.assertIn("`x` is `feature/x` without its `feature/` prefix", reason)


class CommandPositionsAndDirectoryTest(_GitFlowHookCase):
    """§S1.2, §S1.3 — every command position is read, and each invocation is judged where it
    runs: ``cd``, ``-C``, ``env -C`` and an in-command checkout are followed."""

    FINISH = ("git flow feature finish", PULL_FF_ONLY)

    def test_a_merge_at_any_command_position_on_develop_blocks(self):
        for command in (
            "git status && git merge feature/existing",
            "git fetch; git merge feature/existing",
            "echo y | git merge feature/existing",
            "echo $(git merge feature/existing)",
            "echo `git merge feature/existing`",
            "GIT_MERGE_AUTOEDIT=no git merge --no-ff feature/existing",
            "env GIT_MERGE_AUTOEDIT=no git merge feature/existing",
            "timeout 60 git merge feature/existing",
            "if true; then git merge feature/existing; fi",
            "git --no-pager merge feature/existing",
            "git -c merge.ff=false merge feature/existing",
            "git -p merge feature/existing",
            f"{FIX.get('bin_flow', '/usr/bin')}/git merge feature/existing",
        ):
            with self.subTest(command=command):
                self.assert_blocks_initialised(command, FIX["flow"], self.FINISH)

    def test_a_path_to_git_blocks_like_git(self):
        self.assert_blocks_initialised(f"{FIX['real_git']} merge feature/existing",
                                       FIX["flow"], self.FINISH)

    def test_cd_and_dash_c_into_a_repository_on_develop_block_from_a_feature_branch(self):
        other, root = FIX["other"], FIX["root"]
        for command in (
            f"cd {other} && git merge feature/existing",
            f"git -C {other} merge feature/existing",
            f"git -C {root} -C other merge feature/existing",
            f"env -C {other} git merge feature/existing",
            f"env --chdir {other} git merge feature/existing",
        ):
            with self.subTest(command=command):
                self.assert_blocks_initialised(command, FIX["feature"], self.FINISH)

    def test_cd_and_dash_c_out_of_develop_allow(self):
        for command in (
            f"cd {FIX['plain']} && git merge feature/existing",
            f"cd {FIX['feature']} && git merge origin/develop",
            f"git -C {FIX['feature']} merge origin/develop",
        ):
            with self.subTest(command=command):
                self.assert_allows(command, FIX["flow"])

    def test_a_checkout_to_develop_earlier_in_the_command_blocks_the_merge(self):
        for command in ("git checkout develop && git merge feature/existing",
                        "git switch develop; git merge feature/existing"):
            with self.subTest(command=command):
                self.assert_blocks_initialised(command, FIX["feature"], self.FINISH)

    def test_a_checkout_away_from_develop_earlier_in_the_command_allows_the_merge(self):
        self.assert_allows("git checkout feature/existing && git merge origin/develop",
                           FIX["flow"])

    def test_a_path_checkout_moves_nothing(self):
        for command in ("git checkout develop -- f && git merge origin/develop",
                        "git checkout -- f && git merge origin/develop",
                        "git checkout . && git merge origin/develop"):
            with self.subTest(command=command):
                self.assert_allows(command, FIX["feature"])

    def test_an_unknown_checkout_is_read_as_the_current_branch(self):
        self.assert_blocks_initialised("git checkout - && git merge feature/existing",
                                       FIX["flow"], self.FINISH)
        self.assert_blocks_initialised("git checkout --detach && git merge feature/existing",
                                       FIX["flow"], self.FINISH)
        self.assert_allows("git checkout - && git merge origin/develop", FIX["feature"])

    def test_a_tracking_checkout_of_a_remote_flow_branch_moves_the_branch_to_its_name(self):
        # CR-MDB-100 VERIFY F3: `--track`/`-t` with a literal `<remote>/<name>` makes and checks
        # out `<name>`, so a merge after it runs on that branch, never on develop.
        for command in ("git switch --track origin/feature/remote && git merge develop",
                        "git switch -t origin/feature/remote && git merge develop",
                        "git checkout --track origin/feature/remote && git merge develop",
                        "git checkout -t origin/feature/remote && git merge develop",
                        "git checkout --track=direct origin/feature/remote && git merge develop",
                        "git checkout -q --track remotes/origin/feature/remote; git merge develop"):
            with self.subTest(command=command):
                self.assert_allows(command, FIX["flow"])
        self.assert_blocks_initialised(
            "git checkout --track origin/develop && git merge feature/existing",
            FIX["feature"], self.FINISH)

    def test_a_plain_checkout_of_a_remote_tracking_branch_detaches(self):
        # CR-MDB-100 VERIFY F3: no branch after it, so a merge is not on develop.
        for command in ("git checkout origin/feature/remote && git merge feature/existing",
                        "git checkout origin/develop && git merge feature/existing"):
            with self.subTest(command=command):
                self.assert_allows(command, FIX["flow"])

    def test_a_heredoc_body_or_a_quoted_argument_naming_git_merge_is_allowed(self):
        for command in ("cat <<EOF\ngit merge feature/existing\nEOF",
                        "echo 'git merge feature/existing'",
                        'git commit -m "git merge feature/existing"'):
            with self.subTest(command=command):
                self.assert_allows(command, FIX["flow"])


class AllowedFormsTest(_GitFlowHookCase):
    """§S1.7 and §S1.5 — every other git command, non-flow branches, existing flow branches,
    and every list or verify form are allowed, on develop."""

    CASES = (
        "git pull", "git pull --rebase", "git rebase develop",
        "git push origin --delete feature/existing", "git push origin develop",
        "git commit -m 'work on develop'", "git reset --hard HEAD", "git stash",
        "git cherry-pick abc123", "git merge-base develop master", "git merge-file a b c",
        "git log --oneline", "git describe --tags", "git status", "ls -la",
        "GIT_MERGE_AUTOEDIT=no git flow feature finish", "git flow feature start new",
        "git flow release finish 1.0",
        "git checkout -b topic2", "git switch -c topic2", "git branch topic2",
        "git branch -m topic topic2", "git branch -d topic", "git branch -D topic",
        "git branch master",
        "git checkout feature/existing", "git switch release/1.0",
        "git checkout --track origin/feature/remote", "git checkout develop",
        "git branch --list 'feature/*'", "git branch -a", "git branch -vv", "git branch -r",
        "git branch --show-current", "git branch --contains feature/existing",
        "git branch --merged feature/existing", "git branch -u origin/develop",
        "git branch --set-upstream-to=origin/develop", "git branch --unset-upstream",
        "git branch --edit-description",
        "git tag", "git tag -l 'v*'", "git tag --list", "git tag -n", "git tag -n5",
        "git tag --points-at HEAD", "git tag --contains HEAD", "git tag -v v1",
        "git tag --verify v1",
    )

    def test_each_allowed_form_is_allowed_on_develop(self):
        for command in self.CASES:
            with self.subTest(command=command):
                self.assert_allows(command, FIX["flow"])


class ConfiguredNamesTest(_GitFlowHookCase):
    """§S1.4 — git flow's names are read from the repository's configuration, not assumed."""

    def test_no_bugfix_prefix_makes_bugfix_branches_plain(self):
        self.assert_allows("git checkout -b bugfix/x", FIX["nobugfix"])
        self.assert_allows("git branch -D bugfix/x", FIX["nobugfix"])
        self.assert_blocks_initialised("git checkout -b feature/x", FIX["nobugfix"],
                                       ["git flow feature start"])

    def test_a_custom_feature_prefix_is_the_feature_prefix(self):
        self.assert_blocks_initialised("git checkout -b feat/x", FIX["custom"],
                                       ["git flow feature start"])
        self.assert_blocks_initialised("git branch -d feat/old", FIX["custom"],
                                       ["`git flow feature delete -f old`"])
        self.assert_allows("git checkout -b feature/x", FIX["custom"])

    def test_a_renamed_develop_is_develop(self):
        self.assert_blocks_initialised("git merge feature/x", FIX["devname"],
                                       ["git flow feature finish", PULL_FF_ONLY])
        self.assert_blocks_initialised("git checkout -B dev", FIX["devname"], REWRITE_NAMES)
        self.assert_allows("git checkout -B develop", FIX["devname"])

    def test_an_unset_production_branch_makes_master_and_main_production(self):
        self.assert_blocks_initialised("git merge release/1.0", FIX["mainprod"],
                                       ["git flow release finish", PULL_FF_ONLY])
        for command in ("git checkout -B master", "git branch -f main HEAD"):
            with self.subTest(command=command):
                self.assert_blocks_initialised(command, FIX["mainprod"], REWRITE_NAMES)


class GitFlowStateMessagesTest(_GitFlowHookCase):
    """§S1.8 (ruling R2) — not initialised judges by the defaults and says to run
    ``git flow init``; git-flow absent says to install it, initialised or not."""

    def test_not_initialised_with_git_flow_present_blocks_by_the_defaults_saying_init(self):
        for command, names in (
            ("git checkout -b feature/x", ["git flow feature start"]),
            ("git switch -c bugfix/x", ["git flow bugfix start"]),
            ("git merge feature/x", ["git flow feature finish", PULL_FF_ONLY]),
            ("git tag v1.0", TAG_COMMANDS),
            ("git branch -d release/1.0", ["`git flow release delete -f 1.0`"]),
            ("git branch -f master", REWRITE_NAMES),
            ("git branch -f main", REWRITE_NAMES),
        ):
            with self.subTest(command=command):
                reason = self.assert_blocks_naming(command, FIX["uninit"], names)
                self.assertIn(NOT_INITIALISED, reason, f"§S1.8 R2: {reason!r}")
                self.assertNotIn(NOT_INSTALLED, reason, f"git-flow is on PATH: {reason!r}")

    def test_not_initialised_with_git_flow_absent_says_init_and_install(self):
        reason = self.assert_blocks_naming("git checkout -b feature/x", FIX["uninit"],
                                           ["git flow feature start"],
                                           bin_dir=FIX["bin_noflow"])
        self.assertIn(NOT_INITIALISED, reason, f"§S1.8 R2: {reason!r}")
        self.assertIn(NOT_INSTALLED, reason, f"§S1.8: {reason!r}")

    def test_initialised_with_git_flow_absent_says_install_only(self):
        for command in ("git checkout -b feature/x", "git merge feature/existing",
                        "git tag v1.0"):
            with self.subTest(command=command):
                reason = self.blocked_reason(command, FIX["flow"], bin_dir=FIX["bin_noflow"])
                self.assertIn(NOT_INSTALLED, reason, f"§S1.8: {reason!r}")
                self.assertNotIn(NOT_INITIALISED, reason, f"initialised here: {reason!r}")

    def test_not_initialised_still_allows_plain_branches_and_the_production_branch(self):
        for command in ("git checkout -b topic2", "git branch master", "git commit -m x",
                        "git branch --list"):
            with self.subTest(command=command):
                self.assert_allows(command, FIX["uninit"])


class FailOpenTest(_GitFlowHookCase):
    """§S1.1 — the hook is a deterrent: it allows wherever it cannot judge."""

    FORBIDDEN = "git merge feature/existing"

    def test_a_non_bash_tool_is_allowed(self):
        for tool_name in ("edit", "write", "read"):
            with self.subTest(tool_name=tool_name):
                self.assert_allows(self.FORBIDDEN, FIX["flow"], tool_name=tool_name)

    def test_an_empty_or_missing_cwd_is_allowed(self):
        self.assert_allows(self.FORBIDDEN, None, payload={
            "tool_name": "bash", "tool_input": {"command": self.FORBIDDEN}, "cwd": ""})
        self.assert_allows(self.FORBIDDEN, None, payload={
            "tool_name": "bash", "tool_input": {"command": self.FORBIDDEN}})

    def test_an_unreadable_payload_is_allowed(self):
        for payload in ("{not json", "", "[1, 2]", '"a string"'):
            with self.subTest(payload=payload):
                self.assert_allows(self.FORBIDDEN, None, payload=payload)

    def test_a_command_that_does_not_tokenise_is_allowed(self):
        self.assert_allows('git merge "feature/existing', FIX["flow"])

    def test_no_git_on_path_is_allowed(self):
        self.assert_allows(self.FORBIDDEN, FIX["flow"], bin_dir=FIX["bin_nogit"])

    def test_a_directory_outside_any_work_tree_is_allowed(self):
        for command in (self.FORBIDDEN, "git checkout -b feature/x", "git tag v1.0"):
            with self.subTest(command=command):
                self.assert_allows(command, FIX["plain"])

    def test_a_failing_git_query_is_allowed(self):
        self.assert_allows(self.FORBIDDEN, FIX["flow"], bin_dir=FIX["bin_failing"])


class EscapeHatchTest(_GitFlowHookCase):
    """§S1.9 — ``ALLOW_RAW_GIT_FLOW=1`` (or ``=true``) in the command text allows; the hook's
    own environment, another hatch or another value does not."""

    def test_the_escape_hatch_in_the_command_allows(self):
        for command in ("ALLOW_RAW_GIT_FLOW=1 git merge feature/existing",
                        "ALLOW_RAW_GIT_FLOW=true git tag v1.0",
                        "ALLOW_RAW_GIT_FLOW=1 git branch -D feature/existing"):
            with self.subTest(command=command):
                self.assert_allows(command, FIX["flow"])

    def test_another_value_or_another_hatch_still_blocks(self):
        for command in ("ALLOW_RAW_GIT_FLOW=0 git merge feature/existing",
                        "ALLOW_RAW_PYTHON=1 git merge feature/existing"):
            with self.subTest(command=command):
                self.assert_blocks_initialised(command, FIX["flow"],
                                               ["git flow feature finish"])

    def test_the_hooks_own_environment_does_not_switch_it_off(self):
        self.assert_blocks_initialised("git merge feature/existing", FIX["flow"],
                                       ["git flow feature finish"],
                                       hook_env={"ALLOW_RAW_GIT_FLOW": "1"})


class QueryLazinessTest(_GitFlowHookCase):
    """§S1.1 — no git query runs unless the command holds a forbidden-shaped invocation: a stub
    ``git`` logs every call and then runs the real one."""

    LAZY = (
        "git status",
        "git log --oneline -3 && git diff --stat",
        "ls -la; echo done",
        "echo git merge feature/existing",
        "cat <<EOF\ngit merge feature/existing\nEOF",
        "git merge-base develop master",
        "git merge --abort",
        "git branch --list",
        "git tag -l 'v*'",
        "git pull",
        "git push origin develop",
        "git checkout feature/existing && git status",
    )

    def setUp(self):
        self.work = Path(tempfile.mkdtemp(prefix="modelb-git-flow-lazy-")).resolve()
        self.addCleanup(shutil.rmtree, self.work, ignore_errors=True)
        self.log = self.work / "git-calls.log"
        self.bin = tool_bin_dir(self.work / "bin", {
            "git": f'#!/bin/sh\nprintf "%s\\n" "$*" >> "{self.log}"\nexec "{FIX["real_git"]}" "$@"\n',
            "git-flow": GIT_FLOW_STUB,
        })

    def _calls(self) -> list[str]:
        return self.log.read_text(encoding="utf-8").splitlines() if self.log.is_file() else []

    def test_a_command_with_no_forbidden_shaped_invocation_runs_no_git_query(self):
        for command in self.LAZY:
            with self.subTest(command=command):
                self.log.unlink(missing_ok=True)
                self.assert_allows(command, FIX["flow"], bin_dir=self.bin)
                self.assertEqual(self._calls(), [], f"§S1.1: {command!r} queries nothing")

    def test_a_forbidden_shaped_command_queries_git_through_the_same_stub(self):
        for command in ("git merge feature/existing", "git status && git merge origin/develop"):
            with self.subTest(command=command):
                self.log.unlink(missing_ok=True)
                self.blocked_reason(command, FIX["flow"], bin_dir=self.bin)
                calls = self._calls()
                self.assertTrue(calls, f"the hook's queries reach the logging git: {calls!r}")
                self.assertTrue(all(not c.startswith(("merge", "status")) for c in calls),
                                f"the hook only queries, never runs the command: {calls!r}")


if __name__ == "__main__":
    unittest.main()
