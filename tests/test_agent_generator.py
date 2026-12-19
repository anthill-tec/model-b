"""Generator — what ``generator/build.py`` and ``modelb_axi.agents`` / ``stack_skills`` render.

- ``BuildPyIdempotenceS3Test`` — ``build.py --check`` exits 0 on a synced tree and 1 naming the
  drifted file (a generated definition, or the Pi package README rendered from the install
  guide's marked regions), driven on a TEMP COPY of the build inputs so no tracked file is ever
  mutated; ``--list`` names every target once and never a bespoke agent, and ``--list --stacks
  rust`` names exactly the rust role files, the codec and the README.
- ``StackTemplateToolsTest`` — the tools lists of ``generator/stacks/*.toml`` name only Pi tools.
- ``RenderedDefinitionStackSkillsTest`` / ``StackSkillsRenderTest`` /
  ``InitRendersStackSkillsTest`` — each rendered definition's skills line names its stack's
  skill and no undeclared one; ``stack_skills.render_skills`` renders the skills declared for a
  project's stacks; a sandboxed ``init`` renders them and writes no ``docs/memory/``.
- ``GeneratedDefinitionFrontmatterTest`` — the frontmatter Pi's loader parses from each
  definition: tools, keys, VERIFY's write/edit denies, and each render form's role tools.
- ``UnknownIntentDropTest`` — ``build.py`` drops an unknown tool intent with a recorded reason.

Stdlib only. ``build.py`` is driven as a subprocess, as the CR's own mechanics drive it; the
module is imported only to read its declared target paths.
"""

import re
import shutil
import subprocess
import sys
import tempfile
import tomllib
import unittest
from pathlib import Path

from modelb_axi import agents, scaffold, stack_skills
from modelb_axi.agents import PI_TOOL_NAMES, ROLE_DENIED_TOOLS
from tests._helpers import (
    RepoAssetsSandbox,
    load_build_module,
    read_text,
    rendered_definition,
    skill_files,
    stack_skill_rel,
)
from tests._helpers import read_text_lenient as _read
from tests._helpers import split_frontmatter as _split_frontmatter
from tests.test_stack_skills import _listed

REPO_ROOT = Path(__file__).resolve().parent.parent

GENERATOR_DIR = REPO_ROOT / "generator"
TEMPLATES_DIR = GENERATOR_DIR / "templates"
STACKS_DIR = GENERATOR_DIR / "stacks"
BUILD_PY = GENERATOR_DIR / "build.py"
# CR-MDB-014 §S7 retarget contract: build.py's OWN generated-output dir,
# superseding the live AGENTS_DIR as the target for content/drift checks.
GENERATOR_AGENTS_DIR = GENERATOR_DIR / "agents"


# CR-MDB-029 \u00a7S1: the Pi package README build.py renders from the guide's
# marked regions (orchestrator ruling D3) -- repo-root-relative spec paths.
PI_README_REL = Path("pi-package") / "README.md"
PI_README_TARGET = REPO_ROOT / PI_README_REL
INSTALL_GUIDE_REL = Path("docs") / "install-guide.md"

STACKS = ["arduino", "bun", "python", "quarkus"]
ROLES = ["red", "green", "verify", "fix"]

# CR-MDB-024 \u00a7S2: the generator's own stack set widens to five once
# generator/stacks/rust.toml exists and build.py's STACKS tuple names it.
RUST_STACK = "rust"
GENERATED_STACKS = STACKS + [RUST_STACK]


# CR-MDB-024 \u00a7S2: the generator's OWN target census after rust joins it --
# 16 legacy + 4 rust = 20. Used only by the build/list/check/content/bespoke
# gates below (never by the archive or deployed-tree pins).
TARGET_AGENT_NAMES_WITH_RUST = [
    f"{stack}-{role}-agent.md" for stack in GENERATED_STACKS for role in ROLES
]

# The 5 bespoke defs build.py must NEVER touch (electronics x4,
# inbox-analyst). CR-MDB-024 \u00a7S2 (2026-09-16 rust ruling) dropped the 4
# rust names that were bespoke before this CR -- rust is now a generated
# stack. CR-MDB-024 \u00a7S3 (2026-09-22 VS Code ruling) drops the four
# VS Code agent names too -- those definitions were retired outright (an
# IDE is not a stack), not adopted as a generated stack, so they leave the
# bespoke list rather than moving to TARGET_AGENT_NAMES_WITH_RUST.
BESPOKE_AGENT_NAMES = [
    "electronics-bench-test-engineer.md",
    "electronics-board-designer.md",
    "electronics-production-engineer.md",
    "electronics-quality-engineer.md",
    "inbox-analyst.md",
]


class BuildPyIdempotenceS3Test(unittest.TestCase):
    """SS3 -- generator/build.py (stdlib only): --check re-renders to memory
    and diffs against live -- exit 0 clean / exit 1 listing drifted files;
    the 13 bespoke defs are never in the target list."""

    def test_s3_check_flag_exits_zero_when_tree_in_sync(self):
        # build.py must exist before we can even attempt to drive --check --
        # fail cleanly here rather than let subprocess raise FileNotFoundError.
        self.assertTrue(BUILD_PY.is_file(), f"{BUILD_PY} must exist to run --check")
        result = subprocess.run(
            [sys.executable, str(BUILD_PY), "--check"],
            capture_output=True, text=True, timeout=60,
        )
        # POSITIVE/EXACT -- a synced tree (post-SS4 regeneration) must exit 0.
        self.assertEqual(
            result.returncode, 0,
            "generator/build.py --check must exit 0 when the live tree matches "
            f"regeneration (idempotence), got rc={result.returncode}\n"
            f"stdout:\n{result.stdout[:2000]}\nstderr:\n{result.stderr[:2000]}",
        )

    def test_s3_check_flag_exits_one_and_names_the_mutated_file(self):
        """CR-MDB-032 \u00a7S2: the drift is injected into a TEMP COPY of the
        build inputs (generator/, modelb_axi/ and build.py's other declared
        targets/sources) and the COPY's build.py is driven, so no tracked file
        is ever mutated in place -- build.py resolves every path from its own
        location."""
        self.assertTrue(BUILD_PY.is_file(), f"{BUILD_PY} must exist to run --check")

        def append_marker(path: Path) -> None:
            with path.open("a", encoding="utf-8") as fh:
                fh.write("\n<!-- CR-MDB-008 drift-marker (test-injected) -->\n")

        def flip_first_letter(path: Path) -> None:
            # A one-byte drift: the first ASCII letter swapped for another (CR-MDB-029 §S1).
            data = path.read_bytes()
            match = re.search(rb"[A-Za-z]", data)
            if match is None:
                self.fail(f"precondition: {path} holds a letter to drift")
            at = match.start()
            new = b"b" if data[at:at + 1] != b"b" else b"c"
            path.write_bytes(data[:at] + new + data[at + 1:])
            self.assertEqual(len(path.read_bytes()), len(data), "precondition: a one-byte drift")

        # Rows: a generated agent definition, and the Pi package README rendered from the
        # install guide's marked regions -- each named as drifted on its own line.
        rows = (
            (GENERATOR_AGENTS_DIR / "python-red-agent.md", append_marker, "python-red-agent.md"),
            (PI_README_TARGET, flip_first_letter, str(PI_README_REL)),
        )
        for tracked, drift, named in rows:
            with self.subTest(drifted=named):
                self.assertTrue(tracked.is_file(), f"{tracked} must exist to be copied")
                original_bytes = tracked.read_bytes()
                with tempfile.TemporaryDirectory(prefix="mdb-drift-") as tmp:
                    copy_root = Path(tmp)
                    ignore = shutil.ignore_patterns("__pycache__")
                    for rel in ("generator", "modelb_axi"):
                        shutil.copytree(REPO_ROOT / rel, copy_root / rel, ignore=ignore)
                    for rel in (
                        Path("scripts") / "toon.py", INSTALL_GUIDE_REL, PI_README_REL,
                    ):
                        (copy_root / rel).parent.mkdir(parents=True, exist_ok=True)
                        shutil.copy2(REPO_ROOT / rel, copy_root / rel)
                    drift(copy_root / tracked.relative_to(REPO_ROOT))
                    result = subprocess.run(
                        [sys.executable, str(copy_root / "generator" / "build.py"), "--check"],
                        capture_output=True, text=True, timeout=60,
                    )
                # EXACT -- a drifted generated file must be reported as exit 1.
                self.assertEqual(
                    result.returncode, 1,
                    "generator/build.py --check must exit 1 when a generated "
                    f"file has been mutated, got rc={result.returncode}\n"
                    f"stdout:\n{result.stdout[:2000]}\nstderr:\n{result.stderr[:2000]}",
                )
                # POSITIVE -- the mutated file is listed as drifted, on a line of its own.
                drifted = [ln.strip()
                           for ln in result.stdout.split("drifted", 1)[-1].splitlines()]
                self.assertTrue(
                    any(ln == named or ln.endswith("/" + named) for ln in drifted),
                    f"--check output must list the drifted file {named!r}, "
                    f"got:\n{(result.stdout + result.stderr)[:2000]}",
                )
                # NEGATIVE/bound -- the tracked file was never touched.
                self.assertEqual(
                    tracked.read_bytes(), original_bytes,
                    f"{tracked} must be untouched by the drift test",
                )

    def test_s3_build_py_target_list_names_every_generated_file(self):
        """CR-MDB-024 \u00a7S2: renamed from ..._16_small_stack_files (the count is
        no longer 16 once rust joins the generator's own census). MIGRATED at
        CR-MDB-103 (\u00a7S4.3; PRD D6 2026-12-06: no exact lists): was
        test_s3_build_py_target_list_is_exactly_the_20_generated_files; the
        exact set is loosened to presence and absence."""
        self.assertTrue(BUILD_PY.is_file(), f"{BUILD_PY} must exist to run --list")
        result = subprocess.run(
            [sys.executable, str(BUILD_PY), "--list"],
            capture_output=True, text=True, timeout=30,
        )
        self.assertEqual(
            result.returncode, 0,
            f"generator/build.py --list must exit 0, got rc={result.returncode}\n"
            f"stderr:\n{result.stderr[:2000]}",
        )
        listed_paths = [
            Path(line.strip())
            for line in result.stdout.splitlines()
            if line.strip()
        ]
        # CR-MDB-024 \u00a7S2 AMENDMENT -- superseded pin: build.py's own target
        # census widens from 16 to 20 once rust joins it as a fifth stack.
        # The pre-024 form compared against TARGET_AGENT_NAMES (16); the
        # amended form compares against TARGET_AGENT_NAMES_WITH_RUST (20),
        # still named from build.py's own constants for the codec half, so a
        # 21st stray target, a missing target, a relocated target and a
        # renamed directory all still fail here.
        build_module = load_build_module("_cr_mdb_022_c2_build")
        # CR-MDB-029 \u00a7S1 MIGRATION (orchestrator ruling D3/D6, 2026-09-24):
        # the Pi package README, rendered from the install guide's marked
        # regions, is a target of every invocation like the codec, so --list
        # also prints pi-package/README.md (spec path, not a build.py name).
        # MIGRATED at CR-MDB-103 (§S2.4, §S4.3): an unfiltered --list also
        # names generator/agents/general-purpose.md (20 phase files + 1).
        expected_paths = {
            GENERATOR_AGENTS_DIR / name for name in TARGET_AGENT_NAMES_WITH_RUST
        } | {build_module.CODEC_TARGET, PI_README_TARGET,
             GENERATOR_AGENTS_DIR / "general-purpose.md"}
        # MIGRATED at CR-MDB-103 (§S4.3): the exact set equality and the
        # written count are loosened to presence and absence (PRD D6).
        # POSITIVE -- every phase agent for the stacks, general-purpose.md,
        # the codec and the Pi package README are listed.
        missing = expected_paths - set(listed_paths)
        self.assertEqual(
            missing, set(),
            f"--list must report every generated file; missing "
            f"{sorted(str(p) for p in missing)}, got "
            f"{sorted(str(p) for p in listed_paths)}",
        )
        # NEGATIVE -- no agent definition beyond the expected ones is listed.
        stray = {p for p in listed_paths
                 if p.parent == GENERATOR_AGENTS_DIR and p not in expected_paths}
        self.assertEqual(
            stray, set(),
            f"--list must name no unexpected agent definition, found "
            f"{sorted(str(p) for p in stray)}",
        )
        # bound -- each target is listed once (no duplicated line).
        self.assertEqual(
            len(listed_paths), len(set(listed_paths)),
            f"--list must report each target once, got {listed_paths}",
        )
        # NEGATIVE -- zero bespoke names present in the target list.
        listed_names = {p.name for p in listed_paths}
        bespoke_overlap = listed_names & set(BESPOKE_AGENT_NAMES)
        self.assertEqual(
            bespoke_overlap, set(),
            f"--list must never include a bespoke agent name, found: {bespoke_overlap}",
        )
        # The Pi package README target, printed exactly once (CR-MDB-029 §S1).
        self.assertEqual(listed_paths.count(PI_README_TARGET), 1, listed_paths)
        # Row: restricted to the rust stack, the list is exactly the four rust role files
        # plus the codec and the Pi package README, printed on every invocation.
        with self.subTest(stacks="rust"):
            result = subprocess.run(
                [sys.executable, str(BUILD_PY), "--list", "--stacks", "rust"],
                capture_output=True, text=True, timeout=30,
            )
            self.assertEqual(result.returncode, 0,
                             f"--list --stacks rust must exit 0, got rc={result.returncode}\n"
                             f"stderr:\n{result.stderr[:2000]}")
            rust_listed = {Path(ln.strip()) for ln in result.stdout.splitlines() if ln.strip()}
            self.assertEqual(
                rust_listed,
                {GENERATOR_AGENTS_DIR / f"rust-{role}-agent.md" for role in ROLES}
                | {build_module.CODEC_TARGET, PI_README_TARGET},
            )


# ------------------------------------------------- what the generator renders from --------


def _pi_tool_violations(stack_tomls):
    """Every [roles.*].tools entry (and every role deny) that is not a PI_TOOL_NAMES key."""
    out = []
    for name, text in sorted(stack_tomls.items()):
        params = tomllib.loads(text)
        for role, table in sorted(params.get("roles", {}).items()):
            for tool in list(table.get("tools", [])) + list(ROLE_DENIED_TOOLS.get(role, ())):
                if tool not in PI_TOOL_NAMES:
                    out.append(f"{name} [roles.{role}]: '{tool}' is not a PI_TOOL_NAMES key")
    return out


class StackTemplateToolsTest(unittest.TestCase):
    """The tools lists of ``generator/stacks/*.toml`` (rendered into the definitions Pi reads) and
    every role's denied tools name only Pi tools."""

    def test_every_stack_template_pi_tool_is_a_pi_tool_name(self):
        tomls = {p.name: p.read_text(encoding="utf-8") for p in sorted(STACKS_DIR.glob("*.toml"))}
        self.assertTrue(tomls, "precondition: generator/stacks/ holds the stack templates")
        self.assertTrue(any(tomllib.loads(t).get("roles") for t in tomls.values()),
                        "precondition: the templates carry [roles.*] tables")
        self.assertEqual(_pi_tool_violations(tomls), [])


# The stack skills (generator/stack-skills.toml) and the definitions that load them.
STACK_SKILLS_DIR = GENERATOR_DIR / "skills"
RUST_STACK_SKILL = "rust-stack"
JAVA_STACK_SKILL = "java-stack"
ARDUINO_STACK_SKILL = "arduino-stack"
SCOPE_PROBING_SKILL = "scope-probing"
#: The declaration: each stack skill and the stacks it is rendered for.
EXPECTED_DECLARATION = {
    RUST_STACK_SKILL: ["rust"],
    JAVA_STACK_SKILL: ["quarkus", "java"],
    ARDUINO_STACK_SKILL: ["arduino"],
    SCOPE_PROBING_SKILL: ["python", "bun", "rust", "quarkus", "java"],
}
SKILL_REL = "SKILL.md"
ORCHESTRATION_REL = "references/orchestration.md"
JAVA_REFERENCE_RELS = (
    "references/coding-standards.md",
    "references/testing-practices.md",
    "references/modern-syntax.md",
    "references/maven.md",
    "references/quarkus-patterns.md",
)
#: Each stack skill's source files, relative to its directory.
STACK_SKILL_SOURCES = {
    RUST_STACK_SKILL: (SKILL_REL, "references/e2e-docker-nextest.md", ORCHESTRATION_REL),
    JAVA_STACK_SKILL: (SKILL_REL,) + JAVA_REFERENCE_RELS + (ORCHESTRATION_REL,),
    ARDUINO_STACK_SKILL: (SKILL_REL, ORCHESTRATION_REL),
    SCOPE_PROBING_SKILL: (SKILL_REL,),
}
#: Where ``init`` renders each skill.
RENDERED_STACK_SKILLS = {
    name: {f".agents/skills/{name}/{rel}" for rel in rels}
    for name, rels in STACK_SKILL_SOURCES.items()
}
#: The generated stacks whose definitions are rendered.
DEFINITION_STACKS = ("arduino", "bun", "python", "quarkus", "rust")
#: The stack skill every role of a stack lists.
DEFINITION_SKILL = {"rust": RUST_STACK_SKILL, "quarkus": JAVA_STACK_SKILL}
#: The stack skill a stack renders that its definitions do not load.
NOT_LOADED_SKILL = {"arduino": ARDUINO_STACK_SKILL}


def _skills_line(text: str) -> str | None:
    return next((ln for ln in text.splitlines() if agents.SKILLS_LINE_PREFIX in ln), None)


def _definition_texts(stack: str) -> dict:
    """``{where: text}`` for each role of ``stack``: its render and its generator/agents file."""
    texts = {}
    for role in ROLES:
        texts[f"render {stack}-{role}"] = rendered_definition(stack, role)
        texts[f"generator/agents/{stack}-{role}-agent.md"] = read_text(
            GENERATOR_AGENTS_DIR / f"{stack}-{role}-agent.md")
    return texts


class RenderedDefinitionStackSkillsTest(unittest.TestCase):
    """Each rendered definition's skills line — the skills Pi loads for it — names its stack's
    skill, and no definition names a stack skill not declared for its stack."""

    def test_each_rendered_definition_skills_line_names_its_stacks_skill_only(self):
        failures = []
        for stack in DEFINITION_STACKS:
            for where, text in _definition_texts(stack).items():
                line = _skills_line(text)
                skill = DEFINITION_SKILL.get(stack)
                if skill is not None and (line is None or skill not in line):
                    failures.append(f"{where}: does not name {skill}: {line!r}")
                absent = NOT_LOADED_SKILL.get(stack)
                if absent is not None and line is not None and re.search(
                        rf"(?<![\w-]){re.escape(absent)}(?![\w-])", line):
                    failures.append(f"{where}: names {absent}: {line!r}")
        self.assertEqual(
            failures,
            [],
            "each skills line names its stack's skill, e.g. "
            "'Load these skills first: crucible, rust-stack.', and no arduino role lists "
            "arduino-stack",
        )

    def test_no_definition_names_a_stack_skill_not_declared_for_its_stack(self):
        declared = stack_skills.load_declaration(GENERATOR_DIR)
        self.assertEqual(
            set(declared), set(EXPECTED_DECLARATION), "precondition: the declared skills"
        )
        found = sorted(
            f"{where}: {name}"
            for stack in DEFINITION_STACKS
            for where, text in _definition_texts(stack).items()
            for name, stacks in declared.items()
            if stack not in stacks and name in text
        )
        self.assertEqual(
            found, [], "no definition names a stack skill not declared for its stack"
        )


class StackSkillsRenderTest(unittest.TestCase):
    """``stack_skills.render_skills`` renders the skills declared for a project's stacks, each
    once, and only those."""

    def test_a_render_writes_each_stacks_declared_skills_and_for_any_other_stack_nothing(self):
        projects = [[stack] for stack in DEFINITION_STACKS + ("java",)] + [
            ["python", "bun"],
            ["rust", "quarkus", "java"],
            ["arduino", "python"],
        ]
        for project in projects:
            expected = set().union(
                *(
                    RENDERED_STACK_SKILLS[n]
                    for n, stacks in EXPECTED_DECLARATION.items()
                    if set(project) & set(stacks)
                )
            )
            with self.subTest(stacks=project):
                rendered = list(stack_skills.render_skills(GENERATOR_DIR, project))
                self.assertEqual(
                    sorted(rendered),
                    sorted(expected),
                    "a project renders the skills declared for its stacks, each once, "
                    "and only those",
                )


class InitRendersStackSkillsTest(RepoAssetsSandbox):
    """``init --stacks <stack>`` (sandboxed, Pi harness, the repository's own assets) renders the
    stack skills declared for the stack — arduino-stack with its orchestration reference,
    java-stack with its five references and its orchestration reference — and, for every stack,
    writes no ``docs/memory/`` and names none in its envelope."""

    #: The stack skill whose files each row checks, and exactly those files.
    STACK_SKILL_ROWS = {
        "arduino": (ARDUINO_STACK_SKILL, RENDERED_STACK_SKILLS[ARDUINO_STACK_SKILL]),
        "quarkus": (JAVA_STACK_SKILL, RENDERED_STACK_SKILLS[JAVA_STACK_SKILL]),
        "java": (JAVA_STACK_SKILL, RENDERED_STACK_SKILLS[JAVA_STACK_SKILL]),
    }
    DOCS_MEMORY = "docs/memory"

    def test_init_for_each_stack_renders_its_stack_skill_and_writes_no_docs_memory(self):
        self.assertEqual(set(self.STACK_SKILL_ROWS) - set(scaffold.KNOWN_STACKS), set(),
                         "precondition: every row is a known stack")
        for stack in scaffold.KNOWN_STACKS:
            with self.subTest(stack=stack):
                target = self.root / f"proj-{stack}"
                axi = self.init_ok(target, stack)
                if stack in self.STACK_SKILL_ROWS:
                    skill, expected = self.STACK_SKILL_ROWS[stack]
                    prefix = stack_skill_rel(skill, "")
                    self.assertEqual(
                        [p for p in skill_files(target) if p.startswith(prefix)],
                        sorted(expected),
                        f"init --stacks {stack} renders .agents/skills/{skill}/ and its files",
                    )
                self.assertFalse((target / self.DOCS_MEMORY).exists(),
                                 f"init --stacks {stack} writes no docs/memory/")
                for key in ("planned", "emitted"):
                    listed = _listed(axi, key)
                    self.assertTrue(listed, f"precondition: the envelope's {key} list; axi={axi!r}")
                    self.assertEqual([rel for rel in listed if rel.startswith(self.DOCS_MEMORY)],
                                     [], f"{key} names no docs/memory/ file")


# ------------------------------------------- the frontmatter Pi reads from each definition ----

#: The frontmatter keys a definition may carry (CR-MDB-025 §S3 AC1).
ALLOWED_FRONTMATTER_KEYS = {"name", "description", "tools", "thinking", "permission", "model"}
#: VERIFY's permission block denies these, beside its tools line that never admits them (§S4 AC2).
VERIFY_DENIED_TOOLS = ("write", "edit")
#: The emitted tool sets, in the stack files' TOML order (CR-MDB-092 §S4).
WRITE_CAPABLE_TOOLS = (
    "read", "write", "edit", "grep", "find", "ls",
    "ctx_shell", "ctx_read", "ctx_grep", "ctx_glob", "ctx_find", "ctx_ls",
    "ctx_patch", "ctx_edit", "ctx_search", "ctx_tree", "ctx_callgraph",
)
READ_ONLY_TOOLS = (
    "read", "grep", "find", "ls",
    "ctx_shell", "ctx_read", "ctx_grep", "ctx_glob", "ctx_find", "ctx_ls",
    "ctx_search", "ctx_tree", "ctx_callgraph", "ctx_graph", "ctx_explore",
)
#: CR-MDB-092 §S8.2: the names every role ("*") expects and bars; VERIFY adds its own.
ROLE_EXPECTED_TOOLS = {"*": ("ctx_callgraph",), "verify": ("ctx_graph", "ctx_explore")}
ROLE_BARRED_TOOLS = {
    "*": ("ctx_delta", "ctx_compose", "ctx_call", "process"),
    "verify": ("write", "edit", "ctx_patch", "ctx_edit"),
}


def role_tool_findings(role: str, tools) -> list[str]:
    """One finding per expected name missing from ``tools`` and per barred name present in it,
    for ``role`` (every role's names, then VERIFY's)."""
    expected = ROLE_EXPECTED_TOOLS["*"] + ROLE_EXPECTED_TOOLS.get(role, ())
    barred = ROLE_BARRED_TOOLS["*"] + ROLE_BARRED_TOOLS.get(role, ())
    present = set(tools)
    return ([f"{role}: missing {name}" for name in expected if name not in present]
            + [f"{role}: barred {name}" for name in barred if name in present])


def _frontmatter_top_keys(frontmatter: str) -> list:
    """Top-level frontmatter keys only (lines not starting with whitespace)."""
    keys = []
    for ln in frontmatter.splitlines():
        if not ln or ln[0].isspace():
            continue
        m = re.match(r"^([A-Za-z_]+):", ln)
        if m:
            keys.append(m.group(1))
    return keys


def _tools_value(frontmatter: str):
    for ln in frontmatter.splitlines():
        if ln.strip().startswith("tools:"):
            return ln.split(":", 1)[1].strip()
    return None


def _permission_dict(frontmatter: str) -> dict:
    """The ``permission:`` block as {tool: status}, read from its indented child lines only;
    ``{}`` when there is no top-level ``permission:`` key."""
    result: dict = {}
    in_block = False
    for ln in frontmatter.splitlines():
        if not in_block:
            if ln == "permission:":
                in_block = True
            continue
        if ln[:1] in (" ", "\t"):
            stripped = ln.strip()
            if stripped:
                key, _, value = stripped.partition(":")
                result[key.strip()] = value.strip()
            continue
        break
    return result


def _role_of(agent_filename: str) -> str:
    stem = agent_filename[: -len("-agent.md")]
    return stem.rsplit("-", 1)[-1]


class GeneratedDefinitionFrontmatterTest(unittest.TestCase):
    """The frontmatter Pi's loader parses from each generated definition: a lowercase ``tools:``
    list holding ``ctx_shell``, only the allowed keys, and a ``permission:`` block in which
    VERIFY — and only VERIFY — denies ``write`` and ``edit``; each render form carries its
    role's tools."""

    maxDiff = None

    def test_each_generated_definition_carries_the_frontmatter_pi_reads(self):
        files = sorted(GENERATOR_AGENTS_DIR.glob("*-agent.md"))
        self.assertNotEqual(files, [], f"precondition: {GENERATOR_AGENTS_DIR} holds definitions")
        verify_stacks = {p.name.split("-", 1)[0] for p in files if _role_of(p.name) == "verify"}
        self.assertEqual(verify_stacks, set(GENERATED_STACKS),
                         "precondition: one VERIFY definition per generated stack")
        for path in files:
            role = _role_of(path.name)
            frontmatter, _ = _split_frontmatter(_read(path))
            with self.subTest(definition=path.name):
                tools_value = _tools_value(frontmatter)
                self.assertIsNotNone(tools_value, "frontmatter has no 'tools:' key")
                names = [n.strip() for n in (tools_value or "").split(",") if n.strip()]
                self.assertIn("ctx_shell", names, "tools: must contain 'ctx_shell'")
                self.assertEqual([n for n in names if n[:1].isupper()], [],
                                 "tools: must contain no capitalised name")
                self.assertEqual(set(_frontmatter_top_keys(frontmatter)) - ALLOWED_FRONTMATTER_KEYS,
                                 set(), "frontmatter carries a disallowed key")
                permission = _permission_dict(frontmatter)
                if role == "verify":
                    self.assertEqual({t: permission.get(t) for t in VERIFY_DENIED_TOOLS},
                                     {t: "deny" for t in VERIFY_DENIED_TOOLS},
                                     "VERIFY states write: deny and edit: deny (§S4 AC2)")
                else:
                    self.assertEqual([t for t in VERIFY_DENIED_TOOLS
                                      if permission.get(t) == "deny"], [],
                                     "a non-VERIFY definition denies neither write nor edit")

    def test_each_render_form_carries_its_roles_tools(self):
        # Rows: the lean-ctx form carries its role's tools in TOML order; the built-in form
        # carries no ctx_ tool (CR-MDB-045 §S8, CR-MDB-092 §S4).
        for lean_ctx in (True, False):
            rendered = agents.render_definitions(
                list(GENERATED_STACKS), ["pi"], TEMPLATES_DIR, STACKS_DIR, lean_ctx=lean_ctx)
            self.assertEqual(len(rendered), len(GENERATED_STACKS) * len(ROLES), sorted(rendered))
            for rel, text in sorted(rendered.items()):
                role = _role_of(Path(rel).name)
                frontmatter, _ = _split_frontmatter(text)
                tools = [t.strip() for t in (_tools_value(frontmatter) or "").split(",")
                         if t.strip()]
                with self.subTest(lean_ctx=lean_ctx, definition=rel):
                    if lean_ctx:
                        expected = READ_ONLY_TOOLS if role == "verify" else WRITE_CAPABLE_TOOLS
                        self.assertEqual(tools, list(expected))
                        self.assertEqual(role_tool_findings(role, tools), [])
                    else:
                        self.assertNotEqual(tools, [], "the built-in form lists its tools")
                        self.assertEqual([t for t in tools if t.startswith("ctx_")], [])


class UnknownIntentDropTest(unittest.TestCase):
    """An unknown tool intent is dropped with a recorded reason (CR-MDB-025 §S2 AC1). Drives
    the REAL ``generator/build.py`` against an isolated fixture copy of the repo whose
    python.toml carries a ``[roles.red]`` table (tools/thinking/skills/model) with one unknown
    tool intent beside every valid one; this also proves the model/skills wiring end to end
    (§S3)."""

    def setUp(self):
        build_module = load_build_module("_cr_mdb_025_c1_build")
        origin_root = build_module.REPO_ROOT
        codec_source_rel = build_module.CODEC_SOURCE.relative_to(origin_root)
        codec_target_rel = build_module.CODEC_TARGET.relative_to(origin_root)
        agents_rel = build_module.AGENTS_DIR.relative_to(origin_root)
        modelb_axi_pkg_rel = codec_source_rel.parent

        self._tmp_repo_root = Path(tempfile.mkdtemp(prefix="cr-mdb-025-s2-repo-"))
        self.addCleanup(shutil.rmtree, self._tmp_repo_root, True)
        tmp_generator_dir = self._tmp_repo_root / "generator"
        tmp_generator_dir.mkdir()
        shutil.copytree(TEMPLATES_DIR, tmp_generator_dir / "templates")
        shutil.copytree(STACKS_DIR, tmp_generator_dir / "stacks")
        shutil.copy(BUILD_PY, tmp_generator_dir / "build.py")
        # build.py's cross-package import must resolve inside the isolated copy too.
        shutil.copytree(
            origin_root / modelb_axi_pkg_rel,
            self._tmp_repo_root / modelb_axi_pkg_rel,
            ignore=shutil.ignore_patterns("__pycache__"),
        )
        (self._tmp_repo_root / codec_target_rel).parent.mkdir(parents=True, exist_ok=True)
        # A build renders pi-package/README.md from docs/install-guide.md.
        (self._tmp_repo_root / "docs").mkdir(parents=True, exist_ok=True)
        shutil.copy(REPO_ROOT / INSTALL_GUIDE_REL, self._tmp_repo_root / INSTALL_GUIDE_REL)
        (self._tmp_repo_root / "pi-package").mkdir(parents=True, exist_ok=True)

        fixture_toml = tmp_generator_dir / "stacks" / "python.toml"
        original_text = fixture_toml.read_text(encoding="utf-8")
        match = re.search(r"\n\[roles\.red\]\n.*?(?=\n\[|\Z)", original_text, re.S)
        if match is None:
            self.fail("fixture setup: python.toml must carry a [roles.red] table to replace")
        valid_tools_csv = ", ".join(f'"{t}"' for t in WRITE_CAPABLE_TOOLS)
        roles_block = (
            "\n[roles.red]\n"
            f"tools = [{valid_tools_csv}, \"NotARealToolXYZ\"]\n"
            "thinking = \"high\"\n"
            "skills = [\"reviewer-coverage\"]\n"
            "model = \"cr-mdb-025-fixture-model\"\n"
        )
        fixture_toml.write_text(
            original_text[: match.start()] + roles_block + original_text[match.end():],
            encoding="utf-8")
        with fixture_toml.open("rb") as fh:
            tomllib.load(fh)  # the fixture itself is still valid TOML
        self._tmp_build_py = tmp_generator_dir / "build.py"
        self._tmp_agents_dir = self._tmp_repo_root / agents_rel

    def test_unknown_tool_intent_dropped_valid_ones_and_model_skill_survive(self):
        result = subprocess.run(
            [sys.executable, str(self._tmp_build_py), "build", "--stacks", "python", "--roles", "red"],
            capture_output=True, text=True, timeout=60,
        )
        # POSITIVE -- an unknown tool intent is DROPPED, never fails the whole build.
        self.assertEqual(
            result.returncode, 0,
            f"an unknown tool intent must be dropped, not fail the whole build, got "
            f"rc={result.returncode}\nstdout:\n{result.stdout[:2000]}\nstderr:\n{result.stderr[:2000]}",
        )
        rendered_path = self._tmp_agents_dir / "python-red-agent.md"
        self.assertTrue(rendered_path.is_file(), f"{rendered_path} must be written by the build")
        frontmatter, body = _split_frontmatter(rendered_path.read_text(encoding="utf-8"))
        tools_value = _tools_value(frontmatter)
        self.assertIsNotNone(tools_value, "rendered frontmatter must carry a tools: key")
        tool_names = [n.strip() for n in (tools_value or "").split(",") if n.strip()]
        # NEGATIVE/EXACT -- the unknown intent is never passed through or renamed.
        self.assertNotIn("NotARealToolXYZ", tool_names,
                         f"unknown tool intent must be dropped, got: {tool_names}")
        # POSITIVE/EXACT -- every valid intent survives translation untouched.
        self.assertEqual(set(tool_names), set(WRITE_CAPABLE_TOOLS),
                         f"every valid intent must translate through, got {sorted(tool_names)}")
        # POSITIVE -- the drop is RECORDED with a reason naming what was dropped.
        self.assertIn(
            "NotARealToolXYZ", result.stdout + result.stderr,
            f"dropping an unknown tool intent must record a reason naming it:\n"
            f"stdout:\n{result.stdout[:2000]}\nstderr:\n{result.stderr[:2000]}",
        )
        # The model/skills wiring, through this same real CLI run (§S3).
        self.assertIn("model: cr-mdb-025-fixture-model", frontmatter,
                      "a role-level model set in [roles.<role>] is emitted verbatim")
        self.assertIn("thinking: high", frontmatter)
        self.assertIn("Load these skills first:", body,
                      "a role with skills carries the 'Load these skills first:' body line")
        self.assertIn("reviewer-coverage", body)


if __name__ == "__main__":
    unittest.main()
