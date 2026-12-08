# CR-MDB-087 — The Java material is general to every Java project

**Status:** PENDING. Filed 2026-10-28 as a seed; specified 2026-12-09 from the gap analysis, with the user's rulings
R1–R4. Pre-review: due — 8 points, and the gap analysis needed the user's rulings.
**Type:** refactor (stack skill content, stack file, generated definitions, the generality guard)
**Priority:** P1 — release 1.0.0, wave 2 (moved from 1.1.0 by the user, 2026-10-30; board-authoritative: read
`queue`).
**Points:** 8 (re-scored at gap analysis from none: rulings R2–R4 widen the seed).
**Depends on:** none open (CR-MDB-086, the Java stack skill, is merged; board-authoritative: read `queue`).
**Labels:** stacks, java, quarkus, generality
**Design reference:** DN-multi-harness-deploy-model §D25 (a stack carries what holds for every project on it;
amended 2026-11-18: Model B owns no part of the project a stack was written from, and nothing names it); PRD D5,
amendment of 2026-10-28 (a stack skill carries only what holds for every project on its stack); CR-MDB-079 and
CR-MDB-084 (the same correction for the bun and arduino stacks).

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
  `generator/stacks/*.toml` and the four bun renders. `STACK_GENERALITY_EXCEPTIONS = {"quarkus": "CR-MDB-087"}`.
  Run over every `generator/skills/**/*.md`, every `generator/agents/*.md` and every `generator/templates/*` with
  today's terms, it finds only the quarkus renders' three terms.
- **Defects in the text this CR rewrites** (not project-specific):
  - `quarkus.toml` `[gotchas].green` has resources return `Uni<Response>` and recover with
    `onFailure().recoverWithItem(...)`; `quarkus-patterns.md` § central exception mapping forbids exactly that.
  - `testing-practices.md` runs an `*IT` class through `unit --test`; its own run table sends `*IT` to `integration`.
  - `quarkus-patterns.md`'s SSE resource calls `.await().indefinitely()`, against the file's no-blocking rule.
  - `quarkus-patterns.md` writes fully qualified annotation and exception names, which `coding-standards.md` forbids.
  - `coding-standards.md` requires Java 21+/23 everywhere; `modern-syntax.md` says to target the pom's version.
  - `quarkus-patterns.md` § Entity Design Patterns prescribes deterministic IDs; `quarkus.toml` prescribes UUIDv7.
  - `maven.md` passes `-XX:MaxPermSize`, removed in Java 8.
- **Tests pinning text next to the changed lines** (none pins a P term): `JAVA_S3_STAYS`'s
  `"The split (CR-MDB-028"`; `JAVA_REFERENCES`' title `# Maven Best Practices for Java Library Projects`;
  `TEMPLATE_HEADINGS["java"]` and `LAYERED_HEADING`; `MOVED_COMMAND_ANCHORS` (`ccompat`, `FT._LIST`) and the
  RediSearch-section adjacency; `JAVA_S3_LEAVES`' `"TAG-field queries"`; `QUARKUS_CITATIONS`' anchors;
  `JavaIntegrationVerbTest`'s six-file precondition; `test_the_terms_are_the_specs`' `["*", "bun"]` and `(15, 20)`.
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

## Scope

### §S1 — `quarkus.toml` holds only what holds for every Quarkus project

1. The project's sentences go: the `UuidV7Generator` half of `[gotchas].red`'s **Prohibited** line and of
   `.green`'s **Prohibited** line, the `eventBus.emit`/`new ServerEvent(...)` sentences of `.green` and `.verify`, and
   `.fix`'s `ServerEvent` → `eventBus.emit` row. What they taught in general stays as one general line each: use the
   project's declared ID generator, never an ad hoc `UUID.randomUUID()`, where the project declares one; publish
   domain events through the project's one publisher, never by building a transport event by hand.
2. The reactive and MongoDB sentences become conditional (R1): "never block an event-loop thread" holds for every
   project; "services return `Uni`/`Multi`", `@RunOnVertxContext` + `UniAsserter`, `ReactivePanacheMongoEntity` and
   non-empty `@BsonProperty` are stated for reactive, respectively MongoDB-with-Panache, projects. The layering line
   reads "when the project is layered". The shared-library line names no example library.
3. The REST resource line follows `quarkus-patterns.md`'s central exception mapping: a resource returns its DTO (or
   `Uni<DTO>`), and failures map to responses in one `@ServerExceptionMapper` class, not per endpoint through
   `recoverWithItem` (R2).
4. Every kept check over the file still holds: `QUARKUS_CITATIONS`' five anchors each on one line with its reference;
   `test_client_run_rule`'s ALLOWED-list and compile checks (`mvn-crucible.py compile`, client verbs only);
   `ReleasedClientPathS8Test`; `QUARKUS_TOML_FORBIDDEN`. The TOML comments drop their CR ids (they are not rendered;
   R4 for consistency).
5. The four quarkus definitions are re-rendered with `generator/build.py build`.

### §S2 — The java-stack references hold only what holds for every Java or Quarkus project

1. **Sections that go** (the project's architecture, R1): in `quarkus-patterns.md`, `### Solution 1:
   GlobalStreamExceptionMapper …`, `## SSE Endpoint Pattern (Complete Implementation)`, `### 8. Bootstrap Mode Entity
   Type Registration …`, `## Entity Design Patterns`, and the "Integration Test Pattern" and "Full Round-Trip
   Validation Pattern" blocks of `### 6.`; in `testing-practices.md`, `### Bootstrap Mode for Test Data Setup`,
   `### TestDataFactory as Schema Source of Truth`, and the "Critical Insight" and "Test Count Impact" lines of
   `## State Machine Testing`.
2. **General lessons kept in general words** (each a few lines, with generic names): an SSE error after the headers
   are sent travels as a typed error event, or is prevented by validating before the stream opens; a
   `@QuarkusIntegrationTest` does not run test-only `@Startup` beans, so the test seeds state through the app's
   public API and never accepts a 500 as passing; one fixture factory, never inline schema or JSON in tests; a state
   machine's intermediate states are asserted; a named SSE event is consumed by name; stored versus Java field names
   in Panache queries and sorts; a standalone Vert.x `WebClient` for E2E SSE.
3. **Every R row is reworded** with a generic name in place of the project's (`app.cache` for `entitystore.cache`,
   "an entity DTO" for `BusinessEntityDto`, `<registry-port>` for its fixed port, `$XDG_RUNTIME_DIR` for a uid-1000
   socket path, and so on), and the technology passages read as conditional where R1 needs it.
4. **Kept anchors:** `ccompat`, `FT._LIST` beside a RediSearch heading, "TAG-field queries", the health, metrics,
   OpenAPI, container-image, schema-registry and RediSearch routing row of `SKILL.md`, the six reference files, the
   commit-rule blocks (`JAVA_COMMIT_RULE_RELS`), the cross-references, and every gate over `generator/skills/`
   (raw-runner, AXI envelope, frontmatter, citation, tooling detachment).
5. **Two pinned texts change, each guard updated in place with the smallest change** (PRD D6): `maven.md`'s title
   becomes `# Maven Best Practices` (its library-only sections are already headed as such), and
   `orchestration.md`'s `**The split (CR-MDB-028, 2026-09-21):**` becomes `**The split:**` (§S4). The orchestration
   heading `## Layered enterprise architecture (Quarkus-specific — folded into the universal agents)` stays; its
   body reads "when the project is layered" and names Panache only as an example.

### §S3 — The defects in the rewritten text are fixed (R2)

1. The `*IT` run in `testing-practices.md` uses `integration`, as its run table says.
2. The SSE resource example blocks nowhere (`.await()` leaves it).
3. `quarkus-patterns.md`'s fully qualified annotation and exception names become imports, as
   `coding-standards.md` requires.
4. `coding-standards.md`'s Java version rule follows `modern-syntax.md`: target the version the project's build
   declares; the newer forms are used where that version has them.
5. The deterministic-ID passage goes with `## Entity Design Patterns` (§S2.1); no text prescribes an ID scheme
   beyond §S1.1's general line.
6. `maven.md`'s `-XX:MaxPermSize` goes (`-XX:MaxMetaspaceSize` where a limit is meant).
7. §S1.3 settles the resource-mapping conflict.

### §S4 — No shipped stack skill carries a Model B CR id (R4)

The line-1 provenance comments of the six java-stack references and of the rust-stack and arduino-stack
`orchestration.md` drop their CR ids, keeping what the comment says ("the java-stack skill's … reference");
`**The split (CR-MDB-028, 2026-09-21):**` becomes `**The split:**` in both orchestration references. A guard over
every file under `generator/skills/` finds no `CR-[A-Z]+-[0-9]+`.

### §S5 — The guards

1. `STACK_GENERALITY_EXCEPTIONS` loses its `quarkus` entry and becomes empty; the guard runs over `quarkus.toml`.
   Its exception checks keep working on an empty map (no exception, nothing to bite).
2. The guard also reads every `generator/skills/**/*.md` and every file in `generator/templates/` against the `"*"`
   terms, and every `generator/agents/*.md` against the `"*"` terms plus its own stack's (the stack is the file name's
   first part). Today's bun-render check is subsumed.
3. `STACK_GENERALITY_TERMS["*"]` gains the Java project's terms that are never general text (the audit's §3 safe
   list), each a `WORD`, `CASE_WORD`, `SUBSTRING` or `PATTERN` entry:
   - classes and services: `EntityStateStore`, `InvalidDataFetchException`, `GlobalStreamExceptionMapper`,
     `SseErrorCarrier`, `SseErrorExtractor`, `TestSchemaRegistration`, `EntityTypeMetadata`, `avroSchemaService`,
     `schemaRegistryId`, `PropertyStatus`, `EntityCacheService`, `CacheIntegrationTestUtils`, `connectorInfoService`,
     `FeedResource`, `authorizedFeeds`, `getNextIdFor`, `ModelIdCache`, `TempProjectResource`, `Implementation.md`
     (`WORD`); `GlobalExceptionMappers` (`CASE_WORD`, the plural only);
   - substrings: `EntityStateSnapshot`, `BusinessEntity`, `CDCEventDto`, `CDCStream`, `EntityTypeRegistration`,
     `/api/cdc/`, `/store/entity-types`, `com.example.utils.sse`;
   - patterns: `entitystore` in any case, `historical_fetch`/`historicalFetch` in any case, `cdcStreamService` and
     `cdcEventPublisher`, `get(Property|Contact|Tenancy)SchemaJson`, "linked to topology" in any spacing or case, and
     MongoDB field names declared PascalCase.
   General words stay unflagged (the audit's false-positive list: `StreamSubscription`, `TestDataFactory`,
   `SseTestClient`, `CDC`, `Connector`, `GlobalExceptionMapper` singular, `common-utils`, `RediSearch`, `FT.`,
   `Apicurio`, `ccompat`, `UUIDv7`, the Panache and `@BsonProperty` APIs). Each new term passes the guard's own
   sample, `NEAR_MISSES` and `WORKFLOW_VOCABULARY` tests; `test_the_terms_are_the_specs`' `"*"` count moves to the new
   total (its keys stay `["*", "bun"]`). As at CR-MDB-079 and CR-MDB-084, the list names the terms to forbid them.
4. The CR-id guard of §S4 runs over `generator/skills/`.
5. The migrated pins (§S2.5, §S4, the exception tests, the term count) each carry a `# MIGRATED at CR-MDB-087` note.

## Acceptance criteria

- **AC1 (§S1, §S5):** the generality guard, with the §S5.3 terms and no exception, finds nothing in any stack file,
  any stack skill, any template or any rendered definition; each new term is proved to bite on a sample and to
  miss the near-misses and the workflow vocabulary.
- **AC2 (§S1):** `quarkus.toml` and its four renders name no reactive or MongoDB requirement unconditionally, and
  their REST resource line agrees with `quarkus-patterns.md`'s exception mapping. Reviewed, not tested, beyond AC1
  and the kept checks of §S1.4.
- **AC3 (§S2, §S3):** the references keep every kept anchor of §S2.4; the `*IT` run line names `integration`; no
  reference names `MaxPermSize`; the general lessons of §S2.2 are present in general words. Reviewed, not tested,
  beyond the existing gates and the `*IT` check of `JavaIntegrationVerbTest`.
- **AC4 (§S4):** no file under `generator/skills/` carries a `CR-<ACRONYM>-<n>` id.
- **AC5:** `generator/build.py --check` is clean; `ruff check` is clean.

## Non-goals

- Model B's TOML header comments in other stack files, and CR ids in tests, specs and `archive/` (not shipped).
- The test-scope rung each quarkus role runs (CR-MDB-083); the `[targets]` declaration (CR-MDB-099).
- A `java` stack file (there is none; the `java-stack` skill renders for `java` from `stack-skills.toml`).
- Telling the project the text came from anything (§D25: it is not told; this CR has no cross-project step).

## Cycle plan

1. **`quarkus.toml` and its renders (§S1, §S5.1–§S5.3, §S5.5)** — red-green. RED: the guard reads the renders, the
   skills and the templates; the terms join; the exception goes. RED fails on the quarkus renders and `quarkus.toml`
   (and on the references, through the new terms). GREEN rewrites `quarkus.toml`, re-renders, and rewrites the
   references' P and R text (§S2) so the guard is clean.
2. **The defects and the CR ids (§S3, §S4, §S5.4)** — red-green. RED: the CR-id guard over `generator/skills/` and
   the `*IT` check; GREEN fixes §S3 and §S4.
3. **VERIFY.**
