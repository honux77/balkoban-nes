#!/usr/bin/env python3
"""ill2nes.py - story illustrations -> NES name table, attributes, CHR, palettes

    ill2nes.py                 convert every illustration the script uses
    ill2nes.py --only ch01     just one
    ill2nes.py --preview F     also write a contact sheet PNG

Canvas: 256x144 (32x18 tiles), screen rows 2-19 above the text box.

Source per illustration NAME, first found:
  1. art/ill/NAME.png       NES pixel art (redrawn). Converted exactly; it must
                            follow the rules below (tools/illcheck.py checks).
  2. art/ill/gen/NAME.png   pixel art made for the NES by tools/ill_imagegen.py
                            (OpenAI image API), auto-converted as in 3 but
                            scaled with a box filter and no colour boost.
  3. ../balkoban/story/ill/NAME.png  the MSX original, auto-converted:
                            crop + scale, 4 palettes fitted per 16x16 block,
                            similar tiles merged until the tile budget fits.
                            The result is also written to art/ill/auto/NAME.png
                            as a base to redraw on.
  4. src/gen/ill/NAME.bin   data converted earlier (originals are not in git)

NES rules: colours from the NES palette; colour 0 is black (0x0F) everywhere;
each 16x16 block uses black + at most 3 colours, and all blocks together use
at most 4 palettes of 3; palette 3 must hold white (0x30) and yellow (0x38)
(the text box uses it). Tiles: rows above the split come from pattern table
$0000 (255 tiles + blank), rows below from $1000 tiles 174-255 (82 tiles; the
text box uses the rest). An MMC3 IRQ switches tables at the split.

Output: src/gen/ill/NAME.bin, one per 8 KB bank (odd banks from ILL_BANK0):
  0  split (tile rows of the canvas that use $0000)
  1  n0: non-blank $0000 tiles (CHR holds n0 + 1, blank tile 0 first), 2: n1 ($1000 tiles)
  3  0
  4  palettes, 16 bytes
  20 attribute table bytes for screen rows 0-19 (40)
  60 name table rows 2-19 (576)
  636 CHR: n0 + 1 tiles for $0000, then n1 tiles for $1000 + TILE1_BASE*16
"""
import os, sys, argparse
import numpy as np
from PIL import Image, ImageEnhance, ImageOps

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from gfx2nes import NES_RGB, _lab
from story2nes import parse_script, SCRIPT

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MSX = os.environ.get('BALKOBAN_MSX', os.path.join(os.path.dirname(ROOT), 'balkoban'))
ART = os.path.join(ROOT, 'art', 'ill')
OUT = os.path.join(ROOT, 'src', 'gen', 'ill')

W, H = 256, 144
TR, TC = H // 8, W // 8            # 18 x 32 tiles
BR, BC = H // 16, W // 16          # 9 x 16 colour blocks
TOP_ROW = 2                        # screen tile row of the canvas
BUDGET0, BUDGET1 = 255, 82         # non-blank tiles from $0000 / $1000
TILE1_BASE = 174                   # first $1000 tile for the picture
ILL_BANK0 = 13
BLACK, WHITE, YELLOW = 0x0F, 0x30, 0x38
HEADER = 636

# Usable colours: no "blacker than black" column, 0x20 = 0x30
CAND = [i for i in range(64) if ((i & 15) < 13 and i != 0x20) or i in (0x2D, 0x3D)]
COLS = [BLACK] + [c for c in CAND if c != BLACK]
LAB = np.array([_lab(NES_RGB[c]) for c in COLS])
DIST = ((LAB[:, None] - LAB[None]) ** 2).sum(-1)           # colour index x colour index
CI = {c: i for i, c in enumerate(COLS)}


def to_lab(rgb):
    a = rgb.astype(float) / 255
    a = np.where(a <= 0.04045, a / 12.92, ((a + 0.055) / 1.055) ** 2.4)
    m = np.array([[0.4124, 0.3576, 0.1805], [0.2126, 0.7152, 0.0722], [0.0193, 0.1192, 0.9505]])
    xyz = a @ m.T / np.array([0.9505, 1.0, 1.089])
    f = np.where(xyz > 0.008856, np.cbrt(xyz), 7.787 * xyz + 16 / 116)
    return np.stack([116 * f[..., 1] - 16, 500 * (f[..., 0] - f[..., 1]), 200 * (f[..., 1] - f[..., 2])], -1)


def fit(im, method=Image.LANCZOS, top=0.5):
    """Crop to 16:9 (top = share of the cut taken from the top) and scale to 256x144."""
    im = im.convert('RGB')
    ar = W / H
    if im.width / im.height > ar:
        w = round(im.height * ar)
        im = im.crop(((im.width - w) // 2, 0, (im.width - w) // 2 + w, im.height))
    else:
        h = round(im.width / ar)
        y = round((im.height - h) * top)
        im = im.crop((0, y, im.width, y + h))
    return im.resize((W, H), method)


def blocks(a):
    """(144,256,...) -> (9,16,16,16,...) block view"""
    return a.reshape(BR, 16, BC, 16, *a.shape[2:]).swapaxes(1, 2)


#=============================================================================
# Auto conversion
#=============================================================================

def pal_cost(hist, pal):
    """hist (..., ncol) pixel counts per colour; pal list of colour indices"""
    return hist @ DIST[:, pal].min(1)


def refit(hist, pal, fixed):
    """Coordinate descent over the free slots of pal (colour indices)."""
    pal = list(pal)
    for _ in range(4):
        changed = False
        for s in range(len(pal)):
            if s in fixed:
                continue
            others = [p for k, p in enumerate(pal) if k != s]
            m = DIST[:, others].min(1)
            cost = hist @ np.minimum(m[:, None], DIST)         # every colour in slot s
            best = int(cost.argmin())
            if best != pal[s]:
                pal[s], changed = best, True
        if not changed:
            break
    return pal


def fit_palettes(bhist, restarts=400, init=None):
    """bhist (nblocks, ncol) -> 4 palettes (lists of 4 colour indices), block -> palette.
    Lloyd-style: assign blocks to their best palette, refit each palette to its
    blocks; started from several seeds (deterministic) and the lowest total
    error wins, since a bad start merges e.g. skin into the crate colours."""
    fixed3 = [0, CI[WHITE], CI[YELLOW]]
    total = bhist.sum(0)

    def lloyd(pals):
        for _ in range(15):
            costs = np.stack([pal_cost(bhist, p) for p in pals], 1)
            assign = costs.argmin(1)
            new = []
            for k, p in enumerate(pals):
                h = bhist[assign == k].sum(0)
                new.append(refit(h, p, {0, 1, 2} if k == 3 else {0}) if h.any() else p)
            if new == pals:
                break
            pals = new
        costs = np.stack([pal_cost(bhist, p) for p in pals], 1)
        return pals, costs.min(1).sum()

    # seed 0: one palette for everything, then split by the worst-served blocks
    pals = [refit(total, [0, 1, 2, 3], {0})]
    for _ in range(2):
        err = np.min([pal_cost(bhist, p) for p in pals], 0)
        pals.append(refit(bhist[np.argsort(-err)[:12]].sum(0), [0, 1, 2, 3], {0}))
    pals.append(refit(total, fixed3 + [1], {0, 1, 2}))
    best = lloyd(pals)
    if init:                     # e.g. the planned palettes: a good start
        r = lloyd([list(p) for p in init])
        if r[1] < best[1]:
            best = r
    rng = np.random.default_rng(1)
    for _ in range(restarts):
        seeds = rng.choice(len(bhist), 4, replace=False)
        pals = [refit(bhist[k], [0, 1, 2, 3], {0}) for k in seeds[:3]]
        pals.append(refit(bhist[seeds[3]], fixed3 + [1], {0, 1, 2}))
        r = lloyd(pals)
        if r[1] < best[1]:
            best = r
    pals = best[0]
    costs = np.stack([pal_cost(bhist, p) for p in pals], 1)
    return pals, costs.argmin(1)


def reduce_tiles(pat, tlab, budget):
    """pat (n,64) indices 0-3, tlab (n,4,3) Lab of each tile's 4 colours.
    Merge patterns until at most budget non-blank remain; returns new pat."""
    uniq, inv = np.unique(pat, axis=0, return_inverse=True)
    inv = inv.reshape(-1)
    blank = np.where(~uniq.any(1))[0]
    if len(uniq) - len(blank) <= budget:
        return pat
    n, m = len(pat), len(uniq)
    t1 = np.eye(4)[pat]                       # (n,64,4)
    u1 = np.eye(4)[uniq]                      # (m,64,4)
    dd = ((tlab[:, :, None] - tlab[:, None]) ** 2).sum(-1)    # (n,4,4)
    a = np.einsum('npa,nab->npb', t1, dd)
    cost = np.einsum('npb,mpb->nm', a, u1)    # tile i drawn with pattern j
    keep = np.ones(m, bool)
    always = np.zeros(m, bool)
    always[blank] = True
    while keep.sum() - always[keep].sum() > budget:
        idx = np.where(keep)[0]
        c = cost[:, idx]
        order = np.argsort(c, 1)[:, :2]
        best = c[np.arange(n), order[:, 0]]
        second = c[np.arange(n), order[:, 1]]
        inc = np.zeros(len(idx))
        np.add.at(inc, order[:, 0], second - best)
        inc[always[idx]] = np.inf
        keep[idx[int(inc.argmin())]] = False
    idx = np.where(keep)[0]
    choice = idx[cost[:, idx].argmin(1)]
    # medoid refinement: each cluster takes the member pattern that serves it best
    for j in set(choice.tolist()):
        if always[j]:
            continue
        members = np.where(choice == j)[0]
        cand = np.unique(inv[members])
        best = cand[cost[np.ix_(members, cand)].sum(0).argmin()]
        choice[members] = best
    return uniq[choice]


def planned(path):
    from ill_palettes import palettes
    return palettes(os.path.splitext(os.path.basename(path))[0])


def auto_convert(path, boost=True):
    """MSX original -> (palettes as NES codes, block palette (9,16), idx (144,256))"""
    # the originals are soft pastels: stretch contrast and saturation first, or
    # most of the picture lands on the same pale pink and grey NES colours
    # generated art is 3:2 with heads near the top: cut mostly from the bottom
    im = fit(Image.open(path), *((Image.LANCZOS, 0.5) if boost else (Image.BOX, 0.0)))
    if boost:
        im = ImageOps.autocontrast(im, cutoff=1)
        im = ImageEnhance.Color(ImageEnhance.Contrast(im).enhance(1.2)).enhance(1.6)
    rgb = np.asarray(im)
    lab = to_lab(rgb)
    near = ((lab[..., None, :] - LAB) ** 2).sum(-1).argmin(-1)         # (144,256) colour index
    bh = np.zeros((BR * BC, len(COLS)))
    for k, blk in enumerate(blocks(near).reshape(BR * BC, -1)):
        bh[k] = np.bincount(blk, minlength=len(COLS))
    plan = None if boost else planned(path)
    # the planned palettes (ill_palettes.py) are what the picture was asked to be
    # painted with; the model drifts from them, so they only seed the fit
    pals, assign = fit_palettes(bh, init=[[CI[c] for c in p] for p in plan] if plan else None)
    # slot order: P3 = black, white, yellow, x; others black + by lightness
    pals = [[p[0]] + sorted(p[1:], key=lambda c: LAB[c][0]) if k < 3 else p for k, p in enumerate(pals)]
    bpal = assign.reshape(BR, BC)
    # pixels -> nearest colour of their block's palette
    plab = LAB[np.array(pals)]                                  # (4,4,3)
    pl = plab[bpal].repeat(16, 0).repeat(16, 1)                 # (144,256,4,3)
    idx = ((lab[:, :, None] - pl) ** 2).sum(-1).argmin(-1)
    codes = [[COLS[c] for c in p] for p in pals]
    return codes, bpal, idx, lab


def tiles_of(idx):
    return idx.reshape(TR, 8, TC, 8).swapaxes(1, 2).reshape(TR, TC, 64)


def choose_split(idx):
    t = tiles_of(idx)
    best = None
    for s in range(1, TR + 1):
        u0 = len({bytes(x) for x in t[:s].reshape(-1, 64).astype(np.uint8) if x.any()})
        u1 = len({bytes(x) for x in t[s:].reshape(-1, 64).astype(np.uint8) if x.any()})
        score = min(BUDGET0 / max(u0, 1), BUDGET1 / max(u1, 1))
        if best is None or score > best[0]:
            best = (score, s)
    return best[1]


def auto_fit_budget(codes, bpal, idx):
    s = choose_split(idx)
    t = tiles_of(idx)
    tl = np.array([[_lab(NES_RGB[c]) for c in p] for p in codes])   # (4,4,3)
    tlab = tl[bpal.repeat(2, 0).repeat(2, 1)]                       # (18,32,4,3)
    out = t.copy()
    for rows, budget in ((slice(0, s), BUDGET0), (slice(s, TR), BUDGET1)):
        sub = t[rows].reshape(-1, 64)
        out[rows] = reduce_tiles(sub, tlab[rows].reshape(-1, 4, 3), budget).reshape(out[rows].shape)
    return out.reshape(TR, TC, 8, 8).swapaxes(1, 2).reshape(H, W), s


#=============================================================================
# Exact conversion of NES pixel art
#=============================================================================

def analyse(path):
    """-> (codes, bpal, idx, problems). problems: list of (block row, col, text) or (None, None, text)"""
    im = Image.open(path).convert('RGB')
    probs = []
    if im.size != (W, H):
        return None, None, None, [(None, None, f'size {im.size[0]}x{im.size[1]}, must be {W}x{H}')]
    rgb = np.asarray(im)
    lab = to_lab(rgb)
    d = ((lab[..., None, :] - LAB) ** 2).sum(-1)
    near = d.argmin(-1)
    far = d.min(-1) > 30
    for r, c in sorted({(y // 16, x // 16) for y, x in zip(*np.nonzero(far))}):
        probs.append((r, c, 'colour not in the NES palette'))
    sets = []
    for r in range(BR):
        for c in range(BC):
            s = set(np.unique(near[r * 16:r * 16 + 16, c * 16:c * 16 + 16]).tolist()) - {0}
            if len(s) > 3:
                probs.append((r, c, f'{len(s)} colours + black (max 3)'))
            sets.append(s)
    # group the block colour sets into 4 palettes (palette 3 holds white + yellow)
    pals = group_palettes([x for x in sets if len(x) <= 3])
    fits = []
    for k, x in enumerate(sets):
        fits.append([p for p in range(4) if x <= pals[p]])
        if not fits[-1] and len(x) <= 3:
            r, c = divmod(k, BC)
            probs.append((r, c, 'no palette left for these colours (max 4 palettes of 3)'))
    codes = []
    for k, p in enumerate(pals):
        if k == 3:
            rest = sorted(p - {CI[WHITE], CI[YELLOW]})
            lst = [0, CI[WHITE], CI[YELLOW]] + (rest or [CI[WHITE]])
        else:
            lst = [0] + sorted(p, key=lambda c: LAB[c][0])
            lst += [lst[-1]] * (4 - len(lst))
        codes.append([COLS[c] for c in lst])
    def block_idx(k, p):
        r, c = divmod(k, BC)
        lst = [CI[x] for x in codes[p]]
        blk = near[r * 16:r * 16 + 16, c * 16:c * 16 + 16]
        out = np.zeros_like(blk)
        for v in np.unique(blk):
            if v in lst:
                out[blk == v] = lst.index(v)
        return out

    def tiles(b):
        return [b[y:y + 8, x:x + 8].astype(np.uint8).tobytes() for y in (0, 8) for x in (0, 8)]
    # a block whose colours fit several palettes (e.g. one shared colour) takes
    # the palette whose 8x8 tiles the picture already has, or tiles multiply
    bpal = np.zeros(BR * BC, int)
    blk = {}
    seen = set()
    for k, f in enumerate(fits):
        if len(f) == 1:
            bpal[k] = f[0]
            blk[k] = block_idx(k, f[0])
            seen.update(tiles(blk[k]))
    for k, f in enumerate(fits):
        if len(f) > 1:
            cand = [(p, block_idx(k, p)) for p in f]
            bpal[k], blk[k] = max(cand, key=lambda pb: sum(t in seen for t in tiles(pb[1])))
            seen.update(tiles(blk[k]))
        elif not f:
            blk[k] = block_idx(k, 0)
    # then settle: each such block again, against the tiles of all the others
    from collections import Counter
    for _ in range(4):
        use = Counter(t for b in blk.values() for t in tiles(b))
        changed = False
        for k, f in enumerate(fits):
            if len(f) > 1:
                use.subtract(tiles(blk[k]))
                cand = [(p, block_idx(k, p)) for p in f]
                p, b = max(cand, key=lambda pb: (sum(use[t] > 0 for t in tiles(pb[1])), pb[0] == bpal[k]))
                changed |= p != bpal[k]
                bpal[k], blk[k] = p, b
                use.update(tiles(b))
        if not changed:
            break
    bpal = bpal.reshape(BR, BC)
    idx = np.zeros((H, W), int)
    for k, b in blk.items():
        r, c = divmod(k, BC)
        idx[r * 16:r * 16 + 16, c * 16:c * 16 + 16] = b
    return codes, bpal, idx, probs


def group_palettes(sets):
    """Pack colour sets (each <= 3 colours) into 4 palettes of 3, palette 3
    pre-filled with white + yellow. Search over the maximal sets; if they
    don't all fit, the packing that covers the most blocks wins."""
    count = {}
    for x in sets:
        count[frozenset(x)] = count.get(frozenset(x), 0) + 1
    maximal = [x for x in count if not any(x < y for y in count)]
    weight = {x: sum(n for y, n in count.items() if y <= x) for x in maximal}
    maximal.sort(key=lambda x: (-len(x), -weight[x]))   # big, common sets first
    best = [None, -1]
    nodes = [0]

    def coverage(pals):
        return sum(n for y, n in count.items() if any(y <= p for p in pals))

    def dfs(i, pals):
        nodes[0] += 1
        if nodes[0] > 100000 or best[1] == len(sets):
            return
        if i == len(maximal):
            c = coverage(pals)
            if c > best[1]:
                best[:] = [[set(p) for p in pals], c]
            return
        x = maximal[i]
        tried = set()
        for p in (3, 0, 1, 2):        # palette 3 (white, yellow) first
            u = frozenset(pals[p] | x)
            if len(u) <= 3 and (p, u) not in tried:
                tried.add((p, u))
                old = pals[p]
                pals[p] = u
                dfs(i + 1, pals)
                pals[p] = old
                if not old:
                    break            # empty palettes are interchangeable
        dfs(i + 1, pals)             # leave this set out (reported as a problem)
    dfs(0, [frozenset(), frozenset(), frozenset(), frozenset({CI[WHITE], CI[YELLOW]})])
    return best[0]


def tile_problems(idx):
    """Split feasibility for exact art: (split or None, message)"""
    t = tiles_of(idx)
    for s in range(TR, 0, -1):
        u0 = len({bytes(x) for x in t[:s].reshape(-1, 64).astype(np.uint8) if x.any()})
        u1 = len({bytes(x) for x in t[s:].reshape(-1, 64).astype(np.uint8) if x.any()})
        if u0 <= BUDGET0 and u1 <= BUDGET1:
            return s, f'{u0}/{BUDGET0} tiles above row {s}, {u1}/{BUDGET1} below'
    allu = len({bytes(x) for x in t.reshape(-1, 64).astype(np.uint8) if x.any()})
    return None, f'{allu} different tiles; no split fits {BUDGET0} + {BUDGET1}'


#=============================================================================
# Output
#=============================================================================

def build_bin(codes, bpal, idx, split):
    t = tiles_of(idx).astype(np.uint8)
    nt = np.zeros((TR, TC), np.uint8)
    chr0, chr1 = [bytes(16)], []
    ids0, ids1 = {}, {}
    for r in range(TR):
        for c in range(TC):
            p = t[r, c]
            if not p.any():
                continue                                  # tile 0: blank in both tables
            key = bytes(p)
            ids, chrs, base = (ids0, chr0, 0) if r < split else (ids1, chr1, TILE1_BASE)
            if key not in ids:
                px = p.reshape(8, 8)
                lo = bytes(int(''.join(str(v & 1) for v in row), 2) for row in px)
                hi = bytes(int(''.join(str(v >> 1) for v in row), 2) for row in px)
                ids[key] = base + len(chrs)
                chrs.append(lo + hi)
            nt[r, c] = ids[key]
    if len(chr0) > BUDGET0 + 1 or len(chr1) > BUDGET1:
        raise ValueError(f'too many tiles: {len(chr0) - 1} + {len(chr1)}')
    # attributes for screen rows 0-19: block row 0 = screen rows 0-1 (empty)
    sb = np.zeros((10, BC), int)
    sb[1:] = bpal
    at = bytearray()
    for ar in range(5):
        for ac in range(8):
            q = sb[2 * ar:2 * ar + 2, 2 * ac:2 * ac + 2]
            at.append(q[0, 0] | q[0, 1] << 2 | q[1, 0] << 4 | q[1, 1] << 6)
    pal = bytes(c for p in codes for c in p)
    data = bytes((split, len(chr0) - 1, len(chr1), 0)) + pal + bytes(at) + nt.tobytes() + b''.join(chr0) + b''.join(chr1)
    assert len(data) <= 8192
    return data


def preview_of(data):
    """Render a .bin back to an image (what the NES shows)."""
    split, n0, n1 = data[0], data[1], data[2]
    pal = list(data[4:20])
    at = data[20:60]
    nt = np.frombuffer(data[60:636], np.uint8).reshape(TR, TC)
    chrs = data[HEADER:]
    img = np.zeros((H, W, 3), np.uint8)
    for r in range(TR):
        for c in range(TC):
            v = int(nt[r, c])
            if v == 0:
                tile = bytes(16)
            elif r < split:
                tile = chrs[v * 16:v * 16 + 16]
            else:
                o = (n0 + 1 + v - TILE1_BASE) * 16
                tile = chrs[o:o + 16]
            sr, sc = r + TOP_ROW, c
            a = at[(sr // 4) * 8 + sc // 4] >> (((sr & 2) << 1) | (sc & 2)) & 3
            for y in range(8):
                for x in range(8):
                    ci = (tile[y] >> (7 - x) & 1) | (tile[y + 8] >> (7 - x) & 1) << 1
                    img[r * 8 + y, c * 8 + x] = NES_RGB[pal[a * 4 + ci]]
    return Image.fromarray(img)


def ill_names():
    names = []
    for _, _, items in parse_script(SCRIPT):
        for it in items:
            if it[0] == 'ill' and it[1] not in names:
                names.append(it[1])
    return names


def convert(name, log=print):
    redraw = os.path.join(ART, name + '.png')
    gen = os.path.join(ART, 'gen', name + '.png')
    orig = os.path.join(MSX, 'story', 'ill', name + '.png')
    binp = os.path.join(OUT, name + '.bin')
    if os.path.exists(redraw):
        codes, bpal, idx, probs = analyse(redraw)
        split, msg = (None, '') if probs else tile_problems(idx)
        if probs or split is None:
            sys.exit(f'ill2nes: {redraw} breaks the NES rules (run tools/illcheck.py): '
                     + '; '.join(p[2] for p in probs[:3]) + msg)
        data = build_bin(codes, bpal, idx, split)
        src = 'art (exact), ' + msg
    elif os.path.exists(gen) or os.path.exists(orig):
        boost = not os.path.exists(gen)
        codes, bpal, idx, _ = auto_convert(orig if boost else gen, boost)
        idx, split = auto_fit_budget(codes, bpal, idx)
        data = build_bin(codes, bpal, idx, split)
        os.makedirs(os.path.join(ART, 'auto'), exist_ok=True)
        base = os.path.join(ART, 'auto', name + '.png')
        # the base must survive the exact conversion (it is the starting point
        # for a hand redraw): re-read it the exact way, reduce again if a block
        # that fits several palettes got other tiles, and keep that form
        for _ in range(5):
            preview_of(data).save(base)
            codes, bpal, idx, probs = analyse(base)
            split, _ = tile_problems(idx)
            if split is not None:
                data = build_bin(codes, bpal, idx, split)
                break
            idx, split = auto_fit_budget(codes, bpal, idx)
            data = build_bin(codes, bpal, idx, split)
        else:
            sys.exit(f'ill2nes: {name}: the auto base does not settle under the exact conversion')
        preview_of(data).save(base)
        src = (f'auto from the {"MSX original" if boost else "generated pixel art"}, '
               f'split {split}, tiles {data[1]}+{data[2]}')
    elif os.path.exists(binp):
        log(f'  ill {name:9s} kept (no source)')
        return open(binp, 'rb').read()
    else:
        sys.exit(f'ill2nes: no source for illustration {name}')
    os.makedirs(OUT, exist_ok=True)
    open(binp, 'wb').write(data)
    log(f'  ill {name:9s} {src}')
    return data


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--only')
    ap.add_argument('--preview')
    args = ap.parse_args()
    names = ill_names()
    datas = []
    for name in names:
        if args.only and name != args.only:
            datas.append(open(os.path.join(OUT, name + '.bin'), 'rb').read())
        else:
            datas.append(convert(name))
    with open(os.path.join(ROOT, 'src', 'gen', 'ill.s'), 'w') as f:
        f.write('; Auto-generated by tools/ill2nes.py - do not edit\n'
                '; One illustration per bank (see the format in tools/ill2nes.py)\n')
        for i, name in enumerate(names):
            f.write(f'.segment "BANK{ILL_BANK0 + 2 * i:02d}"\n    .incbin "{name}.bin"\n')
    with open(os.path.join(ROOT, 'src', 'gen', 'ill.h'), 'w') as f:
        f.write('// Auto-generated by tools/ill2nes.py - do not edit\n#ifndef ILL_H\n#define ILL_H\n\n'
                f'#define ILL_BANK0       {ILL_BANK0}   // illustration i is in bank ILL_BANK0 + 2 * i\n'
                f'#define ILL_TOP_ROW     {TOP_ROW}\n#define ILL_ROWS        {TR}\n'
                f'#define ILL_TILE1_BASE  {TILE1_BASE}\n#define ILL_HEADER      {HEADER}\n\n#endif\n')
    if args.preview:
        sheet = Image.new('RGB', (W * 3 + 16, (H + 8) * ((len(names) + 2) // 3)))
        for i, d in enumerate(datas):
            sheet.paste(preview_of(d), ((i % 3) * (W + 8), (i // 3) * (H + 8)))
        sheet.save(args.preview)


if __name__ == '__main__':
    main()
