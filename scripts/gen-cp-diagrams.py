#!/usr/bin/env python3
"""Generates the SVG diagrams used by the Competitive Programming in Kotlin series.

Run:   python3 scripts/gen-cp-diagrams.py
Out:   public/images/cp/*.svg   (committed - the site serves them as static assets)

One palette for every figure so the series looks like one thing, and so a
diagram that changes in a post changes in the same visual language everywhere.
"""
import os
import xml.etree.ElementTree as ET

OUT_DIR = os.path.join(os.path.dirname(__file__), "..", "public", "images", "cp")

C = {
    "text": "#e6edf3",
    "muted": "#8b949e",
    "line": "#30363d",
    "panel": "#161b22",
    "accent": "#22d3ee",
    "amber": "#f59e0b",
    "green": "#34d399",
    "red": "#f87171",
    "violet": "#a78bfa",
    "dim": "#4b5563",
}

MONO = "ui-monospace, SFMono-Regular, Menlo, Consolas, monospace"

DEFS = (
    '<defs>'
    '<marker id="a" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" '
    'orient="auto-start-reverse"><path d="M0,0 L10,5 L0,10 z" fill="%s"/></marker>'
    '<marker id="ag" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" '
    'orient="auto-start-reverse"><path d="M0,0 L10,5 L0,10 z" fill="%s"/></marker>'
    '<marker id="ar" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" '
    'orient="auto-start-reverse"><path d="M0,0 L10,5 L0,10 z" fill="%s"/></marker>'
    '</defs>' % (C["muted"], C["green"], C["red"])
)


def esc(s):
    return str(s).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def svg(w, h, body, title, desc=""):
    return (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 %d %d" width="%d" height="%d" '
        'role="img" font-family="%s">\n<title>%s</title>\n<desc>%s</desc>\n%s\n%s\n</svg>\n'
        % (w, h, w, h, MONO, esc(title), esc(desc), DEFS, body)
    )


def rect(x, y, w, h, fill=None, stroke=None, rx=6, dash=None, sw=1.5):
    a = ['<rect x="%s" y="%s" width="%s" height="%s" rx="%s"' % (x, y, w, h, rx)]
    a.append(' fill="%s"' % (fill if fill else "none"))
    if stroke:
        a.append(' stroke="%s" stroke-width="%s"' % (stroke, sw))
    if dash:
        a.append(' stroke-dasharray="%s"' % dash)
    a.append("/>")
    return "".join(a)


def txt(x, y, s, size=13, fill=None, anchor="middle", weight="normal"):
    return (
        '<text x="%s" y="%s" font-size="%s" fill="%s" text-anchor="%s" font-weight="%s">%s</text>'
        % (x, y, size, fill or C["text"], anchor, weight, esc(s))
    )


def line(x1, y1, x2, y2, color=None, marker=None, dash=None, sw=1.5):
    a = ['<line x1="%s" y1="%s" x2="%s" y2="%s" stroke="%s" stroke-width="%s"'
         % (x1, y1, x2, y2, color or C["line"], sw)]
    if marker:
        a.append(' marker-end="url(#%s)"' % marker)
    if dash:
        a.append(' stroke-dasharray="%s"' % dash)
    a.append("/>")
    return "".join(a)


def path(d, color=None, fill="none", marker=None, dash=None, sw=1.8):
    a = ['<path d="%s" fill="%s" stroke="%s" stroke-width="%s"' % (d, fill, color or C["line"], sw)]
    if marker:
        a.append(' marker-end="url(#%s)"' % marker)
    if dash:
        a.append(' stroke-dasharray="%s"' % dash)
    a.append("/>")
    return "".join(a)


def cell(x, y, w, h, label, fill=None, stroke=None, color=None, size=15):
    out = rect(x, y, w, h, fill=fill or C["panel"], stroke=stroke or C["line"])
    return out + txt(x + w / 2, y + h / 2 + 5, label, size=size, fill=color or C["text"])


def row(values, x, y, w=46, h=40, fill=None, stroke=None, color=None, start=0, indexes=True):
    out = ""
    for i, v in enumerate(values):
        out += cell(x + i * w, y, w, h, v, fill=fill, stroke=stroke, color=color)
        if indexes:
            out += txt(x + i * w + w / 2, y + h + 16, start + i, size=10, fill=C["muted"])
    return out


def badge(x, y, label, color):
    return rect(x, y, 10, 10, fill=color, stroke=color, rx=3) + \
        txt(x + 16, y + 9, label, size=11, fill=C["muted"], anchor="start")


FIGURES = {}


def figure(name, title, desc, w, h):
    def deco(fn):
        FIGURES[name] = (title, desc, w, h, fn)
        return fn
    return deco


# ---------------------------------------------------------------- post 14
@figure("binary-search-bounds", "lowerBound narrowing the search window",
        "Array 1,3,3,5,9 with lo, mid and hi in the first step, then the reduced window in the second.",
        720, 250)
def _binary_search():
    b = ""
    vals = [1, 3, 3, 5, 9]
    x0, y0, w, h = 90, 60, 54, 44

    b += txt(24, 44, "step 1", size=11, fill=C["muted"], anchor="start")
    b += row(vals, x0, y0, w, h)
    b += rect(x0, y0, w * 5, h, stroke=C["accent"], dash="4 3", rx=8)
    for label, idx, color in (("lo", 0, C["accent"]), ("mid", 2, C["amber"]), ("hi", 5, C["violet"])):
        cx = x0 + idx * w
        b += line(cx, y0 - 6, cx, y0 - 24, color=color, sw=2)
        b += txt(cx, y0 - 30, label, size=11, fill=color)
    b += txt(x0 + 5 * w + 16, y0 + 26, "a[2] = 3 is not < 3  →  hi = mid",
             size=12, fill=C["muted"], anchor="start")

    y1 = 158
    b += txt(24, y1 - 12, "step 2", size=11, fill=C["muted"], anchor="start")
    b += row(vals, x0, y1, w, h)
    b += rect(x0 + w, y1, w * 4, h, stroke=C["green"], dash="4 3", rx=8)
    for label, idx, color in (("lo = 1", 1, C["green"]), ("mid = 3", 3, C["amber"]), ("hi = 5", 5, C["violet"])):
        b += txt(x0 + idx * w + w / 2, y1 + h + 40, label, size=11, fill=color)
    b += txt(x0 + 5 * w + 16, y1 + 26, "answer: first index with a[i] ≥ 3", size=12,
             fill=C["muted"], anchor="start")
    return b


@figure("sliding-window", "Fixed and variable sliding windows",
        "Top: a fixed-size window sliding by one. Bottom: a variable window with left and right pointers.",
        720, 265)
def _sliding_window():
    b = ""
    vals = [2, 1, 5, 6, 2, 8, 3]
    x0, w, h = 80, 50, 40

    b += txt(24, 42, "fixed  (k = 3)", size=11, fill=C["muted"], anchor="start")
    b += row(vals, x0, 54, w, h)
    b += rect(x0, 54, w * 3, h, stroke=C["muted"], dash="4 3", rx=8)
    b += rect(x0 + w, 54, w * 3, h, stroke=C["accent"], dash="4 3", rx=8, sw=2)
    b += txt(x0 + 2.5 * w, 118, "slide →  add 6, drop 2   (O(1) per step)", size=11, fill=C["accent"])

    y1 = 168
    b += txt(24, y1 - 12, "variable  (sum ≥ 8)", size=11, fill=C["muted"], anchor="start")
    b += row(vals, x0, y1, w, h)
    b += rect(x0 + 2 * w, y1, w * 2, h, fill="#22d3ee14", stroke=C["accent"], rx=8)
    b += txt(x0 + 3 * w, y1 + h / 2 + 5, "11", size=13, fill=C["accent"])
    b += line(x0 + 2 * w, y1 - 6, x0 + 2 * w, y1 - 24, color=C["green"], sw=2)
    b += txt(x0 + 2 * w, y1 - 30, "left", size=11, fill=C["green"])
    b += line(x0 + 4 * w, y1 - 6, x0 + 4 * w, y1 - 24, color=C["amber"], sw=2)
    b += txt(x0 + 4 * w, y1 - 30, "right", size=11, fill=C["amber"])
    b += txt(x0 + 5 * w + 20, y1 + 26, "both pointers only move forward → O(n)", size=11,
             fill=C["muted"], anchor="start")
    return b


@figure("pow-bits", "Binary exponentiation: one squaring per bit",
        "Exponent 13 in binary, the squaring chain b, b2, b4, b8, and the bits that are multiplied into the result.",
        720, 245)
def _pow_bits():
    b = ""
    bits = ["1", "1", "0", "1"]
    places = ["8", "4", "2", "1"]
    x0, w, h = 130, 56, 44

    b += txt(24, 46, "13 = 1101₂", size=13, fill=C["text"], anchor="start")
    b += row(bits, x0, 62, w, h, indexes=False)
    for i, p in enumerate(places):
        b += txt(x0 + i * w + w / 2, 62 + h + 16, "2^" + p, size=11, fill=C["muted"])
        if bits[i] == "1":
            b += rect(x0 + i * w, 62, w, h, stroke=C["green"], rx=8, sw=2)

    y1 = 150
    chain = [("b", "start"), ("b²", "b·b"), ("b⁴", "b²·b²"), ("b⁸", "b⁴·b⁴")]
    for i, (label, how) in enumerate(chain):
        cx = x0 + i * 118
        b += cell(cx, y1, 96, 40, label, stroke=C["line"])
        b += txt(cx + 48, y1 + 58, how, size=10, fill=C["muted"])
        if i < 3:
            b += line(cx + 96, y1 + 20, cx + 116, y1 + 20, color=C["muted"], marker="a")
    b += txt(24, y1 + 92, "result = b⁸ · b⁴ · b = b¹³   —   O(log exp) multiplications",
             size=12, fill=C["accent"], anchor="start")
    return b


@figure("sieve-grid", "Sieve of Eratosthenes up to 50",
        "Numbers 1 to 50 in a grid; composites struck out, primes highlighted.",
        720, 320)
def _sieve():
    b = ""
    primes = {2, 3, 5, 7, 11, 13, 17, 19, 23, 29, 31, 37, 41, 43, 47}
    x0, y0, w, h = 90, 52, 54, 44
    for n in range(1, 51):
        i = n - 1
        cx = x0 + (i % 10) * w
        cy = y0 + (i // 10) * h
        if n == 1:
            b += cell(cx, cy, w, h, n, stroke=C["line"], color=C["muted"])
        elif n in primes:
            b += cell(cx, cy, w, h, n, fill="#22d3ee14", stroke=C["accent"], color=C["accent"])
        else:
            b += cell(cx, cy, w, h, n, stroke=C["line"], color=C["dim"])
            b += line(cx + 10, cy + h / 2, cx + w - 10, cy + h / 2, color=C["dim"], sw=1.2)
    b += badge(90, 288, "prime", C["accent"])
    b += badge(200, 288, "composite, struck by 2, 3 or 5", C["dim"])
    b += txt(470, 296, "inner loop starts at i·i", size=11, fill=C["muted"], anchor="start")
    return b


# ---------------------------------------------------------------- post 15
@figure("dsu-union", "DSU: union by size and path compression",
        "Two trees merged by attaching the smaller root under the larger, then a path compressed to point at the root.",
        720, 275)
def _dsu():
    b = ""
    b += txt(24, 40, "before: union(3, 5)", size=11, fill=C["muted"], anchor="start")
    b += cell(120, 60, 46, 40, "0")
    b += cell(120, 130, 46, 40, "1")
    b += line(143, 100, 143, 128, color=C["muted"], marker="a")
    b += cell(250, 60, 46, 40, "6")
    b += cell(330, 130, 46, 40, "4")
    b += line(272, 100, 322, 128, color=C["muted"], marker="a")

    b += path("M 350 172 L 210 172", color=C["accent"], marker="a", dash="5 4")
    b += txt(280, 192, "attach smaller root (size 1) under larger (size 2)", size=11, fill=C["accent"])

    b += txt(430, 40, "after: 6 is the root of {4, 6, 0, 1}", size=11, fill=C["muted"], anchor="start")
    b += cell(470, 60, 46, 40, "6", fill="#22d3ee14", stroke=C["accent"], color=C["accent"])
    b += cell(430, 130, 46, 40, "4")
    b += cell(520, 130, 46, 40, "0")
    b += line(493, 100, 452, 128, color=C["green"], marker="ag")
    b += line(493, 100, 542, 128, color=C["green"], marker="ag")
    b += txt(497, 192, "path compressed", size=11, fill=C["green"])

    b += txt(24, 246, "find(x): walk to the root, then rewire every node on the path — amortised O(α(n)) ≈ O(1)",
             size=11, fill=C["muted"], anchor="start")
    return b


@figure("fenwick-tree", "Fenwick tree over 8 elements",
        "The eight Fenwick nodes with the ranges each one covers, and the lowbit jumps used by update and query.",
        720, 265)
def _fenwick():
    b = ""
    ranges = {1: "1", 2: "1-2", 3: "3", 4: "1-4", 5: "5", 6: "5-6", 7: "7", 8: "1-8"}
    x0, w, h = 90, 68, 44
    for i in range(1, 9):
        cx = x0 + (i - 1) * w
        b += cell(cx, 150, w, h, str(i), stroke=C["line"])
        b += cell(cx, 60, w, h, "t" + str(i), fill="#22d3ee14", stroke=C["accent"], color=C["accent"])
        b += txt(cx + w / 2, 60 + h + 14, ranges[i], size=9, fill=C["muted"])
    for a, c in ((1, 2), (2, 4), (4, 8)):
        x1 = x0 + (a - 1) * w + w / 2
        x2 = x0 + (c - 1) * w + w / 2
        b += path("M %.0f 128 C %.0f 140, %.0f 140, %.0f 128" % (x1, x1, x2, x2),
                  color=C["green"], marker="ag")
    b += txt(24, 40, "update(1):  i += i and -i  →  1 → 2 → 4 → 8", size=11, fill=C["green"], anchor="start")
    b += txt(24, 242, "prefix(7):  i -= i and -i  →  7 → 6 → 4 → 0   (t7 + t6 + t4)", size=11,
             fill=C["muted"], anchor="start")
    return b


@figure("segment-tree", "Segment tree over an 8-element array",
        "Leaves hold the array values, internal nodes hold the sum of their range.",
        720, 305)
def _segment_tree():
    b = ""
    leaves = [3, 1, 4, 1, 5, 9, 2, 6]
    x0, w, h = 70, 72, 40
    levels = [leaves]
    while len(levels[-1]) > 1:
        cur = levels[-1]
        levels.append([cur[i] + cur[i + 1] for i in range(0, len(cur), 2)])
    ys = [230, 175, 120, 65]
    for depth, values in enumerate(levels):
        y = ys[depth]
        span = w * (2 ** depth)
        for i, v in enumerate(values):
            cx = x0 + i * span + (span - w) / 2
            is_root = depth == len(levels) - 1
            b += cell(cx, y, w, h, str(v),
                      fill="#22d3ee14" if is_root else C["panel"],
                      stroke=C["line"], color=C["accent"] if is_root else C["text"])
            lo = i * (2 ** (len(levels) - 1 - depth))
            hi = lo + (2 ** (len(levels) - 1 - depth)) - 1
            b += txt(cx + w / 2, y - 8, "[%d,%d]" % (lo, hi), size=9, fill=C["muted"])
            if depth > 0:
                pspan = w * (2 ** (depth - 1))
                px = x0 + (i // 2) * pspan + (pspan - w) / 2 + w / 2
                b += line(px, ys[depth - 1] + h, cx + w / 2, y - 18, color=C["line"])
    b += txt(24, 298, "query(2,5) only visits the nodes covering [2,5] — O(log n)", size=11,
             fill=C["muted"], anchor="start")
    return b


@figure("lazy-propagation", "Lazy propagation: a pending update pushed down",
        "A node flagged with a pending +5 hands the value to its children only when a query descends.",
        720, 258)
def _lazy():
    b = ""
    b += cell(300, 60, 120, 44, "sum = 26")
    b += rect(408, 84, 52, 24, fill="#f59e0b22", stroke=C["amber"], rx=6)
    b += txt(434, 100, "+5", size=12, fill=C["amber"])
    b += txt(292, 52, "pending", size=10, fill=C["amber"], anchor="end")

    b += cell(190, 160, 100, 44, "sum = 9")
    b += cell(430, 160, 100, 44, "sum = 17")
    b += line(330, 104, 250, 158, color=C["muted"], marker="a")
    b += line(392, 104, 470, 158, color=C["muted"], marker="a")

    b += cell(120, 100, 62, 32, "+10", fill="#34d39922", stroke=C["green"], color=C["green"], size=11)
    b += cell(598, 100, 62, 32, "+15", fill="#34d39922", stroke=C["green"], color=C["green"], size=11)
    b += path("M 300 130 C 220 142, 160 140, 152 134", color=C["green"], marker="ag", dash="4 3")
    b += path("M 400 130 C 500 142, 560 140, 590 134", color=C["green"], marker="ag", dash="4 3")
    b += txt(360, 232, "push: apply(+5) to both children, then lazy = 0", size=12, fill=C["green"])
    b += txt(24, 250, "apply(): sum[node] += delta * (r - l + 1)", size=11, fill=C["muted"], anchor="start")
    return b


@figure("monotonic-stack", "Monotonic stack on a histogram",
        "Bars 2,1,5,6,2,3 with the indices kept on the stack in decreasing order of height.",
        720, 300)
def _mono():
    b = ""
    heights = [2, 1, 5, 6, 2, 3]
    base = 190
    x0, w = 100, 70
    for i, hh in enumerate(heights):
        x = x0 + i * w
        h = hh * 16
        b += rect(x, base - h, w - 10, h, fill="#22d3ee14", stroke=C["accent"], rx=4)
        b += txt(x + (w - 10) / 2, base + 18, str(hh), size=12, fill=C["text"])
        b += txt(x + (w - 10) / 2, base + 34, "i=" + str(i), size=10, fill=C["muted"])

    sx, sy = 130, 236
    b += txt(sx - 20, sy + 22, "stack", size=11, fill=C["muted"], anchor="end")
    for j, idx in enumerate([1, 4]):
        b += cell(sx + j * 56, sy, 50, 34, "i=" + str(idx), stroke=C["line"], size=11)
    b += txt(sx + 200, sy + 22, "← heights 1, 2 stay increasing; a smaller bar pops them",
             size=11, fill=C["muted"], anchor="start")
    b += txt(24, 292, "each index is pushed and popped at most once → O(n) total", size=11,
             fill=C["accent"], anchor="start")
    return b


# ---------------------------------------------------------------- post 16
def _node(x, y, label, color=None, fill="#22d3ee14", r=20):
    color = color or C["accent"]
    return ('<circle cx="%s" cy="%s" r="%s" fill="%s" stroke="%s" stroke-width="1.8"/>'
            % (x, y, r, fill, color)) + txt(x, y + 5, label, size=13, fill=C["text"])


@figure("graph-bfs", "BFS: levels and the queue",
        "A small graph explored from node 0, coloured by BFS level, with the queue contents.",
        720, 300)
def _bfs():
    b = ""
    edges = [(0, 1), (0, 2), (1, 3), (2, 3), (3, 4), (4, 5)]
    pos = {0: (120, 80), 1: (300, 60), 2: (300, 160), 3: (470, 110), 4: (610, 70), 5: (610, 180)}
    for u, v in edges:
        b += line(pos[u][0], pos[u][1], pos[v][0], pos[v][1], color=C["line"], sw=2)

    level = {0: 0, 1: 1, 2: 1, 3: 2, 4: 3, 5: 4}
    colors = [C["accent"], C["green"], C["amber"], C["violet"], C["red"]]
    for n, (x, y) in pos.items():
        b += _node(x, y, str(n), color=colors[min(level[n], 4)], r=22)

    y = 236
    b += txt(44, y + 4, "queue", size=11, fill=C["muted"], anchor="end")
    for i, item in enumerate(["0", "1", "2", "3", "4", "5"]):
        b += cell(60 + i * 52, y - 16, 46, 32, item, stroke=colors[min(i, 4)], size=12)
    b += txt(60 + 6 * 52 + 10, y + 4, "→ distances 0,1,1,2,3,4", size=11, fill=C["muted"], anchor="start")
    b += txt(24, 290, "every edge is examined once → O(V + E)", size=11, fill=C["accent"], anchor="start")
    return b


@figure("graph-dijkstra", "Dijkstra: relaxing an edge",
        "A weighted graph with settled distances; the dashed edge improves node 3.",
        720, 300)
def _dijkstra():
    b = ""
    pos = {0: (110, 150), 1: (280, 70), 2: (280, 230), 3: (470, 150), 4: (630, 150)}
    edges = [(0, 1, 4), (0, 2, 1), (2, 1, 2), (1, 3, 5), (2, 3, 8), (3, 4, 3)]

    for u, v, w in edges:
        dashed = (u, v) == (1, 3)
        b += line(pos[u][0], pos[u][1], pos[v][0], pos[v][1],
                  color=C["red"] if dashed else C["line"], dash="5 4" if dashed else None, sw=2)
        mx = (pos[u][0] + pos[v][0]) / 2
        my = (pos[u][1] + pos[v][1]) / 2
        b += rect(mx - 13, my - 12, 26, 20, fill=C["panel"], stroke=C["line"], rx=4)
        b += txt(mx, my + 3, str(w), size=11, fill=C["amber"])

    dist = {0: "0", 1: "3", 2: "1", 3: "9 → 8", 4: "11"}
    for n, (x, y) in pos.items():
        b += _node(x, y, str(n), color=C["accent"], r=21)
        b += txt(x, y - 34, dist[n], size=11, fill=C["red"] if "→" in dist[n] else C["green"])

    b += txt(24, 285, "dist[1] + 5 = 8 beats dist[2] + 8 = 9  →  dist[3] = 8, push a new entry (lazy deletion)",
             size=11, fill=C["muted"], anchor="start")
    return b


@figure("floyd-order", "Floyd-Warshall: k must be the outer loop",
        "A distance matrix with row and column k highlighted as the intermediate vertex.",
        720, 285)
def _floyd():
    b = ""
    x0, y0, w = 220, 70, 46
    k = 2
    b += txt(x0 + 2.5 * w, 52, "dist[i][j] via k = 2", size=11, fill=C["muted"])
    for i in range(5):
        for j in range(5):
            fill, stroke = C["panel"], C["line"]
            if i == k or j == k:
                fill, stroke = "#f59e0b18", C["amber"]
            b += rect(x0 + j * w, y0 + i * w, w, w, fill=fill, stroke=stroke, rx=4)
            b += txt(x0 + j * w + w / 2, y0 + i * w + w / 2 + 4, "·", size=13, fill=C["muted"])
        b += txt(x0 - 14, y0 + i * w + w / 2 + 4, "i=%d" % i, size=10, fill=C["muted"], anchor="end")
    for j in range(5):
        b += txt(x0 + j * w + w / 2, y0 - 10, "j=%d" % j, size=10, fill=C["muted"])

    tx = x0 + 5 * w + 40
    b += txt(tx, y0 + 60, "for (k) for (i) for (j)", size=13, fill=C["green"], anchor="start")
    b += txt(tx, y0 + 86, "  if (d[i][k] + d[k][j] < d[i][j])", size=11, fill=C["muted"], anchor="start")
    b += txt(tx, y0 + 104, "      d[i][j] = d[i][k] + d[k][j]", size=11, fill=C["muted"], anchor="start")
    b += txt(24, 272, "swap k with i or j and the table stops meaning shortest paths — silently",
             size=11, fill=C["red"], anchor="start")
    return b


@figure("mst-kruskal", "Kruskal: sorted edges, keep the ones that add no cycle",
        "Edges sorted by weight; accepted edges are solid green, the rejected cycle-closing edge is dashed red.",
        720, 300)
def _kruskal():
    b = ""
    pos = {0: (90, 90), 1: (250, 60), 2: (250, 190), 3: (430, 120), 4: (590, 120)}
    order = [(0, 2, 1, True), (1, 2, 2, True), (3, 4, 3, True), (0, 1, 4, False), (2, 3, 5, True)]
    for u, v, w, ok in order:
        b += line(pos[u][0], pos[u][1], pos[v][0], pos[v][1],
                  color=C["green"] if ok else C["red"],
                  dash=None if ok else "5 4", sw=2.5 if ok else 1.6)
        mx = (pos[u][0] + pos[v][0]) / 2
        my = (pos[u][1] + pos[v][1]) / 2
        b += rect(mx - 12, my - 11, 24, 19, fill=C["panel"], stroke=C["line"], rx=4)
        b += txt(mx, my + 4, str(w), size=11, fill=C["amber"])
    for n, (x, y) in pos.items():
        b += _node(x, y, str(n), r=20)

    y = 240
    b += txt(24, y, "sorted", size=11, fill=C["muted"], anchor="start")
    for i, (u, v, w, ok) in enumerate(order):
        b += cell(36 + i * 130, y + 10, 118, 30, "%d-%d (%d)" % (u, v, w),
                  stroke=C["green"] if ok else C["red"], size=11,
                  color=C["green"] if ok else C["red"])
    b += txt(24, 292, "0-1 rejected (closes a cycle)  →  MST weight 1 + 2 + 3 + 5 = 11",
             size=11, fill=C["muted"], anchor="start")
    return b


@figure("lca-lifting", "LCA with binary lifting",
        "A tree with depth labels, and the 2^k ancestors precomputed for one node.",
        720, 300)
def _lca():
    b = ""
    pos = {0: (330, 60), 1: (200, 130), 2: (470, 130), 3: (130, 210), 4: (270, 210), 5: (540, 210)}
    for u, v in ((0, 1), (0, 2), (1, 3), (1, 4), (2, 5)):
        b += line(pos[u][0], pos[u][1], pos[v][0], pos[v][1], color=C["line"], sw=2)
    depth = {0: 0, 1: 1, 2: 1, 3: 2, 4: 2, 5: 2}
    for n, (x, y) in pos.items():
        b += _node(x, y, str(n), color=C["accent"] if depth[n] < 2 else C["muted"], r=20)
        b += txt(x, y + 36, "d=" + str(depth[n]), size=10, fill=C["muted"])

    rows = [("up[0][4] = 1", "parent"), ("up[1][4] = 0", "2 steps"), ("up[2][4] = -1", "4 steps: past the root")]
    for i, (label, note) in enumerate(rows):
        y = 52 + i * 46
        b += rect(430, y, 130, 30, fill="#a78bfa18", stroke=C["violet"], rx=6)
        b += txt(495, y + 20, label, size=11, fill=C["violet"])
        b += txt(572, y + 20, note, size=10, fill=C["muted"], anchor="start")

    b += txt(24, 288, "lca(3, 4) = 1: equalise depth by bits of the difference, then descend from high k",
             size=11, fill=C["muted"], anchor="start")
    return b


# ---------------------------------------------------------------- post 17
@figure("knapsack-table", "0/1 knapsack: the table and its two transitions",
        "A dp table indexed by item and capacity, with the take and skip transitions into one cell.",
        720, 300)
def _knapsack():
    b = ""
    x0, y0, w, h = 150, 60, 62, 34
    weights = [2, 3, 4]
    dp = [[0] * 7 for _ in range(4)]
    for i in range(1, 4):
        for c in range(7):
            skip = dp[i - 1][c]
            take = dp[i - 1][c - weights[i - 1]] + weights[i - 1] if c >= weights[i - 1] else -1
            dp[i][c] = max(skip, take)

    b += txt(x0 - 40, y0 - 12, "item", size=10, fill=C["muted"], anchor="middle")
    for c in range(7):
        b += txt(x0 + c * w, y0 - 12, str(c), size=10, fill=C["muted"])
    b += txt(x0 + 3 * w, y0 - 30, "capacity →", size=11, fill=C["muted"])

    for i in range(4):
        b += txt(x0 - 30, y0 + i * h + h / 2 + 5, "i=%d" % i if i else "0", size=11, fill=C["muted"])
        for c in range(7):
            highlight = (i == 3 and c == 5)
            b += cell(x0 + c * w, y0 + i * h, w, h, str(dp[i][c]),
                      fill="#22d3ee18" if highlight else C["panel"],
                      stroke=C["accent"] if highlight else C["line"], size=13,
                      color=C["accent"] if highlight else C["text"])

    # transitions into (3,5)
    tx, ty = x0 + 5 * w + w / 2, y0 + 3 * h
    b += path("M %.0f %.0f L %.0f %.0f" % (tx - 62, ty - h, tx - 10, ty - 6),
              color=C["green"], marker="ag")
    b += path("M %.0f %.0f L %.0f %.0f" % (tx - 62, ty, tx - 10, ty - 6),
              color=C["amber"], marker="a")
    b += txt(24, y0 + 4 * h + 26, "skip: dp[i-1][c]   (green)    take: dp[i-1][c-w] + v   (amber)    →   max of the two", size=11, fill=C["green"], anchor="start")
    b += txt(24, 288, "dp[i][c] = best value using the first i items with capacity c", size=11,
             fill=C["muted"], anchor="start")
    return b


@figure("knapsack-direction", "The loop direction decides what the item may be reused for",
        "Left: capacity iterated backwards keeps each item once. Right: forwards allows unlimited reuse.",
        720, 250)
def _direction():
    b = ""
    vals = [0, 1, 2, 3, 4, 5, 6]
    w, h = 62, 38

    b += txt(24, 40, "0/1  —  for (c in capacity downTo w[i])", size=11, fill=C["green"], anchor="start")
    b += row(vals, 130, 54, w, h, indexes=False)
    for c in range(6, 0, -1):
        x1 = 130 + c * w + w / 2
        x2 = x1 - w
        b += line(x1, 100, x2, 100, color=C["green"], marker="ag")
    b += txt(130 + 7 * w + 14, 78, "each item used once", size=11, fill=C["muted"], anchor="start")

    b += txt(24, 145, "unbounded  —  for (c in w[i]..capacity)", size=11, fill=C["amber"], anchor="start")
    b += row(vals, 130, 160, w, h, indexes=False)
    for c in range(0, 6):
        x1 = 130 + c * w + w / 2
        x2 = x1 + w
        b += line(x1, 206, x2, 206, color=C["amber"], marker="a")
    b += txt(130 + 7 * w + 14, 184, "same item reused", size=11, fill=C["muted"], anchor="start")

    b += txt(24, 240, "one character apart: downTo vs ..  —  and it is the whole constraint", size=11,
             fill=C["accent"], anchor="start")
    return b


@figure("lis-piles", "LIS in O(n log n): the tails array",
        "Array 3,1,4,1,5,9,2 with the tails array after each element and the replacement position found by binary search.",
        720, 290)
def _lis():
    b = ""
    nums = [3, 1, 4, 1, 5, 9, 2]
    w, h = 52, 34
    b += txt(110, 40, "input", size=11, fill=C["muted"])
    b += row(nums, 130, 52, w, h, indexes=False)

    tails = []
    b += txt(110, 140, "tails", size=11, fill=C["muted"])
    for i, x in enumerate(nums):
        pos = 0
        while pos < len(tails) and tails[pos] < x:
            pos += 1
        if pos == len(tails):
            tails.append(x)
        else:
            tails[pos] = x
        y = 122 + i * 22
        b += txt(190, y, "after %d:" % x, size=10, fill=C["muted"], anchor="end")
        for j, t in enumerate(tails):
            b += cell(200 + j * w, y - 14, w - 6, 22, str(t), stroke=C["line"], size=11,
                      fill="#22d3ee14" if j == pos else C["panel"],
                      color=C["accent"] if j == pos else C["text"])
    b += txt(24, 282, "tails is sorted, so each step is a binary search — O(n log n); final length 4 → 1, 2, 5, 9",
             size=11, fill=C["muted"], anchor="start")
    return b


@figure("bitmask-lattice", "Bitmask DP: the subset lattice for n = 3",
        "All eight masks and the one-bit transitions between them; the state is (mask, last node).",
        720, 290)
def _lattice():
    b = ""
    levels = [[0], [1, 2, 4], [3, 5, 6], [7]]
    pos = {}
    for depth, masks in enumerate(levels):
        y = 70 + depth * 62
        for i, m in enumerate(masks):
            x = 360 + (i - (len(masks) - 1) / 2) * 150
            pos[m] = (x, y)

    for depth in range(len(levels) - 1):
        for m in levels[depth]:
            for u in range(3):
                bit = 1 << u
                if not (m & bit) and (m | bit) in pos:
                    b += line(pos[m][0], pos[m][1] + 18, pos[m | bit][0], pos[m | bit][1] - 18,
                              color=C["line"], marker="a", sw=1.2)

    for m, (x, y) in pos.items():
        bits = format(m, "03b")
        fill = "#22d3ee18" if m in (0, 7) else C["panel"]
        stroke = C["accent"] if m in (0, 7) else C["line"]
        b += ('<circle cx="%s" cy="%s" r="24" fill="%s" stroke="%s" stroke-width="1.6"/>'
              % (x, y, fill, stroke))
        b += txt(x, y + 1, bits, size=12, fill=C["text"])
        b += txt(x, y + 17, "m=" + str(m), size=9, fill=C["muted"])

    b += txt(24, 274, "2ⁿ masks × n last-nodes = O(2ⁿ · n) states; every transition sets one more bit",
             size=11, fill=C["muted"], anchor="start")
    return b


@figure("digit-dp-tree", "Digit DP: tight and loose branches for N = 427",
        "The digit tree of N = 427: following the digits stays tight, any smaller digit makes the rest loose.",
        720, 290)
def _digit():
    b = ""
    x0, y0 = 120, 80
    b += cell(x0, y0, 90, 40, "tight", fill="#22d3ee18", stroke=C["accent"], color=C["accent"])
    b += txt(x0 + 45, y0 + 58, "pos 0", size=10, fill=C["muted"])

    # tight spine: 4 -> 2 -> 7
    spine = ["4", "2", "7"]
    for i, d in enumerate(spine):
        x = x0 + 180 + i * 150
        b += cell(x, y0, 90, 40, "next < " + d, stroke=C["line"], size=11)
        b += txt(x + 45, y0 + 58, "loose at %d" % (i + 1), size=10, fill=C["muted"])
        b += line(x - 90, y0 + 20, x - 6, y0 + 20, color=C["accent"] if i == 0 else C["muted"], marker="a")

    b += txt(x0, y0 + 130, "tight path", size=11, fill=C["accent"], anchor="start")
    b += txt(x0, y0 + 150, "4 2 7  =  N itself", size=11, fill=C["muted"], anchor="start")
    b += txt(x0, y0 + 180, "loose states are memoised:", size=11, fill=C["green"], anchor="start")
    b += txt(x0, y0 + 200, "memo[pos][sum] — independent of N", size=11, fill=C["muted"], anchor="start")
    b += txt(430, y0 + 180, "from a loose position any", size=11, fill=C["muted"], anchor="start")
    b += txt(430, y0 + 200, "digit 0..9 is allowed", size=11, fill=C["muted"], anchor="start")
    b += txt(24, 274, "count(N) = sum over the loose branches + (1 if N itself qualifies)", size=11,
             fill=C["accent"], anchor="start")
    return b


# ---------------------------------------------------------------- post 18
@figure("rolling-hash", "Rolling hash: prefix array plus powers",
        "String abcab with the prefix hashes h[0..n], the power array p[], and the formula that extracts a substring hash.",
        720, 285)
def _hash():
    b = ""
    chars = list("abcab")
    w, h = 54, 40
    b += row(chars, 120, 52, w, h)

    hh = [0]
    p = [1]
    B, M = 131, 1_000_000_007
    for ch in chars:
        hh.append((hh[-1] * B + ord(ch) + 1) % M)
        p.append(p[-1] * B % M)
    for i, v in enumerate(hh):
        b += cell(120 + i * w, 130, w, 34, str(v)[:4], stroke=C["line"], size=10,
                  fill="#22d3ee14", color=C["accent"])
        b += txt(120 + i * w + w / 2, 178, "h[%d]" % i, size=9, fill=C["muted"])
    for i, v in enumerate(p):
        b += txt(120 + i * w + w / 2, 202, "p" + str(i), size=9, fill=C["muted"])

    b += rect(120 + 2 * w, 46, w * 3, h + 6, stroke=C["amber"], dash="4 3", rx=8)
    b += txt(120 + 3.5 * w, 40, "substring [2, 5)", size=10, fill=C["amber"])

    b += txt(24, 240, "hash(l, r) = h[r] − h[l] · p[r−l]   (mod M, with + M before the final %)", size=12,
             fill=C["green"], anchor="start")
    b += txt(24, 266, "two moduli (1e9+7, 1e9+9) make collisions impractical; a single 64-bit wrap is 3× faster",
             size=11, fill=C["muted"], anchor="start")
    return b


@figure("kmp-prefix", "KMP: the prefix function of ababaca",
        "String ababaca with pi values, arrows showing the longest border reused on mismatch.",
        720, 290)
def _kmp():
    b = ""
    s = list("ababaca")
    w, h = 60, 44
    pi = [0, 0, 1, 2, 3, 0, 1]
    b += row(s, 90, 60, w, h)
    for i, v in enumerate(pi):
        b += cell(90 + i * w, 130, w, 34, str(v), stroke=C["line"], size=12,
                  fill="#22d3ee14", color=C["accent"])
        b += txt(90 + i * w + w / 2, 178, "pi[%d]" % i, size=9, fill=C["muted"])

    # border of prefix ababa: ab vs ba? use pi[4]=3 -> "aba" == "aba"
    b += path("M 90 46 L 90 26 L 270 26 L 270 46", color=C["green"], marker="ag")
    b += path("M 210 46 L 210 26 L 390 26 L 390 46", color=C["violet"], marker="a")
    b += txt(180, 20, "prefix aba", size=10, fill=C["green"])
    b += txt(300, 20, "suffix aba", size=10, fill=C["violet"])

    b += txt(24, 214, "on mismatch: k = pi[k−1] — reuse the longest border instead of restarting", size=11,
             fill=C["accent"], anchor="start")
    b += txt(24, 240, "period of the string = n − pi[n−1] = 7 − 1 = 6 (not periodic when it does not divide n)",
             size=11, fill=C["muted"], anchor="start")
    b += txt(24, 266, "after a match keep going with k = pi[k−1] to find overlapping occurrences",
             size=11, fill=C["muted"], anchor="start")
    return b


@figure("trie", "Trie for car, cat, dog",
        "Prefix tree with a terminal marker on complete words; 'ca' is a valid prefix, 'cab' is not a word.",
        720, 285)
def _trie():
    b = ""
    r = 19
    pos = {
        "root": (90, 140), "c": (220, 80), "d": (220, 200),
        "ca": (350, 80), "do": (350, 200),
        "car": (480, 40), "cat": (480, 120), "dog": (480, 200),
    }
    edges = [("root", "c", "c"), ("root", "d", "d"), ("c", "ca", "a"), ("d", "do", "o"),
             ("ca", "car", "r"), ("ca", "cat", "t"), ("do", "dog", "g")]
    for a, c, label in edges:
        b += line(pos[a][0] + r, pos[a][1], pos[c][0] - r, pos[c][1], color=C["line"], sw=1.6)
        mx = (pos[a][0] + pos[c][0]) / 2
        my = (pos[a][1] + pos[c][1]) / 2
        b += txt(mx, my - 6, label, size=10, fill=C["amber"])

    for name, (x, y) in pos.items():
        terminal = name in ("car", "cat", "dog")
        fill = "#34d39922" if terminal else C["panel"]
        stroke = C["green"] if terminal else C["line"]
        b += '<circle cx="%s" cy="%s" r="%s" fill="%s" stroke="%s" stroke-width="1.6"/>' % (
            x, y, r, fill, stroke)
        label = "" if name == "root" else name
        b += txt(x, y + 5, label, size=11, fill=C["text"])
        if terminal:
            b += '<circle cx="%s" cy="%s" r="3" fill="%s"/>' % (x, y - r - 7, C["green"])

    b += badge(556, 40, "word ends", C["green"])
    b += badge(556, 62, "valid prefix", C["line"])
    b += txt(24, 262, "startsWith walks and returns true; contains also checks the terminal flag", size=11,
             fill=C["muted"], anchor="start")
    b += txt(24, 246, "cost = length of the word, regardless of how many words are stored", size=11,
             fill=C["accent"], anchor="start")
    return b


@figure("bit-trie-xor", "Bit-trie: maximum XOR by taking the opposite bit",
        "Two numbers inserted as 3-bit paths; querying with 5 greedily takes the opposite bit at every level, giving 6.",
        720, 290)
def _btrie():
    b = ""
    r = 17
    pos = {
        "root": (90, 140),
        "b2_1": (210, 90), "b2_0": (210, 190),
        "b1_0": (330, 70), "b1_1": (330, 210),
        "b0_1": (450, 50), "b0_0": (450, 110), "b0_1b": (450, 210),
    }
    edges = [("root", "b2_1", "1"), ("root", "b2_0", "0"),
             ("b2_1", "b1_0", "0"), ("b2_0", "b1_1", "1"),
             ("b1_0", "b0_1", "1"), ("b1_1", "b0_1b", "1")]
    for a, c, label in edges:
        hot = (a, c) in (("root", "b2_1"), ("b2_1", "b1_0"), ("b1_0", "b0_1"))
        b += line(pos[a][0] + r, pos[a][1], pos[c][0] - r, pos[c][1],
                  color=C["green"] if hot else C["line"], sw=2.4 if hot else 1.4)
        mx = (pos[a][0] + pos[c][0]) / 2
        my = (pos[a][1] + pos[c][1]) / 2
        b += txt(mx, my - 6, label, size=10, fill=C["green"] if hot else C["amber"])

    for name, (x, y) in pos.items():
        b += '<circle cx="%s" cy="%s" r="%s" fill="%s" stroke="%s" stroke-width="1.5"/>' % (
            x, y, r, C["panel"], C["line"])
    b += txt(pos["b0_1"][0], pos["b0_1"][1] + 34, "5 = 101", size=10, fill=C["muted"])
    b += txt(pos["b1_1"][0], pos["b1_1"][1] + 34, "3 = 011", size=10, fill=C["muted"])

    b += txt(500, 74, "query 5 = 101", size=11, fill=C["accent"], anchor="start")
    b += txt(500, 96, "want opposite bits", size=10, fill=C["muted"], anchor="start")
    b += txt(500, 120, "1→0  (bit2: 1 ≠ 0)", size=10, fill=C["green"], anchor="start")
    b += txt(500, 142, "0→1  (bit1: 0 ≠ 1)", size=10, fill=C["green"], anchor="start")
    b += txt(500, 164, "1→1  (no 0 child)", size=10, fill=C["amber"], anchor="start")
    b += txt(500, 190, "5 xor 3 = 110 = 6", size=12, fill=C["accent"], anchor="start")

    b += txt(24, 272, "O(31) per query instead of O(n) per pair — greedy works because high bits dominate",
             size=11, fill=C["muted"], anchor="start")
    return b


def main():
    os.makedirs(OUT_DIR, exist_ok=True)
    written = []
    for name, (title, desc, w, h, fn) in FIGURES.items():
        content = svg(w, h, fn(), title, desc)
        out = os.path.join(OUT_DIR, name + ".svg")
        with open(out, "w", encoding="utf-8") as fh:
            fh.write(content)
        ET.fromstring(content)          # fail loudly if the SVG is malformed
        written.append(name)
    print("wrote %d diagrams to %s" % (len(written), os.path.normpath(OUT_DIR)))
    for n in sorted(written):
        print("  " + n + ".svg")


if __name__ == "__main__":
    main()
