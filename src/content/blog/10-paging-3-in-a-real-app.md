---
title: "Paging 3 in a Real App: Keys, Config and Load States"
description: "Pagination is where off-by-one bugs go to hide. A line-by-line look at a real PagingSource — the key math that silently breaks, the PagingConfig values nobody sets, and how to turn LoadState into one UiState instead of four branches."
date: 2026-12-04
author: "Christian Torrico"
image: "https://images.unsplash.com/photo-1484417894907-623942c8ee29?auto=format&fit=crop&w=800&q=80"
tags: ["Android", "Paging 3", "Pagination", "Kotlin", "Architecture"]
---

Pagination looks like a solved problem until you watch a real user scroll. Then you find out whether your keys are consistent, whether refresh resets to the right page, and whether an error on page 7 kills the whole list or just the footer.

Part 3 of the [Real Android series](/blog/08-hilt-in-a-real-app). The app is a posts list against `jsonplaceholder`, 5 items per page, a detail screen on tap. Everything below is the real `PagingSource` from that project — then the version I'd ship.

---

## The paging code, as it exists

```kotlin
// ui/screen/list/PostListPagingSource.kt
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
            val posts = withContext(Dispatchers.IO) {
                postService.fetchPosts(start = start, limit = params.loadSize).map { it.toPostDto() }
            }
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

```kotlin
// PostListRepositoryImpl
override fun fetchPostsPagination(): Flow<PagingData<PostDto>> =
    Pager(
        config = PagingConfig(
            pageSize = PAGE_SIZE,                 // 5
            prefetchDistance = PREFETCH_DISTANCE, // 1
            initialLoadSize = PAGE_SIZE,
            enablePlaceholders = false,
        ),
        pagingSourceFactory = { PostListPagingSource(postService = postService, pageSize = PAGE_SIZE) }
    ).flow
```

Memorise this shape, because it's the shape that *almost* works: it loads, it appends, it looks fine in a demo. Four things are wrong, and three of them only surface in week six.

---

## The mental model: a PagingSource is a function from key to page

Before the fixes, the model. Paging 3 asks your source three questions:

| Call | `params.key` | You return |
|---|---|---|
| Initial load | `null` | `Page(prevKey = null, nextKey = <next>)` |
| Append | the last `nextKey` | `Page(prevKey = <back>, nextKey = <further>)` |
| Prepend | the first `prevKey` | `Page(prevKey = <back>, nextKey = <forward>)` |

The key is **your** type. Here it's the offset (`0`, `5`, `10`…), which is why the key type is `Int` and the API takes `_start`/`_limit`. Two invariants make the whole thing work:

1. **`nextKey` is derived from the same quantity that produced this page's start** — not from `data.size`, not from a second constant.
2. **The key survives refresh** — `getRefreshKey` must return a key that loads a page containing the item the user was looking at.

Break either and you get duplicates, gaps, or a list that jumps to the top on refresh. Silently: no exception, no log.

---

## Improve #1 — one source of truth for the page arithmetic

Look at the three quantities inside `load`:

```kotlin
postService.fetchPosts(start = start, limit = params.loadSize)   // uses loadSize
prevKey = (start - pageSize).coerceAtLeast(0)                    // uses pageSize
nextKey = start + posts.size                                     // uses data.size
```

Three different numbers. Today they agree — `PostListRepositoryImpl` sets `initialLoadSize = PAGE_SIZE`, and `jsonplaceholder` honours `_limit` exactly, so `loadSize == pageSize == posts.size` on every page.

That agreement is a coincidence maintained by hand. Change any one of them and the key math breaks silently:

- Drop `initialLoadSize = PAGE_SIZE` → the default is `3 × pageSize`, the first load returns 15 items and `nextKey = 15`, but `prevKey` for that page works out to `15 - 5 = 10`. Prepend lands on a page that overlaps the first one.
- Point the app at an API that caps `_limit` at 10 → `posts.size` is 10 while `start` advances by 10, but `prevKey` still subtracts `pageSize`. Duplicates again.
- Someone bumps `PAGE_SIZE` to 20 without touching `initialLoadSize` → same bug class, one config line away.

The fix is to stop keeping three numbers:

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

There is now exactly one number: `params.loadSize`, the amount Paging actually asked for. Everything else derives from it.

The `nextKey` line also changed meaning. `if (posts.size < params.loadSize) null` is the "this is the last page" signal. The original only stopped when the page was completely *empty*, which costs one extra request at the end of every list — and against an API that 404s on an out-of-range offset, it costs you an error footer under a perfectly good list.

---

## Improve #2 — `getRefreshKey` needs the config, not a constructor copy

```kotlin
override fun getRefreshKey(state: PagingState<Int, PostDto>): Int? {
    val anchorPosition = state.anchorPosition ?: return null
    val anchorPage = state.closestPageToPosition(anchorPosition) ?: return null
    return anchorPage.prevKey?.plus(pageSize) ?: anchorPage.nextKey?.minus(pageSize)
}
```

The logic is right. The `pageSize` it adds and subtracts is not: it's a constructor parameter duplicating `PagingConfig.pageSize` — a fourth copy of the same number, in a class that can be constructed independently of the config driving it.

`PagingState` already knows the config:

```kotlin
override fun getRefreshKey(state: PagingState<Int, PostDto>): Int? {
    val anchor = state.anchorPosition ?: return null
    val page = state.closestPageToPosition(anchor) ?: return null
    return page.prevKey?.plus(state.config.pageSize)
        ?: page.nextKey?.minus(state.config.pageSize)
}
```

Now `PostListPagingSource(postService)` takes one dependency, and the class can't disagree with the `Pager` that created it.

What this function does, in case it's still fuzzy: when the user pulls to refresh from item #27, Paging has thrown the pages away and needs to know where to *start again* so item #27 stays on screen. `anchorPosition` is 27, `closestPageToPosition` finds the page it lived in, and `prevKey + pageSize` reconstructs that page's starting key. Return `null` and you silently send the user to the top — which is exactly what happens in most apps where "refresh jumps to the beginning".

---

## Improve #3 — the `PagingConfig` values nobody sets

```kotlin
PagingConfig(
    pageSize = 5,
    prefetchDistance = 1,
    initialLoadSize = 5,
    enablePlaceholders = false,
)
```

What's *missing* matters more than what's there:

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

Three deserve a sentence each:

**`maxSize`.** Unset, it's `Int.MAX_VALUE` — every page the user ever scrolls past stays in memory. On an image list that's your OOM fifteen minutes into scrolling. Set it to ten pages and Paging evicts behind you.

**`initialLoadSize` must be a multiple of `pageSize`.** The key math above depends on it, and `3 × pageSize` is the default for a reason: a phone screen shows more than one page, so loading exactly one page guarantees a visible stutter on first paint.

**`enablePlaceholders = false`** is correct here, and it's a UI decision: with placeholders `true`, `items[i]` can be `null` and you must render a skeleton of the right size. With `false`, `itemCount` is only as large as what's loaded — which is what the defensive `posts[index] ?: return@items` line was already assuming.

`pageSize = 5` is also just too small in practice. Every page is a network round trip, so five items means the user hits the loading footer every couple of seconds. 20 is where I start and tune from.

---

## Improve #4 — one `UiState`, not four `when` branches

This is the real UI cost of Paging, and the project pays it in full:

```kotlin
when {
    posts.loadState.refresh is LoadState.Loading && posts.itemCount == 0 -> { /* spinner */ }
    posts.loadState.refresh is LoadState.Error && posts.itemCount == 0 -> { /* error + retry */ }
    posts.itemCount == 0 && posts.loadState.refresh is LoadState.NotLoading -> { /* empty */ }
    else -> LazyColumn { /* items */ }
}
```

Four conditions, and every one of them gets repeated in every paginated screen you ever write. The combinations are also subtly wrong in the usual way: a *refresh error while items exist* falls through to `else`, so the user stares at a stale list with no indication that their pull-to-refresh failed.

Map the load states once, then let the screen `when` over a sealed type:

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

And the list itself, where the two details that make this pleasant live:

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

**`items.itemKey { it.id }`** is already in the project, and it's the one line that stops the whole list flickering on refresh. Paging re-emits items when a page reloads; without stable keys Compose rebuilds every row and your scroll position jumps.

**`items::retry`** — a method reference on `LazyPagingItems` retries whichever load failed, refresh or append. Passing that down keeps the retry mechanism inside the Paging layer instead of hoisting an `isRetrying` flag into the ViewModel.

If you're on Material3 1.3+, wrap the content in `PullToRefreshBox`:

```kotlin
PullToRefreshBox(
    isRefreshing = items.loadState.refresh is LoadState.Loading && items.itemCount > 0,
    onRefresh = items::refresh,
) {
    PostList(items = items, onPostTapped = onPostTapped)
}
```

The `itemCount > 0` guard is the part everyone forgets. Drop it and a first launch shows the pull-to-refresh spinner *and* the full-screen spinner at the same time.

---

## Improve #5 — test the key math, because nobody clicks that far

The bug class in this post is invisible to manual QA: you'd have to scroll to page 12, background the app, and come back. `paging-testing` makes it a unit test:

```kotlin
class PostListPagingSourceTest {

    private val service = FakePostService(pageSizeCap = 20)

    @Test
    fun `append uses loadSize and stops at the last page`() = runTest {
        val source = PostListPagingSource(service)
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

That second test is the one that would have caught the original `nextKey = if (posts.isEmpty()) null` logic: with 55 posts it returns a non-null `nextKey` on the last page, and the list keeps requesting offset 55 forever.

---

## Improve #6 — when the local database becomes the source of truth

Everything above pages over the network. That's correct until you need offline support, at which point pagination's centre of gravity moves into Room ([Building Offline-First Android Apps with Room](/blog/05-room-offline-first)) and the `PagingSource` becomes a query, not an API call:

```kotlin
@Dao
interface PostDao {
    @Query("SELECT * FROM posts ORDER BY id")
    fun pagingSource(): PagingSource<Int, PostEntity>
}
```

Then a `RemoteMediator` owns the network call: it fetches a page, writes it to Room, and the `PagingSource` re-emits from the database. You keep `RemoteMediator`'s `InitializeAction.LAUNCH_INITIAL_REFRESH` / `SKIP_INITIAL_REFRESH` decision (skip it when the cache is still fresh), and Paging stops caring where the data came from.

I won't fake a Room example here — the shape is in the Room post, and doing it properly needs the migration story. But it's worth knowing that a `PagingSource` over a network API is the *simple* version of this, not the final one.

---

## The checklist I run on every paged screen

1. `load` derives `prevKey`/`nextKey` from `params.loadSize` — no constructor `pageSize`, no `data.size` in the key math.
2. `nextKey = null` when `data.size < params.loadSize`, so the last page doesn't re-request forever.
3. `getRefreshKey` uses `state.config.pageSize` and can reconstruct the anchor page.
4. `PagingConfig` sets `maxSize`, a `pageSize` of 20+, and `initialLoadSize` as a multiple of `pageSize`.
5. `catch (e: Exception)` never stands alone — `CancellationException` is rethrown, and IO/HTTP become distinct `LoadResult.Error` values.
6. `LoadState` maps to one sealed UI state; refresh errors **and** append errors both get a retry path.
7. `items.itemKey { it.id }` on every LazyColumn.
8. Pull-to-refresh guarded with `itemCount > 0`.
9. `.cachedIn(viewModelScope)` on the `PagingData` flow, so a rotation doesn't refetch 12 pages.
10. A `TestPager` test for the append/end-of-list boundary — the only way to prove the key math.

Next: [Part 4 — MVVM in a Real App](/blog/11-mvvm-in-a-real-app), where `PostListViewModel` gets its state machine back.
