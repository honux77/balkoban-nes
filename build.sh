#!/bin/bash
# balkoban-nes build: cc65/ca65/ld65 -> build/balkoban.nes
#   ./build.sh        build
#   ./build.sh snap   build, run 120 frames headless, write build/snap.png
set -e
cd "$(dirname "$0")"

C_SRC="src/main.c"
ASM_SRC="src/nes/crt0.s src/nes/ppu.s"
OUT=build
ROM=$OUT/balkoban.nes
mkdir -p $OUT

OBJS=()
for c in $C_SRC; do
    base=$OUT/$(basename "${c%.c}")
    cc65 -t nes -Oirs -I src -I src/nes "$c" -o "$base.s"
    ca65 -t nes "$base.s" -o "$base.o"
    OBJS+=("$base.o")
done
for s in $ASM_SRC; do
    base=$OUT/$(basename "${s%.s}")
    ca65 -t nes -I src/nes "$s" -o "$base.o"
    OBJS+=("$base.o")
done

ld65 -C cfg/mmc3.cfg -o $ROM -m $OUT/balkoban.map --dbgfile $OUT/balkoban.dbg \
    "${OBJS[@]}" nes.lib
echo "ROM: $ROM ($(wc -c < $ROM | tr -d ' ') bytes)"

if [ "$1" = snap ]; then
    tools/.venv/bin/python tools/snap.py $ROM -f 120 -o $OUT/snap.png
fi
