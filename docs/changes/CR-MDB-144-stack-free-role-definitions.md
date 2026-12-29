# CR-MDB-144 — Five stack-free role definitions, and one stack skill per stack

**Status:** PENDING — **SEED, not the finished spec** (filed 2026-12-20 at the SCRUM, restructuring plan step 8). The
gap analysis writes the spec when this change request is taken up.
**Goal:** 1 (test first, reviewed independently) and 4 (tests in proportion)
**Type:** feat (generator, agent definitions)
**Points:** 8, the plan's estimate; sized again at the gap analysis.
**Depends on:** none (board-authoritative: read `queue`)
**Labels:** generator, agents, stack skills

## Gap analysis

**Analysed:** 2026-12-29, develop at 959bc93. **Goal:** 1 (test first, reviewed independently: AUDIT gets a
definition) and 5 (light to carry: a rule changed once is changed once). **Ruled by Mainline - Genesis, the user's
delegate for design: G1(a), G2(a) (Sandesh #3535).**

**As ruled.** Five harness-neutral role sources, rendered into Pi in wave 3 and reused unchanged by the dispatcher in
CR-MDB-150. AUDIT has its own definition; VERIFY's retired pre-review is removed. One stack skill per stack owns that
stack's commands, mechanics, hazards and tier guidance. Reporting contracts are referenced, never copied. `migrate`
and `agents` keep every user-owned file and local edit, and report a conflict instead of overwriting.

**To verify:** all five roles across all five stacks; the same tools for a role in every stack; the right stack
skill chosen for each stack; AUDIT run with no VERIFY fallback; a user-owned or locally edited file left as it was.

| Entry point | File and symbol | Today | Intended |
|---|---|---|---|
| The generator | `generator/build.py` `main`, `cmd_build`, `cmd_check`, `cmd_list`, `render` | Renders 4 role templates × 5 stacks into 20 definitions plus `general-purpose`, committed under `generator/agents/`; `--check` fails on drift | Renders 5 stack-free role definitions plus `general-purpose`; nothing rendered is committed (decision 3), so `--check`'s drift gate on `generator/agents/` goes |
| The roles and stacks | `modelb_axi/agents.py` `STACKS`, `ROLES`, `ROLE_DENIED_TOOLS`, `render_definitions` | `ROLES` = red, green, verify, fix; definitions keyed by stack × role | `ROLES` gains audit; definitions keyed by role only; VERIFY's and AUDIT's write tools denied |
| The per-project render | `modelb_axi/agents.py` `render_project`; `modelb_axi/scaffold.py` `_prerender_agents`, `_place_agents_renders`, `run_init`, `run_agents`, `run_migrate` | Writes the project's stack × role files, owner-marked; a hand-edited file is skipped unless `--force-managed` | Writes the five; `migrate` and `agents` remove the project's owner-marked stack × role files they wrote before, and leave a hand-edited one with a warning |
| The per-stack parameters | `generator/stacks/*.toml`: `display_name`, `description`, `test_command`, `register_command`, `unregister_command`, `mechanics`, `gotchas`, `tier_guidance`, `crucible_reference`, `[roles.*].tools` | Read by every template. The tool lists are identical in all five stacks for each role (measured) | The tool lists move to the role; the stack's text moves to its stack skill (G2); `crucible_reference` goes |
| The stack skills | `generator/stack-skills.toml`, `generator/skills/*` (`rust-stack`, `java-stack`, `arduino-stack`, `scope-probing`) | Rendered per project by `init` and `agents`; python and bun have none | One for every stack (G2) |
| The routers | `skills-src/crucible/references/{arduino,bun,java,python,rust}.md` | One-line pointers the definitions link | Removed with their links |
| VERIFY's spec pre-review | `generator/templates/verify.md.tmpl` § Spec pre-review mode (line 39 on) | Still describes the pre-review that rule of building 9 retired | Removed; AUDIT is its own definition |
| AUDIT | none; `skills-src/model-b/references/sub-agent-procedure.md` names it | No definition: the gap analysis's step 8 falls back to VERIFY under an audit brief | A definition: reads the spec against the goals and scope, read-only, adds no criterion (rule 9), on another model (rule 8) |
| The frozen user-scope definitions | `modelb_axi/historical.py` `HISTORICAL_DEFINITIONS` | The installer backs up and removes the 20 old names from Pi's agent directory | Unchanged |
| Tests | `tests/test_agent_generator.py` (`BuildPyIdempotenceS3Test`, `StackTemplateToolsTest`, `RenderedDefinitionStackSkillsTest`, `GeneratedDefinitionFrontmatterTest`, `UnknownIntentDropTest`), `tests/test_stack_skills.py`, `tests/test_pi_agent_definitions.py` | Pin the 20 names, the drift gate, each definition's stack skill line, frontmatter | Re-pointed at five names and the files written (rule 4); none pins wording (rule 3) |

**Kept:** override O1 and decision 3 of the restructuring plan (consented 2026-12-19); rule 8 (VERIFY and AUDIT on
another model); CR-MDB-085's stack skills; the owner marker and `--force-managed`.
**Overrides:** none beyond O1, already consented.
**In scope:** the five definitions; AUDIT's; the stack skills for every stack; the renders of `init`, `agents` and
`migrate`, including removing their own earlier stack × role files; the routers' removal. **Out of scope:** the
dispatcher's first prompt and the retirement of Pi's definitions (CR-MDB-150); `general-purpose`'s content; a java
role set (java has a stack skill and no definitions today).
**Points:** 8.

**The choices as they were put (Sandesh #3534), ruled as above:**

- **G1, the form, given CR-MDB-150.** (a, recommended) The five role texts are written once as harness-neutral
  sources, and rendered for now as five Pi definitions (`red-agent`, `green-agent`, `verify-agent`, `fix-agent`,
  `audit-agent`). CR-MDB-150 later hands the same text to the dispatcher as the first prompt and retires the Pi
  files: no text is written twice, and AUDIT exists from wave 3. (b) Fold this change request into CR-MDB-150 in
  wave 4: one change instead of two, but until then VERIFY's definition keeps the retired pre-review and AUDIT has
  none, so rule 9 runs on a fallback for a whole wave.
- **G2, where a stack's text goes.** (a, recommended) One stack skill per stack holding its commands, mechanics,
  hazards and test tiers: new `python-stack` and `bun-stack`, and the existing `rust-stack`, `java-stack` (quarkus
  and java) and `arduino-stack` extended; each role definition says only "read your stack's skill". (b) Split it:
  the commands into the existing `crucible-report-<stack>` skills, the rest into the stack skills; less new text,
  but a stack's rules sit in two places.

## The need

- **Who has it:** every project Model B governs, and every role agent dispatched in one.
- **What happens today:** `generator/build.py` renders four role templates across five stacks into 20 definitions plus
  `general-purpose` (`generator/agents/`). About 71% of each definition is the same across stacks, so a rule
  changed once is changed twenty times. AUDIT, the role that replaces the spec pre-review (rule of building 9), has no
  definition. The templates still describe the spec pre-review, which the rewritten skills retired, and each
  definition links to a per-stack `crucible/references/<stack>.md` that is now only a pointer.
- **Evidence:** the critical review (`audits/2026-12-19-critical-review.md`, reviewer 1); override O1 of
  `docs/research/DN-restructuring-plan.md` (no per-stack role generation), consented 2026-12-19; decision 3 of the
  same plan (rendered output is no longer committed).

## For the gap analysis

- What a stack needs (its commands, its narrowest test selection, its hazards) lives once, in that stack's skill;
  the role definitions cite `sub-agent-procedure.md` and add only the role.
- The renders that read the templates: `modelb-axi init`, `modelb-axi agents`, `modelb-axi migrate`, and the
  tests of each.
- `generator/stacks/*.toml`'s `crucible_reference` and the routers under `skills-src/crucible/references/` go with
  the per-stack definitions.
- Rule of building 8: VERIFY and AUDIT run on a different model from the work they check.
