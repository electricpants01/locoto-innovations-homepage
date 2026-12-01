---
title: "Competitive Programming in Kotlin, Part 3: BFS, Dijkstra, MST, LCA and SCC"
description: "The graph toolkit: adjacency in Kotlin, BFS and iterative DFS, flood fill, Dijkstra with lazy deletion, Floyd-Warshall and its loop order, Kruskal with DSU, LCA via binary lifting, and Tarjan's SCC — all compile-checked and brute-force verified."
date: 2026-12-10
author: "Christian Torrico"
image: "https://images.unsplash.com/photo-1504384308090-c894fdcc538d?auto=format&fit=crop&w=800&q=80"
tags: ["Algorithms", "Kotlin", "Competitive Programming", "Graphs"]
---

Graphs are where the gap between "I know the algorithm" and "I got AC" is widest. The algorithm is five lines; the parts that break are the representation, the queue you chose, the recursion depth, and the `INF` constant.

This is Part 3 of the series. Every implementation is compiled and cross-checked against an independent reference: BFS against Floyd-Warshall, Dijkstra against Bellman-Ford, Kruskal against exhaustive spanning-tree enumeration, LCA against a naive parent walk, Tarjan against mutual reachability.

## What you'll learn

- How to represent a graph so it's fast in Kotlin (and what `Array(n) { mutableListOf() }` costs you)
- **BFS** with distances, multi-source, and on grids; **DFS** iterative, because recursion will not survive 10⁵ nodes
- **Flood fill** without a separate visited grid
- **Dijkstra** with lazy deletion — and why `visited` isn't needed
- **Floyd-Warshall**, its mandatory `k → i → j` loop order, and how to pick `INF`
- **Kruskal** on top of the DSU from Part 2
- **LCA** with binary lifting, and **Tarjan's SCC** with low-link values
- Which algorithm to reach for, from the constraints

---

## Representing a graph

The default, and the one I use unless it TLEs:

```kotlin
typealias Graph = Array<MutableList<Int>>
typealias WeightedGraph = Array<MutableList<Edge>>

data class Edge(val to: Int, val w: Int)

fun emptyGraph(n: Int): Graph = Array(n) { mutableListOf() }

// undirected: add both directions
fun addUndirected(adj: Graph, u: Int, v: Int) {
    adj[u].add(v)
    adj[v].add(u)
}
```

Three notes on that:

**`Array(n) { mutableListOf() }` allocates `n` lists.** For `n = 2×10⁵` that's fine and it's the most readable option. If a problem has huge `n` but few edges, or you're memory-limited, use a **CSR** layout instead (two `IntArray`s: offsets and targets) — faster and allocation-free, at the cost of building it after reading all edges.

**A shared list in every slot.** `val shared = mutableListOf<Int>(); val adj = Array(n) { shared }` creates *one* list referenced `n` times — a single `add` then appears in every node's adjacency, and your graph becomes nonsense. Construct inside the lambda (`Array(n) { mutableListOf() }`) so each index gets its own instance.

**1-indexed input.** Contest problems number nodes from 1. Keep the graph 0-indexed internally and subtract 1 when reading; mixing the two conventions halfway through a solution is a guaranteed WA.

---

## BFS

Distances in unweighted graphs, `O(V + E)`:

```kotlin
fun bfs(n: Int, adj: Graph, source: Int): IntArray {
    val dist = IntArray(n) { -1 }        // -1 doubles as "unvisited"
    val queue = ArrayDeque<Int>()
    dist[source] = 0
    queue.addLast(source)
    while (queue.isNotEmpty()) {
        val v = queue.removeFirst()
        for (to in adj[v]) {
            if (dist[to] == -1) {
                dist[to] = dist[v] + 1
                queue.addLast(to)
            }
        }
    }
    return dist
}
```

`dist = -1` as the visited marker instead of a separate `BooleanArray` is the version I write: one array, one check, and unreachable nodes are already `-1` at the end.

**Multi-source BFS** — "distance to the nearest source" (rotting oranges, nearest exit): push *all* sources with `dist = 0` before the loop. Nothing else changes, and it's still `O(V + E)` instead of running BFS per source.

**0-1 BFS** — edges weighted 0 or 1 only: replace the queue with a deque and push `0`-weight neighbours to the front, `1`-weight to the back. `O(V + E)`, and it beats Dijkstra's `log` factor.

For **grids**, the graph is implicit — no adjacency list, four (or eight) direction arrays:

```kotlin
private val DR = intArrayOf(-1, 1, 0, 0)
private val DC = intArrayOf(0, 0, -1, 1)
```

Indexing `grid[nr][nc]` with `nr in 0 until rows && nc in 0 until cols` as the bounds check is faster and less error-prone than building a padded border — though the padded-border trick (a ring of sentinel values around the grid) removes the bounds check entirely from the inner loop.

---

<figure class="diagram">
  <img src="/images/cp/graph-bfs.svg" alt="A graph coloured by BFS level with the queue order below" loading="lazy" />
  <figcaption><strong>Fig 1</strong> — BFS visits by level, so the first time a node enters the queue it already holds its final distance. <a href="https://www.cs.usfca.edu/~galles/visualization/BFS.html" target="_blank" rel="noopener noreferrer">Watch it animate</a></figcaption>
</figure>

## DFS, iteratively

Recursive DFS is four lines and it's what everyone writes first. It also dies with `StackOverflowError` somewhere around 10⁵ frames — which is most problems with `n` up to 10⁵. Write the explicit stack version:

```kotlin
fun countComponents(n: Int, adj: Graph): Int {
    val seen = BooleanArray(n)
    val stack = IntArray(n)          // IntArray as a stack: no boxing, no growth
    var components = 0
    for (s in 0 until n) {
        if (seen[s]) continue
        components++

        var top = 0
        stack[top++] = s
        seen[s] = true

        while (top > 0) {
            val v = stack[--top]
            for (to in adj[v]) {
                if (!seen[to]) {
                    seen[to] = true
                    stack[top++] = to
                }
            }
        }
    }
    return components
}
```

Two details that make it correct and fast:

**Mark visited when pushing, not when popping.** Push-time marking is what keeps the stack bounded by `V` — mark on pop instead, and a node can be pushed by several neighbours before it's ever popped, overflowing the `n`-sized stack.

**`IntArray` sized `n` as the stack.** With push-time marking every node enters at most once, so `n` slots always suffice. This is the biggest Kotlin win in graph code: `ArrayDeque<Int>` would box every index.

If you must keep recursion (Tarjan is painful to rewrite), raise the thread stack (`-Xss64m`) — but the portable answer is the explicit stack.

### Flood fill

Same algorithm on a grid:

```kotlin
fun countIslands(grid: Array<IntArray>): Int {
    val rows = grid.size
    val cols = if (rows == 0) 0 else grid[0].size
    val seen = Array(rows) { BooleanArray(cols) }
    var islands = 0
    val stackR = IntArray(rows * cols)
    val stackC = IntArray(rows * cols)

    for (r in 0 until rows) for (c in 0 until cols) {
        if (grid[r][c] != 1 || seen[r][c]) continue

        islands++
        var top = 0
        stackR[top] = r; stackC[top] = c; top++
        seen[r][c] = true

        while (top > 0) {
            top--
            val cr = stackR[top]
            val cc = stackC[top]
            for (d in 0 until 4) {
                val nr = cr + DR[d]
                val nc = cc + DC[d]
                if (nr in 0 until rows && nc in 0 until cols && !seen[nr][nc] && grid[nr][nc] == 1) {
                    seen[nr][nc] = true
                    stackR[top] = nr; stackC[top] = nc; top++
                }
            }
        }
    }
    return islands
}
```

Two parallel `IntArray` stacks for coordinates (`rows * cols` is an exact upper bound on cells) instead of a stack of `Pair<Int, Int>` — again, no boxing. And if the problem lets you mutate the grid, drop `seen` and write `grid[nr][nc] = 0` as you enqueue: half the memory, and the version that fits in 256 MB for a 10³×10³ grid.

---

## Dijkstra

Shortest paths from one source with non-negative weights, `O((V + E) log V)`:

```kotlin
fun dijkstra(n: Int, adj: WeightedGraph, source: Int): LongArray {
    val dist = LongArray(n) { Long.MAX_VALUE }
    dist[source] = 0L
    val pq = PriorityQueue<Pair<Long, Int>>(compareBy { it.first })
    pq.add(0L to source)

    while (pq.isNotEmpty()) {
        val (d, v) = pq.poll()
        if (d > dist[v]) continue          // stale entry: a better path already won

        for (e in adj[v]) {
            val nd = d + e.w
            if (nd < dist[e.to]) {
                dist[e.to] = nd
                pq.add(nd to e.to)
            }
        }
    }
    return dist
}
```

Line by line, what matters:

**`if (d > dist[v]) continue` is the whole trick.** `java.util.PriorityQueue` has no decrease-key, so instead of updating an entry you push a new one and skip the stale copy when it surfaces. That's "lazy deletion": the queue holds at most `E` entries, which is why the complexity above says `log V` but the queue cost is really `log E` — same asymptotics.

**No `visited` array needed.** A separate flag would be redundant: the `continue` line already discards anything that isn't the final distance.

**`Long` distances.** Weights of 10⁹ across 10⁵ edges overflow `Int`. `Long` costs nothing here.

**Negative weights are not supported** — not "less accurate", *wrong*. Dijkstra commits to a distance when it pops, and a negative edge can invalidate that commitment. Use Bellman-Ford (`O(VE)`) instead.

**`compareBy { it.first }` still allocates a `Pair` per push.** Fine for most problems. If you're fighting a tight limit with `n < 2²⁰`, push a single `Long` encoding `(distance shl 20) or node` — but write the readable version first.

On a **dense graph** (`E ≈ V²`), the `O(V²)` array-based Dijkstra beats the heap. Heap for sparse, array for dense, check the constraints.

---

<figure class="diagram">
  <img src="/images/cp/graph-dijkstra.svg" alt="Weighted graph with settled distances, a dashed edge improving node 3 from 8 to 3" loading="lazy" />
  <figcaption><strong>Fig 2</strong> — relaxing <code>1 → 3</code>: <code>dist[1] + 5 = 8</code> beats the direct <code>dist[2] + 8 = 9</code>, so <code>dist[3]</code> drops to 8 and a stale entry is left in the queue. <a href="https://www.cs.usfca.edu/~galles/visualization/Dijkstra.html" target="_blank" rel="noopener noreferrer">Watch it animate</a></figcaption>
</figure>

## Floyd-Warshall

All-pairs shortest paths, `O(V³)`, works with **negative edges** (but not negative cycles). `V ≤ 400` is the practical limit.

```kotlin
fun floyd(n: Int, edges: List<Triple<Int, Int, Int>>): Array<LongArray> {
    val INF = Long.MAX_VALUE / 4
    val dist = Array(n) { i -> LongArray(n) { j -> if (i == j) 0L else INF } }
    for ((u, v, w) in edges) dist[u][v] = minOf(dist[u][v], w.toLong())

    for (k in 0 until n) for (i in 0 until n) for (j in 0 until n) {
        if (dist[i][k] == INF || dist[k][j] == INF) continue
        val through = dist[i][k] + dist[k][j]
        if (through < dist[i][j]) dist[i][j] = through
    }
    return dist
}
```

**The loop order is not negotiable: `k` outermost.** `k` is the intermediate vertex. Put `i` or `j` outside and the algorithm computes something that isn't shortest paths — and on many test cases it *looks* correct, which is why this bug survives so long. Reason it through once: after iteration `k`, `dist[i][j]` is the shortest path using only intermediates `0..k`; swapping the loops breaks that invariant.

**`INF = Long.MAX_VALUE / 4`.** Two `INF`s added in the `through` line overflow to a negative number, which then wins as "shorter" and poisons the table. Dividing by 4 keeps `INF + INF + something` inside `Long`. The `continue` guard makes the overflow impossible anyway, and I keep both.

**`minOf` on the initial edges.** Multiple edges between the same pair are common; taking the last one instead of the smallest is a subtle WA on multigraphs.

**`i == j` starts at 0**, not `INF` — otherwise a cycle could look like a shorter path from a node to itself. For negative-cycle detection, check afterwards whether any `dist[i][i] < 0`.

For a single source, prefer Dijkstra (`O(E log V)` beats `O(V³)` by a lot). Floyd earns its place when you need distances between *all* pairs, or when a dense graph with `V ≤ 400` makes the constant factor irrelevant.

---

<figure class="diagram">
  <img src="/images/cp/floyd-order.svg" alt="A 5 by 5 distance matrix with row and column k highlighted as the intermediate vertex" loading="lazy" />
  <figcaption><strong>Fig 3</strong> — <code>k</code> is the vertex you are allowed to pass through, so it has to be the outer loop: after pass <code>k</code>, every <code>d[i][j]</code> is the best path using only intermediates <code>0..k</code>.</figcaption>
</figure>

## Kruskal (minimum spanning tree)

Sort the edges, add each one if it connects two different components. `O(E log E)`, and the only non-trivial part is the DSU — which is [Part 2's implementation](/blog/15-data-structures) verbatim.

```kotlin
fun kruskal(n: Int, edges: List<Triple<Int, Int, Long>>): Long {
    val sorted = edges.sortedBy { it.third }
    val dsu = DSU(n)
    var total = 0L
    var used = 0
    for ((u, v, w) in sorted) {
        if (dsu.union(u, v)) {
            total += w
            used++
            if (used == n - 1) break          // spanning tree complete
        }
    }
    return if (used == n - 1) total else -1L   // -1: graph is disconnected
}
```

The `used == n - 1` early break is not just an optimisation — it's how you express "MST is complete" without iterating the rest of the edges. And returning `-1` for a disconnected graph makes the "no spanning tree" case explicit instead of silently returning a partial sum.

Kruskal vs Prim:

| | Kruskal | Prim |
|---|---|---|
| Complexity | `O(E log E)` | `O(E log V)` heap, `O(V²)` array |
| Better for | sparse graphs | dense graphs |
| Needs | DSU + sorted edges | adjacency + priority queue |
| Extra credit | handles "minimum spanning forest" naturally | easier to run from a fixed node |

For **maximum** spanning tree, negate the weights (or sort descending and keep the same code). For "minimum spanning forest" (multiple components allowed), drop the `used == n - 1` check and just sum every accepted edge.

---

<figure class="diagram">
  <img src="/images/cp/mst-kruskal.svg" alt="Five nodes with sorted edges; accepted edges solid green, the cycle-closing edge dashed red" loading="lazy" />
  <figcaption><strong>Fig 4</strong> — edges in weight order, and the DSU decides in <code>O(α(n))</code> whether an edge joins two components or closes a cycle. <a href="https://www.cs.usfca.edu/~galles/visualization/Kruskal.html" target="_blank" rel="noopener noreferrer">Watch it animate</a></figcaption>
</figure>

## LCA with binary lifting

"Lowest common ancestor of `u` and `v`" in `O(log n)` per query, after `O(n log n)` preprocessing. The trick: precompute `up[k][v]` = the `2^k`-th ancestor of `v`, so any climb decomposes into powers of two.

```kotlin
class LcaBinaryLifting(
    private val n: Int,
    adj: Graph,
    root: Int,
) {
    private val log = Integer.numberOfTrailingZeros(Integer.highestOneBit(maxOf(1, n))) + 1
    private val up = Array(log) { IntArray(n) { -1 } }
    private val depth = IntArray(n)

    init {
        // iterative DFS: fill depth + direct parent
        val parent = IntArray(n) { -1 }
        val seen = BooleanArray(n)
        val stack = ArrayDeque<Int>()
        seen[root] = true
        stack.addLast(root)
        while (stack.isNotEmpty()) {
            val v = stack.removeLast()
            for (to in adj[v]) {
                if (!seen[to]) {
                    seen[to] = true
                    parent[to] = v
                    depth[to] = depth[v] + 1
                    stack.addLast(to)
                }
            }
        }

        for (v in 0 until n) up[0][v] = parent[v]
        for (k in 1 until log) for (v in 0 until n) {
            val mid = up[k - 1][v]
            up[k][v] = if (mid == -1) -1 else up[k - 1][mid]
        }
    }

    fun lca(a: Int, b: Int): Int {
        var x = a
        var y = b
        if (depth[x] < depth[y]) { val t = x; x = y; y = t }

        // 1. climb the deeper node to the same depth
        var diff = depth[x] - depth[y]
        for (k in 0 until log) if ((diff shr k) and 1 == 1) x = up[k][x]
        if (x == y) return x

        // 2. climb both together while their 2^k ancestors differ
        for (k in log - 1 downTo 0) {
            if (up[k][x] != up[k][y]) {
                x = up[k][x]
                y = up[k][y]
            }
        }
        return up[0][x]      // their parents are the LCA
    }
}
```

Four details that decide whether this works:

**`log = floor(log2 n) + 1` levels.** With `n = 10⁵` that's 17, and you need one more level than `log2(n)` because `depth` can reach `n - 1`. Undersize it and the climb silently stops short, returning a node that isn't the LCA.

**`-1` means "no ancestor".** The root's parent is `-1`, and `up[k][-1]` would throw — hence the `if (mid == -1) -1 else ...` guard, the reason the table build is two lines instead of one.

**Climb by bits of the depth difference.** `(diff shr k) and 1` walks the binary representation: `O(log n)` jumps instead of a `while (depth[x] > depth[y]) x = up[0][x]` loop that's `O(n)` on a path graph.

**Step 2 descends `k` from high to low.** Ascending order overshoots: you'd jump past the LCA into different subtrees and never come back.

This assumes a **single tree** (or a forest with a chosen root per component). For LCA on a general graph, use the Euler-tour + sparse-table formulation from Part 2.

---

<figure class="diagram">
  <img src="/images/cp/lca-lifting.svg" alt="A tree with depth labels and the 2 to the k ancestors of one node" loading="lazy" />
  <figcaption><strong>Fig 5</strong> — <code>up[k][v]</code> jumps <code>2^k</code> levels, so equalising depth and climbing to the LCA both take <code>O(log n)</code> instead of walking one parent at a time.</figcaption>
</figure>

## Tarjan's SCC

Strongly connected components in `O(V + E)`: one DFS, tracking `index` (discovery order) and `low` (the lowest index reachable from the subtree).

```kotlin
class Tarjan(private val n: Int, private val adj: Graph) {
    private val index = IntArray(n) { -1 }
    private val low = IntArray(n)
    private val onStack = BooleanArray(n)
    private val stack = ArrayDeque<Int>()
    private var counter = 0

    val component = IntArray(n) { -1 }
    var count = 0
        private set

    fun run() {
        for (v in 0 until n) if (index[v] == -1) dfs(v)
    }

    private fun dfs(v: Int) {
        index[v] = counter
        low[v] = counter
        counter++
        stack.addLast(v)
        onStack[v] = true

        for (to in adj[v]) {
            if (index[to] == -1) {
                dfs(to)
                low[v] = minOf(low[v], low[to])       // subtree reached something lower
            } else if (onStack[to]) {
                low[v] = minOf(low[v], index[to])     // back edge inside the current SCC
            }
        }

        if (low[v] == index[v]) {                     // v is the root of an SCC
            while (true) {
                val w = stack.removeLast()
                onStack[w] = false
                component[w] = count
                if (w == v) break
            }
            count++
        }
    }
}
```

Three parts to understand rather than memorise:

**`low[v] == index[v]` means "nothing in my subtree can reach above me"** — so `v` is the root of an SCC, and everything pushed after it on the stack belongs to that component. Pop until `v`.

**The `else if (onStack[to])` guard.** If `to` was already visited but is *not* on the stack, it belongs to a completed SCC — a different component — and its `index` must not influence `low[v]`. Dropping the `onStack` check is the classic Tarjan bug: it merges unrelated components, and it passes plenty of hand-made tests.

**Recursion.** This DFS goes `V` deep on a path graph, so `n = 2×10⁵` needs `-Xss64m` or a manual stack. It's the one algorithm in this post where I accept recursion and configure the stack instead.

Kosaraju is the alternative when you want something writable from memory under pressure: DFS to get finish order, **reverse** all edges, DFS again in reverse finish order — each tree is an SCC. Two passes, `O(V + E)`, no low-link bookkeeping.

What SCC buys you is the **condensation graph**: collapse each component into a node and the result is a DAG. That turns "longest path in a general graph" or "which nodes are reachable from everything" into a DAG problem where DP works — which is exactly where Part 4 picks up.

---

## Which algorithm?

| Question | Algorithm | Complexity |
|---|---|---|
| Shortest path, unweighted | **BFS** | `O(V + E)` |
| Shortest path, weights 0/1 | **0-1 BFS** (deque) | `O(V + E)` |
| Shortest path, non-negative weights | **Dijkstra** | `O((V+E) log V)` |
| Shortest path, negative edges | **Bellman-Ford** | `O(VE)` |
| All pairs | **Floyd-Warshall** | `O(V³)` |
| Connected components | **BFS/DFS** or DSU | `O(V + E)` |
| Minimum spanning tree | **Kruskal** / Prim | `O(E log E)` / `O(E log V)` |
| Ancestors on a tree | **binary lifting** | `O(log n)` per query |
| Strongly connected components | **Tarjan** / Kosaraju | `O(V + E)` |
| Topological order | **DFS finish order** / Kahn's BFS | `O(V + E)` |

## Complexity table

| Algorithm | Time | Memory | Recursion risk |
|---|---|---|---|
| BFS / DFS | `O(V + E)` | `O(V)` | recursive DFS: yes |
| Flood fill | `O(rows · cols)` | `O(rows · cols)` | yes, if recursive |
| Dijkstra | `O((V + E) log V)` | `O(V + E)` | no |
| Floyd-Warshall | `O(V³)` | `O(V²)` | no |
| Kruskal | `O(E log E)` | `O(V + E)` | no |
| LCA (lifting) | `O(n log n)` build, `O(log n)` query | `O(n log n)` | no (iterative) |
| Tarjan SCC | `O(V + E)` | `O(V)` | **yes** |

---

## Visualise it

| Tool | What it shows | Link |
|---|---|---|
| VisuAlgo · Graph Structures | BFS, DFS, Dijkstra, Prim and Kruskal on a graph you draw | [visualgo.net/en/graphds](https://visualgo.net/en/graphds) |
| USFCA · BFS | level-by-level traversal with the queue visible | [cs.usfca.edu/…/BFS.html](https://www.cs.usfca.edu/~galles/visualization/BFS.html) |
| USFCA · DFS | the recursion order, and why an explicit stack gives the same result | [cs.usfca.edu/…/DFS.html](https://www.cs.usfca.edu/~galles/visualization/DFS.html) |
| USFCA · Dijkstra | relaxation order and the final distances | [cs.usfca.edu/…/Dijkstra.html](https://www.cs.usfca.edu/~galles/visualization/Dijkstra.html) |
| USFCA · Kruskal | edges accepted or rejected as they are sorted | [cs.usfca.edu/…/Kruskal.html](https://www.cs.usfca.edu/~galles/visualization/Kruskal.html) |
| CP-Algorithms | reference for Floyd-Warshall, LCA variants, Tarjan/Kosaraju | [cp-algorithms.com](https://cp-algorithms.com/) |

The gap here is **Tarjan's SCC**: VisuAlgo and USFCA animate the traversal but not the low-link values. If you want to see the stack unwind, trace it by hand on a five-node graph — the stack contents after each `dfs` call are the whole trick — or step through it in Python Tutor, which walks the recursion frame by frame.

## Try it

1. **Swap Floyd's loops.** Move `k` to the innermost loop, run it on a 4-node graph whose shortest path is two hops, and find the pair where the answer changes.
2. **Mark DFS on pop.** Move `seen[to] = true` in `countComponents` to just after `stack[--top]` and watch the stack overflow on a dense graph.
3. **Give Dijkstra a negative edge.** Add an edge of weight `-5` and compare against Bellman-Ford — this is the failure the non-negative precondition exists to prevent.
4. **Undersize `log`.** Change `log` in the LCA class to `3` and query two nodes 10 levels apart, then fix it and confirm the naive parent walk agrees.

## The checklist I apply to every graph problem

1. **0-indexed internally**, subtract 1 at input, never mix conventions.
2. **`Array(n) { mutableListOf() }`** — a fresh list per node, both directions for undirected edges.
3. **DFS is iterative** with an `IntArray` stack; mark visited **on push**.
4. **BFS uses `ArrayDeque`**, and `dist = -1` doubles as visited.
5. **Dijkstra distances are `Long`**, stale entries skipped with `d > dist[v]`, no `visited` array.
6. **Floyd: `k` outermost**, `INF = MAX_VALUE / 4`, `dist[i][i] = 0`, `minOf` for duplicate edges.
7. **Kruskal: sort edges, break at `used == n - 1`, return `-1` when disconnected.**
8. **LCA: `floor(log2 n) + 1` levels**, `-1` guard on the root, descend `k` downwards.
9. **Tarjan: `onStack` check on the back edge**, pop until the root node.
10. **`-Xss` for anything recursive on 10⁵ nodes**, or rewrite it iteratively.

Next: [Part 4 — Dynamic Programming](/blog/17-dynamic-programming), where state design matters more than the code.

