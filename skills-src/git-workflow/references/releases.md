# Releases

Read when a release starts. A release is an event at a wave's end: it starts when the wave's queue has drained and
the user has approved it, and only then is it recorded on the board.

## Before the release

- **`modelb-axi release-check`,** from the project root, reports what the release needs: the rendered workflow, the
  version sources, and, through `gh`, `ssh` and `npm`, the environments, secrets, host and published state. It writes
  nothing. An `unknown` item is checked by hand; anything missing is fixed first.
- **Every dependency lands before the release starts.** New work during a release is strongly discouraged and needs
  the user's approval with a reason.
- **A failure the release's own verification finds** (the rehearsal, the regression, the gate) is fixed by a
  change request filed into the release, with a plan and its own agents. It commits on the release branch and
  reaches `develop` at `finish`; its `cr-close` takes its last commit there.

## On the release branch

1. `git flow release start X.Y.Z` (or `git flow hotfix start X.Y.Z`).
2. Bump the version in every version source; commit as `build`.
3. Write the release's `CHANGELOG.md` section: move `[Unreleased]` under `## [X.Y.Z] - YYYY-MM-DD`, or write it from
   the release's change requests (the client's `history` and `landings`). An `### Upgrading` note comes first when
   an operator must act. Update the compare links. Commit.
4. Review the documents against the code being released (the install guide, the README, other user-facing docs) and
   fix every inaccuracy. Release notes link to the install guide; they never repeat it.
5. `git flow release publish X.Y.Z`. Every push of the branch is a rehearsal.
6. The release's verification runs on the branch, filed with `--release <label>` from an unbound id, never beside
   `--cycle`.
7. `git flow release finish X.Y.Z`; then, on the user's word, `git push origin master develop --tags`.
8. Record it: `milestone --type release --agent <id>` with the change requests it holds (`--crs`) and the packages it delivered
   (`--packages`) in one command. Never `--repair-provenance`.

Nothing is edited on `master` after `finish`: every release change goes on the release branch before it.

## The release workflow

`modelb-axi init` renders `.github/workflows/release.yml` from the project's stacks and `RELEASE_TARGETS`;
`modelb-axi release-workflow` renders it again when either changes. It is never hand-edited.

- **The test jobs** run the suite on a fresh runner with full history, on the stack's floor interpreter, through
  Crucible's hermetic runner: on every release, hotfix and `master` push and every published release, and in a
  public project on every `develop` push too.
- **Every publish job,** the rehearsal included, needs the test jobs.
- **Each release or hotfix push** builds `X.Y.Z`, refuses a committed version other than `X.Y.Z`, fails on a missing
  or empty notes section, and rehearses each target.
- **The `master` push** creates the release from the tag at `HEAD`, with the tag's `CHANGELOG.md` section as its
  body (matched literally; a missing or empty section fails). It uses the `RELEASE_PAT` secret, since a release
  made with the default token triggers no publish. With no tag at `HEAD`, dispatch the workflow on `master`.
- **The release event** publishes. A failed test job publishes nothing: re-run it, and fix a real failure on a
  hotfix branch.

| Target | Rehearsal (version) | Publish | Setup |
|---|---|---|---|
| `pypi` | upload to TestPyPI (`X.Y.Z.devN`) | PyPI, Trusted Publishing | environments `pypi` and `testpypi`; trusted publishers on both indexes |
| `npm` | dry-run publish with a dist-tag (`X.Y.Z-dev.N`) | npm, with provenance | environment `npm`; `NPM_TOKEN` for the very first publish only, then revoked and deleted; then the trusted publisher (this repository, `release.yml`, environment `npm`); then two-factor required and tokens disallowed |
| `crates` | dry-run publish (`X.Y.Z`) | crates.io, Trusted Publishing | environment `crates`; `CARGO_REGISTRY_TOKEN` |
| `maven-central` | the signed bundle, uploading nothing (`X.Y.Z`) | Maven Central | environment `maven-central`; the Central and GPG secrets |
| `arduino` | the tag check only | none | none |
| `github-assets` | `build-assets`, its `dist-assets/` checked not empty | upload to the release | none |

The release notes reach each package where its stack allows: python's `[project.urls]` carries `Changelog` and
`Release Notes`; bun ships `CHANGELOG.md` in the package's `files`; the others carry the release body only.

## After the release

- **Python:** install the released version from PyPI; run `modelb-axi migrate` in each governed project.
- **Pi package:** install the published version into an isolated Pi agent directory and confirm it loads; then
  confirm the real installation loads it.
- **Maven:** a local install only from `master`, never from `develop` or a release branch; bump `develop` to the next
  `-SNAPSHOT`.
