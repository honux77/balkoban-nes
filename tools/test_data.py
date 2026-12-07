#!/usr/bin/env python3
"""test_data.py - check the stage 1 data path in the real ROM (headless, cynes)

1. Runs build/balkoban.nes until main's data_test() has filled test_out in
   PRG-RAM, then compares it with the generated C data (src/gen/*.c): the
   last level record, its solution, the last song's bass part, and that the
   $A000 bank was restored. This proves the bank layout and bank_copy.
2. If the MSX repo is next to this one, checks that the level, solution and
   music byte code are identical to what the MSX build uses.
"""
import os, re, sys
from cynes import NES

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GEN = os.path.join(ROOT, 'src', 'gen')
MSX = os.path.join(os.path.dirname(ROOT), 'balkoban')
fails = 0


def check(name, ok, detail=''):
    global fails
    print(f"  {'ok  ' if ok else 'FAIL'} {name}" + (f'  ({detail})' if detail and not ok else ''))
    fails += not ok


def c_array(text, name):
    """Numbers in the initializer of array `name` (comments stripped)."""
    m = re.search(re.escape(name) + r'\s*\[[^\]]*\]\s*=\s*\{(.*?)\};', text, re.S)
    assert m, name
    body = re.sub(r'/\*.*?\*/|//[^\n]*', '', m.group(1))
    return [int(x, 0) for x in re.findall(r'0x[0-9A-Fa-f]+|\d+', body)]


def level_records(text):
    """Level records from g_level_data, one per '/* idx id WxH */' line."""
    return [[int(x, 16) for x in re.findall(r'0x([0-9A-F]{2})', line)]
            for line in text.splitlines() if line.strip().startswith('/*')]


def label(name):
    for line in open(os.path.join(ROOT, 'build', 'balkoban.lbl')):
        _, addr, lab = line.split()
        if lab == '.' + name:
            return int(addr, 16)
    raise KeyError(name)


def main():
    levels_c = open(os.path.join(GEN, 'levels.c')).read()
    sol_c = open(os.path.join(GEN, 'solutions.c')).read()
    music_c = open(os.path.join(GEN, 'music.c')).read()
    music_h = open(os.path.join(GEN, 'music.h')).read()

    recs = level_records(levels_c)
    offs, moves = c_array(sol_c, 'g_sol_offset'), c_array(sol_c, 'g_sol_moves')
    sol = c_array(sol_c, 'g_sol_data')
    nsongs = int(re.search(r'SONG_COUNT\s+(\d+)', music_h).group(1))
    last_song = c_array(music_c, f's_song{nsongs - 1}')
    chan_c = int(re.findall(rf's_song{nsongs - 1} \+ (\d+)', music_c)[2])

    print('ROM (headless):')
    nes = NES(os.path.join(ROOT, 'build', 'balkoban.nes'))
    for _ in range(30):
        nes.step()
    base = label('_test_out')
    out = [nes[base + i] for i in range(128)]
    check('data_test finished', out[127] == 0xA5, f'marker {out[127]:#x}')
    rec = recs[-1]
    check(f'last level record ({len(rec)} bytes)', out[:len(rec)] == rec)
    check('last solution, first 16 bytes', out[96:112] == sol[offs[-1]:offs[-1] + 16])
    check('last solution move count', out[124] | out[125] << 8 == moves[-1])
    check('last song channel C, first 8 bytes', out[112:120] == last_song[chan_c:chan_c + 8])
    check('$A000 bank restored to 1', out[126] == 1, f'got {out[126]}')

    if os.path.isdir(os.path.join(MSX, 'src')):
        print('Same content as the MSX build (../balkoban/src):')
        msx_lv = open(os.path.join(MSX, 'src', 'levels.c')).read()
        check('level records', level_records(msx_lv) == recs)
        check('PAR table', c_array(msx_lv, 'g_level_par') == c_array(levels_c, 'g_level_par'))
        msx_sol = open(os.path.join(MSX, 'src', 'balkoban_s2_b1.c')).read()
        check('solutions', c_array(msx_sol, 'g_sol_data') == sol and
              c_array(msx_sol, 'g_sol_moves') == moves)
        msx_mus = open(os.path.join(MSX, 'src', 'balkoban_s3_b1.c')).read()
        blob = []
        for i in range(nsongs):
            blob += c_array(music_c, f's_song{i}')
        check('music byte code', c_array(msx_mus, 'g_music_data') == blob)
    else:
        print('(MSX repo not found next to this one: content comparison skipped)')

    print('PASS' if not fails else f'{fails} FAILED')
    sys.exit(1 if fails else 0)


if __name__ == '__main__':
    main()
