// Generates the Anki-importable flashcard deck for the Kotlin cheat sheet post.
// Run: node scripts/build-kotlin-flashcards.mjs  (or scripts/build-kotlin-downloads.sh)
//
// Output: public/downloads/kotlin-flashcards-anki.txt
// Format: tab-separated (front <TAB> back), with Anki file headers.
import { mkdir, writeFile } from 'node:fs/promises';
import { dirname, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';

const here = dirname(fileURLToPath(import.meta.url));
const outDir = resolve(here, '..', 'public', 'downloads');
const outFile = resolve(outDir, 'kotlin-flashcards-anki.txt');

/** @type {Array<[string, string]>} front, back */
const cards = [
  // --- scope functions -------------------------------------------------
  ['What does <code>let</code> return?', 'The <b>lambda result</b> — reference is <code>it</code>. Verb: <b>transform</b>'],
  ['What does <code>run</code> return?', 'The <b>lambda result</b> — reference is <code>this</code>. Verb: <b>group</b>'],
  ['What does <code>with</code> return?', 'The <b>lambda result</b> — reference is <code>this</code>, but the receiver is passed as an argument. Verb: <b>operate</b>'],
  ['What does <code>apply</code> return?', 'The <b>receiver itself</b> — reference is <code>this</code>. Verb: <b>configure</b>'],
  ['What does <code>also</code> return?', 'The <b>receiver itself</b> — reference is <code>it</code>. Verb: <b>log / side effect</b>'],
  ['Which scope functions return the receiver?', '<code>apply</code> and <code>also</code> — they chain, they never transform'],
  ['Which scope functions return the lambda result?', '<code>let</code>, <code>run</code> and <code>with</code>'],
  ['Mnemonic for the 5 scope functions?', '<code>apply</code> → configure · <code>also</code> → log · <code>let</code> → transform · <code>run</code> → group · <code>with</code> → you already have the object'],
  ['<code>let</code> vs <code>also</code> — both use <code>it</code>. What differs?', '<code>let</code> returns the lambda result (transform); <code>also</code> returns the receiver (side effect)'],
  ['<code>apply</code> vs <code>with</code>?', '<code>apply</code> returns the receiver and is an extension (builders). <code>with</code> returns the lambda result and takes the object as an argument'],
  ['Which scope function is NOT an extension function?', '<code>with</code> — it is a top-level function: <code>with(obj) { }</code>'],
  ['What is <code>run { }</code> called without a receiver?', 'A scoped block that returns the lambda result — useful to keep helper values out of the surrounding scope'],
  ['Why is <code>val x = thing.apply { name = "x" }</code> wrong for transforming?', '<code>apply</code> returns the receiver — the block result is discarded. Use <code>let</code>/<code>run</code> to transform'],

  // --- strings ---------------------------------------------------------
  ['<code>trimIndent()</code> vs <code>trimMargin("|")</code>?', '<code>trimIndent()</code> removes the common minimal indent. <code>trimMargin("|")</code> removes the given margin prefix plus the whitespace before it'],
  ['How do you split text on any line ending (\\n, \\r\\n, \\r)?', '<code>text.lines()</code> — <code>split("\\n")</code> leaves stray <code>\\r</code>'],
  ['Which String functions slice without throwing on a missing delimiter?', '<code>substringBefore</code>, <code>substringAfter</code>, <code>substringBeforeLast</code>, <code>substringAfterLast</code> (all accept <code>missingDelimiterValue</code>)'],
  ['<code>"Authorization: Bearer abc".substringAfterLast(" ")</code> returns?', '<code>"abc"</code>'],
  ['<code>isBlank()</code> vs <code>isEmpty()</code>?', '<code>"   ".isEmpty() == false</code> but <code>"   ".isBlank() == true</code>. Validate user input with <code>isBlank()</code>'],
  ['How do you parse user input into an Int without crashing?', '<code>input.toIntOrNull()</code> — <code>toInt()</code> throws on <code>"abc"</code> or <code>"12.5"</code>'],
  ['<code>capitalize()</code> is deprecated. Replacement?', '<code>label.replaceFirstChar { it.uppercase() }</code>'],
  ['<code>"42".padStart(5, \'0\')</code> returns?', '<code>"00042"</code>'],
  ['Portable alternative to <code>String.format</code> in Kotlin Multiplatform?', 'String templates or <code>buildString { append(...) }</code> — <code>String.format</code> is JVM-only'],
  ['What does <code>Regex.findAll</code> return?', 'A lazy <code>Sequence&lt;MatchResult&gt;</code> — materialize it with <code>toList()</code> if you need to keep it'],
  ['<code>matchEntire</code> vs <code>containsMatchIn</code>?', '<code>matchEntire</code> requires the whole string to match; <code>containsMatchIn</code> only needs a substring match'],
  ['How do you index a String without <code>IndexOutOfBoundsException</code>?', '<code>s.getOrNull(i)</code> returns <code>Char?</code>; <code>firstOrNull { }</code> when the position is not fixed'],

  // --- collections -----------------------------------------------------
  ['Why is <code>mapNotNull</code> better than <code>filter { it != null }.map { }</code>?', 'One pass, and the result type is non-nullable (<code>List&lt;T&gt;</code> instead of <code>List&lt;T?&gt;</code>)'],
  ['What does <code>flatMap</code> do?', '<code>map</code> + flatten: <code>List&lt;List&lt;T&gt;&gt;</code> → <code>List&lt;T&gt;</code>'],
  ['What does <code>filterIsInstance&lt;T&gt;()</code> do?', 'Keeps only elements of type <code>T</code> and smart-casts them — ideal on sealed hierarchies'],
  ['<code>distinctBy { }</code> keeps the first or the last duplicate?', 'The <b>first</b>'],
  ['<code>associateBy { }</code> with duplicate keys — which wins?', 'The <b>last</b> one (it overwrites)'],
  ['What does <code>zip</code> do with unequal lengths?', 'Truncates to the shorter collection — leftovers are silently dropped'],
  ['<code>(1..10).chunked(3)</code> returns?', '<code>[[1,2,3],[4,5,6],[7,8,9],[10]]</code> — the last chunk is smaller'],
  ['<code>windowed(3)</code> — what happens to trailing partial windows?', 'They are dropped by default; pass <code>partialWindows = true</code> to keep them'],
  ['<code>fold</code> vs <code>reduce</code>?', '<code>fold</code> takes a seed and is safe on empty. <code>reduce</code> throws <code>UnsupportedOperationException</code> on an empty collection'],
  ['What do <code>runningFold</code> / <code>scan</code> return?', 'Every intermediate accumulator: <code>(1..5).runningFold(0) { a, n -&gt; a + n }</code> → <code>[0,1,3,6,10,15]</code>'],
  ['<code>maxByOrNull</code> vs <code>maxOf</code>?', '<code>maxByOrNull</code> returns the <b>element</b>; <code>maxOf</code> returns the <b>value</b>'],
  ['What does <code>average()</code> return on an empty list?', '<code>Double.NaN</code> — check <code>isNaN()</code> before showing it'],
  ['<code>find { }</code> vs <code>firstOrNull { }</code>?', 'They are the same thing — <code>find</code> is an alias'],
  ['When does <code>singleOrNull { }</code> return null?', 'When there are 0 matches <b>or</b> more than 1'],
  ['What does <code>indexOfFirst { }</code> return when nothing matches?', '<code>-1</code>'],
  ['<code>ifEmpty { }</code> vs <code>orEmpty()</code>?', '<code>ifEmpty { fallback }</code> replaces an empty collection; <code>orEmpty()</code> turns a nullable collection into an empty one'],
  ['What does <code>getOrPut(key) { }</code> do?', '<code>MutableMap</code> only: returns the existing value or computes it, inserts it, and returns it (memoization)'],
  ['Name the <code>joinToString</code> parameters.', '<code>separator</code>, <code>prefix</code>, <code>postfix</code>, <code>limit</code>, <code>truncated</code>, <code>transform</code>'],
  ['What does <code>listOfNotNull(a, b, c)</code> do?', 'Builds a list and drops the nulls in the same step'],
  ['Why prefer <code>List</code> over <code>Array</code> in APIs?', 'Arrays are invariant, print as <code>[Ljava.lang.String;@1b6d</code>, and do not compare by content with <code>==</code>'],
  ['<code>takeWhile</code> vs <code>filter</code>?', '<code>takeWhile</code> keeps taking until the first failure and then stops; <code>filter</code> scans everything and keeps every match'],
  ['Why does <code>compareBy { it.flagged }</code> not compile?', '<code>Boolean</code> is not <code>Comparable</code> in Kotlin — map it to an <code>Int</code>: <code>compareBy { if (it.flagged) 1 else 0 }</code>'],

  // --- nullability, errors, numbers, ranges, sequences ------------------
  ['Why is <code>!!</code> dangerous in production?', 'It throws <code>NullPointerException</code> at runtime — use <code>?:</code>, <code>if</code>, or <code>requireNotNull</code> with a message'],
  ['<code>require</code> vs <code>check</code>?', '<code>require</code> → <code>IllegalArgumentException</code> (bad argument). <code>check</code> → <code>IllegalStateException</code> (bad state)'],
  ['What is the <code>runCatching</code> pitfall inside coroutines?', 'It catches <code>Throwable</code>, including <code>CancellationException</code> — rethrow it or the job outlives cancellation'],
  ['<code>coerceIn</code>, <code>coerceAtLeast</code>, <code>coerceAtMost</code> — what do they do?', 'Clamp a value into a range. <code>coerceIn</code> throws if <code>min &gt; max</code>'],
  ['What is <code>Int.MAX_VALUE + 1</code>?', '<code>-2147483648</code> — Kotlin integer overflow is silent. Use <code>Long</code> for big sums'],
  ['<code>0..size</code> vs <code>0 until size</code>?', '<code>..</code> <b>includes</b> <code>size</code> (off-by-one crash); <code>until</code> excludes it'],
  ['How do you check that a word is inside a String?', '<code>"kot" in "kotlin"</code> — the <code>in</code> operator maps to <code>contains</code>'],
  ['When should you switch to <code>asSequence()</code>?', 'Chains of 3+ operators over a large or unbounded collection; under ~1k elements a plain List is clearer. A Sequence is single-use'],
  ['How does <code>generateSequence</code> know when to stop?', 'When the <code>nextFunction</code> lambda returns <code>null</code>'],
  ['What do <code>takeIf { }</code> / <code>takeUnless { }</code> return?', 'The receiver when the predicate holds (or does not), otherwise <code>null</code> — inline validation'],
  ['Rules for <code>lateinit</code>?', '<code>var</code> only, non-null type, no primitives; must be initialized before the first read'],
  ['What does <code>use { }</code> guarantee?', 'The <code>Closeable</code>/<code>AutoCloseable</code> is closed even if the block throws'],
];

const header = [
  '#separator:tab',
  '#html:true',
  '#deck:Kotlin Essentials',
  '#notetype:Basic',
];

const clean = (s) => s.replace(/\t/g, ' ').replace(/[\r\n]+/g, ' ').trim();
const rows = cards.map(([front, back]) => `${clean(front)}\t${clean(back)}`);

await mkdir(outDir, { recursive: true });
await writeFile(outFile, `${header.join('\n')}\n${rows.join('\n')}\n`, 'utf8');

console.log(`✅ Wrote ${cards.length} flashcards → ${outFile}`);
