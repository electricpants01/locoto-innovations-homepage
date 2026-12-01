---
title: "MVVM in a Real App: One Source of Truth, Events and Side Effects"
description: "Most MVVM codebases have a ViewModel, a StateFlow and three files of scaffolding nobody wired up. Here's a real one — dead state, an empty event branch, a side-effect channel that never emits — and the version that actually works."
date: 2026-12-05
author: "Christian Torrico"
image: "https://images.unsplash.com/photo-1555066931-4365d14bab8c?auto=format&fit=crop&w=800&q=80"
tags: ["Android", "MVVM", "Architecture", "Compose", "Kotlin"]
---

MVVM is the most cargo-culted pattern in Android. Almost every project has a ViewModel, a `MutableStateFlow` and a `data class ...UiState`, and a surprising number of them have exactly that — scaffolding, with nothing wired to it.

The app in this series is one of those projects, and I know because I wrote it. It has `UiState`, `Event` and `SideEffect` types. Two of the three are never used. The `UiState` has a `postList` field that no code ever fills.

This is Part 4 of the [Real Android series](/blog/08-hilt-in-a-real-app). We're fixing `PostListViewModel` and `PostDetailViewModel` — and, more usefully, defining when a piece of data belongs in state, in an event, or in an effect. If you want the theory first, [Clean Architecture in Android](/blog/02-clean-architecture-android) covers where the ViewModel sits in the layers.

---

## The ViewModel, as it exists

```kotlin
@HiltViewModel
internal class PostListViewModel @Inject constructor(
    private val postListRepository: PostListRepository,
) : ViewModel() {

    private val _postUiState = MutableStateFlow(PostListUiState())
    val postUiState = _postUiState.asStateFlow()

    private val _postListSideEffect = Channel<PostListSideEffect>()
    val postListSideEffect = _postListSideEffect.receiveAsFlow()

    val postListPagingData: Flow<PagingData<PostDto>> =
        postListRepository.fetchPostsPagination().cachedIn(viewModelScope)

    fun handleEvent(event: PostListEvent) {
        when (event) {
            is PostListEvent.PostDetail -> {

            }
        }
    }
}

internal data class PostListUiState(
    val isLoading: Boolean = false,
    val postList: List<PostDto> = emptyList(),
)

internal sealed interface PostListEvent {
    data class PostDetail(val postId: Int) : PostListEvent
}

internal sealed interface PostListSideEffect {
    data class PostDetail(val postId: Int) : PostListSideEffect
}
```

Read it carefully and count what actually functions: `postListPagingData` — that's it. One real thing out of five.

- `_postUiState` is never updated. Nothing writes to it after the initial value, so `postList` is always `emptyList()`.
- `handleEvent` has a single `when` branch that does nothing. The event is declared, passed nowhere, handled by nobody.
- `_postListSideEffect` never receives an element.
- The naming gives away the confusion: `PostListEvent.PostDetail` and `PostListSideEffect.PostDetail` are the *same shape*. If an event and an effect look identical, one of them shouldn't exist.

And the cost lands in the screen, which renders two lists:

```kotlin
// PostListScreen.kt — first list: the real, paginated one
else -> LazyColumn(modifier = modifier, verticalArrangement = Arrangement.spacedBy(8.dp)) {
    items(posts.itemCount, key = posts.itemKey { it.id }) { index -> /* cards */ }
    /* append footer */
}

// ...and then, outside the when, a second LazyColumn
LazyColumn(modifier = modifier, verticalArrangement = Arrangement.spacedBy(8.dp)) {
    items(postListUiState.postList, key = { it.id }) { post -> /* the same cards again */ }
}
```

The second one is always empty, because nothing fills `postList`. It's dead code that still occupies the layout — and depending on how the parent measures, it can sit on top of the working list and eat the taps.

---

## The rule that prevents all of this

Three buckets, and every piece of ViewModel data belongs in exactly one:

| Bucket | Use it for | Survives rotation | Compose reads it | Example |
|---|---|---|---|---|
| **State** (`StateFlow<UiState>`) | Anything the UI *renders* | Yes | `collectAsStateWithLifecycle()` | the post, `isLoading`, the search query |
| **Event** (`fun onX()`) | User intent, one direction | n/a | calls it | `onPostTapped`, `onRetry`, `onQueryChanged` |
| **Effect** (`Flow<...>`) | Fire-once things the UI *triggers* | No (delivered once) | collected in `LaunchedEffect` | navigate, show snackbar, request a permission |

The two anti-patterns this kills:

- **An event that mutates state directly from the UI** (`navController.navigate()` inside a screen) — that's the UI deciding, not the ViewModel. Fine for a simple app; becomes untestable the moment navigation depends on a result.
- **A side effect modelled as state** (`val navigateTo: PostDto?` in the UiState) — the UI has to "consume and clear" it, which is where double-navigation bugs come from after a rotation.

Your case, sorted:

- The post list → **state**, and with Paging the flow itself is the state.
- `onPostTapped(id)` → **event**.
- Navigation after a successful delete → **effect**.
- "Fetch failed" → **both**: an `error` in state (so it renders) *and* a snackbar effect (so the user notices).

---

## Improve #1 — delete the state that duplicates the paging flow

The list screen has two list sources, and one of them is a lie. With Paging, the `Flow<PagingData<T>>` **is** the list state: it carries items, load states and retries, and it's already cached in `viewModelScope`. Adding `postList: List<PostDto>` to `PostListUiState` means maintaining a second copy that can only ever be wrong.

So the list ViewModel loses almost everything:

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

Gone: `PostListUiState`, `PostListEvent`, `PostListSideEffect`, `handleEvent`. Left: one input, one output, one transform. The screen no longer takes `postListUiState` at all — and that's how you should measure a ViewModel: **by the number of parameters its screen needs**.

The `debounce` + `flatMapLatest` is also why the query lives here and not in the `TextField`'s local state: typing is a stream, and streams belong in the ViewModel. We pick that thread up in [Part 5](/blog/12-coroutines-flow-in-a-real-app).

---

## Improve #2 — a real state machine for the detail screen

What the detail ViewModel does today:

```kotlin
fun fetchPost(postId: Int) {
    viewModelScope.launch {
        _postDetailUiState.update { it.copy(isLoading = true) }
        val result = repository.fetchPost(postId).onSuccess { post ->
            _postDetailUiState.update { it.copy(isLoading = false, post = post) }
        }.onFailure {
            // TODO: show snackbar
            println("fetch failed")
        }
    }
}
```

Three problems in nine lines: `println` as error handling, `isLoading` left stuck at `true` on failure (because `onFailure` never resets it), and a sentinel `PostDto(id = -1, title = "", body = "")` standing in for "no post yet".

The state type is the fix. When states are mutually exclusive, model them as mutually exclusive:

```kotlin
// ui/screen/detail/PostDetailUiState.kt
@Immutable
sealed interface PostDetailUiState {
    data object Loading : PostDetailUiState
    data class Success(val post: PostDto) : PostDetailUiState
    data class Error(val message: String, val canRetry: Boolean) : PostDetailUiState
}
```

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

sealed interface PostDetailEffect {
    data class ShowSnackbar(val message: String) : PostDetailEffect
    data class ReportError(val throwable: Throwable) : PostDetailEffect
}
```

Four things worth pointing out, because each is a bug class:

**`isLoading` and `error` can no longer contradict each other.** With a sealed type, "loading and failed at the same time" is unrepresentable. That whole family of UI glitches disappears at compile time.

**The `println` became a typed effect.** `ShowSnackbar` is something a test can assert on; a log line is not. `ReportError` is kept separate from `ShowSnackbar` on purpose — telemetry and user messaging have different audiences and different policies.

**Private `_uiState`, private `_effects`.** The project exposed `val _postDetailSideEffect = Channel<...>()` publicly. That doesn't leak a mutable flow, but it does invite `viewModel._postDetailSideEffect.send(...)` from a screen. A leading underscore means private everywhere in Kotlin — make it private.

**The state starts as `Loading`, never as an empty success.** No sentinel, no `EMPTY`, no `id = -1`. `Success` can only exist with a real post.

---

## Improve #3 — consume the effect once, at the edge

A `Channel` is only half of a side effect; the other half is consuming it exactly once. That belongs at the screen boundary, in `LaunchedEffect`:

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

Why `Channel` and not `SharedFlow`? A `Channel` with `receiveAsFlow()` delivers each element to exactly one collector and **holds** it until someone takes it. A `SharedFlow` with `replay = 0` drops anything emitted while the screen is in the background — which is exactly how you get "the snackbar for the failed request never appeared". If you prefer `SharedFlow`, use `replay = 1` with `onBufferOverflow = BufferOverflow.DROP_OLDEST` and accept that a rotation replays the last effect.

And look at the screen signature: `PostDetailScreen(uiState, onRetry)`. No `navController`, no `viewModel` — a pure function of state plus one lambda, which is what makes it previewable and screenshot-testable.

---

## Improve #4 — `@Immutable` is not decoration

Both state types above are annotated. Compose treats a class as *stable* if its `val` properties are stable; `List<T>` is not, because a `List` could be an `ArrayList` someone mutates later. An unstable parameter makes the whole composable **unskippable**: every parent recomposition re-executes it, even when nothing changed.

Three ways to earn stability back, in order of preference:

```kotlin
// 1. Annotate when you know the class is immutable by construction
@Immutable
data class PostDetailUiState(val post: PostDto, val relatedIds: List<Int>)

// 2. Keep collections out of UI state, or use persistent ones
@Immutable
data class PostListUiState(val posts: ImmutableList<PostDto>)   // kotlinx.collections.immutable

// 3. Make the lambda parameters stable too
@Composable
fun PostListScreen(
    uiState: PostListUiState,     // stable
    onPostTapped: (Int) -> Unit,  // stable if it doesn't capture unstable values
)
```

The rule that matters: `@Immutable` is a *promise*. Put it on a class with a `var` or a mutable list and you've told Compose a lie, which shows up as stale UI that doesn't update — the worst possible failure mode. When in doubt, use `@Stable` on a class with observable behavior, `@Immutable` only on genuine value types.

---

## Improve #5 — the ViewModel test you can actually write

The reason `println` and `navController.navigate()` in a screen are expensive is that neither can be asserted on. Everything above is testable in plain JVM Kotlin — no emulator, no Robolectric:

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

Two things to notice. `SavedStateHandle(mapOf("postId" to 1))` — because the ViewModel reads the route itself (Part 1), it needs no Compose to construct. And `vm.effects.toList(...)` collects the channel into a list, which is the only way to assert "an effect was emitted exactly once".

If your ViewModel still takes its `postId` from a `LaunchedEffect`, both tests become instrumented tests. That's the real cost of the pattern, and it's why I moved the argument into `SavedStateHandle`.

---

## The checklist I run on every ViewModel

1. **One source of truth.** If a `PagingData` or a Room `Flow` already carries the data, the `UiState` doesn't copy it.
2. **Mutually exclusive states are sealed.** `Loading` / `Success(data)` / `Error(message, canRetry)` beats `isLoading + error + data` every time.
3. **No sentinels.** `data: T?` or a sealed state — never `T.EMPTY` with a fake id.
4. **Events go in, effects come out.** `fun onX()` for intent; `Flow<Effect>` for navigate/snackbar/telemetry.
5. **`_state` is private, `state` is public and read-only** (`asStateFlow()`, not `MutableStateFlow`).
6. **`Channel(BUFFERED)` + `receiveAsFlow()`** for one-shot effects, consumed in exactly one `LaunchedEffect`.
7. **No `println`, no `TODO()`, no empty `when` branches.** An unimplemented branch is a silent bug with a comment.
8. **Arguments from `SavedStateHandle.toRoute()`**, so the ViewModel needs no Compose to construct.
9. **UI state is `@Immutable`** and holds no mutable lists.
10. **A JVM test per state transition**, plus one asserting the emitted effect.

Next: [Part 5 — Coroutines & Flow in a Real App](/blog/12-coroutines-flow-in-a-real-app), where the `catch (e: Exception)` sitting under every repository in this project finally gets dealt with.
