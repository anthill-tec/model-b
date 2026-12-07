"""The historical agent definitions, removed after a backup (CR-MDB-120 §S3).

Model B 1.0.0's installer left a frozen set of ``<stack>-<role>-agent.md`` definitions in Pi's
global agent directory; a project now gets its agents from its own ``.pi/agents/``. The installer
removes exactly that set (§S3.1), and only from ``$PI_CODING_AGENT_DIR/agents/``, else
``~/.pi/agent/agents/`` when the target root is the home directory (§S3.2, the user's ruling 5).

- :func:`historical_agents_dir` -- the directory the step acts on, or ``None``.
- :func:`present_definitions` -- the frozen names present there; no other file is read.
- :func:`remove_definitions` -- each present name copied into a new per-run backup directory under
  ``MODELB_HOME`` (a symlink as a link), then removed (a link as a link); a name that cannot be
  backed up, or removed, is kept with a warning (§S3.3).

The directory itself is never created, and never removed (§S3.2, §S3.5). Stdlib only.
"""

import contextlib
import os
import shutil
import tempfile
import time
from collections.abc import Callable
from pathlib import Path

from modelb_axi.capabilities import AGENT_DIR_ENV

#: §S3.1 -- the historical 1.0.0 stacks and roles. A constant, never derived from
#: ``generator/stacks/``, so a later stack's names are never removed.
_HISTORICAL_STACKS = ("arduino", "bun", "python", "quarkus", "rust")
_HISTORICAL_ROLES = ("red", "green", "verify", "fix")

#: §S3.1 -- the frozen set of names, in a stable order.
HISTORICAL_DEFINITIONS = tuple(
    f"{stack}-{role}-agent.md" for stack in _HISTORICAL_STACKS for role in _HISTORICAL_ROLES
)

#: §S3.3 -- the backups' parent directory under ``MODELB_HOME``.
BACKUPS_DIRNAME = "backups"
#: §S3.3 -- each run's backup directory name starts with this.
_BACKUP_PREFIX = "historical-agents-"


def historical_agents_dir(target_root: Path | None) -> Path | None:
    """§S3.2: ``$PI_CODING_AGENT_DIR/agents`` when that variable is set; else
    ``~/.pi/agent/agents`` when ``target_root`` resolves to the home directory; else
    ``None`` -- the step acts on no directory."""
    env_value = os.environ.get(AGENT_DIR_ENV, "").strip()
    if env_value:
        return Path(env_value).expanduser() / "agents"
    if target_root is None:
        return None
    home = Path.home()
    if Path(target_root).expanduser().resolve() != home.resolve():
        return None
    return home / ".pi" / "agent" / "agents"


def present_definitions(agents_dir: Path | None) -> list[str]:
    """The frozen names (:data:`HISTORICAL_DEFINITIONS`) present in ``agents_dir``, a
    dangling link included. Only those names are looked up: the directory is never listed,
    and a missing directory holds none."""
    if agents_dir is None or not agents_dir.is_dir():
        return []
    return [name for name in HISTORICAL_DEFINITIONS if os.path.lexists(agents_dir / name)]


def remove_definitions(
    agents_dir: Path | None, modelb_home: Path, warn: Callable[[str], None],
) -> dict:
    """§S3.3/§S3.4: back up, then remove, each present frozen name. Returns the
    envelope's fields: ``historical_removed`` and ``historical_kept`` (lists of names) and
    ``historical_backup`` (this run's backup directory, or ``None`` when nothing was backed
    up). The backup directory is new for each run that has something to back up, so no run
    overwrites an earlier one. ``warn`` receives one message per kept name; a kept name
    never fails the run."""
    removed: list[str] = []
    kept: list[str] = []
    present = present_definitions(agents_dir)
    if agents_dir is None or not present:
        return {"historical_removed": removed, "historical_kept": kept, "historical_backup": None}
    try:
        backup = _new_backup_dir(modelb_home)
    except OSError as exc:
        for name in present:
            warn(f"kept the historical agent definition {agents_dir / name}: no backup "
                 f"directory could be made under {modelb_home} ({exc})")
        return {"historical_removed": removed, "historical_kept": list(present),
                "historical_backup": None}
    for name in present:
        source = agents_dir / name
        if not os.path.lexists(source):
            # Removed meanwhile (a concurrent run): neither removed nor kept here.
            continue
        try:
            _back_up(source, backup / name)
        except OSError as exc:
            if not os.path.lexists(source):
                continue
            kept.append(name)
            warn(f"kept the historical agent definition {source}: it could not be backed up "
                 f"({exc}); move or delete it by hand")
            continue
        try:
            os.unlink(source)
        except OSError as exc:
            kept.append(name)
            warn(f"kept the historical agent definition {source}: it was backed up to "
                 f"{backup / name} but could not be removed ({exc})")
            continue
        removed.append(name)
    if not any(os.path.lexists(backup / name) for name in present):
        # An empty backup directory left behind is harmless.
        with contextlib.suppress(OSError):
            backup.rmdir()
        return {"historical_removed": removed, "historical_kept": kept, "historical_backup": None}
    return {"historical_removed": removed, "historical_kept": kept,
            "historical_backup": str(backup)}


def _new_backup_dir(modelb_home: Path) -> Path:
    """A new directory under ``<modelb_home>/backups/``, named by the UTC time and made
    unique by :func:`tempfile.mkdtemp`, so no run overwrites an earlier one."""
    parent = modelb_home / BACKUPS_DIRNAME
    parent.mkdir(parents=True, exist_ok=True)
    stamp = time.strftime("%Y%m%dT%H%M%SZ", time.gmtime())
    return Path(tempfile.mkdtemp(prefix=f"{_BACKUP_PREFIX}{stamp}-", dir=parent))


def _back_up(source: Path, dest: Path) -> None:
    """Copy ``source`` to ``dest``: a symlink as a link to the same target, never its
    target's bytes; anything else by its bytes. A partial copy is removed before the
    error propagates."""
    if source.is_symlink():
        os.symlink(os.readlink(source), dest)
        return
    try:
        shutil.copy2(source, dest, follow_symlinks=False)
    except OSError:
        if os.path.lexists(dest):
            os.unlink(dest)
        raise
