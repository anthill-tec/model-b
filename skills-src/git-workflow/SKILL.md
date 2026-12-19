---
name: git-workflow
description: Git branches, the git flow commands, commits and versions for every Model B project and stack; the release procedure is in references/releases.md, read at a release.
---

# Git workflow

## Branches

| Branch | Holds | Changes by |
|---|---|---|
| `master` or `main` | what shipped, every commit tagged | `git flow release finish` or `git flow hotfix finish` only |
| `develop` | the work merged so far; chores; documents that are not an in-flight spec | merges of feature branches; chore commits; `git pull --ff-only` |
| `feature/<CR-id>-<slug>` | one change request | its agents' commits; `develop` merged in while on it |
| `release/X.Y.Z`, `hotfix/X.Y.Z` | a release being verified, a fix to what shipped | the version bump, the notes, release fixes |

Every change to what the project ships goes on the branch git flow creates for it. A dispatched agent works on the
branch it is given and never switches, merges or finishes one.

## The git flow commands

The orchestrator makes, merges, tags and deletes flow branches only with the git flow commands. Before the first
one, check `git config --get gitflow.branch.develop`; when it is unset, run `git flow init` naming the repository's
production branch and `develop`.

| Moment | Command |
|---|---|
| start a change request | `git flow feature start <CR-id>-<slug>` |
| bring the branch level with `develop` | merge `develop` into it, while on it; never a rebase |
| bring `develop` level with its remote | `git pull --ff-only` |
| finish | `git fetch origin develop:develop`, then `git flow feature finish` |
| abandon | `git flow feature delete -f <name>`, without the `feature/` prefix |
| release, hotfix | `git flow release\|hotfix start\|finish X.Y.Z`; `delete -f X.Y.Z` to abandon |

- **A hotfix starts from what shipped.** A fix that needs commits only `develop` has is a release instead.
- **In multi mode** a Track's change request uses `worktree-flow.py` (`start`, `sync`, `finish`, `abort`).
- **The `block-raw-git-flow` hook** blocks the raw forms (making, merging onto, rewriting, tagging or deleting flow
  branches by hand) and names the command to use. Its escape hatch, `ALLOW_RAW_GIT_FLOW=1`, is used only with the
  user's approval, to repair a broken state. The hook is a deterrent, not a wall: the rule binds where it does not
  see.

## Commits

```text
<type>[(<scope>)]: <CR id> <description>
```

| Type | When |
|---|---|
| `test` | RED's failing tests, or a test fix |
| `feat`, `fix`, `refactor` | GREEN's or FIX's code; a fix; a change with no behaviour change |
| `docs` | documents only |
| `build` | the version bump on a release branch |
| `test(chore)`, `docs(chore)`, `chore(…)` | a chore on `develop`, with no change request id |

- **No AI attribution of any kind.**
- **RED's commit holds its failing tests only;** every other commit is on a clean build with its tests passing.
  Nothing stays red past the cycle's GREEN, nor across a merge.
- **Stage by path,** never `git add -A`; never stash, force-push, or rebase unasked.
- **Check before starting:** `git branch --show-current` and `git status --short`; changes that are not yours are a
  stop and a report.

## Versions

Semantic versions `MAJOR.MINOR.PATCH`, with no `v` prefix: `1.0.0`, `1.0.0-rc1`. A Maven project's development
version carries `-SNAPSHOT`; a Helm chart's candidates carry `-rcN`. Tags are made only by `git flow … finish`, and
versions are bumped only on a release or hotfix branch.

## Releases

A release is an event at a wave's end, not a change request. It starts only when the wave's queue has drained and
the user has approved it. The procedure, the rendered release workflow and each release target are in
[references/releases.md](references/releases.md), read when a release starts.

## Two remotes

Where a repository has a `mirror` remote beside `origin`, each on its own GitHub account, push to both, switching the
`gh` account before each push (`gh auth switch --user <account>`), tags included. With one remote, check the active
account (`gh auth status`) first. Pushing is the user's call.
