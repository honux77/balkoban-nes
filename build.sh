#!/bin/bash
# balkoban-nes build: data -> src/gen, then cc65/ca65/ld65 -> build/balkoban.nes
#   ./build.sh        build
#   ./build.sh snap   build, run 120 frames headless, write build/snap.png
#   ./build.sh test   build, then headless tests (data, menus, play; auto-solve 12 levels)
#   ./build.sh test-full   same, but auto-solve all 96 levels (~2 min)
#   ./build.sh fceux  build, then screenshots from FCEUX (tools/fceux_smoke.lua -> build/shots)
#   ./build.sh run    build and open the ROM in FCEUX (brew install fceux)
#
# src/gen/ is generated from data/ (tools/sync_msx.sh) and committed, so a
# checkout builds with cc65 alone; the generators need only plain Python 3.
set -e
cd "$(dirname "$0")"

mkdir -p build
echo "=== Generating data ==="
python3 tools/map2c.py data/maps/*.txt --layout data/maps/layout.txt \
    --unlock-ratio 0.5 -o src/gen/levels.h
python3 tools/sol2c.py -o src/gen/solutions.h
python3 tools/mml2c.py data/music/*.mml -o src/gen/music.h 2>&1 | grep -v ': tempo' >&2 || true
python3 tools/story2nes.py -o src/gen/story.h
# graphics need Pillow (tools/.venv) and the MSX repo's tiles/ (not in git);
# without them the committed src/gen/gfx.* is used
GFX_SRC="${BALKOBAN_MSX:-../balkoban}/tiles/Sokoban - Free TIleset/tileset.png"
if [ -x tools/.venv/bin/python ] && [ -f "$GFX_SRC" ]; then
    tools/.venv/bin/python tools/gfx2nes.py --preview build/gfx_preview.png
fi
# illustrations: art/ill (redrawn) or the MSX originals (not in git); without
# them the committed src/gen/ill/*.bin is used
if [ -x tools/.venv/bin/python ]; then
    tools/.venv/bin/python tools/ill2nes.py --preview build/ill_preview.png
fi

echo "=== Building ROM ==="
C_SRC="src/main.c src/video.c src/ctrl.c src/progress.c src/save.c src/menu.c src/play.c src/sound.c src/story.c
       src/gen/levels.c src/gen/solutions.c src/gen/music.c src/gen/gfx.c src/gen/story_data.c"
ASM_SRC="src/nes/crt0.s src/nes/ppu.s src/nes/bank.s src/nes/apu.s src/gen/ill.s"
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
    ca65 -t nes -I src/nes --bin-include-dir src/gen/ill "$s" -o "$base.o"
    OBJS+=("$base.o")
done

ld65 -C cfg/mmc3.cfg -o $ROM -m $OUT/balkoban.map -Ln $OUT/balkoban.lbl \
    --dbgfile $OUT/balkoban.dbg "${OBJS[@]}" nes.lib
echo "ROM: $ROM ($(wc -c < $ROM | tr -d ' ') bytes)"

case "$1" in
    snap) tools/.venv/bin/python tools/snap.py $ROM -f 120 -o $OUT/snap.png ;;
    test|test-full)
          PY=tools/.venv/bin/python
          $PY tools/test_data.py && $PY tools/test_menus.py && $PY tools/test_sound.py && $PY tools/test_ill.py && $PY tools/test_story.py && $PY tools/test_save.py &&
          $PY tools/test_play.py $([ "$1" = test ] && echo --quick) ;;
    fceux) mkdir -p $OUT/shots
           SHOTDIR=$PWD/$OUT/shots fceux --loadlua tools/fceux_smoke.lua $ROM >/dev/null 2>&1
           ls $OUT/shots/fceux_*.png ;;
    run)  fceux $ROM >/dev/null 2>&1 & ;;
    web)  cp $ROM web/balkoban.nes && echo "web/balkoban.nes updated (commit + push to publish)" ;;
esac
