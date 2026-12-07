#!/usr/bin/env python3
"""
gfx2nes.py - PNG assets -> NES CHR data (src/gen/gfx.h + gfx.c)

  tools/.venv/bin/python tools/gfx2nes.py [--preview build/gfx_preview.png]

Inputs
  ../balkoban/tiles/...   tileset + character sheet (not in git in either repo:
                          the tileset license forbids redistribution; set
                          $BALKOBAN_MSX if the MSX repo is elsewhere)
  art/font8.txt           8x8 font, ASCII 32-95 (C-BIOS)

Background (pattern table $0000), same layout as the MSX version:
  tiles 0..27   game metatiles, tile t = t*4 + quadrant (TL, TR, BL, BR)
  32..95        font, colour 1 (white)      160..223  font, colour 2 (yellow)
  224..255      big title letters (built at run time from the font)
  The font is stored 1 bpp (g_font) and expanded to CHR at run time.

Background palettes (one per 16x16 area, backdrop = black):
  P0 walls       P1 grass floor (recoloured per chapter)
  P2 crate       P3 text, goal pad, done crate (white, yellow, orange)

Sprites (pattern table $1000, 8x16 mode: sprite k = tiles 2k, 2k+1):
  each character: 4 dirs x 3 frames x 2 layers x 2 halves = 48 sprites
  (layer A = the 3 most common colours, layer B = the rest; they never
  overlap, so a player is 4 hardware sprites with 2 palettes)
  then the sliding crate (2 sprites) and the title penguin (2 sprites)
"""
import os, sys, argparse
from collections import Counter
from PIL import Image

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MSX = os.environ.get('BALKOBAN_MSX', os.path.join(os.path.dirname(ROOT), 'balkoban'))
TILESET = os.path.join(MSX, 'tiles', 'Sokoban - Free TIleset', 'tileset.png')
CHARSET = os.path.join(MSX, 'tiles', '16x16-RPG-characters', 'sprites', 'old-style', '01-generic.png')
FONT = os.path.join(ROOT, 'art', 'font8.txt')

# NES 2C02 palette (as rendered by FCEUX/cynes), index -> RGB
NES_RGB = [
    (84, 84, 84), (0, 30, 116), (8, 16, 144), (48, 0, 136), (68, 0, 100), (92, 0, 48), (84, 4, 0), (60, 24, 0),
    (32, 42, 0), (8, 58, 0), (0, 64, 0), (0, 60, 0), (0, 50, 60), (0, 0, 0), (0, 0, 0), (0, 0, 0),
    (152, 150, 152), (8, 76, 196), (48, 50, 236), (92, 30, 228), (136, 20, 176), (160, 20, 100), (152, 34, 32), (120, 60, 0),
    (84, 90, 0), (40, 114, 0), (8, 124, 0), (0, 118, 40), (0, 102, 120), (0, 0, 0), (0, 0, 0), (0, 0, 0),
    (236, 238, 236), (76, 154, 236), (120, 124, 236), (176, 98, 236), (228, 84, 236), (236, 88, 180), (236, 106, 100), (212, 136, 32),
    (160, 170, 0), (116, 196, 0), (76, 208, 32), (56, 204, 108), (56, 180, 204), (60, 60, 60), (0, 0, 0), (0, 0, 0),
    (236, 238, 236), (168, 204, 236), (188, 188, 236), (212, 178, 236), (236, 174, 236), (236, 174, 212), (236, 180, 176), (228, 196, 144),
    (204, 210, 120), (180, 222, 120), (168, 226, 144), (152, 226, 180), (160, 214, 228), (160, 162, 160), (0, 0, 0), (0, 0, 0),
]
BLACK = 0x0F

# Background palettes: 3 NES colours each (colour 0 = backdrop black)
BG_PAL = [
    [0x2D, 0x00, 0x10],   # P0 walls: dark, mid, light grey
    [0x09, 0x19, 0x29],   # P1 grass: shadow, base, highlight (rewritten per chapter)
    [0x07, 0x17, 0x27],   # P2 crate: dark brown, brown, orange
    [0x30, 0x38, 0x27],   # P3 text: white, yellow, orange (big letters, done crate)
]
PAL_TEXT = 3

# Floor themes (P1), cycled per chapter like the MSX version
FLOOR_THEMES = [
    ('MEADOW', [0x09, 0x19, 0x29]),
    ('NIGHT',  [0x01, 0x11, 0x21]),
    ('SNOW',   [0x2C, 0x3C, 0x30]),
    ('MOSS',   [0x0B, 0x1B, 0x2B]),
    ('DUSK',   [0x04, 0x14, 0x24]),
    ('SAND',   [0x17, 0x37, 0x30]),
]

# Game tiles, order = TILE_xxx: (name, (row, col) in the tileset or None, palette, colour map)
# Colour map: 'lum' = by brightness (black / dark / mid / light), 'shade' = rank the
# tile's colours by brightness into 1..3, or a dict source '#rrggbb' -> palette index.
WALL_LUM = (60, 100, 140)                # luminance limits for index 0 | 1 | 2 | 3
CRATE_MAP = {'#000000': 0, '#341d27': 1, '#6a3931': 2, '#a54d34': 2, '#c16a2a': 3}
GOAL_MAP = {'#313543': 0, '#45465e': 0, '#575e6f': 0, '#757d90': 0,
            '#a54d34': 3, '#d78632': 3, '#f0a53b': 2}
DONE_MAP = {'#000000': 0, '#341d27': 3, '#6a3931': 2, '#a54d34': 2, '#c16a2a': 1}
TILES = [
    ('EMPTY',    None,   PAL_TEXT, None),
    ('WALL',     (0, 0), 0, 'lum'),
    ('BOX',      (4, 0), 2, CRATE_MAP),
    ('GOAL',     (1, 3), 3, GOAL_MAP),     # orange pad on black, shares the text palette
    ('BOX_GOAL', (4, 0), 3, DONE_MAP),     # done crate: orange/yellow/white
    ('FLOOR',    (1, 0), 1, 'shade'),
    ('WALL_TOP', (0, 2), 0, 'lum'),
]

CHARACTERS = [('BOY', 0, 0), ('GIRL', 6, 0)]   # name, first column, first row (16 px units)
DIR_ROWS = [2, 1, 3, 0]                       # game dirs right, left, up, down -> sheet row
FRAMES = 3
GFX_BANK = 7                                   # PRG bank for the CHR data (mapped at $A000)
SPR_CRATE = 96                                 # first sprite number after both characters
SPR_PENGUIN = SPR_CRATE + 2
CRATE_SPR_PAL = [0x07, 0x17, 0x27]             # sprite palette 2 = background P2

# Title penguin from the MSX version (video.c): 3 one-bit 16x16 layers
# (body, white, orange), each 16 rows of left byte then 16 rows of right byte
PENGUIN_LAYERS = [
    [0x03, 0x0F, 0x19, 0x19, 0x3E, 0x3C, 0x38, 0x70, 0xE0, 0xD0, 0x90, 0x10, 0x18, 0x0C, 0x00, 0x00,
     0xC0, 0xF0, 0x98, 0x98, 0x7C, 0x3C, 0x1C, 0x0E, 0x07, 0x0B, 0x09, 0x08, 0x18, 0x30, 0x00, 0x00],
    [0x00, 0x00, 0x06, 0x04, 0x00, 0x00, 0x07, 0x0F, 0x1F, 0x0F, 0x0F, 0x0F, 0x07, 0x03, 0x00, 0x00,
     0x00, 0x00, 0x60, 0x40, 0x00, 0x00, 0xE0, 0xF0, 0xF8, 0xF0, 0xF0, 0xF0, 0xE0, 0xC0, 0x00, 0x00],
    [0x00, 0x00, 0x00, 0x00, 0x01, 0x03, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x0E, 0x1E,
     0x00, 0x00, 0x00, 0x00, 0x80, 0xC0, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x70, 0x78],
]
PENGUIN_PAL = [0x12, 0x30, 0x27]               # slate blue, white, orange


def _lab(rgb):
    def lin(c):
        c /= 255
        return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4
    r, g, b = (lin(v) for v in rgb)
    x = (0.4124 * r + 0.3576 * g + 0.1805 * b) / 0.9505
    y = 0.2126 * r + 0.7152 * g + 0.0722 * b
    z = (0.0193 * r + 0.1192 * g + 0.9505 * b) / 1.089
    f = lambda t: t ** (1 / 3) if t > 0.008856 else 7.787 * t + 16 / 116
    fx, fy, fz = f(x), f(y), f(z)
    return (116 * fy - 16, 500 * (fx - fy), 200 * (fy - fz))


_LAB = {}


def dist(a, b):
    """Perceptual distance (CIELAB)."""
    la = _LAB.get(a) or _LAB.setdefault(a, _lab(a))
    lb = _LAB.get(b) or _LAB.setdefault(b, _lab(b))
    return sum((p - q) ** 2 for p, q in zip(la, lb))


def nearest_nes(rgb, exclude=()):
    if sum(rgb) < 120:
        return BLACK          # outlines and near-black shading
    best = None
    for i, c in enumerate(NES_RGB):
        if i in exclude or (i & 0x0F) >= 0x0D and i != BLACK:
            continue
        d = dist(rgb, c)
        if best is None or d < best[0]:
            best = (d, i)
    return best[1]


def crop16(im, r, c):
    return [[im.getpixel((c * 16 + x, r * 16 + y)) for x in range(16)] for y in range(16)]


def to_index(px, pal3):
    """16x16 RGBA -> 2-bit indices by nearest colour (0 = black backdrop)."""
    cols = [(0, 0, 0)] + [NES_RGB[i] for i in pal3]
    return [[min(range(4), key=lambda k: dist(p[:3], cols[k])) for p in row] for row in px]


def lum(p):
    return 0.3 * p[0] + 0.59 * p[1] + 0.11 * p[2]


def shade_index(px):
    """Grass: rank the source colours by brightness -> 1, 2, 3."""
    lums = sorted({sum(p[:3]) for row in px for p in row})
    rank = {l: min(3, 1 + i * 3 // len(lums)) for i, l in enumerate(lums)}
    return [[rank[sum(p[:3])] for p in row] for row in px]


def chr_tile(idx, ox, oy, h=8):
    """2bpp tile(s) from a 2-bit index grid; h=16 gives top then bottom tile."""
    out = []
    for ty in range(0, h, 8):
        p0, p1 = [], []
        for y in range(8):
            b0 = b1 = 0
            for x in range(8):
                v = idx[oy + ty + y][ox + x]
                b0 |= (v & 1) << (7 - x)
                b1 |= (v >> 1) << (7 - x)
            p0.append(b0)
            p1.append(b1)
        out += p0 + p1
    return out


def load_font():
    glyphs, cur = {}, None
    for line in open(FONT):
        line = line.rstrip('\n')
        if line.startswith('# ') or not line:
            continue
        if line.startswith('= '):
            cur = int(line.split()[1])
            glyphs[cur] = []
        else:
            glyphs[cur].append(sum(0x80 >> x for x, ch in enumerate(line) if ch == '#'))
    return [b for c in range(32, 96) for b in glyphs[c]]


def char_sprites(sheet, col0, row0):
    """Layer split + CHR for one character. Returns (chr bytes, palA, palB, frames idx)."""
    frames = [[crop16(sheet, row0 + DIR_ROWS[d], col0 + f) for f in range(FRAMES)] for d in range(4)]
    count = Counter()
    for d in range(4):
        for f in range(FRAMES):
            for row in frames[d][f]:
                for p in row:
                    if p[3] >= 128:
                        count[nearest_nes(p[:3])] += 1
    order = [c for c, _ in count.most_common()]
    assert len(order) <= 6, f'character uses {len(order)} NES colours, at most 6 fit'
    pal_a, pal_b = order[:3], order[3:6]
    pal_a += [BLACK] * (3 - len(pal_a))
    pal_b += [BLACK] * (3 - len(pal_b))
    chr_bytes, grids = [], []
    for d in range(4):
        for f in range(FRAMES):
            px = frames[d][f]
            la = [[0] * 16 for _ in range(16)]
            lb = [[0] * 16 for _ in range(16)]
            for y in range(16):
                for x in range(16):
                    p = px[y][x]
                    if p[3] < 128:
                        continue
                    n = nearest_nes(p[:3])
                    if n in pal_a[:len(order)]:
                        la[y][x] = pal_a.index(n) + 1
                    else:
                        lb[y][x] = pal_b.index(n) + 1
            for layer in (la, lb):
                chr_bytes += chr_tile(layer, 0, 0, 16) + chr_tile(layer, 8, 0, 16)
            grids.append((la, lb))
    return chr_bytes, pal_a, pal_b, grids


def penguin_grid():
    g = [[0] * 16 for _ in range(16)]
    for li, layer in enumerate(PENGUIN_LAYERS):
        for y in range(16):
            bits = layer[y] << 8 | layer[16 + y]
            for x in range(16):
                if bits & (0x8000 >> x):
                    g[y][x] = li + 1
    return g


def c_array(name, data, per_line=16):
    lines = [f'const u8 {name}[{len(data)}] = {{']
    for i in range(0, len(data), per_line):
        lines.append('    ' + ', '.join(f'0x{b:02X}' for b in data[i:i + per_line]) + ',')
    return '\n'.join(lines + ['};'])


def render(idx, pal4, transparent=None):
    img = Image.new('RGB', (len(idx[0]), len(idx)))
    for y, row in enumerate(idx):
        for x, v in enumerate(row):
            if v == 0 and transparent is not None:
                img.putpixel((x, y), transparent)
            else:
                img.putpixel((x, y), NES_RGB[pal4[v]])
    return img


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('-o', '--output', default=os.path.join(ROOT, 'src', 'gen', 'gfx.h'))
    ap.add_argument('--preview')
    args = ap.parse_args()

    tileset = Image.open(TILESET).convert('RGBA')
    sheet = Image.open(CHARSET).convert('RGBA')

    # --- background tiles
    tile_chr, tile_pal, tile_grids = [], [], []
    for name, pos, pal, mode in TILES:
        if pos is None:
            idx = [[0] * 16 for _ in range(16)]
        else:
            px = crop16(tileset, *pos)
            if mode == 'shade':
                idx = shade_index(px)
            elif mode == 'lum':
                idx = [[sum(lum(p) >= t for t in WALL_LUM) for p in row] for row in px]
            else:
                idx = [[mode['#%02x%02x%02x' % p[:3]] for p in row] for row in px]
        for oy, ox in ((0, 0), (0, 8), (8, 0), (8, 8)):
            tile_chr += chr_tile(idx, ox, oy)
        tile_pal.append(pal)
        tile_grids.append(idx)

    # --- sprites
    spr_chr, spr_pals, char_grids = [], [], []
    for name, c0, r0 in CHARACTERS:
        chr_bytes, pa, pb, grids = char_sprites(sheet, c0, r0)
        spr_chr += chr_bytes
        spr_pals.append((pa, pb))
        char_grids.append(grids)
        print(f'  {name}: layer A {[hex(c) for c in pa]}, layer B {[hex(c) for c in pb]}', file=sys.stderr)
    crate = tile_grids[2]                  # black margin = transparent
    peng = penguin_grid()
    for g in (crate, peng):
        spr_chr += chr_tile(g, 0, 0, 16) + chr_tile(g, 8, 0, 16)
    assert len(spr_chr) <= 4096

    font = load_font()

    bg_pal = []
    for p in BG_PAL:
        bg_pal += [BLACK] + p
    spr_pal_rows = []
    for pa, pb in spr_pals:
        spr_pal_rows.append([BLACK] + pa + [BLACK] + pb)

    hdr = ['// Auto-generated by tools/gfx2nes.py - do not edit',
           '// Tiles: "Sokoban - Free Tileset" by DANI MACCARI',
           '// Player: "16x16 RPG characters" by @route1rodent (CC BY-SA 3.0)',
           '// Font: C-BIOS (C-BIOS Association, BSD-style license)',
           '#ifndef GFX_H', '#define GFX_H', '',
           f'#define GFX_TILE_COUNT   {len(TILES)}',
           f'#define GFX_FRAMES       {FRAMES}',
           f'#define GFX_CHARS        {len(CHARACTERS)}   // ' + ', '.join(n for n, _, _ in CHARACTERS),
           f'#define PAL_TEXT         {PAL_TEXT}   // background palette of text areas',
           '#define PAL_FLOOR        1',
           f'#define FLOOR_THEMES     {len(FLOOR_THEMES)}',
           f'#define SPR_CRATE        {SPR_CRATE}  // sprite numbers (tiles 2k, 2k+1 at $1000)',
           f'#define SPR_PENGUIN      {SPR_PENGUIN}',
           '#define SPR_PER_CHAR     48   // ((dir*FRAMES + frame)*2 + layer)*2 + half',
           f'#define GFX_BANK         {GFX_BANK}    // g_tile_chr, g_font, g_spr_chr: map at $A000 first', '',
           'extern const u8 g_bg_pal[16];             // 4 background palettes',
           'extern const u8 g_spr_char_pal[GFX_CHARS][8];   // sprite palettes 0, 1 for a character',
           'extern const u8 g_spr_crate_pal[4];       // sprite palette 2',
           'extern const u8 g_spr_penguin_pal[4];     // sprite palette 3',
           'extern const u8 g_floor_theme[FLOOR_THEMES][3];',
           'extern const u8 g_tile_pal[GFX_TILE_COUNT];   // palette of each metatile',
           f'extern const u8 g_tile_chr[{len(tile_chr)}];   // tiles 0.., 16 bytes each',
           f'extern const u8 g_font[{len(font)}];       // ASCII 32-95, 1 bpp, 8 bytes each',
           f'extern const u8 g_spr_chr[{len(spr_chr)}];   // sprite tiles from $1000', '',
           '#endif', '']
    src = ['// Auto-generated by tools/gfx2nes.py - do not edit',
           '#include "nes.h"', '#include "gfx.h"', '',
           c_array('g_bg_pal', bg_pal), '',
           'const u8 g_spr_char_pal[GFX_CHARS][8] = {'] + [
           '    { ' + ', '.join(f'0x{b:02X}' for b in row) + ' },' for row in spr_pal_rows] + ['};', '',
           c_array('g_spr_crate_pal', [BLACK] + CRATE_SPR_PAL), '',
           c_array('g_spr_penguin_pal', [BLACK] + PENGUIN_PAL), '',
           'const u8 g_floor_theme[FLOOR_THEMES][3] = {'] + [
           f'    {{ 0x{t[0]:02X}, 0x{t[1]:02X}, 0x{t[2]:02X} }},  // {n}' for n, t in FLOOR_THEMES] + ['};', '',
           c_array('g_tile_pal', tile_pal), '',
           f'#pragma rodata-name (push, "BANK{GFX_BANK:02d}")',
           c_array('g_tile_chr', tile_chr), '',
           c_array('g_font', font), '',
           c_array('g_spr_chr', spr_chr),
           '#pragma rodata-name (pop)', '']
    os.makedirs(os.path.dirname(args.output), exist_ok=True)
    open(args.output, 'w').write('\n'.join(hdr))
    open(os.path.splitext(args.output)[0] + '.c', 'w').write('\n'.join(src))
    print(f'Written {args.output}: {len(TILES)} metatiles, sprites {len(spr_chr) // 16} tiles, '
          f'font {len(font) // 8} glyphs', file=sys.stderr)

    if args.preview:
        Z, G = 6, 18
        prev = Image.new('RGB', (G * 12, G * 6), (40, 40, 40))
        for i, (name, pos, pal, mode) in enumerate(TILES):
            if pos:
                src_img = Image.new('RGB', (16, 16))
                for y, row in enumerate(crop16(tileset, *pos)):
                    for x, p in enumerate(row):
                        src_img.putpixel((x, y), p[:3])
                prev.paste(src_img, (i * G, 0))
            prev.paste(render(tile_grids[i], [BLACK] + BG_PAL[pal]), (i * G, G))
        bg = NES_RGB[0x19]
        for ci, grids in enumerate(char_grids):
            pa, pb = spr_pals[ci]
            for k, (la, lb) in enumerate(grids):
                img = render(la, [BLACK] + pa, bg)
                over = render(lb, [BLACK] + pb, None)
                for y in range(16):
                    for x in range(16):
                        if lb[y][x]:
                            img.putpixel((x, y), over.getpixel((x, y)))
                prev.paste(img, (k * G, G * 2 + ci * G))
        prev.paste(render(crate, [BLACK] + CRATE_SPR_PAL, bg), (0, G * 4))
        prev.paste(render(peng, [BLACK] + PENGUIN_PAL, bg), (G, G * 4))
        for t, (n, cols) in enumerate(FLOOR_THEMES):
            prev.paste(render(tile_grids[5], [BLACK] + cols), ((t + 3) * G, G * 4))
        prev.resize((prev.width * Z, prev.height * Z), Image.NEAREST).save(args.preview)


if __name__ == '__main__':
    main()
