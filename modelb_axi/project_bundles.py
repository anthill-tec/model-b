"""Per-project skill bundles: the declaration (CR-MDB-120 §S1).

One declaration file, ``generator/project-bundles.toml``, names Model B's per-project bundles
and the stacks each is rendered for: one ``[bundles.<name>]`` table per bundle carrying
``stacks = ["<stack>", …]`` — the shape ``generator/stack-skills.toml`` uses (CR-MDB-085
§S1.2), read by the same loader (``stack_skills.load_stack_table``). A missing file or
``[bundles]`` table declares no bundle. Each bundle's source stays in ``skills-src/<name>/``.

The installer reads it to deploy every ``skills-src/`` bundle *except* a declared one
(``deploy._skill_bundles``); ``init`` and ``agents`` read it to render the bundles a project's
stacks name into the project. Both resolve it from the ``generator/`` directory of the asset
root (``deploy.default_asset_root``), which the wheel force-includes.

Stdlib only.
"""

from pathlib import Path

from modelb_axi.stack_skills import load_stack_table

#: §S1 — the declaration file, beside ``generator/stack-skills.toml``.
DECLARATION_NAME = "project-bundles.toml"
#: §S1 — the declaration's directory under an asset root.
GENERATOR_DIRNAME = "generator"


class ProjectBundleError(ValueError):
    """The per-project bundle declaration cannot be read."""


def load_declaration(generator_dir: Path) -> dict[str, list[str]]:
    """Bundle name -> the stacks it is rendered for, in declaration order, from
    ``<generator_dir>/project-bundles.toml``. A missing file or ``[bundles]`` table declares
    no bundle; an unreadable or malformed one raises :class:`ProjectBundleError`."""
    return load_stack_table(
        generator_dir / DECLARATION_NAME, "bundles", "bundle", ProjectBundleError
    )


def declared_bundles(asset_root: Path) -> set[str]:
    """Every bundle name the asset root's declaration names, whatever its stacks."""
    return set(load_declaration(asset_root / GENERATOR_DIRNAME))


def bundles_for(declaration: dict[str, list[str]], stacks: list[str]) -> list[str]:
    """The declared bundles any of ``stacks`` names, in declaration order."""
    return [name for name, declared in declaration.items() if set(declared) & set(stacks)]
