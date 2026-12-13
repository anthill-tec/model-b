"""Client-path anchoring gates — CR-MDB-020 §S1–§S4.

Contract: ``docs/changes/CR-MDB-020-client-path-anchoring.md``. Every Crucible client reference
names the installed, published client ``~/.crucible/clients/<stack>-crucible.py`` (listed in
Crucible's manifest ``~/.crucible/crucible-clients.json``), never a personal checkout of the
Crucible project, an unrooted ``clients/`` path, or the retired ``~/.claude/scripts/`` mirror.

Class map:

- ``ClientPathAnchoringS1Test`` — §S1 text anchors over the named files (report bundles, the
  ``crucible`` skill and its references, the memory templates, ``AGENTS.md``, the two
  ``block-direct-*`` hooks, ``java-orchestration.md``). Meaning-bearing anchors, not sentences.
  It also pins the runner hooks' reasons (CR-MDB-062 §S4) and the bun reason's forms, tier line
  and runner line (CR-MDB-066 §S3, ``bun_reason_findings``), and the bun hook's docstring
  (CR-MDB-079 §S6.2, ``bun_docstring_findings``), both migrated to Crucible 0.5.0's
  ``crucible.targets`` declaration (CR-MDB-108 §S3), and no runner hook stating a client gap as
  known (CR-MDB-108 §S10, ``RETIRED_CLIENT_GAPS``).
- ``ClientPathAnchoringS2Test`` — §S2 the anchoring gate over the exact tree list, with its
  exemption list asserted exactly, plus detector fixtures.
- ``ClientContractS3Test`` — §S3 every ``<stack>-crucible.py <verb> [--flags]`` invocation under
  the four trees checked against ``~/.crucible/clients/<stack>-crucible.py <verb> --help``. Only
  ``--help`` is ever run; the module skips (naming the missing path) with no released client.
- ``ToolContractS4Test`` — §S4 the harness-tool ratchet over ``skills-src/`` against the committed
  baseline ``TOOL_BASELINE`` (a dict in THIS module — the baseline lives beside the gate that
  reads it), plus the strict Pi tool-list check over ``generator/stacks/*.toml``.

§S3 parsing rules. An invocation is a ``<name>-crucible.py`` token followed by whitespace and a
verb, and it is read only inside a CODE context: a fenced block (backslash continuations are
joined into one logical line reported at its first line), an inline code span (the span ends the
command), or a double-quoted TOML string value (the closing quote ends it). Prose outside code is
never read, so "the rust-crucible.py wrapper" is not a verb. The command also ends at a shell
operator (``|``, ``||``, ``&&``, ``;``, ``>``) or a ``#`` comment token. A verb or token written as
a placeholder (``<…>``, ``{…}``, ``$…``) is not checked; only ``--long`` flags are checked, each
against the ``usage:`` block of the verb's ``--help``.

§S4 vocabulary rule. Claude Code tool names that are not ordinary words (``TaskUpdate``,
``EnterWorktree``, ``run_in_background``, ``dangerouslyDisableSandbox``, the ``sandesh_*`` MCP
verbs, …) count as whole-word, case-sensitive matches bounded by alphanumerics only, so an
MCP-qualified spelling (``mcp__sandesh__sandesh_send``) still counts. Claude Code tool names that
ARE ordinary English words (``Bash``, ``Read``, ``Write``, ``Edit``, ``Monitor``, …) count only when
written as a whole inline code span (`` `Write` ``) or as ``<Name> tool`` ("the Monitor tool").
Pi's ``PI_TOOL_NAMES`` keys follow the same split: a key that is a plain word
(``read``, ``write``, ``edit``, ``grep``, ``find``, ``ls``) counts only as a whole code span or
``<name> tool``, a key
that is not (``ctx_read``, …) counts whole-word. Without that split the scan would count every
"read the spec" in the skills and the baseline would measure English, not tool names.
"""

import ast
import functools
import json
import os
import re
import subprocess
import sys
import tempfile
import tomllib
import unittest
from pathlib import Path

from modelb_axi.agents import PI_TOOL_NAMES, ROLE_DENIED_TOOLS
from tests._helpers import (
    GIT_ISOLATION_ENV,
    ORCHESTRATION_REFERENCES,
    at_line,
    run_hook,
)

REPO_ROOT = Path(__file__).resolve().parents[1]

SKILLS_SRC = REPO_ROOT / "skills-src"
HOOK_SCRIPTS = REPO_ROOT / "hooks-src" / "scripts"

#: The released clients, by file name — ``crucible-clients.json`` 0.2.2 lists exactly these.
RELEASED_CLIENT_NAMES = ("arduino", "bun", "mvn", "python", "rust")
#: Where they are installed. Read ONLY by §S3, and only ever with ``--help``.
RELEASED_CLIENTS_DIR = Path.home() / ".crucible" / "clients"
#: The anchored spelling every Model B surface uses.
ANCHOR = "~/.crucible/clients/"
MANIFEST_NAME = "crucible-clients.json"

REPORT_BUNDLE_CLIENTS = {
    "crucible-report-arduino": "arduino-crucible.py",
    "crucible-report-bun": "bun-crucible.py",
    "crucible-report-java": "mvn-crucible.py",
    "crucible-report-python": "python-crucible.py",
    "crucible-report-rust": "rust-crucible.py",
}
REFERENCE_CLIENTS = {
    "arduino.md": "arduino-crucible.py",
    "bun.md": "bun-crucible.py",
    "java.md": "mvn-crucible.py",
    "python.md": "python-crucible.py",
    "rust.md": "rust-crucible.py",
}

# ----------------------------------------------------------------- §S2 scope ----

#: §S2 — the gated trees, exactly as the spec lists them.
#: MIGRATED at CR-MDB-068 C3 RED (§S8): ``workflows-src/`` ships (the rendered release
#: workflow's parts and scripts) and is gated with the other asset roots (was without it).
GATED_TREES = (
    "skills-src",
    "generator",
    "hooks-src",
    "contracts",
    "modelb_axi",
    "scripts",
    "workflows-src",
    "docs/research",
    "docs/install-guide.md",
    "README.md",
    "AGENTS.md",
    "tests",
)
#: §S2 — exempt path prefixes (dated records). CR-MDB-032 §S1 dropped ``tests/``: the gate scans
#: the suite too, so its detector fixtures build every forbidden spelling from split literals.
EXEMPT_PREFIXES = ("archive/", "audits/", "docs/changes/")
#: §S2 — the one exempt LINE: the handover's provenance line (file, line prefix).
PROVENANCE_EXEMPTION = ("skills-src/CRUCIBLE-HANDOVER.md", "- **Origin repo:** ")
#: §S2 — the one exempt FILE: the verbatim secured record of Crucible's guard suite (a historical
#: artifact, not instructions) — orchestrator ruling on CR-MDB-020 C1 RED; the spec is amended.
EXEMPT_FILES = ("docs/research/crucible-clients-skills-guard.test.ts",)

#: Split literals (CR-MDB-032 §S1): with ``tests/`` gated, this module must not itself carry the
#: checkout, unrooted or mirror spellings its fixtures exercise, so it assembles them from parts.
_CHECKOUT = "data" + "_projects/crucible"
_RUST_CLIENT = "rust" + "-crucible.py"

CLIENT_FILE_RE = r"(?:[a-z]+|<stack>|\{stack\}|\*)-crucible\.py"
RE_CHECKOUT = re.compile(re.escape(_CHECKOUT))
#: §S2 — every client file named under a directory; group 1 is the directory token (no whitespace,
#: quote, backtick, bracket or paren), so ``<crucible-clients>/…`` and ``crucible:clients/…`` are
#: read whole.
RE_CLIENT_IN_DIR = re.compile(r"([^\s`'\"()\[\]]*)/" + CLIENT_FILE_RE)
#: §S2 — the only directories a client may be named under: the anchor, and its ``$HOME`` spelling.
ANCHORED_CLIENT_DIRS = ("~/.crucible/clients", "$HOME/.crucible/clients", "${HOME}/.crucible/clients")
RE_MIRROR = re.compile(r"\.claude/scripts/[\w<>{}*./-]*-crucible\.py")

# ------------------------------------------------------------------ utils -------

_SKIP_DIRS = {"__pycache__"}


def _iter_text_files(root, rel_root):
    """Yield (rel, text) for every UTF-8 file under ``root/rel_root`` (dir or file)."""
    target = root / rel_root
    if target.is_file():
        paths = [target]
    elif target.is_dir():
        paths = sorted(p for p in target.rglob("*") if p.is_file())
    else:
        return
    for path in paths:
        rel = path.relative_to(root).as_posix()
        parts = Path(rel).parts
        if any(p in _SKIP_DIRS or (p.startswith(".") and p != ".") for p in parts):
            continue
        try:
            text = path.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            continue
        yield rel, text


def _read(rel):
    return (REPO_ROOT / rel).read_text(encoding="utf-8")


def _paragraphs(text):
    """Blank-line separated paragraphs, whitespace-normalised to one line each."""
    return [" ".join(chunk.split()) for chunk in re.split(r"\n\s*\n", text) if chunk.strip()]


def _sentences(text):
    out = []
    for para in _paragraphs(text):
        out.extend(s for s in re.split(r"(?<=[.!?])\s+(?=[A-Z`*(])", para) if s)
    return out


# ------------------------------------------------------------ §S2 detector ------


def _anchoring_hits(root, trees=GATED_TREES):
    """Return [(rel, lineno, kind, line)] — every unanchored client path in ``trees``.

    kinds: ``checkout`` (a personal Crucible checkout), ``unrooted`` (a client file named under a
    directory that is not one of ``ANCHORED_CLIENT_DIRS``), ``mirror`` (the retired
    ``~/.claude/scripts/…-crucible.py``, including sub-directories). A bare ``<stack>-crucible.py``
    with no directory names no location and is not a hit.
    """
    hits = []
    for tree in trees:
        for rel, text in _iter_text_files(root, tree):
            if rel.startswith(EXEMPT_PREFIXES) or rel in EXEMPT_FILES:
                continue
            for lineno, line in enumerate(text.splitlines(), 1):
                if rel == PROVENANCE_EXEMPTION[0] and line.startswith(PROVENANCE_EXEMPTION[1]):
                    continue
                if RE_CHECKOUT.search(line):
                    hits.append((rel, lineno, "checkout", line))
                for m in RE_CLIENT_IN_DIR.finditer(line):
                    directory = m.group(1).rsplit("=", 1)[-1].lstrip("*")
                    if directory in ANCHORED_CLIENT_DIRS or ".claude/scripts" in directory:
                        continue  # anchored, or the mirror (reported under its own kind)
                    hits.append((rel, lineno, "unrooted", line))
                    break
                if RE_MIRROR.search(line):
                    hits.append((rel, lineno, "mirror", line))
    return hits


def _fmt_hits(hits):
    return "\n".join(f"  {rel}:{n} [{kind}] {line.strip()[:150]}" for rel, n, kind, line in hits)


# ------------------------------------------------- §S1 copy/vendor detector -----

#: §S1 — a site-packages / package-internal client path, a Model B copy of a client, or an
#: instruction to copy, patch or edit one. The required statement "not shipped, vendored or
#: maintained by Model B" must NOT match (proved by a fixture below).
COPY_PATTERNS = (
    ("site-packages client path", re.compile(r"site-packages\S*crucible|crucible\S*site-packages", re.I)),
    ("package-internal client path", re.compile(r"_assets/\S*-crucible\.py")),
    ("project-vendored client copy", re.compile(r"project-vendored", re.I)),
    ("vendored clients/ copy", re.compile(r"vendored\s+`?clients/", re.I)),
    ("vendor a copy", re.compile(r"\bvendor(?:ed)?\s+a\s+copy\b", re.I)),
    ("copy is valid", re.compile(r"\bcopy\s+is\s+valid\b", re.I)),
    ("Model B copy of a client", re.compile(r"\bModel B(?:'s)?\s+(?:own\s+)?cop(?:y|ies)\b", re.I)),
    (
        "copy/patch/edit instruction",
        re.compile(
            r"^(?!.*\b(?:never|not|no|nor|don't|do not)\b).*"
            r"\b(?:copy|patch|edit|modify)\s+(?:the\s+|a\s+|your\s+)?(?:installed\s+)?"
            r"(?:Crucible\s+client|[a-z]+-crucible\.py)",
            re.I,
        ),
    ),
)


def _copy_hits_in_text(rel, text):
    hits = []
    for lineno, line in enumerate(text.splitlines(), 1):
        for label, rx in COPY_PATTERNS:
            if rx.search(line):
                hits.append((rel, lineno, label, line))
    return hits


# ------------------------------------------------------------ §S3 parser --------

RE_INVOCATION = re.compile(r"(?<![\w-])([a-z]+|<stack>|\{stack\})-crucible\.py\s+(\S+)")
RE_VERB = re.compile(r"^[a-z][a-z0-9-]*$")
RE_FLAG = re.compile(r"^--[A-Za-z][\w-]*")
_STOP_TOKENS = {"|", "||", "&&", ";", ">", ">>", "2>&1", "→", "&"}
_STRIP = "[](),`'\";:"


def _logical_lines(text):
    """Yield (spans, logical_line, kind) with fenced backslash continuations joined.

    ``spans`` maps offsets in the logical line back to physical line numbers as
    [(offset, lineno), ...]; kind is ``fence`` for fenced-block lines, else ``text``.
    """
    lines = text.splitlines()
    in_fence = False
    i = 0
    while i < len(lines):
        line = lines[i]
        if line.lstrip().startswith(("```", "~~~")):
            in_fence = not in_fence
            i += 1
            continue
        if in_fence:
            spans = [(0, i + 1)]
            buf = line
            while buf.rstrip().endswith("\\") and i + 1 < len(lines):
                i += 1
                buf = buf.rstrip()[:-1] + " "
                spans.append((len(buf), i + 1))
                buf += lines[i].strip()
            yield spans, buf, "fence"
        else:
            yield [(0, i + 1)], line, "text"
        i += 1


def _lineno_at(spans, offset):
    return [n for off, n in spans if off <= offset][-1]


def _code_segment(line, start, kind, toml):
    """(command text, source) if ``start`` sits in a code context, else None.

    source: ``fence`` (fenced block), ``span`` (inline code span), ``toml`` (a double-quoted TOML
    string value).
    """
    if kind == "fence":
        return line[start:], "fence"
    before = line[:start]
    if before.count("`") % 2 == 1:
        end = line.find("`", start)
        return (line[start:] if end == -1 else line[start:end]), "span"
    if toml and re.match(r"^\s*[\w.-]+\s*=\s*\"", line):
        quotes = len(re.findall(r'(?<!\\)"', before))
        if quotes % 2 == 1:
            m = re.search(r'(?<!\\)"', line[start:])
            return (line[start:] if m is None else line[start : start + m.start()]), "toml"
    return None


def _parse_invocations(rel, text):
    """Return [{file, line, client, verb, flags, source}] for every checkable client invocation."""
    out = []
    toml = rel.endswith(".toml")
    for spans, line, kind in _logical_lines(text):
        for m in RE_INVOCATION.finditer(line):
            code = _code_segment(line, m.start(), kind, toml)
            if code is None:
                continue
            segment, source = code
            tokens = segment.split()[1:]  # drop the client token
            if not tokens:
                continue
            verb = tokens[0].strip(_STRIP)
            client = m.group(1)
            if client.startswith(("<", "{")) or verb.startswith(("<", "{", "$", "-")):
                continue
            if not RE_VERB.match(verb):
                continue
            flags = []
            for tok in tokens[1:]:
                if tok in _STOP_TOKENS or tok.startswith("#"):
                    break
                bare = tok.strip(_STRIP).split("=", 1)[0]
                if bare.startswith(("<", "{", "$")):
                    continue
                fm = RE_FLAG.match(bare)
                if fm and fm.group(0) == bare:
                    flags.append(bare)
            out.append({"file": rel, "line": _lineno_at(spans, m.start()), "client": client,
                        "verb": verb, "flags": flags, "source": source})
    return out


def _collect_invocations(root, trees):
    found = []
    for tree in trees:
        for rel, text in _iter_text_files(root, tree):
            found.extend(_parse_invocations(rel, text))
    return found


@functools.cache
def _client_help(client_path, verb):
    """(ok, flags) for ``python3 <client_path> <verb> --help`` — help only, cached."""
    proc = subprocess.run(
        [sys.executable, client_path, verb, "--help"],
        capture_output=True, text=True, timeout=60, cwd=tempfile.gettempdir(),
    )
    if proc.returncode != 0:
        return False, frozenset()
    usage = []
    for line in proc.stdout.splitlines():
        if not line.strip():
            if usage:
                break
            continue
        if usage or line.startswith("usage:"):
            usage.append(line)
    return True, frozenset(re.findall(r"--[A-Za-z][\w-]*", "\n".join(usage)))


def _contract_failures(invocations, clients_dir):
    """Check each invocation against the released client; raise SkipTest if one is absent."""
    needed = sorted({inv["client"] for inv in invocations if inv["client"] in RELEASED_CLIENT_NAMES})
    missing = [clients_dir / f"{c}-crucible.py" for c in needed if not (clients_dir / f"{c}-crucible.py").is_file()]
    if missing:
        raise unittest.SkipTest(
            "released Crucible client absent: " + ", ".join(str(p) for p in missing)
        )
    failures = []
    for inv in invocations:
        where = f"{inv['file']}:{inv['line']}"
        if inv["client"] not in RELEASED_CLIENT_NAMES:
            failures.append(f"{where}: {inv['client']}-crucible.py is not a released client")
            continue
        ok, flags = _client_help(str(clients_dir / f"{inv['client']}-crucible.py"), inv["verb"])
        if not ok:
            failures.append(
                f"{where}: {inv['client']}-crucible.py has no verb '{inv['verb']}'"
            )
            continue
        for flag in inv["flags"]:
            if flag not in flags:
                failures.append(
                    f"{where}: {inv['client']}-crucible.py {inv['verb']} has no flag '{flag}'"
                )
    return failures


# ------------------------------------------------------------ §S4 vocabulary ----

#: Claude Code tool names that are not ordinary words — counted whole-word.
CLAUDE_TOOLS_WHOLE_WORD = (
    "TaskList", "TaskUpdate", "TaskStop", "TaskCreate", "TaskGet", "TaskOutput",
    "EnterWorktree", "ExitWorktree", "run_in_background",
    "NotebookEdit", "AskUserQuestion", "TodoWrite", "WebFetch", "WebSearch",
    "BashOutput", "KillShell", "SendMessage", "ScheduleWakeup", "EnterPlanMode", "ExitPlanMode",
    "sandesh_send", "sandesh_reply", "sandesh_fetch", "sandesh_inbox",
    "sandesh_register", "sandesh_unregister", "sandesh_addressbook", "sandesh_setup",
    "dangerouslyDisableSandbox",
)
#: Claude Code tool names that are ordinary words — counted only as a whole code span.
CLAUDE_TOOLS_CODE_SPAN = (
    "Bash", "Read", "Write", "Edit", "Glob", "Grep", "Agent", "Task", "Skill", "Monitor",
)


def _is_ordinary_word(name):
    return name.isalpha()


def _tool_vocabulary():
    """(whole_word_names, code_span_names) — Claude Code's plus Pi's ``PI_TOOL_NAMES`` keys."""
    pi = sorted(PI_TOOL_NAMES)
    whole = tuple(CLAUDE_TOOLS_WHOLE_WORD) + tuple(n for n in pi if not _is_ordinary_word(n))
    span = tuple(CLAUDE_TOOLS_CODE_SPAN) + tuple(n for n in pi if _is_ordinary_word(n))
    return whole, span


def _count_tools(text):
    """{tool: count} over ``text``.

    Whole-word names are bounded by alphanumerics only, so an MCP-qualified spelling
    (``mcp__sandesh__sandesh_send``) still counts its tool (``sandesh_send``). Plain-word names
    count as a whole code span (`` `Write` ``) or when written as ``<Name> tool`` ("the Monitor
    tool"); the two spellings never overlap, since a span's closing backtick precedes ``tool``.
    """
    whole, span = _tool_vocabulary()
    counts = {}
    for name in whole:
        n = len(re.findall(rf"(?<![A-Za-z0-9]){re.escape(name)}(?![A-Za-z0-9_])", text))
        if n:
            counts[name] = counts.get(name, 0) + n
    for name in span:
        n = len(re.findall(rf"`{re.escape(name)}`", text))
        n += len(re.findall(rf"(?<![A-Za-z0-9_]){re.escape(name)}\s+tool\b", text))
        if n:
            counts[name] = counts.get(name, 0) + n
    return counts


def _tool_occurrences(root, tree="skills-src"):
    observed = {}
    for rel, text in _iter_text_files(root, tree):
        counts = _count_tools(text)
        if counts:
            observed[rel] = dict(sorted(counts.items()))
    return observed


def _ratchet_violations(observed, baseline):
    """Failure messages for every (file, tool) whose count rose or is new; lowering is fine."""
    out = []
    for rel, counts in sorted(observed.items()):
        base = baseline.get(rel)
        for tool, n in sorted(counts.items()):
            if base is None:
                out.append(f"{rel}: new file names harness tool '{tool}' ({n}x; not in baseline)")
            elif tool not in base:
                out.append(f"{rel}: new harness tool '{tool}' ({n}x; not in baseline)")
            elif n > base[tool]:
                out.append(f"{rel}: harness tool '{tool}' rose {base[tool]} -> {n}")
    return out


#: §S4 — the harness-tool baseline. Measured at RED as 11 files / 42 occurrences, re-taken at
#: CR-MDB-020 C3 FIX as 11 files / 43; CR-MDB-031 §S2 drained it to empty without adding
#: exemptions (AC: ``TOOL_BASELINE == {}``). It stays empty: any harness tool name in
#: ``skills-src/`` is a ratchet violation. File -> {tool: count}.
TOOL_BASELINE = {}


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


# ================================================================= §S1 ==========

#: CR-MDB-062 §S4 — each runner hook's block-reason contract: the client it names, exactly the
#: verbs of §S4's table (pinned statically, never read from a client run), and its escape hatch.
#: ``marker`` and ``command`` build the blocking payload the reason is read from. The bun client's
#: tier verbs are the fleet's (``unit``, ``module``, ``integration``, ``e2e``, ``bdd``) beside
#: ``regression``. REVERSED (CR-MDB-108 §S10, orchestrator ruling 2026-12-06): the python and bun
#: rows no longer carry a ``gap`` the reason must name — Crucible 0.5.0 closed both (``[python]
#: runner = "pytest"``; ``bun-crucible.py test --name``), so no reason states a client gap as known
#: (``RETIRED_CLIENT_GAPS``). MIGRATED (CR-MDB-108 §S11, Crucible 0.5.0): the mvn row names
#: ``integration`` — 0.5.0's ``mvn-crucible.py integration`` is failsafe's run (``clean verify``,
#: failsafe's reports alone), and ``e2e`` stays as the declared ``e2e`` profile's run.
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

#: CR-MDB-062 §S4 — the stale references no runner hook's reason may carry, by label.
STALE_REASON_REFERENCES = (
    ("ORCHESTRATOR-RULES.md", re.compile(r"ORCHESTRATOR-RULES")),
    ("an orchestration-memory path", re.compile(r"orchestration[ -]memory", re.I)),
    ("a memory-templates path", re.compile(r"memory-templates")),
    ("re-prompts permission", re.compile(r"re-?prompts?\s+(?:for\s+)?permission", re.I)),
)

#: CR-MDB-108 §S10 (reversing CR-MDB-062 §S4's ``gap`` requirement; orchestrator ruling
#: 2026-12-06) — the two client gaps Crucible 0.5.0 closed, by label, as a runner hook's reason and
#: docstring stated them: neither states one as known any longer. Case-insensitive and
#: whitespace-tolerant, so a wrapped statement counts.
RETIRED_CLIENT_GAPS = (
    ("the python client drives unittest only (a pytest project)", re.compile(
        r"drives\s+`?unittest`?\s+only\b|client\s+gap\s*\(\s*a\s+pytest\s+project\s*\)"
        r"|pytest\s+project\s+is\s+not\s+served", re.I)),
    ("bun-crucible.py test takes no test-name filter (a single test selected by name)", re.compile(
        r"takes\s+no\s+test-name\s+filter|client\s+gap\s*\(\s*a\s+single\s+test\s+selected\s+by"
        r"\s+name\s*\)|single\s+test\s+selected\s+by\s+name\s+is\s+not\s+served", re.I)),
)


def retired_gap_findings(text):
    """``states the retired client gap <label>`` for each ``RETIRED_CLIENT_GAPS`` row ``text``
    matches (CR-MDB-108 §S10); ``[]`` when it states neither."""
    return [f"states the retired client gap {label}"
            for label, rx in RETIRED_CLIENT_GAPS if rx.search(text)]


def _reason_contract_failures(reason, contract):
    """Every way ``reason`` breaks CR-MDB-062 §S4 for ``contract`` (a ``RUNNER_HOOK_REASONS``
    row), as readable strings; ``[]`` when it keeps it.

    A verb counts as named when it is invoked on the anchored client
    (``~/.crucible/clients/<client> <verb>``) or written as a code span (`` `<verb>` ``); every
    verb invoked on the anchored client must be in the table. The escape hatch and the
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
        failures.append(f"invokes {client} with verbs outside §S4's table: {sorted(invoked - verbs)}")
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


#: CR-MDB-066 §S3 (AC4) — the words the bun reason's first line names: the forms it blocks.
BUN_REASON_FIRST_LINE_WORDS = ("vitest", "pnpm", "yarn", "--filter")
#: CR-MDB-066 §S3.3 — the words one line of the bun reason names: the tier line.
BUN_REASON_TIER_LINE_WORDS = ("test:<tier>", "declares", "refuses")
#: CR-MDB-079 §S6.1 (migrating CR-MDB-066 §S3.4) — the words one line of the bun reason names:
#: the runner line. "Vitest" stays pinned through ``BUN_REASON_FIRST_LINE_WORDS`` (`vitest`).
#: MIGRATED (CR-MDB-108 §S3, Crucible 0.5.0): the declared script is the ``crucible.targets`` entry
#: marked ``"test": true`` (was ``crucible.testScript``), and ``regression`` runs that entry, else
#: ``bun test`` (was "`regression` runs `bun test`", now ``_STALE_REGRESSION_LINE``).
BUN_REASON_RUNNER_LINE_WORDS = ("`test` runs", "crucible.targets", '"test": true',
                                "else `bun test`", "`regression` runs", "tier verbs")
#: CR-MDB-066 §S3.2 — the phrase the bun reason no longer carries.
_SAME_BUN_TEST = re.compile(r"same\s+`?bun\s+test`?", re.I)
#: CR-MDB-079 §S7.1 — CR-MDB-066 §S3.4's runner line, which neither the bun reason nor the hook's
#: docstring carries any longer (case-insensitive, whitespace-tolerant, so a wrapped one counts).
_STALE_RUNNER_LINE = re.compile(r"`test`\s+and\s+`regression`\s+run\b", re.I)
#: The finding a ``_STALE_RUNNER_LINE`` match yields, in the reason and in the docstring alike.
_STALE_RUNNER_FINDING = "it still says `test` and `regression` run `bun test`"
#: CR-MDB-066 §S3.4's runner line, word for word: the stale text the cut proofs append.
_RETIRED_RUNNER_LINE = ("`test` and `regression` run `bun test`; a project whose runner is "
                        "another (Vitest under Bun) runs its suites with the tier verbs.")
#: CR-MDB-108 §S3 (reversing CR-MDB-079 §S6.1's "`regression` runs `bun test`"): under Crucible
#: 0.5.0 ``regression`` runs the entry marked ``"test": true``, else ``bun test``, so neither the
#: bun reason nor the hook's docstring says it runs ``bun test`` alone (whitespace-tolerant).
_STALE_REGRESSION_LINE = re.compile(r"`regression`\s+runs\s+`bun\s+test`", re.I)
#: The finding a ``_STALE_REGRESSION_LINE`` match yields, in the reason and in the docstring alike.
_STALE_REGRESSION_FINDING = "it still says `regression` runs `bun test`"
#: CR-MDB-079 §S6.1's line, word for word, as the 0.4.0 reason wrote it: retired by CR-MDB-108 §S3
#: (it names ``crucible.testScript``), so no line of the real reason is this line.
_RETIRED_S6_1_RUNNER_LINE = ("`test` runs the project's declared test script "
                             "(`crucible.testScript`), else `bun test`; `regression` runs "
                             "`bun test`. A project whose runner is another runs its suites with "
                             "the tier verbs.")


def bun_reason_findings(reason):
    """Every way ``reason`` breaks CR-MDB-066 §S3 (AC4), one finding per broken point; ``[]``
    when it keeps it. Words match case-insensitively; a "line" is one physical line.

    - its first line names each of ``BUN_REASON_FIRST_LINE_WORDS`` (one finding per word);
    - it carries no "same `bun test`";
    - it carries no ``_STALE_RUNNER_LINE`` match (CR-MDB-079 §S7.1);
    - it carries no ``_STALE_REGRESSION_LINE`` match (CR-MDB-108 §S3);
    - one line names every word of ``BUN_REASON_TIER_LINE_WORDS``;
    - one line names every word of ``BUN_REASON_RUNNER_LINE_WORDS`` (CR-MDB-079 §S6.1).
    """
    lines = [line.lower() for line in reason.splitlines()]
    first = lines[0] if lines else ""
    findings = [f"its first line does not name {word}" for word in BUN_REASON_FIRST_LINE_WORDS
                if word.lower() not in first]
    if _SAME_BUN_TEST.search(reason):
        findings.append("it still says the client runs the same `bun test`")
    if _STALE_RUNNER_LINE.search(reason):
        findings.append(_STALE_RUNNER_FINDING)
    if _STALE_REGRESSION_LINE.search(reason):
        findings.append(_STALE_REGRESSION_FINDING)
    for label, words in (("the tier line", BUN_REASON_TIER_LINE_WORDS),
                         ("the runner line", BUN_REASON_RUNNER_LINE_WORDS)):
        if not any(all(w.lower() in line for w in words) for line in lines):
            findings.append(f"no one line names {', '.join(words)} ({label})")
    return findings


#: A runner line written to CR-MDB-108 §S3, on one physical line (the cut proofs edit it alone).
#: Synthetic: the real reason is held to ``BUN_REASON_RUNNER_LINE_WORDS``, never to these words.
_SYNTHETIC_RUNNER_LINE = ("`test` runs the `crucible.targets` entry marked `\"test\": true`, "
                          "else `bun test`; `regression` runs the marked entry too, else the full "
                          "suite. A project whose runner is another runs its suites with the tier "
                          "verbs.")


def bun_docstring_findings(doc):
    """Every way the bun hook's docstring ``doc`` breaks CR-MDB-079 §S6.2 as CR-MDB-108 §S3
    migrates it, one finding per broken point; ``[]`` when it keeps it: it names
    ``crucible.targets`` (was ``crucible.testScript``), and it carries no ``_STALE_RUNNER_LINE``
    and no ``_STALE_REGRESSION_LINE`` match (wrapped over a line break or not)."""
    findings = []
    if "crucible.targets" not in doc:
        findings.append("it does not name `crucible.targets`")
    if _STALE_RUNNER_LINE.search(doc):
        findings.append(_STALE_RUNNER_FINDING)
    if _STALE_REGRESSION_LINE.search(doc):
        findings.append(_STALE_REGRESSION_FINDING)
    return findings


#: A bun reason written to CR-MDB-066 §S3, CR-MDB-079 §S6.1 and CR-MDB-062 §S4: both detectors
#: pass it.
_SYNTHETIC_BUN_REASON = "\n".join((
    "⛔ BLOCKED: a direct bun test run (`bun test`, `bun run test[:<name>]` with a `--filter` "
    "included, the `npm` / `pnpm` / `yarn` test-script forms, `playwright test`, `vitest`) is "
    "not allowed in a bun project.",
    "",
    "Run it through Crucible's client instead — it runs the project's tests AND ingests the "
    f"results under your agent id. The client is listed in Crucible's manifest "
    f"`~/.crucible/{MANIFEST_NAME}`:",
    f"  python3 {ANCHOR}bun-crucible.py test [--tests <file> ...] --agent <id>",
    f"  python3 {ANCHOR}bun-crucible.py check --agent <id>",
    "A tier verb runs the `test:<tier>` script the project declares in package.json, by name, "
    "and the client refuses a tier the project declares no script for:",
    *(f"  python3 {ANCHOR}bun-crucible.py {verb} --agent <id>"
      for verb in ("unit", "module", "integration", "e2e", "bdd")),
    f"  python3 {ANCHOR}bun-crucible.py regression --coverage --agent <id>",
    _SYNTHETIC_RUNNER_LINE,
    "",
    "Escape hatch, used only with the orchestrator's approval: prefix ALLOW_RAW_BUN=1.",
))


#: CR-MDB-066 §S5.2 (AC7) — the hook whose CR-completion reason names the close-out.
CR_COMPLETION_HOOK = "block-cr-completed-without-spec-update"
#: CR-MDB-066 §S5.2 — what the CR-completion reason names: the model-b skill's close-out step.
CR_COMPLETION_REASON_WORDS = ("orchestration-common.md", "Close-out", "**Status:**", "COMPLETED")
#: CR-MDB-066 §S5.2 — the phrase the CR-completion reason drops.
_TWO_FILES = re.compile(r"\bTWO\s+files\b", re.I)


def cr_completion_reason_findings(reason):
    """Every way ``reason`` breaks CR-MDB-066 §S5.2 (AC7), one finding per broken point; ``[]``
    when it keeps it: one per ``STALE_REASON_REFERENCES`` match, one for "TWO files", and one per
    word of ``CR_COMPLETION_REASON_WORDS`` it does not name (case-sensitive)."""
    findings = [f"carries the stale reference {label}"
                for label, rx in STALE_REASON_REFERENCES if rx.search(reason)]
    if _TWO_FILES.search(reason):
        findings.append('carries "TWO files"')
    findings += [f"does not name {word}" for word in CR_COMPLETION_REASON_WORDS if word not in reason]
    return findings


#: The CR-completion reason before CR-MDB-066 (its "Per ORCHESTRATOR-RULES.md §5 …" sentence).
_PRE_CHANGE_CR_COMPLETION_REASON = (
    "⛔ BLOCKED: Commit message mentions COMPLETED for CR(s) [CR-X-1] but the staged diff does "
    "not include the CR spec file(s) under docs/changes/. Per ORCHESTRATOR-RULES.md §5 (Closing "
    "a CR — TWO files must be updated, always): flip the spec file `**Status:**` field to "
    "COMPLETED before committing the closure, `git add` the spec, then retry. To bypass (rare — "
    "pure docs-only commit not closing the CR): remove the COMPLETED keyword from the commit "
    "message."
)
#: CR-MDB-066 §S5.2's proposed text, for CR-X-1.
_SECTION_S5_CR_COMPLETION_REASON = (
    "⛔ BLOCKED: the commit message says COMPLETED for CR(s) [CR-X-1] but the staged diff does not "
    "include the CR spec file(s) under docs/changes/. The close-out's `**Status:**` flip (the "
    "model-b skill's orchestration-common.md § Close-out, step 5) is a docs-only commit on the "
    "feature branch before the merge: flip the spec's `**Status:**` field to COMPLETED, `git add` "
    "the spec, then retry. To bypass (rare — a docs-only commit that does not close the CR): "
    "remove the COMPLETED keyword from the commit message."
)


class ClientPathAnchoringS1Test(unittest.TestCase):
    """§S1 — every client reference names the installed client."""

    maxDiff = None

    def test_s1_each_report_bundle_names_its_installed_client(self):
        missing, unanchored = [], []
        for bundle, client in REPORT_BUNDLE_CLIENTS.items():
            text = _read(f"skills-src/{bundle}/SKILL.md")
            if ANCHOR + client not in text:
                missing.append(f"{bundle}: {ANCHOR}{client}")
            unanchored.extend(_anchoring_hits(REPO_ROOT, (f"skills-src/{bundle}",)))
        self.assertEqual(missing, [], f"§S1: report bundles not naming the installed client: {missing}")
        self.assertEqual(unanchored, [], "§S1: unanchored client paths in report bundles:\n" + _fmt_hits(unanchored))

    def test_s1_each_crucible_reference_names_its_installed_client(self):
        missing, unanchored = [], []
        for ref, client in REFERENCE_CLIENTS.items():
            rel = f"skills-src/crucible/references/{ref}"
            if ANCHOR + client not in _read(rel):
                missing.append(f"{rel}: {ANCHOR}{client}")
            unanchored.extend(_anchoring_hits(REPO_ROOT, (rel,)))
        self.assertEqual(missing, [], f"§S1: references not naming the installed client: {missing}")
        self.assertEqual(unanchored, [], "§S1: unanchored client paths in references:\n" + _fmt_hits(unanchored))

    def test_s1_each_report_bundle_states_installer_provenance_exactly_once(self):
        rx_installer = re.compile(r"\bCrucible(?:'s|’s)?\s+(?:own\s+)?installer\b|\binstalled\s+by\s+Crucible\b", re.I)
        rx_not_model_b = re.compile(
            r"\b(?:not|never)\b[^.]{0,80}\b(?:shipped|maintained)\b[^.]{0,80}\bModel B\b"
        )
        failures = []
        for bundle in REPORT_BUNDLE_CLIENTS:
            paras = [p for p in _paragraphs(_read(f"skills-src/{bundle}/SKILL.md")) if MANIFEST_NAME in p]
            if len(paras) != 1:
                failures.append(f"{bundle}: {len(paras)} paragraphs name {MANIFEST_NAME} (want exactly 1)")
                continue
            para = paras[0]
            if not rx_installer.search(para):
                failures.append(f"{bundle}: statement does not say Crucible's installer installs it")
            if not rx_not_model_b.search(para):
                failures.append(f"{bundle}: statement does not say it is not shipped/maintained by Model B")
        self.assertEqual(failures, [], "§S1 provenance statement:\n  " + "\n  ".join(failures))

    def test_s1_provenance_statement_detector_accepts_the_spec_wording(self):
        # Proof a correct bundle can pass: the spec's own wording satisfies the anchors.
        para = (
            "The client is `~/.crucible/clients/rust-crucible.py`, the default location of "
            "Crucible's installed clients, listed in `~/.crucible/crucible-clients.json` and "
            "installed by Crucible's own installer; it is not shipped, vendored or maintained "
            "by Model B."
        )
        self.assertRegex(para, r"\bCrucible(?:'s)?\s+(?:own\s+)?installer\b")
        self.assertRegex(para, r"\b(?:not|never)\b[^.]{0,80}\b(?:shipped|maintained)\b[^.]{0,80}\bModel B\b")
        self.assertEqual(_copy_hits_in_text("fixture.md", para), [])

    def test_s1_crucible_skill_states_the_installed_clients_rule_in_one_sentence(self):
        # MIGRATED at CR-MDB-108 §S1 (Crucible #1522; user 2026-11-21): was
        # test_s1_crucible_skill_states_the_checkout_rule_and_reason_in_one_sentence. The
        # never-a-checkout rule lost its premise (the shipped crucible.toml declares no board) and
        # reads "a project runs Crucible's installed clients".
        rule = re.compile(r"\ba project runs (?:only )?Crucible(?:'s|’s) installed clients\b", re.I)
        sentences = _sentences(_read("skills-src/crucible/SKILL.md"))
        matching = [s for s in sentences if rule.search(" ".join(s.split()))]
        self.assertEqual(
            len(matching), 1,
            "§S1: skills-src/crucible/SKILL.md must state the rule in ONE sentence: "
            f"a project runs Crucible's installed clients; found {matching}",
        )

    def test_s1_crucible_skill_names_the_installed_clients_and_manifest(self):
        text = _read("skills-src/crucible/SKILL.md")
        self.assertTrue("~/.crucible/clients/<stack>-crucible.py" in text,
                        "§S1: crucible/SKILL.md must name ~/.crucible/clients/<stack>-crucible.py")
        self.assertTrue(MANIFEST_NAME in text, f"§S1: crucible/SKILL.md must name {MANIFEST_NAME}")
        self.assertFalse(_CHECKOUT in text, "§S1: crucible/SKILL.md still names the checkout")

    def test_s1_memory_templates_name_the_installed_client(self):
        # MIGRATED (CR-MDB-086 §S1.2/§S6.1; was skills-src/memory-templates/java-testing-practices.md):
        # the testing practices moved into the java-stack skill's references.
        expected = {
            "generator/skills/java-stack/references/testing-practices.md": "mvn-crucible.py",
            # MIGRATED (CR-MDB-060 §S1.1): the templates are the stack skills' orchestration
            # references now.
            ORCHESTRATION_REFERENCES["java"]: "mvn-crucible.py",
            ORCHESTRATION_REFERENCES["rust"]: "rust-crucible.py",
        }
        missing = [f"{rel}: {ANCHOR}{c}" for rel, c in expected.items() if ANCHOR + c not in _read(rel)]
        self.assertEqual(missing, [], f"§S1: memory templates not naming the installed client: {missing}")
        hits = _anchoring_hits(REPO_ROOT, tuple(expected))
        self.assertEqual(hits, [], "§S1: unanchored client paths:\n" + _fmt_hits(hits))

    def test_s1_no_site_packages_package_internal_copy_or_edit_instruction(self):
        # The copy/vendor WORDING rule governs instruction text. tests/ is gated for client PATHS
        # (\u00a7S2, since CR-MDB-032 \u00a7S1) but carries this detector's own patterns and fixtures.
        hits = []
        for tree in (t for t in GATED_TREES if t != "tests"):
            for rel, text in _iter_text_files(REPO_ROOT, tree):
                hits.extend(_copy_hits_in_text(rel, text))
        self.assertEqual(hits, [], "§S1: copy/vendor/site-packages client wording:\n" + _fmt_hits(hits))

    def test_s1_copy_detector_bites_on_vendoring_and_site_packages(self):
        fixture = "\n".join((
            "A project-vendored `clients/` copy is valid ONLY while a CR changes it.",
            "never vendor a copy unless a CR is changing the client",
            f"Run it from site-packages/crucible/clients/{_RUST_CLIENT}",
            f"Model B ships modelb_axi/_assets/clients/{_RUST_CLIENT}",
            "Copy the rust-crucible.py into your project and patch it.",
        ))
        labels = sorted({label for _, _, label, _ in _copy_hits_in_text("f.md", fixture)})
        self.assertEqual(
            labels,
            sorted({"project-vendored client copy", "vendored clients/ copy", "copy is valid",
                    "vendor a copy", "site-packages client path", "package-internal client path",
                    "copy/patch/edit instruction"}),
        )
        lines = sorted({n for _, n, _, _ in _copy_hits_in_text("f.md", fixture)})
        self.assertEqual(lines, [1, 2, 3, 4, 5])

    def test_s1_agents_md_drops_checkout_prefix_and_runs_the_installed_client(self):
        text = _read("AGENTS.md")
        self.assertFalse(_CHECKOUT in text, "§S1: AGENTS.md still names the checkout")
        self.assertIsNone(
            re.search(r"`crucible:`\s*=", text),
            "§S1: AGENTS.md still defines the `crucible:` checkout path prefix",
        )
        self.assertIn(
            "python3 ~/.crucible/clients/python-crucible.py regression", text,
            "§S1: AGENTS.md's canonical run must use ~/.crucible/clients/python-crucible.py",
        )

    def _assert_reason_names_manifest_client(self, label, reason, client):
        self.assertTrue(MANIFEST_NAME in reason, f"§S1: {label} must name Crucible's manifest {MANIFEST_NAME}")
        self.assertTrue(ANCHOR + client in reason, f"§S1: {label} must name {ANCHOR}{client}")
        self.assertFalse("install config" in reason, f"§S1: {label} still says 'install config'")
        self.assertIsNone(re.search(r"crucible repo\s+`?clients/", reason),
                          f"§S1: {label} still names the crucible repo clients/ dir")

    def _runner_hook_reason(self, name):
        """The block reason the REAL hook ``name`` prints for its ``RUNNER_HOOK_REASONS`` command,
        run in a temp project holding its marker."""
        contract = RUNNER_HOOK_REASONS[name]
        self.assertTrue((HOOK_SCRIPTS / name).is_file(), f"CR-MDB-062 §S2: {name} does not exist")
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / contract["marker"]).write_text("fixture\n", encoding="utf-8")
            res = run_hook(name, {
                "tool_name": "bash", "tool_input": {"command": contract["command"]}, "cwd": tmp})
        self.assertEqual(res.returncode, 2, res.stderr)
        return json.loads(res.stdout)["reason"]

    def test_s1_cargo_hook_block_reasons_name_the_manifest_listed_client(self):
        # CR-MDB-031 §S1: the dangerouslyDisableSandbox/DS_REASON half is retired with the
        # branch it pinned (a Claude Code Bash-tool field Pi's bash tool does not have).
        # CR-MDB-062 §S4: the reason also keeps the runner-hook reason contract.
        name = "block-direct-cargo-test"
        reason = self._runner_hook_reason(name)
        self._assert_reason_names_manifest_client("cargo REASON", reason, "rust-crucible.py")
        self.assertEqual(_reason_contract_failures(reason, RUNNER_HOOK_REASONS[name]), [],
                         f"CR-MDB-062 §S4: the {name} reason breaks its contract:\n{reason}")

    def test_s1_mvn_hook_block_reason_names_the_manifest_listed_client(self):
        # CR-MDB-062 §S4: the reason also keeps the runner-hook reason contract.
        name = "block-direct-mvn-test"
        reason = self._runner_hook_reason(name)
        self._assert_reason_names_manifest_client("mvn REASON", reason, "mvn-crucible.py")
        self.assertEqual(_reason_contract_failures(reason, RUNNER_HOOK_REASONS[name]), [],
                         f"CR-MDB-062 §S4: the {name} reason breaks its contract:\n{reason}")

    def test_s1_python_hook_block_reason_names_the_manifest_listed_client_and_no_known_gap(self):
        # CR-MDB-062 §S4: the python reason keeps the runner-hook reason contract; REVERSED by
        # CR-MDB-108 §S10: it states no client gap as known (0.5.0's `[python] runner = "pytest"`).
        name = "block-direct-python-test"
        reason = self._runner_hook_reason(name)
        self._assert_reason_names_manifest_client("python REASON", reason, "python-crucible.py")
        self.assertEqual(_reason_contract_failures(reason, RUNNER_HOOK_REASONS[name]), [],
                         f"CR-MDB-062 §S4: the {name} reason breaks its contract:\n{reason}")

    def test_s1_bun_hook_block_reason_names_the_manifest_listed_client_and_no_known_gap(self):
        # CR-MDB-062 §S4: the bun reason keeps the runner-hook reason contract; REVERSED by
        # CR-MDB-108 §S10: it states no client gap as known (0.5.0's `bun-crucible.py test --name`).
        name = "block-direct-bun-test"
        reason = self._runner_hook_reason(name)
        self._assert_reason_names_manifest_client("bun REASON", reason, "bun-crucible.py")
        self.assertEqual(_reason_contract_failures(reason, RUNNER_HOOK_REASONS[name]), [],
                         f"CR-MDB-062 §S4: the {name} reason breaks its contract:\n{reason}")

    def test_s1_bun_hook_block_reason_names_its_forms_the_tier_line_and_the_runner_line(self):
        # CR-MDB-066 §S3 (AC4), read from a real run blocking `bun test` in a project with
        # package.json: it keeps the CR-MDB-062 §S4 contract, and breaks none of §S3's points.
        name = "block-direct-bun-test"
        reason = self._runner_hook_reason(name)
        self.assertEqual(_reason_contract_failures(reason, RUNNER_HOOK_REASONS[name]), [],
                         f"CR-MDB-062 §S4: the {name} reason breaks its contract:\n{reason}")
        self.assertEqual(bun_reason_findings(reason), [],
                         f"CR-MDB-066 §S3, CR-MDB-108 §S3: the {name} reason:\n{reason}")
        # REVERSED (CR-MDB-108 §S3; was CR-MDB-079 AC6's word-for-word §S6.1 line): no line of the
        # reason is §S6.1's 0.4.0 line, which names `crucible.testScript`.
        self.assertNotIn(_RETIRED_S6_1_RUNNER_LINE, [line.strip() for line in reason.splitlines()],
                         f"CR-MDB-108 §S3: the {name} reason still carries §S6.1's 0.4.0 "
                         f"line:\n{reason}")

    def test_s1_bun_reason_detector_passes_a_section_s3_shaped_reason(self):
        # Proof a correct reason can pass: one written to CR-MDB-066 §S3 and CR-MDB-108 §S3
        # keeps both detectors.
        self.assertEqual(bun_reason_findings(_SYNTHETIC_BUN_REASON), [])
        self.assertEqual(_reason_contract_failures(
            _SYNTHETIC_BUN_REASON, RUNNER_HOOK_REASONS["block-direct-bun-test"]), [])

    def test_s1_bun_reason_detector_reports_each_point_cut_alone(self):
        good = _SYNTHETIC_BUN_REASON
        runner_line = _SYNTHETIC_RUNNER_LINE
        tier = "no one line names test:<tier>, declares, refuses (the tier line)"
        runner = ("no one line names `test` runs, crucible.targets, \"test\": true, "
                  "else `bun test`, `regression` runs, tier verbs (the runner line)")
        cuts = {
            "vitest off the first line": (good.replace(", `vitest`)", ")", 1),
                                          ["its first line does not name vitest"]),
            "pnpm off the first line": (good.replace("`pnpm` / ", "", 1),
                                        ["its first line does not name pnpm"]),
            "yarn off the first line": (good.replace(" / `yarn`", "", 1),
                                        ["its first line does not name yarn"]),
            "--filter off the first line": (good.replace(" with a `--filter` included", "", 1),
                                            ["its first line does not name --filter"]),
            "the same bun test": (good.replace("it runs the project's tests AND",
                                               "it runs the same `bun test` AND", 1),
                                  ["it still says the client runs the same `bun test`"]),
            "test:<tier> off the tier line": (good.replace("the `test:<tier>` script",
                                                           "the tier's script", 1), [tier]),
            "declares off the tier line": (good.replace("declares", "lists"), [tier]),
            "refuses off the tier line": (good.replace("refuses", "rejects", 1), [tier]),
            # CR-MDB-079 §S7.1: the runner line's cuts, each of §S6.1's points alone.
            # The stale-line cut appends CR-MDB-066 §S3.4's line to a conforming reason.
            # CR-MDB-108 §S3: the migrated runner line's cuts, each point alone.
            "`test` runs off the runner line": (good.replace(runner_line, runner_line.replace(
                "`test` runs the `crucible.targets`", "`test` takes the `crucible.targets`", 1), 1),
                [runner]),
            "crucible.targets off the runner line": (good.replace(runner_line, runner_line.replace(
                "the `crucible.targets` entry marked", "the entry marked", 1), 1), [runner]),
            "the test: true marker off the runner line": (good.replace(
                runner_line, runner_line.replace(' marked `"test": true`', "", 1), 1), [runner]),
            "else bun test off the runner line": (good.replace(runner_line, runner_line.replace(
                "else `bun test`;", "else Bun's own runner;", 1), 1), [runner]),
            "the regression half off the runner line": (good.replace(runner_line, runner_line.replace(
                "; `regression` runs the marked entry too, else the full suite.", ".", 1), 1),
                [runner]),
            "the 0.4.0 regression half on the runner line": (good.replace(
                runner_line, runner_line.replace(
                    "`regression` runs the marked entry too, else the full suite.",
                    "`regression` runs `bun test`.", 1), 1),
                [_STALE_REGRESSION_FINDING]),
            "§S6.1's 0.4.0 line appended": (good + "\n" + _RETIRED_S6_1_RUNNER_LINE,
                                           [_STALE_REGRESSION_FINDING]),
            "tier verbs off the runner line": (good.replace(runner_line, runner_line.replace(
                "with the tier verbs", "with `unit` and its siblings", 1), 1), [runner]),
            "the runner line split over two lines": (good.replace(runner_line, runner_line.replace(
                ". A project", ".\nA project", 1), 1), [runner]),
            "the stale runner line appended": (
                good + "\n" + _RETIRED_RUNNER_LINE,
                ["it still says `test` and `regression` run `bun test`"]),
        }
        for label, (text, expected) in cuts.items():
            with self.subTest(cut=label):
                self.assertNotEqual(text, good, f"precondition: the cut {label!r} changed nothing")
                self.assertEqual(bun_reason_findings(text), expected)

    def test_s1_bun_hook_docstring_names_the_declared_test_script_and_not_the_stale_line(self):
        # CR-MDB-079 §S6.2 (AC6), MIGRATED by CR-MDB-108 §S3: the real docstring of
        # block-direct-bun-test names `crucible.targets` (was `crucible.testScript`) and carries no
        # `_STALE_RUNNER_LINE` or `_STALE_REGRESSION_LINE` match.
        name = "block-direct-bun-test"
        doc = ast.get_docstring(ast.parse((HOOK_SCRIPTS / name).read_text(encoding="utf-8"))) or ""
        self.assertTrue(doc, f"precondition: {name} has a module docstring")
        self.assertEqual(bun_docstring_findings(doc), [],
                         f"CR-MDB-079 §S6.2: the {name} docstring breaks it")

    def test_s1_bun_docstring_detector_bites_on_the_retired_sentence_and_passes_the_new_one(self):
        # CR-MDB-079 AC6 as CR-MDB-108 §S3 migrates it, both ways: CR-MDB-066 §S3.4's sentence
        # yields two findings (no `crucible.targets`; the stale phrase), wrapped over a line break
        # or not; §S6.2's 0.4.0 paragraph yields two (no `crucible.targets`; `regression` runs
        # `bun test`); the migrated runner line and paragraph, wrapped as the docstring wraps,
        # yield none.
        stale = "it still says `test` and `regression` run `bun test`"
        unnamed = "it does not name `crucible.targets`"
        retired = ("script for; `test` and `regression` run `bun test`, so a project whose runner is\n"
                   "another (Vitest under Bun) runs its suites with the tier verbs.")
        wrapped = ("script for; `test` and\n`regression`  run `bun test`, so a project whose runner "
                   "is another (Vitest under Bun) runs its suites with the tier verbs.")
        old_paragraph = (
            "It presumes no runner (CR-MDB-066 §S3): its first line names every form it\n"
            "blocks; a tier verb runs the `test:<tier>` script the project declares in\n"
            "`package.json`, by name, and the client refuses a tier the project declares no\n"
            "script for. `test` runs the project's declared test script\n"
            "(`crucible.testScript`), else `bun test`; `regression` runs `bun test`. A\n"
            "project whose runner is another runs its suites with the tier verbs\n"
            "(CR-MDB-079 §S6).")
        new_paragraph = (
            "It presumes no runner (CR-MDB-066 §S3): its first line names every form it\n"
            "blocks; a tier verb runs the `test:<tier>` script the project declares in\n"
            "`package.json`, by name, and the client refuses a tier the project declares no\n"
            "script for. `test` runs the entry of `crucible.targets` marked `\"test\": true`,\n"
            "else `bun test`; `regression` runs the marked entry too, else the full\n"
            "suite (CR-MDB-108 §S3).")
        samples = {
            "CR-MDB-066 §S3.4's sentence": (retired, [unnamed, stale]),
            "CR-MDB-066 §S3.4's sentence wrapped mid-phrase": (wrapped, [unnamed, stale]),
            "CR-MDB-066 §S3.4's line in the reason's form": (_RETIRED_RUNNER_LINE, [unnamed, stale]),
            "§S6.1's 0.4.0 line": (_RETIRED_S6_1_RUNNER_LINE,
                                  [unnamed, _STALE_REGRESSION_FINDING]),
            "§S6.2's 0.4.0 paragraph, wrapped": (old_paragraph,
                                                [unnamed, _STALE_REGRESSION_FINDING]),
            "the migrated runner line": (_SYNTHETIC_RUNNER_LINE, []),
            "the migrated paragraph, wrapped": (new_paragraph, []),
            "the migrated paragraph with the stale line appended": (
                new_paragraph + "\n" + retired, [stale]),
            "the migrated paragraph without `crucible.targets`": (
                new_paragraph.replace("the entry of `crucible.targets` marked",
                                      "the entry marked", 1), [unnamed]),
        }
        for label, (text, expected) in samples.items():
            with self.subTest(sample=label):
                self.assertEqual(bun_docstring_findings(text), expected)

    def test_s1_runner_hook_reason_contract_bites_on_a_retired_client_gap(self):
        # REVERSED (CR-MDB-108 §S10; was "bites on a missing client gap"): a reason without a
        # gap keeps the contract, and each 0.4.0 gap statement — as the reason wrote it, wrapped —
        # yields exactly its retired-gap finding.
        python_gap, bun_gap = (label for label, _ in RETIRED_CLIENT_GAPS)
        retired = {
            "block-direct-python-test": (
                "Client gap: the client drives unittest only, so a pytest project is not served "
                "by it —\nraise that with the orchestrator rather than working around it.",
                python_gap),
            "block-direct-bun-test": (
                "Client gap: `test` takes no test-name filter, so a single test selected by name "
                "is not\nserved by it — raise that with the orchestrator rather than working "
                "around it.",
                bun_gap),
        }
        for name, (statement, label) in retired.items():
            contract = RUNNER_HOOK_REASONS[name]
            with self.subTest(hook=name):
                lines = [f"⛔ BLOCKED: a direct `{contract['command']}` run is not allowed here.",
                         f"Use the client in `~/.crucible/{MANIFEST_NAME}`:"]
                lines += [f"  {ANCHOR}{contract['client']} {verb}" for verb in contract["verbs"]]
                lines += ["", f"Only with the orchestrator's approval: {contract['hatch']}."]
                self.assertEqual(_reason_contract_failures("\n".join(lines), contract), [])
                lines += ["", statement]
                self.assertEqual(_reason_contract_failures("\n".join(lines), contract),
                                 [f"states the retired client gap {label}"])

    def test_s1_retired_gap_detector_bites_on_the_docstrings_0_4_0_gap_and_spares_its_successor(self):
        # CR-MDB-108 §S10, both ways: the 0.4.0 docstrings' gap clauses (wrapped as they wrap)
        # each yield their one finding; 0.5.0's statements of the same surfaces yield none.
        python_gap, bun_gap = (label for label, _ in RETIRED_CLIENT_GAPS)
        caught = {
            "with its `test`, `check` and `regression` verbs, its client gap (a pytest\n"
            "project), and the `ALLOW_RAW_PYTHON=1` escape hatch": [python_gap],
            "`integration`, `e2e` and `bdd`, and `regression`; its client gap (a single test\n"
            "selected by name); and the `ALLOW_RAW_BUN=1` escape hatch": [bun_gap],
            "the python client drives `unittest` only (a pytest project)": [python_gap],
            "`bun-crucible.py test` takes no\ntest-name filter": [bun_gap],
        }
        spared = (
            "A pytest project declares `[python] runner = \"pytest\"` in its crucible.toml.",
            "`bun-crucible.py test --name <pattern>` runs only the tests whose name matches.",
            "A runner the client cannot drive is a client gap: raise it with the orchestrator.",
        )
        for text, expected in caught.items():
            with self.subTest(caught=text):
                self.assertEqual(retired_gap_findings(text),
                                 [f"states the retired client gap {label}" for label in expected])
        for text in spared:
            with self.subTest(spared=text):
                self.assertEqual(retired_gap_findings(text), [])

    def test_s1_runner_hook_reason_contract_accepts_a_spec_shaped_reason(self):
        # Proof a correct reason can pass: one written to CR-MDB-062 §S4 keeps each contract.
        for name, contract in RUNNER_HOOK_REASONS.items():
            with self.subTest(hook=name):
                lines = [f"⛔ BLOCKED: a direct `{contract['command']}` run is not allowed here.",
                         "",
                         f"Run it through the client listed in `~/.crucible/{MANIFEST_NAME}`:"]
                lines += [f"  python3 {ANCHOR}{contract['client']} {verb} --agent <id>"
                          for verb in contract["verbs"]]
                lines += ["", f"Escape hatch, only with the orchestrator's approval: prefix "
                               f"{contract['hatch']}."]
                self.assertEqual(_reason_contract_failures("\n".join(lines), contract), [])

    def test_s1_runner_hook_reason_contract_bites_on_each_breach(self):
        contract = RUNNER_HOOK_REASONS["block-direct-cargo-test"]
        good = ("⛔ BLOCKED: a direct `cargo test` run is not allowed.\n\n"
                f"Use `~/.crucible/{MANIFEST_NAME}`'s client:\n"
                f"  {ANCHOR}rust-crucible.py test\n  {ANCHOR}rust-crucible.py check\n"
                f"  {ANCHOR}rust-crucible.py workspace-regression\n\n"
                "With the orchestrator's approval only: ALLOW_RAW_CARGO=1")
        self.assertEqual(_reason_contract_failures(good, contract), [])
        breaches = {
            "a missing verb": good.replace(f"  {ANCHOR}rust-crucible.py check\n", ""),
            "an extra verb": good + f"\n\n{ANCHOR}rust-crucible.py regression",
            "no approval rule": good.replace("With the orchestrator's approval only: ", "Hatch: "),
            "ORCHESTRATOR-RULES.md": good + "\n\nSee ORCHESTRATOR-RULES.md §4.",
            "an orchestration memory": good + "\n\nSee the project's orchestration memory.",
            "memory-templates": good + "\n\n(template: skills-src/memory-templates/x.md)",
            "re-prompts permission": good + "\n\nRaw cargo re-prompts permission every run.",
            "no manifest": good.replace(f"`~/.crucible/{MANIFEST_NAME}`'s", "the"),
        }
        for label, text in breaches.items():
            with self.subTest(breach=label):
                self.assertEqual(len(_reason_contract_failures(text, contract)), 1,
                                 f"{label}: {_reason_contract_failures(text, contract)}")

    def test_s1_block_hook_docstrings_name_the_manifest_listed_client(self):
        failures = []
        for name in RUNNER_HOOK_REASONS:
            if not (HOOK_SCRIPTS / name).is_file():
                failures.append(f"{name}: missing")
                continue
            doc = ast.get_docstring(ast.parse((HOOK_SCRIPTS / name).read_text(encoding="utf-8"))) or ""
            if MANIFEST_NAME not in doc:
                failures.append(f"{name}: docstring does not name {MANIFEST_NAME}")
            if "install config" in doc:
                failures.append(f"{name}: docstring still says 'install config'")
            if re.search(r"crucible repo\s+`?clients/", doc):
                failures.append(f"{name}: docstring still names the crucible repo clients/ dir")
            # CR-MDB-108 §S10 (orchestrator ruling 2026-12-06): no docstring states a client gap
            # Crucible 0.5.0 closed as known.
            failures += [f"{name}: docstring {finding}" for finding in retired_gap_findings(doc)]
        self.assertEqual(failures, [], "§S1 hook docstrings:\n  " + "\n  ".join(failures))

    def _cr_completion_reason(self):
        """The block reason the REAL CR-completion hook prints, run in a temp git repository
        holding ``docs/changes/`` with a file outside it staged, on ``git commit -m "COMPLETED
        CR-X-1"`` (CR-MDB-066 AC7)."""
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

    def test_s1_cr_completion_hook_source_carries_no_stale_reference(self):
        # CR-MDB-066 §S5.2 (AC7): the hook's source, not only its reason.
        source = (HOOK_SCRIPTS / CR_COMPLETION_HOOK).read_text(encoding="utf-8")
        hits = [label for label, rx in STALE_REASON_REFERENCES if rx.search(source)]
        if _TWO_FILES.search(source):
            hits.append("TWO files")
        self.assertEqual(hits, [], f"CR-MDB-066 §S5.2: {CR_COMPLETION_HOOK}'s source")

    def test_s1_cr_completion_hook_block_reason_names_the_close_out(self):
        # CR-MDB-066 §S5.2 (AC7), read from a real run.
        reason = self._cr_completion_reason()
        self.assertIn("[CR-X-1]", reason)
        self.assertEqual(cr_completion_reason_findings(reason), [],
                         f"CR-MDB-066 §S5.2: the {CR_COMPLETION_HOOK} reason:\n{reason}")

    def test_s1_cr_completion_reason_detector_passes_the_section_s5_text(self):
        # Proof a correct reason can pass: §S5.2's proposed text has no finding.
        self.assertEqual(cr_completion_reason_findings(_SECTION_S5_CR_COMPLETION_REASON), [])

    def test_s1_cr_completion_reason_detector_reports_the_pre_change_reason(self):
        # Proof the detector bites: the "Per ORCHESTRATOR-RULES.md §5 …" reason.
        self.assertEqual(cr_completion_reason_findings(_PRE_CHANGE_CR_COMPLETION_REASON), [
            "carries the stale reference ORCHESTRATOR-RULES.md",
            'carries "TWO files"',
            "does not name orchestration-common.md",
            "does not name Close-out",
        ])

    def test_s1_cr_completion_reason_detector_reports_each_point_cut_alone(self):
        good = _SECTION_S5_CR_COMPLETION_REASON
        cuts = {
            "a stale reference": (good + " See ORCHESTRATOR-RULES.md §5.",
                                  ["carries the stale reference ORCHESTRATOR-RULES.md"]),
            "an orchestration memory": (good + " See the orchestration memory.",
                                        ["carries the stale reference an orchestration-memory path"]),
            "TWO files": (good + " TWO files must be updated, always.", ['carries "TWO files"']),
            "two files, lower case": (good + " Two  files change.", ['carries "TWO files"']),
            "orchestration-common.md": (good.replace("orchestration-common.md", "the rules"),
                                        ["does not name orchestration-common.md"]),
            "Close-out": (good.replace("§ Close-out", "§ Closing"), ["does not name Close-out"]),
            "**Status:**": (good.replace("`**Status:**`", "status"),
                            ["does not name **Status:**"]),
            "COMPLETED": (good.replace("COMPLETED", "DONE"), ["does not name COMPLETED"]),
        }
        for label, (text, expected) in cuts.items():
            with self.subTest(cut=label):
                self.assertNotEqual(text, good, f"precondition: the cut {label!r} changed nothing")
                self.assertEqual(cr_completion_reason_findings(text), expected)

    def test_s1_java_orchestration_names_no_reviewer_skill(self):
        rel = ORCHESTRATION_REFERENCES["java"]  # MIGRATED (CR-MDB-060 §S1.1): was the java memory template
        hits = [f"{rel}:{n}: {sorted(set(re.findall(r'reviewer-[a-z]+', line)))}"
                for n, line in enumerate(_read(rel).splitlines(), 1) if re.search(r"\breviewer-[a-z]", line)]
        self.assertEqual(hits, [], f"§S1: java-orchestration.md names unshipped reviewer-* skills: {hits}")


# ================================================================= §S2 ==========


def _fixture_tree(files):
    tmp = tempfile.TemporaryDirectory()
    root = Path(tmp.name)
    for rel, text in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return tmp, root


class ClientPathAnchoringS2Test(unittest.TestCase):
    """§S2 — the anchoring gate, its exemptions, and its detectors."""

    maxDiff = None

    def test_s2_gated_trees_carry_no_unanchored_client_path(self):
        hits = _anchoring_hits(REPO_ROOT)
        self.assertEqual(
            hits, [],
            f"§S2: {len(hits)} unanchored Crucible client path(s) — name "
            f"{ANCHOR}<stack>-crucible.py instead:\n" + _fmt_hits(hits),
        )

    def test_s2_gated_tree_list_is_exact(self):
        self.assertEqual(GATED_TREES, (
            "skills-src", "generator", "hooks-src", "contracts", "modelb_axi", "scripts",
            "workflows-src", "docs/research", "docs/install-guide.md", "README.md", "AGENTS.md",
            "tests",
        ))
        absent = [t for t in GATED_TREES if not (REPO_ROOT / t).exists()]
        self.assertEqual(absent, [], f"§S2: gated trees missing from the repo: {absent}")

    def test_s2_gate_reads_workflows_src(self):
        # CR-MDB-068 §S8: a client path in a workflows-src part is a hit; a clean part is not.
        rel = "workflows-src/release/x.yml"
        tmp, root = _fixture_tree({
            rel: f"name: release\nrun: python3 clients/{_RUST_CLIENT} test\n",
            "workflows-src/release/clean.yml": "run: python3 ~/.crucible/clients/python-crucible.py test\n",
        })
        with tmp:
            hits = _anchoring_hits(root)
        self.assertEqual([(r, n, k) for r, n, k, _ in hits], [(rel, 2, "unrooted")])

    def test_s2_exemption_list_is_exact(self):
        self.assertEqual(EXEMPT_PREFIXES, ("archive/", "audits/", "docs/changes/"))
        self.assertEqual(PROVENANCE_EXEMPTION, ("skills-src/CRUCIBLE-HANDOVER.md", "- **Origin repo:** "))
        self.assertEqual(EXEMPT_FILES, ("docs/research/crucible-clients-skills-guard.test.ts",))
        missing = [f for f in EXEMPT_FILES if not (REPO_ROOT / f).is_file()]
        self.assertEqual(missing, [], f"§S2: exempt file no longer exists \u2014 drop it: {missing}")
        overlap = [t for t in GATED_TREES if (t + "/").startswith(EXEMPT_PREFIXES)]
        self.assertEqual(overlap, [], f"§S2: a gated tree sits under an exemption: {overlap}")

    def test_s2_provenance_exemption_covers_exactly_the_one_origin_line(self):
        lines = _read(PROVENANCE_EXEMPTION[0]).splitlines()
        covered = [line for line in lines if line.startswith(PROVENANCE_EXEMPTION[1])]
        self.assertEqual(len(covered), 1, f"§S2: provenance exemption must cover one line, covers {covered}")
        self.assertIn(_CHECKOUT, covered[0])

    def test_s2_provenance_exemption_does_not_cover_other_handover_lines(self):
        tmp, root = _fixture_tree({
            "skills-src/CRUCIBLE-HANDOVER.md":
                f"- **Origin repo:** `~/Documents/{_CHECKOUT}` (the Crucible repo)\n"
                f"Run `~/Documents/{_CHECKOUT}/clients/{_RUST_CLIENT} test`.\n",
        })
        with tmp:
            hits = _anchoring_hits(root)
        self.assertEqual(
            [(rel, n, kind) for rel, n, kind, _ in hits],
            [("skills-src/CRUCIBLE-HANDOVER.md", 2, "checkout"),
             ("skills-src/CRUCIBLE-HANDOVER.md", 2, "unrooted")],
        )

    def test_s2_exempt_file_covers_only_the_guard_record(self):
        text = f'scriptSubcommandPin(content, "clients/{_RUST_CLIENT}", [\n'
        tmp, root = _fixture_tree({
            "docs/research/crucible-clients-skills-guard.test.ts": text,
            "docs/research/other-guard.test.ts": text,
        })
        with tmp:
            hits = _anchoring_hits(root, ("docs/research",))
        self.assertEqual([(rel, n, kind) for rel, n, kind, _ in hits],
                         [("docs/research/other-guard.test.ts", 1, "unrooted")])

    def test_s2_exempt_prefixes_are_not_scanned(self):
        tmp, root = _fixture_tree({
            "docs/changes/CR-X.md": f"was `~/Documents/{_CHECKOUT}/clients/{_RUST_CLIENT}`\n",
            "docs/research/DN-x.md": f"run `clients/{_RUST_CLIENT} test`\n",
        })
        with tmp:
            hits = _anchoring_hits(root, ("docs",))
        self.assertEqual([(rel, n, kind) for rel, n, kind, _ in hits],
                         [("docs/research/DN-x.md", 1, "unrooted")])

    def _gate_on(self, line):
        tmp, root = _fixture_tree({"skills-src/x/SKILL.md": "intro\n" + line + "\n"})
        with tmp:
            return [(rel, n, kind) for rel, n, kind, _ in _anchoring_hits(root)]

    def test_s2_gate_fails_on_a_checkout_path(self):
        self.assertIn(("skills-src/x/SKILL.md", 2, "checkout"),
                      self._gate_on(f"python3 ~/Documents/{_CHECKOUT}/clients/{_RUST_CLIENT} test"))

    def test_s2_gate_fails_on_an_unrooted_clients_path(self):
        self.assertEqual(self._gate_on(f"python3 clients/{_RUST_CLIENT} test --crate c"),
                         [("skills-src/x/SKILL.md", 2, "unrooted")])

    def test_s2_gate_fails_on_the_retired_claude_scripts_mirror(self):
        self.assertEqual(self._gate_on(f"python3 ~/.claude/scripts/{_RUST_CLIENT} test"),
                         [("skills-src/x/SKILL.md", 2, "mirror")])

    def test_s2_gate_passes_on_the_installed_client_path(self):
        self.assertEqual(self._gate_on("python3 ~/.crucible/clients/rust-crucible.py test --crate c"), [])
        self.assertEqual(self._gate_on("the default `~/.crucible/clients/<stack>-crucible.py`"), [])

    def test_s2_gate_passes_on_the_home_spelling_of_the_anchor(self):
        self.assertEqual(self._gate_on('python3 "$HOME/.crucible/clients/rust-crucible.py" test'), [])
        self.assertEqual(self._gate_on("python3 ${HOME}/.crucible/clients/rust-crucible.py test"), [])

    def test_s2_gate_allows_a_bare_client_name_with_no_directory(self):
        # A bare name names no location; the tree uses it in prose and tables today.
        self.assertEqual(self._gate_on("run `rust-crucible.py test --crate c` from the anchor"), [])

    def test_s2_gate_fails_on_any_other_client_directory(self):
        # F2: not only `clients/` — any directory that is not the anchor is unanchored.
        for line in (
            f"python3 <crucible-clients>/{_RUST_CLIENT} test",
            f"python3 ~/.agents/scripts/{_RUST_CLIENT} test",
            f"python3 /opt/elsewhere/.crucible/clients/{_RUST_CLIENT} test",
            f"python3 crucible:clients/{_RUST_CLIENT} test",
            f"CLIENT=./vendor/{_RUST_CLIENT}",
        ):
            with self.subTest(line=line):
                self.assertEqual(self._gate_on(line), [("skills-src/x/SKILL.md", 2, "unrooted")])

    def test_s2_gate_fails_on_a_mirror_sub_directory(self):
        self.assertEqual(self._gate_on(f"python3 ~/.claude/scripts/crucible/{_RUST_CLIENT} test"),
                         [("skills-src/x/SKILL.md", 2, "mirror")])


# ================================================================= §S3 ==========

S3_TREES = ("skills-src", "generator/skills", "generator/templates", "generator/stacks", "contracts")

#: §S3 never-vacuous floors (F6), measured at CR-MDB-020 C3 FIX (74 invocations). A tree or parse
#: source whose count falls below its floor means the parser went blind there, not that the text
#: got cleaner — lower a floor only with the change that removes those invocations.
#: generator/templates and contracts carry no invocation today; their floor is recorded as 0.
#: Lowered at CR-MDB-041 C3 FIX (70 invocations): skills-src 46\u219242 and span 25\u219221 with the four
#: ``python-crucible.py`` span examples it removed (bootstrap's two, orchestration-track's two).
#: MIGRATED at CR-MDB-060 (§S1.1, §S2): the java and rust orchestrator notes moved out of
#: ``skills-src/`` into ``generator/skills/`` and took four invocations with them, so skills-src
#: 42→38; ``generator/skills`` joins the gated trees with its floor at its measured count (17),
#: so the moved invocations stay counted and contract-checked.
S3_MIN_PER_TREE = {"skills-src": 38, "generator/skills": 17, "generator/templates": 0,
                   "generator/stacks": 28, "contracts": 0}
S3_MIN_PER_SOURCE = {"fence": 34, "span": 21, "toml": 15}


class ClientContractS3Test(unittest.TestCase):
    """§S3 — documented client invocations against the released client's ``--help``."""

    maxDiff = None

    def test_s3_documented_invocations_match_the_released_client(self):
        invocations = _collect_invocations(REPO_ROOT, S3_TREES)
        self.assertGreater(len(invocations), 0, "§S3: found no client invocations — the parser is vacuous")
        clients = {inv["client"] for inv in invocations}
        self.assertEqual(
            clients & set(RELEASED_CLIENT_NAMES), set(RELEASED_CLIENT_NAMES),
            f"§S3: expected invocations of all five released clients, found {sorted(clients)}",
        )
        failures = _contract_failures(invocations, RELEASED_CLIENTS_DIR)
        self.assertEqual(
            failures, [],
            f"§S3: {len(failures)} invocation(s) disagree with the released client:\n  "
            + "\n  ".join(failures),
        )

    def test_s3_invocation_counts_meet_their_floor_per_tree_and_per_source(self):
        invocations = _collect_invocations(REPO_ROOT, S3_TREES)
        self.assertEqual(set(S3_MIN_PER_TREE), set(S3_TREES))
        low = []
        for tree, floor in S3_MIN_PER_TREE.items():
            n = sum(1 for inv in invocations if inv["file"].startswith(tree + "/"))
            if n < floor:
                low.append(f"tree {tree}: {n} < {floor}")
        for source, floor in S3_MIN_PER_SOURCE.items():
            n = sum(1 for inv in invocations if inv["source"] == source)
            if n < floor:
                low.append(f"source {source}: {n} < {floor}")
        self.assertEqual(low, [], "§S3: invocation count below its floor — the parser is vacuous there:\n  "
                         + "\n  ".join(low))

    def test_s3_every_parse_source_is_exercised(self):
        self.assertEqual(set(S3_MIN_PER_SOURCE), {"fence", "span", "toml"})
        self.assertTrue(all(floor > 0 for floor in S3_MIN_PER_SOURCE.values()), S3_MIN_PER_SOURCE)

    def test_s3_parser_joins_fenced_backslash_continuations(self):
        text = (
            "Run:\n\n```bash\n"
            "python3 ~/.crucible/clients/python-crucible.py regression --coverage \\\n"
            "  --agent vidushi-mdb --project-dir \"$PWD\"   # the gate\n"
            "```\n"
        )
        self.assertEqual(_parse_invocations("f.md", text), [{
            "file": "f.md", "line": 4, "client": "python", "verb": "regression",
            "flags": ["--coverage", "--agent", "--project-dir"], "source": "fence",
        }])

    def test_s3_parser_skips_placeholders_and_prose(self):
        text = "\n".join((
            "Prose: the rust-crucible.py wrapper runs cargo.",
            "Span: `python-crucible.py test --tests <dotted.path> [--agent {id}]` then more.",
            "Generic: `<stack>-crucible.py <verb> --help`.",
            "Placeholder verb: `rust-crucible.py <verb> --crate c`.",
        ))
        self.assertEqual(_parse_invocations("f.md", text), [{
            "file": "f.md", "line": 2, "client": "python", "verb": "test",
            "flags": ["--tests", "--agent"], "source": "span",
        }])

    def test_s3_parser_reads_toml_string_values(self):
        text = 'register_command = "python3 ~/.crucible/clients/mvn-crucible.py register --agent YOUR_AGENT_ID"\n'
        self.assertEqual(_parse_invocations("generator/stacks/q.toml", text), [{
            "file": "generator/stacks/q.toml", "line": 1, "client": "mvn",
            "verb": "register", "flags": ["--agent"], "source": "toml",
        }])

    def _released_or_skip(self):
        path = RELEASED_CLIENTS_DIR / "python-crucible.py"
        if not path.is_file():
            self.skipTest(f"released Crucible client absent: {path}")

    def test_s3_unknown_flag_fails_naming_file_line_verb_and_flag(self):
        self._released_or_skip()
        inv = _parse_invocations(
            "skills-src/x/SKILL.md",
            "a\nb\n`python3 ~/.crucible/clients/python-crucible.py test --tests t --no-such-flag`\n",
        )
        self.assertEqual(
            _contract_failures(inv, RELEASED_CLIENTS_DIR),
            [at_line("skills-src/x/SKILL.md", 3)
             + ": python-crucible.py test has no flag '--no-such-flag'"],
        )

    def test_s3_unknown_verb_fails_naming_file_line_and_verb(self):
        self._released_or_skip()
        inv = _parse_invocations("contracts/x.md", "`python-crucible.py frobnicate --agent X`\n")
        self.assertEqual(
            _contract_failures(inv, RELEASED_CLIENTS_DIR),
            [at_line("contracts/x.md", 1) + ": python-crucible.py has no verb 'frobnicate'"],
        )

    def test_s3_known_verb_and_flags_pass(self):
        self._released_or_skip()
        inv = _parse_invocations("f.md", "`python-crucible.py test --tests t --agent X`\n")
        self.assertEqual(_contract_failures(inv, RELEASED_CLIENTS_DIR), [])

    def test_s3_absent_released_client_skips_naming_the_missing_path(self):
        inv = [{"file": "f.md", "line": 1, "client": "rust", "verb": "test", "flags": []}]
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(unittest.SkipTest) as ctx:
                _contract_failures(inv, Path(tmp))
            self.assertIn(str(Path(tmp) / "rust-crucible.py"), str(ctx.exception))


# ================================================================= §S4 ==========


class ToolContractS4Test(unittest.TestCase):
    """§S4 — the harness-tool ratchet and the Pi tool-list check."""

    def test_s4_vocabulary_declares_the_spec_names_and_every_pi_tool(self):
        whole, span = _tool_vocabulary()
        vocab = set(whole) | set(span)
        spec_names = {
            "TaskList", "TaskUpdate", "TaskStop", "TaskCreate", "TaskOutput", "EnterWorktree",
            "ExitWorktree", "run_in_background", "sandesh_send", "sandesh_reply", "sandesh_fetch",
            "sandesh_inbox", "sandesh_register", "sandesh_unregister", "sandesh_addressbook",
            "sandesh_setup",
        }
        self.assertEqual(spec_names - vocab, set())
        self.assertEqual(set(PI_TOOL_NAMES) - vocab, set())
        self.assertEqual(
            sorted(n for n in span if n in PI_TOOL_NAMES),
            sorted(n for n in PI_TOOL_NAMES if n.isalpha()),
        )

    def test_s4_ordinary_word_names_count_only_as_code_spans(self):
        text = "Read the spec, write a test, then `read` it; grep it. Use `Write` and ctx_read and TaskUpdate."
        self.assertEqual(_count_tools(text), {"read": 1, "Write": 1, "ctx_read": 1, "TaskUpdate": 1})

    def test_s4_mcp_qualified_names_count_their_tool(self):
        # F3: the lookbehind excludes alphanumerics only, so the `mcp__<server>__` prefix is no shield.
        text = "Call mcp__sandesh__sandesh_send, then mcp__sandesh__sandesh_fetch; sandesh_sendx is not a tool."
        self.assertEqual(_count_tools(text), {"sandesh_send": 1, "sandesh_fetch": 1})

    def test_s4_dangerously_disable_sandbox_is_in_the_vocabulary(self):
        # F4: a Claude Code Bash parameter the skills name.
        self.assertIn("dangerouslyDisableSandbox", _tool_vocabulary()[0])
        self.assertEqual(_count_tools("no `dangerouslyDisableSandbox`, no workaround"),
                         {"dangerouslyDisableSandbox": 1})

    def test_s4_plain_word_names_count_when_written_as_name_tool(self):
        # F4: "the Monitor tool" names the tool as surely as `Monitor` does; the two never double-count.
        text = "Use the Monitor tool, the `Monitor` tool, the Bash\ntool and the read tool. Monitor the tools."
        self.assertEqual(_count_tools(text), {"Monitor": 2, "Bash": 1, "read": 1})

    def test_s4_plain_word_name_tool_detector_bites_in_the_ratchet(self):
        baseline = {"skills-src/b/SKILL.md": {"run_in_background": 1}}
        tmp, root = _fixture_tree({"skills-src/b/SKILL.md": "run_in_background, then the Monitor tool.\n"})
        with tmp:
            violations = _ratchet_violations(_tool_occurrences(root), baseline)
        self.assertEqual(violations, ["skills-src/b/SKILL.md: new harness tool 'Monitor' (1x; not in baseline)"])

    def test_s4_baseline_is_committed_and_drained(self):
        # CR-MDB-031 §S2 AC: the ratchet passes with ``TOOL_BASELINE == {}`` and no exemption.
        self.assertEqual(TOOL_BASELINE, {}, "§S4/CR-MDB-031 §S2: the tool baseline is drained to {}")

    def test_s4_skills_tree_does_not_exceed_the_tool_baseline(self):
        violations = _ratchet_violations(_tool_occurrences(REPO_ROOT), TOOL_BASELINE)
        self.assertEqual(violations, [], "§S4 ratchet:\n  " + "\n  ".join(violations))

    def test_s4_adding_task_update_to_a_bundle_fails_naming_file_and_tool(self):
        baseline = {"skills-src/b/SKILL.md": {"EnterWorktree": 1}}
        tmp, root = _fixture_tree({"skills-src/b/SKILL.md": "Use EnterWorktree, then TaskUpdate.\n"})
        with tmp:
            violations = _ratchet_violations(_tool_occurrences(root), baseline)
        self.assertEqual(violations, ["skills-src/b/SKILL.md: new harness tool 'TaskUpdate' (1x; not in baseline)"])

    def test_s4_a_rising_count_fails(self):
        baseline = {"skills-src/b/SKILL.md": {"TaskUpdate": 1}}
        tmp, root = _fixture_tree({"skills-src/b/SKILL.md": "TaskUpdate then TaskUpdate.\n"})
        with tmp:
            violations = _ratchet_violations(_tool_occurrences(root), baseline)
        self.assertEqual(violations, ["skills-src/b/SKILL.md: harness tool 'TaskUpdate' rose 1 -> 2"])

    def test_s4_a_new_file_fails(self):
        tmp, root = _fixture_tree({"skills-src/new/SKILL.md": "call sandesh_fetch\n"})
        with tmp:
            violations = _ratchet_violations(_tool_occurrences(root), {})
        self.assertEqual(violations, ["skills-src/new/SKILL.md: new file names harness tool 'sandesh_fetch' (1x; not in baseline)"])

    def test_s4_lowering_a_count_passes(self):
        baseline = {"skills-src/b/SKILL.md": {"TaskUpdate": 3, "EnterWorktree": 1}}
        tmp, root = _fixture_tree({"skills-src/b/SKILL.md": "TaskUpdate once.\n", "skills-src/c/x.md": "clean\n"})
        with tmp:
            self.assertEqual(_ratchet_violations(_tool_occurrences(root), baseline), [])

    def test_s4_every_stack_template_pi_tool_is_a_pi_tool_name(self):
        tomls = {p.name: p.read_text(encoding="utf-8")
                 for p in sorted((REPO_ROOT / "generator" / "stacks").glob("*.toml"))}
        self.assertEqual(len(tomls), 5, f"§S4: expected five stack TOMLs, found {sorted(tomls)}")
        roles = sum(len(tomllib.loads(t).get("roles", {})) for t in tomls.values())
        self.assertEqual(roles, 20, "§S4: expected 4 roles x 5 stacks carrying a tools list")
        self.assertEqual(_pi_tool_violations(tomls), [])

    def test_s4_unknown_pi_tool_in_a_template_fails(self):
        fixture = {"z.toml": '[roles.red]\ntools = ["read", "Bash", "ctx_read"]\n'}
        self.assertEqual(_pi_tool_violations(fixture), ["z.toml [roles.red]: 'Bash' is not a PI_TOOL_NAMES key"])


if __name__ == "__main__":
    unittest.main()
