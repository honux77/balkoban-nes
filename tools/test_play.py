#!/usr/bin/env python3
"""test_play.py - play the game headless (cynes) and check the play logic

  test_play.py            hand-played checks + auto-solve every level
  test_play.py --quick    hand-played checks + auto-solve the first level of each chapter

1. Level 1 by hand (rRRR): moves count, PERFECT clear, auto-advance to level 2.
2. Undo (A) restores position and move count; Select held = retry.
3. Hidden code + pause menu SOLVE on every level: the stored solution is
   replayed by the game itself and must leave no box off a goal, in exactly
   the stored number of moves. This exercises level data, solution data and
   the move/push code together.
RAM is read through the linker labels (build/balkoban.lbl).
"""
import os, re, sys, time
from collections import deque
from cynes import NES

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BTN = {'a': 0x80, 'b': 0x40, 'select': 0x20, 'start': 0x10,
       'up': 0x08, 'down': 0x04, 'left': 0x02, 'right': 0x01}
PW_ALPHA = 'BCDFGHJKLMNPQRSTVWXZ'
COLS = 5
fails = 0


def labels():
    out = {}
    for line in open(os.path.join(ROOT, 'build', 'balkoban.lbl')):
        _, addr, name = line.split()
        out[name.lstrip('.')] = int(addr, 16)
    return out


LBL = labels()
LEVELS_C = open(os.path.join(ROOT, 'src', 'gen', 'levels.c')).read()
SOL_C = open(os.path.join(ROOT, 'src', 'gen', 'solutions.c')).read()


def c_list(text, name):
    m = re.search(re.escape(name) + r'\s*\[[^\]]*\]\s*=\s*\{(.*?)\};', text, re.S)
    return [int(x) for x in re.findall(r'\d+', re.sub(r'//[^\n]*', '', m.group(1)))]


CH_START = c_list(LEVELS_C, 'g_chapter_start')
CH_SIZE = c_list(LEVELS_C, 'g_chapter_size')
SOL_MOVES = c_list(SOL_C, 'g_sol_moves')
PASSWORDS = [''.join(r) for r in re.findall(r"\{ '(.)', '(.)', '(.)', '(.)' \}", LEVELS_C)]


class Game:
    def __init__(self):
        self.nes = NES(os.path.join(ROOT, 'build', 'balkoban.nes'))
        self.nes.step()
        self.frames = 0

    def wait(self, n, pad=0):
        self.nes.controller = pad
        for _ in range(n):
            self.nes.step()
        self.frames += n
        assert not self.nes.has_crashed, 'CPU crashed'

    def press(self, *names):
        self.wait(2, sum(BTN[n] for n in names))
        self.wait(8)

    def ram(self, name, size=1):
        a = LBL['_' + name]
        return self.nes[a] if size == 1 else self.nes[a] | self.nes[a + 1] << 8

    def wait_until(self, cond, limit):
        for _ in range(limit):
            if cond():
                return True
            self.wait(1)
        return cond()


def check(name, ok, detail=''):
    global fails
    print(f"  {'ok  ' if ok else 'FAIL'} {name}" + (f'  ({detail})' if detail and not ok else ''))
    fails += not ok
    return ok


def cursor_path(cur, target, size):
    """Shortest button list that moves the select cursor without changing chapter."""
    def step(s, b):
        if b == 'up':
            return s - COLS if s >= COLS else s
        if b == 'down':
            if s + COLS < size:
                return s + COLS
            return size - 1 if s // COLS < (size - 1) // COLS else s
        if b == 'left':
            return s - 1 if s % COLS else None          # column 0: would change chapter
        return s + 1 if s % COLS < COLS - 1 and s + 1 < size else None
    prev, q = {cur: None}, deque([cur])
    while q:
        s = q.popleft()
        if s == target:
            break
        for b in ('up', 'down', 'left', 'right'):
            n = step(s, b)
            if n is not None and n not in prev:
                prev[n] = (s, b)
                q.append(n)
    path, s = [], target
    while prev[s]:
        s, b = prev[s]
        path.append(b)
    return path[::-1]


def enter_password(g, pw):
    """From the title screen (cursor on START): PASSWORD, type pw, confirm."""
    g.press('down')
    g.press('a')
    g.wait(5)
    for i, ch in enumerate(pw):
        for _ in range(PW_ALPHA.index(ch)):
            g.press('up')
        if i < 3:
            g.press('right')
    g.press('a')
    g.wait(80)


def hand_played():
    print('Level 1 by hand:')
    g = Game()
    g.wait(40)
    g.press('start')
    g.wait(60)                                   # prologue
    g.press('b')                                 # skipped with B
    g.wait(60)
    g.press('a')
    g.wait(30)
    check('playing level 1', g.ram('g_cur_level') == 0)
    for i in range(3):
        g.press('right')
        g.wait(4)
    check('3 moves counted', g.ram('s_moves', 2) == 3, g.ram('s_moves', 2))
    check('one box still off its goal', g.ram('s_boxes') == 1)
    g.press('right')
    ok = g.wait_until(lambda: g.ram('g_cur_level') == 1, 400)
    check('clear in PAR -> level 2 starts by itself', ok, g.ram('g_cur_level'))

    print('Undo and retry (level 2):')
    g.wait(20)
    x0, y0 = g.ram('s_px'), g.ram('s_py')
    g.press('down')
    g.wait(4)
    moved = g.ram('s_moves', 2) == 1 and (g.ram('s_px'), g.ram('s_py')) != (x0, y0)
    check('move down', moved, (g.ram('s_px'), g.ram('s_py'), g.ram('s_moves', 2)))
    g.press('a')
    g.wait(4)
    check('A undoes it', g.ram('s_moves', 2) == 0 and (g.ram('s_px'), g.ram('s_py')) == (x0, y0))
    g.press('down')
    g.wait(4)
    g.wait(70, BTN['select'])
    g.wait(10)
    check('Select held 70 frames retries', g.ram('s_moves', 2) == 0 and
          (g.ram('s_px'), g.ram('s_py')) == (x0, y0))


def chapter_open_over_par():
    print('Chapter opens on a clear over PAR:')
    g = Game()
    g.wait(40)
    g.press('start')
    g.wait(60)
    g.press('b')
    g.wait(60)
    g.press('a')
    g.wait(30)
    g.nes[LBL['_s_cleared']] = 0x0E              # levels 2-4 cleared: level 1 opens chapter 2
    for b in ('left', 'right', 'left', 'right', 'right', 'right', 'right', 'right'):
        g.press(b)
        g.wait(4)
    g.wait(300)
    f = g.nes.step()
    check('cleared over PAR', g.ram('s_moves', 2) > 4 and g.ram('g_unlocked') == 2, g.ram('s_moves', 2))
    row = f[27 * 8:28 * 8].max(axis=2) > 40       # "PRESS A" centred, cols 12-18; nothing else
    lit = row.any(0)
    check('"PRESS A" alone on its row (par hint cleared)', lit[96:152].any() and not lit[:96].any()
          and not lit[152:].any(), [x // 8 for x in range(256) if lit[x] and not 96 <= x < 152][:6])


def auto_solve_all(quick):
    print('Auto-solve (hidden code + pause menu SOLVE):' + (' first level of each chapter' if quick else ''))
    g = Game()
    g.wait(40)
    for b in ('up', 'up', 'down', 'down', 'left', 'right', 'left', 'right'):
        g.press(b)
    check('hidden code accepted', g.ram('g_cheat') == 1)
    g.press('up')
    g.press('up')
    bad = []
    t0 = time.time()
    for c in range(len(CH_START)):
        if c == 0:
            g.press('start')
            g.wait(60)
            g.press('b')                              # skip the prologue
            g.wait(60)
        else:
            g.press('b')                              # select -> title
            g.wait(20)
            enter_password(g, PASSWORDS[c])
        g.wait(20)
        cur = 0
        levels = [0] if quick else range(CH_SIZE[c])
        for i in levels:
            lv = CH_START[c] + i
            for b in cursor_path(cur, i, CH_SIZE[c]):
                g.press(b)
            g.press('a')
            g.wait(30)
            if g.ram('g_cur_level') != lv:
                bad.append(f'{lv + 1}: select opened level {g.ram("g_cur_level") + 1}')
                break
            g.press('start')                          # pause: CONTINUE RETRY LEVELS SOLVE
            for _ in range(3):
                g.press('right')
            g.press('a')
            solved = g.wait_until(lambda: g.ram('s_boxes') == 0, SOL_MOVES[lv] * 8 + 200)
            moves = g.ram('s_moves', 2)
            if not solved or moves != SOL_MOVES[lv]:
                bad.append(f'{lv + 1}: boxes left {g.ram("s_boxes")}, moves {moves}/{SOL_MOVES[lv]}')
            g.wait(150)                               # "SOLVED!" then the level restarts
            g.press('start')
            g.press('right')
            g.press('right')
            g.press('a')                              # LEVELS
            g.wait(30)
            cur = i
    n = len(CH_START) if quick else sum(CH_SIZE)
    check(f'{n} levels solved by the game in the stored number of moves', not bad, '; '.join(bad[:5]))
    print(f'  ({g.frames} frames emulated in {time.time() - t0:.0f} s)')


def main():
    quick = '--quick' in sys.argv
    hand_played()
    chapter_open_over_par()
    auto_solve_all(quick)
    print('PASS' if not fails else f'{fails} FAILED')
    sys.exit(1 if fails else 0)


if __name__ == '__main__':
    main()
