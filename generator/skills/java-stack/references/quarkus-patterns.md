<!-- A `java-stack` skill reference (cross-project Java language reference). Imported 2026-09-21 from the user's former global memory; moved into the `java-stack` skill, and read by the quarkus agents when their task needs it. -->

# Quarkus Patterns and Best Practices

## Configuration Management

### @ConfigMapping Pattern

**Use interfaces with @ConfigMapping, not records with validation**

#### ❌ Anti-Pattern: Records with Validation
```java
// DON'T: Record with compact constructor validation
@ConfigMapping(prefix = "app.cache")
public record CursorConfig(
    @WithDefault("300s")
    Duration cursorIdleTimeout
) {
    public CursorConfig {
        if (cursorIdleTimeout.toSeconds() < 60) {
            throw new IllegalArgumentException("...");
        }
    }
}
```

**Problem:** SmallRye Config cannot generate implementation for records with compact constructors.  
**Error:** `java.lang.NoSuchMethodException: CursorConfig.<init>()`

#### ✅ Recommended Pattern: Interfaces
```java
// DO: Interface with annotations
@ConfigMapping(prefix = "app.cache")
public interface CursorConfig {
    @WithName("cursor-idle-timeout")
    @WithDefault("300s")
    Duration cursorIdleTimeout();
}
```

**Benefits:**
- SmallRye Config generates implementation at build time
- Validation happens at startup (fail-fast)
- No unit tests needed (validated by Quarkus config system)
- Cleaner, more idiomatic Quarkus code

**When to use:**
- All @ConfigMapping classes should be interfaces
- Let Quarkus handle validation at startup
- Test via integration tests, not unit tests

### Configuration Injection Best Practices

**❌ Anti-Pattern:**
```java
private static final String DATABASE_NAME = "my-app-test";
```

**✅ Pattern:**
```java
@ConfigProperty(name = "quarkus.mongodb.database")
String databaseName;
```

**Why:**
- Single source of truth (application.properties)
- Works across all environments (dev/test/prod)
- Configuration changes don't require code changes
- Respects profile-specific overrides (%test, %prod)

**Example:**
```properties
# application.properties
%prod.quarkus.mongodb.database=my-app
%test.quarkus.mongodb.database=my-app-test
```

## Reactive Programming with Mutiny

When the project is reactive (Mutiny, RESTEasy Reactive with `Uni`/`Multi` returns, reactive Panache). An imperative
project (Hibernate ORM Panache, `@Blocking`, `@RunOnVirtualThread`) is ordinary Quarkus too; it never blocks an
event-loop thread either.

### Uni and Multi Patterns
- **Always use** `Uni<T>` and `Multi<T>` for reactive operations
- **Avoid** blocking calls in reactive chains
- Use `onFailure().transform()` for custom exception mapping

### Exception Handling in Reactive Chains
```java
return service.fetchData()
    .onFailure().transform(ex ->
        new CustomException("Failed to fetch data", ex)
    );
```

### Continuous Streaming with Multi.repeating() (Advanced Pattern)

**Use Case:** Server-Sent Events (SSE) streaming where service layer owns the continuous loop

#### Pattern: Stateful Continuous Streaming
```java
private Multi<EventDto> streamFromRedis(String streamKey, String startId) {
    ReactiveStreamCommands<String, String, String> streamCommands = redisDataSource.stream(String.class);
    AtomicReference<String> currentId = new AtomicReference<>(startId);

    // Create repeating Multi that produces batches until termination condition
    Multi<List<StreamMessage<String, String, String>>> batchStream = Multi.createBy().repeating()
        .uni(() -> {
            XReadArgs args = new XReadArgs()
                .count(READ_COUNT)
                .block(READ_BLOCK);

            String readId = currentId.get();

            return streamCommands.xread(streamKey, readId, args)
                .onItem().invoke(messages -> {
                    if (!messages.isEmpty()) {
                        // Update state for next iteration
                        String newLastId = messages.get(messages.size() - 1).id();
                        currentId.set(newLastId);
                    }
                });
        })
        .until(messages -> messages.isEmpty());  // Stop when empty

    // Flatten batches and add lifecycle handlers
    return batchStream
        .onItem().transformToMulti(messages ->
            Multi.createFrom().iterable(messages)  // Flatten List to Multi
        )
        .concatenate()  // CRITICAL: Merge MultiFlatten back to Multi
        .onItem().transform(this::parseToDto)
        .onCancellation().invoke(() ->
            logger.info("SSE client disconnected")
        )
        .onFailure().invoke(throwable ->
            logger.error("Stream error: {}", streamKey, throwable)
        );
}
```

#### Key Components Explained

**1. Multi.createBy().repeating().uni()** - Creates loop that produces items repeatedly
```java
Multi.createBy().repeating().uni(() -> {
    return someUniOperation();  // Executes repeatedly
})
```

**2. AtomicReference for State Tracking** - Maintains state across loop iterations
```java
AtomicReference<String> currentId = new AtomicReference<>(startId);
// Update in .invoke() callback
currentId.set(newValue);
// Read in next iteration
String value = currentId.get();
```

**3. .until() Termination Condition** - Stops loop when predicate returns true
```java
.until(result -> result.isEmpty())  // Stop on empty result
```

**4. .concatenate() for Flattening** - CRITICAL operator after .transformToMulti()
```java
.onItem().transformToMulti(batch ->
    Multi.createFrom().iterable(batch)  // Returns MultiFlatten
)
.concatenate()  // Merges all Multi streams into single Multi
.onItem().transform(...)  // Now can chain further operators
```

**Without .concatenate():** Type is `MultiFlatten<T, R>` which doesn't support `.onItem()` chaining

**Alternative:** Use `.merge()` for concurrent processing or `.onItem().disjoint()` in some patterns

**5. Lifecycle Handlers Placement** - MUST be after full Multi construction
```java
// ✅ CORRECT
return batchStream
    .onItem().transformToMulti(...)
    .concatenate()
    .onCancellation().invoke(...)  // After full Multi chain
    .onFailure().invoke(...);

// ❌ WRONG - Compile error
return batchStream
    .onCancellation().invoke(...)  // Before transformToMulti
    .onItem().transformToMulti(...);
```

#### SSE Integration Pattern

**Resource Layer (Endpoint):**
```java
import org.jboss.resteasy.reactive.RestStreamElementType;
...
@GET
@Path("/{streamId}/events")
@Produces(MediaType.SERVER_SENT_EVENTS)
@RestStreamElementType(MediaType.APPLICATION_JSON)
public Multi<EventDto> streamEvents(
        @PathParam("streamId") String streamId,
        @HeaderParam("Last-Event-ID") String lastEventId) {

    return streamService.streamEvents(streamId, lastEventId);
}
```

**Service Layer (Continuous Loop):**
- Service owns the continuous streaming logic
- Multi loops until termination condition (stream drained, error, cancellation)
- Resource just delegates - clean separation of concerns

#### Benefits of This Pattern

1. **Stateful Streaming** - Track last processed ID across iterations
2. **Graceful Termination** - Stops when condition met (empty result)
3. **Client Disconnect Handling** - `.onCancellation()` called when SSE closes
4. **Reconnection Support** - Client sends Last-Event-ID, new Multi starts from there
5. **No Server State** - All state in AtomicReference within Multi scope
6. **Batching** - Process results in batches (READ_COUNT) for efficiency
7. **Backpressure Aware** - Mutiny handles flow control automatically

#### Common Pitfalls

**❌ Missing .concatenate():**
```java
.onItem().transformToMulti(...)
.onItem().transform(...)  // COMPILE ERROR: MultiFlatten has no onItem()
```

**❌ Lifecycle handlers before Multi construction:**
```java
.onCancellation().invoke(...)
.onItem().transformToMulti(...)  // May not work as expected
```

**❌ Not updating state in AtomicReference:**
```java
AtomicReference<String> currentId = new AtomicReference<>(startId);
// Forgot to call currentId.set(newValue) - loop reads same ID repeatedly
```

**❌ Blocking in reactive chain:**
```java
.onItem().invoke(item -> {
    Thread.sleep(1000);  // Blocks event loop!
})
```

### Reactive CRUD Helpers Pattern

**Avoid `.onFailure().recoverWithItem()` anti-pattern in service layer**

Create reusable utility methods for common reactive operations (`NotFoundException` here is the project's not-found exception, e.g. `jakarta.ws.rs.NotFoundException`):

```java
// Utility class
public class ReactiveHelpers {
    public static <T> Uni<T> fetchOrNotFound(
            Uni<T> fetchOperation,
            String errorMessage) {
        return fetchOperation.onItem().ifNull()
            .failWith(() -> new NotFoundException(errorMessage));
    }

    public static Uni<Void> deleteOrNotFound(
            Uni<Boolean> deleteOperation,
            String errorMessage) {
        return deleteOperation.flatMap(deleted -> {
            if (!deleted) {
                return Uni.createFrom().failure(
                    new NotFoundException(errorMessage)
                );
            }
            return Uni.createFrom().voidItem();
        });
    }
}

// In service layer
public Uni<Order> getOrder(String orderId) {
    return ReactiveHelpers.fetchOrNotFound(
        Order.findById(orderId),
        "Order not found: " + orderId
    );
}
```

**Benefits:**
- Services delegate exception handling to a global exception mapper
- No manual HTTP response construction in services
- Reusable patterns across all services
- Cleaner separation: Services throw exceptions, Resources catch nothing

## Redis API Compatibility (Quarkus 3.28.1+)

When the project uses the Quarkus Redis client.

### ReactiveKeyCommands
```java
// exists(key) returns Uni<Boolean> - direct use
Uni<Boolean> exists = commands.exists(key);

// del(keys...) returns Uni<Integer> - map to boolean for success checking
Uni<Boolean> deleted = commands.del(key1, key2)
    .map(count -> count > 0);
```

### ReactiveValueCommands
```java
// mget(keys...) returns Uni<Map<K,V>> - iterate .values() for results
Uni<List<String>> values = commands.mget(key1, key2)
    .map(map -> new ArrayList<>(map.values()));
```

## Vert.x Context Management (CRITICAL)

### Hybrid Operations (Redis + MongoDB)

When one reactive chain spans Redis and MongoDB.

**Problem:** "Access to Context.putLocal() forbidden from root context" errors

**Solution:** Use `ContextInternal.duplicate()` to create proper contexts for MongoDB operations

```java
// Requires: SmallRye Context Propagation extension
<dependency>
    <groupId>io.quarkus</groupId>
    <artifactId>quarkus-smallrye-context-propagation</artifactId>
</dependency>

// Pattern for hybrid operations
return redisOperation()
    .chain(result -> {
        ContextInternal ctx = ContextInternal.current();
        ContextInternal duplicated = ctx.duplicate();
        return mongoOperation().runOn(duplicated);
    });
```

## Startup Initialization Pattern

### Use @Observes StartupEvent for Database Index Creation

**Pattern for ensuring indexes exist before application starts:**

```java
@ApplicationScoped
public class IndexInitializer {
    @Inject
    MongoClient mongoClient;

    @ConfigProperty(name = "quarkus.mongodb.database")
    String databaseName;

    void onStart(@Observes StartupEvent ev) {
        // Check if index exists
        // Create if missing
        // Fail-fast if creation fails
    }
}
```

**Why This Pattern:**
- Ensures indexes exist before application starts accepting requests
- Fail-fast behavior prevents runtime errors
- Idempotent (checks existence before creating)
- Uses dependency injection for configuration

**Key Design Decisions:**
1. Use `@Observes StartupEvent` for guaranteed execution
2. Inject `MongoClient` and config (don't hardcode)
3. Check existence before creating (idempotent)
4. Log clearly
5. Throw exception on failure (fail-fast)

## MongoDB Panache Patterns

When the project uses MongoDB with Panache.

### Field Naming in Queries (CRITICAL - ALWAYS FOLLOW)

**RULE:** a `Sort` and a native (JSON) query require the **stored field name** (the name `@BsonProperty` declares), NOT the Java field name: Panache copies them to MongoDB as written. A PanacheQL query accepts either name, because Panache swaps each Java field name for its `@BsonProperty` value. The examples below store fields under capitalised names.

#### Sort Parameters
```java
// ✅ CORRECT - MongoDB field name
Sort.descending("UpdatedOn")  // matches @BsonProperty("UpdatedOn")

// ❌ WRONG - Java field name (MongoDB ignores sort silently!)
Sort.descending("updatedOn")
```

#### Query Filters
```java
// ✅ CORRECT - PanacheQL: either name; Panache maps the Java field name to the stored one
find("OwnerId = :ownerId", sort, params)
find("ownerId = :ownerId", sort, params)

// ✅ CORRECT - native query: the stored name
find("{'OwnerId': :ownerId}", sort, params)

// ❌ WRONG - native query with the Java field name (matches nothing)
find("{'ownerId': :ownerId}", sort, params)
```

#### PanacheQL Limitations
**CANNOT handle multiple conditions on same field:**

```java
// ❌ WRONG - Creates duplicate JSON keys, only applies one condition
"UpdatedOn >= :from and UpdatedOn <= :to"

// ✅ CORRECT - Use native MongoDB syntax
"{'UpdatedOn': {$gte: :from, $lte: :to}}"
```

### Query Best Practices

**Simple queries:** Use PanacheQL with MongoDB field names
```java
find("AssetType = :type", params)
```

**Complex queries:** Use native MongoDB syntax with JSON
```java
find("{'UpdatedOn': {$gte: :from}, 'AssetType': :type}", params)
```

**Range queries:** ALWAYS use native syntax
```java
find("{'field': {$gte: :min, $lte: :max}}", params)
```

### Debugging Queries

Enable MongoDB command logging:
```properties
%test.quarkus.log.category."org.mongodb.driver.protocol.command".level=DEBUG
%test.quarkus.log.category."io.quarkus.mongodb.panache.common.reactive.runtime".level=DEBUG
```

**Common Pitfall:** Tests passing with wrong field names because MongoDB silently ignores unknown fields

**Verification:** Always check MongoDB query logs during development

### Entity Annotations

```java
@MongoEntity(collection = "entities")
public class MyEntity extends ReactivePanacheMongoEntity {
    
    // ✅ CORRECT - Explicit field name
    @BsonProperty("FieldName")
    private String fieldName;
    
    // ✅ CORRECT - No annotation if not needed
    private String anotherField;
    
    // ❌ WRONG - Empty annotation causes NPE
    @BsonProperty()
    private String badField;
}
```

### Reactive Repositories
```java
@ApplicationScoped
public class MyEntityRepository implements ReactivePanacheMongoRepository<MyEntity, ObjectId> {
    
    public Uni<MyEntity> findByBusinessKey(String key) {
        return find("BusinessKey", key).firstResult();
    }
}
```

## SSE (Server-Sent Events) Exception Handling

### Problem
Validation errors in SSE endpoints returning `Multi<T>` get wrapped in 500 Internal Server Error instead of proper HTTP status codes (400, 404, etc.)

### Root Cause
Once SSE stream starts, HTTP headers are already sent - exceptions during streaming cannot change status code

### Errors in a Stream

Two ways, used together:

1. **Prevent it:** validate before the stream opens, so a bad request still gets its 400/404 (see "Validation Pattern" below).
2. **Carry it:** an error after the headers are sent travels as a typed error event in the stream itself. The event DTO
   has error fields (message, type, status code) and an `ofError(...)` factory; the stream maps a failure to that event;
   the client checks the error fields and rebuilds the exception.

```java
// Server: a failure mid-stream becomes the stream's last event
public Multi<EventDto> streamEvents(String streamId, String lastEventId) {
    return streamService.streamEvents(streamId, lastEventId)
        .onFailure().recoverWithItem(ex -> EventDto.ofError(ex.getMessage(), ex.getClass().getSimpleName(), statusFor(ex)));
}

// Client: an error event fails the client's stream
Multi<EventDto> events = client.stream(streamId)
    .onItem().invoke(event -> {
        if (event.error() != null) {
            throw new StreamErrorException(event.error(), event.errorType(), event.errorStatusCode());
        }
    });
```

Map the status codes in one place (`statusFor` above), the same table the HTTP endpoints' exception mapper uses.

### HTTP Endpoints (non-SSE): @ServerExceptionMapper

For standard REST endpoints (non-SSE) that return `Uni<T>` or synchronous responses.

#### Global Exception Mappers (Recommended)
Create dedicated class for handling exceptions across ALL resources:

```java
@ApplicationScoped
public class ExceptionMappers {
    
    @ServerExceptionMapper
    public Response handleWebApplicationException(WebApplicationException ex) {
        return Response.status(ex.getResponse().getStatus())
            .entity(Map.of("error", ex.getMessage()))
            .build();
    }
    
    @ServerExceptionMapper
    public Response handleNotFound(NotFoundException ex) {  // the project's not-found exception
        return Response.status(Response.Status.NOT_FOUND)
            .entity(Map.of("error", ex.getMessage()))
            .build();
    }
    
    @ServerExceptionMapper
    public Response handleMongoWriteException(MongoWriteException ex) {
        if (ex.getError().getCode() == 11000) {  // Duplicate key
            return Response.status(Response.Status.CONFLICT)
                .entity(Map.of("error", "Duplicate key error"))
                .build();
        }
        return Response.status(Response.Status.INTERNAL_SERVER_ERROR)
            .entity(Map.of("error", "Database error"))
            .build();
    }
    
    @ServerExceptionMapper
    public Response handleIllegalArgument(IllegalArgumentException ex) {
        return Response.status(Response.Status.BAD_REQUEST)
            .entity(Map.of("error", ex.getMessage()))
            .build();
    }

    @ServerExceptionMapper
    public Response handleIllegalState(IllegalStateException ex) {  // a state conflict
        return Response.status(Response.Status.CONFLICT)
            .entity(Map.of("error", ex.getMessage()))
            .build();
    }
}
```

#### Local Exception Mappers (Not Recommended)
`@ServerExceptionMapper` methods INSIDE a Resource class only handle exceptions from THAT class

**Best Practice:** Use global mappers for common exception types, local mappers only for resource-specific exceptions

### Status Code Mapping
- The project's not-found exception (e.g. `NotFoundException`) → 404 NOT FOUND
- `MongoWriteException` (duplicate key code 11000, when the project uses MongoDB) → 409 CONFLICT
- `WebApplicationException` → Use status from exception response
- `IllegalArgumentException` → 400 BAD REQUEST
- `IllegalStateException` → 409 CONFLICT
- Generic `Exception` → 500 INTERNAL SERVER ERROR

### Validation Pattern
Perform validation by throwing exceptions BEFORE SSE stream starts:

```java
@GET
@Path("/stream")
@Produces(MediaType.SERVER_SENT_EVENTS)
public Multi<String> streamData(@QueryParam("id") Long id) {
    // Validation throws exception - intercepted by the global exception mapper
    if (id == null) {
        throw new WebApplicationException(
            "ID is required",
            Response.Status.BAD_REQUEST
        );
    }
    
    return service.streamData(id);
}
```

**CRITICAL:** Do NOT create both global and local mappers for the same exception type

**Inheritance Limitation:** `@ServerExceptionMapper` in base classes has CDI injection issues - global mappers are recommended

## Named SSE Events

When the project serves SSE. An event the server names (`event: update`) reaches only a client listener for that
name; `onmessage` receives unnamed events alone. Name events through `OutboundSseEvent`, without blocking:

```java
@GET
@Path("/events/{id}")
@Produces(MediaType.SERVER_SENT_EVENTS)
public Multi<OutboundSseEvent> events(@PathParam("id") String id, @Context Sse sse) {
    return eventService.updates(id)
        .map(update -> sse.newEventBuilder()
            .name("update")
            .id(update.eventId())
            .mediaType(MediaType.APPLICATION_JSON_TYPE)
            .data(update)
            .build());
}
```

**JavaScript EventSource** — consume a named event by its name:
```javascript
const eventSource = new EventSource('/api/events/' + id);

eventSource.addEventListener('update', (e) => {
    const update = JSON.parse(e.data);
    console.log('update:', update);
});

// Handle errors; the browser retries, sending Last-Event-ID
eventSource.onerror = (error) => {
    console.error('Stream error:', error);
};

// Clean up
eventSource.close();
```

### Testing SSE Endpoints

The stream above never completes, so REST-assured, which waits for the whole body, would hang. Subscribe
through a typed client, whose `SseEvent<T>` carries each event's name, and bound the wait by an item count and a
timeout, then cancel:
```java
@Path("/api/events")
@RegisterRestClient
public interface EventsApi {

    @GET
    @Path("/{id}")
    @Produces(MediaType.SERVER_SENT_EVENTS)
    @RestStreamElementType(MediaType.APPLICATION_JSON)
    Multi<SseEvent<UpdateDto>> events(@PathParam("id") String id);
}

@Test
void testEvents_ReceivesNamedEvents() {
    createTestItems(5);

    AssertSubscriber<SseEvent<UpdateDto>> subscriber = eventsClient.events(id)
        .subscribe().withSubscriber(AssertSubscriber.create(5));

    List<SseEvent<UpdateDto>> events = subscriber.awaitItems(5, Duration.ofSeconds(5)).getItems();
    subscriber.cancel();  // the stream is endless: stop it once the items are in

    assertEquals(5, events.size());
    events.forEach(event -> assertEquals("update", event.name()));
}
```

## REST Resource Layer Design Principles (MANDATORY)

### 1. Map Exceptions Centrally with @ServerExceptionMapper (NEVER VIOLATE)

**RULE:** REST Resources NEVER manually handle exceptions with try-catch or `.onFailure().recoverWithItem()`; one global `@ServerExceptionMapper` class maps them to responses. The examples are reactive; an imperative resource returns the DTO itself and follows the same rule.

#### Correct Pattern
```java
import jakarta.ws.rs.WebApplicationException;
import org.jboss.resteasy.reactive.ResponseStatus;
...
// ✅ CORRECT - Return DTO directly, throw exceptions
@GET
@Path("/{id}")
public Uni<EntityDto> getEntity(@PathParam("id") Long id) {
    return service.fetchById(id)
        .map(entity -> entity.toDto());
    // The global exception mapper converts exceptions
}

@DELETE
@Path("/{id}")
public Uni<Void> deleteEntity(@PathParam("id") Long id) {
    return service.deleteById(id)
        .onItem().transform(deleted -> {
            if (!deleted) {
                throw new NotFoundException("Entity not found: " + id);
            }
            return null;
        });
}

@POST
@Path("/")
@ResponseStatus(201)
public Uni<EntityDto> createEntity(EntityDto dto) {
    if (dto.id() != null) {
        throw new WebApplicationException(
            "ID must be null for creation",
            Response.Status.BAD_REQUEST
        );
    }
    return service.create(dto)
        .map(entity -> entity.toDto());
}
```

#### Wrong Pattern (NEVER DO THIS)
```java
// ❌ WRONG - Manual exception handling
@GET
@Path("/{id}")
public Uni<Response> getEntity(@PathParam("id") Long id) {
    return service.fetchById(id)
        .onItem().transform(entity -> Response.ok(entity.toDto()).build())
        .onFailure(NotFoundException.class).recoverWithItem(failure ->
            Response.status(404).entity(Map.of("error", failure.getMessage())).build()
        );
}
```

### 2. Return Types in REST Resources

**RULE:** Return DTOs or Void, NEVER Response objects (except SSE streams)

- `Uni<EntityDto>` for GET/POST/PUT returning data
- `Uni<Void>` for DELETE/POST/PUT with no response body (204 No Content)
- `Multi<T>` (or `Multi<OutboundSseEvent>` for named events) for SSE streams only
- Use `@ResponseStatus(201)` (`org.jboss.resteasy.reactive.ResponseStatus`, imported) for 201 Created responses

### 3. Service Layer Exception Policy

**Services throw domain exceptions, Resources catch NOTHING**

```java
// Service Layer
public Uni<Entity> fetchById(Long id) {
    return Entity.<Entity>findById(id)
        .onItem().ifNull().failWith(() ->
            new NotFoundException("Entity not found: " + id)
        );
}

public Uni<Void> addRelationship(Long parentId, Long childId) {
    if (alreadyLinked) {
        throw new IllegalStateException("Child already linked to parent");
    }
    // The global exception mapper converts IllegalStateException → 409
}

// Resource Layer
public Uni<EntityDto> getEntity(@PathParam("id") Long id) {
    return service.fetchById(id).map(e -> e.toDto());
    // Exceptions propagate automatically to the global exception mapper
}
```

## REST Client Error Handling (For Client Projects)

### Default Behavior (Already Works!)

MicroProfile REST Client automatically throws exceptions for HTTP status >= 400:
- Throws `WebApplicationException` (`jakarta.ws.rs`) or a subclass
- No configuration needed
- Can be disabled with `quarkus.rest-client.{api-name}.disable-default-mapper=true`

### 1. @ClientExceptionMapper (Recommended)

Map specific HTTP status codes to custom exceptions per API interface:

```java
@Path("/orders")
@RegisterRestClient
public interface OrderApi {

    @DELETE
    @Path("/{id}")
    Uni<Void> deleteOrder(@PathParam("id") Long id);

    @GET
    @Path("/{id}")
    Uni<OrderDto> getOrderById(@PathParam("id") Long id);

    @ClientExceptionMapper
    static RuntimeException toException(Response response) {
        int status = response.getStatus();

        if (status == 404) {
            return new NotFoundException("Order not found");
        }
        if (status == 409) {
            String errorMsg = response.readEntity(String.class);
            return new IllegalStateException(extractMessage(errorMsg));
        }
        return null; // Let other mappers handle it
    }

    private static String extractMessage(String json) {
        // Parse {"error": "message"} response
        if (json != null && json.contains("\"error\"")) {
            return json.replaceAll(".*\"error\"\\s*:\\s*\"([^\"]+)\".*", "$1");
        }
        return json;
    }
}
```

**Benefits:**
- Clean, declarative syntax
- Defined inline with API interface
- No separate @Provider classes
- Can access Response body and Method parameter

### 2. ResponseExceptionMapper (Global)

Apply same error handling across ALL REST clients:

```java
@Provider  // Available to ALL REST clients
public class GlobalClientExceptionMapper implements ResponseExceptionMapper<RuntimeException> {

    @Override
    public RuntimeException toThrowable(Response response) {
        int status = response.getStatus();
        String errorMsg = response.readEntity(String.class);

        if (status == 404) {
            return new NotFoundException(extractMessage(errorMsg));
        }
        if (status == 409) {
            return new IllegalStateException(extractMessage(errorMsg));
        }
        return null;
    }

    @Override
    public int getPriority() {
        return 100; // Lower values execute first
    }
}
```

### 3. Blocking Operations in Exception Mappers

**CRITICAL for Reactive Clients:** Reading Response entity on event loop throws `BlockingNotAllowedException`

**Solution:**
```java
@Provider
@Blocking  // Execute on worker thread, not event loop
public class MyResponseExceptionMapper implements ResponseExceptionMapper<RuntimeException> {
    @Override
    public RuntimeException toThrowable(Response response) {
        response.readEntity(String.class); // Now allowed
        return new RuntimeException("Error: " + response.getStatus());
    }
}
```

### 4. Reactive Client Exception Wrapping

**Known Issue:** Quarkus reactive REST client wraps `WebApplicationException` in `ClientWebApplicationException` with original as cause

**Test Pattern:**
```java
@Test
void testDeleteOrder_StillReferenced_Returns409() {
    try {
        orderClient.deleteOrder(orderId)
            .await().atMost(Duration.ofSeconds(5));  // bounded: the test thread, never an event loop
        fail("Should have thrown exception");
    } catch (Exception e) {
        // Check BOTH direct exception AND cause
        assertTrue(
            e instanceof IllegalStateException ||
            e.getCause() instanceof IllegalStateException,
            "Expected IllegalStateException but got: " + e
        );
        assertTrue(e.getMessage().contains("still referenced"));
    }
}
```

### 5. Testing Strategy - Typed Client vs REST-assured

**Hybrid Approach (Recommended):**
- **Success tests:** Use typed client for clean, type-safe assertions
- **Error tests:** Use REST-assured for simpler HTTP status validation
- **SSE tests (TYPED DTO):** Use typed client when server returns `Multi<DtoClass>` ✅
- **SSE tests (RAW STRING):** Use REST-assured only for low-level SSE protocol testing

```java
// Success test - Typed client
@Test
void testGetOrder_Success() {
    OrderDto result = orderClient.getOrderById(orderId)
        .await().atMost(Duration.ofSeconds(5));
    assertNotNull(result);
    assertEquals(orderId, result.id());
}

// Error test - REST-assured
@Test
void testDeleteOrder_StillReferenced_Returns409() {
    given()
        .contentType(ContentType.JSON)
    .when()
        .delete(BASE_PATH + "/" + orderId)
    .then()
        .statusCode(409)
        .body("error", containsString("still referenced"));
}
```

### 6. Typed REST Client SSE Streaming Pattern ⭐ CRITICAL

**Rule:** When server endpoint returns `Multi<DtoClass>`, the typed client MUST match the signature exactly.

**Server Endpoint:**
```java
@GET
@Path("/{streamId}/events")
@Produces(MediaType.SERVER_SENT_EVENTS)
@RestStreamElementType(MediaType.APPLICATION_JSON)
public Multi<EventDto> streamEvents(
    @PathParam("streamId") String streamId,
    @HeaderParam("Last-Event-ID") String lastEventId) {

    return streamService.streamEvents(streamId, lastEventId);
}
```

**Typed REST Client (MUST match):**
```java
@Path("/streams")
@RegisterRestClient
public interface StreamApi {

    @GET
    @Path("/{streamId}/events")
    @Produces(MediaType.SERVER_SENT_EVENTS)
    @RestStreamElementType(MediaType.APPLICATION_JSON)  // CRITICAL!
    Multi<EventDto> streamEvents(@PathParam("streamId") String streamId);
}
```

**Integration Test Pattern** (a finite stream; the test subscribes, never blocks on a `Uni`):
```java
@Test
void testStreamEvents_StreamsTypedEvents() {
    publishTestEvents(streamId, 3);

    AssertSubscriber<EventDto> subscriber = streamClient.streamEvents(streamId)
        .subscribe().withSubscriber(AssertSubscriber.create(Long.MAX_VALUE));

    List<EventDto> events = subscriber.awaitCompletion(Duration.ofSeconds(3)).getItems();
    assertEquals(3, events.size());
    events.forEach(event -> assertEquals(streamId, event.streamId()));
}
```

**Key Points:**
1. **@RestStreamElementType(APPLICATION_JSON)** - CRITICAL annotation for JSON deserialization
2. **Server/Client signature match** - Both must return `Multi<DtoClass>`
3. **Automatic JSON handling** - Quarkus handles SSE protocol + JSON serialization
4. **DO NOT use REST-assured** - When server returns typed DTOs, use typed client
5. **Panache field access** - Panache entities expose public fields (`.id`, not `.getId()`)
6. **Panache findById() typing** - the static `findById` returns the base type: cast, or use `Entity.<Entity>findById(id)`

**Common Mistakes:**
```java
// ❌ WRONG - Client returns Multi<String> when server returns Multi<DtoClass>
Multi<String> streamEvents(@PathParam("streamId") String streamId);

// ❌ WRONG - Missing @RestStreamElementType annotation
@Produces(MediaType.SERVER_SENT_EVENTS)
Multi<EventDto> streamEvents(...);  // Will fail to deserialize!

// ❌ WRONG - Using REST-assured for typed DTO streams
Response response = given()
    .accept(MediaType.SERVER_SENT_EVENTS)
.when()
    .get("/streams/" + streamId + "/events")
.then()
    .statusCode(200)
    .extract().response();
String body = response.getBody().asString();  // Manual JSON parsing - anti-pattern!

// ✅ CORRECT - Use typed client directly
List<EventDto> events = streamClient.streamEvents(streamId)
    .subscribe().withSubscriber(AssertSubscriber.create(Long.MAX_VALUE))
    .awaitCompletion(Duration.ofSeconds(3))
    .getItems();
```

### 7. E2E SSE Testing with Standalone Vert.x WebClient

**Context:** E2E tests (`@QuarkusIntegrationTest`) run against Docker containers where CDI context is unavailable. Typed REST clients cannot be used.

**Solution:** Use a small standalone Vert.x `WebClient` helper (the project's own SSE test client; `SseTestClient` here) — it creates its own Vert.x instance. An illustrative signature:

```java
// SseTestClient.java - standalone, no CDI
public class SseTestClient implements AutoCloseable {
    public static SseTestClient create(String host, int port);
    public List<String> collectEvents(String path, Duration timeout);  // SSE "data:" lines
    public HttpResponse<Buffer> sendGet(String path, Duration timeout); // Raw response
}
```

**Why Vert.x WebClient works for E2E SSE:**
- Finite SSE streams (list endpoints) drain and complete → `.send()` resolves
- Creates standalone Vert.x instance (no Quarkus CDI required)
- Supports timeout-based collection for streams that may not complete

**Decision Matrix — SSE Testing Tool Selection:**

| Context | CDI Available | Tool | Why |
|---------|--------------|------|-----|
| Integration test (`@QuarkusTest`) | Yes | Typed REST client | Type-safe, auto-deserializes DTOs |
| E2E test (`@QuarkusIntegrationTest`) | No | The SSE helper (Vert.x `WebClient`) | Standalone, SSE protocol verification |
| E2E basic check | No | REST-assured | Status codes, content-type only |

State an E2E test needs is seeded through the app's public API, never by a test-only `@Startup` bean (it does not run
in the packaged app): see `testing-practices.md`, "Seeding State for `@QuarkusIntegrationTest`".

## RediSearch Module Best Practices

When the project uses Redis with the RediSearch module.

### Indexing is Synchronous
- RediSearch indexing is **synchronous** for new writes and modifications
- No delays or waits needed after HSET operations
- Avoid unnecessary `Thread.sleep()` waits

### TAG-Field Queries
TAG-field queries match the stored tag value exactly, in curly braces (`@status:{<value>}`).

### FT.DROPINDEX DD Option
**Always use DD=true** to delete underlying hash documents:

```java
// ✅ CORRECT
ftDropIndex(indexName, true)  // Deletes index AND documents

// ❌ WRONG - Documents persist and pollute tests
ftDropIndex(indexName, false)
```

**Test Isolation:** Without DD option, hash documents persist after index drop and get re-indexed when new indexes are created

### Background Re-indexing
Only bulk re-indexing of **existing** documents is asynchronous, not new writes

### Verify Documentation
Always check official Redis documentation instead of assuming timing behavior

## RediSearch Commands
```bash
# List all indexes
redis-cli FT._LIST

# Get index info
redis-cli FT.INFO <index-name>

# Search index
redis-cli FT.SEARCH <index-name> "@field:{value}"

# Search with pagination
redis-cli FT.SEARCH <index-name> "*" LIMIT 0 10

# Drop index (with hash documents)
redis-cli FT.DROPINDEX <index-name> DD
```

## Quarkus-Specific Commands

### Health Check Endpoints
```bash
# Comprehensive health check
curl http://localhost:8080/q/health | jq

# Liveness probe
curl http://localhost:8080/q/health/live | jq

# Readiness probe
curl http://localhost:8080/q/health/ready | jq

# Startup probe
curl http://localhost:8080/q/health/started | jq
```

**Expected Healthy Response** (one check per configured datasource, each `UP`):
```json
{
  "status": "UP",
  "checks": [
    {"name": "<datasource> connection health check", "status": "UP"}
  ]
}
```

### Metrics & Observability
```bash
# Prometheus metrics (all)
curl http://localhost:8080/q/metrics

# Application metrics only
curl http://localhost:8080/q/metrics/application

# JVM/base metrics
curl http://localhost:8080/q/metrics/base
```

### OpenAPI & Swagger
```bash
# OpenAPI specification (JSON)
curl http://localhost:8080/q/openapi

# OpenAPI specification (YAML)
curl http://localhost:8080/q/openapi?format=yaml

# Swagger UI (browser)
open http://localhost:8080/q/swagger-ui
```

### Build with Container Image
```bash
# Build with Quarkus container image extension
./mvnw clean package -Dquarkus.container-image.build=true

# Build native with container
./mvnw clean package -Dnative -Dquarkus.container-image.build=true
```

## Apicurio/Confluent Schema Registry (Quarkus)

When the project uses a schema registry; `<registry-port>` is the port the project's registry listens on.

### Schema Registry Operations
```bash
# List schema subjects
curl http://localhost:<registry-port>/apis/ccompat/v7/subjects

# Get schema versions for subject
curl http://localhost:<registry-port>/apis/ccompat/v7/subjects/<subject>/versions

# Get specific schema version
curl http://localhost:<registry-port>/apis/ccompat/v7/subjects/<subject>/versions/<version>

# Get latest schema
curl http://localhost:<registry-port>/apis/ccompat/v7/subjects/<subject>/versions/latest

# Delete schema version
curl -X DELETE http://localhost:<registry-port>/apis/ccompat/v7/subjects/<subject>/versions/<version>
```

## Maven Failsafe Plugin (E2E Tests)

### Plugin-Level vs Execution-Level Configuration (CRITICAL)

**Problem:** `<configuration>` nested inside `<execution>` only applies during lifecycle runs (the `verify` phase). Direct invocation of the `failsafe:integration-test` goal ignores execution-scoped config.

**Fix:** Place shared configuration (`<includes>`, `<argLine>`, `<systemPropertyVariables>`) at the **plugin level**, not inside `<execution>`.

```xml
<!-- ✅ CORRECT - Plugin-level config applies to ALL invocations -->
<plugin>
    <artifactId>maven-failsafe-plugin</artifactId>
    <configuration>
        <includes>
            <include>**/*E2EIT.java</include>  <!-- the project's E2E suffix -->
        </includes>
    </configuration>
    <executions>
        <execution>
            <goals>
                <goal>integration-test</goal>
                <goal>verify</goal>
            </goals>
        </execution>
    </executions>
</plugin>

<!-- ❌ WRONG - Execution-scoped config ignored by direct invocation -->
<plugin>
    <artifactId>maven-failsafe-plugin</artifactId>
    <executions>
        <execution>
            <goals>...</goals>
            <configuration>
                <includes>...</includes>  <!-- Only applies via mvn verify -->
            </configuration>
        </execution>
    </executions>
</plugin>
```

### Two Goals Required: integration-test + verify

Both goals are needed for a complete run:
- **`failsafe:integration-test`** — actually runs the tests
- **`failsafe:verify`** — reads reports and fails the build on test failures

Without `verify`, test failures are silently swallowed (written to report but build succeeds).
Without `integration-test`, `verify` has nothing to check.

The client's `e2e --failsafe-only` runs just these two goals, under the project's declared `e2e`
profile (`-Pe2e`; the client refuses `e2e` without one), against a native package already
built: build it first (`./mvnw package -DskipTests -Dnative -Dquarkus.container-image.build=true`,
as below), or run the one-step `e2e --native`, a `clean verify -Dnative` that builds it and then
runs failsafe.

```bash
# Correct E2E-only command (no lifecycle overhead), once the native package is built
python3 ~/.crucible/clients/mvn-crucible.py e2e --failsafe-only --native --system-prop quarkus.container-image.build=false --agent <agent-id>
```

### NEVER Run clean Before E2E Tests

Running `./mvnw clean compile` wipes `target/` including `quarkus-artifact.properties` — the metadata file that E2E tests need to locate the native Docker image. If wiped, you must rebuild: `./mvnw package -DskipTests -Dnative -Dquarkus.container-image.build=true`

## Memory Triggers for Development

**BEFORE writing REST endpoint code:**
1. "Am I manually handling exceptions?" → Use a global @ServerExceptionMapper
2. "Am I returning Response objects?" → Return DTOs/Void
3. "Have I read the tests first?" → Read tests before refactoring
4. "Have I checked existing patterns?" → Check the project's existing resources and exception mappers
5. "Using a MongoDB Panache Sort or native query?" → Use the stored field names (@BsonProperty)

**BEFORE creating REST client:**
1. "Need custom exceptions?" → Use @ClientExceptionMapper
2. "Need global error handling?" → Use ResponseExceptionMapper with @Provider
3. "Using reactive client (Uni/Multi)?" → Use @Blocking in mappers
4. "Testing error cases?" → Use REST-assured for simpler assertions
5. "Testing SSE endpoint?" → Use typed client if server returns Multi<DtoClass>, NOT REST-assured
6. "Server returns Multi<DtoClass>?" → Client MUST match signature with @RestStreamElementType
