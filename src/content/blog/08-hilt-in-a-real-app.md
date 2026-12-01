---
title: "Hilt in a Real App: Modules, Scopes and the KSP Trap"
description: "Reading a real Hilt setup line by line — what to keep, what I fixed, and why an @Binds module belongs in a different component than you think. Includes the KSP + Hilt Gradle gotcha that cost me an afternoon."
date: 2026-12-02
author: "Christian Torrico"
image: "https://images.unsplash.com/photo-1558494949-ef010cbdcc31?auto=format&fit=crop&w=800&q=80"
tags: ["Android", "Hilt", "Dependency Injection", "Architecture", "Kotlin"]
---

Most Hilt tutorials stop at "put `@Inject` on the constructor and it works". That's the 10% you need to ship a demo. The other 90% shows up the first time you have two OkHttp clients, an activity-scoped cache, or a `SavedStateHandle` you can't get into your ViewModel.

This is Part 1 of a six-part series where I take a real, small Android app and dissect it — the code as it actually is, then the version I'd ship. The app fetches posts from a REST API, paginates them, and opens a detail screen. It's a scratch project called `TestDaggerHilt`, about 500 lines: Hilt, type-safe Navigation, Retrofit, Paging 3, Compose.

If you want the theory first, [Dependency Injection in Android with Hilt](/blog/04-hilt-dependency-injection) covers the fundamentals. This post is about the decisions that theory leaves out.

---

## What the project gets right

Three files carry the whole graph. Nothing else needs to know Hilt exists:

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

| Annotation | Placed on | What it buys you |
|---|---|---|
| `@HiltAndroidApp` | `Application` | Generates the singleton component — the app-wide graph |
| `@AndroidEntryPoint` | `Activity` / `Fragment` | Gives that class access to the graph via field injection |
| `@HiltViewModel` | `ViewModel` | Constructor injection + survives config changes |
| `@InstallIn(SingletonComponent::class)` | `@Module` | Says *where* the module's bindings live |

The `@Inject constructor` on the repository implementations is doing the real work — Hilt walks the dependency chain from `PostListViewModel` → `PostListRepository` → `PostListRepositoryImpl` → `PostService` without a single factory.

---

## Improve #1 — the version catalog is part of the architecture

Here's what `app/build.gradle.kts` looked like:

```kotlin
plugins {
    alias(libs.plugins.android.application)
    alias(libs.plugins.kotlin.compose)
    alias(libs.plugins.ksp)
    alias(libs.plugins.hilt)
    id("org.jetbrains.kotlin.plugin.serialization") version "2.4.21" // ← hardcoded
}
```

Four plugins come from the catalog, one arrives with a version string pasted into the module. That's how you end up with a serialization plugin that doesn't match your Kotlin compiler, and you find out three weeks later when `@Serializable` routes stop being generated.

The same file also revealed a duplicated dependency. In `libs.versions.toml`:

```toml
kotlinxSerializationJson = "2.10.2"
kotlinxSerializationJsonVersion = "1.7.3"

kotlinx-serialization-json = { module = "...", version.ref = "kotlinxSerializationJson" }      # never used
kotlinx-serialization-json-v173 = { module = "...", version.ref = "kotlinxSerializationJsonVersion" }  # the real one
```

One version per library, declared once:

```toml
[versions]
kotlin = "2.2.10"
serialization = "1.9.0"

[libraries]
kotlinx-serialization-json = { module = "org.jetbrains.kotlinx:kotlinx-serialization-json", version.ref = "serialization" }

[plugins]
kotlin-serialization = { id = "org.jetbrains.kotlin.plugin.serialization", version.ref = "kotlin" }
```

```kotlin
plugins {
    alias(libs.plugins.android.application)
    alias(libs.plugins.kotlin.compose)
    alias(libs.plugins.kotlin.serialization)   // same version.ref as Kotlin, always
    alias(libs.plugins.ksp)
    alias(libs.plugins.hilt)
}
```

The serialization plugin version **must** track the Kotlin version — the plugin is part of the Kotlin release. Pointing it at `version.ref = "kotlin"` makes that automatic.

While you're in there: the catalog also declared `androidx.navigation3.runtime` and `androidx.navigation3.ui` that nothing ever imported. Dead dependencies don't break the build, they just make every dependency audit noisier.

---

## Improve #2 — `@Provides` vs `@Binds`, and why you need both

The app has two modules, and the split is correct. First `NetworkModule` — an `object` full of `@Provides`:

```kotlin
@Module
@InstallIn(SingletonComponent::class)
object NetworkModule {

    private const val BASE_URL = "https://jsonplaceholder.typicode.com/"
    private const val TIMEOUT_SECONDS = 30L

    @Provides
    @Singleton
    fun provideLoggingInterceptor(): HttpLoggingInterceptor = ...

    @Provides
    @Singleton
    fun provideOkHttpClient(loggingInterceptor: HttpLoggingInterceptor): OkHttpClient = ...

    @Provides
    @Singleton
    fun provideRetrofit(okHttpClient: OkHttpClient): Retrofit = ...

    @Provides
    @Singleton
    fun providesPostService(retrofit: Retrofit): PostService = retrofit.create<PostService>()
}
```

`@Provides` is the escape hatch: it tells Hilt *how to build* something it can't construct itself. `OkHttpClient` and `Retrofit` are third-party, built with a builder — there's no constructor to annotate. Correct tool.

Then `PostModule` — an `abstract class` full of `@Binds`:

```kotlin
@Module
@InstallIn(SingletonComponent::class)
abstract class PostModule {

    @Singleton
    @Binds
    abstract fun providesPostRepository(repositoryImpl: PostListRepositoryImpl): PostListRepository

    @Singleton
    @Binds
    abstract fun providesPostDetailRepository(repo: PostDetailRepositoryImpl): PostDetailRepository
}
```

`@Binds` is the cheap one: an abstract function that says "when someone asks for this interface, hand them that implementation". No body, no allocation, and the implementation still uses `@Inject constructor`, so Hilt sees its own dependencies.

| Use | When |
|---|---|
| `@Inject constructor` | Your own class with a plain constructor — **no module needed at all** |
| `@Binds` | Mapping an interface to an implementation (module must be `abstract class`) |
| `@Provides` | Third-party types, builders, primitives, anything with branching logic |

Two slips in that file, both worth fixing:

**Naming.** `providesPostService` sits next to `provideLoggingInterceptor`, `provideOkHttpClient` and `provideRetrofit`. Pick one verb and the file stops looking like two authors wrote it.

**`@Binds` modules must be abstract.** That's why `PostModule` is an `abstract class` while `NetworkModule` is an `object`. If you need both styles in one module, use an `abstract class` with a `companion object` for the `@Provides` functions.

---

## Improve #3 — "everything is `@Singleton`" is a decision, not a default

Count the `@Singleton` annotations: one per `@Provides`, plus both `@Binds`. Every object in the graph is app-scoped.

For this app it's defensible — an OkHttp client, a Retrofit instance and two stateless repositories *should* live as long as the process. But "all singletons" is a smell the moment state enters the picture, because a `@Singleton` repository that caches data now outlives every screen, every logout and every user switch.

The components, in the order you should reach for them:

| Component | Lifetime | Typical occupant |
|---|---|---|
| `SingletonComponent` | Process | OkHttp, Retrofit, database, `Clock`, dispatchers |
| `ActivityRetainedComponent` | Until the activity is really gone (survives rotation) | State shared across a nav graph |
| `ViewModelComponent` | The ViewModel's life | Use cases, screen-scoped state holders |
| `ActivityComponent` | The activity | Things that touch the activity |
| `FragmentComponent` / `ViewComponent` | The view | View bindings |

`PostModule` scopes both repositories with `@Singleton`. If `PostListRepositoryImpl` later grows an in-memory cache — and a paginated list is exactly where that happens — the right answer is not `@Singleton`:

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

Two things you get for free when you scope to `ViewModelComponent`: the `@Binds` function no longer needs `@Singleton`, and the binding now *can't* be injected into an activity or service — the compiler enforces the lifetime you intended.

> **Rule:** scope to the longest-lived thing that's correct, not the shortest one that compiles. `@Singleton` is a promise about memory, not a performance badge.

---

## Improve #4 — the KSP trap (this one cost me an afternoon)

The root `build.gradle.kts` carries a comment that deserves to live in a post, because the error it prevents tells you nothing:

```kotlin
// KSP and Hilt must be declared in the same scope (root) and applied together in :app,
// otherwise Hilt's Gradle plugin cannot see KSP's task class (google/dagger#3965).
alias(libs.plugins.ksp) apply false
alias(libs.plugins.hilt) apply false
```

Get this wrong and the build fails somewhere deep in Gradle — *"Cannot query the value of task ':app:kspDebugKotlin' property 'classpathSnapshotProperties'"* — or compiles and then reports *"cannot find symbol: Hilt_MainActivity"*, because the processor silently never ran.

The setup that works, every time:

```kotlin
// root build.gradle.kts
plugins {
    alias(libs.plugins.android.application) apply false
    alias(libs.plugins.kotlin.compose) apply false
    alias(libs.plugins.ksp) apply false
    alias(libs.plugins.hilt) apply false
}
```

```kotlin
// app/build.gradle.kts
plugins {
    alias(libs.plugins.ksp)
    alias(libs.plugins.hilt)
}

dependencies {
    implementation(libs.hilt.android)
    ksp(libs.hilt.compiler)   // ksp(), not kapt(), not annotationProcessor()
}
```

If you're still on `kapt`: KSP is roughly 2× faster on a project this size, and it's the path Hilt, Room and kotlinx.serialization all support now. Mixing `kapt` for Hilt and `ksp` for Room in one module is a classic source of "inconsistent database" errors during incremental builds.

---

## Improve #5 — the base URL doesn't belong in a `const`

```kotlin
private const val BASE_URL = "https://jsonplaceholder.typicode.com/"
```

One URL, inside a DI module, for every build type. Pointing the app at staging means editing Kotlin and rebuilding the graph by hand — and a stray production URL is invisible in review because it looks exactly like the test one.

`buildFeatures { buildConfig = true }` is already enabled in this project, so the fix is two lines:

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

Now the URL is part of the build, greppable per variant, and swappable per flavor without touching Kotlin. Add `.callTimeout(60, TimeUnit.SECONDS)` while you're in `provideOkHttpClient` — `connect`/`read`/`write` timeouts don't bound the *total* request, so a server that streams a body slowly can hang a coroutine far longer than you expect.

---

## Improve #6 — two clients, one graph: qualifiers

The moment you add auth you need two clients: an unauthenticated one (for the token refresh call) and an authenticated one. Two `OkHttpClient` bindings collide and the error is *"OkHttpClient is bound multiple times"*. A qualifier fixes it in four lines:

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

`@Named("authorized")` works too, but a custom annotation is type-safe: a typo in `@Named` compiles and blows up at the injection site, while a typo in `@AuthorizedClient` fails where you wrote it.

---

## Improve #7 — `@HiltViewModel` + `SavedStateHandle`, and that import

The project's detail screen does this. It works, but it's the pattern I'd retire:

```kotlin
// PostDetailNavigation.kt
composable<PostDetailNavigation> { backStackEntry ->
    val route = backStackEntry.toRoute<PostDetailNavigation>()
    val viewmodel: PostDetailViewModel = hiltViewModel()

    LaunchedEffect(Unit) {
        viewmodel.handleEvent(PostDetailEvent.InitContent(postId = route.postId))
    }
}
```

A ViewModel that needs an argument should ask Hilt for it, not wait to be told by the UI:

```kotlin
@HiltViewModel
class PostDetailViewModel @Inject constructor(
    private val repository: PostDetailRepository,
    savedStateHandle: SavedStateHandle,
) : ViewModel() {

    private val postId: Int = savedStateHandle.toRoute<PostDetailNavigation>().postId

    init { fetchPost() }
}
```

The screen collapses to `composable<PostDetailNavigation> { PostDetailScreen(...) }` with no init dance, and the ViewModel is testable without a Compose runtime. `SavedStateHandle` also survives process death, which a re-firing `LaunchedEffect(Unit)` cannot reproduce correctly. This is the hinge to [Part 6 on Navigation](/blog/13-navigation-in-a-real-app) — we'll return to it.

One detail that trips people up when copying this project: the import is

```kotlin
import androidx.hilt.lifecycle.viewmodel.compose.hiltViewModel
```

from `androidx.hilt:hilt-lifecycle-viewmodel-compose`. Most tutorials still say `androidx.hilt.navigation.compose.hiltViewModel` from `hilt-navigation-compose`. Both exist, the newer artifact is the one to use with Hilt 2.5x + Lifecycle 2.9+, and having both on the classpath is how you get two `hiltViewModel()` overloads that resolve differently than you expect.

---

## Improve #8 — test the graph instead of mocking it

The project has zero tests, which is the one thing I'd genuinely block a release on. Hilt makes the test you normally skip almost free:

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

Don't forget `@HiltAndroidTest` needs a `HiltTestApplication` — configure it once in `testInstrumentationRunner`-adjacent instrumentation config, or the test run dies with *"Hilt test, which requires HiltTestApplication, is not allowed to use the default Application"*.

---

## The checklist I apply to every Hilt module

1. `@HiltAndroidApp` on the `Application`, correctly named in `AndroidManifest.xml`.
2. Every plugin version comes from the catalog; the serialization plugin tracks `version.ref = "kotlin"`.
3. `@Inject constructor` by default, `@Binds` for interfaces, `@Provides` only for what you must build.
4. A module is either an `object` of `@Provides` functions or an `abstract class` of `@Binds` — never a mix.
5. Bindings live in the narrowest component that works; a `@Singleton` that isn't obviously stateless gets a comment explaining why.
6. Configurable values (`BASE_URL`, timeouts, keys) come from `BuildConfig`, never a `const` in a module.
7. Two bindings of the same type → a real qualifier annotation, not `@Named("string")`.
8. Navigation arguments arrive via `SavedStateHandle.toRoute()`, not a UI-side `LaunchedEffect`.
9. At least one `@HiltAndroidTest` per ViewModel, using `@BindValue` or `@UninstallModules`.
10. `ksp(libs.hilt.compiler)` in the same module that applies both plugins.

Next: [Part 2 — Retrofit in a Real App](/blog/09-retrofit-in-a-real-app), where the base URL, the Gson converter and `fetPost` get dealt with properly.
