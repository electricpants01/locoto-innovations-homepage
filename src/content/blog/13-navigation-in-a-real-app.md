---
title: "Navigation in a Real App: Type-Safe Routes Without Leaking the Controller"
description: "Type-safe routes are the easy half of Compose Navigation. The hard half is who owns the NavController, what happens on process death, and why passing it into every screen makes your app untestable. A real app, refactored."
date: 2026-12-07
author: "Christian Torrico"
image: "https://images.unsplash.com/photo-1524661135-423995f22d0b?auto=format&fit=crop&w=800&q=80"
tags: ["Android", "Navigation", "Compose", "Architecture", "Kotlin"]
---

Navigation is the part of a Compose app that ages worst. Type-safe routes killed the string-formatting era ("`user/{userId}/detail?tab={tab}`", plus the three `Uri.encode` calls you forgot), but they didn't touch the architectural question underneath: **who owns the back stack, and how does a screen get a user action out of itself without knowing where it's going?**

The last part of the [Real Android series](/blog/08-hilt-in-a-real-app). This project is in better shape here than anywhere else — it's already on type-safe routes. What it gets wrong is ownership.

---

## The code, as it exists

```kotlin
// MainActivity.kt
@AndroidEntryPoint
class MainActivity : ComponentActivity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        enableEdgeToEdge()
        setContent {
            TestDaggerHiltTheme {
                val navController = rememberNavController()
                NavHost(
                    navController = navController,
                    startDestination = PostListNavigation
                ) {
                    postListScreen(navController = navController)
                    postDetailScreen(navController = navController)
                }
            }
        }
    }
}
```

```kotlin
// ui/screen/list/PostListNavigation.kt
@Serializable
data object PostListNavigation

fun NavController.navigateToPostListNavigation(navOptions: NavOptions? = null) {
    navigate(PostListNavigation, navOptions = navOptions)
}

fun NavGraphBuilder.postListScreen(navController: NavController) {
    composable<PostListNavigation> { backStackEntry ->
        val postListViewModel: PostListViewModel = hiltViewModel()
        val postListUiState by postListViewModel.postUiState.collectAsStateWithLifecycle()

        Scaffold(modifier = Modifier.fillMaxSize()) { innerPadding ->
            PostListScreen(
                modifier = Modifier.padding(innerPadding),
                postListUiState = postListUiState,
                postListPagingData = postListViewModel.postListPagingData,
                onPostTapped = { postId -> navController.navigateToPostDetail(postId = postId) }
            )
        }
    }
}
```

```kotlin
// ui/screen/detail/PostDetailNavigation.kt
@Serializable
data class PostDetailNavigation(val postId: Int)

fun NavController.navigateToPostDetail(postId: Int, navOptions: NavOptions? = null) {
    navigate(PostDetailNavigation(postId = postId), navOptions)
}

fun NavGraphBuilder.postDetailScreen(navController: NavController) {
    composable<PostDetailNavigation>() { backStackEntry ->
        val route = backStackEntry.toRoute<PostDetailNavigation>()
        val viewmodel: PostDetailViewModel = hiltViewModel()
        /* LaunchedEffect { viewmodel.handleEvent(InitContent(route.postId)) } */
        /* Scaffold { PostDetailScreen(...) } */
    }
}
```

**What's genuinely good** and worth copying: `@Serializable data object PostListNavigation` as the start destination, `composable<PostDetailNavigation>` instead of `composable("detail/{id}")`, `toRoute<T>()` inside the destination instead of parsing `backStackEntry.arguments`, and `navigate(PostDetailNavigation(postId))` with no string concatenation. That's the modern correct shape, and most codebases are still a major version behind it.

**What's wrong** is everything around it: the controller is passed *into* every destination builder, each destination builds its own `Scaffold`, and `MainActivity` is the composition root.

---

## Improve #1 — hoist the graph out of the Activity

`MainActivity` should know two things: apply the theme, host the graph. Nothing about destinations.

```kotlin
// ui/navigation/AppNavHost.kt
@Composable
fun AppNavHost(
    navController: NavHostController = rememberNavController(),
    startDestination: Any = PostListNavigation,
    modifier: Modifier = Modifier,
) {
    NavHost(
        navController = navController,
        startDestination = startDestination,
        modifier = modifier,
    ) {
        postListScreen(navController)
        postDetailScreen(navController)
    }
}
```

```kotlin
// MainActivity.kt
@AndroidEntryPoint
class MainActivity : ComponentActivity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        enableEdgeToEdge()
        setContent {
            TestDaggerHiltTheme {
                AppNavHost(modifier = Modifier.fillMaxSize())
            }
        }
    }
}
```

Beyond tidiness: a graph defined inside an Activity can only be tested in an Activity. Once it's a composable taking a `NavHostController`, a `TestNavHostController` can drive it in an instrumentation test.

While you're here, fix the duplicated scaffolding. Both destinations call `Scaffold`, which means nested scaffolds the moment you add a shared top bar or a bottom bar. One scaffold at the graph level:

```kotlin
@Composable
fun AppNavHost(
    navController: NavHostController = rememberNavController(),
    startDestination: Any = PostListNavigation,
) {
    Scaffold { padding ->
        NavHost(
            navController = navController,
            startDestination = startDestination,
            modifier = Modifier.padding(padding),
        ) {
            postListScreen(navController)
            postDetailScreen(navController)
        }
    }
}
```

Progressively, the top bar belongs here too — driven by the current destination, not by each screen.

---

## Improve #2 — screens take lambdas, not the `NavController`

This is the change that cascades through the codebase:

```kotlin
fun NavGraphBuilder.postListScreen(navController: NavController) { ... }
```

Passing the controller in means the destination builder — and therefore the screen's API — knows about navigation. Every screen can then navigate anywhere, and nothing stops a "detail" screen from pushing the list onto itself. It also makes `PostListScreen` impossible to preview: its lambda captures a controller that doesn't exist in a preview.

Pass *what the screen can do*, not the tool it uses:

```kotlin
// ui/screen/list/PostListRoute.kt
@Composable
fun PostListRoute(
    onPostClick: (Int) -> Unit,
    viewModel: PostListViewModel = hiltViewModel(),
) {
    val items = viewModel.posts.collectAsLazyPagingItems()

    PostListScreen(
        items = items,
        onPostClick = onPostClick,
    )
}
```

```kotlin
// ui/screen/list/PostListScreen.kt — pure, previewable, testable
@Composable
fun PostListScreen(
    modifier: Modifier = Modifier,
    items: LazyPagingItems<PostDto>,
    onPostClick: (Int) -> Unit,
) { /* no NavController import in this file */ }
```

And the graph maps intent to destination:

```kotlin
fun NavGraphBuilder.postListScreen(navController: NavController) {
    composable<PostListNavigation> {
        PostListRoute(
            onPostClick = { postId -> navController.navigate(PostDetailNavigation(postId)) },
        )
    }
}
```

The rule I check in review: **`grep -r "NavController" app/src/main/java/**/screen` returns nothing.** Imports are a dependency graph, and this one keeps features from depending on routing.

Notice `postListUiState` also vanished from the screen's parameters — that was the dead state from [Part 4](/blog/11-mvvm-in-a-real-app). Screens with two parameters instead of five are what you get after fixing the ViewModel first.

---

## Improve #3 — arguments belong to the ViewModel, not the composable

The project does this:

```kotlin
composable<PostDetailNavigation>() { backStackEntry ->
    val route = backStackEntry.toRoute<PostDetailNavigation>()
    val viewmodel: PostDetailViewModel = hiltViewModel()
    LaunchedEffect(Unit) {
        viewmodel.handleEvent(PostDetailEvent.InitContent(postId = route.postId))
    }
```

It works, and it has two hidden costs:

**Process death.** After the system kills the process and restores the back stack, the destination recomposes and `LaunchedEffect(Unit)` fires again — refetching. Usually fine. But anything *already in state* (page 4 of the list, a draft comment) is gone, because it lived in the ViewModel and not in `SavedStateHandle`. Reading the argument in the ViewModel constructor means the ViewModel is created *with* its argument, from the saved state, in the right order.

```kotlin
@HiltViewModel
class PostDetailViewModel @Inject constructor(
    private val repository: PostDetailRepository,
    savedStateHandle: SavedStateHandle,
) : ViewModel() {

    private val postId: Int = savedStateHandle.toRoute<PostDetailNavigation>().postId

    init { load() }
}
```

**Testability.** `SavedStateHandle(mapOf("postId" to 1))` builds the ViewModel in a unit test. A `LaunchedEffect` makes it an instrumentation test.

One constraint that catches people out: type-safe arguments must be types `Bundle` can hold — primitives, `String`, `Parcelable`, `Serializable`, enums and `List` of those. A custom class needs `@Parcelize`. If you find yourself wanting to pass a `PostDto` through the route, the id is the route and the repository is the source of truth — otherwise you've made the route a cache with no invalidation.

---

## Improve #4 — be explicit about back-stack semantics

`navigate(PostDetailNavigation(postId), navOptions)` — with a `NavOptions` parameter nobody passes — is the signature in this project. The default behaviour is "push and grow", which is right for a detail screen and wrong for almost everything else. The four patterns I use:

| Intent | Call |
|---|---|
| Push a detail screen | `navigate(PostDetailNavigation(id))` — nothing else needed |
| Go back | `navController.popBackStack()` (or the system back gesture) |
| Replace (login → home, no way back) | `navigate(Home) { popUpTo<Login> { inclusive = true } }` |
| Tab switch (keep each tab's state) | `setLaunchSingleTop(true)` + `setRestoreState(true)` + `popUpTo(startId) { saveState = true }` |

The login-to-home one is the classic bug: skip `popUpTo` and the back gesture from home takes the user back to the login screen they just completed.

The DSL versions of `popUpTo` take a type parameter, which is why I'd write them in new code:

```kotlin
navController.navigate(Home) {
    popUpTo<Login> { inclusive = true }
}
```

That survives a route rename; `popUpTo(R.id.login)` does not.

---

## Improve #5 — deep links are almost free once routes are typed

This is the payoff for the `@Serializable` data class: a deep link maps URL segments onto constructor properties.

```xml
<!-- AndroidManifest.xml, inside the activity -->
<intent-filter android:autoVerify="true">
    <action android:name="android.intent.action.VIEW" />
    <category android:name="android.intent.category.DEFAULT" />
    <category android:name="android.intent.category.BROWSABLE" />
    <data android:scheme="https" android:host="locotoinnovations.com" android:pathPrefix="/posts" />
</intent-filter>
```

```kotlin
fun NavGraphBuilder.postDetailScreen(navController: NavController) {
    composable<PostDetailNavigation>(
        deepLinks = listOf(
            navDeepLink<PostDetailNavigation>(basePath = "https://locotoinnovations.com/posts")
        ),
    ) {
        PostDetailRoute(onBack = { navController.popBackStack() })
    }
}
```

`https://locotoinnovations.com/posts/42` now opens `PostDetailNavigation(postId = 42)` — no manual parsing, no `Uri.decode`, no `arguments?.getString("id")`. `basePath` must be absolute, and the route's property names become the path segment names.

Test it without a browser:

```bash
adb shell am start -a android.intent.action.VIEW -d "https://locotoinnovations.com/posts/42"
```

Then press back. If the list screen isn't behind the detail screen, you have no synthetic back stack — that's what deep-link handling on the graph gives you, and it's the difference between "deep links work" and "deep links work in the demo".

---

## Improve #6 — nested graphs keep features independent

Two destinations don't need a graph. Six destinations across three features do:

```kotlin
@Serializable data object PostGraph
@Serializable data object PostListNavigation
@Serializable data class PostDetailNavigation(val postId: Int)

fun NavGraphBuilder.appGraph() {
    navigation<PostGraph>(startDestination = PostListNavigation) {
        postListScreen()
        postDetailScreen()
    }
    navigation<ProfileGraph>(startDestination = ProfileNavigation) {
        profileScreen()
    }
}
```

A nested graph buys three things: `popUpTo<PostGraph>` clears an entire feature in one call, the graph can move into its own Gradle module when the app grows, and a bottom-nav `saveState`/`restoreState` pair works per graph instead of per screen.

---

## Improve #7 — test the back stack

```kotlin
@HiltAndroidTest
class AppNavHostTest {

    @get:Rule(order = 0) val hiltRule = HiltAndroidRule(this)
    @get:Rule(order = 1) val composeRule = createComposeRule()

    private val navController = TestNavHostController(
        InstrumentationRegistry.getInstrumentation().targetContext
    ).apply { navigatorProvider.addNavigator(ComposeNavigator()) }

    @Before
    fun setUp() {
        hiltRule.inject()
        composeRule.setContent { AppNavHost(navController = navController) }
    }

    @Test
    fun `tapping a post pushes the detail destination`() {
        composeRule.onNodeWithText("Title: sunt aut facere").performClick()

        val route = navController.currentBackStackEntry!!.toRoute<PostDetailNavigation>()
        assertEquals(1, route.postId)          // typed argument, survive a route rename
    }

    @Test
    fun `back from detail returns to the list`() {
        composeRule.onNodeWithText("Title: sunt aut facere").performClick()
        navController.popBackStack()

        composeRule.onNodeWithTag("post-list").assertExists()
    }
}
```

Note what the first test does *not* do: it doesn't assert on a route string like `"PostDetailNavigation"`. With type-safe routes the destination's `route` is the fully-qualified serial name, which is an implementation detail you'd be pinning in a test — `toRoute<T>()` asserts on the argument you actually care about.

With a `TestNavHostController` you can skip the Activity entirely: `createComposeRule()` + `AppNavHost(navController = testNavController)`, then assert on `currentBackStackEntry` and `previousBackStackEntry` directly. That's the only reliable way to prove a `popUpTo` did what you meant — visually inspecting the back gesture doesn't scale past two screens.

---

## The checklist I run on every nav graph

1. **Routes are `@Serializable`** `data object` / `data class` — no string routes, no `Uri.encode`.
2. **`AppNavHost` is a composable**, not code inlined in the Activity, and takes a `NavHostController` so tests can inject one.
3. **One `Scaffold` at the graph level**, not one per destination.
4. **No `NavController` inside a `screen` package.** Screens take `onX: () -> Unit` lambdas.
5. **Route arguments read in the ViewModel** via `SavedStateHandle.toRoute()`, so process death restores them in order.
6. **Only `Bundle`-able argument types**, ids over objects.
7. **`popUpTo` for replace-style navigation** (login → home), `saveState`/`restoreState` for tabs.
8. **Deep links declared with `navDeepLink<T>(basePath = ...)`** and verified with `adb shell am start`.
9. **Nested graphs once a feature has more than two destinations.**
10. **A `TestNavHostController` test per critical transition** — the back stack is app behaviour, not plumbing.

---

## That's the series

Six parts, one small app, and nothing invented for the posts — every bug in this series is one I shipped first.

1. [Hilt in a Real App](/blog/08-hilt-in-a-real-app) — modules, scopes, the KSP trap
2. [Retrofit in a Real App](/blog/09-retrofit-in-a-real-app) — DTOs, typed errors, interceptors
3. [Paging 3 in a Real App](/blog/10-paging-3-in-a-real-app) — keys, config, load states
4. [MVVM in a Real App](/blog/11-mvvm-in-a-real-app) — one source of truth, events, side effects
5. [Coroutines & Flow in a Real App](/blog/12-coroutines-flow-in-a-real-app) — cancellation, dispatchers, one-shot events
6. Navigation in a Real App — this post

If you take one thing away: **the interesting bugs are never in the feature code, they're in the seams.** Cancellation at the repository boundary, keys at the paging boundary, arguments at the navigation boundary, effects at the ViewModel boundary. Every part of this series is one of those seams, and every fix was smaller than the bug it removed.

Keep the [Kotlin cheat sheet](/blog/07-kotlin-cheat-sheet) open while you refactor — `mapNotNull`, `getOrPut` and `coerceIn` do a lot of the cleanup for you.
