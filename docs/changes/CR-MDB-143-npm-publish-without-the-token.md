# CR-MDB-143 — The rendered npm publish stops naming `NPM_TOKEN` once the trusted publisher publishes

**Status:** PENDING — **SEED, not the finished spec** (filed 2026-12-19 by the user's ruling). The gap analysis writes
the spec when this CR starts.
**Type:** fix (release workflow)
**Priority:** P2 — release 1.1.0, wave 3, after CR-MDB-049 (board-authoritative: read `queue`).
**Depends on:** none (board-authoritative: read `queue`, not this line)
**Labels:** release, npm, workflows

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
