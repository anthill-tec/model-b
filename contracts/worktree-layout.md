# Contract — worktree layout

**Owner:** Model B. **Status:** LIVE (CR-MDB-031 §S0.1, §S3).

This file declares the one path string at which a CR's git worktree lives. Nothing
enforces agreement between the consumers below mechanically except
`tests/test_worktree_layout_and_bundles.py`, which parses every consumer and fails when
one spells the worktree any other way.

## The string

A CR's worktree is `.worktrees/<cr>` — relative to the MAIN checkout's root, i.e. inside
the repository, one directory per CR id (`<cr>` = the CR id, e.g. `CR-MDB-031`). The
worktree's branch is `feature/<cr>[-<slug>]`.

- `scripts/worktree-flow.py start` creates it (`git worktree add -b feature/<cr>[-<slug>]`
  into that directory) and `finish`/`abort` remove it.
- The directory segment `/.worktrees/` is the ONLY worktree segment. A path under any
  other segment is not a Model B worktree: the write-boundary hook treats it as no
  worktree context and stays a no-op there.
- The repository's `.gitignore` lists `.worktrees/` (this repository's own, and the one
  `modelb-axi init` scaffolds), so a worktree never shows up as untracked content of the
  main checkout.
- A spec pre-review (`CR-<ACRONYM>-NNN-SPEC-REVIEW`) is the exception to "a dispatch naming a
  CR runs in that CR's worktree": it runs read-only in the main tree, a rerun after re-scoping
  included, even when the CR's worktree already exists.

## Why inside the repository

A worktree placed inside the project directory inherits the project's context; a sibling
directory outside it would inherit none of it:

- **Project trust.** Pi resolves a directory's saved trust decision from the entry for
  that directory or its CLOSEST ancestor (`modelb_axi/project_trust.py` mirrors that
  resolution). A worktree inside a trusted project is therefore trusted too, so Pi loads
  the project's hook extension there — including the write-boundary hook — without a
  separate trust decision per worktree.
- **Permission scope.** The project's permission policy is scoped to the project
  directory; a worktree inside it falls under the same policy. After the orchestrator enters
  the worktree with `modelb_worktree_enter`, the agents it dispatches for the CR run rooted in
  it, with the project's permissions, not a foreign directory's — all but a spec pre-review,
  which runs in the main tree.

## Links to the main tree's ignored files

A project's `.pi`, `.lean-ctx.toml` and `.env` files are machine-specific and gitignored, so
a fresh worktree's checkout does not have them. Without them a worktree would have no hooks,
no permission policy and no Crucible project key: Pi and pi-permission-system read `.pi` from
the session's own directory, never from a parent.

- **The links.** `start` links each of these files the main tree has into the new worktree,
  with a relative link: the worktree's `.pi` points to `../../.pi`, `.lean-ctx.toml` to
  `../../.lean-ctx.toml` and `.env` to `../../.env`. A sub-project's ignored `.env` is linked
  with one more `../` for each directory level of its path: `<sub>/.env` to
  `../../../<sub>/.env`, and `apps/web/.env` to `../../../../apps/web/.env`. The `../../`
  depth is the worktree's two levels below the main checkout's root, so it changes with the
  string. `.lean-ctx/` is a cache and is never linked.
- **The guards.** A link is made only where the worktree does not have the path, and only
  where the worktree's own checkout ignores it (the committed `.gitignore`). A base whose
  `.gitignore` lacks the managed block gets no links, and `start` names the fix: run
  `modelb-axi agents` and commit `.gitignore`. A link that cannot be made is reported, and
  `start` goes on. `finish` and `abort` remove the worktree with its links; the main tree's
  files are untouched.
- **A write through a link.** The write-boundary hook resolves real paths. A write through a
  link lands in the main tree, outside the worktree, so the hook refuses it and names the main
  tree's file. The hook is emitted only in multi mode, where worktrees apply, and it allows
  `/tmp` and `$TMPDIR` whatever the worktree.
- **Reads through a link.** pi-permission-system judges a path on its resolved form, so a
  native read through a link counts as a read outside the project. The rendered policy
  therefore allows reading the main tree's `.pi` folder and everything in it, its
  `.lean-ctx.toml` and every `.env` under it; nothing else of the main tree is allowed.
- **lean-ctx trust is per worktree.** `lean-ctx trust` pins a path, so a worktree reads the
  linked `.lean-ctx.toml` untrusted. The file carries no key that needs trust, so nothing it
  sets is lost. Pi's project trust still resolves through the worktree's ancestors.

## Consumers

Seven files carry the string; a change to it changes all seven in ONE commit (a worktree
mid-flight under the old string is stranded otherwise):

| Consumer | How it carries the string |
|---|---|
| `hooks-src/scripts/block-write-outside-worktree` | `_WORKTREES_SEGMENT = "/.worktrees/"` — derives the worktree root from the cwd and confirms it against `git worktree list` |
| `scripts/worktree-flow.py` | `WORKTREE_SUBDIR = ".worktrees"` — the directory `start` creates under the main checkout; its docstring's `start` usage line; and, a consumer of the depth, `_link_target` — the relative target of each link `start` makes, whose `../../` follows from the worktree's two levels below the main checkout's root |
| `skills-src/bootstrap/SKILL.md` | a cwd under `/.worktrees/` means a Track inside a worktree |
| `skills-src/shutdown/SKILL.md` | the same role-detection rule at teardown |
| `skills-src/model-b/references/orchestration-track.md` | a Track asserts its toplevel ends in the declared worktree directory |
| `skills-src/model-b/references/sub-agent-procedure.md` | a dispatched sub-agent asserts its toplevel is its worktree, its only writable root; a spec pre-review asserts the main tree instead |
| `pi-package/extensions/worktree.ts` | routes each dispatch naming a CR to its registered `.worktrees/<cr>`, except a spec pre-review (`CR-<ACRONYM>-NNN-SPEC-REVIEW`), which it roots in the main tree, by its CR id or with a root entered; `modelb_worktree_enter` accepts only such a registered worktree |

The scaffolded `.gitignore` line (`modelb_axi/scaffold.py`) follows the string but does not
spell the `<cr>` form, so it is not a parsed consumer.
