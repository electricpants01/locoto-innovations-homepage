---
title: "MVVM in a Real App: One Source of Truth, Events and Side Effects"
description: "Learn how to structure a ViewModel that stays testable: the three buckets every piece of UI data belongs to, why a Paging flow is already your list state, sealed state machines instead of loading flags, and one-shot effects that fire exactly once."
date: 2026-12-05
author: "Christian Torrico"
image: "https://images.unsplash.com/photo-1555066931-4365d14bab8c?auto=format&fit=crop&w=800&q=80"
tags: ["Android", "MVVM", "Architecture", "Compose", "Kotlin"]
---

MVVM is the most cargo-culted pattern in Android. Almost every project has a ViewModel, a `MutableStateFlow` and a `data class ...UiState` — and a surprising number of them have exactly that, with two of the three pieces doing nothing.

The pattern is simple; keeping it honest is the work. This post is about the rules that keep a ViewModel from drifting into a second, worse source of truth: what belongs in state, what belongs in an event, and what has to be a one-shot effect.

Part 4 of the [Real Android series](/blog/08-hilt-in-a-real-app). The app is the same posts list with pagination and a detail screen. If you want the layering discussion first, [Clean Architecture in Android](/blog/02-clean-architecture-android) covers where the ViewModel sits.

## What you'll learn

- The **three buckets** — state, event, effect — and how to sort any piece of UI data into one
- Why a `Flow<PagingData<T>>` **is** the list state, and what happens if you copy it into your own `UiState`
- How to model a screen as a **sealed state machine** so impossible combinations can't compile
- How to deliver one-shot effects exactly once (and why `SharedFlow` with `replay = 0` drops them)
- What `@Immutable` actually promises Compose, and how to avoid telling it a lie
- How to test every state transition in a plain JVM test — no emulator, no Robolectric

---

## Three buckets: state, event, effect

Every piece of data a ViewModel holds belongs in exactly one of three places. Getting this wrong is what produces double navigation, snackbars that never appear, and spinners that never stop.

| Bucket | Use it for | Survives rotation | How Compose reads it | Example |
|---|---|---|---|---|
| **State** (`StateFlow<UiState>`) | Anything the UI *renders* | Yes | `collectAsStateWithLifecycle()` | the post, `isLoading`, the search query |
| **Event** (`fun onX()`) | User intent, one direction | n/a | calls it | `onPostTapped`, `onRetry`, `onQueryChanged` |
| **Effect** (`Flow<Effect>`) | Fire-once things the UI *triggers* | No (delivered once) | collected in `LaunchedEffect` | navigate, show snackbar, request permission |

The two anti-patterns this kills:

- **UI deciding instead of the ViewModel.** `navController.navigate()` called from inside a screen is fine for a two-screen app and untestable the moment navigation depends on a result. Prefer an effect.
- **An effect modelled as state.** `val navigateTo: PostDto?` in the `UiState` forces the UI to "consume and clear" it — which is where double-navigation after a rotation comes from.

Sorted for this app:

- The post list → **state**, and with Paging the flow itself is the state
- `onPostTapped(id)` → **event**
- Navigation after a successful delete → **effect**
- "Fetch failed" → **both**: an `error` in state (so it renders) *and* a snackbar effect (so the user notices)

---

## A first ViewModel

Here's the shape almost every Android ViewModel starts with — a `StateFlow` for state, a `Channel` for effects, and a `when` over events:

```kotlin
@HiltViewModel
internal class PostListViewModel @Inject constructor(
    private val repository: PostListRepository,
) : ViewModel() {

    private val _uiState = MutableStateFlow(PostListUiState())
    val uiState = _uiState.asStateFlow()

    private val _effects = Channel<PostListEffect>()
    val effects = _effects.receiveAsFlow()

    fun handleEvent(event: PostListEvent) {
        when (event) {
            is PostListEvent.PostDetail -> { /* navigate */ }
        }
    }
}

internal data class PostListUiState(
    val isLoading: Boolean = false,
    val postList: List<PostDto> = emptyList(),
)
```

Nothing here is wrong — the three buckets are present and typed. The risk is drift, and it has two classic shapes:

**State nobody writes.** `postList` is initialised to `emptyList()` and no code ever updates `_uiState`, so the field is permanently empty while *looking* authoritative. The screen then renders it and shows nothing.

**Handlers nobody wired.** `handleEvent` exists, `PostListEvent` is declared, and the `when` branch is empty — so the plumbing looks complete and does nothing. Both are invisible in review because the code compiles and the types are pretty.

The rest of this post is how to make each bucket do real work, starting with the list.

---

## One source of truth

With Paging, the `Flow<PagingData<T>>` **is** the list state: it carries items, load states and retries, and `.cachedIn(viewModelScope)` already gives it the rotation survival you'd otherwise build by hand. Adding `postList: List<PostDto>` to a `UiState` means maintaining a second copy that can only ever be wrong.

So the list ViewModel owns exactly one input and one output:

```kotlin
@HiltViewModel
internal class PostListViewModel @Inject constructor(
    private val repository: PostListRepository,
) : ViewModel() {

    private val _query = MutableStateFlow("")
    val query: StateFlow<String> = _query.asStateFlow()

    // Paging owns items + load states; the ViewModel owns the query.
    val posts: Flow<PagingData<PostDto>> = _query
        .debounce(300)
        .distinctUntilChanged()
        .flatMapLatest { query -> repository.fetchPostsPagination(query) }
        .cachedIn(viewModelScope)

    fun onQueryChanged(query: String) {
        _query.value = query
    }
}
```

The measurable win is the screen's signature. It goes from five parameters (state, paging, callback, modifier, viewmodel) to three (`items`, `onPostClick`, `modifier`), and every one of them is something the screen actually draws.

That `debounce` + `flatMapLatest` is also why the query lives here and not in the `TextField`'s local state: typing is a stream, and streams belong in the ViewModel. [Part 5](/blog/12-coroutines-flow-in-a-real-app) covers the operators in detail.

> **Rule:** if a `PagingData`, a Room `Flow` or a repository stream already carries the data, your `UiState` shouldn't copy it. Duplicate state doesn't stay in sync — it just hides which one is stale.

---

## A sealed state machine

The detail screen has three mutually exclusive situations: loading, we have a post, or we have a failure. Modelled as flags, they can contradict each other — `isLoading = true` with an `error` set, or `isLoading = false` with neither post nor error.

```kotlin
// ui/screen/detail/PostDetailUiState.kt
@Immutable
sealed interface PostDetailUiState {
    data object Loading : PostDetailUiState
    data class Success(val post: PostDto) : PostDetailUiState
    data class Error(val message: String, val canRetry: Boolean) : PostDetailUiState
}
```

Now every impossible combination is unrepresentable, and `Success` can only exist with a real post — no sentinel, no `EMPTY`, no `id = -1`.

The ViewModel that drives it:

```kotlin
@HiltViewModel
class PostDetailViewModel @Inject constructor(
    private val repository: PostDetailRepository,
    savedStateHandle: SavedStateHandle,
) : ViewModel() {

    private val postId: Int = savedStateHandle.toRoute<PostDetailNavigation>().postId

    private val _uiState = MutableStateFlow<PostDetailUiState>(PostDetailUiState.Loading)
    val uiState: StateFlow<PostDetailUiState> = _uiState.asStateFlow()

    private val _effects = Channel<PostDetailEffect>(Channel.BUFFERED)
    val effects: Flow<PostDetailEffect> = _effects.receiveAsFlow()

    init { load() }

    fun load() {
        viewModelScope.launch {
            _uiState.value = PostDetailUiState.Loading
            when (val result = repository.fetchPost(postId)) {
                is ApiResult.Success ->
                    _uiState.value = PostDetailUiState.Success(result.data)

                is ApiResult.HttpError -> _uiState.value = PostDetailUiState.Error(
                    message = result.toUserMessage(),
                    canRetry = result.code >= 500,
                )

                is ApiResult.NetworkError -> {
                    _uiState.value = PostDetailUiState.Error("You're offline", canRetry = true)
                    _effects.send(PostDetailEffect.ShowSnackbar("Check your connection"))
                }

                is ApiResult.SerializationError -> {
                    _uiState.value = PostDetailUiState.Error("Unexpected response", canRetry = false)
                    _effects.send(PostDetailEffect.ReportError(result.cause))
                }
            }
        }
    }
}
```

Four things worth naming, because each one replaces a bug class:

**`isLoading` and `error` can't contradict.** The state is one of three things, not a bag of booleans — so the spinner-that-never-stops bug is a type error, not a runtime one.

**`canRetry` is part of the state.** A 404 and a 500 need different buttons, and that decision belongs in the ViewModel where it's testable, not in the composable.

**The state starts at `Loading`.** No "empty success" placeholder means the first frame is honest.

**Every `ApiResult` branch is handled.** The exhaustive `when` is the compiler doing your error handling review: add a new failure case and it stops building until you decide what the UI does.

Note also that `_uiState` and `_effects` are `private`. A public `_`-prefixed field invites `viewModel._effects.send(...)` from a screen, which is exactly the leak the underscore convention is meant to signal.

---

## One-shot effects, consumed once

A `Channel` is only half of an effect; the other half is consuming it exactly once, at the screen boundary:

```kotlin
// PostDetailNavigation.kt
composable<PostDetailNavigation> {
    val viewModel: PostDetailViewModel = hiltViewModel()
    val uiState by viewModel.uiState.collectAsStateWithLifecycle()
    val snackbarHostState = remember { SnackbarHostState() }

    LaunchedEffect(viewModel) {
        viewModel.effects.collect { effect ->
            when (effect) {
                is PostDetailEffect.ShowSnackbar -> snackbarHostState.showSnackbar(effect.message)
                is PostDetailEffect.ReportError -> CrashReporter.report(effect.throwable)
            }
        }
    }

    Scaffold(snackbarHost = { SnackbarHost(snackbarHostState) }) { padding ->
        PostDetailScreen(
            modifier = Modifier.padding(padding),
            uiState = uiState,
            onRetry = viewModel::load,
        )
    }
}
```

Why `Channel(BUFFERED)` and not `SharedFlow`? A channel with `receiveAsFlow()` delivers each element to exactly one collector and **holds** it until someone takes it. A `SharedFlow` with `replay = 0` drops anything emitted while the screen is in the background — which is exactly how you get "the snackbar for the failed request never appeared". If you prefer `SharedFlow`, use `replay = 1` with `onBufferOverflow = BufferOverflow.DROP_OLDEST` and accept that a rotation replays the last effect.

The `BUFFERED` capacity matters too: the default `RENDEZVOUS` channel suspends the *sender* until a collector takes the value, which means a ViewModel coroutine stalls mid-transition waiting on UI that may never come back.

Two more patterns from that snippet:

**`onRetry = viewModel::load`** — the screen receives a function, not a ViewModel. `PostDetailScreen(uiState, onRetry)` is a pure function of state plus one lambda, which is what makes it previewable and screenshot-testable.

**`LaunchedEffect(viewModel)`** — keyed on the ViewModel so the collector restarts only when the ViewModel changes, not on every recomposition.

---

## `@Immutable` is a promise, not decoration

Compose treats a class as *stable* if all its `val` properties are stable. `List<T>` is **not** stable — a `List` could be an `ArrayList` someone mutates later — and an unstable parameter makes the whole composable unskippable: every parent recomposition re-executes it even when nothing changed.

Three ways to earn stability back:

```kotlin
// 1. Annotate when the class is immutable by construction
@Immutable
data class PostDetailUiState(val post: PostDto, val relatedIds: List<Int>)

// 2. Keep collections out of UI state, or use persistent ones
@Immutable
data class PostListUiState(val posts: ImmutableList<PostDto>)   // kotlinx.collections.immutable

// 3. Keep lambda parameters stable too
@Composable
fun PostListScreen(
    uiState: PostListUiState,     // stable
    onPostTapped: (Int) -> Unit,  // stable if it doesn't capture unstable values
)
```

The part that bites: `@Immutable` is a **promise**. Put it on a class with a `var` or a mutable list and you've told Compose a lie, which shows up as stale UI that doesn't update — the worst failure mode, because there's no crash and no log. When in doubt, use `@Stable` for a class with observable behaviour and reserve `@Immutable` for genuine value types.

---

## Testing the ViewModel

The payoff for everything above is that the whole screen becomes assertable in a plain JVM test:

```kotlin
class PostDetailViewModelTest {

    private val repository = FakePostDetailRepository()

    private fun viewModel(postId: Int = 1) = PostDetailViewModel(
        repository = repository,
        savedStateHandle = SavedStateHandle(mapOf("postId" to postId)),
    )

    @Test
    fun `starts in loading and ends in success`() = runTest {
        repository.result = ApiResult.Success(PostDto(1, "Title", "Body"))

        val vm = viewModel()
        assertEquals(PostDetailUiState.Loading, vm.uiState.value)

        advanceUntilIdle()

        val state = vm.uiState.value
        assertIs<PostDetailUiState.Success>(state)
        assertEquals("Title", state.post.title)
    }

    @Test
    fun `offline error is retryable and emits a snackbar effect`() = runTest {
        repository.result = ApiResult.NetworkError(IOException("no network"))

        val vm = viewModel()
        val effects = mutableListOf<PostDetailEffect>()
        val job = launch { vm.effects.toList(effects) }

        advanceUntilIdle()

        val state = vm.uiState.value
        assertIs<PostDetailUiState.Error>(state)
        assertTrue(state.canRetry)
        assertEquals(listOf(PostDetailEffect.ShowSnackbar("Check your connection")), effects)

        job.cancel()
    }
}
```

Two details worth noticing. `SavedStateHandle(mapOf("postId" to 1))` works because the ViewModel reads the route itself (Part 1) — no Compose needed to construct it. And `vm.effects.toList(...)` collects the channel into a list, which is the only way to assert "an effect was emitted exactly once" rather than "eventually something happened".

If a ViewModel takes its argument from a `LaunchedEffect` instead, both tests become instrumented tests. That's the real cost of the pattern.

---

## Try it

1. **Delete a flag.** Take any `isLoading` / `error` / `data` trio in your codebase and rewrite it as a sealed state. Count how many `if` statements disappear.
2. **Find duplicate state.** Grep for a `UiState` field whose value also arrives from a `Flow` or a `PagingData`. Remove the copy and let the flow be the only source.
3. **Break an effect.** Swap `Channel(BUFFERED)` for `MutableSharedFlow()` with `replay = 0`, navigate away before the failure resolves, and watch the snackbar vanish.
4. **Write the two tests.** One for `Loading → Success`, one asserting the emitted effect. If either needs an emulator, something in the ViewModel is still touching the UI.

## The checklist I run on every ViewModel

1. **One source of truth.** If a `PagingData` or a Room `Flow` already carries the data, the `UiState` doesn't copy it.
2. **Mutually exclusive states are sealed.** `Loading` / `Success(data)` / `Error(message, canRetry)` beats `isLoading + error + data`.
3. **No sentinels.** `data: T?` or a sealed state — never `T.EMPTY` with a fake id.
4. **Events go in, effects come out.** `fun onX()` for intent; `Flow<Effect>` for navigate/snackbar/telemetry.
5. **`_state` is private, `state` is public and read-only** (`asStateFlow()`, not `MutableStateFlow`).
6. **`Channel(BUFFERED)` + `receiveAsFlow()`** for one-shot effects, consumed in exactly one `LaunchedEffect`.
7. **No `println`, no `TODO()`, no empty `when` branches.** An unimplemented branch is a silent bug with a comment.
8. **Arguments from `SavedStateHandle.toRoute()`**, so the ViewModel is constructible without Compose.
9. **UI state is `@Immutable`** and holds no mutable lists.
10. **A JVM test per state transition**, plus one asserting the emitted effect.

Next: [Part 5 — Coroutines & Flow in a Real App](/blog/12-coroutines-flow-in-a-real-app), where `launch`, `debounce` and cancellation get the same treatment.
