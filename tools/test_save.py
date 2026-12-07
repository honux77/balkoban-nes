#!/usr/bin/env python3
"""test_save.py - battery save across a power cycle (headless)

Plays the start of the game (prologue seen, level 1 cleared, chapter 2
opened), copies the save page $6000-$60FF out of PRG-RAM, puts it into a
freshly powered-on console and checks the progress comes back. A save with
one corrupted byte must be ignored (fresh start), and a fresh console
without a save must start at chapter 1.
"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from test_play import Game, LBL, check
import test_play

SAVE, SAVE_SIZE = 0x6000, 0x100


def boot(page=None):
    g = Game.__new__(Game)
    from cynes import NES
    g.nes = NES(os.path.join(test_play.ROOT, 'build', 'balkoban.nes'))
    g.frames = 0
    if page is not None:
        for i, b in enumerate(page):
            g.nes[SAVE + i] = b
    g.wait(40)
    return g


def main():
    print('Battery save:')
    g = boot()
    check('fresh console: chapter 1 only, no save', g.ram('g_unlocked') == 1 and g.nes[SAVE] != ord('B'))
    g.press('start')
    g.wait(60)                                   # prologue
    g.press('b')
    g.wait(60)
    g.press('a')
    g.wait(30)
    g.nes[LBL['_s_cleared']] = 0x0E              # levels 2-4 cleared: level 1 opens chapter 2
    for _ in range(4):
        g.press('right')
        g.wait(4)
    g.wait(300)
    g.press('a')                                 # chapter 2 open -> interlude 1
    g.wait(60)
    page = [g.nes[SAVE + i] for i in range(SAVE_SIZE)]
    check('save written', bytes(page[:4]) == b'BKS1' and page[4] == 2, bytes(page[:6]))

    g = boot(page)
    check('after power cycle: chapter 2 open', g.ram('g_unlocked') == 2, g.ram('g_unlocked'))
    check('levels 1-4 cleared, level 1 within PAR', g.nes[LBL['_s_cleared']] == 0x0F and
          g.nes[LBL['_s_perfect']] & 1, (g.nes[LBL['_s_cleared']], g.nes[LBL['_s_perfect']]))
    seen = g.ram('g_story_seen', 2)
    check('prologue and interlude 1 seen', seen & 3 == 3, hex(seen))
    g.press('start')                             # no prologue now: straight to the level select
    g.wait(60)
    check('START goes to chapter 2 select', g.ram('g_cur_chapter') == 1 and g.ram('g_story_next') == 0xFF,
          (g.ram('g_cur_chapter'), g.ram('g_story_next')))

    print('ERASE SAVE on the title:')
    shots = os.environ.get('SHOTS')
    g = boot(page)
    if shots:
        from PIL import Image
        Image.fromarray(g.nes.step()).save(os.path.join(shots, 'title.png'))
    for _ in range(3):
        g.press('down')
    g.press('a')                                 # ERASE SAVE: asks first
    g.wait(20)
    if shots:
        Image.fromarray(g.nes.step()).save(os.path.join(shots, 'erase.png'))
    g.press('b')                                 # cancel
    g.wait(30)
    check('B cancels: save kept', bytes(g.nes[SAVE + i] for i in range(4)) == b'BKS1' and g.ram('g_unlocked') == 2)
    for _ in range(3):
        g.press('down')
    g.press('a')
    g.wait(20)
    g.press('a')                                 # erase
    g.wait(90)
    erased = [g.nes[SAVE + i] for i in range(SAVE_SIZE)]
    check('A erases: save page wiped, progress reset', not any(erased[:4]) and g.ram('g_unlocked') == 1 and
          g.nes[LBL['_s_cleared']] == 0 and g.ram('g_story_seen', 2) == 0)
    g.press('start')                             # START: prologue again
    g.wait(30)
    check('START plays the prologue again', g.ram('g_story_next') == 0 or g.ram('g_story_seen', 2) & 1)
    g = boot(erased)
    check('after power cycle: fresh start', g.ram('g_unlocked') == 1 and g.nes[LBL['_s_cleared']] == 0)

    bad = list(page)
    bad[10] ^= 0x01
    g = boot(bad)
    check('corrupted save ignored', g.ram('g_unlocked') == 1 and g.nes[LBL['_s_cleared']] == 0)

    print('PASS' if not test_play.fails else f'{test_play.fails} FAILED')
    sys.exit(1 if test_play.fails else 0)


if __name__ == '__main__':
    main()
