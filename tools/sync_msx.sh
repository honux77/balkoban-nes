#!/bin/bash
# sync_msx.sh - copy the shared game content from the MSX repo into data/
#
#   tools/sync_msx.sh [path-to-balkoban]     (default: ../balkoban, or $BALKOBAN_MSX)
#
# Content is authored in the MSX repo only: levels, solutions, PAR analysis,
# music MML, story script and font. Never edit data/ here; change it in
# balkoban and run this again. data/SOURCE records the MSX commit it came from.
set -e
HERE="$(cd "$(dirname "$0")/.." && pwd)"
MSX="${1:-${BALKOBAN_MSX:-$HERE/../balkoban}}"
MSX="$(cd "$MSX" && pwd)"
DATA="$HERE/data"

[ -f "$MSX/maps/layout.txt" ] || { echo "not a balkoban checkout: $MSX" >&2; exit 1; }

rm -rf "$DATA"
mkdir -p "$DATA/maps" "$DATA/music" "$DATA/story/font"
cp "$MSX"/maps/*.txt               "$DATA/maps/"
cp "$MSX"/music/*.mml              "$DATA/music/"
cp "$MSX/story/script.txt"         "$DATA/story/"
cp "$MSX"/story/font/*             "$DATA/story/font/"
cp "$MSX/tools/solutions.txt"      "$DATA/"
cp "$MSX/tools/analysis.csv"       "$DATA/"

{
    echo "# copied by tools/sync_msx.sh - do not edit files in data/"
    echo "commit $(git -C "$MSX" rev-parse HEAD)"
    if [ -n "$(git -C "$MSX" status --porcelain -- maps music story/script.txt story/font tools/solutions.txt tools/analysis.csv)" ]; then
        echo "dirty yes (uncommitted changes in the MSX repo were copied)"
    fi
} > "$DATA/SOURCE"

echo "data/ <- $MSX ($(git -C "$MSX" rev-parse --short HEAD))"
cat "$DATA/SOURCE"
