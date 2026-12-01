---
title: "Paging 3 in a Real App: Keys, Config and Load States"
description: "Learn Paging 3 properly: the key→page mental model, how to keep pagination arithmetic in one place, why refresh jumps to the top, the PagingConfig values that actually matter, and how to turn LoadState into a single UI state you can test."
date: 2026-12-04
author: "Christian Torrico"
image: "https://images.unsplash.com/photo-1484417894907-623942c8ee29?auto=format&fit=crop&w=800&q=80"
tags: ["Android", "Paging 3", "Pagination", "Kotlin", "Architecture"]
---

Pagination looks like a solved problem until you watch a real user scroll. Then you find out whether your keys are consistent, whether refresh resets to the right page, and whether an error on page 7 kills the whole list or just the footer.

Part 3 of the [Real Android series](/blog/08-hilt-in-a-real-app). The app is a posts list against `jsonplaceholder`, a page at a time, with a detail screen on tap. Paging 3 does the heavy lifting — but only if you understand what it's asking your `PagingSource` for.

## What you'll learn

- The **key → page** model: what Paging calls, what it passes you, and what you must return
- Why `prevKey`/`nextKey` must derive from **`params.loadSize`** and nothing else
- How `getRefreshKey` decides where a pull-to-refresh lands (and why lists jump to the top)
- The four **`PagingConfig`** values that actually change behaviour — including the one that prevents OOM
- How to collapse `LoadState` into one sealed UI state instead of four `when` branches
- How to **test the key math** with `TestPager`, since nobody scrolls to page 12 by hand
- When the local database should become the source of truth (`RemoteMediator`)

---

## The mental model: a PagingSource is a function from key to page

Before any code, the model. Paging 3 calls your source three times per list:

| Call | `params.key` | You return |
|---|---|---|
| Initial load | `null` | `Page(prevKey = null, nextKey = <next>)` |
| Append | the last `nextKey` | `Page(prevKey = <back>, nextKey = <further>)` |
| Prepend | the first `prevKey` | `Page(prevKey = <back>, nextKey = <forward>)` |

The key is **your** type. In this app it's the offset (`0`, `5`, `10`…), which is why the key type is `Int` and the API takes `_start`/`_limit`. Paging never inspects the key — it just remembers the values you handed it and passes them back.

Two invariants make the whole thing work:

1. **`nextKey` is derived from the same quantity that produced this page's start** — not from `data.size`, not from a second constant.
2. **The key survives refresh** — `getRefreshKey` must return a key that loads a page containing the item the user was looking at.

Break either and you get duplicates, gaps, or a list that jumps to the top on refresh — silently, with no exception and no log.

---

## A first PagingSource

Here's the version that gets a list on screen. It works, and it's the version most tutorials stop at:

```kotlin
class PostListPagingSource(
    private val postService: PostService,
    private val pageSize: Int,
) : PagingSource<Int, PostDto>() {

    override fun getRefreshKey(state: PagingState<Int, PostDto>): Int? {
        val anchorPosition = state.anchorPosition ?: return null
        val anchorPage = state.closestPageToPosition(anchorPosition) ?: return null
        return anchorPage.prevKey?.plus(pageSize) ?: anchorPage.nextKey?.minus(pageSize)
    }

    override suspend fun load(params: LoadParams<Int>): LoadResult<Int, PostDto> {
        val start = params.key ?: STARTING_OFFSET
        return try {
            val posts = postService.fetchPosts(start = start, limit = params.loadSize)
                .map { it.toPostDto() }

            LoadResult.Page(
                data = posts,
                prevKey = if (start == STARTING_OFFSET) null else (start - pageSize).coerceAtLeast(0),
                nextKey = if (posts.isEmpty()) null else start + posts.size
            )
        } catch (ex: Exception) {
            LoadResult.Error(ex)
        }
    }

    companion object {
        const val STARTING_OFFSET = 0
    }
}
```

Wired up by the repository:

```kotlin
override fun fetchPostsPagination(): Flow<PagingData<PostDto>> =
    Pager(
        config = PagingConfig(
            pageSize = 5,
            prefetchDistance = 1,
            initialLoadSize = 5,
            enablePlaceholders = false,
        ),
        pagingSourceFactory = { PostListPagingSource(postService, pageSize = 5) }
    ).flow
```

Read `load` closely and count the quantities used in the key math: `params.loadSize` for the request, `pageSize` for `prevKey`, `posts.size` for `nextKey`. Three different numbers that happen to agree — today — because `initialLoadSize = PAGE_SIZE` and the API honours `_limit` exactly. The rest of this post is about making that agreement structural instead of accidental.

---

## One source of truth for the page arithmetic

Change any one of those three numbers and the key math silently breaks. Three examples:

- **Drop `initialLoadSize = PAGE_SIZE`.** The default is `3 × pageSize`, so the first load returns 15 items and `nextKey = 15` — but `prevKey` for that page works out to `15 - 5 = 10`. Prepend lands on a page that overlaps the first one.
- **Point the app at an API that caps `_limit` at 10.** `posts.size` is 10 while `start` advances by 10, but `prevKey` still subtracts `pageSize`. Duplicates again.
- **Bump `PAGE_SIZE` to 20 without touching `initialLoadSize`.** Same class of bug, one config line away.

The fix is to stop keeping three numbers. Paging already told you how much it wants — `params.loadSize`:

```kotlin
override suspend fun load(params: LoadParams<Int>): LoadResult<Int, PostDto> {
    val start = params.key ?: STARTING_OFFSET
    return try {
        val posts = postService.fetchPosts(start = start, limit = params.loadSize)
            .map { it.toPostDto() }

        LoadResult.Page(
            data = posts,
            prevKey = if (start <= STARTING_OFFSET) null else start - params.loadSize,
            nextKey = if (posts.size < params.loadSize) null else start + posts.size,
        )
    } catch (e: CancellationException) {
        throw e
    } catch (e: IOException) {
        LoadResult.Error(PageError.Network(e))
    } catch (e: HttpException) {
        LoadResult.Error(PageError.Http(e.code()))
    }
}
```

There is now exactly one number: `params.loadSize`. Everything else derives from it.

The `nextKey` line also changed meaning. `if (posts.size < params.loadSize) null` is the "this is the last page" signal. Stopping only on a completely *empty* page costs one extra request at the end of every list — and against an API that 404s on an out-of-range offset, it costs you an error footer under a perfectly good list.

Two smaller things in that catch block worth copying: `CancellationException` is rethrown (scrolling away cancels a load, and a cancelled load is not a page error), and the failure is wrapped in a typed error so the footer can decide between "retry" and "you're offline".

---

## `getRefreshKey`: refresh must stay where you are

```kotlin
override fun getRefreshKey(state: PagingState<Int, PostDto>): Int? {
    val anchorPosition = state.anchorPosition ?: return null
    val anchorPage = state.closestPageToPosition(anchorPosition) ?: return null
    return anchorPage.prevKey?.plus(pageSize) ?: anchorPage.nextKey?.minus(pageSize)
}
```

The logic is right; the `pageSize` it adds and subtracts is a fourth copy of the same number, held in a constructor that can be built with a different value than the `PagingConfig` driving it. `PagingState` already knows the config:

```kotlin
override fun getRefreshKey(state: PagingState<Int, PostDto>): Int? {
    val anchor = state.anchorPosition ?: return null
    val page = state.closestPageToPosition(anchor) ?: return null
    return page.prevKey?.plus(state.config.pageSize)
        ?: page.nextKey?.minus(state.config.pageSize)
}
```

Now `PostListPagingSource(postService)` takes one dependency and can't disagree with the `Pager` that created it.

What the function actually does, if it's still fuzzy: when the user pulls to refresh from item #27, Paging has thrown the pages away and needs to know where to *start again* so item #27 stays on screen. `anchorPosition` is 27, `closestPageToPosition` finds the page it lived in, and `prevKey + pageSize` reconstructs that page's starting key. Return `null` and you send the user to the top — which is why so many apps "refresh to the beginning".

---

## `PagingConfig`: the values that matter

```kotlin
PagingConfig(
    pageSize = 5,
    prefetchDistance = 1,
    initialLoadSize = 5,
    enablePlaceholders = false,
)
```

None of those numbers are wrong, but three defaults are doing important work invisibly:

```kotlin
PagingConfig(
    pageSize = 20,
    prefetchDistance = 5,          // start loading ~5 items before the edge
    initialLoadSize = 60,          // 3 × pageSize: first paint fills the screen
    maxSize = 200,                 // hard cap on the in-memory window
    enablePlaceholders = false,    // required for count-based UI
    jumpThreshold = 40,            // how far a fling may jump before trimming
)
```

**`maxSize`.** Unset, it's `Int.MAX_VALUE` — every page the user ever scrolls past stays in memory. On an image list that's your OOM fifteen minutes into scrolling. Set it to ten pages and Paging evicts behind you.

**`initialLoadSize` must be a multiple of `pageSize`.** The key math above depends on it, and `3 × pageSize` is the default for a good reason: a phone screen shows more than one page, so loading exactly one page guarantees a visible stutter on first paint.

**`enablePlaceholders = false`** is a UI decision, not a performance one. With placeholders `true`, `items[i]` can be `null` and you must render a skeleton of the correct size. With `false`, `itemCount` is only as large as what's loaded — which is what a defensive `items[index] ?: return@items` is already assuming.

`pageSize = 5` is also too small in practice: every page is a network round trip, so five items means the user hits the loading footer every couple of seconds. 20 is where I start and tune from.

---

## From `LoadState` to one `UiState`

Paging exposes three independent load states — `refresh`, `append`, `prepend` — and every paginated screen has to deal with all of them. The version most of us write first is a `when` over the combinations:

```kotlin
when {
    items.loadState.refresh is LoadState.Loading && items.itemCount == 0 -> { /* spinner */ }
    items.loadState.refresh is LoadState.Error && items.itemCount == 0 -> { /* error + retry */ }
    items.itemCount == 0 && items.loadState.refresh is LoadState.NotLoading -> { /* empty */ }
    else -> LazyColumn { /* items */ }
}
```

It renders, and it has two costs. The conditions get copy-pasted into every paginated screen you write. And one combination is silently missing: a *refresh error while items exist* falls through to `else`, so the user stares at a stale list with no indication that their pull-to-refresh failed.

Map the load state once, then let the screen `when` over a sealed type:

```kotlin
// ui/screen/list/ListUiState.kt
sealed interface ListUiState {
    data object FullScreenLoading : ListUiState
    data class FullScreenError(val message: String, val canRetry: Boolean) : ListUiState
    data object Empty : ListUiState
    data object Content : ListUiState
}

fun LazyPagingItems<PostDto>.toUiState(): ListUiState {
    val refresh = loadState.refresh
    return when {
        refresh is LoadState.Loading && itemCount == 0 -> ListUiState.FullScreenLoading

        refresh is LoadState.Error && itemCount == 0 -> ListUiState.FullScreenError(
            message = refresh.error.toUserMessage(),
            canRetry = refresh.error.isRetryable(),
        )

        refresh !is LoadState.Loading && itemCount == 0 -> ListUiState.Empty

        else -> ListUiState.Content
    }
}
```

The screen becomes readable, and the *append* states stay where they belong — inside the list, as a footer:

```kotlin
@Composable
fun PostListScreen(
    pagingData: Flow<PagingData<PostDto>>,
    onPostTapped: (Int) -> Unit,
) {
    val items = pagingData.collectAsLazyPagingItems()

    when (val state = items.toUiState()) {
        ListUiState.FullScreenLoading ->
            Box(Modifier.fillMaxSize(), Alignment.Center) { CircularProgressIndicator() }

        is ListUiState.FullScreenError ->
            ErrorPane(state = state, onRetry = items::retry, modifier = Modifier.fillMaxSize())

        ListUiState.Empty ->
            Box(Modifier.fillMaxSize(), Alignment.Center) { Text("No posts yet") }

        ListUiState.Content ->
            PostList(items = items, onPostTapped = onPostTapped)
    }
}
```

```kotlin
@Composable
private fun PostList(
    items: LazyPagingItems<PostDto>,
    onPostTapped: (Int) -> Unit,
) {
    LazyColumn(Modifier.fillMaxSize()) {
        items(
            count = items.itemCount,
            key = items.itemKey { it.id },          // stable keys: no flicker on refresh
        ) { index ->
            val post = items[index] ?: return@items // placeholders are off, but be safe
            PostCard(post = post, onClick = { onPostTapped(post.id) })
        }

        item {
            when (items.loadState.append) {
                is LoadState.Loading -> FooterSpinner()
                is LoadState.Error -> FooterRetry(onRetry = items::retry)
                is LoadState.NotLoading -> Unit
            }
        }
    }
}
```

Three details that make this pleasant to use:

**`items.itemKey { it.id }`** is the one line that stops the whole list flickering on refresh. Paging re-emits items when a page reloads; without stable keys Compose rebuilds every row and your scroll position jumps.

**`items::retry`** — a method reference on `LazyPagingItems` retries whichever load failed, refresh or append. Passing that down keeps the retry mechanism inside the Paging layer instead of hoisting an `isRetrying` flag into the ViewModel.

**Pull-to-refresh needs a guard.** On Material3 1.3+, wrap the list in `PullToRefreshBox`:

```kotlin
PullToRefreshBox(
    isRefreshing = items.loadState.refresh is LoadState.Loading && items.itemCount > 0,
    onRefresh = items::refresh,
) {
    PostList(items = items, onPostTapped = onPostTapped)
}
```

That `itemCount > 0` is the part everyone forgets. Drop it and a first launch shows the pull-to-refresh spinner *and* the full-screen spinner at the same time.

---

## Test the key math

The bug class in this post is invisible to manual QA — you'd have to scroll to page 12, background the app, and come back. `paging-testing` turns it into a unit test:

```kotlin
class PostListPagingSourceTest {

    @Test
    fun `append uses loadSize and stops at the last page`() = runTest {
        val source = PostListPagingSource(FakePostService(total = 55))
        val pager = TestPager(config = PagingConfig(pageSize = 20, initialLoadSize = 20), source)

        val first = pager.refresh() as LoadResult.Page
        assertEquals(0, first.prevKey)          // nothing before the first page
        assertEquals(20, first.nextKey)

        val second = pager.append() as LoadResult.Page
        assertEquals(20, second.prevKey)        // symmetric with the first nextKey
        assertEquals(40, second.nextKey)
    }

    @Test
    fun `short page ends the pagination`() = runTest {
        val source = PostListPagingSource(FakePostService(total = 55))
        val pager = TestPager(PagingConfig(pageSize = 20, initialLoadSize = 20), source)

        pager.refresh()
        pager.append()                          // 40 items
        val last = pager.append() as LoadResult.Page

        assertEquals(15, last.data.size)
        assertNull(last.nextKey)                // 15 < loadSize → no more pages
    }
}
```

The second test is the one that catches the `nextKey = if (posts.isEmpty()) null` version: with 55 posts it returns a non-null `nextKey` on the last page, and the list keeps requesting offset 55 forever. `TestPager` runs the source without a `Pager`, a `ViewModel` or a `LazyColumn`, so these execute in milliseconds.

---

## When the local database becomes the source of truth

Everything so far pages over the network, which is correct until you need offline support. At that point the centre of gravity moves into Room ([Building Offline-First Android Apps with Room](/blog/05-room-offline-first)) and the `PagingSource` becomes a query instead of an API call:

```kotlin
@Dao
interface PostDao {
    @Query("SELECT * FROM posts ORDER BY id")
    fun pagingSource(): PagingSource<Int, PostEntity>
}
```

Then a `RemoteMediator` owns the network: it fetches a page, writes it to Room, and the `PagingSource` re-emits from the database. Paging stops caring where data came from, and the UI gets a cache for free.

The decision you make in `RemoteMediator` is `InitializeAction`:

```kotlin
override suspend fun initialize(): InitializeAction =
    if (isCacheFresh()) InitializeAction.SKIP_INITIAL_REFRESH
    else InitializeAction.LAUNCH_INITIAL_REFRESH
```

That's the whole trick to "open the app offline and still see something": skip the refresh when the cache is fresh, launch it when it isn't, and let Room feed the list either way. Wiring it properly needs the migration story from the Room post, so I'd treat it as the next step rather than the starting point — a `PagingSource` over an API is the simple version of this design, not the final one.

---

## Try it

1. **Force the bug.** Change `nextKey` back to `if (posts.size == 0) null`, run the second test above, and watch it fail. That's the whole class of pagination bugs in one assertion.
2. **Shrink the window.** Set `maxSize = 60` with `pageSize = 20`, scroll fast, and confirm the list still behaves — then remove `maxSize` and watch memory grow in the profiler.
3. **Break refresh.** Pull to refresh at item #30 with `getRefreshKey` returning `null`, then fix it and compare the scroll position.
4. **Add an empty state.** Point the repository at a query that returns nothing and confirm `ListUiState.Empty` renders instead of a spinner that never stops.

## The checklist I run on every paged screen

1. `load` derives `prevKey`/`nextKey` from `params.loadSize` — no constructor `pageSize`, no `data.size` in the key math.
2. `nextKey = null` when `data.size < params.loadSize`, so the last page doesn't re-request forever.
3. `getRefreshKey` uses `state.config.pageSize` and can reconstruct the anchor page.
4. `PagingConfig` sets `maxSize`, a `pageSize` of 20+, and `initialLoadSize` as a multiple of `pageSize`.
5. `catch (e: Exception)` never stands alone — `CancellationException` is rethrown, and IO/HTTP become distinct errors.
6. `LoadState` maps to one sealed UI state; refresh errors **and** append errors both get a retry path.
7. `items.itemKey { it.id }` on every LazyColumn.
8. Pull-to-refresh guarded with `itemCount > 0`.
9. `.cachedIn(viewModelScope)` on the `PagingData` flow, so a rotation doesn't refetch 12 pages.
10. A `TestPager` test for the append / end-of-list boundary.

Next: [Part 4 — MVVM in a Real App](/blog/11-mvvm-in-a-real-app), where this list gets a ViewModel that owns exactly one thing.
