---
title: "Navigation in a Real App: Type-Safe Routes Without Leaking the Controller"
description: "Learn how to own a Compose navigation graph: type-safe routes, hoisting the NavHost out of the Activity, screens that take lambdas instead of a NavController, arguments that survive process death, back-stack semantics, deep links and back-stack tests."
date: 2026-12-07
author: "Christian Torrico"
image: "https://images.unsplash.com/photo-1524661135-423995f22d0b?auto=format&fit=crop&w=800&q=80"
tags: ["Android", "Navigation", "Compose", "Architecture", "Kotlin"]
---

Navigation is the part of a Compose app that ages worst. Type-safe routes killed the string-formatting era ("`user/{userId}/detail?tab={tab}`", plus the three `Uri.encode` calls you forgot), but they didn't touch the architectural question underneath: **who owns the back stack, and how does a screen get a user action out of itself without knowing where it's going?**

The last part of the [Real Android series](/blog/08-hilt-in-a-real-app). By now the app has a Hilt graph, a typed network layer, Paging, ViewModels that own their state and coroutines that cancel properly. Navigation is what wires those screens together — and it's the layer most likely to leak the framework into your feature code.

## What you'll learn

- Why `@Serializable` routes are the foundation, and what `composable<T>` + `toRoute<T>()` replace
- How to **hoist the graph** into an `AppNavHost` composable so it can be tested and previewed
- Why screens should take `onX: () -> Unit` lambdas instead of a `NavController`
- How to get route arguments into a ViewModel so they survive **process death**
- The four **back-stack patterns** that cover almost every navigation call
- How typed **deep links** fall out of your route definitions for free
- When a **nested graph** starts paying for itself
- How to test the back stack with `TestNavHostController`

---

## Type-safe routes: the foundation

Everything else in this post depends on routes being types. Two destinations are enough to show the shape:

```kotlin
// ui/screen/list/PostListNavigation.kt
@Serializable
data object PostListNavigation

// ui/screen/detail/PostDetailNavigation.kt
@Serializable
data class PostDetailNavigation(val postId: Int)
```

A `data object` for a destination with no arguments, a `data class` when it has them. Then the graph is built from those types instead of strings:

```kotlin
NavHost(navController = navController, startDestination = PostListNavigation) {
    composable<PostListNavigation> { /* screen */ }
    composable<PostDetailNavigation> { /* screen */ }
}
```

and the argument is read from the back-stack entry with `toRoute<T>()`:

```kotlin
fun NavGraphBuilder.postDetailScreen(navController: NavController) {
    composable<PostDetailNavigation> { backStackEntry ->
        val route = backStackEntry.toRoute<PostDetailNavigation>()   // typed, no parsing
        // route.postId is an Int, checked at compile time
    }
}
```

Three things this buys you, all of which used to be manual work:

| Old string routes | Type-safe routes |
|---|---|
| `"detail/$postId"` + `Uri.encode` | `PostDetailNavigation(postId)` |
| `arguments?.getString("id")` | `toRoute<PostDetailNavigation>().postId` |
| A typo becomes a runtime crash | A typo doesn't compile |

`startDestination` accepts the route *instance or type* — `PostListNavigation` here, not `"postList"` — and Navigation serializes it for you. That's the reason the rest of this post can talk about "owning the graph" as a composable-shaped problem rather than a string-handling one.

---

## Own the graph: `AppNavHost`

The graph should be a composable that takes a controller, not a block of code inside an Activity's `onCreate`:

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

`MainActivity` now knows two things — the theme and the graph — and nothing about destinations. The reason this matters beyond tidiness: a graph defined inside an Activity can only be tested in an Activity. Once it's a composable taking a `NavHostController`, a `TestNavHostController` can drive it, and the whole navigation layer becomes testable.

While you're here, put the **`Scaffold` at the graph level** so you don't nest one per destination:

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

One scaffold means one place for a top bar, a snackbar host or a bottom bar that applies to every destination. Two scaffolds produce double insets and a snackbar that shows up in the wrong place — a bug that's annoying to diagnose because the layout looks *almost* right.

---

## Screens take lambdas, not the controller

The destination builder needs the `NavController`; the screen does not. Keeping those two apart is the difference between a feature that can be previewed and one that can't:

```kotlin
// ui/screen/list/PostListRoute.kt — the only file that knows about navigation
@Composable
fun PostListRoute(
    onPostClick: (Int) -> Unit,
    viewModel: PostListViewModel = hiltViewModel(),
) {
    val items = viewModel.posts.collectAsLazyPagingItems()
    PostListScreen(items = items, onPostClick = onPostClick)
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

And the graph maps intent to destination in one place:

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

Three concrete things this buys:

- **Previews work.** `PostListScreen(items = fakePagingItems, onPostClick = {})` renders in `@Preview`; a screen that captures a `NavController` cannot.
- **Screens can't push themselves.** A "detail" screen exposing an `onBack` lambda can't navigate to the detail screen again. The API is the constraint.
- **Screenshot tests don't need the graph.** You render the composable, not the app.

## Arguments belong to the ViewModel

There are two ways to get a route argument into a ViewModel, and they behave differently on process death.

The one in most tutorials passes it from the composable:

```kotlin
composable<PostDetailNavigation> { backStackEntry ->
    val route = backStackEntry.toRoute<PostDetailNavigation>()
    val viewModel: PostDetailViewModel = hiltViewModel()

    LaunchedEffect(Unit) {
        viewModel.handleEvent(PostDetailEvent.InitContent(postId = route.postId))
    }
}
```

It works, and the problem shows up after the system kills your process and restores the back stack: the destination recomposes, `LaunchedEffect(Unit)` fires again, and anything you'd accumulated in the ViewModel — page 4 of a list, a half-written comment — is gone, because it lived in memory rather than in saved state.

Reading the argument in the constructor fixes the ordering, because the ViewModel is created *with* its argument, restored from `SavedStateHandle`:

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

The screen collapses to `composable<PostDetailNavigation> { PostDetailRoute(...) }` with no init dance — and the ViewModel becomes constructible in a plain JVM test with `SavedStateHandle(mapOf("postId" to 1))`, which is what [Part 4](/blog/11-mvvm-in-a-real-app) relies on.

One constraint that catches people out: type-safe arguments must be types a `Bundle` can hold — primitives, `String`, `Parcelable`, `Serializable`, enums, and `List` of those. A custom class needs `@Parcelize`. And if you're tempted to pass a whole `PostDto` through a route, pass its id instead: the repository is the source of truth, otherwise the route becomes a cache with no invalidation.

---

## Back-stack semantics

Navigation's default behaviour is "push and grow", which is right for a detail screen and wrong for almost everything else. Four patterns cover nearly every call:

| Intent | Call |
|---|---|
| Push a detail screen | `navigate(PostDetailNavigation(id))` — nothing else needed |
| Go back | `navController.popBackStack()` (or the system back gesture) |
| Replace (login → home, no way back) | `navigate(Home) { popUpTo<Login> { inclusive = true } }` |
| Tab switch (keep each tab's state) | `setLaunchSingleTop(true)` + `setRestoreState(true)` + `popUpTo(startId) { saveState = true }` |

The login-to-home case is the classic mistake: skip `popUpTo` and the back gesture from home takes the user back to the login screen they just completed.

Write it with the DSL, because it takes a type parameter and survives a route rename:

```kotlin
navController.navigate(Home) {
    popUpTo<Login> { inclusive = true }
}
```

Compare `popUpTo(R.id.login)`, which compiles happily after you rename the route and then pops the wrong destination — or nothing at all.

Two more rules I apply:

**`launchSingleTop = true` on anything reachable from more than one place.** Double-tap a card, get two detail screens, press back once, still see the detail screen. That's what `launchSingleTop` prevents.

**`inclusive = false` for "pop back to X, keep X".** This is the difference between returning to a list (keep it) and replacing a login flow (remove it). Getting the flag backwards is invisible until someone presses back.

---

## Deep links

Type-safe routes make deep links almost free, because the URL segments map onto constructor properties by name:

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

`https://locotoinnovations.com/posts/42` now opens `PostDetailNavigation(postId = 42)`. No manual parsing, no `Uri.decode`, no `arguments?.getString("id")` — and no way for the URL shape and the route to drift apart, because one is derived from the other.

Test it without a browser:

```bash
adb shell am start -a android.intent.action.VIEW -d "https://locotoinnovations.com/posts/42"
```

Then press back. If the list screen isn't behind the detail screen, your deep link opened the destination without a synthetic back stack — the difference between "deep links work" and "deep links work in the demo". `android:autoVerify="true"` plus the `pathPrefix` is what makes the link open your app instead of the browser.

---

## Nested graphs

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

## Testing the back stack

The back stack is app behaviour, not plumbing, so it deserves tests. `TestNavHostController` lets you drive the graph without an Activity:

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
        assertEquals(1, route.postId)          // typed argument, survives a route rename
    }

    @Test
    fun `back from detail returns to the list`() {
        composeRule.onNodeWithText("Title: sunt aut facere").performClick()
        navController.popBackStack()

        composeRule.onNodeWithTag("post-list").assertExists()
    }
}
```

Note what the first test does *not* do: assert on a route string like `"PostDetailNavigation"`. With type-safe routes the destination's `route` is the fully-qualified serial name, which is an implementation detail you'd be pinning in a test. `toRoute<T>()` asserts on the argument you actually care about.

Once you have this harness, the `popUpTo` cases become trivial to verify — which is exactly the code that's hardest to check by tapping around:

```kotlin
@Test
fun `finishing login clears it from the back stack`() {
    navController.navigate(Home) { popUpTo<Login> { inclusive = true } }

    assertNull(navController.previousBackStackEntry)   // nothing to go back to
}
```

---

## Try it

1. **Convert one route.** Take a `composable("detail/{id}")` you own and turn it into a `@Serializable data class` + `composable<T>()`. Count the `Uri.encode`/`getString` calls that disappear.
2. **Hoist the graph.** Move your `NavHost` out of the Activity into an `AppNavHost` composable, then write the `TestNavHostController` test above against it.
3. **Break the back stack.** Navigate from a completed login screen to home without `popUpTo`, press back, and watch the user land on the login screen again. Then fix it.
4. **Add a deep link.** Point a `navDeepLink<T>(basePath = …)` at your detail route, fire it with `adb shell am start`, and confirm pressing back lands on the list.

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

Six parts, one small app, and nothing invented for the posts — every trap in this series is one I've hit in production code first.

1. [Hilt in a Real App](/blog/08-hilt-in-a-real-app) — the graph: modules, scopes, KSP
2. [Retrofit in a Real App](/blog/09-retrofit-in-a-real-app) — DTOs, typed errors, interceptors
3. [Paging 3 in a Real App](/blog/10-paging-3-in-a-real-app) — keys, config, load states
4. [MVVM in a Real App](/blog/11-mvvm-in-a-real-app) — one source of truth, events, effects
5. [Coroutines & Flow in a Real App](/blog/12-coroutines-flow-in-a-real-app) — cancellation, dispatchers, one-shot events
6. Navigation in a Real App — this post

If you take one thing away: **the interesting problems are never in the feature code, they're in the seams.** Cancellation at the repository boundary, keys at the paging boundary, arguments at the navigation boundary, effects at the ViewModel boundary. Every part of this series is one of those seams, and in each case the technique is smaller than the problem it prevents.

Keep the [Kotlin cheat sheet](/blog/07-kotlin-cheat-sheet) open while you refactor — `mapNotNull`, `getOrPut` and `coerceIn` do a lot of the cleanup for you.
