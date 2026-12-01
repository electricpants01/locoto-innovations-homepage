---
title: "Retrofit in a Real App: DTOs, Typed Errors and Interceptors"
description: "The networking layer of a real Compose app, torn apart: why returning List<Post> from your API is a bug, how to map HTTP and IO failures into one sealed type, and the Gson-to-kotlinx.serialization swap that makes it all testable."
date: 2026-12-03
author: "Christian Torrico"
image: "https://images.unsplash.com/photo-1544197150-b99a580bb7a8?auto=format&fit=crop&w=800&q=80"
tags: ["Android", "Retrofit", "Networking", "Kotlin", "Architecture"]
---

Retrofit is the one library almost every Android app has, and the one most apps use at about 30% of its capability. The bare version — an interface with `@GET` and a `suspend fun` — gets you a response body. It does not get you error handling, and the gap between those two things is where production crashes live.

This is Part 2 of the [Real Android series](/blog/08-hilt-in-a-real-app). Same app: a posts list with pagination and a detail screen, talking to `jsonplaceholder.typicode.com`. Part 1 fixed the wiring; this one fixes everything that happens on the wire.

---

## The service, as it exists

```kotlin
// ui/screen/PostService.kt
interface PostService {
    @GET("posts")
    suspend fun fetchPosts(
        @Query("_start") start: Int,
        @Query("_limit") limit: Int,
    ): List<PostRemote>

    @GET("posts/{id}")
    suspend fun fetPost(
        @Path("id") postId: Int,
    ): PostRemote
}
```

Three things wrong here, and only one is cosmetic.

**1. The typo.** `fetPost` instead of `fetchPost`. It compiles, it works, and it will be copy-pasted into five other services before anyone notices.

**2. The return type hides the HTTP status.** `suspend fun ... : List<PostRemote>` tells Retrofit: *if the call fails, throw*. So a 404, a 500, a timeout and a JSON parse error all arrive as different exception types thrown from a suspend function — and every caller has to remember that.

**3. There is no error contract at all.** Look at how the repository consumes it:

```kotlin
// PostListRepositoryImpl
override suspend fun fetchPosts(): Result<List<PostDto>> = withContext(Dispatchers.IO) {
    try {
        Result.success(postService.fetchPosts(start = 1, limit = 10).map { it.toPostDto() })
    } catch (ex: Exception) {
        Result.failure(ex)
    }
}
```

`Result.failure(ex)` is where error *information* dies. The UI can't tell no-connection (retry quietly) from a 401 (log out) from a 500 (page-level error) — it just knows "failed". That `catch (ex: Exception)` has a second problem we get to in [Part 5](/blog/12-coroutines-flow-in-a-real-app): it also swallows `CancellationException`.

---

## Improve #1 — ask Retrofit for the whole response

The smallest fix is to take `Response<T>` instead of `T`:

```kotlin
@GET("posts/{id}")
suspend fun fetchPost(@Path("id") postId: Int): Response<PostRemote>
```

Nothing throws for an HTTP error now — you get `isSuccessful`, `code()`, `errorBody()` and `headers()`. Only `IOException` remains for transport failures.

But `Response<T>` leaking into repositories and then into ViewModels is its own smell: your domain layer starts importing `retrofit2.Response` and branching on status codes. Retrofit is an implementation detail. So I convert at the boundary and expose one type to the rest of the app.

---

## Improve #2 — one sealed result type for every failure

```kotlin
// core/network/ApiResult.kt
sealed interface ApiResult<out T> {
    data class Success<T>(val data: T) : ApiResult<T>
    data class HttpError(val code: Int, val body: String?) : ApiResult<Nothing>
    data class NetworkError(val cause: IOException) : ApiResult<Nothing>
    data class SerializationError(val cause: Throwable) : ApiResult<Nothing>
}
```

Four cases, and each maps to a different product decision:

| Case | Typical cause | What the UI does |
|---|---|---|
| `Success` | 2xx | Render |
| `HttpError(401)` | Expired token | Log out, clear cache |
| `HttpError(404)` | Deleted resource | "Not found", hide retry |
| `HttpError(500+)` | Server bug | Error + retry |
| `NetworkError` | Airplane mode, DNS, timeout | Offline banner, quiet retry |
| `SerializationError` | Contract drift | Telemetry — this one is *always* a bug |

The mapping lives in one place:

```kotlin
// core/network/ApiCall.kt
suspend fun <T : Any> apiCall(block: suspend () -> T): ApiResult<T> =
    try {
        ApiResult.Success(block())
    } catch (e: CancellationException) {
        throw e                                   // never swallow cancellation
    } catch (e: HttpException) {
        ApiResult.HttpError(e.code(), e.response()?.errorBody()?.string())
    } catch (e: IOException) {
        ApiResult.NetworkError(e)
    } catch (e: SerializationException) {
        ApiResult.SerializationError(e)
    }
```

Two details that matter more than they look:

**`CancellationException` is rethrown first.** `HttpException` and `SerializationException` aren't `IOException`, but a naive `catch (e: Exception)` would still eat cancellation. The ordering is deliberate.

**`errorBody()?.string()` reads a stream.** You can call it exactly once — log it before passing it along and the next reader gets an empty string. Read it once, keep the `String`, log that.

The repository becomes boring, which is the goal:

```kotlin
class PostDetailRepositoryImpl @Inject constructor(
    private val postService: PostService,
) : PostDetailRepository {

    override suspend fun fetchPost(postId: Int): ApiResult<PostDto> =
        apiCall { postService.fetchPost(postId) }.map { it.toPostDto() }
}
```

With a tiny `map` so callers never touch the wire model:

```kotlin
inline fun <T, R> ApiResult<T>.map(transform: (T) -> R): ApiResult<R> = when (this) {
    is ApiResult.Success -> ApiResult.Success(transform(data))
    is ApiResult.HttpError -> this
    is ApiResult.NetworkError -> this
    is ApiResult.SerializationError -> this
}
```

Notice what disappeared: `withContext(Dispatchers.IO)`. Retrofit's `suspend` functions already run on OkHttp's dispatcher and resume on the caller's — wrapping them is a no-op that makes the code look busy. More on that in Part 5.

---

## Improve #3 — three models, not one

The project already does the right thing here, and it's worth naming before we touch the serializer:

```kotlin
// model/PostRemote.kt — the wire model: exactly what the API sends
data class PostRemote(
    val id: Int,
    val userId: Int,
    val title: String,
    val body: String,
)

fun PostRemote.toPostDto(): PostDto = PostDto(id = id, title = title, body = body)
```

`userId` exists on the wire and is meaningless to the list screen, so it stops at the mapping. That's the cheapest insurance you can buy: when the backend renames a field or adds `updatedAt`, the blast radius is one function instead of every screen that touched the DTO.

| Model | Lives in | Answers |
|---|---|---|
| `PostRemote` | `model/` | What the API sends (nullable fields, `userId`, odd casing) |
| `PostDto` | `model/` | What the app agrees on internally |
| UI state | ViewModel | What this screen needs right now (`isLoading`, `error`) |

The one thing I'd change in `PostDto` is the sentinel:

```kotlin
data class PostDto(val id: Int, val title: String, val body: String) {
    companion object {
        val EMPTY = PostDto(id = -1, title = "", body = "")
    }
}
```

`id = -1` is a value that means "no post", and sooner or later some code treats it as a real id. Represent absence with absence — `post: PostDto?` — and let the compiler make you handle it. We fix that properly in [Part 4](/blog/11-mvvm-in-a-real-app).

---

## Improve #4 — pick one serializer (the project picked two)

The catalog lists `converter-gson`, and the build also applies `org.jetbrains.kotlin.plugin.serialization`. So the app carries both a reflection-based JSON parser and a codegen one, while `@Serializable` appears nowhere. Two libraries, one job.

kotlinx.serialization wins here for three reasons: it's compile-time (no reflection, R8-friendly, faster cold start), it's multiplatform if you ever need that, and it fails loudly on unknown keys by default — exactly what you want to learn about *before* production.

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

`ignoreUnknownKeys` and `@SerialName` prevent the most production incidents of any two settings in this post. Without the first, adding a field to a response is a breaking change for every shipped client — a decision your backend team should never have to make.

Then delete `converter-gson` from the catalog. A dependency you don't use is still paid for in build time, method count and CVE scans.

---

## Improve #5 — interceptors do the boring work

The project's logging interceptor is already right, and this is the version I copy everywhere:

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

`Level.BODY` in release is a data leak: it prints request and response bodies — tokens, PII — into logcat, where any process with log access can read them. Gating on `BuildConfig.DEBUG` is the minimum.

The two I add to every client:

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

```kotlin
class RetryInterceptor @Inject constructor() : Interceptor {
    override fun intercept(chain: Interceptor.Chain): Response {
        val request = chain.request()
        var response = chain.proceed(request)
        var attempt = 0
        while (!response.isSuccessful && response.code in RETRYABLE && attempt < MAX_RETRIES) {
            response.close()                      // must close before retrying
            Thread.sleep(500L * (1 shl attempt))  // fine on OkHttp's background thread
            attempt++
            response = chain.proceed(request)
        }
        return response
    }

    private companion object {
        val RETRYABLE = setOf(408, 429, 500, 502, 503, 504)
        const val MAX_RETRIES = 2
    }
}
```

Three rules about interceptors it took me a while to internalise:

**Application interceptors, not network ones, unless you have a reason.** Network interceptors run per-hop: they don't see redirects or cached responses. Right for transport-level logging, wrong for auth headers.

**`response.close()` before retrying.** Skip it and OkHttp's connection pool leaks — which presents as "the app randomly stops making requests after ten minutes".

**Never retry non-idempotent calls.** Retrying a `POST` that already created a resource is a duplicate. Gate the interceptor on `GET`/`HEAD` or you'll ship a double-charge bug.

---

## Improve #6 — the pagination contract belongs in the interface

Offset-based pagination, which is what `jsonplaceholder` supports. Fine for a list, dangerous for a feed: insert a new post at the top and every offset shifts, so page 3 shows items you already saw. Real APIs hand you a cursor (`created_before=<id>`) for exactly this reason — take it when it's offered.

What the interface can do better right now:

```kotlin
interface PostService {

    @GET("posts")
    suspend fun fetchPosts(
        @Query("_start") start: Int = 0,
        @Query("_limit") limit: Int = 20,
    ): Response<List<PostRemote>>          // status-aware, defaults documented

    @GET("posts/{id}")
    suspend fun fetchPost(@Path("id") postId: Int): Response<PostRemote>

    // optional query params: Retrofit OMITS the parameter when the value is null
    @GET("posts")
    suspend fun searchPosts(@Query("q") query: String?): Response<List<PostRemote>>

    // endpoints that must not send auth
    @Headers("${AuthInterceptor.NO_AUTH}: true")
    @POST("auth/refresh")
    suspend fun refreshToken(@Body body: RefreshRequest): Response<TokenResponse>
}
```

Two subtleties worth knowing: a `null` `@Query` value is omitted from the URL entirely — that's how you build optional filters without string concatenation — and `@Headers` accepts constants, which makes the `NO_AUTH` marker type-safe instead of a magic string duplicated in two files.

---

## Improve #7 — test the wire, not the plumbing

The whole point of moving error mapping into `apiCall` is that the network layer becomes testable without an emulator. `MockWebServer` is a few lines of setup:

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

Those two tests cover what actually breaks: status mapping and query serialization. Neither needs Hilt, Compose or a database.

---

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

Next: [Part 3 — Paging 3 in a Real App](/blog/10-paging-3-in-a-real-app), where that offset turns into `PagingSource` keys and the off-by-one bugs start.
