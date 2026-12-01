# 📋 Project Context & Current State

## Session History

### Session 1 — June 10, 2026
**Goal:** Build a personal portfolio website for Christian Torrico based on provided screenshot references.

**What was accomplished:**
1. ✅ Initialized Astro project (was already set up with blank index.astro)
2. ✅ Installed Tailwind CSS v4 via `npx astro add tailwind`
3. ✅ Created `src/styles/global.css` with `@import "tailwindcss"`
4. ✅ Created `src/layouts/Layout.astro` — base layout with Inter font, dark bg, meta tags
5. ✅ Built complete `src/pages/index.astro` with all sections
6. ✅ Created `AI/` context folder with `skills/` and `agents/` subfolders
7. ✅ Updated root `README.md` with proper project documentation
8. ✅ Built full blog system with Astro v6 content collections
9. ✅ Created 6 real Android engineering blog posts
10. ✅ Implemented `/blog` listing page (3-column card grid)
11. ✅ Implemented `/blog/[slug]` individual post pages
12. ✅ Updated homepage Recent Posts to show 3 latest articles


### Session 2 — June 10, 2026 (continued)
**Goal:** Deploy to custom domain and fix production issues.

**What was accomplished:**
1. ✅ Fixed Astro `base` config — changed from `/locoto-innovations-homepage` to `/` for custom domain
2. ✅ Removed all `import.meta.env.BASE_URL` references from source files (4 files)
3. ✅ Updated `astro.config.mjs` — `site: 'https://locotoinnovations.com'`
4. ✅ Enabled Enforce HTTPS in GitHub Pages settings
5. ✅ Replaced Android robot SVG avatar with real profile photo (`/public/profile.jpeg`)
6. ✅ Created `blog.locotoinnovations.com` subdomain → S3 redirect bucket → `/blog/`
7. ✅ Added Route 53 CNAME for blog subdomain pointing to S3 website endpoint

---

### Session 3 — December 1, 2026
**Goal:** Publish a new blog post from Christian's Kotlin learnings, with a downloadable PDF and flashcards.

**What was accomplished:**
1. ✅ New post `src/content/blog/07-kotlin-cheat-sheet.md` — "The Kotlin Cheat Sheet I Actually Use: Scope Functions, Strings & Collections" (dated 2026-12-01, tags: Kotlin, Cheat Sheet, Collections, Android, Productivity)
2. ✅ Rewrote the scope-function table (added "Use it for" + "Verb" columns, mnemonic, decision rules, anti-pattern table) and gave every section runnable snippets
3. ✅ Covered strings, collection transform/aggregate/query, collection creation, nullability, errors, numbers, ranges, sequences, utilities
4. ✅ Grew the "gotchas" list from 8 → 12 and fixed three technical inaccuracies in the original notes:
   - `capitalize()` is deprecated → `replaceFirstChar { it.uppercase() }`
   - flag sorting: `Boolean` is not `Comparable`, so `compareBy { it.flagged }` does not compile
   - added the `runCatching` / `CancellationException` coroutine trap
5. ✅ Created `scripts/kotlin-cheatsheet.html` — print-friendly (light theme, A4) source for the PDF
6. ✅ Created `scripts/build-kotlin-flashcards.mjs` — generates a 59-card Anki deck (TSV with `#separator:tab`, `#html:true`, `#deck:Kotlin Essentials`)
7. ✅ Created `scripts/build-kotlin-downloads.sh` — runs the deck generator + renders the PDF with headless Google Chrome (Chrome is required; pandoc/wkhtmltopdf are NOT installed on this machine)
8. ✅ Added `npm run downloads` to `package.json`
9. ✅ Generated `public/downloads/kotlin-cheatsheet.pdf` (7 pages, A4) and `public/downloads/kotlin-flashcards-anki.txt`, both linked from the post and served statically
10. ✅ Updated `README.md`: features, project structure (`scripts/`, `public/downloads/`, `src/content/`, `src/pages/blog/`), commands table, roadmap
11. ✅ Added a **"15. Where to practice"** section to the post and a matching **"14 · Where to practice"** table to the PDF: Exercism Kotlin track (`exercism.org/tracks/kotlin`), LeetCode problemset (`leetcode.com/problemset/`), official Kotlin docs (`kotlinlang.org/docs/getting-started.html`) + links to the Idioms / Scope functions / Collections overview / Null safety pages, each with a suggested exercise list and a weekly routine
12. ✅ Fixed date rendering: added `timeZone: 'UTC'` to the three `formatDate` helpers (`index.astro`, `blog/index.astro`, `blog/[...slug].astro`) so frontmatter dates no longer display one day early in UTC-negative timezones

**Verification:** `npm run build` passes — 10 pages generated, including `/blog/07-kotlin-cheat-sheet/`. Download links resolve in `dist/downloads/`. Homepage "Recent Posts" now shows the cheat sheet (newest date).

**Decision:** the PDF is generated from a hand-authored print HTML (`scripts/kotlin-cheatsheet.html`) rather than from the built blog page — the blog page is dark-themed with nav/footer, which prints badly and wastes ink. If the cheat sheet content changes, update **both** the post and the HTML source, then run `npm run downloads`.

---

### Session 4 — December 1, 2026
**Goal:** Write a 6-part blog series from a real Android sample app (`~/AndroidStudioProjects/TestDaggerHilt`), improving the code inside each post.

**Reference project (unchanged — decision: leave the project untouched):** `MainActivity.kt`, `TestDaggerHiltApplication.kt`, `di/NetworkModule.kt`, `di/PostModule.kt`, `model/PostDto.kt`, `model/PostRemote.kt`, `ui/screen/PostService.kt`, `ui/screen/list/*` (Navigation, PagingSource, Repository, Screen, ViewModel), `ui/screen/detail/*` (same). Stack: AGP 9.4.1, Kotlin 2.2.10, KSP 2.3.14, Hilt 2.60.1, Compose BOM 2026.02.01, Navigation 2.10.2 (type-safe), Paging 3.5.3, Retrofit 3.0.0, OkHttp 5.5.1, minSdk 24 / compileSdk 37.

**Posts created (all quote the project verbatim, then show improvements):**
1. `08-hilt-in-a-real-app.md` (2026-12-02) — `@Provides` vs `@Binds`, component scopes, version-catalog hygiene, the KSP + Hilt same-scope trap, `BuildConfig` base URL, qualifiers, `SavedStateHandle.toRoute()`, `@HiltAndroidTest` / `@BindValue`
2. `09-retrofit-in-a-real-app.md` (2026-12-03) — `Response<T>`, sealed `ApiResult` (Http/Network/Serialization), DTO↔domain mapping, Gson → kotlinx.serialization, auth + retry interceptors, `@Query` null semantics, MockWebServer tests
3. `10-paging-3-in-a-real-app.md` (2026-12-04) — key math derived only from `params.loadSize`, `getRefreshKey` via `state.config.pageSize`, `PagingConfig` gaps (`maxSize`, `initialLoadSize`), `LoadState` → sealed UI state, `itemKey`, pull-to-refresh, `TestPager`, `RemoteMediator` pointer
4. `11-mvvm-in-a-real-app.md` (2026-12-05) — one source of truth (deleted the dead `postList` state + second `LazyColumn`), sealed `PostDetailUiState`, `Channel(BUFFERED)` effects consumed once, `@Immutable` stability, JVM ViewModel tests
5. `12-coroutines-flow-in-a-real-app.md` (2026-12-06) — `catch (Exception)` swallowing `CancellationException`, redundant `withContext(IO)`, `RENDEZVOUS` channel trap, `collectAsStateWithLifecycle`, `stateIn` + `WhileSubscribed(5_000)`, inner-flow `retryWhen`, `runTest` patterns
6. `13-navigation-in-a-real-app.md` (2026-12-07) — `AppNavHost` hoisted out of `MainActivity`, screens take lambdas not `NavController`, graph-level `Scaffold`, `SavedStateHandle` args, `popUpTo`/`saveState` patterns, typed deep links, nested graphs, `TestNavHostController` + series wrap-up

**Accuracy notes baked into the posts:** the project uses `androidx.hilt.lifecycle.viewmodel.compose.hiltViewModel` (part 1 includes a footnote about the older `androidx.hilt.navigation.compose` import), `compileSdk { version = release(37) }` is AGP 9 DSL, and the catalog carries two kotlinx-serialization versions (2.10.2 unused / 1.7.3 used) — all called out rather than silently "fixed".

**Verification:** `npm run build` → **16 pages**; all six routes generated; scripted check of every internal `/blog/<slug>` link in 08–13 → **0 missing targets**; heading/table/code-block counts checked per post; rendered page 08 in headless Chrome to confirm tables and long code blocks lay out in `.prose-content`.

---

### Session 5 — December 1, 2026
**Goal:** Reframe the six-part series from "code audit" to **learning posts** — the production-grade code stays as the lesson, the "here's what's wrong with the project" framing goes.

**Why:** the first version read as a teardown of the author's own sample app (`## Improve #1…`, `## Bug #1…`, "what the project gets wrong", "dissect", "audit"). The content was right; the narrative was wrong for a blog that teaches.

**What changed (6 files rewritten in place, 2,344 → ~2,500 lines):**
1. Deleted all **36 `## Improve #N`** and **4 `## Bug #N`** headings — every section is now named after the concept (`Modules: @Provides vs @Binds`, `The cancellation trap`, `Back-stack semantics`).
2. The sample app is now the **starting point**, not the defendant: "the version you get from the tutorial" → "the version I ship", no `what the project gets wrong`, no reviewer vocabulary (`smell`/`audit`/`dissect`/`dead code`).
3. Every post opens with **`## What you'll learn`** (4–6 bullets) and closes with **`## Try it`** (4 exercises) before the checklist.
4. Frontmatter descriptions rewritten — posts 11–13 previously advertised "dead state" and "bugs hiding in a real project".
5. Section order fixed for teaching: concept → minimal version → production version → tests → exercises (e.g. Paging's mental model now comes first; MVVM's three buckets open the post).

**Guard rails verified:** `grep '^## Improve #|^## Bug #'` → 0 across all six; `What you'll learn` / `Try it` present in 6/6; every remaining "wrong" is instructional ("get the scope rule wrong"), none refers to the sample app; `npm run build` → 16 pages; all internal links still resolve.

**Git decision (user's choice):** the 7 commits from Session 4 stay as they are; this reframe lands as **one follow-up commit** — `Post series: reframed as learning posts`.

---

### Session 6 — December 1, 2026
**Goal:** Write a 5-part **Competitive Programming in Kotlin** series from the user's Spanish CP syllabus (binary search → math → data structures → graphs → DP → strings). Language decision: **English**, matching the rest of the blog.

**Posts created (14–18), date 2026-12-08 → 12-12:**
1. `14-searching-and-basic-math.md` — lower/upper bound, binary search on the answer (`firstTrue` + `canShip`), fixed/variable sliding windows, `powMod`, gcd/lcm, sieve + SPF, modular inverse (Fermat + extGcd), nCr with factorials, Pascal fallback
2. `15-data-structures.md` — DSU (union by size, iterative path compression), Fenwick (+ `lowerBound` via binary lifting), iterative + recursive segment tree, **lazy propagation**, sparse table, monotonic stack (next greater, histogram) and deque
3. `16-graphs.md` — representation, BFS, iterative DFS/flood fill, Dijkstra (lazy deletion), Floyd-Warshall, Kruskal, LCA binary lifting, Tarjan SCC
4. `17-dynamic-programming.md` — state framework table, 0/1 vs unbounded knapsack (`downTo` vs `..`), subset sum, LIS `O(n log n)` + reconstruction, bitmask TSP, digit DP (loose/tight)
5. `18-strings.md` — `buildString`, double-modular rolling hash, KMP + prefix function, array-backed trie, bit-trie max XOR, series wrap-up

**Verification (the differentiator):** no `kotlinc` on this machine, but `~/.gradle/caches` has `kotlin-compiler-embeddable-2.2.10.jar` + `kotlin-stdlib-2.2.10.jar` + coroutines + trove4j + annotations, and Java 25. Compile/run harness lives in `/tmp/cpkt` (not committed):
```
java -cp <compiler>:<stdlib>:<coroutines>:<script-runtime>:<trove4j>:<annotations> \
  org.jetbrains.kotlin.cli.jvm.K2JVMCompiler X.kt -d out -cp <stdlib>
java -cp out:<stdlib> XKt
```
Every template was compiled and cross-checked against an independent brute force: BFS vs Floyd, Dijkstra vs Bellman-Ford, Kruskal vs exhaustive spanning trees, LCA vs naive parent walk, Tarjan vs mutual reachability, segment/lazy trees vs plain arrays, hashes vs `substring` equality, KMP vs brute scan, trie vs `Set<String>`, max-XOR vs `O(n²)`, DP vs exhaustive subsets/permutations, digit DP vs a loop over `0..N`. Final result: **all checks passed**. Two harness bugs were found and fixed along the way (Long-vs-Int comparison; undirected adjacency vs directed edge list) — the algorithms themselves needed no changes except `extGcd`, which was rewritten to return a `LongArray` and re-verified.

**Verification of the site:** `npm run build` → **21 pages**; all five routes generated; internal `/blog/*` links (07, 14–18) resolve; post 14 rendered in headless Chrome to confirm tables and long code blocks.

**Note for future sessions:** the CP posts claim "compiled and brute-force checked". If you edit a template, re-run the harness or drop the claim.

---

### Session 7 — December 1, 2026
**Goal:** Add illustrations + external visualiser links to the five CP posts (user: "not just the code, so it's easier to visualize").

**Approach:** hand-authored SVG, generated from `scripts/gen-cp-diagrams.py` into `public/images/cp/` (23 files). No matplotlib/graphviz/`dot` on this machine, and inline `<svg>` would have meant 60 lines of markup per figure inside the posts — a generator with shared helpers (`rect`, `txt`, `line`, `path`, `cell`, `row`, `badge`) keeps one palette and one arrow style across the whole series. Palette matches the site (`#0d1117` / `#161b22` / `#22d3ee`) so the figures sit inside the dark theme without a background hack.

**Figures (23):** 14 → binary-search-bounds, sliding-window, pow-bits, sieve-grid · 15 → dsu-union, fenwick-tree, segment-tree, lazy-propagation, monotonic-stack · 16 → graph-bfs, graph-dijkstra, floyd-order, mst-kruskal, lca-lifting · 17 → knapsack-table, knapsack-direction, lis-piles, bitmask-lattice, digit-dp-tree · 18 → rolling-hash, kmp-prefix, trie, bit-trie-xor.

**Markup:** raw `<figure class="diagram">` + `<img loading="lazy">` + `<figcaption>` — works because `@astrojs/markdown-remark` runs `rehypeRaw` with `allowDangerousHtml: true`. New CSS in `src/pages/blog/[...slug].astro` styles `figure`, `figure img`, `figcaption` (and `figcaption code`) inside `.prose-content`.

**Visualiser links:** a `## Visualise it` table before `## Try it` in each post, plus inline "Watch it animate" links in captions. Every URL was `curl -I`'d: 26 checked, **2 were 404 and were replaced** (`cp-algorithms.com/dynamic_programming/digit_dp.html` → `intro-to-dp.html`; `cp-algorithms.com/string/trie.html` → `rabin-karp.html`). `algorithm-visualizer.org` is dead (404) and was dropped. Each table also states what has **no** public visualiser (Fenwick `lowerBound`, sparse tables, monotonic stacks, rolling hash, bit-trie, Tarjan low-links, digit DP) rather than linking something irrelevant.

**Bugs caught while checking the rendered diagrams:** the Dijkstra figure had distances that didn't match its own edge weights (fixed to `9 → 8` via `1 → 3`), and the LIS caption said "length 3" for a sequence whose answer is 4. Both fixed in the generator, then re-verified. Also fixed four label collisions (segment-tree caption over the leaves, knapsack annotations over column 6, a truncated trie legend, the binary-search step label over the `lo` marker).

**Verification:** `python3 scripts/gen-cp-diagrams.py` → 23 files, each parsed with `xml.etree`; contact-sheet screenshots of 12 of them in headless Chrome; `npm run build` → **21 pages**, 23 SVGs copied to `dist/images/cp/`, figure counts per post 4/5/5/5/4, zero missing image references, all 26 external links 200.

---

## Current Project State

### ✅ Completed
- [x] Full homepage with 6 sections
- [x] Navbar (sticky, glassmorphism)
- [x] Hero section with Android robot SVG avatar + social icons
- [x] Skills section with 18 colorful tag pills
- [x] Work Experience timeline (7 jobs from LinkedIn)
- [x] Recent Projects section (3 projects)
- [x] Recent Posts section (3 latest articles from blog collection)
- [x] Blog system (Astro content collections with 6 posts)
- [x] `/blog` listing page (3-column responsive grid)
- [x] `/blog/[slug]` individual post pages with styled markdown
- [x] Let's Connect CTA section
- [x] Footer with links
- [x] Responsive design (mobile + desktop)
- [x] Tailwind CSS v4 configured
- [x] Inter font from Google Fonts
- [x] Root README.md fully documented
- [x] AI/ context folder with skills/ and agents/ subfolders

### ⏳ Pending / TODO
- [x] **GitHub URL** — Updated to `https://github.com/electricpairs01` in all locations
- [x] **Blog** — 6 Android engineering articles published (Astro content collections)
- [x] **Deploy** — Deployed to GitHub Pages at `https://locotoinnovations.com` with Enforce HTTPS enabled
- [x] **Custom domain** — `locotoinnovations.com` configured in Route 53 → GitHub Pages
- [x] **Profile photo** — Replaced SVG avatar with real photo `/public/profile.jpeg`
- [x] **Blog subdomain** — `blog.locotoinnovations.com` redirects to `/blog/` via S3 static website redirect bucket
- [ ] **Real projects** — Current projects are inferred from work experience. When Christian has public GitHub repos, update with real links
- [ ] **Twitter/X** — Not provided. Could add if Christian creates one
- [ ] **Hamburger menu** — No mobile nav drawer yet (nav links always visible)
- [ ] **SEO** — Could add Open Graph meta tags for social sharing previews

---

## Design Decisions Made

| Decision | Rationale |
|----------|-----------|
| Dark navy theme (`#0d1117`) | Matches screenshot reference; modern dev portfolio style |
| Cyan accent (`#22d3ee`) | Matches screenshot; works well on dark bg |
| Inter font | Clean, professional, widely used in developer sites |
| Single-page layout | Simple MVP approach — no routing needed yet |
| All data in frontmatter | Easy to edit without touching markup |
| Android robot SVG avatar | Custom illustration matching the Android dev theme; no photo needed |
| Empty state for blog posts | User confirmed no Medium articles yet |
| English only | User requested all content in English |

---

## Reference Materials

### Screenshot Design Reference
The design was based on two screenshots provided by the user showing:
- Dark navy background portfolio site
- "Hi there, I'm [Name] 👋" hero with avatar on right
- Project cards with colorful tech tags
- Blog post cards in a 3-column grid
- Newsletter subscription section

### LinkedIn Profile
URL: https://www.linkedin.com/in/christian-torrico/  
*(Could not be scraped — data was provided manually by user via screenshot)*

### Medium Blog
URL: https://medium.com/@electricomposer  
*(Could not be scraped — Cloudflare protection)*

---

## Content Notes

### Work Experience Source
Data was extracted from a **LinkedIn screenshot** provided by the user in the chat. The screenshot showed Spanish labels (e.g., "Jornada completa" = Full-time, "En remoto" = Remote, "actualidad" = Present).

All content on the website is written in **English** as requested.

### Projects Note
The 3 projects on the website (WorkTime Tracker, TechOps Field App, Personal Portfolio) are **derived from the work experience** — they are based on apps Christian built at Jalasoft. These are not necessarily the exact app names used in production.

---

## Environment

| Item | Value |
|------|-------|
| OS | macOS Tahoe |
| IDE | Visual Studio Code |
| Node.js | ≥22.12.0 |
| Dev server | `localhost:4321` |
| Project path | `/Users/chrismac/Documents/LocotoInnovations/HomePage-Locoto-Innovations` |
