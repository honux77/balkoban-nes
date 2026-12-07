#!/usr/bin/env python3
"""test_sound.py - check the APU driver against a reference model

The model below is the MSX driver (balkoban/src/sound.c) written in Python:
same byte code, envelopes and drums, with the NES channel mapping of
src/nes/apu.s. Every song is started from the music test screen in the real
ROM (headless, cynes) and the driver's per-frame channel output (_snd_out)
is compared with the model for FRAMES frames (long enough to cover the
first loop of most songs). Also checks a sound effect on pulse 1.
"""
import os, re, sys
from cynes import NES

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FRAMES = 1500
BTN = {'a': 0x80, 'b': 0x40, 'start': 0x10, 'up': 0x08, 'down': 0x04}
K_SILENT, K_TONE, K_HAT, K_SNARE, K_KICK = range(5)
fails = 0


def check(name, ok, detail=''):
    global fails
    print(f"  {'ok  ' if ok else 'FAIL'} {name}" + (f'  ({detail})' if detail and not ok else ''))
    fails += not ok


def c_array(text, name):
    m = re.search(re.escape(name) + r'\s*\[[^\]]*\]\s*=\s*\{(.*?)\};', text, re.S)
    body = re.sub(r'/\*.*?\*/|//[^\n]*', '', m.group(1))
    return [int(x, 0) for x in re.findall(r'0x[0-9A-Fa-f]+|\d+', body)]


MUSIC_C = open(os.path.join(ROOT, 'src', 'gen', 'music.c')).read()
NSONGS = int(re.search(r'SONG_COUNT\s+(\d+)', open(os.path.join(ROOT, 'src', 'gen', 'music.h')).read()).group(1))
PULSE = c_array(MUSIC_C, 'g_pulse_period')
TRI = c_array(MUSIC_C, 'g_tri_period')
KICK = [899, 1399, 1899, 2047, 2047]


class Voice:
    def __init__(self, data, start):
        self.data, self.ptr, self.loop = data, start, start
        self.vol, self.env, self.kind, self.wait, self.age, self.note = 12, 0, K_SILENT, 0, 0, 0

    def next(self):
        jumps = 0
        while self.ptr is not None:
            b = self.data[self.ptr]
            self.ptr += 1
            if b < 0x60 or b <= 0x63:
                if b < 0x60:
                    self.note, self.kind = b, K_TONE
                else:
                    self.kind = K_SILENT if b == 0x60 else b - 0x61 + K_HAT
                self.wait = self.data[self.ptr]
                self.ptr += 1
                self.age = 0
                return
            if b & 0xF0 == 0x70:
                self.vol = b & 15
            elif b & 0xF0 == 0x80:
                self.env = b & 15
            elif b == 0xFD:
                self.loop = self.ptr
            elif b == 0xFE:
                jumps += 1
                if jumps > 2:
                    break
                self.ptr = self.loop
            else:
                break
        self.ptr, self.kind, self.wait = None, K_SILENT, 0

    def tone_volume(self):
        v, a = self.vol, self.age
        if self.env == 1:
            d = a >> 1
            return v >> 2 if d >= v - (v >> 2) else v - d
        if self.env == 2:
            d = a >> 3
            return v >> 1 if d >= v >> 1 else v - d
        if self.env == 3:
            return v if a < 3 or v < 3 else v - 3
        return v


def model(song, frames):
    blob = c_array(MUSIC_C, f's_song{song}')
    co = [int(x) for x in re.findall(rf's_song{song} \+ (\d+)', MUSIC_C)]
    voices = [Voice(blob, c) for c in co]
    out = []
    for _ in range(frames):
        p = [None, None, None]          # (vol, period) per channel; tri vol>0 = on
        noise = (0, None)
        for i, v in enumerate(voices):
            if v.ptr is not None or v.wait:
                if v.wait:
                    v.wait -= 1
                    v.age += 1
                if not v.wait and v.ptr is not None:
                    v.next()
            if v.kind == K_TONE:
                p[i] = (v.tone_volume(), (TRI if i == 2 else PULSE)[v.note])
            elif v.kind in (K_HAT, K_SNARE):
                lim, top, step, per = (3, 9, 3, 2) if v.kind == K_HAT else (6, 12, 2, 8)
                if v.age < lim:
                    vol = top - step * v.age
                    if vol >= noise[0]:
                        noise = (vol, per)
            elif v.kind == K_KICK and v.age < 5:
                p[i] = (14 - 3 * v.age, KICK[v.age])
        out.append(normalise(p, noise))
    return out


def normalise(p, noise):
    """Comparable frame: silent channels carry no period."""
    def ch(x, tri=False):
        if not x or x[0] == 0:
            return (0, None)
        return (1 if tri else x[0], x[1])
    return (ch(p[0]), ch(p[1]), ch(p[2], True), noise if noise[0] else (0, None))


def emu_frame(nes, base):
    o = [nes[base + i] for i in range(11)]
    p1 = (o[2], o[0] | o[1] << 8)
    p2 = (o[5], o[3] | o[4] << 8)
    tr = (o[8], o[6] | o[7] << 8)
    return normalise([p1, p2, tr], (o[10], o[9]))


def label(name):
    for line in open(os.path.join(ROOT, 'build', 'balkoban.lbl')):
        _, addr, lab = line.split()
        if lab == '.' + name:
            return int(addr, 16)
    raise KeyError(name)


def main():
    base = label('_snd_out')
    active = label('_snd_active')
    nes = NES(os.path.join(ROOT, 'build', 'balkoban.nes'))

    def wait(n, pad=0):
        nes.controller = pad
        for _ in range(n):
            nes.step()

    def press(b):
        wait(2, BTN[b])
        wait(8)

    print('Music (driver output vs model, %d frames each):' % FRAMES)
    wait(40)
    press('down')
    press('down')                      # MUSIC TEST
    press('a')
    wait(20)
    bad = []
    for song in range(NSONGS):
        if song:
            press('down')
            wait(30)                   # list redraw (the pad is read after it)
        got = []
        for k in range(FRAMES + 40):
            nes.controller = BTN['a'] if k < 2 else 0
            nes.step()
            got.append(emu_frame(nes, base))
        want = model(song, FRAMES)
        # the request is taken by the NMI one or two frames after the press
        start = next((k for k in range(40) if got[k:k + 20] == want[:20]), None)
        if start is None:
            bad.append(f'song {song}: start not found')
        else:
            diff = next((f for f in range(FRAMES) if got[start + f] != want[f]), None)
            if diff is not None:
                bad.append(f'song {song}: frame {diff} {got[start + diff]} != {want[diff]}')
        if nes[active]:                # still playing (a jingle stops by itself)
            press('a')
        wait(30)                       # list redraw
    check(f'{NSONGS} songs match the model frame by frame', not bad, '; '.join(bad[:3]))

    print('Sound effect:')
    press('b')                         # back to the title (plays SONG_TITLE)
    wait(20)
    nes.controller = BTN['down']       # cursor move = SFX_CURSOR: period 100, vol 8, 2 frames
    seen = []
    for k in range(8):
        nes.step()
        if k: nes.controller = 0
        seen.append(emu_frame(nes, base)[0])
    check('cursor effect on pulse 1 (period 99 = MSX 100 - 1)', (8, 99) in seen, seen)

    print('PASS' if not fails else f'{fails} FAILED')
    sys.exit(1 if fails else 0)


if __name__ == '__main__':
    main()
