---
title: "Retrofit in a Real App: DTOs, Typed Errors and Interceptors"
description: "Learn the networking layer of a real Compose app: why an API interface should return Response<T>, how to turn HTTP and IO failures into one sealed result type, wire vs domain models, picking a single serializer, and the interceptors worth writing."
date: 2026-12-03
author: "Christian Torrico"
image: "https://images.unsplash.com/photo-1544197150-b99a580bb7a8?auto=format&fit=crop&w=800&q=80"
tags: ["Android", "Retrofit", "Networking", "Kotlin", "Architecture"]
---

Retrofit is the one library almost every Android app has, and the one most apps use at about 30% of its capability. The bare version — an interface with `@GET` and a `suspend fun` — gets you a response body. It does not get you error handling, and the gap between those two things is where production crashes live.

Part 2 of the [Real Android series](/blog/08-hilt-in-a-real-app). Same app: a posts list with pagination and a detail screen, talking to `jsonplaceholder.typicode.com`. Part 1 wired the dependency graph; this one is everything that happens on the wire.

## What you'll learn

- Why `suspend fun … : List<Post>` is a contract that hides HTTP status codes
- How to funnel **every** network failure into one `sealed` type the UI can branch on
- The **three models** every API needs (wire, domain, UI) and what each one is allowed to change
- How to pick **one** JSON serializer, and the two settings that prevent the most incidents
- Which **interceptors** are worth writing — logging, auth, retry — and the rules around each
- How to express a pagination contract inside the interface instead of at every call site
- How to test the wire with **MockWebServer**, no emulator involved

---

## A first Retrofit service

This is the shape you get from the Retrofit docs, and it's a good starting point — three declarations and you're fetching data:

```kotlin
interface PostService {
    @GET("posts")
    suspend fun fetchPosts(
        @Query("_start") start: Int,
        @Query("_limit") limit: Int,
    ): List<PostRemote>

    @GET("posts/{id}")
    suspend fun fetchPost(@Path("id") postId: Int): PostRemote
}
```

Retrofit builds the implementation at runtime, `@Query` appends `_start`/`_limit` to the URL, `@Path` substitutes the segment, and `suspend` resumes on your caller's dispatcher. For a first screen that's genuinely all you need.

What this contract leaves out is the *other half* of an HTTP call: the status code. `suspend fun … : List<PostRemote>` says "give me the body or throw", so a 404, a 500, a timeout and a malformed JSON body all arrive as different exception types from a suspend function — and the caller has to remember three things at every call site:

```kotlin
try {
    val posts = service.fetchPosts(0, 20)
    // what about 401? 500? offline?
} catch (e: Exception) {
    // one bucket for everything
}
```

That `catch` is where error *information* dies. The UI can't tell no-connection (retry quietly) from a 401 (log out) from a 500 (page-level error). The rest of this post is about getting that information back to the screen without leaking Retrofit into your domain layer.

---

## Return the whole response

The smallest step is to take `Response<T>` instead of `T`:

```kotlin
@GET("posts/{id}")
suspend fun fetchPost(@Path("id") postId: Int): Response<PostRemote>
```

Nothing throws for an HTTP error now. You get `isSuccessful`, `code()`, `errorBody()` and `headers()` — the full picture, including the headers you'll want later for rate limits and caching.

Two more details worth building into the interface at the same time:

```kotlin
interface PostService {

    @GET("posts")
    suspend fun fetchPosts(
        @Query("_start") start: Int = 0,
        @Query("_limit") limit: Int = 20,
    ): Response<List<PostRemote>>

    // optional query params: Retrofit OMITS the parameter when the value is null
    @GET("posts")
    suspend fun searchPosts(@Query("q") query: String?): Response<List<PostRemote>>

    // endpoints that must not send auth
    @Headers("${AuthInterceptor.NO_AUTH}: true")
    @POST("auth/refresh")
    suspend fun refreshToken(@Body body: RefreshRequest): Response<TokenResponse>
}
```

A `null` `@Query` value is omitted from the URL entirely — that's how you build optional filters without string concatenation. And `@Headers` accepts constants, which is what makes the `NO_AUTH` marker in `AuthInterceptor` type-safe instead of a magic string duplicated in two files.

`Response<T>` is still a Retrofit type, though. The moment repositories return it, your domain layer imports `retrofit2.Response` and branches on status codes — the implementation detail has become the API. So convert at the boundary.

---

## One result type for every failure

Four cases cover every network outcome, and each maps to a different product decision:

```kotlin
// core/network/ApiResult.kt
sealed interface ApiResult<out T> {
    data class Success<T>(val data: T) : ApiResult<T>
    data class HttpError(val code: Int, val body: String?) : ApiResult<Nothing>
    data class NetworkError(val cause: IOException) : ApiResult<Nothing>
    data class SerializationError(val cause: Throwable) : ApiResult<Nothing>
}
```

| Case | Typical cause | What the UI does |
|---|---|---|
| `Success` | 2xx | Render |
| `HttpError(401)` | Expired token | Log out, clear cache |
| `HttpError(404)` | Deleted resource | "Not found", hide retry |
| `HttpError(500+)` | Server bug | Error + retry |
| `NetworkError` | Airplane mode, DNS, timeout | Offline banner, quiet retry |
| `SerializationError` | Contract drift | Telemetry — this one is *always* a bug |

The mapping lives in exactly one function:

```kotlin
// core/network/ApiCall.kt
suspend fun <T : Any> apiCall(block: suspend () -> T): ApiResult<T> =
    try {
        ApiResult.Success(block())
    } catch (e: CancellationException) {
        throw e                                   // not an error — a signal
    } catch (e: HttpException) {
        ApiResult.HttpError(e.code(), e.response()?.errorBody()?.string())
    } catch (e: IOException) {
        ApiResult.NetworkError(e)
    } catch (e: SerializationException) {
        ApiResult.SerializationError(e)
    }
```

Two details matter more than they look:

**`CancellationException` is rethrown first.** `HttpException` and `SerializationException` aren't `IOException`, but a naive `catch (e: Exception)` would still swallow cancellation. The ordering is deliberate — [Part 5](/blog/12-coroutines-flow-in-a-real-app) is entirely about what that one `catch` costs you.

**`errorBody()?.string()` reads a stream.** You can call it exactly once. Log it before passing it along and the next reader gets an empty string. Read it once, keep the `String`, log that.

With that in place, a repository becomes boring — which is the goal:

```kotlin
class PostDetailRepositoryImpl @Inject constructor(
    private val postService: PostService,
) : PostDetailRepository {

    override suspend fun fetchPost(postId: Int): ApiResult<PostDto> =
        apiCall { postService.fetchPost(postId) }.map { it.toPostDto() }
}
```

```kotlin
inline fun <T, R> ApiResult<T>.map(transform: (T) -> R): ApiResult<R> = when (this) {
    is ApiResult.Success -> ApiResult.Success(transform(data))
    is ApiResult.HttpError -> this
    is ApiResult.NetworkError -> this
    is ApiResult.SerializationError -> this
}
```

`map` is what keeps `retrofit2.Response` from ever leaving the data layer: callers transform the payload, never the envelope.

---

## Three models: wire, domain, UI

The API and the app don't have to agree on a shape, and they shouldn't. Three types do three jobs:

```kotlin
// model/PostRemote.kt — the wire model: exactly what the API sends
data class PostRemote(
    val id: Int,
    val userId: Int,
    val title: String,
    val body: String,
)

// model/PostDto.kt — what the app agrees on internally
data class PostDto(val id: Int, val title: String, val body: String)

fun PostRemote.toPostDto(): PostDto = PostDto(id = id, title = title, body = body)
```

| Model | Lives in | Answers |
|---|---|---|
| `PostRemote` | `model/` | What the API sends — nullable fields, `userId`, odd casing |
| `PostDto` | `model/` | What the app agrees on internally |
| UI state | ViewModel | What this screen needs right now (`isLoading`, `error`) |

`userId` exists on the wire and is meaningless to the list screen, so it stops at the mapping. That's the cheapest insurance you can buy: when the backend renames a field or adds `updatedAt`, the blast radius is one function instead of every screen that touched the DTO.

One modelling habit to avoid while you're here: **don't represent absence with a fake value.**

```kotlin
// ✗ id = -1 means "no post" only in the author's head
val EMPTY = PostDto(id = -1, title = "", body = "")

// ✓ absence is absence, and the compiler makes you handle it
val post: PostDto?
```

Part 4 turns that into a sealed state machine, where `Success(post)` can only exist with a real post.

---

## One serializer

Retrofit needs a converter to turn bytes into objects, and the project has two plumbing options available: the reflection-based `converter-gson` and the compiler-plugin-based `kotlinx-serialization`. Choosing **one** is the whole point — running both means two JSON libraries in the APK doing the same job.

I pick kotlinx.serialization for three reasons: it's compile-time (no reflection, R8-friendly, faster cold start), it's multiplatform if you ever need that, and it fails loudly on unknown keys by default — which is what you want to learn about *before* production.

```kotlin
// di/NetworkModule.kt
@Provides
@Singleton
fun provideJson(): Json = Json {
    ignoreUnknownKeys = true     // new server fields don't crash old clients
    coerceInputValues = true     // null for a non-null field with a default → use the default
    explicitNulls = false
}

@Provides
@Singleton
fun provideRetrofit(okHttpClient: OkHttpClient, json: Json): Retrofit =
    Retrofit.Builder()
        .baseUrl(BuildConfig.BASE_URL)
        .client(okHttpClient)
        .addConverterFactory(json.asConverterFactory("application/json".toMediaType()))
        .build()
```

```kotlin
// model/PostRemote.kt
@Serializable
data class PostRemote(
    val id: Int,
    val userId: Int,
    val title: String,
    val body: String,
    @SerialName("created_at") val createdAt: String? = null,  // tolerate a new field
)
```

`ignoreUnknownKeys` and `@SerialName` prevent more production incidents than any other two settings in this post. Without the first, **adding a field to a response is a breaking change for every shipped client** — a decision your backend team should never be forced to make. With it, the server can evolve and old apps keep working.

Remember to remove whichever converter you're not using from your version catalog. A dependency you don't use is still paid for in build time, method count and CVE scans.

---

## Interceptors: logging, auth, retry

Interceptors are where cross-cutting HTTP concerns live, so no repository has to think about them. Start with logging, gated on the build type:

```kotlin
@Provides
@Singleton
fun provideLoggingInterceptor(): HttpLoggingInterceptor =
    HttpLoggingInterceptor().apply {
        level = if (BuildConfig.DEBUG) {
            HttpLoggingInterceptor.Level.BODY
        } else {
            HttpLoggingInterceptor.Level.NONE
        }
    }
```

`Level.BODY` in release is a data leak: it prints request and response bodies — tokens, PII — into logcat, where any process with log access can read them. Gating on `BuildConfig.DEBUG` is the minimum, not paranoia. (`Level.BASIC` still logs URLs, so it isn't a safe release setting either.)

Auth, written so public endpoints can opt out with the `NO_AUTH` marker declared in the service interface:

```kotlin
class AuthInterceptor @Inject constructor(
    private val tokenProvider: TokenProvider,
) : Interceptor {
    override fun intercept(chain: Interceptor.Chain): Response {
        val request = chain.request()
        // public endpoints (login, refresh) must skip the header
        if (request.header(NO_AUTH) != null) {
            return chain.proceed(request.newBuilder().removeHeader(NO_AUTH).build())
        }
        val token = tokenProvider.accessToken() ?: return chain.proceed(request)
        return chain.proceed(
            request.newBuilder()
                .header("Authorization", "Bearer $token")
                .build()
        )
    }

    companion object { const val NO_AUTH = "No-Authorization" }
}
```

Retry, with the two rules that make it safe:

```kotlin
class RetryInterceptor @Inject constructor() : Interceptor {
    override fun intercept(chain: Interceptor.Chain): Response {
        val request = chain.request()
        if (request.method !in RETRYABLE_METHODS) return chain.proceed(request)

        var response = chain.proceed(request)
        var attempt = 0
        while (!response.isSuccessful && response.code in RETRYABLE_CODES && attempt < MAX_RETRIES) {
            response.close()                      // must close before retrying
            Thread.sleep(500L * (1 shl attempt))  // fine on OkHttp's background thread
            attempt++
            response = chain.proceed(request)
        }
        return response
    }

    private companion object {
        val RETRYABLE_METHODS = setOf("GET", "HEAD")
        val RETRYABLE_CODES = setOf(408, 429, 500, 502, 503, 504)
        const val MAX_RETRIES = 2
    }
}
```

Three rules about interceptors it took me a while to internalise:

**Application interceptors, not network ones, unless you have a reason.** Network interceptors run per-hop: they don't see redirects or cached responses. Right for transport-level logging, wrong for auth headers.

**`response.close()` before retrying.** Skip it and OkHttp's connection pool leaks — which presents as "the app randomly stops making requests after ten minutes".

**Never retry non-idempotent calls.** Retrying a `POST` that already created a resource is a duplicate; that's why the guard above checks the method first. Ship without it and you'll eventually ship a double-charge bug.

---

## Pagination: offsets, cursors and last pages

`jsonplaceholder` supports offset pagination (`_start` / `_limit`), which is the simplest contract to start with — and the one with a known failure mode:

> Insert a new post at the top and every offset shifts by one. Page 3 now shows items you already saw on page 2.

For a feed, prefer a cursor: `created_before=<id>`, or an opaque `nextPageToken`. Same interface, different query shape:

```kotlin
@GET("posts")
suspend fun postsAfter(@Query("after") cursor: String?, @Query("limit") limit: Int): Response<PostPage>
```

```kotlin
@Serializable
data class PostPage(
    val items: List<PostRemote>,
    val nextCursor: String? = null,   // null = last page, no guessing
)
```

That `nextCursor` is the detail worth internalising now, because [Part 3](/blog/10-paging-3-in-a-real-app) turns it into a `PagingSource` key. With a cursor, "there are no more pages" is a fact the server tells you. With offsets, it's an inference — you either request one page too many or compare `items.size` against the page size you asked for.

---

## Test the wire with MockWebServer

Because the error mapping lives in `apiCall`, the network layer becomes testable without an emulator:

```kotlin
class PostServiceTest {

    private val server = MockWebServer()

    @Test
    fun `maps a 500 into HttpError`() = runTest {
        server.enqueue(MockResponse().setResponseCode(500).setBody("""{"error":"boom"}"""))
        val service = retrofitFor(server.url("/")).create<PostService>()

        val result = apiCall { service.fetchPost(1) }

        assertIs<ApiResult.HttpError>(result)
        assertEquals(500, result.code)
        assertEquals("""{"error":"boom"}""", result.body)
    }

    @Test
    fun `sends pagination as query params`() = runTest {
        server.enqueue(MockResponse().setBody("[]"))
        val service = retrofitFor(server.url("/")).create<PostService>()

        apiCall { service.fetchPosts(start = 20, limit = 10) }

        val request = server.takeRequest()
        assertEquals("/posts?_start=20&_limit=10", request.path)
        assertEquals("GET", request.method)
    }

    private fun retrofitFor(url: HttpUrl) = Retrofit.Builder()
        .baseUrl(url)
        .addConverterFactory(Json.asConverterFactory("application/json".toMediaType()))
        .build()
}
```

Those two tests cover what actually breaks: status mapping and query serialization. Neither needs Hilt, Compose or a database — and because they run on the JVM, they're the cheapest tests in the app.

---

## Try it

1. **Make one endpoint status-aware.** Change `fetchPost` to return `Response<PostRemote>` and write the `when` that turns 401, 404 and 500 into three different UI messages.
2. **Add the `ApiResult` boundary.** Wrap that call in `apiCall { }` and delete the `try/catch` from the repository — then re-run the MockWebServer test against a 500.
3. **Break the contract on purpose.** Add a field to the fake response JSON and confirm your client still parses it (`ignoreUnknownKeys`); then remove that setting and watch the test fail.
4. **Write a retry rule.** Restrict `RetryInterceptor` to `GET`/`HEAD`, then add a test that a 500 on a `POST` is *not* retried.

## The checklist I run on every Retrofit layer

1. Service functions return `Response<T>` — or only the repo sees them, via `apiCall { }`.
2. Every failure maps to a sealed `ApiResult` case; `CancellationException` is rethrown, never swallowed.
3. Wire model, internal model and UI state are three separate types. No `EMPTY` sentinel with a fake id.
4. **One** JSON library. With kotlinx.serialization: `ignoreUnknownKeys = true`, `@SerialName` for snake_case, defaults for fields that may appear later.
5. Base URL from `BuildConfig`; timeouts on connect, read, write **and** `callTimeout`.
6. Logging `BODY` in debug, `NONE` in release. `BASIC` still logs URLs, so don't ship it either.
7. Two clients means a qualifier, not a second unqualified binding.
8. Retries: idempotent-only, close the previous response, exponential backoff.
9. `errorBody()` is read exactly once.
10. At least one `MockWebServer` test per service: a 2xx, a 4xx and a 5xx.

Next: [Part 3 — Paging 3 in a Real App](/blog/10-paging-3-in-a-real-app), where `_start`/`_limit` becomes `PagingSource` keys and the arithmetic starts to matter.
