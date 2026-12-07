#!/usr/bin/env python3
"""
map2c.py - SokobanYASC .txt -> src/gen/levels.h + src/gen/levels.c (NES / cc65)

Usage:
  python3 tools/map2c.py data/maps/*.txt -o src/gen/levels.h [--layout data/maps/layout.txt]

Copied from the MSX repo (balkoban/tools/map2c.py); only the output differs:
include guards instead of #pragma once (cc65 2.18), "nes.h" types, and the
level grids + offsets go to PRG bank LEVEL_BANK (linked at $A000, read via
bank_copy). The small tables (PAR, chapters, names, notes) stay in the fixed
bank because menus read them all the time.

Level ids are "<file tag>#<n>": the file tag is the leading word of the file
name ("0 balkoban.txt" -> "0"), n is the 1-based index inside that file.

Layout file (optional; without it, all levels in file order, 10 per chapter):
    = CHAPTER NAME          starts a chapter (uppercase, <= 20 chars)
    1#4   anything          a level id (first word), the rest is ignored
    # comment               only at the start of a line
PAR per level: the file's "Limit:" (move-optimal), else "moves" from
tools/analysis.csv (solver solution), else 0 = no par.
"""

import sys
import os
from collections import deque

# ---- tile values (must match main.c) ----
TILE_EMPTY    = 0   # outside boundary
TILE_WALL     = 1
TILE_BOX      = 2
TILE_GOAL     = 3
TILE_BOX_GOAL = 4
TILE_FLOOR    = 5
TILE_WALL_TOP = 6   # wall drawn as top surface (another wall below it)

LEVEL_BANK = 1   # PRG bank (odd = linked at $A000); shared with sol2c.py

# 16x16 metatiles, 16x11 map (same limits as the MSX version)
MAX_W = 16
MAX_H = 11

SOKOBAN_CHARS = set('# @+$*.')

def is_map_line(line):
    """A line is a map row if it only contains sokoban characters."""
    stripped = line.rstrip('\n\r')
    if not stripped:
        return False
    return all(c in SOKOBAN_CHARS for c in stripped)

def parse_levels(filepath):
    """Parse all levels from a SokobanYASC file. Returns list of grid strings."""
    levels = []
    current = []

    with open(filepath, encoding='utf-8', errors='replace') as f:
        for line in f:
            line = line.rstrip('\n\r')
            if is_map_line(line):
                current.append(line)
            else:
                if current:
                    levels.append(current)
                    current = []
    if current:
        levels.append(current)
    return levels

def convert_grid(rows):
    """
    Convert list of string rows to a 2D tile array.
    Returns (w, h, px, py, boxes, grid) or None if invalid/oversized.
    """
    h = len(rows)
    w = max(len(r) for r in rows) if rows else 0
    if h == 0 or w == 0 or w > MAX_W or h > MAX_H:
        return None

    # Pad rows to width w
    padded = [r.ljust(w) for r in rows]

    grid = [[TILE_FLOOR] * w for _ in range(h)]
    px = py = -1
    boxes = 0

    for y, row in enumerate(padded):
        for x, ch in enumerate(row):
            if ch == '#':
                grid[y][x] = TILE_WALL
            elif ch == '$':
                grid[y][x] = TILE_BOX
                boxes += 1
            elif ch == '.':
                grid[y][x] = TILE_GOAL
            elif ch == '*':
                grid[y][x] = TILE_BOX_GOAL
                # boxes on goals don't count toward g_boxes (they're already done)
            elif ch == '@':
                px, py = x, y
                grid[y][x] = TILE_FLOOR
            elif ch == '+':
                px, py = x, y
                grid[y][x] = TILE_GOAL
            else:  # space
                grid[y][x] = TILE_FLOOR  # assume floor; flood-fill will fix outside

    if px < 0 or py < 0:
        return None  # no player
    # Need at least 1 box and 1 goal
    goals = sum(1 for row in grid for t in row if t in (TILE_GOAL, TILE_BOX_GOAL))
    if boxes == 0 or goals == 0:
        return None

    # Flood-fill from border to mark outside as TILE_EMPTY
    visited = [[False]*w for _ in range(h)]
    q = deque()
    for x in range(w):
        if grid[0][x] == TILE_FLOOR:
            q.append((x, 0)); visited[0][x] = True
        if grid[h-1][x] == TILE_FLOOR:
            q.append((x, h-1)); visited[h-1][x] = True
    for y in range(h):
        if grid[y][0] == TILE_FLOOR:
            q.append((0, y)); visited[y][0] = True
        if grid[y][w-1] == TILE_FLOOR:
            q.append((w-1, y)); visited[y][w-1] = True

    while q:
        cx, cy = q.popleft()
        grid[cy][cx] = TILE_EMPTY
        for dx, dy in ((-1,0),(1,0),(0,-1),(0,1)):
            nx, ny = cx+dx, cy+dy
            if 0 <= nx < w and 0 <= ny < h and not visited[ny][nx] and grid[ny][nx] == TILE_FLOOR:
                visited[ny][nx] = True
                q.append((nx, ny))

    # Wall autotiling: a wall with another wall directly below shows its top
    for y in range(h - 1):
        for x in range(w):
            if grid[y][x] == TILE_WALL and grid[y + 1][x] == TILE_WALL:
                grid[y][x] = TILE_WALL_TOP

    return (w, h, px, py, boxes, grid)

def pack_nibbles(w, h, grid):
    """Pack tile values (0-15) as 2 nibbles per byte."""
    flat = [grid[y][x] for y in range(h) for x in range(w)]
    result = []
    for i in range(0, len(flat), 2):
        lo = flat[i] & 0xF
        hi = (flat[i+1] & 0xF) if i+1 < len(flat) else 0
        result.append(lo | (hi << 4))
    return result

PW_ALPHABET = 'BCDFGHJKLMNPQRSTVWXZ'   # no vowels -> no accidental words
NAME_MAX = 20

def chapter_password(c):
    import hashlib
    h = hashlib.sha1(f'balkoban-chapter-{c}'.encode()).digest()
    return ''.join(PW_ALPHABET[b % len(PW_ALPHABET)] for b in h[:4])

def file_tag(path):
    return os.path.basename(path).split(' ')[0]

def read_meta(path):
    """Per-level metadata dicts (Title, Limit, ...) in file order."""
    metas, cur_has_map, in_map = [], False, False
    with open(path, encoding='utf-8', errors='replace') as f:
        for line in f:
            line = line.rstrip('\\n\\r')
            if is_map_line(line):
                if not in_map:
                    metas.append({})
                in_map = True
                continue
            in_map = False
            if metas and ': ' in line:
                k, v = line.split(': ', 1)
                metas[-1].setdefault(k.strip(), v.strip())
    return metas

def read_layout(path):
    chapters = []
    with open(path, encoding='utf-8') as f:
        for raw in f:
            line = raw.strip()
            if not line or line.startswith('#'):
                continue
            if line.startswith('='):
                name = line[1:].strip().upper()
                assert len(name) <= NAME_MAX, f'chapter name too long: {name}'
                assert all(32 <= ord(c) < 96 for c in name), f'bad char in {name}'
                chapters.append((name, []))
            else:
                assert chapters, 'level listed before first "= chapter" line'
                chapters[-1][1].append(line.split()[0])   # id; rest of line = notes
    return chapters

def read_analysis_moves(path):
    import csv
    if not os.path.exists(path):
        return {}
    with open(path) as f:
        return {r['id']: int(r['moves']) for r in csv.DictReader(f) if r['moves']}

def main():
    import argparse, math
    ap = argparse.ArgumentParser()
    ap.add_argument('inputs', nargs='+')
    ap.add_argument('-o', '--output', default='src/gen/levels.h',
                    help='header path; data goes to the matching .c file')
    ap.add_argument('--layout', help='chapter layout file')
    ap.add_argument('--analysis', default=os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'data', 'analysis.csv'))
    ap.add_argument('--chapter-size', type=int, default=10)
    ap.add_argument('--unlock-ratio', type=float, default=0.7,
                    help='fraction of a chapter to clear to open the next one')
    args = ap.parse_args()

    # Every level of every input file, keyed by id
    pool, order, skipped = {}, [], []
    for path in args.inputs:
        tag = file_tag(path)
        metas = read_meta(path)
        for n, rows in enumerate(parse_levels(path), 1):
            lid = f'{tag}#{n}'
            result = convert_grid(rows)
            if result:
                pool[lid] = (result, metas[n - 1] if n - 1 < len(metas) else {})
                order.append(lid)
            else:
                skipped.append(f"{lid} ({max(len(r) for r in rows)}x{len(rows)})")

    if args.layout:
        chapters = read_layout(args.layout)
        missing = [l for _, ids in chapters for l in ids if l not in pool]
        assert not missing, f'layout references unknown/oversized levels: {missing}'
        used = [l for _, ids in chapters for l in ids]
        dup = {l for l in used if used.count(l) > 1}
        assert not dup, f'levels used twice: {sorted(dup)}'
    else:
        chapters = [(f'CHAPTER {i // args.chapter_size + 1}', order[i:i + args.chapter_size])
                    for i in range(0, len(order), args.chapter_size)]
        for s in skipped:
            print(f"  skipped: {s}", file=sys.stderr)

    analysis = read_analysis_moves(args.analysis)
    levels, pars, ids, notes = [], [], [], []
    for _, lids in chapters:
        for lid in lids:
            result, meta = pool[lid]
            par = int(meta['Limit']) if meta.get('Limit', '').isdigit() else analysis.get(lid, 0)
            levels.append(result); pars.append(par); ids.append(lid)
            note = meta.get('Note', '').upper()
            assert len(note) <= 30 and all(32 <= ord(c) < 96 for c in note), f'bad note for {lid}: {note}'
            notes.append(note)

    n = len(levels)
    assert n <= 255, 'level index must fit in u8'
    starts, st = [], 0
    for _, lids in chapters:
        starts.append(st); st += len(lids)
    sizes = [len(lids) for _, lids in chapters]
    max_size = max(sizes)
    assert max_size <= 15, 'select screen shows at most 15 levels per chapter'
    pws = [chapter_password(c) for c in range(len(chapters))]
    assert len(set(pws)) == len(pws), 'password collision'
    no_par = [ids[i] for i in range(n) if not pars[i]]
    if no_par:
        print(f"  no PAR for: {', '.join(no_par)} (run tools/analyze.py)", file=sys.stderr)

    offsets, data_parts, offset = [], [], 0
    for i, (w, h, px, py, boxes, grid) in enumerate(levels):
        entry = [w, h, px, py, boxes] + pack_nibbles(w, h, grid)
        offsets.append(offset)
        offset += len(entry)
        data_parts.append((i, entry))

    hdr = ["// Auto-generated by tools/map2c.py - do not edit",
           "#ifndef LEVELS_H", "#define LEVELS_H", "",
           f"#define LEVEL_COUNT    {n}",
           f"#define CHAPTER_COUNT  {len(chapters)}",
           f"#define CHAPTER_MAX    {max_size}   // most levels in one chapter", "",
           f"#define LEVEL_BANK     {LEVEL_BANK}   // PRG bank of g_level_data/g_level_offsets",
           f"#define LEVEL_MAX_BYTES {5 + (MAX_W * MAX_H + 1) // 2}  // largest possible record", "",
           "// In LEVEL_BANK: only valid while that bank is mapped at $A000 (bank_copy)",
           "// Level record: w, h, px, py, boxes, then w*h nibbles (low nibble first)",
           "extern const u8  g_level_data[];",
           "extern const u16 g_level_offsets[LEVEL_COUNT];", "",
           "extern const u16 g_level_par[LEVEL_COUNT];        // 0 = no par",
           "extern const u8  g_chapter_start[CHAPTER_COUNT];",
           "extern const u8  g_chapter_size[CHAPTER_COUNT];",
           "extern const u8  g_chapter_need[CHAPTER_COUNT];   // clears to open next",
           "extern const u8  g_chapter_pw[CHAPTER_COUNT][4];",
           "extern const c8* const g_chapter_name[CHAPTER_COUNT];",
           "extern const c8* const g_level_note[LEVEL_COUNT];  // hint shown in play, or 0", "",
           "#endif", ""]

    src = ["// Auto-generated by tools/map2c.py - do not edit",
           '#include "nes.h"', '#include "levels.h"', "",
           f'#pragma rodata-name (push, "BANK{LEVEL_BANK:02d}")',
           "const u8 g_level_data[] = {"]
    for i, entry in data_parts:
        w, h = levels[i][0], levels[i][1]
        src.append(f"    /* {i:3} {ids[i]:>5} {w}x{h} */ " + ', '.join(f'0x{b:02X}' for b in entry) + ",")
    src += ["};", "", "const u16 g_level_offsets[LEVEL_COUNT] = {"]
    for j in range(0, n, 8):
        src.append("    " + ", ".join(str(o) for o in offsets[j:j+8]) + ",")
    src += ["};", "#pragma rodata-name (pop)", "", "const u16 g_level_par[LEVEL_COUNT] = {"]
    for j in range(0, n, 10):
        src.append("    " + ", ".join(str(p) for p in pars[j:j+10]) + ",")
    src += ["};", ""]
    src.append("const u8 g_chapter_start[CHAPTER_COUNT] = { " + ", ".join(map(str, starts)) + " };")
    src.append("const u8 g_chapter_size[CHAPTER_COUNT] = { " + ", ".join(map(str, sizes)) + " };")
    src.append("const u8 g_chapter_need[CHAPTER_COUNT] = { " +
               ", ".join(str(math.ceil(sz * args.unlock_ratio)) for sz in sizes) + " };")
    src.append("const u8 g_chapter_pw[CHAPTER_COUNT][4] = {")
    for c, pw in enumerate(pws):
        src.append(f"    {{ '{pw[0]}', '{pw[1]}', '{pw[2]}', '{pw[3]}' }},  // chapter {c+1}")
    src += ["};", "", "const c8* const g_chapter_name[CHAPTER_COUNT] = {"]
    for name, _ in chapters:
        src.append(f'    "{name}",')
    src += ["};", ""]
    for i, note in enumerate(notes):
        if note:
            src.append(f'static const c8 s_note{i}[] = "{note}";')
    src.append("const c8* const g_level_note[LEVEL_COUNT] = {")
    for j in range(0, n, 8):
        src.append("    " + ", ".join(f"s_note{i}" if notes[i] else "0" for i in range(j, min(n, j + 8))) + ",")
    src += ["};", ""]

    out_h = args.output
    out_c = os.path.splitext(out_h)[0] + '.c'
    os.makedirs(os.path.dirname(out_h) or '.', exist_ok=True)
    with open(out_h, 'w') as f:
        f.write('\n'.join(hdr) + '\n')
    with open(out_c, 'w') as f:
        f.write('\n'.join(src) + '\n')

    print(f"Written {out_h} + {out_c}: {n} levels, {len(chapters)} chapters, "
          f"{offset} bytes", file=sys.stderr)

if __name__ == '__main__':
    main()
