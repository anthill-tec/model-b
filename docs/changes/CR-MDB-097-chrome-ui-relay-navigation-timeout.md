# CR-MDB-097 — Chrome-UI-Relay: a timed-out `newpage` leaves no tab, heavy pages get a navigation timeout, and any Model B session may read a page in the user's Chrome

**Status:** PENDING — **SEED, not the finished spec** (filed 2026-10-30 from Crucible's request #1513, by the
user's ruling). Gap analysis, the spec and its pre-review (when a trigger applies) happen in order when this
CR starts. Scope item 5 folded in on 2026-12-20 by the user's ruling, and moved to wave 3 the same day.
**Type:** fix + feature (a shipped skill)
**Priority:** P2 — release 1.1.0, wave 3 (user 2026-10-30; board-authoritative: read `queue`).
**Depends on:** nothing on the board. Its second half waits for chrome-devtools-axi to pass a navigation
timeout through `newpage` (a third-party package): kunchenguid/chrome-devtools-axi#193, filed 2026-10-30.
**Labels:** skills, chrome-ui-relay, browser
**Design reference:** CR-MDB-061 (the relay skill: `newpage` only, delta-checked, protected tabs);
CR-MDB-076 (the bridge wait, never a retry); DN-multi-harness-deploy-model §D23; Crucible #1513;
kunchenguid/chrome-devtools-axi#193.

## Gap analysis

**Analysed:** 2026-12-29, develop at cef111f. **Goal:** 5, light to carry (the skill states its rules once and does
not explain its tool); and goal 6's first stage, where any session reads what the user sees. **Ruled by Mainline - Genesis,
the user's delegate for design: G1(a), G2(a), G3(a) (Sandesh #3517), with the user's hold kept.**

**The split, as ruled.** Once the verified Crucible 1.1.0 upgrade clears the gate, in wave 3's order:

1. **A chore: the prose corrections** (items 1 and 5): § Open step 4 deleted; a failed or ambiguous `newpage` is
   never retried; a second caller, any Model B session, reads a page the user names only in a fresh tab it opens
   itself, and closes only that tab. It never inspects or touches a user's tab; where the user's exact view matters,
   it reports that limit.
2. **A later chore: the navigation timeout** (items 2 and 3), only once chrome-devtools-axi has released it and the
   release is installed: 60000 ms on every call and a shell timeout of at least 210 s, each verified before adoption.
3. **CR-MDB-097 closes as superseded,** linking both, after the first is done. No skill edit, closure or queue change
   before the gate.

| Entry point | File and symbol | Today | Intended |
|---|---|---|---|
| The installer's deploy | `modelb_axi/deploy.py` `deploy_assets`: `skills-src/*` minus the per-project bundles | Deploys the skill at user scope; tests check only that it is deployed (`tests/test_installer_assets.py:116`, `tests/test_installer_user_scope_set.py:75`) | Unchanged |
| The skill's description and opening | `skills-src/chrome-ui-relay/SKILL.md` lines 2–10 | One caller: a frontend project's services skill. "No other caller uses it." | Two callers: that one, and any Model B session that reads a page the user is looking at, in a tab of its own (G2) |
| Open, step 4 | the same file, § Open 4 | "A `newpage` that timed out still made its tab." False against the resolved server, which closes the tab | Deleted. Step 3 already stops and reports a URL missing from the new ids, and a tab that survived shows as new and is the skill's own. A failed `newpage` is not retried (G1) |
| Every call's settings | the same file, § Invocation | Bridge wait only; no navigation timeout exists in the tool | Unchanged now. The navigation timeout waits for a release of chrome-devtools-axi (G3) |
| The shell timeout | the same file, § The bridge wait | At least 150 s | Unchanged now; raised with the navigation timeout (G3) |
| The generated services skill | CR-MDB-074, a seed in wave 3 | Will call this skill at bootstrap and shutdown | Unchanged: it is the first caller, and needs nothing new until G3 |
| The user-level `chrome-devtools-axi` skill | `~/.pi/agent/skills/chrome-devtools-axi` (not Model B's) | Overridden for a project's tabs | Overridden for the second caller's tabs too |

**Measured:** kunchenguid/chrome-devtools-axi#193 closed 2026-11-01, merged to its main as `ecb14d6`: `--timeout <ms>`
on `open` and `newpage`, and `CHROME_DEVTOOLS_AXI_NAVIGATION_TIMEOUT_MS` as the default. Not released: npm's latest is
0.1.46 (2026-10-29), and its `--help` names no navigation timeout.

**Kept:** CR-MDB-061's rulings (DN-multi-harness-deploy-model §D23: one bridge per project, `newpage` only,
protected tabs, a tab is the skill's only if it opened it, the user's tabs never touched); CR-MDB-076's bridge wait
and its never-retry rule.
**Overrides:** none, if G2 keeps the user's tabs untouched. Reading a user's tab would override §D23 and needs
consent.
**Rules applied:** rule of building 3: this changes prose alone, so it is done as a chore once its wording is agreed,
with no RED or GREEN (G1 asks whether the change request closes into a chore). Rule of building 7: the skill does not
explain the tool, so step 4's account of the server and scope item 4 (naming versions) fall away.
**In scope now:** items 1 and 5. **Waiting for upstream:** items 2 and 3, as one later chore once chrome-devtools-axi
releases the timeout. **Out of scope:** item 4 (rule 7); reading or selecting a user's tab (G2).
**Points:** none as a chore; 3 if it stays a change request.

**The choices as they were put (Sandesh #3516), ruled as above:**

- **G1, the form.** (a, recommended) A chore now for items 1 and 5, reviewed, and a second chore for items 2 and 3
  when upstream releases; CR-MDB-097 closes as overtaken by rule of building 3. (b) The change request stays, with
  both halves, and waits for upstream. Either way a failed `newpage` is not retried.
- **G2, which tabs the second caller reads.** (a, recommended) Only a tab it opens itself with `newpage` on the URL
  the user names, closed when it is done: the user's tabs stay untouched, as §D23 rules. (b) Also a user's tab it is
  pointed at, read with `selectpage` and `eval`: it sees the page exactly as the user does, but overrides §D23.
- **G3, the navigation timeout's value, later.** (a, recommended) The skill sets
  `CHROME_DEVTOOLS_AXI_NAVIGATION_TIMEOUT_MS=60000` on every call and raises the shell timeout to at least 210 s
  (120 s bridge wait, 60 s navigation, 30 s margin); no per-URL value until a caller needs one. (b) A per-URL value
  a caller passes.

## Context

Crucible reported (#1513, 2026-10-30) that `chrome-devtools-axi newpage <url>` cannot open a heavy page: the
load gives up at a fixed 10 s (`Navigation timeout of 10000 ms exceeded`, `code: TIMEOUT`), and nothing lets a
caller wait longer. Its measurement: an 871 KB Lavish storyboard served in 0.03 s, which Chrome took more than
10 s to load; three `newpage` calls failed, one of them `--no-snapshot`; a 294 KB page opened.

Checked against the packages `npx -y chrome-devtools-axi` resolved on 2026-10-30 (chrome-devtools-axi 0.1.46,
chrome-devtools-mcp 1.12.0):

- chrome-devtools-mcp's `new_page` accepts a `timeout` in milliseconds (0 or less means its default) and
  passes it to the page's navigation and to its wait for the load's events;
- chrome-devtools-axi's `newpage` calls `new_page` with the URL and, under `--background`, `background` —
  never a `timeout`; no flag or environment variable sets one;
- on a navigation error, `new_page` closes the tab it opened, unless a dialog holds the load open or the close
  itself fails (it then lists the pages so the caller learns the tab's id), and re-throws the error.

The skill's § Open step 4 says the opposite: "A `newpage` that timed out still made its tab. Confirm it among
the new ids; never retry, since a retry duplicates it." Against the current server, a timed-out URL is simply
not open, and its absence from the new ids stops the open (step 3).

Until both halves land, Crucible's storyboard is opened by the user by hand, which makes it a user tab that the
relay never closes.

On 2026-12-20 the orchestrator needed to see the Crucible board as the user saw it in Chrome. The skill
names a single caller ("A frontend project's services skill calls it … No other caller uses it."), so a
Model B session reading a page such as the board was outside it, and a call made without its settings
launched a separate browser instead of attaching to the user's. The user ruled the widening into this CR.

## Scope (seed)

1. **A timed-out `newpage` (now).** § Open step 4 states what the current server does: the tab is closed and
   the URL is not open; a tab that survived (a dialog, a failed close) is found among the new ids and is the
   skill's own. Whether the skill retries a timed-out URL once is decided at gap analysis against
   CR-MDB-076's never-retry rule, which is about the bridge wait, not a navigation timeout.
2. **A navigation timeout (when chrome-devtools-axi ships it).** The skill passes the timeout upstream offers
   (a `newpage` flag or an environment variable) on every `newpage`, with a value the skill states, so a heavy
   page opens. Whether a caller can name its own value for one URL — a project's services skill opening a
   heavy artifact at bootstrap — is decided at gap analysis.
3. **The shell timeout around each call** (§ The bridge wait: at least 150 s) stays above the bridge wait plus
   the navigation timeout.
4. **The version the skill assumes.** The skill runs `npx -y chrome-devtools-axi` unpinned; the spec decides
   whether the skill names the versions whose behaviour it states, so a later change is noticed.
5. **Any Model B session may read a page in the user's Chrome** (user ruling 2026-12-20). The skill's
   description and its opening name a second caller besides a frontend project's services skill: an
   orchestrator or agent session that needs to read a page the user is looking at (the Crucible board, a
   review page), with the same settings, warning, `newpage`-only navigation, protected tabs and close. Which
   tabs that caller may read (only its own, or also a user tab it is pointed at) is decided at gap analysis.

## To measure at gap analysis

- Whether chrome-devtools-axi has shipped the timeout (#193: a `--timeout <ms>` flag on `newpage` and `open`,
  optionally an environment-variable default), its form and its default; the chrome-devtools-mcp
  version `npx` resolves then, and whether `new_page` still closes a timed-out tab.
- The tests that pin the relay skill's text (CR-MDB-061's and CR-MDB-076's gates) and the step-4 wording.
- CR-MDB-074 (the generated services skill, wave 3), which calls this skill: what it needs from the timeout.
- Who reads the relay skill's caller rule (bootstrap, shutdown, the services skill CR-MDB-074 renders) and
  what item 5 changes for each.
- The re-score (3 points before item 5).
