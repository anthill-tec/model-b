# Critical review of Model B, 19 December 2026

**What this is:** the evidence for the restructuring that followed the user's request of 18 to 19 December 2026 for a
critical, adversarial review of Model B's agent definitions, skills, design record and test stack. Six read-only
reviewers each took one angle and measured Model B on develop `56733ba`. Their reports are kept here as written; only
the heading levels were changed, to fit one file.

**What came of it:** the user's rulings are in `docs/architecture.md` and `docs/dictionary.md`. This file holds the
measurements and quotations those rulings rest on, and the findings not yet settled.

**How far to trust it:**

- The orchestrator re-measured these itself: the quoted rules in the RED template, the gap-analysis skill and the
  orchestration references; the size of the test suite and of the PRD; the FIX counts in the specs' status lines; and
  the absence of production imports in three of the largest prose-only test modules.
- Every other figure is the reviewer's own measurement, with its command where the reviewer gave one.
- Reviewer 6 states that it did not re-check each quotation and line reference in a final pass, and that it rebuilt
  CR-MDB-139's nine pre-review findings from the commit that folded them in.
- Several figures are estimates and say so: the share of the skills that concerns the feature or its tests, the
  "senior engineer" test counts, and the classification of the 141 change requests.

**Contents:** the brief every reviewer was given, then the six reports.

| Report | Angle |
|---|---|
| R1 | Agent definitions and the generation strategy |
| R2 | Workflow skills |
| R3 | The design record and the vision |
| R4 | Model B's own test stack |
| R5 | The conditions for writing an automated test |
| R6 | The gap analysis, FIX runs and mid-CR spec edits |

## The brief given to every reviewer

Project: Model B, /home/antonyj/Documents/configurations/roundhouse/model-b, develop (56733ba or later). Model B is a
workflow system: skills (skills-src/), generated agent definitions (generator/templates × generator/stacks →
generator/agents/), stack skills (generator/skills/), hook scripts (hooks-src/), the modelb-axi CLI (modelb_axi/), and
the design record (docs/research/PRD-model-b-rationalization.md, docs/research/DN-*.md, docs/changes/CR-MDB-*.md).
Its driving idea: TDD (RED → GREEN) with independent review (VERIFY, the spec pre-review, the gap analysis), run by
orchestrators with Crucible (test tracking, the board) and Sandesh (messaging) as tools.

THE USER'S CONCERN (2026-12-18), which this review serves:
- Projects using Model B end up writing too many tests. The user believes the main cause is spec creep and
  over-specification.
- Are we sloppy with the PRD and the design notes? Have we lost track of the vision?
- The conditions for writing an automated test, in the unit, integration and e2e categories, need a critical review.
Context: on 2026-12-18 the user adopted Crucible's correction (CR-MDB-142, docs/changes/CR-MDB-142-*.md): a spec
states functionality and checkable acceptance criteria, not implementation detail; contract detail goes in the RED
brief; DRY; continuity and explicit overrides. Read CR-MDB-142 first.

BE CRITICAL. This is not a compliance audit: find the CAUSES. For each finding say:
- id, the surface (file:line, quoted), what it makes an agent or orchestrator DO, and why that produces excess
  specification or excess tests (or the opposite: a real gap);
- severity: ROOT CAUSE | CONTRIBUTING | MINOR;
- what a better rule would be, in one or two sentences (a proposal; the user decides).
Quote exactly; never paraphrase a rule you cite. Verify counts by measuring, not estimating. Keep it to what matters:
no style nits, no wording findings.

READ-ONLY: write no repo file, run no git command that changes anything, no modelb-axi, no board writes. You may run
read-only shell measurements (counting files, lines, test methods, git log). Test runs are not needed.
Reading: inside the project use lean-ctx tools (ctx_read, ctx_search, ctx_grep, ctx_shell for measurements); outside
it the built-in read. No sed/cat to read files.
Temporary files: write ONLY your report file under /tmp/mdbreview/. Remove anything else you create. Never remove what
you did not create.
End your report with: the 3–5 root causes you found, ranked, and a 10-line summary. Return a short summary.

### The user's expanded brief (2026-12-19) — this governs

- BE MERCILESSLY ADVERSARIAL to the design as it stands. Assume it is wrong until the evidence says otherwise. Do not
  defend a rule because a CR put it there. Praise nothing; a thing that works is one line.
- The goal of the system: EFFECTIVE TDD and a GOAL-ORIENTED spec that meets the goals of the system as a whole. Ask of
  every rule: does it serve that, or has the system drifted to serving itself (process about process, guards about
  guards, text about text)?
- Tools have their own intent, which Model B must respect, not re-implement or fight: Crucible (test tracking, the
  board: workflow state), Sandesh (messaging), lean-ctx (token compression), the harness extensions (Pi's permission
  system, sub-agents, SoL-Pi). Where Model B duplicates, wraps or contradicts a tool's intent, that is a finding.
- Model B's OWN test stack is in scope: is it bloated, is it brittle, does it test the parts of the system where a
  defect would actually hurt? What is the right way to test a skill (prose instructions) or a generated agent
  definition, including the generation strategy (templates × stacks)?
- The conditions for writing an automated test in each category (unit, integration, e2e) need a critical review: when
  is a test warranted, when is it waste?
Measure before you claim: counts, ratios, git history (e.g. how often a docs-only or wording change forced a test
edit), with the command that produced each number.

### Addendum (user, 2026-12-19): FIX runs and mid-CR spec refactoring

The user sees many FIX runs, and specs refactored in the middle of a CR's implementation. Neither was intended as the
default. The user's definition of the gap analysis, which is the standard to judge against:
- its purpose is to catch spec drift, or to act as the SCRUM review of a feature, and to refactor the spec toward
  better goal alignment BEFORE implementation;
- it is a TRIANGULAR analysis between (1) the existing state of the code, (2) the feature being clarified or
  refactored, and (3) the existing system architecture.
The user's observation: it does not do that well in most projects. A FIX cycle, a pre-review that finds scope the
analysis missed, and a spec edit after the branch is cut are each evidence that the triangle was not closed up front.

## R1 — Agent definitions and the generation strategy

Scope read: `generator/templates/{red,green,verify,fix}.md.tmpl`, `general-purpose.tmpl`, `generator/stacks/python.toml` (whole), `rust.toml` (by search), `generator/build.py`, `skills-src/model-b/references/sub-agent-procedure.md`, `orchestration-common.md` L71-75, CR-MDB-142.
Not read: the content of `generator/skills/*` (sizes and one search only), `builtin-tools.toml`, `arduino/bun/quarkus.toml` beyond searches. Rendered agents were measured, not re-read: they are the templates with seven slots filled.

Line numbers are template lines at develop as read on 2026-12-19.

---

### 1. Measurements

#### 1.1 Size of a rendered agent

`wc -l -w -c generator/agents/*.md` (tokens = bytes / 4, an estimate):

| Agent | Lines | Words | Bytes | ≈ Tokens |
|---|---|---|---|---|
| python-red | 261 | 4678 | 30405 | 7.6k |
| python-green | 199 | 3443 | 22577 | 5.6k |
| python-verify | 259 | 4645 | 30238 | 7.6k |
| python-fix | 201 | 3514 | 22725 | 5.7k |
| rust-red | 270 | 5297 | 34331 | 8.6k |
| rust-green | 208 | 4151 | 27346 | 6.8k |
| rust-verify | 267 | 5334 | 35051 | 8.8k |
| rust-fix | 213 | 4215 | 27410 | 6.9k |
| general-purpose | 87 | 617 | 4410 | 1.1k |

The 20 TDD agents total 557,310 bytes, rendered from 162,109 bytes of source (4 templates + 5 stack files).

#### 1.2 Ceremony versus guidance

Bytes per `## ` section of the rendered python agents, summed by kind (`awk` over each heading):

| Agent | Workflow ceremony | Spec binding | What to test / review | Other |
|---|---|---|---|---|
| python-red | 17,581 (58%) | 2,175 (7%) | 8,883 (29%) | 6% |
| python-verify | 16,286 (54%) | — | 7,186 (24%) | pre-review + survey 3,508 (12%) |
| python-green | 13,502 (60%) | not split | not split | |
| python-fix | 12,826 (56%) | not split | not split | |

- Ceremony = universal procedure, chore brief, first actions, tool usage, client block, stack mechanics, test tiers, execution, final actions, citing.
- Of RED's 8,883 bytes of test guidance, all of it says how strong each test must be. None says when a test is warranted.
- A search of python-red, python-verify and python-fix for `redundan|duplicat|too many|fewer|enough|not worth|unnecessar|overlap|already (covered|proven|tested)|sparingly|minimum` returns one line: the live-service rule ("used sparingly").

#### 1.3 Duplication

- **Across roles:** 63 non-blank lines (9,780 bytes) are byte-identical in all four python agents. That is 32% of python-red and 43% of python-green.
- **Across stacks:** 165 of python-red's 198 distinct non-blank lines (21,519 of 30,307 bytes, 71%) also appear in rust-red.
- **Blocks carried by all four roles of a stack:** client block 798 B, stack mechanics 2,614 B, test tiers 4,269 B, citing 198 B. That is 7,879 B × 4 for python.
- **`NON-NEGOTIABLE` count:** red 13, green 11, fix 9, verify 8 (python renders).

#### 1.4 Churn and test coupling

| Measure | Value | Command |
|---|---|---|
| Commits touching templates | 32 | `git log --oneline -- generator/templates \| wc -l` |
| Commits touching stacks | 34 | same, `generator/stacks` |
| Commits touching rendered agents | 51 | same, `generator/agents` |
| Template or stack commits that also re-commit rendered agents | 48 of 53 | `git show --name-only` per commit |
| Lines churned, templates | +1,139 / −186 | `git log --numstat` |
| Lines churned, stacks | +1,032 / −480 | same |
| Lines churned, rendered agents | +6,634 / −1,899 | same |
| Test modules naming a template, stack or rendered agent | 43 of 124 | `grep -lE 'generator/(templates\|agents\|stacks)\|TEMPLATES_DIR\|AGENTS_DIR\|\.md\.tmpl\|agents\.render\|-agent\.md'` |
| `def test_` in those modules | 2,192 of 5,762 | upper bound: a module may hold other tests |
| `assertIn` / `assertNotIn` / `assertRegex` lines in modules naming those dirs | 338 in 30 modules | `grep -cE` |
| Commits touching `tests/` whose diff names templates or agents | 55 of 579 | `git log -G` |

- One of the 32 template commits also touches `tests/`. RED commits tests separately, so the 55-of-579 figure is the better measure of coupling.
- Rendered output churns 4.6 lines for every source line changed.

---

### 2. Findings: what makes RED write too many tests

#### F1 — RED's goal is "comprehensive", with no counterweight — ROOT CAUSE
- **Surface:** `red.md.tmpl` L14: "Your goal is comprehensive tests covering both logic and behaviour."
- **Effect:** the only stated objective rewards more tests. No line in the template caps tests, says one test per behaviour is enough, or lets RED decline a test an existing test already proves (search in §1.2).
- **Better rule:** RED's goal is the smallest set of tests that would fail if a criterion in its scope were broken; a test that adds no new failure condition is not written.

#### F2 — A per-item multiplier: every spec item gets a behavioural test with four assertion classes — ROOT CAUSE
- **Surface:** `red.md.tmpl` L91: "**Every tested spec item (S1, S2…) MUST have at least one BEHAVIOURAL test**". L93: "happy path AND ≥1 error/edge path". L111-116: POSITIVE, "**NEGATIVE / bound**", "**ERROR path** — assert the exact error type/message/code the spec requires", "**MOCK verification**".
- **Effect:** test count = spec items × (happy + error/edge) × assertion classes. Spec granularity sets test volume directly, so an over-split spec becomes an over-tested feature with no agent able to stop it.
- **Repeated three times:** the same rule is in `verify.md.tmpl` L125 ("positive + bound + error + mock-received assertions") and `python.toml` `gotchas.verify` ("positive + bound + exception + mock-received assertions"). VERIFY therefore reports a test that lacks one class as a finding.
- **Better rule:** assertion strength applies to the tests RED chooses to write; an error path is tested where the criterion names an error behaviour, not once per item.

#### F3 — RED must assert exact names, signatures and messages from the spec — ROOT CAUSE (spec demand)
- **Surface:** `red.md.tmpl` L56: "each asserted exactly — the spec's own names, signatures, values and error types". L62: "Your planned tests must assert the **EXACT** spec requirements — exact names, signatures, field/enum values, exception types/messages, argv, expected values." L57: "**The spec outranks the brief.**" L64: "**If an AC is too vague to assert:** check the Scope section; if still unspecified, ESCALATE."
- **Effect:** a spec that states only functionality cannot be tested under these rules. RED escalates, and the escalation is cured by writing signatures and messages into the spec. This is the demand side of over-specification, built into the agent.
- **Status:** CR-MDB-142 item 8 names these strings for change; the templates still carried them when read. `verify.md.tmpl` L78 has the same "The spec outranks the brief", and L108 "Check exact field names / enum values / signatures / expected values against the spec."
- **Better rule:** RED asserts the observable behaviour the criterion states; names and signatures come from the brief or the code under design, and a criterion that states an outcome is never "too vague" for lacking them.

#### F4 — GREEN is a second auditor for missing tests, and none exists for surplus tests — ROOT CAUSE
- **Surface:** `green.md.tmpl` L42: "do the tests cover ALL ACs in your scope, with the EXACT names/types/values from the ACs? Any AC with NO test?" L43: "**If RED tests MISS an AC in your scope:** STOP — `ESCALATION: RED tests do not cover AC [X]. Cannot implement untested behaviour.`"
- **Effect:** a missing test stops the cycle; a test no criterion asks for passes through GREEN silently. Tests can only be added on the way through.
- **Contradiction:** `red.md.tmpl` L100 says "A criterion on docs, specs, comments or config text is reviewed, not tested." GREEN's rule has no such exception, so a reviewed-only criterion makes GREEN escalate for a test.
- **Better rule:** GREEN escalates only when it would have to write behaviour that no test exercises; it does not audit test coverage of the criteria.

#### F5 — Adding a test needs no approval; deleting one needs the user's — CONTRIBUTING
- **Surface:** `red.md.tmpl` L23: "or delete exactly the tests the user approved"; L31: "only approved tests are deleted". `fix.md.tmpl` L80: "**A guard test** is replaced by a test that exercises the feature through its behaviour".
- **Effect:** the test tree only shrinks through a user-approved chore. A guard test is swapped one for one rather than removed.
- **Better rule:** a redundant or guard test is removed inside the cycle that finds it, reported in the cycle's output.

#### F6 — "Prove every test both ways" and the count check reward volume — CONTRIBUTING
- **Surface:** `red.md.tmpl` L120: "**Prove every test BOTH ways before you report (NON-NEGOTIABLE).**" L204: "trusting a 0-failure run without checking the test count." `python.toml` `gotchas.red`: "**Verify the test COUNT increased.**" (also in `arduino.toml` L64, `bun.toml` L64, `rust.toml` L74).
- **Effect:** the per-test proof is sound, but the only number RED reports and checks is a count that must go up. `verify.md.tmpl` L190 adds "report the total test count."
- **Better rule:** the count check is "the tests I wrote ran", stated by name; no rule should read as "the total rose".

#### F7 — Tier choice is RED's call with no cost rule — CONTRIBUTING
- **Surface:** `red.md.tmpl` L166: "**Which tier a feature needs is YOUR call.** The spec says what must be proven; you choose the tier that proves it, and you justify that choice in your report."
- **Effect:** nothing says to pick the cheapest tier that proves the criterion, or that a behaviour proven at one tier is not re-proven at another. L145-148 then add four obligations to every integration or e2e test (real outcome, clean failure channel, real wiring, round-trip).
- **Better rule:** a behaviour is proven once, at the lowest tier that can fail for it; a higher-tier test is written only for what the lower tiers cannot observe.

---

### 3. Findings: VERIFY produces findings by default, and FIX is routine

#### F8 — VERIFY's identity and report form presuppose findings — ROOT CAUSE
- **Surface:** `verify.md.tmpl` L14: "produce a structured findings report with a verdict". Output format L172-178: `### Findings`, `#### BLOCKING (must fix before merge)` `1. …`, `#### SHOULD FIX` `1. ...`, `#### SUGGESTION` `1. ...`.
- **Effect:** the form has three numbered slots to fill and no "none" form. An agent given three empty lists fills them.
- **Better rule:** the report is a verdict; a findings section appears only when a criterion is unmet or a shipped behaviour is broken.

#### F9 — Two non-blocking tiers with no stated consequence — ROOT CAUSE
- **Surface:** `SHOULD FIX` and `SUGGESTION` appear once each in the templates and nowhere in `skills-src` (search in §1.4's phrase check: `SHOULD FIX` templates 1, skills-src 0). The verdict is "APPROVE / FIX_REQUIRED / REWORK" (L182).
- **Effect:** no rule maps a `SHOULD FIX` to a verdict. The agent decides, and `FIX_REQUIRED` is the safe answer when the list is non-empty. `orchestration-common.md` L72 then turns any finding "the user approves for fixing" into a FIX cycle.
- **Better rule:** one finding class, blocking; anything else is a one-line note that opens no cycle.

#### F10 — The admission test for a finding lets style in — ROOT CAUSE
- **Surface:** `verify.md.tmpl` L184: "Findings MUST reference a CR acceptance criterion or an established project convention — not personal style preference." L124-125: "Apply the stack quality checklist in "VERIFY specifics" (exceptions/error handling, resources, naming/style, imports, dead code, async discipline, test quality: …)".
- **Effect:** "naming/style" and "imports" are in the checklist, so they are "an established project convention" and qualify. The lint step already owns them.
- **Better rule:** a finding names the criterion it fails or the behaviour it breaks; what a linter or the build checks is never a VERIFY finding.

#### F11 — A seven-part checklist, every part mandatory, with open-ended finding sources — CONTRIBUTING
- **Surface:** sections 1 to 6 plus 2b ("DEFAULT — ALWAYS RUN"), and flags (a) to (g) at L131-136. L37: "If you think a wider run is needed to surface a finding, flag it as a finding". L103: "A suspected break outside the feature's tests is a finding". L77: "work that meets an AC's letter but breaks the decision it serves is a finding". L205: "verify the focus areas / ACs / locations it names, on top of every AC".
- **Effect:** a suspicion is a finding; so is a judgement about a design decision. Every review runs every check at full depth regardless of the size of the change.
- **Better rule:** VERIFY answers three questions (criteria met, wired, tests prove it); the rest is checked only when the brief names it.

#### F12 — VERIFY cannot say "this test is not worth having" — ROOT CAUSE
- **Surface:** every test-quality flag is for a defective test: L131 (a) to (c), L133-136 (d) to (g). L127-128: "judge from it whether the changed lines/branches are adequately covered."
- **Effect:** under-testing is a finding from five directions; redundancy, duplication across tiers and a test of what no criterion asks are not findings at all. Survey mode (L57-71) is the only place a removal can be proposed, and it is a separate chore on `develop` "for the user's approval".
- **Better rule:** VERIFY reports a test that no criterion needs, or that another test already proves, and that finding removes the test.

#### F13 — VERIFY can create contract mid-CR — ROOT CAUSE (mid-CR spec edits)
- **Surface:** `orchestration-common.md` L75: "A new contract VERIFY finds still goes AC → RED → FIX: the RED agent runs in the FIX cycle, alongside the FIX agent — never in the closed VERIFY cycle."
- **Effect:** the standing procedure for a post-implementation review is to add an acceptance criterion, then tests, then a fix. That is a spec edit after the branch is cut, written as the normal path.
- **Same shape before implementation:** `verify.md.tmpl` L54: each pre-review finding "names its checklist item, the spec section or AC it needs, and says whether it adds scope or corrects it". There is no "this criterion is over-specified, remove it" disposition.
- **Better rule:** a contract VERIFY discovers is a new CR or a user decision, not a cycle of the CR in flight; the pre-review may recommend deleting a criterion.

#### F14 — FIX is a first-class, always-available phase — CONTRIBUTING
- **Surface:** 5 of the 20 generated agents are FIX agents; `fix` is a cycle kind (`cycle-add --kind fix`). `verify.md.tmpl` L186: "whatever needs fixing runs in its own FIX cycle afterwards". `fix.md.tmpl` L14: "you do NOT decide what to fix". L77: "if VERIFY found a missing/weak test and the orchestrator approved fixing it, you MAY edit tests".
- **Effect:** the path from finding to FIX has no friction and no party that can say the finding is not worth a cycle. FIX's only check is L64: "verify the issue still exists."
- **One-way again:** L77: "fixed by wiring the real caller, not by deleting the API or adding a test caller"; L126 prohibits "Deleting an API to satisfy a caller-existence finding." Surplus surface can only grow into wired code.
- **Better rule:** a FIX cycle is an exception the orchestrator justifies (which criterion failed and why RED/GREEN missed it); FIX may answer a finding with "delete it" when the criterion does not need the code.

---

### 4. Findings: restated rules

#### F15 — The templates restate what they say is "cited, not restated" — CONTRIBUTING
- **Surface:** `red.md.tmpl` L8: "## Universal procedure — READ FIRST (cited, not restated)". `sub-agent-procedure.md` L65: "Your agent definition, your stack file and the `crucible` skill point here rather than restate it."
- **What is restated:**
  - "Test runs go through the client": 5 bullets, in all 4 templates and 2 `skills-src` files, pinned by 6 test modules.
  - "Learning a tool": 5 templates (the four roles and general-purpose) and 2 `skills-src` files.
  - The AXI-envelope rule and the temporary-files rule: every template, as a list in RED and GREEN and as one ~1,900-character paragraph in VERIFY (L82) and FIX (L52).
  - The registration paragraph with its HTTP 409 text: all four role templates.
  - The 10-line test-tiers block: verbatim in all four, including GREEN, which writes no tests.
- **Effect:** a rule change is five to seven edits plus 20 regenerated files plus the tests that pin the phrase. Copies drift in form (list versus paragraph) while the gates keep them alive.
- **Better rule:** one home per rule; a role definition holds only what that role does differently.

#### F16 — `tier_guidance` and `mechanics` go to every role — MINOR
- **Surface:** `python.toml` `tier_guidance` (~3.5 KB) and `mechanics` (~3.3 KB) render into all four roles. Much of the tier text is orchestrator fact: "`regression` is FULL discovery ... belongs to the orchestrator's merge gate, not to a phase agent".
- **Effect:** 6.9 KB of a 22.6 KB GREEN agent tells it about gates it must not run.

---

### 5. The generation strategy

**Verdict: the wrong tool for the variation that exists.**

- **What varies is small.** Seven slots (`display_name`, `register_command`, `unregister_command`, `test_command`, `stack_mechanics`, `role_gotchas`, `tier_guidance`). 71% of a RED agent is the same in python and rust.
- **Two mechanisms carry stack knowledge.** python, bun and arduino set `skills = []` for every role and inline everything. quarkus and rust load a stack skill (`java-stack`, 178 KB with references; `rust-stack`) and still inline `mechanics`. Neither is the rule.
- **What it costs:**
  - 557 KB of rendered output committed and re-committed: 48 of 53 source commits also touch `generator/agents`, at 4.6 rendered lines per source line.
  - 43 of 124 test modules name the templates, stacks or rendered agents; 338 `assertIn`-family lines sit in the 30 modules that name those directories. These are tests of prose.
  - Each agent loads 5.6k to 8.8k tokens before it reads the brief, over half of it ceremony.
- **What breaks when a rule changes:** the template copies (up to 5), `sub-agent-procedure.md`, the stack `gotchas` that restate it in dialect, the 20 rendered files, `build.py --check`, and each test that pins the phrase. "Prove every test BOTH ways" alone is pinned by 3 test modules.
- **What generation does not give:** no agent is smaller for it, and no rule is stated once because of it. The cross-product multiplies text, not behaviour.
- **Alternative:** four role definitions, stack-free, each under ~80 lines; one stack skill per stack holding commands and gotchas, loaded by name. If generation stays, stop committing rendered output and replace the prose gates with one test that the render succeeds and fills every slot.
- **`build.py`:** roughly a third of its 278 lines renders unrelated targets (`scripts/toon.py`, the pi-package README). One line.

---

### 6. Root causes, ranked

1. **Every rule on test volume points up.** RED's goal is "comprehensive" (F1); each spec item multiplies into happy + error paths × four assertion classes (F2); GREEN and VERIFY both audit for missing tests (F4, F12); deletion needs user approval (F5). No agent may say a test is not worth having.
2. **The agents demand an over-specified spec.** RED must assert "exact names, signatures, field/enum values, exception types/messages, argv" from the spec and escalates when a criterion is "too vague to assert" (F3). CR-MDB-142 names the strings; they are still in the templates.
3. **VERIFY is built to return findings, and a finding is built to become a FIX cycle.** A three-tier form with numbered slots (F8), two tiers with no consequence rule (F9), a style-admitting test for what counts (F10), and a frictionless FIX phase (F14).
4. **Post-implementation review is allowed to write contract.** "A new contract VERIFY finds still goes AC → RED → FIX" makes a mid-CR spec edit the documented path (F13).
5. **Templates × stacks multiplies text and gates it with tests.** 71% identical across stacks, 58% ceremony, 557 KB committed, 43 of 124 test modules coupled to it (§5, F15).

### 7. Summary

- A rendered RED or VERIFY agent is 260 to 270 lines, about 7.6k to 8.8k tokens; GREEN and FIX about 5.6k to 6.9k.
- 54% to 60% of each is workflow ceremony; 29% of RED is test guidance, all of it on strength, none on whether to write the test.
- RED is told to be "comprehensive", to give every spec item a behavioural test with a happy and an error path, and to meet four assertion classes.
- RED must assert exact spec names, signatures and messages, and escalates a vague criterion: this pulls implementation detail into specs.
- GREEN stops the cycle for a missing test and says nothing about a surplus one; it also contradicts RED's "reviewed, not tested" rule.
- VERIFY has seven mandatory checks and seven test-defect flags, none for a redundant test.
- VERIFY's report form has three numbered finding tiers and no rule tying the two non-blocking tiers to a verdict.
- A VERIFY finding becomes a FIX cycle on approval, and a "new contract" becomes AC → RED → FIX inside the CR in flight.
- The same rules are restated in four or five templates, the sub-agent procedure and the stack files, despite "cited, not restated".
- Generation fills seven slots, commits 557 KB of output, and couples 43 of 124 test modules to prose; four stack-free role files plus a stack skill would carry the same content.

## R2 — Workflow skills: where spec creep and excess tests come from

Scope: `skills-src/{model-b,cr-authoring,gap-analysis,crucible,git-workflow,bootstrap,shutdown}` and Model B's `AGENTS.md`, on develop `56733ba`. All files were read whole. Line numbers were checked with `grep -n -F` on that commit. Short names used below: `common` = `model-b/references/orchestration-common.md`, `mainline` = `orchestration-mainline.md`, `sub-agent` = `sub-agent-procedure.md`.

### 1. Measurements

#### 1.1 Size today

Command: `wc -lw` over `git ls-files` of the seven skills plus `AGENTS.md`.

| File | Lines | Words |
|---|---|---|
| AGENTS.md | 216 | 4596 |
| bootstrap/SKILL.md | 421 | 4184 |
| cr-authoring/SKILL.md | 181 | 2543 |
| cr-authoring/references/creq-cres.md | 169 | 822 |
| crucible/SKILL.md | 392 | 4111 |
| crucible/references/*.md (5 files) | 133 | 972 |
| gap-analysis/SKILL.md | 348 | 3871 |
| git-workflow/SKILL.md | 417 | 3999 |
| model-b/SKILL.md | 80 | 1560 |
| model-b/references/orchestration-common.md | 421 | 7715 |
| model-b/references/orchestration-mainline.md | 75 | 1305 |
| model-b/references/orchestration-track.md | 73 | 1595 |
| model-b/references/sandesh.md | 65 | 1169 |
| model-b/references/sub-agent-procedure.md | 127 | 2399 |
| shutdown/SKILL.md | 330 | 3318 |
| **Total** | **3448** | **44159** |

#### 1.2 Growth

Command: `git log --follow --format='%h %as' --name-only -- <file>`, then `git show <h>:<path> | wc -lw` at the first, quartile and last commits.

| File | Commits | First version (lines/words) | Now (lines/words) | Word growth |
|---|---|---|---|---|
| AGENTS.md | 236 | 07-20: 26/320 | 216/4596 | ×14 |
| orchestration-common | 58 | 07-20: 76/1474 | 421/7715 | ×5.2 |
| crucible | 41 | 07-22: 122/1088 | 392/4111 | ×3.8 |
| sub-agent-procedure | 28 | 07-22: 44/660 | 127/2399 | ×3.6 |
| git-workflow | 41 | 07-22: 163/1262 | 417/3999 | ×3.2 |
| bootstrap | 40 | 07-22: 217/1975 | 421/4184 | ×2.1 |
| model-b/SKILL.md | 32 | 07-22: 62/848 | 80/1560 | ×1.8 |
| cr-authoring | 22 | 07-22: 117/1588 | 181/2543 | ×1.6 |
| shutdown | 33 | 07-22: 213/2100 | 330/3318 | ×1.6 |
| gap-analysis | 12 | 09-26: 270/3021 (adopted) | 348/3871 | ×1.28 |

- **Commits per month** (`git log --format=%as -- AGENTS.md <7 skills> | cut -c1-7 | sort | uniq -c`): Jul 9, Aug 3, Sep 104, Oct 156, Nov 6, Dec 100.
- **Churn since 2026-10-01** (`git log --since=2026-10-01 --numstat`), added/removed lines:
  - common +376/−100
  - git-workflow +344/−147
  - crucible +323/−120
  - bootstrap +285/−125
  - shutdown +195/−121
  - gap-analysis +112/−35
  - cr-authoring +99/−42
  - sub-agent +88/−15
  - AGENTS.md +621/−557
- Nothing shrinks. `common` line 3 still calls itself "this is the crisp rule set".

#### 1.3 Rule mass and provenance

- **Emphasis markers** (`grep -rhoE` over the same set): `NON-NEGOTIABLE` 11, `MANDATORY` 3.
- **Incident provenance in the seven skills:** 13 CR ids (`CR-(MDB|CRU)-NNN`) and 20 ISO dates.
- **"architecture" in any form** (`grep -rnoiE 'architectur[a-z]*'`): 5 hits in all 3,448 lines.
  - Two are headings or labels (AGENTS.md:16, cr-authoring:23).
  - cr-authoring:48 and mainline:17 mention it once each.
  - gap-analysis has exactly one, line 86, a checkbox.
- **Tests naming a workflow skill:** 56 of 124 test modules (`grep -lE 'gap-analysis|cr-authoring|orchestration-common|sub-agent-procedure|skills-src/bootstrap|skills-src/shutdown|git-workflow|crucible/SKILL|"bootstrap"|"shutdown"' tests/test_*.py`).
- **Skill commits that also touch `tests/`:** 13 of 182. This is a floor, because RED commits are test-only and land separately.

#### 1.4 Gap analysis: count

10 dimensions, 25 numbered rules, and a Step 0. Line 57: "All ten are checked, every time."

### 2. What an orchestrator must read before starting one CR

| When | Files | Lines | Words |
|---|---|---|---|
| Session start (bootstrap Step 0.5: "mandatory reading, not a skim") | bootstrap 421, common 421, mainline 75, sandesh 65, AGENTS.md 216, model-b/SKILL.md 80 | 1278 | 20529 |
| Per CR | gap-analysis 348, cr-authoring 181, crucible 392 + python reference 42, git-workflow 417, sub-agent 127 (to write briefs) | 1507 | 17256 |
| **Total before the first RED** | | **2785** | **37785** |

The total excludes the spec, the PRD sections, the rendered `crucible-report-python` skill (1,174 words) and the root AGENTS.md.

This is not defensible. By my section-by-section estimate, about 380 of the 2,785 lines (14%) concern what to build and what to test:

- gap-analysis dimensions, about 200 lines;
- cr-authoring spec and AC sections, about 60;
- `common` cycle, brief and integration-gate sections, about 80;
- sub-agent TDD section, about 40.

The rest is tool operation, session plumbing, release mechanics and rules about rules. Measured blocks no CR start needs:

- git-workflow § Releases, lines 154–389: 236 lines, 2,308 words.
- crucible lines 127–334, verb and flag documentation: 208 lines, 2,207 words.
- `common` § Memory, from line 350: 72 lines, 902 words.
- `common` § Chores, lines 226–294: 69 lines, 1,057 words.
- Track and multi-mode text that is inert in a solo project: lines matching `track` number 54 in bootstrap, 45 in shutdown, 28 in `common`.

### 3. Findings

Each finding gives the surface, what it makes an agent do, a severity, and a proposal for the user to decide.

#### A. Rules that add specification or tests

**A1 — The sentence → AC → assertion pipeline. ROOT CAUSE.**

Three rules chain:
- cr-authoring:74: "Each AC must be directly translatable to a test assertion — exact field names/types/numbers, exact enum variant names + values, exact method signatures, exact observable outcomes."
- gap-analysis:279 (Rule 14): "**Every requirement lives in an AC, or it is not a requirement**", with the instruction to "walk EVERY sentence of every §S section and ask: is this discharged by a named AC?"
- common:218: "ACs are precise testable gates: exact field names/types/numbers, enum variants, signatures."

Together they give one AC per spec sentence and one assertion per AC, so test count scales with prose length. The only brake is the "(reviewed, not tested)" mark in cr-authoring's AC section. It exempts docs and config text, not behaviour.

CR-MDB-142 item 2 removes the exact-fields wording. It leaves Rule 14 and the "directly translatable" equation in place, and it moves the field detail to the RED brief, where RED still writes one test per field.

*Better rule:* an AC states an outcome a user of the system can observe. One AC may be proved by one test, by a shared test, or by review. Rule 14's sentence walk is replaced by "delete a sentence no AC needs".

**A2 — Four artefacts per public symbol. ROOT CAUSE.**

cr-authoring:83–90, "Integration ACs are MANDATORY for any API-additive CR (non-negotiable)": "For **every** new public method/function/type/config field, ship:" a Unit AC, an Integration requirement naming "the EXACT production path", an Integration test, and a "Caller-existence AC (mechanically auditable) — a grep returning ≥1 non-test caller".

This multiplies ACs by four per symbol and puts `<file>:<fn>` in the spec. It also contradicts common:138: "Fewer wiring-proving tests beat many unit tests: reject a test set that inflates the count without proving the call path." The contradiction is unresolved, and CR-MDB-142 does not touch this section.

*Better rule:* one test per feature through the real entry point proves wiring. A unit test is added only where logic branches in ways the entry-point test cannot reach cheaply. Drop the caller-grep AC, because the integration test already proves a caller exists.

**A3 — Three gap-analysis dimensions exist to mint ACs. ROOT CAUSE.**

- Dimension 8, gap-analysis:200: "A hit the spec does not cover is a gap, not a follow-up."
- Dimension 9, gap-analysis:215: "Each case is covered by an AC, or named as a non-goal." Its matrix is stack × agent role × orchestrator role × tool present, absent or unknown × repo shape × earlier scaffold × upstream down.
- Dimension 10, gap-analysis:220: "Any path that could break one gets an AC."
- Rule 15, gap-analysis:288–292: "make the caller count itself the assertion" (line 291); "specify **every exit path**" (lines 291–292).
- Rule 16, gap-analysis:300: "find its other production callers and the behaviour tests that exercise them".

Subtraction has one dimension (7, cost) and rules 8–10, which restate it. Every analysis therefore ends with more ACs than it started with.

*Better rule:* reach, matrix and invariants produce risks, ranked. Only a risk the user accepts becomes scope, and the default disposition is non-goal.

**A4 — No skill says when a test is warranted. ROOT CAUSE (a gap).**

None of the 3,448 lines gives a condition for writing a unit, integration or e2e test, or a tier choice. sub-agent's TDD section gives the steps only. The sole limiters are common:138 and the "(reviewed, not tested)" mark. RED's only signal is the AC list, so A1–A3 decide the count.

*Better rule:* state the warrant in sub-agent.
- Unit: branching logic with more than one non-trivial path.
- Integration: one per feature at the real entry point.
- e2e: only for a path crossing a process or tool boundary that an integration test cannot reach.
- Never: text, layout, counts.

**A5 — A spec silent on HOW is treated as a defect. CONTRIBUTING.**

- gap-analysis:69: "Read EVERY code example in the spec", followed by checks of signatures, enum values, field names and constructor argument order. This presupposes that specs carry code.
- mainline:34, the design-gap rule for a CR that "doesn't say HOW": escalate, "never invent a" pragmatic choice.
- gap-analysis:310 (Rule 19): "Surface design forks; never self-resolve them into the spec".
- common:45 lists "a criterion's intent" as the user's call.

Each mechanism choice becomes a ruling, and each ruling becomes spec text and then an AC. Rule 21's third trigger (gap-analysis:325, "its gap analysis needed a ruling from the user") then forces a pre-review. CR-MDB-142 item 3 says of that trigger: "It fired on nearly every CR."

*Better rule:* a spec carries no code. A choice that changes no AC is the implementer's, recorded in the commit.

**A6 — Completeness bias and the deferred sweep. CONTRIBUTING.**

- mainline:68: "**Favour complete features.**"
- mainline:66: "fold routed items into the spec" (the deferred VERIFY items, at each gap analysis).
- mainline:70: "payload/API shape choices" at every wave start.

The next CR inherits the last CR's nits as scope.

*Better rule:* a deferred item is a board item with its own priority. It is never folded into an unrelated spec.

**A7 — A finding leaves no trail in the spec. CONTRIBUTING.**

- common:61: "**Gap-analysis output ≠ spec.**"
- cr-authoring:55, the "no process pollution" section: changes fold silently.

After analysis nobody can see which ACs the feature needed and which a dimension minted. So AC growth per analysis is not measured anywhere.

*Better rule:* the analysis reports ACs before and after, and the user approves the delta.

**A8 — The pre-review looks only for missing things. CONTRIBUTING.**

Rule 24's checklist (gap-analysis:336–338) includes "a missing failure path or edge case". It has no finding kind for an over-specified or unneeded criterion. The second reader can only add.

*Better rule:* the pre-review's first question is which ACs can be deleted without changing what the user gets.

#### B. The gap analysis, dimension by dimension and rule by rule

**B1 — The triangle has the wrong third vertex. ROOT CAUSE, against the addendum's standard.**

gap-analysis:57: "The first three are the core triangle (spec ↔ PRD ↔ code)". The user's triangle is code ↔ feature ↔ system architecture.

Architecture appears once in the skill, at line 86: "Check architectural boundaries — does the code respect the project's layer separation?" No dimension asks where the feature belongs in the system, which module owns it, or which existing contract it changes.

The PRD stands in for architecture, and a PRD is a requirements record. The analysis therefore verifies text against text (signatures, enum values, field names) and leaves the structural question to VERIFY. That is where FIX cycles start.

*Better rule:* three questions before anything else.
1. What does the code do today on this path?
2. What does the feature change for its user?
3. Which module or contract owns that change, and what else depends on it?

Text-level checks belong to RED.

**B2 — Dimensions.**

- **Earn their keep:** 1–3 (re-aimed as in B1), 4 (existing mechanisms), 7 (cost).
- **Special cases of Dimension 2, mergeable:** 5 (design lineage) and 6 (public-symbol removal). Reach is checked three times: Dimension 6, Dimension 8 and Rule 16.
- **AC generators:** 8, 9, 10 (finding A3).
- **Single-incident content:**
  - Dimension 3's bounded-surface sub-section, with gap-analysis:115 "Field evidence (2026-09-06)" about one 300px wave box on Crucible's board.
  - Dimension 7's field evidence at gap-analysis:179 (CR-CRU-101).

**B3 — Rules, 25 of them.**

- **Restate a dimension or Step 0:** 3, 4, 6 (Dimensions 2 and 3); 8, 9, 10 (Dimension 7); 11, 13 (Step 0); 12 (Dimension 3).
- **Written after one incident, by their own text:**
  - Step 0 and Rule 11 (gap-analysis:31, "Recorded 2026-09-06 after this step's absence cost a cycle.").
  - Rule 12 (the wave box).
  - Rule 14 (gap-analysis:279, "added 2026-09-07 after four" FIX passes on one CR).
  - Rule 15 (field evidence at gap-analysis:294, five clients).
- **Process about process:** 20–25 (see C2).
- **Carry weight alone:** 2, 7, 16's first half, 17, 18, 19 (its first half).
- So about 6 of 25 are independent analytical rules.

**B4 — The author analyses the author's own spec. CONTRIBUTING.**

gap-analysis:257 (Rule 1): "**Never delegate this analysis to a sub-agent** — this is the orchestrator's responsibility." The orchestrator that wrote or owns the spec checks it, with 37k words of process already in context. Rules 20–25 then add an independent pre-review to compensate, which is a second process built to patch the first.

*Better rule:* either the analysis is independent, or the pre-review is. Not both, and not with a record-keeping rule on top.

#### C. Process about process

**C1 — "The rules bind as written". CONTRIBUTING.**

common:34–51. Line 36: "They are never overridden, reinterpreted or worked around because it seems better, faster or more helpful." This is a rule whose subject is the other rules. It freezes every rule in A1–A3, so an orchestrator who sees a spec bloating must follow the rule and ask.

**C2 — Pre-review machinery, Rules 20–25. CONTRIBUTING.**

The rules cover triggers, who and where, re-scoring, the checklist, and a three-form record in the spec's Status line (gap-analysis:342–346, including "Pre-review: none"). The same event already has a board milestone (`--type design-review`, AGENTS.md Workflow Rules). The spec's Status line duplicates board state.

**C3 — The Status flip. MINOR, but typical.**

"Last commit on the branch" is stated at common:308, :332 and :338, and again at AGENTS.md:212. common:333 then adds a rule for repairing the rule's lapse: "is repaired by a chore on develop, checked against the board". The board's `cr-close` already records the state.

**C4 — Chores. CONTRIBUTING.**

common:226–294 (69 lines, 1,057 words) is a process for non-CR work, with its own board identity scheme and a prune procedure for guard tests. The system already classifies its own guard tests as a defect class, while AGENTS.md says "Most tests are structural gates".

**C5 — A standing test-hygiene CR per release. CONTRIBUTING.**

model-b/SKILL.md:54 and git-workflow:174: "Every release carries a test-hygiene CR". This is a permanent cleanup of tests the process produces, and an admission that the upstream rules over-produce.

**C6 — Text gating text. ROOT CAUSE for rule accretion.**

- AGENTS.md's docs-only rule names 12 test modules to run before a docs commit.
- 56 of 124 test modules name a workflow skill.
- AGENTS.md § Testing & QA is 42 lines and 1,276 words, mostly a skip inventory and baselines. They are rewritten at every close-out: 236 commits, and +621/−557 lines since October.

Because skill prose is pinned by tests, changing a rule is a CR with RED and GREEN. So rules are appended, not rewritten (see the growth table).

*Better rule:* no test reads skill prose. A skill is reviewed, and its behaviour is tested by running an agent on a fixture.

#### D. Skills that duplicate, wrap or fight a tool

**D1 — The crucible skill is a changelog of the client's help. CONTRIBUTING.**

- crucible:127–334 restates verbs, flags and refusal texts in 208 lines.
- Two sections are named after releases: crucible:249 "The 0.3.0 verb surface" and :301 "The 0.5.0 verbs".
- crucible:129 keeps a mechanism it calls "RETIRED".
- common:194 says the opposite: "Learning a tool by running it (NON-NEGOTIABLE)".
- cr-authoring's queue section and model-b/SKILL.md §4.3 restate `cr-plan` and `plan-file` flags again.

*Better rule:* the skill keeps who runs which verb and when. Flags come from `--help`.

**D2 — The envelope rule fights lean-ctx. CONTRIBUTING.**

"read whole" has 18 hits in 5 of these files and appears in 5 generator templates (`grep -rlE 'read whole'`). common:105 copies it into every brief: "Every dispatch brief carries the AXI envelope rule". The cause is that lean-ctx compression reshapes AXI output. The fix chosen was about 330 words of prose repeated in 10 files, where a pass-through for AXI commands in the tool's config would do.

**D3 — Memory. CONTRIBUTING.**

common:350–421 (72 lines) and bootstrap Step 0.6 manage lean-ctx's knowledge store against its own decay and archive behaviour. Examples: common:378 "kept to 10 facts", common:417 "Decay compounds on every write." This is a skill working around a tool's design.

**D4 — Prose duplicates hooks. MINOR.**

- git-workflow:51, "The forbidden raw forms", duplicates `block-raw-git-flow`.
- sub-agent's worktree boundary duplicates `block-write-outside-worktree`.
- "Test runs go through the client" (common:174, sub-agent, crucible, AGENTS.md, gap-analysis Step 0) duplicates the direct-runner hooks.

The hook already states the reason when it blocks.

**D5 — Bootstrap re-implements the client's interpreter resolution. MINOR.**

Step 0.7 does the resolution by hand, then defers to the client's `--help` as the authority.

**D6 — git-workflow carries release mechanics. MINOR.**

Lines 154–389 are 236 lines of release mechanics, including a Java Maven 10-step, in the skill every CR loads. The workflow is rendered from `workflows-src/` and `modelb-axi release-check` exists.

**D7 — Stale contradiction. MINOR.**

model-b/SKILL.md:68 says Electronics "is EXCLUDED from Model B". AGENTS.md says it returns through CR-MDB-102.

#### E. Rules stated in more than one place

| Rule | Places |
|---|---|
| Envelope read whole | common:182, sub-agent, crucible:346, AGENTS.md, model-b/SKILL.md §7, sandesh.md, 5 templates |
| Tests through the client | common:174, sub-agent, crucible, AGENTS.md, gap-analysis Step 0 |
| Patch CR for mid-cycle scope | cr-authoring:149, common, mainline (twice), track, gap-analysis Rule 17 (5 files) |
| ACs are exact | cr-authoring:72–81, common:218 |
| Wire the call path | cr-authoring:83–90, common:131–138, mainline |
| Status flip is the last commit | common:308, :332, :338, AGENTS.md:212, AGENTS.md Testing & QA step 6 |
| Pre-review trigger | gap-analysis Rule 21, common:53–61, mainline:20, cr-authoring ("Rule 21" named in 4 files) |
| Learning a tool; scratch files; context ledger | AGENTS.md, common, sub-agent, near-verbatim |
| `plan-file` flags | AGENTS.md, model-b/SKILL.md §4.3, crucible |
| Test-hygiene CR | model-b/SKILL.md:54, git-workflow:174 |
| Session stop and unregister order | common:12–24, bootstrap, shutdown, sandesh.md |

#### F. Against the addendum: rules that permit late spec edits and routine FIX cycles

Brief, as asked; reviewer 6 measures.

- **F1 — FIX is a planned kind.** common:71: "The plan holds IMPLEMENTATION cycles + VERIFY + FIX cycles". common:72: "**A VERIFY finding the user approves for fixing is fixed in its own FIX cycle**". common:316: "Two loops back into a fix cycle". The workflow has a lane for FIX and no rule that treats one as a failure to explain.
- **F2 — VERIFY may add contract.** common:75: "A new contract VERIFY finds still goes AC → RED → FIX". This is a sanctioned AC addition after implementation.
- **F3 — Spec edits on the branch are normal flow.** common:81: "revise its spec on its branch and continue". common:220: "A change to a CR's own spec, once its branch exists, is committed on that branch". cr-authoring:149 allows edits for "defects against that CR's own contracts".
- **F4 — The board makes FIX the cheapest change.** crucible:273–275: a `fix` append needs only a label, while an insert needs `--reason`, `--cause` and `--spec-ref`. No cause is recorded for a FIX.
- **F5 — No feedback loop.** gap-analysis:306 calls a mid-cycle spec change "a gap-analysis miss" to be logged. No rule says where, and no rule traces a FIX cycle back to the dimension that missed it. Misses produce new rules (B3), not a measured miss rate.

*Better rule:* a FIX cycle records its cause (analysis miss, spec defect or implementation defect). A second FIX on one CR stops the CR for a re-analysis against the B1 triangle.

### 4. Root causes, ranked

1. **AC = assertion, sentence = AC** (A1, A3). The spec's length decides the test count, and three dimensions plus Rules 14–16 exist to lengthen it. CR-MDB-142 removes one wording and leaves the pipeline.
2. **No test-warrant rule; a contradictory wiring rule** (A2, A4). The only quantity rules are "four artefacts per public symbol" and its opposite, "fewer wiring-proving tests".
3. **The gap analysis triangulates text, not architecture** (B1, B4). It checks spec ↔ PRD ↔ code, by the spec's own author. The structural question is first asked by VERIFY, hence F1–F5.
4. **Incidents become permanent rules, and tests pin the prose** (B3, C1, C6). Each miss adds a rule, "the rules bind as written" forbids dropping one, and 56 test modules make rewriting cost a CR. `common` grew ×5.2 and AGENTS.md ×14.
5. **The skills re-document and work around the tools** (D1–D4). About 500 lines restate client help, hooks, lean-ctx behaviour and board state. This is why an orchestrator reads 2,785 lines before RED.

### 5. Summary

1. The seven skills plus AGENTS.md are 3,448 lines and 44,159 words. An orchestrator reads 2,785 lines (about 37.8k words) before a first RED, and about 14% of that concerns the feature or its tests.
2. Nothing has shrunk since July: `common` ×5.2, crucible ×3.8, sub-agent ×3.6, AGENTS.md ×14.
3. cr-authoring:74 and gap-analysis Rule 14 turn every spec sentence into an AC and every AC into an assertion.
4. cr-authoring:83–90 demands four artefacts per public symbol; common:138 says the opposite. Neither is resolved.
5. Gap-analysis Dimensions 8–10 and Rules 14–16 add ACs; only Dimension 7 subtracts. About 6 of the 25 rules are independent analysis.
6. The skill's triangle is spec ↔ PRD ↔ code. Architecture is one checkbox (line 86), so the analysis does not meet the user's definition.
7. FIX cycles and on-branch spec edits are planned, sanctioned and the cheapest board operation. No rule records a FIX's cause.
8. No skill states when a unit, integration or e2e test is warranted.
9. Six rules, a Status-line record, a "rules bind as written" section, a chores process and a per-release test-hygiene CR are process about process.
10. CR-MDB-142 addresses the exact-fields wording, one trigger and DRY. It leaves A1's equation, A2, A3, A4, B1 and C6 standing, and it relocates contract detail to the RED brief without limiting what RED tests.

## R3 — The design record and the vision

Reviewer angle 3. Read-only. Repo at develop, 2026-12-19. All counts measured; the command is given under each table.
Dates are the repository's own (first commit 2026-07-20, last 2026-12-19; 1,954 non-merge commits).

### 0. Measurements

#### 0.1 The PRD (`docs/research/PRD-model-b-rationalization.md`)

| Measure | First commit (2026-07-20) | Now |
|---|---|---|
| lines / words / bytes | 75 / 1,068 / 8,739 | 446 / 15,723 / 107,102 |
| commits to the file | 1 | 119 |
| words at month end | — | 2026-11-30: 12,941 · 2026-12-31: 15,723 |

- Growth ×14.7 in words. No decision was added to the original ten except D11 (line 364); the growth is amendment text.
- Bold `**AMENDED` lead-ins: 56. Bold `**Ruled` lead-ins: 14. Dated parenthetical amendment markers: 43.
- Word counts: `goal`/`goals` 2 (one of them inside "non-goals", line 144); `TDD` 8; `test strategy` 0;
  `unit test|integration test|e2e|end-to-end` 1.
- Highest CR cited: CR-MDB-128. CR-MDB-142 (the 2026-12-18 correction on what a spec is): 0 mentions.
- Title, unchanged since day one: "PRD — Model B Rationalization (memory → dynamic skill tree, AXI-complete tooling)".
- `AGENTS.md:14,64,119` still say the PRD's decisions are "D1–D10"; the PRD has D11 (`PRD:364`).

Commands: `wc -lwc`; `git log --oneline --follow -- <PRD> | wc -l`; `git show <first>:<PRD> | wc -lwc`;
`grep -oE '(\*\*)(AMENDED|Ruled)' | sort | uniq -c`; `grep -oiw 'goal\|goals'`; `grep -o TDD`;
`grep -oE 'CR-MDB-[0-9]+' | sort -u | tail -1`.

#### 0.2 The design notes (`docs/research/DN-*.md`)

| File | lines | words | decision headings | amend/supersede markers | commits | Status line |
|---|---|---|---|---|---|---|
| DN-multi-harness-deploy-model | 1,717 | 20,076 | 31 (D1–D31) | 43 (+29 lines with "supersed") | 98 | "ADOPTED (user-ruled 2026-09-18; §D16 added 2026-09-21)" |
| DN-four-harnesses | 249 | 4,176 | 12 sections, rulings R1–R13 | 1 | 3 | "RULED 2026-12-13 (§7.1)" |
| DN-scaffold-packaging | 206 | 2,482 | 10 | 0 | 6 | "ACTIVE (design record for CR-MDB-014 → CR-MDB-013)" |
| DN-rationalization-plan-review | 119 | 1,781 | 0 | 2 | 6 | none |
| DN-model-b-language | 109 | 1,221 | 0 | 0 | 1 | "LOCKED" |
| DN-harness-agnostic-hooks | 36 | 782 | 0 | 0 | 3 | "DRAFT (… implementation rides CR-MDB-013/015)" |

DN-multi-harness-deploy-model words at month end: 2026-09-30 8,760 · 10-31 14,333 · 11-30 17,215 · 12-31 20,076.

Amendment markers inside each decision's own section of DN-multi-harness-deploy-model
(`awk` per `### D` section counting `AMENDED|Amended|SUPERSEDED|Superseded|superseded|Supersedes`):
17 of 31 decisions carry at least one (D21: 7, D26: 6, D27: 6, D25: 4, D17: 3, D29: 3, D4: 2, D16: 2, and nine with 1);
14 carry none of those marker words (D1, D3, D8, D9, D13, D14, D15, D18, D19, D22, D23, D24, D30, D31; D1 has a
"RETIRED" note at line 63 and D3 a dated 2026-12-07 note at line 103, so 12 are untouched).
Italic/bold SUPERSEDED notes sit at lines 13, 73 (D2), 112 (D4), 125 (D5), 153 (D6), 160 (D7), 200 (D10), 267 (D11),
313 (D12), 561 (D16), 1565 (D29): eight decisions (D2, D4, D5, D6, D7, D10, D11, D12) are dead OMP-era text still in
the file, D16 is superseded in part, and D14 is reversed by D31 (line 1704) with no note in D14's own section
(`awk` over D14's section, `grep -c D31` = 0; the same for D13).

#### 0.3 CR specs over time (`docs/changes/CR-MDB-*.md`, 141 files, 257,022 words)

| CRs | first spec commit | n | mean words | max words (CR) | mean `## ` | mean distinct `§S` | mean other CRs cited |
|---|---|---|---|---|---|---|---|
| 001–020 | 2026-07-20 | 19 | 1,108 | 5,605 (017) | 5.5 | 5.2 | 3.1 |
| 021–040 | 2026-08-27 | 20 | 1,998 | 4,924 (022) | 5.6 | 5.8 | 5.3 |
| 041–060 | 2026-09-25 | 20 | 1,601 | 2,502 (052) | 3.9 | 4.0 | 3.9 |
| 061–080 | 2026-10-10 | 20 | 2,259 | 6,970 (079) | 4.8 | 5.7 | 3.3 |
| 081–100 | 2026-10-19 | 20 | 3,175 | 6,605 (082) | 5.1 | 6.3 | 5.8 |
| 101–120 | 2026-11-08 | 20 | 2,219 | 3,584 (109) | 5.0 | 4.3 | 5.2 |
| 121–140 | 2026-12-07 | 20 | 471 | 1,527 (122) | 3.0 | 1.3 | 2.1 |
| 141–142 | 2026-12-18 | 2 | 719 | 1,102 (142) | 4.0 | 0.0 | 3.5 |

(121–140 is low because 129–138 are "SEED, not the finished spec" stubs, status PENDING.)

Acceptance criteria (list items or table rows inside the `## Acceptance criteria` section):

| CRs | specs with an AC section | mean AC items | words per AC item |
|---|---|---|---|
| 001–020 | 19/19 | 10.7 | 26 |
| 021–040 | 20/20 | 17.5 | 28 |
| 041–060 | 15/20 | 9.6 | 43 |
| 061–080 | 18/20 | 8.7 | 69 |
| 081–100 | 18/20 | 9.2 | 67 |
| 101–120 | 17/20 | 6.9 | 51 |
| 121–140 | 8/20 | 3.8 | 30 |
| 141–142 | 2/2 | 4.0 | 20 |

The number of criteria fell after CR-040; the words per criterion rose ×2.6 (26 → 69). A criterion stopped being a
line and became a paragraph.

Spec churn (`git log --follow` per spec file):

| CRs | mean commits per spec | specs edited after the CR's first `tests/` commit (status flips excluded) | mean such edits |
|---|---|---|---|
| 001–020 | 4.6 | 9/18 | 0.8 |
| 021–040 | 6.3 | 14/19 | 2.1 |
| 041–060 | 7.0 | 12/15 | 1.3 |
| 061–080 | 5.6 | 9/18 | 0.6 |
| 081–100 | 6.8 | 10/18 | 0.9 |
| 101–120 | 6.5 | 6/17 | 0.8 |
| 121–140 | 2.6 | 4/8 | 1.1 |

Total: 64 of 113 CRs with tests (57%) had their spec edited after RED began. Max: CR-052, 20 commits to its spec.

#### 0.4 Tests per CR (git: `+ def test_` / `- def test_` lines in non-merge commits under `tests/`, by CR id in the subject)

| CRs | CRs touching tests | test methods added | removed | mean added per CR |
|---|---|---|---|---|
| 001–020 | 17 | 411 | 6 | 24 |
| 021–040 | 19 | 1,049 | 114 | 55 |
| 041–060 | 15 | 1,251 | 138 | 83 |
| 061–080 | 18 | 1,457 | 55 | 81 |
| 081–100 | 18 | 1,321 | 72 | 73 |
| 101–120 | 17 | 626 | 181 | 37 |
| 121–140 | 8 | 202 | 3 | 25 |

Top ten: CR-068 246, CR-099 164, CR-047 162, CR-081 160, CR-078 153, CR-082 143, CR-071 133, CR-036 118, CR-062 117,
CR-095 113. Now: 5,769 test methods in 124 modules, 136,406 lines of test code against 13,637 lines in `modelb_axi/`
(10:1). Removals over the whole history: 571 of 6,333 added (9%). Spec words vs test methods added per CR: r = 0.36
(n = 112).

Test modules that name the design record or prose as their subject (`grep -l` over `tests/*.py`, of 124): the PRD 4;
a DN 30; a CR spec file or `docs/changes` 62; `AGENTS.md` 58; `skills-src` or `SKILL.md` 74.

#### 0.5 FIX work (commit subjects, non-merge)

| CRs | CRs with a commit naming `FIX`/"fix cycle" | such commits | CRs with a commit naming `VERIFY` or `FIX` | such commits |
|---|---|---|---|---|
| 001–020 | 9 | 14 | 3 | 5 |
| 021–040 | 16 | 55 | 11 | 32 |
| 041–060 | 15 | 101 | 15 | 56 |
| 061–080 | 13 | 43 | 14 | 45 |
| 081–100 | 14 | 48 | 15 | 61 |
| 101–120 | 14 | 47 | 15 | 67 |
| 121–140 | 8 | 29 | 5 | 12 |

78 CRs have at least one commit fixing a VERIFY finding (278 commits). From CR-021 onward a FIX pass is the norm, not
the exception: 70–80% of CRs with tests in every bucket. Example, CR-MDB-115: 2 RED commits, 2 GREEN commits, then
7 `fix(...)` commits citing VERIFY findings (N1–N4, S3) and one spec edit ("docs(changes): CR-MDB-115 §S1 the default
warns only after a GitHub origin").

Commit mix: 981 of 1,954 non-merge commits (50%) touch only prose (`docs/`, `skills-src/`, `AGENTS.md`,
`generator/templates|skills`, README, CHANGELOG). Only 16 commits touch prose and `tests/` together with no code —
a weak measure, because RED commits tests alone and the prose change follows in its own commit.

### 1. Findings

#### F1 — The record states a clean-up problem, never a goal. ROOT CAUSE

- Surface: `PRD:1` "# PRD — Model B Rationalization (memory → dynamic skill tree, AXI-complete tooling)" and `PRD:10`
  "The `~/.claude` user space grew organically into 24 memory files, ~50 skills, 29 agent definitions and ~20 scripts
  with four systemic defects:" (always-loaded bloat; no canonical Model B definition; duplicated foundations; doc↔tool
  drift, `PRD:12-15`).
- The stated goal at the start was to tidy one user's `~/.claude`. "Effective TDD" and "a goal-oriented spec" appear
  nowhere in the PRD. `TDD` occurs 8 times; its first use, `PRD:20`, is one item in a list of one-liners: "the
  non-negotiables as one-liners (no AI attribution; import hygiene; TDD discipline; clean-build-before-commit;
  destructive-op confirmation; lean-ctx tool preference)". `goal`/`goals` occurs twice.
- What it makes an orchestrator do: the gap analysis's first dimension is "spec vs PRD". With no goal in the PRD, the
  only thing a spec can be checked against is the PRD's mechanics (paths, flags, ids, amendments). A spec that agrees
  with every amendment passes; whether the CR serves a goal is never asked. That selects for mechanical specs.
- Better rule: one page of goals with measures, above the PRD; every CR names the goal it serves and the gap analysis
  rejects one that names none.

#### F2 — The gap analysis has no architecture corner and no goal corner. ROOT CAUSE (addendum)

- Surface: `skills-src/gap-analysis/SKILL.md` frontmatter: "A check along ten dimensions — spec vs PRD, spec vs code,
  code vs PRD, spec vs existing mechanisms, design-lineage, public-symbol removal, cost (is each criterion worth what
  satisfying it requires building), rule and behaviour reach, scenario matrix, and standing invariants."
  The word "architecture" occurs 0 times in its 3,871 words; `goal` once (`grep -ci`).
- Against the user's definition (a triangle of code state, the feature, and the system architecture, to refactor the
  spec toward goal alignment before implementation): corner 1 is covered ("spec vs code"), corner 2 is covered as
  accuracy checks, corner 3 is absent. "spec vs PRD" stands in for it, and the PRD has no architecture section.
- Its rules are accuracy rules: `SKILL.md:260-262` "Never trust memory or summaries — read the actual source code and
  PRDs", "Never assume enum values exist — check the enum file", "Never assume method signatures match — check the
  source". `SKILL.md:149` concedes it: "**The other nine dimensions ask whether a criterion is TRUE. This one asks
  whether it is WORTH IT.**" Nine of ten dimensions verify the spec's statements; one asks about cost; none asks
  whether the feature belongs in the system or what it should replace.
- What it produces: a spec made more exact, not better aimed. Exactness is added text (words per criterion ×2.6,
  §0.3). The misses surface later: 64 of 113 specs edited after RED began; 78 CRs with VERIFY-fix commits (§0.5).
- Better rule: three questions before any accuracy check — which goal does this serve, what in the architecture does
  it change or duplicate, what existing code already does part of it — and the output is a shorter spec or no CR.

#### F3 — FIX is written into the design as the usual last cycle. ROOT CAUSE (addendum)

- Surface: `PRD:233` (user rulings 2026-12-06, orchestrator's wording): "the only run it binds to a cycle is the
  close-out's pre-merge gate on the plan's last cycle (usually the FIX)". `AGENTS.md` § Workflow Rules lists a CR's
  agents as "its RED, GREEN, VERIFY, FIX and spec pre-review agents".
- Measured: a FIX pass in 70–80% of CRs with tests from CR-021 on (§0.5). The record treats it as normal and builds
  rules around it (which run binds, which cycle the gate rides on) rather than asking why VERIFY finds things.
- Why: VERIFY reads a spec of paragraph-length criteria; every clause is a possible finding; each finding is fixed by
  code plus tests. Spec length and FIX count feed each other.
- Better rule: a FIX cycle is a defect of the spec or the analysis and is recorded as one (cause: spec wrong, analysis
  missed, implementation wrong); the rate is a tracked measure.

#### F4 — "Every criterion is an executable test" is the design, from day one. ROOT CAUSE

- Surface: `PRD:413` (2026-07-20, orchestrator's wording): "Dogfood: AC gates are executable `unittest` checks in this
  repo, run + ingested via `python-crucible.py`." And, for every project, `skills-src/cr-authoring/SKILL.md:72-74`:
  "## ACs are precise testing gates (MANDATORY)" / "Each AC must be directly translatable to a test assertion — exact
  field names/types/numbers, exact enum variant names + values, exact method signatures, exact observable outcomes.
  Test: *"Can I write the assertion directly from this AC?"* If no, it's too vague." And `SKILL.md:83`: "## Integration
  ACs are MANDATORY for any API-additive CR (non-negotiable)".
- What it makes agents do: one criterion clause → at least one assertion, permanently. Model B's product is mostly
  prose, so its criteria are about prose, and its tests assert prose: 74 of 124 test modules name `skills-src` or
  `SKILL.md`, 62 name a CR spec or `docs/changes`, 58 name `AGENTS.md`, 30 name a DN. The first CR set the pattern
  (`CR-MDB-001` AC: "`wc -l < ~/.claude/AGENTS.md` ≤ 100.").
- Effect: 5,769 test methods, 136,406 test lines for 13,637 package lines. Spec length and tests added correlate only
  moderately (r = 0.36), so spec length is not the whole cause: the one-criterion-one-permanent-test rule is.
- CR-142 removes "exact fields" from the AC; it does not remove "every criterion is a permanent automated test".
- Better rule: a criterion is checked by the cheapest sufficient means, named in the spec (a behaviour test, a
  one-time check at VERIFY, a review); only behaviour of code that runs earns a permanent test.

#### F5 — No test strategy exists in the record; every test rule is additive. ROOT CAUSE

- Surface: PRD word counts: `test strategy` 0; `unit test|integration test|e2e|end-to-end` 1. "pyramid" appears twice
  (`PRD:202`, `PRD:243`), both pointing at Crucible's rules, e.g. `PRD:243`: "**The wiring gate needs a
  production-wiring test of whatever tier it earns** (P10): a test that drives the real production wiring from the
  entry point to the result; …".
- Every rule that says when to test says "must": "MANDATORY", "non-negotiable", "needs a … test". The first rule that
  says when not to test is `PRD:225`, 2026-12-04: "**Tests test features, never guard** … never pins a file list, a
  version, a count, an exact key set or the shape of source or prose." Four days later `PRD:226` narrowed it: "**What
  the system under test emits is asserted exactly** … the exact set of files `init` or `agents` writes is an output,
  a feature, not a file-list pin".
- Effect: agents have many reasons to add a test and none to decline one.
- Better rule: one page, owned by Model B: per tier (unit, integration, e2e) the condition that earns a test and the
  condition that forbids one, and VERIFY reports tests that fail the condition as findings.

#### F6 — The PRD is an amendment log. ROOT CAUSE of "lost track of the vision"

- Surface: §0.1. 56 `**AMENDED` and 14 `**Ruled` blocks in 446 lines; ×14.7 growth; 119 commits (21–25 a month since
  September). D5 ("Memory end-state", 3,424 words) and D6 ("Generated per-stack agents", 5,105 words) are 54% of the
  file, and their amendments are orchestration rules that have nothing to do with their headings: fix cycles, story
  points, what a chore is, the pre-review, test tiers, harness count (`PRD:270`, "four harnesses, and project roots
  only", filed under D6).
- A new reader cannot state the product's goals from it. They can state that `~/.claude` was messy in July.
- It contradicts its own rule: `PRD:213` (user, 2026-11-30): "**Orchestrator rules live in `orchestration-common`
  only** … no skill an orchestrator runs (bootstrap, shutdown or any other) restates or points to them" — while the
  PRD restates them at length, and `AGENTS.md` § Workflow Rules restates them again.
- What it makes an orchestrator do: "spec vs PRD" means reading 15,723 words of amendments; every ruling is written
  three or four times (PRD, DN, skill, `AGENTS.md`), then pinned by tests (4 modules name the PRD, 30 a DN).
- It carries 49 references to cross-project message numbers (`#1NNN`, 36 distinct): the reasons for its rules live in
  another project's mailbox.
- Better rule: the PRD holds goals, users, scope, non-goals and measures in two pages and changes only by the user's
  hand; rulings go to a dated decision log that is never a spec input; a rule lives in its skill only.

#### F7 — The design notes are decision journals, and reversals are not recorded where the decision stands. CONTRIBUTING

- Surface: §0.2. DN-multi-harness-deploy-model: 31 decisions, 20,076 words, 98 commits. Ten of 31 are dead or
  reversed; 17 are amended in place, D21 seven times, D26 six.
- D26's gate scope in seven weeks: 2026-10-28 full gate (`DN-MH:1245`); 2026-11-27 "the gate and VERIFY are scoped
  per CR" (`DN-MH:1264-1265`); 2026-12-06 "the pre-merge gate stays full; scoping moves to the phase agents' runs"
  (`DN-MH:1295-1296`); 2026-12-11 "no every-N count" (`DN-MH:1314`); 2026-12-18 scoped again (`CR-MDB-142:22`). Each
  flip was a CR with tests (CR-083, CR-115), and CR-142 will re-pin them.
- Reversals with no note at the decision: D14 ("Claude Code is DROPPED") has no mention of D31; D3 and D9 (installer
  ownership, re-run) have no mention of CR-MDB-128's project-roots-only; the PRD's D9/D10 sections have none either
  (`grep -cE 'CR-MDB-128|project roots only'` = 0); `DN-scaffold-packaging.md:15` "**Initial harness roster:** Claude
  Code, Hermes, pi (pi.dev), OpenCode." and `:17` "**Skills:** deploy ONCE user-scope by the installer" stand
  unamended in a file whose Status is "ACTIVE"; `DN-harness-agnostic-hooks.md:31` "the compiler refuses to emit them
  to harnesses that cannot honor it … because a guard that silently degrades is worse than none" stands (Status DRAFT,
  last commit 2026-07-22) while `AGENTS.md` says "there is no refusal path" and DN-four-harnesses R13 accepts a
  fail-open on Codex. DN-MH's Status line still reads "ADOPTED (user-ruled 2026-09-18; §D16 added 2026-09-21)".
- What it makes an orchestrator do: it cannot tell a live rule from a dead one without reading the whole file, so the
  gap analysis rule is "Never trust memory or summaries" and every CR re-measures.
- Better rule: a DN records one design problem, its options and the choice, and is closed; a reversal is a new note
  and the old one is marked dead at its top.

#### F8 — The record says one thing and the tree another; rulings are recorded and not carried out. CONTRIBUTING

- `PRD:225` (2026-12-04): "after it merges, Model B's own structural suite is pruned as a chore." Test methods on
  develop: 4,609 on 2026-12-04 (`4642ec6`), 5,762 on 2026-12-19 (`56733ba`): +1,153 (+25%) in the fifteen days after
  the rule against guard tests. Removed in CRs 101–140: 184.
- `PRD:421`: "The D5 library is `skills-src/memory-templates/`" — the directory does not exist (CR-MDB-060, COMPLETED,
  retired it). Success criterion 3 names a retired design.
- `PRD:446`: "**Unmet until CR-MDB-040 merges.**" CR-MDB-040 is PENDING since 2026-09-25 with 0 feat/fix/test
  commits: one of six success criteria has been unmet for three months and nothing tracks it.
- 55 spec files have Status PENDING; at least 14 of them have feat/fix/test commits naming the CR.
- `AGENTS.md` says the PRD has "D1–D10"; it has D11.
- Better rule: a ruling is not recorded as done until its work is done; a success criterion is a measured number with
  a date, reported at each release.

#### F9 — CR-142 moves the detail to the brief; it does not remove it. ROOT CAUSE (risk in the fix)

- Surface: `CR-MDB-142:28-29`: "The detail that keeps a cycle from stopping (fields, refusals, UI text, ordering, how
  a test reads it) is the orchestrator's in-scope choice and goes into the RED brief."
- Against: `PRD:78` (user ruling 2026-09-27): "The brief guides; it does not over-specify. It names the spec and the
  cycle's scope, points to the rules that bind the phase and states its boundaries, then leaves the how to the agent:
  no dictated mechanisms, test names or code." and `PRD:144`: "a brief carries only the what".
- What it will make RED do: assert every field, refusal, text and ordering the brief fixes. The same tests, sourced
  from a document that is not in the repository, not reviewed and not versioned. Spec length falls; test count does
  not.
- Better rule: a detail no criterion needs is asserted nowhere; RED asserts the criterion's observable behaviour and
  GREEN chooses the detail.

#### F10 — The CR stream is repair and plumbing. CONTRIBUTING (evidence of drift)

- Surface: §2. Of 141 CR files: 41 (29%) repair, adjust, retire or reverse an earlier CR; 52 (37%) are harness
  plumbing, installer/release mechanics or sync with another tool's release; 10 are Model B's own tests and lint;
  10 (7%) deliver a stack or skill to adopting projects; 14 (10%) change how a CR is specified, tested or reviewed.
- Of those 14, none states a measure of whether TDD became more effective.
- The next ten (CR-129 to CR-138) are per-harness rendering for three more harnesses.
- Better rule: a CR that only corrects an earlier CR is counted against that CR, and a wave has a stated ratio of
  capability to repair.

#### F11 — The test tracker writes the workflow's rules. CONTRIBUTING

- Surface: `docs/research/DN-model-b-language.md:29-30`: "It tracks the actors and their actions, front-ending the
  whole execution without ever being an actor in it." Against CR titles: CR-054 "Workflow lessons from other
  projects' runs", CR-059 "Orchestration rules from Crucible's wave 7", CR-109 "Agent and orchestrator rules for
  Crucible 0.4.0: test tiers, the pyramid, and orchestration", CR-142 "Workflow rules from Crucible 1.0.0"; and
  `CR-MDB-142:15`: "Crucible's user ruled these for Crucible's own runs (2026-12-15 to 2026-12-17) and sent them for
  Model B's workflow."
- Rules tuned on one project's runs become every project's rules, then are reversed when that project's next run
  shows otherwise (`CR-MDB-142:81`: "That narrowing came from Crucible's wrong 0.5.0 note").
- Model B also carries Crucible's documentation: `PRD:298` (user, 2026-07-22): "Model B never re-documents their
  surfaces" vs `AGENTS.md`: "Imported from Crucible, now Model B's, maintained by each Crucible release's doc-sync" —
  four doc-sync CRs so far (017, 057, 108, 141).
- Better rule: Model B owns the workflow's rules and states them from its own goals; a tool's release changes Model
  B only where the tool's interface changed.

### 2. Classification of the CR list

Classified by title, and by the Context section where I read it (001, 015, 030, 048, 060, 083, 096, 099, 109, 113,
115, 119, 121, 123, 139, 142). One primary class each; a second reader would move some between neighbours, not
across the capability/repair line.

| Class | CRs | n | % |
|---|---|---|---|
| O — the PRD's original restructuring | 001–006, 008–011, 013–015 | 13 | 9 |
| R — repair, adjust, retire or reverse an earlier CR's rule or output | 021, 028, 031, 033, 035, 041, 042, 047, 048, 050, 060, 066, 069, 070, 075, 076, 077, 081, 087, 089, 090, 093, 094, 095, 096, 097, 104, 105, 107, 114, 118, 120, 121, 122, 123, 125, 126, 127, 128, 139, 142 | 41 | 29 |
| H — harness plumbing (Pi runtime, permissions, hooks, worktrees, wake, SoL-Pi, lean-ctx config, four harnesses) | 025, 026, 027, 029, 030, 039, 045, 049, 062, 091, 098, 101, 103, 129–138 | 23 | 16 |
| I — installer, scaffold, migrate, packaging, release mechanics | 022, 036, 037, 038, 040, 043, 055, 058, 063, 064, 067, 068, 071, 082, 106 | 15 | 11 |
| X — sync with another tool's release | 016–020, 057, 092, 099, 108, 110, 111, 112, 117, 141 | 14 | 10 |
| W — how a CR is specified, tested, reviewed or run | 044, 046, 054, 056, 059, 072, 083, 088, 100, 109, 113, 115, 119, 124 | 14 | 10 |
| CAP — a stack or skill for adopting projects | 023, 024, 061, 074, 079, 080, 084, 085, 086, 102 | 10 | 7 |
| T — Model B's own tests, lint, record | 032, 034, 051, 052, 053, 065, 073, 078, 116, 140 | 10 | 7 |
| void | 012 | 1 | 1 |

- Repair chains: the permission policy (049 → 077 → 089 → 095 → 105 → 121: six CRs to settle which tools may run);
  the release workflow (067 → 068 → 069 → 070 → 114 → 123 → 126 → 127); read-the-envelope-whole (072 → 090);
  knowledge store (045 → 088 → 107); pre-review (046 → 096 → 142); memory (006 → 060); queue README (004/013 → 048 →
  142); user scope vs project scope (014 → 120 → 128); wake watcher (026 → 029 → 047); gate scope (083 → 115 → 142).
- 142 alone carries five declared overrides of earlier rules (`CR-MDB-142:79-85`).

### 3. Raw material for the design intent

Every entry: exact quotation, `file:line`, date, and who it is attributed to in the text. **USER** = the text marks
it as a user ruling, directive or direction (dated), or quotes the user. **ORCH** = no such mark: the orchestrator's
wording (the PRD's `PRD:3` "**Author:** Antony (antonyj)" line notwithstanding; nearly all its text is unmarked).
"USER (ORCH wording)" = marked as a user ruling but written up by the orchestrator, not quoted. "…" = my cut.
PRD = `docs/research/PRD-model-b-rationalization.md`; DN-MH = `docs/research/DN-multi-harness-deploy-model.md`.
Nothing here is distilled; contradictions are listed, not resolved.

#### Theme A — What the product is for

- `PRD:1`, 2026-07-20, ORCH: "# PRD — Model B Rationalization (memory → dynamic skill tree, AXI-complete tooling)"
- `PRD:10`, 2026-07-20, ORCH: "The `~/.claude` user space grew organically into 24 memory files, ~50 skills, 29 agent
  definitions and ~20 scripts with four systemic defects:"
- `PRD:12`, 2026-07-20, ORCH: "**Always-loaded bloat.** `CLAUDE.md` → `AGENTS.md` is one 621-line file serving as
  config index AND sub-agent procedure; every session and every dispatched sub-agent ingests all of it."
- `PRD:13`, 2026-07-20, ORCH: "**No canonical Model B definition.** The workflow model is scattered across
  `orchestration-*`, `sandesh.md`, a broken `plan_b_workflow_model.md` (verbatim mis-paste), and four skills — under
  two names ("Plan B" / "Model-B")."
- `PRD:14`, 2026-07-20, ORCH: "**Duplicated foundations.** The same SE principles are restated per stack: fix/verify
  agents 52–54% verbatim-identical across small stacks; per-stack TDD/crucible skills repeat one procedure five ways;
  skill↔memory twins (git-workflow ×2, crucible ×3, orchestration ×5)."
- `PRD:15`, 2026-07-20, ORCH: "**Doc↔tool drift.** The crucible skill promises a client-side TOON-AXI envelope no
  client emits; …"
- Outside the record, `/tmp/mdbreview/common.md` § "The user's expanded brief (2026-12-19)", USER as relayed: "The
  goal of the system: EFFECTIVE TDD and a GOAL-ORIENTED spec that meets the goals of the system as a whole."
- `docs/research/DN-model-b-language.md:20`, 2026-07-15 (LOCKED import; `:13` "**Author:** Antony John (design review
  board) · scribed by claude"), USER-authored per its header: "> **Model B is a flow of ACTIONS triggered by ACTORS
  with specific ROLES.**"
- `PRD:413`, 2026-07-20, ORCH: "Dogfood: AC gates are executable `unittest` checks in this repo, run + ingested via
  `python-crucible.py`."

**Contradictions / reversals (A):**
- The record's only statement of purpose is the 2026-07-20 problem (tidy `~/.claude`). The 2026-12-19 goal (effective
  TDD, goal-oriented spec) is in no file of the design record. Neither supersedes the other on paper.
- `PRD:416` success criterion 1 was "≤100 lines" for the user's `~/.claude/AGENTS.md`; amended 2026-09-25 to "The
  project `AGENTS.md` that `init` scaffolds is ≤100 lines". The six success criteria measure files and paths; none
  measures TDD, spec quality, test count, FIX rate or cost.

#### Theme B — TDD and review

- `PRD:20` (D1), 2026-07-20, ORCH: "the non-negotiables as one-liners (no AI attribution; import hygiene; TDD
  discipline; clean-build-before-commit; destructive-op confirmation; lean-ctx tool preference)"
- `DN-MH:1243` (D26 heading), ORCH: "### D26 — Each role runs the tests its phase needs; only the gate measures
  coverage"
- `DN-MH:1248-1250` (D26), ORCH: "**RED, GREEN and FIX run only their own tests:** the cycle's RED tests and the tests
  of the files they change, with the narrowest selection the stack's Crucible client offers. Never the whole suite,
  with or without coverage: a wider run adds nothing that VERIFY and the gate do not already do."
- `DN-MH:1251-1252` (D26), ORCH: "**A whole build unit is not a phase agent's scope** — a crate, a Maven module, a
  package — even when the cycle changes its public API. A break elsewhere in it is VERIFY's to find."
- `DN-MH:1253-1254` (D26), ORCH: "**VERIFY runs the whole suite without coverage,** in branch verification only; its
  spec pre-review still runs nothing. It is the independent cross-check of the branch: …"
- `docs/changes/CR-MDB-083-phase-agents-run-only-their-tests.md:22-24`, ORCH: "Every project that adopts Model B runs
  its RED, GREEN, FIX and VERIFY agents from the generated definitions. Those agents run wider test runs than their
  phase needs, and a wide run is time spent waiting that adds no safety: the orchestrator's pre-merge gate runs the
  whole suite with coverage before any merge."
- `PRD:233`, 2026-12-06, USER (ORCH wording; header `PRD:231` "user rulings during CR-MDB-108's cycles"): "**The
  orchestrator's own test runs never bind a TDD cycle.** During a CR its runs (doc gates and the like) carry
  `--release <label>`; the only run it binds to a cycle is the close-out's pre-merge gate on the plan's last cycle
  (usually the FIX). Between a CR's cycles it runs no suite (`AGENTS.md` § Workflow Rules). Its file edits inside a
  cycle are allowed."
- `docs/research/DN-model-b-language.md:44`, LOCKED import from Crucible, ORCH: "| **RED / GREEN / VERIFY / FIX** |
  one phase of one cycle | execute and report: test runs, compile/reference failures (any agent may report a compile;
  RED is the default reporter — TDD), heartbeats, register/unregister |"
- `PRD:80`, 2026-09-27, USER (ORCH wording): "**The orchestrator does not verify every agent's output.** It accepts
  a phase from the agent's report, the run the agent ingested on the board, and the phase's commit range. It re-runs
  no suites and re-checks no work between phases, because that churns tokens the workflow already spends in its
  gates. The correctness gates are the CR's VERIFY cycle and the FIX cycles it opens."
- `PRD:89`, 2026-10-15, USER (ORCH wording): "**Fix cycles.** A VERIFY finding approved for fixing goes into a `fix`
  cycle appended after the VERIFY cycle closes with its findings; there is no re-verify and no insert before the
  VERIFY cycle. Scope found mid-CR is a patch CR (unchanged)."
- `PRD:196`, 2026-11-27, USER: "**The system under test is what the project ships** (user, 2026-11-27)."
- `PRD:225`, 2026-12-04, USER (ORCH wording): "**Tests test features, never guard** (user, 2026-12-04, #1839 §7): a
  test exercises a feature of the system under test through its behaviour, and never pins a file list, a version, a
  count, an exact key set or the shape of source or prose."
- `PRD:226`, 2026-12-08, USER (ORCH wording): "**What the system under test emits is asserted exactly** (user,
  2026-12-08, at CR-MDB-103's VERIFY, F1): the exact set of files `init` or `agents` writes is an output, a feature,
  not a file-list pin; "never pins a file list" means a census of the repository or the test tree, never the
  program's own output."
- `PRD:228`, 2026-12-06, USER (ORCH wording): "**Each cycle tests only what it needs** (user, 2026-12-06, #1839 §10):
  RED, GREEN and FIX test the specification at hand and never run whole tiers; VERIFY is limited to the feature's
  scope and its criteria; the full regression is the backstop at the pre-merge gate, the release and CI."
- `PRD:201`, USER's wording per the text: "**A read-only agent (the stack's verify agent) verifies or reviews work
  and never changes anything** (user's wording, Crucible #1700)"
- `skills-src/cr-authoring/SKILL.md:83`, ORCH: "## Integration ACs are MANDATORY for any API-additive CR
  (non-negotiable)"
- `docs/changes/CR-MDB-142-workflow-rules-from-crucible-1-0-0.md:22-23`, 2026-12-18, USER consent (ORCH wording):
  "**Scoped CR gates.** A CR's pre-merge gate is scoped to the suites its change selects; the last CR of each wave
  gates in full; the release and CI run the full gates."

**Contradictions / reversals (B):**
- FIX: intended as the exception (user, 2026-12-19 addendum: "Neither was intended as the default") vs `PRD:233`,
  2026-12-06: "the plan's last cycle (usually the FIX)".
- VERIFY's scope: `DN-MH:1253` (2026-10-28) "**VERIFY runs the whole suite without coverage,**" vs `PRD:228`
  (2026-12-06) "VERIFY is limited to the feature's scope and its criteria".
- Gate scope: full (2026-10-28) → "the gate and VERIFY are scoped per CR" (`DN-MH:1264-1265`, 2026-11-27) → "the
  pre-merge gate stays full" (`DN-MH:1295-1296`, 2026-12-06) → "no every-N count" (`DN-MH:1314`, 2026-12-11) → scoped
  per CR (`CR-MDB-142:22`, 2026-12-18).
- What a test may pin: `PRD:413` (2026-07-20) "AC gates are executable `unittest` checks" vs `PRD:225` (2026-12-04)
  "never pins a file list … or the shape of source or prose" vs `PRD:226` (2026-12-08) "asserted exactly".
- Independent review: `PRD:80` "The correctness gates are the CR's VERIFY cycle and the FIX cycles it opens" with
  `PRD:89` "there is no re-verify": the fix of a VERIFY finding is itself reviewed by no one.

#### Theme C — What a spec is; the gap analysis; the pre-review

- `skills-src/gap-analysis/SKILL.md:8`, ORCH: "You are performing a **pre-implementation analysis**. You do NOT write
  code. You produce a structured findings report that determines whether the CR spec is ready for implementation."
- `skills-src/gap-analysis/SKILL.md:12-14`, ORCH: "After the spec is drafted, before its pre-review: the ordering is
  this analysis → the spec pre-review, when a trigger applies (Rule 21) → approval → `plan-file` → the feature branch
  or worktree → RED"
- `skills-src/gap-analysis/SKILL.md:149`, ORCH: "**The other nine dimensions ask whether a criterion is TRUE. This
  one asks whether it is WORTH IT.**"
- `skills-src/gap-analysis/SKILL.md:257`, ORCH: "**Never delegate this analysis to a sub-agent** — this is the
  orchestrator's responsibility."
- `skills-src/gap-analysis/SKILL.md:266`, ORCH: "**Ask the cost question for every criterion** — an accurate criterion
  can still be the defect"
- `PRD:152`, ORCH (inside D6's pre-review amendment): "**When it runs.** A spec gets a pre-review when at least one
  holds: the CR scores 8 points or more; it touches a contract, a hook or another project's surface; or its gap
  analysis needed a ruling from the user. Any other spec goes from the gap analysis to the user's approval."
- `PRD:232`, 2026-12-06, USER (ORCH wording): "**Inside an approved spec, the orchestrator decides minor corrections
  itself** and reports them after, recording each in the spec or the commit: an agent's extra cleanup, a nearby line
  the same change makes false, an existing guard moved or reversed within the spec's intent, a tracked rendered copy
  kept in step with its source. …"
- `skills-src/cr-authoring/SKILL.md:80`, ORCH: "BAD: "StreamSchema message defined." GOOD: "StreamSchema has
  `type_name: string` at field 1 and `fields: repeated FieldSchema` at field 2.""
- `/tmp/mdbreview/common.md` addendum, 2026-12-19, USER as relayed: "its purpose is to catch spec drift, or to act as
  the SCRUM review of a feature, and to refactor the spec toward better goal alignment BEFORE implementation" and
  "it is a TRIANGULAR analysis between (1) the existing state of the code, (2) the feature being clarified or
  refactored, and (3) the existing system architecture."
- `skills-src/cr-authoring/SKILL.md:74`, ORCH: "Each AC must be directly translatable to a test assertion — exact
  field names/types/numbers, exact enum variant names + values, exact method signatures, exact observable outcomes.
  Test: *"Can I write the assertion directly from this AC?"* If no, it's too vague."
- `PRD:145`, 2026-09-27, USER (ORCH wording): "**AMENDED 2026-09-27 (user ruling, on the quality of specs): a spec is
  reviewed before it is approved.** The orchestrator's gap analysis stays its own work."
- `PRD:150`, 2026-09-27, ORCH: "Its findings are folded in before approval, so VERIFY after GREEN stops finding what
  the spec should have covered. A spec that is restructured or re-scoped gets a fresh gap analysis and a fresh
  pre-review; neither carries over."
- `PRD:151`, 2026-10-30, USER (ORCH wording): "**AMENDED 2026-10-30 (user ruling, on the pre-reviews' record): the
  pre-review runs where it pays, and looks only for what would fail the CR.** Every pre-review since 2026-10-14
  changed its spec, and its worth is in what RED or VERIFY would otherwise meet after the fact; much of each fold was
  wording and naming, and VERIFY still found gaps after it (CR-MDB-066)."
- `PRD:91`, 2026-10-15, USER (ORCH wording): "**Story points.** Every CR is scored when filed, and its gap analysis
  re-scores it; 13 is the cap, and a CR scoring more is split."
- `CR-MDB-142:16-18`, 2026-12-18, ORCH: "They address the problems the runs showed: full gates on every CR, specs so
  detailed that gap analyses spent more than the code, CRs that changed earlier CRs' behaviour without saying so,
  rules copied into several places, and a second copy of the queue in `docs/changes/README.md`."
- `CR-MDB-142:24-26`, 2026-12-18, USER consent (ORCH wording): "**Spec quality: no over-specifying.** A spec states,
  in unambiguous terms, the functionality expected and acceptance criteria that can be checked; it leaves the
  implementation open (field names, wire shapes, wording, module placement, ordering)."
- `CR-MDB-142:26-28`, same: "A gap analysis captures what changed in the code base since the CR was planned and
  updates the spec only where the functionality drifted, in a short drift-and-rulings note, never a contract
  section."
- `CR-MDB-142:35-38`, same: "**Continuity and explicit overrides.** A spec states its rationale. A new CR names the
  earlier CRs (and PRD or DN rulings) that define the behaviour it touches, and any change to that behaviour is
  presented to the user as "Override / Rationale" and goes ahead only with the user's consent: at filing, at the gap
  analysis and at any amendment. The gap analysis never changes a criterion's intent on its own."

**Contradictions / reversals (C):**
- Gap analysis: the user's triangle (2026-12-19, not in the record) vs the shipped ten dimensions, none of which is
  the system architecture or the system's goals.
- `PRD:232` (2026-12-06) authorises spec edits during implementation ("recording each in the spec"); the 2026-12-19
  addendum calls a spec edit after the branch is cut evidence of a missed analysis.
- Precision: `cr-authoring:74` "exact field names/types/numbers" (still shipped) vs `CR-MDB-142:24-26` (2026-12-18)
  "it leaves the implementation open (field names, wire shapes, wording, module placement, ordering)".
- Gap analysis, two definitions within two days: `CR-MDB-142:26-28` (2026-12-18) "captures what changed in the code
  base since the CR was planned and updates the spec only where the functionality drifted" vs the user (2026-12-19)
  "to refactor the spec toward better goal alignment BEFORE implementation". The first is a drift note; the second is
  a redesign step. Both cannot bind.
- Pre-review: every spec (`PRD:145`, 2026-09-27) → three triggers (`PRD:152`, 2026-10-30) → two triggers
  (`CR-MDB-142:33-34`, 2026-12-18).
- Spec vs brief: `PRD:144` (2026-09-27) "the rule that the spec outranks the brief" vs `CR-MDB-142:57-58`
  (2026-12-18) "the spec fixes the functionality and criteria, and the brief fixes the contract detail".

#### Theme D — Orchestrator and agents: who decides what

- `PRD:77`, 2026-09-27, USER (ORCH wording): "**AMENDED 2026-09-27 (user ruling, on Crucible's agent feedback
  #1405/#1406): accuracy comes from the brief, and the gates catch what a brief misses.**"
- `PRD:78`, 2026-09-27, USER (ORCH wording): "**The brief is the orchestrator's accuracy lever, and its paramount
  duty.** Before dispatching, it writes a brief that cannot compromise the workflow rules or the CR spec. The brief
  guides; it does not over-specify. It names the spec and the cycle's scope, points to the rules that bind the phase
  and states its boundaries, then leaves the how to the agent: no dictated mechanisms, test names or code. A brief
  that is wrong, or so specific that it overrides the spec or the agent's own procedure, is the failure the
  orchestrator owns."
- `PRD:82`, 2026-09-27, USER (ORCH wording): "**AMENDED 2026-09-27 (user ruling): instruction tiers versus execution
  knowledge.** The orchestrator rules and the agent definitions are the backbone of the Model B workflow. They are
  standing instructions, at the level of `AGENTS.md`, and never memory. They change only through a CR. They come in
  two tiers:"
- `PRD:144`, 2026-09-27, USER (ORCH wording): "**AMENDED 2026-09-27 (user ruling): the agents do the implementation
  and the code-heavy work, so their definitions carry the how.** … Because the definition carries the how, a brief
  carries only the what (D5, 2026-09-27)."
- `PRD:231`, 2026-12-06, USER (ORCH wording): "**AMENDED 2026-12-06 (user rulings during CR-MDB-108's cycles): the
  orchestrator decides what is its to decide, and its own runs never bind a cycle.**"
- `PRD:76`, 2026-09-26, USER (ORCH wording): "**AMENDED 2026-09-26 (user ruling):** the orchestrator is ONE role,
  defined once. Its rules, workflow role and expectations are common to every project and every stack, and live only
  in the `model-b` skill"
- `PRD:92`, 2026-10-15, USER (ORCH wording): "**Briefs add no proof steps.** A brief states the scope, the approved
  spec (the spec wins) and the definition's standard procedure; the orchestrator adds no extra proof steps, because
  VERIFY and the gate catch drift."
- `PRD:162`, 2026-11-08, USER (ORCH wording): "**Execution decisions are the orchestrator's.** … It escalates only a
  finding that demands a change to the feature being implemented (the behaviour the approved spec states), after
  checking whether the spec and the filed plan already answer it."
- `PRD:163`, 2026-11-08, USER: "**VERIFY's findings are included** (user, 2026-11-08): the orchestrator decides which
  findings a FIX cycle fixes and reports each disposition in the merge sign-off; a finding that changes the feature
  goes to the user first."
- `PRD:201`, 2026-11-27, USER: "the one exception to "the orchestrator never authors code", which still binds every
  CR phase (user, 2026-11-27)"
- `PRD:190`, 2026-11-21, USER (ORCH wording): "**AMENDED 2026-11-21 (user rulings, reconciling the requests other
  projects filed): the latest request stands, and one sub-agent at a time is the default.**"
- `CR-MDB-142:42-44`, 2026-12-18, USER consent (ORCH wording): "**In-scope choices.** Choices inside the approved
  scope (a field name, an agent's defect in its own new test, an interpretation the spec supports) are the
  orchestrator's, made and reported; only scope, design, priority and merge sign-off go to the user."

**Contradictions / reversals (D):**
- The brief: `PRD:78` (2026-09-27) "The brief guides; it does not over-specify … no dictated mechanisms, test names or
  code" and `PRD:144` "a brief carries only the what" vs `CR-MDB-142:28-29` (2026-12-18) "The detail that keeps a
  cycle from stopping (fields, refusals, UI text, ordering, how a test reads it) … goes into the RED brief".
- Parallel agents: `PRD:81` (2026-09-27) "Several agents may split one phase in one working tree, only with the
  user's explicit go" vs `PRD:190` (2026-11-21) "one sub-agent at a time is the default".
- Who decides: the user rules at gap analyses throughout (the words ruling/ruled per spec: 0.5 in CRs 001–020, 6.5 in
  081–100, 8.0 in 101–120) vs `PRD:162` (2026-11-08) and `CR-MDB-142:42-44` (2026-12-18), which hand execution and
  in-scope choices to the orchestrator.

#### Theme E — Harness-agnostic; which harnesses

- `PRD:328`, 2026-07-20, ORCH (research note inside a USER-marked item): "**Harness-agnosticism strategy (researched
  2026-07-20, primary docs): neutral hook schema compiled per harness + shared Claude-contract script protocol, LCD
  core tier guaranteed portable — full survey, trade-offs, and the fail-direction refusal rule in
  `docs/research/DN-harness-agnostic-hooks.md`; implementation = CR-MDB-015.**"
- `DN-MH:62`, 2026-09-18, ORCH heading: "### D1 — One neutral agent-definition source, per-harness emitters"
- `DN-MH:266`, 2026-09-18, ORCH heading: "### D11 — Stay on OMP; neutralize its decision layer by configuration; "our
  own harness" is a NON-GOAL"
- `DN-MH:312`, ORCH heading: "### D12 — The real axis is CONSUME vs FORK, not OMP vs Pi. Consume for 1.0.0; fork stays
  costed and live."
- `DN-MH:366`, 2026-09-18, USER (ORCH wording): "### D13 — SUPERSEDES §D11/§D12's adopted position: the target harness
  is PI, by user ruling"
- `DN-MH:433-437`, 2026-09-18, USER (ORCH wording): "### D14 — Claude Code is DROPPED as a target; local + cloud mix;
  the Max subscription is retained" / "**User ruling 2026-09-18:** move away from Claude Code because it is a closed
  garden, use LOCAL models for specific coding tasks alongside cloud providers, and keep using the owned Claude Max
  subscription."
- `DN-MH:668`, ORCH heading: "### D18 — A shared skill names capabilities and CLIs, never a harness's own tools"
- `DN-MH:1701`, 2026-12-13, USER (ORCH wording): "### D31 — SUPERSEDES §D14's target set: Pi, Claude Code, OpenAI
  Codex and the Google Antigravity CLI"
- `AGENTS.md` § Project Overview, ORCH: "`CLAUDE.md` is a symlink to this file (harness compatibility — the ecosystem
  is harness-agnostic; never de-symlink it)."
- `docs/research/DN-scaffold-packaging.md:15`, 2026-07-22, USER-settled per `:5` (ORCH wording): "**Initial harness
  roster:** Claude Code, Hermes, pi (pi.dev), OpenCode. Per-harness support is a FEATURE; additional harnesses are
  future work."
- `docs/research/DN-harness-agnostic-hooks.md:31`, 2026-07-20/22, ORCH: "Security-class hooks must state
  fail-direction intent; the compiler refuses to emit them to harnesses that cannot honor it (e.g. fail-closed
  impossible → emit refused + reported), because a guard that silently degrades is worse than none."
- `DN-MH:1707-1708` (D31), 2026-12-13, USER (ORCH wording): "**Full workflow parity:** a supported harness gets every
  part of the workflow it can carry: agent definitions, sub-agent dispatch, hooks, the permission policy and worktree
  isolation."
- `docs/research/DN-four-harnesses.md:211` (R13), 2026-12-13, USER ruling (ORCH wording): "A wrapper catches script
  errors; the remaining gap is documented in `hooks-src/schema.md` and the parity matrix."

**Contradictions / reversals (E):**
- Target harness, four positions in three months: OMP (`DN-MH:266`, D11) → Pi (`DN-MH:366`, D13, 2026-09-18) with
  Claude Code dropped "because it is a closed garden" (`DN-MH:435`, D14, 2026-09-18) → Pi, Claude Code, Codex and
  Antigravity (`DN-MH:1701`, D31, 2026-12-13). D31 re-admits the harness D14's stated reason excluded.
- "harness-agnostic" (2026-07-20) vs `AGENTS.md` § Architecture: "emits `.pi/extensions/*.ts` for Pi, the only
  harness" and § Code Conventions, root `AGENTS.md`: "Pi is Model B's only harness since DN §D14".
- `PRD:328` names a "fail-direction refusal rule"; `AGENTS.md` § Architecture now says "there is no refusal path".
  `DN-harness-agnostic-hooks.md` (Status DRAFT, last commit 2026-07-22) carries no amendment.
- Roster: four harnesses (2026-07-22) → one (2026-09-18) → four, a different four (2026-12-13).
- Fail direction: "a guard that silently degrades is worse than none" (`DN-harness-agnostic-hooks:31`, July) vs R13
  (2026-12-13), which accepts Codex failing open with the gap "documented".
- "Full workflow parity" (D31) vs DN-four-harnesses R11 (`:209`): "Parity excludes SoL-Pi, pi-lens and the process
  tool", R8 "a recorded limit", R6 "Skipped with a recorded warning".

#### Theme F — Tools with their own intent (Crucible, Sandesh, lean-ctx, harness extensions)

- `PRD:302`, 2026-07-20, ORCH: "This effort ships AXI CLI **contracts** (specs in `contracts/`), not implementations:
  … Implementations live in their own repos."
- `PRD:306`, 2026-07-20, USER (ORCH wording): "**Collaboration model (user directive 2026-07-20): Model B collaborates
  with the CRUCIBLE project (tracking: plans/cycles/gates/clients) and the SANDESH project (messaging:
  mailbox/wake/addressing) as the upstream providers of the tools Model B's skills and memory definitions require.**"
- `PRD:338`, 2026-09-23, USER (ORCH wording): "**Model B consumes Crucible's RELEASED client (user ruling
  2026-09-23).** Model B deliberately trails Crucible's development: every Model B surface runs the published client
  at `~/.crucible/clients/<stack>-crucible.py`, never a Crucible development checkout."
- `DN-MH:175`, 2026-09-18, ORCH heading: "### D8 — External tools are orchestrated and verified, never vendored"
- `DN-MH:776`, ORCH heading: "### D20 — Sandesh's own Pi extension is every project's wake loop; the project
  environment is loaded by direnv"
- `DN-MH:844`, ORCH heading: "### D21 — Crucible 0.3.0: the connection is project configuration, and every test run
  goes through the client"
- `DN-MH:1486`, ORCH heading: "### D28 — SoL-Pi is a Model B prerequisite, reached through its installed entry point"
- `DN-MH:1658`, ORCH heading: "### D30 — Context optimisation: lean-ctx and SoL-Pi are used together, and every rule
  set and brief says how"
- `AGENTS.md` § Runtime/Tooling, ORCH: "**lean-ctx's context ledger is machine-wide.** Ignore its evict hints, and
  never evict or reset it during a run."
- `docs/research/DN-model-b-language.md:26-27`, 2026-07-15, USER-authored per its header: "> **Crucible is a tracking
  system that works with this Model-B" / "> code-development workflow.** (Round 30.)"
- `docs/research/DN-model-b-language.md:29-30`, same: "It tracks the actors and their actions, front-ending the whole
  execution without ever being an actor in it."
- `PRD:90`, 2026-10-15, USER (ORCH wording): "**The board through verbs only.** The orchestrator reads and writes the
  Crucible board only through client verbs, never the HTTP API; where no verb fits, it says so and proposes one to
  Crucible."
- `PRD:298`, 2026-07-22, USER (ORCH wording): "**RESCOPED (user 2026-07-22): Crucible now bundles + maintains its own
  per-stack skill docs with the clients, so CR-MDB-011 shifts from "document the client surfaces" to "integrate +
  route to Crucible's bundled skill docs" (Model B never re-documents their surfaces).**"
- `CR-MDB-142:45`, 2026-12-18, USER consent (ORCH wording): "**The board alone holds workflow state.**"
- `AGENTS.md` § Runtime/Tooling (CR-MDB-119 §S4), ORCH: "An axi CLI, a harness extension's tool or an MCP tool is
  learned by calling it and following what it answers (its `--help`, and its envelope's `error`, `help[]` and
  `warnings`); its source, its checkout and its installed package directory are never read"

**Contradictions / reversals (F):**
- "contracts, not implementations" (`PRD:302`) and "never vendored" (D8) vs the six `crucible-report-*`/
  `crucible-register` bundles `AGENTS.md` § Key Directories calls "Imported from Crucible, now Model B's".
- D30 "every rule set and brief says how" to use lean-ctx and SoL-Pi vs `AGENTS.md` § Workflow tools: "How to use each
  tool is in its own description; it is not repeated here." and "Ignore its evict hints" (Model B overriding a tool's
  own output).
- "Model B never re-documents their surfaces" (`PRD:298`, 2026-07-22) vs the handover (CR-MDB-016) and four doc-sync
  CRs (017, 057, 108, 141).
- Crucible "without ever being an actor" (2026-07-15) vs workflow rules arriving from Crucible's runs (CR-054, 059,
  109, 142; `CR-MDB-142:15`).
- "The board alone holds workflow state" (2026-12-18) vs a `**Status:**` line on every spec, flipped by hand at
  close-out (`AGENTS.md` § Workflow Rules; 55 of them read PENDING).
- Permission system: six CRs (049, 077, 089, 095, 105, 121) write a policy for Pi's permission extension; DN-MH D24
  and D27 are decisions that a tool "is allowed". Whether generating another tool's policy is Model B's to do was
  never put as a question in the record.

#### Theme G — Project scope: what lives at user scope, what in the project

- `PRD:30`, 2026-07-20, USER (ORCH wording): "**Skills are SHARED USER-SCOPE (user directive 2026-07-20): one copy,
  never duplicated per project.** Per-project containment comes from GATING, not relocation — a skill is called only
  when appropriate to the project's stack, enforced by the scaffold-emitted project-level `AGENTS.md` skill-freeze
  (D10.3)."
- `PRD:30` (same line), 2026-12-07, ORCH: "*Superseded in part 2026-12-07 (D6; DN §D17; CR-MDB-120):* only the shared
  workflow skills ship at user scope; each stack's report bundle, `code-health` and the stack skills are rendered into
  the project, still gated by its skill freeze."
- `PRD:328`, 2026-07-20, USER (ORCH wording): "**Project-level HOOKS (user direction 2026-07-20): hooks are
  stack-specific concerns and scope to the PROJECT, not the user.**"
- `PRD:309`, 2026-07-22, USER (ORCH wording): "**Single-source rule (AMENDED, user 2026-07-22): ALL Model B-owned
  artifacts are authored REPO-LOCAL (e.g. `skills-src/`); NOTHING in a CR writes `~/.claude` …"
- `DN-MH:93`, 2026-09-18, ORCH heading: "### D3 — The installer owns ONLY what it generates, by name"
- `DN-MH:613`, ORCH heading: "### D17 — Agent definitions are rendered per project, per harness, by `init`"
- `DN-MH:1104`, ORCH heading: "### D25 — Stacks carry build, test and packaging only; a project's own services are its
  own"
- `docs/research/DN-scaffold-packaging.md:17`, 2026-07-22, USER-settled (ORCH wording): "**Skills:** deploy ONCE
  user-scope by the installer; scaffold only references (skill-freeze gating)."
- `PRD:270`, 2026-12-13, USER (ORCH wording): "**AMENDED 2026-12-13 (user ruling, after release 1.0.1): four
  harnesses, and project roots only.**"
- `docs/research/DN-four-harnesses.md:199` (R1), 2026-12-13 and 2026-12-18, USER: "Model B never writes a harness's
  trust record; … **Amended 2026-12-18 (user):** Pi is excepted: its trust write (CR-MDB-095,
  `~/.pi/agent/trust.json`) stays"

**Contradictions / reversals (G):**
- "one copy, never duplicated per project" (USER, 2026-07-20) vs "rendered into the project" (2026-12-07, CR-MDB-120):
  recorded as "Superseded in part", with no user attribution on the superseding sentence.
- User scope → project scope: "deploy ONCE user-scope" (2026-07-22) → stack bundles in the project (2026-12-07) →
  "project roots only" (2026-12-13) → except Pi's trust file (2026-12-18).
- `AGENTS.md` § Project Overview still says "the installer (D9/D10) writes the user-scope set under `~/.agents`".

#### Theme H — Simplicity, DRY, a frugal core

- `PRD:19-20` (D1), 2026-07-20, ORCH: "### D1 — Frugal always-loaded core" / "`AGENTS.md` is THE core file: ≤100
  lines."
- `PRD:14`, 2026-07-20, ORCH: "**Duplicated foundations.** The same SE principles are restated per stack: …"
- `PRD:37` (D3), 2026-07-20, ORCH: "`bootstrap` / `shutdown` / `code-health` / `status-report` reference `model-b`;
  they do not restate it."
- `PRD:213`, 2026-11-30, USER: "**Orchestrator rules live in `orchestration-common` only** (user, 2026-11-30,
  Crucible #1763): no skill an orchestrator runs (bootstrap, shutdown or any other) restates or points to them, since
  the orchestrator already carries its definition."
- `CR-MDB-142:39-41`, 2026-12-18, USER consent (ORCH wording): "**DRY.** Each rule lives in one place; a missed rule
  is followed, never copied; the knowledge store holds only the user's rulings and the state of the work, and a fact
  restating a workflow rule is removed at reconciliation; briefs cite rules rather than restate them."
- `DN-MH:1658` (D30), 2026-11-08, ORCH heading: "lean-ctx and SoL-Pi are used together, and every rule set and brief
  says how"

**Contradictions / reversals (H):**
- "≤100 lines" core (2026-07-20) vs Model B's own `AGENTS.md`: 216 lines, 4,596 words; `orchestration-common.md`:
  7,715 words. The criterion was re-aimed at the scaffolded file on 2026-09-25 (`PRD:416-419`).
- "live in `orchestration-common` only" (2026-11-30) and DRY (2026-12-18) vs D30 "every rule set and brief says how"
  (2026-11-08), and vs the PRD and `AGENTS.md` restating the rules.
- The problem statement's defect 3, "Duplicated foundations" (2026-07-20), is CR-142's "rules copied into several
  places" (2026-12-18): the defect the project was started to remove is reported again five months on.

#### Statements with no theme partner (listed so they are not lost)

- `PRD:411`, 2026-07-20, ORCH: "Structural waves execute with **no live Model B orchestrator sessions** (they cache
  old paths)."
- `PRD:290`, 2026-07-20, USER: "**ELECTRONICS STACK EXCLUDED (user 2026-07-20): …" — "LIFTED 2026-11-10 (user…)" at
  `PRD:291`.
- `PRD:258`, 2026-12-07, USER (ORCH wording): "target projects hear of Model B's changes, and migrate, per release,
  never per merge."

### 4. Answers to the brief's questions

- **Goal at the start, and now.** Start: tidy one user's `~/.claude` (`PRD:10-15`). Now: unstated. The work is a
  packaged installer and renderer for a multi-harness workflow, with rules imported from Crucible's runs. "Effective
  TDD and a goal-oriented spec" is written nowhere in the record.
- **Drift.** Yes. 73% of CRs are repair, plumbing, sync or self-test (§2); the next ten are harness rendering.
- **Is the PRD a PRD.** No. It is a problem statement from July, eleven decisions and 70 amendment blocks. A new
  reader cannot state the product's goals from it.
- **Are the DNs design notes.** One is (DN-four-harnesses: options, conflicts, rulings). DN-multi-harness-deploy-model
  is a journal of 31 decisions, 10 dead or reversed, 17 amended. Three others are stale and unmarked.
- **How specs changed.** Words per spec ×2.9 from CRs 001–020 to 081–100; criteria fewer but ×2.6 longer; tests per
  CR ×3.4 (24 → 83); FIX in 70–80% of CRs; 57% of specs edited after RED began.
- **CRs that fix earlier CRs.** 41 of 141 (29%).
- **Missing.** A goal hierarchy; success measures for the workflow (tests per criterion, FIX rate, post-RED spec
  edits, cost per CR); a test strategy; an architecture description for the gap analysis to check against; a
  decision log separate from the PRD; a rule that says when not to write a test, a spec section or a CR.

### 5. Root causes, ranked

1. **No stated goal, so nothing to align a spec to** (F1, F6). The PRD is a July clean-up brief plus amendments;
   "spec vs PRD" checks mechanics against mechanics.
2. **One criterion, one permanent automated test, by design** (F4, F5). `PRD:413` and `cr-authoring:72-74` make every
   clause a test, and no rule says when a test is waste. CR-142 does not change this.
3. **The gap analysis verifies the spec's accuracy instead of the feature's fit** (F2). No architecture corner, no
   goal corner; nine of ten dimensions ask "is it true". The misses come back as FIX cycles and mid-CR spec edits
   (F3), which the record treats as normal ("usually the FIX").
4. **Rulings are appended, never consolidated, and written in several places** (F6, F7, F8). Reversals are frequent
   (gate scope: five positions in seven weeks; harness roster: three) and each one is a CR with tests.
5. **Rules come from a tool's runs, not from Model B's goals** (F11), and the current fix moves spec detail into the
   brief (F9).

### 6. Ten-line summary

1. The record's only purpose statement is "tidy `~/.claude`" (2026-07-20); effective TDD is never stated as the goal.
2. The PRD grew from 1,068 to 15,723 words through 70 amendment blocks; it is a log, and 54% of it is orchestration
   rules filed under "memory" and "generated agents".
3. Its six success criteria measure files and paths; one names a directory that no longer exists, one is unmet since
   September.
4. DN-multi-harness-deploy-model has 31 decisions: 10 dead or reversed, 17 amended; six reversals are unmarked where
   the decision stands.
5. Specs tripled in length to CR-100; criteria became paragraphs (26 → 69 words each).
6. Tests added per CR rose from 24 to 83; the suite is 5,769 tests, 10 lines of test per line of package.
7. After the 2026-12-04 rule against guard tests the suite grew 25% in fifteen days; the promised prune did not happen.
8. A FIX pass follows VERIFY in 70–80% of CRs, and 57% of specs were edited after RED began.
9. 41 of 141 CRs repair or reverse an earlier CR; 10 deliver a stack or skill.
10. Missing: goals, measures, a test strategy, an architecture for the gap analysis to triangulate against.

## R4 — Model B's own test stack

Reviewed at `56733ba` (develop), 2026-12-19. Read-only. Every number below was measured; the command or method is given beside it.

### 0. Method and its limits

- **Read in full (20 modules plus `tests/_helpers.py`):** `core_split`, `model_b_skill`, `deployed_script_invocation`, `hook_retirement`, `worktree_flow_axi`, `hooks_compiler`, `cr_authoring_skill`, `memory_model`, `gap_analysis_bundle`, `model_b_release_files`, `sandesh_cli_forms`, `rust_workspace_manifest`, `git_chezmoi_skills`, `scaffold_changelog`, `sandesh_install`, `cite_by_symbol`, `skills_handover`, `deployed_script_rendering`, `client_role_contract`, `crucible_verb_surface`.
- **The sample is skewed to small modules.** The large modules (1,000–3,000 lines each) were classified from their docstring, class list, imports, and a call-closure heuristic, with targeted greps for the quoted lines.
- **Heuristic (AST, per test method, inherited methods included).** A method "reaches production" if its closure (the method, `setUp`/`setUpClass`, the module helpers and `_helpers` functions it names) references a `modelb_axi` import, runs a subprocess through `sys.executable`, loads a script, or runs `node`/`pi`.
- **The heuristic over-counts production reach.** A test that renders an agent definition and then greps its prose counts as reaching production. The text-guard share below is therefore a lower bound.
- **Manual overrides:** 8 modules were reclassified by hand (`install_guide`→b, `gap_analysis_bundle`→b, `release_rehearsal`→mixed; `workflow_render`, `pi_worktree_isolation`, `declaration_detection`, `lean_ctx_project_config`, `worktree_flow_dbless`→a).
- **Counts differ slightly from the brief.** `grep -c "def test_" tests/test_*.py` gives 5,768. The AST count with inherited methods is 6,005. The brief's 6,093 is the runner's count; the gap is mixin inheritance my script does not fully resolve.
- **CR attribution** uses the `CR-MDB-NNN` id in the commit subject; 171 of 1,954 non-merge commits carry none.

### 1. Size

Command: `find <dir> -type f -not -path '*__pycache__*' | xargs cat | wc -l`.

| Tree | Files | Lines |
|---|---|---|
| `tests/` | 149 | 137,715 |
| `modelb_axi/` + `scripts/` + `hooks-src/scripts/` (production) | 43 | 21,885 |
| `skills-src/` + `generator/templates/` + `generator/skills/` (prose sources) | 49 | 9,976 |
| `generator/agents/` (generated) | 21 | 4,735 |

- Test lines to production lines: **6.3 : 1**.
- Lifetime churn (`git log --no-merges --numstat --format=format: -- <paths>`): tests +156,312 / −18,604; production +26,981 / −4,991. That is 5.8 test lines added per production line added.
- `tests/_helpers.py` is 3,613 lines, 138 functions and 9 classes. It includes a hand-written GitHub-workflow YAML reader (`workflow_job`, `workflow_steps`, `_scalar`, `_flow_or_block_list`, …) and text detectors (`retired_phrases`, `registration_route_findings`, `changelog_form_faults`, `marker_table_parity_findings`).
- 1,001 of 1,954 non-merge commits (51%) are typed `docs` (`git log --no-merges --format=%s`, prefix count).

### 2. Classification of all 124 modules

| Class | Modules | Test methods | Lines | Methods reaching production |
|---|---|---|---|---|
| (a) behaviour tests of production code | 60 | 3,290 | 67,560 | 2,910 |
| (b) structural or text guards | 47 | 1,785 | 43,779 | 331 |
| (c) tests of tests or of process | 14 | 569 | 12,816 | 118 |
| mixed (roughly half and half) | 3 | 361 | 8,263 | 216 |
| **Total** | **124** | **6,005** | **132,418** | **3,575** |

Per method, across the whole suite:

| What the method does | Methods | Share |
|---|---|---|
| Executes production code only | 2,614 | 43.5% |
| Executes production code and compares with repo prose | 961 | 16.0% |
| Reads repo prose or layout only | 1,360 | 22.6% |
| Tests the suite's own detectors, or nothing in the repo | 1,070 | 17.8% |

**2,430 methods (40%) never execute a line of production code.** Classes (b) and (c) together are 61 modules, 2,354 methods and 56,595 lines.

The per-module list (`module:methods/reaching-production`) is in the appendix.

### 3. Brittleness, from git history

Commit level (`git log --no-merges --name-only`):

- 578 commits touch `tests/`; 489 of them touch no `modelb_axi/`, `scripts/` or `hooks-src/`.
- 460 of those are test-only commits. Most are RED commits by design (439 typed `test`), so the commit level understates coupling. 13 are `fix` commits that repaired tests alone.

CR level (all commits grouped by CR id), which is the honest measure:

| Measure | Value |
|---|---|
| CRs that touched `tests/` | 112 of 129 |
| CRs that touched tests and no production code | 33 |
| CRs that edited a test module first added by an earlier CR | 99 of 112 |
| Earlier-CR test modules edited per CR | mean 6.2, median 4, max 46 (CR-052), total 696 |
| CRs touching `skills-src/` that also touched tests | 73 of 74 |
| CRs touching `generator/templates`, `skills` or `stacks` that also touched tests | 32 of 32 |
| CRs touching `AGENTS.md` that also touched tests | 88 of 90 |
| CRs touching `docs/install-guide.md` that also touched tests | 27 of 27 |
| CRs changing skill or template text with no production code | 24; 23 touched tests; 133 test modules, mean 5.5, max 44 |

**A wording change to a skill forces a test edit 99% of the time.** A prose-only CR edits 5.5 test modules on average.

Most-edited modules (commits; in brackets, commits with no production code in them; then distinct later CRs that edited it):

| Module | Commits | Later CRs |
|---|---|---|
| `test_project_registry_schema` | 69 (61) | 36 |
| `test_scaffold` | 62 (50) | 33 |
| `test_installer_assets` | 42 (40) | 24 |
| `test_pi_agent_definitions` | 39 (37) | 19 |
| `test_installer_correctness` | 38 (35) | 16 |
| `test_install_guide` | 37 (36) | 22 |
| `test_project_tools_setup` | 30 (27) | 19 |
| `test_project_permission_policy` | 28 (26) | 16 |

Other markers of repair work (`grep -c`):

- `MIGRATED` comments: 1,383 in 95 modules (120 in `test_project_registry_schema`, 118 in `test_install_guide`). Each records a test rewritten because something it pinned moved.
- 54 modules name another test module's file.
- 53 modules name a CR spec file under `docs/changes/`.
- 57 modules name `AGENTS.md`; 20 name `orchestration-common.md`; 27 name `generator/agents`.
- `assertEqual(len(…), <literal>)` count pins: 454.
- `subTest(` uses: 1,259. This is why the run reports about 2.8 results per test.

### 4. Findings

#### F1 — Prose is treated as a testable artefact (ROOT CAUSE)

- **Surface, `AGENTS.md:196`:** "**Most tests are structural gates, so ordinary edits break them.** They assert repo layout, the state a sandboxed install deploys, SKILL.md frontmatter, byte-identity of imported bundles, reference-router parity, and grep-gates for retired terms (e.g. zero `WORKFLOW_CYCLE_ID`). Renaming a skill, doc, or reference file requires updating its gate."
- **Surface, `AGENTS.md:213`:** "**A docs-only commit to `develop` runs the doc gates, never the full suite** (user ruling 2026-10-29). Before committing, the orchestrator runs these modules through the client, by name: …" It names 12 modules holding 611 methods.
- **Surface, `CR-MDB-142…md:82`**, which names the origin: "`cr-authoring` § "ACs are precise testing gates" (exact fields, values, signatures)".
- **What it makes an agent do.** A CR whose deliverable is a sentence in a skill gets acceptance criteria about that sentence. RED then writes a test that the sentence is present. Because RED must fail first, the test pins wording.
- **Result.** 47 class-(b) modules, 1,785 methods and 43,779 lines guard 9,976 lines of prose: 4.4 test lines per prose line. Examples with zero methods reaching production:

  | Module | Methods |
  |---|---|
  | `test_watcher_launch_supervision` | 102 |
  | `test_execution_knowledge_rules` | 98 (2 reach production) |
  | `test_gap_analysis_reach_and_pre_review` | 95 |
  | `test_board_holds_the_queue` | 67 |
  | `test_orchestration_rules_from_crucible` | 64 (3 reach production) |

- **Quoted pins.** `tests/test_watcher_launch_supervision.py:480`: "Step 1 must state, in one bullet or paragraph, that the role's address is ". `tests/test_execution_knowledge_rules.py:383`: "restore is store=facts and query=<category>, repeated until it restores nothing". `tests/test_git_chezmoi_skills.py:86` pins a skill's line count at 150.
- **What these prove.** That a string is in a file. They do not prove an agent reads it, understands it or obeys it. A rule can be pinned and ignored; a rule can be reworded better and fail the suite.
- **Better rule.** A criterion on prose, docs or config text is reviewed, never tested. A rule that must never be broken is enforced by a hook or the CLI and tested there as code.

#### F2 — The guard-test rule was adopted and the suite was not pruned (ROOT CAUSE)

- **Surface, `generator/templates/red.md.tmpl:95-98`:** "**Tests test features, never guard.** A test exercises a feature of the system under test through its behaviour. Over the project's own artefacts, it never pins: - a file list, a version, or a count or size; - an exact key set; - the shape of source, rules or prose."
- **Surface, `generator/templates/verify.md.tmpl:133`:** "… So is any guard, scan or pin over the test tree, its layout or its helpers, and a test written for a criterion on docs, specs, comments or config text, which is reviewed, not tested."
- **Surface, `skills-src/model-b/references/orchestration-common.md:277`:** "**The prune.** This is how a project removes the guard tests it already carries, as a chore on develop and never on a `feature/` branch, by Crucible's steps, adopted unchanged:"
- Both rules arrived in `04d280b` (2026-12-08, CR-MDB-109).
- **Measured effect** (`git grep -c 'def test_' 04d280b^` against `HEAD`, by class): class (a) +1,075, class (b) −4, class (c) +5, mixed +43. Growth of guards stopped. Nothing was removed.
- **No prune ran on Model B.** `git log --since=2026-12-08 -i --grep=prune --grep='guard test' -- tests/` finds two single-test removals (`04b1794`, `493fc04`).
- **The contradiction this leaves.** By `verify.md.tmpl:133`, 2,354 methods in Model B's own suite are findings. `AGENTS.md:196` still describes them as the norm, and `AGENTS.md:213` still requires 611 of them before every docs commit. An agent reading both follows the older, more concrete one.
- **Better rule.** Run the prune on Model B first, then delete `AGENTS.md:196` and the doc-gate list at `:213`. A project that ships the rule and fails it teaches the opposite.

#### F3 — Guards that guard guards (CONTRIBUTING)

- Each text guard is a regex. To show the regex "bites", a second test class feeds it synthetic text.
- **Measured.** 147 classes named `*Detector*`, `*Proof*`, `*OnSynthetic*`, `*Checker*`, `*Fixture*` or `*Meta*` hold 1,032 methods in 51 modules. The closure heuristic gives 1,070 methods (17.8% of the suite) that touch neither production code nor the repo.
- **Surface, `tests/test_board_holds_the_queue.py:777-778`:** `class CloseOutDetectorsOnSyntheticTextTest` — "The F1/F2/F4 detectors, proven on synthetic text both ways."
- **Surface, `tests/test_skill_bundle_guards_meta.py:1-6`:** "RED-phase META gates for CR-MDB-017 cycle C4 … C4 is unusual: its deliverable IS a test module … This module is therefore the RED for that module — it asserts nothing about `skills-src/` content itself, only that the guard module GREEN writes has the".
- **Surface, `tests/test_suite_hygiene.py`** (61 methods): `DuplicateHelperDetectorS3Test`, `ImportOrderDetectorS5Test`, `AgentsMdClientCommandDetectorTest`, `AgentsMdCiWorkflowsDetectorTest`, `AgentsMdAssetRootsDetectorTest`, `AgentsMdReleaseCheckDetectorTest`. These are tests of detectors that check `AGENTS.md` and the test tree.
- **Cause.** "RED before GREEN" was applied to a test module as if it were a feature. The process then needs a test of the test.
- **Better rule.** A test module is never a CR deliverable and never the subject of another test. If a check needs its own proof, it is a tool: put it in `tools/` and test it as code, or drop it.

#### F4 — Tests pin the process record (CONTRIBUTING)

- 53 modules name a CR spec file. Whole modules test documents that are history:

  | Module | Methods | Subject |
  |---|---|---|
  | `test_orchestrator_rule_triage` | 92 (0 reach production) | one audit file, `audits/2026-09-26-orchestrator-rule-triage.md` |
  | `test_prd_criteria` | 39 | PRD citations resolved against the tree |
  | `test_archive_mapping` | 34 | `archive/mapping.md` rows |
  | `test_cite_by_symbol` | 24 | citation style |
  | `test_release_automation_research` | 22 | a research note |

- `tests/test_core_split.py:3` still says "Originally written against the LIVE ~/.claude tree. CR-MDB-032 §S2 retargeted". It is a wave-1 gate kept alive by retargeting.
- **What it makes an agent do.** Moving or closing a document becomes a code change with a RED cycle. The record cannot be tidied without test work.
- **Better rule.** No test reads `docs/`, `audits/` or `archive/`.

#### F5 — Generated output is committed and then pinned (CONTRIBUTING)

- 953 template lines and 552 stack lines render 4,735 lines in 21 files.
- 27 test modules name `generator/agents`; one names `verify.md.tmpl`. The tests pin the output, not the generator.
- One template sentence pinned through `subTest` over 20 files is 20 results and 20 places to break.
- **Surface, count pins.** `tests/test_agent_generator.py:412`: `self.assertEqual(len(TARGET_AGENT_NAMES), 16, "sanity: 4 stacks x 4 roles")`. `tests/test_client_run_rule.py:473`: `self.assertEqual(len(paths), 20, "4 roles × 5 stacks")`. Adding a stack is a test edit in several modules.
- `generator/build.py` (278 lines) is loaded by 20 test modules but is outside `[tool.coverage.run]` (`pyproject.toml:73`: `source = ["modelb_axi", "scripts", "hooks-src/scripts", "workflows-src", "tools"]`). The one piece of generator code is unmeasured while its output is pinned 27 ways.
- `python3 generator/build.py --check` already proves that the committed files equal what the generator renders.
- **Better rule.** Test the generator as a function on a small fixture template and stack. Keep `--check` as the single drift gate. Assert nothing about rendered prose.

#### F6 — Coverage is a number, and the thin spots are where harm is (ROOT CAUSE of the real gap)

- **Surface, `AGENTS.md:179`:** "Coverage baseline: 10091/10847 lines (93.0%) …". The gate checks a line total. A drop needs sign-off; nothing asks which lines are missed.
- Per-file figures from `test-reports/vidushi-mdb/coverage.lcov` (2026-12-19), lowest first:

  | File | Covered | Uncovered lines |
  |---|---|---|
  | `scripts/schedule_db.py` (shipped to `~/.agents/scripts/`) | 39/222 (18%) | most of it |
  | `hooks-src/scripts/block-cr-completed-without-spec-update` | 48/57 (84%) | 30, 35, 51, 63, 74, 78, 83, 86, 113 |
  | `hooks-src/scripts/block-write-outside-worktree` | 72/84 (86%) | 46, 50, 57, 58, 60, 63, 88, 128, 135, 146, 152, 156 |
  | `modelb_axi/historical.py` | 67/78 (86%) | 51, 83–87, 98, 105–109, 140 |

- **`block-cr-completed-without-spec-update`.** Six of the nine uncovered lines are its allow returns: `78: return 0  # Not a CR-managed project`, `83: return 0  # No COMPLETED claim`, `86: return 0  # No CR mentioned -> allow`. A security-class hook's allow side is untested, so a false block would not be caught. 5 test modules name this hook (19 mentions); 15 name `ambient-board-status` (71 mentions), an informational hook.
- **`block-write-outside-worktree`.** The uncovered lines are its no-op and allow returns, plus `88: return True`.
- **`historical.py`.** Lines 83–87 and 105–109 are the `except OSError` branches that keep a definition when its backup fails. This is the only guard on the one act that deletes files in the user's Pi agent directory. The happy path is tested (`test_installer_run_removes_both_historical_names_and_the_symlink_not_its_target`); the failure path is not.
- **`pi-package/extensions/worktree.ts`** (232 lines) is the Pi-side worktree enforcement and is outside the coverage measure. `test_pi_worktree_isolation` has 43 methods, of which 6 reach execution by my heuristic, and its loader-driven classes skip without `pi`. `test_worktree_isolation_text` adds 41 methods of text checks.
- **`modelb_axi/hooks.py`.** `test_hooks_compiler` has 7 methods. `test_pi_hook_runtime` has 27. I did not measure whether every `fail_direction` value is exercised through a compiled extension.
- **Well tested, one line each:** deploy skip and force (62 test names; `deploy.py` 96%); prune (66 methods); migrate (158 methods); permission policy (108 methods; `permission_policy.py` 98%); the four `block-direct-*` hooks (198 methods); `block-raw-git-flow` (45 methods, 91%).
- **The contrast.** 102 methods pin the wording of the bootstrap skill's watcher step. The branch that decides whether the installer deletes an unbacked-up user file has none.
- **Better rule.** Replace the single percentage with a short named list of decisions that must have a test on both sides: every hook's block and allow, every destructive path's failure branch, every write that skips a user-modified file. Review that list at the gate.

#### F7 — The release workflow has about 800 tests that read YAML as text (CONTRIBUTING)

- Eleven modules: `rendered_release_workflow` 218, `release_rehearsal` 144, `workflow_scripts` 95, `release_check` 94, `workflow_render` 49, `release_workflow_verb` 46, `ci_workflow` 35, `init_release_workflow` 32, `changelog_release_body` 30, `package_publishing` 29, `release_targets` 27. Total 799 methods.
- Their subject is `modelb_axi/workflows.py` (142 measured statements), two scripts (236 statements) and one rendered YAML file.
- The rendered file is asserted through the home-made YAML reader in `_helpers.py`. I did not read these modules in full; this rests on module names, counts and helper names.
- The workflow runs for real on GitHub on every develop push. That run is the e2e test; a text assertion that a job has a given key is a weaker copy of it.
- **Better rule.** Unit-test the renderer's choices (which parts for which release targets) and the two scripts. Leave the workflow's correctness to its own runs and a rehearsal.

#### F8 — Tests are coupled across CRs (CONTRIBUTING)

- 99 of 112 CRs edited earlier CRs' test modules, 696 module edits in all.
- Two modules act as catch-alls: `test_project_registry_schema` (edited by 36 later CRs) and `test_scaffold` (33).
- The 1,383 `MIGRATED` comments are the cost made visible.
- **Cause.** Tests assert exact totals and exact text of shared artefacts (`AGENTS.md`, `install-guide.md`, the rendered agent definitions), so any CR adding to those breaks every earlier pin.
- **Better rule.** A test asserts only what its own feature produced, located by key and never by a count or the full text of a shared file.

### 5. Duplicates and restatements

- Twelve installer-family modules hold 421 methods (`installer`, `installer_assets`, `installer_correctness`, `installer_prune`, `installer_stack_selection`, `installer_user_scope_set`, `installer_sandesh_requirements`, `installer_interpreter_probe`, `deployed_asset_freshness`, `deployed_script_invocation`, `deployed_script_rendering`, `writes_only_missing`). They are split by CR, not by behaviour.
- Small wave-1 gates that later modules supersede: `worktree_flow_axi` (1 method), `hook_retirement` (3), `git_chezmoi_skills` (4), `memory_model` (5), `model_b_release_files` (5), `cr_authoring_skill` (6), `model_b_skill` (8), `generator_role_contract` (8), `core_split` (9), `skills_handover` (10).
- Literal duplication is low: of 7,528 distinct prose literals of 50 characters or more, 44 appear in two or more modules. The duplication is of subject (the same file checked by 20 modules), not of code.
- Restating the implementation: `test_lint_rule_set` (49 methods) asserts the content of `[tool.ruff]`, which `ruff check` already enforces by running. `test_coverage_gate` has 83 methods for a 148-statement tool plus the `AGENTS.md` wording around it.

### 6. The design question: how to test a skill and a generated agent definition

**What the suite does today.** It checks that sentences are present or absent, that counts match, and that files exist. In a few places it does two things that prove something:

- it loads bundles and definitions through the real Pi loader (`test_skill_frontmatter`, `test_pi_hook_runtime`);
- it checks documented command forms against an installed tool's `--help` (`test_sandesh_cli_forms`, a class in `test_skill_bundle_guards`, a class in `test_stack_reference_material`).

No test runs a model against a skill.

**What that proves.** The loader and `--help` checks prove the artefact is usable and its commands exist. The rest proves the text has not changed.

**What would prove more for less.** A skill has three properties, each with its own check:

| Property | Check | Size |
|---|---|---|
| It loads and its references resolve | One shape module: frontmatter schema; every linked reference file exists; the harness loader accepts every bundle | about 40 tests |
| Its commands are real | One conformance module: every command form in a fenced block parses against the installed tool's `--help`; skip when the tool is absent | about 30 tests |
| An agent following it does the right thing | A small set of scenario evaluations, run at a release boundary and not per commit, scored on observable actions (which commands ran, in what order, what was committed), never on output wording | 10–20 scenarios |
| Its content is right | Review: VERIFY and the spec pre-review read the diff. `verify.md.tmpl:133` already says this | no tests |

- **Rules that must hold** belong in a hook or the CLI. The runner hooks show the pattern: the rule "never call a test runner directly" is enforced by code and has 198 behaviour tests. A sentence pin is neither enforcement nor review.
- **The scenario evaluations are the only item that tests what a skill is for.** They are nondeterministic and cost tokens, so they must stay few and sit outside the unit suite. Whether the board's cycle and run records are enough to score them without a new harness needs a look; I did not check.

**A generated agent definition** is the output of a function. Test the function:

- unit tests of `generator/build.py` on a fixture template and stack: substitution, a missing key fails, output is deterministic (about 25 tests);
- `--check` once, as the drift gate;
- a frontmatter schema over the 21 files, and the Pi loader accepts each (about 15 tests);
- add `generator` to the coverage source.

### 7. Proposal: delete, merge, keep

Counts are current methods; targets are estimates.

**Delete outright — 25 class-(b) modules, 793 methods, at most 5 of which per module reach production:**
`board_holds_the_queue` 67, `watcher_launch_supervision` 102, `execution_knowledge_rules` 98, `gap_analysis_reach_and_pre_review` 95, `axi_envelope_read_whole` 67, `orchestration_rules_from_crucible` 64, `chrome_ui_relay_skill` 50, `worktree_isolation_text` 41, `contracts` 31, `client_run_rule` 31, `orchestration_acceptance_model` 22, `context_ledger_rule` 20, `worktree_flow_surfaces` 16, `crucible_skill` 15, `client_role_contract` 12, `skills_handover` 10, `core_split` 9, `model_b_skill` 8, `deployed_script_invocation` 8, `generator_role_contract` 8, `cr_authoring_skill` 6, `memory_model` 5, `git_chezmoi_skills` 4, `hook_retirement` 3, `worktree_flow_axi` 1.

**Delete — 10 class-(c) modules, 372 methods:**
`orchestrator_rule_triage` 92, `suite_hygiene` 61 (move its one installer class to the installer tests), `raw_runner_guard` 54, `prd_criteria` 39, `archive_mapping` 34, `suite_hermeticity` 31, `cite_by_symbol` 24, `release_automation_research` 22, `skill_bundle_guards_meta` 10, `model_b_release_files` 5.

**Merge — the other 22 class-(b) modules, 992 methods, into four modules of about 150–200 tests:**

| New module | Built from | Target |
|---|---|---|
| Skill shape | `skill_frontmatter`, `skill_bundle_guards`, `orchestrator_references`, `harness_neutral_skills`, `gap_analysis_bundle`, `worktree_layout_and_bundles`, `code_health_skill`, `bootstrap_shutdown_registry` | about 40 |
| Command conformance | `sandesh_cli_forms`, `client_verb_sweep`, `crucible_verb_surface`, `client_path_anchoring`, the installed-client classes of `stack_reference_material` | about 30 |
| Generator | `agent_generator`, `agent_definition_rules`, `rust_stack_generator`, `verify_spec_pre_review_mode` | about 40 |
| Kept behaviour parts | `pi_package`, `python_floor`, `crucible_project_config`, `ide_overlay_retirement`, and the commands `install_guide` actually executes | about 50–90 |

**Trim:**

- Mixed (`pi_agent_definitions`, `project_registry_schema`, `release_rehearsal`): keep the roughly 216 methods that execute code, drop about 145.
- Class (c) remainder (`coverage_gate` 83, `lint_rule_set` 49, `ci_workflow` 35, `changelog_release_body` 30): keep about 40 that test `tools/coverage-check.py` and the changelog script as code.
- Release-workflow family (F7): a second pass, after the above. I give no target without reading those modules in full.

**Keep — class (a), 60 modules, 3,290 methods.** Regroup the 12 installer modules by behaviour when next touched.

**Add (F6), about 30–40 tests:**

- the allow side of both `block-*` security hooks;
- the backup-failure branches of `historical.py`;
- every `fail_direction` value through a compiled extension;
- a decision on `schedule_db.py`: test it or stop shipping it.

**Estimated result:**

| | Now | After |
|---|---|---|
| Modules | 124 | about 72 |
| Test methods | 6,005 | about 3,750 |
| Test lines | 132,418 | about 78,000 |

No assertion on production behaviour is lost. The docs-only gate list in `AGENTS.md:213` disappears.

### 8. When a test is warranted

A proposal, for the user to decide:

- **Unit.** Warranted for a function with a decision in it (a branch, a parse, a computed path or hash). Waste for constants, config tables, rendered text, and anything a linter or a `--check` already decides.
- **Integration.** Warranted where two parts meet and neither can check the other: a hook script run through the compiled extension, the installer writing into a sandbox home, the CLI envelope. Asserted on the outcome (what was written, what was blocked), never on message wording.
- **E2e.** Warranted once per user-visible flow with a blast radius: install, init, migrate, release. A handful of tests; the release workflow's own runs count.
- **Never tested:** prose, docs, specs, comments, the test tree, generated output that a drift check covers. These are reviewed.

### 9. Root causes, ranked

1. **Prose is a test subject (F1).** Acceptance criteria on wording, plus RED-must-fail, turn every skill edit into text pins. 40% of methods execute no production code, and 73 of 74 skill CRs had to edit tests.
2. **The correction was adopted and not applied (F2).** The guard-test rule and the prune exist since 2026-12-08; class (b) changed by −4 methods; `AGENTS.md:196` and `:213` still mandate the old practice.
3. **Coverage is judged as one percentage (F6).** 93% hides that the uncovered lines are hook allow paths and the destructive path's failure branch, while 102 tests pin one skill step's wording.
4. **Test modules were made CR deliverables (F3).** That produced detector proofs and meta gates: 1,070 methods testing the suite's own regexes.
5. **Generated and shared artefacts are pinned by count and full text (F5, F8).** Each CR breaks earlier CRs' tests: 99 of 112 CRs, 696 module edits, 1,383 `MIGRATED` comments.

### 10. Summary

- The suite is 137,715 lines against 21,885 lines of production code, 6.3 to 1.
- 60 modules (3,290 methods) test behaviour; 61 modules (2,354 methods) guard text, layout, process or the suite itself; 3 are mixed.
- 2,430 methods, 40%, never execute production code; 1,070 of them test the suite's own detectors.
- Prose changes force test edits: 73 of 74 CRs touching `skills-src/`, and 5.5 test modules per prose-only CR.
- 99 of 112 CRs had to edit earlier CRs' test modules.
- The guard-test rule shipped on 2026-12-08 stopped guard growth and removed nothing; Model B's `AGENTS.md` still mandates the doc gates.
- The harmful paths are the thin ones: two security hooks' allow sides, `historical.py`'s backup-failure branch, `schedule_db.py` at 18%, and the unmeasured `build.py` and `worktree.ts`.
- A skill should get a shape check, a command-conformance check, review, and a few scenario evaluations at release; a generated definition should get generator unit tests and the existing `--check`.
- Deleting 35 modules and merging 22 takes the suite to about 3,750 methods and 78,000 lines with no loss of behaviour coverage.
- About 30–40 new tests on hook decisions and destructive failure paths would close the real gap.

### Appendix — every module, `name:methods/methods reaching production`

**(a) Behaviour, 60:** agents_verb_permission_policy:26/26, ambient_manifest_discovery:39/33, ambient_status_contract:55/51, claude_era_retirement:32/26, declaration_detection:118/60, declaration_schema:38/38, declaration_verbs:158/158, declaration_writers:43/43, deployed_asset_freshness:44/44, deployed_script_rendering:14/14, git_flow_hook:45/45, harness_capability_contract:78/61, hooks:34/24, hooks_compiler:7/7, init_hook_script_check:25/24, init_register:26/26, init_release_workflow:32/29, init_sandesh_address_and_envrc:31/29, init_tool_verdicts:39/39, installer:29/23, installer_assets:13/9, installer_correctness:30/25, installer_interpreter_probe:23/23, installer_prune:66/60, installer_sandesh_requirements:38/30, installer_stack_selection:69/68, installer_user_scope_set:26/26, lean_ctx_project_config:73/31, migrate:158/156, modelb_pi_worktree_capability:19/19, package_publishing:29/21, pi_hook_runtime:27/24, pi_worktree_isolation:43/6, project_permission_policy:82/79, project_setup_section:60/49, project_tools_setup:80/60, project_trust:62/60, release_check:94/94, release_targets:27/22, release_workflow_verb:46/45, rendered_release_workflow:218/203, runner_hooks:198/185, rust_code_health:70/63, rust_crate_map:32/32, rust_dead_scan:43/42, rust_workspace_manifest:14/14, sandesh_install:5/5, scaffold:110/105, scaffold_changelog:6/5, scope_probe:86/86, skill_release_gate:62/62, stack_skills:61/50, tooling_adoption:13/11, tooling_detachment:17/16, toon_codec:45/42, workflow_render:49/18, workflow_scripts:95/90, worktree_flow:110/104, worktree_flow_dbless:17/9, writes_only_missing:61/61.

`claude_era_retirement`, `tooling_adoption` and `tooling_detachment` are named like retirement gates and sit in (a) on the heuristic alone; they need a read before any decision.

**(b) Structural or text guards, 47:** agent_definition_rules:54/13, agent_generator:14/5, axi_envelope_read_whole:67/5, board_holds_the_queue:67/0, bootstrap_shutdown_registry:83/26, chrome_ui_relay_skill:50/1, client_path_anchoring:70/24, client_role_contract:12/1, client_run_rule:31/1, client_verb_sweep:25/0, code_health_skill:54/11, context_ledger_rule:20/0, contracts:31/0, core_split:9/0, cr_authoring_skill:6/0, crucible_project_config:14/4, crucible_skill:15/0, crucible_verb_surface:14/0, deployed_script_invocation:8/0, execution_knowledge_rules:98/2, gap_analysis_bundle:8/4, gap_analysis_reach_and_pre_review:95/0, generator_role_contract:8/1, git_chezmoi_skills:4/0, harness_neutral_skills:29/5, hook_retirement:3/0, ide_overlay_retirement:11/2, install_guide:165/127, memory_model:5/0, model_b_skill:8/0, orchestration_acceptance_model:22/0, orchestration_rules_from_crucible:64/3, orchestrator_references:54/9, pi_package:45/18, python_floor:22/6, rust_stack_generator:12/3, sandesh_cli_forms:6/0, skill_bundle_guards:45/4, skill_frontmatter:53/20, skills_handover:10/0, stack_reference_material:159/24, verify_spec_pre_review_mode:24/7, watcher_launch_supervision:102/0, worktree_flow_axi:1/0, worktree_flow_surfaces:16/0, worktree_isolation_text:41/1, worktree_layout_and_bundles:31/4.

**(c) Tests of tests or of process, 14:** archive_mapping:34/0, changelog_release_body:30/7, ci_workflow:35/11, cite_by_symbol:24/0, coverage_gate:83/25, lint_rule_set:49/22, model_b_release_files:5/0, orchestrator_rule_triage:92/0, prd_criteria:39/2, raw_runner_guard:54/3, release_automation_research:22/0, skill_bundle_guards_meta:10/10, suite_hermeticity:31/19, suite_hygiene:61/19.

**Mixed, 3:** pi_agent_definitions:97/53, project_registry_schema:120/63, release_rehearsal:144/100.

## R5 — The conditions for writing an automated test, by category

Reviewer angle 5. Read-only; develop at 56733ba. Every quote below is from a line I read; `…` marks where my own
read cut a long line. Limits of this review are listed at the end.

### 0. Verdict in four lines

- The workflow has **no admission rule for any test category**. It has rules for how a test is built, where it sits,
  how it is run and how it is proved. Nothing says when a test is warranted or when one more is waste.
- The only quantity instruction anywhere is a maximiser: RED's goal is "comprehensive tests".
- Adding a test needs nobody's approval. Removing one needs a survey, the user's approval and a separate chore.
  The suite can therefore only grow.
- CR-MDB-142 shrinks the spec but moves the test-generating detail into the RED brief. Without an admission rule at
  RED, it will not reduce the number of tests.

### 1. Measurements

| Measure | Value | Command |
|---|---|---|
| Test modules / test functions / test lines | 124 / 5,762 / 136,406 | `ls tests/test_*.py \| wc -l`; `cat tests/test_*.py \| grep -cE '^\s+def test_'`; `cat tests/*.py \| wc -l` |
| Production lines (package; package + scripts + hook scripts + tools + workflows-src) | 13,637; 22,136 | `cat modelb_axi/*.py \| wc -l`; `find modelb_axi scripts hooks-src/scripts tools workflows-src -type f … \| xargs cat \| wc -l` |
| Test lines per production line | 6.2 (10.0 against the package alone) | derived |
| Modules that import `modelb_axi` | 67 modules, 3,762 functions | Python scan, regex `^\s*(from\|import) modelb_axi` |
| Modules that do not import it | 57 modules, 2,000 functions: 31 run a script or process (1,133), 26 read text only (867) | same scan, regex for `subprocess`/loader |
| Last 40 CR merges: production lines changed / test lines added / test functions added | 11,340 / 39,721 / 1,938 | loop over `git log --merges --grep=feature/CR-MDB`, `git diff --numstat $m^1 $m` |
| Last 14 CRs: added production code lines / test functions | 2,940 / 570, one test function per 5.2 lines | same loop, non-blank non-comment `+` lines |
| CR merges with a commit subject containing ` FIX` | 4 of 40 (139, 122 ×6, 114, 108 ×2) | `git log --format=%s $m^1..$m^2`. A floor: CR-MDB-125's status names FIX cycle 461, and its commit does not match |
| Rule "Tests test features, never guard" landed | 04d280b, 2026-12-08 | `git log --reverse -S'Tests test features, never guard'` |
| RED goal "comprehensive tests" landed | 3986df3, 2026-07-21, unchanged since | `git log --reverse -S'comprehensive tests covering both logic'` |
| Prune or cull commits on `tests/` since the guard rule | none (the three hits for "prune" are unrelated) | `git log -i --grep=prune --grep=cull -- tests` |

Per CR, added production code lines (p), test lines (t), test functions (f):
139 p181 t813 f62 · 125 p20 t246 f8 · 124 p7 t55 f3 · 122 p661 t1245 f41 · 123 p297 t942 f38 · 052 p16 t898 f26 ·
121 p111 t727 f31 · 119 p586 t1670 f84 · 115 p224 t1390 f75 · 114 p90 t897 f36 · 107 p16 t284 f8 · 106 p240 t909 f32 ·
112 p270 t1005 f60 · 111 p221 t987 f65.

### 2. Every rule that says a test must be written

| # | Surface | Quote |
|---|---|---|
| W1 | `generator/templates/red.md.tmpl:14` | "Your goal is comprehensive tests covering both logic and behaviour." |
| W2 | `red.md.tmpl:17` | "**Mode 1 — Write new tests:** tests that FAIL for a CR specification, targeting NEW behaviour." |
| W3 | `red.md.tmpl:113-116` | "1. **POSITIVE** — the expected outcome with a SPECIFIC value…", "2. **NEGATIVE / bound** — the wrong thing did NOT happen…", "3. **ERROR path** — assert the exact error type/message/code the spec requires.", "4. **MOCK verification** — when a mock is involved, assert what it RECEIVED (exact args)…" |
| W4 | `red.md.tmpl:100` | "The outputs of the system under test are asserted exactly, as the Assertion Quality Rules require." |
| W5 | `red.md.tmpl:125-126` | "A regression PIN that passes today is proved by showing it would FAIL against the specific regression it guards." |
| W6 | `skills-src/cr-authoring/SKILL.md:72-74` | "## ACs are precise testing gates (MANDATORY)" / "Each AC must be directly translatable to a test assertion — exact field names/types/numbers, exact enum variant names + values, exact method signatures, exact observable outcomes." |
| W7 | `generator/templates/verify.md.tmpl:205` | "verify the focus areas / ACs / locations it names, on top of every AC" |
| W8 | `verify.md.tmpl:127-128` | "### 5. Coverage adequacy…" / "judge from it whether the changed lines/branches are adequately covered." |
| W9 | `generator/templates/fix.md.tmpl:77` | "A finding may be a TEST gap: if VERIFY found a missing/weak test and the orchestrator approved fixing it, you MAY edit tests **only for that finding**." |
| W10 | `skills-src/gap-analysis/SKILL.md:298-301` | "for every production symbol the CR changes, find its other production callers and the behaviour tests that exercise them, and plan their migration in the cycle plan." |
| W11 | `generator/stacks/python.toml:92` | "**Test quality:** one behaviour per test; descriptive `test_<behaviour>` names; positive + bound + exception + mock-received assertions…" |
| W12 | `generator/skills/java-stack/references/testing-practices.md:64-66` | "- Write comprehensive tests covering all public interface methods" / "- Not just basic functionality" / "- Include edge cases and error scenarios" |
| W13 | `skills-src/model-b/references/orchestration-common.md:87` | "**A test written after its production code cannot go RED** — label that cycle BACKFILL and prove the test with a mutation kill…" |
| W14 | `AGENTS.md` § Testing & QA, step 5 (Model B's own gate) | "**A drop** (exit 1) needs the user's explicit approval at sign-off." |

### 3. Every rule that says a test must NOT be written, or must be removed

| # | Surface | Quote |
|---|---|---|
| N1 | `red.md.tmpl:95-98` | "**Tests test features, never guard.** A test exercises a feature of the system under test through its behaviour. Over the project's own artefacts, it never pins:" / "- a file list, a version, or a count or size;" / "- an exact key set;" / "- the shape of source, rules or prose." |
| N2 | `red.md.tmpl:100` | "No guard, scan or pin is written over the test tree, its layout or its helpers, and existing tests are refactored to conform. A criterion on docs, specs, comments or config text is reviewed, not tested." |
| N3 | `gap-analysis/SKILL.md:175-177` | "**A criterion whose proof is a test of text.** A criterion on docs, CHANGELOG, comments, specs, citation text or workflow and config text is reviewed, never tested: the SUT of every test is production code that runs. Mark it `(reviewed, not tested)`." |
| N4 | `gap-analysis/SKILL.md:172-174` | "**Cost concentrated in test infrastructure rather than product behaviour.** A criterion needing a stamp file, mtime arithmetic, a two-channel proof and a drift guard is describing a design, not a requirement." |
| N5 | `gap-analysis/SKILL.md:301-303` | "Never plan a re-record of a text guard (citation counts, `path:line` pins, line budgets): such guards break the SUT rule, and where a project still carries one, deleting it is the fix." |
| N6 | `verify.md.tmpl:133` | "(d) **A guard test.** … one that instead pins, over the project's own artefacts, a file list, a version, a count or size, an exact key set, or the shape of source, rules or prose is a finding." |
| N7 | `red.md.tmpl:109` | "A live test-only service is for feature-level integration tests only, used sparingly: one module per feature, each stating the feature and why no fake can prove it." |
| N8 | `orchestration-common.md:277` and `:259` | "**The prune.** This is how a project removes the guard tests it already carries, as a chore on develop and never on a `feature/` branch…" / "the verify agent's read-only survey, the user's approval of the list, then the red agent deletes exactly that list, slice by slice." |
| N9 | `fix.md.tmpl:124` | "**Modifying tests not explicitly authorised** (a finding saying "add a test" authorises that test only)." |

### 4. The two lists compared

1. **The "must not" list excludes one kind of test only: the guard over the project's own text.** N1–N6 and N8 are
   all that rule. Nothing excludes a redundant test, a test of a private helper, a fifth variation of one predicate, or
   a test of behaviour no caller depends on.
2. **Nothing limits quantity.** A search of the four templates, `sub-agent-procedure.md`, `cr-authoring` and the
   `crucible` skill for `per AC|per criterion|each criterion|every criterion|fewest|redundan|duplicat|enough tests|too
   many|table-driven|parametri|budget` returns one unrelated line (`cr-authoring/SKILL.md:23`). The literal "one test
   per criterion" rule does not exist; the effective rule is W1 × W3 × W11.
3. **N7 is the only cap in the system, and it caps live services, not tests.**
4. **The two lists collide where the product is text.** W4 says a SUT's outputs are "asserted exactly"; N1 says never
   pin "the shape of source, rules or prose". Model B's product is rendered prose (AGENTS.md, agent definitions,
   skills), so every prose pin is admissible under W4. CR-MDB-125 (section 6) shows which rule wins.
5. **Removal costs more than addition.** Adding: RED decides alone. Removing: N8's three steps plus W14's coverage
   approval. No prune has run since N1 landed, and `CR-MDB-140` (test hygiene) is a pending seed sequenced last.

### 5. Admission rule today, per category

| Category | What the workflow defines | Admission rule | What it produces |
|---|---|---|---|
| Unit | A mechanism: `verify.md.tmpl:158` "A `unit` test starts no process, opens no socket … and waits on no real timer or sleep"; `red.md.tmpl:108` "Unit tests use mocks or in-process fakes." | None. `python.toml:92` says a test sits "under the directory of the tier each test earns"; "earns" is never defined | The default tier. Everything W1/W3/W11 generates lands here, one function per variation |
| Integration | A cap on live services (N7); `cr-authoring/SKILL.md:88` names a production path, which VERIFY checks by `grep` (`verify.md.tmpl:115`), not by a test | None for the test. `java-stack/…/testing-practices.md:70-72` says the opposite of N7: "**Primary:** Integration tests with TestContainers" / "**Minimal:** Unit tests for pure logic only" | Two contradictory instructions for a quarkus agent; elsewhere, boundary behaviour is tested with in-process sandboxes labelled unit |
| E2E | `python.toml` tier guidance: "`e2e` and `bdd` are equally unavailable until the project ships a driver and a pattern for them"; the gate composes suites "with `e2e` excluded"; `verify.md.tmpl:103` allows "a sandboxed end-to-end run" as a check | None | No journey-level test is ever asked for. The proof a user cares about is replaced by many lower-level tests of the same journey |
| BDD | A word in the tier vocabulary (`red.md.tmpl:164` and the same line in the other three templates; `arduino.toml:31`) | None | Nothing. The one category built to tie a test to a user-visible behaviour is unused |
| Regression | Two different things under one word: a run ("`regression` is FULL discovery", `python.toml`) and a pin (W5) | None for the pin: no rule says a fixed defect earns one test and a hypothetical one earns none | Pins written on judgement, proved by mutation, never retired |

### 6. Worked examples

#### CR-MDB-139 (5 points; 3 numbered rules in "Functionality expected")

- Spec growth: 403 words and 0 criteria at the seed (e07ccf9, 2026-12-13); 743 words and 3 criteria after the gap
  analysis (db4a7e8); 1,116 words and 8 criteria at merge. (`git show <c>:<spec> | wc -w`, awk over `## Acceptance`.)
- Production: `modelb_axi/declaration.py` and `scaffold.py`, 206 insertions, 38 deletions; 181 added code lines.
- Tests: 813 lines added; `tests/test_writes_only_missing.py` holds 61 functions in 12 classes, 16 `subTest` loops.
  RED (feed626) wrote 58 functions in 720 lines in one commit. FIX (3c4875f) added 3 more.
- Ratio: one test function per 3.0 added production lines; 3.9 test lines per production line. AGENTS.md's baseline
  moved from 6,032 to 6,093 tests and from 17,078 to 17,162 results.
- Rule 3 (the `.gitignore` block, about 115 lines of `scaffold.py`) has 36 functions in five classes. The 14 in
  `GitignoreHeldLinesTest` are one predicate ("is this line already held?") with 14 inputs: LF, CRLF, trailing
  whitespace, `/.env` vs `.env`, `.pi` vs `/.pi`, leading space, comment, four negation orderings, second run.
- The module also calls `scaffold._render_gitignore`, a private helper.
- One FIX test, `test_migrate_and_agents_removing_the_block_say_to_commit_it`, tests the wording of advice.

What a senior engineer would have written, by my estimate: about 12–15 functions.
- Rule 1: one table test over the project shapes the criteria name (tiers declared, declared in the same run, no bun
  tiers, other-framework tiers, an entry the project marked).
- Rule 2: one test that the follow-up names the flags, one that no flags gives no follow-up.
- Rule 3: one table test of the held predicate (the 14 rows above), one for an existing block that sheds lines, one for
  removal when empty, one for the opt-out kept, one for the opt-out undone.
- One idempotence test per verb (`init`, `migrate`, `agents`) through the public entry point.

The other 45 or so are W11 ("one behaviour per test") applied to input variations, and W3 applied per criterion.

#### CR-MDB-125 (AGENTS.md fits a 100-line budget)

- 20 added production code lines, 246 test lines, 8 test functions: one per 2.5 lines.
- Names: `test_the_merged_board_bullet_keeps_every_fact_of_both_old_bullets`,
  `test_the_run_context_rule_sits_in_the_board_bullet_and_no_bullet_of_its_own`,
  `test_the_sandesh_project_and_address_are_one_bullet_with_every_fact`.
- These pin the shape of rendered prose. They were written on 2026-12-13, five days after N1 landed, and VERIFY
  approved them. The CR's own subject is a line budget, which N5 names as a text guard.
- A senior engineer writes one: every stack and mode combination renders within the budget. Whether even that is a
  test or a review item is the question N1 and W4 leave open.

#### CR-MDB-096 (spec pre-review; prose only)

- 0 production lines, 54 lines of skill and template prose, 1,128 test lines, 43 test functions.
- The two modules it created now hold 95 and 24 functions (`tests/test_gap_analysis_reach_and_pre_review.py`,
  `tests/test_verify_spec_pre_review_mode.py`). They are still in the suite under a rule (N3) that forbids them.
- CR-MDB-079 is the same shape: 4 production lines, 41 prose lines, 1,203 test lines, 52 functions.
- A senior engineer writes none. A skill is instructions to a model; its test is a review, or an evaluation of an
  agent's behaviour under the skill, never a `grep` of its text.

### 7. Findings

**F1 — RED's goal is a maximiser, and nothing bounds it.** ROOT CAUSE.
- Surface: `red.md.tmpl:14`, "Your goal is comprehensive tests covering both logic and behaviour."
- Effect: RED is judged on completeness and is never asked to stop. 58 functions in one commit for CR-MDB-139 is the
  rule obeyed, not broken.
- Better rule: RED writes the fewest tests that would fail if a criterion's behaviour were removed, and reports each
  criterion it chose not to test, with the reason.

**F2 — Four assertion kinds per test are read as four tests per criterion.** ROOT CAUSE.
- Surface: `red.md.tmpl:113-116` (W3) with `python.toml:92` "one behaviour per test".
- Effect: every criterion becomes a positive test, a bound test, an error test and a mock test, and each input
  variation becomes its own function.
- Better rule: the assertion kinds apply inside one test where the behaviour has them; variations of one behaviour
  are rows of one table-driven test.

**F3 — Addition is free, removal is a ceremony.** ROOT CAUSE.
- Surface: `orchestration-common.md:259`, `:277`; `fix.md.tmpl:124`; AGENTS.md step 5 (W14).
- Effect: no agent in a CR may delete or merge a redundant test, and a coverage drop needs the user. No prune has run.
- Better rule: inside a CR, RED or FIX may delete or merge a test whose behaviour another named test covers, with a
  one-line record; only a removal that drops a behaviour needs approval.

**F4 — VERIFY can only ask for more.** ROOT CAUSE.
- Surface: `verify.md.tmpl:127-136`: findings for missing coverage, weak tests, guards, leaks, pyramid. None for a
  redundant test, a test of a private helper, or a test count out of proportion to the change.
- Effect: the reviewer's only lever on test volume is upward, and FIX (W9) then adds. CR-MDB-139's FIX added three.
- Better rule: VERIFY reports over-testing as a finding of the same rank as a missing test.

**F5 — "Assert outputs exactly" defeats "never pin prose" wherever the output is text.** ROOT CAUSE for Model B's own
suite; CONTRIBUTING for projects.
- Surface: `red.md.tmpl:100` against `:95-98`.
- Effect: CR-MDB-125 above; 26 modules and 867 functions that read text only.
- Better rule: for rendered text, a test may assert a fact a consumer parses (a key, a path, a command) and nothing
  about wording, order, bullets or length.

**F6 — CR-MDB-142 relocates the detail without gating it.** CONTRIBUTING, and the reason 142 alone will not work.
- Surface: `CR-MDB-142…md:28-29`, "The detail that keeps a cycle from stopping (fields, refusals, UI text, ordering,
  how a test reads it) is the orchestrator's in-scope choice and goes into the RED brief."
- Effect: W6 goes, which is right. But "UI text" and "ordering" now reach RED through the brief, and RED still has F1
  and F2. The spec gets shorter; the test file does not.
- Better rule: the RED brief names behaviours and boundaries; a detail in the brief is not a test obligation.

**F7 — Tiers are defined by mechanism and placement, never by purpose.** CONTRIBUTING.
- Surface: `verify.md.tmpl:158`; `python.toml` tier guidance; `cr-authoring/SKILL.md:158` is the one sentence that
  gives a purpose ("unit tests stay within a context, integration tests sit at its edges, and contract tests run
  between contexts") and it is advice on design, in the wrong skill, binding nobody.
- Effect: agents know where a test goes and how to run it, not which tier a behaviour needs. E2E and BDD are
  "unavailable" by default, so one journey is proved by dozens of unit tests.

**F8 — The java stack skill contradicts the pyramid.** CONTRIBUTING.
- Surface: `testing-practices.md:64-72` (W12; "Primary: Integration tests with TestContainers") against N7.
- Effect: a quarkus RED agent has "all public interface methods" plus edge cases as its floor.

**F9 — Counts are treated as status.** MINOR, but it shows the drift.
- Surface: AGENTS.md's baseline lines; commit 56733ba, "CR-MDB-140 deferred note from CR-MDB-139 (the module-count
  guard)". AGENTS.md says 123 modules; there are 124.
- Effect: a CR that adds a test module breaks a count pin in the project's own contract, and the repair is deferred.

**F10 — The gap analysis adds test work and has no step that removes it.** CONTRIBUTING.
- Surface: `gap-analysis/SKILL.md:298-301` (W10).
- Effect: the larger the suite, the more "migration" every later CR plans. CR-MDB-139's criteria went from 0 to 3 at
  the analysis and to 8 by merge; the analysis never asked what tests the CR could do without.

One line on what works: N3, N4 and N5 are the right rules; they arrived late and nothing enforces them backwards.

### 8. Proposed admission criteria (draft for the user to rule on)

**One test for all categories.** A test is admitted when it protects a behaviour that a user or a caller outside the
module relies on, observed at a boundary, and when no existing test would fail if that behaviour broke.

**What a test must never pin:** wording of prose or messages (beyond a code or key a program parses); structure,
order or length of rendered text; a private helper (leading underscore) called directly; a count, a file list or a
version; anything about the test tree.

| Category | Warranted when | Not warranted when |
|---|---|---|
| Unit | A piece of logic has branches or a state rule that a boundary test cannot reach cheaply: a parser, a predicate, a calculation. One table-driven test per rule, rows for its inputs | The code is wiring, a pass-through or a rendering; the behaviour is already failed by a boundary test; the target is private |
| Integration | The behaviour lives in the meeting of two parts the project owns, or of the project and a real file system, process or service. Default tier for a CLI or installer: one test per criterion through the public entry point | It repeats a unit table at higher cost; it needs a live service where a fake of the real shapes proves the same thing |
| E2E | A user journey crosses more than one command or service and has failed, or would cost the user data or a release if it did. One per journey, happy path, plus one for the failure that matters | Per criterion, per input variation, or as a substitute for integration tests |
| BDD | The user states the criterion as a scenario and wants to read the test. Then the scenario is the test, and no unit tests duplicate it | By default |
| Regression pin | A defect reached a user or a merged branch. One test, named for the defect | For a defect nobody has seen, or to hold a refactor still |
| Skill, template or agent-definition prose | Never as a text test. Test the generator's code (`build.py`, the renderer) with one fixture stack; review the prose; where behaviour matters, run an evaluation of an agent under the skill | Any `grep` of the text |

**A budget.**
- Default: one test function per acceptance criterion, plus one per distinct failure a caller can cause. Rows in a
  table are free.
- The orchestrator states the expected number in the RED brief. RED may exceed it by reporting why, per extra test.
- A check at VERIFY: more than about one test function per 10 added production lines, or more than twice the
  criteria, is a finding to explain, not a failure. Measured today: one per 5.2 lines across 14 CRs, one per 3.0 on
  CR-MDB-139. The 1-in-10 figure is my judgement, not a published norm; the user should set it.
- Count functions, not results. Crucible counts each subtest as a result, which is its business; Model B should stop
  quoting result counts as a baseline.

**Who may refuse.**
- RED refuses first: its report lists each criterion with "tested by …" or "not tested: reviewed / covered by … /
  private". A refusal is a normal output, not an escalation.
- The orchestrator refuses in the brief, by marking criteria "reviewed, not tested" before RED starts.
- VERIFY refuses after: over-testing is a finding, and FIX may delete.
- The user rules only when a removal drops a behaviour.

**Grounding.** The pyramid says few slow tests and many fast ones; it does not say many tests. Testing at
boundaries and behaviour over implementation both say the same thing here: 61 tests on three rules, 14 of them on one
predicate and one on a private helper, are implementation tests, and every later change to that predicate pays for
them again.

### 9. Root causes, ranked

1. **No admission rule and a maximising goal at RED** (F1, F2). The system specifies how to write a test and never
   whether to.
2. **A one-way ratchet** (F3, F4, F10). RED, VERIFY, FIX and the gap analysis can each add tests; none can remove one
   inside a CR, and coverage may not fall.
3. **Exact-output assertion over a product that is text** (F5). It turns the guard rule into a dead letter for Model
   B's own suite.
4. **Tiers defined by mechanism, with E2E and BDD off by default** (F7). Behaviour is proved bottom-up, many times.
5. **CR-MDB-142 treats the spec and leaves the test side alone** (F6).

### 10. Summary

1. No test category has an admission rule; the only quantity rule is "comprehensive".
2. Fourteen rules demand tests; nine forbid them, and all nine forbid one kind, the text guard.
3. Nothing in the workflow mentions redundancy, parametrisation or a budget (searched; one unrelated hit).
4. Measured: 5,762 test functions and 136,406 test lines over 22,136 production lines; one test per 5.2 added lines.
5. CR-MDB-139: 61 test functions for 181 lines and three rules; a senior engineer writes about 12–15.
6. CR-MDB-096 and 079: zero and four production lines, 43 and 52 tests of prose, still in the suite.
7. CR-MDB-125: prose-shape tests written and approved five days after the rule against them.
8. Removal needs a survey, the user and a chore; addition needs nobody. No prune has run.
9. CR-MDB-142 moves detail to the RED brief; without a rule at RED the test count stays.
10. Proposal: one admission test (a relied-on behaviour, at a boundary, not already covered), a stated budget per
    brief, RED and VERIFY both able to refuse, deletion allowed inside a CR.

### Limits of this review

- lean-ctx pruned many of my reads. Each quote is from a line I saw, but I did not read `hooks-src/schema.md`, the
  `crucible` skill or the `crucible-report-*` skills end to end. My searches of them for an admission rule found
  none, and the `block-direct-*` hooks I looked at govern how a test is run (`ALLOW_RAW_PYTHON=1`), not whether one
  is written.
- The gap analysis's scenario-matrix dimension is named in its description; I did not read its body, so it is not
  quoted or judged here.
- The FIX figure (4 of 40) is a floor, as noted in section 1.
- The "senior engineer" counts are my estimates from test names and criteria, not from reading every test body.
- CR-MDB-139's "Functionality expected" shows three numbered rules in the part I read; the brief calls it two.

## R6 — Why the gap analysis does not close the triangle (FIX runs, mid-CR spec edits)

Reviewer angle 6. Model B `develop` at `56733ba`. Read-only; every number below was measured in this session.

### 1. Measurements on Model B's own history

#### 1.1 Method (the command behind each number)

- **Spec status lines.** A Python loop over `docs/changes/CR-MDB-*.md` (141 files, `ls docs/changes/CR-MDB-*.md | wc -l`)
  takes the paragraph that starts `**Status:**` and the `**Points:**` paragraph and matches: `FIX_REQUIRED`;
  `FIX cycle|in FIX \d|FIX \d{3}`; `fixed`; `Pre-review: ran|pre-review`; `FOLD-FIRST`; `P1[–-]P(\d+)` (the number of
  folded findings); `\bsplit\b`; and in Points `at the gap analysis|re-scored|pre-review measured|ruling on the pre-review`.
- **Post-VERIFY fix commits.** For each `git log --merges develop` commit whose subject matches
  `Merge branch 'feature/CR-MDB-\d+` (110 of them), `git merge-base M^1 M^2`, then
  `git log --no-merges --pretty=%s base..M^2`, counting subjects matching
  `\bFIX\b|VERIFY[ -]?(F|N|S|C)\d|^fix: CR-MDB|\(VERIFY|VERIFY finding|for VERIFY`.
- **Mid-CR spec edits.** Same branch range, `git log --no-merges --pretty='%h %s' base..M^2 -- 'docs/changes/CR-MDB-NNN-*'`,
  dropping subjects matching `IN_PROGRESS|COMPLETED|status flip|flip|close-out|close out`. "Pre-branch spec commits"
  is `git log --no-merges base -- <spec>`.
- Caveat: before CR-MDB-046 the Status line did not record VERIFY's outcome (0 hits in 1–45), so status-line rates
  are meaningful from 046 on; the git measure covers all 110 merges.

#### 1.2 FIX is the routine exit of VERIFY, and the rate rises

Merged feature branches with at least one post-VERIFY fix commit (git):

| CR range | merged | with ≥1 fix commit | rate | fix commits / branch commits |
|---|---|---|---|---|
| 001–045 | 41 | 19 | 46% | 85 / 496 |
| 046–080 | 28 | 22 | 78% | 97 / 380 |
| 081–110 | 26 | 22 | 84% | 77 / 310 |
| 111–142 | 15 | 14 | **93%** | 59 / 165 |
| all | 110 | 77 | 70% | 318 / 1351 |

In the newest range a third of all branch commits (59 of 165, 36%) are fix commits. Of CRs 081 onward, only
089, 090, 091, 105 and 124 merged with none.

Spec Status lines, completed CRs only:

| CR range | completed | `FIX_REQUIRED` | a FIX cycle named | "fixed" | pre-review ran | FOLD-FIRST | P-findings recorded | split | re-scored | needed rulings R# |
|---|---|---|---|---|---|---|---|---|---|---|
| 046–080 | 25 | 1 | 1 | 3 | 25 | 1 | 15 | 3 | 2 | 0 |
| 081–110 | 26 | 0 | 13 | 16 | 26 | 7 | 184 | 2 | 16 | 10 |
| 111–142 | 17 | 5 | 14 | 15 | 11 | 8 | 117 | 2 | 9 | 5 |

- A FIX cycle is named in 28 Status lines; only 6 of them (052, 112, 121, 122, 123, 124) carry `FIX_REQUIRED`. The
  other 22 (082, 083, 084, 087, 094, 099, 100, 103, 104, 106, 107, 109, 110, 111, 113, 114, 115, 118, 119, 120, 125,
  139) ran a FIX cycle with no `FIX_REQUIRED` recorded (the Status lines read "approved with", "PASS with", "found
  no defects"). **Four FIX cycles in five follow a VERIFY that did not require one.** CR-MDB-119's
  Status says it in one line: "VERIFY 437 found no defects; S1–S3 and N1–N3 fixed by the user's ruling in FIX cycle
  438".
- 16 CRs carry a FOLD-FIRST pre-review, with 184 folded findings between them (mean 11.5; 052:15, 082:15, 083:4,
  094:16, 099:16, 106:14, 107:10, 110:9, 111:8, 112:10, 114:11, 115:15, 119:12, 121:10, 122:10, 139:9). Across every
  Status line that records a `P1–Pn` range the total is 316 findings. In 111–142, 8 of the 11 pre-reviews that ran
  returned FOLD-FIRST (73%): a spec that had already passed its gap analysis fails its second read three times in
  four.
- 27 CRs record points changed after the gap analysis or the pre-review; 9 were split.
- 25 of the 141 specs are seeds now (049–051, 054, 055, 074, 080, 097, 098, 101, 102, 128–138, 140–142).

#### 1.3 Mid-CR spec edits

| CR range | merged | ≥1 mid-CR spec commit | rate | mid-CR spec commits | mean | max | spec commits before the branch (mean) |
|---|---|---|---|---|---|---|---|
| 001–045 | 41 | 28 | 68% | 55 | 1.34 | 7 | 3.9 |
| 046–080 | 28 | 14 | 50% | 20 | 0.71 | 3 | 5.0 |
| 081–110 | 26 | 14 | 53% | 25 | 0.96 | 3 | 4.7 |
| 111–142 | 15 | 8 | 53% | 19 | 1.27 | 6 | 4.0 |
| all | 110 | 64 | 58% | 119 | 1.08 | 7 | 4.4 |

More than half of all CRs have their spec edited after the branch is cut, and the rate has not moved since CR-046,
through the introduction of the pre-review (046), Dimensions 8–10 and Rules 19–25. The per-CR mean in the newest
range (1.27) is back at the level of the first (1.34). A spec is committed 4–5 times before the branch and then
again after it.

Worst ten (mid-CR spec commits; subjects abridged):

| CR | merged | merge | branch commits | mid-CR spec commits | what they say |
|---|---|---|---|---|---|
| 033 | 2026-09-23 | 50ae731 | 22 | 7 | "name every atomic-write call site before C2's RED"; "init resolves the hook-scripts dir before its first write" |
| 119 | 2026-12-11 | 36ea087 | 15 | 6 | "§S3/§S4 — migrate does not render AGENTS.md; the rule reaches an existi…"; three `fix:` commits N1–N3 each editing the spec |
| 022 | 2026-08-27 | 3c3dbdc | 13 | 4 | "correct the S3 diagnosis against measured evidence"; "no TOON library exists; codec home decided" |
| 029 | 2026-09-24 | 65454a6 | 22 | 4 | "C1 amendments", "C3 amendment", "C6 amendment" (one per cycle) |
| 123 | 2026-12-12 | 7347d75 | 13 | 4 | "§S2.1–§S2.2 — the refused and kept files as measured at RED 448"; F1, F2, S-fixes each editing the spec |
| 030 | 2026-09-23 | 59ba03a | 14 | 3 | "every emitter translates the neutral matcher into its harness's names" |
| 045 | 2026-09-27 | 162a8df | 28 | 3 | "amend for VERIFY"; "close RED's open points" |
| 059 | 2026-10-16 | f19aeab | 22 | 3 | "VERIFY F1–F8 contracts in §S2/§S5"; "plan-file takes no --points" |
| 084 | 2026-12-09 | 1ba58e3 | 12 | 3 | "§S3.3 the arduino stack skill names the client's keys (found at RED)" |
| 013 | 2026-07-22 | 48e681d | 7 | 2 | "F1 — --register fails fast honestly" |

The subjects name their own cause: facts about the code ("every atomic-write call site", "no TOON library exists",
"plan-file takes no --points", "as measured at RED 448", "found at RED") reached the spec after the branch was cut.
Each is a code-state read the analysis did not make. (Several CRs tie at 2 for tenth place.)

No board read was made: the specs and git answered every question.

### 2. Worked case: CR-MDB-139 (merged `41c3d5f`)

Timeline (`git log -- docs/changes/CR-MDB-139-*.md`): seed `e07ccf9` 2026-12-13 (3 points) → consented overrides
`179d7f9` 2026-12-18 → gap analysis `db4a7e8` (5 points, pre-review due) → pre-review folded `e53aef5` → RED `feed626`
→ GREEN `ae5699e` → FIX `3c4875f` (N1–N3) → second fix `b3fe730` ("skill-bundle guards follow the installed Crucible
1.0.0 clients").

What the gap analysis wrote (`git show db4a7e8:<spec>`, lines 44–48):

> "**Drift:** none in the code since the seed (no commit to `modelb_axi/`, `tests/` or `generator/` after `e07ccf9`).
> The premise holds: `declaration._plan_package` declares each undeclared `test`/`test:*` script and `_mark` marks
> `test` when nothing is marked; `scaffold._with_gitignore_block` appends the whole block when the file has none."

That is one side of the triangle, read one level deep: the two functions the seed named, confirmed to behave as the
seed said. "Drift" was measured as commits since the seed, five days earlier. The seed's own scope was the reporter's
case: "Tests for both, through a sandboxed `migrate` of a project shaped like Crucible's `package.json`."

One command at `179d7f9` shows what was not read (`git show 179d7f9:modelb_axi/scaffold.py`, callers by enclosing def):

- `apply_gitignore_block(` is called at 3454 in `run_agents` and at 4296 in `run_migrate`;
- `_project_declaration(` is called from `_agents_declaration` and `_migrate_declaration`; `_init_declaration` from
  `run_init`.

The governing decision's own heading (DN-multi-harness-deploy-model.md:1546) reads "D29 — Every project verb declares
the project's test tools to Crucible, per modality". The spec cited §D29 in its Design reference and still scoped
one verb.

The spec records "P1–P9 folded (P5 and P9 by the user's ruling)" and no list; the pre-review's report is not in the
repository. The nine items below are reconstructed from `git diff db4a7e8 e53aef5 -- <spec>`; P1 and P2 are numbered
as the brief gives them, the rest are lettered.

| Item | What the fold added | Side that would have caught it | Does the skill direct the analyst there? |
|---|---|---|---|
| P1 | "including one whose tiers all run under another framework (Playwright, Vitest), so its bun tests still run in the gate" | Feature: the rule's purpose is "no doubled run", so ask when removing the entry removes the only run | Dimension 9 (scenario matrix) names it. Nothing requires the matrix to be written down |
| P2 | "The rules hold for every command that writes these files: `init`, `migrate` and `agents`" | Code state (callers, above) and architecture (§D29's heading) | SKILL.md:83 "Check ALL callers of methods the CR touches" and Dimension 8. Directed, not done, not detectable |
| a | "the script an older `crucible.testScript` names" is not marked either | Architecture: CR-MDB-082/094 defined that key (continuity) | No dimension asks for the earlier CRs that define the behaviour |
| b | "a `test` entry the project declared without marking" | Feature: scenario matrix (declared / marked / neither) | Dimension 9 |
| c | "Flags the gate will not pass are named" (`bun test --preload`) | Architecture: the bun client's whole-suite fallback runs a bare `bun test` (the tool's intent) | The analysis read the client's `--help` and recorded the fallback, without asking what it drops |
| d | a line "counts as held only when the same pattern stands outside the block", line endings, CRLF | Feature clarification: "holds" was never defined | Rule 24's "an acceptance criterion no test can meet or check"; no dimension asks whether a term is defined |
| e | "with no later negation (`!`) of it"; `.env` is not `/.env` | Architecture: `.gitignore` semantics (the tool's intent) | Not directed |
| f | the block "is removed when nothing is left in it and it records no opt-out" | Feature: the end state of the rule | Dimension 9 |
| g | "An opt-out that the project's own lines undo is reported as a warning" (user's ruling) | Feature: a design fork | Rule 19 |
| N1 | "follow-up arguments verbatim" | None: detail of item c, itself added by the pre-review | — |
| N2 | "removal reminder tested" | None: a test for a message, added by VERIFY | — |
| N3 | "skipped test script keeps its follow-ups" | Feature: interaction of item c with the skip, created by the fold | Not reachable before the fold existed |
| 2nd fix | tests pinning Crucible's client surface broke on Crucible 1.0.0 | Architecture: tool intent (Model B asserting another tool's `--help`) | Not a CR-139 matter at all; it rode the branch |

Reading it adversarially:

- P2 was one grep away, and the skill has a checkbox for it. A checkbox with no required output cannot be told from a
  checkbox not done.
- Items c, d, e, f, g, N1, N2, N3 did not exist in the seed. The pre-review added them, the points went 3 → 5, and
  VERIFY's three findings are all about what the pre-review added. Two review passes produced the scope that the
  third pass then found fault with. This is the mechanism by which review rounds become tests.
- A fix for one project's `package.json` and `.gitignore` ended as three rules with pattern-matching semantics,
  twelve acceptance bullets, a DN amendment, a FIX cycle and a second fix.

### 3. Four more, in brief

| CR | Seed → specified | Analysis → pre-review | VERIFY → FIX | Mid-CR spec commits | Side missed |
|---|---|---|---|---|---|
| 052 | 2026-10-02 → 2026-12-12 (71 days) | 13 points; pre-review P1–P15 "measured 15–16, over the cap of 13, so the user split it" | `FIX_REQUIRED` on S1–S3 only: a rust orchestration note still carrying the old rule; three test modules' duplicate helper; "§S2.4 — the skills' .env wording recorded (VERIFY S3)" | 1 | Code state: the analysis under-counted the reach by a fifth. S3 is a spec edit recording wording, after the code |
| 123 | split from 052, "Gap analysis: CR-MDB-052's" | none of its own | `FIX_REQUIRED` F1, F2, S1–S3 | 4, incl. "the refused and kept files as measured at RED 448" | Code state: specified with no analysis; the facts were measured by RED |
| 099 | 2026-11-04, widened 11-08 and 12-07 → 2026-12-09 | rulings R1–R5; P1–P16; 13 points | approved, then S1–S2, N1–N3 "all fixed": "a shared rust key still loses its refused fields"; "drop the guard test over the writer's constants"; "a lone & is not a command separator"; "the agents help's ownership paragraph asserted exactly" | 0 | Feature (scenario cases). S2 deletes a test RED should not have written; N3 adds a test that asserts help prose exactly |
| 119 | 2026-12-06 → 2026-12-11 | rulings R1–R7; P1–P12 | "found no defects; S1–S3 and N1–N3 fixed" | 6: "migrate does not render AGENTS.md; the rule reaches an existi…"; "folds Crucible's #1849" on the branch | Code state (what `migrate` renders) and feature (another project's message redefined it in flight) |
| 121 | 2026-12-07 (from 105's pre-review P3) → 2026-12-12 | 8 points; P1–P10; "13 by the user's ruling on the pre-review's P2" | `FIX_REQUIRED` F1, F2, S1, S2: "the no-bash extension also removes bash at before_agent_start" | 2: "the pi-lens and sub-agent check moves to VERIFY"; "DN §D27's 2026-10-30 'bash stays on ask' marked superseded" | Architecture: Pi's own lifecycle (the tool's intent) and an earlier ruling overridden, found on the branch |

Pattern across the five: the analysis confirms the seed; the pre-review does the first real read and adds 9–16
items; the points rise or the CR splits; VERIFY then reports mostly S and N items about the added material; the user
rules "fix all"; a FIX cycle runs.

### 4. Causes, in the instructions

**F1 — ROOT CAUSE. The skill's triangle is the wrong triangle.** `skills-src/gap-analysis/SKILL.md:57`: "The first
three are the core triangle (spec ↔ PRD ↔ code)". The user's triangle is code state ↔ feature ↔ architecture. The
skill's makes the spec text a vertex and checks it against two other texts. The feature (the need, who has it, which
goal of the system it serves) is not a vertex. Measured: `grep -n -i goal` on the skill finds one line, and the word
there is "non-goal"; `SCRUM` and `rationale` find none; "goal" appears 0 times in `orchestration-common.md` and
`orchestration-mainline.md`. The description's ten dimensions map as: code state 2, 4, 5, 6, 8; architecture 1, 3,
10; feature 7 (cost) and 9 (cases), both of which take the feature as given. Seven of the ten are named "Spec vs …"
or ask a question of the spec. It makes the analyst prove the text is consistent, which the 139 analysis did.
Better: make the three sides the skill's structure, with the feature side first: restate the need and the goal it
serves before reading the spec's criteria.

**F2 — ROOT CAUSE. The analysis validates a draft; the step that turns a seed into a spec is undefined.**
SKILL.md:12: "After the spec is drafted, before its pre-review: the ordering is this analysis → the spec …".
25 of 141 specs are seeds; Status lines say "Specified 2026-12-12 from the seed (filed 2026-10-02 …)". `grep -i seed`
finds no rule in `cr-authoring/SKILL.md` and only "seed data" in the gap-analysis skill. So the feature is derived by
whoever filed the seed, from one report, and every later step checks that text. 139's "Drift: none in the code since
the seed" is the honest output of that design. Better: a seed is a statement of need only; the triangle is done when
the seed is specified, and what runs before the branch is a drift check against the analysis's own commit.

**F3 — ROOT CAUSE. The analysis has no required output, so "done" cannot be told from "not done".** SKILL.md:83
"Check ALL callers of methods the CR touches — what values do they pass?" is a checkbox; the output format is
`DRIFT-N` findings, a summary table and a verdict, and line 128 says "the summary is the proof the code was read".
`orchestration-common.md:61`: "Gap-analysis output ≠ spec. Findings/rationale go to the user + commit message". A
READY verdict with no findings therefore leaves nothing to inspect. 348 lines, 10 dimensions and 25 rules, and
P2 was missed on a step the skill names. Better: three short tables as the output (callers and the verbs that reach
them; the governing decisions and earlier CRs, each marked kept or overridden; the cases), and nothing else.

**F4 — ROOT CAUSE. The author checks its own draft; the independent read is the patch.** Rule 1: "Never delegate this
analysis to a sub-agent — this is the orchestrator's responsibility." `verify.md.tmpl:41`: a pre-review exists "so the
gaps VERIFY would otherwise find after GREEN are folded into the spec first", and line 49 tells it to read "the whole
spec — every section, its ACs and its non-goals — its design reference and the current code it touches". That one
sentence is the triangle, given to the second pass. Its checklist (Rule 24: "a missing failure path or edge case; a
gap in scope or design; a conflict with the PRD or a DN") repeats Dimensions 1, 8 and 9. The numbers say which pass
does the work: 16 FOLD-FIRST verdicts, 11.5 findings each, on specs the analysis had passed. And the trigger "its gap
analysis needed a ruling from the user" fires nearly always (26 of 26 completed CRs in 081–110 ran one), because
Rule 19 and the user's-call list send points and every fork to the user.

**F5 — ROOT CAUSE. The pre-review has no cost on a finding and no goal to weigh one against, so it grows the spec.**
`verify.md.tmpl:54`: each finding "says whether it adds scope or corrects it". Rule 21: "The findings a pre-review
reports are folded into the spec before locking." Folding is the default; nothing asks whether the case is worth a
criterion. 139: 3 → 5 points; 121: 8 → 13; 052: 13 → 15–16 and a split. Each folded edge case becomes an acceptance
bullet and then tests. This is the user's "too many tests" at its source.

**F6 — ROOT CAUSE. FIX is designed in as a stage, not an exception.**
- `orchestration-common.md:108`: "The correctness gates are the CR's VERIFY cycle, the FIX cycles it opens, and the
  pre-merge gate". Line 71: "The plan holds IMPLEMENTATION cycles + VERIFY + FIX cycles". Line 102: "The orchestrator
  adds no extra proof steps, because VERIFY and the gate catch drift." Drift-catching is assigned to the end.
- `verify.md.tmpl` output format prints three headings on every report: "#### BLOCKING (must fix before merge)",
  "#### SHOULD FIX", "#### SUGGESTION". An empty heading asks to be filled. The bar is "Findings MUST reference a CR
  acceptance criterion or an established project convention", and with 123 structural test modules nearly anything
  is a convention.
- `orchestration-common.md:48` makes "which VERIFY findings are fixed" the user's call, and line 72 gives each
  approved finding "its own FIX cycle". The user, asked, says fix all: every Status line reads "all fixed by the
  user's ruling". A finding costs its author nothing; declining one costs the user a decision.
- Result: 22 of 28 named FIX cycles with no `FIX_REQUIRED`; fix commits are 36% of branch commits in 111–142.

**F7 — CONTRIBUTING. VERIFY may reopen design after the code is written.** `orchestration-common.md:75`: "A new
contract VERIFY finds still goes AC → RED → FIX". That is a rule requiring a spec edit (a new AC) and new tests
after GREEN. 099's N3 ("help's ownership paragraph asserted exactly") and 139's N2 are tests born this way.

**F8 — ROOT CAUSE. The rules on mid-CR spec edits contradict each other, and the miss is never logged.** Against:
Rule 17, "A spec change forced mid-cycle is a gap-analysis miss: log it as one, and file the new scope as a patch CR
… never an inline spec edit"; `orchestration-mainline.md:35` says the same. For: `orchestration-common.md:39` "inside
an approved spec, minor corrections, recorded in the spec or the commit"; `orchestration-mainline.md:18` "the owning
track edits its own CR's spec in its worktree only for status and for defects against that CR's own contracts";
`cr-authoring/SKILL.md:156` "PRD revisions surfaced mid-cycle commit on the feature branch"; line 164 "write
findings into the CR spec under a new `### S{N} Findings` section"; and line 75 above. "Log it as one" names no
place: `grep -rn -i "gap-analysis miss" skills-src generator/templates` finds only Rule 17 itself. Measured: 119
mid-CR spec commits on 64 CRs; "patch CR" appears in 5 spec files. The permissive rules are the ones followed.

**F9 — CONTRIBUTING. The Status line is a log, so the spec must be edited to record process.** Rule 25 puts the
pre-review record there; it also carries plan and cycle ids, each finding class, gate figures and dates (052's runs
to ~900 characters). That state is the board's. It makes "the spec changed" normal and hides the edits that matter.

**F10 — CONTRIBUTING. The analysis's first mandatory step is about the suite, not the feature.** SKILL.md:29:
"## Step 0: BASELINE — measure before you analyse (MANDATORY)"; Rule 11 "never quote a stale count". The analyst
spends its first effort on test counts for the Status line. Process about process.

**F11 — CONTRIBUTING. Incentives push analysis late.** Points are set at filing, re-scored at the analysis (Rule 23)
and again at the pre-review; "points, title or a criterion's intent" are the user's call
(`orchestration-common.md:44`). Finding more at the analysis costs the orchestrator a re-score, a ruling and a
pre-review trigger; finding it at VERIFY costs one "fix all". 27 CRs record changed points; 15 needed numbered
rulings.

**F12 — evidence from Crucible (#1864).** The same failure, swinging both ways:
- Wave 10: "three CRs had agents stop in the middle of a cycle to ask what the spec should already have said"
  (CR-CRU-299, 301). Response: "A gap analysis locks the spec before the first cycle", naming every field.
- Three days later: "The specs became rigid and long, and the analysis cost more than the code it gated"; "The spec
  pre-review fired on nearly every CR"; the user: "getting bogged down by procedure rather than developing
  production code".
- Continuity: "CR-CRU-318 would have reversed CR-CRU-111 … This came to light only at its gap analysis, and the CR
  was voided"; CR-CRU-320 "would remove a path CR-CRU-317's design kept"; an AC's intent "narrowed (CR-CRU-319,
  reverted)" at the analysis.
Under-specifying and over-specifying are the same error: the text is the object of the analysis, so the only knob is
how much text. 318 and 320 are architecture-side misses at filing; 299 and 301 are feature-side misses (what the
user sees was never clarified).

**A conflict for the user to settle.** Crucible's suggestion, adopted in CR-MDB-142's direction, reads: "The gap
analysis is the last-mile design check, not a redesign: it checks that the codebase as it now stands has no conflict
with the locked spec". The user's addendum asks the analysis to "refactor the spec toward better goal alignment
BEFORE implementation". 139's analysis was exactly a last-mile check and passed a spec that needed nine changes. Both
statements hold only if the triangle is closed earlier, when the seed is specified, and the last-mile check stays
small. Today neither step closes it.

### 5. Proposals (the user rules)

**P-A. Two steps, each with one job.**
1. *The feature review* (the triangle), when a seed is specified, before any criterion is written. Minimum reads and
   the question on each side:
   - Feature: the need as reported, and the goal of the system it serves. "If we build exactly what was asked, who
     still has the problem?" (139: anyone running `agents`.) "What is the smallest behaviour that meets the need?"
   - Code state: for each function the change touches, its callers up to the commands that reach it
     (`ctx_callgraph action=callers`), and the tests that pin today's behaviour. "Which entry points run this code?"
   - Architecture: the governing PRD/DN decision read whole, the earlier CRs that defined the behaviour, and the
     owning tool's own statement of its surface. "Which ruling does this keep, and which does it override?"
   Output, one page, kept with the CR on the board, not in the spec: the entry-point table, the decisions kept or
   overridden, the cases in and out, the points. The spec is then written from it: functionality and checkable
   criteria.
2. *The drift check*, immediately before the branch: `git log <review commit>..develop` over the paths in the
   entry-point table, and any new ruling since. No drift, no further analysis.

**P-B. Who does it.** Either the orchestrator writes the seed's need and a fresh agent does the review, or the
reverse; the author of the draft should not be its only reader. That reverses Rule 1.

**P-C. Retire the pre-review**, or keep it only where another project's surface changes. It is the triangle done
late by a second reader; once the first read is independent and has an output, the second is the cost Crucible's
user cancelled. If kept, drop the "needed a ruling" trigger, and a finding that adds scope goes to the user as a
choice with its cost, never folded by default.

**P-D. Make FIX the exception.**
- VERIFY raises only: a criterion not met, a failing test of the feature, a broken standing rule of the project.
  Remove the SHOULD FIX and SUGGESTION headings from the report.
- Anything else VERIFY notices is one line in a follow-up list the orchestrator files as a chore or drops; the user
  is not asked per item and no cycle opens.
- APPROVE means merge. A FIX cycle opens only on FIX_REQUIRED.
- A finding that needs a new criterion is the review's miss: logged as one, naming the side (code, feature,
  architecture), and it becomes a patch CR unless the feature does not work without it.

**P-E. One rule on mid-CR spec edits.** After the branch is cut the spec changes twice: the two status flips. Remove
the permissions in F8, and move the Status line's process record to the board.

**P-F. Measures the board could show, per wave.**
- FIX rate: CRs whose plan has a `fix` cycle ÷ CRs merged, split by whether VERIFY said FIX_REQUIRED. Today 93%
  (git, 111–142); the board already holds cycle kinds.
- Mid-CR spec edits per CR: commits to the CR's spec between branch and merge, less the two flips. Today 53% of CRs,
  1.27 per CR. It is a git measure; a milestone at close-out could carry it.
- Optional: review misses by side, from P-D's log; and points at filing against points at merge.

### 6. Root causes, ranked

1. The skill's "core triangle (spec ↔ PRD ↔ code)" checks text against text; the feature and its goal are not in it
   (F1).
2. The analysis runs on a draft derived from a seed by an undefined step, and measures drift since the seed (F2).
3. No required output and no independent reader: the author passes its own draft, and the pre-review, a patch, does
   the real read late and grows the spec without a cost test (F3, F4, F5).
4. FIX is a designed stage: three finding classes on every report, the user asked per finding, a cycle per approval
   (F6, F7).
5. Contradictory rules allow mid-CR spec edits, and the one rule that calls them a miss has nowhere to log one
   (F8, F9).

### Summary

- FIX commits appear on 93% of the newest merged CRs (46% in the first 45); 22 of 28 named FIX cycles followed a
  VERIFY that did not require one.
- 58% of merged CRs had their spec edited after the branch was cut; the rate has not moved since CR-046.
- 16 pre-reviews returned FOLD-FIRST with 184 findings, on specs the gap analysis had passed.
- CR-139's analysis wrote "Drift: none" after confirming the seed's two functions; one callers read and §D29's
  heading would have shown the `agents` verb.
- Most of 139's later findings were about scope the pre-review itself had added.
- The skill's triangle is spec ↔ PRD ↔ code; "goal" does not occur in it except in "non-goal".
- Seeds are specified by a step no skill defines; the analysis then validates that draft.
- The pre-review is the triangle done late by a second reader, with no cost on a finding.
- VERIFY's report format and the per-finding ruling make a FIX cycle the normal exit.
- Proposed: a feature review at specification with a one-page output, a small drift check before the branch, no
  pre-review, VERIFY limited to unmet criteria, and FIX rate and mid-CR spec edits shown per wave.
