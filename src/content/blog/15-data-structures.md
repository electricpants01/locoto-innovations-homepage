---
title: "Competitive Programming in Kotlin, Part 2: DSU, Fenwick, Segment Trees and Monotonic Stacks"
description: "The five data structures that cover most range and connectivity problems — DSU, Fenwick, segment tree with lazy propagation, sparse table and monotonic stacks — implemented in Kotlin, verified against brute force, with the boxing and overflow traps of each."
date: 2026-12-09
author: "Christian Torrico"
image: "https://images.unsplash.com/photo-1550439062-609e1531270e?auto=format&fit=crop&w=800&q=80"
tags: ["Algorithms", "Kotlin", "Competitive Programming", "Data Structures"]
---

There's a point in every contest career where the naive solution is correct but too slow, and the answer is always one of about five data structures. DSU for connectivity. Fenwick or a segment tree for ranges. A sparse table when the array never changes. A monotonic stack when you need "the next element that beats this one".

This is Part 2 of the series. Every implementation below is compiled and checked against a brute-force version on random inputs — connectivity against BFS, range sums against a plain array, RMQ against a linear scan. The Kotlin specifics get their own paragraphs, because that's where the constant factor and the silent bugs live.

## What you'll learn

- **DSU** with union by size and path compression — iterative, so it never blows the stack
- **Fenwick** in 12 lines, including the `lowerBound` trick for "first prefix ≥ target"
- A **segment tree** for point updates, and the **lazy** version for range updates
- **Sparse table** RMQ: `O(n log n)` build, `O(1)` queries, and why only for idempotent operations
- **Monotonic stack/queue** patterns: next greater, largest rectangle, sliding maximum
- Which structure to reach for, given the constraints in the problem statement

---

## Arrays, not collections

Every structure in this post is built on `IntArray`/`LongArray`. That's not micro-optimisation for its own sake:

```kotlin
val a = IntArray(n)              // 4 bytes per element, no boxing
val b = mutableListOf<Int>()     // a reference per element, plus Integer objects
val c = Array(n) { IntArray(n) } // n×n grid, no per-row boxing
```

`List<Int>` boxes every value into `java.lang.Integer`, and on a 2×10⁵ array with 10⁶ operations the difference between `IntArray` and `MutableList<Int>` is routinely 2–3× the runtime. Use `IntArray` for anything you'll touch in a loop, and only convert at the boundary (`toList()` for output).

The other constant-factor rule: **avoid allocating inside a loop.** A segment tree that creates a `LongArray` per query is slower than the naive solution up to surprisingly large `n`.

---

## DSU (Disjoint Set Union)

Union by size plus path compression, `O(α(n))` per operation — effectively constant. The important detail is that `find` is **iterative**: recursion depth here is the depth of the union tree, and with a bad insertion order that can approach `n`.

```kotlin
class DSU(n: Int) {
    private val parent = IntArray(n) { it }
    private val size = IntArray(n) { 1 }
    var components = n
        private set

    fun find(x: Int): Int {
        var root = x
        while (parent[root] != root) root = parent[root]     // walk to the root

        var cur = x
        while (parent[cur] != cur) {                          // compress the path
            val next = parent[cur]
            parent[cur] = root
            cur = next
        }
        return root
    }

    fun union(a: Int, b: Int): Boolean {
        var ra = find(a)
        var rb = find(b)
        if (ra == rb) return false
        if (size[ra] < size[rb]) { val t = ra; ra = rb; rb = t }  // bigger tree wins
        parent[rb] = ra
        size[ra] += size[rb]
        components--
        return true
    }

    fun connected(a: Int, b: Int): Boolean = find(a) == find(b)
}
```

Four things that make this the version to keep:

**Union by size, not union by "whatever".** Attaching the smaller tree under the larger keeps depth `O(log n)` *before* compression even applies. Without it, a path like `1→2→3→…→n` makes `find(n)` linear, and compression only fixes it after the first expensive call.

**The `size` array indexes by root.** `size[ra] += size[rb]` after choosing `ra` as the new root — write it before the swap and you'll resize the tree that's no longer a root.

**Two loops in `find`.** The first finds the root; the second rewires every node on the path to it. One-loop versions that compress while searching work too, but this one is easy to read and equally fast.

**`components` as a counter, not a recount.** Problems like "number of provinces" or "detect the cycle that closes the graph" need the component count after every union — tracking it in `union` costs nothing.

Typical uses: counting connected components, cycle detection in an undirected graph, Kruskal's MST (Part 3), and "are these two items in the same group" queries that arrive online.

---

<figure class="diagram">
  <img src="/images/cp/dsu-union.svg" alt="Two small trees merging, then a path compressed to point at the new root" loading="lazy" />
  <figcaption><strong>Fig 1</strong> — union attaches the smaller tree under the larger root; the next <code>find</code> rewires every node on the path straight to the root. <a href="https://visualgo.net/en/ufds" target="_blank" rel="noopener noreferrer">Watch it animate</a></figcaption>
</figure>

## Fenwick tree (BIT)

For prefix sums with point updates, the Fenwick tree is ~12 lines and beats a segment tree on constant factor. Indexing is **1-based internally** — the classic source of off-by-one pain, so the public API below takes 0-based indices and translates.

```kotlin
class Fenwick(private val n: Int) {
    private val tree = LongArray(n + 1)

    fun add(index: Int, delta: Long) {
        var i = index + 1
        while (i <= n) {
            tree[i] += delta
            i += i and -i     // jump to the next node that covers this index
        }
    }

    fun prefix(index: Int): Long {
        var sum = 0L
        var i = index + 1
        while (i > 0) {
            sum += tree[i]
            i -= i and -i     // strip the lowest set bit
        }
        return sum
    }

    fun rangeSum(left: Int, right: Int): Long =
        prefix(right) - if (left == 0) 0L else prefix(left - 1)
}
```

`i and -i` is the lowest set bit; `i += i and -i` walks **up** the tree, `i -= i and -i` walks **down**. That's the entire structure. Three details:

**`Long` for the tree.** Prefix sums overflow `Int` around 2×10⁹, which is one array of 10⁵ values near 10⁴ — well within contest range.

**The `left == 0` guard.** `prefix(-1)` with a 0-based index means "index -1 → i = 0", and the loop simply doesn't execute, so `prefix(left - 1)` on `left = 0` returns 0 naturally... in *this* implementation. Write the guard anyway: it documents the boundary and survives a refactor to 1-based indexing.

**Building is `O(n log n)` with `n` calls to `add`.** For `n = 10⁶` that's noticeable; the `O(n)` build is `tree[i] += a[i]; val p = i + (i and -i); if (p <= n) tree[p] += tree[i]`. Only worth it when the initial array is huge and the queries are few.

The trick that makes Fenwick punch above its weight is **binary lifting over the tree** — finding the first index whose prefix reaches a target, in `O(log n)`:

```kotlin
// Smallest index whose prefix sum is >= target, or n if none.
// Requires all values to be non-negative.
fun lowerBound(target: Long): Int {
    var pos = 0
    var remaining = target
    var step = Integer.highestOneBit(n)
    while (step > 0) {
        if (pos + step <= n && tree[pos + step] < remaining) {
            pos += step
            remaining -= tree[pos]
        }
        step = step shr 1
    }
    return pos   // 0-based: everything before `pos` sums to < target
}
```

This is how you solve "k-th smallest element with dynamic counts" or "which prefix crosses the budget" without a balanced tree. It only works when values are non-negative — with negatives, prefix sums aren't monotone and the descent is meaningless.

**Fenwick vs segment tree**: if the operation is invertible (sum, xor) and you only need point updates, Fenwick is smaller, faster and harder to get wrong. The moment you need range updates, range min/max, or non-invertible merges, you need the next section.

---

<figure class="diagram">
  <img src="/images/cp/fenwick-tree.svg" alt="Eight Fenwick nodes above the array with the ranges each covers, and lowbit jumps 1 to 2 to 4 to 8" loading="lazy" />
  <figcaption><strong>Fig 2</strong> — each <code>t[i]</code> covers <code>lowbit(i)</code> elements. <code>update</code> walks up (<code>i += i and -i</code>), <code>prefix</code> walks down.</figcaption>
</figure>

## Segment tree with point updates

Range query plus point update, `O(log n)` each. The recursive form is the one to memorise because the lazy version is a small edit of it:

```kotlin
class SegmentTree(private val n: Int) {
    private val tree = LongArray(4 * n)

    fun build(a: IntArray) = build(1, 0, n - 1, a)

    private fun build(node: Int, l: Int, r: Int, a: IntArray) {
        if (l == r) { tree[node] = a[l].toLong(); return }
        val mid = (l + r) / 2
        build(node * 2, l, mid, a)
        build(node * 2 + 1, mid + 1, r, a)
        tree[node] = tree[node * 2] + tree[node * 2 + 1]
    }

    fun update(pos: Int, value: Long) = update(1, 0, n - 1, pos, value)

    private fun update(node: Int, l: Int, r: Int, pos: Int, value: Long) {
        if (l == r) { tree[node] = value; return }
        val mid = (l + r) / 2
        if (pos <= mid) update(node * 2, l, mid, pos, value)
        else update(node * 2 + 1, mid + 1, r, pos, value)
        tree[node] = tree[node * 2] + tree[node * 2 + 1]   // recompute on the way up
    }

    fun query(ql: Int, qr: Int): Long = query(1, 0, n - 1, ql, qr)

    private fun query(node: Int, l: Int, r: Int, ql: Int, qr: Int): Long {
        if (qr < l || r < ql) return 0L                    // disjoint: identity for sum
        if (ql <= l && r <= qr) return tree[node]          // fully covered
        val mid = (l + r) / 2
        return query(node * 2, l, mid, ql, qr) + query(node * 2 + 1, mid + 1, r, ql, qr)
    }
}
```

The `4 * n` allocation, the three-case `query` (`disjoint` → identity, `covered` → return, otherwise recurse), and the `mid` boundaries `[l, mid]` / `[mid + 1, r]` are the parts to get right. Getting `mid` wrong gives you infinite recursion or a silently wrong answer.

Swapping `+` for `minOf`/`maxOf` and returning `Long.MAX_VALUE`/`Long.MIN_VALUE` for the disjoint case turns this into a range-min tree — with one caveat: for min/max the identity element must not be a real value, or a disjoint query can win. That's exactly why a sparse table (below) is nicer for static min.

---

<figure class="diagram">
  <img src="/images/cp/segment-tree.svg" alt="Eight leaves with parent nodes holding range sums, up to the root 31" loading="lazy" />
  <figcaption><strong>Fig 3</strong> — leaves are the array, every internal node is the sum of its range. A range query touches <code>O(log n)</code> nodes, not the whole array. <a href="https://visualgo.net/en/segmenttree" target="_blank" rel="noopener noreferrer">Watch it animate</a></figcaption>
</figure>

## Lazy propagation

Add `delta` to every element in `[l, r]`, and query sums. Naively that's `O(n)` per update; with lazy propagation it's `O(log n)`.

The idea: when a node's range is **entirely** covered by an update, don't touch the children — annotate the node with a pending `lazy` value and stop. That pending value is pushed down only when someone later needs to descend into the children.

```kotlin
class LazySegmentTree(private val n: Int) {
    private val sum = LongArray(4 * n)
    private val lazy = LongArray(4 * n)

    fun build(a: IntArray) = build(1, 0, n - 1, a)

    private fun build(node: Int, l: Int, r: Int, a: IntArray) {
        if (l == r) { sum[node] = a[l].toLong(); return }
        val mid = (l + r) / 2
        build(node * 2, l, mid, a)
        build(node * 2 + 1, mid + 1, r, a)
        sum[node] = sum[node * 2] + sum[node * 2 + 1]
    }

    fun rangeAdd(ql: Int, qr: Int, delta: Long) = rangeAdd(1, 0, n - 1, ql, qr, delta)

    private fun rangeAdd(node: Int, l: Int, r: Int, ql: Int, qr: Int, delta: Long) {
        if (qr < l || r < ql) return
        if (ql <= l && r <= qr) { apply(node, l, r, delta); return }   // fully covered
        push(node, l, r)                                                // before descending
        val mid = (l + r) / 2
        rangeAdd(node * 2, l, mid, ql, qr, delta)
        rangeAdd(node * 2 + 1, mid + 1, r, ql, qr, delta)
        sum[node] = sum[node * 2] + sum[node * 2 + 1]
    }

    fun rangeSum(ql: Int, qr: Int): Long = rangeSum(1, 0, n - 1, ql, qr)

    private fun rangeSum(node: Int, l: Int, r: Int, ql: Int, qr: Int): Long {
        if (qr < l || r < ql) return 0L
        if (ql <= l && r <= qr) return sum[node]
        push(node, l, r)
        val mid = (l + r) / 2
        return rangeSum(node * 2, l, mid, ql, qr) + rangeSum(node * 2 + 1, mid + 1, r, ql, qr)
    }

    private fun apply(node: Int, l: Int, r: Int, delta: Long) {
        sum[node] += delta * (r - l + 1)   // note: times the segment length
        lazy[node] += delta
    }

    private fun push(node: Int, l: Int, r: Int) {
        if (lazy[node] == 0L) return        // nothing pending
        val mid = (l + r) / 2
        apply(node * 2, l, mid, lazy[node])
        apply(node * 2 + 1, mid + 1, r, lazy[node])
        lazy[node] = 0L
    }
}
```

Every lazy bug I've seen is one of these four:

**Forgetting `* (r - l + 1)`.** An update of `+5` on a segment holding 10 elements adds 50 to the sum, not 5. Dropping the length factor is *the* classic lazy bug: small tests pass, larger ones fail.

**`push` before recursing, in both `rangeAdd` and `rangeSum`.** If `rangeSum` doesn't push, it reads `sum[node]` values that don't include the children's pending updates — the answers are too small by exactly the accumulated lazy values.

**`lazy[node] = 0L` at the end of `push`.** Forget it and every descent re-applies the same delta: values explode, and the bug looks like "sums are too big after a few queries".

**`lazy` is additive here, not assignable.** `lazy[node] += delta` composes two pending adds. An "assign value" lazy (set a range to `x`) needs `lazy[node] = x` plus a flag, because you can't distinguish "no pending" from "pending = 0".

---

<figure class="diagram">
  <img src="/images/cp/lazy-propagation.svg" alt="A node with a pending plus 5 pushing the update to its two children" loading="lazy" />
  <figcaption><strong>Fig 4</strong> — the update stops at a fully covered node; <code>lazy</code> is pushed to the children only when a query or update needs to descend.</figcaption>
</figure>

## Sparse table (static RMQ)

The array never changes and you need the minimum on thousands of ranges. A sparse table gives `O(n log n)` build and **`O(1)` per query** — faster than a segment tree, and shorter:

```kotlin
class SparseTable(private val a: IntArray) {
    private val n = a.size
    private val log = IntArray(n + 1).also { l -> for (i in 2..n) l[i] = l[i / 2] + 1 }
    private val table: Array<IntArray>

    init {
        val k = log[n] + 1
        table = Array(k) { IntArray(n) }
        for (i in 0 until n) table[0][i] = a[i]
        for (j in 1 until k) {
            val half = 1 shl (j - 1)
            for (i in 0..n - (1 shl j)) {
                table[j][i] = minOf(table[j - 1][i], table[j - 1][i + half])
            }
        }
    }

    fun query(l: Int, r: Int): Int {
        val j = log[r - l + 1]
        return minOf(table[j][l], table[j][r - (1 shl j) + 1])
    }
}
```

The query uses **two overlapping blocks of length `2^j ≤ len`** — one starting at `l`, one ending at `r`. They overlap, which is fine *because* `min` is idempotent: taking the same element twice changes nothing.

That property is the whole constraint:

| Operation | Sparse table? | Why |
|---|---|---|
| `min`, `max`, `gcd`, bitwise `and`/`or` | ✅ | idempotent — overlap is harmless |
| `sum`, `xor`, product | ❌ | not idempotent — overlap double-counts |
| Any point update | ❌ | the table would need rebuilding |

`log[i] = log[i / 2] + 1` precomputes floor-log for every length, which is what keeps the query `O(1)` instead of `O(log n)` from calling `Math.log` and rounding.

Typical uses: static range minimum/maximum, "best value in window" queries, and LCA via an Euler tour (Part 3 does it with binary lifting instead, which is easier to write).

---

## Monotonic stack and queue

Both are "keep only the candidates that could still win". A stack for *next/previous* element queries, a deque for *windows*.

### Next greater element

```kotlin
fun nextGreater(a: IntArray): IntArray {
    val result = IntArray(a.size) { -1 }
    val stack = IntArray(a.size)     // indices, not values — IntArray, no boxing
    var top = 0
    for (i in a.indices) {
        while (top > 0 && a[stack[top - 1]] < a[i]) {
            result[stack[--top]] = i     // this element is the answer for the popped ones
        }
        stack[top++] = i
    }
    return result
}
```

The invariant: the stack holds indices with **decreasing** values. When `a[i]` arrives, every smaller value on the stack has found its answer — pop them, record `i`, then push. Each index is pushed and popped once, so it's `O(n)` total.

Using an `IntArray` plus a manual `top` pointer instead of `ArrayDeque<Int>` is deliberate: it's the hottest inner loop in the problem and it avoids object allocation entirely. Reach for `ArrayDeque` when you need both ends; for a pure stack, an array wins.

Variants are all the same skeleton with a different comparison or iteration order:

| Problem | Change |
|---|---|
| Next greater or equal | `<=` instead of `<` |
| Next **smaller** | flip the comparison to `>` |
| **Previous** greater | iterate right-to-left |
| Circular array | iterate `2n` with `i % n`, stop at `n` answers |
| Stock span / daily temperatures | store indices, answer is `i - poppedIndex` |

### Largest rectangle in a histogram

The problem that makes monotonic stacks click: for each bar, the largest rectangle using it as the shortest bar extends to the nearest smaller bar on each side.

```kotlin
fun largestRectangle(heights: IntArray): Long {
    val stack = IntArray(heights.size + 1)
    var top = 0
    var best = 0L
    for (i in 0..heights.size) {                       // n is a sentinel of height 0
        val h = if (i == heights.size) 0 else heights[i]
        while (top > 0 && heights[stack[top - 1]] > h) {
            val height = heights[stack[--top]].toLong()
            val left = if (top == 0) 0 else stack[top - 1] + 1
            best = maxOf(best, height * (i - left))
        }
        stack[top++] = i
    }
    return best
}
```

Two details matter: the **synthetic `0` at index `n`** flushes the stack at the end (otherwise bars still on the stack never get a width), and the width is `i - left` where `left` is "one past the previous smaller bar". That off-by-one is where most WA submissions live.

`height.toLong()` before multiplying: 10⁵ bars of height 10⁵ gives 10¹⁰, which overflows `Int` and returns a plausible-looking negative number.

### Sliding window maximum

A deque where indices are in decreasing order of value:

```kotlin
fun slidingWindowMax(nums: IntArray, k: Int): IntArray {
    val deque = ArrayDeque<Int>()       // kotlin.collections.ArrayDeque, stores indices
    val result = IntArray(nums.size - k + 1)
    for (i in nums.indices) {
        while (deque.isNotEmpty() && deque.first() <= i - k) deque.removeFirst()      // expired
        while (deque.isNotEmpty() && nums[deque.last()] <= nums[i]) deque.removeLast() // dominated
        deque.addLast(i)
        if (i >= k - 1) result[i - k + 1] = nums[deque.first()]
    }
    return result
}
```

`O(n)` instead of the `O(n log k)` of a max-heap, with no lazy deletion. The two `while` loops are the whole algorithm: drop indices that left the window, drop indices dominated by the new element (they can never be the max again), then the front is the answer.

This is the same idea as Part 1's sliding windows, with a deque replacing the running sum — which is why "monotonic deque" is sometimes the difference between `O(n)` and `O(n log n)` for window min/max problems.

---

<figure class="diagram">
  <img src="/images/cp/monotonic-stack.svg" alt="Histogram bars 2,1,5,6,2,3 with the stack holding indices in decreasing height order" loading="lazy" />
  <figcaption><strong>Fig 5</strong> — the stack keeps only bars that can still become the answer: heights increase from bottom to top, so a shorter bar pops them all.</figcaption>
</figure>

## Which structure?

| You need | Constraint | Use |
|---|---|---|
| Connectivity, merging groups | online queries | **DSU** |
| Prefix/range sums | point updates | **Fenwick** |
| Prefix/range sums | range updates | **segment tree + lazy** |
| Range min/max | point updates | **segment tree** (or sparse table if static) |
| Range min/max | **no updates** | **sparse table** — `O(1)` queries |
| Next/previous greater or smaller | — | **monotonic stack** |
| Window min/max | — | **monotonic deque** |
| k-th smallest with dynamic counts | bounded values | **Fenwick + `lowerBound`** |

A rule that saves time: **if the array is static, try a sparse table before a segment tree.** The build is `O(n log n)` either way, but the query is a constant instead of a logarithm, and it's 20 lines with no `mid` arithmetic to get wrong.

## Complexity table

| Structure | Build | Update | Query | Memory |
|---|---|---|---|---|
| DSU (size + compression) | `O(n)` | `O(α(n))` | `O(α(n))` | `O(n)` |
| Fenwick | `O(n log n)` | `O(log n)` | `O(log n)` | `O(n)` |
| Segment tree | `O(n)` | `O(log n)` | `O(log n)` | `4n` |
| Segment tree + lazy | `O(n)` | `O(log n)` | `O(log n)` | `8n` |
| Sparse table | `O(n log n)` | — | `O(1)` | `n log n` |
| Monotonic stack | — | — | `O(n)` total | `O(n)` |
| Monotonic deque | — | — | `O(n)` total | `O(k)` |

---

## Visualise it

| Tool | What it shows | Link |
|---|---|---|
| VisuAlgo · Union-Find | union, path compression and the component count, animated | [visualgo.net/en/ufds](https://visualgo.net/en/ufds) |
| VisuAlgo · Segment Tree | build, point update and range query on your own array | [visualgo.net/en/segmenttree](https://visualgo.net/en/segmenttree) |
| USFCA · Hash tables | why a `lowbit` walk is cheaper than probing a map | [cs.usfca.edu/…/OpenHash.html](https://www.cs.usfca.edu/~galles/visualization/OpenHash.html) |
| Python Tutor | trace a recursive segment tree build frame by frame | [pythontutor.com](https://pythontutor.com/) |
| CP-Algorithms | reference for Fenwick, segment tree, sparse table, monotonic stacks | [cp-algorithms.com](https://cp-algorithms.com/) |

Not everything here has a public visualiser: **Fenwick `lowerBound`, sparse tables and monotonic stacks don't** — VisuAlgo has no Fenwick module, so Figs 2, 4 and 5 above are the explanation, with CP-Algorithms for the formal proof of the sparse-table `O(1)` query.

## Try it

1. **Drop union by size.** Remove the size swap in `union`, union `0→1→2→…→n` in that order, and time `find(n)`. That's the depth problem DSU exists to prevent.
2. **Forget the segment length.** Delete `* (r - l + 1)` in `apply`, then `rangeAdd(0, n-1, 5)` followed by `rangeSum(0, n-1)`. The sum should be `original + 5n`.
3. **Query a sum with a sparse table.** Try to answer `sum(2, 5)` with it and watch the overlap double-count. Then state which operations the structure actually supports.
4. **Narrow the histogram width.** Change `left = stack[top - 1] + 1` to `left = stack[top - 1]` and find a small input where the answer changes.

## The checklist I apply to every structure here

1. **Arrays, not lists.** `IntArray`/`LongArray` anywhere a loop touches it.
2. **`Long` for sums** and for anything that multiplies.
3. **DSU:** union by size, iterative `find` with compression, component counter maintained.
4. **Fenwick:** 1-based internally, `Long` tree, `lowerBound` only for non-negative values.
5. **Segment tree:** `4n` array, `[l, mid] / [mid+1, r]`, identity value for the disjoint case.
6. **Lazy:** `* (r - l + 1)` in `apply`, `push` before every descent, `lazy = 0` after pushing.
7. **Sparse table:** idempotent operations only, floor-log precomputed, no updates.
8. **Monotonic stack/queue:** store **indices**, not values — you'll need the positions.
9. **Sentinels:** a `0`/`-1` sentinel that flushes the stack beats a post-loop drain.
10. **Widen to `Long` before the multiply**, then compare.

Next: [Part 3 — Graphs](/blog/16-graphs), where DSU comes back for Kruskal and BFS/DFS get the same treatment.
