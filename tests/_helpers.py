"""Shared test helpers (CR-MDB-032).

``installed_crucible_file`` resolves an installed Crucible client file through Crucible's
manifest ``~/.crucible/crucible-clients.json`` — the one sanctioned out-of-repo dependency
(standing rule 2026-09-18). No test reaches a personal Crucible checkout (CR-MDB-032 §S1): a
test that needs an installed client resolves it here and SKIPS, naming the manifest, when the
manifest, its entry or the file is missing.

Every other helper here is one that several test modules used to define privately with an
identical body (CR-MDB-032 §S3); a module imports it under its old local name. Where two
look-alikes behave differently they stay two helpers — ``read_text`` (strict UTF-8) and
``read_text_lenient`` (undecodable bytes replaced) are not one function.

Stdlib only.
"""

import ast
import contextlib
import hashlib
import importlib.machinery
import importlib.util
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
import textwrap
from pathlib import Path

from tests.pi_capability_sandbox import with_agent_dir

REPO_ROOT = Path(__file__).resolve().parent.parent

#: How every skip reason spells the manifest, so a reader can find it on any machine.
CRUCIBLE_MANIFEST_SPELLING = "~/.crucible/crucible-clients.json"

#: CR-MDB-060 §S1.1 — each stack's orchestrator notes: the stack-skill reference each memory
#: template became (moved with ``git mv``, its headings unchanged), relative to the repository.
ORCHESTRATION_REFERENCES = {
    "arduino": "generator/skills/arduino-stack/references/orchestration.md",
    "java": "generator/skills/java-stack/references/orchestration.md",
    "rust": "generator/skills/rust-stack/references/orchestration.md",
}
#: CR-MDB-060 §S1.1 — the file-move map: each retired memory template -> its reference.
ORCHESTRATION_TEMPLATE_MOVES = {
    f"skills-src/memory-templates/{stack}-orchestration.md": reference
    for stack, reference in ORCHESTRATION_REFERENCES.items()
}

#: CR-MDB-119 §S2 — where ``init`` and ``agents`` render the ``scope-probing`` stack skill.
SCOPE_PROBING_SKILL_REL = ".agents/skills/scope-probing/SKILL.md"

#: CR-MDB-119 §S4 — learning a tool by running it: one sentence, the same wherever it appears (the
#: rendered project ``AGENTS.md`` and every generated agent definition). Compared on text passed
#: through :func:`one_spaced`, since a markdown render may wrap it across lines.
TOOL_LEARNING_RULE = (
    "An axi CLI, a harness extension's tool or an MCP tool is learned by calling it and following "
    "what it answers (its `--help`, and its envelope's `error`, `help[]` and `warnings`); its "
    "source, its checkout and its installed package directory are never read; a tool that is not "
    "installed is reported to the user."
)


def one_spaced(text: str) -> str:
    """``text`` with every whitespace run collapsed to one space, backticks and all else kept, so a
    sentence a markdown render wraps across lines reads as one line (CR-MDB-119 §S4)."""
    return re.sub(r"\s+", " ", text)

#: The generator's stack files and agent templates, as ``rendered_definition`` reads them.
GENERATOR_STACKS_DIR = REPO_ROOT / "generator" / "stacks"
GENERATOR_TEMPLATES_DIR = REPO_ROOT / "generator" / "templates"


def rendered_definition(stack: str, role: str) -> str:
    """One definition rendered in memory from today's stack file and templates."""
    from modelb_axi import agents

    return agents.render(
        stack, role, agents.load_stack_params(GENERATOR_STACKS_DIR, stack), GENERATOR_TEMPLATES_DIR
    )


@contextlib.contextmanager
def rendered_project_agents(stacks):
    """Yield the Pi agent directory ``modelb-axi agents`` renders for ``stacks`` (CR-MDB-094 §S6).

    The render is the verb's own call, ``agents.render_project``, on the ``pi`` harness with
    lean-ctx recorded present and no capability recorded absent (the form ``generator/build.py``
    writes), from today's ``generator/`` templates and stack files, into a fresh ``tempfile``
    project. Nothing is written outside that directory, no operator state is read, and the
    directory is removed on exit."""
    from modelb_axi import agents

    with tempfile.TemporaryDirectory(prefix="mdb-agents-render-") as tmp:
        project = Path(tmp)
        agents.render_project(project, list(stacks), ["pi"], GENERATOR_TEMPLATES_DIR,
                              GENERATOR_STACKS_DIR, report={}, lean_ctx=True)
        yield project / agents.PROJECT_AGENT_DIRS["pi"]


def installed_crucible_file(stack: str, sibling: str | None = None) -> tuple:
    """``(path, "")`` for the installed client ``clients[stack]`` listed in Crucible's manifest,
    or — when ``sibling`` is given — for the file of that name beside it (the installed clients
    directory also ships ``toon.py``). ``(None, reason)`` when anything is missing; ``reason``
    names ``~/.crucible/crucible-clients.json`` and what was missing, ready for ``skipTest``.

    Manifest paths are used as written: Crucible's installer records absolute paths.
    """
    manifest = Path.home() / ".crucible" / "crucible-clients.json"
    if not manifest.is_file():
        return None, f"{CRUCIBLE_MANIFEST_SPELLING} is absent ({manifest}); no installed Crucible client to use"
    try:
        data = json.loads(manifest.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        return None, f"{CRUCIBLE_MANIFEST_SPELLING} is unreadable ({type(exc).__name__}: {exc})"
    clients = data.get("clients") if isinstance(data, dict) else None
    entry = clients.get(stack) if isinstance(clients, dict) else None
    if not isinstance(entry, str) or not entry:
        return None, f"{CRUCIBLE_MANIFEST_SPELLING} lists no clients[{stack!r}] entry"
    client = Path(entry)
    target = client.parent / sibling if sibling else client
    if not target.is_file():
        what = f"{sibling} beside clients[{stack!r}]" if sibling else f"clients[{stack!r}]"
        return None, f"{CRUCIBLE_MANIFEST_SPELLING} names {what}, but {target} is not a file"
    return target, ""


# ------------------------------------------------------------------ file reads ----

def read_text(path: Path) -> str:
    """``path`` as strict UTF-8 text (a decode error raises)."""
    return path.read_text(encoding="utf-8")


def read_text_lenient(path: Path) -> str:
    """``path`` as UTF-8 text with undecodable bytes replaced (never raises on encoding)."""
    return path.read_text(encoding="utf-8", errors="replace")


def unchanged_text(text: str) -> str:
    """``text`` itself, unchanged -- the identity used where a text transform is expected: the
    whole file as a rule's region, or a rule unit kept raw (unnormalised)."""
    return text


def sha256_text(text: str) -> str:
    """The hex sha256 of ``text`` encoded as UTF-8 -- computed test-side, never through
    production's own hashing helper."""
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def sha256_bytes(data: bytes) -> str:
    """The hex sha256 of the raw ``data`` -- computed test-side, never through production's own
    hashing helper. Distinct from :func:`sha256_text`, which encodes a ``str`` first."""
    return hashlib.sha256(data).hexdigest()

def files_under(dir_path: Path):
    """Yield all regular files under dir_path (recursive). Empty if dir absent."""
    if not dir_path.is_dir():
        return
    for root, _dirs, files in os.walk(dir_path):
        for name in files:
            yield Path(root) / name


def files_containing(dir_path: Path, needle: str):
    """Return sorted relative paths of files under dir_path whose content contains needle."""
    hits = []
    for f in files_under(dir_path):
        try:
            content = read_text_lenient(f)
        except (UnicodeDecodeError, OSError):
            continue
        if needle in content:
            hits.append(str(f.relative_to(dir_path)))
    return sorted(hits)


#: The wave-2 archive the retired-content moves landed in.
ARCHIVE_WAVE2 = REPO_ROOT / "archive" / "wave2"


def archive_has_content_move(name: str, anchor: str) -> bool:
    """True if some file under archive/wave2/ has `name` as a path component
    (or matching filename) and its content contains `anchor` -- tolerant of
    exact archival layout (flat file vs mirrored subdirectory) while still
    proving it is a REAL content-preserving copy, not a stub."""
    for f in files_under(ARCHIVE_WAVE2):
        if name not in f.parts and f.name != name:
            continue
        try:
            content = read_text_lenient(f)
        except (UnicodeDecodeError, OSError):
            continue
        if anchor in content:
            return True
    return False


# ------------------------------------------------------------------ AXI envelopes ----

def decode_axi(stdout: str) -> dict:
    """The ``axi`` mapping of a TOON envelope printed on stdout, decoded with the package's OWN
    codec; ``{}`` when stdout is not an envelope (the caller's assertions then report it)."""
    from modelb_axi.toon import decode
    try:
        return decode(stdout).get("axi", {})
    except Exception:  # noqa: BLE001 -- a non-envelope stdout fails the caller's asserts
        return {}


def decode_envelope(stdout: str) -> dict:
    """Decode a ``modelb_axi`` TOON envelope printed on stdout, whole, using the package's OWN
    codec (a decode error raises)."""
    from modelb_axi.toon import decode
    return decode(stdout)


# ------------------------------------------------------------------ markdown ----

def split_frontmatter(content: str):
    """Split a markdown file into (frontmatter, body) on the '---'
    delimiters. Returns ("", content) if there is no well-formed '---'
    frontmatter block."""
    lines = content.splitlines()
    if not lines or lines[0].strip() != "---":
        return "", content
    for idx in range(1, len(lines)):
        if lines[idx].strip() == "---":
            frontmatter = "\n".join(lines[1:idx])
            body = "\n".join(lines[idx + 1:])
            return frontmatter, body
    return "", content


def md_section(content: str, heading_prefix: str, stop_prefix: str = "## ") -> str:
    """The Markdown section whose heading line starts with
    ``heading_prefix``, up to (not including) the next line starting with
    ``stop_prefix`` -- by default the next ``## `` heading; ``stop_prefix="#"``
    stops at the next heading of any level (a ``### `` subsection). ``""``
    when no such heading exists."""
    out: list[str] = []
    inside = False
    for line in content.splitlines():
        if not inside and line.startswith(heading_prefix):
            inside = True
            out.append(line)
            continue
        if inside and line.startswith(stop_prefix):
            break
        if inside:
            out.append(line)
    return "\n".join(out)


# MIGRATED at CR-MDB-093 (§S4): from tests/test_agent_definition_rules.py, unchanged; shared with
# tests/test_suite_hygiene.py and tests/test_stack_reference_material.py.
def retired_phrases(text: str, phrases: tuple[str, ...]) -> list[str]:
    """Each of ``phrases`` that ``text`` says anywhere, headings included: case-insensitive, as
    whole words, with ``**`` and backticks dropped and whitespace (line breaks too) collapsed."""
    plain = re.sub(r"\s+", " ", text.replace("**", "").replace("`", ""))
    return [phrase for phrase in phrases
            if re.search(rf"(?<!\w){re.escape(phrase)}(?!\w)", plain, re.IGNORECASE)]


# MIGRATED at CR-MDB-079 (§S8.2): from tests/test_orchestrator_references.py, unchanged; shared with
# tests/test_stack_reference_material.py.
def provenance_header(text: str) -> str:
    """The leading ``#`` comment lines of a TOML file, joined."""
    lines = []
    for line in text.splitlines():
        if not line.startswith("#"):
            break
        lines.append(line)
    return "\n".join(lines)


def is_per_project_bundle(name: str) -> bool:
    """A bundle rendered into the project, never deployed at user scope: one the
    repository's ``generator/project-bundles.toml`` declares (CR-MDB-120 §S1)."""
    from modelb_axi import project_bundles

    return name in project_bundles.declared_bundles(REPO_ROOT)


def without_project_bundles(paths) -> list[str]:
    """``paths`` without any file under ``.agents/skills/<name>/`` for a per-project bundle the
    repository's ``generator/project-bundles.toml`` declares (CR-MDB-120 §S2.1)."""
    return [
        p for p in paths
        if not (Path(p).parts[:2] == (".agents", "skills") and len(Path(p).parts) > 2
                and is_per_project_bundle(Path(p).parts[2]))
    ]


def parse_env_file(path: Path) -> dict:
    """Minimal ``KEY=VALUE`` parser for an emitted ``.env``/``.env.local``
    (values may be bare or double-quoted; blank lines and ``#``-comments are
    skipped; ``{}`` when the file is absent) -- test-side only, no production
    coupling."""
    values: dict = {}
    if not path.is_file():
        return values
    for line in path.read_text(encoding="utf-8").splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#") or "=" not in stripped:
            continue
        key, _, raw_value = stripped.partition("=")
        value = raw_value.strip()
        if len(value) >= 2 and value[0] == value[-1] == '"':
            value = value[1:-1]
        values[key.strip()] = value
    return values


# ------------------------------------------------------------------ fixtures ----

def run_module(*args, env_overrides=None, timeout=15, stdin=subprocess.DEVNULL):
    """Invoke `python -m modelb_axi <args>` with the repo root on
    PYTHONPATH (mirrors tests/test_installer.py's `_run_module`), so a
    not-yet-existing subcommand surfaces as a clean subprocess-level
    argparse failure instead of an in-process error."""
    env = dict(os.environ)
    existing_pp = env.get("PYTHONPATH", "")
    env["PYTHONPATH"] = str(REPO_ROOT) + (os.pathsep + existing_pp if existing_pp else "")
    if env_overrides:
        env.update(env_overrides)
    # CR-MDB-037 migration: init now reads Pi's trust.json and settings
    # from the agent dir (§S4) -- pin PI_CODING_AGENT_DIR to a sandbox so
    # no run reads the real ~/.pi.
    env.update(with_agent_dir(env_overrides))
    cmd = [sys.executable, "-m", "modelb_axi", *args]
    return subprocess.run(
        cmd, capture_output=True, text=True, timeout=timeout, stdin=stdin, env=env,
    )


def write_install_toml(home: str, harnesses=("pi",)) -> Path:
    """Valid install.toml fixture -- the seam §S2 reads the installed
    harness set from (DN-scaffold-packaging.md §3). Records
    ``hooks_scripts_dir`` as every install after CR-MDB-033 §S1 does,
    pointed at the sandbox (never the real home), and deploys every hook script there
    (:func:`deploy_hook_scripts`), as the installer does (CR-MDB-062 §S8)."""
    harnesses_toml = ", ".join(f'"{h}"' for h in harnesses)
    hooks_scripts_dir = deploy_hook_scripts(Path(home) / ".agents" / "hooks" / "scripts")
    install_toml = Path(home) / "install.toml"
    install_toml.write_text(
        "[install]\n"
        'version = "0.1.0"\n'
        f"harnesses = [{harnesses_toml}]\n"
        'asset_root = "/tmp/does-not-matter-for-this-test"\n'
        f'hooks_scripts_dir = "{hooks_scripts_dir}"\n'
        "\n"
        "[deps]\n"
        'uv = "present"\n'
        "\n"
        "[files]\n",
        encoding="utf-8",
    )
    return install_toml

def write_executable(bin_dir, name: str, body: str) -> Path:
    """Write an executable script fixture at ``bin_dir/name`` (mode 0755) and return its path --
    the seam for fake ``uv``/``sandesh``/``pi`` binaries on an isolated tmp ``PATH``."""
    path = Path(bin_dir) / name
    path.write_text(body, encoding="utf-8")
    path.chmod(0o755)
    return path


def client_source(key: str, log_path: Path, envelope: str) -> str:
    """An executable fixture client: logs its key + argv to ``log_path``, prints
    ``envelope``, exits 0."""
    return (
        f"#!{sys.executable}\n"
        "import json, sys\n"
        f"with open({str(log_path)!r}, 'a', encoding='utf-8') as fh:\n"
        f"    fh.write(json.dumps({{'key': {key!r}, 'argv': sys.argv[1:]}}) + '\\n')\n"
        f"print({envelope!r})\n"
    )

# ------------------------------------------------------------------ hook scripts ----

#: The repo's hook protocol scripts — the real scripts a hook test runs.
HOOK_SCRIPTS_DIR = REPO_ROOT / "hooks-src" / "scripts"

def deploy_hook_scripts(store) -> Path:
    """Copy every ``hooks-src/scripts/*`` into the sandbox store ``store`` (created if absent)
    with mode 0755 and return ``store`` — the deployed hook-script store an install fixture's
    ``hooks_scripts_dir`` names, so an ``init`` driven against it finds every script it would
    wire as an executable file (CR-MDB-062 §S7/§S8). Test infrastructure: the real store is
    the installer's."""
    store = Path(store)
    store.mkdir(parents=True, exist_ok=True)
    for source in sorted(HOOK_SCRIPTS_DIR.iterdir()):
        if source.is_file():
            dest = store / source.name
            shutil.copyfile(source, dest)
            dest.chmod(0o755)
    return store


#: CR-MDB-082 §S3.1 — the hook wiring's first-line ownership markers, minus the sha256 hex of
#: the rest of the text (and, for ``hooks/README.md``, the comment's close).
HOOK_MARKER_TS = "// generated by modelb-axi (Model B hooks); sha256 "
HOOK_MARKER_TOML = "# generated by modelb-axi (Model B hooks); sha256 "
HOOK_MARKER_README = "<!-- generated by modelb-axi (Model B hooks); sha256 "
HOOK_MARKER_README_CLOSE = " -->"
#: §S3.1 — a hook instance's second line, under its marker.
HOOK_INSTANCE_SCHEMA_LINE = "# neutral hook schema v1 (see the installation's hooks-src/schema.md)."
#: §S3.1 — the lines ``hooks/README.md`` opens with, after its marker.
HOOKS_README_OPENING = (
    "# hooks \u2014 compiler report",
    "",
    "Rendered by `modelb-axi init` and `modelb-axi migrate`: neutral-schema",
    "instances under `hooks/instances/*.toml`, compiled per installed",
    "harness. Re-render with `modelb-axi migrate` \u2014 never hand-edit the",
    "compiled wiring.",
)
#: §S3.1 — the compiler report's trust note, ending without its parenthesised CR id.
HOOKS_README_TRUST_NOTE = (
    "pi loads .pi/extensions/*.ts only in a trusted project; `init`, `modelb-axi agents` and "
    "`modelb-axi migrate` record the project root as trusted in ~/.pi/agent/trust.json unless "
    "a saved `false` stands"
)
#: §S8.1/AC3 — a CR id, as no hook file, ``migrate`` stderr line or envelope string carries one.
CR_ID_PATTERN = re.compile(r"CR-[A-Z]+-\d+")


def hook_marker_line(rel: str, text: str) -> str:
    """The first line §S3.1 gives the hook file ``rel`` (``.pi/extensions/<c>.ts``,
    ``hooks/instances/<c>.toml`` or ``hooks/README.md``) whose whole text is ``text``: its kind's
    marker over the sha256 of everything after the first newline."""
    digest = hashlib.sha256(text.partition("\n")[2].encode("utf-8")).hexdigest()
    if rel.endswith(".ts"):
        return HOOK_MARKER_TS + digest
    if rel.endswith(".toml"):
        return HOOK_MARKER_TOML + digest
    return HOOK_MARKER_README + digest + HOOK_MARKER_README_CLOSE


def hook_instance_text(instance: dict) -> str:
    """The whole text §S3.1 gives ``hooks/instances/<command>.toml``: the marker, the schema
    line, then each field present in schema v1's order, strings quoted and integers bare."""
    lines = [HOOK_INSTANCE_SCHEMA_LINE]
    for field in ("event", "matcher", "command", "tier", "timeout", "fail_direction"):
        value = instance.get(field)
        if value is None:
            continue
        lines.append(f"{field} = {value}" if isinstance(value, int) else f'{field} = "{value}"')
    rest = "\n".join(lines) + "\n"
    return f"{HOOK_MARKER_TOML}{hashlib.sha256(rest.encode('utf-8')).hexdigest()}\n{rest}"


def hooks_readme_accounting(instances: list[dict]) -> str:
    """``hooks/README.md`` from ``## Neutral-schema instances`` on, for a Pi install wiring
    ``instances``: unchanged by §S3.1 apart from the trust note's dropped CR id."""
    commands = [instance["command"] for instance in instances]
    lines = ["## Neutral-schema instances (stack/mode-derived)", ""]
    lines += [f"- `{i['command']}` (event: {i['event']})" for i in instances]
    lines += ["", "## Per-harness accounting", "", "### pi", "",
              f"- wired hooks: {', '.join(commands)}",
              "- emitted files: " + ", ".join(f".pi/extensions/{c}.ts" for c in commands),
              f"- {HOOKS_README_TRUST_NOTE}", ""]
    return "\n".join(lines)


def run_hook(name: str, payload, *, cwd=None, timeout: int = 10,
             env=None) -> subprocess.CompletedProcess:
    """Run the REAL hook script ``hooks-src/scripts/<name>`` on the test's own interpreter with
    ``payload`` on stdin: a mapping or a list is sent as JSON, a ``str`` as written (so a test can
    send an unreadable payload). ``cwd`` is the script PROCESS's working directory, distinct from
    the payload's ``cwd`` field — a test pins it to prove a hook never falls back to its own.
    ``env``, when given, is the script's whole environment (a :func:`tool_env`, say); otherwise
    it inherits the test process's."""
    data = payload if isinstance(payload, str) else json.dumps(payload)
    return subprocess.run(
        [sys.executable, str(HOOK_SCRIPTS_DIR / name)], input=data, capture_output=True,
        text=True, timeout=timeout, cwd=cwd, env=env,
    )


def load_hook_module(name: str):
    """Load the REAL hook script ``hooks-src/scripts/<name>`` in process, as a fresh module, through
    ``importlib.machinery.SourceFileLoader`` (the file name has no ``.py``) with bytecode writing
    off for the load and restored after it, so no ``__pycache__`` lands under
    ``hooks-src/scripts/`` (CR-MDB-066 AC5). The module is not entered in ``sys.modules`` and its
    ``__name__`` is not ``"__main__"``, so loading runs no ``main``; each call is a new module, so
    no state a load leaves carries into the next."""
    path = HOOK_SCRIPTS_DIR / name
    loader = importlib.machinery.SourceFileLoader(f"modelb_hook_{name.replace('-', '_')}",
                                                  str(path))
    spec = importlib.util.spec_from_loader(loader.name, loader)
    if spec is None:
        raise ImportError(f"could not build a module spec for {path}")
    module = importlib.util.module_from_spec(spec)
    saved = sys.dont_write_bytecode
    sys.dont_write_bytecode = True
    try:
        loader.exec_module(module)
    finally:
        sys.dont_write_bytecode = saved
    return module


def build_tree(root, files=(), *, git=None) -> Path:
    """Build a project tree at ``root`` and return it. Each relative path in ``files`` becomes a
    small file, its parents created; a path ending in ``/`` becomes an empty directory. ``git`` is
    the git entry at ``root``: ``"dir"`` a ``.git`` directory (a clone), ``"file"`` a ``.git``
    file ``gitdir: …`` (a worktree's or a submodule's), ``None`` none."""
    root = Path(root)
    root.mkdir(parents=True, exist_ok=True)
    for rel in files:
        path = root / rel
        if rel.endswith("/"):
            path.mkdir(parents=True, exist_ok=True)
            continue
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("fixture\n", encoding="utf-8")
    if git == "dir":
        (root / ".git").mkdir(exist_ok=True)
    elif git == "file":
        (root / ".git").write_text("gitdir: ../.git/modules/fixture\n", encoding="utf-8")
    elif git is not None:
        raise ValueError(f"git must be 'dir', 'file' or None, not {git!r}")
    return root


def write_files(root, files) -> Path:
    """Write each ``{relative path: text}`` of ``files`` under ``root``, parents created, and
    return ``root`` -- the seam for a fixture tree whose files carry real content (a Cargo
    workspace's manifests and sources), where :func:`build_tree` writes placeholders."""
    root = Path(root)
    root.mkdir(parents=True, exist_ok=True)
    for rel, text in files.items():
        target = root / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text, encoding="utf-8")
    return root

# ------------------------------------------------------------------ the gitignore block ----

#: CR-MDB-094 §S1.2: the managed ``.gitignore`` block's start and end marker lines.
GITIGNORE_BLOCK_START = "# >>> modelb-axi: generated files, kept out of git"
GITIGNORE_BLOCK_END = "# <<< modelb-axi"

#: CR-MDB-094 §S1.1: each block line and the path it covers, in the block's order.
GITIGNORE_BLOCK_LINES = (
    ("/.pi", ".pi"),
    ("/.lean-ctx.toml", ".lean-ctx.toml"),
    ("/.lean-ctx/", ".lean-ctx"),
    (".env", ".env"),
)

#: CR-MDB-094 §S3.1: the four paths the ``# tracked:`` marker may name.
GITIGNORE_BLOCK_PATHS = tuple(path for _line, path in GITIGNORE_BLOCK_LINES)


def gitignore_block(tracked=()) -> str:
    """The managed ``.gitignore`` block as CR-MDB-094 §S1.1/§S1.2/§S3.1 state it, for the
    opted-out paths ``tracked``: the start marker; when ``tracked`` names any path, the
    ``# tracked: <path>, …`` line in the block's order; each block line whose path is not
    tracked; the end marker. Every line ends in a newline."""
    lines = [GITIGNORE_BLOCK_START]
    named = [path for path in GITIGNORE_BLOCK_PATHS if path in tracked]
    if named:
        lines.append("# tracked: " + ", ".join(named))
    lines += [line for line, path in GITIGNORE_BLOCK_LINES if path not in tracked]
    lines.append(GITIGNORE_BLOCK_END)
    return "\n".join(lines) + "\n"

# ------------------------------------------------------------------ permission patterns ----

def permission_pattern_action(rules: dict, value: str, *, home: str) -> str | None:
    """The action ``@gotgenes/pi-permission-system`` gives ``value`` under the pattern map
    ``rules`` (an ``external_directory_read`` map, say), as its ``wildcardMatch``
    (``src/policy/wildcard-matcher.ts``) decides it: a leading ``~`` expands to ``home``, ``*``
    matches any run of characters, ``/`` included, ``?`` exactly one, the whole value must match,
    and the LAST matching pattern in the map's order wins (``findCompiledWildcardMatch``).
    ``None`` when no pattern matches."""
    action = None
    for pattern, rule in rules.items():
        if pattern == "~" or pattern.startswith("~/"):
            pattern = home + pattern[1:]
        regex = ".*".join(re.escape(part).replace(r"\?", ".") for part in pattern.split("*"))
        if re.fullmatch(regex, value, re.S):
            action = rule
    return action

# ------------------------------------------------------------------ tool-script runs ----
#
# CR-MDB-078 §S4: a deployed tool script (``scripts/*``) runs as a subprocess of the test
# interpreter with the test process's environment, only ``PATH`` and git's configuration
# variables changed (§S4.1), so coverage measures it; the external programs on its ``PATH`` are
# the test's choice (§S4.2); git never reads the host's global or system configuration (§S4.3).
# CR-MDB-081 §S9 adds the tools' own variables, each set or cleared by the test and never
# inherited from the session, and a private ``TMPDIR`` set in the test process.

#: The tool scripts' directory in this repository.
TOOL_SCRIPTS_DIR = REPO_ROOT / "scripts"

#: Git's configuration variables every fixture-repository git call and every tool run carries:
#: the host's global and system git configuration excluded (CR-MDB-078 §S4.3).
GIT_ISOLATION_ENV = {"GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1"}

#: The host programs a tool run's ``PATH`` links, and the only ones (CR-MDB-078 §S4.2).
TOOL_PATH_PROGRAMS = ("git", "tar")

#: The tool scripts' own environment variables (CR-MDB-081 §S9): a tool run never inherits one
#: from the session; a test that needs one passes it to :func:`run_tool` as ``env``.
TOOL_OWN_ENV = ("WORKTREE_FLOW_PROJECT_DIR", "WF_TRACK", "WF_REQUEST_DIR", "SKILLGATE_SOON")

#: The identity a fixture repository commits as, written to its own config (CR-MDB-078 §S4.3).
FIXTURE_GIT_IDENTITY = {"user.name": "Fixture", "user.email": "fixture@example.invalid"}


def cargo_member_manifest(name: str) -> str:
    """A Cargo manifest whose ``[package]`` table names ``name`` -- the manifest a synthetic
    workspace's member carries in the rust tool tests (CR-MDB-078 §S1/§S2)."""
    return f'[package]\nname = "{name}"\nversion = "0.1.0"\nedition = "2021"\n'


def tool_bin_dir(bin_dir, stand_ins=None) -> Path:
    """Build ``bin_dir`` as a tool run's whole ``PATH`` and return it: a link to the host's
    ``git`` and ``tar`` alone, plus each ``{name: body}`` of ``stand_ins`` written with
    :func:`write_executable` -- so ``cargo``, ``cargo-machete`` and ``dot`` are present only as a
    test's stand-in, never the host's (CR-MDB-078 §S4.2). A stand-in named ``git`` or ``tar``
    takes that program's place: no host link is made for it (CR-MDB-081 §S8, a logging ``git``)."""
    bin_dir = Path(bin_dir)
    bin_dir.mkdir(parents=True, exist_ok=True)
    for program in TOOL_PATH_PROGRAMS:
        if program in (stand_ins or {}):
            continue
        host = shutil.which(program)
        if host is None:
            raise RuntimeError(f"fixture: {program} is not on the host PATH")
        os.symlink(Path(host).resolve(), bin_dir / program)
    for name, body in (stand_ins or {}).items():
        write_executable(bin_dir, name, body)
    return bin_dir


def tool_env(bin_dir, env=None) -> dict:
    """The test process's environment with ``PATH`` set to ``bin_dir`` alone, git's
    configuration isolated (CR-MDB-078 §S4.1) and every :data:`TOOL_OWN_ENV` variable cleared --
    then each ``{name: value}`` of ``env`` set, the only way a tool's own variable reaches a run
    (CR-MDB-081 §S9). Nothing else changed: ``TMPDIR`` is the test process's own, made private
    with :func:`use_private_tmpdir`."""
    run_env = dict(os.environ)
    for name in TOOL_OWN_ENV:
        run_env.pop(name, None)
    run_env["PATH"] = str(bin_dir)
    run_env.update(GIT_ISOLATION_ENV)
    run_env.update(env or {})
    return run_env


def logging_git(real_git: str, log: Path) -> str:
    """A ``git`` stand-in appending ``{argv, cwd}`` to ``log`` as one JSON line, then replacing
    itself with the host's ``real_git`` -- the run behaves as with real git, and the test reads
    every git call the tool made."""
    return (
        f"#!{sys.executable}\n"
        "import json, os, sys\n"
        f"with open({str(log)!r}, 'a', encoding='utf-8') as fh:\n"
        "    fh.write(json.dumps({'argv': sys.argv[1:], 'cwd': os.getcwd()}) + '\\n')\n"
        f"os.execv({real_git!r}, [{real_git!r}, *sys.argv[1:]])\n"
    )


# ------------------------------------------------------------------ the gh sandbox ----
# Lifted from ``tests.test_release_check`` at CR-MDB-115 (its acceptance criteria: "every `gh`
# test runs in test_release_check's sandbox, lifted into tests/_helpers.py if a second module
# needs it"). A run's whole ``PATH`` is ONE directory holding a ``git`` and a ``python3`` shim,
# an argv-logging ``gh`` stub and, when a test installs it, an ``ssh`` stub -- so a real ``gh``
# is unreachable.

#: What ``ssh`` prints on stderr with its stdin closed (CR-MDB-104, measured at gap analysis).
PSEUDO_TERMINAL = "Pseudo-terminal will not be allocated because stdin is not a terminal.\r\n"
#: ``ssh_stub_source``'s two failure shapes.
SSH_FAILS, SSH_NO_HOSTNAME = "fails", "no-hostname"


def gh_answer(stdout: str = "", stderr: str = "", status: int = 0) -> dict:
    """An answer of the ``gh`` stub: stdout, stderr and the exit status."""
    return {"stdout": stdout, "stderr": stderr, "exit": status}


#: The ``gh`` stub's answer to an argument its fixture does not name.
GH_NOT_FOUND = gh_answer(stderr="gh: Not Found (HTTP 404)\n", status=1)

#: CR-MDB-115 §S1 -- the GitHub origin a visibility fixture records, the argv (without ``gh``)
#: the settle step runs for it, and that command as a warning names it.
VISIBILITY_ORIGIN = "https://github.com/acme/widget.git"
GH_VISIBILITY_ARGV = ["repo", "view", "acme/widget", "--json", "visibility"]
GH_VISIBILITY_CALL = "`gh repo view acme/widget --json visibility`"
#: CR-MDB-115 §S1 -- the warning a value settled by default carries: this prefix, then the reason.
VISIBILITY_DEFAULT_WARNING = "PROJECT_VISIBILITY is private by default: "


def gh_visibility_answer(visibility: str) -> dict:
    """``gh repo view <owner>/<repo> --json visibility``'s answer for ``visibility`` (``PUBLIC``,
    ``PRIVATE``, ``INTERNAL``), as GitHub CLI prints it."""
    return gh_answer(json.dumps({"visibility": visibility}) + "\n")


def gh_stub_source(log: Path, fixture: Path) -> str:
    """A ``gh`` that appends its argv (JSON) to ``log`` and answers from ``fixture`` (its last
    argument -> answer; ``*`` the default; else :data:`GH_NOT_FOUND`)."""
    return "\n".join((
        f"#!{sys.executable}",
        "import json",
        "import sys",
        f"with open({str(log)!r}, 'a', encoding='utf-8') as handle:",
        "    handle.write(json.dumps(sys.argv[1:]) + '\\n')",
        f"with open({str(fixture)!r}, encoding='utf-8') as handle:",
        "    answers = json.load(handle)",
        "path = sys.argv[-1] if len(sys.argv) > 1 else ''",
        f"reply = answers.get(path, answers.get('*', {GH_NOT_FOUND!r}))",
        "sys.stdout.write(reply['stdout'])",
        "sys.stderr.write(reply['stderr'])",
        "sys.exit(reply['exit'])",
        "",
    ))


def ssh_stub_source(log: Path, answer_with: str) -> str:
    """An ``ssh`` that appends its argv (JSON) to ``log`` and answers as ``ssh -G <host>`` does,
    on stdout: a ``host`` line naming its last argument, ``user git``, ``hostname <answer_with>``
    and ``port 22``, with the pseudo-terminal note on stderr, exit 0. :data:`SSH_NO_HOSTNAME`
    leaves the ``hostname`` line off stdout and puts ``hostname github.com`` on stderr instead,
    so only a stdout reader is right. :data:`SSH_FAILS` exits 255 with a configuration error on
    stderr, after a ``hostname github.com`` line on stdout, so only a reader of the exit status is
    right."""
    if answer_with == SSH_FAILS:
        stdout, stderr, status = (
            "hostname github.com\n",
            "/home/u/.ssh/config: line 3: Bad configuration option: matchy\n"
            "/home/u/.ssh/config: terminating, 1 bad configuration options\n", 255)
    elif answer_with == SSH_NO_HOSTNAME:
        stdout, stderr, status = ("user git\nport 22\n",
                                  PSEUDO_TERMINAL + "hostname github.com\n", 0)
    else:
        stdout, stderr, status = (f"user git\nhostname {answer_with}\nport 22\n",
                                  PSEUDO_TERMINAL, 0)
    return "\n".join((
        f"#!{sys.executable}",
        "import json",
        "import sys",
        f"with open({str(log)!r}, 'a', encoding='utf-8') as handle:",
        "    handle.write(json.dumps(sys.argv[1:]) + '\\n')",
        f"if {status} == 0:",
        "    sys.stdout.write('host ' + sys.argv[-1] + '\\n')",
        f"sys.stdout.write({stdout!r})",
        f"sys.stderr.write({stderr!r})",
        f"sys.exit({status})",
        "",
    ))


def exec_wrapper(real: str) -> str:
    """A shim replacing itself with the host's ``real`` program."""
    return f"#!/bin/sh\nexec {shlex.quote(real)} \"$@\"\n"


def logged_lines(log: Path) -> list:
    """Every JSON line a logging stub appended to ``log``, decoded; empty when it never ran."""
    log = Path(log)
    if not log.is_file():
        return []
    return [json.loads(line) for line in log.read_text(encoding="utf-8").splitlines()]


def gh_sandbox_bin(bin_dir, *, gh_log: Path, gh_fixture: Path, gh: bool = True,
                   git_log: Path | None = None) -> Path:
    """Build ``bin_dir`` as a run's whole ``PATH`` and return it: a ``git`` shim (the host's git,
    through :func:`logging_git` when ``git_log`` is given), a ``python3`` shim, and -- unless
    ``gh`` is false -- the :func:`gh_stub_source` stub logging to ``gh_log`` and answering from
    ``gh_fixture`` (written ``{}`` when absent). No ``ssh``: :func:`ssh_stub_source` is installed
    by a test that needs it."""
    bin_dir = Path(bin_dir)
    bin_dir.mkdir(parents=True, exist_ok=True)
    real_git = shutil.which("git")
    if real_git is None:
        raise RuntimeError("fixture: git is not on the host PATH")
    real_git = str(Path(real_git).resolve())
    write_executable(bin_dir, "git", logging_git(real_git, git_log) if git_log is not None
                     else exec_wrapper(real_git))
    write_executable(bin_dir, "python3", exec_wrapper(sys.executable))
    if gh:
        if not Path(gh_fixture).is_file():
            Path(gh_fixture).write_text("{}", encoding="utf-8")
        write_executable(bin_dir, "gh", gh_stub_source(gh_log, gh_fixture))
    return bin_dir


def run_tool(script: str, *args, bin_dir, cwd, timeout: int = 60,
             env=None) -> subprocess.CompletedProcess:
    """Run ``scripts/<script>`` with ``args`` on the test's own interpreter, in ``cwd`` (a temp
    directory, never the repository -- CR-MDB-078 §S4.4), under :func:`tool_env` of ``bin_dir``
    and ``env``."""
    return subprocess.run(
        [sys.executable, str(TOOL_SCRIPTS_DIR / script), *map(str, args)],
        capture_output=True, text=True, timeout=timeout, cwd=str(cwd),
        env=tool_env(bin_dir, env), stdin=subprocess.DEVNULL,
    )


def use_private_tmpdir(test, work) -> Path:
    """Point ``TMPDIR`` at a fresh ``tmp`` directory inside the work area ``work`` for the rest
    of ``test`` (a ``unittest.TestCase``) and return it, so a tool's scratch files are made where
    no concurrent run on the host can disturb them, and go with the work area. It is set in the
    TEST PROCESS's environment, which each tool run inherits (CR-MDB-081 §S9; CR-MDB-078 §S4.1)."""
    from unittest import mock
    tmpdir = Path(work) / "tmp"
    tmpdir.mkdir()
    patcher = mock.patch.dict(os.environ, {"TMPDIR": str(tmpdir)})
    patcher.start()
    test.addCleanup(patcher.stop)
    return tmpdir


def repo_git(repo, *args) -> str:
    """Run ``git -C repo <args>`` with the host's global and system git configuration excluded
    and return its stripped stdout; a failure raises, naming the command and its stderr."""
    env = dict(os.environ)
    env.update(GIT_ISOLATION_ENV)
    result = subprocess.run(
        ["git", "-C", str(repo), *map(str, args)], capture_output=True, text=True,
        timeout=30, env=env, stdin=subprocess.DEVNULL,
    )
    if result.returncode != 0:
        raise AssertionError(f"fixture: git {' '.join(map(str, args))} failed: {result.stderr}")
    return result.stdout.strip()


def git_commit_all(repo, message: str) -> str:
    """Stage everything in the fixture repository ``repo``, commit it as ``message`` and return
    the new commit's full sha."""
    repo_git(repo, "add", "-A")
    repo_git(repo, "commit", "-q", "--allow-empty", "-m", message)
    return repo_git(repo, "rev-parse", "HEAD")


def git_merge_no_ff(repo, branch: str, message: str) -> str:
    """Merge ``branch`` into the checked-out branch of ``repo`` as a ``--no-ff`` merge commit
    and return its full sha (CR-MDB-078 §S4.3)."""
    repo_git(repo, "merge", "-q", "--no-ff", "-m", message, branch)
    return repo_git(repo, "rev-parse", "HEAD")


def git_repo(root, files=None, *, branch: str = "main", message: str = "fixture") -> Path:
    """Build a real git repository at ``root`` and return it -- the one fixture-repository
    builder of CR-MDB-078 §S4.3 / AC16. Its identity and ``commit.gpgsign=false`` are written to
    the repository's own config, so a commit -- a tool's own included, under :func:`tool_env` --
    succeeds on a host with no global git identity. ``files`` (``{relative path: text}``), when
    given, are written and committed as ``message`` on ``branch``."""
    root = Path(root)
    root.mkdir(parents=True, exist_ok=True)
    repo_git(root, "init", "-q", "-b", branch)
    for key, value in {**FIXTURE_GIT_IDENTITY, "commit.gpgsign": "false"}.items():
        repo_git(root, "config", key, value)
    if files:
        write_files(root, files)
        git_commit_all(root, message)
    return root

#: git flow's default prefixes, as ``git flow init -d`` writes them (CR-MDB-100 §S1.4).
GIT_FLOW_DEFAULT_PREFIXES = {
    "feature": "feature/", "bugfix": "bugfix/", "release": "release/",
    "hotfix": "hotfix/", "support": "support/",
}


def init_git_flow(repo, *, master: str | None = "master", develop: str = "develop",
                  prefixes=None) -> Path:
    """Initialise git flow in the fixture repository ``repo`` the way ``git flow init`` leaves
    it, by ``git config`` alone so no git-flow is needed (CR-MDB-100 §S7.1): ``gitflow.branch.
    master`` (left unset when ``master`` is ``None``), ``gitflow.branch.develop``, each
    ``gitflow.prefix.<kind>`` of ``prefixes`` (default :data:`GIT_FLOW_DEFAULT_PREFIXES`) and an
    empty ``gitflow.prefix.versiontag``. Returns ``repo``."""
    if master is not None:
        repo_git(repo, "config", "gitflow.branch.master", master)
    repo_git(repo, "config", "gitflow.branch.develop", develop)
    for kind, prefix in (GIT_FLOW_DEFAULT_PREFIXES if prefixes is None else prefixes).items():
        repo_git(repo, "config", f"gitflow.prefix.{kind}", prefix)
    repo_git(repo, "config", "gitflow.prefix.versiontag", "")
    return Path(repo)


#: The requirement id of git flow (CR-MDB-100 §S5.1): the ``[capabilities]`` key the installer
#: records it under and the key of ``init``'s ``tools`` map.
GIT_FLOW_ID = "git-flow"


def git_flow_stub(log, *, exit_code: int = 0) -> str:
    """The body of a stand-in ``git-flow`` (CR-MDB-100 §S5.4), so no test needs, or reaches, the
    host's git-flow: each call appends one line to ``log`` -- its arguments, its working directory
    (symlinks resolved), the branch ``HEAD`` names and the repository's commit count at the time
    of the call, ``|``-separated -- and exits ``exit_code``. It makes no commit and writes no
    configuration. Read the calls back with :func:`git_flow_calls`."""
    return (
        "#!/bin/sh\n"
        "printf '%s|%s|%s|%s\\n' \"$*\" \"$(pwd -P)\" "
        "\"$(git symbolic-ref --short -q HEAD 2>/dev/null)\" "
        "\"$(git rev-list --all --count 2>/dev/null)\" "
        f">> {shlex.quote(str(log))}\n"
        f"exit {int(exit_code)}\n"
    )


def git_flow_calls(log) -> list[dict]:
    """Every call :func:`git_flow_stub` logged to ``log``, in order, as ``{"args", "cwd",
    "head", "commits"}``; none when the stub never ran."""
    path = Path(log)
    if not path.is_file():
        return []
    calls = []
    for line in path.read_text(encoding="utf-8").splitlines():
        args, cwd, head, commits = line.split("|")
        calls.append({"args": args, "cwd": cwd, "head": head, "commits": commits})
    return calls


def requirement_row(requirement_id: str) -> dict:
    """The one ``modelb_axi.requirements.REQUIREMENTS`` row with ``requirement_id``; an absent or
    repeated id fails the test that names it (an ``AssertionError``, never a ``StopIteration``)."""
    rows = [r for r in requirements_rows() if r.get("id") == requirement_id]
    if len(rows) != 1:
        raise AssertionError(
            f"exactly one `{requirement_id}` requirement row expected; found {len(rows)}")
    return rows[0]

# ------------------------------------------------------------------ interpreter fixture ----

#: The published Python floor (CR-MDB-064 §S2): the installer accepts an interpreter at or
#: above it and records it.
PYTHON_FLOOR = "3.14"
#: The version the shared installer fixture's ``python3`` reports: exactly the floor.
FIXTURE_PYTHON_VERSION = "3.14.0"
#: The remediation §S2 names when no interpreter meets the floor.
PYTHON_REMEDIATION = "uv python install 3.14"
#: The uv query §S2 names for the second candidate: ``uv python find --system '>=3.14'``.
UV_PYTHON_FIND_ARGS = ("python", "find", "--system", ">=3.14")

#: What a fake ``uv`` does for every invocation but the interpreter query: a ``tool install``
#: succeeds, anything else prints a version and exits 0.
DEFAULT_UV_BODY = (
    "#!/bin/sh\n"
    'if [ "$1" = "tool" ] && [ "$2" = "install" ]; then exit 0; fi\n'
    'echo "uv 0.0.0-fake"\n'
    "exit 0\n"
)

_PYTHON3_STUB_BODY = r'''
import collections
import os
import re
import sys

_args = sys.argv[1:]
if _LOG:
    with open(_LOG, "a", encoding="utf-8") as _fh:
        _fh.write(" ".join(["python3", *_args]).replace("\n", "\\n") + "\n")
_major, _minor, _micro = (int(_p) for _p in _VERSION.split("."))
_i = 0
while _i < len(_args):
    _a = _args[_i]
    if _a in ("-V", "--version", "-VV"):
        print(f"Python {_VERSION}")
        sys.exit(0)
    if _a in ("-c", "-m", "-") or not _a.startswith("-"):
        break
    _i += 2 if _a in ("-X", "-W") else 1
_rest = _args[_i:]
if not _rest:
    sys.exit(0)
if _rest[0] == "-m":
    sys.exit(0)
if _rest[0] == "-c":
    _code, _argv = (_rest[1] if len(_rest) > 1 else ""), ["-c", *_rest[2:]]
elif _rest[0] == "-":
    _code, _argv = sys.stdin.read(), ["-", *_rest[1:]]
else:
    with open(_rest[0], encoding="utf-8") as _fh:
        _code = _fh.read()
    _argv = list(_rest)
# An import-only program is a module check (the stack python probe's `-c "import …"`):
# answered without importing anything, as a bare `exit 0` stub answered it.
if re.fullmatch(r"\s*(?:import\s+[\w.]+(?:\s*,\s*[\w.]+)*\s*;?\s*)+", _code):
    sys.exit(0 if _IMPORTS_OK else 1)
_info = collections.namedtuple("version_info", "major minor micro releaselevel serial")(
    _major, _minor, _micro, "final", 0)
sys.version_info = _info
sys.version = f"{_VERSION} (main, Oct  1 2026, 00:00:00) [GCC 14.2.0]"
sys.hexversion = (_major << 24) | (_minor << 16) | (_micro << 8) | 0xF0
try:
    sys.implementation.version = _info
except (AttributeError, TypeError):
    pass
sys.base_prefix = sys.base_exec_prefix = "/usr"
sys.prefix = sys.exec_prefix = "/opt/fixture-venv" if _VENV else "/usr"
sys.executable = os.path.abspath(sys.argv[0])
sys.argv = _argv
_globals = {"__name__": "__main__", "__builtins__": __builtins__}
if _argv[0] not in ("-c", "-"):
    # A script runs as a real interpreter runs it: `__file__` is its path and its own
    # directory is `sys.path[0]` (a deployed tool imports a sibling from beside itself).
    _globals["__file__"] = _argv[0]
    sys.path[0] = os.path.dirname(os.path.abspath(_argv[0]))
exec(compile(_code, "<string>" if _argv[0] in ("-c", "-") else _argv[0], "exec"), _globals)
'''


def python3_stub(version: str = FIXTURE_PYTHON_VERSION, *, venv: bool = False,
                 imports_ok: bool = True, log=None) -> str:
    """An executable ``python3`` stand-in reporting ``version`` (``X.Y.Z``) — the shared
    installer fixture's interpreter (CR-MDB-064 §S7).

    It answers the way a real interpreter does, whatever the caller asks: ``-V``/``--version``
    print ``Python <version>``; a program (``-c``, a script path, or ``-`` on stdin) runs on the
    test's own interpreter with ``sys.version_info``, ``sys.version``, ``sys.hexversion`` and
    ``sys.implementation.version`` reporting ``version``, ``sys.base_prefix`` ``/usr`` and
    ``sys.prefix`` ``/usr`` — or, with ``venv``, a virtual environment's prefix — and
    ``sys.executable`` its own path as invoked. An import-only program (the stack ``python``
    probe's module check) imports nothing and exits 0, or 1 without ``imports_ok``; ``-m``
    (``-m pip install …``) runs nothing and exits 0. ``log``, when given, gets one
    ``python3 <args>`` line per run, a newline in an argument written ``\\n``."""
    header = (
        f"#!{sys.executable}\n"
        f"_VERSION = {version!r}\n"
        f"_VENV = {bool(venv)!r}\n"
        f"_IMPORTS_OK = {bool(imports_ok)!r}\n"
        f"_LOG = {str(log) if log else None!r}\n"
    )
    return header + _PYTHON3_STUB_BODY


def uv_stub(found=None, body: str = DEFAULT_UV_BODY, *, log=None) -> str:
    """An executable ``uv`` stand-in (CR-MDB-064 §S7). ``uv python find`` called with both
    ``--system`` and ``>=3.14`` prints ``found`` and exits 0; with ``found`` ``None``, or without
    either argument, it reports no interpreter and exits 2, as uv does. Every other invocation
    runs ``body`` (a ``/bin/sh`` script; its shebang line is dropped). ``log``, when given, gets
    the arguments of every ``python find`` call, one line each."""
    lines = ["#!/bin/sh", 'if [ "$1" = "python" ] && [ "$2" = "find" ]; then']
    if log:
        lines.append(f"    printf '%s\\n' \"$*\" >> {shlex.quote(str(log))}")
    lines += [
        "    system=; floor=",
        '    for arg in "$@"; do',
        '        case "$arg" in',
        "            --system) system=1 ;;",
        "            '>=3.14') floor=1 ;;",
        "        esac",
        "    done",
    ]
    if found is not None:
        lines.append('    if [ -n "$system" ] && [ -n "$floor" ]; then '
                     f"printf '%s\\n' {shlex.quote(str(found))}; exit 0; fi")
    lines += [
        "    echo 'error: No interpreter found for Python >=3.14 in virtual environments, "
        "managed installations, or search path' >&2",
        "    exit 2",
        "fi",
    ]
    rest = body.split("\n", 1)[1] if body.startswith("#!") else body
    return "\n".join(lines) + "\n" + rest


#: ``write_interpreter_fixture``'s default for ``uv_found``: the ``python3`` it wrote.
FIXTURE_PYTHON3 = object()


def write_interpreter_fixture(bin_dir, *, version: str = FIXTURE_PYTHON_VERSION,
                              venv: bool = False, imports_ok: bool = True,
                              python3: bool = True, uv_found=FIXTURE_PYTHON3,
                              uv_body: str = DEFAULT_UV_BODY, uv_log=None,
                              python3_log=None):
    """The shared installer fixture (CR-MDB-064 §S7): writes ``bin_dir/python3`` — a
    :func:`python3_stub` reporting ``version`` (the floor, 3.14, by default), not a virtual
    environment unless ``venv`` — and ``bin_dir/uv`` — a :func:`uv_stub` answering
    ``uv python find --system '>=3.14'`` with ``uv_found`` (by default that ``python3``'s path;
    ``None`` finds none) and running ``uv_body`` for everything else. ``python3=False`` writes
    no ``python3``. Returns the ``python3`` path, or ``None``."""
    bin_dir = Path(bin_dir)
    python3_path = None
    if python3:
        python3_path = write_executable(bin_dir, "python3", python3_stub(
            version, venv=venv, imports_ok=imports_ok, log=python3_log))
    if uv_found is FIXTURE_PYTHON3:
        uv_found = python3_path
    write_executable(bin_dir, "uv", uv_stub(uv_found, uv_body, log=uv_log))
    return python3_path


# ------------------------------------------------------------------ rendered scripts ----

#: The first line CR-MDB-064 §S3 renders into ``#!<recorded interpreter>``.
PYTHON_SHEBANG = b"#!/usr/bin/env python3"
#: Where the installer deploys the hook and the tool scripts, target-root-relative.
HOOKS_STORE = ".agents/hooks/scripts"
TOOLS_STORE = ".agents/scripts"


def render_script(source: bytes, interpreter: str) -> bytes:
    """The bytes CR-MDB-064 §S3 deploys for a script whose source is ``source``: a first line
    ``#!/usr/bin/env python3`` becomes ``#!<interpreter>``; every other byte, and any other
    script, is the source's. Computed independently of the package's own rendering."""
    first, newline, rest = source.partition(b"\n")
    if first != PYTHON_SHEBANG:
        return source
    return b"#!" + interpreter.encode() + newline + rest


def deployed_scripts() -> dict[str, Path]:
    """Every hook and tool script the installer deploys: target-root-relative path -> its
    packaged source in this checkout (``hooks-src/scripts/*``, ``scripts/*``)."""
    scripts = {f"{HOOKS_STORE}/{p.name}": p
               for p in sorted((REPO_ROOT / "hooks-src" / "scripts").iterdir()) if p.is_file()}
    scripts.update({f"{TOOLS_STORE}/{p.name}": p
                    for p in sorted((REPO_ROOT / "scripts").iterdir()) if p.is_file()})
    return scripts


def python_shebang_scripts() -> dict[str, Path]:
    """The :func:`deployed_scripts` whose source's first line is the python shebang."""
    return {rel: src for rel, src in deployed_scripts().items()
            if src.read_bytes().partition(b"\n")[0] == PYTHON_SHEBANG}


# ------------------------------------------------------------------ source scans ----

def docstring_nodes(tree: ast.AST) -> set[int]:
    """``id()`` of every docstring constant (module, function, class) in ``tree``."""
    ids = set()
    for node in ast.walk(tree):
        if isinstance(node, (ast.Module, ast.FunctionDef, ast.AsyncFunctionDef,
                             ast.ClassDef)):
            body = getattr(node, "body", [])
            if (body and isinstance(body[0], ast.Expr)
                    and isinstance(body[0].value, ast.Constant)
                    and isinstance(body[0].value.value, str)):
                ids.add(id(body[0].value))
    return ids


def code_string_literals(source: str) -> list[str]:
    """Every string constant in ``source`` except docstrings."""
    tree = ast.parse(source)
    skip = docstring_nodes(tree)
    return [n.value for n in ast.walk(tree)
            if isinstance(n, ast.Constant) and isinstance(n.value, str)
            and id(n) not in skip]


def rel_to_repo(path) -> str:
    """``path`` relative to the repo root, or ``path`` itself when it lies outside."""
    try:
        return str(path.relative_to(REPO_ROOT))
    except ValueError:  # pragma: no cover - defensive
        return str(path)


def requirements_rows():
    """The \u00a7S1 declarative structure: ``modelb_axi.requirements.REQUIREMENTS``,
    a sequence of plain-dict rows keyed by the \u00a7S1 field names."""
    from modelb_axi.requirements import REQUIREMENTS
    return list(REQUIREMENTS)


# ------------------------------------------------------------- sandesh-pi tools ----

#: The tools sandesh-pi 0.4.3 registers, as CR-MDB-077's Context lists them: the
#: names its §S1 puts in the ``sandesh-pi`` row's ``tools``. Restated here, never read
#: from ``REQUIREMENTS``, so a test pinning them bites while the row is still empty.
SANDESH_PI_TOOLS: tuple[str, ...] = (
    "sandesh_setup", "sandesh_register", "sandesh_unregister",
    "sandesh_send", "sandesh_reply",
    "sandesh_addressbook", "sandesh_fetch", "sandesh_inbox", "sandesh_thread",
    "sandesh_search", "sandesh_status",
    "sandesh_notify_start", "sandesh_notify_stop", "sandesh_notify_status",
    "sandesh_archive", "sandesh_unarchive",
)
#: CR-MDB-077 §S2: the ask-set — the policy leaves these out of its allow-set,
#: whichever requirement row supplies them, so they resolve to ``"*": "ask"``.
SANDESH_ASK_TOOLS: tuple[str, ...] = ("sandesh_archive", "sandesh_unarchive")
#: CR-MDB-077 §S2: the Sandesh tools the policy allows — the sixteen minus the ask-set.
SANDESH_ALLOWED_TOOLS: tuple[str, ...] = tuple(
    t for t in SANDESH_PI_TOOLS if t not in SANDESH_ASK_TOOLS
)

# ------------------------------------------------- CR-MDB-095 §S1 policy names ----

#: The 13 Pi tools pi-lens registers, as CR-MDB-095's Context lists them: the
#: ``code-intelligence`` row's ``tools`` (§S1.2). Restated, never read from ``REQUIREMENTS``.
PI_LENS_TOOLS: tuple[str, ...] = (
    "ast_grep_search", "ast_grep_replace", "ast_grep_outline", "lsp_navigation",
    "lens_diagnostics", "lens_diagnostic_mark", "symbol_search", "module_report",
    "project_report", "read_symbol", "read_enclosing", "effective_config",
    "pi_lens_activate_tools",
)
#: CR-MDB-095 §S1.3: the three write-capable pi-lens tools join the ask-set.
PI_LENS_ASK_TOOLS: tuple[str, ...] = ("ast_grep_replace", "lsp_navigation", "lens_diagnostic_mark")
#: CR-MDB-095 §S1.3: the ten read-only pi-lens tools the policy allows.
PI_LENS_ALLOWED_TOOLS: tuple[str, ...] = tuple(
    t for t in PI_LENS_TOOLS if t not in PI_LENS_ASK_TOOLS
)
#: CR-MDB-095 §S1.1: the ``worktree`` row's tools join the allow-set.
WORKTREE_TOOLS: tuple[str, ...] = ("modelb_worktree_enter", "modelb_worktree_exit")
#: CR-MDB-095 §S1.5: no-mistakes' output tool, allowed in the generated policy.
NO_MISTAKES_OUTPUT_TOOL = "no_mistakes_output"
#: CR-MDB-095 §S1.6: the ``no-mistakes-output`` row's remediation, verbatim.
NO_MISTAKES_OUTPUT_REMEDIATION = (
    'add "no_mistakes_output": "allow" to the permission block of '
    "~/.pi/agent/extensions/pi-permission-system/config.json"
)


# ------------------------------------------------------------------ register flag ----

#: The register flag Crucible retired fleet-wide in their 0.1.0 clean break (no alias).
RETIRED_REGISTER_FLAG = "--phase"

#: CR-MDB-023: ``--phase`` is ALSO the live flag of ``rust-code-health.py snapshot`` (a Model B
#: tool, not a Crucible client). Only that exact occurrence is stripped before the retired-flag
#: check; every other ``--phase`` still bites.
RUST_SNAPSHOT_PHASE_RE = re.compile(r"rust-code-health\.py\s+snapshot\s+--phase\b")


def carries_retired_register_flag(line):
    """True when `line` carries the retired register flag once the
    `rust-code-health.py snapshot --phase` occurrences are removed
    (CR-MDB-023) -- the guard's intent is otherwise unchanged."""
    return RETIRED_REGISTER_FLAG in RUST_SNAPSHOT_PHASE_RE.sub("", line)


# ------------------------------------------------------------------ registration routes ----

#: CR-MDB-106 §S3.1/§S3.2: the routes the words of a not-registered project name — ``init
#: --register`` for a new project, ``project-create … --write-env`` with the project's client —
#: as ``(label, regex over the flattened text)``.
REGISTRATION_ROUTES = (
    ("`init --register`", r"(?<![\w-])init --register(?![\w-])"),
    ("`project-create … --write-env`",
     r"(?<![\w-])project-create(?![\w-]).*\s--write-env(?![\w-])"),
)
#: CR-MDB-106 §S3: the registration words retired — "manual in scaffold v1" and pasting a key.
RETIRED_REGISTRATION_WORDS = (
    ("manual in scaffold v1", r"\bmanual in scaffold v1\b"),
    ("pasting a key", r"\bpast(?:e|es|ed|ing)\b"),
)


def _flattened(text: str) -> str:
    """``text`` without backticks, its whitespace collapsed, lower-cased."""
    return re.sub(r"\s+", " ", text.replace("`", "")).strip().lower()


def retired_registration_words(text: str) -> list[str]:
    """The retired registration words ``text`` still says (CR-MDB-106 §S3)."""
    flat = _flattened(text)
    return [f"still says {label}" for label, rx in RETIRED_REGISTRATION_WORDS
            if re.search(rx, flat)]


def registration_route_findings(text: str) -> list[str]:
    """What ``text`` — a registration task, note or step — lacks of CR-MDB-106 §S3's words: each
    route it does not name, then each retired word it still says."""
    flat = _flattened(text)
    return ([f"does not name {label}" for label, rx in REGISTRATION_ROUTES
             if not re.search(rx, flat)] + retired_registration_words(text))



def at_line(path: str, line: int) -> str:
    """``path``, a colon, then ``line`` — the location form a checker reports a finding under.

    Assembled at run time, so a test expecting a checker's located finding never carries a
    path-and-line citation in its own source (CR-MDB-044 §S4: code is cited by symbol)."""
    return ":".join((path, str(line)))


# ------------------------------------------------------------------ changelog form ----

#: CR-MDB-058 §S1 — the two links the opening sentence of a Keep a Changelog 1.1.0 file carries.
CHANGELOG_URLS = ("https://keepachangelog.com/en/1.1.0/", "https://semver.org/spec/v2.0.0.html")
#: §S1 — the six Keep a Changelog group names.
CHANGELOG_GROUPS = ("Added", "Changed", "Deprecated", "Removed", "Fixed", "Security")
#: §S1 — the operator note, first in its section when present.
CHANGELOG_UPGRADING = "Upgrading"
CHANGELOG_UNRELEASED_HEADING = "## [Unreleased]"
_CHANGELOG_RELEASE_HEADING = re.compile(
    r"## \[(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)\] - \d{4}-\d{2}-\d{2}")
#: A compare link at the foot, ``[label]: url`` — it ends the last section.
_CHANGELOG_LINK_DEFINITION = re.compile(r"\[[^\]]+\]: ")


def _changelog_sections(text: str) -> list[tuple[str, list[str]]]:
    """Every ``## `` heading with its lines, each section ending at the next ``## `` heading,
    the first compare link, or the end of the file."""
    sections = []
    current = None
    for raw in text.splitlines():
        line = raw.rstrip()
        if line.startswith("## "):
            current = (line, [])
            sections.append(current)
        elif _CHANGELOG_LINK_DEFINITION.match(line):
            current = None
        elif current is not None:
            current[1].append(line)
    return sections


def changelog_form_faults(text: str) -> list[str]:
    """The CR-MDB-058 §S1 form checker, shared by §S1 (Model B's own ``CHANGELOG.md``) and §S5
    (``init``'s skeleton). It checks, and only these:

    - the two URLs (:data:`CHANGELOG_URLS`);
    - ``## [Unreleased]`` as the first ``##`` heading;
    - every later ``##`` heading reading ``## [X.Y.Z] - YYYY-MM-DD``, versions descending;
    - group headings drawn only from :data:`CHANGELOG_GROUPS` and ``### Upgrading``, with
      ``### Upgrading`` first in its section when present, and none empty (no non-blank line
      before the next heading, the first compare link, or the end of the file).

    Returns one message per fault; ``[]`` is a file in form."""
    faults = [f"missing link {url}" for url in CHANGELOG_URLS if url not in text]
    sections = _changelog_sections(text)
    if not sections or sections[0][0] != CHANGELOG_UNRELEASED_HEADING:
        first = sections[0][0] if sections else None
        faults.append(f"first ## heading is not {CHANGELOG_UNRELEASED_HEADING!r}: {first!r}")
    previous = None
    for heading, _lines in sections[1:]:
        match = _CHANGELOG_RELEASE_HEADING.fullmatch(heading)
        if match is None:
            faults.append(f"release heading not in '## [X.Y.Z] - YYYY-MM-DD' form: {heading!r}")
            continue
        version = tuple(int(part) for part in match.groups())
        if previous is not None and version >= previous:
            faults.append(f"versions not descending: {heading!r} follows "
                          f"{'.'.join(map(str, previous))}")
        previous = version
    allowed = (*CHANGELOG_GROUPS, CHANGELOG_UPGRADING)
    for heading, lines in sections:
        groups = []
        for line in lines:
            if line.startswith("### "):
                groups.append([line[len("### "):].strip(), False])
            elif line.strip() and groups:
                groups[-1][1] = True
        names = [name for name, _entry in groups]
        for name, has_entry in groups:
            if name not in allowed:
                faults.append(f"unknown group heading '### {name}' under {heading!r}")
            if not has_entry:
                faults.append(f"empty group heading '### {name}' under {heading!r}")
        if CHANGELOG_UPGRADING in names and names[0] != CHANGELOG_UPGRADING:
            faults.append(f"'### {CHANGELOG_UPGRADING}' is not the first group under {heading!r}")
    return faults


# ------------------------------------------------------------------ GitHub workflow text ----
# A release workflow is read as TEXT, stdlib only (no YAML parser): CR-MDB-058 §S2 reads
# `create-release`, §S4 reads `publish-npm`; CR-MDB-067 §S2 reads `rehearse`, the job keys and the
# `on.push` triggers; CR-MDB-067 §S3 reads `ci.yml`'s top-level `name:` and `permissions:`, its
# job names and a step's `env:`; CR-MDB-070 §S7 adds a step's `id:` and step-level `if:` and the
# `release` event, and points the CI checks at `release.yml`. These readers understand the block layout the
# repository's `.github/workflows/*.yml` use — two-space jobs under `jobs:`, a `steps:`
# list of `- ` items, `run:` inline or as a `|` block — and nothing more.

def _indent_of(line: str) -> int:
    return len(line) - len(line.lstrip())


def _unquote(value: str) -> str:
    value = value.strip()
    if len(value) >= 2 and value[0] == value[-1] and value[0] in "'\"":
        return value[1:-1]
    return value


def workflow_job(text: str, name: str) -> list[str]:
    """The lines of ``jobs.<name>``: from its key to the next two-space-indented key."""
    lines = text.splitlines()
    key = f"  {name}:"
    if key not in lines:
        raise AssertionError(f"the workflow has no jobs.{name}")
    start = lines.index(key)
    end = next((i for i in range(start + 1, len(lines)) if re.match(r"  \S", lines[i])), len(lines))
    return lines[start:end]


def workflow_job_env(job: list[str]) -> dict:
    """The job's own ``env:`` scalars as a dict, read at the job's key indent only (never a
    step's ``env:``); ``{}`` when the job declares none (CR-MDB-071 §S3)."""
    base = _indent_of(job[0]) + 2
    for i, line in enumerate(job[1:], start=1):
        if line.strip() and _indent_of(line) == base and re.match(r"\s*env:\s*(?:#.*)?$", line):
            return _scalar_mapping(_nested_lines(job, i + 1, base))
    return {}


def workflow_job_working_directory(job: list[str]) -> str | None:
    """The job's ``defaults.run.working-directory``, or ``None`` when it declares none."""
    for i, line in enumerate(job):
        if line.strip() != "defaults:":
            continue
        base = _indent_of(line)
        for inner in job[i + 1:]:
            if inner.strip() and _indent_of(inner) <= base:
                break
            match = re.match(r"\s*working-directory:\s*(\S.*)$", inner)
            if match:
                return _unquote(match.group(1))
    return None


def _strip_comment(value: str) -> str:
    """A YAML scalar without its trailing `` # comment``: a quoted scalar ends at its closing
    quote, a plain one at the first ``#`` that follows whitespace (CR-MDB-067 §S6)."""
    value = value.strip()
    if value.startswith("#"):
        return ""
    if value[:1] in ("'", '"'):
        close = value.find(value[0], 1)
        if close != -1:
            return value[:close + 1]
        return value
    return re.split(r"\s+#", value, maxsplit=1)[0].rstrip()


def _scalar(value: str) -> str:
    """A one-line YAML scalar's value: its comment stripped, then its quotes."""
    return _unquote(_strip_comment(value))


def _nested_lines(lines: list[str], start: int, indent: int) -> list[str]:
    """The lines from ``start`` that sit deeper than ``indent`` (blank lines kept), up to the
    first non-blank line at ``indent`` or shallower."""
    out = []
    for line in lines[start:]:
        if line.strip() and _indent_of(line) <= indent:
            break
        out.append(line)
    return out


def _scalar_mapping(lines: list[str]) -> dict:
    """The ``key: scalar`` pairs at the shallowest indent of ``lines`` (comments skipped)."""
    keyed = [line for line in lines if line.strip() and not line.strip().startswith("#")]
    if not keyed:
        return {}
    indent = min(_indent_of(line) for line in keyed)
    out = {}
    for line in keyed:
        if _indent_of(line) != indent:
            continue
        match = re.match(r"\s*([\w.-]+):(?:\s+(.*?))?\s*$", line)
        if match:
            out[match.group(1)] = _scalar(match.group(2) or "")
    return out


def _workflow_step(item: list[str]) -> dict:
    """One ``- `` step item as ``{"name", "run", "working-directory", "uses", "with"}``; ``run``
    is the list of its command lines, dedented (``[]`` for a ``uses:`` step); ``uses`` is the
    action reference without its trailing comment (``None`` for a ``run`` step); ``with`` is the
    step's ``with:`` scalars as a dict (``{}`` when it has none) — CR-MDB-067 §S6; ``env`` is the
    step's own ``env:`` scalars as a dict, read the same way (``{}`` when it has none) —
    CR-MDB-067 §S3; ``id`` and ``if`` are the step's own ``id:`` and step-level ``if:``, read as
    :func:`workflow_job_key` reads a job's (a folded ``if:`` joined into one line), ``None`` when
    the step declares none — never a key nested under ``with:`` or ``env:`` (CR-MDB-070 §S7)."""
    first = item[0]
    at = _indent_of(first)
    lines = [first[:at] + "  " + first[at + 2:], *item[1:]]
    key_indent = at + 2
    step = {"name": None, "run": [], "working-directory": None, "uses": None, "with": {},
            "env": {}, "id": _key_at(lines, 0, key_indent, "id"),
            "if": _key_at(lines, 0, key_indent, "if")}
    i = 0
    while i < len(lines):
        line = lines[i]
        i += 1
        if not line.strip() or _indent_of(line) != key_indent:
            continue
        match = re.match(r"\s*([\w-]+):\s*(.*?)\s*$", line)
        if match is None:
            continue
        key, value = match.groups()
        if key in ("with", "env") and not _strip_comment(value):
            body = _nested_lines(lines, i, key_indent)
            i += len(body)
            step[key] = _scalar_mapping(body)
        elif key == "uses":
            step["uses"] = _scalar(value)
        elif key == "run" and value in ("|", "|-"):
            body = []
            while i < len(lines) and (not lines[i].strip() or _indent_of(lines[i]) > key_indent):
                body.append(lines[i])
                i += 1
            step["run"] = [ln for ln in textwrap.dedent("\n".join(body)).splitlines() if ln.strip()]
        elif key == "run":
            step["run"] = [value]
        elif key in ("name", "working-directory"):
            step[key] = _unquote(value)
    return step


def workflow_steps(job: list[str]) -> list[dict]:
    """The job's ``steps:`` in order, each as :func:`_workflow_step` reads it."""
    starts = [i for i, line in enumerate(job) if line.strip() == "steps:"]
    if len(starts) != 1:
        raise AssertionError(f"expected one steps: key in {job[0].strip()!r}; found {len(starts)}")
    base = _indent_of(job[starts[0]])
    items: list[list[str]] = []
    item_indent = None
    for line in job[starts[0] + 1:]:
        if line.strip() and _indent_of(line) <= base:
            break
        if line.lstrip().startswith("- ") and item_indent in (None, _indent_of(line)):
            item_indent = _indent_of(line)
            items.append([line])
        elif items:
            items[-1].append(line)
    return [_workflow_step(item) for item in items]


def workflow_job_key(job: list[str], key: str) -> str | None:
    """A job-level scalar key of ``job`` (``if``, ``runs-on``, ``environment`` …), read at the
    job's own key indent only, never a step's (CR-MDB-067 §S6). A plain scalar's continuation
    lines and a ``>``/``>-`` block fold into one space-joined line, a ``|``/``|-`` block keeps
    its newlines; the comment and the quotes go. ``""`` for a key whose value is a nested block
    (``defaults:``), ``None`` when the job declares no such key."""
    return _key_at(job, 1, _indent_of(job[0]) + 2, key)


def _key_at(lines: list[str], first: int, base: int, key: str) -> str | None:
    """``key``'s scalar among ``lines[first:]`` at indent ``base`` exactly, read as
    :func:`workflow_job_key` describes; ``None`` when no such key sits there."""
    for i in range(first, len(lines)):
        line = lines[i]
        if not line.strip() or _indent_of(line) != base:
            continue
        match = re.match(r"\s*([\w-]+):(?:\s+(.*?))?\s*$", line)
        if match is None or match.group(1) != key:
            continue
        value = _strip_comment(match.group(2) or "")
        body = [ln.strip() for ln in _nested_lines(lines, i + 1, base)]
        if value in ("|", "|-"):
            return "\n".join(ln for ln in body if ln)
        if value in (">", ">-"):
            return " ".join(ln for ln in body if ln)
        if not value:
            return ""
        return _unquote(" ".join([value, *(ln for ln in body if ln and not ln.startswith("#"))]))
    return None


def workflow_key(text: str, key: str) -> str | None:
    """A top-level scalar key of the workflow (``name`` …), read at column 0 only, never a
    job's or a step's key of the same name; read as :func:`workflow_job_key` reads a job's
    (CR-MDB-067 §S3)."""
    return _key_at(text.splitlines(), 0, 0, key)


def workflow_job_permissions(job: list[str]) -> dict | str | None:
    """The job's ``permissions:`` — a dict of scope to access for the mapping form, the string
    for the scalar form (``read-all``), ``None`` when the job declares none (CR-MDB-067 §S6)."""
    return _permissions_at(job, 1, _indent_of(job[0]) + 2)


def _permissions_at(lines: list[str], first: int, base: int) -> dict | str | None:
    """The ``permissions:`` among ``lines[first:]`` at indent ``base`` exactly, read as
    :func:`workflow_job_permissions` describes; ``None`` when none sits there."""
    for i in range(first, len(lines)):
        line = lines[i]
        if not line.strip() or _indent_of(line) != base:
            continue
        match = re.match(r"\s*permissions:(?:\s+(.*?))?\s*$", line)
        if match is None:
            continue
        value = _scalar(match.group(1) or "")
        if value:
            return value
        return _scalar_mapping(_nested_lines(lines, i + 1, base))
    return None


def workflow_permissions(text: str) -> dict | str | None:
    """The workflow-level ``permissions:`` (column 0), read as :func:`workflow_job_permissions`
    reads a job's; ``None`` when the workflow declares none, whatever its jobs declare
    (CR-MDB-067 §S3)."""
    return _permissions_at(text.splitlines(), 0, 0)


def workflow_job_names(text: str) -> list[str]:
    """The keys under the top-level ``jobs:``, in order (CR-MDB-067 §S3); a workflow with no
    ``jobs:`` raises."""
    lines = text.splitlines()
    start = next((i for i, line in enumerate(lines) if re.match(r"jobs:\s*(?:#.*)?$", line)),
                 None)
    if start is None:
        raise AssertionError("the workflow has no top-level jobs: key")
    keyed = [line for line in _nested_lines(lines, start + 1, 0)
             if line.strip() and not line.strip().startswith("#")]
    if not keyed:
        return []
    indent = min(_indent_of(line) for line in keyed)
    names = []
    for line in keyed:
        match = re.match(r"\s*([\w-]+):", line)
        if match and _indent_of(line) == indent:
            names.append(match.group(1))
    return names


def _flow_or_block_list(inline: str, nested: list[str]) -> list[str]:
    """A YAML sequence given inline as ``[a, "b"]`` (or one scalar), else as ``- `` lines."""
    inline = _strip_comment(inline)
    if inline.startswith("[") and inline.endswith("]"):
        return [_unquote(part) for part in inline[1:-1].split(",") if part.strip()]
    if inline:
        return [_unquote(inline)]
    return [_scalar(line.strip()[2:]) for line in nested if line.strip().startswith("- ")]


def workflow_push_triggers(text: str) -> dict:
    """The workflow's ``on:`` as ``{"tags", "branches", "pull_request", "workflow_dispatch",
    "release"}``: the ``on.push`` tag and branch patterns (lists, ``[]`` when absent), and whether
    the ``pull_request`` and ``workflow_dispatch`` events are present (CR-MDB-067 §S6); ``release``
    is the ``release`` event's ``types`` as a list (``[]`` for the event with no ``types``),
    ``None`` when the workflow has no ``release`` event (CR-MDB-070 §S7). Reads the block form and
    the flow form ``on: [push, …]``; a workflow with no ``on:`` raises."""
    lines = text.splitlines()
    start = next((i for i, line in enumerate(lines)
                  if re.match(r"""(?:on|"on"|'on'):(?:\s|$)""", line)), None)
    if start is None:
        raise AssertionError("the workflow has no top-level on: key")
    out = {"tags": [], "branches": [], "pull_request": False, "workflow_dispatch": False,
           "release": None}
    inline = _strip_comment(lines[start].split(":", 1)[1])
    if inline:
        events = _flow_or_block_list(inline, [])
        out["pull_request"] = "pull_request" in events
        out["workflow_dispatch"] = "workflow_dispatch" in events
        if "release" in events:
            out["release"] = []
        return out
    block = _nested_lines(lines, start + 1, 0)
    keyed = [line for line in block if line.strip() and not line.strip().startswith("#")]
    if not keyed:
        return out
    event_indent = min(_indent_of(line) for line in keyed)
    for i, line in enumerate(block):
        if not line.strip() or _indent_of(line) != event_indent:
            continue
        match = re.match(r"\s*([\w-]+):", line)
        if match is None:
            continue
        event = match.group(1)
        if event in ("pull_request", "workflow_dispatch"):
            out[event] = True
        if event not in ("push", "release"):
            continue
        if event == "release":
            out["release"] = []
        wanted = ("tags", "branches") if event == "push" else ("types",)
        filters = _nested_lines(block, i + 1, event_indent)
        keyed_filters = [ln for ln in filters if ln.strip() and not ln.strip().startswith("#")]
        if not keyed_filters:
            continue
        filter_indent = min(_indent_of(ln) for ln in keyed_filters)
        for j, inner in enumerate(filters):
            found = re.match(r"(\s*)([\w-]+):(.*)$", inner)
            if (found is None or _indent_of(inner) != filter_indent
                    or found.group(2) not in wanted):
                continue
            values = _flow_or_block_list(
                found.group(3), _nested_lines(filters, j + 1, filter_indent))
            out["release" if event == "release" else found.group(2)] = values
    return out


#: CR-MDB-104 §S1.1 — the name of ``test-python``'s step that installs the project.
INSTALL_PROJECT_STEP = "Install the project"
#: CR-MDB-104 §S1.1 — the step's ``run: |`` script, line by line as :func:`workflow_steps` reads it
#: (dedented, blank lines dropped): ``pyproject.toml`` read with ``tomllib`` at run time; a ``dev``
#: extra installs ``-e ".[dev]"``, a ``[project]`` without one ``-e .``, no file or no ``[project]``
#: nothing; a file that does not parse fails the step before any pip call. The test samples carry
#: it, and ``tests.test_ci_workflow``'s ``STEP_ORDER`` holds it joined with " / ".
INSTALL_PROJECT_RUN = (
    "target=$(python -c '",
    "import pathlib, tomllib",
    'path = pathlib.Path("pyproject.toml")',
    'data = tomllib.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}',
    'if "project" in data:',
    '    extras = data["project"].get("optional-dependencies", {})',
    '    print(".[dev]" if "dev" in extras else ".")',
    "')",
    'if [ -n "$target" ]; then',
    '  python -m pip install -e "$target"',
    "fi",
)


def install_project_step(indent: str = "      ") -> str:
    """The CR-MDB-104 §S1.1 step as workflow text, its ``- `` at ``indent`` (a sample's steps)."""
    return workflow_run_step(INSTALL_PROJECT_STEP, INSTALL_PROJECT_RUN, indent)


def workflow_run_step(name: str, lines, indent: str = "      ") -> str:
    """A named ``run`` step as workflow text, its ``- `` at ``indent``: one line as a plain
    ``run:`` scalar, more as a ``run: |`` block (what :func:`workflow_steps` reads back as
    ``lines``)."""
    lines = tuple(lines)
    if len(lines) == 1:
        return f"{indent}- name: {name}\n{indent}  run: {lines[0]}\n"
    body = "".join(f"{indent}    {line}\n" for line in lines)
    return f"{indent}- name: {name}\n{indent}  run: |\n{body}"


# ------------------------------------------------------------ CR-MDB-114 the hermetic steps ----
# The spec's texts, line by line as :func:`workflow_steps` reads a step's ``run`` (dedented, blank
# lines dropped, the relative indent kept): the rendered steps are asserted against them exactly,
# and the test samples carry them (:func:`cache_build_backend_step`, :func:`hermetic_steps`).

#: CR-MDB-114 §S2 — the ``crucible-axi`` version every rendered install step names.
CRUCIBLE_AXI_PIN = "0.5.0"
#: CR-MDB-114 §S3.1 — python's cache step, run before the hermetic steps.
CACHE_BUILD_BACKEND_STEP = "Cache the build backend"
CACHE_BUILD_BACKEND_RUN = (
    "if python -c '",
    "import pathlib, sys, tomllib",
    'path = pathlib.Path("pyproject.toml")',
    'data = tomllib.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}',
    'sys.exit(0 if "build-system" in data else 1)',
    "'; then",
    '  UV_CACHE_DIR="$RUNNER_TEMP/uv-cache" uv build --out-dir "$RUNNER_TEMP/warm-build"',
    "fi",
)
#: CR-MDB-114 §S1.2 — the step installing Crucible's hermetic runner.
HERMETIC_INSTALL_STEP = "Install Crucible's hermetic runner"
#: CR-MDB-114 §S1.3 — the step allowing unprivileged user namespaces.
HERMETIC_USERNS_STEP = "Allow unprivileged user namespaces (the hermetic runner)"
HERMETIC_USERNS_RUN = (
    "if [ -e /proc/sys/kernel/apparmor_restrict_unprivileged_userns ]; then",
    "  sudo sysctl -w kernel.apparmor_restrict_unprivileged_userns=0",
    "fi",
)
#: CR-MDB-114 §S1.4 — the deliberate trip.
HERMETIC_TRIP_STEP = "Deliberate trip — a probe to 3849 fails the hermetic runner"
HERMETIC_TRIP_RUN = (
    "set +e",
    'log="$RUNNER_TEMP/hermetic/trip"',
    'python3 "$RUNNER_TEMP/crucible/clients/_crucible_hermetic.py" \\',
    '  --log-dir "$log" --port 3849 -- \\',
    "  curl -sS -o /dev/null http://127.0.0.1:3849/hermetic-trip-probe",
    "status=$?",
    "set -e",
    'if [ "$status" -ne 99 ]; then',
    '  echo "::error::the hermetic runner exited $status, not the tripwire\'s code 99"',
    "  exit 1",
    "fi",
    "if ! grep -q '^HIT .* port=3849 ' \"$log/tripwire.log\" \\",
    "    || ! grep -q '| GET /hermetic-trip-probe ' \"$log/tripwire.log\"; then",
    '  echo "::error::the tripwire log names no port=3849 hit of the probe"',
    "  exit 1",
    "fi",
)
#: CR-MDB-114 §S1.5 — the step running the part's test command through the runner.
HERMETIC_TESTS_STEP = "Run the tests (hermetic)"
#: CR-MDB-114 §S3 — python's test command inside the runner.
PYTHON_HERMETIC_COMMAND = ('env UV_CACHE_DIR="$RUNNER_TEMP/uv-cache" UV_OFFLINE=1 '
                           "python -m unittest discover -s tests -t .")


def hermetic_install_run(version: str = CRUCIBLE_AXI_PIN) -> tuple[str, ...]:
    """CR-MDB-114 §S1.2 — the install step's ``run`` for ``crucible-axi==<version>``."""
    return (f'uv tool run --from "crucible-axi=={version}" --python 3.14 crucible-axi install '
            '--target-dir "$RUNNER_TEMP/crucible" --no-service',)


def hermetic_tests_run(command: str) -> tuple[str, ...]:
    """CR-MDB-114 §S1.5 — the runner step's ``run`` around a part's test ``command``."""
    return ('python3 "$RUNNER_TEMP/crucible/clients/_crucible_hermetic.py" \\',
            '  --log-dir "$RUNNER_TEMP/hermetic/test" --port 3849 -- \\',
            f"  {command}")


def cache_build_backend_step(indent: str = "      ") -> str:
    """The CR-MDB-114 §S3.1 step as workflow text, its ``- `` at ``indent``."""
    return workflow_run_step(CACHE_BUILD_BACKEND_STEP, CACHE_BUILD_BACKEND_RUN, indent)


def hermetic_steps(command: str, version: str = CRUCIBLE_AXI_PIN, indent: str = "      ") -> str:
    """CR-MDB-114 §S1.2–§S1.5 as workflow text, in order, the runner around ``command``."""
    return "".join(workflow_run_step(name, lines, indent) for name, lines in (
        (HERMETIC_INSTALL_STEP, hermetic_install_run(version)),
        (HERMETIC_USERNS_STEP, HERMETIC_USERNS_RUN),
        (HERMETIC_TRIP_STEP, HERMETIC_TRIP_RUN),
        (HERMETIC_TESTS_STEP, hermetic_tests_run(command))))


#: CR-MDB-114 §S5 — the header's paragraphs on the hermetic runner, its limits and arduino's
#: ``ci-setup``: after the red-run paragraph, before ``# One-time setup:``, each line as rendered.
HERMETIC_HEADER = """\
#
# Hermetic tests: each test job runs its tests through Crucible's
# hermetic runner, behind a tripwire on port 3849; a deliberate trip
# first proves the runner fires. Every step that needs the network
# runs before it. crucible-axi is pinned; a newer one arrives when the
# workflow is rendered again.
#
# Two limits. python warms only uv's build backend: a suite that
# builds with pip, or installs its package with runtime dependencies
# inside the run, gets nothing offline. maven builds and tests once
# online before the hermetic run, so its job takes the suite's time
# twice; the wrapper's distribution and the local repository live
# under $RUNNER_TEMP, as the runner's empty HOME hides ~/.m2.
#
# arduino: an optional executable .github/scripts/ci-setup runs first,
# outside the hermetic runner, for anything that needs the network. It
# names its stores for the later steps through $GITHUB_ENV and
# $GITHUB_PATH; a variable it exports in its own process does not
# reach them.
"""
#: Where :data:`HERMETIC_HEADER` sits: between the red-run paragraph and the one-time setup.
HERMETIC_HEADER_BEFORE = "# a hotfix branch.\n"
HERMETIC_HEADER_AFTER = "#\n# One-time setup:\n"

#: CR-MDB-115 §S3 — the project visibilities ``workflows.render`` takes, keyword-only.
VISIBILITIES = ("public", "private")
#: CR-MDB-115 §S3 — each visibility's push-branches line, in flow form, as rendered.
PUSH_BRANCHES_LINES = {
    "private": '    branches: [master, "release/**", "hotfix/**"]\n',
    "public": '    branches: [develop, master, "release/**", "hotfix/**"]\n',
}
#: CR-MDB-115 §S3 — the header's paragraph on a public project's develop run, the same in every
#: render: after "Every publish needs the tests.", before "Recovery:", each line as rendered.
DEVELOP_HEADER = """\
#
# A public project's workflow also runs on every develop push. There,
# only the test jobs run: every other job's `if:` holds it to its own
# branch or event.
"""
#: Where :data:`DEVELOP_HEADER` sits: between the publish line and the recovery paragraph.
DEVELOP_HEADER_BEFORE = "# Every publish needs the tests.\n"
DEVELOP_HEADER_AFTER = "#\n# Recovery: "


def _find_pi_package_root(pi_binary_resolved: Path) -> Path | None:
    """Walk up from the resolved `pi` binary looking for the un-bundled
    package root (needs `dist/core/extensions/loader.js` -- the compiled
    single-file `dist/bundle/cli.js` alone does not expose jiti loading).

    One copy, shared by `test_pi_hook_runtime` and `test_skill_frontmatter`
    (CR-MDB-065 §S3.2); each imports it under this name, so a skip test patches
    it on the importing module, where that module's resolver looks it up."""
    for parent in pi_binary_resolved.parents:
        if (parent / "dist" / "core" / "extensions" / "loader.js").is_file():
            return parent
    return None


#: CR-MDB-095 §S3.1/§S3.3 — the claims the trust writer retires from Model B's own texts (the
#: module docstrings of ``project_trust`` and ``permission_policy``, ``scaffold``'s comments at
#: the trust step), each ``(label, regex)`` matched on the text lower-cased, backticks dropped and
#: whitespace collapsed.
RETIRED_TRUST_CLAIMS = (
    ("read-only", re.compile(r"(?<![\w-])read-only(?![\w-])")),
    ("never edits trust.json",
     re.compile(r"\bnever (?:edits|changes|writes|modifies) (?:<agent-dir>/|~/\.pi/agent/)?trust\.json\b")),
    ("does not read or report your global policy",
     re.compile(r"\b(?:does not|doesn't|never|no longer) reads?(?: or reports?)? "
                r"(?:your |the user's |the )?global (?:pi )?(?:permission )?(?:policy|config)")),
)


def retired_trust_claims(text: str) -> list[str]:
    """The labels of :data:`RETIRED_TRUST_CLAIMS` that ``text`` still makes (CR-MDB-095 §S3.3);
    shared by ``test_project_trust`` and ``test_project_permission_policy``."""
    flat = re.sub(r"\s+", " ", text.replace("`", "")).lower()
    return [label for label, pattern in RETIRED_TRUST_CLAIMS if pattern.search(flat)]


# ------------------------------------------------ the declaration schema fixture (CR-MDB-099 §S9) ----

#: The declaration-schema version Crucible 0.5.0 installs, and the one Model B's writer was built
#: against (CR-MDB-099 §S1.6).
DECLARATION_SCHEMA_VERSION = 13


def declaration_schema_fixture(version: int = DECLARATION_SCHEMA_VERSION) -> dict:
    """A fresh declaration schema, modelled on the bun, rust, arduino, maven and python parts of
    the one Crucible 0.5.0 installs beside its clients (``crucible-declaration.schema.json``,
    version 13), with its ``reserved_frameworks`` and ``writer`` (CR-MDB-099 §S9, CR-MDB-110 §S2.5,
    CR-MDB-111 §S1.3, CR-MDB-112 §S1.3: every test builds its own schema; no test but the
    conformance checks reads the installed file). Each call builds a new dict, so a test may cut or
    change parts of it."""
    stream_entry = {"codec": {"values": {"board-listed": "codecs.stream"}, "default": None,
                              "required": True},
                    "path": {"values": ["env:CRUCIBLE_STREAM"], "default": None, "required": True}}
    bun = {
        "location": {"file": "package.json", "table": "crucible.targets"},
        "entry": {
            "key": {
                "form": "script",
                "gate": {"template": "test:<tier>", "exempt": ["bun-test"], "in": "scripts",
                         "marked": "exempt"},
                "marker": {"field": "test", "values": [True], "at_most": 1,
                           "script": "present-with-body", "entry_not_a_table": "skipped"},
            },
            "open": True,
            "other_stacks": "refused",
            "refused": [],
            "requires": {"one_of": ["stream", "junit"]},
            "fields": {
                "framework": {"values": ["bun-test", "vitest", "playwright", "playwright-bdd"],
                              "default": None, "required": True},
                "stream": {"default": None, "required": False, "excludes": ["junit", "console"],
                           "open": True, "fields": stream_entry},
                "junit": {"values": {"pattern": ["flag", "env:<VAR>"]}, "default": None,
                          "required": False, "excludes": ["stream"]},
                "console": {"values": {"board-listed": "codecs.view"}, "default": None,
                            "required": False, "requires": {"junit": True}, "excludes": ["stream"],
                            "when": {"bun-console": {"requires": {"framework": ["bun-test"]}}}},
                "coverage": {"values": ["lcov"], "default": None, "required": False,
                             "requires": {"junit": ["flag"], "framework": ["bun-test"]}},
            },
            "shape": {"targets_not_a_table": "undeclared", "entry_not_a_table": "refused"},
        },
        "package": {"file": "package.json",
                    "refused": ["crucible.reportPath", "crucible.rawReport", "crucible.testScript"]},
        "stack_table": {
            "file": "crucible.toml",
            "table": "bun",
            "fields": {"package_dir": {"values": {"path": {"holds": "package.json"}},
                                       "default": None, "required": False}},
            "shape": {"file_does_not_parse": "undeclared"},
        },
    }
    rust = {
        "location": {"file": "crucible.toml", "table": "targets.<key>"},
        "entry": {
            "key": {"form": "profile"},
            "open": True,
            "other_stacks": "skipped",
            "refused": ["junit", "console", "coverage"],
            "fields": {
                "framework": {"values": ["nextest"], "default": "nextest", "required": False},
                "stream": {"default": {"codec": "nextest", "path": "stdout"}, "required": False,
                           "open": True,
                           "fields": {"codec": {"values": ["nextest"], "default": "nextest",
                                                "required": False},
                                      "path": {"values": ["stdout"], "default": "stdout",
                                               "required": False}}},
            },
            "shape": {"targets_not_a_table": "undeclared", "entry_not_a_table": "refused",
                      "file_does_not_parse": "refused"},
        },
    }
    arduino = {
        "location": {"file": "crucible.toml", "table": "targets.<key>"},
        "entry": {
            "key": {"form": "dir/target", "dir_default": "tests/native"},
            "open": True,
            "other_stacks": "skipped",
            "refused": ["junit", "console", "coverage"],
            "fields": {
                "framework": {"values": ["arduino-native"], "default": None, "required": True},
                "stream": {"default": None, "required": True, "open": True,
                           "fields": {"codec": {"values": ["crucible-events"], "default": None,
                                                "required": True},
                                      "path": {"values": ["env:CRUCIBLE_STREAM"],
                                               "default": None, "required": True}}},
            },
            "shape": {"targets_not_a_table": "undeclared", "entry_not_a_table": "refused",
                      "file_does_not_parse": "refused"},
        },
    }
    maven = {
        "location": {"file": "crucible.toml", "table": "targets.<key>"},
        "entry": {
            "key": {"form": "tier"},
            "open": True,
            "other_stacks": "skipped",
            "refused": ["junit", "stream", "coverage"],
            "fields": {
                "framework": {"values": ["surefire"], "default": None, "required": True},
                "console": {"values": ["surefire-console"], "default": None, "required": True},
            },
            "shape": {"targets_not_a_table": "undeclared", "entry_not_a_table": "refused",
                      "file_does_not_parse": "refused"},
        },
    }
    python = {
        "location": {"file": "crucible.toml", "table": "targets.<key>"},
        "entry": {
            "key": {"form": "tier[/label]",
                    "tiers": ["unit", "module", "integration", "e2e", "bdd"],
                    "label": "non-empty"},
            "open": True,
            "other_stacks": "skipped",
            "frameworkless": "skipped",
            "refused": [],
            "fields": {
                "framework": {"values": ["unittest", "pytest"], "default": None,
                              "required": True},
                "start_dir": {"values": {"path": {"is": "directory", "exists": "optional"}},
                              "default": None, "required": True},
                "pattern": {"values": {"pattern": ["<PATTERN>"]}, "default": None,
                            "required": False},
            },
            "shape": {"targets_not_a_table": "undeclared", "entry_not_a_table": "skipped",
                      "file_does_not_parse": "refused"},
        },
        "stack_table": {
            "file": "crucible.toml",
            "table": "python",
            "fields": {"runner": {"values": ["unittest", "pytest"], "default": "unittest",
                                  "required": False, "overridden_by": "--runner"}},
            "shape": {"file_does_not_parse": "undeclared"},
        },
    }
    return {
        "version": version,
        "stacks": {"bun": bun, "rust": rust, "arduino": arduino, "maven": maven,
                   "python": python},
        "reserved_frameworks": {
            "bun": ["bun-test", "vitest", "playwright", "playwright-bdd"],
            "rust": ["nextest"],
            "python": ["pytest", "unittest"],
            "maven": ["surefire"],
            "arduino": ["arduino-native"],
        },
        "writer": {
            "writes": "known",
            "always_writes": ["framework"],
            "unknown_field": "keep",
            "newer_version": {"writes": "known", "warn": True, "names_version": True,
                              "blocked": False},
            "no_schema": {"writes": "nothing-unchecked", "warn": True, "blocked": False},
        },
    }


def write_declaration_manifest(home, schema: dict, *, version: int | None = None) -> Path:
    """Write ``schema`` to ``<home>/.crucible/clients/crucible-declaration.schema.json`` and a
    ``<home>/.crucible/crucible-clients.json`` whose ``declaration_schema`` names it, with
    ``version`` (default: the schema's own) — the way Crucible's installer records it, the path
    absolute (CR-MDB-099 §S1.1, §S9). Returns the schema file's path."""
    crucible = Path(home) / ".crucible"
    schema_path = crucible / "clients" / "crucible-declaration.schema.json"
    schema_path.parent.mkdir(parents=True, exist_ok=True)
    schema_path.write_text(json.dumps(schema, indent=2) + "\n", encoding="utf-8")
    manifest = {
        "clients": {"bun": str(crucible / "clients" / "bun-crucible.py"),
                    "rust": str(crucible / "clients" / "rust-crucible.py")},
        "declaration_schema": {"path": str(schema_path),
                               "version": schema["version"] if version is None else version},
        "version": "0.5.0",
    }
    (crucible / "crucible-clients.json").write_text(json.dumps(manifest, indent=2) + "\n",
                                                    encoding="utf-8")
    return schema_path


#: A ``[targets.<key>]`` header line, alone on its line (CR-MDB-112 §S2.5).
_PROPOSED_HEADER = re.compile(r"^\[targets\.[^\[\]]+\]$")
#: A line of a proposed TOML block: a table header or a ``key = value`` line.
_PROPOSED_LINE = re.compile(r'^(?:\[[^\[\]]+\]|[A-Za-z0-9_"-]+ = .*)$')


def proposed_toml(followup: str) -> str:
    """The TOML block a declaration follow-up proposes (CR-MDB-112 §S2.5): its lines from the
    first line that is a ``[targets.<key>]`` header alone, up to the first line that is neither a
    table header, a ``key = value`` line nor blank, each stripped of its indent (``""`` when it
    proposes none). Shared by the step's tests and the installed python client's conformance
    check, which adds the block to a project's ``crucible.toml``."""
    lines = [line.strip() for line in followup.splitlines()]
    start = next((i for i, line in enumerate(lines) if _PROPOSED_HEADER.match(line)), None)
    if start is None:
        return ""
    block = []
    for line in lines[start:]:
        if line and not _PROPOSED_LINE.match(line):
            break
        block.append(line)
    return "\n".join(block).strip() + "\n"
