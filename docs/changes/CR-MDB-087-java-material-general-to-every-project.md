# CR-MDB-087 — The Java material is general to every Java project

**Status:** COMPLETED (plan 279, cycles 381–385; VERIFY 384 found F1–F9, all fixed by the user's ruling in FIX
cycle 385; editable-install run 5102 tests, 0 failed, 1 skip; pre-merge gate 5102 tests, 13,866 results, 0 failed,
1 pending; empty `HOME` 5102 tests, 13 skips, the home left empty; clean runner 5039 tests, 0 failed, 28 skips;
coverage 7115/7697, 92.4%, unchanged; merge approved by the user 2026-12-09). Filed 2026-10-28 as a seed; specified 2026-12-09 from the gap analysis, with the user's rulings
R1–R5. Pre-review: ran — 8 points, and the gap analysis needed the user's rulings. Its P1–P9 are folded
(2026-12-09); P4, a conflict with DN §D25, is ruling R5.
**Type:** refactor (stack skill content, stack file, generated definitions, the generality guard)
**Priority:** P1 — release 1.0.0, wave 2 (moved from 1.1.0 by the user, 2026-10-30; board-authoritative: read
`queue`).
**Points:** 8 (re-scored at gap analysis from none: rulings R2–R4 widen the seed).
**Depends on:** none open (CR-MDB-086, the Java stack skill, is merged; board-authoritative: read `queue`).
**Labels:** stacks, java, quarkus, generality
**Design reference:** DN-multi-harness-deploy-model §D25 (a stack carries what holds for every project on it;
amended 2026-11-18: Model B owns no part of the project a stack was written from, and nothing names it; amended
2026-12-09 with R1 and R5); PRD D5, amendment of 2026-10-28 (a stack skill carries only what holds for every
project on its stack); CR-MDB-079 and CR-MDB-084 (the same correction for the bun and arduino stacks).

## Context

`generator/stacks/quarkus.toml` and the `java-stack` skill (`generator/skills/java-stack/`, rendered into every
`java` and `quarkus` project by `init` and `modelb-axi agents`) were written around one Quarkus service's
architecture. CR-MDB-086 replaced that project's package and library names; its components, conventions and data
model are still there, and every Java project renders them into its four agent definitions and its stack skill.

### Measured at gap analysis (2026-12-09)

- **The audit** (read-only, `/tmp/mdb087/audit.md`): of 4,540 lines (`quarkus.toml` 112, `SKILL.md` 76, six
  references 4,352), about 284 lines name or assume the one project (class P), about 233 make a general point in its
  terms (class R), and 13 lines carry a Model B CR id in a shipped stack skill. About 95% of the P lines sit in eleven
  blocks of `quarkus-patterns.md` and `testing-practices.md`. No whole file is the project's; `SKILL.md`,
  `modern-syntax.md` and `maven.md` are general but for one line each.
- **`quarkus.toml`:** five P sentences (`UuidV7Generator.generate()`, `eventBus.emit(type, pk, data, from, to)`,
  `new ServerEvent(...)`, in `[gotchas].red`, `.green`, `.verify` and one row of `.fix`) and nine R sentences that
  presume a reactive MongoDB/Panache service. The four `generator/agents/quarkus-*-agent.md` renders carry exactly
  these lines.
- **The generality guard** (`tests/test_stack_reference_material.py`, `stack_tree_generality_findings`) reads only
  `generator/stacks/*.toml` and the bun and arduino renders. `STACK_GENERALITY_EXCEPTIONS =
  {"quarkus": "CR-MDB-087"}`. Run over every `generator/skills/**/*.md`, every `generator/agents/*.md` and every
  `generator/templates/*` with today's terms, it finds only the quarkus renders' three terms.
- **The §S5.3 terms, measured at pre-review** over every stack file, skill, template and render: no hit outside the
  java-stack references (`quarkus-patterns` 25, `testing-practices` 15, `coding-standards` 3, `maven` 1,
  `orchestration` 1); none in `NEAR_MISSES`, `WORKFLOW_VOCABULARY` or the audit's false-positive list.
- **Defects in the text this CR rewrites** (not project-specific):
  - `quarkus.toml` `[gotchas].green` has resources return `Uni<Response>` and recover with
    `onFailure().recoverWithItem(...)`; `quarkus-patterns.md` § central exception mapping forbids exactly that.
  - `testing-practices.md` runs an `*IT` class through `unit --test`; its own run table sends `*IT` to `integration`.
    The installed `mvn-crucible.py integration` takes no `--test`: one IT class is selected through failsafe's own
    property, `--system-prop it.test=<pattern>` (the client's refusal text says so).
  - `quarkus-patterns.md`'s SSE resource calls `.await().indefinitely()`, against the file's no-blocking rule; so do
    `testing-practices.md`'s state-machine examples, against its own `UniAsserter`/Awaitility rule.
  - `quarkus-patterns.md` writes fully qualified annotation and exception names, which `coding-standards.md` forbids.
  - `coding-standards.md` requires Java 21+/23 everywhere; `modern-syntax.md` says to target the pom's version.
  - `quarkus-patterns.md` § Entity Design Patterns prescribes deterministic IDs; `quarkus.toml` prescribes UUIDv7.
  - `maven.md` passes `-XX:MaxPermSize`, removed in Java 8.
- **Tests pinning text next to the changed lines** (none pins a P term): `JAVA_S3_STAYS`'s
  `"The split (CR-MDB-028"`; `JAVA_REFERENCES`' title `# Maven Best Practices for Java Library Projects`;
  `TEMPLATE_HEADINGS["java"]` and `LAYERED_HEADING`; `MOVED_COMMAND_ANCHORS` (`ccompat`, `FT._LIST`) and the
  RediSearch-section adjacency; `JAVA_S3_LEAVES`' `"TAG-field queries"`; `QUARKUS_CITATIONS`' anchors;
  `S3_4_STAYS`' `"subcommands (exactly 5"` (rust-stack); `JavaIntegrationVerbTest`'s six-file precondition;
  `test_the_terms_are_the_specs`' `["*", "bun"]` and `(15, 20)`; and
  `test_every_stack_term_read_as_python_yields_its_finding_and_a_bun_term_none`, which reads each `"*"` term as its
  own text (a pattern's regex text does not match itself).
- **Baseline** (17 modules that read the stack, the skill, the definitions or the guards,
  `/tmp/mdb087/modules.txt`): 770 tests, 2125 results, 0 failed (`/tmp/mdb087/base.out`).

### Rulings (user, 2026-12-09)

- **R1 — general means conditional technology.** A pattern for a technology a Java or Quarkus project may use
  (reactive Mutiny, MongoDB or Hibernate with Panache, Redis and RediSearch, a schema registry, Kafka, SSE) stays,
  stated as what to do *when the project uses it*. What goes is the one project's architecture: its classes,
  services, data model, endpoints, conventions and helpers. It goes nowhere (§D25).
- **R2 — the defects above are fixed in this CR**, each following the general reference where two texts disagree.
- **R3 — the generality guard reads every stack skill, every rendered definition and every template**, and gains
  the Java project's terms.
- **R4 — no shipped stack skill carries a Model B CR id** (java-stack, rust-stack, arduino-stack); 8 points.
- **R5 (pre-review P4) — DN §D25 is amended (2026-12-09):** conditional technology lives in a stack skill's
  references only. A stack file carries build, test, packaging and the stack's own framework (for `quarkus.toml`,
  Quarkus: CDI, configuration, REST, Panache, Mutiny, never blocking an event-loop thread), and no third-party
  technology; MongoDB, `@BsonProperty`, Redis and Kafka leave it for the references. This is the bun rule (React
  and a DOM environment stay out of `bun.toml`).

## Scope

### §S1 — `quarkus.toml` holds only what holds for every Quarkus project

1. The project's sentences go: the `UuidV7Generator` half of `[gotchas].red`'s **Prohibited** line and of
   `.green`'s **Prohibited** line, the `eventBus.emit`/`new ServerEvent(...)` sentences of `.green` and `.verify`, and
   `.fix`'s `ServerEvent` → `eventBus.emit` row. What they taught in general stays as one general line each: use the
   project's declared ID generator, never an ad hoc `UUID.randomUUID()`, where the project declares one; publish
   domain events through the project's one publisher, never by building a transport event by hand.
2. **No third-party technology (R5):** the MongoDB items (`ReactivePanacheMongoEntity`,
   `ReactivePanacheMongoRepository`, non-empty `@BsonProperty`, the "Panache/Mongo" test line's Mongo half) leave the
   file; the references keep them. Quarkus's own reactive model is stated for reactive projects: "never block an
   event-loop thread" binds every project; "services return `Uni`/`Multi`" and `@RunOnVertxContext` +
   `UniAsserter` are stated for reactive projects. The layering line reads "when the project is layered" and names
   Panache only as an example. The shared-library line names no example library.
3. The REST resource line follows `quarkus-patterns.md`'s central exception mapping: a resource returns its DTO (or
   `Uni<DTO>`), and failures map to responses in one `@ServerExceptionMapper` class, not per endpoint through
   `recoverWithItem` (R2).
4. Every kept check over the file still holds: `QUARKUS_CITATIONS`' five anchors each on one line with its reference;
   `test_client_run_rule`'s ALLOWED-list and compile checks (`mvn-crucible.py compile`, client verbs only);
   `ReleasedClientPathS8Test`; `QUARKUS_TOML_FORBIDDEN`. The TOML comments drop their CR ids (they are not rendered;
   R4 for consistency).
5. The four quarkus definitions are re-rendered with `generator/build.py build`.

### §S2 — The java-stack references hold only what holds for every Java or Quarkus project

1. **What goes** (the project's architecture, R1):
   - in `quarkus-patterns.md`: `### Solution 1: GlobalStreamExceptionMapper …`, `## SSE Endpoint Pattern (Complete
     Implementation)`, `### 8. Bootstrap Mode Entity Type Registration …`, `## Entity Design Patterns`, the
     "Integration Test Pattern" and "Full Round-Trip Validation Pattern" blocks of `### 6.`, and the
     `FeedResource`/`GlobalExceptionMappers` line of its closing checklist;
   - in `testing-practices.md`: `### Bootstrap Mode for Test Data Setup`, `### TestDataFactory as Schema Source of
     Truth`, and the "Critical Insight" and "Test Count Impact" lines of `## State Machine Testing`;
   - in `maven.md`, its closing line naming `Implementation.md`; in `orchestration.md`, the last sentence of its
     line 15, naming the legacy `Architecture.md`/`Implementation.md`.
2. **General lessons kept in general words** (each a few lines, with generic names): an SSE error after the headers
   are sent travels as a typed error event, or is prevented by validating before the stream opens; a
   `@QuarkusIntegrationTest` does not run test-only `@Startup` beans, so the test seeds state through the app's
   public API and never accepts a 500 as passing; one fixture factory, never inline schema or JSON in tests; a state
   machine's intermediate states are asserted; a named SSE event is consumed by name; stored versus Java field names
   in Panache queries and sorts; a standalone Vert.x `WebClient` for E2E SSE.
3. **Every R row is reworded** with a generic name in place of the project's (`app.cache` for `entitystore.cache`,
   "an entity DTO" for `BusinessEntityDto`, `<registry-port>` for its fixed port, `$XDG_RUNTIME_DIR` for a uid-1000
   socket path, and so on), and the technology passages read as conditional (R1).
4. **Kept anchors:** `ccompat`, `FT._LIST` beside a RediSearch heading, "TAG-field queries", the health, metrics,
   OpenAPI, container-image, schema-registry and RediSearch routing row of `SKILL.md`, the six reference files, the
   commit-rule blocks (`JAVA_COMMIT_RULE_RELS`), the cross-references, `S3_4_STAYS` in rust-stack, and every gate over
   `generator/skills/` (raw-runner, AXI envelope, frontmatter, citation, tooling detachment).
5. **Pinned texts that change, each guard updated in place with the smallest change** (PRD D6): `maven.md`'s title
   becomes `# Maven Best Practices` (`JAVA_REFERENCES`; its library-only sections are already headed as such), and
   `orchestration.md`'s `**The split (CR-MDB-028, 2026-09-21):**` becomes `**The split:**` (`JAVA_S3_STAYS`, §S4).
   The orchestration heading `## Layered enterprise architecture (Quarkus-specific — folded into the universal
   agents)` stays; its body reads "when the project is layered" and names Panache only as an example.

### §S3 — The defects in the rewritten text are fixed (R2)

1. The `*IT` run in `testing-practices.md` becomes `integration --system-prop it.test=<Class>IT` for one class, or
   plain `integration` for the whole failsafe set; no line runs an `*IT` class through `unit --test`.
2. No example blocks a reactive path: the generic SSE example §S2.2 writes has no `.await()`, and the reworded
   state-machine examples follow the file's own `UniAsserter`/Awaitility rule.
3. `quarkus-patterns.md`'s fully qualified annotation and exception names become imports, as
   `coding-standards.md` requires.
4. `coding-standards.md`'s Java version rule follows `modern-syntax.md`: target the version the project's build
   declares; the newer forms are used where that version has them.
5. The deterministic-ID passage goes with `## Entity Design Patterns` (§S2.1); no text prescribes an ID scheme
   beyond §S1.1's general line.
6. `maven.md`'s `-XX:MaxPermSize` goes (`-XX:MaxMetaspaceSize` where a limit is meant).
7. §S1.3 settles the resource-mapping conflict.

### §S4 — No shipped stack skill carries a Model B CR id (R4)

1. The line-1 provenance comments of the six java-stack references and of the rust-stack and arduino-stack
   `orchestration.md` drop their CR ids, keeping what the comment says ("the java-stack skill's … reference").
2. java-stack's `**The split (CR-MDB-028, 2026-09-21):**` becomes `**The split:**`.
3. rust-stack's three: "Queue state lives in Crucible (CR-MDB-028, 2026-09-21)" becomes "Queue state lives in
   Crucible"; "HISTORY: `cs` is gone since CR-MDB-028" becomes "HISTORY: `cs` is gone"; and "(exactly 5 — … ;
   CR-MDB-028 removed the ChangeSet half)" drops its last clause, keeping `S3_4_STAYS`' `"subcommands (exactly 5"`.
4. A guard over every file under `generator/skills/` finds no `CR-[A-Z]+-[0-9]+`.

### §S5 — The guards

1. `STACK_GENERALITY_EXCEPTIONS` loses its `quarkus` entry and becomes empty; the guard runs over `quarkus.toml`.
   Its two exception tests loop over nothing and pass; the mechanism stays proved by the synthetic
   `stack_tree_generality_findings` tests.
2. The guard also reads every `generator/agents/*.md` against the `"*"` terms plus its own stack's (the stack is the
   file name's first part) and every file in `generator/templates/` against the `"*"` terms (cycle 1), and every
   `generator/skills/**/*.md` against the `"*"` terms (cycle 2). `test_each_bun_render_names_no_project` and
   `test_each_arduino_render_names_no_project` are subsumed and removed.
3. `STACK_GENERALITY_TERMS["*"]` gains the Java project's terms that are never general text:
   - `WORD`: `EntityStateStore`, `InvalidDataFetchException`, `GlobalStreamExceptionMapper`, `SseErrorCarrier`,
     `SseErrorExtractor`, `TestSchemaRegistration`, `EntityTypeMetadata`, `avroSchemaService`, `schemaRegistryId`,
     `EntityCacheService`, `CacheIntegrationTestUtils`, `connectorInfoService`,
     `authorizedFeeds`, `getNextIdFor`, `ModelIdCache`, `TempProjectResource`, `Implementation.md`;
   - `CASE_WORD`: `GlobalExceptionMappers` (the plural only);
   - `SUBSTRING`: `EntityStateSnapshot`, `BusinessEntity`, `CDCEventDto`, `CDCStream`, `EntityTypeRegistration`,
     `/api/cdc/`, `/store/entity-types`, `/store/streams`, `com.example.utils.sse`;
   - `PATTERN`, each with its `PATTERN_SAMPLES` entry: `(?i)entitystore\.|EntityStoreTest` (sample `entitystore.cache`),
     `(?i)historical_?fetch` (`HISTORICAL_FETCH`), `cdcStreamService|cdcEventPublisher` (`cdcEventPublisher`),
     `get(?:Property|Contact|Tenancy)SchemaJson` (`getContactSchemaJson`), `(?i)linked\s*to\s*topology`
     (`LinkedToTopology`), and `(?i)MongoDB field names\W*\(PascalCase` (`MongoDB field names (PascalCase`).

   The audit's false-positive words join `NEAR_MISSES` so "general words stay unflagged" is tested:
   `StreamSubscription`, `TestDataFactory`, `SseTestClient`, `CDC`, `Connector`, `GlobalExceptionMapper` (singular),
   `common-utils`, `Architecture.md`, `RediSearch`, `FT.SEARCH`, `Apicurio`, `ccompat`, `UUIDv7`,
   `ReactivePanacheMongoEntity`, `@BsonProperty`, and (VERIFY F7, 2026-12-09) Berkeley DB's and Xodus's `EntityStore`,
   `FeedResource` and `PropertyStatus`, which are general names. Each new term passes the guard's sample, `NEAR_MISSES` and
   `WORKFLOW_VOCABULARY` tests; `test_the_terms_are_the_specs`' `"*"` count moves to the new total (its keys stay
   `["*", "bun"]`). As at CR-MDB-079 and CR-MDB-084, the list names the terms to forbid them.
4. `integration_verb_findings` gains a finding for an `*IT` class run through `unit --test` ("an `*IT` class runs
   through `integration`, selected with `--system-prop it.test=<pattern>`"); `IntegrationVerbDetectorTest` proves it
   bites on `unit --test FooIT`, and on `unit --module m --test FooIT`, a quoted `'FooIT'`, a `Foo*IT` pattern and an
   `*IT` class in a comma list (`FooTest,BarIT`) (VERIFY F8), and misses `unit --test <Class[#method]>`.
5. The CR-id guard of §S4.4 runs over `generator/skills/`.
6. Each migrated pin carries a `# MIGRATED at CR-MDB-087` note: the exceptions entry, the two subsumed render tests,
   the term count, `test_every_stack_term_read_as_python_yields_its_finding_and_a_bun_term_none` (it reads each term
   through `_sample(term)`), `JAVA_REFERENCES`' maven title and `JAVA_S3_STAYS`' split phrase.

## Acceptance criteria

- **AC1 (§S1, §S5.1–§S5.3):** the generality guard, with the §S5.3 terms and no exception, finds nothing in any
  stack file, stack skill, template or rendered definition; each new term bites on its sample and misses every
  near-miss (the false-positive words among them) and the workflow vocabulary.
- **AC2 (§S1):** `quarkus.toml` and its four renders name no third-party technology and state Quarkus's reactive
  requirements for reactive projects only; their REST resource line agrees with `quarkus-patterns.md`'s exception
  mapping. Reviewed, not tested, beyond AC1 and the kept checks of §S1.4.
- **AC3 (§S2, §S3, §S5.4):** no reference runs an `*IT` class through `unit --test` or sends one to `e2e`; the
  references keep every kept anchor of §S2.4; no reference names `MaxPermSize`; the general lessons of §S2.2 are
  present in general words (reviewed, not tested).
- **AC4 (§S4):** no file under `generator/skills/` carries a `CR-<ACRONYM>-<n>` id.
- **AC5:** `generator/build.py --check` is clean; `ruff check` is clean.

## Non-goals

- Model B's TOML header comments in other stack files, and CR ids in tests, specs and `archive/` (not shipped).
- The test-scope rung each quarkus role runs (CR-MDB-083); the `[targets]` declaration (CR-MDB-099).
- A `java` stack file (there is none; the `java-stack` skill renders for `java` from `stack-skills.toml`).
- A bun stack skill (§D25 as amended allows one to teach React conditionally; none is filed).
- Telling the project the text came from anything (§D25: it is not told; this CR has no cross-project step).

## Cycle plan

1. **`quarkus.toml` and its renders (§S1, §S5.1, §S5.2 for renders and templates)** — red-green. RED empties the
   exceptions map, points the guard at every render and template and removes the two subsumed render tests; it
   fails on `quarkus.toml` and the quarkus renders. GREEN rewrites `quarkus.toml` and re-renders.
2. **The references (§S2, §S3, §S5.2 for skills, §S5.3, §S5.4)** — red-green. RED adds the terms, their samples and
   the near-misses, points the guard at `generator/skills/`, adds the `*IT` finding, migrates the term-reading test
   and the maven title; it fails on the references. GREEN rewrites the references and fixes §S3.
3. **The CR ids (§S4, §S5.5)** — red-green. RED adds the CR-id guard and migrates `JAVA_S3_STAYS`' split phrase;
   GREEN drops the ids.
4. **VERIFY.**
