#!/usr/bin/env python3
"""test_menus.py - drive the menus headless (cynes) and check the results

Checks game RAM through the linker labels (build/balkoban.lbl) and a few
screen pixels: title logo, hidden code (flag + penguin), password entry
(chapter 3), level select cursor -> play the right level, back to select.
"""
import os, sys
from cynes import NES

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BTN = {'a': 0x80, 'b': 0x40, 'select': 0x20, 'start': 0x10,
       'up': 0x08, 'down': 0x04, 'left': 0x02, 'right': 0x01}
PW_ALPHA = 'BCDFGHJKLMNPQRSTVWXZ'
fails = 0


def labels():
    out = {}
    for line in open(os.path.join(ROOT, 'build', 'balkoban.lbl')):
        _, addr, name = line.split()
        out[name.lstrip('.')] = int(addr, 16)
    return out


LBL = labels()


class Game:
    def __init__(self):
        self.nes = NES(os.path.join(ROOT, 'build', 'balkoban.nes'))
        self.frame = self.nes.step()

    def wait(self, n, pad=0):
        self.nes.controller = pad
        for _ in range(n):
            self.frame = self.nes.step()
        assert not self.nes.has_crashed, 'CPU crashed'

    def press(self, *names):
        self.wait(2, sum(BTN[n] for n in names))
        self.wait(8)

    def ram(self, name):
        return self.nes[LBL['_' + name]]

    def has_colour(self, rgb, x0, y0, x1, y1):
        f = self.frame
        return any(tuple(int(v) for v in f[y, x]) == rgb
                   for y in range(y0, y1) for x in range(x0, x1))


def check(name, ok, detail=''):
    global fails
    print(f"  {'ok  ' if ok else 'FAIL'} {name}" + (f'  ({detail})' if detail and not ok else ''))
    fails += not ok


def chapter_pw(c):
    import re
    src = open(os.path.join(ROOT, 'src', 'gen', 'levels.c')).read()
    rows = re.findall(r"\{ '(.)', '(.)', '(.)', '(.)' \}", src)
    return ''.join(rows[c])


def main():
    YELLOW, SLATE = (204, 210, 120), (48, 50, 236)

    print('Title + hidden code:')
    g = Game()
    g.wait(40)
    check('logo drawn (yellow pixels in rows 40-56)', g.has_colour(YELLOW, 60, 40, 200, 56))
    check('no penguin before the code', not g.has_colour(SLATE, 196, 36, 220, 60))
    for b in ('up', 'up', 'down', 'down', 'left', 'right', 'left', 'right'):
        g.press(b)
    g.wait(2)
    check('g_cheat set', g.ram('g_cheat') == 1)
    check('penguin shown', g.has_colour(SLATE, 196, 36, 220, 60))

    print('Password (chapter 3):')
    g = Game()
    g.wait(40)
    g.press('down')
    g.press('a')
    pw = chapter_pw(2)
    for i, ch in enumerate(pw):
        for _ in range(PW_ALPHA.index(ch)):
            g.press('up')
        if i < 3:
            g.press('right')
    g.press('a')
    g.wait(80)
    check(f'password {pw} -> g_cur_chapter 2', g.ram('g_cur_chapter') == 2, g.ram('g_cur_chapter'))
    check('chapter 3 unlocked', g.ram('g_unlocked') == 3, g.ram('g_unlocked'))
    g.press('b')
    g.wait(20)

    print('Level select -> play:')
    g = Game()
    g.wait(40)
    g.press('start')
    g.wait(60)                                   # first START plays the prologue
    g.press('b')                                 # B skips it
    g.wait(60)
    check('START opens chapter 1', g.ram('g_cur_chapter') == 0)
    g.press('right')
    g.press('right')
    g.press('down')
    g.press('a')
    g.wait(20)
    check('cursor right, right, down + A plays level 8', g.ram('g_cur_level') == 7, g.ram('g_cur_level'))
    check('girl plays even-numbered levels (sprite palette)', g.has_colour((236, 88, 180), 0, 16, 256, 208))
    g.press('b')
    g.wait(20)
    check('B returns with level 8 kept', g.ram('g_cur_level') == 7)

    print('PASS' if not fails else f'{fails} FAILED')
    sys.exit(1 if fails else 0)


if __name__ == '__main__':
    main()
