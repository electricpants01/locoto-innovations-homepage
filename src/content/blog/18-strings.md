---
title: "Competitive Programming in Kotlin, Part 5: Rolling Hash, KMP and Tries"
description: "The last piece of the toolkit: O(1) substring comparison with double-modular rolling hash, KMP's prefix function (search, occurrence counting, period detection), array-backed tries, and bit-tries for maximum XOR — all brute-force verified."
date: 2026-12-12
author: "Christian Torrico"
image: "https://images.unsplash.com/photo-1542831371-29b0f74f9713?auto=format&fit=crop&w=800&q=80"
tags: ["Algorithms", "Kotlin", "Competitive Programming", "Strings"]
---

Strings are the last part of the toolkit for a reason: almost every string problem is one of three techniques in disguise. You need either **O(1) substring comparison** (hashing), **pattern matching in linear time** (KMP), or **prefix structure** (trie). Everything else — palindromes, distinct substrings, string periods — is built from those.

Part 5 closes the series. Every implementation is compiled and cross-checked: hashes against real `substring` equality, KMP against a brute-force scan, the prefix function against the definition of a border, tries against a `Set<String>`, and the bit-trie against an `O(n²)` XOR loop.

## What you'll learn

- How to build strings fast in Kotlin (`buildString`, `CharArray`, and why `+=` in a loop is a trap)
- **Double-modular polynomial hashing** with prefix and power arrays, and the `O(1)` substring comparison it enables
- Why a single 64-bit hash is often enough, and what an anti-hash test does to you
- **KMP**: the prefix function, pattern search, occurrence counting, and period detection
- **Tries**: array-backed for speed, and the bit-trie trick for maximum XOR
- When hashing is the wrong answer and you need a real structure

---

## Building strings in Kotlin

Two habits, and one trap:

```kotlin
// ✗ allocates a new string every iteration — O(n²) for a long output
var out = ""
for (i in 1..n) out += i

// ✓ StringBuilder, or the stdlib wrapper
val out = buildString {
    for (i in 1..n) append(i)
}
```

For **hot loops that read characters**, `String` is fine — `s[i]` is `O(1)` and doesn't allocate. For **character classification**, `Char.isDigit()` / `isLetter()` are convenient but slower than range checks in a tight loop; `c in '0'..'9'` compiles to two integer comparisons.

Converting between `Int` and `Char` is where most string bugs live:

```kotlin
val digit = '7' - '0'          // Int 7 — arithmetic on Char, no boxing
val char = '0' + 7             // Char '7'
val code = 'a'.code            // Int 97 — the explicit way
```

`'0' + 7` works because Kotlin defines `Char.plus(Int): Char`. Prefer `'0' + d` over `d.toChar()` for digits: the intent is clearer and you can't accidentally produce an unprintable character.

---

## Rolling hash

Goal: compare any two substrings in `O(1)`, after `O(n)` preprocessing. Treat the string as a number in base `B` modulo a large prime.

```kotlin
class DoubleHash(private val s: String) {
    companion object {
        const val M1 = 1_000_000_007L
        const val M2 = 1_000_000_009L
        const val B = 131L
    }

    private val n = s.length
    private val h1 = LongArray(n + 1)
    private val h2 = LongArray(n + 1)
    private val p1 = LongArray(n + 1)
    private val p2 = LongArray(n + 1)

    init {
        p1[0] = 1L
        p2[0] = 1L
        for (i in 0 until n) {
            val c = s[i].code.toLong() + 1        // +1 so 'a' isn't a leading zero
            h1[i + 1] = (h1[i] * B + c) % M1
            h2[i + 1] = (h2[i] * B + c) % M2
            p1[i + 1] = p1[i] * B % M1
            p2[i + 1] = p2[i] * B % M2
        }
    }

    fun hash(l: Int, r: Int): Long {              // hash of s[l, r)
        val x1 = (h1[r] - h1[l] * p1[r - l] % M1 + M1) % M1
        val x2 = (h2[r] - h2[l] * p2[r - l] % M2 + M2) % M2
        return x1 * M2 + x2                       // combine both into one key
    }

    fun equal(a: Int, b: Int, len: Int): Boolean =
        hash(a, a + len) == hash(b, b + len)
}
```

The pieces that matter, in order of how often they're wrong:

**`+1` on the character value.** If `'a'` contributes `0`, then `"ab"` and `"b"` hash identically (`0·B + 1` vs `1`). Shifting every digit into `1..26` removes that leading-zero ambiguity.

**`+ M1` before the final `% M1`.** The subtraction `h1[r] - h1[l] * p1[r-l]` can go negative, and Kotlin's `%` keeps the sign — so without the `+ M1` you get a negative hash that never equals a positive one. This is the same `((x % m) + m) % m` rule from Part 1, and it is the #1 hashing bug in Kotlin.

**Prefix and power arrays both.** `h` alone can't extract a substring; you need `p[i] = B^i mod M` to shift the prefix. Two arrays, two moduli, four arrays in total.

**Double hashing.** One modulus has collisions that can be constructed deliberately (anti-hash tests exist on Codeforces). Two independent moduli make that impractical. If you want to be faster and slightly less safe, use `ULong` arithmetic and let it wrap mod 2⁶⁴:

```kotlin
// 64-bit variant: wrapping is free, no % in the inner loop
val h = ULongArray(n + 1)
val p = ULongArray(n + 1)
```

The trade-off: `ULong` is ~3× faster per operation, and it's still probabilistic — just with a much smaller collision chance against random input, and no defence against an adversary who knows your base.

**Where hashing is the right tool:** comparing substrings (`equal`), finding duplicate substrings, longest common prefix via binary search + `equal`, palindrome checks against a reversed string, and counting distinct substrings (with a `HashSet<Long>`).

**Where it's the wrong tool:** anything where a collision is a wrong answer you can't detect — and anything where you need the positions, not just equality. That's KMP's job.

---

<figure class="diagram">
  <img src="/images/cp/rolling-hash.svg" alt="String abcab with the prefix hash array, the powers array and the substring formula" loading="lazy" />
  <figcaption><strong>Fig 1</strong> — prefix hashes plus powers turn "hash of any substring" into one subtraction and one multiplication, so comparing two substrings is <code>O(1)</code>.</figcaption>
</figure>

## KMP

Pattern search in `O(n + m)`, no backtracking. The whole algorithm is one array: the **prefix function**, `pi[i]` = the length of the longest proper prefix of `s[0..i]` that is also a suffix.

```kotlin
fun prefixFunction(s: String): IntArray {
    val n = s.length
    val pi = IntArray(n)
    var k = 0
    for (i in 1 until n) {
        while (k > 0 && s[i] != s[k]) k = pi[k - 1]   // fall back
        if (s[i] == s[k]) k++
        pi[i] = k
    }
    return pi
}

fun kmpSearch(text: String, pattern: String): List<Int> {
    if (pattern.isEmpty()) return emptyList()
    val pi = prefixFunction(pattern)
    val hits = mutableListOf<Int>()
    var k = 0
    for (i in text.indices) {
        while (k > 0 && text[i] != pattern[k]) k = pi[k - 1]
        if (text[i] == pattern[k]) k++
        if (k == pattern.length) {
            hits.add(i - pattern.length + 1)          // match ends at i
            k = pi[k - 1]                             // keep going: overlapping matches
        }
    }
    return hits
}
```

The `while` + `k = pi[k - 1]` line is the entire idea: on a mismatch you don't restart from `i - k + 1`, you reuse the longest border you already matched. That fallback is what makes it linear — each character of `text` advances `k` at most once.

Two details change behaviour:

**`k = pi[k - 1]` after a match** finds **overlapping** occurrences. Drop that line and you get non-overlapping matches only — a different problem.

**`pi[i]` is a proper prefix**, strictly shorter than the substring — which is why the fallback is `pi[k-1]` and not `pi[k]`.

The prefix function also answers classic questions with no search at all:

| Question | Answer from `pi` |
|---|---|
| Smallest period of `s` | `n - pi[n-1]` (periodic if `n % period == 0`) |
| Longest border of `s` | `pi[n-1]` |
| All borders | `pi[n-1]`, `pi[pi[n-1]-1]`, … until 0 |
| Occurrences of `s` inside `s` | count positions where `pi` reaches the length |

The period trick is worth memorising: `"abcabcabc"` has `pi[8] = 6`, `n - 6 = 3`, and `9 % 3 == 0` — it's `"abc"` three times. `"abcab"` has `pi[4] = 2`, `n - 2 = 3`, `5 % 3 != 0` — not periodic.

---

<figure class="diagram">
  <img src="/images/cp/kmp-prefix.svg" alt="ababaca with its prefix function values and borders highlighted" loading="lazy" />
  <figcaption><strong>Fig 2</strong> — <code>pi[4] = 3</code> because the prefix <code>aba</code> is also the suffix <code>aba</code>. On a mismatch you fall back to <code>pi[k−1]</code>, which is exactly that border.</figcaption>
</figure>

## Tries

A trie stores a set of strings so "is this a prefix of anything" costs `O(prefix length)`. The array-backed version is the one to use for lowercase input:

```kotlin
class Trie {
    private val next = ArrayList<IntArray>()       // 26 children per node, 0 = absent
    private val terminal = ArrayList<Boolean>()

    init {
        next.add(IntArray(26))                     // node 0 is the root
        terminal.add(false)
    }

    fun insert(word: String) {
        var node = 0
        for (ch in word) {
            val c = ch - 'a'
            if (next[node][c] == 0) {              // no such child yet
                next[node][c] = next.size          // allocate a new node
                next.add(IntArray(26))
                terminal.add(false)
            }
            node = next[node][c]
        }
        terminal[node] = true
    }

    fun contains(word: String): Boolean {
        var node = 0
        for (ch in word) {
            val c = ch - 'a'
            if (next[node][c] == 0) return false
            node = next[node][c]
        }
        return terminal[node]                       // a prefix is not a word
    }

    fun startsWith(prefix: String): Boolean {
        var node = 0
        for (ch in prefix) {
            val c = ch - 'a'
            if (next[node][c] == 0) return false
            node = next[node][c]
        }
        return true                                 // any node ends a valid prefix
    }
}
```

Four notes:

**`0` means "absent", so real nodes start at 1.** That's why `next[node][c] == 0` works as the null check and `next.size` is a safe new node id. Using `-1` instead costs an `IntArray` fill on every allocation.

**`IntArray(26)` beats `HashMap<Char, Int>`** for lowercase input: no hashing, no boxing, ~32 bytes per node. For 256-character alphabets use `IntArray(128)`; for Unicode, accept a map.

**`contains` and `startsWith` differ by one line** — `terminal[node]` vs `true`. Confusing them is the most common trie bug, and it only shows up on word/prefix pairs like (`"car"`, `"carpet"`).

**A trie is a DAG of prefixes.** Everything else follows: autocomplete (DFS from the prefix node), longest common prefix (walk until a node has two children), distinct prefix count (node count minus one).

<figure class="diagram">
  <img src="/images/cp/trie.svg" alt="Trie with car, cat and dog, terminal nodes marked and intermediate nodes marking valid prefixes" loading="lazy" />
  <figcaption><strong>Fig 3</strong> — <code>ca</code> is a node (valid prefix) but not a word; only the green nodes are terminal. <a href="https://www.cs.usfca.edu/~galles/visualization/Trie.html" target="_blank" rel="noopener noreferrer">Watch it animate</a></figcaption>
</figure>

### Bit-trie: maximum XOR pair

Same structure, two children instead of 26, bits instead of letters. For "maximise `a[i] xor a[j]`", insert every number as a 31-bit path, then for each number greedily take the opposite bit where it exists:

```kotlin
fun maxXorPair(nums: IntArray): Int {
    val next = ArrayList<IntArray>()
    next.add(IntArray(2))

    fun insert(x: Int) {
        var node = 0
        for (b in 30 downTo 0) {
            val bit = (x shr b) and 1
            if (next[node][bit] == 0) {
                next[node][bit] = next.size
                next.add(IntArray(2))
            }
            node = next[node][bit]
        }
    }
    for (x in nums) insert(x)

    var best = 0
    for (x in nums) {
        var node = 0
        var current = 0
        for (b in 30 downTo 0) {
            val bit = (x shr b) and 1
            val want = bit xor 1
            node = if (next[node][want] != 0) {
                current = current or (1 shl b)      // this bit differs: it's a 1 in the XOR
                next[node][want]
            } else {
                next[node][bit]
            }
        }
        best = maxOf(best, current)
    }
    return best
}
```

`O(31n)` instead of `O(n²)`. The greedy step is safe because a 1 in a high bit outweighs every combination of lower bits.

`for (b in 30 downTo 0)` starts at 30, not 31: `1 shl 31` is negative in Kotlin, and problems with values up to 2³⁰ fit exactly. If values can exceed 2³⁰, switch to `Long` and start at 62.

---

<figure class="diagram">
  <img src="/images/cp/bit-trie-xor.svg" alt="Bit trie with 5 and 3 inserted and the greedy opposite-bit path highlighted" loading="lazy" />
  <figcaption><strong>Fig 4</strong> — querying with <code>5 = 101</code>: take bit <code>0</code>, then <code>1</code>, and settle for <code>1</code> at the last level where no opposite exists. Result <code>5 xor 3 = 6</code>.</figcaption>
</figure>

## Which technique?

| Problem smells like | Technique | Complexity |
|---|---|---|
| "are these two substrings equal", "duplicate substrings" | **rolling hash** | `O(n)` build, `O(1)` compare |
| "does the pattern occur, and where" | **KMP** | `O(n + m)` |
| "smallest period of a string" | **prefix function** | `O(n)` |
| "longest common prefix of two suffixes" | **hash + binary search** | `O(log n)` per query |
| "is this a prefix of any word" | **trie** | `O(length)` |
| "maximum XOR of two numbers" | **bit-trie** | `O(31n)` |
| "count distinct substrings" | hash set of `O(n²)` hashes | `O(n²)` |

A warning on the last row: distinct substrings via hashing is `O(n²)` and collides in theory. Suffix automaton does it in `O(n)` if the constraints demand it — but that's a whole post of its own.

## Complexity table

| Technique | Preprocess | Per query | Memory |
|---|---|---|---|
| Double rolling hash | `O(n)` | `O(1)` | `O(n)` |
| 64-bit rolling hash (`ULong`) | `O(n)` | `O(1)` | `O(n)` |
| Prefix function / KMP | `O(m)` | `O(n)` per text | `O(m)` |
| Trie insert/search | — | `O(L)` | `O(total characters)` |
| Bit-trie | — | `O(31)` | `O(31n)` |

---

## Visualise it

| Tool | What it shows | Link |
|---|---|---|
| USFCA · Trie | insert and search with the node path highlighted | [cs.usfca.edu/…/Trie.html](https://www.cs.usfca.edu/~galles/visualization/Trie.html) |
| Python Tutor | trace `prefixFunction` and watch `k` fall back | [pythontutor.com](https://pythontutor.com/) |
| CP-Algorithms · String Hashing | the same polynomial hash with the collision analysis | [cp-algorithms.com/…/string-hashing.html](https://cp-algorithms.com/string/string-hashing.html) |
| CP-Algorithms · KMP | the formal prefix-function proof and all its applications | [cp-algorithms.com/…/prefix-function.html](https://cp-algorithms.com/string/prefix-function.html) |
| CP-Algorithms · Rabin-Karp | rolling hash used for real pattern matching | [cp-algorithms.com/…/rabin-karp.html](https://cp-algorithms.com/string/rabin-karp.html) |

The honest gap: **there is no public visualiser for rolling hash or the bit-trie.** Fig 1 and Fig 4 above are the clearest explanation of those two, which is why they're in the post rather than in a link list.

## Try it

1. **Drop the `+ M1`.** Remove it from `hash` and compare a substring with itself at a large index — a negative hash is the symptom.
2. **Remove the KMP reset.** Delete `k = pi[k - 1]` after a match, search `"aaa"` in `"aaaaa"`, and count how many occurrences you lose.
3. **Use `contains` for prefixes.** Swap `startsWith` for `contains` in a trie and find the input where the answers diverge.
4. **Start the bit-trie at 31.** Change `30 downTo 0` to `31 downTo 0` and watch `1 shl 31` turn the maximum into a negative number.

## The checklist I apply to every string problem

1. **`buildString` for output**, never `+=` in a loop.
2. **Hash: `+1` per character, `+ M` before the final `%`, two moduli** when a collision is fatal.
3. **Hash comparisons are probabilistic** — if the answer must be exact and adversarial, use KMP or a suffix structure.
4. **KMP: `pi[k-1]` for the fallback**, and `k = pi[k-1]` after a match for overlapping occurrences.
5. **Period = `n - pi[n-1]`**, valid only when it divides `n`.
6. **Trie: `0` means absent, real nodes start at 1.**
7. **`contains` checks `terminal[node]`; `startsWith` returns `true`.**
8. **`IntArray(26)`/`IntArray(2)` over maps** for fixed alphabets.
9. **Bit-trie: 30 bits for `Int`, 62 for `Long`**, never 31/63.
10. **Check the alphabet** — a trie for Unicode is a map, and the memory estimate changes completely.

---

## That's the series

Five parts, twenty-odd templates, and every one of them compiled and brute-force checked before it went in a post.

1. [Searching and basic math](/blog/14-searching-and-basic-math) — binary search (array + answer), windows, powMod, gcd, sieve, inverses, nCr
2. [Data structures](/blog/15-data-structures) — DSU, Fenwick, segment tree + lazy, sparse table, monotonic stack
3. [Graphs](/blog/16-graphs) — BFS/DFS, Dijkstra, Floyd-Warshall, Kruskal, LCA, Tarjan
4. [Dynamic programming](/blog/17-dynamic-programming) — knapsack, LIS, bitmask, digit DP
5. Strings — hashing, KMP, tries (this post)

If there's one idea that ties the five together: **the Kotlin details are the difficulty.** The algorithms are in every textbook; what decides AC is `Long` instead of `Int`, `IntArray` instead of `List<Int>`, `downTo` instead of `..`, `+ M` after a subtraction, and an explicit stack instead of recursion. Those are all in the [Kotlin cheat sheet](/blog/07-kotlin-cheat-sheet) too — keep it open while you practise.

Where to practise, if you want a starting order: **CSES Problem Set** for the structured path (Sorting and Searching → Range Queries → Graph Algorithms → DP), **LeetCode** filtered to Kotlin for interview-shaped problems, and **Codeforces Div. 3/4** for time pressure. Same advice as the cheat-sheet post, and it still holds: solve first, then read other people's Kotlin.
