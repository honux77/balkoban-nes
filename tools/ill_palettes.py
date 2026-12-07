"""ill_palettes.py - planned NES palettes per illustration (cutscene style)

Shared by ill_imagegen.py (the colours are written into the prompt, so the
image model paints with them) and ill2nes.py (the conversion uses
these palettes as the starting point of its palette fit; the image model
drifts from them, so the fit keeps whatever matches the picture better).

Roles, as Famicom cutscenes do it:
  0 background   one hue in three steps; the rest of the picture is black
  1 skin + hair  shared by everyone
  2 clothes      the heroine's outfit colours
  3 text box     white + cream yellow (fixed, used by the text box) + accent
Colour 0 of every palette is black (backdrop, outlines, empty background).
"""

SKIN = (0x17, 0x27, 0x37)            # brown hair and boxes, skin shadow, light peach skin

PLANS = {
    # name: background hue (dark -> light), heroine's clothes, accent, setting hint
    'prologue': {'bg': (0x08, 0x18, 0x28), 'clothes': (0x12, 0x23, 0x30), 'accent': 0x16,
                 'bg_desc': 'a big open loading-dock door with golden morning light and silhouettes of box mountains'},
    'ch01': {'bg': (0x0C, 0x1C, 0x2C), 'clothes': (0x01, 0x21, 0x31), 'accent': 0x16,
             'bg_desc': 'one row of warehouse shelves with numbered bays, in teal tones'},
    'ch02': {'bg': (0x02, 0x12, 0x22), 'clothes': (0x25, 0x35, 0x38), 'accent': 0x16,
             'bg_desc': 'a rolling cart of cartons and a shelf edge, in cool blue tones'},
    'ch03': {'bg': (0x03, 0x13, 0x23), 'clothes': (0x11, 0x24, 0x34), 'accent': 0x28,
             'bg_desc': 'a dark aisle in violet darkness crossed by one yellow flashlight beam'},
    'ch04': {'bg': (0x01, 0x11, 0x21), 'clothes': (0x18, 0x28, 0x38), 'accent': 0x16,
             'bg_desc': 'a tall shelf edge in blue dusk and, far away, one hanging lamp over the hero'},
    'ch05': {'bg': (0x06, 0x16, 0x26), 'clothes': (0x12, 0x37, 0x30), 'accent': 0x25,
             'bg_desc': 'warm red-orange pub lights and a simple table edge'},
    'ch06': {'bg': (0x2D, 0x10, 0x3D), 'clothes': (0x06, 0x16, 0x30), 'accent': 0x11,
             'bg_desc': 'a big grey warehouse window frame with pale light'},
    'ch07': {'bg': (0x06, 0x16, 0x26), 'clothes': (0x01, 0x27, 0x37), 'accent': 0x31,
             'bg_desc': 'a conveyor line with fallen boxes under a red warning light'},
    'ch08': {'bg': (0x01, 0x11, 0x21), 'clothes': (0x18, 0x31, 0x30), 'accent': 0x16,
             'bg_desc': 'a dividing shelf between two lonely blue-lit warehouse halls'},
    'ch09': {'bg': (0x02, 0x12, 0x22), 'clothes': (0x0C, 0x1C, 0x2C), 'accent': 0x16,
             'bg_desc': 'shelves and flying boxes with speed lines, in blue tones'},
    'ch10': {'bg': (0x16, 0x26, 0x36), 'clothes': (0x25, 0x35, 0x30), 'accent': 0x28,
             'bg_desc': 'a warehouse wall edge and a big sunset sky glow'},
    'ch11': {'bg': (0x01, 0x11, 0x21), 'clothes': (0x12, 0x23, 0x33), 'accent': 0x28,
             'bg_desc': 'rain streaks, an umbrella, a street lamp and its reflection in a puddle, in blue'},
    'end1': {'bg': (0x08, 0x18, 0x28), 'clothes': (0x01, 0x12, 0x30), 'accent': 0x16,
             'bg_desc': 'high warehouse windows pouring golden evening light onto an empty tidy floor'},
    'end2': {'bg': (0x15, 0x25, 0x35), 'clothes': (0x11, 0x21, 0x31), 'accent': 0x16,
             'bg_desc': 'part of a big heart made of cardboard boxes on the floor, with soft pink glow'},
    'end3': {'bg': (0x0A, 0x1A, 0x2A), 'clothes': (0x28, 0x38, 0x30), 'accent': 0x16,
             'bg_desc': 'a bright doorway and a waved document, in fresh green tones'},
    'end4': {'bg': (0x02, 0x12, 0x22), 'clothes': (0x14, 0x24, 0x34), 'accent': 0x28,
             'bg_desc': 'a rooftop railing, a full moon and a few city lights in deep blue night'},
    'end5': {'bg': (0x11, 0x21, 0x31), 'clothes': (0x15, 0x25, 0x35), 'accent': 0x28,
             'bg_desc': 'blue sky and sparkling sea with a strip of sand (use the skin colours for sand)'},
}


def palettes(name):
    """4 palettes of 4 NES colours, or None if the scene has no plan"""
    p = PLANS.get(name)
    if not p:
        return None
    return [[0x0F, *p['bg']], [0x0F, *SKIN], [0x0F, *p['clothes']], [0x0F, 0x30, 0x38, p['accent']]]
