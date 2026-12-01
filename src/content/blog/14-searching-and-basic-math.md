---
title: "Competitive Programming in Kotlin, Part 1: Binary Search, Two Pointers and the Math You Need"
description: "Binary search on an array and on the answer, fixed and variable sliding windows, binary exponentiation, Euclid's GCD, the sieve, modular inverses and nCr mod p — every template compiled and brute-force tested, with the Kotlin-specific traps called out."
date: 2026-12-08
author: "Christian Torrico"
image: "https://images.unsplash.com/photo-1498050108023-c5249f4df085?auto=format&fit=crop&w=800&q=80"
tags: ["Algorithms", "Kotlin", "Competitive Programming", "Math"]
---

Competitive programming has no shortage of tutorials — in C++. Kotlin gets almost none, and the ones that exist are usually transliterated C++ that fights the language at every line: `ArrayList<Int>` where an `IntArray` would do, `Scanner` where a buffered reader would, `%` operators that silently return negative values.

This is the first of five posts covering the core toolbox: searching and basic math, data structures, graphs, dynamic programming, strings. Every template here is **compiled and checked against a brute-force implementation** — random inputs, n ≤ 12, compared to the obvious slow solution. So the code isn't "probably right"; it's verified, then adapted for the constraints.

This is not an introduction to the *ideas*. It assumes you know what binary search is. It's about the **implementation, the constants, and the Kotlin details** that decide whether you get AC or WA on test 7.

## What you'll learn

- The two binary search templates, and when each one applies (array vs **answer**)
- How to write `lowerBound`/`upperBound` in Kotlin when `binarySearch` returns `-(insertionPoint + 1)`
- Fixed and variable **sliding windows** — and the property that makes them valid
- `powMod` in `O(log n)`, Euclid's GCD, and `lcm` without overflow
- The sieve, plus the smallest-prime-factor variant that also factorises numbers
- Modular inverse by Fermat and by extended Euclid (and when Fermat is wrong)
- `nCr mod p` with precomputed factorials, the way you'll write it in every contest

---

## Kotlin ground rules for CP

Three lines of setup that matter more than any algorithm:

```kotlin
val input = System.`in`.bufferedReader()
val tokens = input.readText().split(' ', '\n').filter { it.isNotEmpty() }
```

And the rules behind it:

| Rule | Why |
|---|---|
| `IntArray` / `LongArray` over `List<Int>` in hot loops | no boxing, no iterator allocation — 3–10× faster |
| `Long` for anything modular or multiplicative | `100000 * 100000` overflows `Int` silently |
| `buildString { }` instead of `s += x` in a loop | `+=` allocates a new string per iteration |
| `binarySearch` exists, `lower_bound` doesn't | returns `-(insertionPoint + 1)`, not an index |
| `1 shl k` overflows at `k = 31` | use `1L shl k` |
| Avoid deep recursion (`dfs` on 10⁵ nodes) | `StackOverflowError`; use an explicit stack |

`Scanner` is the one thing to avoid outright: it's built on a 1 KB buffer and a regex, and it will TLE on input larger than ~10⁵ numbers. `readLine()` in a loop is fine for text; a full `readText()` split is the fastest thing available in the stdlib.

---

## Binary search on an array

`java.util.Arrays.binarySearch` gives you *an* index if the element exists and a negative encoding if it doesn't. Competitive problems usually need "first index where something is true", which is a different function:

```kotlin
fun lowerBound(a: IntArray, target: Int): Int {
    var lo = 0
    var hi = a.size
    while (lo < hi) {
        val mid = lo + (hi - lo) / 2
        if (a[mid] < target) lo = mid + 1 else hi = mid
    }
    return lo
}

fun upperBound(a: IntArray, target: Int): Int {
    var lo = 0
    var hi = a.size
    while (lo < hi) {
        val mid = lo + (hi - lo) / 2
        if (a[mid] <= target) lo = mid + 1 else hi = mid
    }
    return lo
}
```

`lowerBound` returns `a.count { it < target }`, `upperBound` returns `a.count { it <= target }` — that's the definition to keep in your head, and it's exactly what the brute-force check above asserts. The number of occurrences of `target` is `upperBound(a, target) - lowerBound(a, target)`.

Four details that decide AC vs WA:

**`hi = a.size`, not `a.size - 1`.** This template is half-open: the answer lives in `[lo, hi]`, and `hi` is allowed to be `n` (meaning "not found, goes at the end"). Mixing half-open bounds with a `lo <= hi` loop is the classic infinite-loop/off-by-one generator.

**`mid = lo + (hi - lo) / 2`, not `(lo + hi) / 2`.** Identical in `Int`, but the moment you binary search over `Long` values up to 10¹⁸, `(lo + hi)` overflows.

**`<` vs `<=` is the whole difference between the two functions.** `a[mid] < target → lo = mid + 1` skips equal values (lower bound); `a[mid] <= target → lo = mid + 1` skips them too but from the other side (upper bound).

**The array must be sorted**, and if you sort it inside the loop you've written `O(n log² n)` and will TLE.

Idiomatic Kotlin uses these constantly, so they're worth memorising rather than deriving:

```kotlin
val sorted = intArrayOf(1, 3, 3, 5, 9).sortedArray()
val firstAtLeast3 = lowerBound(sorted, 3)   // 1
val firstAbove3   = upperBound(sorted, 3)   // 3
val countOf3      = upperBound(sorted, 3) - lowerBound(sorted, 3)   // 2
```

---

<figure class="diagram">
  <img src="/images/cp/binary-search-bounds.svg" alt="Array 1,3,3,5,9 with lo, mid and hi markers, then the halved window" loading="lazy" />
  <figcaption><strong>Fig 1</strong> — <code>lowerBound(a, 3)</code>: the window halves until <code>lo</code> is the first index whose value is ≥ 3. <a href="https://www.cs.usfca.edu/~galles/visualization/Search.html" target="_blank" rel="noopener noreferrer">Watch it step</a></figcaption>
</figure>

## Binary search on the answer

The template that solves half of the "binary search" problems on LeetCode is the same three lines, with `ok` as a black box:

```kotlin
// First x in [lo, hi] for which ok(x) is true. Requires ok to be monotone:
// false, false, ..., false, true, true, ..., true
fun firstTrue(lo: Int, hi: Int, ok: (Int) -> Boolean): Int {
    var l = lo
    var r = hi
    while (l < r) {
        val mid = l + (r - l) / 2
        if (ok(mid)) r = mid else l = mid + 1
    }
    return l
}
```

Everything else is writing `ok`. The classic: *ship packages within `days` days, minimise the capacity*.

```kotlin
fun canShip(weights: IntArray, days: Int, capacity: Int): Boolean {
    var used = 1
    var current = 0
    for (w in weights) {
        if (current + w > capacity) { used++; current = 0 }
        current += w
    }
    return used <= days
}

fun minShipCapacity(weights: IntArray, days: Int): Int = firstTrue(
    lo = weights.max(),   // can't carry more than the heaviest single item
    hi = weights.sum(),   // one day for everything: always feasible
) { cap -> canShip(weights, days, cap) }
```

The three questions to answer before trusting a `firstTrue` call:

| Question | In this example |
|---|---|
| Is `ok` monotone? | More capacity never requires more days ✔ |
| Is `lo` feasible-or-not? | `lo = max(weights)` may already be feasible; `firstTrue` returns `lo` when it is ✔ |
| Is `hi` guaranteed feasible? | `sum` ships everything in one day ✔ |

Get the last one wrong — pass `hi = 10⁹` when the answer is bigger — and `firstTrue` returns `hi`, which looks like a real answer and is silently wrong. The safe habit: compute `hi` from the data (`sum`, `max`, `n`) instead of guessing.

Cost: `O(n log(range))`. With `range ≤ 10⁹` that's ~30 passes over the array, which is why the predicate is where the constant factor matters — keep it allocation-free.

---

## Two pointers and sliding windows

Both techniques rest on the same property: **the window only ever moves forward**. If adding an element can never make the condition *easier*, you can maintain a window with two indices instead of re-scanning.

### Fixed-size window

```kotlin
fun maxSumOfK(nums: IntArray, k: Int): Int {
    var window = 0
    for (i in 0 until k) window += nums[i]
    var best = window
    for (i in k until nums.size) {
        window += nums[i] - nums[i - k]   // add the new, drop the old: O(1) per step
        if (window > best) best = window
    }
    return best
}
```

The whole trick is `+= nums[i] - nums[i - k]`. Recompute the sum inside the loop and you've turned `O(n)` into `O(nk)` — the most common reason a correct sliding window still TLEs.

### Variable-size window

```kotlin
fun minSubArrayLen(target: Int, nums: IntArray): Int {
    var left = 0
    var sum = 0
    var best = Int.MAX_VALUE
    for (right in nums.indices) {
        sum += nums[right]
        while (sum >= target) {              // shrink while the window is still valid
            best = minOf(best, right - left + 1)
            sum -= nums[left]
            left++
        }
    }
    return if (best == Int.MAX_VALUE) 0 else best
}
```

The shape is always: **expand with `right`, then shrink with `while` while the invariant holds, recording the answer inside the `while`.** The invariant here is `sum < target` being the *stop* condition — if you record the answer after the `while` instead of inside it, you'll measure windows that already broke the invariant.

This one requires **positive numbers**. With negatives, shrinking can increase the sum, the window stops being monotone, and you need prefix sums + a different technique.

### The one you'll write most: longest window with distinct characters

```kotlin
fun longestUniqueSubstring(s: String): Int {
    val lastSeen = IntArray(128) { -1 }   // ASCII; use HashMap<Char, Int> for Unicode
    var best = 0
    var left = 0
    for (right in s.indices) {
        val c = s[right].code
        if (lastSeen[c] >= left) left = lastSeen[c] + 1   // jump, don't crawl
        lastSeen[c] = right
        best = maxOf(best, right - left + 1)
    }
    return best
}
```

Two Kotlin-specific notes. `IntArray(128)` is a lookup table with no hashing — noticeably faster than `HashMap<Char, Int>` for ASCII input, and it's the version I write by default. And `if (lastSeen[c] >= left) left = ...` is not the same as `left = maxOf(left, lastSeen[c] + 1)`... except that it is: the guard prevents moving `left` *backwards* when the last occurrence of `c` was in a window we already discarded. Drop the guard and the algorithm breaks on `"abba"` — a bug worth reproducing once by hand.

---

<figure class="diagram">
  <img src="/images/cp/sliding-window.svg" alt="Fixed window sliding by one and a variable window with left and right pointers" loading="lazy" />
  <figcaption><strong>Fig 2</strong> — the fixed window subtracts the element that left and adds the one that arrived; the variable window shrinks from the left while the condition still holds.</figcaption>
</figure>

## Binary exponentiation

`Math.pow` returns `Double` and loses precision past 2⁵³, so every problem that says "output modulo 10⁹+7" needs this:

```kotlin
const val MOD = 1_000_000_007L

fun powMod(base: Long, exp: Long, mod: Long): Long {
    var b = base % mod
    var e = exp
    var result = 1L
    if (mod == 1L) return 0L
    while (e > 0) {
        if (e and 1L == 1L) result = result * b % mod
        b = b * b % mod
        e = e shr 1
    }
    return result
}
```

`O(log exp)` multiplications — 60 for `exp` up to 10¹⁸. Three things about that function are load-bearing:

**Everything is `Long`.** `b * b` with `b < 10⁹` is up to 10¹⁸, which overflows `Int` (max 2.1×10⁹) and prints a negative number. If your modulus is close to 10⁹, `Long` is mandatory; if it's close to 10¹⁸ you need `BigInteger` or a 128-bit trick.

**`base % mod` happens once, at the start.** Skip it and a base of `mod + 5` squares into something already reduced — still correct, but you lose the guarantee that intermediates stay under 10¹⁸.

**`mod == 1` returns 0 immediately.** Every value is congruent to 0 modulo 1 — including `powMod(a, 0, 1)`, which the loop alone would report as `1`, because it returns the multiplicative identity before ever multiplying. One guard, one whole class of wrong answer gone.

`e and 1L == 1L` is the Kotlin way to say "exp is odd" — faster than `% 2` and it reads as the bit test it actually is.

---

<figure class="diagram">
  <img src="/images/cp/pow-bits.svg" alt="Exponent 13 in binary with the squaring chain b, b2, b4, b8" loading="lazy" />
  <figcaption><strong>Fig 3</strong> — every bit of the exponent is one squaring of the base; only the bits set to 1 get multiplied into the result.</figcaption>
</figure>

## GCD and LCM

Euclid's algorithm, iterative (recursion is fine, but this is called inside loops):

```kotlin
fun gcd(a: Long, b: Long): Long {
    var x = if (a < 0) -a else a
    var y = if (b < 0) -b else b
    while (y != 0L) {
        val t = x % y
        x = y
        y = t
    }
    return x
}

fun lcm(a: Long, b: Long): Long =
    if (a == 0L || b == 0L) 0L else a / gcd(a, b) * b
```

Note the order in `lcm`: **divide first, multiply second**. `a * b` overflows `Long` for values above ~3×10⁹, and the overflow happens *before* the division — `a * b / g` gives a garbage answer where `a / g * b` is exact. That's a one-line difference between AC and WA, and I've written it wrong more than once.

The absolute values at the top matter for input with negative numbers: Kotlin's `%` keeps the sign of the dividend, so `gcd(-4, 6)` with a naive loop returns `-2`. Contest inputs are usually positive — `nCr` and `powMod` are not.

Extended Euclid, for when you need the modular inverse of a number whose modulus isn't prime:

```kotlin
// Returns [g, x, y] with a*x + b*y = g = gcd(a, b)
fun extGcd(a: Long, b: Long): LongArray {
    if (b == 0L) return longArrayOf(a, 1L, 0L)
    val sub = extGcd(b, a % b)
    return longArrayOf(sub[0], sub[2], sub[1] - (a / b) * sub[2])
}
```

Returning a `LongArray` instead of a `Triple<Long, Long, Long>` is deliberate: `Triple` boxes three `Long`s on every recursive call, and this runs `O(log n)` deep.

---

## Sieve of Eratosthenes

```kotlin
fun sieve(n: Int): BooleanArray {
    val isPrime = BooleanArray(n + 1) { true }
    if (n >= 0) isPrime[0] = false
    if (n >= 1) isPrime[1] = false
    var i = 2
    while (i.toLong() * i <= n) {
        if (isPrime[i]) {
            var j = i * i
            while (j <= n) {
                isPrime[j] = false
                j += i
            }
        }
        i++
    }
    return isPrime
}
```

`O(n log log n)`, and three details keep it fast and safe:

**`j` starts at `i * i`.** Every composite below `i²` has already been struck by a smaller prime. Start at `2i` and you double the work.

**`i.toLong() * i <= n`.** With `i * i` computed in `Int`, a sieve up to `n = 2_000_000_000` overflows and the loop either stops early or runs forever. `toLong()` costs nothing in the loop condition.

**`n + 1` size.** An `IntArray(n)` for a sieve over `0..n` is the off-by-one that produces a runtime exception on the last index.

The variant worth knowing is the **smallest prime factor** sieve, because it also factorises:

```kotlin
fun smallestPrimeFactor(n: Int): IntArray {
    val spf = IntArray(n + 1) { it }
    var i = 2
    while (i.toLong() * i <= n) {
        if (spf[i] == i) {                       // i is prime
            var j = i * i
            while (j <= n) {
                if (spf[j] == j) spf[j] = i      // only set it once
                j += i
            }
        }
        i++
    }
    return spf
}

fun factorize(n: Int, spf: IntArray): List<Int> {
    val factors = mutableListOf<Int>()
    var x = n
    while (x > 1) {
        factors += spf[x]
        x /= spf[x]
    }
    return factors
}
```

Factorization in `O(log n)` per query, for `O(n log log n)` of setup. If a problem asks "how many distinct prime factors does each number up to 10⁶ have", this is the tool, not trial division.

---

<figure class="diagram">
  <img src="/images/cp/sieve-grid.svg" alt="Numbers 1 to 50 with composites struck out and primes highlighted" loading="lazy" />
  <figcaption><strong>Fig 4</strong> — the sieve up to 50: multiples of 2, 3 and 5 are crossed out, and nothing above 7 needs to start a new crossing. <a href="https://cp-algorithms.com/algebra/sieve-of-eratosthenes.html" target="_blank" rel="noopener noreferrer">Reference</a></figcaption>
</figure>

## Modular inverse

You need `a⁻¹ mod m` whenever you divide under a modulus — which is every combinatorics problem that says "modulo 10⁹+7".

**Fermat's little theorem** (modulus prime, `a` not a multiple of `p`):

```kotlin
fun modInverseFermat(a: Long, p: Long): Long = powMod(a, p - 2, p)
```

Two lines, `O(log p)` — because `a^(p-1) ≡ 1`, so `a^(p-2) ≡ a⁻¹`. It's the version to write when `p = 1_000_000_007`. It is **wrong** when `p` is composite (`a^(p-2)` isn't the inverse) or when `a` is a multiple of `p` (no inverse exists at all).

**Extended Euclid** works for any coprime pair:

```kotlin
fun modInverseExt(a: Long, m: Long): Long {
    val r = extGcd(a, m)
    if (r[0] != 1L) return -1L          // not coprime → no inverse exists
    val inv = r[1] % m
    return if (inv < 0) inv + m else inv
}
```

That `if (inv < 0)` is not defensive style — it's required. Kotlin's `%` returns a negative result for a negative dividend, so `-3 % 7` is `-3`, not `4`. Every modular result in Kotlin needs the same treatment (or `Math.floorMod`, which does it for you):

```kotlin
fun mod(a: Long, m: Long): Long = ((a % m) + m) % m
```

Judging by how often it shows up in wrong submissions, this is the most common arithmetic bug in Kotlin CP code.

| Situation | Use |
|---|---|
| `m` prime, `a % m != 0` | Fermat — 2 lines |
| `m` composite, `gcd(a, m) = 1` | Extended Euclid |
| `a` is a multiple of `m` | No inverse exists; the problem is asking something else |
| Many inverses under the same prime `m` | Precompute `invFact` once (next section) |

---

## nCr mod p with precomputed factorials

`nCr` where `n` is up to 10⁶ and you have thousands of queries. Compute factorials once, invert once, answer in `O(1)`:

```kotlin
fun factorials(n: Int, mod: Long): Pair<LongArray, LongArray> {
    val fact = LongArray(n + 1)
    val invFact = LongArray(n + 1)
    fact[0] = 1L
    for (i in 1..n) fact[i] = fact[i - 1] * i % mod

    invFact[n] = powMod(fact[n], mod - 2, mod)      // one inverse total
    for (i in n downTo 1) invFact[i - 1] = invFact[i] * i % mod
    return fact to invFact
}

fun nCr(n: Int, r: Int, fact: LongArray, invFact: LongArray, mod: Long): Long {
    if (r < 0 || r > n) return 0L
    return fact[n] * invFact[r] % mod * invFact[n - r] % mod
}
```

The trick in `factorials` is the **downward** loop: instead of inverting each factorial (10⁶ exponentiations), invert the largest one and walk back up with `invFact[i-1] = invFact[i] * i`. Total setup `O(n + log p)`, then every query is two multiplications.

Three constraints to check before using it:

- **`mod` must be prime and larger than `n`.** If `n ≥ mod`, `fact[n]` becomes 0 and every answer collapses to 0. That's not a code bug; the formula doesn't apply.
- **Memory**: two `LongArray`s of `n + 1` is 16 bytes per element — 16 MB at 10⁶. Usually fine, worth checking against the limit.
- For small `n` (≤ 1000) with many queries, Pascal's triangle in `O(n²)` setup is simpler and needs no inverse at all:

```kotlin
// No inverses, works for composite moduli
fun pascal(n: Int, mod: Long): Array<LongArray> {
    val c = Array(n + 1) { LongArray(n + 1) }
    for (i in 0..n) {
        c[i][0] = 1L
        for (j in 1..i) c[i][j] = (c[i - 1][j - 1] + c[i - 1][j]) % mod
    }
    return c
}
```

---

## Complexity table

| Technique | Setup | Per query | Notes |
|---|---|---|---|
| `lowerBound` / `upperBound` | `O(n log n)` sort | `O(log n)` | needs sorted input |
| Binary search on the answer | — | `O(log range · f(n))` | `f` must be monotone |
| Fixed sliding window | — | `O(n)` total | window size constant |
| Variable sliding window | — | `O(n)` total | non-negative values |
| `powMod` | — | `O(log exp)` | all operands `Long` |
| `gcd` | — | `O(log min(a,b))` | iterative |
| `sieve` | `O(n log log n)` | `O(1)` per test | `O(n)` memory |
| SPF sieve | `O(n log log n)` | `O(log n)` per factorise | doubles as a factoriser |
| `modInverseExt` | — | `O(log m)` | works for composite `m` |
| `nCr` precomputed | `O(n + log p)` | `O(1)` | `p` prime, `p > n` |
| Pascal triangle | `O(n²)` | `O(1)` | no inverse needed |

---

## Visualise it

| Tool | What it shows | Link |
|---|---|---|
| USFCA · Binary Search | animated `lo` / `mid` / `hi` on any array you type in | [cs.usfca.edu/…/Search.html](https://www.cs.usfca.edu/~galles/visualization/Search.html) |
| VisuAlgo · Binary Search Tree | the ordered structure `lowerBound` assumes | [visualgo.net/en/bst](https://visualgo.net/en/bst) |
| VisuAlgo · Sorting | why the sort step before binary search costs `n log n` | [visualgo.net/en/sorting](https://visualgo.net/en/sorting) |
| Python Tutor | step through `powMod` or extended Euclid frame by frame | [pythontutor.com](https://pythontutor.com/) |
| CP-Algorithms | text reference for modular arithmetic, fast exponentiation, sieve, nCr | [cp-algorithms.com](https://cp-algorithms.com/) |

One honest gap: **there is no good public visualiser for `nCr mod p`, extended Euclid or the SPF sieve.** Figs 3–4 above are the clearest explanation I know of for those, and CP-Algorithms is the reference to read next.

## Try it

1. **Break the lower bound.** Change `hi = a.size` to `a.size - 1` and count occurrences of a target larger than every element — then explain the `IndexOutOfBoundsException`.
2. **Widen the search bounds.** In `minShipCapacity`, pass `hi = 10_000` while `weights.sum()` is bigger, and print what `firstTrue` returns. This is the "silently plausible wrong answer" case.
3. **Overflow `lcm`.** Compute `a * b / gcd(a, b)` for `a = b = 3_000_000_000` and watch it go negative, then fix it with the divide-first order.
4. **Invert with a composite modulus.** Call `modInverseFermat(a, 12)` and check `a * inv % 12` — it isn't 1. Then switch to `modInverseExt` and compare.

## The checklist I apply to every problem in this family

1. **Binary search bounds are half-open** `[lo, hi)`, and `hi` can equal `n`.
2. **`mid` is `lo + (hi - lo) / 2`**, so it survives `Long`.
3. **The predicate is monotone**, and both `lo` and `hi` are justified from the data.
4. **Sliding windows only move forward** — and values are non-negative when the window shrinks.
5. **Window updates are `O(1)`** (`+= new - old`), never a re-scan.
6. **All modular arithmetic uses `Long`**, and every subtraction goes through `((x % m) + m) % m`.
7. **`lcm` divides before multiplying.**
8. **Sieve loops start at `i * i`** and compare `i.toLong() * i <= n`.
9. **`nCr` precomputation is only used when `p` is prime and `p > n`.**
10. **Inverses come from Fermat only for prime moduli** — otherwise extended Euclid.

Next: [Part 2 — Data Structures](/blog/15-data-structures), where DSU, Fenwick, segment trees, sparse tables and monotonic stacks take over.
