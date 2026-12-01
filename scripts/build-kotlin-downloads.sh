#!/usr/bin/env bash
# Builds the downloadable study material for the Kotlin cheat sheet post:
#   public/downloads/kotlin-cheatsheet.pdf      (from scripts/kotlin-cheatsheet.html)
#   public/downloads/kotlin-flashcards-anki.txt (from scripts/build-kotlin-flashcards.mjs)
#
# Usage: ./scripts/build-kotlin-downloads.sh
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
OUT_DIR="$ROOT/public/downloads"
HTML_SRC="$ROOT/scripts/kotlin-cheatsheet.html"
PDF_OUT="$OUT_DIR/kotlin-cheatsheet.pdf"

CHROME="/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"

mkdir -p "$OUT_DIR"

if [ ! -x "$CHROME" ]; then
  echo "❌ Google Chrome not found at: $CHROME" >&2
  echo "   Install Chrome, or edit CHROME in this script to point at your browser." >&2
  exit 1
fi

echo "🎴 Generating flashcards…"
node "$ROOT/scripts/build-kotlin-flashcards.mjs"

echo "📄 Rendering PDF…"
"$CHROME" \
  --headless \
  --disable-gpu \
  --no-sandbox \
  --no-pdf-header-footer \
  --print-to-pdf="$PDF_OUT" \
  "file://$HTML_SRC" 2>/dev/null

if [ ! -f "$PDF_OUT" ]; then
  echo "❌ PDF was not generated. Try running Chrome manually:" >&2
  echo "   \"$CHROME\" --headless --no-pdf-header-footer --print-to-pdf=\"$PDF_OUT\" \"file://$HTML_SRC\"" >&2
  exit 1
fi

echo "✅ Done:"
ls -lh "$OUT_DIR" | tail -n +2
