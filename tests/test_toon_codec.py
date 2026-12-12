"""RED-phase tests for CR-MDB-022 cycle C2 — §S2 (one TOON codec, owned by
Model B, no third-party dependency) and §S3 (fix the real wire defect, pin the
round trip, and stop the four type-preservation defects).

Written before any §S2/§S3 production code lands on this branch, against the
spec as rewritten at commit 693c8d1, which is authoritative.

MEASURED PRE-STATE (2026-08-27, HEAD 693c8d1; C1 GREEN is 91ff12f):
  - `modelb_axi/toon.py` DOES NOT EXIST. `modelb_axi/axi.py` (95 lines) is the
    only hand-maintained codec in the package and exposes `encode` +
    `envelope` and NO `decode`; its `_encode_into()` raises `TypeError` for a
    list of dicts ("may hold scalars only in the envelope subset"), so it
    cannot emit the uniform-object-table construct `worktree-flow.py` already
    prints. Every round-trip assertion below therefore fails on the missing
    module, and the table case would fail on the encoder too.
  - `scripts/toon.py` (258 lines) is the hand-adopted 254-line copy plus C1's
    ownership header. It carries NO generated-artifact banner: line 5 still
    reads "DEPLOYED COPY — source of truth crucible:clients/toon.py (TRACKS
    Crucible)". It IS already self-contained, so only the banner and the
    drift-gate halves of §S2/AC3-AC4 are red; the isolated-import half is
    a standing guard the generator must not break.
  - `generator/build.py --list` names the 16 agent files and nothing else;
    `scripts/toon.py` is not under any drift gate. `--check` prints
    "clean: live tree matches regeneration" and exits 0 — over the agents
    only, which is why membership in `--list` is this gate's discriminator.
  - `modelb_axi/axi.py`'s module docstring still claims wire-compatibility with a "pinned"
    four-construct subset, citing DN-crucible-toon-subset.md as its authority;
    `scripts/toon.py`'s module docstring still cites that note as "the normative wire spec".
    The note is RETIRED (Crucible CR-CRU-046, 2026-08-01) and survives only
    as a pointer at the OFFICIAL spec (toonformat.dev /
    github.com/toon-format), so neither citation may stand as a live contract.
  - the AXI-output comment above `_axi_set_project` (scripts/worktree-flow.py) and
    `WorktreeFlowCodecDeploymentTest.test_deployed_toon_exists_with_anchors_and_is_importable`
    (tests/test_worktree_flow_axi.py) both carry the provenance phrase §S2/AC8 forbids.
  - `python3 scripts/worktree-flow.py status --project-dir .` exits 0 and its
    stdout decodes cleanly against Crucible's port — including its
    `lanes[0]:`, `warnings[0]:` and `help[0]:` headers.

THE WIRE DEFECT, MEASURED — NOT the empty arrays:
Probed against `crucible:clients/toon.py` (their spec-conformant port,
validated upstream against the first-party `@toon-format/toon` reference),
driven OUT OF PROCESS only:

    warnings: []                            ACCEPTED (canonical empty form)
    warnings[0]:                            ACCEPTED
    warnings[0]: []                         REJECTED
    warnings[1]: <text>                     ACCEPTED (canonical non-empty —
                                            what their own encoder emits)
    warnings[1]: + "  - <text>"             ACCEPTED
    warnings[1]: + "  <text>" (BARE item)   REJECTED — "Expected 1 list-form
                                            items, but got 0"

`_decode_list_array` (crucible:clients/toon.py) counts a line as an item only when it starts
with `- ` or equals `-`. The bare-item form is what `worktree-flow.py` emits on
its degrade path, measured at `next` line 8 and `progress` line 7 — always the
`[1]` header, never a `[0]` header.

THE QUOTING RULE, READ FROM THE PORT (`_is_safe_unquoted`, their :211-228) and
confirmed by probing their encoder: a string scalar is emitted BARE only when
it is non-empty, has no leading/trailing space or tab, is not `true`/`false`/
`null` and not numeric-like, contains no colon, double quote, backslash,
`[`, `]`, `{` or `}` and no control character, does not contain the active
delimiter (`,`), and does not start with `-` or `#`. Otherwise it is
JSON-quoted. A plain em dash is BARE.
That single rule is simultaneously the wire rule and the fix for the four
type-preservation defects: quoting `"4"`, `"42"`, `"true"`, `"null"`, `""` and
whitespace-bearing strings is exactly what stops the decoder re-typing them.

Stdlib only: ast, json, subprocess, sys, tempfile, tomllib, unittest, pathlib.
Nothing here reads, writes or deletes under `~/.claude`, and nothing invokes
`chezmoi`. Crucible's port is used as an OUT-OF-PROCESS oracle: the child
program text is a string literal executed by a separate interpreter, so no
module from their checkout is ever imported into this process (§S2). Invoking
their client as a subprocess is sanctioned and is asserted as PERMITTED below.
"""

import ast
import json
import re
import subprocess
import sys
import tempfile
import tomllib
import unittest
from pathlib import Path

from modelb_axi import axi  # repo-local envelope emit seam
from tests._helpers import installed_crucible_file

REPO_ROOT = Path(__file__).resolve().parent.parent

SCRIPTS_DIR = REPO_ROOT / "scripts"
SCRIPTS_TOON = SCRIPTS_DIR / "toon.py"
WORKTREE_FLOW = SCRIPTS_DIR / "worktree-flow.py"
PYPROJECT = REPO_ROOT / "pyproject.toml"
GENERATOR_BUILD = REPO_ROOT / "generator" / "build.py"
MODELB_TOON = REPO_ROOT / "modelb_axi" / "toon.py"

#: CR-MDB-119's recorded Crucible 0.5.0 `pre-merge-gate --scope` envelopes, one `axi:` block each,
#: and beside each its `<name>.expected.json`: the reference decoder's (`@toon-format/toon` 4.1.1)
#: output for it (CR-MDB-122 AC1).
SCOPE_PROBE_FIXTURES = REPO_ROOT / "tests" / "fixtures" / "scope-probe"

#: Crucible's spec-conformant port, used as an out-of-process oracle only. It ships beside the
#: installed clients, resolved through ``~/.crucible/crucible-clients.json`` (CR-MDB-032 S1).
_TOON_ORACLE_SIBLING = "toon.py"

#: The §S2/§S3 gate surface, positively enumerated. `docs/changes/` is
#: deliberately absent: the CR ledger is the SPECIFICATION of these gates and
#: must quote the forbidden phrase and the retired note's filename verbatim in
#: order to define them, so sweeping it would make them unsatisfiable.
LIVE_SURFACE_DIRS = (
    "modelb_axi", "scripts", "tests", "contracts", "generator",
    "skills-src", "hooks-src",
)
LIVE_SURFACE_FILES = ("AGENTS.md",)

SKIP_DIR_NAMES = frozenset(
    {".git", "__pycache__", ".pytest_cache", ".ruff_cache", "build", "dist"}
)

#: The `.py` subtrees §S2/AC6 names.
PYTHON_GATE_DIRS = ("scripts", "modelb_axi", "tests")

#: Assembled at run time so the literal phrase never appears in this module's
#: own source — the gate then covers `tests/` INCLUDING this file, with no
#: self-exclusion carve-out.
FORBIDDEN_PROVENANCE = "copy of " + "crucible:"

#: §S3/AC10. The retired note may be cited only by a file that also records
#: its retirement; a bare citation reads as a live wire contract.
DN_FILENAME = "DN-crucible-" + "toon-subset.md"
RETIREMENT_MARKER = "RETIRED"

#: §S3/AC10 — the specific stale claim the CR names in `modelb_axi/axi.py`'s module docstring.
STALE_SUBSET_CLAIM = "4-construct" + " TOON subset"

#: §S2/AC6. Module names that must never resolve to Crucible's checkout.
CRUCIBLE_MODULE_NAMES = ("toon", "_crucible_axi")

#: §S2/AC7. The sanctioned exception: INVOKING their installed client as a
#: subprocess is required, not forbidden.
SANCTIONED_INVOCATION = "~/.crucible/clients/python-crucible.py"

#: §S2/AC1. Distribution names that must never be declared.
FORBIDDEN_DISTRIBUTIONS = frozenset({"toon", "toon-format", "toon_format"})

#: §S2/AC3. The generated artifact's banner contract, established by this CR:
#: it names itself generated, names its single source, and forbids hand edits.
BANNER_MARKERS = ("GENERATED", "modelb_axi/toon.py", "hand-edit")
BANNER_WINDOW = 20

DEGRADE_WARNING = "schedule_db unavailable — queue-only project"

WF_VERBS = (("status",),)

#: Executed by a SEPARATE interpreter — never imported here. Takes the clients
#: directory as argv[1] and TOON text on stdin, prints the decoded JSON.
_ORACLE_PROGRAM = (
    "import json, sys\n"
    "sys.path.insert(0, sys.argv[1])\n"
    "import toon\n"
    "sys.stdout.write(json.dumps(toon.decode(sys.stdin.read())))\n"
)


class OracleRejected(AssertionError):
    """Crucible's port refused the text Model B emitted."""


def _oracle_decode(text: str):
    """Decode ``text`` with Crucible's installed ``toon.py`` OUT OF PROCESS."""
    oracle, reason = installed_crucible_file("python", _TOON_ORACLE_SIBLING)
    if oracle is None:
        raise unittest.SkipTest(reason)
    result = subprocess.run(
        [sys.executable, "-c", _ORACLE_PROGRAM, str(oracle.parent)],
        input=text, capture_output=True, text=True, timeout=60,
    )
    if result.returncode != 0:
        tail = [ln for ln in result.stderr.strip().splitlines() if ln.strip()]
        raise OracleRejected(tail[-1] if tail else "oracle exited non-zero")
    return json.loads(result.stdout)


def _model_b_codec():
    """Model B's one hand-maintained codec, or ``None`` while it is absent.

    Imported defensively so the §S2/AC1 landmine guard — which must stay green
    through this cycle — still runs before the codec exists.
    """
    try:
        from modelb_axi import toon
    except ImportError:
        return None
    return toon


CODEC = _model_b_codec()


def _rel(path: Path) -> str:
    return str(path.relative_to(REPO_ROOT))


def _live_surface_files() -> list:
    found = []
    for rel in LIVE_SURFACE_DIRS:
        base = REPO_ROOT / rel
        if not base.is_dir():
            continue
        for path in sorted(base.rglob("*")):
            if not path.is_file():
                continue
            if SKIP_DIR_NAMES & set(path.relative_to(REPO_ROOT).parts):
                continue
            found.append(path)
    for rel in LIVE_SURFACE_FILES:
        path = REPO_ROOT / rel
        if path.is_file():
            found.append(path)
    return found


def _python_gate_files() -> list:
    return [
        path for path in _live_surface_files()
        if path.suffix == ".py"
        and path.relative_to(REPO_ROOT).parts[0] in PYTHON_GATE_DIRS
    ]


def _requirement_name(requirement: str) -> str:
    """The bare distribution name of a PEP 508 requirement string."""
    name = requirement.strip()
    for stop in (";", "[", "@", "=", "<", ">", "!", "~", " "):
        name = name.split(stop, 1)[0]
    return name.strip().lower()


def _pyproject_requirements() -> list:
    """Every declared requirement in `pyproject.toml`, as (where, name)."""
    data = tomllib.loads(PYPROJECT.read_text(encoding="utf-8"))
    found = []
    for where, raw in (
        ("build-system.requires", data.get("build-system", {}).get("requires", [])),
        ("project.dependencies", data.get("project", {}).get("dependencies", [])),
    ):
        found.extend((where, _requirement_name(item)) for item in raw)
    for table in ("optional-dependencies",):
        for extra, items in (data.get("project", {}).get(table, {}) or {}).items():
            found.extend(
                (f"project.{table}.{extra}", _requirement_name(item))
                for item in items
            )
    for group, items in (data.get("dependency-groups", {}) or {}).items():
        found.extend(
            (f"dependency-groups.{group}", _requirement_name(item))
            for item in items
        )
    return found


def _inline_metadata_requirements(path: Path) -> list:
    """PEP 723 ``# /// script`` inline-metadata requirements in ``path``."""
    lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
    found, inside = [], False
    for line in lines:
        stripped = line.strip()
        if stripped == "# /// script":
            inside = True
            continue
        if inside and stripped == "# ///":
            inside = False
            continue
        if not inside or not stripped.startswith("#"):
            continue
        body = stripped.lstrip("#").strip()
        for token in body.split('"'):
            name = _requirement_name(token)
            if name in FORBIDDEN_DISTRIBUTIONS:
                found.append((f"{_rel(path)} (PEP 723)", name))
    return found


def _module_string_constants(tree: ast.Module) -> dict:
    """Module-level ``NAME = "literal"`` bindings, so a `sys.path` insert fed
    by a named constant is resolved rather than silently skipped."""
    consts = {}
    for node in tree.body:
        if not isinstance(node, ast.Assign):
            continue
        if not (isinstance(node.value, ast.Constant)
                and isinstance(node.value.value, str)):
            continue
        for target in node.targets:
            if isinstance(target, ast.Name):
                consts[target.id] = node.value.value
    return consts


def _is_sys_path_mutation(func: ast.expr) -> bool:
    if not isinstance(func, ast.Attribute):
        return False
    if func.attr not in ("insert", "append", "extend"):
        return False
    inner = func.value
    return (
        isinstance(inner, ast.Attribute) and inner.attr == "path"
        and isinstance(inner.value, ast.Name) and inner.value.id == "sys"
    )


def _resolve_literal(node: ast.expr, consts: dict):
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    if isinstance(node, ast.Name):
        return consts.get(node.id)
    return None


def _is_spec_from_file_location(func: ast.expr) -> bool:
    """``importlib.util.spec_from_file_location`` however it was imported."""
    return (
        (isinstance(func, ast.Attribute) and func.attr == "spec_from_file_location")
        or (isinstance(func, ast.Name) and func.id == "spec_from_file_location")
    )


def _loaded_path_arguments(call: ast.Call, consts: dict) -> list:
    """The literal (or module-constant) path strings ``call`` loads code from: the
    directory a ``sys.path`` mutation adds, or the file ``spec_from_file_location``
    loads (positional ``location`` or keyword). Run-time values are not resolved."""
    func = call.func
    if _is_sys_path_mutation(func) and isinstance(func, ast.Attribute):
        index = 1 if func.attr == "insert" else 0
        nodes = call.args[index:index + 1]
    elif _is_spec_from_file_location(call.func):
        nodes = call.args[1:2] + [kw.value for kw in call.keywords if kw.arg == "location"]
    else:
        return []
    return [raw for raw in (_resolve_literal(n, consts) for n in nodes) if raw is not None]


def _child_programs(call: ast.Call, consts: dict) -> list:
    """Program strings ``call`` hands a child interpreter: the element after a
    literal ``"-c"`` in any list/tuple argument (``subprocess.run([python, "-c",
    PROGRAM])``), resolved through module string constants."""
    programs = []
    for arg in [*call.args, *(kw.value for kw in call.keywords if kw.arg == "args")]:
        if not isinstance(arg, (ast.List, ast.Tuple)):
            continue
        elts = arg.elts
        for i, elt in enumerate(elts[:-1]):
            if isinstance(elt, ast.Constant) and elt.value == "-c":
                program = _resolve_literal(elts[i + 1], consts)
                if program is not None:
                    programs.append(program)
    return programs


def _path_inserts_outside_repo(path: Path) -> list:
    """AST-level code loads whose literal path is an absolute path outside this
    repo: a `sys.path` mutation, an `importlib.util.spec_from_file_location`
    (CR-MDB-032 §S1), and either of those inside a program string handed to a
    child interpreter with `-c` (CR-MDB-032 §S1) — reported at the line of the
    call that spawns the child. A literal is a string constant or a module-level
    string constant.

    Matching the LOAD rather than file text is what makes §S2's
    IMPORT-vs-INVOCATION distinction mechanical: a client path handed to
    `subprocess.run` as the script to RUN is an invocation, never a load, and so
    cannot be swept. An argument computed at run time (`str(REPO_ROOT)`,
    `os.path.dirname(os.path.abspath(__file__))`, `sys.argv[1]`) is not resolved
    and is not flagged.
    """
    offenders = []
    pending: list[tuple[str, int | None]] = [
        (path.read_text(encoding="utf-8", errors="replace"), None)
    ]
    while pending:
        source, spawned_at = pending.pop()
        try:
            tree = ast.parse(source, str(path))
        except SyntaxError:
            if spawned_at is None:
                raise
            continue  # a child program that is not Python loads nothing we can see
        consts = _module_string_constants(tree)
        for node in ast.walk(tree):
            if not isinstance(node, ast.Call):
                continue
            lineno = node.lineno if spawned_at is None else spawned_at
            for raw in _loaded_path_arguments(node, consts):
                candidate = Path(raw).expanduser()
                if candidate.is_absolute() and not candidate.is_relative_to(REPO_ROOT):
                    offenders.append((lineno, raw))
            pending.extend((program, lineno) for program in _child_programs(node, consts))
    return sorted(offenders)


def _crucible_imports(path: Path) -> list:
    """`import toon` / `import _crucible_axi` that cannot resolve inside this
    repo. `scripts/worktree-flow.py`'s `import toon` resolves to its sibling
    `scripts/toon.py` and is correct."""
    tree = ast.parse(path.read_text(encoding="utf-8", errors="replace"), str(path))
    offenders = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names = [alias.name.split(".")[0] for alias in node.names]
        elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
            names = [node.module.split(".")[0]]
        else:
            continue
        for name in names:
            if name not in CRUCIBLE_MODULE_NAMES:
                continue
            resolvable_here = (
                (path.parent / f"{name}.py").is_file()
                or (REPO_ROOT / f"{name}.py").is_file()
            )
            if not resolvable_here:
                offenders.append((node.lineno, name))
    return offenders


def _top_level_codec_definitions(path: Path) -> list:
    """Top-level ``def encode`` / ``def decode`` in ``path``."""
    tree = ast.parse(path.read_text(encoding="utf-8", errors="replace"), str(path))
    return sorted(
        node.name for node in tree.body
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
        and node.name in ("encode", "decode")
    )


def _run_generator(*args):
    return subprocess.run(
        [sys.executable, str(GENERATOR_BUILD), *args],
        cwd=REPO_ROOT, capture_output=True, text=True, timeout=120,
        stdin=subprocess.DEVNULL,
    )


def _run_worktree_flow(project_dir: Path, argv):
    return subprocess.run(
        [sys.executable, str(WORKTREE_FLOW), *argv,
         "--project-dir", str(project_dir)],
        cwd=REPO_ROOT, capture_output=True, text=True, timeout=120,
        stdin=subprocess.DEVNULL,
    )


def _queue_only_project(parent: Path) -> Path:
    """A git repo with NO ChangeSet DB, so `worktree-flow.py` takes its
    `schedule_db unavailable — queue-only project` degrade path."""
    project_dir = parent / "queue-only"
    project_dir.mkdir()
    git = ["git", "-c", "user.name=CR-MDB-022",
           "-c", "user.email=cr-mdb-022@example.invalid"]
    for argv in (["init", "-q", "-b", "main", "."],
                 ["commit", "-q", "--allow-empty", "-m", "init"]):
        subprocess.run([*git, *argv], cwd=project_dir, check=True,
                       capture_output=True, timeout=60)
    return project_dir


def _array_block(text: str, key: str):
    """Return ``(header_line, item_lines)`` for ``key``'s array rendering."""
    lines = text.splitlines()
    for index, line in enumerate(lines):
        stripped = line.strip()
        if not (stripped.startswith(f"{key}[") or stripped.startswith(f"{key}:")):
            continue
        indent = len(line) - len(line.lstrip())
        items = []
        for follower in lines[index + 1:]:
            if not follower.strip():
                break
            if len(follower) - len(follower.lstrip()) <= indent:
                break
            items.append(follower.strip())
        return stripped, items
    return None, []


class ToonCodecS2Test(unittest.TestCase):
    """§S2 — one TOON codec, owned by Model B, with no third-party dependency."""

    def _require_codec(self):
        if CODEC is None:
            self.fail(
                f"§S2/AC2: {_rel(MODELB_TOON)} does not exist, so Model B has "
                "no owned codec to exercise — it is the prerequisite for every "
                "other assertion in this module"
            )
        return CODEC

    def test_s2_no_model_b_file_declares_a_toon_dependency(self):
        """STANDING LANDMINE GUARD — expected GREEN at RED and forever after.

        PyPI `toon-format` 0.1.0 is the official project by identity but is a
        name-reservation stub whose `encode`/`decode` both raise
        `NotImplementedError`; PyPI `toon` 0.15.9 is "Tools for neuroscience
        experiments", unrelated and a silent landmine if installed. There is no
        usable generic Python TOON library, so Model B stays stdlib-only and no
        file may ever pin either distribution. This test exists to fail LOUDLY
        the day somebody re-litigates that, which is why it is the one test in
        this module that is green at RED.
        """
        declared = [
            (where, name) for where, name in _pyproject_requirements()
            if name in FORBIDDEN_DISTRIBUTIONS
        ]
        inline = []
        for path in _python_gate_files():
            inline.extend(_inline_metadata_requirements(path))
        self.assertEqual(
            declared, [],
            "§S2/AC1: pyproject.toml must declare no `toon`/`toon-format` "
            f"dependency (the working implementation is TypeScript); found "
            f"{declared}",
        )
        self.assertEqual(
            inline, [],
            "§S2/AC1: no PEP 723 inline-metadata block under "
            f"{', '.join(PYTHON_GATE_DIRS)} may declare `toon`/`toon-format`; "
            f"found {inline}",
        )

    def test_s2_modelb_axi_toon_is_the_one_hand_maintained_implementation(self):
        self.assertTrue(
            MODELB_TOON.is_file(),
            f"§S2/AC2: the single hand-maintained TOON implementation must "
            f"live at {_rel(MODELB_TOON)}; it does not exist",
        )
        codec = self._require_codec()
        # The module under test must be the REPO's, not an installed wheel's.
        self.assertEqual(
            Path(codec.__file__).resolve(), MODELB_TOON.resolve(),
            f"§S2/AC2: `modelb_axi.toon` must resolve to {_rel(MODELB_TOON)} "
            f"in this repo, got {codec.__file__}",
        )
        missing = [
            name for name in ("encode", "decode")
            if not callable(getattr(codec, name, None))
        ]
        self.assertEqual(
            missing, [],
            f"§S2/AC2: {_rel(MODELB_TOON)} must expose BOTH `encode` and "
            f"`decode`; missing/not callable: {missing}. It currently exports: "
            f"{sorted(n for n in vars(codec) if not n.startswith('_'))}",
        )
        # EXACTLY ONE. `scripts/toon.py` is exempt because it is GENERATED
        # from this module (asserted separately), not hand-maintained.
        implementations = {}
        for path in _python_gate_files():
            if path == SCRIPTS_TOON:
                continue
            defined = _top_level_codec_definitions(path)
            if defined:
                implementations[_rel(path)] = defined
        self.assertEqual(
            implementations, {_rel(MODELB_TOON): ["decode", "encode"]},
            "§S2/AC2: EXACTLY ONE hand-maintained implementation may define "
            f"`encode`/`decode` — {_rel(MODELB_TOON)}, with both. "
            f"scripts/toon.py is exempt as a generated artifact. Found: "
            f"{implementations}",
        )

    def test_s2_scripts_toon_is_generated_and_self_contained(self):
        self.assertTrue(
            SCRIPTS_TOON.is_file(), f"{_rel(SCRIPTS_TOON)} must exist (§S1)"
        )
        header = "\n".join(
            SCRIPTS_TOON.read_text(encoding="utf-8").splitlines()[:BANNER_WINDOW]
        )
        missing = [marker for marker in BANNER_MARKERS if marker not in header]
        self.assertEqual(
            missing, [],
            f"§S2/AC3: {_rel(SCRIPTS_TOON)}'s first {BANNER_WINDOW} lines must "
            "carry a do-not-hand-edit banner naming it GENERATED and naming "
            f"its single source {_rel(MODELB_TOON)}; missing markers "
            f"{missing}. Header is:\n{header}",
        )
        # SELF-CONTAINMENT, proved the hard way: the file alone in a temp dir,
        # imported by a child interpreter run with -E (ignore PYTHONPATH) and
        # -S (no site-packages), so neither this repo nor the isolated uv-tool
        # venv holding `modelb_axi` is reachable. A re-export would raise
        # ModuleNotFoundError here — and that is exactly how a DEPLOYED
        # worktree-flow.py, invoked as a bare `python3`, resolves its codec.
        program = (
            "import importlib.util, sys\n"
            "assert importlib.util.find_spec('modelb_axi') is None, "
            "'modelb_axi must be unreachable for this to prove anything'\n"
            "import toon\n"
            "assert callable(toon.encode) and callable(toon.decode), "
            "'encode/decode must be callable in isolation'\n"
            "sys.stdout.write('ok')\n"
        )
        with tempfile.TemporaryDirectory(prefix="mdb022-iso-") as tmp:
            island = Path(tmp) / "island"
            island.mkdir()
            (island / "toon.py").write_bytes(SCRIPTS_TOON.read_bytes())
            result = subprocess.run(
                ["python3", "-E", "-S", "-c", program],
                cwd=island, capture_output=True, text=True, timeout=60,
                stdin=subprocess.DEVNULL,
            )
        self.assertEqual(
            result.returncode, 0,
            f"§S2/AC3: {_rel(SCRIPTS_TOON)} must be a real, SELF-CONTAINED "
            "module — importable alone in a temp dir by a bare interpreter "
            "that cannot reach this repo or the modelb_axi venv. Exit "
            f"{result.returncode}; stderr:\n{result.stderr}",
        )
        self.assertEqual(
            result.stdout, "ok",
            f"§S2/AC3: the isolated import of {_rel(SCRIPTS_TOON)} must expose "
            f"callable encode/decode; child stdout was {result.stdout!r}",
        )

    def test_s2_generated_codec_is_under_a_drift_gate_that_reports_clean(self):
        listed = _run_generator("--list")
        self.assertEqual(
            listed.returncode, 0,
            f"§S2/AC4: `generator/build.py --list` must exit 0, got "
            f"{listed.returncode}; stderr:\n{listed.stderr}",
        )
        targets = [line.strip() for line in listed.stdout.splitlines() if line.strip()]
        under_gate = [
            target for target in targets
            if Path(target).name == "toon.py" and "scripts" in Path(target).parts
        ]
        self.assertNotEqual(
            under_gate, [],
            "§S2/AC4: `scripts/toon.py` must be a GENERATED target of the "
            "drift gate, in the same spirit as generator/agents/*.md — "
            f"`generator/build.py --list` names {len(targets)} target(s) and "
            "none of them is scripts/toon.py, so nothing gates the codec "
            "copy against modelb_axi/toon.py",
        )
        checked = _run_generator("--check")
        self.assertEqual(
            checked.returncode, 0,
            "§S2/AC4: the drift gate must report CLEAN — `scripts/toon.py` "
            f"byte-identical to what the generator produces from "
            f"{_rel(MODELB_TOON)}. Exit {checked.returncode}; "
            f"stdout:\n{checked.stdout}\nstderr:\n{checked.stderr}",
        )
        self.assertIn(
            "clean", checked.stdout,
            "§S2/AC4: the drift gate must say so when clean; "
            f"`--check` printed:\n{checked.stdout}",
        )

    def test_s2_in_repo_worktree_flow_status_survives_the_codec_move(self):
        result = _run_worktree_flow(REPO_ROOT, ("status",))
        self.assertEqual(
            result.returncode, 0,
            "§S2/AC5: `python3 scripts/worktree-flow.py status` must keep "
            f"working from the repo, resolving `toon` from beside itself. Exit "
            f"{result.returncode}; stderr:\n{result.stderr[:2000]}",
        )
        # The in-repo run and the one owned codec must agree: a status that
        # exits 0 while emitting something Model B cannot read back is not
        # survival, it is a silent split between the deployed copy and the
        # source it is generated from.
        codec = self._require_codec()
        try:
            decoded = codec.decode(result.stdout)
        except Exception as exc:
            raise AssertionError(
                "§S2/AC5: the in-repo `status` stdout must decode with Model "
                f"B's own codec ({type(exc).__name__}: {exc}); stdout was:\n"
                f"{result.stdout[:2000]}"
            ) from exc
        self.assertIn(
            "axi", decoded,
            "§S2/AC5: the in-repo `status` envelope must carry a top-level "
            f"`axi` key, decoded keys {list(decoded)}",
        )

    def test_s2_no_repo_file_imports_a_module_from_crucible_checkout(self):
        insert_offenders, import_offenders = {}, {}
        for path in _python_gate_files():
            inserts = _path_inserts_outside_repo(path)
            if inserts:
                insert_offenders[_rel(path)] = inserts
            imports = _crucible_imports(path)
            if imports:
                import_offenders[_rel(path)] = imports
        self.assertEqual(
            insert_offenders, {},
            "§S2/AC6 + CR-MDB-032 §S1: zero code loads naming a path outside this "
            "repo (a `sys.path` insert, a `spec_from_file_location`, or either inside "
            f"a `-c` child program) are permitted under {', '.join(PYTHON_GATE_DIRS)}; found "
            f"{insert_offenders}",
        )
        self.assertEqual(
            import_offenders, {},
            "§S2/AC6: no repo file may IMPORT a Python module out of "
            "Crucible's checkout — that forks another project's code into our "
            f"process; found {import_offenders}",
        )
        # SANCTIONED, asserted as PERMITTED rather than forbidden: INVOKING
        # the installed python-crucible.py as a subprocess is how a consumer uses
        # their tool. The gate distinguishes IMPORT (forbidden) from INVOCATION
        # (required) and must never sweep an invocation site.
        invocation_sites = sorted(
            _rel(path) for path in _live_surface_files()
            if SANCTIONED_INVOCATION
            in path.read_text(encoding="utf-8", errors="replace")
        )
        self.assertNotEqual(
            invocation_sites, [],
            f"§S2/AC7: the repo must still INVOKE {SANCTIONED_INVOCATION} as a "
            "subprocess; the import gate above must not have removed it",
        )
        swept = sorted(
            set(invocation_sites)
            & (set(insert_offenders) | set(import_offenders))
        )
        self.assertEqual(
            swept, [],
            f"§S2/AC7: invoking {SANCTIONED_INVOCATION} as a subprocess is "
            "SANCTIONED and must not be flagged; the gate flagged "
            f"{swept} for invocation rather than import",
        )

    def test_s2_no_file_claims_a_crucible_copy_or_a_live_retired_contract(self):
        provenance, stale_claim, unretired_dn = {}, {}, {}
        for path in _live_surface_files():
            text = path.read_text(encoding="utf-8", errors="replace")
            lines = text.splitlines()
            hits = [
                lineno for lineno, line in enumerate(lines, start=1)
                if FORBIDDEN_PROVENANCE in line
            ]
            if hits:
                provenance[_rel(path)] = hits
            claims = [
                lineno for lineno, line in enumerate(lines, start=1)
                if STALE_SUBSET_CLAIM in line
            ]
            if claims:
                stale_claim[_rel(path)] = claims
            citations = [
                lineno for lineno, line in enumerate(lines, start=1)
                if DN_FILENAME in line
            ]
            if citations and RETIREMENT_MARKER not in text:
                unretired_dn[_rel(path)] = citations
        self.assertEqual(
            provenance, {},
            f"§S2/AC8: the phrase {FORBIDDEN_PROVENANCE!r} must not appear on "
            "the live surface — a Model B file that self-describes as a copy "
            "of a Crucible file cannot be owned here without contradicting "
            f"the no-client-maintenance directive; found {provenance}",
        )
        self.assertEqual(
            stale_claim, {},
            f"§S3/AC10: the {STALE_SUBSET_CLAIM!r} claim is STALE — there is no "
            "private subset to be wire-compatible with; the OFFICIAL spec "
            "(toonformat.dev / github.com/toon-format) is the wire contract "
            f"and contracts/crucible-envelope.md records what Model B emits. "
            f"Found at {stale_claim}",
        )
        self.assertEqual(
            unretired_dn, {},
            f"§S3/AC10: no file may cite {DN_FILENAME} as a live contract — it "
            "is RETIRED (Crucible CR-CRU-046) and survives only as a pointer "
            f"at the official spec, so any citation must record that. Bare "
            f"citations at {unretired_dn}",
        )


class ToonEnvelopeS3Test(unittest.TestCase):
    """§S3 — the round trip, the four type-preservation defects, the real wire
    form, and the surviving list-emitting verb on a project with NO ChangeSet DB
    (the `schedule_db unavailable — queue-only project` degrade path, which is
    where the defect lived; CR-MDB-028 left `status` as the only such verb)."""

    EMPTY_LIST_ENVELOPE = {
        "axi": {
            "verb": "status", "ok": True, "project": "model-b",
            "lanes": [], "warnings": [], "help": [],
        }
    }
    NONEMPTY_LIST_ENVELOPE = {
        "axi": {
            "verb": "next", "ok": True, "project": "queue-only",
            "warnings": [DEGRADE_WARNING],
            "help": ["next --track <track>", "status"],
        }
    }
    TABLE_ENVELOPE = {
        "axi": {
            "verb": "status", "ok": True, "project": "model-b",
            "worktrees": [
                {"role": "integration", "branch": "develop",
                 "ahead": 0, "cr": None, "state": "clean"},
                {"role": "worktree", "branch": "feature/CR-MDB-022",
                 "ahead": 7, "cr": "CR-MDB-022", "state": "clean — finish-ready"},
            ],
            "warnings": [],
        }
    }
    SCALAR_ENVELOPE = {
        "axi": {
            "verb": "next", "ok": True, "project": "model-b",
            "track": None, "decision": "DRAINED", "cr": None, "ratio": 0.5,
        }
    }

    def _require_codec(self):
        if CODEC is None:
            self.fail(
                f"§S3: {_rel(MODELB_TOON)} does not exist, so Model B has no "
                "`decode` and the round trip cannot even be attempted — §S2's "
                "codec is the prerequisite for every §S3 assertion"
            )
        return CODEC

    def _require_oracle(self):
        oracle, reason = installed_crucible_file("python", _TOON_ORACLE_SIBLING)
        if oracle is None:
            self.skipTest(
                f"Crucible's port is not installed ({reason}), so the out-of-process "
                "conformance oracle cannot run"
            )

    def _assert_string_survives(self, label, value, why):
        """Round-trip ``value`` in BOTH scalar and list-item position."""
        codec = self._require_codec()
        payload = {"axi": {"verb": "probe", "note": value, "warnings": [value]}}
        text = codec.encode(payload)
        try:
            decoded = codec.decode(text)
        except Exception as exc:
            raise AssertionError(
                f"§S3/AC4 type preservation ({label}): decode raised "
                f"{type(exc).__name__}: {exc} on:\n{text}"
            ) from exc
        note = decoded.get("axi", {}).get("note")
        items = decoded.get("axi", {}).get("warnings")
        self.assertIsInstance(
            note, str,
            f"§S3/AC4 type preservation ({label}): the scalar {value!r} must "
            f"decode as a str, got {note!r} ({type(note).__name__}). {why}. "
            f"Wire text was:\n{text}",
        )
        self.assertEqual(
            decoded, payload,
            f"§S3/AC4 type preservation ({label}): {value!r} must survive "
            f"byte-exact in scalar AND list-item position. {why}. Decoded "
            f"{decoded!r} from:\n{text}",
        )
        self.assertEqual(
            items, [value],
            f"§S3/AC4 type preservation ({label}): the list item {value!r} must "
            f"survive as itself, got {items!r}",
        )

    def test_s3_the_four_envelope_shapes_round_trip(self):
        codec = self._require_codec()
        for label, payload in (
            ("empty list", self.EMPTY_LIST_ENVELOPE),
            ("non-empty scalar list", self.NONEMPTY_LIST_ENVELOPE),
            ("populated uniform table", self.TABLE_ENVELOPE),
            ("scalar-only envelope", self.SCALAR_ENVELOPE),
        ):
            with self.subTest(shape=label):
                text = codec.encode(payload)
                self.assertEqual(
                    codec.decode(text), payload,
                    f"§S3/AC1: decode(encode(x)) == x must hold for the "
                    f"{label} shape; encoded text was:\n{text}",
                )

    def test_s3_numeral_string_four_survives_as_a_string(self):
        self._assert_string_survives(
            "defect 1 — numeral-looking string",
            "4",
            "the scalar decoder promotes any bare token matching a JSON "
            "number literal, so an unquoted `4` returns as the int 4; this is "
            "the defect that is LIVE in Model B's own envelopes",
        )

    def test_s3_number_bool_and_null_lookalike_strings_survive_as_strings(self):
        for value in ("42", "true", "null"):
            with self.subTest(value=value):
                self._assert_string_survives(
                    "defect 2 — literal-lookalike string",
                    value,
                    "emitted BARE it is indistinguishable from the int 42, "
                    "the bool true or None, and the decoder re-types it",
                )

    def test_s3_empty_string_survives_and_is_not_an_empty_object(self):
        self._assert_string_survives(
            "defect 3 — empty string",
            "",
            "an empty scalar tail (`note: `) is indistinguishable from a "
            "`note:` nested-object header, so the empty string decodes as {}",
        )

    def test_s3_meaningful_leading_and_trailing_whitespace_survives(self):
        for label, value in (
            ("leading", "  indented note"),
            ("trailing", "note with trailing  "),
            ("both", "\tboth sides\t"),
        ):
            with self.subTest(whitespace=label):
                self._assert_string_survives(
                    "defect 4 — significant whitespace",
                    value,
                    "a blind `.strip()` on every decoded line discards it",
                )

    def test_s3_real_envelope_context_wave_string_survives_the_round_trip(self):
        """Defect 1 on the REAL envelope shape, not a synthetic dict.

        Built through the actual emit seam `modelb_axi.axi.envelope`, whose
        `context` sub-object is the client-adopter shape recorded in
        `contracts/crucible-envelope.md`. `wave` arrives from `$WORKFLOW_WAVE`,
        so it is a STRING — and an unquoted `wave: 4` decodes back as the int
        4, silently corrupting a Model B envelope today.
        """
        codec = self._require_codec()
        text = axi.envelope(
            "register", True,
            agent="CR-MDB-022-C2-RED",
            context={"projectKey": "019f7eb8-8cad-7000-9838-854eca8e7c20",
                     "agentId": "CR-MDB-022-C2-RED",
                     "role": "RED",
                     "wave": "4"},
        )
        try:
            decoded = codec.decode(text)
        except Exception as exc:
            raise AssertionError(
                f"§S3/AC5: the real envelope must decode "
                f"({type(exc).__name__}: {exc}); emitted:\n{text}"
            ) from exc
        wave = decoded.get("axi", {}).get("context", {}).get("wave")
        self.assertIsInstance(
            wave, str,
            "§S3/AC5: a real AXI envelope carrying `context.wave` as the "
            f"STRING '4' must round-trip with `wave` still a str, got "
            f"{wave!r} ({type(wave).__name__}) — the live instance of defect "
            f"1. Emitted wire text was:\n{text}",
        )
        self.assertEqual(
            wave, "4",
            f"§S3/AC5: `context.wave` must equal the string '4', got {wave!r}",
        )

    def test_s3_emitted_wire_form_is_accepted_by_crucibles_port(self):
        """The out-of-process conformance oracle (§S3/AC2 + AC6).

        Model B does not implement the TOON spec; it emits a documented valid
        SUBSET and PROVES that by round-tripping through Crucible's
        spec-conformant port as a SUBPROCESS. `_decode_list_array` (crucible:clients/toon.py)
        counts a list item only when the line starts with `- ` or equals `-`,
        so a non-empty header plus BARE indented items is refused. Accepted:
        the canonical INLINE `key[N]: <items>` (what their own encoder emits)
        or the hyphenated `- <item>` form. The inline form carries the quoting
        rule from their `_is_safe_unquoted` — an item that could be read as a
        delimiter, a structural token or another scalar TYPE is JSON-quoted.
        """
        self._require_oracle()
        codec = self._require_codec()

        # The exact defect shape from the degrade path, first.
        payload = {"axi": {"verb": "next", "ok": True,
                           "warnings": [DEGRADE_WARNING], "help": []}}
        text = codec.encode(payload)
        header, items = _array_block(text, "warnings")
        self.assertIsNotNone(
            header, f"§S3/AC2: no `warnings` array block emitted in:\n{text}"
        )
        bare_items = [
            item for item in items
            if not (item == "-" or item.startswith("- "))
        ]
        self.assertEqual(
            bare_items, [],
            "§S3/AC2: a NON-EMPTY scalar list must be emitted INLINE "
            "(`warnings[1]: <item>`) or in hyphenated list form "
            "(`warnings[1]:` + `- <item>`). A header plus BARE indented items "
            "is REJECTED by the reference port with `Expected 1 list-form "
            "items, but got 0` — this is the actual defect behind the "
            f"`next`/`progress` failures. Emitted header={header!r} "
            f"bare items {bare_items} in:\n{text}",
        )
        try:
            self.assertEqual(
                _oracle_decode(text), payload,
                "§S3/AC2: Crucible's port must decode Model B's non-empty-list "
                f"envelope back to the same value; emitted:\n{text}",
            )
        except OracleRejected as exc:
            raise AssertionError(
                f"§S3/AC2: Crucible's spec-conformant port REJECTED Model B's "
                f"non-empty-list envelope ({exc}); emitted:\n{text}"
            ) from exc

        # The quoting rule, item by item. `must_quote` items would change TYPE
        # or split on the delimiter if emitted bare; the em dash must NOT be
        # quoted, matching their encoder's own output.
        must_quote = ("a, b", "key: value", "arr[0]", "x]y",
                      "4", "42", "true", "null", "", "  leading", "trailing  ")
        must_stay_bare = (DEGRADE_WARNING, "schedule_db unavailable")
        for value in must_quote:
            with self.subTest(quoting=value, expected="quoted"):
                wire = codec.encode({"warnings": [value]})
                _, wire_items = _array_block(wire, "warnings")
                inline = wire.splitlines()[0]
                rendered = wire_items[0] if wire_items else inline.split(":", 1)[1].strip()
                rendered = rendered[2:].strip() if rendered.startswith("- ") else rendered
                self.assertEqual(
                    rendered, json.dumps(value),
                    f"§S3/AC6: {value!r} must be JSON-quoted on the wire — "
                    "bare it would be read as another scalar type or split on "
                    f"the `,` delimiter. Emitted {rendered!r} in:\n{wire}",
                )
                self.assertEqual(
                    _oracle_decode(wire), {"warnings": [value]},
                    f"§S3/AC6: Crucible's port must read {value!r} back "
                    f"unchanged from:\n{wire}",
                )
        for value in must_stay_bare:
            with self.subTest(quoting=value, expected="bare"):
                wire = codec.encode({"warnings": [value]})
                self.assertNotIn(
                    '"', wire,
                    f"§S3/AC6: {value!r} is safe unquoted (a plain em dash is "
                    "not a special character), so quoting it would diverge "
                    f"from the reference encoder. Emitted:\n{wire}",
                )
                self.assertEqual(
                    _oracle_decode(wire), {"warnings": [value]},
                    f"§S3/AC6: Crucible's port must accept the bare form "
                    f"of {value!r} from:\n{wire}",
                )

        # CR-MDB-122 AC1 and AC4's Crucible halves live in this oracle-gated test, so the
        # installed-decoder skips stay the ones AGENTS.md counts.
        self._assert_recorded_envelopes_decode_as_crucibles_decoder_reads_them()
        self._assert_quoted_keys_survive_crucibles_decoder(codec)
        self._assert_control_characters_survive_crucibles_decoder(codec)
        self._assert_boundary_whitespace_survives_crucibles_decoder(codec)

    def _assert_boundary_whitespace_survives_crucibles_decoder(self, codec):
        """CR-MDB-122 S2 (FIX 455): Model B's encoding of values with Unicode whitespace at
        either end decodes back to the same dict through Crucible's installed decoder."""
        with self.subTest(oracle="whitespace at a value's end (S2)"):
            wire = codec.encode(BOUNDARY_WHITESPACE_PAYLOAD)
            try:
                theirs = _oracle_decode(wire)
            except OracleRejected as exc:
                raise AssertionError(
                    f"CR-MDB-122 S2: Crucible's installed decoder REJECTED Model B's "
                    f"encoding of whitespace at a value's end ({exc}); emitted:\n{wire}"
                ) from exc
            self.assertEqual(
                theirs, BOUNDARY_WHITESPACE_PAYLOAD,
                f"CR-MDB-122 S2: Crucible's installed decoder must read every value back "
                f"unchanged from:\n{wire}",
            )

    def _assert_control_characters_survive_crucibles_decoder(self, codec):
        """CR-MDB-122 §S4: Model B's encoding of a key and a value holding control
        characters decodes back to the same dict through Crucible's installed decoder."""
        with self.subTest(oracle="control-character escapes (§S4)"):
            wire = codec.encode(CONTROL_CHAR_PAYLOAD)
            try:
                theirs = _oracle_decode(wire)
            except OracleRejected as exc:
                raise AssertionError(
                    f"CR-MDB-122 §S4: Crucible's installed decoder REJECTED Model B's "
                    f"encoding of control characters ({exc}); emitted:\n{wire}"
                ) from exc
            self.assertEqual(
                theirs, CONTROL_CHAR_PAYLOAD,
                f"CR-MDB-122 §S4: Crucible's installed decoder must read every control "
                f"character back unchanged from:\n{wire}",
            )

    def _assert_recorded_envelopes_decode_as_crucibles_decoder_reads_them(self):
        """CR-MDB-122 AC1: each recorded envelope decodes, through Model B's codec, to what
        Crucible's installed decoder reads from it."""
        envelopes = _scope_probe_envelopes()
        self.assertNotEqual(envelopes, [], f"no *.envelope under {SCOPE_PROBE_FIXTURES}")
        for envelope in envelopes:
            with self.subTest(oracle_fixture=envelope.stem):
                text = envelope.read_text(encoding="utf-8")
                theirs = _oracle_decode(text)
                ours = _decode_or_fail(
                    self._require_codec(), text, f"CR-MDB-122 AC1 ({envelope.name})"
                )
                self.assertEqual(
                    ours, theirs,
                    f"CR-MDB-122 AC1: Model B's decoder must read {envelope.name} exactly as "
                    f"Crucible's installed decoder does",
                )

    def _assert_quoted_keys_survive_crucibles_decoder(self, codec):
        """CR-MDB-122 AC4: Model B's encoding of a non-identifier key, in every §S4
        position, decodes back to the same dict through Crucible's installed decoder."""
        with self.subTest(oracle="quoted keys (§S4)"):
            wire = codec.encode(QUOTED_KEY_PAYLOAD)
            try:
                theirs = _oracle_decode(wire)
            except OracleRejected as exc:
                raise AssertionError(
                    f"CR-MDB-122 AC4: Crucible's installed decoder REJECTED Model B's "
                    f"encoding of non-identifier keys ({exc}); emitted:\n{wire}"
                ) from exc
            self.assertEqual(
                theirs, QUOTED_KEY_PAYLOAD,
                f"CR-MDB-122 AC4: Crucible's installed decoder must read every "
                f"non-identifier key back unchanged from:\n{wire}",
            )

    def test_s3_empty_list_headers_are_left_alone(self):
        """§S3/AC3 — `status`'s envelope is entirely `[0]` headers and already
        decodes. Asserted through the SUBPROCESS oracle so it is meaningful
        TODAY, then through Model B's codec so the cycle cannot regress it.
        A change to the empty form would be churn, not a fix.

        CR-MDB-052 §S1 item 1: `status` runs on a temp fixture repository, never on the live
        one, so its output no longer depends on the repository's worktrees or dirty state at
        run time."""
        self._require_oracle()
        with tempfile.TemporaryDirectory(prefix="mdb052-wf-status-") as tmp:
            result = _run_worktree_flow(_queue_only_project(Path(tmp)), ("status",))
        self.assertEqual(
            result.returncode, 0,
            f"status must exit 0, got {result.returncode}; "
            f"stderr:\n{result.stderr[:1000]}",
        )
        empty_headers = [
            line.strip() for line in result.stdout.splitlines()
            if line.strip().endswith("[0]:")
        ]
        self.assertNotEqual(
            empty_headers, [],
            "§S3/AC3: `status` must still emit `[0]` headers "
            "(`lanes[0]:`/`warnings[0]:`/`help[0]:`) — they are VALID and this "
            f"cycle must not touch them. stdout was:\n{result.stdout}",
        )
        try:
            before = _oracle_decode(result.stdout)
        except OracleRejected as exc:
            raise AssertionError(
                "§S3/AC3: `status`'s empty list headers decode cleanly against "
                f"Crucible's port TODAY and must keep doing so; got {exc} on:\n"
                f"{result.stdout}"
            ) from exc
        codec = self._require_codec()
        try:
            after = codec.decode(result.stdout)
        except Exception as exc:
            raise AssertionError(
                "§S3/AC3: `status` must ALSO decode with Model B's own codec "
                f"({type(exc).__name__}: {exc}); stdout was:\n{result.stdout}"
            ) from exc
        self.assertEqual(
            after, before,
            "§S3/AC3: Model B's decoder and the reference port must agree on "
            f"`status`; Model B read {after!r}, the port read {before!r}",
        )

    def test_s3_the_surviving_list_verb_decodes_on_a_queue_only_project(self):
        codec = self._require_codec()
        rejected = []
        with tempfile.TemporaryDirectory(prefix="mdb022-wf-") as tmp:
            project_dir = _queue_only_project(Path(tmp))
            for argv in WF_VERBS:
                label = " ".join(argv)
                result = _run_worktree_flow(project_dir, argv)
                try:
                    decoded = codec.decode(result.stdout)
                except Exception as exc:
                    rejected.append(
                        f"  {label}: {type(exc).__name__}: {exc} "
                        f"(exit={result.returncode})\n"
                        f"    stdout={result.stdout!r}\n"
                        f"    stderr={result.stderr[:400]!r}"
                    )
                    continue
                if "axi" not in decoded:
                    rejected.append(
                        f"  {label}: decoded but carries no top-level `axi` "
                        f"envelope (keys={list(decoded)})"
                    )
                    continue
                envelope = decoded["axi"]
                if envelope.get("verb") != argv[0]:
                    rejected.append(
                        f"  {label}: envelope must name its verb, got "
                        f"{envelope.get('verb')!r}"
                    )
        self.assertEqual(
            rejected, [],
            "§S3/AC7: `worktree-flow.py status` must "
            "emit stdout Model B's own decoder accepts on a project with "
            "no ChangeSet DB:\n" + "\n".join(rejected),
        )


# ------------------------------------------------------------------------------------------
# CR-MDB-122 — the decoder reads every TOON 4.1 shape Crucible's envelopes use (§S1, §S2),
# refuses the forms it does not support (§S3), and the encoder quotes a non-identifier key
# (§S4).
# ------------------------------------------------------------------------------------------

#: CR-MDB-122 §S4: a non-identifier key (outside `[A-Za-z_][A-Za-z0-9_.]*`) in every position —
#: a field, a nested object and the keys inside it, an array key, an empty array's key, a table
#: key and a table column — beside identifier keys, which stay bare.
QUOTED_KEY_PAYLOAD = {
    "axi": {
        "verb": "probe",
        "a:b": 1,
        "x y": {"p-q": "v", "#h": 2},
        "arr[1]": [1, 2],
        "e,mpty": [],
        "t-1": [{"c:1": 1, "d": "x"}, {"c:1": 2, "d": "y"}],
        'quote"key': "q",
        "1st": True,
        "dotted.ok_1": 3,
    }
}

#: The wire §S4 and R4 give for :data:`QUOTED_KEY_PAYLOAD`: each non-identifier key JSON-quoted,
#: identifier keys bare, and `key[0]:` still the empty-array form.
QUOTED_KEY_WIRE = "\n".join((
    "axi:",
    "  verb: probe",
    '  "a:b": 1',
    '  "x y":',
    '    "p-q": v',
    '    "#h": 2',
    '  "arr[1]"[2]: 1,2',
    '  "e,mpty"[0]:',
    '  "t-1"[2]{"c:1",d}:',
    "    1,x",
    "    2,y",
    '  "quote\\"key": q',
    '  "1st": true',
    "  dotted.ok_1: 3",
))


#: CR-MDB-122 §S4: a key and a value each holding a backspace, a form feed and another control
#: character, which JSON's escapes write `\b`, `\f` and `\u0001` but TOON §7.1 allows only as
#: `\uXXXX`.
CONTROL_CHAR_PAYLOAD = {"axi": {"verb": "probe", "k\b\f\x01ey": "v\b\f\x01al"}}

#: CR-MDB-122 S2 (FIX 455): values with Unicode whitespace at either end — a line separator, a
#: no-break space, a next-line and an ideographic space — as a scalar and as array items. A
#: decoder trims whitespace around a bare value, so each must go out quoted to round-trip.
BOUNDARY_WHITESPACE_PAYLOAD = {"axi": {
    "verb": "probe",
    "tail": "x\u2028",
    "head": "\u00a0x",
    "both": "\u3000x\u0085",
    "items": ["\u2028a", "b\u00a0"],
}}

#: The escapes TOON §7.1 allows inside a quoted key or value.
SPEC_ESCAPE = re.compile(r'\\(?:[\\"nrt]|u[0-9A-Fa-f]{4})')


def _non_spec_escapes(wire: str) -> list:
    """Every backslash sequence in ``wire`` that is not one of §7.1's escapes."""
    found, at = [], 0
    while (at := wire.find("\\", at)) != -1:
        match = SPEC_ESCAPE.match(wire, at)
        if match is None:
            found.append(wire[at:at + 2])
            at += 2
        else:
            at = match.end()
    return found


def _scope_probe_envelopes() -> list:
    return sorted(SCOPE_PROBE_FIXTURES.glob("*.envelope"))


def _decode_or_fail(codec, text: str, why: str):
    """``codec.decode`` of ``text``; any exception it raises is turned into a test FAILURE
    naming ``why``, so a shape the codec cannot read yet fails rather than errors."""
    try:
        return codec.decode(text)
    except Exception as exc:
        raise AssertionError(
            f"{why}: decode raised {type(exc).__name__}: {exc} on:\n{text}"
        ) from exc


def _names_line(message: str, text: str, line_no: int) -> bool:
    """True when ``message`` names line ``line_no`` of ``text``: by its 1-based number
    (`line 3`, `Line 3:`), or by quoting the line itself."""
    offending = text.split("\n")[line_no - 1].strip()
    return bool(re.search(rf"\bline {line_no}\b", message, re.IGNORECASE)) or offending in message


class _ModelBCodecTestCase(unittest.TestCase):
    """The CR-MDB-122 classes below reach Model B's codec through ``ToonCodecS2Test``'s
    ``_require_codec``, so a missing codec is a test FAILURE, not an attribute error."""

    _require_codec = ToonCodecS2Test._require_codec


class ToonRecordedEnvelopeDecodeTest(_ModelBCodecTestCase):
    """CR-MDB-122 AC1: the five recorded Crucible 0.5.0 envelopes decode to the reference
    decoder's output, committed beside each as ``<name>.expected.json``."""

    def test_each_recorded_envelope_decodes_to_the_reference_decoders_output(self):
        envelopes = _scope_probe_envelopes()
        self.assertNotEqual(envelopes, [], f"no *.envelope under {SCOPE_PROBE_FIXTURES}")
        for envelope in envelopes:
            with self.subTest(fixture=envelope.stem):
                expected_path = envelope.with_name(f"{envelope.stem}.expected.json")
                expected = json.loads(expected_path.read_text(encoding="utf-8"))
                decoded = _decode_or_fail(
                    self._require_codec(), envelope.read_text(encoding="utf-8"),
                    f"CR-MDB-122 AC1 ({envelope.name})",
                )
                self.assertEqual(
                    decoded, expected,
                    f"CR-MDB-122 AC1: {envelope.name} must decode to {expected_path.name}, "
                    "the reference decoder's output",
                )


class ToonQuotedKeyDecodeTest(_ModelBCodecTestCase):
    """CR-MDB-122 §S1: a double-quoted key ends at its closing quote, in every position, and
    quoted keys and values use TOON §7.1's escapes."""

    def _assert_decodes(self, cases):
        codec = self._require_codec()
        for label, text, expected in cases:
            with self.subTest(shape=label):
                self.assertEqual(
                    _decode_or_fail(codec, text, f"CR-MDB-122 §S1 ({label})"), expected,
                    f"CR-MDB-122 §S1 ({label}): decoded wrongly from:\n{text}",
                )

    def test_a_quoted_key_keeps_its_colon_brackets_braces_and_commas(self):
        self._assert_decodes((
            ("scalar field", '"a:b": 1', {"a:b": 1}),
            ("structural characters", '"x[1]{y},z": v', {"x[1]{y},z": "v"}),
            ("a key starting with a hash is not a comment", '"#k": 1', {"#k": 1}),
            ("nested object", '"n:1":\n  x: 1\n  "y:2": 2', {"n:1": {"x": 1, "y:2": 2}}),
            ("inline array", '"a:b"[2]: 1,2', {"a:b": [1, 2]}),
            ("empty array, canonical", '"a:b": []', {"a:b": []}),
            ("empty array, legacy header", '"a:b"[0]:', {"a:b": []}),
            ("list array header", '"a:b"[2]:\n  - x\n  - y', {"a:b": ["x", "y"]}),
            ("table header and quoted column", '"t-1"[1]{"c:1",d}:\n  1,2',
             {"t-1": [{"c:1": 1, "d": 2}]}),
            ("comma and brace inside a quoted column", 't[1]{"a,b","c}d"}:\n  1,2',
             {"t": [{"a,b": 1, "c}d": 2}]}),
            ("the scope-probe suite map",
             'suites:\n  "test:client-unit"[1]: tests/client/unit/**\n'
             '  "test:unit"[1]: tests/unit/**',
             {"suites": {"test:client-unit": ["tests/client/unit/**"],
                         "test:unit": ["tests/unit/**"]}}),
        ))

    def test_a_quoted_key_is_the_first_field_on_a_list_item_hyphen_line(self):
        self._assert_decodes((
            ("scalar first field", 'k[1]:\n  - "a:b": 1\n    c: 2',
             {"k": [{"a:b": 1, "c": 2}]}),
            ("inline array first field", 'k[1]:\n  - "a:b"[2]: 1,2\n    c: 2',
             {"k": [{"a:b": [1, 2], "c": 2}]}),
            ("table first field", 'k[1]:\n  - "t:1"[1]{x,"y:z"}:\n      1,2\n    b: 3',
             {"k": [{"t:1": [{"x": 1, "y:z": 2}], "b": 3}]}),
        ))

    def test_quoted_keys_and_values_use_the_spec_escapes(self):
        self._assert_decodes((
            ("escapes in a key and a value",
             '"a\\"b\\\\c": "x\\\\y\\nz\\r\\t\\u00e9\\""',
             {'a"b\\c': 'x\\y\nz\r\t\u00e9"'}),
            ("escaped quote in a table column and an array key",
             '"q\\"1"[1]{"c\\"d",e}:\n  "v\\tw",2',
             {'q"1': [{'c"d': "v\tw", "e": 2}]}),
            ("a value escape alone", 'a: "line\\nbreak"', {"a": "line\nbreak"}),
        ))


class ToonListItemDecodeTest(_ModelBCodecTestCase):
    """CR-MDB-122 §S2: an array written as `- ` lines decodes each item — an object whose first
    field sits on the hyphen line, a bare `-`, a primitive, or a keyless inner array — and its
    declared length counts items, not lines. The empty block, `key: []` and the legacy bare-item
    list keep decoding as they do today."""

    def _assert_decodes(self, cases):
        codec = self._require_codec()
        for label, text, expected in cases:
            with self.subTest(shape=label):
                self.assertEqual(
                    _decode_or_fail(codec, text, f"CR-MDB-122 §S2 ({label})"), expected,
                    f"CR-MDB-122 §S2 ({label}): decoded wrongly from:\n{text}",
                )

    def test_an_object_item_has_its_first_field_on_the_hyphen_line_and_siblings_at_plus_two(self):
        self._assert_decodes((
            ("two objects", "k[2]:\n  - a: 1\n    b: x\n  - a: 2\n    b: y",
             {"k": [{"a": 1, "b": "x"}, {"a": 2, "b": "y"}]}),
            ("a sibling opens its own scope at plus four", "k[1]:\n  - a: 1\n    o:\n      x: 1",
             {"k": [{"a": 1, "o": {"x": 1}}]}),
            ("nested under a field", "r:\n  k[1]:\n    - a: 1\n      b: 2",
             {"r": {"k": [{"a": 1, "b": 2}]}}),
        ))

    def test_a_scope_the_first_field_opens_sits_at_plus_four(self):
        self._assert_decodes((
            ("nested object", "k[1]:\n  - a:\n      x: 1\n    b: 2",
             {"k": [{"a": {"x": 1}, "b": 2}]}),
            ("list array", "k[1]:\n  - a[2]:\n      - 1\n      - 2\n    b: 2",
             {"k": [{"a": [1, 2], "b": 2}]}),
            ("table", "k[1]:\n  - t[2]{x,y}:\n      1,2\n      3,4\n    b: 3",
             {"k": [{"t": [{"x": 1, "y": 2}, {"x": 3, "y": 4}], "b": 3}]}),
            ("a line at plus two is a sibling, not the first field's child",
             "k[1]:\n  - a:\n    x: 1", {"k": [{"a": {}, "x": 1}]}),
        ))

    def test_a_bare_hyphen_is_an_empty_object(self):
        self._assert_decodes((
            ("bare hyphen then an object", "k[2]:\n  -\n  - a: 1", {"k": [{}, {"a": 1}]}),
        ))

    def test_a_hyphen_line_is_a_primitive_unless_an_unquoted_colon_or_header_follows(self):
        self._assert_decodes((
            ("quoted primitive against a quoted-key object", 'k[2]:\n  - "a:b"\n  - "a:b": 1',
             {"k": ["a:b", {"a:b": 1}]}),
            ("typed primitives", 'k[4]:\n  - 1\n  - true\n  - hello\n  - "4"',
             {"k": [1, True, "hello", "4"]}),
        ))

    def test_a_keyless_header_on_a_hyphen_line_is_an_inner_array(self):
        self._assert_decodes((
            ("inline and empty inner arrays", "k[3]:\n  - [2]: 1,2\n  - []\n  - [0]:",
             {"k": [[1, 2], [], []]}),
            ("an inner list at plus two", "k[1]:\n  - [2]:\n    - a: 1\n    - 3",
             {"k": [[{"a": 1}, 3]]}),
            ("inner lists, recursively", "k[2]:\n  - [1]:\n    - [2]:\n      - x\n      - y\n  - z",
             {"k": [[["x", "y"]], "z"]}),
        ))

    def test_extra_spaces_after_the_hyphen_are_tolerated(self):
        self._assert_decodes((
            ("object and primitive", "k[2]:\n  -   a: 1\n    b: 2\n  -  x",
             {"k": [{"a": 1, "b": 2}, "x"]}),
        ))

    def test_the_declared_length_counts_items_not_lines(self):
        self._assert_decodes((
            ("two items over four lines", "k[2]:\n  - a: 1\n    b: 2\n    c: 3\n  - a: 4",
             {"k": [{"a": 1, "b": 2, "c": 3}, {"a": 4}]}),
        ))
        for label, text in (
            ("three declared, two items on three lines", "k[3]:\n  - a: 1\n    b: 2\n  - a: 3"),
            ("one declared, two items", "k[1]:\n  - a: 1\n  - a: 2"),
        ):
            with self.subTest(mismatch=label):
                with self.assertRaises(ValueError, msg=f"CR-MDB-122 §S2: {label}:\n{text}"):
                    self._require_codec().decode(text)

    def test_the_empty_block_empty_array_and_legacy_bare_items_decode_as_before(self):
        self._assert_decodes((
            ("empty text", "", {}),
            ("blank lines only", "\n  \n", {}),
            ("empty nested block", "suites:\nfull: []", {"suites": {}, "full": []}),
            ("canonical empty array", "key: []", {"key": []}),
            ("legacy empty-array header", "key[0]:", {"key": []}),
            ("legacy bare-item list", "k[2]:\n  x\n  y", {"k": ["x", "y"]}),
        ))


class ToonUnsupportedFormRaisesTest(_ModelBCodecTestCase):
    """CR-MDB-122 §S3: each form the decoder does not support raises ``ValueError`` naming the
    line, instead of decoding to something else."""

    def _assert_raises_naming_line(self, cases):
        for label, text, line_no in cases:
            with self.subTest(form=label):
                with self.assertRaises(
                    ValueError, msg=f"CR-MDB-122 §S3 ({label}) must raise on:\n{text}"
                ) as ctx:
                    self._require_codec().decode(text)
                message = str(ctx.exception)
                self.assertTrue(
                    _names_line(message, text, line_no),
                    f"CR-MDB-122 §S3 ({label}): the ValueError must name line {line_no}; "
                    f"got {message!r} for:\n{text}",
                )

    def test_a_bracket_declaring_another_delimiter_raises(self):
        self._assert_raises_naming_line((
            ("pipe", "a: 1\nk[2|]: x|y", 2),
            ("tab", "a: 1\nk[2\t]: x\ty", 2),
            ("pipe table", "a: 1\nt[1|]{x|y}:\n  1|2", 2),
        ))

    def test_a_pipe_inside_a_quoted_value_does_not_raise(self):
        for label, text, expected in (
            ("scalar", 'a: "x|y"', {"a": "x|y"}),
            ("inline array item", 'k[2]: "p|q",r', {"k": ["p|q", "r"]}),
            ("table cell", 't[1]{a,b}:\n  "x|y",2', {"t": [{"a": "x|y", "b": 2}]}),
        ):
            with self.subTest(position=label):
                self.assertEqual(
                    _decode_or_fail(self._require_codec(), text, f"CR-MDB-122 §S3 ({label})"),
                    expected,
                )

    def test_a_keyed_table_raises(self):
        self._assert_raises_naming_line((
            ("comma", "a: 1\nk[2:]{x,y}:\n  p: 1,2\n  q: 3,4", 2),
            ("pipe", "a: 1\nk[2:|]{x|y}:\n  p: 1|2\n  q: 3|4", 2),
            ("tab", "a: 1\nk[2:\t]{x\ty}:\n  p: 1\t2\n  q: 3\t4", 2),
        ))

    def test_a_nested_field_group_raises(self):
        self._assert_raises_naming_line((
            ("nested group", "a: 1\nk[1]{x,y{z}}:\n  1,2", 2),
        ))

    def test_a_comment_line_raises(self):
        self._assert_raises_naming_line((
            ("root comment", "a: 1\n# note: x\nb: 2", 2),
            ("indented comment", "o:\n  # note: x\n  y: 1", 2),
        ))

    def test_a_root_array_keyless_header_or_primitive_raises(self):
        self._assert_raises_naming_line((
            ("root inline array", "[2]: 1,2", 1),
            ("root list array", "[2]:\n  - 1\n  - 2", 1),
            ("root table", "[1]{a,b}:\n  1,2", 1),
            ("root empty header", "[0]:", 1),
            ("root quoted primitive", '"a: b"', 1),
            ("root number", "42", 1),
        ))

    def test_a_line_indented_deeper_than_its_scope_allows_raises(self):
        self._assert_raises_naming_line((
            ("under a scalar field", "a: 1\n  b: 2", 2),
            ("inside a nested object", "a:\n  b: 1\n      c: 2", 3),
            ("a list item's sibling at plus four", "k[1]:\n  - a: 1\n      b: 2", 3),
        ))

    def test_a_tab_in_indentation_raises(self):
        self._assert_raises_naming_line((
            ("a tab alone", "a:\n\tb: 1", 2),
            ("a tab after spaces", "a:\n  \tb: 1", 2),
            ("a tab before a list item", "k[1]:\n\t- x", 2),
        ))

    def test_a_duplicate_sibling_key_raises(self):
        self._assert_raises_naming_line((
            ("root", "a: 1\nb: 2\na: 3", 3),
            ("nested object", "o:\n  x: 1\n  x: 2", 3),
            ("list item object", "k[1]:\n  - x: 1\n    x: 2", 3),
            ("table field name", "a: 1\nt[1]{x,x}:\n  1,2", 2),
            ("quoted table field name", 'a: 1\nt[1]{x,"x"}:\n  1,2', 2),
        ))

    def test_an_escape_outside_the_spec_raises(self):
        self._assert_raises_naming_line((
            ("unknown escape in a value", 'a: 1\nb: "x\\qy"', 2),
            ("solidus escape", 'a: 1\nb: "x\\/y"', 2),
            ("backspace escape", 'a: 1\nb: "x\\by"', 2),
            ("form-feed escape in an array item", 'a: 1\nk[1]: "x\\fy"', 2),
            ("lone surrogate", 'a: 1\nb: "\\ud800"', 2),
            ("unknown escape in a key", 'a: 1\n"k\\qk": 1', 2),
        ))

    def test_a_character_after_a_closing_quote_raises(self):
        self._assert_raises_naming_line((
            ("scalar value", 'a: 1\nb: "x" y', 2),
            ("key", 'a: 1\n"k"z: 1', 2),
            ("inline array item", 'a: 1\nk[2]: "x"y,z', 2),
            ("table cell", 'a: 1\nt[1]{p,q}:\n  "x"y,2', 3),
        ))


class ToonQuotedKeyEncodeTest(_ModelBCodecTestCase):
    """CR-MDB-122 §S4: the encoder JSON-quotes every key outside `[A-Za-z_][A-Za-z0-9_.]*` — a
    field key, an array or table key and a table column — and the text it writes decodes back
    to the same dict. `key[0]:` stays its empty-array form (R4)."""

    def test_a_non_identifier_key_is_quoted_in_every_position(self):
        self.assertEqual(
            self._require_codec().encode(QUOTED_KEY_PAYLOAD), QUOTED_KEY_WIRE,
            "CR-MDB-122 §S4: each non-identifier key must be JSON-quoted, identifier keys bare",
        )

    def test_a_non_identifier_key_round_trips_through_model_bs_decoder(self):
        wire = self._require_codec().encode(QUOTED_KEY_PAYLOAD)
        self.assertEqual(
            _decode_or_fail(self._require_codec(), wire, "CR-MDB-122 AC4"), QUOTED_KEY_PAYLOAD,
            f"CR-MDB-122 AC4: every non-identifier key must survive the round trip; wire:\n{wire}",
        )


class ToonEncoderEscapeTest(_ModelBCodecTestCase):
    """CR-MDB-122 §S4: the encoder writes only §7.1's escapes, in keys and values alike — any
    other control character is written `\\uXXXX` — so everything it emits decodes back."""

    def test_control_characters_in_a_key_and_a_value_are_written_with_spec_escapes_only(self):
        wire = self._require_codec().encode(CONTROL_CHAR_PAYLOAD)
        self.assertEqual(
            _non_spec_escapes(wire), [],
            f"CR-MDB-122 §S4: only §7.1's escapes may be written (no \\b, no \\f); wire:\n{wire}",
        )
        raw_controls = [char for char in wire if ord(char) < 0x20 and char != "\n"]
        self.assertEqual(
            raw_controls, [],
            f"CR-MDB-122 §S4: a control character is escaped, never written raw; wire:\n{wire}",
        )
        self.assertEqual(len(wire.splitlines()), 3, f"one line per field; wire:\n{wire}")

    def test_unicode_whitespace_at_a_values_end_round_trips_through_model_bs_decoder(self):
        codec = self._require_codec()
        wire = codec.encode(BOUNDARY_WHITESPACE_PAYLOAD)
        self.assertEqual(
            _decode_or_fail(codec, wire, "CR-MDB-122 S2"), BOUNDARY_WHITESPACE_PAYLOAD,
            f"CR-MDB-122 S2: whitespace at a value's end must survive the round trip; wire:\n{wire}",
        )

    def test_a_value_with_unicode_whitespace_at_its_end_is_quoted_and_inside_it_stays_bare(self):
        codec = self._require_codec()
        for value, line in (
            ("x\u2028", 'a: "x\u2028"'),
            ("\u00a0x", 'a: "\u00a0x"'),
            ("in\u2028side", "a: in\u2028side"),
        ):
            with self.subTest(value=value):
                self.assertEqual(codec.encode({"a": value}), line)

    def test_control_characters_in_a_key_and_a_value_round_trip_through_model_bs_decoder(self):
        wire = self._require_codec().encode(CONTROL_CHAR_PAYLOAD)
        self.assertEqual(
            _decode_or_fail(self._require_codec(), wire, "CR-MDB-122 §S4"), CONTROL_CHAR_PAYLOAD,
            f"CR-MDB-122 §S4: every control character must survive the round trip; wire:\n{wire}",
        )


if __name__ == "__main__":
    unittest.main()
