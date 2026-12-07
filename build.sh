#!/bin/bash
# balkoban-nes build: data -> src/gen, then cc65/ca65/ld65 -> build/balkoban.nes
#   ./build.sh        build
#   ./build.sh snap   build, run 120 frames headless, write build/snap.png
#   ./build.sh test   build and run tools/test_data.py
#   ./build.sh run    build and open the ROM in FCEUX (brew install fceux)
#
# src/gen/ is generated from data/ (tools/sync_msx.sh) and committed, so a
# checkout builds with cc65 alone; the generators need only plain Python 3.
set -e
cd "$(dirname "$0")"

echo "=== Generating data ==="
python3 tools/map2c.py data/maps/*.txt --layout data/maps/layout.txt \
    --unlock-ratio 0.5 -o src/gen/levels.h
python3 tools/sol2c.py -o src/gen/solutions.h
python3 tools/mml2c.py data/music/*.mml -o src/gen/music.h 2>&1 | grep -v ': tempo' >&2 || true

echo "=== Building ROM ==="
C_SRC="src/main.c src/gen/levels.c src/gen/solutions.c src/gen/music.c"
ASM_SRC="src/nes/crt0.s src/nes/ppu.s src/nes/bank.s"
OUT=build
ROM=$OUT/balkoban.nes
mkdir -p $OUT

OBJS=()
for c in $C_SRC; do
    base=$OUT/$(basename "${c%.c}")
    cc65 -t nes -Oirs -I src -I src/nes -I src/gen "$c" -o "$base.s"
    ca65 -t nes "$base.s" -o "$base.o"
    OBJS+=("$base.o")
done
for s in $ASM_SRC; do
    base=$OUT/$(basename "${s%.s}")
    ca65 -t nes -I src/nes "$s" -o "$base.o"
    OBJS+=("$base.o")
done

ld65 -C cfg/mmc3.cfg -o $ROM -m $OUT/balkoban.map -Ln $OUT/balkoban.lbl \
    --dbgfile $OUT/balkoban.dbg "${OBJS[@]}" nes.lib
echo "ROM: $ROM ($(wc -c < $ROM | tr -d ' ') bytes)"

case "$1" in
    snap) tools/.venv/bin/python tools/snap.py $ROM -f 120 -o $OUT/snap.png ;;
    test) tools/.venv/bin/python tools/test_data.py ;;
    run)  fceux $ROM >/dev/null 2>&1 & ;;
esac
