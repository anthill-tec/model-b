"""``modelb-axi init --register``: the ``project-create`` call, its outcome and the key carry-over
(CR-MDB-106 §S1, §S2; AC1–AC4, AC7), and the stderr note a not-registered run gives (§S3.2, AC5).

Every ``init`` here runs in process (``cli.main``) inside a per-test sandbox: a temporary
``MODELB_HOME`` holding an ``install.toml``, a temporary ``HOME`` whose Crucible manifest
(``.crucible/crucible-clients.json``) names a STUB client, a temporary Pi agent dir, an empty
``NM_HOME``, and git with the host's configuration excluded. The stub is a small stdlib script the
test writes into that ``HOME``: it records its ``sys.argv``, its ``sys.executable``, its working
directory and the ``.env`` text under ``--project-dir`` as it found it, optionally writes a key
into ``.env``'s empty ``CRUCIBLE_PROJECT_KEY`` line (as the real ``--write-env`` does), and prints
a fixed envelope shaped like the real client's. Nothing here reaches a board.

``InstalledClientParsesTheRegisterArgvTest`` (AC7) loads the installed python client through the
real manifest (``installed_crucible_file``), in a separate interpreter, with its
``cmd_project_create`` and its ``_ops`` replaced by recorders, so only the client's parser runs.

Stdlib only.
"""

import contextlib
import datetime
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

from modelb_axi import cli, scaffold
from modelb_axi import requirements as _requirements
from modelb_axi.toon import encode
from tests._helpers import (
    GIT_ISOLATION_ENV,
    declaration_schema_fixture,
    decode_axi,
    installed_crucible_file,
    md_section,
    parse_env_file,
    registration_route_findings,
    repo_git,
    retired_registration_words,
    write_declaration_manifest,
    write_install_toml,
)
from tests.pi_capability_sandbox import AGENT_DIR_ENV, NM_HOME_ENV, make_agent_dir

NAME = "Reg Proj"
TOKEN = "regproj"
ACRONYM = "RP"
OWNER = "tester"
#: CR-MDB-118 §S1.2: the solo orchestrator, ``vidushi-<token>``.
ORCHESTRATOR = "vidushi-regproj"
#: §S1.4 / AC1: ``SANDESH_ADDRESS`` arrives as ONE argv item, unquoted.
ADDRESS_ITEM = "SANDESH_ADDRESS=Mainline - RegProj"

#: §S1.4: the registry keys never passed as a ``--set``.
LEFT_OUT = ("CRUCIBLE_PROJECT_KEY", "MODELB_VERSION", "PROJECT_TOKEN", "PROJECT_ACRONYM")
#: §S1.4: the carried non-registry keys, never passed as a ``--set`` either.
CARRIED = ("ARDUINO_CRUCIBLE_PROJECT_DIR", "CRUCIBLE_MAVEN_DIR")

KEY = "0193a1b2-c3d4-7e5f-8a9b-0c1d2e3f4a5b"
STUB_FILE = "stub-client.py"

#: §S1.3: Crucible's remediation, read from the requirements data at call time.
CRUCIBLE_REMEDIATION = _requirements.requirement("crucible")["remediation"]

#: The stub client. It reads its behaviour from ``stub-behaviour.json`` beside it and appends one
#: JSON line per run to ``stub-calls.jsonl`` beside it, BEFORE it sleeps, so a run killed by the
#: timeout is still recorded.
STUB_SOURCE = '''\
import json, os, sys, time
from pathlib import Path

here = Path(__file__).resolve().parent
behaviour = json.loads((here / "stub-behaviour.json").read_text(encoding="utf-8"))
argv = list(sys.argv)
root = argv[argv.index("--project-dir") + 1] if "--project-dir" in argv else None
env_path = Path(root) / ".env" if root else None
env_text = env_path.read_text(encoding="utf-8") if env_path and env_path.is_file() else None
with open(here / "stub-calls.jsonl", "a", encoding="utf-8") as log:
    log.write(json.dumps({"argv": argv, "executable": sys.executable, "cwd": os.getcwd(),
                          "env_text": env_text}) + "\\n")
if behaviour.get("sleep"):
    time.sleep(behaviour["sleep"])
key = behaviour.get("write_key")
if key and env_path is not None and env_path.is_file():
    out = []
    for line in env_path.read_text(encoding="utf-8").splitlines(keepends=True):
        if line.strip() == "CRUCIBLE_PROJECT_KEY=":
            line = "CRUCIBLE_PROJECT_KEY=" + key + line[len(line.rstrip("\\r\\n")):]
        out.append(line)
    env_path.write_text("".join(out), encoding="utf-8")
sys.stdout.write(behaviour.get("stdout", ""))
sys.stdout.flush()
sys.exit(behaviour.get("exit", 0))
'''


def client_envelope(ok: bool, *, warnings=(), **fields) -> str:
    """A ``project-create`` envelope in the real client's shape (``_emit_project_create`` through
    ``emit_axi``): ``verb``, ``ok``, ``tier``, ``events``, the result fields, ``context``, then
    ``warnings`` (``{code, detail}`` objects)."""
    axi = {"verb": "project-create", "ok": ok, "tier": "none", "events": []}
    axi.update(fields)
    axi["context"] = {"projectKey": fields["projectKey"]} if fields.get("projectKey") else {}
    axi["warnings"] = list(warnings)
    return encode({"axi": axi}) + "\n"


#: AC3: the stub's ``ok: true`` answer when it wrote the key.
REGISTERED_WRITTEN = client_envelope(
    True, projectKey=KEY, created=True, source="token", name=NAME,
    metadata={"PROJECT_TOKEN": TOKEN, "PROJECT_ACRONYM": ACRONYM}, envWritten="written",
    help=["project-meta --agent <id>"])

#: AC3 re-run: the stub's answer when ``.env`` already held the key.
REGISTERED_ALREADY_SET = client_envelope(
    True, projectKey=KEY, created=False, source="env", name=NAME,
    metadata={"PROJECT_TOKEN": TOKEN, "PROJECT_ACRONYM": ACRONYM}, envWritten="already-set",
    help=["project-meta --agent <id>"])

MISMATCH_ERROR = ("the project under the key that .env holds stores PROJECT_TOKEN other, "
                  "not --token regproj; project-create never replaces a project's token")
MISMATCH_HELP = ["re-run with --token other or empty the key line of .env",
                 "project-meta --agent <id> shows the stored token"]
#: AC4: a refusal with a code and two ``help`` lines (no projectKey or envWritten given).
TOKEN_MISMATCH = client_envelope(
    False, error=MISMATCH_ERROR, help=MISMATCH_HELP,
    warnings=[{"code": "project-token-mismatch", "detail": MISMATCH_ERROR}])

REFUSED_ERROR = "the board refused the request"
#: AC4: an ``ok: false`` envelope with no warnings, such as an unreachable board.
REFUSED = client_envelope(
    False, error=REFUSED_ERROR,
    help=["check the Crucible server is running or reachable", "project-create"])

#: AC4: ``ok: false`` after the project was settled; the key was still written.
REFUSED_AFTER_WRITE = client_envelope(
    False, projectKey=KEY, created=True, source="token", name=NAME, metadata=None,
    envWritten="written", error=REFUSED_ERROR,
    help=["check the Crucible server is running or reachable", "project-create"])

#: AC4: ``ok: true`` with an ``envWritten`` that is neither ``written`` nor ``already-set``.
KEY_NOT_WRITTEN = client_envelope(
    True, projectKey=KEY, created=True, source="token", name=NAME,
    metadata={"PROJECT_TOKEN": TOKEN, "PROJECT_ACRONYM": ACRONYM}, envWritten="not-asked",
    help=["project-meta --agent <id>"])


def _env_pairs(path: Path) -> list[tuple[str, str]]:
    """``(key, value)`` of every ``KEY=VALUE`` line of a rendered ``.env``, in file order, a
    double-quoted value unquoted."""
    return list(parse_env_file(path).items())


def _set_items(argv: list[str]) -> list[str]:
    """The value of every ``--set`` in ``argv``, in order."""
    return [argv[i + 1] for i, item in enumerate(argv) if item == "--set"]


class _RegisterSandbox(unittest.TestCase):
    """A per-test sandbox for an in-process ``init`` against a stub ``project-create`` client."""

    def setUp(self):
        self.root = Path(tempfile.mkdtemp(prefix="mdb-init-register-")).resolve()
        self.addCleanup(_rmtree, self.root)
        self.modelb_home = self.root / "modelb-home"
        self.modelb_home.mkdir()
        write_install_toml(str(self.modelb_home), harnesses=("pi",))
        self.home = self.root / "home"
        self.home.mkdir()
        self.agent_dir = make_agent_dir(self.root / "pi-agent", packages=[])
        self.xdg = self.root / "xdg"
        self.nm_home = self.root / "nm-home"
        self.nm_home.mkdir()
        self.stub_dir = self.home / ".crucible" / "stub"
        self.stub_dir.mkdir(parents=True)
        self.stub = self.stub_dir / STUB_FILE
        self.stub.write_text(STUB_SOURCE, encoding="utf-8")
        self.set_stub(stdout=REGISTERED_WRITTEN, write_key=KEY)
        self.target = self.root / "proj"
        #: The dates an ``init`` of this test ran on: each run's date before and after it, so a
        #: run that crosses midnight is still dated within the set.
        self.init_days: set[str] = set()

    # -- fixtures ----------------------------------------------------------------------------

    def write_manifest(self, clients: dict | None) -> None:
        """The sandbox manifest, its ``declaration_schema`` the fixture schema (so ``init``'s
        declaration step is unaffected), its ``clients`` exactly ``clients``; ``None`` removes
        the manifest."""
        manifest = self.home / ".crucible" / "crucible-clients.json"
        if clients is None:
            manifest.unlink(missing_ok=True)
            return
        write_declaration_manifest(self.home, declaration_schema_fixture())
        data = json.loads(manifest.read_text(encoding="utf-8"))
        data["clients"] = {key: str(path) for key, path in clients.items()}
        manifest.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")

    def set_stub(self, *, stdout: str = "", exit_code: int = 0, write_key: str | None = None,
                 sleep: float = 0) -> None:
        (self.stub_dir / "stub-behaviour.json").write_text(json.dumps(
            {"stdout": stdout, "exit": exit_code, "write_key": write_key, "sleep": sleep}),
            encoding="utf-8")

    def calls(self) -> list[dict]:
        log = self.stub_dir / "stub-calls.jsonl"
        if not log.is_file():
            return []
        return [json.loads(line) for line in log.read_text(encoding="utf-8").splitlines()
                if line.strip()]

    def init(self, *extra: str, target: Path | None = None, stacks: str = "python",
             repo_shape: str = "standalone", token: str = TOKEN,
             acronym: str = ACRONYM) -> tuple[int, dict, str]:
        """``modelb-axi --yes init …`` in process; ``(exit code, decoded axi, stderr)``."""
        env = dict(GIT_ISOLATION_ENV)
        env.update({"HOME": str(self.home), "XDG_DATA_HOME": str(self.xdg),
                    AGENT_DIR_ENV: str(self.agent_dir), NM_HOME_ENV: str(self.nm_home)})
        argv = ["--yes", "init", "--name", NAME, "--token", token, "--acronym", acronym,
                "--mode", "solo", "--repo-shape", repo_shape, "--stacks", stacks,
                "--owner", OWNER, "--target", str(target or self.target),
                "--modelb-home", str(self.modelb_home), *extra]
        out, err = io.StringIO(), io.StringIO()
        self.init_days.add(datetime.date.today().isoformat())
        with (mock.patch.dict(os.environ, env), mock.patch.object(sys, "stdin", io.StringIO("")),
              contextlib.redirect_stdout(out), contextlib.redirect_stderr(err)):
            try:
                rc = cli.main(argv)
            except SystemExit as exc:
                rc = exc.code if isinstance(exc.code, int) else 2
        self.init_days.add(datetime.date.today().isoformat())
        return rc, decode_axi(out.getvalue()), err.getvalue()

    def init_ok(self, *extra: str, **kwargs) -> tuple[dict, str]:
        rc, axi, err = self.init(*extra, **kwargs)
        self.assertEqual((rc, axi.get("ok")), (0, True),
                         f"§S2.2: init keeps ok: true and exit 0; axi={axi!r} stderr={err!r}")
        return axi, err

    # -- readings ----------------------------------------------------------------------------

    def setup_tasks(self, agents_md: str) -> tuple[str, str]:
        """The Setup section's registration task and its ``project-meta`` task: the task line
        naming ``project-meta``, and the task line directly before it (CR-MDB-057 §S3)."""
        tasks = [line for line in md_section(agents_md, "## Setup").splitlines()
                 if line.startswith(("- [ ] ", "- [x] "))]
        meta = [i for i, line in enumerate(tasks) if "project-meta" in line]
        self.assertEqual(len(meta), 1, f"one project-meta task in the Setup section: {tasks!r}")
        self.assertGreater(meta[0], 0, f"a registration task precedes project-meta: {tasks!r}")
        return tasks[meta[0] - 1], tasks[meta[0]]

    def assert_checked_and_dated(self, line: str, what: str) -> None:
        self.assertTrue(line.startswith("- [x] "), f"§S2.1: the {what} task is done: {line!r}")
        self.assertTrue(any(day in line for day in self.init_days),
                        f"§S2.1: the {what} task is dated: {line!r}")

    def assert_unchecked(self, line: str, what: str) -> None:
        self.assertTrue(line.startswith("- [ ] "), f"the {what} task stays unchecked: {line!r}")

    def assert_manual_tasks(self, axi: dict) -> None:
        """The not-registered Setup: both tasks unchecked, the key row present, the key empty."""
        registration, meta = self.setup_tasks(
            (self.target / "AGENTS.md").read_text(encoding="utf-8"))
        self.assert_unchecked(registration, "registration")
        self.assert_unchecked(meta, "project-meta")
        self.assertEqual([row.get("key") for row in axi.get("setup_required", [])],
                         ["CRUCIBLE_PROJECT_KEY"],
                         f"the CRUCIBLE_PROJECT_KEY row stays: {axi.get('setup_required')!r}")
        self.assertEqual(parse_env_file(self.target / ".env").get("CRUCIBLE_PROJECT_KEY"), "")

    def project_create_warnings(self, axi: dict) -> list[str]:
        return [w for w in axi.get("warnings", []) if "project-create" in w]

    def expected_argv(self, target: Path) -> list[str]:
        """§S1.4: the argv after the client, from the rendered root ``.env`` (its order is the
        registry's), every left-out, carried or empty key dropped."""
        sets = []
        for key, value in _env_pairs(target / ".env"):
            if key in LEFT_OUT or key in CARRIED or not value:
                continue
            sets += ["--set", f"{key}={value}"]
        return ["project-create", "--project-dir", str(target), "--name", NAME, "--token",
                TOKEN, "--acronym", ACRONYM, "--agent", ORCHESTRATOR, "--write-env", *sets]


def _rmtree(path: Path) -> None:
    shutil.rmtree(path, ignore_errors=True)


# --------------------------------------------------------------------------------------------
# AC1 — the call (§S1.1–§S1.4)
# --------------------------------------------------------------------------------------------

class InitRegisterCallTest(_RegisterSandbox):
    """AC1: ``init --register`` runs the manifest's client once, from the target, as
    ``[sys.executable, <client>, "project-create", …]``, with one ``--set`` per non-empty
    registry key but the four left out, in the registry's order."""

    def setUp(self):
        super().setUp()
        self.write_manifest({"python": self.stub})

    def test_register_runs_the_client_once_with_the_exact_project_create_argv(self):
        self.init_ok("--register")
        calls = self.calls()
        self.assertEqual(len(calls), 1, f"§S1.1: one registration; calls={calls!r}")
        call = calls[0]
        self.assertEqual(call["argv"][0], str(self.stub), "§S1.3: the manifest's client is run")
        self.assertEqual(call["argv"][1:], self.expected_argv(self.target))
        self.assertEqual(call["executable"], sys.executable, "§S1.4: run with sys.executable")
        self.assertEqual(Path(call["cwd"]).resolve(), self.target.resolve(),
                         "§S1.4: run from the target")

    def test_register_sets_the_resolved_values_unquoted_and_never_a_left_out_or_empty_key(self):
        self.init_ok("--register")
        (call,) = self.calls()
        sets = _set_items(call["argv"])
        self.assertIn(ADDRESS_ITEM, call["argv"], "§S1.4: the address is one unquoted item")
        for item in (f"PROJECT_NAME={NAME}", f"WORKFLOW_ORCHESTRATOR={ORCHESTRATOR}",
                     "ORCHESTRATION_MODE=solo", f"REPO_OWNER={OWNER}", "PROJECT_STACKS=python",
                     "SANDESH_PROJECT=RegProj", "KNOWLEDGE_CATEGORY=regproj-workflow",
                     ADDRESS_ITEM):
            self.assertEqual(sets.count(item), 1, f"§S1.4: --set {item} once; sets={sets!r}")
        set_keys = [item.partition("=")[0] for item in sets]
        for key in LEFT_OUT:
            self.assertNotIn(key, set_keys, f"§S1.4: {key} is left out; sets={sets!r}")
        self.assertEqual([item for item in sets if not item.partition("=")[2]], [],
                         "AC1: no --set has an empty value (RELEASE_TARGETS is empty here)")
        self.assertNotIn("--type", call["argv"], "§S1.4: no --type is given")

    def test_register_never_sets_a_carried_non_registry_key(self):
        self.target.mkdir()
        (self.target / ".env").write_text(
            "ARDUINO_CRUCIBLE_PROJECT_DIR=fw\nCRUCIBLE_MAVEN_DIR=svc\n", encoding="utf-8")
        self.init_ok("--register")
        env = parse_env_file(self.target / ".env")
        self.assertEqual((env.get("ARDUINO_CRUCIBLE_PROJECT_DIR"), env.get("CRUCIBLE_MAVEN_DIR")),
                         ("fw", "svc"), "precondition: init carried both keys over")
        (call,) = self.calls()
        set_keys = [item.partition("=")[0] for item in _set_items(call["argv"])]
        for key in CARRIED:
            self.assertNotIn(key, set_keys, f"§S1.4: carried {key} is not set")
        self.assertEqual(call["argv"][1:], self.expected_argv(self.target))

    def test_a_quarkus_project_runs_the_mvn_entry(self):
        self.write_manifest({"mvn": self.stub})
        self.init_ok("--register", stacks="quarkus")
        calls = self.calls()
        self.assertEqual(len(calls), 1, f"§S1.3: quarkus uses the mvn entry; calls={calls!r}")
        self.assertIn("PROJECT_STACKS=quarkus", _set_items(calls[0]["argv"]))

    def test_the_first_stack_whose_listed_client_file_is_present_is_used(self):
        self.write_manifest({"bun": self.stub_dir / "missing-client.py", "python": self.stub})
        self.init_ok("--register", stacks="bun,python")
        calls = self.calls()
        self.assertEqual(len(calls), 1, f"§S1.3: bun's file is absent, python's is used; {calls!r}")
        self.assertEqual(calls[0]["argv"][0], str(self.stub))

    def test_a_monorepo_registers_once_at_the_root(self):
        self.init_ok("--register", repo_shape="monorepo:svc")
        calls = self.calls()
        self.assertEqual(len(calls), 1, f"§S1.1: one registration, at the root; {calls!r}")
        argv = calls[0]["argv"]
        self.assertEqual(argv[argv.index("--project-dir") + 1], str(self.target))
        self.assertEqual(parse_env_file(self.target / "svc" / ".env").get(
            "CRUCIBLE_PROJECT_KEY", ""), "", "§S1.1: a sub-project's .env gets no key")

    def test_dry_run_runs_nothing_and_plans_the_argv_a_real_run_runs(self):
        real_target = self.root / "real"
        self.init_ok("--register", target=real_target)
        (real_call,) = self.calls()
        dry_target = self.root / "dry"
        axi, _err = self.init_ok("--register", "--dry-run", target=dry_target)
        self.assertEqual(len(self.calls()), 1, "§S1.1: under --dry-run nothing is called")
        planned = [str(dry_target) if item == str(real_target) else item
                   for item in real_call["argv"][1:]]
        self.assertEqual(axi.get("registration"),
                         {"planned": [sys.executable, str(self.stub), *planned]},
                         "§S1.1: registration is {planned: [<the argv §S1.4 would run>]}")
        self.assertFalse(dry_target.exists(), "--dry-run writes nothing")

    def test_register_refuses_a_token_the_client_cannot_take_before_any_write(self):
        rc, axi, err = self.init("--register", token="my_proj")
        self.assertEqual((rc, axi.get("ok")), (2, False), f"§S1.2: exit 2; stderr={err!r}")
        self.assertEqual(len([w for w in axi.get("warnings", []) if "my_proj" in w]), 1,
                         f"§S1.2: the refusal names the token; {axi.get('warnings')!r}")
        self.assertFalse(self.target.exists(), "§S1.2: nothing is written")
        self.assertEqual(self.calls(), [], "§S1.2: nothing is run")

    def test_register_refuses_an_acronym_the_client_cannot_take_before_any_write(self):
        rc, axi, err = self.init("--register", acronym="Foo")
        self.assertEqual((rc, axi.get("ok")), (2, False), f"§S1.2: exit 2; stderr={err!r}")
        self.assertEqual(len([w for w in axi.get("warnings", []) if "Foo" in w]), 1,
                         f"§S1.2: the refusal names the acronym; {axi.get('warnings')!r}")
        self.assertFalse(self.target.exists(), "§S1.2: nothing is written")
        self.assertEqual(self.calls(), [], "§S1.2: nothing is run")


# --------------------------------------------------------------------------------------------
# AC2 — no client (§S1.3)
# --------------------------------------------------------------------------------------------

class InitRegisterNoClientTest(_RegisterSandbox):
    """AC2: with no manifest, no entry or no file, ``init --register`` keeps ``ok: true`` and
    exit 0, gives one warning with Crucible's remediation, and leaves the manual Setup tasks."""

    def registration_warnings(self, axi: dict) -> list[str]:
        """Warnings carrying Crucible's remediation, the declaration step's own one aside (it
        gives one when the manifest is absent)."""
        return [w for w in axi.get("warnings", [])
                if CRUCIBLE_REMEDIATION in w and "declaration" not in w]

    def check_no_client(self) -> None:
        axi, _err = self.init_ok("--register")
        self.assertEqual(len(self.registration_warnings(axi)), 1,
                         f"§S1.3: one warning with the remediation; {axi.get('warnings')!r}")
        self.assertEqual(self.calls(), [], "§S1.3: no call")
        self.assert_manual_tasks(axi)

    def test_no_manifest_warns_once_and_leaves_the_manual_tasks(self):
        self.write_manifest(None)
        self.check_no_client()

    def test_no_entry_for_the_stack_warns_once_and_leaves_the_manual_tasks(self):
        self.write_manifest({"rust": self.stub})
        self.check_no_client()

    def test_a_listed_client_file_that_is_absent_warns_once_and_leaves_the_manual_tasks(self):
        self.write_manifest({"python": self.stub_dir / "missing-client.py"})
        self.check_no_client()


# --------------------------------------------------------------------------------------------
# AC3 — registered (§S2.1, §S2.3, §S2.4)
# --------------------------------------------------------------------------------------------

class InitRegisteredTest(_RegisterSandbox):
    """AC3: an ``ok: true`` envelope with ``envWritten: written`` (the stub writing the key)
    gives ``registration`` ``{projectKey, created, envWritten}``, both Setup tasks done and
    dated, no key row, and a committed ``AGENTS.md`` that holds them."""

    def setUp(self):
        super().setUp()
        self.write_manifest({"python": self.stub})

    def test_registered_run_reports_the_key_and_checks_both_setup_tasks(self):
        axi, err = self.init_ok("--register")
        self.assertEqual(axi.get("registration"),
                         {"projectKey": KEY, "created": True, "envWritten": "written"},
                         f"§S2.1: registration from the client's envelope; stderr={err!r}")
        self.assertEqual(parse_env_file(self.target / ".env").get("CRUCIBLE_PROJECT_KEY"), KEY)
        registration, meta = self.setup_tasks(
            (self.target / "AGENTS.md").read_text(encoding="utf-8"))
        self.assert_checked_and_dated(registration, "registration")
        self.assert_checked_and_dated(meta, "project-meta")
        self.assertNotIn("CRUCIBLE_PROJECT_KEY",
                         [row.get("key") for row in axi.get("setup_required", [])],
                         "§S2.1: the key row is left out of setup_required")

    def test_the_initial_commit_holds_the_registered_setup_section(self):
        axi, _err = self.init_ok("--register")
        self.assertEqual(axi.get("emitted", []).count("AGENTS.md"), 1,
                         f"§S2.4: emitted lists AGENTS.md once; {axi.get('emitted')!r}")
        committed = repo_git(self.target, "show", "HEAD:AGENTS.md")
        registration, meta = self.setup_tasks(committed)
        self.assert_checked_and_dated(registration, "committed registration")
        self.assert_checked_and_dated(meta, "committed project-meta")
        self.assertEqual(repo_git(self.target, "status", "--porcelain", "--", "AGENTS.md"), "",
                         "§S2.4: AGENTS.md is rendered for the outcome before the commit")

    def test_a_rerun_with_register_keeps_the_key_and_the_client_finds_it(self):
        self.target.mkdir()
        (self.target / ".env").write_text(f"CRUCIBLE_PROJECT_KEY={KEY}\n", encoding="utf-8")
        self.set_stub(stdout=REGISTERED_ALREADY_SET)
        axi, _err = self.init_ok("--register")
        (call,) = self.calls()
        self.assertEqual(parse_env_file_text(call["env_text"]).get("CRUCIBLE_PROJECT_KEY"), KEY,
                         "§S2.3: the .env the client reads holds the carried key")
        self.assertEqual(parse_env_file(self.target / ".env").get("CRUCIBLE_PROJECT_KEY"), KEY,
                         "§S2.3: the key is unchanged afterwards")
        self.assertEqual(axi.get("registration"),
                         {"projectKey": KEY, "created": False, "envWritten": "already-set"})

    def test_a_rerun_without_register_keeps_the_key(self):
        self.target.mkdir()
        (self.target / ".env").write_text(f"CRUCIBLE_PROJECT_KEY={KEY}\n", encoding="utf-8")
        axi, err = self.init_ok()
        self.assertEqual(self.calls(), [], "without --register nothing is run")
        self.assertEqual(parse_env_file(self.target / ".env").get("CRUCIBLE_PROJECT_KEY"), KEY,
                         "§S2.3: the key is carried over with or without --register")
        self.assertEqual(_registration_notes(err), [],
                         f"§S3.2: a carried key gives no note; stderr={err!r}")
        self.assertNotIn("CRUCIBLE_PROJECT_KEY",
                         [row.get("key") for row in axi.get("setup_required", [])],
                         "§S2.3: the key row follows .env after the writes")
        registration, meta = self.setup_tasks(repo_git(self.target, "show", "HEAD:AGENTS.md"))
        self.assert_checked_and_dated(registration, "committed registration")
        self.assert_unchecked(meta, "committed project-meta")


def parse_env_file_text(text: str | None) -> dict:
    """:func:`parse_env_file` over a recorded ``.env`` text (``{}`` for none)."""
    if text is None:
        return {}
    with tempfile.TemporaryDirectory(prefix="mdb-env-text-") as tmp:
        path = Path(tmp) / ".env"
        path.write_text(text, encoding="utf-8")
        return parse_env_file(path)


# --------------------------------------------------------------------------------------------
# AC4 — not registered (§S2.2)
# --------------------------------------------------------------------------------------------

class InitNotRegisteredTest(_RegisterSandbox):
    """AC4: a refusal, unreadable output, no output, a timeout, or a refusal after the key was
    written is a warning, never a failure: ``ok: true``, exit 0, one warning naming
    ``project-create`` and ``registration`` ``{error: <code>}``."""

    def setUp(self):
        super().setUp()
        self.write_manifest({"python": self.stub})

    def test_a_token_mismatch_warns_with_the_error_and_one_follow_up_per_help_line(self):
        self.set_stub(stdout=TOKEN_MISMATCH, exit_code=1)
        axi, _err = self.init_ok("--register")
        self.assertEqual(axi.get("registration"), {"error": "project-token-mismatch"})
        warnings = self.project_create_warnings(axi)
        self.assertEqual(len(warnings), 1, f"§S2.2: one warning; {axi.get('warnings')!r}")
        self.assertIn(MISMATCH_ERROR, warnings[0], "§S2.2: the warning carries the client's error")
        followups = axi.get("followups", [])
        self.assertEqual(len(followups), 2, f"§S2.2: one follow-up per help line; {followups!r}")
        for line, followup in zip(MISMATCH_HELP, followups, strict=True):
            self.assertIn(line, followup)
        self.assert_manual_tasks(axi)

    def test_output_that_does_not_decode_is_unreadable(self):
        self.set_stub(stdout="this is not an envelope\n<<<>>>\n")
        axi, _err = self.init_ok("--register")
        self.assertEqual(axi.get("registration"), {"error": "unreadable"})
        self.assertEqual(len(self.project_create_warnings(axi)), 1, f"{axi.get('warnings')!r}")
        self.assert_manual_tasks(axi)

    def test_a_client_that_exits_without_output_is_unreadable(self):
        self.set_stub(stdout="", exit_code=1)
        axi, _err = self.init_ok("--register")
        self.assertEqual(axi.get("registration"), {"error": "unreadable"})
        self.assertEqual(len(self.project_create_warnings(axi)), 1, f"{axi.get('warnings')!r}")
        self.assert_manual_tasks(axi)

    def test_a_refusal_without_warnings_is_refused(self):
        self.set_stub(stdout=REFUSED, exit_code=1)
        axi, _err = self.init_ok("--register")
        self.assertEqual(axi.get("registration"), {"error": "refused"})
        warnings = self.project_create_warnings(axi)
        self.assertEqual(len(warnings), 1, f"{axi.get('warnings')!r}")
        self.assertIn(REFUSED_ERROR, warnings[0])
        self.assert_manual_tasks(axi)

    def test_an_ok_answer_that_did_not_write_the_key_is_key_not_written(self):
        self.set_stub(stdout=KEY_NOT_WRITTEN)
        axi, _err = self.init_ok("--register")
        self.assertEqual(axi.get("registration"),
                         {"error": "key-not-written", "projectKey": KEY,
                          "envWritten": "not-asked"})
        warnings = self.project_create_warnings(axi)
        self.assertEqual(len(warnings), 1, f"{axi.get('warnings')!r}")
        self.assertIn("(key-not-written)", warnings[0])
        self.assert_manual_tasks(axi)

    def test_a_client_that_outlives_the_bound_is_a_timeout(self):
        self.set_stub(stdout=REGISTERED_WRITTEN, write_key=KEY, sleep=30)
        started = time.monotonic()
        with mock.patch.object(scaffold, "PROJECT_CREATE_TIMEOUT", 1):
            axi, _err = self.init_ok("--register")
        self.assertLess(time.monotonic() - started, 25, "§S1.4: the run is cut at the bound")
        self.assertEqual(len(self.calls()), 1, "the client was started")
        self.assertEqual(axi.get("registration"), {"error": "timeout"})
        self.assertEqual(len(self.project_create_warnings(axi)), 1, f"{axi.get('warnings')!r}")
        self.assert_manual_tasks(axi)

    def test_a_refusal_after_the_key_was_written_checks_only_the_key_task(self):
        self.set_stub(stdout=REFUSED_AFTER_WRITE, exit_code=1, write_key=KEY)
        axi, _err = self.init_ok("--register")
        self.assertEqual(axi.get("registration"),
                         {"error": "refused", "projectKey": KEY, "envWritten": "written"})
        self.assertEqual(parse_env_file(self.target / ".env").get("CRUCIBLE_PROJECT_KEY"), KEY,
                         "§S2.2: .env stays as project-create left it")
        registration, meta = self.setup_tasks(
            (self.target / "AGENTS.md").read_text(encoding="utf-8"))
        self.assert_checked_and_dated(registration, "registration")
        self.assert_unchecked(meta, "project-meta")
        self.assertNotIn("CRUCIBLE_PROJECT_KEY",
                         [row.get("key") for row in axi.get("setup_required", [])],
                         "§S2.2: the row follows .env after the call")


def _registration_notes(err: str) -> list[str]:
    """The stderr lines naming ``init --register``, other than a ``setup required`` row."""
    return [line for line in err.splitlines()
            if "init --register" in line.replace("`", "") and "setup required" not in line]


class RegistrationNoteTest(_RegisterSandbox):
    """CR-MDB-106 §S3.2 (AC5): ``init``'s stderr note names the routes, ``init --register`` and
    ``project-create … --write-env``, and is given only when the project is not registered."""

    def setUp(self):
        super().setUp()
        self.write_manifest({"python": self.stub})

    def test_a_failed_registration_gives_one_note_naming_the_routes(self):
        self.set_stub(stdout=REFUSED, exit_code=1)
        _axi, err = self.init_ok("--register")
        notes = _registration_notes(err)
        self.assertEqual(len(notes), 1, f"§S3.2: one registration note; stderr={err!r}")
        self.assertEqual(registration_route_findings(notes[0]), [], notes[0])
        self.assertEqual(retired_registration_words(err), [], f"stderr={err!r}")

    def test_a_registered_project_gets_no_note(self):
        _axi, err = self.init_ok("--register")
        self.assertEqual(parse_env_file(self.target / ".env").get("CRUCIBLE_PROJECT_KEY"), KEY)
        self.assertEqual(_registration_notes(err), [], f"§S3.2: no note; stderr={err!r}")
        self.assertEqual(retired_registration_words(err), [], f"§S3.2: no note; stderr={err!r}")


# --------------------------------------------------------------------------------------------
# AC7 — the real client parses the argv init builds
# --------------------------------------------------------------------------------------------

#: Run by a SEPARATE interpreter, never imported here. Loads the client named by argv[1],
#: replaces its ``cmd_project_create`` with a recorder and its ``_ops`` with one that records
#: and refuses (so nothing can reach a board), sets ``sys.argv`` to the client followed by
#: argv[2:], calls ``main()`` and prints the exit code, the recorded arguments and the number of
#: ``_ops`` calls as one JSON object.
_PARSE_PROGRAM = (
    "import importlib.util, json, sys\n"
    "spec = importlib.util.spec_from_file_location('python_client_register', sys.argv[1])\n"
    "client = importlib.util.module_from_spec(spec)\n"
    "spec.loader.exec_module(client)\n"
    "seen = {'args': None, 'ops': 0}\n"
    "def record(args):\n"
    "    seen['args'] = {k: v for k, v in vars(args).items() if k != 'func'}\n"
    "    return 0\n"
    "def no_ops(*a, **k):\n"
    "    seen['ops'] += 1\n"
    "    raise RuntimeError('nothing may reach a board')\n"
    "client.cmd_project_create = record\n"
    "client._ops = no_ops\n"
    "sys.argv = [sys.argv[1], *sys.argv[2:]]\n"
    "try:\n"
    "    client.main()\n"
    "    code = 0\n"
    "except SystemExit as exc:\n"
    "    code = exc.code\n"
    "sys.stdout.write('\\n' + json.dumps({'code': code, 'seen': seen}, default=list))\n"
)


class InstalledClientParsesTheRegisterArgvTest(_RegisterSandbox):
    """AC7: the argv ``init --register`` plans (its dry run's ``registration.planned``) is parsed
    by the installed python client's own ``main()`` into the flags and ``--set`` pairs it names.
    The client is found through ``~/.crucible/crucible-clients.json``; the test skips, naming the
    manifest, when it or the client is absent. Parsing only: nothing reaches a board."""

    @classmethod
    def setUpClass(cls):
        client, reason = installed_crucible_file("python")
        if client is None:
            raise unittest.SkipTest(reason)
        cls.client = client

    def test_the_installed_client_parses_every_flag_and_set_pair(self):
        self.write_manifest({"python": self.stub})
        axi, _err = self.init_ok("--register", "--dry-run")
        planned = (axi.get("registration") or {}).get("planned")
        if not isinstance(planned, list):
            self.fail(f"§S1.1: the dry run plans an argv; axi={axi!r}")
        result = subprocess.run(
            [sys.executable, "-B", "-c", _PARSE_PROGRAM, str(self.client), *planned[2:]],
            capture_output=True, text=True, timeout=60, cwd=self.root,
            stdin=subprocess.DEVNULL)
        answer = json.loads(result.stdout.strip().splitlines()[-1])
        self.assertEqual(answer["code"], 0, f"AC7: the client parses it; stderr={result.stderr!r}")
        self.assertEqual(answer["seen"]["ops"], 0, "AC7: nothing reaches a board")
        seen = answer["seen"]["args"]
        self.assertIsNotNone(seen, f"AC7: project-create was dispatched; {result.stderr!r}")
        sets = _set_items(planned)
        self.assertEqual(
            {name: seen.get(name) for name in ("cmd", "project_dir", "name", "token", "acronym",
                                               "agent", "write_env", "project_type")},
            {"cmd": "project-create", "project_dir": str(self.target), "name": NAME,
             "token": TOKEN, "acronym": ACRONYM, "agent": ORCHESTRATOR, "write_env": True,
             "project_type": "backend"},
            "AC7: the parsed flags (no --type: the board's default)")
        self.assertEqual(seen.get("meta_set"), [list(item.partition("=")[::2]) for item in sets],
                         "AC7: one parsed pair per --set, in order")
        self.assertIn(["SANDESH_ADDRESS", "Mainline - RegProj"], seen.get("meta_set") or [])


if __name__ == "__main__":
    unittest.main()
