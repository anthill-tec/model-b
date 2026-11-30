"""Model B trusts the project root on Pi (CR-MDB-095 §S2; was CR-MDB-037 §S4).

``project_trust.resolve_trust`` reports Pi's SAVED trust decision for a
directory — the entry for the directory or its closest ancestor in
``<agent-dir>/trust.json``, else ``defaultProjectTrust`` from
``<agent-dir>/settings.json`` (``ask`` when unset) — as ``trusted |
untrusted | ask | unknown``; an unreadable or unrecognised file gives
``unknown``, never a crash. Its unit tests call it directly.

``project_trust.trust_root(target, agent_dir, *, force_managed=False,
dry_run=False)`` (§S2.1–§S2.4) writes the root's key ``true`` under Pi's own
lock (the ``<agent-dir>/trust.json.lock`` directory, 10 attempts 20 ms apart)
where Pi would not already trust it, in Pi's written form, and never raises:
its outcomes are ``planned``, ``refused``, ``unchanged``, ``left`` and
``written``. ``init`` and ``agents`` run it when Pi is among the harnesses
and report ``trust`` and ``trust_write`` in their envelopes (§S2.5–§S2.6),
with §S2.7's warnings: exactly one names ``/trust`` in a run that emits
any. The scaffolded ``AGENTS.md`` capability section carries a
project-trust line with ``/trust``.

Isolation: every run pins ``HOME``, ``PI_CODING_AGENT_DIR``,
``MODELB_HOME``, ``XDG_DATA_HOME`` and ``NM_HOME`` to a throw-away sandbox,
and every writer call names a sandboxed agent dir; the real ``~/.pi``
(whose ``trust.json`` holds ``"/home/antonyj": false``) is never read or
written. A test that changes a directory's mode restores it in cleanup.

Stdlib only.
"""

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

from modelb_axi import project_trust
from tests._helpers import (
    decode_axi,
    deploy_hook_scripts,
    md_section,
    retired_trust_claims,
)
from tests.pi_capability_sandbox import (
    AGENT_DIR_ENV,
    NM_HOME_ENV,
    make_home,
    make_provisioned_agent_dir,
    write_settings,
)

REPO_ROOT = Path(__file__).resolve().parent.parent

_INIT_FLAGS = (
    "--name", "X", "--token", "xproj", "--acronym", "XP",
    "--mode", "solo", "--repo-shape", "standalone",
    "--stacks", "python", "--owner", "tester",
)

_TRUST_STATES = ("trusted", "untrusted", "ask", "unknown")

#: Pi's lock directory beside ``trust.json`` (§S2.3).
LOCK_NAME = "trust.json.lock"

#: The retry window: 10 attempts 20 ms apart, so at least nine 20 ms gaps.
RETRY_WINDOW_FLOOR_S = 0.15


def trust_warnings(axi: dict) -> list[str]:
    """Envelope warnings that name ``/trust``."""
    return [w for w in axi.get("warnings") or [] if "/trust" in str(w)]


def pi_form(entries: dict) -> bytes:
    """Pi's written form of ``trust.json`` (§S2.4): keys sorted, two-space
    indent, non-ASCII as is, a trailing newline, UTF-8."""
    text = json.dumps(dict(sorted(entries.items())), indent=2, ensure_ascii=False) + "\n"
    return text.encode("utf-8")


class _TrustSandbox(unittest.TestCase):
    """Per-test sandbox: HOME, PI_CODING_AGENT_DIR, MODELB_HOME,
    XDG_DATA_HOME, NM_HOME and a target at ``<root>/work/proj`` so both an
    exact and an ancestor entry can be written for it."""

    def setUp(self):
        self.root = Path(tempfile.mkdtemp(prefix="modelb-cr095-trust-")).resolve()
        self.addCleanup(shutil.rmtree, self.root, ignore_errors=True)
        self.home = make_home(self.root / "home", crucible_manifest=False)
        self.agent_dir = make_provisioned_agent_dir(self.root / "agent")
        self.modelb_home = self.root / "modelb-home"
        self.xdg = self.root / "xdg"
        self.xdg.mkdir()
        self.nm_home = self.root / "nm-home"
        self.nm_home.mkdir()
        self.work = self.root / "work"
        self.target = self.work / "proj"
        self.target.mkdir(parents=True)
        self.write_install_toml(("pi",))
        self.last_result: subprocess.CompletedProcess | None = None

    @property
    def trust_file(self) -> Path:
        return self.agent_dir / "trust.json"

    @property
    def lock_dir(self) -> Path:
        return self.agent_dir / LOCK_NAME

    def write_install_toml(self, harnesses) -> None:
        """``install.toml`` naming a sandbox store that holds every hook script
        (``deploy_hook_scripts``, CR-MDB-062 §S8)."""
        hooks_scripts_dir = deploy_hook_scripts(
            self.modelb_home / ".agents" / "hooks" / "scripts")
        harnesses_toml = ", ".join(f'"{h}"' for h in harnesses)
        self.modelb_home.mkdir(parents=True, exist_ok=True)
        (self.modelb_home / "install.toml").write_text(
            "[install]\n"
            'version = "0.1.0"\n'
            f"harnesses = [{harnesses_toml}]\n"
            'asset_root = "/tmp/does-not-matter-for-this-test"\n'
            f'hooks_scripts_dir = "{hooks_scripts_dir}"\n'
            "\n[deps]\nuv = \"present\"\n\n[files]\n",
            encoding="utf-8",
        )

    def write_trust(self, payload) -> bytes:
        """``<agent-dir>/trust.json``: a str verbatim, else JSON."""
        text = payload if isinstance(payload, str) else json.dumps(payload, indent=2) + "\n"
        self.trust_file.write_text(text, encoding="utf-8")
        return self.trust_file.read_bytes()

    def set_default_project_trust(self, value: str) -> None:
        settings = json.loads((self.agent_dir / "settings.json").read_text(encoding="utf-8"))
        settings["defaultProjectTrust"] = value
        write_settings(self.agent_dir, settings)

    def env(self) -> dict:
        env = dict(os.environ)
        existing_pp = env.get("PYTHONPATH", "")
        env["PYTHONPATH"] = str(REPO_ROOT) + (os.pathsep + existing_pp if existing_pp else "")
        env.update({
            "HOME": str(self.home),
            AGENT_DIR_ENV: str(self.agent_dir),
            "MODELB_HOME": str(self.modelb_home),
            "XDG_DATA_HOME": str(self.xdg),
            NM_HOME_ENV: str(self.nm_home),
        })
        for name in ("HOME", AGENT_DIR_ENV, "MODELB_HOME", "XDG_DATA_HOME", NM_HOME_ENV):
            self.assertTrue(env[name].startswith(str(self.root)), f"sandbox guard: {name}")
        return env

    def _ok_envelope(self, verb: str, result: subprocess.CompletedProcess) -> dict:
        self.last_result = result
        self.assertEqual(
            result.returncode, 0,
            f"§S2.6: `{verb}` must succeed whatever the trust step's outcome; "
            f"stdout={result.stdout!r} stderr={result.stderr!r}",
        )
        axi = decode_axi(result.stdout)
        self.assertIs(
            axi.get("ok"), True,
            f"§S2.6: a trust outcome never changes `ok`; {result.stdout!r}",
        )
        return axi

    def run_init(self, *, dry_run=False, target: Path | None = None, force_managed=False):
        post = ["--no-commit"] + (["--dry-run"] if dry_run else [])
        post += ["--force-managed"] if force_managed else []
        result = subprocess.run(
            [sys.executable, "-m", "modelb_axi", "--yes", "init", *_INIT_FLAGS,
             "--target", str(target or self.target),
             "--modelb-home", str(self.modelb_home), *post],
            capture_output=True, text=True, timeout=90,
            stdin=subprocess.DEVNULL, env=self.env(),
        )
        return self._ok_envelope("init", result)

    def run_agents(self, *, project: Path | None = None, force_managed=False):
        """``python3 -m modelb_axi --modelb-home <sandbox> agents`` from the
        project's root."""
        extra = ["--force-managed"] if force_managed else []
        result = subprocess.run(
            [sys.executable, "-m", "modelb_axi", "--modelb-home", str(self.modelb_home),
             "agents", *extra],
            cwd=str(project or self.target), capture_output=True, text=True, timeout=120,
            stdin=subprocess.DEVNULL, env=self.env(),
        )
        return self._ok_envelope("agents", result)

    def assert_no_trust_warning(self, axi: dict, why: str) -> None:
        self.assertEqual(trust_warnings(axi), [], f"§S2.7: {why}; warnings={axi.get('warnings')!r}")

    def assert_one_outcome_warning(self, axi: dict, state: str) -> str:
        """Exactly one ``/trust`` warning, the outcome's own (never
        ``UNTRUSTED_WARNING``), on stderr as well as in ``warnings[]``."""
        hits = trust_warnings(axi)
        self.assertEqual(
            len(hits), 1,
            f"§S2.7/AC4: exactly one warning names /trust; warnings={axi.get('warnings')!r}",
        )
        self.assertNotEqual(
            hits[0], project_trust.UNTRUSTED_WARNING.format(state=state),
            "§S2.7: UNTRUSTED_WARNING is emitted only when neither the `left` nor the "
            "`refused` warning was",
        )
        assert self.last_result is not None, "precondition: a verb ran"
        self.assertIn(
            hits[0], self.last_result.stderr,
            "§S2.7: the warning goes to stderr and the envelope's warnings[]",
        )
        return hits[0]


# ---------------------------------------------------------------------------
# The resolver (CR-MDB-037 §S4) — unit tests calling resolve_trust directly
# (§S4.3: the resolver keeps its own tests).
# ---------------------------------------------------------------------------

class ProjectTrustResolverTest(_TrustSandbox):
    """One test per saved-decision case; the file is byte-identical afterwards."""

    def resolve(self, target: Path | None = None) -> str:
        return project_trust.resolve_trust(target or self.target, self.agent_dir)

    def test_exact_true_entry_wins_over_an_ancestor_false(self):
        before = self.write_trust({str(self.work): False, str(self.target): True})
        self.assertEqual(self.resolve(), "trusted")
        self.assertEqual(self.trust_file.read_bytes(), before)

    def test_closest_ancestor_false_entry_is_untrusted(self):
        # The /home/antonyj shape: the CLOSEST ancestor decides, over a farther `true`.
        before = self.write_trust({str(self.root): True, str(self.work): False})
        self.assertEqual(self.resolve(), "untrusted")
        self.assertEqual(self.trust_file.read_bytes(), before)

    def test_no_entry_and_no_setting_is_ask(self):
        self.write_trust({str(self.root / "elsewhere"): True})
        self.assertEqual(self.resolve(), "ask")

    def test_string_prefix_that_is_not_an_ancestor_does_not_decide(self):
        # `<root>/wo` is a string prefix of `<root>/work/proj` but not an
        # ancestor directory: it must not match.
        self.write_trust({str(self.root / "wo"): False, str(self.work / "pr"): True})
        self.assertEqual(self.resolve(), "ask", "ancestry is by path component")

    def test_default_project_trust_always_is_trusted(self):
        self.write_trust({str(self.root / "elsewhere"): False})
        self.set_default_project_trust("always")
        self.assertEqual(self.resolve(), "trusted")

    def test_default_project_trust_never_is_untrusted(self):
        self.set_default_project_trust("never")
        self.assertEqual(self.resolve(), "untrusted")

    def test_malformed_trust_json_is_unknown_without_crashing(self):
        before = self.write_trust('{"/tmp": tru\n')
        self.assertEqual(self.resolve(), "unknown")
        self.assertEqual(self.trust_file.read_bytes(), before)

    def test_a_value_outside_true_false_null_is_unknown(self):
        self.write_trust({str(self.target): "yes"})
        self.assertEqual(self.resolve(), "unknown")

    def test_a_leading_byte_order_mark_is_read(self):
        self.trust_file.write_bytes(b"\xef\xbb\xbf" + pi_form({str(self.target): True}))
        self.assertEqual(self.resolve(), "trusted")


# ---------------------------------------------------------------------------
# §S2.1–§S2.4 / AC3 — the writer's outcomes, each in a sandboxed agent dir
# ---------------------------------------------------------------------------

class TrustRootWriterTest(_TrustSandbox):
    """AC3 — every outcome of ``trust_root``, called in process against a
    sandboxed agent dir (MIGRATED, §S4.3, from "§S4: Model B never edits
    trust.json": the writer now writes, in exactly one outcome)."""

    def trust_root(self, target: Path | None = None, agent_dir: Path | None = None, **kw):
        # trust_root is CR-MDB-095 §S2.1's new writer (RED: absent until GREEN).
        writer = getattr(project_trust, "trust_root")
        return writer(target or self.target, agent_dir or self.agent_dir, **kw)

    @property
    def key(self) -> str:
        return str(self.target.resolve())

    def chmod_restored(self, path: Path, mode: int) -> None:
        """``chmod`` ``path`` to ``mode`` and restore its mode in cleanup."""
        original = path.stat().st_mode & 0o7777
        path.chmod(mode)
        self.addCleanup(path.chmod, original)

    def hold_lock(self, *, age_s: float | None = None) -> Path:
        """A lock directory Model B did not create; ``age_s`` back-dates its mtime."""
        self.lock_dir.mkdir()
        if age_s is not None:
            past = time.time() - age_s
            os.utime(self.lock_dir, (past, past))
        return self.lock_dir

    # ------------------------------------------------------------- written ----

    def test_no_trust_json_is_written_holding_exactly_the_root_in_pis_form(self):
        self.assertFalse(self.trust_file.exists(), "precondition: no trust.json")
        result = self.trust_root()
        self.assertEqual(result, {"trust_write": "written", "trust": "trusted"},
                         "§S2.1: `written` carries the outcome and the state, no reason")
        self.assertEqual(self.trust_file.read_bytes(), pi_form({self.key: True}),
                         "AC3: the file holds exactly {root: true} in Pi's form")
        self.assertFalse(self.lock_dir.exists(), "§S2.3: the lock is released")

    def test_an_ancestor_false_is_written_and_the_ancestor_entry_stays(self):
        self.write_trust({str(self.work): False})
        result = self.trust_root()
        self.assertEqual((result["trust_write"], result["trust"]), ("written", "trusted"))
        self.assertEqual(self.trust_file.read_bytes(),
                         pi_form({str(self.work): False, self.key: True}),
                         "AC3: the parent's entry stays, the root's key is added")

    def test_default_project_trust_never_with_no_entry_is_written(self):
        self.set_default_project_trust("never")
        result = self.trust_root()
        self.assertEqual((result["trust_write"], result["trust"]), ("written", "trusted"))
        self.assertEqual(self.trust_file.read_bytes(), pi_form({self.key: True}))

    def test_a_null_entry_and_unrelated_entries_survive_a_written_step(self):
        entries = {str(self.root / "zeta"): True, str(self.target): None,
                   str(self.root / "alpha"): False, str(self.root / "mid"): None}
        self.write_trust(entries)
        result = self.trust_root()
        self.assertEqual(result["trust_write"], "written",
                         "§S2.1: a null root entry is no decision, so the root is written")
        self.assertEqual(self.trust_file.read_bytes(),
                         pi_form({**entries, self.key: True}),
                         "§S2.4: every other entry, nulls included, is kept as it was")

    def test_the_written_file_is_pis_form_keys_sorted_two_space_indent_trailing_newline(self):
        # Entries out of order, compact, no trailing newline: the write re-forms them.
        self.write_trust(json.dumps({str(self.root / "z"): True, str(self.root / "a"): False}))
        self.trust_root()
        text = self.trust_file.read_text(encoding="utf-8")
        self.assertEqual(text.encode("utf-8"), pi_form(
            {str(self.root / "z"): True, str(self.root / "a"): False, self.key: True}))
        keys = list(json.loads(text))
        self.assertEqual(keys, sorted(keys), "keys sorted")
        self.assertTrue(text.endswith("}\n") and not text.endswith("\n\n"), "one trailing newline")
        self.assertIn(f'\n  "{self.key}": true', text, "two-space indent")

    def test_after_written_resolve_trust_returns_trusted(self):
        self.assertEqual(project_trust.resolve_trust(self.target, self.agent_dir), "ask",
                         "precondition: no saved decision")
        self.assertEqual(self.trust_root()["trust_write"], "written")
        self.assertEqual(project_trust.resolve_trust(self.target, self.agent_dir), "trusted")

    def test_the_write_happens_under_the_lock_through_a_temporary_file_beside_it(self):
        seen = []
        real_replace = os.replace

        def spy(src, dst, *args, **kwargs):
            seen.append((Path(os.fspath(src)), Path(os.fspath(dst)), self.lock_dir.is_dir()))
            return real_replace(src, dst, *args, **kwargs)

        names_before = {p.name for p in self.agent_dir.iterdir()}
        with mock.patch("os.replace", side_effect=spy):
            result = self.trust_root()
        self.assertEqual(result["trust_write"], "written")
        writes = [entry for entry in seen if entry[1] == self.trust_file]
        self.assertEqual(len(writes), 1, f"§S2.4: one os.replace onto trust.json; {seen!r}")
        src, _dst, locked = writes[0]
        self.assertEqual(src.parent, self.agent_dir, "§S2.4: the temporary file is beside it")
        self.assertTrue(locked, "§S2.3/§S2.4: the write happens while the lock directory is held")
        self.assertEqual({p.name for p in self.agent_dir.iterdir()},
                         names_before | {"trust.json"},
                         "no temporary file or lock is left behind")

    def test_an_existing_file_keeps_its_mode(self):
        self.write_trust({str(self.root / "other"): True})
        self.trust_file.chmod(0o640)
        self.assertEqual(self.trust_root()["trust_write"], "written")
        self.assertEqual(self.trust_file.stat().st_mode & 0o777, 0o640, "§S2.4: the mode is kept")

    def test_an_agent_dir_that_does_not_exist_is_created_and_written(self):
        agent_dir = self.root / "absent" / "pi-agent"
        result = self.trust_root(agent_dir=agent_dir)
        self.assertEqual((result["trust_write"], result["trust"]), ("written", "trusted"))
        self.assertTrue(agent_dir.is_dir(), "§S2.3: the agent dir is created when absent")
        self.assertEqual((agent_dir / "trust.json").read_bytes(), pi_form({self.key: True}))
        self.assertFalse((agent_dir / LOCK_NAME).exists())

    def test_a_trust_json_with_a_leading_byte_order_mark_is_written(self):
        other = str(self.root / "other")
        self.trust_file.write_bytes(b"\xef\xbb\xbf" + pi_form({other: True}))
        result = self.trust_root()
        self.assertEqual(result["trust_write"], "written",
                         f"§S2.4: the byte-order mark is stripped before parsing; {result!r}")
        self.assertEqual(self.trust_file.read_bytes(), pi_form({other: True, self.key: True}),
                         "§S2.4: written in Pi's form, without the mark")

    def test_a_target_reached_through_a_symlink_is_keyed_by_its_resolved_path(self):
        link = self.work / "link-to-proj"
        link.symlink_to(self.target, target_is_directory=True)
        result = self.trust_root(target=link)
        self.assertEqual(result["trust_write"], "written")
        self.assertEqual(self.trust_file.read_bytes(), pi_form({str(self.target): True}),
                         "§S2.2: the key is str(Path(target).resolve()), never the link's path")
        self.assertEqual(project_trust.resolve_trust(link, self.agent_dir), "trusted")

    def test_a_non_ascii_root_is_written_as_is(self):
        target = self.work / "prøjekt-ü-東京"
        target.mkdir()
        self.assertEqual(self.trust_root(target=target)["trust_write"], "written")
        raw = self.trust_file.read_bytes()
        self.assertEqual(raw, pi_form({str(target): True}))
        self.assertIn("prøjekt-ü-東京".encode(), raw, "§S2.4: non-ASCII written as is")
        self.assertNotIn(b"\\u", raw, "§S2.4: no \\u escape")

    def test_a_symlinked_trust_json_stays_a_link_and_its_target_holds_the_entry(self):
        elsewhere = self.root / "elsewhere"
        elsewhere.mkdir()
        real = elsewhere / "real-trust.json"
        other = str(self.root / "other")
        real.write_bytes(pi_form({other: False}))
        real.chmod(0o640)
        self.trust_file.symlink_to(real)
        result = self.trust_root()
        self.assertEqual(result["trust_write"], "written")
        self.assertTrue(self.trust_file.is_symlink(), "§S2.4: the link stays a link")
        self.assertEqual(os.readlink(self.trust_file), str(real), "the link still names its target")
        self.assertEqual(real.read_bytes(), pi_form({other: False, self.key: True}),
                         "§S2.4: the write goes to the link's resolved target")
        self.assertEqual(real.stat().st_mode & 0o777, 0o640, "§S2.4: its mode is kept")
        self.assertEqual([p.name for p in elsewhere.iterdir()], ["real-trust.json"],
                         "§S2.4: the temporary file beside the target is gone")

    def test_a_lock_released_inside_the_retry_window_is_taken_and_written(self):
        self.hold_lock()
        timer = threading.Timer(0.04, os.rmdir, [self.lock_dir])
        timer.start()
        self.addCleanup(timer.cancel)
        result = self.trust_root()
        timer.join()
        self.assertEqual(result["trust_write"], "written",
                         f"§S2.3: the lock is retried while it exists; {result!r}")
        self.assertFalse(self.lock_dir.exists(), "§S2.3: Model B releases its own lock")

    def test_a_failed_lock_release_is_not_an_error(self):
        with mock.patch("os.rmdir", side_effect=OSError(16, "Device or resource busy")):
            result = self.trust_root()
        self.addCleanup(lambda: self.lock_dir.exists() and os.rmdir(self.lock_dir))
        self.assertEqual((result["trust_write"], result["trust"]), ("written", "trusted"),
                         "§S2.1: a failed lock release is not an error; the outcome stands")
        self.assertEqual(self.trust_file.read_bytes(), pi_form({self.key: True}))

    def test_root_own_false_with_force_managed_is_written(self):
        self.write_trust({str(self.target): False})
        result = self.trust_root(force_managed=True)
        self.assertEqual((result["trust_write"], result["trust"]), ("written", "trusted"))
        self.assertEqual(self.trust_file.read_bytes(), pi_form({self.key: True}))

    # ------------------------------------------------------- unchanged / left ----

    def test_an_ancestor_true_is_unchanged_and_byte_identical(self):
        before = self.write_trust({str(self.work): True})
        result = self.trust_root()
        self.assertEqual((result["trust_write"], result["trust"]), ("unchanged", "trusted"))
        self.assertEqual(self.trust_file.read_bytes(), before)
        self.assertFalse(self.lock_dir.exists(), "§S2.3: the lock is released")

    def test_default_project_trust_always_with_no_entry_is_unchanged(self):
        before = self.write_trust({str(self.root / "elsewhere"): False})
        self.set_default_project_trust("always")
        result = self.trust_root()
        self.assertEqual((result["trust_write"], result["trust"]), ("unchanged", "trusted"))
        self.assertEqual(self.trust_file.read_bytes(), before)

    def test_a_byte_order_marked_file_already_trusting_the_root_is_unchanged(self):
        self.trust_file.write_bytes(b"\xef\xbb\xbf" + pi_form({str(self.target): True}))
        before = self.trust_file.read_bytes()
        result = self.trust_root()
        self.assertEqual((result["trust_write"], result["trust"]), ("unchanged", "trusted"))
        self.assertEqual(self.trust_file.read_bytes(), before, "byte-identical, mark kept")

    def test_root_own_false_is_left_byte_identical(self):
        before = self.write_trust({str(self.target): False})
        result = self.trust_root()
        self.assertEqual((result["trust_write"], result["trust"]), ("left", "untrusted"))
        self.assertEqual(self.trust_file.read_bytes(), before)
        self.assertFalse(self.lock_dir.exists(), "§S2.3: the lock is released")

    # ------------------------------------------------------------- refused ----

    def assert_refused(self, result: dict, before: bytes | None, fault: str) -> str:
        self.assertEqual(result.get("trust_write"), "refused", f"{fault}; {result!r}")
        reason = result.get("reason")
        self.assertIsInstance(reason, str, f"§S2.1: `refused` carries a reason; {result!r}")
        reason = str(reason)
        self.assertTrue(reason.strip(), "the reason is not empty")
        if before is not None:
            self.assertEqual(self.trust_file.read_bytes(), before, "byte-identical")
        return reason

    def test_malformed_json_is_refused_naming_the_parse_fault(self):
        before = self.write_trust('{"/tmp": tru\n')
        result = self.trust_root()
        reason = self.assert_refused(result, before, "malformed JSON")
        self.assertRegex(reason, r"(?i)pars|decod|json", "the reason names the parse fault")
        self.assertEqual(result["trust"], "unknown")

    def test_a_json_array_is_refused_naming_that_it_is_not_an_object(self):
        before = self.write_trust([str(self.target)])
        reason = self.assert_refused(self.trust_root(), before, "a JSON array")
        self.assertRegex(reason, r"(?i)object", "the reason says it is not a JSON object")

    def test_a_value_yes_is_refused_naming_the_bad_value(self):
        before = self.write_trust({str(self.target): "yes"})
        reason = self.assert_refused(self.trust_root(), before, 'a value "yes"')
        self.assertRegex(reason, r"(?i)true|false|null|value",
                         "the reason names the value other than true/false/null")

    def test_the_three_parse_faults_give_three_different_reasons(self):
        reasons = []
        for payload in ('{"/tmp": tru\n', [str(self.target)], {str(self.target): "yes"}):
            self.write_trust(payload)
            reasons.append(self.trust_root().get("reason"))
        self.assertEqual(len(set(reasons)), 3, f"§S2.1: `reason` names which; {reasons!r}")

    def test_a_trust_json_that_is_a_directory_is_refused(self):
        self.trust_file.mkdir()
        result = self.trust_root()
        self.assert_refused(result, None, "trust.json cannot be read")
        self.assertTrue(self.trust_file.is_dir(), "nothing was replaced")
        self.assertFalse(self.lock_dir.exists(), "§S2.3: the lock is released")

    def test_a_lock_held_for_the_whole_retry_window_is_refused_and_left_in_place(self):
        before = self.write_trust({str(self.root / "other"): True})
        self.hold_lock()
        started = time.monotonic()
        result = self.trust_root()
        elapsed = time.monotonic() - started
        reason = self.assert_refused(result, before, "the lock stays held")
        self.assertRegex(reason, r"(?i)lock", "§S2.1: the reason says the lock stays held")
        self.assertNotRegex(reason, r"(?i)left behind",
                            "a fresh lock does not look left behind")
        self.assertTrue(self.lock_dir.is_dir(),
                        "§S2.3: a lock directory Model B did not create is never removed")
        self.assertGreaterEqual(elapsed, RETRY_WINDOW_FLOOR_S,
                                "§S2.3: 10 attempts 20 ms apart before refusing")
        self.assertLess(elapsed, 5.0, "bounded: no wait beyond the retry window")

    def test_a_lock_older_than_10_s_is_refused_saying_it_looks_left_behind(self):
        before = self.write_trust({str(self.root / "other"): True})
        self.hold_lock(age_s=60)
        reason = self.assert_refused(self.trust_root(), before, "an old lock stays held")
        self.assertRegex(reason, r"(?i)left behind", "§S2.1: it looks left behind")
        self.assertRegex(reason, r"(?i)start\w*\b.*\bPi\b|\bPi\b.*\bstart",
                         "§S2.1: starting Pi in the project clears it")
        self.assertTrue(self.lock_dir.is_dir(), "§S2.3/non-goals: no stale-lock reclaim")

    def test_an_unwritable_agent_dir_is_refused_naming_the_error_without_raising(self):
        before = self.write_trust({str(self.root / "other"): True})
        self.chmod_restored(self.agent_dir, 0o500)
        try:
            result = self.trust_root()
        except Exception as exc:  # noqa: BLE001 — §S2.1: it never raises
            self.fail(f"§S2.1: trust_root never raises; got {exc!r}")
        reason = self.assert_refused(result, before, "an unwritable agent dir")
        self.assertRegex(reason, r"(?i)permission denied", "the reason names the OSError")
        self.assertFalse(self.lock_dir.exists(), "no lock left behind")
        self.assertEqual(result["trust"], "ask")

    def test_a_file_where_the_agent_dir_should_be_is_refused_without_raising(self):
        agent_file = self.root / "not-a-dir"
        agent_file.write_text("x\n", encoding="utf-8")
        try:
            result = self.trust_root(agent_dir=agent_file)
        except Exception as exc:  # noqa: BLE001 — §S2.1: it never raises
            self.fail(f"§S2.1: trust_root never raises; got {exc!r}")
        self.assertEqual(result.get("trust_write"), "refused", f"{result!r}")
        self.assertTrue(result.get("reason"), "a refused outcome carries a reason")
        self.assertEqual(agent_file.read_text(encoding="utf-8"), "x\n")

    # ------------------------------------------------------------- planned ----

    def test_dry_run_is_planned_and_creates_no_file_and_no_lock(self):
        result = self.trust_root(dry_run=True)
        self.assertEqual((result.get("trust_write"), result.get("trust")), ("planned", "ask"),
                         f"§S2.1: `trust` is resolve_trust's state; {result!r}")
        self.assertFalse(self.trust_file.exists(), "§S2.1: nothing is written")
        self.assertFalse(self.lock_dir.exists(), "§S2.1: no lock is taken")

    def test_dry_run_leaves_a_root_own_false_byte_identical_and_reports_untrusted(self):
        before = self.write_trust({str(self.target): False})
        result = self.trust_root(dry_run=True, force_managed=True)
        self.assertEqual((result.get("trust_write"), result.get("trust")), ("planned", "untrusted"))
        self.assertEqual(self.trust_file.read_bytes(), before)

    def test_dry_run_takes_no_lock_so_a_held_lock_does_not_delay_it(self):
        self.hold_lock()
        started = time.monotonic()
        result = self.trust_root(dry_run=True)
        elapsed = time.monotonic() - started
        self.assertEqual(result.get("trust_write"), "planned", f"planned is decided first; {result!r}")
        self.assertLess(elapsed, RETRY_WINDOW_FLOOR_S, "§S2.1: no lock is waited for")
        self.assertTrue(self.lock_dir.is_dir())


# ---------------------------------------------------------------------------
# §S2.5 / §S2.7 / AC4 — init (MIGRATED §S4.3: the init-driven cases)
# ---------------------------------------------------------------------------

class ProjectTrustResolutionTest(_TrustSandbox):
    """AC4 — ``init`` with Pi runs the trust step; one test per saved-decision
    case, against a sandboxed ``PI_CODING_AGENT_DIR``."""

    def test_exact_true_entry_is_trusted_unchanged_and_does_not_warn(self):
        # The exact entry wins over a less specific (ancestor) `false`.
        before = self.write_trust({str(self.work): False, str(self.target): True})
        axi = self.run_init()
        self.assertEqual((axi.get("trust"), axi.get("trust_write")), ("trusted", "unchanged"),
                         f"axi={axi!r}")
        self.assert_no_trust_warning(axi, "trusted gives no /trust warning")
        self.assertEqual(self.trust_file.read_bytes(), before)

    def test_closest_ancestor_false_entry_is_written_trusted_without_warning(self):
        # MIGRATED (CR-MDB-095 §S4.3), was
        # test_closest_ancestor_false_entry_is_untrusted_and_warns: the /home/antonyj
        # shape — a false entry on an ancestor — is no longer left; the root is written.
        self.write_trust({str(self.root): True, str(self.work): False})
        axi = self.run_init()
        self.assertEqual((axi.get("trust"), axi.get("trust_write")), ("trusted", "written"),
                         f"axi={axi!r}")
        self.assert_no_trust_warning(axi, "a written root gives no /trust warning")
        self.assertEqual(self.trust_file.read_bytes(), pi_form(
            {str(self.root): True, str(self.work): False, str(self.target): True}))

    def test_no_entry_and_no_setting_is_written_and_trusted(self):
        # MIGRATED (CR-MDB-095 §S4.3), was test_no_entry_and_no_setting_is_ask_and_warns.
        elsewhere = str(self.root / "elsewhere")
        self.write_trust({elsewhere: True})
        axi = self.run_init()
        self.assertEqual((axi.get("trust"), axi.get("trust_write")), ("trusted", "written"),
                         f"axi={axi!r}")
        self.assert_no_trust_warning(axi, "a written root gives no /trust warning")
        self.assertEqual(self.trust_file.read_bytes(),
                         pi_form({elsewhere: True, str(self.target): True}))

    def test_string_prefix_that_is_not_an_ancestor_does_not_decide_so_the_root_is_written(self):
        # MIGRATED (CR-MDB-095 §S4.3), was
        # test_string_prefix_that_is_not_an_ancestor_does_not_decide: `<root>/wo` is a
        # string prefix of `<root>/work/proj` but not an ancestor, so nothing decides for
        # the root and it is written.
        self.write_trust({str(self.root / "wo"): False, str(self.work / "pr"): True})
        axi = self.run_init()
        self.assertEqual((axi.get("trust"), axi.get("trust_write")), ("trusted", "written"),
                         f"ancestry is by path component; axi={axi!r}")
        self.assert_no_trust_warning(axi, "a written root gives no /trust warning")

    def test_default_project_trust_always_is_trusted_unchanged(self):
        before = self.write_trust({str(self.root / "elsewhere"): False})
        self.set_default_project_trust("always")
        axi = self.run_init()
        self.assertEqual((axi.get("trust"), axi.get("trust_write")), ("trusted", "unchanged"),
                         f"axi={axi!r}")
        self.assert_no_trust_warning(axi, "trusted gives no /trust warning")
        self.assertEqual(self.trust_file.read_bytes(), before)

    def test_root_own_false_is_left_with_exactly_one_left_warning(self):
        before = self.write_trust({str(self.target): False})
        axi = self.run_init()
        self.assertEqual((axi.get("trust"), axi.get("trust_write")), ("untrusted", "left"),
                         f"axi={axi!r}")
        warning = self.assert_one_outcome_warning(axi, "untrusted")
        self.assertIn("--force-managed", warning,
                      "§S2.7: the `left` warning names re-running with --force-managed")
        self.assertEqual(self.trust_file.read_bytes(), before)

    def test_root_own_false_with_force_managed_is_written_without_warning(self):
        self.write_trust({str(self.target): False})
        axi = self.run_init(force_managed=True)
        self.assertEqual((axi.get("trust"), axi.get("trust_write")), ("trusted", "written"),
                         f"axi={axi!r}")
        self.assert_no_trust_warning(axi, "a written root gives no /trust warning")
        self.assertEqual(self.trust_file.read_bytes(), pi_form({str(self.target): True}))

    def test_malformed_trust_json_is_refused_ok_with_exactly_one_refused_warning(self):
        before = self.write_trust('{"/tmp": tru\n')
        axi = self.run_init()
        self.assertEqual((axi.get("trust"), axi.get("trust_write")), ("unknown", "refused"),
                         f"axi={axi!r}")
        warning = self.assert_one_outcome_warning(axi, "unknown")
        self.assertIn("trust.json", warning, "§S2.7: the refused warning names trust.json")
        self.assertEqual(self.trust_file.read_bytes(), before)

    def test_a_held_lock_is_refused_and_init_still_exits_0_with_ok_true(self):
        before = self.write_trust({str(self.root / "other"): True})
        self.lock_dir.mkdir()
        axi = self.run_init()  # asserts exit 0 and ok true (§S2.6)
        self.assertEqual((axi.get("trust"), axi.get("trust_write")), ("ask", "refused"),
                         f"axi={axi!r}")
        self.assert_one_outcome_warning(axi, "ask")
        self.assertEqual(self.trust_file.read_bytes(), before)
        self.assertTrue(self.lock_dir.is_dir(), "a lock Model B did not take is never removed")


class ProjectTrustFieldPresenceTest(_TrustSandbox):
    """§S2.5 / AC4 — a Pi ``init`` reports ``trust`` and ``trust_write``
    whether or not it writes under ``.pi/extensions/``: its ``--dry-run``
    reports ``planned``, writes nothing and emits no trust warning. (MIGRATED §S4.3: the dry run
    reported no field. The no-Pi half is retired by CR-MDB-031 §S1: the
    roster is Pi alone.)"""

    def test_a_pi_init_and_its_dry_run_both_report_trust_and_trust_write(self):
        axi = self.run_init()
        self.assertIn(axi.get("trust"), _TRUST_STATES,
                      f"§S2.5: a Pi init reports trust; axi={axi!r}")
        self.assertEqual(axi.get("trust_write"), "written", f"axi={axi!r}")

        self.trust_file.unlink()
        dry_target = self.work / "dry"
        dry_target.mkdir()
        dry = self.run_init(dry_run=True, target=dry_target)
        self.assertEqual((dry.get("trust"), dry.get("trust_write")), ("ask", "planned"),
                         f"§S2.1/AC4: --dry-run reports planned; {dry!r}")
        self.assertFalse(self.trust_file.exists(), "AC4: --dry-run writes nothing")
        self.assertFalse(self.lock_dir.exists(), "AC4: --dry-run takes no lock")
        self.assertEqual(list(dry_target.iterdir()), [], "--dry-run writes nothing in the target")

    def test_a_dry_run_whose_state_is_ask_or_untrusted_is_planned_and_emits_no_trust_warning(self):
        # §S2.7/AC4 (ruled 2026-11-30 at cycle 329): a dry run (`planned`) emits no trust
        # warning — the run it previews would write the trust — so neither the envelope's
        # warnings[] nor stderr names /trust, UNTRUSTED_WARNING included.
        cases = (
            ("ask", {str(self.root / "other"): True}),
            ("untrusted", {str(self.work): False}),  # an ancestor's false: the run writes
        )
        for state, saved in cases:
            with self.subTest(state=state):
                before = self.write_trust(saved)
                dry = self.run_init(dry_run=True)
                self.assertEqual((dry.get("trust"), dry.get("trust_write")), (state, "planned"),
                                 f"§S2.1/AC4: --dry-run reports planned; {dry!r}")
                self.assert_no_trust_warning(dry, "a dry run (`planned`) names no /trust")
                assert self.last_result is not None, "precondition: init ran"
                self.assertNotIn("/trust", self.last_result.stderr,
                                 "§S2.7: a dry run prints no trust warning on stderr")
                self.assertEqual(self.trust_file.read_bytes(), before,
                                 "AC4: --dry-run writes nothing")
                self.assertFalse(self.lock_dir.exists(), "AC4: --dry-run takes no lock")


# ---------------------------------------------------------------------------
# §S2.6 / §S2.7 / AC4 — modelb-axi agents
# ---------------------------------------------------------------------------

class AgentsVerbTrustStepTest(_TrustSandbox):
    """AC4 — ``modelb-axi agents`` with Pi among the installation's harnesses
    runs the trust step: its envelope gains ``trust`` and ``trust_write``."""

    def setUp(self):
        super().setUp()
        self.run_init()  # scaffolds the project (its .env records PROJECT_STACKS)

    def test_a_root_without_a_decision_is_written(self):
        self.write_trust({str(self.root / "other"): None})
        axi = self.run_agents()
        self.assertEqual((axi.get("trust"), axi.get("trust_write")), ("trusted", "written"),
                         f"axi={axi!r}")
        self.assert_no_trust_warning(axi, "a written root gives no /trust warning")
        self.assertEqual(self.trust_file.read_bytes(),
                         pi_form({str(self.root / "other"): None, str(self.target): True}))

    def test_a_trusted_root_is_unchanged(self):
        before = self.write_trust({str(self.target): True})
        axi = self.run_agents()
        self.assertEqual((axi.get("trust"), axi.get("trust_write")), ("trusted", "unchanged"),
                         f"axi={axi!r}")
        self.assert_no_trust_warning(axi, "trusted gives no /trust warning")
        self.assertEqual(self.trust_file.read_bytes(), before)

    def test_root_own_false_is_left_with_exactly_one_left_warning(self):
        before = self.write_trust({str(self.target): False})
        axi = self.run_agents()
        self.assertEqual((axi.get("trust"), axi.get("trust_write")), ("untrusted", "left"),
                         f"axi={axi!r}")
        warning = self.assert_one_outcome_warning(axi, "untrusted")
        self.assertIn("--force-managed", warning)
        self.assertEqual(self.trust_file.read_bytes(), before)

    def test_root_own_false_with_force_managed_is_written(self):
        self.write_trust({str(self.target): False})
        axi = self.run_agents(force_managed=True)
        self.assertEqual((axi.get("trust"), axi.get("trust_write")), ("trusted", "written"),
                         f"axi={axi!r}")
        self.assertEqual(self.trust_file.read_bytes(), pi_form({str(self.target): True}))

    def test_a_refused_outcome_leaves_ok_true_and_exit_0(self):
        before = self.write_trust([str(self.target)])
        axi = self.run_agents()  # asserts exit 0 and ok true (§S2.6)
        self.assertEqual((axi.get("trust"), axi.get("trust_write")), ("unknown", "refused"),
                         f"axi={axi!r}")
        warning = self.assert_one_outcome_warning(axi, "unknown")
        self.assertIn("trust.json", warning)
        self.assertEqual(self.trust_file.read_bytes(), before)


class AgentsMdProjectTrustLineTest(_TrustSandbox):
    """§S4 AC4 (CR-MDB-037) — the scaffolded AGENTS.md capability section
    carries one line: the project's hooks and permission policy need project
    trust, remediation ``/trust``."""

    def test_capability_section_carries_the_project_trust_line(self):
        self.run_init()
        content = (self.target / "AGENTS.md").read_text(encoding="utf-8")
        section = md_section(content, "## Harness capability contract")
        self.assertTrue(section, f"precondition: capability section present; {content!r}")
        lines = [line for line in section.splitlines() if "/trust" in line]
        self.assertEqual(
            len(lines), 1,
            f"§S4: exactly one project-trust line with /trust in the capability "
            f"section; got section={section!r}",
        )
        line = lines[0].lower()
        for needle in ("trust", "hook", "permission"):
            with self.subTest(needle=needle):
                self.assertIn(needle, line, f"§S4: the line names {needle!r}; got {lines[0]!r}")


def trust_step_comments(source: str) -> list[str]:
    """The comment block above each ``_trust_step(`` call in ``source`` (CR-MDB-095 §S3.3): the
    contiguous ``#`` lines found walking up from the call over at most four code lines."""
    lines = source.splitlines()
    out = []
    for i, line in enumerate(lines):
        if "_trust_step(" not in line or line.lstrip().startswith("def "):
            continue
        j, code = i - 1, 0
        while j >= 0 and not lines[j].lstrip().startswith("#") and code < 4:
            j, code = j - 1, code + 1
        block = []
        while j >= 0 and lines[j].lstrip().startswith("#"):
            block.insert(0, lines[j].strip())
            j -= 1
        out.append("\n".join(block))
    return out


class TrustTextsTest(unittest.TestCase):
    """CR-MDB-095 §S3.3 (AC5) — ``project_trust``'s module docstring describes the writer and no
    longer says "read-only" or "never edits trust.json"; ``scaffold``'s comment at each trust
    step makes none of the retired claims. No sandbox is needed: nothing runs."""

    #: The docstring's and the comment's pre-CR-MDB-095 wording, for the regression proofs.
    OLD_DOC = ("Pi's SAVED project-trust decision for a directory (CR-MDB-037 §S4).\n\n"
               "Read-only — Model B never edits ``trust.json``. Any unreadable or\n"
               "unrecognised file gives ``unknown``, never an exception. Stdlib only.\n")
    OLD_COMMENT = ("    # CR-MDB-037 §S4: report Pi's saved trust decision whenever this run\n"
                   "    # wrote under .pi/extensions/ (read-only; never edits trust.json).\n"
                   "    if \"pi\" in harnesses:\n"
                   "        trust_fields = _trust_step(target)\n")

    def test_the_module_docstring_makes_no_retired_claim(self):
        self.assertEqual(retired_trust_claims(project_trust.__doc__ or ""), [])

    def test_the_module_docstring_describes_the_writer(self):
        doc = re.sub(r"\s+", " ", (project_trust.__doc__ or "").replace("`", ""))
        self.assertIn("trust_root", doc, "§S3.3: the docstring names the writer")
        self.assertRegex(doc.lower(), r"\b(?:writes?|records?)\b.{0,120}\btrust\.json\b|"
                                      r"\btrust\.json\b.{0,120}\b(?:written|recorded)\b",
                         "§S3.3: the docstring says the root is written to trust.json")

    def test_the_comment_at_each_trust_step_makes_no_retired_claim(self):
        source = (REPO_ROOT / "modelb_axi" / "scaffold.py").read_text(encoding="utf-8")
        comments = trust_step_comments(source)
        self.assertEqual(len(comments), 2, f"§S2.5/§S2.6: init and agents each call the step; "
                                           f"{comments!r}")
        for comment in comments:
            with self.subTest(comment=comment):
                self.assertRegex(comment.lower(), r"\btrust\b", "a comment names the trust step")
                self.assertEqual(retired_trust_claims(comment), [])

    def test_the_detectors_bite_on_the_pre_cr_wording(self):
        """Regression proofs: the old docstring and comment are reported."""
        self.assertEqual(retired_trust_claims(self.OLD_DOC),
                         ["read-only", "never edits trust.json"])
        self.assertEqual(trust_step_comments(self.OLD_COMMENT),
                         ["# CR-MDB-037 §S4: report Pi's saved trust decision whenever this run\n"
                          "# wrote under .pi/extensions/ (read-only; never edits trust.json)."])
        self.assertEqual(retired_trust_claims(trust_step_comments(self.OLD_COMMENT)[0]),
                         ["read-only", "never edits trust.json"])
        self.assertEqual(retired_trust_claims("Model B never edits ``<agent-dir>/trust.json``."),
                         ["never edits trust.json"])
        self.assertEqual(retired_trust_claims("A read-onlyish word and readonly-x."), [],
                         "only the whole token read-only counts")


if __name__ == "__main__":
    unittest.main()
