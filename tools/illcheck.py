#!/usr/bin/env python3
"""illcheck.py - check NES pixel art for a story illustration

    tools/illcheck.py art/ill/ch01.png [-o marked.png]

Checks the rules of tools/ill2nes.py: 256x144, NES palette colours only,
black + at most 3 colours per 16x16 block, at most 4 palettes overall
(palette 3 with white 0x30 and yellow 0x38), and the tile budget (255 tiles
above the screen split + 82 below, the split row chosen automatically).

Prints a report and writes a copy of the picture (2x) with a red frame on
every 16x16 block that breaks a rule and the 16x16 grid in grey.
Exit code 0 = ready for ill2nes.py.
"""
import os, sys, argparse
import numpy as np
from PIL import Image, ImageDraw

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ill2nes as I


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('png')
    ap.add_argument('-o', help='marked image (default: build/illcheck_NAME.png)')
    args = ap.parse_args()
    codes, bpal, idx, probs = I.analyse(args.png)
    name = os.path.splitext(os.path.basename(args.png))[0]
    print(f'{args.png}:')
    if codes is None:
        print('  FAIL', probs[0][2])
        sys.exit(1)
    for r, c, msg in probs:
        print(f'  FAIL block row {r} col {c} (pixels x {c * 16}-{c * 16 + 15}, y {r * 16}-{r * 16 + 15}): {msg}')
    split, msg = I.tile_problems(idx)
    print(f'  {"ok  " if split else "FAIL"} tiles: {msg}')
    if not probs:
        print('  ok   palettes: ' + '  '.join(' '.join(f'{c:02X}' for c in p) for p in codes))

    im = Image.open(args.png).convert('RGB').resize((I.W * 2, I.H * 2), Image.NEAREST)
    d = ImageDraw.Draw(im)
    for x in range(0, I.W * 2, 32):
        d.line([(x, 0), (x, I.H * 2)], fill=(90, 90, 90))
    for y in range(0, I.H * 2, 32):
        d.line([(0, y), (I.W * 2, y)], fill=(90, 90, 90))
    for r, c, _ in probs:
        d.rectangle([c * 32, r * 32, c * 32 + 31, r * 32 + 31], outline=(255, 0, 0), width=2)
    if split:
        d.line([(0, split * 16), (I.W * 2, split * 16)], fill=(0, 255, 255))
    out = args.o or os.path.join(I.ROOT, 'build', f'illcheck_{name}.png')
    os.makedirs(os.path.dirname(out), exist_ok=True)
    im.save(out)
    print(f'  marked image: {out}' + ('  (cyan line = screen split)' if split else ''))
    sys.exit(0 if split and not probs else 1)


if __name__ == '__main__':
    main()
