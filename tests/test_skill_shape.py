"""Skill shape — the skills and agent definitions Model B ships load in Pi.

- ``FrontmatterTreeTest`` — the agents ``modelb-axi agents`` renders into a project (a temporary
  directory) carry frontmatter that passes the stdlib rule ``frontmatter_violations``: ``name``
  and ``description`` one top-level line each, a one-line plain scalar YAML can read only as one
  string, a ``description`` of at most 1024 UTF-16 code units (the unit Pi counts), each value
  followed by a top-level key or the closing ``---``, which must be exactly ``---``. No stack skill
  under ``generator/skills/`` shares a name with a ``skills-src/`` bundle (it would shadow it).
- ``PiSkillLoaderOracleTest`` — Pi's own exported API (``dist/index.js``), run by ``node`` in a
  child process whose ``HOME`` and ``PI_CODING_AGENT_DIR`` are temp dirs that must stay empty:
  ``loadSkillsFromDir`` over ``skills-src/``, ``generator/skills/`` and a rendered
  ``.agents/skills/`` reports no diagnostics and one skill per directory, named as it; and
  ``parseFrontmatter`` reads every generated agent to string ``name`` and ``description``.
  ``_require_pi_api`` SKIPS naming the gap when ``node``, ``pi``, Pi's package root or
  ``dist/index.js`` is absent; ``_run_pi_oracle`` FAILS naming the export when ``dist/index.js``
  lacks ``loadSkillsFromDir`` or ``parseFrontmatter``.

The package-root finder is ``_find_pi_package_root`` from ``tests/_helpers.py``.

Stdlib only.
"""

import json
import os
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from modelb_axi import stack_skills
from tests import _helpers
from tests._helpers import _find_pi_package_root

REPO_ROOT = Path(__file__).resolve().parent.parent
SKILLS_SRC = REPO_ROOT / "skills-src"
GENERATOR_AGENTS = REPO_ROOT / "generator" / "agents"
#: CR-MDB-085 §S6.1: the stack skills' sources, and the generator dir their render reads.
GENERATOR_DIR = REPO_ROOT / "generator"
GENERATOR_SKILLS = GENERATOR_DIR / "skills"
#: CR-MDB-085 §S1.3: where a project's stack skills render.
RENDERED_SKILLS_RELDIR = Path(".agents") / "skills"
#: CR-MDB-086 AC8: the stack skills under generator/skills/, and the stacks whose render writes
#: them all (rust: rust-stack; quarkus: java-stack). MIGRATED (CR-MDB-060 §S1.2/AC7):
#: arduino-stack joins them, rendered for arduino.
#: MIGRATED at CR-MDB-119 (§S2/AC6): scope-probing joins them, rendered for rust and quarkus
#: (and python, bun and java) — so RENDERED_STACKS still writes them all.
STACK_SKILLS = ["arduino-stack", "java-stack", "rust-stack", "scope-probing"]
RENDERED_STACKS = ["arduino", "rust", "quarkus"]
# MIGRATED at CR-MDB-094 (§S6): PI_AGENTS dropped — the project agents are rendered with
# _helpers.rendered_project_agents, never read from Model B's own .pi/agents.
#: Model B's own project stack, the stack its project agents are rendered for.
PROJECT_STACKS = ["python"]

# ------------------------------------------------------------------ §S3.1 the stdlib rule ----

#: Pi's ``MAX_DESCRIPTION_LENGTH``, counted as JavaScript ``length`` (UTF-16 code units).
MAX_DESCRIPTION_UTF16 = 1024
#: Pi's ``MAX_NAME_LENGTH``.
MAX_NAME_LENGTH = 64
#: A plain scalar must not start with one of these (YAML's indicator characters).
YAML_INDICATORS = frozenset("-?:,[]{}#&*!|>'\"%@`")
#: The indicators that open a quoted or a block scalar: refused with a "reword it" message.
QUOTED_OR_BLOCK = frozenset("'\"|>")
NAME_CHARS_RE = re.compile(r"[a-z0-9-]+")
TOP_LEVEL_KEY_RE = re.compile(r"[A-Za-z_][A-Za-z0-9_-]*:(?: |$)")
#: YAML core-schema null, boolean, integer and float forms, each with an optional sign;
#: matched against the WHOLE value, case-insensitively.
CORE_SCHEMA_SCALAR_RE = re.compile(
    r"[-+]?(?:null|~|true|false"
    r"|[0-9]+|0x[0-9a-f]+|0o[0-7]+"
    r"|(?:\.[0-9]+|[0-9]+(?:\.[0-9]*)?)(?:e[-+]?[0-9]+)?"
    r"|\.inf|\.nan)",
    re.IGNORECASE,
)


def utf16_length(text: str) -> int:
    """The length Pi measures: UTF-16 code units, so a non-BMP character counts twice."""
    return len(text.encode("utf-16-le")) // 2


def _is_control(char: str) -> bool:
    return ord(char) < 0x20 or ord(char) == 0x7F


def _value_violations(key: str, raw: str, following: str,
                      after_comment: bool = False) -> tuple[list, str]:
    """``(problems, value)`` for one ``key:`` line whose text after the colon is ``raw`` and
    whose next non-comment frontmatter line is ``following``; ``after_comment`` says one or more
    comment lines came between them."""
    problems = []
    if raw and not raw.startswith(" "):
        problems.append(f"{key}: `{key}:` must be followed by a space")
    value = raw.strip(" ")
    if not value:
        problems.append(f"{key} is empty")
    if "\t" in value:
        problems.append(f"{key} contains a tab")
    others = sorted({f"U+{ord(c):04X}" for c in value if _is_control(c) and c != "\t"})
    if others:
        problems.append(f"{key} contains the control character(s) {', '.join(others)}")
    if value and value[0] in QUOTED_OR_BLOCK:
        problems.append(f"{key} is a quoted or block scalar ({value[0]!r}) — reword it as a "
                        "one-line plain scalar")
    elif value and value[0] in YAML_INDICATORS:
        problems.append(f"{key} starts with the YAML indicator {value[0]!r} — reword it")
    if ": " in value:
        problems.append(f"{key} contains `: ` (YAML reads a mapping) — reword it")
    if " #" in value:
        problems.append(f"{key} contains ` #` (YAML reads a comment) — reword it")
    if value.endswith(":"):
        problems.append(f"{key} ends with `:` — reword it")
    if value and CORE_SCHEMA_SCALAR_RE.fullmatch(value):
        problems.append(f"{key} {value!r} reads as a YAML null, boolean or number — reword it")
    if after_comment and not (following == "---" or TOP_LEVEL_KEY_RE.match(following)):
        problems.append(f"{key} is followed by a comment line and then {following!r}, not a "
                        "top-level key or the closing `---`: Pi's YAML refuses a line after a "
                        "comment line that is not a top-level key (All mapping items must start "
                        "at the same column)")
    elif not (following == "---" or TOP_LEVEL_KEY_RE.match(following)):
        problems.append(f"{key} is followed by {following!r}, not a top-level key, a comment or "
                        "the closing `---`: an indented continuation line folds into the value")
    return problems, value


def _name_violations(name: str, skill_dir: str) -> list:
    """Pi's name rules, plus: a skill's ``name`` equals its directory."""
    problems = []
    if len(name) > MAX_NAME_LENGTH:
        problems.append(f"name is {len(name)} characters (Pi's limit is {MAX_NAME_LENGTH})")
    if not NAME_CHARS_RE.fullmatch(name):
        problems.append(f"name {name!r} does not match ^[a-z0-9-]+$")
    if name.startswith("-") or name.endswith("-"):
        problems.append(f"name {name!r} starts or ends with `-`")
    if "--" in name:
        problems.append(f"name {name!r} contains `--`")
    if name != skill_dir:
        problems.append(f"name {name!r} does not equal its directory {skill_dir!r}")
    return problems


def frontmatter_violations(text: str, skill_dir: str | None = None) -> list:
    """Every §S3.1 problem in ``text``'s frontmatter; empty when it is clean. ``skill_dir`` is
    the bundle directory's name for a ``SKILL.md`` (its ``name`` rules apply), ``None`` for an
    agent file."""
    lines = text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    if lines[0] != "---":
        return ["frontmatter: the file does not open with a `---` line"]
    # Pi ends the frontmatter at the first `\n---`, a prefix match: the first later line that
    # starts with `---` closes it, whatever follows the dashes on that line.
    close = next((i for i, line in enumerate(lines[1:], 1) if line.startswith("---")), None)
    if close is None:
        return ["frontmatter: no closing `---` line"]
    problems, values = [], {}
    if lines[close] != "---":
        problems.append(f"frontmatter: line {close + 1} {lines[close]!r} starts with `---`, so Pi "
                        "ends the frontmatter there — the closing line must be exactly `---`")
    block = lines[1:close]
    for key in ("name", "description"):
        hits = [i for i, line in enumerate(block) if line.startswith(f"{key}:")]
        if len(hits) != 1:
            problems.append(f"frontmatter: {len(hits)} top-level `{key}:` lines (want exactly 1)")
            continue
        index = hits[0]
        rest = block[index + 1:] + ["---"]
        skipped = next(i for i, line in enumerate(rest) if not line.startswith("#"))
        found, values[key] = _value_violations(key, block[index][len(key) + 1:], rest[skipped],
                                               after_comment=skipped > 0)
        problems += found
    description = values.get("description", "")
    if utf16_length(description) > MAX_DESCRIPTION_UTF16:
        problems.append(f"description is {utf16_length(description)} UTF-16 code units "
                        f"(Pi's limit is {MAX_DESCRIPTION_UTF16})")
    if skill_dir is not None and "name" in values:
        problems += _name_violations(values["name"], skill_dir)
    return problems


def _skill_files() -> list:
    return sorted(SKILLS_SRC.glob("*/SKILL.md"))


def _stack_skill_files() -> list:
    """CR-MDB-085 §S6.1: every stack skill source's ``SKILL.md``."""
    return sorted(GENERATOR_SKILLS.glob("*/SKILL.md"))


def _render_stack_skills(project: Path) -> list:
    """CR-MDB-085 §S1.3: the stack skills a project of :data:`RENDERED_STACKS` renders, written
    under ``project`` from ``stack_skills``' in-memory render; the rendered ``SKILL.md`` paths,
    sorted. MIGRATED (CR-MDB-086 §S6.1; was ``_render_rust_stack_skills``): java-stack beside
    rust-stack."""
    for rel, text in stack_skills.render_skills(GENERATOR_DIR, RENDERED_STACKS).items():
        path = project / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return sorted((project / RENDERED_SKILLS_RELDIR).glob("*/SKILL.md"))


def _agent_files() -> list:
    # MIGRATED at CR-MDB-094 (§S6): generator/agents/ only (was + .pi/agents, a render of it).
    return sorted(GENERATOR_AGENTS.glob("*.md"))


class FrontmatterTreeTest(unittest.TestCase):
    """§S3.1 — the rule passes on every file of §S3's set."""

    maxDiff = None

    def test_no_stack_skill_shares_a_name_with_a_skills_src_bundle(self):
        stack = {p.parent.name for p in _stack_skill_files()}
        self.assertTrue(stack, "CR-MDB-085 §S6.1: generator/skills/ holds no stack skill")
        self.assertEqual(stack & {p.parent.name for p in _skill_files()}, set())

    def test_every_project_pi_agent_frontmatter_passes_the_rule(self):
        # MIGRATED at CR-MDB-094 (§S6): scans the project agents `modelb-axi agents` renders
        # (_helpers.rendered_project_agents, a temporary directory), not Model B's own .pi/agents.
        with _helpers.rendered_project_agents(PROJECT_STACKS) as rendered:
            files = sorted(rendered.glob("*.md"))
            self.assertNotEqual(files, [], "§S3: the file set must not be empty")
            found = {p.name: problems for p in files
                     if (problems := frontmatter_violations(p.read_text(encoding="utf-8"), None))}
        self.assertEqual(found, {}, f"§S3.1: project agent frontmatter problems: {found}")


# ------------------------------------------------------------------ §S3.2 Pi's own loader ----

_ORACLE_BUDGET_S = 30.0

#: Run by ``node --input-type=module``; reads its request as JSON on stdin and writes one JSON
#: object to stdout. It checks the two exports first and does nothing else when one is missing.
ORACLE_MJS = """
import { readFileSync } from "node:fs";
import { pathToFileURL } from "node:url";

const request = JSON.parse(readFileSync(0, "utf8"));
const api = await import(pathToFileURL(request.index).href);
const missing = ["loadSkillsFromDir", "parseFrontmatter"].filter((n) => typeof api[n] !== "function");
const out = { missing_exports: missing };
if (missing.length === 0) {
  if (request.skills_dir) {
    const { skills, diagnostics } = api.loadSkillsFromDir({ dir: request.skills_dir, source: "path" });
    out.skills = skills.map((s) => ({ name: s.name, filePath: s.filePath }));
    out.diagnostics = diagnostics.map((d) => ({ type: d.type, message: d.message, path: d.path }));
  }
  const parse = (content) => {
    try {
      const { frontmatter } = api.parseFrontmatter(content);
      return {
        threw: null,
        name: frontmatter.name ?? null,
        description: frontmatter.description ?? null,
        nameType: typeof frontmatter.name,
        descriptionType: typeof frontmatter.description,
      };
    } catch (error) {
      return { threw: String(error && error.message ? error.message : error) };
    }
  };
  out.agents = (request.agents ?? []).map((path) => ({ path, ...parse(readFileSync(path, "utf8")) }));
  out.documents = (request.documents ?? []).map((content) => parse(content));
}
process.stdout.write(JSON.stringify(out));
"""


def _require_pi_api() -> dict:
    """Resolve ``node``, ``pi``, Pi's package root and its ``dist/index.js``, or raise
    ``unittest.SkipTest`` naming exactly what is missing (CR-MDB-065 §S3.2)."""
    node_bin = shutil.which("node")
    if node_bin is None:
        raise unittest.SkipTest("Pi skill-loader check: node is not installed (no `node` on PATH)")
    pi_bin = shutil.which("pi")
    if pi_bin is None:
        raise unittest.SkipTest("Pi skill-loader check: pi is not installed (no `pi` on PATH)")
    pi_resolved = Path(pi_bin).resolve()
    pi_pkg_root = _find_pi_package_root(pi_resolved)
    if pi_pkg_root is None:
        raise unittest.SkipTest("Pi skill-loader check: no Pi package root (no "
                                "dist/core/extensions/loader.js) above the resolved `pi` binary "
                                f"({pi_resolved})")
    index_js = pi_pkg_root / "dist" / "index.js"
    if not index_js.is_file():
        raise unittest.SkipTest(f"Pi skill-loader check: Pi package root {pi_pkg_root} has no "
                                "dist/index.js")
    return {"node_bin": node_bin, "pi_pkg_root": pi_pkg_root, "index_js": index_js}


def _run_pi_oracle(testcase: unittest.TestCase, api: dict, request: dict) -> dict:
    """Run ``ORACLE_MJS`` on ``api["index_js"]`` with temp ``HOME`` and ``PI_CODING_AGENT_DIR``
    (also its cwd), assert both stay empty, and return the parsed result. Fails the test naming
    the export when one is missing — a contract break, not an absent tool."""
    with (tempfile.TemporaryDirectory(prefix="modelb-pi-oracle-home-") as home,
          tempfile.TemporaryDirectory(prefix="modelb-pi-oracle-agent-") as agent_dir):
        env = dict(os.environ, HOME=home, PI_CODING_AGENT_DIR=agent_dir)
        try:
            result = subprocess.run(
                [api["node_bin"], "--input-type=module", "-e", ORACLE_MJS],
                input=json.dumps(dict(request, index=str(api["index_js"]))),
                capture_output=True, text=True, timeout=_ORACLE_BUDGET_S, env=env, cwd=home,
            )
        except subprocess.TimeoutExpired as exc:
            testcase.fail(f"§S3.2: the Pi loader child did not exit within {_ORACLE_BUDGET_S}s: {exc}")
        testcase.assertEqual(sorted(os.listdir(home)), [],
                             "§S3.2: the Pi loader child wrote under its temp HOME")
        testcase.assertEqual(sorted(os.listdir(agent_dir)), [],
                             "§S3.2: the Pi loader child wrote under its temp PI_CODING_AGENT_DIR")
    if result.returncode != 0:
        testcase.fail(f"§S3.2: the Pi loader child exited {result.returncode}: "
                      f"stderr={result.stderr!r}")
    try:
        out = json.loads(result.stdout)
    except json.JSONDecodeError:
        testcase.fail(f"§S3.2: the Pi loader child printed no JSON: stdout={result.stdout!r} "
                      f"stderr={result.stderr!r}")
    if out["missing_exports"]:
        testcase.fail(f"§S3.2: {api['index_js']} does not export "
                      f"{', '.join(out['missing_exports'])} — Pi's skill-loader contract is broken")
    return out


class PiSkillLoaderOracleTest(unittest.TestCase):
    """§S3.2 — Pi's own exported loader agrees the tree is clean, and still catches a defect."""

    maxDiff = None

    @classmethod
    def setUpClass(cls):
        cls.api = _require_pi_api()

    def test_pi_loads_skills_src_with_no_diagnostics(self):
        out = _run_pi_oracle(self, self.api, {"skills_dir": str(SKILLS_SRC)})
        self.assertEqual(out["diagnostics"], [],
                         "§S3.2: Pi's loadSkillsFromDir reports diagnostics over skills-src/")

    def test_pi_loads_exactly_one_skill_per_bundle_named_as_its_directory(self):
        out = _run_pi_oracle(self, self.api, {"skills_dir": str(SKILLS_SRC)})
        expected = sorted(str(p) for p in _skill_files())
        self.assertEqual(sorted(s["filePath"] for s in out["skills"]), expected,
                         "§S3.2: Pi must load exactly one skill per skills-src/*/SKILL.md")
        self.assertEqual(len(out["skills"]), len(expected))
        for skill in out["skills"]:
            with self.subTest(skill=skill["filePath"]):
                self.assertEqual(skill["name"], Path(skill["filePath"]).parent.name)

    def test_pi_loads_generator_skills_with_no_diagnostics_one_skill_per_directory(self):
        # CR-MDB-085 §S6.1: Pi's loader over the stack skills' sources.
        expected = sorted(str(p) for p in _stack_skill_files())
        self.assertEqual([Path(p).parent.name for p in expected], STACK_SKILLS,
                         "CR-MDB-086 AC8, CR-MDB-060 AC7: generator/skills/ holds arduino-stack, "
                         "java-stack and rust-stack")
        out = _run_pi_oracle(self, self.api, {"skills_dir": str(GENERATOR_SKILLS)})
        self.assertEqual(out["diagnostics"], [],
                         "§S3.2: Pi's loadSkillsFromDir reports diagnostics over generator/skills/")
        self.assertEqual(sorted(s["filePath"] for s in out["skills"]), expected)
        for skill in out["skills"]:
            with self.subTest(skill=skill["filePath"]):
                self.assertEqual(skill["name"], Path(skill["filePath"]).parent.name)

    def test_pi_loads_the_rendered_stack_skills_with_no_diagnostics(self):
        # CR-MDB-085 §S6.1: Pi's loader over a project's rendered .agents/skills/.
        # MIGRATED (CR-MDB-086 AC8; was test_pi_loads_a_rendered_rust_stack_with_no_diagnostics):
        # a rendered java-stack beside rust-stack.
        with tempfile.TemporaryDirectory(prefix="modelb-pi-rendered-skills-") as tmp:
            rendered = _render_stack_skills(Path(tmp))
            self.assertEqual([p.parent.name for p in rendered], STACK_SKILLS)
            out = _run_pi_oracle(self, self.api,
                                 {"skills_dir": str(Path(tmp) / RENDERED_SKILLS_RELDIR)})
        self.assertEqual(out["diagnostics"], [])
        self.assertEqual(sorted((s["name"], s["filePath"]) for s in out["skills"]),
                         [(p.parent.name, str(p)) for p in rendered])

    def test_pi_parses_every_rendered_agent_to_string_name_and_description(self):
        agents = [str(p) for p in _agent_files()]
        self.assertNotEqual(agents, [])
        out = _run_pi_oracle(self, self.api, {"agents": agents})
        self.assertEqual([a["path"] for a in out["agents"]], agents)
        for agent in out["agents"]:
            with self.subTest(agent=agent["path"]):
                self.assertIsNone(agent["threw"], f"§S3.2: parseFrontmatter threw on {agent['path']}")
                self.assertEqual((agent["nameType"], agent["descriptionType"]), ("string", "string"))
                self.assertEqual(agent["name"], Path(agent["path"]).stem)


if __name__ == "__main__":
    unittest.main()
