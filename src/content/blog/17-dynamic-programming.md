---
title: "Competitive Programming in Kotlin, Part 4: Knapsack, LIS, Bitmask and Digit DP"
description: "The four DP patterns that cover most contest problems: 0/1 and unbounded knapsack (and why the loop direction is the algorithm), LIS in O(n log n) with reconstruction, bitmask DP for N ≤ 20, and digit DP for counting numbers — all verified against brute force."
date: 2026-12-11
author: "Christian Torrico"
image: "https://images.unsplash.com/photo-1555949963-aa79dcee981c?auto=format&fit=crop&w=800&q=80"
tags: ["Algorithms", "Kotlin", "Competitive Programming", "Dynamic Programming"]
---

Dynamic programming has a reputation for being hard that comes from a specific failure mode: the code is short and the thinking is long. You can copy a knapsack solution and still fail, because the thing you had to get right wasn't the loops — it was *what the state means*.

This is Part 4 of the series, organised around four patterns that between them cover most DP problems you'll meet: knapsack, LIS, bitmask and digit DP. Every implementation is compiled and checked against brute force — exhaustive subsets, exhaustive permutations, and a plain loop over `0..N`.

## What you'll learn

- A five-question framework that turns a problem statement into a DP table
- Why **`downTo` vs `for`** is the entire difference between 0/1 and unbounded knapsack
- **LIS in `O(n log n)`**, including how to reconstruct the actual sequence
- **Bitmask DP** for `N ≤ 20`: TSP, assignment, and the `1 shl n` overflow
- **Digit DP** with the loose/tight walk, so you count numbers in `[0, N]` without iterating to `N`
- The Kotlin traps: memo sentinels that collide with real values, `HashMap` memoisation costs, recursion depth

---

## The framework

Before writing a loop, answer these five. If you can't, no amount of code will help:

| Question | Knapsack | LIS | TSP (bitmask) | Digit DP |
|---|---|---|---|---|
| **State** | items seen, capacity used | index in array | visited set, current node | position, tight flag, accumulator |
| **Value** | max value achievable | longest length ending here | min cost so far | count of valid completions |
| **Transition** | take / skip item | extend a shorter sequence | go to an unvisited node | try each digit |
| **Base** | `dp[0] = 0` | `len = 1` per element | `dp[{0}][0] = 0` | `pos == len` |
| **Answer** | `dp[capacity]` | `max(dp)` | `min(dp[full][v] + cost back)` | `dp` at position 0, tight |

Write these down. Most WA submissions are a *correct* implementation of a *slightly wrong* state: if `dp[i]` means "best sequence ending exactly at `i`" but your transition assumes "best so far", the code compiles and the answer is subtly off.

**Memoisation or tabulation?** Top-down (recursion + memo) is easier to derive; bottom-up is faster in Kotlin and has no stack risk. My rule: write top-down to *discover* the state, then convert to bottom-up when depth or constant factor matters.

Two Kotlin hazards in top-down DP:

```kotlin
// ✗ -1 as "not computed" breaks the moment a real value can be -1
val memo = IntArray(n) { -1 }

// ✓ impossible value, or a separate BooleanArray
val memoLong = LongArray(n) { Long.MIN_VALUE }
val computed = BooleanArray(n)

// ✗ HashMap<Pair<Int,Int>, Long> boxes two keys per entry
// ✓ flat array: pos * (target + 1) + sum
```

And the recursion-depth warning from Part 3 applies: top-down DP with a state per index on `n = 10⁵` overflows the stack before it finishes.

---

## Knapsack: 0/1

Each item can be taken **once**. `dp[w]` = best value achievable with capacity `w`.

```kotlin
fun knapsack01(weights: IntArray, values: IntArray, capacity: Int): Int {
    val dp = IntArray(capacity + 1)
    for (i in weights.indices) {
        for (w in capacity downTo weights[i]) {          // ← backwards
            dp[w] = maxOf(dp[w], dp[w - weights[i]] + values[i])
        }
    }
    return dp[capacity]
}
```

**The `downTo` is not a detail — it *is* the "each item once" constraint.** Iterating `w` upwards would let item `i` be reused: when you compute `dp[w]`, `dp[w - weights[i]]` may already have been updated *in this same item's pass*, so you counted the item twice. Backwards, `dp[w - weights[i]]` still holds the value from before item `i` was considered.

That one character difference is why these two functions appear side by side in every tutorial, and why people still get it wrong under time pressure.

<figure class="diagram">
  <img src="/images/cp/knapsack-table.svg" alt="A dp table indexed by item and capacity with the skip and take transitions into one cell" loading="lazy" />
  <figcaption><strong>Fig 1</strong> — every cell is the max of two lookups: the row above (skip this item) and the row above shifted left by the item's weight (take it). <a href="https://cp-algorithms.com/dynamic_programming/knapsack.html" target="_blank" rel="noopener noreferrer">Reference</a></figcaption>
</figure>

## Knapsack: unbounded

Each item can be taken **any number of times** — the coin-change family:

```kotlin
fun knapsackUnbounded(weights: IntArray, values: IntArray, capacity: Int): Int {
    val dp = IntArray(capacity + 1)
    for (w in 1..capacity) {                            // ← forwards
        for (i in weights.indices) {
            if (weights[i] <= w) {
                dp[w] = maxOf(dp[w], dp[w - weights[i]] + values[i])
            }
        }
    }
    return dp[capacity]
}
```

Forward iteration means `dp[w - weights[i]]` already includes item `i` — exactly the reuse you want. The classic form of the same idea is minimum coins:

```kotlin
fun coinChangeMin(coins: IntArray, amount: Int): Int {
    val dp = IntArray(amount + 1) { amount + 1 }     // amount + 1 = "unreachable"
    dp[0] = 0
    for (a in 1..amount) for (c in coins) {
        if (c <= a) dp[a] = minOf(dp[a], dp[a - c] + 1)
    }
    return if (dp[amount] > amount) -1 else dp[amount]
}
```

The `amount + 1` sentinel instead of `Int.MAX_VALUE` is deliberate: `dp[a - c] + 1` on `Int.MAX_VALUE` overflows to a negative number and then *wins* the `minOf`. A value you know is unreachable keeps the arithmetic safe.

<figure class="diagram">
  <img src="/images/cp/knapsack-direction.svg" alt="One-dimensional array iterated backwards for 0/1 knapsack and forwards for unbounded" loading="lazy" />
  <figcaption><strong>Fig 2</strong> — the same 1D array, two directions. Backwards, <code>dp[c - w]</code> is still last item's value; forwards, it already includes the current item.</figcaption>
</figure>

## Subset sum

"Can these numbers reach exactly `target`?" — the boolean version of 0/1 knapsack:

```kotlin
fun subsetSum(nums: IntArray, target: Int): Boolean {
    val dp = BooleanArray(target + 1)
    dp[0] = true
    for (x in nums) for (s in target downTo x) {      // backwards, same reason
        if (dp[s - x]) dp[s] = true
    }
    return dp[target]
}
```

Counting the *number* of ways is one line away: make it a `LongArray` and use `dp[s] += dp[s - x]`. Just remember the count can be `2ⁿ`, so take it modulo something if the problem asks — and keep the backwards loop, or you'll count permutations instead.

---

## LIS in O(n log n)

`O(n²)` DP is the version you'd derive; the `O(n log n)` version is the one that fits `n = 10⁵`, and it's shorter.

```kotlin
fun lisLength(nums: IntArray): Int {
    val tails = IntArray(nums.size)      // tails[len-1] = smallest possible tail of a length-`len` subsequence
    var size = 0
    for (x in nums) {
        var lo = 0
        var hi = size
        while (lo < hi) {                // lower_bound: first index with tails[i] >= x
            val mid = lo + (hi - lo) / 2
            if (tails[mid] < x) lo = mid + 1 else hi = mid
        }
        tails[lo] = x
        if (lo == size) size++
    }
    return size
}
```

This is patience sorting: `tails` is **not** a valid subsequence, it's the best possible ending value for each length. Two consequences:

**`tails` is sorted**, which is what makes the binary search valid — you're maintaining the invariant, not searching the real array.

**`<` vs `<=` decides strictness.** `tails[mid] < x` (lower bound) gives *strictly increasing*. `tails[mid] <= x` (upper bound) gives *non-decreasing*. Pick the wrong one and duplicates change your answer.

Reconstructing the actual sequence needs a parent array:

```kotlin
fun lisSequence(nums: IntArray): IntArray {
    val n = nums.size
    val tailIndex = IntArray(n)          // index in nums that currently sits at each length
    val parent = IntArray(n) { -1 }
    var size = 0
    for (i in 0 until n) {
        var lo = 0
        var hi = size
        while (lo < hi) {
            val mid = lo + (hi - lo) / 2
            if (nums[tailIndex[mid]] < nums[i]) lo = mid + 1 else hi = mid
        }
        tailIndex[lo] = i
        parent[i] = if (lo > 0) tailIndex[lo - 1] else -1   // predecessor at length lo
        if (lo == size) size++
    }
    val result = IntArray(size)
    var idx = tailIndex[size - 1]
    for (k in size - 1 downTo 0) {
        result[k] = nums[idx]
        idx = parent[idx]
    }
    return result
}
```

`parent[i]` is read from `tailIndex[lo - 1]`, one slot to the left of the write — so it still belongs to an *earlier* element, which is exactly the predecessor of `nums[i]` at that length. Walk `parent` backwards from the last tail and you have the sequence in `O(n)`.

---

<figure class="diagram">
  <img src="/images/cp/lis-piles.svg" alt="Array 3,1,4,1,5,9,2 with the tails array after each element" loading="lazy" />
  <figcaption><strong>Fig 3</strong> — patience piles: each element either extends the longest pile or replaces the top of the first pile it fits on. The number of piles is the LIS length; the piles themselves are not the subsequence.</figcaption>
</figure>

## Bitmask DP (N ≤ 20)

When the state is "which items have I used", encode the set as an integer: bit `i` set means item `i` is used. `2²⁰ ≈ 10⁶` states, so this is the boundary — at `N = 25` it stops being feasible.

Travelling salesman, `O(2ⁿ · n²)`:

```kotlin
fun tsp(n: Int, cost: Array<IntArray>): Int {
    if (n <= 1) return 0
    val INF = Int.MAX_VALUE / 4
    val full = 1 shl n
    val dp = Array(full) { IntArray(n) { INF } }
    dp[1][0] = 0                                  // start at node 0, only node 0 visited

    for (mask in 1 until full) {
        for (v in 0 until n) {
            val cur = dp[mask][v]
            if (cur == INF) continue              // unreachable state
            for (u in 0 until n) {
                if (mask and (1 shl u) == 0) {    // u not visited yet
                    val next = mask or (1 shl u)
                    val cand = cur + cost[v][u]
                    if (cand < dp[next][u]) dp[next][u] = cand
                }
            }
        }
    }

    var best = INF
    val all = full - 1
    for (v in 1 until n) best = minOf(best, dp[all][v] + cost[v][0])
    return best
}
```

Four things that make or break this:

**`dp[1][0] = 0`, not `dp[0][0]`.** The start node is *visited*. Initialising `dp[0][0]` means "at node 0 having visited nothing", and the final mask never quite lines up.

**`mask and (1 shl u) == 0` is the "not visited" test.** Careful with operator precedence in Kotlin: `and` binds tighter than `==` here, so this parses as `(mask and (1 shl u)) == 0` — which is what you want, but parenthesise it in your own code anyway.

**Iterate `mask` ascending.** Every transition goes from `mask` to `mask or (1 shl u)`, which is strictly larger, so ascending order is a valid topological order over states.

**`1 shl n` overflows at `n = 31`.** For `N ≤ 20` you're fine; the moment a problem says `N ≤ 30`, the mask has to be a `Long` and `full = 1L shl n`. Silent negative array sizes and `IndexOutOfBoundsException` are the symptom.

Bitmask DP also gives you the **assignment problem** (min cost to match `n` workers to `n` jobs) with the same skeleton: `dp[mask]` = min cost after assigning the first `popcount(mask)` jobs.

For enumerating **all submasks** of a mask — the trick behind several `O(3ⁿ)` DPs:

```kotlin
var sub = mask
while (sub > 0) {
    // use sub
    sub = (sub - 1) and mask
}
```

---

<figure class="diagram">
  <img src="/images/cp/bitmask-lattice.svg" alt="Subset lattice for three items with masks 0 to 7 and one-bit transitions" loading="lazy" />
  <figcaption><strong>Fig 4</strong> — every mask is a set; the arrows are the transitions that set one more bit. Layered top to bottom, that is also a valid iteration order.</figcaption>
</figure>

## Digit DP

Count how many numbers in `[0, N]` satisfy a digit property — "digit sum equals K", "no two adjacent equal digits", "contains the digit 7 exactly twice" — without iterating to `N` (which can be 10¹⁸).

The idea: build the number digit by digit, tracking whether you're still **tight** (equal to the prefix of `N`) or already **loose** (smaller, so any digit is allowed). Only loose states are memoised, because tight states depend on `N` itself.

```kotlin
fun countWithDigitSum(n: Long, target: Int): Long {
    val digits = n.toString().map { it - '0' }.toIntArray()
    val len = digits.size
    val memo = Array(len) { LongArray(target + 1) { -1L } }   // loose states only

    fun loose(pos: Int, sum: Int): Long {
        if (sum > target) return 0L                            // prune
        if (pos == len) return if (sum == target) 1L else 0L    // base
        if (memo[pos][sum] != -1L) return memo[pos][sum]

        var total = 0L
        for (d in 0..9) total += loose(pos + 1, sum + d)

        memo[pos][sum] = total
        return total
    }

    var answer = 0L
    var prefixSum = 0
    for (i in 0 until len) {
        // choose a digit strictly below digits[i]: from here the number is loose
        for (d in 0 until digits[i]) {
            if (prefixSum + d <= target) answer += loose(i + 1, prefixSum + d)
        }
        prefixSum += digits[i]        // or stay tight and continue
    }
    if (prefixSum == target) answer++  // N itself
    return answer
}
```

The structure worth internalising:

**`loose(pos, sum)` counts completions from a free position** — every digit `0..9` is allowed, so it's memo-friendly and independent of `N`.

**The top-level loop walks `N`'s digits**, and at each position tries each digit *smaller* than `digits[i]` (those make the number loose), then continues tight with `digits[i]`. After the loop, `N` itself is the only tight number left, so it's added if it satisfies the property.

**`sum > target` prunes.** Without it the state space is `len × 9·len`, which is still small — but pruning is free and it's the habit that saves you when the accumulator is expensive.

Swap the accumulator and the property and you solve a whole family: count numbers ≤ N with no repeated adjacent digits, with digit sum divisible by 3, with more 4s than 7s. The tight/loose walk doesn't change.

---

<figure class="diagram">
  <img src="/images/cp/digit-dp-tree.svg" alt="Digit tree for N = 427 showing the tight spine and the loose branches at each position" loading="lazy" />
  <figcaption><strong>Fig 5</strong> — at each digit you either pick something smaller than <code>N</code>'s digit (the number becomes loose and the rest is free) or stay tight and continue. Only loose states are memoised.</figcaption>
</figure>

## Which pattern is it?

| Problem smells like | Pattern | State |
|---|---|---|
| "pick items with a budget", "each item once" | 0/1 knapsack | capacity |
| "unlimited copies of each coin" | unbounded knapsack | capacity |
| "can a subset reach X" | subset sum | boolean per sum |
| "longest increasing / chains" | LIS (`n log n` + binary search) | tail per length |
| "visit all, N ≤ 20" | bitmask DP | `(mask, last)` |
| "count numbers up to N with property X" | digit DP | `(pos, tight, acc)` |
| "count ways modulo p" | any of the above + `Long` and mod | — |

## Complexity table

| Pattern | Time | Memory | Practical limit |
|---|---|---|---|
| 0/1 knapsack (1D) | `O(n · capacity)` | `O(capacity)` | capacity ≤ 10⁵ |
| Unbounded knapsack | `O(n · capacity)` | `O(capacity)` | capacity ≤ 10⁵ |
| Subset sum | `O(n · target)` | `O(target)` | target ≤ 10⁵ (or bitset) |
| LIS | `O(n log n)` | `O(n)` | n ≤ 10⁶ |
| Bitmask DP | `O(2ⁿ · n²)` | `O(2ⁿ · n)` | n ≤ 20 |
| Digit DP | `O(len · states · 10)` | `O(len · states)` | len ≤ 18 |

---

## Visualise it

| Tool | What it shows | Link |
|---|---|---|
| Python Tutor | step through the top-down recursion that generates each table | [pythontutor.com](https://pythontutor.com/) |
| CP-Algorithms · Knapsack | the 0/1 and unbounded tables side by side, with proofs | [cp-algorithms.com/…/knapsack.html](https://cp-algorithms.com/dynamic_programming/knapsack.html) |
| CP-Algorithms · LIS | the `O(n log n)` patience version explained formally | [cp-algorithms.com/…/longest_increasing_subsequence.html](https://cp-algorithms.com/dynamic_programming/longest_increasing_subsequence.html) |
| CP-Algorithms · Intro to DP | states, transitions and complexity, the vocabulary the digit-DP walk uses | [cp-algorithms.com/…/intro-to-dp.html](https://cp-algorithms.com/dynamic_programming/intro-to-dp.html) |

DP has the weakest visualiser coverage of the five posts, and it's worth being blunt about why: a table of numbers isn't a picture. **Figs 1–5 are the visualisation** — the transitions, the loop direction, the lattice and the digit tree — and Python Tutor is the only external tool that helps, because stepping through the recursion is how the state design becomes obvious.

## Try it

1. **Flip the knapsack loop.** Change `downTo` to `..` in `knapsack01`, run it on one item of weight 1 and capacity 10, and watch the item get used ten times.
2. **Break LIS strictness.** Use `tails[mid] <= x` in `lisLength`, feed it `[2, 2, 2]`, and compare with the strictly-increasing answer.
3. **Start TSP wrong.** Set `dp[0][0] = 0` instead of `dp[1][0]` and see which inputs still pass — the ones that fail are the interesting ones.
4. **Remove the digit-DP memo.** Comment out the `memo` array and time `countWithDigitSum(10^18, 40)` — that's what "exponential without memoisation" costs.

## The checklist I apply to every DP

1. **State, value, transition, base, answer** written down before the loop.
2. **One sentence per state**: "`dp[w]` is the maximum value using at most capacity `w`".
3. **0/1 knapsack iterates capacity backwards**; unbounded iterates forwards.
4. **Sentinels are impossible values** (`amount + 1`), never `MAX_VALUE` that can overflow.
5. **Iteration order is a topological order** over the states — prove it, don't guess.
6. **LIS uses lower_bound for strict, upper_bound for non-decreasing.**
7. **Bitmask: `dp[1][0]` start, ascending masks, `1L shl n` past 30 bits.**
8. **Digit DP memoises loose states only**, and adds `N` itself at the end.
9. **`Long` for counts and sums**, mod applied at every step.
10. **Bottom-up for `n ≥ 10⁴`** — recursion depth is a constraint too.

Next: [Part 5 — Strings](/blog/18-strings), where hashing, KMP and tries finish the series.
