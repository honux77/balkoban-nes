"""ill_palettes.py - planned NES palettes per illustration (cutscene style)

Shared by ill_imagegen.py (the colours are written into the prompt, so the
image model paints with them) and ill2nes.py (the conversion uses exactly
these palettes instead of fitting its own).

Roles, as Famicom cutscenes do it:
  0 background   one hue in three steps; the rest of the picture is black
  1 skin + hair  shared by everyone
  2 clothes      the heroine's outfit colours
  3 text box     white + cream yellow (fixed, used by the text box) + accent
Colour 0 of every palette is black (backdrop, outlines, empty background).
"""

SKIN = (0x17, 0x27, 0x37)            # brown hair and boxes, skin shadow, light peach skin

PLANS = {
    'ch01': {
        'bg': (0x0C, 0x1C, 0x2C),        # cool teal warehouse
        'clothes': (0x01, 0x21, 0x31),   # navy shorts, blue shirt, pale blue
        'accent': 0x16,                  # red hairband
        'bg_desc': 'one row of warehouse shelves with numbered bays, in teal tones',
    },
}


def palettes(name):
    """4 palettes of 4 NES colours, or None if the scene has no plan"""
    p = PLANS.get(name)
    if not p:
        return None
    return [[0x0F, *p['bg']], [0x0F, *SKIN], [0x0F, *p['clothes']], [0x0F, 0x30, 0x38, p['accent']]]
