#!/usr/bin/env python3
"""story2nes.py - story script -> NES data (text only; illustrations: stage 7)

Reads data/story/script.txt (synced from the MSX repo; format at the top of
that file) and the Galmuri11 pixel font, and writes src/gen/story.h and
src/gen/story.c.

Text is drawn at run time with the MSX glyphs, variable width: story.c ORs
each glyph into a RAM copy of the text box tiles and uploads the tiles it
touched to CHR-RAM. A glyph is 16 px wide x GLYPH_ROWS rows, 2 bytes per row.

Scene byte code (same as the MSX version's tools/story2c.py):
  F0 s      play song s (SONG_xxx)
  F1 i      show illustration i
  F2        start a page: speaker name glyphs follow, ended by FE
  FE        end of the name / end of a text line
  FF        end of page (wait for a button)
  FD        end of scene
  00..DF    glyph id
  E0..EF n  glyph id ((b & 0x0F) << 8) | n
Scene titles (shown on the placeholder card) are glyph strings ended by FD.

Banks: glyph bitmaps in STORY_GLYPH_BANK, scene code + titles in
STORY_CODE_BANK (both mapped at $A000 only while copied).
"""
import os, re, sys, argparse
from collections import Counter

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPT = os.path.join(ROOT, 'data', 'story', 'script.txt')
FONT = os.path.join(ROOT, 'data', 'story', 'font', 'Galmuri11.bdf')
MUSIC_H = os.path.join(ROOT, 'src', 'gen', 'music.h')

GLYPH_BANK, CODE_BANK = 9, 11
BANK_SIZE = 8192
ASCENT, GLYPH_ROWS = 11, 13
MAX_LINES = 2          # NES: 256x144 illustration leaves room for two lines
# Widths in tiles of the text box regions (must match story.c)
TEXT_TILES, NAME_TILES, TITLE_TILES = 28, 10, 16
SCENE_KEYS = [str(i) for i in range(12)] + ['END']


def load_bdf(path, wanted):
    """{char: (dwidth, [13 row bits, MSB = leftmost of 16])}"""
    glyphs, cur = {}, None
    with open(path, encoding='utf-8', errors='replace') as f:
        lines = iter(f)
        for line in lines:
            if line.startswith('ENCODING '):
                code = int(line.split()[1])
                cur = {'ch': chr(code) if code >= 0 else None}
            elif cur is None:
                continue
            elif line.startswith('DWIDTH '):
                cur['dw'] = int(line.split()[1])
            elif line.startswith('BBX '):
                cur['bbx'] = tuple(int(v) for v in line.split()[1:5])
            elif line.startswith('BITMAP'):
                w, h, xo, yo = cur['bbx']
                rows = [int(next(lines).strip() or '0', 16) for _ in range(h)]
                if cur['ch'] in wanted:
                    nbytes = (w + 7) // 8
                    cell = [0] * GLYPH_ROWS
                    top = ASCENT - (yo + h)
                    for r, bits in enumerate(rows):
                        y = top + r
                        if not bits:
                            continue
                        if not 0 <= y < GLYPH_ROWS:
                            sys.exit(f'story2nes: glyph {cur["ch"]!r} does not fit the {GLYPH_ROWS}-row cell')
                        bits = (bits << (16 - nbytes * 8)) >> max(xo, 0)
                        if bits >> 16 or bits & ((1 << (16 - cur['dw'])) - 1):
                            sys.exit(f'story2nes: glyph {cur["ch"]!r} is wider than its advance')
                        cell[y] = bits
                    glyphs[cur['ch']] = (cur['dw'], cell)
                cur = None
    missing = [c for c in wanted if c not in glyphs]
    if missing:
        sys.exit(f'story2nes: font has no glyph for {"".join(missing)!r}')
    return glyphs


def song_ids():
    ids = {}
    for line in open(MUSIC_H):
        m = re.match(r'#define SONG_(\w+)\s+(\d+)', line)
        if m and m.group(1) != 'COUNT':
            ids[m.group(1).lower()] = int(m.group(2))
    return ids


def parse_script(path):
    """[(key, title, [items])], item = ('bgm', name) | ('ill', name) | ('page', speaker, [lines])"""
    scenes, page = [], None

    def flush():
        nonlocal page
        if page and page[2]:
            scenes[-1][2].append(page)
        page = None
    for n, raw in enumerate(open(path, encoding='utf-8'), 1):
        line = raw.rstrip()
        where = f'{os.path.basename(path)}:{n}'
        if line.startswith('#'):
            continue
        if line.startswith('=='):
            flush()
            m = re.match(r'==\s+(\S+)\s+(.*)', line)
            if not m or m.group(1) not in SCENE_KEYS:
                sys.exit(f'{where}: bad scene header')
            scenes.append((m.group(1), m.group(2).strip(), []))
            continue
        if not scenes:
            if line.strip():
                sys.exit(f'{where}: text before the first scene')
            continue
        if line.startswith('@'):
            flush()
            cmd, _, arg = line[1:].partition(' ')
            if cmd not in ('bgm', 'ill') or not arg.strip():
                sys.exit(f'{where}: unknown command {line!r}')
            scenes[-1][2].append((cmd, arg.strip()))
            continue
        if not line.strip():
            flush()
            continue
        if page is None:
            page = ['page', '', []]
            if line.endswith(':') and len(line) < 12:
                page[1] = line[:-1].strip()
                continue
        page[2].append(line)
        if len(page[2]) > MAX_LINES:
            sys.exit(f'{where}: more than {MAX_LINES} lines on one page')
    flush()
    keys = [s[0] for s in scenes]
    if keys != SCENE_KEYS:
        sys.exit('story2nes: every scene must appear once, in order')
    return scenes


def c_bytes(name, data, per_line=24):
    out = [f'const u8 {name}[{len(data)}] = {{']
    for i in range(0, len(data), per_line):
        out.append('    ' + ','.join(f'0x{b:02X}' for b in data[i:i + per_line]) + ',')
    out.append('};')
    return '\n'.join(out)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('-o', default=os.path.join(ROOT, 'src', 'gen', 'story.h'))
    args = ap.parse_args()

    scenes = parse_script(SCRIPT)
    songs = song_ids()
    freq = Counter()
    for _, title, items in scenes:
        freq.update(title)
        for it in items:
            if it[0] == 'page':
                freq.update(it[1])
                for l in it[2]:
                    freq.update(l)
    chars = [c for c, _ in freq.most_common()]     # frequent first: 1-byte codes
    glyphs = load_bdf(FONT, set(chars))
    gid = {c: i for i, c in enumerate(chars)}

    def enc(s):
        out = bytearray()
        for c in s:
            g = gid[c]
            out += bytes((g,)) if g < 0xE0 else bytes((0xE0 | g >> 8, g & 0xFF))
        return out

    def check_width(s, tiles, what):
        w = sum(glyphs[c][0] for c in s)
        if w > tiles * 8:
            sys.exit(f'story2nes: {what} too wide ({w} > {tiles * 8} px): {s}')

    ill_names, code_all, offsets, titles, title_off = [], bytearray(), [], bytearray(), []
    for key, title, items in scenes:
        check_width(title, TITLE_TILES, f'scene {key} title')
        title_off.append(len(titles))
        titles += enc(title) + b'\xFD'
        offsets.append(len(code_all))
        code = bytearray()
        for it in items:
            if it[0] == 'bgm':
                if it[1] not in songs:
                    sys.exit(f'story2nes: scene {key}: no song "{it[1]}"')
                code += bytes((0xF0, songs[it[1]]))
            elif it[0] == 'ill':
                if it[1] not in ill_names:
                    ill_names.append(it[1])
                code += bytes((0xF1, ill_names.index(it[1])))
            else:
                _, speaker, lines = it
                check_width(speaker, NAME_TILES, f'scene {key} speaker')
                code += b'\xF2' + enc(speaker) + b'\xFE'
                for l in lines:
                    check_width(l, TEXT_TILES, f'scene {key} line')
                    code += enc(l) + b'\xFE'
                code.append(0xFF)
        code.append(0xFD)
        code_all += code
    sizes = [b - a for a, b in zip(offsets, offsets[1:] + [len(code_all)])]

    bits = bytearray()
    for c in chars:
        for row in glyphs[c][1]:
            bits += bytes((row >> 8, row & 0xFF))
    if len(bits) > BANK_SIZE:
        sys.exit(f'story2nes: glyphs overflow bank {GLYPH_BANK} ({len(bits)} bytes)')
    if len(code_all) + len(titles) > BANK_SIZE:
        sys.exit(f'story2nes: scene code overflows bank {CODE_BANK}')

    hdr = '// Auto-generated by tools/story2nes.py from data/story - do not edit\n'
    out_h = args.o
    out_c = out_h[:-2] + '_data.c'
    with open(out_h, 'w') as f:
        f.write(hdr + '#ifndef STORY_H\n#define STORY_H\n\n')
        f.write(f'#define STORY_GLYPH_BANK {GLYPH_BANK}\n#define STORY_CODE_BANK  {CODE_BANK}\n')
        f.write(f'#define SCENE_COUNT      {len(scenes)}\n')
        f.write(f'#define SCENE_MAX_BYTES  {max(sizes)}\n')
        f.write(f'#define GLYPH_COUNT      {len(chars)}\n#define GLYPH_ROWS       {GLYPH_ROWS}\n')
        f.write(f'#define ILL_COUNT        {len(ill_names)}\n')
        f.write(f'#define STORY_TEXT_TILES {TEXT_TILES}\n#define STORY_NAME_TILES {NAME_TILES}\n'
                f'#define STORY_TITLE_TILES {TITLE_TILES}\n\n')
        f.write('extern const u8 g_glyph_bits[];      // bank STORY_GLYPH_BANK, GLYPH_ROWS x 2 per glyph\n')
        f.write('extern const u8 g_scene_code[];      // bank STORY_CODE_BANK\n')
        f.write('extern const u8 g_scene_titles[];    // bank STORY_CODE_BANK, FD-terminated\n')
        f.write('extern const u16 g_scene_offset[SCENE_COUNT];\n')
        f.write('extern const u16 g_scene_size[SCENE_COUNT];\n')
        f.write('extern const u8 g_scene_title_off[SCENE_COUNT];\n')
        f.write('extern const u8 g_glyph_width[GLYPH_COUNT];\n')
        f.write('extern const c8* const g_ill_name[ILL_COUNT];\n\n#endif\n')
    if len(titles) > 255:
        sys.exit('story2nes: scene titles too long for u8 offsets')
    with open(out_c, 'w') as f:
        f.write(hdr + '// Glyphs: Galmuri11 by Lee Minseo (SIL Open Font License 1.1)\n'
                '#include "nes.h"\n#include "story.h"\n\n')
        f.write(f'#pragma rodata-name ("BANK{GLYPH_BANK:02d}")\n')
        f.write(c_bytes('g_glyph_bits', bits) + '\n\n')
        f.write(f'#pragma rodata-name ("BANK{CODE_BANK:02d}")\n')
        f.write(c_bytes('g_scene_code', code_all) + '\n\n')
        f.write(c_bytes('g_scene_titles', titles) + '\n\n')
        f.write('#pragma rodata-name ("BANK04")   // with story.c\n')
        f.write('const u16 g_scene_offset[SCENE_COUNT] = { ' + ', '.join(map(str, offsets)) + ' };\n')
        f.write('const u16 g_scene_size[SCENE_COUNT] = { ' + ', '.join(map(str, sizes)) + ' };\n')
        f.write('const u8 g_scene_title_off[SCENE_COUNT] = { ' + ', '.join(map(str, title_off)) + ' };\n')
        widths = [glyphs[c][0] for c in chars]
        f.write('const u8 g_glyph_width[GLYPH_COUNT] = {\n')
        for i in range(0, len(widths), 32):
            f.write('    ' + ', '.join(map(str, widths[i:i + 32])) + ',\n')
        f.write('};\n')
        f.write('const c8* const g_ill_name[ILL_COUNT] = { ' +
                ', '.join(f'"{n.upper()}"' for n in ill_names) + ' };\n')
    print(f'Written {out_h} + story_data.c: {len(scenes)} scenes, {len(code_all)} bytes of script, '
          f'{len(chars)} glyphs ({len(bits)} bytes), {len(ill_names)} illustrations')


if __name__ == '__main__':
    main()
