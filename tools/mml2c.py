#!/usr/bin/env python3
"""
mml2c.py - compile data/music/*.mml into src/gen/music.h + music.c (NES APU)

  python3 tools/mml2c.py data/music/*.mml -o src/gen/music.h

Copied from the MSX repo (balkoban/tools/mml2c.py). The MML and the byte code
are unchanged; only the output differs:
  - period tables for the NES APU (NTSC CPU clock) instead of the AY PSG:
    g_pulse_period for channels A/B, g_tri_period for channel C (the
    triangle runs at half the pulse rate for the same period value)
  - songs are packed whole into 8 KB PRG banks (MUSIC_BANKS, linked at
    $A000); the driver maps a song's bank in and reads it in place, so
    there is no RAM copy as on the MSX
  - include guards instead of #pragma once (cc65 2.18)

Channel mapping on the NES:
    A  -> pulse 1 (harmony; sound effects take it over while playing)
    B  -> pulse 2 (melody)
    C  -> triangle (bass; no volume control, v/@ only mute or not)
    x/y/k drum events on any channel -> noise channel

File format (one song per file, file name = song id, e.g. title.mml -> SONG_TITLE):
    #title PUZZLE 1     name shown in the music test (uppercase, <= 20 chars)
    #order 3            position in the song list / SONG_ id order
    #tempo 150          quarter notes per minute
    #loop  yes|no       loop forever (BGM) or play once (jingle)
    A  ...              channel A part (drums + harmony; yields to sound effects)
    B  ...              channel B part (melody)
    C  ...              channel C part (bass)
Lines for the same channel are concatenated. ';' starts a comment.

MML subset (close to MSX-BASIC PLAY):
    c d e f g a b   note, optional + # (sharp) or - (flat), optional length, dots
    r               rest            x  hi-hat    y  snare    k  kick   (any channel)
    o4  < >         octave set / down / up (o1..o8)
    l8              default length (1=whole, 4=quarter, 6=quarter triplet, 12, 16...)
    v12             volume 0-15
    @0..@3          envelope: 0 flat, 1 pluck (fast decay), 2 soft decay, 3 accent
    q6              gate 1-8: note sounds q/8 of its length (8 = legato)
    [ ... ]3        repeat block 3 times (nestable)
    L               loop point (where a looping song restarts; default = start)
Timing is tracked in exact frames (60 Hz) with rounding carried, so channels
never drift apart.

Byte code per channel:
    0x00-0x5F note (0 = C1) + length      0x60 rest + length
    0x61 hat + len  0x62 snare + len  0x63 kick + len
    0x70|v volume   0x80|i envelope   0xFD loop point   0xFE jump to loop   0xFF end
"""
import os, re, sys, argparse

NOTE_BASE = {'c': 0, 'd': 2, 'e': 4, 'f': 5, 'g': 7, 'a': 9, 'b': 11}
CPU_CLOCK = 1789773       # NES NTSC CPU clock
BANKS = [3, 5, 7]         # PRG banks for song data (odd = linked at $A000)
BANK_SIZE = 8192
PULSE_MIN = 8             # pulse periods below 8 are silenced by the APU

def note_freq(n):
    return 440.0 * 2 ** ((n + 12 - 57) / 12)   # n=0 -> C1 (32.7 Hz)

def pulse_period(n):
    return round(CPU_CLOCK / (16 * note_freq(n))) - 1

def tri_period(n):
    return round(CPU_CLOCK / (32 * note_freq(n))) - 1

def period_table(fn):
    return [max(0, min(2047, fn(n))) for n in range(96)]   # 11-bit timer

def check_range(sid, k, data):
    """Notes a channel cannot play exactly (clamped by the period table)."""
    fn = tri_period if k == 'C' else pulse_period
    bad, i = set(), 0
    while i < len(data):
        b = data[i]
        if b < 0x60:
            p = fn(b)
            if p > 2047 or (k != 'C' and p < PULSE_MIN):
                bad.add(b)
            i += 2
        elif b <= 0x63:
            i += 2
        else:
            i += 1
    if bad:
        names = ['C', 'C#', 'D', 'D#', 'E', 'F', 'F#', 'G', 'G#', 'A', 'A#', 'B']
        notes = ', '.join(f'{names[n % 12]}{n // 12 + 1}' for n in sorted(bad))
        print(f'  warning: {sid}.{k} notes out of range, clamped: {notes}', file=sys.stderr)

class Channel:
    def __init__(self, tempo):
        self.fpq = 3600.0 / tempo           # frames per quarter note
        self.oct, self.len, self.gate = 4, 4, 8
        self.time = 0.0                     # exact time in frames
        self.emitted = 0                    # integer frames emitted so far
        self.out = []
        self.loop_set = False

    def frames(self, length, dots):
        q = self.fpq * 4 / length
        total, add = q, q
        for _ in range(dots):
            add /= 2
            total += add
        self.time += total
        n = round(self.time) - self.emitted
        self.emitted += n
        return n

    def emit_len(self, code, n, is_note=False):
        if n <= 0:
            return
        if is_note and self.gate < 8:
            on = max(1, round(n * self.gate / 8))
            self._chunks(code, on)
            self._chunks(0x60, n - on)
        else:
            self._chunks(code, n)

    def _chunks(self, code, n):
        first = True
        while n > 0:
            k = min(n, 255)
            self.out += [code if first else 0x60, k]   # long notes: note then rests
            first = False
            n -= k

def tokenize(text):
    text = re.sub(r';[^\n]*', '', text)
    return re.findall(r'[a-gA-G][+#-]?\d*\.*|[rxykRXYK]\d*\.*|[olvqOLVQ@]\d+|[<>LT\[\]]\d*', text)

def expand(tokens):
    """Unroll [ ... ]n repeats."""
    out, stack = [], [[]]
    for t in tokens:
        if t == '[':
            stack.append([])
        elif t.startswith(']'):
            n = int(t[1:] or 2)
            body = stack.pop()
            stack[-1].extend(body * n)
        else:
            stack[-1].append(t)
    assert len(stack) == 1, 'unbalanced [ ]'
    return stack[0]

def compile_channel(text, tempo, name):
    ch = Channel(tempo)
    for t in expand(tokenize(text)):
        c = t[0].lower()
        if t == 'L':
            ch.out.append(0xFD)
            ch.loop_set = True
            continue
        if c in NOTE_BASE or c in 'rxyk':
            m = re.match(r'([a-gA-GrRxXyYkK])([+#-]?)(\d*)(\.*)', t)
            _, acc, ln, dots = m.groups()
            n = ch.frames(int(ln) if ln else ch.len, len(dots))
            if c == 'r':
                ch.emit_len(0x60, n)
            elif c in 'xyk':
                ch.emit_len({'x': 0x61, 'y': 0x62, 'k': 0x63}[c], n)
            else:
                semi = NOTE_BASE[c] + (1 if acc in '+#' and acc else -1 if acc == '-' else 0)
                idx = (ch.oct - 1) * 12 + semi
                assert 0 <= idx < 96, f'{name}: note out of range in {t}'
                ch.emit_len(idx, n, is_note=True)
        elif c == 'o':
            ch.oct = int(t[1:])
        elif t == '<':
            ch.oct -= 1
        elif t == '>':
            ch.oct += 1
        elif c == 'l':
            ch.len = int(t[1:])
        elif c == 'v':
            ch.out.append(0x70 | min(15, int(t[1:])))
        elif c == '@':
            ch.out.append(0x80 | int(t[1:]))
        elif c == 'q':
            ch.gate = max(1, min(8, int(t[1:])))
    return ch

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('inputs', nargs='+')
    ap.add_argument('-o', '--output', default='src/gen/music.h')
    args = ap.parse_args()

    songs = []
    for path in sorted(args.inputs):
        sid = os.path.splitext(os.path.basename(path))[0].upper()
        tempo, loop, parts = 120, True, {'A': '', 'B': '', 'C': ''}
        title, order = sid, 999
        for line in open(path, encoding='utf-8'):
            s = line.strip()
            if s.startswith('#title'):
                title = s.split(None, 1)[1].upper()
                assert len(title) <= 20 and all(32 <= ord(c) < 96 for c in title), title
            elif s.startswith('#order'):
                order = int(s.split()[1])
            elif s.startswith('#tempo'):
                tempo = float(s.split()[1])
            elif s.startswith('#loop'):
                loop = s.split()[1].lower() in ('yes', 'true', '1')
            elif s[:2] in ('A ', 'B ', 'C '):
                parts[s[0]] += ' ' + s[2:]
        chans = {}
        lengths = {}
        for k in 'ABC':
            ch = compile_channel(parts[k], tempo, f'{sid}.{k}')
            data = ch.out
            if not ch.loop_set:
                data = [0xFD] + data
            data.append(0xFE if loop else 0xFF)
            check_range(sid, k, data)
            chans[k] = data
            lengths[k] = ch.emitted
        used = [v for k, v in lengths.items() if parts[k].strip()]
        if len(set(used)) > 1:
            print(f'  warning: {sid} channel lengths differ (frames): {lengths}', file=sys.stderr)
        songs.append((order, sid, chans, title))
        print(f'  {sid}: tempo {tempo}, {max(used) if used else 0} frames, '
              f'{sum(len(v) for v in chans.values())} bytes', file=sys.stderr)

    songs.sort()
    songs = [(sid, chans, title) for _, sid, chans, title in songs]
    pulse, tri = period_table(pulse_period), period_table(tri_period)

    # each song = channel A, B, C byte code back to back, packed whole into banks
    placed, bank_i, used = [], 0, 0
    for i, (sid, chans, title) in enumerate(songs):
        blob = chans['A'] + chans['B'] + chans['C']
        assert len(blob) <= BANK_SIZE, f'{sid} is bigger than a bank'
        if used + len(blob) > BANK_SIZE:
            bank_i, used = bank_i + 1, 0
            assert bank_i < len(BANKS), 'music needs more banks than MUSIC_BANKS'
        co = [0, len(chans['A']), len(chans['A']) + len(chans['B'])]
        placed.append((BANKS[bank_i], blob, co))
        used += len(blob)
    banks_used = sorted({b for b, _, _ in placed})

    hdr = ['// Auto-generated by tools/mml2c.py from data/music/*.mml - do not edit',
           '#ifndef MUSIC_H', '#define MUSIC_H', '']
    for i, (sid, _, _) in enumerate(songs):
        hdr.append(f'#define SONG_{sid:<10} {i}')
    hdr += [f'#define SONG_COUNT     {len(songs)}', '',
            '// MUSIC_BANKS: ' + ', '.join(map(str, banks_used)), '',
            'extern const u16 g_pulse_period[96];   // channels A, B (pulse 1, 2)',
            'extern const u16 g_tri_period[96];     // channel C (triangle)',
            'extern const u8  g_song_bank[SONG_COUNT];       // PRG bank to map at $A000',
            'extern const u8* const g_song_chan[SONG_COUNT][3];  // A, B, C start (in that bank)',
            'extern const c8* const g_song_name[SONG_COUNT];', '', '#endif', '']
    src = ['// Auto-generated by tools/mml2c.py from data/music/*.mml - do not edit',
           '#include "nes.h"', '#include "music.h"', '']
    for i, ((sid, _, _), (bank, blob, _)) in enumerate(zip(songs, placed)):
        src.append(f'#pragma rodata-name (push, "BANK{bank:02d}")')
        src.append(f'static const u8 s_song{i}[{len(blob)}] = {{   // {sid}')
        for j in range(0, len(blob), 20):
            src.append('    ' + ', '.join(f'0x{b:02X}' for b in blob[j:j + 20]) + ',')
        src += ['};', '#pragma rodata-name (pop)', '']
    for name, table in (('g_pulse_period', pulse), ('g_tri_period', tri)):
        src.append(f'const u16 {name}[96] = {{')
        for j in range(0, 96, 12):
            src.append('    ' + ', '.join(str(p) for p in table[j:j + 12]) + ',')
        src += ['};', '']
    src.append('const u8 g_song_bank[SONG_COUNT] = { ' +
               ', '.join(str(b) for b, _, _ in placed) + ' };')
    src.append('const u8* const g_song_chan[SONG_COUNT][3] = {')
    for i, (_, _, co) in enumerate(placed):
        src.append('    { ' + ', '.join(f's_song{i} + {o}' for o in co) + ' },')
    src += ['};', '', 'const c8* const g_song_name[SONG_COUNT] = {']
    for _, _, title in songs:
        src.append(f'    "{title}",')
    src += ['};', '']

    out_c = os.path.splitext(args.output)[0] + '.c'
    os.makedirs(os.path.dirname(args.output) or '.', exist_ok=True)
    open(args.output, 'w').write('\n'.join(hdr))
    open(out_c, 'w').write('\n'.join(src))
    sizes = {b: sum(len(bl) for bk, bl, _ in placed if bk == b) for b in banks_used}
    print(f'Written {args.output} + {out_c}: {len(songs)} songs, banks ' +
          ', '.join(f'{b} ({n} bytes)' for b, n in sizes.items()), file=sys.stderr)

if __name__ == '__main__':
    main()
