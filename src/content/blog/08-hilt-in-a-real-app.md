---
title: "Hilt in a Real App: Modules, Scopes and the KSP Trap"
description: "Learn Hilt by wiring one real Compose app: the three annotations that carry the whole graph, when to use @Provides vs @Binds, how component lifetimes and scopes actually work, where configuration belongs, and the KSP rule that breaks the build if you get it wrong."
date: 2026-12-02
author: "Christian Torrico"
image: "https://images.unsplash.com/photo-1558494949-ef010cbdcc31?auto=format&fit=crop&w=800&q=80"
tags: ["Android", "Hilt", "Dependency Injection", "Architecture", "Kotlin"]
---

Most Hilt tutorials stop at "put `@Inject` on the constructor and it works". That's the 10% you need to ship a demo. The other 90% shows up the first time you have two OkHttp clients, an activity-scoped cache, or a `SavedStateHandle` you can't get into your ViewModel.

This is Part 1 of a six-part series that takes one small Android app and builds it properly, one layer at a time. The app fetches posts from a REST API, paginates them, and opens a detail screen — about 500 lines across Hilt, type-safe Navigation, Retrofit, Paging 3 and Compose. Every snippet below is code from that app, in the form I'd ship it.

If you want the fundamentals first, [Dependency Injection in Android with Hilt](/blog/04-hilt-dependency-injection) covers the concepts. This post is the decisions that the concepts leave out.

## What you'll learn

- The **three annotations** that carry an entire Hilt graph, and what each one actually generates
- The Gradle rule that makes Hilt's KSP processor run at all — the one behind the most confusing build errors
- **`@Provides` vs `@Binds`**, and how to tell which one a binding needs in under five seconds
- How **components and scopes** map to lifetimes, and how to pick one deliberately
- Where **configuration** (base URLs, timeouts) belongs so it's per-build-type instead of hardcoded
- How to serve **two `OkHttpClient`s** from one graph with a qualifier
- How to get a **route argument into a ViewModel** so it survives process death
- How to **test the graph** instead of mocking around it

---

## The whole contract in three annotations

Hilt's selling point is that a working graph is three files. Everything else in the app keeps using plain constructors.

```kotlin
// TestDaggerHiltApplication.kt
@HiltAndroidApp
class TestDaggerHiltApplication : Application()
```

```kotlin
// MainActivity.kt
@AndroidEntryPoint
class MainActivity : ComponentActivity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        enableEdgeToEdge()
        setContent { /* NavHost ... */ }
    }
}
```

```kotlin
// PostListViewModel.kt
@HiltViewModel
internal class PostListViewModel @Inject constructor(
    private val postListRepository: PostListRepository,
) : ViewModel()
```

That's the whole contract:

| Annotation | Placed on | What it generates |
|---|---|---|
| `@HiltAndroidApp` | `Application` | The `SingletonComponent` — the app-wide graph, created once per process |
| `@AndroidEntryPoint` | `Activity` / `Fragment` / `View` | A generated `Hilt_MainActivity` that injects fields and can access the graph |
| `@HiltViewModel` | `ViewModel` | A factory wired into `viewModelScope`, so `hiltViewModel()` in Compose resolves it |
| `@InstallIn(SingletonComponent::class)` | `@Module` | Which component the module's bindings are installed into |

The `@Inject constructor` on the repository implementations does the real work: Hilt walks the chain `PostListViewModel` → `PostListRepository` → `PostListRepositoryImpl` → `PostService` with no factory code anywhere.

Two things this design buys you that are easy to miss. The `Application` class is the only place the framework is anchored, so **tests can swap the whole graph** with one application class. And because bindings are declared with annotations rather than looked up by name, **a missing dependency is a compile error** — not a `NullPointerException` in production six weeks later.

---

## Gradle setup: the catalog and the KSP same-scope rule

Start with the version catalog. One version per library, declared once — and the serialization plugin tracks the Kotlin version, because it ships as part of the Kotlin release:

```toml
# gradle/libs.versions.toml
[versions]
kotlin = "2.2.10"
ksp = "2.3.14"
hilt = "2.60.1"
serialization = "1.9.0"

[libraries]
hilt-android = { module = "com.google.dagger:hilt-android", version.ref = "hilt" }
hilt-compiler = { module = "com.google.dagger:hilt-android-compiler", version.ref = "hilt" }
kotlinx-serialization-json = { module = "org.jetbrains.kotlinx:kotlinx-serialization-json", version.ref = "serialization" }

[plugins]
ksp = { id = "com.google.devtools.ksp", version.ref = "ksp" }
hilt = { id = "com.google.dagger.hilt.android", version.ref = "hilt" }
kotlin-serialization = { id = "org.jetbrains.kotlin.plugin.serialization", version.ref = "kotlin" }
```

Then the rule that matters more than any of the versions. **KSP and Hilt must be declared in the same scope and applied together**, or Hilt's Gradle plugin can't see KSP's task class:

```kotlin
// root build.gradle.kts
plugins {
    alias(libs.plugins.android.application) apply false
    alias(libs.plugins.kotlin.compose) apply false
    // KSP and Hilt must be declared in this scope and applied together in :app,
    // otherwise Hilt's Gradle plugin cannot see KSP's task class (google/dagger#3965).
    alias(libs.plugins.ksp) apply false
    alias(libs.plugins.hilt) apply false
}
```

```kotlin
// app/build.gradle.kts
plugins {
    alias(libs.plugins.ksp)
    alias(libs.plugins.hilt)
    alias(libs.plugins.kotlin.serialization)
}

dependencies {
    implementation(libs.hilt.android)
    ksp(libs.hilt.compiler)   // ksp(), not kapt(), not annotationProcessor()
}
```

Get the scope rule wrong and you get one of two failures. Either Gradle itself gives up with *"Cannot query the value of task ':app:kspDebugKotlin' property 'classpathSnapshotProperties'"*, or — worse — the build succeeds and every reference to a generated class fails with *"cannot find symbol: Hilt_MainActivity"*. Both mean the same thing: the processor never ran.

If you're still on `kapt`, KSP is roughly 2× faster on a project this size, and it's the path Hilt, Room and kotlinx.serialization all support now. Mixing `kapt` for Hilt and `ksp` for Room in one module is a classic source of "inconsistent database" errors during incremental builds.

---

## Modules: `@Provides` vs `@Binds`

Hilt has exactly two ways to declare a binding, and the choice is mechanical once you know the rule.

`@Provides` when Hilt can't construct the thing itself — third-party types, builders, primitives, anything with branching logic:

```kotlin
@Module
@InstallIn(SingletonComponent::class)
object NetworkModule {

    private const val TIMEOUT_SECONDS = 30L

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

    @Provides
    @Singleton
    fun provideOkHttpClient(loggingInterceptor: HttpLoggingInterceptor): OkHttpClient =
        OkHttpClient.Builder()
            .addInterceptor(loggingInterceptor)
            .connectTimeout(TIMEOUT_SECONDS, TimeUnit.SECONDS)
            .readTimeout(TIMEOUT_SECONDS, TimeUnit.SECONDS)
            .writeTimeout(TIMEOUT_SECONDS, TimeUnit.SECONDS)
            .callTimeout(60, TimeUnit.SECONDS)
            .build()

    @Provides
    @Singleton
    fun provideRetrofit(okHttpClient: OkHttpClient): Retrofit =
        Retrofit.Builder()
            .baseUrl(BuildConfig.BASE_URL)
            .client(okHttpClient)
            .addConverterFactory(GsonConverterFactory.create())
            .build()

    @Provides
    @Singleton
    fun providePostService(retrofit: Retrofit): PostService = retrofit.create<PostService>()
}
```

`@Binds` when you're only mapping an interface to an implementation. It's an abstract function with no body — no allocation, no factory logic, and the implementation still uses `@Inject constructor` so Hilt sees its own dependencies:

```kotlin
@Module
@InstallIn(SingletonComponent::class)
abstract class PostModule {

    @Singleton
    @Binds
    abstract fun bindsPostListRepository(impl: PostListRepositoryImpl): PostListRepository

    @Singleton
    @Binds
    abstract fun bindsPostDetailRepository(impl: PostDetailRepositoryImpl): PostDetailRepository
}
```

| Situation | Use |
|---|---|
| Your own class, plain constructor | `@Inject constructor` — **no module needed at all** |
| Interface → implementation | `@Binds` (module must be `abstract class` or `interface`) |
| Third-party type or builder | `@Provides` (`object` module) |
| Needs a `String`/`Int`/flag | `@Provides` + a qualifier if there's more than one |
| Needs `if`/`when` to decide the implementation | `@Provides` |

Two conventions that keep module files readable: **one verb** for every function name (`provide*`/`binds*`, not a mix), and **one style per module** — either an `object` of `@Provides` or an `abstract class` of `@Binds`. If you genuinely need both, use an `abstract class` with a `companion object` holding the `@Provides` functions.

---

## Scopes and component lifetimes

A scope is a promise about how long an instance lives. Hilt gives you a fixed set of components, each with a lifetime, and a binding may only be scoped to one of them:

| Component | Lifetime | Typical occupant |
|---|---|---|
| `SingletonComponent` | The process | OkHttp, Retrofit, database, `Clock`, dispatchers |
| `ActivityRetainedComponent` | Until the activity is really gone (survives rotation) | State shared across a nav graph |
| `ViewModelComponent` | The ViewModel's life | Use cases, screen-scoped state holders |
| `ActivityComponent` | The activity | Things that touch the activity |
| `FragmentComponent` / `ViewComponent` | The view | View bindings |

For this app, `@Singleton` on all of it is the correct answer: an `OkHttpClient`, a `Retrofit` instance and two **stateless** repositories should live as long as the process. Stateless is the qualifier — a repository that caches data is a different question entirely, and the answer is usually not `@Singleton`:

```kotlin
// Scoped per ViewModel instead of per process: the cache dies with the screen
@Module
@InstallIn(ViewModelComponent::class)
abstract class PostModule {

    @Binds
    @ViewModelScoped
    abstract fun bindsPostListRepository(impl: PostListRepositoryImpl): PostListRepository
}
```

Two things you get for free when you scope to `ViewModelComponent`: the `@Binds` function no longer needs `@Singleton`, and the binding now *can't* be injected into an activity or a service — the compiler enforces the lifetime you intended.

> **Rule:** scope to the longest-lived component that's correct, not the shortest one that compiles. `@Singleton` is a promise about memory, not a performance badge.

---

## Config from the build, not a `const`

A base URL inside a DI module means one URL for every build type: pointing the app at staging requires editing Kotlin, and a production URL is indistinguishable from a test one in review. `BuildConfig` makes it a build concern:

```kotlin
// app/build.gradle.kts
android {
    buildFeatures { buildConfig = true }
    buildTypes {
        debug {
            buildConfigField("String", "BASE_URL", "\"https://jsonplaceholder.typicode.com/\"")
        }
        release {
            buildConfigField("String", "BASE_URL", "\"https://jsonplaceholder.typicode.com/\"")
        }
    }
}
```

```kotlin
@Provides
@Singleton
fun provideRetrofit(okHttpClient: OkHttpClient): Retrofit =
    Retrofit.Builder()
        .baseUrl(BuildConfig.BASE_URL)
        .client(okHttpClient)
        .addConverterFactory(GsonConverterFactory.create())
        .build()
```

Now the URL is greppable per variant and swappable per flavor without touching Kotlin. The `callTimeout` in `provideOkHttpClient` above is part of the same idea: `connect`/`read`/`write` timeouts bound individual socket operations, not the request — a server that streams a body slowly can hold a coroutine far longer than any of those three numbers suggests.

---

## Two clients, one graph: qualifiers

The moment you add auth you need two clients: an unauthenticated one for the token refresh call, and an authenticated one for everything else. Two `OkHttpClient` bindings collide, and Hilt tells you so with *"OkHttpClient is bound multiple times"*. The fix is a qualifier:

```kotlin
@Qualifier
@Retention(AnnotationRetention.BINARY)
annotation class AuthorizedClient

@Module
@InstallIn(SingletonComponent::class)
object NetworkModule {

    @Provides
    @Singleton
    @AuthorizedClient
    fun provideAuthorizedClient(
        logging: HttpLoggingInterceptor,
        tokenInterceptor: TokenInterceptor,
    ): OkHttpClient = OkHttpClient.Builder()
        .addInterceptor(logging)
        .addInterceptor(tokenInterceptor)   // adds the Authorization header
        .build()

    // unqualified = the plain client, still available for refresh calls
    @Provides
    @Singleton
    fun provideOkHttpClient(logging: HttpLoggingInterceptor): OkHttpClient =
        OkHttpClient.Builder().addInterceptor(logging).build()
}
```

`@Named("authorized")` works too, but a custom annotation is type-safe: a typo in `@Named` compiles and fails at the injection site, while a typo in `@AuthorizedClient` fails where you wrote it.

---

## Route arguments: `SavedStateHandle.toRoute()`

There are two ways to get a navigation argument into a ViewModel, and they behave differently on process death.

The one you'll see in most tutorials passes it from the composable:

```kotlin
composable<PostDetailNavigation> { backStackEntry ->
    val route = backStackEntry.toRoute<PostDetailNavigation>()
    val viewModel: PostDetailViewModel = hiltViewModel()

    LaunchedEffect(Unit) {
        viewModel.handleEvent(PostDetailEvent.InitContent(postId = route.postId))
    }
}
```

It works — until the system kills the process and restores the back stack. The destination recomposes, `LaunchedEffect(Unit)` fires again, and anything you'd accumulated in the ViewModel (page 4 of a list, a half-written comment) is gone, because it lived in memory rather than in `SavedStateHandle`.

Reading the argument in the constructor fixes the ordering, because the ViewModel is created *with* its argument, from saved state:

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

The screen collapses to `composable<PostDetailNavigation> { PostDetailRoute(...) }` with no init dance, and — the part that pays off in Part 4 — the ViewModel is constructible in a plain JVM test with `SavedStateHandle(mapOf("postId" to 1))`.

One detail that trips people up when copying this setup: the import is

```kotlin
import androidx.hilt.lifecycle.viewmodel.compose.hiltViewModel
```

from `androidx.hilt:hilt-lifecycle-viewmodel-compose`. Most tutorials still say `androidx.hilt.navigation.compose.hiltViewModel` from `hilt-navigation-compose`. Both exist; the newer artifact is the one to use with Hilt 2.5x + Lifecycle 2.9+, and having both on the classpath gives you two `hiltViewModel()` overloads that resolve differently than you expect.

---

## Testing the graph

Hilt makes the test you'd normally skip almost free, because the graph *is* the thing under test:

```kotlin
@HiltAndroidTest
class PostListViewModelTest {

    @get:Rule val hiltRule = HiltAndroidRule(this)

    @Inject lateinit var viewModel: PostListViewModel

    @Before fun setUp() = hiltRule.inject()
}
```

To swap the real repository for a fake, uninstall the production module and provide the substitute:

```kotlin
@UninstallModules(PostModule::class)
@HiltAndroidTest
class PostListViewModelTest {

    @Module
    @InstallIn(SingletonComponent::class)
    object FakeRepositoryModule {
        @Provides
        @Singleton
        fun provideRepository(): PostListRepository = FakePostListRepository()
    }
}
```

For a single dependency, `@BindValue` is shorter — it replaces one binding without uninstalling the whole module:

```kotlin
@HiltAndroidTest
class PostDetailViewModelTest {

    @get:Rule val hiltRule = HiltAndroidRule(this)

    @BindValue @JvmField
    val repository: PostDetailRepository = FakePostDetailRepository()

    @Inject lateinit var viewModel: PostDetailViewModel
}
```

`@HiltAndroidTest` needs a `HiltTestApplication`, configured once for the test source set — skip it and the run dies with *"Hilt test, which requires HiltTestApplication, is not allowed to use the default Application"*.

---

## Try it

Four exercises, in order of difficulty. Each one is a variation on something above:

1. **Move a value into the build.** Take the base URL out of `NetworkModule` and into `buildConfigField`, then add a `mock` flavor that points at a local server.
2. **Add a second client.** Create `@AuthorizedClient` and a `TokenInterceptor` that reads a token from `DataStore`, then inject the authorized client into one API and the plain one into the auth API.
3. **Change a scope.** Move `PostListRepositoryImpl` to `@ViewModelScoped`, rebuild, and watch which call sites stop compiling — that's the component boundary telling you what it protects.
4. **Write one test.** Add a `@BindValue` test for `PostDetailViewModel` that asserts it emits `Loading` before `Success`.

## The checklist I apply to every Hilt module

1. `@HiltAndroidApp` on the `Application`, correctly named in `AndroidManifest.xml`.
2. Every plugin version comes from the catalog; the serialization plugin tracks `version.ref = "kotlin"`.
3. `@Inject constructor` by default, `@Binds` for interfaces, `@Provides` only for what you must build.
4. A module is either an `object` of `@Provides` or an `abstract class` of `@Binds` — never a mix.
5. Bindings live in the narrowest component that works; a `@Singleton` that isn't obviously stateless gets a comment explaining why.
6. Configurable values (`BASE_URL`, timeouts, keys) come from `BuildConfig`, never a `const` in a module.
7. Two bindings of the same type → a real qualifier annotation, not `@Named("string")`.
8. Navigation arguments arrive via `SavedStateHandle.toRoute()`, not a UI-side `LaunchedEffect`.
9. At least one `@HiltAndroidTest` per ViewModel, using `@BindValue` or `@UninstallModules`.
10. `ksp(libs.hilt.compiler)` in the same module that applies both Hilt and KSP.

Next: [Part 2 — Retrofit in a Real App](/blog/09-retrofit-in-a-real-app), where that `PostService` gets a typed error contract and a serializer decision.
