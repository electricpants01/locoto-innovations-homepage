---
title: "Coroutines & Flow in a Real App: Cancellation, Dispatchers and One-Shot Events"
description: "Learn the coroutine rules that keep an Android app honest: what cancellation really is, why catch (Exception) breaks it app-wide, where dispatchers belong, StateFlow vs Channel vs SharedFlow, stateIn, and tests that never sleep."
date: 2026-12-06
author: "Christian Torrico"
image: "https://images.unsplash.com/photo-1461749280684-dccba630e2f6?auto=format&fit=crop&w=800&q=80"
tags: ["Kotlin", "Coroutines", "Flow", "Android", "Concurrency"]
---

Coroutines are the rare feature that makes code *look* simpler while moving all the complexity into places you can't see. A `suspend fun` that "just works" is doing thread switching, cancellation propagation and exception routing on your behalf — and any one of those can be broken by a single line.

Part 5 of the [Real Android series](/blog/08-hilt-in-a-real-app). The coroutine code in this app is what you'd find in most production apps: `viewModelScope.launch`, `MutableStateFlow`, a `Channel`, a couple of `withContext` calls. Here are the rules that make each of those choices deliberate. For the fundamentals, [Kotlin Coroutines & Flow: Mastering Async Android](/blog/03-kotlin-coroutines-flows) is the primer.

## What you'll learn

- What **cancellation** actually is (a signal, not a failure) and why `catch (Exception)` disables it app-wide
- Where **dispatchers** belong, and why wrapping a `suspend` Retrofit call in `Dispatchers.IO` does nothing
- When to reach for **`StateFlow`, `Channel` or `SharedFlow`** — with the buffer capacity that makes the difference
- How **`stateIn` + `WhileSubscribed(5_000)`** turn a cold flow into UI state without refetching on rotation
- Where to put **`retryWhen` and `catch`** so one failed request doesn't kill the screen
- How to write coroutine tests that run on a **virtual clock** — zero sleeps

---

## What cancellation actually is

When a coroutine is cancelled, nothing is "stopped" from the outside. The coroutine's next suspension point throws a `CancellationException`, and the coroutine is expected to unwind — running its `finally` blocks, releasing resources, and propagating the exception to its parent.

That design has one consequence you have to internalise: **cancellation is delivered as an exception**, so any code that catches exceptions can intercept it.

Which means this innocent-looking wrapper breaks cancellation for everything above it:

```kotlin
try {
    Result.success(postService.fetchPosts(...))
} catch (ex: Exception) {     // also catches CancellationException
    Result.failure(ex)
}
```

`CancellationException` **is** an `Exception`. When the user leaves the screen and `viewModelScope` is cancelled, the coroutine resumes with that exception — and this `catch` swallows it, then returns a `Result.failure`.

What goes wrong, in order of how quickly you'll notice:

- The coroutine keeps running after the ViewModel is cleared. Not forever (the next suspension point rethrows), but long enough to write into a repository that's supposed to be dead.
- `withTimeout { }` stops working: the timeout fires, your `catch` eats it, and the caller sees an ordinary failure instead of `TimeoutCancellationException`.
- Structured concurrency breaks: a parent `coroutineScope { }` can't tell its child was cancelled, so it waits for work that will never finish.
- In Paging, `LoadResult.Error(CancellationException)` gets cached *as a page error* — a retry footer for a request the user cancelled by scrolling away.

## The cancellation trap

The fix is one line at the top of the catch chain:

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

> `runCatching { }` has the same problem: it catches `Throwable`, including `CancellationException`. It's fine at the edge of a UI action; never around a `suspend` call you might need to cancel.

The general rule: **a `catch` around a suspending call must either opt out of cancellation explicitly or rethrow it first.** Everything else in this post assumes that's true.

---

## Dispatchers: switch once, where the blocking is

Here's a line you'll find at the bottom of a lot of repositories:

```kotlin
withContext(Dispatchers.IO) { postService.fetchPosts(...) }
```

Retrofit's `suspend` bridge hands the call to OkHttp's own thread pool and resumes your coroutine on the dispatcher that called it. There is no blocking work on your side, so the `withContext` switches threads twice and achieves nothing.

That's not just cosmetic — it hides the fact that `fetchPosts` is **already main-safe**, which is the property you actually want from a repository. A `suspend` function that needs a `withContext` at every call site isn't main-safe; it's a blocking function wearing a suspend modifier.

| Work | Needs a dispatcher switch? |
|---|---|
| Retrofit `suspend` call | ❌ already async |
| Room `suspend` DAO / `Flow` query | ❌ Room handles it |
| `DataStore` | ❌ it's a `Flow` on the right context already |
| `File` / `InputStream` reads | ✅ `Dispatchers.IO` |
| `SharedPreferences.getString` | ✅ `Dispatchers.IO` |
| Parsing a large JSON payload | ✅ `Dispatchers.Default` |
| Sorting/filtering a big in-memory list | ✅ `Dispatchers.Default` |

The rule: **switch once, where the blocking happens**, not at every call site. If a repository touches the disk, it does the `withContext` internally, and the ViewModel stays on `Dispatchers.Main.immediate`:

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

Injecting the dispatcher is worth the qualifier from [Part 1](/blog/08-hilt-in-a-real-app): tests pass `UnconfinedTestDispatcher()` and stop needing `advanceUntilIdle()` in a dozen places. A hardcoded `Dispatchers.IO` is untestable by construction.

---

## StateFlow, Channel or SharedFlow?

Three types, three different contracts, and picking the wrong one produces bugs that look like UI glitches:

| Type | Replays | Holds while no collector | Use for |
|---|---|---|---|
| `StateFlow` | Last value | Yes | anything the UI renders |
| `Channel(BUFFERED)` + `receiveAsFlow()` | No | Yes | snackbars, navigation — **the default for effects** |
| `MutableSharedFlow(replay = 0)` | No | **No** — dropped | telemetry, analytics |

The channel capacity deserves its own paragraph, because the default is surprising:

```kotlin
private val _effects = Channel<PostDetailEffect>()             // RENDEZVOUS
private val _effects = Channel<PostDetailEffect>(Channel.BUFFERED)  // 64 slots
```

A `RENDEZVOUS` channel suspends `send()` until a collector takes the value. In a ViewModel that means: if the screen is between compositions — mid-transition, or in the background — when the effect is sent, the *sender* suspends until collection resumes. Your coroutine stalls inside `viewModelScope`, waiting on UI that may never come back.

`BUFFERED` gives it a 64-element buffer, so `send()` never blocks in the common case, and `receiveAsFlow()` still guarantees exactly-one-consumer delivery.

And the third row is why people reach for `StateFlow` for events and then fight double-navigation: a `StateFlow` **replays**. Every rotation re-fires the last event. If you do prefer `SharedFlow` for effects, use `replay = 1` with `onBufferOverflow = BufferOverflow.DROP_OLDEST` and accept that the newest effect replays once.

---

## `stateIn`: turning a cold flow into UI state

A cold `Flow` does nothing until someone collects it. A `StateFlow` holds the latest value, so a new collector gets state immediately. `stateIn` is the bridge, and each of its three arguments matters:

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

**`scope`** is `viewModelScope`, so the upstream dies with the ViewModel — no leak, no manual cancel.

**`WhileSubscribed(5_000)`** keeps the upstream alive for five seconds after the last collector leaves. A rotation destroys and recreates the Composable inside that window, so the flow doesn't restart and the user doesn't see a spinner flash. A user who backgrounds the app for a minute does stop the work.

**`initialValue`** is what the first frame renders. Make it `Loading`, never a fake success.

Without `stateIn`, every rotation replays the entire pipeline — debounce included — which is exactly the "why does my search box flash empty on rotate" bug.

## Lifecycle-aware collection

The Compose side of the contract:

```kotlin
// ❌ keeps collecting while the app is in the background
val uiState by viewModel.uiState.collectAsState()

// ✅ stops at ON_STOP, restarts at ON_START
val uiState by viewModel.uiState.collectAsStateWithLifecycle()
```

With Compose Navigation, a destination composable stays in the composition while the next screen animates in — so a `collectAsState()` on a screen you just navigated *away* from keeps running, collecting a flow that might be polling, combining or hitting the network.

`collectAsStateWithLifecycle()` ties collection to the lifecycle owner, which is the behaviour you assumed you had. It's also what makes `WhileSubscribed` actually work: collectors that stop when the screen is hidden are what allow the upstream to stop too. The two features are a pair.

---

## Search: debounce, `flatMapLatest` and where failure handling goes

Five operators cover almost every real screen:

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

Two of those are traps if you get the details wrong.

**`flowOn` is not `withContext`.** It changes the context of the *upstream* operators only, which is why it belongs in the flow definition (the repository), not in the ViewModel.

**`callbackFlow` must always pair with `awaitClose`.** Forget it and the callback leaks the `Context` that registered it — a `ConnectivityManager`-shaped leak, very hard to spot in a leak trace.

The third trap is ordering. This looks reasonable and is wrong:

```kotlin
// ❌ one failure kills the stream — retyping does nothing
queryFlow.debounce(300).flatMapLatest { repository.search(it) }
    .retryWhen { _, attempt -> attempt < 3 && delay(1_000); true }
```

`retryWhen` placed *after* `flatMapLatest` resubscribes to the whole pipeline — including `queryFlow`, a `StateFlow` that re-emits its current value. It appears to work for one retry and then behaves strangely: you keep seeing results for a stale query.

Put the failure handling on the **inner** flow:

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

Now one failed request costs one empty result, not the whole screen — and the next keystroke still works.

---

## Tests without sleeping

Every `delay` above is why coroutine code gets called "hard to test". `runTest` runs on a virtual clock, so 300 ms of debounce costs zero real time:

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

    assertTrue(cancelled)      // exactly what a bare catch (Exception) breaks
}
```

Three rules that keep these fast and deterministic:

**Never `Thread.sleep` or `delay(1_000)` in a test.** If the delay has to be real, the test is measuring the clock, not the code.

**Use the injected dispatcher.** `UnconfinedTestDispatcher()` for the repository means no thread hopping, so assertions hold immediately after a `launch`.

**Collect in `backgroundScope`** (or launch + cancel, as above) when testing a `stateIn(WhileSubscribed(...))` flow. A bare `runTest` body has no collector, so `WhileSubscribed` never starts the upstream and every assertion sees `initialValue` — a confusing failure that looks like your flow is broken.

---

## Try it

1. **Prove cancellation works.** Write the `cancelled collection stops the upstream` test above against your own repository, then remove the `CancellationException` rethrow and watch it fail.
2. **Delete a `withContext`.** Find a `withContext(Dispatchers.IO)` wrapping a Retrofit or Room `suspend` call, remove it, and confirm the screen still works — the dispatcher was never doing anything.
3. **Break the channel.** Change an effects channel to `RENDEZVOUS` (the default), trigger an effect during a screen transition, and watch the coroutine hang.
4. **Move the retry.** Take a `retryWhen` that sits after a `flatMapLatest` and move it inside — then type in the search box while offline and compare behaviour.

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

Next, the last part: [Part 6 — Navigation in a Real App](/blog/13-navigation-in-a-real-app), where these flows get a back stack to live in.
