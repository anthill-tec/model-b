#!/usr/bin/env python3
# Owner: Model B (roundhouse/model-b) — added by CR-MDB-119 §S1.
# Consuming skills: scope-probing (the stack skill rendered into a python, bun, rust,
#   quarkus or java project's .agents/skills/).
#
"""scope-probe — check a project's declared gate-scope map against known changes.

Each probe in a tab-separated probe set names a change (one or more paths) and the
selection the scoped pre-merge gate is expected to make for it. For each probe the tool
makes a temporary detached worktree at the map's base, changes the probe's paths by one
appended line each, runs the stack client's `pre-merge-gate --scope` there, reads the
gate's selection from its envelope, and compares it with the expected one. The worktree
is removed after every probe, also on Ctrl+C.

The probe set: one probe per line, tab-separated, `#` comments and blank lines skipped:

  <name> <expected> <path> [<path> ...]

<expected> is a comma-separated suite list, or FULL:<reason> with the reason one of
full-glob, unmapped, all-ignored or no-narrowable-suite.

Output: <out>/summary.tsv (probe, expected, actual, verdict, secs), each gate's stdout and
stderr under <out>/<probe>.envelope and <out>/<probe>.stderr, and an AXI envelope on
stdout. Progress goes to stderr.

Exit codes: 0 every probe matched; 1 a probe mismatched or errored; 2 usage error (no
gate ran); 130 interrupted (after cleanup).

Arguments after `--` are passed to every gate run.
"""

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import tomllib
from pathlib import Path

# Model B's own TOON codec (`toon.py`) sits BESIDE this script; the insert makes it
# importable wherever the bundle is deployed. It ENCODES this tool's envelope only: the
# gate's `scopeSelection` block is read by this tool's own line reader (`_read_selection`).
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

VERB = "scope-probe"
FULL_REASONS = ("full-glob", "unmapped", "all-ignored", "no-narrowable-suite")
#: Each covered stack's manifest client key.
STACK_CLIENTS = {"python": "python", "bun": "bun", "rust": "rust", "quarkus": "mvn",
                 "java": "mvn"}
#: The clients whose pre-merge-gate takes --reports and --log.
REPORTING_CLIENTS = ("python", "bun")
#: The gate flags this tool sets itself; a gate arg repeating one is a usage error.
OWNED_FLAGS = ("--scope", "--agent", "--project-dir", "--reports", "--log", "--suites",
               "--release", "--cycle")
DEFAULT_BASE = "develop"
TAG = "scope-probe"
HASH_SUFFIXES = (".py", ".sh", ".toml", ".yml", ".yaml", ".txt", ".cfg", ".ini")
SLASH_SUFFIXES = (".ts", ".tsx", ".js", ".mjs", ".rs", ".java", ".kt")
MARKUP_SUFFIXES = (".md", ".html", ".xml")
#: The files that take a bare newline: JSON and lockfiles, matched by suffix or by name.
BARE_SUFFIXES = (".json", ".lock", ".lockb")
BARE_NAMES = ("go.sum", "pnpm-lock.yaml")
SUMMARY_HEADER = "probe\texpected\tactual\tverdict\tsecs\n"
#: The --help text: this module's docstring.
_HELP = __doc__ or ""


class UsageError(Exception):
    """A check before any probe failed: exit 2, no gate runs."""


class DecodeError(Exception):
    """The gate's `scopeSelection` block could not be read."""


# --------------------------------------------------------------------------- output


def _progress(message: str) -> None:
    print(f"{VERB}: {message}", file=sys.stderr, flush=True)


def _emit(envelope: dict) -> None:
    import toon  # Model B's own codec, beside this script (see the sys.path insert)
    print(toon.encode({"axi": envelope}), flush=True)


def _refuse(message: str) -> int:
    _progress(f"usage error: {message}")
    _emit({"verb": VERB, "ok": False, "error": message, "warnings": []})
    return 2


# --------------------------------------------------------------------------- git


def _git(cwd, *args, check=True) -> subprocess.CompletedProcess:
    done = subprocess.run(["git", "-C", str(cwd), *args], capture_output=True, text=True)
    if check and done.returncode != 0:
        raise UsageError(f"git {' '.join(args)} failed in {cwd}: {done.stderr.strip()}")
    return done


def _top_level(path: Path):
    done = _git(path, "rev-parse", "--show-toplevel", check=False)
    return Path(done.stdout.strip()) if done.returncode == 0 else None


def _committed_text(project: Path, rev: str, rel: str):
    done = subprocess.run(["git", "-C", str(project), "show", f"{rev}:{rel}"],
                          capture_output=True)
    return done.stdout if done.returncode == 0 else None


# --------------------------------------------------------------------------- inputs


def _split_argv(argv: list) -> tuple:
    if "--" in argv:
        at = argv.index("--")
        return argv[:at], argv[at + 1:]
    return argv, []


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="scope-probe.py",
        usage="%(prog)s --spec PROBES [--stack STACK] [--project-dir DIR] [--agent ID] "
              "[--out DIR] [--only NAME] [-- GATE_ARGS ...]",
        description=_HELP.split("\n\n", 1)[0],
        epilog="\n\n".join(_HELP.split("\n\n")[1:]),
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("--spec", required=True, metavar="PROBES",
                        help="the probe set (tab-separated)")
    parser.add_argument("--stack", help="python, bun, rust, quarkus or java "
                                        "(default: the project's PROJECT_STACKS)")
    parser.add_argument("--project-dir", metavar="DIR",
                        help="the project's git top level (default: that of the cwd)")
    parser.add_argument("--agent", metavar="ID",
                        help="the agent id (default: WORKFLOW_ORCHESTRATOR)")
    parser.add_argument("--out", metavar="DIR", help="output directory (default: a new "
                                                     "temp directory)")
    parser.add_argument("--only", metavar="NAME", help="run only this probe")
    return parser


def _read_env_file(path: Path) -> dict:
    values = {}
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("export "):
            line = line[len("export "):].lstrip()
        key, sep, value = line.partition("=")
        if not sep:
            continue
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
            value = value[1:-1]
        values[key.strip()] = value
    return values


def _check_path(name: str, path: str) -> None:
    parts = path.split("/")
    if path.startswith("/") or os.path.isabs(path):
        raise UsageError(f"probe {name}: path {path} is absolute")
    if ".." in parts:
        raise UsageError(f"probe {name}: path {path} contains ..")
    if parts[0] == ".git":
        raise UsageError(f"probe {name}: path {path} lies under .git/")


def _check_name(name: str) -> None:
    """A probe name names its output files, so it must be safe as one file name."""
    if "/" in name or "\0" in name or name.startswith("."):
        raise UsageError(f"probe name {name!r} is not safe as a file name "
                         f"(no /, no NUL, no leading .)")


def _parse_spec(spec: Path) -> list:
    try:
        text = spec.read_text(encoding="utf-8")
    except OSError as exc:
        raise UsageError(f"cannot read the probe set {spec}: {exc}") from exc
    probes, seen = [], set()
    for number, raw in enumerate(text.splitlines(), 1):
        if not raw.strip() or raw.lstrip().startswith("#"):
            continue
        fields = [field.strip() for field in raw.split("\t")]
        if len(fields) < 3 or not all(fields):
            raise UsageError(f"{spec} line {number} is malformed (want <name> <expected> "
                             f"<path> [<path> ...], tab-separated): {raw!r}")
        name, expected, paths = fields[0], fields[1], fields[2:]
        _check_name(name)
        if name in seen:
            raise UsageError(f"probe name {name} is repeated ({spec} line {number})")
        seen.add(name)
        if expected.startswith("FULL:"):
            reason = expected[len("FULL:"):]
            if reason not in FULL_REASONS:
                raise UsageError(f"probe {name}: unknown FULL reason {reason} (one of "
                                 f"{', '.join(FULL_REASONS)})")
            suites = None
        else:
            suites = [suite.strip() for suite in expected.split(",")]
            if not all(suites):
                raise UsageError(f"probe {name}: malformed suite list {expected}")
        for path in paths:
            _check_path(name, path)
        probes.append({"name": name, "expected": expected, "suites": suites,
                       "paths": paths})
    return probes


def _resolve_project(value) -> Path:
    if value is None:
        top = _top_level(Path.cwd())
        if top is None:
            raise UsageError(f"{Path.cwd()} is not inside a git repository")
        return top
    given = Path(value)
    top = _top_level(given) if given.is_dir() else None
    if top is None or top.resolve() != given.resolve():
        raise UsageError(f"project dir {value} is not a git top level"
                         + (f" (its top level is {top})" if top is not None else ""))
    return top


def _resolve_client_key(stack, env_values: dict) -> str:
    if stack is not None:
        if stack not in STACK_CLIENTS:
            raise UsageError(f"stack {stack} is not covered (covered: "
                             f"{', '.join(STACK_CLIENTS)})")
        return STACK_CLIENTS[stack]
    declared = [s.strip() for s in env_values.get("PROJECT_STACKS", "").split(",")
                if s.strip()]
    if not declared:
        raise UsageError("no --stack given and the project's .env declares no PROJECT_STACKS")
    keys = sorted({STACK_CLIENTS[s] for s in declared if s in STACK_CLIENTS})
    if not keys:
        raise UsageError(f"PROJECT_STACKS names no covered stack: {', '.join(declared)} "
                         f"is not covered; pass --stack")
    if len(keys) > 1:
        raise UsageError(f"PROJECT_STACKS names more than one client ({', '.join(keys)}); "
                         f"pass --stack")
    return keys[0]


def _resolve_client(key: str) -> Path:
    manifest = Path.home() / ".crucible" / "crucible-clients.json"
    if not manifest.is_file():
        raise UsageError(f"the Crucible client manifest {manifest} is missing")
    try:
        clients = json.loads(manifest.read_text(encoding="utf-8")).get("clients") or {}
    except (OSError, ValueError, AttributeError) as exc:
        raise UsageError(f"cannot read the Crucible client manifest {manifest}: {exc}") from exc
    entry = clients.get(key) if isinstance(clients, dict) else None
    if not entry:
        raise UsageError(f"the Crucible client manifest {manifest} has no {key} client entry")
    client = Path(os.path.expanduser(str(entry)))
    if not client.is_file():
        raise UsageError(f"the {key} client {client} named by {manifest} does not exist")
    return client


def _scope_table(project: Path, rev: str):
    text = _committed_text(project, rev, "crucible.toml")
    if text is None:
        return None
    try:
        data = tomllib.loads(text.decode("utf-8"))
    except (UnicodeDecodeError, tomllib.TOMLDecodeError) as exc:
        raise UsageError(f"cannot parse {rev}'s crucible.toml: {exc}") from exc
    gate = data.get("gate")
    table = gate.get("scope") if isinstance(gate, dict) else None
    return table if isinstance(table, dict) else None


def _resolve_base(project: Path) -> str:
    """The starting base is `[gate.scope].base` in the crucible.toml committed at HEAD
    (default develop), never the working copy's; when that base's own committed table names
    another base, that one is used."""
    base = DEFAULT_BASE
    table = _scope_table(project, "HEAD")
    if table is not None and table.get("base"):
        base = str(table["base"])
    _verify_rev(project, base)
    table = _scope_table(project, base)
    if table is not None and table.get("base") and str(table["base"]) != base:
        base = str(table["base"])
        _verify_rev(project, base)
    return base


def _verify_rev(project: Path, rev: str) -> None:
    done = _git(project, "rev-parse", "--verify", "--quiet", f"{rev}^{{commit}}", check=False)
    if done.returncode != 0:
        raise UsageError(f"base {rev} does not resolve to a commit")


def _check_env_file(project: Path) -> dict:
    env_file = project / ".env"
    if not env_file.is_file():
        raise UsageError(f"the project's .env ({env_file}) is missing")
    if _git(project, "check-ignore", "-q", ".env", check=False).returncode != 0:
        raise UsageError("the project's .env is not ignored by git")
    values = _read_env_file(env_file)
    if not values.get("CRUCIBLE_PROJECT_KEY"):
        raise UsageError("the project's .env has an empty CRUCIBLE_PROJECT_KEY")
    return values


def _check_gate_args(gate_args: list) -> None:
    """Refuse an owned flag, whole or abbreviated (the clients' argparse accepts any
    unambiguous prefix of a long flag), in its ``--x`` and ``--x=`` forms."""
    for arg in gate_args:
        head = arg.split("=", 1)[0]
        if not head.startswith("--") or len(head) <= 2:
            continue
        for flag in OWNED_FLAGS:
            if flag.startswith(head):
                shown = flag if head == flag else f"{head} (an abbreviation of {flag})"
                raise UsageError(f"gate arg {shown} is set by this tool and may not be passed")


# --------------------------------------------------------------------------- probing


def _comment_line(rel: str) -> str:
    name = rel.rsplit("/", 1)[-1]
    lower = name.lower()
    if lower.endswith(BARE_SUFFIXES) or lower in BARE_NAMES:
        return ""
    if name == "Makefile" or lower.endswith(HASH_SUFFIXES):
        return f"# {TAG}"
    if lower.endswith(SLASH_SUFFIXES):
        return f"// {TAG}"
    if lower.endswith(MARKUP_SUFFIXES):
        return f"<!-- {TAG} -->"
    return TAG


def _change_path(tree: Path, rel: str) -> None:
    target = tree / rel
    target.parent.mkdir(parents=True, exist_ok=True)
    prefix = ""
    if target.is_file():
        data = target.read_bytes()
        if data and not data.endswith(b"\n"):
            prefix = "\n"
    try:
        with open(target, "a", encoding="utf-8") as fh:
            fh.write(prefix + _comment_line(rel) + "\n")
    except OSError as exc:
        raise UsageError(f"cannot change {rel}: {exc}") from exc


def _is_changed(tree: Path, rel: str) -> bool:
    done = _git(tree, "status", "--porcelain", "--untracked-files=all", "--", rel, check=False)
    return done.returncode == 0 and bool(done.stdout.strip())


def _envelope_lines(stdout: str) -> list:
    lines = stdout.splitlines()
    starts = [i for i, line in enumerate(lines) if line.startswith("axi:")]
    return lines[starts[-1]:] if starts else []


_KEY_LINE = re.compile(
    r'^(?P<key>"(?:[^"\\]|\\.)*"|[^\s:"\[{]+)(?:\[\d+\])?(?:\{[^}]*\})?:(?:\s+(?P<value>.*))?$')


def _indent(line: str) -> int:
    return len(line) - len(line.lstrip(" "))


def _key_value(line: str):
    """``(key, value)`` for one TOON ``key: value`` line, the key's quotes and its
    ``[N]``/``{fields}`` header stripped; ``None`` when the line is no such line."""
    match = _KEY_LINE.match(line.strip())
    if match is None:
        return None
    key = match.group("key")
    if key.startswith('"'):
        try:
            key = json.loads(key)
        except ValueError as exc:
            raise DecodeError(f"cannot read the key {key}: {exc}") from exc
    value = match.group("value")
    return key, (value.strip() if value is not None else None)


def _scalar(value):
    if value is None:
        return None
    if value.startswith('"'):
        try:
            return json.loads(value)
        except ValueError:
            return value
    return None if value == "null" else value


def _children(lines: list, start: int, parent_indent: int) -> list:
    """The lines nested under the header at ``start`` (deeper than ``parent_indent``)."""
    block = []
    for line in lines[start + 1:]:
        if line.strip() and _indent(line) <= parent_indent:
            break
        if line.strip():
            block.append(line)
    return block


def _top_fields(envelope: list) -> list:
    """``(index, line)`` for each line one level under ``axi:``."""
    body = [(i, line) for i, line in enumerate(envelope) if i > 0 and line.strip()]
    if not body:
        return []
    level = _indent(body[0][1])
    return [(i, line) for i, line in body if _indent(line) == level]


def _read_selection(envelope: list):
    """The gate's selection from its ``scopeSelection:`` block: ``FULL:<reason>`` or the
    sorted, comma-joined suite names; ``None`` when the envelope has no such block.

    The block is read line by line rather than through the TOON codec (the gate's suite
    keys are quoted, ``"test:unit"[1]: …``). Only ``scope``, ``reason`` and the keys one
    level under ``suites:`` are read; every other field (``units``, ``upstream``,
    ``ranWhole``, …) is skipped whole."""
    header = None
    for i, line in _top_fields(envelope):
        parsed = _key_value(line)
        if parsed is not None and parsed[0] == "scopeSelection":
            header = i
            break
    if header is None:
        return None
    block = _children(envelope, header, _indent(envelope[header]))
    if not block:
        raise DecodeError("the scopeSelection block is empty")
    level = _indent(block[0])
    fields, suites = {}, None
    for at, line in enumerate(block):
        if _indent(line) != level:
            continue
        parsed = _key_value(line)
        if parsed is None:
            raise DecodeError(f"cannot read scopeSelection line {line.strip()!r}")
        key, value = parsed
        fields[key] = value
        if key == "suites":
            suites = []
            nested = []
            for deeper in block[at + 1:]:
                if _indent(deeper) <= level:
                    break
                nested.append(deeper)
            if nested:
                suite_level = _indent(nested[0])
                for deeper in nested:
                    if _indent(deeper) != suite_level:
                        continue
                    entry = _key_value(deeper)
                    if entry is None:
                        raise DecodeError(f"cannot read suites line {deeper.strip()!r}")
                    suites.append(entry[0])
    scope = _scalar(fields.get("scope"))
    if scope == "full":
        reason = _scalar(fields.get("reason"))
        if not reason:
            raise DecodeError("scope is full but no reason is given")
        return f"FULL:{reason}"
    if scope == "scoped":
        if suites is None:
            raise DecodeError("scope is scoped but no suites are given")
        return ",".join(sorted(suites))
    raise DecodeError(f"unreadable scope {scope!r}")


def _envelope_failure(envelope: list) -> str:
    """The envelope's ``error``, else its first warning code."""
    fields = _top_fields(envelope)
    for _, line in fields:
        parsed = _key_value(line)
        if parsed is not None and parsed[0] == "error" and _scalar(parsed[1]):
            return str(_scalar(parsed[1]))
    for i, line in fields:
        stripped = line.strip()
        if not stripped.startswith("warnings"):
            continue
        cols = re.match(r"^warnings\[\d+\]\{([^}]*)\}:", stripped)
        rows = _children(envelope, i, _indent(line))
        if cols and rows:
            names = cols.group(1).split(",")
            cells = _cells(rows[0].strip())
            column = names.index("code") if "code" in names else 0
            if column < len(cells) and cells[column]:
                return cells[column]
        inline = re.match(r"^warnings\[\d+\]:\s+(.+)$", stripped)
        if inline:
            first = _cells(inline.group(1))
            if first and first[0]:
                return first[0]
        for row in rows:
            item = row.strip()
            if item.startswith("- "):
                parsed = _key_value(item[2:])
                if parsed is not None and parsed[0] == "code" and _scalar(parsed[1]):
                    return str(_scalar(parsed[1]))
                if parsed is None:
                    return str(_scalar(item[2:]))
    return "no-selection"


def _cells(text: str) -> list:
    """The comma-separated cells of one TOON row, quoted cells unquoted."""
    cells, current, quoted, escaped = [], [], False, False
    for char in text:
        if escaped:
            current.append(char)
            escaped = False
        elif char == "\\" and quoted:
            current.append(char)
            escaped = True
        elif char == '"':
            current.append(char)
            quoted = not quoted
        elif char == "," and not quoted:
            cells.append("".join(current).strip())
            current = []
        else:
            current.append(char)
    cells.append("".join(current).strip())
    return [str(_scalar(cell)) if cell else "" for cell in cells]


def _remove_worktree(project: Path, holder: Path, tree: Path) -> None:
    if tree.exists():
        done = _git(project, "worktree", "remove", "--force", str(tree), check=False)
        if done.returncode != 0:
            _progress(f"warning: git worktree remove failed: {done.stderr.strip()}")
    _git(project, "worktree", "prune", check=False)
    try:
        shutil.rmtree(holder)
    except OSError as exc:
        _progress(f"warning: cannot remove {holder}: {exc}")


def _run_probe(probe: dict, ctx: dict) -> str:
    """One probe, its worktree removed in a ``finally``: the actual answer."""
    project, out, name = ctx["project"], ctx["out"], probe["name"]
    holder = Path(tempfile.mkdtemp(prefix=f"{VERB}-"))
    tree = holder / "tree"
    try:
        _git(project, "worktree", "add", "--detach", "--quiet", str(tree), ctx["base"])
        shutil.copy2(project / ".env", tree / ".env")
        for rel in probe["paths"]:
            _change_path(tree, rel)
        for rel in probe["paths"]:
            if not _is_changed(tree, rel):
                return f"ERROR:path-not-a-change {rel}"
        argv = [sys.executable, str(ctx["client"]), "pre-merge-gate", "--scope",
                "--agent", ctx["agent"], "--project-dir", str(tree)]
        if ctx["key"] in REPORTING_CLIENTS:
            argv += ["--reports", str(out / f"{name}.reports"), "--log", str(out / f"{name}.log")]
        argv += ctx["gate_args"]
        env = dict(os.environ)
        if ctx["key"] == "python" and not env.get("PY_CRUCIBLE_PYTHON"):
            venv_python = project / ".venv" / "bin" / "python"
            if venv_python.exists():
                env["PY_CRUCIBLE_PYTHON"] = str(venv_python)
        stdout_path, stderr_path = out / f"{name}.envelope", out / f"{name}.stderr"
        with open(stdout_path, "wb") as stdout, open(stderr_path, "wb") as stderr:
            subprocess.run(argv, stdout=stdout, stderr=stderr, stdin=subprocess.DEVNULL,
                           cwd=str(tree), env=env)
        envelope = _envelope_lines(stdout_path.read_text(encoding="utf-8", errors="replace"))
        if not envelope:
            return "ERROR:no-envelope"
        try:
            selection = _read_selection(envelope)
        except DecodeError as exc:
            return f"ERROR:decode: {exc}"
        if selection is None:
            return f"ERROR:{_envelope_failure(envelope)}"
        return selection
    except UsageError as exc:
        return f"ERROR:{exc}"
    finally:
        _remove_worktree(project, holder, tree)


def _verdict(probe: dict, actual: str) -> str:
    if actual.startswith("ERROR:"):
        return "ERROR"
    if probe["suites"] is None:
        return "MATCH" if actual == probe["expected"] else "MISMATCH"
    if actual.startswith("FULL:"):
        return "MISMATCH"
    expected = ",".join(sorted(set(probe["suites"])))
    return "MATCH" if actual == expected else "MISMATCH"


# --------------------------------------------------------------------------- main


def _prepare(args, gate_args: list) -> dict:
    """Every check before any probe; a failure raises :class:`UsageError`."""
    _check_gate_args(gate_args)
    probes = _parse_spec(Path(args.spec))
    if args.only is not None:
        probes = [p for p in probes if p["name"] == args.only]
        if not probes:
            raise UsageError(f"--only names no probe: {args.only}")
    if args.stack is not None and args.stack not in STACK_CLIENTS:
        raise UsageError(f"stack {args.stack} is not covered (covered: "
                         f"{', '.join(STACK_CLIENTS)})")
    project = _resolve_project(args.project_dir)
    env_values = _check_env_file(project)
    key = _resolve_client_key(args.stack, env_values)
    client = _resolve_client(key)
    agent = args.agent or os.environ.get("WORKFLOW_ORCHESTRATOR") \
        or env_values.get("WORKFLOW_ORCHESTRATOR")
    if not agent:
        raise UsageError("no --agent given and no WORKFLOW_ORCHESTRATOR in the environment "
                         "or the project's .env")
    base = _resolve_base(project)
    table = _scope_table(project, base)
    if table is None and key in REPORTING_CLIENTS:
        raise UsageError(f"{base}'s crucible.toml declares no [gate.scope] table")
    if table is not None:
        declared = set((table.get("suites") or {}).keys()) \
            if isinstance(table.get("suites"), dict) else set()
        for probe in probes:
            for suite in probe["suites"] or ():
                if suite not in declared:
                    raise UsageError(f"probe {probe['name']}: suite {suite} is not among "
                                     f"{base}'s [gate.scope] suites")
    warnings = []
    local = project / "crucible.toml"
    local_bytes = local.read_bytes() if local.is_file() else None
    if local_bytes != _committed_text(project, base, "crucible.toml"):
        warnings.append(f"the main tree's crucible.toml differs from {base}'s: the probes "
                        f"test {base}'s map")
    return {"probes": probes, "project": project, "key": key, "client": client,
            "agent": agent, "base": base, "gate_args": gate_args, "warnings": warnings}


def main(argv=None) -> int:
    own, gate_args = _split_argv(list(sys.argv[1:] if argv is None else argv))
    args = _parser().parse_args(own)
    try:
        ctx = _prepare(args, gate_args)
    except UsageError as exc:
        return _refuse(str(exc))
    out = Path(args.out) if args.out else Path(tempfile.mkdtemp(prefix=f"{VERB}-out-"))
    out.mkdir(parents=True, exist_ok=True)
    out = out.resolve()  # the gate runs in the worktree: a relative path would land there
    ctx["out"] = out
    for warning in ctx["warnings"]:
        _progress(f"warning: {warning}")
    summary = out / "summary.tsv"
    summary.write_text(SUMMARY_HEADER, encoding="utf-8")
    results = []
    try:
        for probe in ctx["probes"]:
            _progress(f"probe {probe['name']}: running the gate at {ctx['base']}")
            started = time.monotonic()
            actual = _run_probe(probe, ctx)
            secs = round(time.monotonic() - started, 1)
            verdict = _verdict(probe, actual)
            _progress(f"probe {probe['name']}: {verdict} (expected {probe['expected']}, "
                      f"actual {actual})")
            results.append({"probe": probe["name"], "expected": probe["expected"],
                            "actual": actual, "verdict": verdict, "secs": secs})
            with open(summary, "a", encoding="utf-8") as fh:
                fh.write(f"{probe['name']}\t{probe['expected']}\t{actual}\t{verdict}\t{secs}\n")
    except KeyboardInterrupt:
        _progress("interrupted; the probe's worktree was removed")
        return 130
    counts = {verdict: sum(1 for r in results if r["verdict"] == verdict)
              for verdict in ("MATCH", "MISMATCH", "ERROR")}
    ok = counts["MISMATCH"] == 0 and counts["ERROR"] == 0
    _emit({"verb": VERB, "ok": ok, "probes": results, "matched": counts["MATCH"],
           "mismatched": counts["MISMATCH"], "errors": counts["ERROR"], "out": str(out),
           "warnings": ctx["warnings"]})
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
