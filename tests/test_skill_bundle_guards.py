"""CR-MDB-017 §S5 — the guard that would have caught it.

The register-flag drift this CR repairs (`--phase`, retired fleet-wide by
Crucible's 0.1.0 clean break with no alias) survived in `skills-src/` because
nothing in this repo asserted the flag surface of our own bundle text.  This
module is that assertion.  It is a port of the transferable families of the
inherited Bun guard (`docs/research/crucible-clients-skills-guard.test.ts`) —
per-bundle v2-endpoint truth, no unmarked v1 legacy, `tier` presence, and real
client verbs in examples — extended to `crucible-report-arduino`, which the
inherited suite never covered, and built around the family it lacked: the
flag-surface check.

Reads our own text, never a client
----------------------------------
Every assertion here is about text under `skills-src/`.  The module reads no
client source, no `~/.crucible` path, no Crucible dev checkout and no `--help`
output, and it carries no allow-list mirroring Crucible's flag surface.  That
design was rejected at the 2026-09-21 gap-analysis: shelling a sibling
checkout's client requires an allow-list of Crucible's flags maintained HERE,
which is a second source of truth for a surface Model B does not own — it rots
silently, and a stale entry is indistinguishable from a real hit.  The
flag-surface family therefore asserts POSITIVE facts about our own examples:

* every `register` example carries `--role` with a value from the case-exact
  enumeration `RED | GREEN | FIX | VERIFY | ORCHESTRATOR | report`;
* every example whose role is `RED|GREEN|FIX|VERIFY` also carries `--cycle`,
  matched on a WORD BOUNDARY so the `plan-file` flag `--cycles` can never
  satisfy it by substring accident;
* the retired register flag appears nowhere.

And the same surface on the wire (added at CR-MDB-017 V1), because not every
register example is a command line: a `POST` to the agents register route whose
payload declares no `role`, or declares a TDD role without a `cycleId`, is the
same defect in the shape the released server actually rejects.  It shipped
undetected in `crucible-register`, which owns no CLI client and therefore
matched the flag families zero times -- passing not because it was correct but
because nothing looked at it.  `HTTP_BODY_BUNDLES` names the bundles whose
register surface is a payload, and the family asserts each one CONTRIBUTES an
example, so the blind spot cannot reopen silently.

Five fixture cases (temp bundles, never a mutation of `skills-src/`) prove each
of those defects makes the checker bite, so the guard is demonstrated rather
than assumed. (CR-MDB-024 \u00a7S3, this cycle: the sixth fixture, the
API-path-exemption case, is retired along with the bundle it exempted.)

What this module deliberately does NOT assert (§S5, re-scoped 2026-09-21)
------------------------------------------------------------------------
Three families originally listed for §S5 were already gated by
`tests/test_skills_handover.py` (deleted 2026-12-19) and are CITED here instead of repeated, because
two sources for one property is exactly the drift the 2026-09-21 audit records
(each is cited by its owning test's name, which holds while the test exists):

* `ZeroWorkflowCycleIdUnderSkillsSrcTest` (tests/test_skills_handover.py, since deleted) —
  zero occurrences of the removed workflow-cycle-id environment variable across the imported bundles;
* `CrucibleSkillRoutingAndProtocolSyncTest.test_v2_touch_contract_documented_and_phantom_claim_replaced`
  (tests/test_skills_handover.py, since deleted) — the v2 touch contract;
* `RepoWideHeartbeatGrepGateTest.test_every_agents_heartbeat_hit_under_skills_src_is_the_v2_form`
  (tests/test_skills_handover.py, since deleted) — the v2 liveness/ping form.

The two agent-protocol families of the inherited suite are not ported either:
the standalone protocol skill and its shell helper are ratified out of existence
(CR-MDB-016 Option B; PRD §4.2 helper-script ban) and their ABSENCE is asserted
by `ImportedBundleExistenceAndMetadataTest` and
`RepoWideHeartbeatGrepGateTest.test_heartbeat_helper_script_zero_hits_under_skills_src`
(tests/test_skills_handover.py, since deleted).  Nothing here may
assert they exist.

CR-MDB-024 \u00a7S3 AMENDMENT (this cycle, C2 RED, 2026-09-22 VS Code ruling): the
VS Code crucible-report bundle this module's `API_PATH_BUNDLES` exemption
existed for is retired outright -- an IDE is not a stack. `API_PATH_BUNDLES`
narrows to empty and `ApiPathExemptionTest` (which asserted the exemption was
named and truthful) is deleted rather than migrated: there is no bundle left
for either to be about. The owned-bundle-set pin
(`SkillBundleScanCoverageTest`) narrows from seven to six accordingly.

Stdlib only: unittest + re + tempfile + pathlib.  No server, no socket, and no path outside this
repository -- with ONE exception, below.

CR-MDB-057 §S6/§S7 AMENDMENT (C3 RED, Crucible 0.3.0)
--------------------------------------------------------
* `crucible-register`'s register and unregister examples are the client's `register` and
  `unregister` verbs, no longer `curl` bodies, so the bundle moves out of `HTTP_BODY_BUNDLES` into
  the CLI register-flag family (`CLI_REGISTER_BUNDLES`, asserted by `RegisterFlagSurfaceTest`).
  `HTTP_BODY_BUNDLES` keeps the python and rust bundles, whose payloads live in the inline urllib
  run-and-ingest modules CR-MDB-056 retires; this CR does not pin their removal.
* `RawHttpExampleRetirementTest`: no owned bundle `curl`s the v2 API (the register, unregister
  and event examples are gone), and no owned bundle hard-codes a board host or port outside
  CR-MDB-056's urllib modules.
* `V2_ENDPOINTS_BY_BUNDLE` drops the routes whose examples §S6 removes: the register and
  unregister routes from `crucible-register`, the events route from bun and java.
* The ONE read outside this repository: the extended
  `test_client_examples_use_verbs_the_released_clients_expose` checks every flag the `crucible`
  skill and `contracts/crucible-envelope.md` name against the installed client's own `--help`
  for that verb (§S7 extends that test rather than adding a parallel gate). It reaches the
  clients only through `~/.crucible/crucible-clients.json` and runs only `<verb> --help`; it
  skips, naming that manifest, when a client is absent.  `CLIENT_VERBS` grows by the five verbs
  0.3.0 added and is checked against the installed clients' own verb lists there too.

CR-MDB-056 §S2/§S5 AMENDMENT (C1 RED) — the hand-run-and-ingest path is removed
---------------------------------------------------------------------------------
* `HTTP_BODY_BUNDLES` is EMPTY: the python and rust bundles' register payloads lived in the
  inline urllib modules §S2 removes, so no bundle carries a register body any more, and
  `RegisterBodySurfaceTest` asserts exactly that (the body checker stays, proven on fixtures).
* `RawHttpExampleRetirementTest`: the urllib-block exemption of the board-address gate is gone;
  a host or port in any fenced block of an owned bundle is a finding.
* `HandRunPathRetirementTest`: `crucible-report-python` carries no §B, no urllib helper module
  and no pointer to either; `crucible-report-rust` no "Manual Patterns" module and no pointer to
  it; no report bundle has a sentence calling a direct `curl`/`fetch`/urllib call the fallback;
  the "API Endpoint Reference" tables stay, each carrying its bundle's measured routes, so
  `V2_ENDPOINTS_BY_BUNDLE` and the bundle-floor test hold on the tables alone.
* `AutoIngestRecoveryOnlyTest`: under `skills-src/` (the memory templates excepted, CR-MDB-060)
  `auto-ingest` appears only as recovery — re-ingesting a report a client run produced when its
  ingest failed; never after a run made outside the client, never in a per-role row; the
  `crucible` skill and each report bundle state that use.
* `ClientInternalsInPlainWordsTest`: a sentence describing what a client runs says so in plain
  words, never with the command in a code span.
"""

import concurrent.futures
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from tests._helpers import (
    carries_retired_register_flag as _carries_retired_register_flag,
)
from tests._helpers import installed_crucible_file
from tests._helpers import read_text_lenient as _read
from tests._helpers import (
    rel_to_repo as _rel,
)
from tests._helpers import (
    units as _units,
)

REPO_ROOT = Path(__file__).resolve().parents[1]
SKILLS_SRC = REPO_ROOT / "skills-src"

# ------------------------------------------------------------- bundle sets ---

# The lifecycle bundle; it documents the agents API but ships no per-stack tier
# vocabulary, so it is out of the `tier` family below.  Its register surface is
# an HTTP BODY, not a CLI invocation, so it is named in HTTP_BODY_BUNDLES below
# and asserted about there -- CR-MDB-017 V1 found it sitting in no category at
# all, passing every family by incidental zero-match while shipping a payload
# the released server rejects.
REGISTER_BUNDLE = "crucible-register"

# Bundles that ship a CLI client and therefore MUST contribute a register
# example; an accidental deletion must not turn the flag families green.
CLIENT_BUNDLES = (
    "crucible-report-arduino",
    "crucible-report-bun",
    "crucible-report-java",
    "crucible-report-python",
    "crucible-report-rust",
)

# Bundles whose register surface is an HTTP BODY posted to the agents API --
# the wire-key equivalent of the CLI flag families.  Named so the body family
# below can assert they CONTRIBUTE one, never pass by matching nothing.
# CR-MDB-057 §S6: `crucible-register` left this set -- its register and
# unregister examples are client verbs now (see CLI_REGISTER_BUNDLES).
# CR-MDB-056 §S2: EMPTY -- the python and rust bundles carried their payloads in
# the inline urllib modules this CR removes, so no bundle posts a register body;
# `RegisterBodySurfaceTest` asserts the set is empty AND that no bundle under
# skills-src/ contributes a body example.
HTTP_BODY_BUNDLES = ()

# CR-MDB-057 §S6: the bundles whose register examples are CLI invocations and
# are checked as CLI flags by RegisterFlagSurfaceTest -- the five CLI-owning
# bundles plus the lifecycle bundle, whose examples are the client's `register`
# and `unregister` verbs.  Each MUST contribute a register example.
CLI_REGISTER_BUNDLES = (REGISTER_BUNDLE,) + CLIENT_BUNDLES

# Bundles that talk to Crucible over the v2 HTTP API and own NO CLI client.
# EMPTY as of CR-MDB-024 \u00a7S3 (this cycle, C2 RED, 2026-09-22 VS Code ruling):
# the sole exemption, the VS Code crucible-report bundle, is retired outright rather
# than migrated -- an IDE is not a stack, so there is no CLI-client-less
# report bundle left to exempt. Left as an empty tuple (not deleted) so the
# `_is_exempt`/`named` call sites below stay syntactically valid without a
# structural rewrite.
API_PATH_BUNDLES = ()

# The five per-stack report bundles carry the tier vocabulary.
REPORT_BUNDLE_PREFIX = "crucible-report-"

# ------------------------------------------------- the register-flag surface ---

# The retired register flag, its CR-MDB-023 `rust-code-health.py snapshot
# --phase` exemption and the check itself live in tests/_helpers.py.

# CR-MDB-023 detector lines: the retired register flag, the exempt snapshot
# flag, and both on one line (which must still bite).
FIXTURE_LINE_SNAPSHOT_PHASE = (
    "python3 ~/.agents/scripts/rust-code-health.py snapshot --phase post --slice CR-X"
)
FIXTURE_LINE_SNAPSHOT_AND_RETIRED = (
    FIXTURE_LINE_SNAPSHOT_PHASE
    + " && python3 clients/" "rust-crucible.py register --agent X --phase RED"
)

# Case-exact: five uppercase, `report` lowercase.
ROLE_ENUM = ("RED", "GREEN", "FIX", "VERIFY", "ORCHESTRATOR", "report")

# The roles the SERVER refuses (409) when they register without a cycle binding.
TDD_ROLES = ("RED", "GREEN", "FIX", "VERIFY")

REGISTER_EXAMPLE_RE = re.compile(r"[\w./~$-]*-crucible\.py[`'\"]?\s+register\b")
ROLE_FLAG_RE = re.compile(r"--role[=\s]+([A-Za-z-]+)")
# Word-bounded on BOTH sides: `--cycles` (the plan-file flag) must not satisfy
# the binding gate, and neither must `--cycle-kind` (the plan-file pair flag),
# which a bare `\b` accepted because `-` is already a non-word character.
CYCLE_FLAG_RE = re.compile(r"--cycle(?![\w-])")

# Finding codes returned by `_register_flag_findings`.
FINDING_RETIRED_FLAG = "retired-flag"
FINDING_MISSING_ROLE = "missing-role"
FINDING_ROLE_OUT_OF_ENUM = "role-out-of-enum"
FINDING_MISSING_CYCLE = "missing-cycle"

# ------------------------------------------- the register BODY surface ---
#
# Not every register example is a command line.  `crucible-register` and the
# python/rust bundles' fallback snippets post the payload directly, and the
# wire keys `role` / `cycleId` are the exact equivalents of `--role` /
# `--cycle`.  CR-MDB-017 V1: the CLI families above matched none of them, so
# a body carrying NEITHER key -- which the released server rejects -- shipped
# green.  This family closes that blind spot.
REGISTER_API_PATH = "/api/v2/agents/register"

# A body example is a register-path occurrence INSIDE a fenced code block whose
# window carries a quoted `agentId` key -- i.e. an actual payload.  A row in an
# endpoint-reference table names the same route in markdown prose, outside any
# fence, and is correctly not an example.  The window reaches BOTH ways within
# its block: a payload is as often assembled into a variable above the POST as
# written inline below it.
BODY_AGENT_KEY_RE = re.compile(r"[\"']agentId[\"']\s*:")
BODY_ROLE_KEY_RE = re.compile(r"[\"']role[\"']\s*:")
BODY_CYCLE_KEY_RE = re.compile(r"[\"']cycleId[\"']\s*:")
# A TDD role stated as a literal value; a variable or placeholder is not one.
BODY_TDD_ROLE_RE = re.compile(
    r"[\"']role[\"']\s*:\s*[\"'](" + "|".join(TDD_ROLES) + r")[\"']"
)
BODY_WINDOW_LINES = 12
FENCE_RE = re.compile(r"^[ \t]*```")

FINDING_BODY_MISSING_ROLE = "body-missing-role"
FINDING_BODY_MISSING_CYCLE = "body-missing-cycle"

# ------------------------------------------------------ endpoints and verbs ---

# Per-bundle v2 truth ("S5): each owned bundle's OWN measured endpoint floor,
# not a fleet minimum.  The old two-route constant let the five richer bundles
# silently drop the agents/events/projects routes they document and still pass;
# arduino's entry is its true two.  Measured from each SKILL.md 2026-09-21.
# `crucible-register` additionally documents the agents touch route; it is
# omitted here only because `CrucibleSkillRoutingAndProtocolSyncTest`
# (tests/test_skills_handover.py, since deleted) owned that family
# and this module may not re-assert it.
# CR-MDB-057 §S6/§S7: the routes whose only examples §S6 removes are dropped --
# `crucible-register`'s register and unregister routes (its examples are client
# verbs now) and the events route of bun and java (their event `curl` examples
# are gone; no client verb lists or deletes events).  A bundle may still
# document them in its endpoint table; the floor no longer demands it.
V2_ENDPOINTS_BY_BUNDLE = {
    "crucible-register": (
        "/api/v2/runs",
        "/api/v2/runs/parsed",
        "/api/v2/runs/compile",
        "/api/v2/agents",
        "/api/v2/events",
        "/api/v2/projects",
    ),
    "crucible-report-arduino": (
        "/api/v2/runs/parsed",
        "/api/v2/runs/compile",
    ),
    "crucible-report-bun": (
        "/api/v2/runs",
        "/api/v2/runs/parsed",
        "/api/v2/runs/compile",
        "/api/v2/agents",
        "/api/v2/agents/register",
        "/api/v2/agents/unregister",
        "/api/v2/projects",
    ),
    "crucible-report-java": (
        "/api/v2/runs",
        "/api/v2/runs/parsed",
        "/api/v2/runs/compile",
        "/api/v2/agents",
        "/api/v2/agents/register",
        "/api/v2/agents/unregister",
        "/api/v2/projects",
    ),
    "crucible-report-python": (
        "/api/v2/runs",
        "/api/v2/runs/parsed",
        "/api/v2/runs/compile",
        "/api/v2/agents/register",
        "/api/v2/agents/unregister",
        "/api/v2/projects",
    ),
    "crucible-report-rust": (
        "/api/v2/runs",
        "/api/v2/runs/parsed",
        "/api/v2/runs/compile",
        "/api/v2/agents",
        "/api/v2/agents/register",
        "/api/v2/agents/unregister",
        "/api/v2/events",
        "/api/v2/projects",
    ),
}

# The two routes every owned bundle posts to, whatever else it documents --
# the floor of the floors, asserted so a per-bundle entry cannot be emptied.
V2_ENDPOINTS_UNIVERSAL = ("/api/v2/runs/parsed", "/api/v2/runs/compile")

# The v1 ingest route. Present only inside an explicit retired/legacy note.
V1_ENDPOINT = "/api/ingest"
LEGACY_MARKER_RE = re.compile(r"legacy|shim|retired|v1\b", re.IGNORECASE)
LEGACY_LOOKBACK_LINES = 15

TIER_RE = re.compile(r"\btier\b", re.IGNORECASE)

# Verbs the released client fleet exposes, completed 2026-09-21 as the UNION of
# the five installed clients' own subparser lists (44 verbs: the shared
# lifecycle/tier/plan set plus rust's clippy/workspace verbs and java's docker
# ones), grown to 49 at CR-MDB-057 §S5 by the five verbs Crucible 0.3.0
# added on all five clients (`cycle-skip`, `gate-respond`, `history`,
# `landings`, `project-meta`).  The extended verbs test checks it against the
# installed clients' own verb lists when they are present.  It is a vocabulary
# of OUR OWN text's subcommands, not a mirror of Crucible's FLAG surface; the
# one installed-client read is that test's `--help` check (CR-MDB-057 §S7).
# The previous 17-entry list was hand-picked from this CR's prose and missed
# `cr-plan`, which skills-src/memory-templates/rust-orchestration.md's CR-typing
# bullet uses.
# MIGRATED at CR-MDB-108 §S9 (§S5): 49 -> 54, the union of the installed 0.5.0 clients'
# lists, which add `lint`, `project-create`, `release-notes`, `run` and `runs` on all five.
# MIGRATED at CR-MDB-139: 54 -> 57, the union of the installed Crucible 1.0.0 clients'
# lists, which drop `queue-file` and add `release-gate`, `release-remove`,
# `release-start` and `scope`.
# `gate-report` is listed because it EXISTS; naming it as the gate verb is a
# separate prohibition, owned by tests/test_client_verb_sweep.py.
CLIENT_VERBS = (
    "abort",
    "auto-ingest",
    "bdd",
    "check",
    "checkpoint",
    "clippy",
    "compile",
    "cr-close",
    "cr-depends",
    "cr-plan",
    "cr-supersede",
    "cr-void",
    "cycle-activate",
    "cycle-add",
    "cycle-done",
    "cycle-skip",
    "docker-down",
    "docker-e2e-gate",
    "docker-up",
    "e2e",
    "gate-report",
    "gate-respond",
    "gate-run",
    "history",
    "integration",
    "landings",
    "lint",
    "milestone",
    "module",
    "next",
    "plan-backfill",
    "plan-file",
    "plans",
    "pre-merge-gate",
    "project-create",
    "project-meta",
    "queue",
    "register",
    "regression",
    "regression-ingest",
    "release-gate",
    "release-notes",
    "release-propose",
    "release-remove",
    "release-start",
    "run",
    "runs",
    "scope",
    "smoke-test",
    "status",
    "stop",
    "test",
    "unit",
    "unregister",
    "wave-sequence",
    "workspace-clippy",
    "workspace-regression",
)
# NO LINE ANCHOR.  The anchored form reached only the 32 invocations that begin
# their line, so 12 of the 44 under skills-src/ were never scanned at all --
# ordered-list items (`1. \`mvn-crucible.py regression\``), mid-sentence prose
# citations, and inline backticked references.  An invocation in prose teaches
# a verb exactly as loudly as one in a fenced block.
CLIENT_INVOCATION_RE = re.compile(
    r"[\w./~$-]*-crucible\.py[ \t]+([a-z][a-z0-9-]*)"
)

# ----------------------------------------------------------- fixture inputs ---

# Genuine register examples, each carrying exactly one defect. The first is the
# historic pre-CR-MDB-017 form the bundles actually shipped.
FIXTURE_LINE_RETIRED_FLAG = (
    "python3 clients/" "arduino-crucible.py register --agent AGENT_ID --phase RED"
)
FIXTURE_LINE_NO_ROLE = (
    "python3 clients/" "bun-crucible.py register --agent AGENT_ID --cycle 60"
)
FIXTURE_LINE_BAD_ROLE = (
    "python3 clients/" "mvn-crucible.py register --agent AGENT_ID --role red --cycle 60"
)
FIXTURE_LINE_NO_CYCLE = (
    "python3 clients/" "python-crucible.py register --agent AGENT_ID --role GREEN"
)
FIXTURE_LINE_CLEAN = (
    "python3 clients/" "rust-crucible.py register --agent AGENT_ID --role VERIFY --cycle 60"
)

# Register BODY fixtures -- the wire-key equivalents of the four above. The
# first is the exact shape `crucible-register` shipped until CR-MDB-017 V1:
# a payload the released server rejects, which every CLI family passed over.
FIXTURE_BODY_NO_ROLE = """curl -s -X POST http://localhost:3849/api/v2/agents/register \\
  -d '{"agentId":"AGENT_ID","projectKey":"KEY","status":"online"}'"""
FIXTURE_BODY_TDD_NO_CYCLE = """curl -s -X POST http://localhost:3849/api/v2/agents/register \\
  -d '{"agentId":"AGENT_ID","projectKey":"KEY","role":"RED","status":"online"}'"""
FIXTURE_BODY_CLEAN = """curl -s -X POST http://localhost:3849/api/v2/agents/register \\
  -d '{"agentId":"AGENT_ID","projectKey":"KEY","role":"RED","cycleId":"60","status":"online"}'"""
# An unbound registration is LEGAL for the two non-TDD roles, so the body
# family must not report it -- otherwise it would forbid what the server allows.
FIXTURE_BODY_CLEAN_UNBOUND = """curl -s -X POST http://localhost:3849/api/v2/agents/register \\
  -d '{"agentId":"AGENT_ID","projectKey":"KEY","role":"ORCHESTRATOR","status":"online"}'"""
# An endpoint-reference table row names the path but carries no payload; it is
# not an example and must not be reported.
FIXTURE_BODY_TABLE_ROW = (
    "| `/api/v2/agents/register` | POST | Register/touch agent (upsert) |"
)

FIXTURE_BUNDLE_NAME = "crucible-report-fixture"
FIXTURE_BODY = """# Fixture bundle

## Register

```bash
{line}
```
"""


# ---------------------------------------------------------------- helpers ----


def _iter_files(root):
    root = Path(root)
    if root.is_file():
        return [root]
    return sorted(p for p in root.rglob("*") if p.is_file())


def _is_exempt(path, root):
    """True when `path` lives inside an API-path (no-CLI-client) bundle."""
    rel = f"/{_rel(path, root)}"
    return any(f"/{bundle}/" in rel for bundle in API_PATH_BUNDLES)


def _owned_bundle_names(root):
    """MEASURE the owned bundle set from `root` rather than hard-coding it.

    A bundle is a directory carrying a SKILL.md and named `crucible-register` or
    `crucible-report-<stack>`.  Returns a sorted tuple.
    """
    root = Path(root)
    if not root.is_dir():
        return ()
    found = []
    for child in sorted(root.iterdir()):
        if not child.is_dir() or not (child / "SKILL.md").is_file():
            continue
        if child.name == REGISTER_BUNDLE or child.name.startswith(REPORT_BUNDLE_PREFIX):
            found.append(child.name)
    return tuple(found)


def _register_examples(root, include_exempt=False):
    """Every register example under `root` as (relpath, lineno, line).

    A register example is a LINE invoking a per-stack client with the `register`
    subcommand.  Prose that merely mentions the word "register" near a client
    name is not an example and carries no flag obligation.
    """
    found = []
    for path in _iter_files(root):
        if not include_exempt and _is_exempt(path, root):
            continue
        for lineno, line in enumerate(_read(path).splitlines(), 1):
            if REGISTER_EXAMPLE_RE.search(line):
                found.append((_rel(path, root), lineno, line.strip()))
    return found


def _register_flag_findings(root):
    """THE CHECKER. Every register-flag defect under `root`, as (code, detail).

    Four defect codes, one per §S5 acceptance criterion: the retired flag
    anywhere in the scanned text, a register example without `--role`, one whose
    role is outside the case-exact enumeration, and a TDD-role example without a
    word-boundary cycle binding.
    """
    findings = []
    for path in _iter_files(root):
        rel = _rel(path, root)
        for lineno, line in enumerate(_read(path).splitlines(), 1):
            if _carries_retired_register_flag(line):
                findings.append(
                    (FINDING_RETIRED_FLAG, f"{rel}:{lineno}: {line.strip()}")
                )
    for rel, lineno, line in _register_examples(root):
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
    findings.extend(_register_body_findings(root))
    return findings


def _fenced_block_spans(lines):
    """[(start, end)] half-open line-index spans of every fenced code block."""
    spans = []
    start = None
    for index, line in enumerate(lines):
        if not FENCE_RE.match(line):
            continue
        if start is None:
            start = index + 1
        else:
            spans.append((start, index))
            start = None
    if start is not None:  # unterminated fence: treat the tail as the block
        spans.append((start, len(lines)))
    return spans


def _register_body_examples(root, include_exempt=False):
    """Every register BODY example under `root` as (relpath, lineno, window).

    Scoped to fenced code blocks: a register route named in a markdown table or
    a sentence is documentation, not an executable example, and carries no
    payload obligation.  Inside a block the window spans both directions so a
    payload built into a variable above the POST is seen.
    """
    found = []
    for path in _iter_files(root):
        if not include_exempt and _is_exempt(path, root):
            continue
        lines = _read(path).splitlines()
        spans = _fenced_block_spans(lines)
        for index, line in enumerate(lines):
            if REGISTER_API_PATH not in line:
                continue
            block = next(
                ((s, e) for s, e in spans if s <= index < e), None
            )
            if block is None:
                continue
            start = max(block[0], index - BODY_WINDOW_LINES)
            end = min(block[1], index + BODY_WINDOW_LINES)
            window = "\n".join(lines[start:end])
            if BODY_AGENT_KEY_RE.search(window):
                found.append((_rel(path, root), index + 1, window))
    return found


def _register_body_findings(root):
    """Register-BODY defects under `root`, as (code, detail).

    The wire-key half of the checker: `role` is the equivalent of `--role` and
    `cycleId` of `--cycle`, and the server rejects a body missing either one
    for a TDD role exactly as it rejects the command line.
    """
    findings = []
    for rel, lineno, window in _register_body_examples(root):
        first = next(
            (
                line.strip()
                for line in window.splitlines()
                if REGISTER_API_PATH in line
            ),
            window.splitlines()[0].strip(),
        )
        if not BODY_ROLE_KEY_RE.search(window):
            findings.append(
                (FINDING_BODY_MISSING_ROLE, f"{rel}:{lineno}: {first}")
            )
            continue
        match = BODY_TDD_ROLE_RE.search(window)
        if match and not BODY_CYCLE_KEY_RE.search(window):
            findings.append(
                (
                    FINDING_BODY_MISSING_CYCLE,
                    f"{rel}:{lineno}: role {match.group(1)} — {first}",
                )
            )
    return findings


def _documents_endpoint(text, endpoint):
    """True when `text` names `endpoint` as a route in its own right.

    Matched with a trailing path-boundary so `/api/v2/agents` is not satisfied
    by `/api/v2/agents/register` -- without it every shorter route in the
    per-bundle map would pass on a longer one's prefix.
    """
    return re.search(re.escape(endpoint) + r"(?![\w/-])", text) is not None


def _codes(findings):
    return sorted({code for code, _ in findings})


def _write_fixture_bundle(tmpdir, register_line):
    """Build a throwaway bundle carrying `register_line`; return its root.

    Negative cases are proven against a temp fixture, never by mutating
    `skills-src/`.
    """
    root = Path(tmpdir) / "skills-src"
    bundle = root / FIXTURE_BUNDLE_NAME
    bundle.mkdir(parents=True)
    (bundle / "SKILL.md").write_text(
        FIXTURE_BODY.format(line=register_line), encoding="utf-8"
    )
    return root


def _unmarked_v1_hits(text):
    """Lines naming the v1 ingest route with no retired/legacy note above them."""
    lines = text.splitlines()
    hits = []
    for index, line in enumerate(lines):
        if V1_ENDPOINT not in line:
            continue
        window = "\n".join(lines[max(0, index - LEGACY_LOOKBACK_LINES): index + 1])
        if not LEGACY_MARKER_RE.search(window):
            hits.append((index + 1, line.strip()))
    return hits


def _client_verbs(text):
    """(lineno, verb) for every command-line client invocation in `text`."""
    out = []
    for match in CLIENT_INVOCATION_RE.finditer(text):
        lineno = text.count("\n", 0, match.start()) + 1
        out.append((lineno, match.group(1)))
    return out


def _owned_bundle_paths():
    return [SKILLS_SRC / name for name in _owned_bundle_names(SKILLS_SRC)]


# ------------------------------------- CR-MDB-057 §S6: raw HTTP examples ---

# A `curl` to the v2 API -- the register, unregister and event examples §S6
# replaces with client verbs or removes.
CURL_V2_RE = re.compile(r"\bcurl\b.*?/api/v2/")
# A fixed board address: a host with a port, or the production board's port.
# CR-MDB-056 §S5: no fenced block is exempt any more -- the urllib
# run-and-ingest modules the exemption existed for are removed.
HOST_PORT_RE = re.compile(r"\blocalhost:\d+|\b127\.0\.0\.1:\d+|:3849\b")


def _curl_v2_hits(text):
    """(lineno, line) for every line of `text` that `curl`s the v2 API."""
    return [
        (n, line.strip())
        for n, line in enumerate(text.splitlines(), 1)
        if CURL_V2_RE.search(line)
    ]


def _fixed_address_hits(text):
    """(lineno, line) for every line of `text` naming a board host or port,
    fenced or not (CR-MDB-056 §S5: no urllib-block exemption)."""
    return [
        (n, line.strip())
        for n, line in enumerate(text.splitlines(), 1)
        if HOST_PORT_RE.search(line)
    ]


# ---------------------------- CR-MDB-057 §S7: flags the released clients take ---

# The surfaces whose flags must exist in the installed client's `--help` for
# the verb they are given to (CR-MDB-057 AC: "every flag the skill and the
# contract name").
FLAG_SURFACES = ("skills-src/crucible/SKILL.md", "contracts/crucible-envelope.md")
# The manifest's client keys; a client file is `<key>-crucible.py`.
CLIENT_KEYS = ("arduino", "bun", "mvn", "python", "rust")
FLAG_RE = re.compile(r"(?<![\w-])--[a-z][a-z0-9-]*")
CODE_SPAN_RE = re.compile(r"`([^`]+)`")
HELP_TIMEOUT_S = 60
#: CR-MDB-052 §S1 item 7: the `--help` reads run this many at a time.
HELP_WORKERS = 8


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
    """The installed clients' own `--help`, read once per (client, verb).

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
        """The verbs client `key` lists in its top-level usage."""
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
        """The flags `verb --help` of client `key` declares in its usage block,
        or None when the client has no such verb."""
        if (key, verb) not in self._flags:
            self._flags[(key, verb)] = self._read_flags(key, verb)
        return self._flags[(key, verb)]

    def prefetch(self, pairs):
        """CR-MDB-052 §S1 item 7: read the usage of every ``(client, verb)`` in ``pairs`` into
        the per-verb cache :meth:`flags` reads, on worker threads (each spawn is a whole
        interpreter start). Every client's verb list is read first, so no two threads fill
        one entry; a pair already read is not read again."""
        for key in sorted({key for key, _verb in pairs}):
            self.verbs(key)
        todo = sorted(pair for pair in set(pairs) if pair not in self._flags)
        with concurrent.futures.ThreadPoolExecutor(max_workers=HELP_WORKERS) as pool:
            read = pool.map(lambda pair: self._read_flags(*pair), todo)
            for pair, flags in zip(todo, read, strict=True):
                self._flags[pair] = flags


def _flag_spans(text):
    """(span, client keys) for every candidate verb invocation in `text`.

    A candidate is a code span, or a whole unit carrying no code span (a fenced
    line; an indented fenced line opening with a flag continues the line
    before it).  It is checked against the clients its own leading client file
    names, else the clients its unit names (a per-stack table row), else all
    five -- a stack-neutral example must hold on every client.
    """
    out = []
    for unit in _units(text):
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
    """Every flag `text` gives a client verb that the installed client's
    `--help` for that verb does not declare, as 'rel: client verb --flag: span'."""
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
        # CR-MDB-052 §S1 item 7: a span giving its verb no flag can hold no finding, so its
        # usage is never read.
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


# ------------------------------------------------------------------ tests ----

class SkillBundleScanCoverageTest(unittest.TestCase):
    """The owned bundle set is MEASURED from `skills-src/`, and every member of
    it is genuinely reached by the scan."""

    def test_owned_bundle_set_is_measured_and_matches_the_named_sets(self):
        measured = _owned_bundle_names(SKILLS_SRC)
        named = tuple(sorted((REGISTER_BUNDLE,) + CLIENT_BUNDLES + API_PATH_BUNDLES))
        self.assertEqual(
            sorted(measured),
            list(named),
            "the owned bundle set measured from skills-src/ must be the six of "
            f"CR-MDB-024 §S3 (CR-MDB-016 §S1's original seven, less the retired "
            f"VS Code bundle); measured {list(measured)} against named {list(named)}. "
            "If they disagree, a bundle was added or removed without updating this "
            "guard, and the flag families would silently stop covering it.",
        )
        self.assertIn(
            "crucible-report-arduino",
            measured,
            "arduino must be covered — the inherited Bun guard never reached it, "
            "which is half of §S5's reason to exist.",
        )

    def test_every_owned_bundle_is_actually_read_by_the_scan(self):
        scanned = {
            rel.split("/", 1)[0]
            for rel in (
                _rel(path, SKILLS_SRC) for path in _iter_files(SKILLS_SRC)
            )
        }
        missing = [b for b in _owned_bundle_names(SKILLS_SRC) if b not in scanned]
        self.assertEqual(
            missing,
            [],
            "these owned bundles are named but never reached by the file scan, so "
            f"every family below would pass them vacuously: {missing}",
        )

    def test_scan_root_is_inside_the_repository(self):
        self.assertTrue(
            SKILLS_SRC.is_dir(),
            f"{_rel(SKILLS_SRC)} must exist — the guard asserts about our own text "
            "only, and has no fallback outside this repository.",
        )


class RegisterFlagSurfaceTest(unittest.TestCase):
    """§S5's reason to exist — the register flag surface of our own examples."""

    def setUp(self):
        self.examples = _register_examples(SKILLS_SRC)
        self.findings = _register_flag_findings(SKILLS_SRC)

    def test_register_examples_exist_so_the_flag_families_are_not_vacuous(self):
        self.assertNotEqual(
            self.examples,
            [],
            "no register example found under skills-src/ — every flag family below "
            "would pass vacuously; check REGISTER_EXAMPLE_RE against the bundles.",
        )
        contributors = {rel.split("/", 1)[0] for rel, _, _ in self.examples}
        missing = sorted(b for b in CLI_REGISTER_BUNDLES if b not in contributors)
        self.assertEqual(
            missing,
            [],
            "every CLI-register bundle must contribute at least one register example; "
            f"these contribute none, so a deletion could turn the gate green: {missing}",
        )

    def test_crucible_register_shows_register_and_unregister_as_client_verbs(self):
        """CR-MDB-057 §S6: the lifecycle bundle's register and unregister
        examples are the client's verbs, so it is checked as CLI flags."""
        self.assertIn(REGISTER_BUNDLE, CLI_REGISTER_BUNDLES)
        text = _read(SKILLS_SRC / REGISTER_BUNDLE / "SKILL.md")
        verbs = sorted({verb for _, verb in _client_verbs(text)} & {"register", "unregister"})
        self.assertEqual(
            verbs,
            ["register", "unregister"],
            f"{REGISTER_BUNDLE} must show `<stack>-crucible.py register` and "
            "`<stack>-crucible.py unregister` invocations, not `curl` bodies "
            f"(CR-MDB-057 §S6); it shows client verbs {verbs}",
        )
        unregister = [
            line for line in text.splitlines()
            if re.search(r"-crucible\.py[`'\"]?\s+unregister\b", line)
        ]
        self.assertTrue(
            all(re.search(r"--agent(?![\w-])", line) for line in unregister),
            f"every unregister example names its --agent: {unregister}",
        )

    def test_retired_register_flag_appears_nowhere_under_skills_src(self):
        hits = [detail for code, detail in self.findings if code == FINDING_RETIRED_FLAG]
        self.assertEqual(
            hits,
            [],
            "the register flag Crucible retired in 0.1.0 (no alias) still occurs "
            "under skills-src/; every occurrence teaches a command that cannot "
            "parse. Work list:\n  " + "\n  ".join(hits),
        )

    def test_every_register_example_carries_a_case_exact_role(self):
        hits = [
            detail
            for code, detail in self.findings
            if code in (FINDING_MISSING_ROLE, FINDING_ROLE_OUT_OF_ENUM)
        ]
        self.assertEqual(
            hits,
            [],
            "every register example under skills-src/ must carry `--role` with a "
            f"value from the case-exact set {{{', '.join(ROLE_ENUM)}}}; a missing or "
            "out-of-enumeration role is refused 400 by the server. Offenders:\n  "
            + "\n  ".join(hits),
        )

    def test_tdd_role_register_examples_carry_a_cycle_binding(self):
        hits = [detail for code, detail in self.findings if code == FINDING_MISSING_CYCLE]
        self.assertEqual(
            hits,
            [],
            "every register example whose role is one of "
            f"{{{', '.join(TDD_ROLES)}}} must also bind a cycle; the server refuses "
            "an unbound TDD registration 409. Offenders:\n  " + "\n  ".join(hits),
        )

    def test_cycle_matcher_is_word_bounded(self):
        self.assertIsNone(
            CYCLE_FLAG_RE.search("--cycles"),
            "the cycle matcher must not match the plan-file flag '--cycles' — a "
            "substring match would make the binding gate a false green.",
        )
        self.assertIsNotNone(
            CYCLE_FLAG_RE.search(FIXTURE_LINE_CLEAN),
            "the cycle matcher must match a real binding: " + FIXTURE_LINE_CLEAN,
        )


class RegisterFlagFixtureTest(unittest.TestCase):
    """Each §S5 defect is PROVEN to bite against a temp fixture, so the guard is
    demonstrated rather than assumed."""

    def test_fixture_register_example_with_retired_phase_flag_is_reported(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = _write_fixture_bundle(tmp, FIXTURE_LINE_RETIRED_FLAG)
            findings = _register_flag_findings(root)
        self.assertIn(
            FINDING_RETIRED_FLAG,
            _codes(findings),
            "a register example carrying the retired flag must be reported; the "
            f"checker returned {_codes(findings)} for: {FIXTURE_LINE_RETIRED_FLAG}",
        )

    def test_fixture_rust_code_health_snapshot_phase_is_exempt_from_retired_flag(self):
        # CR-MDB-023: the exemption spares ONLY `rust-code-health.py snapshot
        # --phase`; the retired register flag bites alone and alongside it.
        cases = (
            (FIXTURE_LINE_RETIRED_FLAG, True),
            (FIXTURE_LINE_SNAPSHOT_PHASE, False),
            (FIXTURE_LINE_SNAPSHOT_AND_RETIRED, True),
        )
        for line, bites in cases:
            with self.subTest(line=line):
                with tempfile.TemporaryDirectory() as tmp:
                    root = _write_fixture_bundle(tmp, line)
                    findings = _register_flag_findings(root)
                self.assertEqual(
                    FINDING_RETIRED_FLAG in _codes(findings),
                    bites,
                    f"retired-flag finding expected={bites}; checker returned "
                    f"{_codes(findings)} for: {line}",
                )

    def test_fixture_register_example_missing_role_is_reported(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = _write_fixture_bundle(tmp, FIXTURE_LINE_NO_ROLE)
            findings = _register_flag_findings(root)
        self.assertIn(
            FINDING_MISSING_ROLE,
            _codes(findings),
            "a register example with no role flag must be reported; the checker "
            f"returned {_codes(findings)} for: {FIXTURE_LINE_NO_ROLE}",
        )

    def test_fixture_register_example_with_out_of_enum_role_is_reported(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = _write_fixture_bundle(tmp, FIXTURE_LINE_BAD_ROLE)
            findings = _register_flag_findings(root)
        self.assertIn(
            FINDING_ROLE_OUT_OF_ENUM,
            _codes(findings),
            "the role enumeration is CASE-EXACT, so a lowercase role must be "
            f"reported; the checker returned {_codes(findings)} for: "
            f"{FIXTURE_LINE_BAD_ROLE}",
        )

    def test_fixture_tdd_role_register_example_missing_cycle_is_reported(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = _write_fixture_bundle(tmp, FIXTURE_LINE_NO_CYCLE)
            findings = _register_flag_findings(root)
        self.assertIn(
            FINDING_MISSING_CYCLE,
            _codes(findings),
            "a TDD-role register example with no cycle binding must be reported "
            f"(the server 409s it); the checker returned {_codes(findings)} for: "
            f"{FIXTURE_LINE_NO_CYCLE}",
        )

    def test_fixture_clean_register_example_is_reported_by_nothing(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = _write_fixture_bundle(tmp, FIXTURE_LINE_CLEAN)
            findings = _register_flag_findings(root)
        self.assertEqual(
            findings,
            [],
            "a correct register example must produce no finding at all, or the four "
            f"negative cases above prove nothing: {findings}",
        )

    # CR-MDB-024 \u00a7S3 (this cycle, C2 RED, 2026-09-22 VS Code ruling):
    # test_exempt_bundle_fixture_is_excluded_from_the_register_families is
    # DELETED, not migrated -- API_PATH_BUNDLES is now empty (the bundle it
    # exempted is retired outright), so there is no exempt-bundle fixture
    # case left to construct or prove excluded.


class RegisterBodySurfaceTest(unittest.TestCase):
    """The HTTP-BODY half of the register surface (CR-MDB-017 V1).

    `crucible-register` sat in no category at all: it owns no CLI client, so
    every CLI family matched nothing in it and it passed by incidental
    zero-match -- while shipping a `POST /api/v2/agents/register` body with
    neither `role` nor `cycleId`, which the released server rejects.  That is
    the exact failure mode the register-flag families exist to forbid, so the
    wire keys are gated with the same force as the flags.
    """

    def setUp(self):
        self.examples = _register_body_examples(SKILLS_SRC)
        self.findings = _register_body_findings(SKILLS_SRC)

    def test_no_bundle_carries_a_register_body_example(self):
        """CR-MDB-056 §S2/§S5: the inline urllib modules were the last
        register payloads; with them gone the body set is empty and no bundle
        under skills-src/ contributes a body example."""
        self.assertEqual(
            HTTP_BODY_BUNDLES,
            (),
            "HTTP_BODY_BUNDLES is empty at CR-MDB-056 §S5: every register "
            "example is a client verb, gated by RegisterFlagSurfaceTest.",
        )
        self.assertEqual(
            [f"{rel}:{lineno}" for rel, lineno, _ in self.examples],
            [],
            "no bundle may post a register payload by hand -- the python and rust "
            "bundles' urllib modules are removed with the hand-run path (CR-MDB-056 "
            "§S2); these register bodies remain",
        )
        self.assertNotIn(
            REGISTER_BUNDLE,
            HTTP_BODY_BUNDLES,
            f"{REGISTER_BUNDLE!r} left the body family at CR-MDB-057 §S6: its "
            "register examples are client verbs, gated by RegisterFlagSurfaceTest.",
        )
        self.assertIn(
            REGISTER_BUNDLE,
            CLI_REGISTER_BUNDLES,
            f"{REGISTER_BUNDLE!r} must sit in a category this module asserts "
            "about. Before CR-MDB-017 V1 it was in none, so it passed every "
            "family by matching nothing.",
        )

    def test_every_register_body_example_carries_a_role_key(self):
        hits = [
            detail
            for code, detail in self.findings
            if code == FINDING_BODY_MISSING_ROLE
        ]
        self.assertEqual(
            hits,
            [],
            "every register payload under skills-src/ must carry a `role` key "
            f"from the case-exact set {{{', '.join(ROLE_ENUM)}}}; the server "
            "rejects a body that declares none. Offenders:\n  " + "\n  ".join(hits),
        )

    def test_tdd_role_register_body_examples_carry_a_cycle_id(self):
        hits = [
            detail
            for code, detail in self.findings
            if code == FINDING_BODY_MISSING_CYCLE
        ]
        self.assertEqual(
            hits,
            [],
            "a register payload declaring one of "
            f"{{{', '.join(TDD_ROLES)}}} must also carry `cycleId`; the server "
            "rejects an unbound TDD registration. Offenders:\n  " + "\n  ".join(hits),
        )


class RegisterBodyFixtureTest(unittest.TestCase):
    """The body family is PROVEN to bite, the same way the four flag defects
    are -- against a temp fixture, never a mutation of skills-src/."""

    def test_fixture_register_body_missing_role_is_reported(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = _write_fixture_bundle(tmp, FIXTURE_BODY_NO_ROLE)
            findings = _register_flag_findings(root)
        self.assertIn(
            FINDING_BODY_MISSING_ROLE,
            _codes(findings),
            "the payload `crucible-register` shipped until CR-MDB-017 V1 declares "
            "no role and must be reported; the checker returned "
            f"{_codes(findings)}",
        )

    def test_fixture_tdd_role_register_body_missing_cycle_is_reported(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = _write_fixture_bundle(tmp, FIXTURE_BODY_TDD_NO_CYCLE)
            findings = _register_flag_findings(root)
        self.assertIn(
            FINDING_BODY_MISSING_CYCLE,
            _codes(findings),
            "a payload declaring a TDD role with no cycle binding must be "
            f"reported; the checker returned {_codes(findings)}",
        )

    def test_fixture_clean_register_bodies_are_reported_by_nothing(self):
        for label, body in (
            ("bound TDD role", FIXTURE_BODY_CLEAN),
            ("unbound non-TDD role", FIXTURE_BODY_CLEAN_UNBOUND),
        ):
            with tempfile.TemporaryDirectory() as tmp:
                root = _write_fixture_bundle(tmp, body)
                findings = _register_flag_findings(root)
            self.assertEqual(
                findings,
                [],
                f"a correct register payload ({label}) must produce no finding, "
                f"or the two negative cases above prove nothing: {findings}",
            )

    def test_fixture_endpoint_table_row_is_not_treated_as_a_body_example(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = _write_fixture_bundle(tmp, FIXTURE_BODY_TABLE_ROW)
            examples = _register_body_examples(root)
            findings = _register_flag_findings(root)
        self.assertEqual(
            examples,
            [],
            "an endpoint-reference table row names the register route in prose "
            f"and carries no payload, so it is not an example: {examples}",
        )
        self.assertEqual(
            findings,
            [],
            "documenting the route in a reference table must stay legal, or "
            f"every bundle's endpoint table becomes an offender: {findings}",
        )


# CR-MDB-024 \u00a7S3 (this cycle, C2 RED, 2026-09-22 VS Code ruling):
# ApiPathExemptionTest is DELETED, not migrated -- API_PATH_BUNDLES is now
# empty (the VS Code bundle it named is retired outright), so there is no
# exemption left to name or prove truthful.
class BundleEndpointTierAndVerbTest(unittest.TestCase):
    """Ported from the inherited Bun guard: v2-endpoint truth, no unmarked v1
    legacy, `tier` presence, and real client verbs — now including arduino."""

    def test_every_owned_bundle_documents_its_own_measured_v2_routes(self):
        """PER-BUNDLE truth, not a fleet minimum: each bundle must keep every v2
        route IT documents, so a richer bundle cannot silently shed the agents,
        events or projects routes and still pass on the two-route floor."""
        measured = _owned_bundle_names(SKILLS_SRC)
        unmapped = [b for b in measured if b not in V2_ENDPOINTS_BY_BUNDLE]
        self.assertEqual(
            unmapped,
            [],
            "every owned bundle needs its OWN measured endpoint floor in "
            f"V2_ENDPOINTS_BY_BUNDLE; unmapped: {unmapped}",
        )
        stale = [b for b in V2_ENDPOINTS_BY_BUNDLE if b not in measured]
        self.assertEqual(
            stale,
            [],
            "V2_ENDPOINTS_BY_BUNDLE names bundles that do not exist under "
            f"skills-src/; a stale entry gates nothing: {stale}",
        )
        missing = []
        for path in _owned_bundle_paths():
            text = _read(path / "SKILL.md")
            for endpoint in V2_ENDPOINTS_BY_BUNDLE[path.name]:
                if not _documents_endpoint(text, endpoint):
                    missing.append(f"{_rel(path)}/SKILL.md: {endpoint}")
        self.assertEqual(
            missing,
            [],
            "each bundle must still document every v2 route it was measured to "
            f"document; dropped: {missing}",
        )

    def test_every_bundle_floor_contains_the_universal_run_ingest_routes(self):
        """The per-bundle map cannot be emptied to make the family above pass."""
        thin = {
            bundle: list(endpoints)
            for bundle, endpoints in V2_ENDPOINTS_BY_BUNDLE.items()
            if not set(V2_ENDPOINTS_UNIVERSAL) <= set(endpoints)
        }
        self.assertEqual(
            thin,
            {},
            "every bundle's floor must contain the two run-ingest routes every "
            f"client path ultimately posts to {list(V2_ENDPOINTS_UNIVERSAL)}; "
            f"these were weakened: {thin}",
        )
        self.assertGreater(
            len(V2_ENDPOINTS_BY_BUNDLE["crucible-report-bun"]),
            len(V2_ENDPOINTS_BY_BUNDLE["crucible-report-arduino"]),
            "the richer bundles must carry a STRICTLY larger floor than "
            "arduino's true two, or the map has collapsed back into the fleet "
            "minimum it replaced.",
        )

    def test_no_owned_bundle_carries_an_unmarked_v1_ingest_reference(self):
        offenders = []
        for path in _owned_bundle_paths():
            for lineno, line in _unmarked_v1_hits(_read(path / "SKILL.md")):
                offenders.append(f"{_rel(path)}/SKILL.md:{lineno}: {line}")
        self.assertEqual(
            offenders,
            [],
            f"a {V1_ENDPOINT} reference is acceptable only inside an explicit "
            "retired/legacy note; these read as live instructions and violate PRD "
            "§11 criterion 2:\n  " + "\n  ".join(offenders),
        )

    def test_every_report_bundle_documents_the_tier_vocabulary(self):
        report_bundles = [
            path
            for path in _owned_bundle_paths()
            if path.name.startswith(REPORT_BUNDLE_PREFIX)
        ]
        self.assertEqual(
            len(report_bundles),
            5,
            "the five per-stack report bundles must all be measured; found "
            f"{[p.name for p in report_bundles]}",
        )
        silent = [
            f"{_rel(path)}/SKILL.md"
            for path in report_bundles
            if not TIER_RE.search(_read(path / "SKILL.md"))
        ]
        self.assertEqual(
            silent,
            [],
            "every per-stack report bundle must name the tier axis — an ingest with "
            f"no tier lands unclassified on the board; silent bundles: {silent}",
        )

    def test_client_examples_use_verbs_the_released_clients_expose(self):
        unknown = []
        for path in _iter_files(SKILLS_SRC):
            for lineno, verb in _client_verbs(_read(path)):
                if verb not in CLIENT_VERBS:
                    unknown.append(f"{_rel(path)}:{lineno}: {verb!r}")
        self.assertEqual(
            unknown,
            [],
            "every documented client invocation must use a verb the released "
            f"clients expose {list(CLIENT_VERBS)}; these teach a subcommand that "
            "does not exist:\n  " + "\n  ".join(unknown),
        )
        # CR-MDB-057 §S7 extension: against the INSTALLED clients' own --help.
        clients, reason = _installed_clients()
        if clients is None:
            self.skipTest(reason)
        help_ = _ReleasedHelp(clients)
        installed = sorted(set().union(*(help_.verbs(k) for k in CLIENT_KEYS)))
        self.assertEqual(
            sorted(CLIENT_VERBS),
            installed,
            "CLIENT_VERBS must be the union of the installed clients' own verb "
            "lists, or the verb gate above checks against a stale vocabulary",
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

    def test_the_released_flag_checker_bites_on_a_flag_the_verb_lacks(self):
        """CR-MDB-057 §S7: the --help flag check is PROVEN to bite, per client."""
        clients, reason = _installed_clients()
        if clients is None:
            self.skipTest(reason)
        help_ = _ReleasedHelp(clients)
        cases = (
            # (fixture, expected findings as (client, verb, flag))
            ("- Run `cr-plan --cr <id> --points 3 --agent <id>`.\n", []),
            ("- Run `cr-plan --cr <id> --pointz 3 --agent <id>`.\n",
             [(k, "cr-plan", "--pointz") for k in CLIENT_KEYS]),
            # MIGRATED at CR-MDB-108 §S9: the 0.5.0 rust `regression` takes --cycle, so the
            # example holds on all five; the one-client proof moves to python's own --start-dir,
            # which a stack-neutral example bites on for the four other clients.
            ("- File it with `regression --cycle <id>`.\n", []),
            ("- File it with `regression --start-dir tests`.\n",
             [(k, "regression", "--start-dir") for k in CLIENT_KEYS if k != "python"]),
            # Since Crucible 1.0.0 every client's pre-merge-gate takes --log (CR-CRU-298),
            # so the example holds on all five.
            ("- Run `pre-merge-gate --log out.txt`.\n", []),
            ("- `gate-respond --action approve --release 1.0.0`\n",
             [(k, "gate-respond", "--release") for k in CLIENT_KEYS]),
            # A per-stack table row is checked against its own client only.
            ("| rust | `rust-crucible.py` | `test --crate` |\n", []),
            ("- `test --crate <c>`\n",
             [(k, "test", "--crate") for k in CLIENT_KEYS if k != "rust"]),
            # A client named by the span itself wins.
            # MIGRATED at CR-MDB-108 §S9: was rust `regression --cycle`, which 0.5.0 takes.
            ("```bash\npython3 rust-crucible.py regression --cycle 9 --agent X\n```\n", []),
            ("```bash\npython3 rust-crucible.py regression --start-dir t --agent X\n```\n",
             [("rust", "regression", "--start-dir")]),
            # Prose and non-verb spans are not invocations.
            ("- Pass `--release <label>` to `no-mistakes axi run --skip`.\n", []),
            # CR-MDB-095 §S3.6 (§S4.10): no-mistakes' own `abort` is not the client's verb, so
            # its flags are never checked against the client's `abort --help`.
            ("- Cancel it with `no-mistakes axi abort --run <id>`, never the client's `abort`.\n",
             []),
            # An indented fenced line opening with a flag continues the invocation.
            ("```\nregister --agent <id> --role <ROLE>\n         [--message <m>]\n```\n",
             [("arduino", "register", "--message")]),
        )
        for fixture, expected in cases:
            with self.subTest(fixture=fixture):
                found = _released_flag_findings(fixture, "fixture.md", help_)
                got = sorted(tuple(f.split(": ", 1)[1].split(":", 1)[0].split(" ")) for f in found)
                self.assertEqual(got, sorted(expected), found)

    def test_the_stuck_gate_cancel_is_no_mistakes_abort_never_a_client_invocation(self):
        """CR-MDB-095 §S3.6 (AC7; §S4.10): beside the reattach rule the crucible skill cancels a
        gate run stuck in `review` with `no-mistakes axi abort`, in a code span, and no unit
        naming it invokes a client's `abort` (which aborts the open CR plan)."""
        text = _read(SKILLS_SRC / "crucible" / "SKILL.md")
        naming = [u for u in _units(text) if "no-mistakes axi abort" in CODE_SPAN_RE.findall(u)]
        self.assertTrue(naming, "§S3.6: the crucible skill names `no-mistakes axi abort` in a "
                                "code span")
        for unit in naming:
            with self.subTest(unit=unit[:80]):
                self.assertNotIn("abort", [verb for _, verb in _client_verbs(unit)],
                                 "§S3.6: never the Crucible client's `abort` as the cancel")
                self.assertRegex(unit, r"(?i)\breattach",
                                 "§S3.6: the cancel is stated against the reattach rule")
        # Both ways: a client invocation of `abort` beside it is found by the same scan.
        bad = ("- Cancel it with `no-mistakes axi abort` or "
               "`python3 python-crucible.py abort --user-approved`; "
               "do not reattach.\n")
        self.assertEqual([v for _, v in _client_verbs(bad)], ["abort"])
        self.assertEqual([v for _, v in _client_verbs("- `no-mistakes axi abort`, not reattach.\n")],
                         [])

    def test_each_cli_bundle_shows_at_least_one_real_client_invocation(self):
        silent = []
        for bundle in CLIENT_BUNDLES:
            text = _read(SKILLS_SRC / bundle / "SKILL.md")
            verbs = {verb for _, verb in _client_verbs(text)}
            if not verbs & set(CLIENT_VERBS):
                silent.append(bundle)
        self.assertEqual(
            silent,
            [],
            "every CLI-owning bundle must show at least one real client invocation, "
            f"or the verb gate passes it vacuously: {silent}",
        )


class RawHttpExampleRetirementTest(unittest.TestCase):
    """CR-MDB-057 §S6 -- the owned bundles' register, unregister and event
    examples use no raw HTTP and no fixed board address.

    CR-MDB-056 §S5: the inline urllib run-and-ingest modules of the python and
    rust bundles are removed, so no fenced block is exempt from the address
    gate any more.
    """

    def test_no_owned_bundle_curls_the_v2_api(self):
        hits = []
        for path in _owned_bundle_paths():
            for path_ in _iter_files(path):
                hits += [f"{_rel(path_)}:{n}: {line}" for n, line in _curl_v2_hits(_read(path_))]
        self.assertEqual(
            hits,
            [],
            "register/unregister are client verbs and the event examples are "
            "gone (no client verb lists or deletes events; read the board with "
            "status, history and queue):\n  " + "\n  ".join(hits),
        )

    def test_no_owned_bundle_hard_codes_a_board_address(self):
        hits = []
        for path in _owned_bundle_paths():
            for path_ in _iter_files(path):
                hits += [f"{_rel(path_)}:{n}: {line}" for n, line in _fixed_address_hits(_read(path_))]
        self.assertEqual(
            hits,
            [],
            "a client finds its board from `[client] url` in crucible.toml; no "
            "example may name a host or port:\n  " + "\n  ".join(hits),
        )

    def test_the_raw_http_detectors_both_ways(self):
        bun_event = 'curl -s "http://localhost:3849/api/v2/events?limit=20&fmt=toon"'
        self.assertEqual(_curl_v2_hits(f"x\n{bun_event}\n"), [(2, bun_event)])
        self.assertEqual(_curl_v2_hits(FIXTURE_BODY_CLEAN), [(1, FIXTURE_BODY_CLEAN.splitlines()[0])])
        for clean in (FIXTURE_BODY_TABLE_ROW,
                      "Direct `curl`/`fetch` against the v2 endpoints is the fallback.",
                      "python3 python-crucible.py unregister --agent X"):
            with self.subTest(clean=clean):
                self.assertEqual(_curl_v2_hits(clean), [])
                self.assertEqual(_fixed_address_hits(clean), [])
        self.assertEqual(len(_fixed_address_hits(f"```bash\n{bun_event}\n```\n")), 1)
        self.assertEqual(len(_fixed_address_hits("Board at `127.0.0.1:3849`.\n")), 1)
        # CR-MDB-056 §S5: the urllib-block exemption is removed -- an address
        # inside such a block is a finding like any other.
        urllib_module = ('```python\nimport json, urllib.request\n'
                         'req = urllib.request.Request(f"http://localhost:3849{path}")\n```\n')
        self.assertEqual(_fixed_address_hits(urllib_module),
                         [(3, 'req = urllib.request.Request(f"http://localhost:3849{path}")')],
                         "a urllib block is no longer exempt from the address gate")
        self.assertEqual(len(_fixed_address_hits(urllib_module + bun_event + "\n")), 2,
                         "the urllib block and the line after it are both reported")


# ------------------------ CR-MDB-056 §S2: the hand-run-and-ingest path is gone ---

PYTHON_BUNDLE = "crucible-report-python"
RUST_BUNDLE = "crucible-report-rust"

# What §B and the inline urllib helper module of `crucible-report-python` are
# made of, and every pointer to them: the `B.` heading, a `§B` citation, urllib
# itself, a Python `def`, a call to one of the `crucible_*` helpers, and the
# "helpers below" / "helper functions" pointers.
HELPER_MODULE_MARKERS = (
    ("urllib", re.compile(r"\burllib\b", re.I)),
    ("a helper function definition", re.compile(r"^[ \t]*def[ \t]+\w+[ \t]*\(", re.M)),
    ("a call to a crucible_* helper", re.compile(r"\bcrucible_[a-z_]+\s*\(")),
    ("a pointer to the helpers",
     re.compile(r"\bhelpers?\b[^.\n]{0,20}\bbelow\b|\bhelper functions?\b", re.I)),
)
SECTION_B_MARKERS = (
    ("a §B section heading", re.compile(r"^#{1,6}\s+B[.):]\s", re.M)),
    ("a pointer to §B", re.compile(r"§\s*B\b")),
)
MANUAL_PATTERNS_MARKERS = (
    ("the Manual Patterns module", re.compile(r"\bmanual patterns?\b", re.I)),
)

# A sentence calling a direct HTTP / hand-made call the fallback.  `fallback`
# alone is not the defect -- java's "raw output is stored as fallback" is the
# server's own parse fallback and stays.
FALLBACK_RE = re.compile(r"\bfallback\b", re.I)
DIRECT_CALL_RE = re.compile(r"\b(?:curl|fetch|urllib|direct(?:ly)?|manual(?:ly)?|hand)\b", re.I)
SENTENCE_SPLIT_RE = re.compile(r"(?<=[.!?])\s+")

# The bundles carrying an "API Endpoint Reference" table (arduino documents its
# two routes in prose and has none).  §S2: the tables stay, as reference.
ENDPOINT_TABLE_BUNDLES = (
    REGISTER_BUNDLE,
    "crucible-report-bun",
    "crucible-report-java",
    PYTHON_BUNDLE,
    RUST_BUNDLE,
)
ENDPOINT_TABLE_HEADING_RE = re.compile(r"^(#{1,6})\s+API endpoint reference\s*$", re.I)
MD_HEADING_RE = re.compile(r"^(#{1,6})\s+(.*?)\s*$")
MD_ITEM_START_RE = re.compile(r"^\s*(?:[-*+]|\d+[.)])\s+")

# ------------------------------------------- `auto-ingest` is recovery only ---

# The memory templates are outside the change (CR-MDB-060 carries the rule
# into the facts).
MEMORY_TEMPLATES = "memory-templates"
AUTO_INGEST_RE = re.compile(r"(?<![\w-])auto-ingest(?![\w-])")
# A mention stated as recovery: "recovery", "re-ingest", or an ingest that failed.
RECOVERY_RE = re.compile(
    r"\brecover(?:y|ing|s|ed)?\b|\bre-?ingest\w*\b"
    r"|\bingest(?:ion)?\b[^.]{0,40}\bfail(?:ed|s|ure)?\b"
    r"|\bfail(?:ed|ure)\b[^.]{0,20}\bingest",
    re.I,
)
# Offering it after a run made outside the client.
OWN_RUN_RE = re.compile(
    r"\balready ran\b|\byourself\b|\bpre-existing\b|\balready[- ]produced\b"
    r"|\bwithout running\b|\boutside the client\b",
    re.I,
)
# A negation earlier in the sentence governs the mention ("...; not `auto-ingest`").
NEGATION_RE = re.compile(r"\b(?:never|not|no)\b", re.I)
# The first cell of a per-role table row.
ROLE_CELL_RE = re.compile(r"\b(?:RED|GREEN|FIX|VERIFY|ORCHESTRATOR|[Oo]rchestrator|[Aa]gent|post-merge)\b")
FINDING_ROLE_ROW = "per-role row"
FINDING_OWN_RUN = "after a run outside the client"
FINDING_NOT_RECOVERY = "not stated as recovery"
# The recovery USE stated in full: a report a client run produced, re-ingested
# when its ingest failed.
STATEMENT_FAIL_RE = re.compile(r"\bfail(?:ed|s|ure)?\b", re.I)
STATEMENT_CLIENT_RE = re.compile(r"\bclient\b", re.I)
STATEMENT_REPORT_RE = re.compile(r"\breports?\b", re.I)
STATEMENT_INGEST_RE = re.compile(r"\b(?:re-?)?ingest", re.I)

# ------------------------------ what a client runs, said in plain words ---

# "Runs ...", "it runs ...", "The client runs ..." -- not the `/api/v2/runs` route.
RUNS_VERB_RE = re.compile(r"(?<![\w/.-])[Rr]uns\b(?![/-])")
# A whole-word prohibition earlier in the sentence governs a span (§S3's rule).
PROHIBITION_RE = re.compile(r"\b(?:never|not)\b", re.I)
TOOL_WORDS = frozenset({
    "arduino-cli", "bun", "bunx", "cargo", "coverage", "g++", "gcc", "make", "mvn",
    "mvnw", "nextest", "node", "npm", "npx", "playwright", "py.test", "pytest", "tsc", "uv",
})
PYTHON_WORD_RE = re.compile(r"python(?:\d+(?:\.\d+)?)?")
ENV_ASSIGNMENT_RE = re.compile(r"[A-Za-z_][A-Za-z0-9_]*=\S*")
WRAPPER_WORDS = frozenset({"env", "nice", "time"})


def _sentences(unit):
    """`unit`, whitespace-normalised, split into sentences."""
    return [s for s in SENTENCE_SPLIT_RE.split(" ".join(unit.split())) if s]


def _md_units(text):
    """(unit, fenced, heading, comments) for every unit of `text`.

    The units are those `units` (tests/_helpers.py) yields --
    a bullet or numbered item with its continuation, a table row, a heading, a
    fenced-code line or a paragraph -- each told whether it is a fenced line,
    the nearest heading above it, and, for a fenced line, the comment lines
    directly above it in its block.
    """
    out, cur, comments = [], [], []
    fenced, heading = False, ""

    def flush():
        if cur:
            out.append(("\n".join(cur), False, heading, ()))
            cur.clear()

    for line in text.splitlines():
        stripped = line.strip()
        if FENCE_RE.match(line):
            flush()
            fenced, comments = not fenced, []
            continue
        if fenced:
            if not stripped:
                comments = []
                continue
            out.append((line, True, heading, tuple(comments)))
            comments = comments + [line] if stripped.startswith(("#", "//")) else []
            continue
        heading_match = MD_HEADING_RE.match(line)
        if not stripped:
            flush()
        elif heading_match:
            flush()
            heading = heading_match.group(2)
            out.append((line, False, heading, ()))
        elif stripped.startswith("|"):
            flush()
            out.append((line, False, heading, ()))
        elif MD_ITEM_START_RE.match(line):
            flush()
            cur.append(line)
        else:
            cur.append(line)
    flush()
    return out


def _marker_hits(text, markers):
    """'label: line N: text' for every line of `text` a marker matches."""
    hits = []
    for label, pattern in markers:
        for match in pattern.finditer(text):
            lineno = text.count("\n", 0, match.start()) + 1
            line = text.splitlines()[lineno - 1].strip()
            hits.append(f"{label}: line {lineno}: {line[:120]}")
    return hits


def _direct_fallback_sentences(text):
    """Every sentence of `text` calling a direct or hand-made call the fallback."""
    return [
        sentence
        for unit, _, _, _ in _md_units(text)
        for sentence in _sentences(unit)
        if FALLBACK_RE.search(sentence) and DIRECT_CALL_RE.search(sentence)
    ]


def _endpoint_table_routes(text):
    """The first-cell text of every row of the "API Endpoint Reference" table
    of `text`, joined; "" when there is no such section."""
    lines = text.splitlines()
    for index, line in enumerate(lines):
        heading = ENDPOINT_TABLE_HEADING_RE.match(line)
        if heading is None:
            continue
        level, cells = len(heading.group(1)), []
        for row in lines[index + 1:]:
            nxt = MD_HEADING_RE.match(row)
            if nxt and len(nxt.group(1)) <= level:
                break
            if row.strip().startswith("|"):
                cells.append(row.strip().strip("|").split("|")[0].strip())
        return "\n".join(cells)
    return ""


def _missing_table_routes(text, routes):
    """The routes of `routes` the endpoint table of `text` does not list."""
    table = _endpoint_table_routes(text)
    return [route for route in routes if not _documents_endpoint(table, route)]


def _auto_ingest_findings(text):
    """(code, unit) for every `auto-ingest` mention of `text` that is not recovery.

    A per-role table row naming it is a run path whatever it says; a mention
    beside an ungoverned "you already ran it yourself" offers it after a run
    outside the client; any other mention must be stated as recovery -- in its
    own unit, the comment lines above a fenced line, or its section heading --
    or be governed by a negation earlier in its sentence.
    """
    findings = []
    for unit, fenced, heading, comments in _md_units(text):
        if not AUTO_INGEST_RE.search(unit):
            continue
        flat = " ".join(unit.split())
        if not fenced and flat.startswith("|"):
            first_cell = flat.strip("|").split("|")[0]
            if ROLE_CELL_RE.search(first_cell):
                findings.append((FINDING_ROLE_ROW, flat))
                continue
        context = " ".join([*(c.strip() for c in comments), flat])
        sentences = _sentences(context)
        own_run = any(
            (match := OWN_RUN_RE.search(s)) and not NEGATION_RE.search(s[: match.start()])
            for s in sentences
        )
        if own_run:
            findings.append((FINDING_OWN_RUN, flat))
            continue
        negated = any(
            (match := AUTO_INGEST_RE.search(s)) and NEGATION_RE.search(s[: match.start()])
            for s in sentences
        )
        if not (negated or RECOVERY_RE.search(context) or RECOVERY_RE.search(heading)):
            findings.append((FINDING_NOT_RECOVERY, flat))
    return findings


def _states_the_recovery_use(text):
    """True when a prose unit of `text` states `auto-ingest`'s recovery use: a
    report a client run produced, re-ingested when its ingest failed."""
    for unit, fenced, _, _ in _md_units(text):
        if fenced or not AUTO_INGEST_RE.search(unit):
            continue
        rest = AUTO_INGEST_RE.sub(" ", unit)
        if all(p.search(rest) for p in (STATEMENT_FAIL_RE, STATEMENT_CLIENT_RE,
                                        STATEMENT_REPORT_RE, STATEMENT_INGEST_RE)):
            return True
    return False


def _span_command_word(span):
    """The command word of a code span: its first token after any `VAR=value`,
    `env`/`nice`/`time` or `timeout <n>`, as a basename."""
    tokens = span.split()
    index = 0
    while index < len(tokens):
        token = tokens[index]
        if ENV_ASSIGNMENT_RE.fullmatch(token) or token in WRAPPER_WORDS:
            index += 1
        elif token == "timeout":
            index += 2
        else:
            return token.rsplit("/", 1)[-1]
    return ""


def _is_tool_span(span):
    word = _span_command_word(span)
    return word in TOOL_WORDS or PYTHON_WORD_RE.fullmatch(word) is not None


def _client_internals_in_code(text):
    """Every prose sentence of `text` describing what something runs with an
    ungoverned tool command in a code span."""
    found = []
    for unit, fenced, _, _ in _md_units(text):
        if fenced:
            continue
        for sentence in _sentences(unit):
            if not RUNS_VERB_RE.search(sentence):
                continue
            if any(
                _is_tool_span(match.group(1))
                and not PROHIBITION_RE.search(sentence[: match.start()])
                for match in CODE_SPAN_RE.finditer(sentence)
            ):
                found.append(sentence)
    return found


def _skill_text_files():
    """Every markdown file under skills-src/, the memory templates excepted."""
    return [
        path for path in _iter_files(SKILLS_SRC)
        if path.suffix == ".md" and _rel(path, SKILLS_SRC).split("/", 1)[0] != MEMORY_TEMPLATES
    ]


class HandRunPathRetirementTest(unittest.TestCase):
    """CR-MDB-056 §S2 -- the hand-run-and-ingest path is gone from the bundles;
    their endpoint tables stay."""

    def test_python_bundle_has_no_section_b_no_urllib_helper_module_and_no_pointer_to_either(self):
        text = _read(SKILLS_SRC / PYTHON_BUNDLE / "SKILL.md")
        hits = _marker_hits(text, SECTION_B_MARKERS + HELPER_MODULE_MARKERS)
        self.assertEqual(
            hits,
            [],
            f"{PYTHON_BUNDLE} must carry no §B (pytest run then hand ingest), no "
            "inline urllib helper module and no pointer to either (CR-MDB-056 §S2):\n  "
            + "\n  ".join(hits),
        )

    def test_rust_bundle_has_no_manual_patterns_module_and_no_pointer_to_it(self):
        text = _read(SKILLS_SRC / RUST_BUNDLE / "SKILL.md")
        hits = _marker_hits(text, MANUAL_PATTERNS_MARKERS + HELPER_MODULE_MARKERS)
        self.assertEqual(
            hits,
            [],
            f"{RUST_BUNDLE} must carry no \"Manual Patterns (fallback only)\" module "
            "and no pointer to it (CR-MDB-056 §S2):\n  " + "\n  ".join(hits),
        )

    def test_no_report_bundle_calls_a_direct_or_hand_made_call_the_fallback(self):
        hits = []
        for bundle in CLIENT_BUNDLES:
            hits += [f"{bundle}: {s[:140]}"
                     for s in _direct_fallback_sentences(_read(SKILLS_SRC / bundle / "SKILL.md"))]
        self.assertEqual(
            hits,
            [],
            "the \"direct `curl`/`fetch` ... is the fallback\" sentences go, with the "
            "python and rust pointers to their urllib fallback (CR-MDB-056 §S2):\n  "
            + "\n  ".join(hits),
        )

    def test_each_endpoint_reference_table_stays_and_lists_its_bundles_routes(self):
        missing = {}
        for bundle in ENDPOINT_TABLE_BUNDLES:
            text = _read(SKILLS_SRC / bundle / "SKILL.md")
            gone = _missing_table_routes(text, V2_ENDPOINTS_BY_BUNDLE[bundle])
            if gone:
                missing[bundle] = gone
        self.assertEqual(
            missing,
            {},
            "the bundles' \"API Endpoint Reference\" tables stay, as reference, each "
            "listing every route its bundle is measured to document (CR-MDB-056 §S2)",
        )

    def test_the_hand_run_detectors_both_ways(self):
        section_b = (
            "### B. pytest → JUnit XML → ingest (when you want pytest explicitly)\n"
            "that's the fallback (§B) only for edge cases.\n"
        )
        self.assertEqual(len(_marker_hits(section_b, SECTION_B_MARKERS)), 2)
        helper = (
            "The urllib helpers below are the direct-call fallback.\n"
            "```python\nimport json, urllib.request\n\ndef _post(path, payload):\n    pass\n```\n"
            'crucible_auto_ingest("X", ENV)\n'
        )
        self.assertEqual(
            sorted({hit.split(":", 1)[0] for hit in _marker_hits(helper, HELPER_MODULE_MARKERS)}),
            sorted(label for label, _ in HELPER_MODULE_MARKERS),
        )
        self.assertEqual(
            len(_marker_hits("## Manual Patterns (fallback only — prefer the client above)\n",
                             MANUAL_PATTERNS_MARKERS)), 1)
        clean = (
            "## Usage\n\nThe client runs the tests and ingests them in one call.\n\n"
            "| `/api/v2/runs` | POST | tests ran |\n"
        )
        for markers in (SECTION_B_MARKERS, HELPER_MODULE_MARKERS, MANUAL_PATTERNS_MARKERS):
            self.assertEqual(_marker_hits(clean, markers), [])

        arduino = ("id. Direct `curl`/`fetch` against the v2 endpoints is the fallback for edge\n"
                   "cases only.\n")
        self.assertEqual(_direct_fallback_sentences(arduino),
                         ["Direct `curl`/`fetch` against the v2 endpoints is the fallback for edge cases only."])
        rust = ("> coverage gate). Do NOT invoke the runner directly for a cycle run and\n"
                "> then hand-ingest; that's the fallback only for edge cases.\n")
        self.assertEqual(len(_direct_fallback_sentences(rust)), 1)
        for spared in ("`POST /api/v2/runs/compile` with `format: \"java\"`. If parsing fails, raw\n"
                       "output is stored as fallback.\n",
                       "Run the tests through the client, never directly.\n"):
            with self.subTest(spared=spared):
                self.assertEqual(_direct_fallback_sentences(spared), [])

        table = ("## API endpoint reference\n| Endpoint | Method | When |\n|---|---|---|\n"
                 "| `/api/v2/runs` | POST | tests ran |\n| `/api/v2/runs/compile` | POST | x |\n"
                 "\n## Rules\n- `/api/v2/projects` is named in prose only\n")
        routes = ("/api/v2/runs", "/api/v2/runs/compile", "/api/v2/projects")
        self.assertEqual(_missing_table_routes(table, routes), ["/api/v2/projects"],
                         "a route named only outside the table is missing from it")
        self.assertEqual(_missing_table_routes("# No table\n`/api/v2/runs`\n", routes), list(routes),
                         "with the table removed every route is missing")


class AutoIngestRecoveryOnlyTest(unittest.TestCase):
    """CR-MDB-056 §S2 -- `auto-ingest`'s only sanctioned use is re-ingesting a
    report a client run produced when that run's own ingest failed."""

    def setUp(self):
        self.findings = []
        for path in _skill_text_files():
            self.findings += [(code, f"{_rel(path)}: {unit[:140]}")
                              for code, unit in _auto_ingest_findings(_read(path))]

    def _by(self, *codes):
        return [detail for code, detail in self.findings if code in codes]

    def test_no_per_role_row_lists_auto_ingest_as_a_run_path(self):
        hits = self._by(FINDING_ROLE_ROW)
        self.assertEqual(hits, [], "no per-role row offers `auto-ingest` as a run path:\n  "
                         + "\n  ".join(hits))

    def test_no_text_offers_auto_ingest_after_a_run_made_outside_the_client(self):
        hits = self._by(FINDING_OWN_RUN)
        self.assertEqual(hits, [], "`auto-ingest` is never the second half of a run made "
                         "outside the client:\n  " + "\n  ".join(hits))

    def test_every_auto_ingest_mention_under_skills_src_is_stated_as_recovery(self):
        hits = self._by(FINDING_NOT_RECOVERY)
        self.assertEqual(hits, [], "`auto-ingest` appears only as recovery -- re-ingesting a "
                         "report a client run produced when its ingest failed:\n  "
                         + "\n  ".join(hits))

    def test_the_crucible_skill_and_each_report_bundle_state_the_recovery_use(self):
        surfaces = [SKILLS_SRC / "crucible" / "SKILL.md"] + [
            SKILLS_SRC / bundle / "SKILL.md" for bundle in CLIENT_BUNDLES]
        silent = [_rel(path) for path in surfaces if not _states_the_recovery_use(_read(path))]
        self.assertEqual(silent, [], "each must state `auto-ingest`'s recovery use in prose: "
                         "re-ingesting a report a client run produced when its ingest failed")

    def test_the_auto_ingest_detectors_both_ways(self):
        cases = (
            # (label, fixture, expected finding codes)
            ("rust's own-run offer",
             "Runs the suite. If you already\nran the tests yourself, `auto-ingest` detects: XML exists.\n",
             [FINDING_OWN_RUN]),
            ("a per-role row", "| RED agent wrote tests | `test` / `auto-ingest` | junit |\n",
             [FINDING_ROLE_ROW]),
            ("a bare fenced invocation",
             "```bash\npython3 bun-crucible.py auto-ingest  # ingest an existing report\n```\n",
             [FINDING_NOT_RECOVERY]),
            ("python's already-produced comment",
             "```bash\n# ingest an already-produced reports dir\npython3 python-crucible.py auto-ingest\n```\n",
             [FINDING_OWN_RUN]),
            ("a bare verb-table cell", "| rust | `rust-crucible.py` | `test`, `auto-ingest`, `check` |\n",
             [FINDING_NOT_RECOVERY]),
            ("recovery dressing on an own-run offer",
             "Recovery: if you already ran the tests yourself, run `auto-ingest`.\n",
             [FINDING_OWN_RUN]),
            ("the run-verb exclusion", "- The run verbs take `--cycle`; not `auto-ingest`.\n", []),
            ("a recovery cell", "| rust | `rust-crucible.py` | `test`, `auto-ingest` (recovery only) |\n", []),
            ("a recovery comment above the line",
             "```bash\n# recovery: the run's ingest failed\npython3 rust-crucible.py auto-ingest\n```\n", []),
            ("a recovery heading",
             "### Recovery after a failed ingest\n\n```bash\npython3 mvn-crucible.py auto-ingest\n```\n", []),
            ("the recovery statement",
             "`auto-ingest` re-ingests the report a client run produced when that run's ingest "
             "failed; never after a run made outside the client.\n", []),
        )
        for label, fixture, expected in cases:
            with self.subTest(label=label):
                self.assertEqual([code for code, _ in _auto_ingest_findings(fixture)], expected)
        statement = ("`auto-ingest` is recovery only: it re-ingests the report a client run "
                     "produced when that run's own ingest failed.\n")
        self.assertTrue(_states_the_recovery_use(statement))
        for weak in ("`auto-ingest` ingests an existing report.\n",
                     "`auto-ingest` (recovery only)\n",
                     f"```bash\n# {statement}```\n"):
            with self.subTest(weak=weak):
                self.assertFalse(_states_the_recovery_use(weak))


class ClientInternalsInPlainWordsTest(unittest.TestCase):
    """CR-MDB-056 §S2 -- a description of what the client runs says so in plain
    words, not in a code span."""

    def test_no_description_of_what_a_client_runs_puts_the_command_in_a_code_span(self):
        hits = []
        for path in _skill_text_files():
            hits += [f"{_rel(path)}: {s[:140]}" for s in _client_internals_in_code(_read(path))]
        self.assertEqual(hits, [], "say what the client runs in plain words (\"runs the "
                         "tests with a JUnit reporter\"), not as a command in a code span:\n  "
                         + "\n  ".join(hits))

    def test_the_plain_words_detector_both_ways(self):
        caught = (
            "Runs `bun test` with a JUnit reporter, parses the XML, and POSTs it.",
            "Runs: clean → `cargo llvm-cov nextest` → parse JUnit + lcov.",
            "The client runs `mvn clean test` scoped to your SUT.",
            "it runs the native host tests\n(`make junit`) AND ingests.",
            "Runs `CI=1 .venv/bin/python -m unittest` and ingests.",
            "Runs `cargo check` and ingests stderr as rustc compile errors.",
        )
        for text in caught:
            with self.subTest(caught=text):
                self.assertEqual(len(_client_internals_in_code(text + "\n")), 1)
        spared = (
            "Runs the tests with a JUnit reporter, parses the XML, and POSTs it.",
            "Never invoke `bun test` directly; the client runs the tests.",
            "Each agent's test runs use a private reports directory (`--reports`).",
            "POSTs `/api/v2/runs/parsed` with `bun test` output.",
            "The client `test` verb runs `bun-crucible.py` internals.",
            "```bash\n# Runs `bun test`\n```",
        )
        for text in spared:
            with self.subTest(spared=text):
                self.assertEqual(_client_internals_in_code(text + "\n"), [])


if __name__ == "__main__":
    unittest.main()
