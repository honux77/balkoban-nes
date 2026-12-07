#!/usr/bin/env python3
"""snap.py - run a ROM headless (cynes) and save a screenshot.

    snap.py ROM [-f FRAMES] [-o OUT.png] [--every N]

--every N also saves OUT-<frame>.png every N frames (to check animation).
"""
import argparse
from cynes import NES
from PIL import Image


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("rom")
    ap.add_argument("-f", "--frames", type=int, default=120)
    ap.add_argument("-o", "--out", default="snap.png")
    ap.add_argument("--every", type=int, default=0)
    a = ap.parse_args()

    nes = NES(a.rom)
    frame = None
    for i in range(1, a.frames + 1):
        frame = nes.step()
        if a.every and i % a.every == 0:
            Image.fromarray(frame).save(a.out.replace(".png", f"-{i:04d}.png"))
    Image.fromarray(frame).save(a.out)
    print(f"{a.out}: frame {a.frames}, centre pixel {tuple(frame[120, 128])}, "
          f"stripe pixel {tuple(frame[14 * 8 + 4, 128])}")


if __name__ == "__main__":
    main()
