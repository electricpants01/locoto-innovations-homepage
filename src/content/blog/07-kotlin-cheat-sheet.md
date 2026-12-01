---
title: "The Kotlin Cheat Sheet I Actually Use: Scope Functions, Strings & Collections"
description: "A working Kotlin reference built from real day-to-day Android work — the 5 scope functions finally untangled, every String and collection operator worth remembering, plus a free PDF and Anki flashcard deck."
date: 2026-12-01
author: "Christian Torrico"
image: "https://images.unsplash.com/photo-1516116216624-53e697fedbea?auto=format&fit=crop&w=800&q=80"
tags: ["Kotlin", "Cheat Sheet", "Collections", "Android", "Productivity"]
---

I've been writing Kotlin professionally for over five years, and I still keep a notes file open next to my IDE. Not because the language is hard — because the standard library is *wide*. I know the 20 operators I use every day, and I keep forgetting the other 80.

This post is that notes file, cleaned up and organized. It started as a few scribbles in Spanish on my phone, and it's now the reference I check before opening Stack Overflow.

Two things make this different from the cheat sheets you find online:

1. **Every scope function gets a verb.** If you remember nothing else, remember `apply` configures, `also` logs, `let` transforms, `run` groups, and `with` is for when you already have the object.
2. **Every bullet has a snippet.** No signatures-only lists — you get the code you'd actually paste.

### 📥 Grab the study material

- **[Kotlin Cheat Sheet — PDF](/downloads/kotlin-cheatsheet.pdf)** — condensed, print-friendly, made for taping next to your monitor.
- **[Kotlin Flashcards — Anki deck](/downloads/kotlin-flashcards-anki.txt)** — 59 cards, tab-separated. Import with *File → Import* in Anki, or feed it to Quizlet / any spaced-repetition app.

> The snippets below target Kotlin 2.x on the JVM/Android. Anything JVM-specific (like `String.format`) is called out explicitly, because it will not compile in multiplatform code.

---

## 1. The scope functions — the only table you need

Five functions. They all execute a block on an object. They differ in exactly two ways: **how you reference the object** (`it` vs `this`) and **what they return** (the lambda's result vs the receiver).

| Function | Object reference | Returns | Use it when | Verb |
|---|---|---|---|---|
| `let` | `it` | lambda result | transform a value, or run a block only if non-null | **transform** |
| `run` | `this` | lambda result | group several calls that produce one result | **group** |
| `with` | `this` (passed as argument) | lambda result | you already hold the object and want something back | **operate** |
| `apply` | `this` | **the receiver** | configure / build an object | **configure** |
| `also` | `it` | **the receiver** | side effects: logging, analytics, validation | **log** |

The mnemonic that finally made it stick for me:

```text
apply → configure        (returns the object)
also  → log / side effect (returns the object)
let   → transform        (returns the result)
run   → group            (returns the result)
with  → you already have the object (returns the result)
```

**Decision in five seconds:**

1. Do you need the object *back* to keep chaining? → `apply` (configure) or `also` (side effect).
2. Do you need a *new value* back? → `let`, `run`, or `with`.
3. Nullable and you want a block that runs only when non-null? → `?.let { }`.
4. Multiple statements on an object you already have? → `with`.

### `let` — transform, and the null gate

`let` is the one you'll use most, for two different reasons.

```kotlin
// 1. Transform a value
val email = rawInput.let { it.trim().lowercase() }

// 2. Run a block only when non-null (the famous ?.let)
user?.let { u -> analytics.track("login", mapOf("id" to u.id)) }

// 3. Name the parameter instead of using `it` when the block is long
order?.let { o ->
    Log.d(TAG, "processing ${o.id}")
    repository.submit(o)
}
```

If you find yourself nesting `let`s two levels deep, stop — that's a sign you want a `run` block or a plain `if`.

### `run` — group work and hand back a result

```kotlin
val greeting = user.run {
    val name = displayName.ifBlank { "there" }
    "Hello, $name — you have ${messages.count { !it.read }} unread"
}

// run without a receiver is just a scoped block — handy to keep
// helper values out of the surrounding scope
val config = run {
    val defaults = loadDefaults()
    defaults.copy(debug = true)
}
```

### `with` — you already have the object

`with` is the odd one out: it's a regular function, not an extension, so the receiver is passed as an argument. That's why it reads like a statement rather than a chain.

```kotlin
val summary = with(order) {
    "$id · ${items.size} items · ${total.formatPrice()}"
}

// classic Android use: configure a view you already own
with(binding.emptyState) {
    text = getString(R.string.no_repos)
    isVisible = repos.isEmpty()
}
```

### `apply` — configure and return the receiver

```kotlin
val intent = Intent(context, DetailActivity::class.java).apply {
    putExtra(EXTRA_ID, id)
    flags = Intent.FLAG_ACTIVITY_NEW_TASK
}

val paint = Paint().apply {
    color = Color.CYAN
    strokeWidth = 4f
    isAntiAlias = true
}
```

`apply` exists so builders don't need a `return this` at the end of every method. If you're returning something *other* than the receiver, you picked the wrong function.

### `also` — side effects that don't break the chain

```kotlin
val user = repository.fetch(id)
    .also { Log.d(TAG, "fetched user ${it.id}") }
    .also { require(it.id.isNotBlank()) { "user without id" } }
```

The value flows through untouched, so `also` is how you drop logging, metrics, or assertions into the middle of a chain.

### Anti-patterns I see in every code review

| Smell | Why it's wrong | Fix |
|---|---|---|
| `val x = thing.apply { name = "x" }` to "transform" | `apply` returns the receiver — the block's result is discarded | `thing.let { it.copy(name = "x") }` |
| `also` used to compute a return value | `also` always returns the receiver | use `let` / `run` |
| `obj.run { this }` chains everywhere | reads like a builder but hides what mutates | prefer `apply` when mutating |
| `!!` inside `let` | defeats the whole point of the null check | use `?:` or a named local `val` |
| `let` for a single call — `s?.let { it.trim() }` | more ceremony than `s?.trim()` | only `let` when the block does real work |

---

## 2. Strings

### Trimming, including multi-line raw strings

```kotlin
val raw = """
    |fun main() {
    |    println("hi")
    |}
""".trimMargin("|")          // strips the margin char and leading whitespace

val indented = """
    line one
    line two
""".trimIndent()             // strips the common minimal indent
```

`trimMargin("|")` is my default for code snippets; `trimIndent()` for prose blocks and SQL. `trim()` alone only removes whitespace at the ends of the whole string.

### Splitting

```kotlin
val csv    = "a,b,c".split(",")                 // [a, b, c] — vararg delimiters
val mixed  = "a, b; c".split(", ", "; ")        // multiple delimiters
val byRe   = "a1b22c".split(Regex("\\d+"))      // regex overload
val rows   = text.lines()                       // handles \n, \r\n and \r
```

`lines()` is what you want for files and pasted text — `split("\n")` leaves stray `\r` on Windows-encoded content.

### `substringBefore` / `substringAfter` — the two that save lives

```kotlin
val header = "Authorization: Bearer abc123"

val scheme = header.substringAfter(": ").substringBefore(" ")   // "Bearer"
val token  = header.substringAfterLast(" ")                     // "abc123"
val path   = "api.locotoinnovations.com/orders".substringBefore("/")  // host

// they never throw on a missing delimiter — they return a default
val host = input.substringBefore("/", missingDelimiterValue = "")
```

Compare that with `split(":")[1]`, which throws `IndexOutOfBoundsException` the moment the header is malformed. `substringBefore`/`After`/`BeforeLast`/`AfterLast` are the safe way to slice structured strings.

### Prefix, suffix, replace

```kotlin
"+591 77712345".removePrefix("+")        // "591 77712345"
"report_final.pdf".removeSuffix(".pdf")  // "report_final"
"a-b-c".replace("-", " ")                // "a b c"
"a-b-c".replaceFirst("-", " ")           // "a b-c"
"a---b".replace(Regex("-+"), "_")        // "a_b"
```

### Case-insensitive matching

```kotlin
val file = "LOCOTO.PNG"
file.endsWith(".png", ignoreCase = true)     // true
file.startsWith("loco", ignoreCase = true)   // true
file.contains("coto", ignoreCase = true)     // true
file.equals("locoto.png", ignoreCase = true) // true
```

### `isBlank()` vs `isEmpty()` — the classic bug

```kotlin
"   ".isEmpty()  // false — there are three characters
"   ".isBlank()  // true  — nothing visible
"".isEmpty()     // true
"".isBlank()     // true
```

**Rule:** validating user input? Always `isBlank()`. Someone who hits the spacebar has not typed a name.

### Padding and repeating

```kotlin
"42".padStart(5, '0')      // "00042"
"kotlin".padEnd(10, '.')   // "kotlin...."
"-".repeat(20)             // "--------------------"
repeat(3) { print("*") }   // ***   (statement form, not a String function)
```

### Parsing numbers — always `OrNull`

```kotlin
// ❌ throws on "abc" or "12.5"
val age = input.toInt()

// ✅ total control over the failure path
val age = input.toIntOrNull()
    ?: return Result.failure(InvalidInput("age must be a whole number"))

val price = raw.toDoubleOrNull()?.takeIf { it >= 0 } ?: 0.0
```

Any time a number comes from a human, a CSV, or a network payload, use the `OrNull` variant.

### Case conversion

```kotlin
name.lowercase()
countryCode.uppercase()

// capitalize() is deprecated — use replaceFirstChar
label.replaceFirstChar { it.uppercase() }
```

`uppercase()` / `lowercase()` without an argument are **locale-independent** (`Locale.ROOT`) — correct for codes, keys and identifiers. For user-facing text where locale matters (the Turkish `i`/`İ` problem), pass the locale explicitly: `uppercase(Locale.forLanguageTag("tr"))`.

### Formatting and building

```kotlin
// JVM only — will NOT compile in Kotlin Multiplatform
val price = String.format("%.2f", 12.5)
val hex   = String.format("%02X", 255)

// portable, and better for anything with conditionals
val label = buildString {
    append("Order #").append(orderId)
    if (items.size > 1) append(" (${items.size} items)")
}
```

### Regex

```kotlin
val emailRe = Regex("^[^@\\s]+@[^@\\s]+\\.[^@\\s]+$")
emailRe.matches(input)                                  // whole-string check

val ids = Regex("\\d+")
    .findAll("id=12, id=34")
    .map { it.value }
    .toList()                                           // ["12", "34"]

val entire = "12345".toRegex().matchEntire("12345")      // MatchResult?

// findAll returns a lazy Sequence tied to the input — materialize it
// before the input leaves scope if you're storing it
```

`Regex.find` gives you the first match, `findAll` a `Sequence<MatchResult>`, `matchEntire` requires the whole string to match (unlike `containsMatchIn`).

### Indexing safely

```kotlin
val s = "kotlin"
s[0]                 // 'k'
s.first()            // 'k'
s.last()             // 'n'
s.getOrNull(99)      // null — no IndexOutOfBoundsException
s.firstOrNull { it.isDigit() }   // null when nothing matches
```

---

## 3. Collections — transforming

All the examples below run against this model:

```kotlin
data class Owner(val login: String)
data class Repo(
    val name: String,
    val stars: Int,
    val archived: Boolean,
    val language: String?,
    val tags: List<String>,
    val owner: Owner?,
)

val repos: List<Repo> = repository.load()
```

### `map`, `mapNotNull`, `flatMap`

```kotlin
val names  = repos.map { it.name }                    // List<String>
val owners = repos.mapNotNull { it.owner?.login }     // nulls dropped in ONE pass
val tags   = repos.flatMap { it.tags }                // List<List<String>> → List<String>
```

`mapNotNull` is the operator I reach for most: it replaces `filter { it != null }.map { ... }` and, more importantly, *keeps nullability out of the resulting type*.

```kotlin
// ❌ two passes and the result is List<String?>
val bad = repos.map { it.owner?.login }.filter { it != null }

// ✅ one pass, result is List<String>
val good = repos.mapNotNull { it.owner?.login }
```

`flatMap` is `map` + flatten — use it whenever the lambda returns a collection and you don't want the nesting.

### Filtering

```kotlin
val popular = repos.filter { it.stars > 1_000 }
val quiet   = repos.filterNot { it.archived }
val kotlin  = repos.filter { it.language == "Kotlin" && it.tags.contains("android") }
```

`filterIsInstance<T>()` keeps only items of a type and smart-casts them — perfect for sealed hierarchies:

```kotlin
sealed interface FeedItem {
    data class Post(val id: String, val title: String) : FeedItem
    data class Ad(val campaign: String) : FeedItem
}

val posts = feed.filterIsInstance<FeedItem.Post>()   // List<FeedItem.Post>, not List<FeedItem>
```

### Sorting

```kotlin
repos.sortedBy { it.stars }
repos.sortedByDescending { it.stars }
repos.sortedWith(
    compareBy<Repo> { if (it.archived) 1 else 0 }   // archived last
        .thenByDescending { it.stars }
        .thenBy { it.name }                          // stable tie-breaker
)
```

Watch out: **`Boolean` is not `Comparable` in Kotlin**, so `compareBy { it.archived }` doesn't compile. Map it to an `Int` as above.

### Deduplication

```kotlin
val uniqueLang = repos.mapNotNull { it.language }.distinct()
val onePerOwner = repos.distinctBy { it.owner?.login }   // keeps the FIRST of each key
```

`distinctBy` keeps the first occurrence; `associateBy` keeps the **last**. Remembering that asymmetry prevents a lot of confusion.

### Chunking and sliding

```kotlin
(1..10).chunked(3)
// [[1,2,3],[4,5,6],[7,8,9],[10]]  ← last chunk is smaller

(1..10).windowed(3)
// [[1,2,3],[2,3,4],[3,4,5], ...]  ← sliding window, step 1

(1..5).windowed(3, partialWindows = true)
// [[1,2,3],[2,3,4],[3,4,5],[4,5],[5]]  ← trailing partials kept
```

Practical uses: `chunked(50)` to batch API calls, `windowed(2)` for delta calculations between consecutive readings.

---

## 4. Collections — aggregating and grouping

```kotlin
// Map<language, List<Repo>> — groups preserve insertion order of the source
val byLanguage: Map<String, List<Repo>> = repos.groupBy { it.language ?: "unknown" }

// Map<name, Repo> — DUPLICATE KEYS: last one wins
val byName: Map<String, Repo> = repos.associateBy { it.name }

// build a map from arbitrary key/value pairs
val starsByName: Map<String, Int> = repos.associate { it.name to it.stars }

// split into two lists in one pass
val (archived, active) = repos.partition { it.archived }

// pairwise — stops at the SHORTER collection
val labels = repos.map { it.name }.zip(repos.map { it.stars })
```

Grouping plus aggregation is a one-liner once you know `mapValues`:

```kotlin
val repoTrending = repos
    .groupBy { it.language ?: "unknown" }
    .mapValues { (_, list) -> list.sumOf { it.stars } }
    .toList()
    .sortedByDescending { (_, stars) -> stars }
```

### `fold` vs `reduce` — and why `reduce` bites

```kotlin
val total   = repos.fold(0) { acc, repo -> acc + repo.stars }   // seed value
val total2  = repos.reduce { acc, repo -> acc + repo.stars }    // 💥 on an empty list

// UnsupportedOperationException: Empty collection is not allowed.
// Use fold() whenever "zero items" is a legitimate state — i.e. always.
```

`runningFold` (and its older alias `scan`) gives you every intermediate accumulator — great for running totals:

```kotlin
(1..5).runningFold(0) { acc, n -> acc + n }   // [0, 1, 3, 6, 10, 15]
```

### Numeric reductions

```kotlin
val stars    = repos.sumOf { it.stars }              // Int (sumOf works for Int, Long, Double...)
val biggest  = repos.maxByOrNull { it.stars }        // Repo? — the ITEM
val topStars = repos.maxOf { it.stars }              // Int — the VALUE
val smallest = repos.minByOrNull { it.name.length }
val archived = repos.count { it.archived }
val avg      = repos.map { it.stars }.average()      // Double, NaN on an empty list
```

`maxBy` / `minBy` were removed in Kotlin 1.5 — always the `OrNull` versions. And check `avg.isNaN()` before showing an average of nothing to a user.

---

## 5. Collections — querying

```kotlin
repos.firstOrNull { it.archived }             // null instead of NoSuchElementException
repos.lastOrNull { it.stars > 0 }
repos.find { it.stars == 0 }                  // alias for firstOrNull
repos.singleOrNull { it.name == "kotlin" }    // null if 0 OR more than 1 match

repos.any { it.archived }                     // at least one
repos.all { it.stars > 0 }                    // every one
repos.none { it.name.isBlank() }              // zero matches

repos.indexOfFirst { it.stars > 100 }         // -1 when not found (same for indexOfLast)
```

`any` / `all` / `none` short-circuit, so they're cheap even on large collections. `none { }` is just `!any { }` — prefer whichever reads better.

### Slicing by position

```kotlin
list.take(3)
list.drop(3)
list.takeLast(2)
list.dropLast(2)
list.takeWhile { it < 5 }     // stops at the first failure
list.dropWhile { it < 5 }
```

`takeWhile` is how you paginate "until the date changes", and `drop` is how you skip headers in parsed CSV.

### Null-safe defaults

```kotlin
val size = maybeNull?.size ?: 0
val list = maybeNull.orEmpty()                    // safest: never null, never crashes

val config = overrides.ifEmpty { defaults }        // empty collection → fallback
val item   = list.getOrElse(9) { Repo.EMPTY }      // index fallback
val cached = cache.getOrPut(key) { load(key) }     // MutableMap: compute once
```

`getOrPut` is the cleanest way to write memoization / `computeIfAbsent` in Kotlin. It's only available on `MutableMap`, and the value is inserted immediately.

### Joining to a string

```kotlin
repos.joinToString(", ")

repos.joinToString(
    separator = ", ",
    prefix = "[",
    postfix = "]",
    limit = 3,
    truncated = "…",          // what to print in place of the rest
    transform = { it.name },
)
```

---

## 6. Creating collections

```kotlin
val names    = listOf("kotlin", "swift")     // read-only view
val mutable  = mutableListOf<String>()
val byId     = mapOf(1 to "one")             // read-only
val settings = mutableMapOf<String, Int>()
val unique   = setOf("a", "a", "b")          // ["a", "b"] — deduped on construction

val clean = listOfNotNull(a, b, c)           // drops nulls, no filter needed

val ids = buildList {
    add(1)
    addAll(listOf(2, 3))
}

val roles = buildMap {
    put("admin", 1)
    put("dev", 2)
}

val empty: List<Repo> = emptyList()          // prefer this to null
val ints = intArrayOf(1, 2, 3)               // primitive array — no boxing
```

Prefer `List<T>` over `Array<T>` in public APIs: arrays are invariant (`Array<String>` is not `Array<Any>`), print as `[Ljava.lang.String;@1b6d`, and don't compare by content with `==`. Use `IntArray` / `ByteArray` only when you need primitives or interop.

---

## 7. Nullability

```kotlin
val len = name?.length ?: 0                       // safe call + elvis
name?.let { println("Hello, $it") }               // block runs only when non-null
val owner = item as? Owner                        // safe cast → null, no ClassCastException
if (item is Repo) println(item.stars)             // `is` smart-casts
if (item !is Repo) return

val id = requireNotNull(intent.getStringExtra(EXTRA_ID)) { "missing EXTRA_ID" }
```

And the one rule that matters: **`!!` is a crash you scheduled for later**. Every `!!` I've reviewed in production code could have been a `?:`, an `if`, or a `requireNotNull` with a message.

> Smart-cast caveat: `is` only smart-casts local variables and `val` properties. A `var` from another class can change between the check and the use, so the compiler refuses — capture it in a local `val` first.

---

## 8. Validation and errors

Three functions, three different meanings — mixing them up makes your stack traces lie:

```kotlin
fun withdraw(amount: Int) {
    require(amount > 0) { "amount must be positive, was $amount" }  // IllegalArgumentException — caller's fault
    check(isOpen) { "account is closed" }                            // IllegalStateException — object's fault
}

val config = checkNotNull(loadConfig()) { "config not loaded" }
```

### `runCatching` — functional try/catch

```kotlin
val order = runCatching { Json.decodeFromString<Order>(json) }
    .onFailure { Log.e(TAG, "parse failed", it) }
    .getOrElse { Order.EMPTY }

val maybe = runCatching { riskyParse() }.getOrNull()
```

`runCatching` returns a `Result<T>`, so failures travel as values instead of exceptions used for control flow.

```kotlin
error("unsupported type ${type::class.simpleName}")   // throws IllegalStateException
```

> ⚠️ **Coroutine trap:** `runCatching` catches `Throwable`, **including `CancellationException`**. Swallowing that breaks structured concurrency — the coroutine keeps running after its parent was cancelled. Always rethrow it:
>
> ```kotlin
> runCatching { suspendWork() }
>     .onFailure { if (it is CancellationException) throw it }
> ```

---

## 9. Numbers

```kotlin
progress.coerceIn(0, 100)       // clamps — throws if min > max
count.coerceAtLeast(0)          // the "never negative" guard
page.coerceAtMost(lastPage)     // the "never past the end" guard

(-3).absoluteValue              // 3   (kotlin.math.absoluteValue)
3.7.roundToInt()                // 4
3.7.floor()                     // 3.0
3.2.ceil()                      // 4.0
```

The three `coerce*` functions are the kings of range validation — one line that replaces a nested `if` and is impossible to get wrong at the boundaries.

```kotlin
Int.MAX_VALUE + 1        // -2147483648 — silent overflow, no exception
```

Kotlin integers overflow **silently**, exactly like Java's. Summing money, byte counts, or anything user-generated? Widen first:

```kotlin
val total = orders.sumOf { it.amount.toLong() }   // Long accumulator, no overflow
```

---

## 10. Ranges

```kotlin
for (i in 0..size) { }        // ⚠️ includes size — classic off-by-one
for (i in 0 until size) { }   // excludes size — what you almost always want
for (i in 0..100 step 5) { }
for (i in size downTo 0) { }

if (index in list.indices) { }        // safe bounds check
val last = list.lastIndex             // size - 1
val isDigit = '5' in '0'..'9'
val contained = "kot" in "kotlin"     // `in` works on strings too (contains)
```

`0..size` instead of `0 until size` is the most common cause of `ArrayIndexOutOfBoundsException` I see in Kotlin code.

---

## 11. Sequences

A `Sequence` is lazy: nothing runs until you ask for a value, and each element flows through the whole chain instead of materializing intermediate lists.

```kotlin
val firstFive = (1..1_000_000)
    .asSequence()
    .filter { it % 2 == 0 }
    .map { it * it }
    .take(5)
    .toList()                     // [4, 16, 36, 64, 100] — stops after 5 winners
```

The same chain on a `List` would allocate two million-element lists *and* compute every square. With a sequence, `take(5)` short-circuits the whole pipeline.

```kotlin
// generateSequence stops as soon as the lambda returns null
generateSequence(1) { if (it < 100) it * 2 else null }.toList()
// [1, 2, 4, 8, 16, 32, 64]

// arbitrary lazy generators
val fibs = sequence {
    var a = 0
    var b = 1
    while (true) {
        yield(a)
        val next = a + b
        a = b
        b = next
    }
}
```

**Rule of thumb:** under ~1,000 elements, use plain collections (clearer, plenty fast). For chains of three or more operations over a large collection — or unbounded data — use `asSequence()`. Remember a sequence can only be iterated once; if you need two passes, call `.toList()` or rebuild it.

---

## 12. The utilities you use every single day

```kotlin
// Pairs and destructuring
val pair   = "kotlin" to 2011        // Pair<String, Int>
val triple = Triple(1, "a", true)
val (name, year) = pair              // destructuring declaration

// Inline validation — value or null, no if-statement
val trimmed = input.trim().takeIf { it.isNotBlank() } ?: return
val trophy  = score.takeUnless { it < 100 }?.let { "🏆" }

repeat(3) { println("attempt $it") }

// Initialization
val adapter by lazy { RepoAdapter() }           // thread-safe (SYNCHRONIZED) by default
lateinit var viewModel: FeedViewModel           // `var`, non-null, no primitives
var counter by Delegates.observable(0) { _, old, new -> println("$old -> $new") }
var name2 by someMap                            // property delegates to a Map

// Timing
val ms = measureTimeMillis { expensiveCall() }
val (value, elapsed) = measureTimedValue { compute() }   // may need @OptIn(ExperimentalTime::class) on Kotlin < 1.9

// Resource cleanup — closes even when the block throws
File("data.txt").bufferedReader().use { reader -> reader.readText() }
cursor.use { c -> while (c.moveToNext()) { /* ... */ } }

val notReady: Nothing = TODO("wire this to the real repository")   // compiles, throws NotImplementedError
```

### `Pair` vs `data class`

Use `Pair` / `Triple` for **local, short-lived** results — especially as a function return inside a single file. The moment the pair escapes the file, a tiny data class pays for itself:

```kotlin
// ✅ fine, two lines away
fun splitHeader(raw: String): Pair<String, String> {
    val scheme = raw.substringBefore(" ")
    val token = raw.substringAfter(" ")
    return scheme to token
}

// ✅ better once it crosses a boundary — named fields, copy(), equals(), hashCode()
data class AuthHeader(val scheme: String, val token: String)

val renamed = user.copy(name = "Christian")   // copy/equals/hashCode/toString/componentN for free
val (id, displayName) = user                  // componentN enables destructuring
```

A `data class` also gives you `equals`/`hashCode` based on the constructor properties — which is exactly what you need for `distinct()`, `groupBy` keys, and Compose recomposition stability.

---

## 13. Gotchas that are worth gold

These are the ones that have cost me real debugging hours.

1. **`apply` / `also` return the receiver.** They're for chaining and side effects — never for transforming. If you need a new value, use `let` / `run` / `with`.
2. **`reduce` throws on an empty collection; `fold` doesn't.** Use `fold` whenever "zero items" is a valid state.
3. **`groupBy` preserves source order; `associateBy` overwrites duplicates.** `distinctBy` keeps the *first*, `associateBy` keeps the *last*.
4. **`zip` truncates to the shorter collection.** Any leftover elements of the longer one are silently dropped.
5. **`chunked` leaves a smaller last chunk; `windowed` drops trailing partials** unless you pass `partialWindows = true`.
6. **`mapNotNull` beats `filter { }.map { }`.** One pass, and the result type is non-nullable.
7. **`!!` in production is a crash waiting to happen.** Replace it with `?:`, `requireNotNull`, or an early `return`.
8. **`String.format` is JVM-only.** In Kotlin Multiplatform use string templates or `buildString`.
9. **`0..size` is an off-by-one.** Use `0 until size` or `list.indices`.
10. **`Boolean` isn't `Comparable`.** `compareBy { it.flagged }` won't compile — map it to `Int` first.
11. **`runCatching` swallows `CancellationException`.** In coroutines, rethrow it or your jobs keep running after cancellation.
12. **A `Sequence` is single-use.** Iterate it twice and the second pass sees nothing (or re-runs the generator).

---

## 14. How I actually study this (and how to use the flashcards)

Reading a cheat sheet once does nothing. What worked for me:

1. **Import the deck into Anki** — *File → Import* → pick `kotlin-flashcards-anki.txt`. The file already declares `#separator:tab`, `#html:true`, and a deck name, so Anki parses it with no fiddling.
2. **Two minutes a day, no more.** Twelve cards per session is plenty. The point is repetition, not cramming.
3. **Write the snippet before flipping the card.** Predict the output first, then check. Recalling *incorrectly* is what actually builds the memory.
4. **Keep the PDF where you code** — second monitor, printed page, or a pinned tab. I still look up `substringAfterLast` more often than I'd like to admit.

If you use Quizlet or another tool, the same file imports as plain TSV — the format is just `front<TAB>back`.

### The one-line summary

If you're going to memorize anything from this post, memorize this:

```text
apply → configure    also → log    let → transform    run → group    with → already have it
```

Everything else you can look up in five seconds. That table you should know cold.

---

## 15. Where to practice (three resources, in this order)

A cheat sheet is only as good as the reps behind it. These are the three I actually use — in the order I'd recommend them to anyone learning Kotlin.

### 1. Exercism — Kotlin track

**[exercism.org/tracks/kotlin](https://exercism.org/tracks/kotlin)**

Free, ~70 exercises, and every solution can get **mentored by a real Kotlin engineer**. That feedback loop is the closest thing to a code review you can get for free, and it's where I'd start.

Use it for: strings, collections, ranges, and honestly the scope functions (mentors will absolutely call out an `apply` used as a transform).

| Exercise | What it drills |
|---|---|
| Two Fer, Leap, Raindrops | basics, `when`, string templates |
| Isogram, Hamming | `groupBy`, `setOf`, `zip`, `count` |
| RNA Transcription | `map`, `mapValues`, `when` expressions |
| Matching Brackets | collections as stacks, `lastOrNull`, `removeLast` |
| Flatten Array | recursive `flatMap`, `filterNotNull` |
| High Scores | `sortedDescending`, `take`, `getOrElse` |
| Phone Number | `filter`, `Regex`, `isDigit` |

**The workflow that matters:** solve it your way first, *then* read the community solutions and rewrite yours with `mapNotNull` / `fold` / `groupBy`. Reading idiomatic Kotlin is how the standard library sticks — copying it directly teaches you nothing.

### 2. LeetCode — problemset

**[leetcode.com/problemset](https://leetcode.com/problemset/)**

Set the language filter to **Kotlin** + **Easy**. LeetCode is not about idiomatic style — it's about *performance under constraints*, which is exactly where the `asSequence()` vs `List`, `fold` vs `reduce`, and `coerceIn` decisions start to matter.

| Problem | Operator to drill |
|---|---|
| Two Sum | `associate` / `getOrPut` for hash maps |
| Contains Duplicate | `toSet()`, size comparison |
| Valid Anagram | `groupingBy { }.eachCount()` |
| Group Anagrams | `groupBy { it.toCharArray().sorted() }` |
| Top K Frequent Elements | `groupBy` → `sortedByDescending` → `take` |
| Missing Number | `sumOf` |
| Single Number | `fold` with an XOR accumulator |
| Longest Common Prefix | `zip`, `takeWhile` |
| Move Zeroes | `partition` |

Two rules I follow:

- **Solve it with the standard library before micro-optimizing.** Most "easy" problems are two operators and a `?:`.
- **Never submit `!!`.** If the compiler is complaining about nullability, that *is* the hint.

Past the easy tier the returns drop fast for language practice — LeetCode teaches algorithms, not Kotlin. Grinding 500 mediums won't make your `apply`/`also` instinct any better.

### 3. Official Kotlin docs

**[kotlinlang.org/docs/getting-started.html](https://kotlinlang.org/docs/getting-started.html)**

The docs are genuinely good, and four pages cover most of this cheat sheet:

- [Idioms](https://kotlinlang.org/docs/idioms.html) — the canonical "do this, not that" page
- [Scope functions](https://kotlinlang.org/docs/scope-functions.html) — the official table (same five functions, minus the verbs)
- [Collections overview](https://kotlinlang.org/docs/collections-overview.html) — every operator, grouped by operation
- [Null safety](https://kotlinlang.org/docs/null-safety.html) — `?.`, `?:`, `!!`, smart casts

One page per day at lunch. Ten minutes, and it beats scrolling.

### The routine that worked for me

```text
Mon–Fri   1 Exercism exercise + review 2 community solutions
Saturday  2 LeetCode easies   + 1 docs page
Daily     10 flashcards       + PDF pinned in a second monitor
```

Three weeks of that and the scope-function table stops being something you look up.

---

**Download the materials again:**

- **[Kotlin Cheat Sheet — PDF](/downloads/kotlin-cheatsheet.pdf)**
- **[Kotlin Flashcards — Anki deck](/downloads/kotlin-flashcards-anki.txt)**

Found a bug in one of the snippets or know an operator I left out? Ping me on [LinkedIn](https://www.linkedin.com/in/christian-torrico/) — I keep revising this page as I learn.

