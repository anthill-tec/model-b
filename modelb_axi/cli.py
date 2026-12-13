"""Command-line entrypoint for ``modelb-axi`` (CR-MDB-014 §S3/§S5/§S6).

State detection + adaptive TUI shell: resolve ``$MODELB_HOME``
(``--modelb-home`` flag > ``MODELB_HOME`` env > XDG data default), then
branch on the presence of ``install.toml`` there — absent enters the
INSTALLER flow (pre-flight → harness targeting → deploy + config
write), present enters SCAFFOLD mode (banner proposing ``init``) unless
``--reinstall`` forces the installer flow back on. The ``init``
subcommand (CR-MDB-013 §S2, ``modelb_axi.scaffold``) is the scaffold
flow itself and works in both states.

Stdlib only.
"""

import argparse
import os
import shlex
import sys
import tomllib
from pathlib import Path

from modelb_axi import __version__
from modelb_axi.axi import envelope
from modelb_axi.config import (
    load_install_toml,
    manifest_entries,
    write_install_toml,
)
from modelb_axi.deploy import (
    HOOKS_SCRIPTS_STORE_RELDIR,
    STORE_RELDIR,
    TOOL_SCRIPTS_STORE_RELDIR,
    DeployError,
    default_asset_root,
    deploy_assets,
    deployed_freshness,
    per_project_bundles,
    prune_assets,
    store_root_of,
)
from modelb_axi.harness import (
    UnknownHarnessError,
    detect_harnesses,
    parse_harnesses,
    select_harnesses,
)
from modelb_axi.historical import (
    historical_agents_dir,
    present_definitions,
    remove_definitions,
)
from modelb_axi.preflight import interpreter_rejection, run_preflight
from modelb_axi.requirements import requirement
from modelb_axi.scaffold import (
    KNOWN_STACKS,
    ScaffoldError,
    parse_stacks,
    reject_recorded_harnesses,
    run_agents,
    run_init,
    run_migrate,
    run_release_check,
    run_release_workflow,
)

INSTALL_TOML_NAME = "install.toml"

#: CR-MDB-064 §S2/§S3: how the user provides the interpreter the
#: deployed scripts run on — the ``python3`` requirement's remediation.
PYTHON_REMEDIATION = requirement("python3")["remediation"]


def _default_modelb_home() -> Path:
    """XDG default per DN-scaffold-packaging §3: ``${XDG_DATA_HOME:-~/.local/share}/modelb``."""
    xdg_data_home = os.environ.get("XDG_DATA_HOME", "").strip()
    base = Path(xdg_data_home) if xdg_data_home else Path.home() / ".local" / "share"
    return base / "modelb"


def resolve_modelb_home(flag_value: str | None) -> Path:
    """Resolve MODELB_HOME with precedence flag > env > XDG default."""
    if flag_value:
        return Path(flag_value).expanduser()
    env_value = os.environ.get("MODELB_HOME", "").strip()
    if env_value:
        return Path(env_value).expanduser()
    return _default_modelb_home()


def resolve_target_root(flag_value: str | None) -> Path | None:
    """Resolve the deploy target root: ``--target-root`` flag >
    ``MODELB_TARGET_ROOT`` env > ``None``.

    ``None`` means "not explicitly supplied": the DOCUMENTED default is
    the real user home (``Path.home()`` — the live ``~/.agents``
    tree), but v1 only executes the deploy stage against
    an EXPLICIT target root. The C2 pre-flight contract pins that a run
    without ``--target-root`` writes neither deployed files nor
    ``install.toml`` (and the repo-local rule / AC7 guard forbids the
    test suite from ever touching the real trees), so the real-home
    default is deliberately never exercised by tests — deploying to it
    is deferred until the flow gains its own confirmation step."""
    if flag_value:
        return Path(flag_value).expanduser()
    env_value = os.environ.get("MODELB_TARGET_ROOT", "").strip()
    if env_value:
        return Path(env_value).expanduser()
    return None  # documented default: Path.home() — see docstring


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="modelb-axi",
        description=(
            "Model B's installer and project scaffolder. Run with no command, "
            "it runs the installer when no install.toml exists under "
            "$MODELB_HOME; when one exists, it reports the install's freshness "
            "(already_installed). Project work uses a command."
        ),
    )
    parser.add_argument(
        "--version", action="version", version=f"modelb-axi {__version__}",
    )
    parser.add_argument(
        "--yes", action="store_true",
        help="non-interactive mode: accept all defaults, never read stdin",
    )
    parser.add_argument(
        "--harnesses", metavar="LIST",
        help="comma/space-separated harness targets (roster: pi)",
    )
    parser.add_argument(
        "--modelb-home", metavar="DIR",
        help="override $MODELB_HOME (default: ${XDG_DATA_HOME:-~/.local/share}/modelb)",
    )
    parser.add_argument(
        "--target-root", metavar="DIR",
        help=(
            "root for deployed assets (the .agents/ skills, hooks and "
            "scripts stores; e.g. ~); without it, or MODELB_TARGET_ROOT, "
            "nothing is deployed (outcome deploy_skipped)"
        ),
    )
    parser.add_argument(
        "--reinstall", action="store_true",
        help="re-enter the installer flow even when install.toml exists",
    )
    parser.add_argument(
        "--force-managed", action="store_true",
        help="overwrite hand-modified managed files and refresh their manifest entries",
    )
    parser.add_argument(
        "--allow-missing-capabilities", action="store_true",
        help=(
            "install even when a required capability (dispatch, lean-ctx, "
            "sandesh-pi, or the sandesh CLI) is missing; the assets depending "
            "on it stay inert, "
            "and the override is recorded in install.toml"
        ),
    )
    parser.add_argument(
        "--stacks", metavar="CSV",
        help=(
            "stacks to install for (arduino,bun,python,quarkus,rust,java): "
            "scopes the toolchain probes only, and no bundle deploy; "
            "default: every stack (offered interactively without --yes)"
        ),
    )
    subparsers = parser.add_subparsers(dest="command", metavar="COMMAND")
    _add_init_parser(subparsers)
    _add_agents_parser(subparsers)
    _add_release_workflow_parser(subparsers)
    _add_release_check_parser(subparsers)
    _add_migrate_parser(subparsers)
    return parser

def _add_agents_parser(subparsers) -> None:
    """The `agents` subcommand — re-render the project's agent definitions
    (CR-MDB-025 §S6), its permission policy (CR-MDB-077 §S3) and its lean-ctx
    project config (CR-MDB-091 §S3)."""
    agents_cmd = subparsers.add_parser(
        "agents",
        help=(
            "re-render the agent definitions, stack skills, permission policy, "
            "bash-removing extension, lean-ctx project config, .gitignore block "
            "and Pi trust of the project in the current directory"
        ),
        # Hand-wrapped, so no flag or file name is split across a line.
        formatter_class=argparse.RawDescriptionHelpFormatter,
        description=(
            "Re-render the project in the current directory from its .env\n"
            "PROJECT_STACKS: its agent definitions, into each installed\n"
            "harness's project agent directory; its stack skills; its\n"
            "permission policy and the extension that removes bash; its\n"
            "lean-ctx project config (.lean-ctx.toml); its .gitignore block;\n"
            "and its Pi trust. Files are owned by marker: hand-modified files\n"
            "are skipped unless --force-managed; files without a marker are\n"
            "never written. For a bun, rust, arduino, java, quarkus or python\n"
            "project it also brings the test declaration up to the current\n"
            "shape. The one exception to the marker rule is that declaration:\n"
            "its edits to the project's own package.json, crucible.toml and\n"
            "vitest.config.* touch only the declaration's keys and lines, and\n"
            "--force-managed has no effect on them."
        ),
    )
    agents_cmd.add_argument(
        "--stacks", metavar="CSV",
        help=(
            "change the stack set (arduino,bun,python,quarkus,rust,java) "
            "and rewrite PROJECT_STACKS"
        ),
    )
    # Global flags accepted after the subcommand too; SUPPRESS keeps a
    # pre-subcommand value from being clobbered by a subparser default.
    agents_cmd.add_argument(
        "--force-managed", action="store_true", default=argparse.SUPPRESS,
        help="overwrite hand-modified rendered files (never an unmarked one)",
    )
    agents_cmd.add_argument(
        "--modelb-home", metavar="DIR", default=argparse.SUPPRESS,
        help="override $MODELB_HOME (default: ${XDG_DATA_HOME:-~/.local/share}/modelb)",
    )


def _add_release_workflow_parser(subparsers) -> None:
    """The `release-workflow` subcommand — re-render the project's release
    workflow and its two scripts (CR-MDB-068 §S6). No --stacks: the
    stacks are the ones `agents --stacks` records."""
    cmd = subparsers.add_parser(
        "release-workflow",
        help="re-render the release workflow of the project in the current directory",
        description=(
            "Re-render .github/workflows/release.yml and its two scripts of the "
            "project in the current directory from its .env PROJECT_STACKS and "
            "RELEASE_TARGETS. Files are owned by marker: hand-modified files are "
            "skipped unless --force-managed; files without a marker are never written."
        ),
    )
    cmd.add_argument(
        "--release-targets", metavar="CSV", default=None,
        help=(
            "replace the release targets (each `name` or `name:dir` of pypi, npm, "
            "crates, maven-central, github-assets, or `arduino:<file>:<MACRO>`; \"\" "
            "for none) and record them as "
            "RELEASE_TARGETS"
        ),
    )
    cmd.add_argument(
        "--visibility", metavar="public|private", default=None,
        help=(
            "render the workflow for the project's visibility and record it as "
            "PROJECT_VISIBILITY; a public project's workflow also runs on "
            "every develop push. Default: the recorded value, else gh's answer for a "
            "GitHub origin, else private (and the value is recorded)"
        ),
    )
    # Global flags accepted after the subcommand too; SUPPRESS keeps a
    # pre-subcommand value from being clobbered by a subparser default.
    cmd.add_argument(
        "--force-managed", action="store_true", default=argparse.SUPPRESS,
        help="overwrite hand-modified rendered release files (never an unmarked one)",
    )
    cmd.add_argument(
        "--modelb-home", metavar="DIR", default=argparse.SUPPRESS,
        help="override $MODELB_HOME (default: ${XDG_DATA_HOME:-~/.local/share}/modelb)",
    )


def _add_release_check_parser(subparsers) -> None:
    """The `release-check` subcommand — report the project's release
    readiness (CR-MDB-071 §S5). Read-only: it writes nothing to the project."""
    cmd = subparsers.add_parser(
        "release-check",
        help="report the release readiness of the project in the current directory",
        description=(
            "Report the release readiness of the project in the current directory "
            "(the directory holding .env): the rendered release files, each target's "
            "version and prerequisites and CHANGELOG.md; the GitHub environments and "
            "repository secrets, read with `gh api --method GET`; the host an SSH alias in "
            "the origin stands for, read with `ssh -G`; whether an npm target's package is "
            "published, read with `npm view`; and a checklist of each registry's publisher. "
            "Writes nothing to the project. Exit 0 when nothing is missing, 1 when anything "
            "is, 2 on a refusal."
        ),
    )
    # A global flag accepted after the subcommand too; SUPPRESS keeps a
    # pre-subcommand value from being clobbered by a subparser default.
    cmd.add_argument(
        "--modelb-home", metavar="DIR", default=argparse.SUPPRESS,
        help="override $MODELB_HOME (default: ${XDG_DATA_HOME:-~/.local/share}/modelb)",
    )


def _add_migrate_parser(subparsers) -> None:
    """The `migrate` subcommand — bring a governed project up to the installed
    Model B (CR-MDB-082 §S1.1). No --stacks: the stacks are the project's
    recorded PROJECT_STACKS (§S4.1)."""
    cmd = subparsers.add_parser(
        "migrate",
        help="bring a governed project up to the installed Model B",
        description=(
            "Bring the project in the current directory, or --target, up to the "
            "installed Model B: repair its .env files (the orchestrator key's "
            "rename, and ORCHESTRATION_MODE where none is recorded); re-render its "
            "agent definitions, stack skills, permission policy, lean-ctx project "
            "config, hook wiring and release workflow from its .env; bring its "
            ".gitignore block and Pi trust up to date; and record MODELB_VERSION "
            "last. Files are owned by marker: a hand-modified file is skipped "
            "unless --force-managed, a hook file with the old header is adopted, "
            "and any other file without a marker is never written. It commits "
            "nothing, and is offline except when .env records no PROJECT_VISIBILITY and "
            "--visibility is not given: then it reads the origin (`git remote get-url "
            "origin`, `ssh -G` for a host alias) and asks `gh repo view` for the "
            "repository's visibility, else records private."
        ),
    )
    cmd.add_argument(
        "--target", metavar="DIR", default=None,
        help="the project's root (default: the current directory)",
    )
    cmd.add_argument(
        "--mode", metavar="M", default=None,
        help=("the orchestration mode to record when .env records none: solo or "
              "multi:<N> (default: inferred; never changes a recorded mode)"),
    )
    cmd.add_argument(
        "--visibility", metavar="public|private", default=None,
        help=("the PROJECT_VISIBILITY to record when .env records none "
              "(default: gh's answer for a GitHub origin, else private; never changes a "
              "recorded visibility)"),
    )
    cmd.add_argument(
        "--dry-run", action="store_true",
        help=("run every check and render and print the envelope a real run would, "
              "writing nothing and never prompting"),
    )
    # Global flags accepted after the subcommand too; SUPPRESS keeps a
    # pre-subcommand value from being clobbered by a subparser default.
    cmd.add_argument(
        "--yes", action="store_true", default=argparse.SUPPRESS,
        help="non-interactive mode: accept all defaults, never read stdin",
    )
    cmd.add_argument(
        "--force-managed", action="store_true", default=argparse.SUPPRESS,
        help=("overwrite hand-modified rendered files, or delete a hand-modified hook "
              "file no longer rendered (never an unmarked one)"),
    )
    cmd.add_argument(
        "--modelb-home", metavar="DIR", default=argparse.SUPPRESS,
        help="override $MODELB_HOME (default: ${XDG_DATA_HOME:-~/.local/share}/modelb)",
    )


def _add_init_parser(subparsers) -> None:
    """The `init` subcommand — the scaffold flow (CR-MDB-013 §S2)."""
    init = subparsers.add_parser(
        "init",
        help="scaffold a Model B project under --target",
        description=(
            "Scaffold a Model B project: registry (.env), docs model, "
            "AGENTS.md for the installed harness set, its stack skills, "
            "git+git-flow, and (opt-in) registrations."
        ),
    )
    init.add_argument("--name", metavar="NAME", help="project display name (registry)")
    init.add_argument("--token", metavar="TOKEN", help="project token (registry)")
    init.add_argument("--acronym", metavar="ACRO", help="project acronym (registry)")
    init.add_argument(
        "--mode", metavar="MODE", help="orchestration mode: solo | multi:<N>",
    )
    init.add_argument(
        "--repo-shape", metavar="SHAPE",
        help="repo shape: standalone | monorepo:<sub1,sub2,…>",
    )
    init.add_argument(
        "--stacks", metavar="CSV",
        help="stack csv: arduino,bun,python,quarkus,rust,java",
    )
    init.add_argument(
        "--harnesses", metavar="CSV", default=argparse.SUPPRESS,
        help=(
            "DEV-ONLY override of the installed harness set; the normal "
            "path reads install.toml under $MODELB_HOME"
        ),
    )
    init.add_argument("--owner", metavar="OWNER", help="REPO_OWNER registry value")
    init.add_argument(
        "--release-targets", metavar="CSV",
        help=(
            "RELEASE_TARGETS registry value: where a release publishes, each "
            "`name` or `name:dir` of pypi, npm, crates, maven-central, github-assets, "
            "or `arduino:<file>:<MACRO>` (default: none)"
        ),
    )
    init.add_argument(
        "--visibility", metavar="public|private",
        help=(
            "PROJECT_VISIBILITY registry value, the repository's visibility; a public "
            "project's release workflow also runs on every develop push (default: gh's "
            "answer for a GitHub origin, else private)"
        ),
    )
    init.add_argument(
        "--sandesh-project", metavar="ID",
        help=(
            "SANDESH_PROJECT registry value, the Sandesh project id exactly "
            "as Sandesh knows it, matching Sandesh's rule [A-Za-z][A-Za-z0-9_]* "
            "(default: --name with every character outside [A-Za-z0-9_] removed)"
        ),
    )
    init.add_argument(
        "--knowledge-category", metavar="ID",
        help=(
            "KNOWLEDGE_CATEGORY registry value, the knowledge-store category "
            "of the project's execution knowledge; every project carries the "
            "key (default: <token>-workflow)"
        ),
    )
    init.add_argument("--target", metavar="DIR", help="project directory to scaffold into")
    init.add_argument(
        "--dry-run", action="store_true",
        help="validate + compute the plan; write NOTHING under --target",
    )
    init.add_argument(
        "--no-commit", action="store_true",
        help="skip the initial commit (leave the scaffold uncommitted)",
    )
    init.add_argument(
        "--tracked-renders", metavar="CSV",
        help=(
            "generated paths to keep tracked, named on the .gitignore block's "
            "`# tracked:` marker: any of .pi, .lean-ctx.toml, .lean-ctx, .env "
            "(default: none, all four ignored)"
        ),
    )
    init.add_argument(
        "--register", action="store_true",
        help=("register the project on the Crucible board with its client's project-create "
              "(default: the Setup section lists the step)"),
    )
    # Global flags accepted after the subcommand too; SUPPRESS keeps a
    # pre-subcommand value from being clobbered by a subparser default.
    init.add_argument(
        "--yes", action="store_true", default=argparse.SUPPRESS,
        help="non-interactive mode: accept all defaults, never read stdin",
    )
    init.add_argument(
        "--force-managed", action="store_true", default=argparse.SUPPRESS,
        help=(
            "overwrite a hand-modified rendered permission policy or release "
            "workflow file (never an unmarked one)"
        ),
    )
    init.add_argument(
        "--modelb-home", metavar="DIR", default=argparse.SUPPRESS,
        help="override $MODELB_HOME (default: ${XDG_DATA_HOME:-~/.local/share}/modelb)",
    )


def _say(line: str) -> None:
    """One human progress line — always stderr; stdout is reserved for
    the installer's single AXI envelope (CR-MDB-033 §S6)."""
    print(line, file=sys.stderr)


def _warn(message: str, warnings: list[str], level: str = "warning") -> None:
    """Print a warning/error on stderr and record it, unprefixed, for the
    envelope's ``warnings`` field (CR-MDB-033 §S6)."""
    print(f"modelb-axi: {level}: {message}", file=sys.stderr)
    warnings.append(message)


def _emit_install_envelope(
    outcome: str, ok: bool, warnings: list[str], fields: dict,
) -> None:
    """Write the installer's one AXI envelope (verb ``install``) to
    stdout (CR-MDB-033 §S6)."""
    print(envelope("install", ok, warnings=warnings, outcome=outcome, **fields))


def _confirm(prompt: str, interactive: bool) -> bool:
    """Thin prompt seam. Only ever reads stdin when `interactive` is
    True — never under --yes or without a TTY. The prompt is written to
    stderr: stdout carries nothing but the envelope (CR-MDB-033 §S6)."""
    if not interactive:
        return True
    print(f"{prompt} [Y/n] ", end="", file=sys.stderr, flush=True)
    answer = input().strip().lower()
    return answer in ("", "y", "yes")


def _ask(prompt: str, interactive: bool) -> str:
    """Open-question prompt seam (CR-MDB-082 \u00a7S1.1): writes ``<prompt> `` to
    stderr, reads one line of stdin and returns it stripped. Never called when
    the run is not interactive; called so, it reads nothing and returns ""."""
    if not interactive:
        return ""
    print(f"{prompt} ", end="", file=sys.stderr, flush=True)
    return sys.stdin.readline().strip()


def _offer(prompt: str) -> bool:
    """Explicit-yes prompt seam for installers Model B does not own \u2014
    Pi's ``pi install`` and the \u00a7S8 toolchain installers (CR-MDB-036
    \u00a7S3/\u00a7S8). Only ``y``/``yes`` confirms; Enter does not. Never
    called under ``--yes`` or without a TTY (the caller passes ``None``)."""
    print(f"{prompt} [y/N] ", end="", file=sys.stderr, flush=True)
    return input().strip().lower() in ("y", "yes")


def _select_stacks_stage(requested: list[str] | None, interactive: bool) -> list[str]:
    """CR-MDB-036 \u00a7S7: ``--stacks`` wins; otherwise an interactive run is
    offered the list (Enter = all) and ``--yes`` takes the default (all).
    Never inferred from the machine. An unsupported answer raises
    :class:`ScaffoldError` listing the supported stacks."""
    if requested is not None:
        return requested
    if not interactive:
        return list(KNOWN_STACKS)
    print(
        f"Stacks to install for, comma-separated ({', '.join(KNOWN_STACKS)}); "
        "Enter = all: ",
        end="", file=sys.stderr, flush=True,
    )
    answer = input().strip()
    return parse_stacks(answer) if answer else list(KNOWN_STACKS)


def _select_harnesses_stage(requested: list[str], interactive: bool) -> list[str] | None:
    """Stage 2 (§S5): probe the roster, resolve the selection, print the
    ``harnesses selected:`` line (stderr). Returns None when the user
    declines the detected set; an unknown id raises
    :class:`UnknownHarnessError` for the caller to report."""
    _say("  [stage 2/3] harness targeting: roster probe + selection")
    detected = detect_harnesses()
    selected = select_harnesses(requested, detected)
    if not requested and not _confirm(
        f"Install for detected harnesses ({', '.join(selected) or 'none'})?",
        interactive,
    ):
        _say("modelb-axi: installer flow aborted by user")
        return None
    _say(f"harnesses selected: {', '.join(selected)}")
    return selected


def _deploy_stage(
    home: Path,
    target_root: Path,
    selected: list[str],
    deps_verdicts: dict[str, str],
    reinstall: bool,
    force_managed: bool,
    *,
    warnings: list[str] | None = None,
    report: dict | None = None,
    capabilities: dict[str, str] | None = None,
    stacks: list[str] | None = None,
    allow_missing_capabilities: bool = False,
    python: str | None = None,
) -> int:
    """Stage 3 (§S6): manifest-driven deploy, then the config write LAST
    — any deploy failure exits non-zero with NO install.toml written.

    ``reinstall`` no longer gates the manifest read (CR-MDB-033 §S3): the
    prior manifest is consulted whenever one exists under ``home``, so a
    deploy made without the flag cannot re-clobber a hand-modified
    managed file. The flag remains the CLI's state gate in :func:`main`.

    ``warnings`` collects every warning/error printed; ``report``, on
    success, receives the envelope's install fields (``target_root``,
    ``install_toml``, ``managed_files``, ``skipped``, ``unmanaged`` —
    CR-MDB-033 §S6).

    CR-MDB-036 §S4: ``capabilities`` (the pre-flight verdicts) becomes
    ``[capabilities]``; ``stacks`` (default: every supported stack)
    becomes ``[install].stacks``; ``allow_missing_capabilities`` is
    recorded only when used.

    CR-MDB-064 §S2: ``python`` (the pre-flight's accepted interpreter)
    becomes ``[install] python``.

    CR-MDB-040 \u00a7S1/\u00a7S2: after the deploy succeeds and before the
    config write, what the prior manifest records and the new one does not
    is pruned (:func:`_prune_stage`); ``report`` gains ``removed`` and
    ``kept``. A prune failure is a deploy failure (no install.toml).

    CR-MDB-120 \u00a7S3: after the prune and before the config write, the
    historical agent definitions are backed up and removed
    (``historical.remove_definitions``); ``report`` gains
    ``historical_removed``, ``historical_kept`` and ``historical_backup``.
    A name that cannot be backed up is kept with a warning, never a failure.
    """
    if warnings is None:
        warnings = []
    if stacks is None:
        stacks = list(KNOWN_STACKS)
    asset_root = default_asset_root()
    # Manifest protection follows manifest PRESENCE, not a flag
    # (load_install_toml returns {} when install.toml is absent). Read
    # ONCE: the entries (one config reader, de-duplicated, CR-MDB-040
    # \u00a7S1), their hashes, the recorded root and the prune list come from it.
    prior = load_install_toml(home)
    prior_files = manifest_entries(prior)
    prior_hashes = {os.path.normpath(e["path"]): e["sha256"] for e in prior_files}
    unmanaged: list[str] = []
    try:
        manifest, skipped = deploy_assets(
            asset_root, target_root,
            prior_hashes=prior_hashes, force_managed=force_managed,
            unmanaged=unmanaged, python=python,
        )
        removed, kept = _prune_stage(
            prior, prior_files, prior_hashes, target_root, manifest, warnings,
            per_project_bundles(asset_root),
        )
    except DeployError as exc:
        _warn(str(exc), warnings, level="error")
        return 1
    # CR-MDB-120 §S3: after the deploy and the prune, before install.toml.
    historical = remove_definitions(
        historical_agents_dir(target_root), home, lambda msg: _warn(msg, warnings),
    )
    for name in historical["historical_removed"]:
        _say(f"  removed the historical agent definition {name} "
             f"(backed up to {historical['historical_backup']})")
    for rel in skipped:
        _warn(
            f"skipping hand-modified managed file {rel} (hash mismatch; "
            f"re-run with --force-managed to overwrite)",
            warnings,
        )
    for rel in unmanaged:
        # CR-MDB-033 §S3: a file absent from the manifest is not Model
        # B's (DN-multi-harness-deploy-model §D3) — distinct vocabulary
        # from the managed skip above, and deliberately names NO flag:
        # --force-managed adopts nothing.
        _warn(
            f"unmanaged: {target_root / rel} — not Model B's; left "
            f"untouched (no flag overwrites it)",
            warnings,
        )
    install = {
        "version": __version__,
        "harnesses": selected,
        "asset_root": str(asset_root),
        # CR-MDB-033 §S1: the deployed root and its per-asset-class
        # dirs, recorded once here so the scaffold reads them instead
        # of re-deriving a second path rule from Path.home().
        "target_root": str(target_root),
        "skills_dir": str(target_root / STORE_RELDIR),
        "hooks_scripts_dir": str(target_root / HOOKS_SCRIPTS_STORE_RELDIR),
        # CR-MDB-022 §S4: where the adopted workflow tooling landed,
        # so a skill can name the script path without re-deriving it.
        "tool_scripts_dir": str(target_root / TOOL_SCRIPTS_STORE_RELDIR),
        "stacks": list(stacks),
    }
    if python is not None:
        install["python"] = python
    if allow_missing_capabilities:
        install["allow_missing_capabilities"] = True
    install_toml = write_install_toml(
        home,
        install=install,
        deps=deps_verdicts,
        files=manifest,
        capabilities=capabilities,
    )
    _say(f"  wrote {install_toml} ({len(manifest)} managed files)")
    if report is not None:
        report.update(
            target_root=str(target_root),
            install_toml=str(install_toml),
            managed_files=len(manifest),
            skipped=list(skipped),
            unmanaged=list(unmanaged),
            removed=list(removed),
            kept=list(kept),
            **historical,
        )
    return 0


def _prune_stage(
    prior: dict, prior_files: list[dict], prior_hashes: dict[str, str],
    target_root: Path, manifest: list[dict], warnings: list[str],
    per_project: set[str],
) -> tuple[list[str], list[str]]:
    """CR-MDB-040 \u00a7S1/\u00a7S2: prune the prior manifest's leftovers and
    report them; returns ``(removed, kept)``.

    ``prior_files`` are :func:`manifest_entries` (de-duplicated, the first
    wins) and ``prior_hashes`` their hashes by normalised path. The prior root is the
    recorded ``target_root``, else this run's; a recorded root differing
    from this run's prunes nothing and warns. A corrupt entry (outside the
    stores) is dropped with one warning. Each kept (hand-modified) entry is
    appended to ``manifest`` with its RECORDED hash so later runs report it
    again. A kept file of a ``per_project`` bundle (CR-MDB-120 §S1) is
    warned about once, adding that a project's rendered copy now takes
    precedence and the two names collide. Raises :class:`DeployError` from
    :func:`prune_assets`."""
    for entry in prior_files:
        if store_root_of(entry["path"]) is None:
            _warn(
                f"dropping corrupt install.toml entry {entry['path']} \u2014 outside "
                "the Model B stores; left untouched",
                warnings,
            )
    install = prior.get("install")
    recorded = install.get("target_root") if isinstance(install, dict) else None
    prior_root = Path(recorded) if isinstance(recorded, str) and recorded else target_root
    if prior_root.resolve() != target_root.resolve():
        _warn(
            f"the prior install at {prior_root} was left in place \u2014 its "
            f"target_root differs from this run's, so nothing was pruned",
            warnings,
        )
        return [], []
    new_paths = {entry["path"] for entry in manifest}
    removed, kept = prune_assets(prior_root, prior_files, new_paths)
    for rel in removed:
        _say(f"  removed {rel} (no longer deployed)")
    for rel in kept:
        _warn(
            f"{rel} is no longer deployed; left in place because it was edited "
            "(restore or delete it and a later --reinstall prunes it)"
            + _per_project_collision(rel, per_project),
            warnings,
        )
        manifest.append({"path": rel, "sha256": prior_hashes[rel]})
    return removed, kept


def _per_project_collision(rel: str, per_project: set[str]) -> str:
    """The CR-MDB-120 §S1 addendum to a kept file's warning when it lies in a
    per-project bundle: a project's rendered copy now takes precedence, and
    the two names collide. Empty for any other kept file."""
    rel_path = Path(rel)
    if not rel_path.is_relative_to(STORE_RELDIR) or rel_path == STORE_RELDIR:
        return ""
    bundle = rel_path.relative_to(STORE_RELDIR).parts[0]
    if bundle not in per_project:
        return ""
    return (
        f"; {bundle} is now rendered into each project that uses it, and the "
        "project's rendered copy takes precedence — this user-scope copy's name "
        "collides with it"
    )


def _run_installer_flow(
    home: Path,
    harnesses: list[str],
    interactive: bool,
    target_root: Path | None,
    reinstall: bool,
    force_managed: bool,
    allow_missing_capabilities: bool = False,
    requested_stacks: list[str] | None = None,
) -> int:
    """INSTALLER flow entry (§S3 shell): banner + ordered stages.

    Every exit path writes exactly one AXI envelope (verb ``install``)
    to stdout, with the path's ``outcome`` (CR-MDB-033 §S6); every human
    line goes to stderr. ``requested_stacks`` is the validated
    ``--stacks`` selection, ``None`` when the flag was omitted
    (CR-MDB-036 §S7)."""
    warnings: list[str] = []
    fields: dict = {}
    _say("modelb-axi: entering installer flow")
    _say(f"  MODELB_HOME: {home}")
    if harnesses:
        _say(f"  harnesses requested: {', '.join(harnesses)}")
    else:
        # CR-MDB-031 §S1: a harness id recorded by an older install and
        # no longer in the roster is refused before any stage runs —
        # nothing is written; the message names the recovery re-run.
        try:
            reject_recorded_harnesses(home)
        except UnknownHarnessError as exc:
            _warn(str(exc), warnings, level="error")
            _emit_install_envelope("harness_rejected", False, warnings, fields)
            return 1
    _say_historical_plan(target_root)
    if not _confirm("Proceed with installation?", interactive):
        _say("modelb-axi: installer flow aborted by user")
        _emit_install_envelope("aborted", False, warnings, fields)
        return 1
    try:
        stacks = _select_stacks_stage(requested_stacks, interactive)
    except ScaffoldError as exc:
        _warn(str(exc), warnings, level="error")
        _emit_install_envelope("stacks_rejected", False, warnings, fields)
        return 1
    _say(f"stacks selected: {', '.join(stacks)}")
    # Stage 1 — dependency pre-flight (§S4). Runs (and reports its
    # `deps:` line) BEFORE any later stage announcement.
    _say("  [stage 1/3] pre-flight: harness capabilities + dependency checks (uv / Sandesh / Crucible)")
    preflight_exit, deps_verdicts, capabilities, python = run_preflight(
        lambda prompt: _confirm(prompt, interactive), warnings,
        stacks=stacks, allow_missing_capabilities=allow_missing_capabilities,
        offer=_offer if interactive else None,
        harnesses=harnesses or detect_harnesses(),
    )
    if preflight_exit != 0:
        _emit_install_envelope("preflight_failed", False, warnings, fields)
        return preflight_exit
    fields["deps"] = deps_verdicts
    # Stage 2 — harness targeting (§S5).
    try:
        selected = _select_harnesses_stage(harnesses, interactive)
    except UnknownHarnessError as exc:
        _warn(str(exc), warnings, level="error")
        _emit_install_envelope("harness_rejected", False, warnings, fields)
        return 1
    if selected is None:
        _emit_install_envelope("aborted", False, warnings, fields)
        return 1
    fields["harnesses"] = selected
    # Stage 3 — deploy + config write (§S6): only executes against an
    # EXPLICIT target root — see resolve_target_root for why the
    # real-home default is deferred in v1.
    if target_root is None:
        _say(
            "  [stage 3/3] deploy: skipped — no --target-root/"
            "MODELB_TARGET_ROOT given (real-home deploy deferred in v1)"
        )
        _say("modelb-axi: installer flow complete")
        _emit_install_envelope("deploy_skipped", True, warnings, fields)
        return 0
    _say("  [stage 3/3] deploy: manifest-driven asset deploy + install.toml write")
    report: dict = {}
    deploy_exit = _deploy_stage(
        home, target_root, selected, deps_verdicts, reinstall, force_managed,
        warnings=warnings, report=report, capabilities=capabilities,
        stacks=stacks, allow_missing_capabilities=allow_missing_capabilities,
        python=python,
    )
    if deploy_exit != 0:
        _emit_install_envelope("deploy_failed", False, warnings, fields)
        return deploy_exit
    fields.update(report)
    _say("modelb-axi: installer flow complete")
    _emit_install_envelope("installed", True, warnings, fields)
    return 0


def _say_historical_plan(target_root: Path | None) -> None:
    """CR-MDB-120 \u00a7S3.4: the plan, shown before the proceed prompt, names
    each historical agent definition the run will back up and remove. Nothing
    is shown when there is none, or when no deploy will run."""
    if target_root is None:
        return
    agents_dir = historical_agents_dir(target_root)
    present = present_definitions(agents_dir)
    if not present:
        return
    _say(f"  historical agent definitions to remove from {agents_dir} "
         "(each backed up under MODELB_HOME first):")
    for name in present:
        _say(f"    {name}")


def _run_scaffold_mode(home: Path) -> int:
    """SCAFFOLD-mode entry (CR-MDB-013 §S2): banner proposing `init`,
    non-interactive, never re-enters the installer flow. The banner is
    human prose on stderr; stdout carries the ``already_installed``
    envelope (CR-MDB-033 §S6)."""
    _say("modelb-axi: scaffold mode")
    warnings: list[str] = []
    _say(f"  {INSTALL_TOML_NAME} found under {home}")
    _say(
        "  scaffold flow (CR-MDB-013): run `modelb-axi init` to scaffold "
        "a Model B project (see `init --help`)"
    )
    _emit_install_envelope("already_installed", True, warnings, _freshness_fields(home, warnings))
    return 0


def _freshness_fields(home: Path, warnings: list[str]) -> dict:
    """CR-MDB-037 \u00a7S2: the ``already_installed`` envelope's report of
    deployed-asset state. With a recorded ``target_root``: sorted
    ``stale``, ``hand_modified``, ``retired`` and (CR-MDB-040 §S2)
    ``kept`` lists, judged against the recorded ``[install].stacks``.
    Without one (an older, or unreadable, ``install.toml``): ``freshness:
    unknown`` and a warning naming the re-run \u2014 no location is guessed and no deployed
    file is read. Findings never change ok or the exit code.

    CR-MDB-063 §S5: with a recorded ``target_root`` and a recorded
    interpreter that ``interpreter_rejection`` rejects, ``freshness`` is
    ``outdated`` whatever the lists hold and the fields carry
    ``interpreter`` = ``{"path": <recorded>, "reason": <rejection>}`` beside
    the CR-MDB-064 §S3 warning. An accepted interpreter, or none recorded,
    adds no ``interpreter`` field; without a ``target_root`` the interpreter
    is not judged."""
    try:
        data = load_install_toml(home)
    except (OSError, tomllib.TOMLDecodeError) as exc:
        _say(f"  {INSTALL_TOML_NAME} could not be read ({exc})")
        data = {}
    install = data.get("install")
    target_root = install.get("target_root") if isinstance(install, dict) else None
    if not isinstance(target_root, str) or not target_root:
        _warn(
            f"freshness unknown \u2014 {INSTALL_TOML_NAME} records no target_root, "
            "so the deployed assets cannot be checked; re-run "
            f"`{_record_target_root_command(home, install)}` to record it",
            warnings,
        )
        return {"freshness": "unknown"}
    stacks = install.get("stacks") if isinstance(install, dict) else None
    python = install.get("python") if isinstance(install, dict) else None
    if not isinstance(python, str) or not python:
        python = None
    found = deployed_freshness(
        default_asset_root(), Path(target_root), manifest_entries(data),
        python=python,
    )
    _say(
        f"  deployed assets under {target_root}: "
        + ", ".join(f"{state}={len(paths)}" for state, paths in found.items())
    )
    rerun = _reinstall_command(
        home, target_root, stacks,
        install.get("harnesses") if isinstance(install, dict) else None,
    )
    if found["stale"]:
        _say(f"    stale: re-run `{rerun}` to refresh them")
    if found["hand_modified"]:
        _say(f"    hand_modified: re-run `{rerun} --force-managed` to overwrite them")
    if found["retired"]:
        _say(f"    retired: no longer deployed \u2014 re-run `{rerun}` to remove the unchanged ones")
    if found["kept"]:
        _say(f"    kept: no longer deployed, and left because it was edited \u2014 restore or "
             f"delete it, then re-run `{rerun}`")
    # CR-MDB-120 \u00a7S3.7: report the historical definitions still present; remove nothing.
    historical = present_definitions(historical_agents_dir(Path(target_root)))
    if historical:
        _say(f"    historical: {len(historical)} historical agent definitions remain \u2014 "
             f"re-run `{rerun}` to back them up and remove them")
    rejection = interpreter_rejection(python) if python is not None else None
    if rejection is not None:
        # CR-MDB-064 §S3: the deployed scripts' shebangs name it, so a
        # missing or below-floor interpreter breaks them until re-installed.
        _warn(
            f"the recorded interpreter {python} {rejection} — the deployed "
            f"scripts run on it; install one with `{PYTHON_REMEDIATION}`, then "
            f"re-run `{rerun}` to record it",
            warnings,
        )
    # CR-MDB-063 §S5: a rejected recorded interpreter alone makes it outdated.
    outdated = any(found.values()) or bool(historical) or rejection is not None
    fields = {"freshness": "outdated" if outdated else "current", **found}
    if historical:
        fields["historical"] = historical
    if rejection is not None:
        fields["interpreter"] = {"path": python, "reason": rejection}
    return fields


def _record_target_root_command(home: Path, install) -> str:
    """The re-run that records a target root for an install that has none:
    ``--reinstall --target-root <dir>`` (``<dir>`` stays a placeholder \u2014
    none is recorded), plus ``--modelb-home`` when ``home`` is not the
    default and the ``--stacks``/``--harnesses`` ``install.toml`` records.
    Values are shell-quoted."""
    parts = ["modelb-axi", "--reinstall", "--target-root", "<dir>"]
    if home != _default_modelb_home():
        parts += ["--modelb-home", shlex.quote(str(home))]
    for key in ("stacks", "harnesses"):
        value = install.get(key) if isinstance(install, dict) else None
        if isinstance(value, list) and value and all(isinstance(v, str) for v in value):
            parts += [f"--{key}", shlex.quote(",".join(value))]
    return " ".join(parts)


def _reinstall_command(home: Path, target_root: str, stacks, harnesses=None) -> str:
    """The re-run that refreshes an install: ``--reinstall`` with the
    recorded target root and stacks (a bare ``--reinstall`` would deploy
    nothing, and ``--stacks`` would otherwise default to all), plus
    ``--modelb-home`` whenever ``home`` is not the default one \u2014 so the
    re-run acts on this install \u2014 and the recorded ``--harnesses`` (the
    re-run would otherwise target whatever is on ``PATH`` now). Paths are
    shell-quoted."""
    if isinstance(stacks, list) and stacks and all(isinstance(s, str) for s in stacks):
        stacks_csv = ",".join(stacks)
    else:
        stacks_csv = "<stacks>"
    home_flag = ("" if home == _default_modelb_home()
                 else f"--modelb-home {shlex.quote(str(home))} ")
    harnesses_flag = (
        f" --harnesses {shlex.quote(','.join(harnesses))}"
        if isinstance(harnesses, list) and harnesses
        and all(isinstance(h, str) for h in harnesses) else ""
    )
    return (f"modelb-axi --reinstall {home_flag}"
            f"--target-root {shlex.quote(target_root)} --stacks {stacks_csv}"
            f"{harnesses_flag}")


def main(argv: list[str] | None = None) -> int:
    args = _build_parser().parse_args(argv)
    home = resolve_modelb_home(args.modelb_home)
    if getattr(args, "command", None) == "init":
        # The scaffold flow works in BOTH states (§S2).
        return run_init(args, home)
    if getattr(args, "command", None) == "agents":
        return run_agents(args, home)
    if getattr(args, "command", None) == "release-workflow":
        return run_release_workflow(args, home)
    if getattr(args, "command", None) == "release-check":
        return run_release_check(args, home)
    if getattr(args, "command", None) == "migrate":
        return run_migrate(args, home, confirm=_confirm, ask=_ask)
    harnesses = parse_harnesses(args.harnesses)
    target_root = resolve_target_root(args.target_root)
    interactive = not args.yes and sys.stdin.isatty()
    requested_stacks = None
    if args.stacks is not None:
        try:
            requested_stacks = parse_stacks(args.stacks)
        except ScaffoldError as exc:
            # CR-MDB-036 \u00a7S7: rejected before any stage, listing the
            # supported stacks; nothing is deployed or written.
            warnings: list[str] = []
            _warn(str(exc), warnings, level="error")
            _emit_install_envelope("stacks_rejected", False, warnings, {})
            return 1
    if (home / INSTALL_TOML_NAME).is_file() and not args.reinstall:
        return _run_scaffold_mode(home)
    return _run_installer_flow(
        home, harnesses, interactive, target_root,
        args.reinstall, args.force_managed, args.allow_missing_capabilities,
        requested_stacks,
    )


if __name__ == "__main__":
    sys.exit(main())
