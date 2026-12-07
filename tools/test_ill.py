#!/usr/bin/env python3
"""test_ill.py - illustration data checks (no emulator)

1. Every src/gen/ill/*.bin the script needs exists, fits a bank and the tile
   budget, and renders without errors.
2. Redraw path: each auto-converted base art/ill/auto/NAME.png (present only
   where the MSX originals are) passes the exact conversion used for redrawn
   art, and the result renders to exactly the same picture.
"""
import os, sys
import numpy as np
from PIL import Image

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ill2nes as I

fails = 0


def check(name, ok, detail=''):
    global fails
    print(f"  {'ok  ' if ok else 'FAIL'} {name}" + (f'  ({detail})' if detail and not ok else ''))
    fails += not ok


def main():
    names = I.ill_names()
    print('Illustration data:')
    bad = []
    for n in names:
        p = os.path.join(I.OUT, n + '.bin')
        if not os.path.exists(p):
            bad.append(f'{n}: missing')
            continue
        d = open(p, 'rb').read()
        n0, n1 = d[1], d[2]
        if len(d) != I.HEADER + (n0 + 1 + n1) * 16 or n0 > I.BUDGET0 or n1 > I.BUDGET1 or len(d) > 8192:
            bad.append(f'{n}: bad size or tile count {n0}+{n1}')
        I.preview_of(d)
    check(f'{len(names)} illustrations in budget', not bad, '; '.join(bad[:3]))

    bases = [n for n in names if os.path.exists(os.path.join(I.ART, 'auto', n + '.png'))]
    if not bases:
        print('  (no art/ill/auto bases: redraw path not checked)')
    else:
        bad = []
        for n in bases:
            png = os.path.join(I.ART, 'auto', n + '.png')
            codes, bpal, idx, probs = I.analyse(png)
            split, msg = I.tile_problems(idx) if not probs else (None, '')
            if probs or split is None:
                bad.append(f'{n}: {probs[:1] or msg}')
                continue
            got = np.asarray(I.preview_of(I.build_bin(codes, bpal, idx, split)))
            if (got != np.asarray(Image.open(png).convert('RGB'))).any():
                bad.append(f'{n}: picture changed')
        check(f'{len(bases)} auto bases pass the exact conversion unchanged', not bad, '; '.join(bad[:3]))
    print('PASS' if not fails else f'{fails} FAILED')
    sys.exit(1 if fails else 0)


if __name__ == '__main__':
    main()
