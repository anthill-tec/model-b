"""Pi's SAVED project-trust decision for a directory (CR-MDB-037 §S4), and
the writer that records a project root as trusted (CR-MDB-095 §S2).

Mirrors Pi's own resolution (``trust-manager.js``): the entry for the
canonical directory or its CLOSEST ancestor in ``<agent-dir>/trust.json``
(values ``true`` / ``false``; ``null`` is no decision), else
``defaultProjectTrust`` from ``<agent-dir>/settings.json`` (``ask`` when
unset). A command-line ``--approve``/``--no-approve`` or an extension can
still decide differently at run time; this reports the saved decision only.

:func:`resolve_trust` only reads: any unreadable or unrecognised file
gives ``unknown``, never an exception. :func:`trust_root` writes the
project root as ``true`` to ``<agent-dir>/trust.json`` under Pi's lock,
unless Pi already trusts it; it leaves the root's own saved ``false``
unless ``force_managed``, and leaves a locked or unreadable ``trust.json``
as it is (``refused``). Stdlib only.
"""

import contextlib
import json
import os
import time
from pathlib import Path

from modelb_axi._fsutil import atomic_write

TRUSTED = "trusted"
UNTRUSTED = "untrusted"
ASK = "ask"
UNKNOWN = "unknown"

_DEFAULT_TRUST = {"always": TRUSTED, "never": UNTRUSTED, "ask": ASK}

#: ``trust_root``'s outcomes (CR-MDB-095 §S2.1).
PLANNED = "planned"
REFUSED = "refused"
UNCHANGED = "unchanged"
LEFT = "left"
WRITTEN = "written"

#: Pi's lock beside ``trust.json`` and its retry policy (§S2.3): 10
#: attempts 20 ms apart; Pi reclaims a lock older than 10 s.
LOCK_NAME = "trust.json.lock"
_LOCK_ATTEMPTS = 10
_LOCK_INTERVAL_S = 0.02
_LOCK_STALE_S = 10.0

#: The ``left`` and ``refused`` warnings (§S2.7); each is the run's one
#: warning naming ``/trust``.
LEFT_WARNING = (
    "project trust: the project root has a saved `false` in Pi's trust.json, "
    "which Model B left as it is; run /trust in Pi from the project root, or "
    "re-run with --force-managed"
)
REFUSED_WARNING = (
    "project trust: trust.json was not written ({reason}); run /trust in Pi "
    "from the project root"
)

#: The one warning for ``untrusted`` / ``ask`` (§S4); CR-MDB-085 §S1.5 adds
#: the stack skills (.agents/skills/) to what does not load.
UNTRUSTED_WARNING = (
    "project trust: {state} — Pi will not load this project's hooks and "
    "permission policy (.pi/extensions/) or its stack skills (.agents/skills/) "
    "until the project is trusted; run "
    "/trust in Pi from the project. This is Pi's saved decision only: a "
    "command-line override (--approve) or an extension may decide otherwise."
)


class _Unrecognised(ValueError):
    """A trust or settings file Model B cannot interpret."""


def _load_json_object(path: Path) -> dict | None:
    """The file's JSON object; ``None`` when it does not exist."""
    try:
        text = path.read_text(encoding="utf-8-sig")
    except FileNotFoundError:
        return None
    except (OSError, UnicodeDecodeError) as exc:
        raise _Unrecognised(str(exc)) from exc
    try:
        data = json.loads(text)
    except json.JSONDecodeError as exc:
        raise _Unrecognised(str(exc)) from exc
    if not isinstance(data, dict):
        raise _Unrecognised(f"{path}: expected an object")
    return data


def _saved_entry(entries: dict, directory: Path) -> bool | None:
    """The closest ``true``/``false`` entry for ``directory`` or an
    ancestor, by path component; ``None`` when none applies."""
    for candidate in (directory, *directory.parents):
        value = entries.get(str(candidate))
        if isinstance(value, bool):
            return value
    return None


def _default_trust(agent_dir: Path) -> str:
    """``defaultProjectTrust``'s state from ``<agent-dir>/settings.json``
    (``ask`` when unset); ``unknown`` when unrecognised."""
    try:
        settings = _load_json_object(agent_dir / "settings.json") or {}
    except _Unrecognised:
        return UNKNOWN
    default = settings.get("defaultProjectTrust", "ask")
    return _DEFAULT_TRUST.get(default, UNKNOWN) if isinstance(default, str) else UNKNOWN


def resolve_trust(target: Path, agent_dir: Path) -> str:
    """``trusted | untrusted | ask | unknown`` for ``target``."""
    try:
        entries = _load_json_object(agent_dir / "trust.json") or {}
        if any(v is not None and not isinstance(v, bool) for v in entries.values()):
            raise _Unrecognised("trust.json values must be true, false or null")
        decision = _saved_entry(entries, Path(target).resolve())
        if decision is not None:
            return TRUSTED if decision else UNTRUSTED
        settings = _load_json_object(agent_dir / "settings.json") or {}
    except _Unrecognised:
        return UNKNOWN
    default = settings.get("defaultProjectTrust", "ask")
    return _DEFAULT_TRUST.get(default, UNKNOWN) if isinstance(default, str) else UNKNOWN


def trust_root(target: Path, agent_dir: Path, *, force_managed: bool = False,
               dry_run: bool = False) -> dict:
    """Record ``target`` as trusted in ``<agent-dir>/trust.json`` (CR-MDB-095 §S2).

    Returns ``{"trust_write": <outcome>, "trust": <state>}``, plus
    ``"reason"`` on ``refused``; ``trust`` is :func:`resolve_trust`'s state
    after the step. Outcomes, in §S2.1's order: ``planned`` (``dry_run``: no
    lock, no write); ``refused`` (the lock stays held); then, under Pi's lock
    and from one read: ``refused`` (unreadable, unparseable, not an object, a
    value other than true/false/null), ``unchanged`` (already trusted),
    ``left`` (the root's own ``false`` without ``force_managed``),
    ``written``; and ``refused`` for any ``OSError`` on the way. Never
    raises; only ``written`` writes.
    """
    agent_dir = Path(agent_dir)
    result: dict = {}
    if dry_run:
        result["trust_write"] = PLANNED
    else:
        try:
            outcome, reason = _trust_root_locked(Path(target), agent_dir, force_managed)
        except OSError as exc:
            outcome, reason = REFUSED, str(exc)
        result["trust_write"] = outcome
        if reason is not None:
            result["reason"] = reason
    result["trust"] = resolve_trust(target, agent_dir)
    return result


def outcome_warning(result: dict) -> str | None:
    """The run's one ``/trust`` warning for a :func:`trust_root` result
    (§S2.7): ``left``'s, else ``refused``'s, else ``UNTRUSTED_WARNING`` when
    the final state is ``untrusted`` or ``ask``; ``None`` otherwise, and
    always for ``planned`` (a dry run previews a run that would write)."""
    outcome = result.get("trust_write")
    if outcome == PLANNED:
        return None
    if outcome == LEFT:
        return LEFT_WARNING
    if outcome == REFUSED:
        return REFUSED_WARNING.format(reason=result.get("reason", ""))
    state = result.get("trust")
    if state in (UNTRUSTED, ASK):
        return UNTRUSTED_WARNING.format(state=state)
    return None


def _trust_root_locked(target: Path, agent_dir: Path,
                       force_managed: bool) -> tuple[str, str | None]:
    """The non-dry-run step (§S2.1, §S2.3): create the agent dir, take Pi's
    lock, decide and write under it, release it. ``OSError`` propagates."""
    agent_dir.mkdir(parents=True, exist_ok=True)
    lock = agent_dir / LOCK_NAME
    if not _acquire_lock(lock):
        return REFUSED, _held_lock_reason(lock)
    try:
        return _decide_and_write(target, agent_dir, force_managed)
    finally:
        # §S2.1: a failed lock release is not an error — the outcome stands.
        with contextlib.suppress(OSError):
            os.rmdir(lock)


def _acquire_lock(lock: Path) -> bool:
    """``os.mkdir`` the lock, 10 attempts 20 ms apart while it exists
    (§S2.3); ``False`` when it stays held. Another ``OSError`` propagates."""
    for attempt in range(_LOCK_ATTEMPTS):
        try:
            os.mkdir(lock)
        except FileExistsError:
            if attempt < _LOCK_ATTEMPTS - 1:
                time.sleep(_LOCK_INTERVAL_S)
            continue
        return True
    return False


def _held_lock_reason(lock: Path) -> str:
    """The reason for a lock that stayed held (§S2.1); a lock older than
    10 s looks left behind, and starting Pi in the project clears it."""
    reason = (
        f"the lock {lock} stayed held by another process after "
        f"{_LOCK_ATTEMPTS} attempts {int(_LOCK_INTERVAL_S * 1000)} ms apart"
    )
    try:
        age = time.time() - lock.stat().st_mtime
    except OSError:
        return reason  # released since the last attempt: no age to report
    if age > _LOCK_STALE_S:
        reason += (
            f"; it is {int(age)} s old and looks left behind — starting Pi "
            "in the project clears it"
        )
    return reason


def _decide_and_write(target: Path, agent_dir: Path,
                      force_managed: bool) -> tuple[str, str | None]:
    """Under the lock, from one read of ``trust.json`` (§S2.1, §S2.4)."""
    trust_file = agent_dir / "trust.json"
    try:
        raw = trust_file.read_bytes()
    except FileNotFoundError:
        entries: dict = {}
    else:
        try:
            entries = json.loads(raw.decode("utf-8-sig"))
        except UnicodeDecodeError as exc:
            return REFUSED, f"trust.json is not UTF-8 text: {exc}"
        except json.JSONDecodeError as exc:
            return REFUSED, f"trust.json cannot be parsed as JSON: {exc}"
        if not isinstance(entries, dict):
            return REFUSED, "trust.json is not a JSON object"
        bad = [k for k, v in entries.items() if v is not None and not isinstance(v, bool)]
        if bad:
            return REFUSED, (
                "trust.json holds a value other than true, false or null "
                f"(for {bad[0]!r})"
            )
    key = str(target.resolve())
    decision = _saved_entry(entries, Path(key))
    if decision is True or (decision is None and _default_trust(agent_dir) == TRUSTED):
        return UNCHANGED, None
    if entries.get(key) is False and not force_managed:
        return LEFT, None
    entries[key] = True
    text = json.dumps(dict(sorted(entries.items())), indent=2, ensure_ascii=False) + "\n"
    # §S2.4: through a link to its resolved target, so the link stays a link;
    # an existing file keeps its mode.
    dest = trust_file.resolve() if trust_file.is_symlink() else trust_file
    mode = dest.stat().st_mode & 0o7777 if dest.exists() else None
    atomic_write(dest, text.encode("utf-8"), mode=mode)
    return WRITTEN, None
