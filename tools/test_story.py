#!/usr/bin/env python3
"""test_story.py - play every story scene headless and check the text box

Enters the hidden code, opens STORY MODE > WATCH ALL and pages through all
13 scenes. Every page is compared pixel by pixel with the same page drawn
in Python from the generated glyph data (src/gen/story_data.c): speaker
name and text lines must be exactly where story.c puts them. The picture
above must match its src/gen/ill/*.bin rendered in Python (this also checks
the MMC3 IRQ split lands exactly on its row). Then the
credits must come up and the game must return to the STORY MODE menu with
the C stack where it was (cc65 miscompiles have broken it before).

  test_story.py [--shots DIR]   also save a PNG of the first page of each scene
"""
import os, re, sys
import numpy as np
from cynes import NES

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BTN = {'a': 0x80, 'b': 0x40, 'start': 0x10, 'up': 0x08, 'down': 0x04,
       'left': 0x02, 'right': 0x01}
GLYPH_ROWS = 13
BOX_X, NAME_Y, TEXT_Y = 16, 21 * 8 + 1, 23 * 8 + 1   # glyph row 0 is 1 px below the tile row
BOX = (21 * 8, 27 * 8, 16, 240)                     # y0, y1, x0, x1 compared (prompt mark at x 240+)
fails = 0


def check(name, ok, detail=''):
    global fails
    print(f"  {'ok  ' if ok else 'FAIL'} {name}" + (f'  ({detail})' if detail and not ok else ''))
    fails += not ok


def c_array(text, name):
    m = re.search(re.escape(name) + r'\s*\[[^\]]*\]\s*=\s*\{(.*?)\};', text, re.S)
    return [int(x, 0) for x in re.findall(r'0x[0-9A-Fa-f]+|\d+', m.group(1))]


DATA = open(os.path.join(ROOT, 'src', 'gen', 'story_data.c')).read()
BITS = c_array(DATA, 'g_glyph_bits')
WIDTH = c_array(DATA, 'g_glyph_width')
CODE = c_array(DATA, 'g_scene_code')
OFFS = c_array(DATA, 'g_scene_offset')


def pages(scene):
    """[(name glyphs, [line glyphs], illustration index)] of a scene"""
    pc, out, ill = OFFS[scene], [], None

    def code():
        nonlocal pc
        b = CODE[pc]
        pc += 1
        if 0xE0 <= b < 0xF0:
            b = (b & 0x0F) << 8 | CODE[pc]
            pc += 1
            return b
        return 0x10000 | b if b >= 0xF0 else b
    while True:
        op = code()
        if op == 0x100FD:
            return out
        if op == 0x100F1:
            ill = CODE[pc]
        if op in (0x100F0, 0x100F1):
            pc += 1
        elif op == 0x100F2:
            name, lines, cur = [], [], []
            while (c := code()) != 0x100FE:
                name.append(c)
            while (c := code()) != 0x100FF:
                if c == 0x100FE:
                    lines.append(cur)
                    cur = []
                else:
                    cur.append(c)
            out.append((name, lines, ill))


def render(page):
    """Expected lit-pixel mask of the text box (240 x 256 screen)"""
    m = np.zeros((240, 256), bool)

    def text(glyphs, x, y):
        for g in glyphs:
            for r in range(GLYPH_ROWS):
                row = BITS[g * 26 + r * 2] << 8 | BITS[g * 26 + r * 2 + 1]
                for b in range(16):
                    if row & (0x8000 >> b):
                        m[y + r, x + b] = True
            x += WIDTH[g]
    name, lines, _ = page
    text(name, BOX_X, NAME_Y)
    for k, l in enumerate(lines):
        text(l, BOX_X, TEXT_Y + 16 * k)
    y0, y1, x0, x1 = BOX
    return m[y0:y1, x0:x1]


def ill_images():
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import ill2nes
    names = ill2nes.ill_names()
    return [np.asarray(ill2nes.preview_of(open(os.path.join(ROOT, 'src', 'gen', 'ill', n + '.bin'), 'rb').read()))
            for n in names]


def main():
    ills = ill_images()
    shots = sys.argv[sys.argv.index('--shots') + 1] if '--shots' in sys.argv else None
    lbl = {}
    for line in open(os.path.join(ROOT, 'build', 'balkoban.lbl')):
        _, a, n = line.split()
        lbl[n.lstrip('.')] = int(a, 16)
    nes = NES(os.path.join(ROOT, 'build', 'balkoban.nes'))
    frame = [None]

    def wait(n, pad=0):
        nes.controller = pad
        for _ in range(n):
            frame[0] = nes.step()
        assert not nes.has_crashed, 'CPU crashed'

    def press(b):
        wait(2, BTN[b])
        wait(8)

    def sp():
        return nes[2] | nes[3] << 8

    print('Story mode, every page of every scene:')
    wait(40)
    for b in ('up', 'up', 'down', 'down', 'left', 'right', 'left', 'right'):
        press(b)
    for _ in range(3):
        press('down')
    press('a')                                   # STORY MODE
    wait(30)
    sp_menu = sp()
    press('a')                                   # WATCH ALL
    bad, badpic, npages = [], [], 0
    for scene in range(13):
        for p, page in enumerate(pages(scene)):
            wait(200)                            # fades, card, typing (2 frames per glyph)
            y0, y1, x0, x1 = BOX
            got = frame[0][y0:y1, x0:x1].max(axis=2) > 40
            want = render(page)
            if (got != want).any():
                ys, xs = np.nonzero(got != want)
                bad.append(f'scene {scene} page {p + 1}: {len(ys)} px differ near ({xs[0] + x0},{ys[0] + y0})')
            pic = frame[0][16:160].astype(int)
            if np.abs(pic - ills[page[2]]).sum(2).max() > 30:
                badpic.append(f'scene {scene} page {p + 1} (ill {page[2]})')
            if shots and p == 0:
                from PIL import Image
                os.makedirs(shots, exist_ok=True)
                Image.fromarray(frame[0]).save(os.path.join(shots, f'story{scene:02d}.png'))
            npages += 1
            press('a')
    check(f'{npages} pages drawn exactly like the Python reference', not bad, '; '.join(bad[:3]))
    check(f'picture above every page matches its data ({len(ills)} illustrations)', not badpic, '; '.join(badpic[:3]))
    wait(150)
    img = frame[0]
    check('credits after the ending', img[3 * 8:5 * 8].max() > 40)      # THE END letters
    press('a')
    wait(60)
    check('back in STORY MODE, C stack balanced', nes[lbl['_g_story_next']] == 0xFF and sp() == sp_menu,
          f'sp {sp():04X} vs {sp_menu:04X}')

    print('Story from the game (prologue before chapter 1, B skips):')
    nes = NES(os.path.join(ROOT, 'build', 'balkoban.nes'))
    wait(40)
    press('start')                               # START: prologue first
    wait(120)
    check('prologue text on screen', frame[0][TEXT_Y:TEXT_Y + 13, 16:240].max() > 40)
    press('b')
    wait(80)
    lv = nes[lbl['_g_cur_chapter']]
    press('a')                                   # select screen: play level 1
    wait(40)
    check('B leaves the prologue for the level select', nes[lbl['_g_cur_level']] == 0 and lv == 0)

    print('PASS' if not fails else f'{fails} FAILED')
    sys.exit(1 if fails else 0)


if __name__ == '__main__':
    main()
