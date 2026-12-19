"""Command conformance — a command copied from a shipped skill, contract or stack template runs as
written.

Every command Model B teaches is checked against the program that runs it, or against the rule
the server enforces on it:

- ``DocumentedClientInvocationsTest`` — each ``<stack>-crucible.py <verb> [--flags]`` invocation
  in code under ``skills-src/``, ``generator/skills``, ``generator/templates``,
  ``generator/stacks`` and ``contracts/`` against ``~/.crucible/clients/<stack>-crucible.py
  <verb> --help``; every client invocation under ``skills-src/`` (prose and stack-neutral ones
  too) names a verb the installed clients expose; and every flag the crucible skill and the
  envelope contract give a verb is in that verb's usage on each client the example names — all
  five for a stack-neutral example. Only ``--help`` is ever run; the test skips, naming the
  missing client, without the released clients.
- ``RegisterExamplesTest`` — a register example carries a case-exact ``--role`` (else the server
  refuses it 400), and a TDD role binds ``--cycle`` (else 409).
- ``WorkflowVerbExamplesTest`` — a ``plan-file`` example pairs each ``--cycle`` with its
  ``--cycle-kind``, and every workflow-verb invocation carries ``--agent``.
- ``CodeHealthSkillCommandsTest`` — the code-health skill's ``cr-close`` carries ``--cr``,
  ``--commit`` and ``--agent``; every ``rust-*`` tool invocation names the deployed tool-scripts
  store; the ``rust-dead-scan.py`` mode list is the tool's own ``--help``.
- ``SandeshFormFlagsTest`` / ``SandeshFormHelpConformanceTest`` — a ``sandesh send|reply`` form
  carries ``--from`` and ``--project``, ``sandesh unregister`` carries ``--as`` and ``--project``,
  and every flag a form uses is in ``sandesh <verb> --help`` (skipped without ``sandesh``).
- ``ArduinoStackClientSurfaceTest`` — each ``arduino-crucible.py`` verb and flag
  ``generator/stacks/arduino.toml`` names is the installed client's.

Parsing rules for the released-client check. An invocation is a ``<name>-crucible.py`` token
followed by whitespace and a verb, read only inside a CODE context: a fenced block (backslash
continuations joined into one logical line reported at its first line), an inline code span (the
span ends the command), or a double-quoted TOML string value (the closing quote ends it). The
command also ends at a shell operator (``|``, ``||``, ``&&``, ``;``, ``>``) or a ``#`` comment
token. A verb or token written as a placeholder (``<…>``, ``{…}``, ``$…``) is not checked; only
``--long`` flags are checked, each against the ``usage:`` block of the verb's ``--help``.

A FORM is a ``sandesh <verb>`` occurrence in ``skills-src/`` that carries at least one ``--flag``:
inside an inline code span it runs to the closing backtick (a span may wrap lines); on a fenced
line it runs to the end of that line; elsewhere to the next backtick or blank line. A bare verb
name with no flag names the verb, it is not a form.

Stdlib only.
"""

import concurrent.futures
import functools
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from modelb_axi import deploy
from tests._helpers import (
    REPO_ROOT,
    format_hits,
    installed_crucible_file,
    read_text,
    units,
)
from tests._helpers import read_text_lenient as _read
from tests._helpers import rel_to_repo as _rel

SKILLS_SRC = REPO_ROOT / "skills-src"

# ------------------------------------------------------- the released Crucible clients ----

#: The released clients, by file name.
RELEASED_CLIENT_NAMES = ("arduino", "bun", "mvn", "python", "rust")
#: The manifest's client keys; a client file is ``<key>-crucible.py``.
CLIENT_KEYS = RELEASED_CLIENT_NAMES
#: Where they are installed. Read only with ``--help``.
RELEASED_CLIENTS_DIR = Path.home() / ".crucible" / "clients"
#: The trees whose coded client invocations are checked against the released clients.
INVOCATION_TREES = ("skills-src", "generator/skills", "generator/templates", "generator/stacks",
                    "contracts")
#: The surfaces whose flags must exist in the installed client's ``--help`` for the verb they are
#: given to (a stack-neutral example must hold on all five clients).
FLAG_SURFACES = ("skills-src/crucible/SKILL.md", "contracts/crucible-envelope.md")

_SKIP_DIRS = {"__pycache__"}

RE_INVOCATION = re.compile(r"(?<![\w-])([a-z]+|<stack>|\{stack\})-crucible\.py\s+(\S+)")
RE_VERB = re.compile(r"^[a-z][a-z0-9-]*$")
RE_FLAG = re.compile(r"^--[A-Za-z][\w-]*")
_STOP_TOKENS = {"|", "||", "&&", ";", ">", ">>", "2>&1", "→", "&"}
_STRIP = "[](),`'\";:"

#: Any client invocation, in prose or code, stack-neutral (``<stack>-crucible.py``) included.
CLIENT_INVOCATION_RE = re.compile(r"[\w./~$-]*-crucible\.py[ \t]+([a-z][a-z0-9-]*)")
#: A long flag, as the released-client flag check spells one.
FLAG_RE = re.compile(r"(?<![\w-])--[a-z][a-z0-9-]*")
CODE_SPAN_RE = re.compile(r"`([^`]+)`")
HELP_TIMEOUT_S = 60
#: The ``--help`` reads run this many at a time.
HELP_WORKERS = 8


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


def _files_under(root):
    """Every file under ``root`` (or ``root`` itself), sorted."""
    root = Path(root)
    if root.is_file():
        return [root]
    return sorted(p for p in root.rglob("*") if p.is_file())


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
    missing = [clients_dir / f"{c}-crucible.py" for c in needed
               if not (clients_dir / f"{c}-crucible.py").is_file()]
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


def _client_verbs(text):
    """(lineno, verb) for every client invocation in ``text``, prose or code."""
    out = []
    for match in CLIENT_INVOCATION_RE.finditer(text):
        lineno = text.count("\n", 0, match.start()) + 1
        out.append((lineno, match.group(1)))
    return out


def _installed_clients():
    """({key: path}, "") for the five installed clients, or (None, reason)
    naming the client manifest when any is absent."""
    found = {}
    for key in CLIENT_KEYS:
        path, reason = installed_crucible_file(key)
        if path is None:
            return None, reason
        found[key] = path
    return found, ""


class _ReleasedHelp:
    """The installed clients' own ``--help``, read once per (client, verb).

    Only the USAGE block is read -- a flag named in another flag's prose is
    not a flag the verb takes.
    """

    def __init__(self, clients):
        self.clients = clients
        self._flags = {}
        self._verbs = {}

    def _help(self, key, *args):
        with tempfile.TemporaryDirectory() as cwd:
            done = subprocess.run(
                [sys.executable, str(self.clients[key]), *args, "--help"],
                capture_output=True, text=True, timeout=HELP_TIMEOUT_S, cwd=cwd,
            )
        return done.returncode, done.stdout

    def verbs(self, key):
        """The verbs client ``key`` lists in its top-level usage."""
        if key not in self._verbs:
            _, out = self._help(key)
            match = re.search(r"\{([a-z0-9,-]+)\}", out)
            self._verbs[key] = frozenset(match.group(1).split(",")) if match else frozenset()
        return self._verbs[key]

    def _read_flags(self, key, verb):
        if verb not in self.verbs(key):
            return None
        code, out = self._help(key, verb)
        usage = out.split("\n\n", 1)[0] if code == 0 else ""
        return frozenset(FLAG_RE.findall(usage)) if usage else None

    def flags(self, key, verb):
        """The flags ``verb --help`` of client ``key`` declares in its usage block,
        or None when the client has no such verb."""
        if (key, verb) not in self._flags:
            self._flags[(key, verb)] = self._read_flags(key, verb)
        return self._flags[(key, verb)]

    def prefetch(self, pairs):
        """Read the usage of every ``(client, verb)`` in ``pairs`` into the per-verb cache
        :meth:`flags` reads, on worker threads (each spawn is a whole interpreter start). Every
        client's verb list is read first, so no two threads fill one entry; a pair already read
        is not read again."""
        for key in sorted({key for key, _verb in pairs}):
            self.verbs(key)
        todo = sorted(pair for pair in set(pairs) if pair not in self._flags)
        with concurrent.futures.ThreadPoolExecutor(max_workers=HELP_WORKERS) as pool:
            read = pool.map(lambda pair: self._read_flags(*pair), todo)
            for pair, flags in zip(todo, read, strict=True):
                self._flags[pair] = flags


def _flag_spans(text):
    """(span, client keys) for every candidate verb invocation in ``text``.

    A candidate is a code span, or a whole unit carrying no code span (a fenced
    line; an indented fenced line opening with a flag continues the line
    before it).  It is checked against the clients its own leading client file
    names, else the clients its unit names (a per-stack table row), else all
    five -- a stack-neutral example must hold on every client.
    """
    out = []
    for unit in units(text):
        named = tuple(k for k in CLIENT_KEYS if re.search(r"(?<![\w-])" + k + r"-crucible\.py", unit))
        spans = CODE_SPAN_RE.findall(unit)
        if not spans and out and unit[:1].isspace() and unit.lstrip().startswith(("--", "[--")):
            span, keys = out[-1]
            out[-1] = (f"{span} {unit.strip()}", keys)
            continue
        for span in spans or [unit]:
            out.append((span, named or CLIENT_KEYS))
    return out


def _released_flag_findings(text, rel, help_):
    """Every flag ``text`` gives a client verb that the installed client's
    ``--help`` for that verb does not declare, as 'rel: client verb --flag: span'."""
    known = set().union(*(help_.verbs(k) for k in CLIENT_KEYS))
    checks = []
    for span, keys in _flag_spans(text):
        tokens = " ".join(span.split()).split(" ")
        if tokens and tokens[0] == "python3":
            tokens = tokens[1:]
        if tokens and tokens[0].endswith("-crucible.py"):
            stem = tokens[0].rsplit("/", 1)[-1][: -len("-crucible.py")]
            keys = (stem,) if stem in CLIENT_KEYS else CLIENT_KEYS
            tokens = tokens[1:]
        if not tokens or tokens[0] not in known:
            continue
        verb, flags = tokens[0], FLAG_RE.findall(" ".join(tokens[1:]))
        # A span giving its verb no flag can hold no finding, so its usage is never read.
        if flags:
            checks.append((span, verb, flags, keys))
    help_.prefetch({(key, verb) for _span, verb, _flags, keys in checks for key in keys})
    findings = []
    for span, verb, flags, keys in checks:
        for key in keys:
            declared = help_.flags(key, verb)
            for flag in flags:
                if declared is None or flag not in declared:
                    findings.append(f"{rel}: {key} {verb} {flag}: {span.strip()[:120]}")
    return findings


class DocumentedClientInvocationsTest(unittest.TestCase):
    """Documented client invocations against the released clients' own ``--help``."""

    maxDiff = None

    def test_documented_client_invocations_match_the_released_clients(self):
        invocations = _collect_invocations(REPO_ROOT, INVOCATION_TREES)
        self.assertGreater(len(invocations), 0, "found no client invocations — the parser is vacuous")
        clients = {inv["client"] for inv in invocations}
        self.assertEqual(
            clients & set(RELEASED_CLIENT_NAMES), set(RELEASED_CLIENT_NAMES),
            f"expected invocations of all five released clients, found {sorted(clients)}",
        )
        failures = _contract_failures(invocations, RELEASED_CLIENTS_DIR)
        self.assertEqual(
            failures, [],
            f"{len(failures)} invocation(s) disagree with the released client:\n  "
            + "\n  ".join(failures),
        )
        # Every client invocation under skills-src/ — prose and stack-neutral ones, which the
        # coded check above does not read — names a verb the installed clients expose, and every
        # flag the crucible skill and the envelope contract give a verb is in its usage.
        installed_clients, reason = _installed_clients()
        if installed_clients is None:
            self.skipTest(reason)
        help_ = _ReleasedHelp(installed_clients)
        installed = set().union(*(help_.verbs(k) for k in CLIENT_KEYS))
        self.assertIn("register", installed, "precondition: the clients' usage lists their verbs")
        unknown = []
        for path in _files_under(SKILLS_SRC):
            for lineno, verb in _client_verbs(_read(path)):
                if verb not in installed:
                    unknown.append(f"{_rel(path)}:{lineno}: {verb!r}")
        self.assertEqual(
            unknown,
            [],
            "every documented client invocation must use a verb the installed clients expose "
            f"{sorted(installed)}; these teach a subcommand that does not exist:\n  "
            + "\n  ".join(unknown),
        )
        findings = []
        for rel in FLAG_SURFACES:
            findings += _released_flag_findings(_read(REPO_ROOT / rel), rel, help_)
        self.assertEqual(
            findings,
            [],
            "every flag the crucible skill and the envelope contract give a verb "
            "must exist in the usage that client prints for that verb (a stack-neutral "
            "example must hold on all five clients):\n  " + "\n  ".join(findings),
        )


# ----------------------------------------------------------- register examples ----

#: Case-exact: five uppercase, ``report`` lowercase.
ROLE_ENUM = ("RED", "GREEN", "FIX", "VERIFY", "ORCHESTRATOR", "report")
#: The roles the SERVER refuses (409) when they register without a cycle binding.
TDD_ROLES = ("RED", "GREEN", "FIX", "VERIFY")
REGISTER_EXAMPLE_RE = re.compile(r"[\w./~$-]*-crucible\.py[`'\"]?\s+register\b")
ROLE_FLAG_RE = re.compile(r"--role[=\s]+([A-Za-z-]+)")
#: Word-bounded on BOTH sides: ``--cycles`` (the plan-file flag) must not satisfy the binding,
#: and neither must ``--cycle-kind`` (the plan-file pair flag).
CYCLE_FLAG_RE = re.compile(r"--cycle(?![\w-])")

FINDING_MISSING_ROLE = "missing-role"
FINDING_ROLE_OUT_OF_ENUM = "role-out-of-enum"
FINDING_MISSING_CYCLE = "missing-cycle"


def _register_examples(root):
    """Every register example under ``root`` as (relpath, lineno, line): a LINE invoking a
    per-stack client with the ``register`` subcommand."""
    found = []
    for path in _files_under(root):
        for lineno, line in enumerate(_read(path).splitlines(), 1):
            if REGISTER_EXAMPLE_RE.search(line):
                found.append((_rel(path, root), lineno, line.strip()))
    return found


def _register_example_findings(examples):
    """Every register-flag defect of ``examples``, as (code, detail): no ``--role``, a role
    outside the case-exact enumeration, a TDD role without a word-bounded cycle binding."""
    findings = []
    for rel, lineno, line in examples:
        match = ROLE_FLAG_RE.search(line)
        if match is None:
            findings.append((FINDING_MISSING_ROLE, f"{rel}:{lineno}: {line}"))
            continue
        role = match.group(1)
        if role not in ROLE_ENUM:
            findings.append(
                (FINDING_ROLE_OUT_OF_ENUM, f"{rel}:{lineno}: role {role!r} — {line}")
            )
            continue
        if role in TDD_ROLES and not CYCLE_FLAG_RE.search(line):
            findings.append(
                (FINDING_MISSING_CYCLE, f"{rel}:{lineno}: role {role} — {line}")
            )
    return findings


class RegisterExamplesTest(unittest.TestCase):
    """A register example copied from a skill is one the server accepts."""

    def test_every_register_example_carries_a_case_exact_role_and_a_tdd_role_a_cycle(self):
        examples = _register_examples(SKILLS_SRC)
        self.assertNotEqual(examples, [], "precondition: skills-src/ carries register examples")
        findings = _register_example_findings(examples)
        rows = (
            ((FINDING_MISSING_ROLE, FINDING_ROLE_OUT_OF_ENUM),
             "every register example under skills-src/ must carry `--role` with a value from "
             f"the case-exact set {{{', '.join(ROLE_ENUM)}}}; a missing or out-of-enumeration "
             "role is refused 400 by the server."),
            ((FINDING_MISSING_CYCLE,),
             f"every register example whose role is one of {{{', '.join(TDD_ROLES)}}} must also "
             "bind a cycle; the server refuses an unbound TDD registration 409."),
        )
        for codes, rule in rows:
            with self.subTest(codes=codes):
                hits = [detail for code, detail in findings if code in codes]
                self.assertEqual(hits, [], f"{rule} Offenders:\n  " + "\n  ".join(hits))


# ------------------------------------------------------- workflow-verb examples ----

#: The shared work-list format, each line cut at 160.
_fmt = functools.partial(format_hits, limit=160)

#: The surfaces that teach the plan/cycle idiom.
DOC_SET_PLAN_FILE = ("skills-src", "contracts", "AGENTS.md", "docs/research")
#: The released-only doc set (design docs are authored prose, not instructions).
DOC_SET_BUNDLES = ("skills-src", "contracts", "AGENTS.md")
TEXT_SUFFIXES = {"", ".md", ".toml", ".ts", ".py", ".txt", ".json", ".yaml", ".yml", ".sh"}
CYCLE_KINDS = ("red-green", "verify", "fix")
WORKFLOW_VERBS = (
    "plan-file",
    "cycle-activate",
    "cycle-done",
    "cr-close",
    "milestone",
    "gate-run",
    "gate-report",
    "queue-file",
    "release-propose",
    "cr-plan",
    "wave-sequence",
    "cr-depends",
    "cr-supersede",
    "cr-void",
)
RE_CYCLE_KIND_FLAG = re.compile(r"--cycle-kind(?![\w-])")
RE_PLAN_FILE = re.compile(r"(?<![\w-])plan-file(?![\w-])")
RE_VERB_INVOCATION = re.compile(
    r"(?<![\w-])(?:" + "|".join(re.escape(v) for v in WORKFLOW_VERBS) + r")\s+--"
)


def _doc_files(rel_root):
    """Yield repo-relative text files under ``rel_root`` (a dir or a single file)."""
    target = REPO_ROOT / rel_root
    if target.is_file():
        yield rel_root
        return
    if not target.is_dir():
        return
    for path in sorted(target.rglob("*")):
        if not path.is_file():
            continue
        rel = path.relative_to(REPO_ROOT).as_posix()
        if any(part.startswith(".") for part in Path(rel).parts):
            continue
        if path.suffix not in TEXT_SUFFIXES:
            continue
        yield rel


def _lines(rel):
    path = REPO_ROOT / rel
    try:
        return path.read_text(encoding="utf-8").splitlines()
    except (OSError, UnicodeDecodeError):
        return []


def _scan(scopes, predicate):
    """Return [(rel, lineno, line)] for every line where ``predicate(line)`` is true."""
    hits = []
    for scope in scopes:
        for rel in _doc_files(scope):
            for lineno, line in enumerate(_lines(rel), 1):
                if predicate(line):
                    hits.append((rel, lineno, line))
    return hits


class WorkflowVerbExamplesTest(unittest.TestCase):
    """A workflow-verb example copied from a skill or contract is one the client accepts:
    ``--cycle`` is repeatable and each occurrence requires its own ``--cycle-kind``, and
    ``--agent`` is required on every workflow verb with no fallback."""

    def test_every_plan_file_example_pairs_cycle_with_cycle_kind(self):
        """Every ``plan-file`` invocation repeats ``--cycle`` with one ``--cycle-kind`` each."""
        offenders = []
        for rel, lineno, line in _scan(
            DOC_SET_PLAN_FILE, lambda text: bool(RE_PLAN_FILE.search(text))
        ):
            if not RE_VERB_INVOCATION.search(line):
                continue  # prose mention of the verb, not an invocation
            n_cycle = len(CYCLE_FLAG_RE.findall(line))
            n_kind = len(RE_CYCLE_KIND_FLAG.findall(line))
            kinds = re.findall(r"--cycle-kind\s+([\w-]+)", line)
            bad_kind = [k for k in kinds if k not in CYCLE_KINDS and not k.startswith("<")]
            if n_cycle < 1 or n_cycle != n_kind or bad_kind:
                offenders.append(
                    (
                        rel,
                        lineno,
                        f"{line.strip()[:110]}  [--cycle={n_cycle} "
                        f"--cycle-kind={n_kind} kinds={kinds or 'none'}]",
                    )
                )
        self.assertEqual(
            [],
            offenders,
            "each plan-file example must show repeated --cycle, each with its own "
            "--cycle-kind from {red-green, verify, fix}:\n" + _fmt(offenders),
        )

    def test_every_workflow_verb_invocation_carries_agent(self):
        """Every documented workflow-verb invocation carries ``--agent``."""
        offenders = []
        for rel, lineno, line in _scan(DOC_SET_BUNDLES, lambda text: True):
            spans = CODE_SPAN_RE.findall(line)
            if not any(RE_VERB_INVOCATION.search(s) for s in spans):
                continue
            if "--agent" in line:
                continue
            offenders.append((rel, lineno, line))
        self.assertEqual(
            [],
            offenders,
            "workflow-verb invocations missing --agent (required on every workflow verb, no "
            "fallback):\n" + _fmt(offenders),
        )


# ------------------------------------------------------------ the code-health skill ----

CODE_HEALTH_SKILL_MD = SKILLS_SRC / "code-health" / "SKILL.md"
#: The flags ``rust-crucible.py cr-close`` takes: ``--commit`` (required by argparse), ``--agent``
#: (required by the server: every workflow verb posts as a live registered caller) and ``--cr``
#: (names the plan being closed).
CR_CLOSE_FLAGS = ("--cr", "--commit", "--agent")
#: The store path every rust-* invocation must name, derived from the deploy constant:
#: ``~/.agents/scripts/``.
STORE_PREFIX = f"~/{deploy.TOOL_SCRIPTS_STORE_RELDIR.as_posix()}/"
#: A tool INVOCATION: a rust-* tool name followed by one of its subcommands or modes (or a flag).
#: The optional prefix group captures the path the invocation names, so a bare / relative /
#: ~/.claude path is caught.
RUST_INVOCATION_RE = re.compile(
    r"(?P<prefix>[~\w./-]*?)"
    r"(?P<tool>rust-(?:code-health|dead-scan|crate-map)\.py)"
    r"\s+(?P<verb>snapshot|query|ledger|inventory|pub-scan|deps|reconcile"
    r"|boundaries|hot-path|lift-lint|--[a-z])"
)
DEAD_SCAN_PY = REPO_ROOT / "scripts" / "rust-dead-scan.py"


def _code_health_text(test: unittest.TestCase) -> str:
    """The code-health SKILL.md, or a clean assertion FAILURE naming the gap."""
    if not CODE_HEALTH_SKILL_MD.is_file():
        test.fail(f"{CODE_HEALTH_SKILL_MD.relative_to(REPO_ROOT)} does not exist")
    return CODE_HEALTH_SKILL_MD.read_text(encoding="utf-8")


def _dead_scan_modes_from_help() -> list[str]:
    """The tool's own mode list, parsed from ``rust-dead-scan.py --help``."""
    result = subprocess.run(
        [sys.executable, str(DEAD_SCAN_PY), "--help"],
        capture_output=True, text=True, timeout=30, stdin=subprocess.DEVNULL,
    )
    if result.returncode != 0:
        raise AssertionError(f"rust-dead-scan.py --help failed: {result.stderr!r}")
    flat = " ".join(result.stdout.split())
    match = re.search(r"subset of:\s*(.+?)\s+(?:options:|-h,)", flat)
    if match is None:
        raise AssertionError(f"no 'subset of:' mode list in --help: {result.stdout!r}")
    return match.group(1).split()


def _token_re(word: str) -> re.Pattern:
    return re.compile(r"(?<![A-Za-z0-9_])" + re.escape(word) + r"(?![A-Za-z0-9_-])")


class CodeHealthSkillCommandsTest(unittest.TestCase):
    """The code-health skill's commands run as written."""

    def test_cr_close_invocation_carries_cr_commit_and_agent(self):
        lines = _code_health_text(self).splitlines()
        sites = [(i + 1, ln) for i, ln in enumerate(lines)
                 if re.search(r"rust-crucible\.py\s+cr-close\b", ln)]
        self.assertTrue(sites, "the skill shows `rust-crucible.py cr-close …`")
        missing = [
            (n, [f for f in CR_CLOSE_FLAGS if not re.search(re.escape(f) + r"\s+\S+", ln)])
            for n, ln in sites
        ]
        self.assertEqual([m for m in missing if m[1]], [],
                         f"every cr-close invocation carries {CR_CLOSE_FLAGS} with a value")

    def test_every_rust_tool_invocation_names_the_tool_scripts_store(self):
        text = _code_health_text(self)
        invocations = list(RUST_INVOCATION_RE.finditer(text))
        tools_invoked = {m.group("tool") for m in invocations}
        self.assertTrue(
            {"rust-code-health.py", "rust-dead-scan.py"} <= tools_invoked,
            f"the bundle must invoke rust-code-health.py and "
            f"rust-dead-scan.py; invoked {sorted(tools_invoked)}",
        )
        wrong = [
            f"{m.group('prefix') or '<bare>'}{m.group('tool')} {m.group('verb')}"
            for m in invocations if m.group("prefix") != STORE_PREFIX
        ]
        self.assertEqual(
            wrong, [],
            f"every rust-* invocation must name {STORE_PREFIX}<tool> "
            f"(from deploy.TOOL_SCRIPTS_STORE_RELDIR); offenders: {wrong}",
        )

    def test_dead_scan_mode_list_matches_the_tools_own_help(self):
        modes = _dead_scan_modes_from_help()
        self.assertIn("hot-path", modes, f"precondition: the tool carries hot-path; modes={modes}")
        lines = _code_health_text(self).splitlines()
        sites = [i for i, ln in enumerate(lines) if "rust-dead-scan.py" in ln]
        self.assertTrue(sites, "the bundle must show rust-dead-scan.py")
        best_missing = modes
        for i in sites:
            window = "\n".join(lines[i: i + 3])
            missing = [m for m in modes if not _token_re(m).search(window)]
            if len(missing) < len(best_missing):
                best_missing = missing
        self.assertEqual(best_missing, [],
                         f"the rust-dead-scan.py mode list must name every mode "
                         f"of the tool's --help ({modes}); missing {best_missing}")


# ------------------------------------------------------------------- sandesh forms ----

#: The verbs gated here, and the flags each form must carry.
REQUIRED_FLAGS = {
    "send": ("--from", "--project"),
    "reply": ("--from", "--project"),
    "unregister": ("--as", "--project"),
}
FORM_START_RE = re.compile(r"(?<![\w-])sandesh (send|reply|unregister)(?![\w-])")
SANDESH_FLAG_RE = re.compile(r"(?<![\w-])--[a-z][a-z-]*")
SANDESH_FENCE_RE = re.compile(r"^\s*(```|~~~)")


def _fenced_line_numbers(lines: list) -> set:
    """1-based numbers of the lines strictly inside a fenced block."""
    inside, numbers = False, set()
    for number, line in enumerate(lines, 1):
        if SANDESH_FENCE_RE.match(line):
            inside = not inside
        elif inside:
            numbers.add(number)
    return numbers


def sandesh_forms(root: Path) -> list:
    """``[(rel, lineno, verb, form_text)]`` for every ``sandesh send|reply|unregister`` FORM (see
    the module docstring) under ``root/skills-src``; whitespace inside a form is collapsed."""
    forms = []
    for path in sorted((root / "skills-src").rglob("*")):
        if not path.is_file() or "__pycache__" in path.parts:
            continue
        try:
            text = path.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            continue
        fenced = _fenced_line_numbers(text.splitlines())
        rel = path.relative_to(root).as_posix()
        for match in FORM_START_RE.finditer(text):
            lineno = text.count("\n", 0, match.start()) + 1
            rest = text[match.start():]
            if lineno in fenced:
                end = rest.find("\n")
            else:
                ends = [i for i in (rest.find("`"), rest.find("\n\n")) if i != -1]
                end = min(ends) if ends else -1
            form = " ".join((rest if end == -1 else rest[:end]).split())
            if SANDESH_FLAG_RE.search(form):
                forms.append((rel, lineno, match.group(1), form))
    return forms


def missing_required_flags(forms: list) -> list:
    """``"<rel>:<lineno>: <verb> lacks <flag>: <form>"`` for every form missing a required flag."""
    problems = []
    for rel, lineno, verb, form in forms:
        flags = set(SANDESH_FLAG_RE.findall(form))
        for flag in REQUIRED_FLAGS[verb]:
            if flag not in flags:
                problems.append(f"{rel}:{lineno}: sandesh {verb} lacks {flag}: {form[:160]}")
    return problems


def unknown_flags(forms: list, help_flags: dict) -> list:
    """``"<rel>:<lineno>: sandesh <verb> --x not in --help"`` for every flag the CLI's help for
    that verb does not list (``help_flags``: ``{verb: set of flags}``)."""
    problems = []
    for rel, lineno, verb, form in forms:
        for flag in sorted(set(SANDESH_FLAG_RE.findall(form)) - help_flags[verb]):
            problems.append(f"{rel}:{lineno}: sandesh {verb} {flag} not in `sandesh {verb} --help`")
    return problems


class SandeshFormFlagsTest(unittest.TestCase):
    """Every ``sandesh send|reply`` form names ``--from`` and ``--project``; every ``sandesh
    unregister`` names ``--as`` and ``--project``."""

    def test_every_form_carries_its_identity_and_project_flags(self):
        problems = missing_required_flags(sandesh_forms(REPO_ROOT))
        self.assertEqual(problems, [], "sandesh forms missing a required flag:\n  "
                                       + "\n  ".join(problems))


class SandeshFormHelpConformanceTest(unittest.TestCase):
    """Every flag a form uses is listed by ``sandesh <verb> --help`` (read-only ``--help`` calls;
    skipped when ``sandesh`` is not on ``PATH``)."""

    @classmethod
    def setUpClass(cls):
        binary = shutil.which("sandesh")
        if binary is None:
            raise unittest.SkipTest("the `sandesh` CLI is not on PATH — its --help cannot be read")
        cls.help_flags = {}
        for verb in REQUIRED_FLAGS:
            result = subprocess.run([binary, verb, "--help"], capture_output=True, text=True,
                                    timeout=30, stdin=subprocess.DEVNULL)
            if result.returncode != 0:
                raise AssertionError(f"`sandesh {verb} --help` exited {result.returncode}: "
                                     f"{result.stderr!r}")
            cls.help_flags[verb] = set(SANDESH_FLAG_RE.findall(result.stdout))

    def test_help_lists_the_required_flags(self):
        for verb, flags in REQUIRED_FLAGS.items():
            with self.subTest(verb=verb):
                self.assertEqual(sorted(set(flags) - self.help_flags[verb]), [],
                                 f"`sandesh {verb} --help` must list {flags}")

    def test_every_flag_a_form_uses_is_in_the_verbs_help(self):
        problems = unknown_flags(sandesh_forms(REPO_ROOT), self.help_flags)
        self.assertEqual(problems, [], "flags the CLI does not know:\n  " + "\n  ".join(problems))


# ------------------------------------------------------------ the arduino stack ----

ARDUINO_TOML = REPO_ROOT / "generator" / "stacks" / "arduino.toml"
#: The client a stack line invokes, and the verb that follows it.
ARDUINO_CLIENT_VERB = re.compile(r"(?<![\w-])arduino-crucible\.py[ \t]+([a-z][a-z0-9-]*)")
_INLINE_SPAN = re.compile(r"`([^`\n]+)`")
_FENCED_BLOCK = re.compile(r"^[ \t]*```[^\n]*\n(.*?)^[ \t]*```", re.MULTILINE | re.DOTALL)
_ONE_LINE_TOML_STRING = re.compile(r'^[A-Za-z_][\w.-]*[ \t]*=[ \t]*"([^"\n]*)"[ \t]*$', re.MULTILINE)


def _code_pieces(text: str) -> list[str]:
    """The code in ``text``: each fenced block, each inline span, and each one-line TOML string
    value (``test_command = "…"``), in that order."""
    return (_FENCED_BLOCK.findall(text) + _INLINE_SPAN.findall(text)
            + _ONE_LINE_TOML_STRING.findall(text))


def arduino_client_verbs_named(text: str) -> list[str]:
    """Each verb ``text``'s code gives ``arduino-crucible.py``, first-seen order, once each. Prose
    naming the client ("run through arduino-crucible.py and …") names no verb."""
    verbs: list[str] = []
    for piece in _code_pieces(text):
        for verb in ARDUINO_CLIENT_VERB.findall(piece):
            if verb not in verbs:
                verbs.append(verb)
    return verbs


def long_flags_named(text: str) -> list[str]:
    """Each long flag ``text`` names anywhere, first-seen order, once each."""
    flags: list[str] = []
    for flag in FLAG_RE.findall(text):
        if flag not in flags:
            flags.append(flag)
    return flags


def client_surface_findings(text: str, client_verbs, flags_of) -> list[str]:
    """Each verb ``text`` gives the client that ``client_verbs`` lacks, then each flag it names
    that no verb it names takes (``flags_of(verb)``, the verb's usage flags; ``--help`` every verb
    takes)."""
    verbs = arduino_client_verbs_named(text)
    found = [f"names the verb {verb!r}, which the client does not offer"
             for verb in verbs if verb not in client_verbs]
    taken = {"--help"}
    for verb in verbs:
        if verb in client_verbs:
            taken |= set(flags_of(verb) or ())
    found += [f"names the flag {flag!r}, which no verb it names takes"
              for flag in long_flags_named(text) if flag not in taken]
    return found


class ArduinoStackClientSurfaceTest(unittest.TestCase):
    """Each ``arduino-crucible.py`` verb and each flag ``arduino.toml`` names exists in the
    installed client's ``--help`` and the named verbs' ``<verb> --help`` usage. The client is
    resolved through ``~/.crucible/crucible-clients.json``; the test skips, naming it, when the
    manifest, its entry or the file is missing."""

    def test_every_verb_and_flag_the_stack_names_is_the_installed_clients(self):
        client, reason = installed_crucible_file("arduino")
        if client is None:
            self.skipTest(reason)
        released = _ReleasedHelp({"arduino": client})
        verbs = released.verbs("arduino")
        self.assertIn("unit", verbs, "precondition: the client's usage lists its verbs")
        text = read_text(ARDUINO_TOML)
        self.assertTrue(arduino_client_verbs_named(text), "precondition: the stack names a verb")
        self.assertEqual(
            client_surface_findings(text, verbs, lambda verb: released.flags("arduino", verb)),
            [],
            "CR-MDB-084 AC1: arduino.toml names only the installed client's verbs and flags",
        )


if __name__ == "__main__":
    unittest.main()
