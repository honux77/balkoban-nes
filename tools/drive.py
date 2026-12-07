#!/usr/bin/env python3
"""drive.py - run the ROM headless with scripted pad input and screenshots.

    drive.py SCRIPT [-o OUTDIR] [--rom build/balkoban.nes]

Script: one command per line or separated by ';'   (# starts a comment)
    wait N          run N frames with no buttons
    press BTN..     hold the buttons 2 frames, then release 8 frames
    hold N BTN..    hold the buttons N frames
    shot NAME       save OUTDIR/NAME.png
Buttons: a b select start up down left right
"""
import argparse, os, sys
from cynes import NES
from PIL import Image

# cynes controller byte: bit 7 = A ... bit 0 = Right (NES read order)
BTN = {'a': 0x80, 'b': 0x40, 'select': 0x20, 'start': 0x10,
       'up': 0x08, 'down': 0x04, 'left': 0x02, 'right': 0x01}


def run(script, rom, outdir):
    nes = NES(rom)
    frame = nes.step()
    shots = []

    def step(n, buttons=0):
        nonlocal frame
        nes.controller = buttons
        for _ in range(n):
            frame = nes.step()
        if nes.has_crashed:
            sys.exit('emulator: CPU crashed (illegal opcode / jam)')

    for raw in script.replace(';', '\n').splitlines():
        words = raw.split('#')[0].split()
        if not words:
            continue
        cmd, args = words[0], words[1:]
        mask = lambda names: sum(BTN[n] for n in names)
        if cmd == 'wait':
            step(int(args[0]))
        elif cmd == 'press':
            step(2, mask(args))
            step(8)
        elif cmd == 'hold':
            step(int(args[0]), mask(args[1:]))
        elif cmd == 'shot':
            path = os.path.join(outdir, args[0] + '.png')
            Image.fromarray(frame).save(path)
            shots.append(path)
        else:
            sys.exit(f'unknown command: {cmd}')
    return shots


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('script', help='script text or @file')
    ap.add_argument('-o', '--outdir', default='build/shots')
    ap.add_argument('--rom', default='build/balkoban.nes')
    a = ap.parse_args()
    script = open(a.script[1:]).read() if a.script.startswith('@') else a.script
    os.makedirs(a.outdir, exist_ok=True)
    for p in run(script, a.rom, a.outdir):
        print(p)


if __name__ == '__main__':
    main()
