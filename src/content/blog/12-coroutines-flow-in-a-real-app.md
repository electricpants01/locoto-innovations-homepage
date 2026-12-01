---
title: "Coroutines & Flow in a Real App: Cancellation, Dispatchers and One-Shot Events"
description: "A catch (ex: Exception) under every repository looks harmless and breaks cancellation app-wide. Three coroutine bugs hiding in a real project, plus the Flow setup I use for search, retries and lifecycle-aware collection."
date: 2026-12-06
author: "Christian Torrico"
image: "https://images.unsplash.com/photo-1461749280684-dccba630e2f6?auto=format&fit=crop&w=800&q=80"
tags: ["Kotlin", "Coroutines", "Flow", "Android", "Concurrency"]
---

Coroutines are the rare feature that makes code *look* simpler while moving all the complexity into places you can't see. A `suspend fun` that "just works" is doing thread switching, cancellation propagation and exception routing on your behalf — and any one of those can be broken by a single line.

Part 5 of the [Real Android series](/blog/08-hilt-in-a-real-app). The coroutine code in this project is what you'd find in most production apps: `viewModelScope.launch`, `MutableStateFlow`, a `Channel`, a couple of `withContext` calls. It also has the same three bugs those apps have. For the fundamentals, [Kotlin Coroutines & Flow: Mastering Async Android](/blog/03-kotlin-coroutines-flows) is the primer; this is the audit.

---

## The coroutine code, as it exists

Repositories, both screens:

```kotlin
override suspend fun fetchPosts(): Result<List<PostDto>> = withContext(Dispatchers.IO) {
    try {
        Result.success(postService.fetchPosts(start = 1, limit = 10).map { it.toPostDto() })
    } catch (ex: Exception) {
        Result.failure(ex)
    }
}
```

The PagingSource does the same inside `load`. The ViewModel:

```kotlin
fun fetchPost(postId: Int) {
    viewModelScope.launch {
        _postDetailUiState.update { it.copy(isLoading = true) }
        val result = repository.fetchPost(postId).onSuccess { post -> ... }
    }
}

private val _postDetailSideEffect = Channel<PostDetailSideEffect>()
val postDetailSideEffect = _postDetailSideEffect.receiveAsFlow()
```

And the screen collects with `collectAsStateWithLifecycle()` — the one piece that's already correct.

Three things to look at: `withContext(Dispatchers.IO)`, `catch (ex: Exception)`, and `Channel<...>()`. Each is a decision, and all three are the wrong default.

---

## Bug #1 — `catch (Exception)` eats cancellation

This is the one that matters most, and it's invisible until it isn't.

```kotlin
try {
    Result.success(postService.fetchPosts(...))
} catch (ex: Exception) {     // ← also catches CancellationException
    Result.failure(ex)
}
```

`CancellationException` **is** an `Exception`. When the user leaves the screen, `viewModelScope` is cancelled and the coroutine is resumed with a `CancellationException` thrown at the suspension point — this `catch` swallows it, then hands back a `Result.failure`.

Consequences, in the order I've met them:

- The coroutine keeps running after the ViewModel is cleared. Not forever (the next suspension point rethrows) but long enough to write into a repository that's supposed to be dead.
- `withTimeout { }` stops working: the timeout fires, your `catch` eats it, and the caller sees an ordinary failure instead of `TimeoutCancellationException`.
- Structured concurrency breaks: a parent `coroutineScope { }` can't tell its child was cancelled, so it waits for work that will never finish.
- In Paging, `LoadResult.Error(CancellationException)` gets cached *as a page error* — the list shows a retry footer for a request the user cancelled by scrolling away.

One line fixes the first:

```kotlin
try {
    Result.success(postService.fetchPosts(...))
} catch (e: CancellationException) {
    throw e                                  // not an error — a signal
} catch (e: IOException) {
    Result.failure(e)
} catch (e: HttpException) {
    Result.failure(e)
}
```

Or, if you'd rather not enumerate types, `ensureActive()` at the top of the handler does the same job:

```kotlin
catch (e: Exception) {
    currentCoroutineContext().ensureActive()   // rethrows CancellationException if cancelled
    Result.failure(e)
}
```

I prefer `ensureActive()` in review because it's one line that reads "unless we're being cancelled, keep going", and it doesn't require knowing which exception types you expect.

> `runCatching { }` has the same problem: it catches `Throwable`, including `CancellationException`. Fine at the edge of a UI action; never around a `suspend` call you might need to cancel.

---

## Bug #2 — `withContext(Dispatchers.IO)` around suspend Retrofit calls

```kotlin
withContext(Dispatchers.IO) { postService.fetchPosts(...) }
```

Retrofit's `suspend` bridge hands the call to OkHttp's own thread pool and resumes your coroutine on the dispatcher that called it. There is no blocking work on your side. The `withContext` switches threads twice and achieves nothing.

That's not just cosmetic — it hides the fact that `fetchPosts` is **already main-safe**, which is the property you actually want from a repository. A `suspend` function that needs a `withContext` at every call site isn't main-safe; it's a blocking function wearing a suspend modifier.

Where the context switch *is* required:

| Work | Needs a dispatcher? |
|---|---|
| Retrofit `suspend` call | ❌ already async |
| Room `suspend` DAO / `Flow` query | ❌ Room handles it |
| `DataStore` | ❌ it's a `Flow` on the right context already |
| `File` / `InputStream` reads | ✅ `Dispatchers.IO` |
| `SharedPreferences.getString` | ✅ `Dispatchers.IO` |
| Parsing a large JSON payload | ✅ `Dispatchers.Default` |
| Sorting/filtering a big in-memory list | ✅ `Dispatchers.Default` |

The rule: **switch once, where the blocking happens**, not at every call site. If a repository method touches the disk, it does the `withContext` internally and the ViewModel stays on `Dispatchers.Main.immediate`:

```kotlin
class PostListRepositoryImpl @Inject constructor(
    private val service: PostService,
    private val dao: PostDao,
    private val ioDispatcher: CoroutineDispatcher,   // injected, so tests can substitute it
) : PostListRepository {

    override suspend fun refresh() {
        val remote = service.fetchPosts().map { it.toPostDto() }   // no withContext
        withContext(ioDispatcher) { dao.upsertAll(remote) }        // this one actually blocks
    }
}
```

Injecting the dispatcher (`@IoDispatcher CoroutineDispatcher`) is worth the qualifier from [Part 1](/blog/08-hilt-in-a-real-app): tests pass `UnconfinedTestDispatcher()` and stop needing `advanceUntilIdle()` in a dozen places.

---

## Bug #3 — a `Channel` that never gets consumed

```kotlin
private val _postDetailSideEffect = Channel<PostDetailSideEffect>()
val postDetailSideEffect = _postDetailSideEffect.receiveAsFlow()
```

Two problems, and only one is about the channel.

**It's never emitted to.** `PostDetailSideEffect` is an interface with no implementations and no `send` call anywhere. Dead scaffolding — we wired it properly in [Part 4](/blog/11-mvvm-in-a-real-app).

**The default capacity is `RENDEZVOUS`.** A rendezvous channel suspends `send()` until a collector takes the value. In a `Channel` used for UI effects that means: if the screen is between compositions (mid-transition, or in the background) when the effect is sent, the *sender* suspends until collection resumes. Your ViewModel's coroutine stalls — inside `viewModelScope` — waiting on a UI that may never come back.

The one-word fix is what I use everywhere:

```kotlin
private val _effects = Channel<PostDetailEffect>(Channel.BUFFERED)
val effects: Flow<PostDetailEffect> = _effects.receiveAsFlow()
```

`BUFFERED` gives it a 64-element buffer, so `send()` never blocks for the common case, and `receiveAsFlow()` still guarantees exactly-one-consumer delivery. If you outgrow 64 effects you have a different problem.

For completeness, the three-way choice:

| Type | Replays | Holds while no collector | Use for |
|---|---|---|---|
| `Channel(BUFFERED)` + `receiveAsFlow()` | No | Yes | snackbars, navigation — **the default** |
| `MutableSharedFlow(replay = 0)` | No | **No** — dropped | telemetry, analytics |
| `StateFlow` | Last value | Yes | anything the UI renders |

That third row is the reason people reach for `StateFlow` for events and then fight double-navigation: a `StateFlow` replays. Every rotation re-fires the last event.

---

## Bug #4 — `collectAsState` vs `collectAsStateWithLifecycle`

The project already uses the right one, so let's be precise about why it matters.

```kotlin
// ❌ keeps collecting while the app is in the background
val uiState by viewModel.uiState.collectAsState()

// ✅ stops at ON_STOP, restarts at ON_START
val uiState by viewModel.uiState.collectAsStateWithLifecycle()
```

With Compose Navigation, a destination composable stays in the composition while the next screen animates in. So a `collectAsState()` on a screen you just navigated *away* from keeps running — collecting a `Flow` that might be polling, combining, or hitting the network. `collectAsStateWithLifecycle()` ties collection to the lifecycle owner, which is the behaviour you assumed you had.

It's also what makes `SharingStarted.WhileSubscribed(5_000)` work: collectors that stop when the screen is hidden are what allow the upstream to stop too. Which brings us to the missing piece in this project.

---

## Improve #1 — `stateIn` turns a cold flow into UI state

`PostDetailViewModel` exposes a `MutableStateFlow` directly — fine. `PostListViewModel` exposes a raw `Flow<PagingData>` — also fine, because `.cachedIn(viewModelScope)` is Paging's version of the same idea.

Where this project has nothing is anything *derived* from a cold flow. That's where `stateIn` earns its keep:

```kotlin
val uiState: StateFlow<PostListUiState> = combine(
    queryFlow.debounce(300).distinctUntilChanged(),
    filtersFlow,
    sortFlow,
) { query, filters, sort -> Triple(query, filters, sort) }
    .flatMapLatest { (query, filters, sort) -> repository.search(query, filters, sort) }
    .map { posts -> PostListUiState.Content(posts) as PostListUiState }
    .catch { emit(PostListUiState.Error(it.toUserMessage(), canRetry = true)) }
    .stateIn(
        scope = viewModelScope,
        started = SharingStarted.WhileSubscribed(5_000),
        initialValue = PostListUiState.Loading,
    )
```

Why each piece is there:

**`stateIn`** caches the latest value, so a new collector gets state immediately instead of waiting for the next emission. Without it, a rotation replays the whole pipeline and the user sees a spinner flash.

**`WhileSubscribed(5_000)`** keeps the upstream alive for five seconds after the last collector leaves. Rotation destroys and recreates the Composable inside that window, so the flow doesn't restart — but a user who backgrounds the app for a minute stops the work.

**`flatMapLatest`** cancels the previous request when a new query arrives. `flatMapMerge` runs them concurrently; `flatMapConcat` queues them and shows results for a query the user already deleted.

**`catch`** goes *last* and only handles upstream failures. That's the subtle part:

```kotlin
// ❌ one failure kills the stream — retyping does nothing
queryFlow.debounce(300).flatMapLatest { repository.search(it) }
    .retryWhen { _, attempt -> attempt < 3 && delay(1_000); true }
```

`retryWhen` placed *after* `flatMapLatest` resubscribes the whole pipeline — including `queryFlow`, a `StateFlow` that re-emits its current value. It appears to work for one retry and then behaves strangely: you keep seeing results for a stale query. Put the failure handling on the *inner* flow:

```kotlin
queryFlow
    .debounce(300)
    .distinctUntilChanged()
    .flatMapLatest { query ->
        repository.search(query)
            .retryWhen { cause, attempt ->
                cause is IOException && attempt < 3 && delay(1_000 * (attempt + 1))
            }
            .catch { emit(emptyList()) }   // a failed search shows nothing; the stream survives
    }
    .stateIn(viewModelScope, SharingStarted.WhileSubscribed(5_000), emptyList())
```

Now one failed request costs one empty result, not the whole screen.

---

## Improve #2 — the five operators this app is missing

In this project's terms:

```kotlin
// debounce + flatMapLatest — search that doesn't fire on every keystroke
query.debounce(300).flatMapLatest { repository.search(it) }

// combine — two streams into one state
combine(posts, isLoading) { list, loading -> PostListUiState(list, loading) }

// flowOn — move the *upstream* work off the main thread
repository.search(query).flowOn(Dispatchers.Default)

// mapLatest — transform, cancelling the previous transform
ticker.mapLatest { load(it) }

// callbackFlow — turn a listener or callback into a flow
fun connectivity(context: Context): Flow<Boolean> = callbackFlow {
    val callback = object : ConnectivityManager.NetworkCallback() {
        override fun onAvailable(network: Network) { trySend(true) }
        override fun onLost(network: Network) { trySend(false) }
    }
    val manager = context.getSystemService<ConnectivityManager>()!!
    manager.registerDefaultNetworkCallback(callback)
    awaitClose { manager.unregisterNetworkCallback(callback) }   // ← do not omit
}
```

`flowOn` and `withContext` are not interchangeable: `flowOn` changes the context of the *upstream* operators only, which is why it belongs in the flow definition (the repository), not in the ViewModel. And `callbackFlow` must always pair with `awaitClose` — forget it and the callback leaks the `Context` that registered it. That's a `ConnectivityManager`-shaped leak, and it's very hard to spot in a leak trace.

---

## Improve #3 — tests without sleeping

Every `delay` above is why coroutine code gets called "hard to test". `runTest` uses a virtual clock, so 300 ms of debounce costs zero real time:

```kotlin
@Test
fun `search waits for typing to stop`() = runTest {
    val results = mutableListOf<List<PostDto>>()
    val job = launch { viewModel.searchResults.toList(results) }   // collect in the background

    viewModel.onQueryChanged("k")
    advanceTimeBy(100)
    viewModel.onQueryChanged("ko")
    advanceTimeBy(100)
    viewModel.onQueryChanged("kot")

    advanceUntilIdle()          // flushes debounce(300) plus the fake repository

    assertEquals(listOf("kot"), repository.calls)   // only the final query hit the repo

    job.cancel()
}

@Test
fun `cancelled collection stops the upstream`() = runTest {
    var cancelled = false
    val source = flow {
        try {
            emit(1)
            awaitCancellation()
        } finally {
            cancelled = true
        }
    }

    val job = launch { source.collect {} }
    advanceUntilIdle()
    job.cancel()

    assertTrue(cancelled)      // exactly what the catch(Exception) bug breaks
}
```

Three rules that keep these fast and deterministic:

**Never `Thread.sleep` or `delay(1_000)` in a test.** If the delay has to be real, the test is measuring the clock, not the code.

**Use the injected dispatcher.** `UnconfinedTestDispatcher()` for the repository means no thread hopping, so assertions hold immediately after a `launch`.

**Collect in `backgroundScope`** (or launch + cancel, as above) when testing a `stateIn(WhileSubscribed(...))` flow. A bare `runTest` body has no collector, so `WhileSubscribed` never starts the upstream and every assertion sees `initialValue`.

---

## The checklist I run on every coroutine layer

1. **No `catch (e: Exception)` around a `suspend` call** without `ensureActive()` or an explicit `CancellationException` rethrow.
2. **No `withContext(Dispatchers.IO)` around Retrofit/Room/DataStore** — only around genuinely blocking I/O.
3. **Dispatchers are injected**, not referenced statically, in anything you plan to test.
4. **`withContext` / `flowOn` lives where the blocking happens**, so public `suspend` functions stay main-safe.
5. **Derived flows use `stateIn` + `WhileSubscribed(5_000)`** with an explicit `initialValue`.
6. **`catch` on the inner flow, `retryWhen` scoped to retryable exceptions** — never around the user-input flow.
7. **Effects use `Channel(BUFFERED)`**, never a `RENDEZVOUS` channel or a replaying `StateFlow`.
8. **`collectAsStateWithLifecycle()`** in every Composable.
9. **`callbackFlow` always pairs with `awaitClose`**, or you've shipped a leak.
10. **`runTest` + virtual time**; zero `Thread.sleep` in the test source.

Next, the last part: [Part 6 — Navigation in a Real App](/blog/13-navigation-in-a-real-app). Type-safe routes are already in this project; what's missing is everything about *owning* them.
