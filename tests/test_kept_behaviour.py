"""Kept behaviour — what Model B's shipped hooks tell an agent, read from real hook runs.

- ``RunnerHookBlockReasonTest`` — each runner hook (``block-direct-{python,bun,cargo,mvn}-test``),
  run on its own command in a temp project holding its marker, blocks with a reason naming
  Crucible's manifest ``~/.crucible/crucible-clients.json``, the installed client
  ``~/.crucible/clients/<stack>-crucible.py`` and exactly its verbs, and its escape hatch as used
  only with the orchestrator's approval; it states no client gap Crucible has closed. The
  CR-completion hook, run on ``git commit -m "COMPLETED CR-X-1"`` with no spec staged, blocks with
  a reason naming the close-out.
- ``PythonHookAllowsTheInterpreterCheckTest`` — the real ``block-direct-python-test`` allows the
  bootstrap skill's Step 0.7 import check (each resolved interpreter form) in a python project it
  is proved to guard.
- ``DiskReminderHookTest`` — the ``post-regression-disk-reminder`` hook names the rust-stack
  skill's Disk hygiene section after a full regression, and stays silent on another command.
- ``OlderProjectKeepsDocsMemoryTest`` — ``modelb-axi agents`` (sandboxed: ``HOME``,
  ``PI_CODING_AGENT_DIR``, ``MODELB_HOME`` and ``XDG_DATA_HOME`` pinned to a throw-away directory,
  ``install.toml`` pointed at the repository's own assets), run at the root of a project
  scaffolded before the stack skills, leaves its ``docs/memory/`` untouched and renders its stack
  skills, the orchestration reference included.
- ``InitRejectsAnUnknownStackTest`` — ``modelb-axi init --stacks <id>`` with an id that is no
  known stack (the retired IDE overlay's among them) exits 2 naming the id, and lists the
  supported stacks without it.

Stdlib only.
"""

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from modelb_axi import scaffold, stack_skills
from tests._helpers import (
    GIT_ISOLATION_ENV,
    REPO_ROOT,
    RepoAssetsSandbox,
    build_tree,
    read_text,
    run_hook,
    skill_files,
    stack_skill_rel,
    write_install_toml,
)
from tests.pi_capability_sandbox import AGENT_DIR_ENV
from tests.test_stack_skills import _listed

HOOK_SCRIPTS = REPO_ROOT / "hooks-src" / "scripts"

# ------------------------------------------------------------ runner hook reasons ----

#: The anchored spelling every Model B surface uses.
ANCHOR = "~/.crucible/clients/"
MANIFEST_NAME = "crucible-clients.json"

#: Each runner hook's block-reason contract: the client it names, exactly the verbs it gives that
#: client, and its escape hatch. ``marker`` and ``command`` build the blocking payload the reason
#: is read from.
RUNNER_HOOK_REASONS = {
    "block-direct-python-test": {
        "marker": "pyproject.toml", "command": "python3 -m unittest",
        "client": "python-crucible.py", "verbs": ("test", "check", "regression"),
        "hatch": "ALLOW_RAW_PYTHON=1",
    },
    "block-direct-bun-test": {
        "marker": "package.json", "command": "bun test", "client": "bun-crucible.py",
        "verbs": ("test", "check", "unit", "module", "integration", "e2e", "bdd", "regression"),
        "hatch": "ALLOW_RAW_BUN=1",
    },
    "block-direct-cargo-test": {
        "marker": "Cargo.toml", "command": "cargo test", "client": "rust-crucible.py",
        "verbs": ("test", "check", "workspace-regression"), "hatch": "ALLOW_RAW_CARGO=1",
    },
    "block-direct-mvn-test": {
        "marker": "pom.xml", "command": "mvn test", "client": "mvn-crucible.py",
        "verbs": ("unit", "module", "integration", "compile", "e2e", "regression"),
        "hatch": "ALLOW_RAW_MVN=1",
    },
}

#: The stale references no hook's reason may carry, by label.
STALE_REASON_REFERENCES = (
    ("ORCHESTRATOR-RULES.md", re.compile(r"ORCHESTRATOR-RULES")),
    ("an orchestration-memory path", re.compile(r"orchestration[ -]memory", re.I)),
    ("a memory-templates path", re.compile(r"memory-templates")),
    ("re-prompts permission", re.compile(r"re-?prompts?\s+(?:for\s+)?permission", re.I)),
)

#: The two client gaps Crucible 0.5.0 closed, by label, as a runner hook's reason stated them:
#: neither is stated as known any longer. Case-insensitive and whitespace-tolerant.
RETIRED_CLIENT_GAPS = (
    ("the python client drives unittest only (a pytest project)", re.compile(
        r"drives\s+`?unittest`?\s+only\b|client\s+gap\s*\(\s*a\s+pytest\s+project\s*\)"
        r"|pytest\s+project\s+is\s+not\s+served", re.I)),
    ("bun-crucible.py test takes no test-name filter (a single test selected by name)", re.compile(
        r"takes\s+no\s+test-name\s+filter|client\s+gap\s*\(\s*a\s+single\s+test\s+selected\s+by"
        r"\s+name\s*\)|single\s+test\s+selected\s+by\s+name\s+is\s+not\s+served", re.I)),
)


def _paragraphs(text):
    """Blank-line separated paragraphs, whitespace-normalised to one line each."""
    return [" ".join(chunk.split()) for chunk in re.split(r"\n\s*\n", text) if chunk.strip()]


def retired_gap_findings(text):
    """``states the retired client gap <label>`` for each ``RETIRED_CLIENT_GAPS`` row ``text``
    matches; ``[]`` when it states neither."""
    return [f"states the retired client gap {label}"
            for label, rx in RETIRED_CLIENT_GAPS if rx.search(text)]


def _reason_contract_failures(reason, contract):
    """Every way ``reason`` breaks its ``RUNNER_HOOK_REASONS`` row, as readable strings; ``[]``
    when it keeps it.

    A verb counts as named when it is invoked on the anchored client
    (``~/.crucible/clients/<client> <verb>``) or written as a code span (`` `<verb>` ``); every
    verb invoked on the anchored client must be in the row. The escape hatch and the
    orchestrator's approval are one statement: the paragraph naming the hatch names both.
    """
    failures = []
    if not (re.search(r"\bblock", reason, re.I) and re.search(r"\bdirect\b", reason, re.I)):
        failures.append("does not say it blocks a direct run")
    if MANIFEST_NAME not in reason:
        failures.append(f"does not name the manifest ~/.crucible/{MANIFEST_NAME}")
    client = contract["client"]
    if ANCHOR + client not in reason:
        failures.append(f"does not name the client {ANCHOR}{client}")
    verbs = set(contract["verbs"])
    invoked = set(re.findall(re.escape(ANCHOR + client) + r"\s+([a-z][a-z0-9-]*)", reason))
    named = {verb for verb in verbs if verb in invoked or f"`{verb}`" in reason}
    if named != verbs:
        failures.append(f"does not name the verbs {sorted(verbs - named)} of {client}")
    if invoked - verbs:
        failures.append(f"invokes {client} with verbs outside its row: {sorted(invoked - verbs)}")
    hatch = contract["hatch"]
    hatch_paras = [p for p in _paragraphs(reason) if hatch in p]
    if not hatch_paras:
        failures.append(f"does not name the escape hatch {hatch}")
    elif not any(re.search(r"\borchestrator", p, re.I) and re.search(r"\bapprov", p, re.I)
                 for p in hatch_paras):
        failures.append(f"does not say {hatch} is used only with the orchestrator's approval")
    failures += retired_gap_findings(reason)
    for label, rx in STALE_REASON_REFERENCES:
        if rx.search(reason):
            failures.append(f"carries the stale reference {label}")
    return failures


#: The hook whose CR-completion reason names the close-out.
CR_COMPLETION_HOOK = "block-cr-completed-without-spec-update"
#: What the CR-completion reason names: the model-b skill's close-out step.
CR_COMPLETION_REASON_WORDS = ("orchestration-common.md", "Close-out", "**Status:**", "COMPLETED")
#: The phrase the CR-completion reason drops.
_TWO_FILES = re.compile(r"\bTWO\s+files\b", re.I)


def cr_completion_reason_findings(reason):
    """Every way ``reason`` breaks the CR-completion contract, one finding per broken point;
    ``[]`` when it keeps it: one per ``STALE_REASON_REFERENCES`` match, one for "TWO files", and
    one per word of ``CR_COMPLETION_REASON_WORDS`` it does not name (case-sensitive)."""
    findings = [f"carries the stale reference {label}"
                for label, rx in STALE_REASON_REFERENCES if rx.search(reason)]
    if _TWO_FILES.search(reason):
        findings.append('carries "TWO files"')
    findings += [f"does not name {word}" for word in CR_COMPLETION_REASON_WORDS if word not in reason]
    return findings


class RunnerHookBlockReasonTest(unittest.TestCase):
    """The block reasons the real hooks print name what an agent must run instead."""

    maxDiff = None

    def _runner_hook_reason(self, name):
        """The block reason the REAL hook ``name`` prints for its ``RUNNER_HOOK_REASONS`` command,
        run in a temp project holding its marker."""
        contract = RUNNER_HOOK_REASONS[name]
        self.assertTrue((HOOK_SCRIPTS / name).is_file(), f"{name} does not exist")
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / contract["marker"]).write_text("fixture\n", encoding="utf-8")
            res = run_hook(name, {
                "tool_name": "bash", "tool_input": {"command": contract["command"]}, "cwd": tmp})
        self.assertEqual(res.returncode, 2, res.stderr)
        return json.loads(res.stdout)["reason"]

    def test_each_runner_hook_block_reason_names_its_manifest_listed_client(self):
        rows = (
            ("block-direct-python-test", "python-crucible.py"),
            ("block-direct-bun-test", "bun-crucible.py"),
            ("block-direct-cargo-test", "rust-crucible.py"),
            ("block-direct-mvn-test", "mvn-crucible.py"),
        )
        for name, client in rows:
            with self.subTest(hook=name):
                reason = self._runner_hook_reason(name)
                self.assertIn(MANIFEST_NAME, reason, f"{name} must name Crucible's manifest")
                self.assertIn(ANCHOR + client, reason, f"{name} must name {ANCHOR}{client}")
                self.assertNotIn("install config", reason, f"{name} still says 'install config'")
                self.assertIsNone(re.search(r"crucible repo\s+`?clients/", reason),
                                  f"{name} still names the crucible repo clients/ dir")
                self.assertEqual(_reason_contract_failures(reason, RUNNER_HOOK_REASONS[name]), [],
                                 f"the {name} reason breaks its contract:\n{reason}")

    def _cr_completion_reason(self):
        """The block reason the REAL CR-completion hook prints, run in a temp git repository
        holding ``docs/changes/`` with a file outside it staged, on ``git commit -m "COMPLETED
        CR-X-1"``."""
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            (repo / "docs" / "changes").mkdir(parents=True)
            (repo / "notes.txt").write_text("fixture\n", encoding="utf-8")
            env = {**os.environ, **GIT_ISOLATION_ENV}
            for args in (("init", "-q"), ("add", "notes.txt")):
                res = subprocess.run(["git", *args], cwd=repo, env=env, capture_output=True,
                                     text=True, timeout=30)
                self.assertEqual(res.returncode, 0, f"precondition: git {args[0]}: {res.stderr}")
            res = run_hook(CR_COMPLETION_HOOK, {
                "tool_name": "bash", "tool_input": {"command": 'git commit -m "COMPLETED CR-X-1"'},
                "cwd": str(repo)})
        self.assertNotIn("Traceback", res.stderr, res.stderr)
        self.assertEqual(res.returncode, 2, f"the hook did not block: {res.stdout!r} {res.stderr!r}")
        payload = json.loads(res.stdout)
        self.assertEqual(payload.get("decision"), "block", res.stdout)
        return payload["reason"]

    def test_cr_completion_hook_block_reason_names_the_close_out(self):
        reason = self._cr_completion_reason()
        self.assertIn("[CR-X-1]", reason)
        self.assertEqual(cr_completion_reason_findings(reason), [],
                         f"the {CR_COMPLETION_HOOK} reason:\n{reason}")


# ------------------------------------------- the python hook and Step 0.7's import check ----

BOOTSTRAP_SKILL = REPO_ROOT / "skills-src" / "bootstrap" / "SKILL.md"
#: The step's heading, exactly.
INTERPRETER_STEP_HEADING = ("## Step 0.7 — Check the python test interpreter (BOTH roles, only "
                            "where `PROJECT_STACKS` includes `python`)")
#: How a code span or fenced line of the step is recognised as its import check.
_IMPORT_CHECK_RE = re.compile(r"-c\s+[\"']import\b")
#: The interpreters the step resolves to, substituted for ``<interpreter>``: each form a reader
#: types must be allowed by the hook.
RESOLVED_INTERPRETERS = ("$PY_CRUCIBLE_PYTHON", "/home/u/proj/.venv/bin/python", ".venv/bin/python",
                         "python3", "/usr/bin/python3.14")


def _h2_section(text: str, heading: str) -> str:
    """The text under the ``## `` heading containing ``heading``, up to the next ``## ``;
    ``""`` when there is none."""
    lines = text.splitlines()
    start = next((i for i, line in enumerate(lines) if line.startswith("## ") and heading in line),
                 None)
    if start is None:
        return ""
    end = next((i for i in range(start + 1, len(lines)) if lines[i].startswith("## ")), len(lines))
    return "\n".join(lines[start:end])


def _code_texts(text: str) -> list[str]:
    """Each inline code span (it may wrap a line) and each fenced-block line of ``text``."""
    out, inside, prose = [], False, []
    for line in text.splitlines():
        if re.match(r"^\s*(```|~~~)", line):
            inside = not inside
            continue
        (out if inside else prose).append(line.strip() if inside else line)
    spans = [re.sub(r"\s+", " ", s).strip() for s in re.findall(r"`([^`]+)`", "\n".join(prose))]
    return spans + out


def import_check_of(text: str) -> str | None:
    """The import check Step 0.7 of the skill ``text`` shows — its first code span or fenced line
    running ``-c "import …"`` — or ``None``."""
    step = _h2_section(text, INTERPRETER_STEP_HEADING)
    return next((c for c in _code_texts(step) if _IMPORT_CHECK_RE.search(c)), None)


def resolved_forms(command: str) -> list[str]:
    """``command`` as written, then with each of ``RESOLVED_INTERPRETERS`` for ``<interpreter>``."""
    return [command] + [command.replace("<interpreter>", i) for i in RESOLVED_INTERPRETERS]


class PythonHookAllowsTheInterpreterCheckTest(unittest.TestCase):
    """The real ``block-direct-python-test`` allows the bootstrap skill's import check."""

    maxDiff = None

    def test_block_direct_python_test_allows_the_steps_import_check_in_a_python_project(self):
        command = import_check_of(read_text(BOOTSTRAP_SKILL))
        if command is None:
            self.fail(f"{BOOTSTRAP_SKILL} shows no import check under {INTERPRETER_STEP_HEADING!r}")
        tmp = Path(tempfile.mkdtemp(prefix="modelb-interpreter-step-", dir="/tmp"))
        self.addCleanup(shutil.rmtree, tmp, True)
        project = build_tree(tmp / "proj", ["pyproject.toml", "tests/"], git="dir")
        for parent in project.parents:
            self.assertFalse((parent / "pyproject.toml").exists() or (parent / ".git").exists(),
                             f"precondition: nothing above the sandbox is a project ({parent})")

        def verdict(cmd: str) -> tuple[int, str]:
            res = run_hook("block-direct-python-test", {
                "tool_name": "bash", "tool_input": {"command": cmd}, "cwd": str(project)})
            self.assertNotIn("Traceback", res.stderr, res.stderr)
            return res.returncode, res.stdout

        code, out = verdict("python3 -m unittest")
        self.assertEqual((code, json.loads(out).get("decision")), (2, "block"),
                         "control: the sandbox is a python project the hook guards")
        for form in resolved_forms(command):
            with self.subTest(form=form):
                self.assertEqual(verdict(form), (0, ""), f"the hook blocks {form!r}")


# --------------------------------------------------------------- the disk reminder ----

RUST_STACK = "rust-stack"
#: The disk reminder, the command that fires it, and the section it names.
DISK_REMINDER = "post-regression-disk-reminder"
FULL_REGRESSION = "python3 ~/.crucible/clients/rust-crucible.py pre-merge-gate --agent vidushi-x"
DISK_HYGIENE_SECTION = "Disk hygiene"
#: What the reminder no longer names: (what, how it is found).
RETIRED_MEMORY_NAMES = (
    ("docs/memory/", re.compile(r"docs/memory\b")),
    ("a memory template", re.compile(r"(?i)\bmemory[\s-]+templates?\b")),
    ("orchestration memory", re.compile(r"(?i)\borchestration\s+memory\b")),
    ("a memory template's file name",
     re.compile(r"\b(?:arduino|java|rust)-orchestration\.md\b|\boperational-commands\.md\b")),
)


def retired_memory_findings(text: str) -> list[str]:
    """Each retired name ``text`` holds, with the first line it is on."""
    found = []
    for what, pattern in RETIRED_MEMORY_NAMES:
        match = pattern.search(text)
        if match:
            line = text[text.rfind("\n", 0, match.start()) + 1:].split("\n", 1)[0]
            found.append(f"{what}: {line.strip()[:160]!r}")
    return found


class DiskReminderHookTest(unittest.TestCase):
    """The real ``post-regression-disk-reminder`` hook points at the rust-stack skill."""

    def test_the_disk_reminder_names_the_rust_stack_skills_disk_hygiene_section(self):
        result = run_hook(DISK_REMINDER, {"tool_name": "bash", "tool_input": {"command": FULL_REGRESSION}})
        self.assertEqual(result.returncode, 0, f"informational hook; stderr={result.stderr!r}")
        reason = json.loads(result.stdout)["reason"]
        self.assertIn(RUST_STACK, reason, repr(reason))
        self.assertIn(DISK_HYGIENE_SECTION, reason, f"the section, by its title; {reason!r}")
        self.assertEqual(retired_memory_findings(reason), [])

    def test_the_disk_reminder_stays_silent_on_another_command(self):
        result = run_hook(DISK_REMINDER, {"tool_name": "bash", "tool_input": {"command": "echo hello"}})
        self.assertEqual((result.returncode, result.stdout), (0, ""))


# ------------------------------------------- agents on a project scaffolded before ----

GENERATOR_DIR = REPO_ROOT / "generator"
#: The orchestration reference, relative to its stack skill's directory.
ORCHESTRATION_REL = "references/orchestration.md"
DOCS_MEMORY = "docs/memory"


class OlderProjectKeepsDocsMemoryTest(RepoAssetsSandbox):
    """§S3.3/AC7 — a project scaffolded before this CR keeps its ``docs/memory/`` untouched;
    ``modelb-axi agents``, run at its root, renders its stack skills, the orchestration reference
    included."""

    MEMORY_FILES = {
        "INDEX.md": "# Older — project memory index\n\n- [rust-orchestration.md](rust-orchestration.md)\n",
        "rust-orchestration.md": "# Rust Orchestration — this project's own notes\n\nKept as is.\n",
        "notes.md": "A file only this project has.\n",
    }

    def setUp(self):
        super().setUp()
        self.target = self.root / "older"
        self.init_ok(self.target, "rust")
        # The older project: no rendered stack skills yet, and a docs/memory/ of its own.
        shutil.rmtree(self.target / ".agents" / "skills", ignore_errors=True)
        memory = self.target / DOCS_MEMORY
        shutil.rmtree(memory, ignore_errors=True)
        memory.mkdir(parents=True)
        for name, text in self.MEMORY_FILES.items():
            (memory / name).write_text(text, encoding="utf-8")
        self.before = self._memory_snapshot()

    def _memory_snapshot(self) -> dict:
        memory = self.target / DOCS_MEMORY
        return {p.relative_to(memory).as_posix(): p.read_bytes()
                for p in sorted(memory.rglob("*")) if p.is_file()}

    def test_agents_keeps_docs_memory_and_renders_the_stack_skills_with_the_reference(self):
        axi = self.agents_ok(self.target)
        self.assertEqual(self._memory_snapshot(), self.before,
                         "§S3.3/AC7: docs/memory/ is left untouched, byte for byte")
        reference = stack_skill_rel("rust-stack", ORCHESTRATION_REL)
        # MIGRATED at CR-MDB-120 (§S2): .agents/skills/ also holds the rust stack's per-project
        # bundles, so the check is scoped to the declared stack skills' directories.
        declared = stack_skills.load_declaration(GENERATOR_DIR)
        self.assertEqual(
            [p for p in skill_files(self.target) if p.split("/")[2] in declared],
            sorted(stack_skills.render_skills(GENERATOR_DIR, ["rust"])),
            "§S3.3: agents renders the project's stack skills from the installation's sources",
        )
        self.assertIn(reference, skill_files(self.target),
                      "§S3.3/AC7: the orchestration reference is rendered")
        self.assertIn(reference, _listed(axi, "written"),
                      f"§S3.3: the envelope names it written; axi={axi!r}")


# ------------------------------------------------------------- init and an unknown stack ----


class InitRejectsAnUnknownStackTest(unittest.TestCase):
    """``modelb-axi init --stacks <id>`` refuses an id that is no known stack (exit 2, the
    ScaffoldError path), naming the id and listing the supported stacks without it."""

    def setUp(self):
        self._home = tempfile.mkdtemp(prefix="modelb-axi-unknown-stack-home-")
        self._target = tempfile.mkdtemp(prefix="modelb-axi-unknown-stack-target-")
        self._agent_dir = tempfile.mkdtemp(prefix="modelb-axi-unknown-stack-pi-agent-")
        for path in (self._home, self._target, self._agent_dir):
            self.addCleanup(shutil.rmtree, path, True)

    def _run_init(self, stacks_value: str):
        write_install_toml(self._home, harnesses=("pi",))
        env = dict(os.environ)
        existing_pp = env.get("PYTHONPATH", "")
        env["PYTHONPATH"] = str(REPO_ROOT) + (os.pathsep + existing_pp if existing_pp else "")
        # init runs the trust step, so the run pins PI_CODING_AGENT_DIR to a sandbox.
        env[AGENT_DIR_ENV] = self._agent_dir
        cmd = [
            sys.executable, "-m", "modelb_axi", "--yes", "init",
            "--name", "X", "--token", "x", "--acronym", "XX",
            "--mode", "solo", "--repo-shape", "standalone",
            "--stacks", stacks_value, "--owner", "tester",
            "--target", self._target, "--dry-run",
            "--modelb-home", self._home,
        ]
        return subprocess.run(cmd, capture_output=True, text=True, timeout=20, env=env)

    def test_init_stacks_with_an_unknown_id_is_rejected_naming_supported_stacks(self):
        # Rows: the retired IDE overlay's id, and an id that never was a stack.
        for unknown in ("vsc" + "ode", "no-such-stack"):
            with self.subTest(stack=unknown):
                result = self._run_init(unknown)
                self.assertEqual(
                    result.returncode, 2,
                    f"`init --stacks {unknown}` must be REJECTED (exit 2, the ScaffoldError "
                    f"path); got rc={result.returncode} stdout={result.stdout!r} "
                    f"stderr={result.stderr!r}",
                )
                self.assertIn(
                    f"unknown stack id(s): {unknown}", result.stderr,
                    f"the rejection must name the offending stack id; stderr={result.stderr!r}",
                )
                valid_line = next(
                    (ln for ln in result.stderr.splitlines() if "valid stacks:" in ln), "",
                )
                self.assertTrue(
                    valid_line,
                    f"the rejection must name the SUPPORTED stacks (a 'valid stacks:' line); "
                    f"stderr={result.stderr!r}",
                )
                # Only the text AFTER "valid stacks:" is the supported-stacks list.
                valid_list = valid_line.split("valid stacks:", 1)[1]
                self.assertNotIn(unknown, valid_list,
                                 f"the supported-stacks list must not include {unknown!r}")
                for supported in scaffold.KNOWN_STACKS:
                    self.assertIn(supported, valid_list,
                                  f"the supported-stacks list must include {supported!r}: "
                                  f"{valid_list!r}")


if __name__ == "__main__":
    unittest.main()
