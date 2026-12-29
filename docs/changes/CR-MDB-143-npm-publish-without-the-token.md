# CR-MDB-143 — The rendered npm publish stops naming `NPM_TOKEN` once the trusted publisher publishes

**Status:** PENDING — **SEED, not the finished spec** (filed 2026-12-19 by the user's ruling). The gap analysis writes
the spec when this CR starts.
**Type:** fix (release workflow)
**Priority:** P2 — release 1.1.0, wave 3, after CR-MDB-049 (board-authoritative: read `queue`).
**Depends on:** none (board-authoritative: read `queue`, not this line)
**Labels:** release, npm, workflows

## Gap analysis

**Analysed:** 2026-12-29, develop at aa608b5. **Goal:** none of the six directly; upkeep of the release workflow
Model B renders, approved as scope by the user on 2026-12-19. **Ruled by Mainline - Genesis, the user's delegate
for design: G1(a), no change to the shared workflow (Sandesh #3521).**

**Rationale, as ruled.** npm documents OIDC before any token; GitHub documents that an unset secret's expression is an
empty string
([Using secrets](https://docs.github.com/en/actions/how-tos/write-workflows/choose-what-workflows-do/use-secrets)).
This holds only while the secret is truly absent from the workflow's context. Model B's token publishing stays
disabled, and no token is created again.

**Verified at Model B's 1.1.0 release** (Genesis #3521 named CR-MDB-049, after Model B's #3519 misnamed it as the
release step; CR-MDB-049 is the permission renderer, so the check belongs to the release procedure, `skills-src/git-workflow/references/releases.md`; a
release is a boundary event, not a change request): before the publish, the job's npm CLI is 11.5.1 or later, the
trusted publisher is bound to this repository, `release.yml` and environment `npm` (created again if it expired,
Sandesh #3519), and the job has `id-token: write`; after it, the token-free publish's evidence is kept. If it fails,
the cause is found before this change request closes, or it is reopened. No release or credential change is
authorized now.

| Entry point | File and symbol | Today | Intended |
|---|---|---|---|
| The publish job's part | `workflows-src/release/publish-npm.yml` (rendered by `modelb_axi/workflows.py`) | `id-token: write`; `NODE_AUTH_TOKEN: ${{ secrets.NPM_TOKEN }}`; `npm publish --provenance --access public` after `npm install -g npm@latest` | G1 |
| The setup header | `workflows-src/release/setup-npm.yml` | Token for the first publish only; then revoke and delete it, add the trusted publisher within the two days before the next publish, disallow tokens | Unchanged |
| `release-check`'s npm item | `modelb_axi/scaffold.py` `_npm_state_phrase`, `_npm_token_item`, `_release_check_items` | Not yet published: the secret is needed (MISSING if absent). Published: the trusted publisher publishes (READY; asks to revoke and delete a secret still present) | Unchanged under G1(a) |
| `init`'s setup task | `modelb_axi/scaffold.py` `_SETUP_TASKS["npm"]` | The same order as the header | Unchanged under G1(a) |
| The release procedure | `skills-src/git-workflow/references/releases.md:55` | The same order | Unchanged under G1(a) |
| Tests | `tests/test_rendered_release_workflow.py` `test_the_npm_publish_job_uses_npm_trusted_publishing`; `tests/test_release_check.py` `ReleaseCheckSecretsTest`, `ReleaseCheckNpmStateTest` | Assert the token line and the npm-state items | Unchanged under G1(a) |

**Measured** (npm's documentation, "Trusted publishing for npm packages", last edited 2026-10-06):

- "The npm CLI automatically detects OIDC environments and uses them for authentication before falling back to
  traditional tokens." It needs npm 11.5.1 and Node 22.14.0 or later, which the job's `npm@latest` and Node 22 give.
  An absent secret evaluates to an empty string in GitHub Actions. So once the trusted publisher exists, the line is
  inert: the job publishes through OIDC with or without the secret, and the need's harm is a name, not a failure.
- **A newly created trusted publisher expires** unless its first successful publish comes within two days. Model B's
  was created on 2026-12-19 and nothing has been published since 1.0.1 (2026-12-13), so it has very likely expired.
  With the token deleted and tokens disallowed, Model B's 1.1.0 publish would fail until the configuration is
  deleted and created again, within the two days before the publish, as the header already says. Reported to Genesis
  (Sandesh #3519) for the release step; it is not this change request's code.
- A trusted publisher is configured in the package's own settings on npmjs.com, so the package must exist first: a
  project's first publish still needs a token or a publish by hand.

**Kept:** CR-MDB-104 §S4.3 (`release-check` follows the npm state); the header's order; provenance.
**Overrides:** none.
**In scope (G1(b) only):** the rendered job without the token line; `release-check` and `init` naming a first
publish by hand instead of the secret. **Out of scope:** detecting an expired trusted publisher (npm shows no such
state to a command); private registries.
**Points:** 0 under G1(a); 5 under G1(b).

**The choice as it was put (Sandesh #3520), ruled as above:**

- **G1.** (a, recommended) **No change: close CR-MDB-143 as not needed.** The line is inert once the trusted
  publisher exists, and it still serves every project's first publish. The deletion test of the gap analysis
  applies: the smallest change that meets the need is none. The proof comes at Model B's own 1.1.0 publish, the first
  without the token. (b) Remove the token from the workflow altogether: every project's first publish is made by
  hand from the user's machine, then the trusted publisher takes over. No long-lived token ever sits in a repository,
  but the first version has no provenance, and `release-check`, `init`'s setup text, the header and three tests
  change.

## The need

- **Who has it:** every project whose release workflow Model B renders with an npm target.
- **What happens today:** the rendered publish step passes `NODE_AUTH_TOKEN: ${{ secrets.NPM_TOKEN }}`
  (`workflows-src/release/publish-npm.yml`). The workflow's own header (`workflows-src/release/setup-npm.yml`) tells
  the user to revoke the token and delete the secret after the first publish, and to publish through the trusted
  publisher from then on. After that, the step names a secret that no longer exists.
- **Evidence:** Model B's own workflow on 2026-12-19, after the user revoked the npm token, the `NPM_TOKEN` secret was
  deleted, and the user added the trusted publisher and set the package to require two-factor authentication and
  disallow tokens. The next release's publish is the first to run that way.
- **The goal it serves:** none of the six goals directly. It is upkeep of a part Model B already ships, the release
  workflow `modelb-axi` renders. The user approved it as scope on 2026-12-19.

## For the gap analysis

- A project's very first npm publish still needs the token, so the template cannot simply drop the line for every
  project.
- `modelb-axi release-check` reads the npm state and the `NPM_TOKEN` secret (`modelb_axi/scaffold.py`,
  CR-MDB-104 §S4.3); `init`'s setup text names the same order. Both are part of the triangle.
- npm's documentation says its CLI uses the workflow's OIDC identity before falling back to a token. Whether the
  publish already succeeds with the secret gone is measured, not assumed.
