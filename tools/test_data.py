#!/usr/bin/env python3
"""test_data.py - check the banked data in the built ROM

1. Reads build/balkoban.nes and checks, through the linker labels, that each
   PRG bank holds exactly the generated data (src/gen/*.c): every level
   record and its offset, every solution, and every song's three channels
   found through g_song_bank / g_song_chan in the fixed bank. This proves
   the bank layout the game code relies on.
2. If the MSX repo is next to this one, checks that the level, solution and
   music byte code are identical to what the MSX build uses.
"""
import os, re, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GEN = os.path.join(ROOT, 'src', 'gen')
MSX = os.path.join(os.path.dirname(ROOT), 'balkoban')
FIXED_BANK = 62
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
    return [[int(x, 16) for x in re.findall(r'0x([0-9A-F]{2})', line.split('*/', 1)[1])]
            for line in text.splitlines() if line.strip().startswith('/*')]


def label(name):
    for line in open(os.path.join(ROOT, 'build', 'balkoban.lbl')):
        _, addr, lab = line.split()
        if lab == '.' + name:
            return int(addr, 16)
    raise KeyError(name)


def define(header, name):
    return int(re.search(rf'#define {name}\s+(\d+)', header).group(1))


def main():
    levels_c = open(os.path.join(GEN, 'levels.c')).read()
    sol_c = open(os.path.join(GEN, 'solutions.c')).read()
    music_c = open(os.path.join(GEN, 'music.c')).read()
    music_h = open(os.path.join(GEN, 'music.h')).read()
    rom = open(os.path.join(ROOT, 'build', 'balkoban.nes'), 'rb').read()

    def at(bank, addr, n):
        base = 0x8000 if addr < 0xA000 else 0xA000 if addr < 0xC000 else 0xC000
        off = 16 + bank * 8192 + (addr - base)
        return list(rom[off:off + n])

    def fixed(addr, n):
        return at(FIXED_BANK, addr, n)

    def u16s(data):
        return [data[i] | data[i + 1] << 8 for i in range(0, len(data), 2)]

    recs = level_records(levels_c)
    offs, moves = c_array(sol_c, 'g_sol_offset'), c_array(sol_c, 'g_sol_moves')
    sol = c_array(sol_c, 'g_sol_data')
    nsongs = define(music_h, 'SONG_COUNT')
    lbank = define(open(os.path.join(GEN, 'levels.h')).read(), 'LEVEL_BANK')
    sbank = define(open(os.path.join(GEN, 'solutions.h')).read(), 'SOL_BANK')

    print('ROM banks (build/balkoban.nes):')
    rom_offs = u16s(at(lbank, label('_g_level_offsets'), 2 * len(recs)))
    data = label('_g_level_data')
    check(f'{len(recs)} level records in bank {lbank}',
          all(at(lbank, data + o, len(r)) == r for o, r in zip(rom_offs, recs)))
    check(f'solution tables in bank {sbank}',
          u16s(at(sbank, label('_g_sol_offset'), 2 * len(offs))) == offs and
          u16s(at(sbank, label('_g_sol_moves'), 2 * len(moves))) == moves)
    check('solution data', at(sbank, label('_g_sol_data'), len(sol)) == sol)
    banks = fixed(label('_g_song_bank'), nsongs)
    ptrs = u16s(fixed(label('_g_song_chan'), 6 * nsongs))
    ok = True
    for i in range(nsongs):
        blob = c_array(music_c, f's_song{i}')
        co = [int(x) for x in re.findall(rf's_song{i} \+ (\d+)', music_c)]
        ends = co[1:] + [len(blob)]
        for k in range(3):
            if at(banks[i], ptrs[i * 3 + k], ends[k] - co[k]) != blob[co[k]:ends[k]]:
                ok = False
    check(f'{nsongs} songs x 3 channels via g_song_bank/g_song_chan (banks {sorted(set(banks))})', ok)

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
