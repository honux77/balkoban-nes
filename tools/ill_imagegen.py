#!/usr/bin/env python3
"""ill_imagegen.py - redraw the story illustrations as Famicom-style pixel art
with the OpenAI image API, so they convert to the NES cleanly

    OPENAI_API_KEY=... tools/ill_imagegen.py --only ch01        one scene
    tools/ill_imagegen.py                                        every scene
    tools/ill_imagegen.py --dry-run --only ch01                  print the prompt

For each illustration NAME the MSX original (../balkoban/story/ill/NAME.png)
is sent as the reference image to the edits endpoint with a prompt that
keeps its composition and characters but asks for flat, low-colour pixel
art drawn for the NES rules (big 16x16 colour areas, black outlines, few
distinct details). Character and scene text comes from the MSX repo's
tmp/imagegen/v2/prompts.jsonl (the prompts the originals were made with).

Output: art/ill/gen/NAME.png (raw, not in git), then tools/ill2nes.py picks
it up (auto conversion without the pastel contrast boost). Existing files
are kept unless --force. The API key: OPENAI_API_KEY, else ../balkoban/.env.
"""
import os, sys, json, base64, argparse, uuid, time
import ssl, urllib.request, urllib.error

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MSX = os.environ.get('BALKOBAN_MSX', os.path.join(os.path.dirname(ROOT), 'balkoban'))
PROMPTS = os.path.join(MSX, 'tmp', 'imagegen', 'v2', 'prompts.jsonl')
OUT = os.path.join(ROOT, 'art', 'ill', 'gen')
API = 'https://api.openai.com/v1/images/edits'

STYLE = (
    "Redraw the reference illustration as an 8-bit Famicom / NES era pixel-art event scene, like a late-1980s "
    "Japanese adventure or romance game on the Famicom. Keep the same composition, camera, characters, poses, "
    "outfits and mood as the reference, but repaint everything for the NES:\n"
    "- Chunky pixel art at a native 256x144 look (every art pixel is a clean square block), wide 16:9 framing.\n"
    "- Flat solid colour areas only. No gradients, no soft shading, no paper or watercolor texture, no noise, "
    "no anti-aliasing, almost no dithering.\n"
    "- Clean black outlines around characters and main objects; black is also the darkest shadow colour.\n"
    "- Very limited palette from the NES colour set: about 12 colours in the whole picture, at most 3 colours "
    "plus black inside any 16x16 pixel area. Use large simple colour regions; skin, hair and clothes each "
    "1-2 tones.\n"
    "- Very simple background: a few large plain colour areas and one or two repeating patterns (a shelf row, "
    "stacked boxes, floor lines), little detail, so the picture needs few distinct 8x8 tiles.\n"
    "- Characters large: close-up framing from about the waist or chest up, filling most of the frame height, "
    "faces big and readable with simple anime pixel features.\n"
    "- Skin: light peach (NES colours 0x37 / 0x36 with 0x27 only for shadows), never orange.\n"
    "- The picture will be cropped to 16:9: keep heads and important details out of the top 6% and the bottom 10%.\n"
    "- Fill the whole frame edge to edge. No text, no letters, no logos, no UI, no dialogue box, no border."
)

EXTRA = {   # scenes the v2 prompts don't have
    'end5': "Scene (end5): The next summer, the couple's first vacation at the seaside. Bright sunny beach, sparkling "
            "sea, blue sky. Suyeong, in a summer outfit (light sundress or swim cover-up and straw hat), runs ahead "
            "barefoot on the sand, turning back with a big happy smile and waving. Namju follows, seen from behind. "
            "Cheerful, sunny, hopeful ending.",
}


def scene_text(name):
    return _scene_text(name).replace('(same face, eyes, painting style and color mood)',
                                     '(same face and eyes, redrawn in the pixel style above)')


def _scene_text(name):
    for line in open(PROMPTS, encoding='utf-8'):
        d = json.loads(line)
        if d['out'] == name + '.png':
            p = d['prompt']
            return p[p.index('Characters:'):] if 'Characters:' in p else p
    if name in EXTRA:
        for line in open(PROMPTS, encoding='utf-8'):     # characters from any scene
            p = json.loads(line)['prompt']
            if 'Characters:' in p:
                chars = p[p.index('Characters:'):p.index('\nScene')]
                return chars + '\n' + EXTRA[name]
    sys.exit(f'ill_imagegen: no prompt for {name}')


def ssl_context():
    """python.org builds on macOS ship without CA certificates: use certifi or the system file"""
    try:
        import certifi
        return ssl.create_default_context(cafile=certifi.where())
    except ImportError:
        pass
    if os.path.exists('/etc/ssl/cert.pem'):
        return ssl.create_default_context(cafile='/etc/ssl/cert.pem')
    return ssl.create_default_context()


def env_key(path):
    """OPENAI_API_KEY from a .env file (the MSX repo's, git-ignored)"""
    try:
        for line in open(path):
            k, _, v = line.strip().partition('=')
            if k.strip() == 'OPENAI_API_KEY':
                return v.strip().strip('"\'')
    except OSError:
        pass
    return None


def multipart(fields, files):
    b = uuid.uuid4().hex
    out = bytearray()
    for k, v in fields.items():
        out += f'--{b}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode()
    for k, (fname, data) in files.items():
        out += (f'--{b}\r\nContent-Disposition: form-data; name="{k}"; filename="{fname}"\r\n'
                'Content-Type: image/png\r\n\r\n').encode() + data + b'\r\n'
    out += f'--{b}--\r\n'.encode()
    return bytes(out), f'multipart/form-data; boundary={b}'


def hexrgb(c):
    from gfx2nes import NES_RGB
    return '#%02X%02X%02X' % NES_RGB[c]


def cutscene_style(name):
    """Famicom cutscene prompt with the planned palette (tools/ill_palettes.py)"""
    from ill_palettes import PLANS, SKIN
    p = PLANS[name]
    col = lambda cs: ', '.join(hexrgb(c) for c in cs)
    return (
        "Redraw the reference illustration as a Famicom (NES) game cutscene, in the style of late-1980s Famicom "
        "cinematic scenes and Famicom adventure games. Keep the characters, outfits, poses, expressions and "
        "story moment of the reference, but restage it the way NES artists did:\n"
        "- Chunky pixel art at a native 256x144 look (every art pixel a clean square block), 16:9 framing.\n"
        "- Close-up framing: the characters are large, shown from about the chest or waist up, and fill most of "
        "the frame height. Faces big and readable with simple anime pixel features.\n"
        "- Solid BLACK background behind the characters for at least half of the picture. Only a small, simple "
        f"hint of the setting: {p['bg_desc']}, drawn with few details and repeating shapes, fading into black.\n"
        "- Flat colour areas, no gradients, no texture, no anti-aliasing; black outlines; black is also the "
        "deepest shadow. Dithering only for a large sky or glow, if at all.\n"
        "- Use ONLY these exact 13 colours and nothing else:\n"
        f"  black #000000;\n"
        f"  setting / background (one hue, three steps): {col(p['bg'])};\n"
        f"  hair and skin for everyone: dark brown hair {hexrgb(SKIN[0])}, skin shadow {hexrgb(SKIN[1])}, "
        f"light peach skin {hexrgb(SKIN[2])};\n"
        f"  the heroine's clothes: {col(p['clothes'])};\n"
        f"  white {hexrgb(0x30)}, cream {hexrgb(0x38)} and one accent {hexrgb(p['accent'])} for small details "
        "(hairband, eyes, highlights).\n"
        "  Cardboard boxes use the hair and skin browns.\n"
        "  The hero's clothes reuse the clothes colours or the background hue; make him mostly a dark silhouette.\n"
        "- Keep colour regions large and simple: in any 16x16 pixel area use black plus colours from only ONE of "
        "the groups above (background, hair+skin, clothes, white/cream/accent). Put black outlines between "
        "regions of different groups.\n"
        "- The picture is cropped to 16:9: keep heads out of the top 6% and important things out of the bottom 10%.\n"
        "- No text, no letters, no logos, no UI, no dialogue box, no border."
    )


def generate(name, args, key):
    ref = os.path.join(MSX, 'story', 'ill', name + '.png')
    from ill_palettes import PLANS
    prompt = (cutscene_style(name) if name in PLANS else STYLE) + '\n\n' + scene_text(name)
    if args.dry_run:
        print(f'--- {name} (reference {ref})\n{prompt}\n')
        return
    out = os.path.join(OUT, name + '.png')
    if os.path.exists(out) and not args.force:
        print(f'  {name}: exists, skipped (--force to redo)')
        return
    fields = {'model': args.model, 'prompt': prompt, 'size': '1536x1024', 'quality': args.quality, 'n': '1'}
    if args.fidelity:
        fields['input_fidelity'] = 'high'
    body, ctype = multipart(fields, {'image[]': (name + '.png', open(ref, 'rb').read())})
    req = urllib.request.Request(API, data=body, method='POST',
                                 headers={'Authorization': f'Bearer {key}', 'Content-Type': ctype})
    t0 = time.time()
    try:
        with urllib.request.urlopen(req, timeout=600, context=ssl_context()) as r:
            d = json.load(r)
    except urllib.error.HTTPError as e:
        sys.exit(f'ill_imagegen: {name}: HTTP {e.code}: {e.read().decode(errors="replace")[:500]}')
    os.makedirs(OUT, exist_ok=True)
    open(out, 'wb').write(base64.b64decode(d['data'][0]['b64_json']))
    print(f'  {name}: {out} ({time.time() - t0:.0f} s)')


def main():
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    from ill2nes import ill_names
    ap = argparse.ArgumentParser()
    ap.add_argument('--only', help='comma-separated names')
    ap.add_argument('--model', default='gpt-image-2')
    ap.add_argument('--quality', default='high', choices=['low', 'medium', 'high'])
    ap.add_argument('--fidelity', action='store_true', help='input_fidelity=high (closer to the reference)')
    ap.add_argument('--force', action='store_true')
    ap.add_argument('--dry-run', action='store_true')
    args = ap.parse_args()
    names = ill_names()
    if args.only:
        names = [n for n in names if n in args.only.split(',')]
    key = os.environ.get('OPENAI_API_KEY') or env_key(os.path.join(MSX, '.env'))
    if not key and not args.dry_run:
        sys.exit('ill_imagegen: set OPENAI_API_KEY')
    for n in names:
        generate(n, args, key)


if __name__ == '__main__':
    main()
