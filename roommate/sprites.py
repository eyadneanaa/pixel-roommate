"""All pixel art for Pixel Roommate, drawn in code (no image files).

A sprite is a list of strings: each character is a palette key and '.' is
transparent. Sprites are rendered at 1 image pixel per art pixel and scaled
up with nearest-neighbour so they stay crisp. Rendered pixmaps are cached,
so each pose is built once.
"""
import math

from PySide6.QtCore import QPointF, Qt
from PySide6.QtGui import QColor, QImage, QPainter, QPixmap, QTransform

from .pet import CLOSET_H, CLOSET_W, GUN_PIVOT

CHAR_W, CHAR_H = 14, 18
DANCER_W, DANCER_H = 18, 24
DESK_SET_W, DESK_SET_H = 38, 24   # desk + mug + laptop + plant
BED_W, BED_H = 36, 28

PALETTE = {
    "k": "#2a1f33",  # outline
    "h": "#4a2f27",  # hair
    "s": "#f2c29b",  # skin
    "e": "#1d1a2b",  # eyes
    "w": "#ffffff",
    "m": "#a5453f",  # open mouth
    "r": "#ee8f8f",  # blush
    "t": "#4f8bd6",  # shirt
    "T": "#3a68a8",  # shirt shade
    "p": "#3b3b55",  # pants
    "b": "#1f1d27",  # shoes
    "W": "#ffffff",  # hit flash
    "y": "#ffd84a", "Y": "#fff6b0",  # stars, coins, brass
    "z": "#dce9ff",  # Zzz
    "d": "#7cc7ff", "D": "#e0f5ff",  # sweat
    "R": "#e84a4a",  # anger mark, tie, sash
    "f": "#ff8fb1", "F": "#ffd0de",  # hand fan, slippers
    "g": "#c8cbd8", "G": "#8f94a8",  # laptop / disco ball / glass cracks
    "c": "#7dffa0",  # floating code digits, gamer LEDs
    "n": "#ff9ad5", "N": "#7fe3ff",  # music notes
    "H": "#ff5f87",  # heart
    "q": "#f7a58f",  # bump on the head
    "B": "#5a7fc2", "j": "#7b9bd6", "C": "#43629b",  # blanket
    "l": "#62b85c", "L": "#3f8a45",  # plant
    "o": "#8c4a2f", "O": "#c9734a",  # pot, gun wood, cane, felt hat
    "M": "#5b5f70", "K": "#1c1b22",  # gun metal, near-black
    "S": "#ff9a3c",  # muzzle flash orange
    "a": "#8e5bc4", "A": "#6b3f9e",  # hoodie
    "x": "#2b3150", "X": "#1d2238",  # suit
    "P": "#a9cff2", "Q": "#7fa9dc",  # pajamas
    "Z": "#2d2d3a",  # gamer tee
    "V": "#5f6b3a", "v": "#47512b", "J": "#8a9659",  # military olive + camo
    "i": "#1f9e8f", "I": "#157367",  # dancer dress
    "u": "#c77dba",  # veil
    "U": "#b8326e",  # hip scarf
}

# ---------------------------------------------------------------- character
# 14 x 18, front-facing. Faces, arms and legs are stamped on top of this.
BASE = [
    "....kkkkkk....",
    "...khhhhhhk...",
    "..khhhhhhhhk..",
    "..khhhhhhhhk..",
    "..khsssssshk..",
    "..kssssssssk..",
    "..kssssssssk..",
    "..kssssssssk..",
    "..kssssssssk..",
    "..kssssssssk..",
    "...kssssssk...",
    "....kkkkkk....",
    "...kttttttk...",
    "..kttttttttk..",
    "..kTTTTTTTTk..",
    "...kppppppk...",
    "..............",
    "..............",
]


def _px(points, c):
    return [(x, y, c) for x, y in points]


def _ring(cx, cy, skip):
    ring = [(-1, -1), (0, -1), (1, -1), (1, 0), (1, 1), (0, 1), (-1, 1), (-1, 0)]
    return [(cx + dx, cy + dy, "e") for i, (dx, dy) in enumerate(ring) if i != skip]


EYES = {
    "open": _px([(4, 6), (4, 7), (9, 6), (9, 7)], "e"),
    "look_l": _px([(3, 6), (3, 7), (8, 6), (8, 7)], "e"),
    "look_r": _px([(5, 6), (5, 7), (10, 6), (10, 7)], "e"),
    "closed": _px([(3, 7), (4, 7), (9, 7), (10, 7)], "e"),
    "happy": _px([(3, 7), (4, 6), (5, 7), (8, 7), (9, 6), (10, 7)], "e"),
    "hurt": _px([(3, 5), (4, 6), (3, 7), (10, 5), (9, 6), (10, 7)], "e"),
    "x": _px([(3, 5), (5, 5), (4, 6), (3, 7), (5, 7),
              (8, 5), (10, 5), (9, 6), (8, 7), (10, 7)], "e"),
    "swirl1": _ring(4, 6, 2) + _ring(9, 6, 2),
    "swirl2": _ring(4, 6, 6) + _ring(9, 6, 6),
    "angry": _px([(4, 7), (9, 7)], "e")
    + _px([(3, 5), (4, 5), (5, 6), (10, 5), (9, 5), (8, 6)], "k"),
}

MOUTHS = {
    "smile": _px([(5, 8), (8, 8), (6, 9), (7, 9)], "k"),
    "open": _px([(6, 8), (7, 8), (6, 9), (7, 9)], "m"),
    "big": _px([(5, 8), (6, 8), (7, 8), (8, 8), (6, 9), (7, 9)], "m"),
    "flat": _px([(5, 9), (6, 9), (7, 9), (8, 9)], "k"),
    "frown": _px([(6, 8), (7, 8), (5, 9), (8, 9)], "k"),
    "wavy": _px([(5, 9), (6, 8), (7, 9), (8, 8)], "k"),
    "grit": _px([(5, 8), (6, 8), (7, 8), (8, 8)], "w") + _px([(5, 9), (6, 9), (7, 9), (8, 9)], "k"),
}

_L_DOWN = [(2, 12, "t"), (1, 13, "t"), (1, 14, "t"), (1, 15, "s")]
_R_DOWN = [(11, 12, "t"), (12, 13, "t"), (12, 14, "t"), (12, 15, "s")]
_R_UP = [(11, 12, "t"), (12, 11, "t")]
_ELBOWS = [(2, 12, "t"), (11, 12, "t"), (2, 13, "t"), (11, 13, "t")]

ARMS = {
    "down": _L_DOWN + _R_DOWN,
    "wave1": _L_DOWN + _R_UP + [(12, 10, "t"), (12, 9, "s")],
    "wave2": _L_DOWN + _R_UP + [(13, 10, "t"), (13, 9, "s")],
    "hi_l": _R_DOWN + [(2, 12, "t"), (1, 11, "t"), (0, 10, "t"), (0, 9, "s")],
    "flail": [(2, 12, "t"), (1, 11, "t"), (0, 10, "t"), (0, 9, "s")]
    + _R_UP + [(13, 10, "t"), (13, 9, "s")],
    "fan1": _L_DOWN + _R_UP + [(12, 10, "s")],
    "fan2": _L_DOWN + _R_UP + [(13, 10, "s")],
    "rub1": _L_DOWN + _R_UP + [(12, 10, "t")]
    + _px([(12, 9), (12, 8), (12, 7), (12, 6), (12, 5), (11, 4), (11, 3), (10, 3)], "s"),
    "rub2": _L_DOWN + _R_UP + [(12, 10, "t")]
    + _px([(12, 9), (12, 8), (12, 7), (12, 6), (12, 5), (12, 4), (11, 3), (11, 2), (10, 2)], "s"),
    # hands must stay above row 14: that row is hidden behind the desk top
    "type1": _ELBOWS + [(3, 13, "s"), (10, 12, "s")],
    "type2": _ELBOWS + [(3, 12, "s"), (10, 13, "s")],
    "hips": [(2, 12, "t"), (1, 13, "t"), (2, 14, "s"), (11, 12, "t"), (12, 13, "t"), (11, 14, "s")],
    "run1": [(2, 12, "t"), (1, 12, "t"), (1, 11, "s")] + _R_DOWN,
    "run2": _L_DOWN + [(11, 12, "t"), (12, 12, "t"), (12, 11, "s")],
    # holding the AK: grip hand at (13,12) / (0,12), other hand on the handguard side
    "aim_r": [(2, 12, "t"), (3, 13, "t"), (4, 13, "s"), (11, 12, "t"), (12, 12, "t"), (13, 12, "s")],
    "aim_l": [(11, 12, "t"), (10, 13, "t"), (9, 13, "s"), (2, 12, "t"), (1, 12, "t"), (0, 12, "s")],
}

LEGS = {
    "stand": _px([(4, 16), (5, 16), (8, 16), (9, 16)], "p")
    + _px([(3, 17), (4, 17), (5, 17), (8, 17), (9, 17), (10, 17)], "b"),
    "walk1": _px([(3, 16), (4, 16), (5, 16), (8, 17), (9, 17), (10, 17)], "b")
    + _px([(8, 16), (9, 16)], "p"),
    "walk2": _px([(3, 17), (4, 17), (5, 17), (8, 16), (9, 16), (10, 16)], "b")
    + _px([(4, 16), (5, 16)], "p"),
    "sit": _px([(1, 16), (12, 16)], "b")
    + _px([(2, 16), (3, 16), (4, 16), (9, 16), (10, 16), (11, 16)], "p"),
    "none": [],
}


# ------------------------------------------------------------------ outfits
# Each outfit: (recolour map for shirt/pants/shoes, body stamps drawn under the
# arms, top stamps drawn last - hats, headsets, helmets).
def _span(x0, x1, y, c):
    return [(x, y, c) for x in range(x0, x1 + 1)]


_HOOD = _px([(3, 0), (10, 0), (2, 1), (11, 1), (1, 2), (12, 2)]
            + [(1, y) for y in range(3, 12)] + [(12, y) for y in range(3, 12)]
            + [(2, 10), (11, 10), (2, 11), (3, 11), (10, 11), (11, 11)], "a")

OUTFIT_DEFS = {
    "default": ({}, [], []),
    "hoodie": ({"t": "a", "T": "A"},
               _HOOD + _px([(5, 12), (8, 12), (5, 13), (8, 13)], "w"), []),
    "suit": ({"t": "x", "T": "X", "p": "X"},
             _px([(5, 12), (8, 12)], "w")
             + _px([(6, 12), (7, 12), (6, 13), (7, 13), (6, 14), (7, 14)], "R"), []),
    "pajamas": ({"t": "P", "T": "Q", "p": "P", "b": "f"},
                _px([(6, 13), (6, 14)], "w") + _px([(4, 13), (9, 13)], "Q"),
                _span(4, 9, 0, "Q") + _span(4, 9, 1, "P")
                + _px([(10, 0), (11, 1), (12, 2)], "P") + _px([(13, 3), (12, 3)], "w")),
    "headset": ({"t": "Z", "T": "K"},
                _span(5, 8, 13, "c"),
                _span(4, 9, 0, "K")
                + _px([(3, 1), (10, 1), (2, 2), (11, 2), (2, 3), (11, 3), (2, 4), (11, 4)], "K")
                + _px([(1, 5), (2, 5), (2, 6), (1, 7), (2, 7),
                       (11, 5), (12, 5), (11, 6), (11, 7), (12, 7), (12, 8), (11, 9)], "K")
                + _px([(1, 6), (12, 6), (10, 9)], "c")),
    "military": ({"t": "V", "T": "v", "p": "v"},
                 _px([(4, 13), (9, 12), (8, 14), (5, 14)], "J"),
                 _span(4, 9, 0, "v") + _span(3, 10, 1, "V") + _span(2, 11, 2, "V")
                 + _span(1, 12, 3, "v") + _px([(5, 1), (4, 2)], "J")),
}


def make_char(eyes="open", mouth="smile", arms="down", legs="stand", blush=False, outfit="default"):
    recolor, body, top = OUTFIT_DEFS.get(outfit, OUTFIT_DEFS["default"])
    g = [list(r) for r in BASE]

    def stamp(points):
        for x, y, c in points:
            if 0 <= x < CHAR_W and 0 <= y < CHAR_H:
                g[y][x] = c

    stamp(body)
    stamp(ARMS[arms] + LEGS[legs])
    if recolor:
        g = [[recolor.get(ch, ch) for ch in row] for row in g]
    stamp(EYES[eyes] + MOUTHS[mouth])
    if blush:
        stamp([(3, 8, "r"), (10, 8, "r")])
    stamp(top)
    return ["".join(r) for r in g]


def rotate_cw(rows):
    """Head ends up on the right."""
    h, w = len(rows), len(rows[0])
    return ["".join(rows[h - 1 - c][r] for c in range(h)) for r in range(w)]


def rotate_ccw(rows):
    """Head ends up on the left."""
    h, w = len(rows), len(rows[0])
    return ["".join(rows[c][w - 1 - r] for c in range(h)) for r in range(w)]


def mirror(rows):
    return [r[::-1] for r in rows]


def whiten(rows):
    return ["".join("." if ch == "." else "W" for ch in r) for r in rows]


# ------------------------------------------------------------ dance partner
# 18 x 24. The head reuses BASE (offset 2,2) so faces stamp the same way.
_BELLY_BODY = [
    ".....kiiiiiik.....",  # 14
    "....kiiiiiiiik....",  # 15
    "....kUUUUUUUUk....",  # 16 hip scarf
    "....kyiyiyiyik....",  # 17 coin fringe
    "....kiiiiiiiik....",  # 18
    "...kiiiiiiiiiik...",  # 19
    "...kiiIiiIiiIik...",  # 20
    "..kiiIiiiIiiiIik..",  # 21
    "..kiiiiiiiiiiiik..",  # 22
    "..kkkkbkkkkbkkkk..",  # 23 hem + shoes
]
_TANOURA_TOP = [
    ".....kwwwwwwk.....",  # 14
    "....kwwwwwwwwk....",  # 15
    "....kRRRRRRRRk....",  # 16 sash
]
_STRIPES = "Ryl" + "Nn"
_SKIRT = {17: (5, 12), 18: (4, 13), 19: (3, 14), 20: (2, 15), 21: (1, 16), 22: (0, 17), 23: (0, 17)}
_DISK = {16: (2, 15), 17: (0, 17), 18: (0, 17), 19: (2, 15)}

_D_ARM = {  # left arm; the right arm is the mirror image
    "down": [(4, 14, 1), (3, 15, 1), (3, 16, 0)],
    "out": [(4, 14, 1), (3, 14, 1), (2, 14, 0)],
    "up": [(4, 14, 1), (3, 13, 1), (3, 12, 1), (3, 11, 0)],
    "hip": [(4, 14, 1), (3, 15, 1), (4, 16, 0)],
    "hi5": [(4, 14, 1), (3, 13, 1), (2, 13, 1), (1, 13, 0)],
}
DANCER_ARMS = {
    "down": ("down", "down"), "out": ("out", "out"), "up": ("up", "up"),
    "hip": ("hip", "hip"), "cane": ("out", "up"), "hi5_l": ("hi5", "down"),
    "hi5_r": ("down", "hi5"), "wave1": ("down", "up"), "wave2": ("down", "out"),
    "flee": ("up", "up"),
}


def _shift(row, d):
    if d > 0:
        return ["."] * d + row[:-d]
    if d < 0:
        return row[-d:] + ["."] * (-d)
    return row


def make_dancer(kind, eyes="happy", mouth="smile", arms="down", sway=0, back=False,
                spin=0, flare=False, glow=False, step=0):
    """kind: 'belly' (veil, coin hip-scarf, long dress) or 'tanoura' (spinning skirt)."""
    W, H = DANCER_W, DANCER_H
    g = [["."] * W for _ in range(H)]
    for y in range(12):
        for x, ch in enumerate(BASE[y]):
            if ch != ".":
                g[y + 2][x + 2] = ch
    belly = kind == "belly"
    if belly:
        sleeve = "i"
        for i, row in enumerate(_BELLY_BODY):
            g[14 + i] = list(row)
        for y in range(2, 5):            # veil over the crown; dark hair shows below
            g[y] = ["u" if ch == "h" else ch for ch in g[y]]
        for y in range(4, 14):
            g[y][3] = g[y][14] = "u"
        for y in range(11, 15):
            g[y][2] = g[y][15] = "u"
        for x in range(6, 12):
            g[1][x] = "u"
        for x in range(5, 13):           # coin headband
            g[5][x] = "y" if x % 2 else "U"
        feet = {0: (6, 11), 1: (5, 11), 2: (6, 12)}[step]
        g[23][6] = g[23][11] = "k"
        g[23][feet[0]] = g[23][feet[1]] = "b"
        if flare:
            for y in range(19, 24):
                xs = [x for x, ch in enumerate(g[y]) if ch != "."]
                lo, hi = xs[0], xs[-1]
                if lo > 0 and hi < W - 1:
                    g[y][lo - 1], g[y][hi + 1] = "k", "k"
                    if y < 23:
                        g[y][lo], g[y][hi] = "i", "i"
        if sway:
            for y in range(16, 24):
                g[y] = _shift(g[y], sway)
    else:
        sleeve = "w"
        for y in range(4):                # tall felt hat
            for x in range(6, 12):
                g[y][x] = "O" if x == 7 else "o"
        for x in range(6, 12):
            g[0][x] = "k"
        for y in range(1, 4):
            g[y][5] = g[y][12] = "k"
        for i, row in enumerate(_TANOURA_TOP):
            g[14 + i] = list(row)
        rings = []
        if flare:                         # skirt lifted and spinning flat
            for y, (a, b) in _DISK.items():
                for x in range(a, b + 1):
                    g[y][x] = _STRIPES[((x // 2) + spin) % 5]
                g[y][a] = g[y][b] = "k"
            rings = [16, 19]
            for y in range(20, 23):
                g[y][6] = g[y][7] = g[y][10] = g[y][11] = "w"
            for x in (5, 6, 7, 10, 11, 12):
                g[23][x] = "b"
        else:
            for y, (a, b) in _SKIRT.items():
                for x in range(a, b + 1):
                    g[y][x] = _STRIPES[((x // 2) + spin) % 5]
                g[y][a] = g[y][b] = "k"
            rings = [19, 23]
        for y in rings:                   # light-up rings
            a, b = (_DISK if flare else _SKIRT)[y]
            for x in range(a + 1, b, 2):
                if glow:
                    g[y][x] = "Y" if (x // 2 + spin) % 2 else "c"
                else:
                    g[y][x] = "g"
    if back:
        for y in range(2, 14):           # back of the head: hair
            g[y] = ["h" if ch == "s" else ch for ch in g[y]]
    else:
        for x, y, c in EYES[eyes] + MOUTHS[mouth]:
            g[y + 2][x + 2] = c
        if belly:
            g[10][5] = g[10][12] = "r"
    left, right = DANCER_ARMS[arms]
    for pose, flip in ((left, False), (right, True)):
        for x, y, skin in _D_ARM[pose]:
            g[y][W - 1 - x if flip else x] = "s" if skin == 0 else sleeve
    return ["".join(r) for r in g]


def _cane(i):
    """11 x 11 cane at angle i*45 degrees, crook on one end (8 frames = one spin)."""
    g = [["."] * 11 for _ in range(11)]
    a = math.radians(i * 45)
    dx, dy = math.cos(a), math.sin(a)

    def put(fx, fy, c="o"):
        x, y = int(round(fx)), int(round(fy))
        if 0 <= x < 11 and 0 <= y < 11:
            g[y][x] = c

    for s in range(-4, 5):
        put(5 + dx * s, 5 + dy * s)
    ex, ey = 5 + dx * 4, 5 + dy * 4
    put(ex - dy, ey + dx, "O")
    put(ex - dy * 2 - dx, ey + dx * 2 - dy, "O")
    return ["".join(r) for r in g]


# ------------------------------------------------------------------- weapon
# AK-47, facing right. Grip (pivot) at GUN_PIVOT, muzzle at pet.GUN_MUZZLE.
AK = [
    "..............K.....",
    "OOoKMMMMMMMOOOOMMMMM",
    "OOOoMMMMMMMOOOOK....",
    ".OOo..oo.MMK........",
    "..Oo..oo..MMK.......",
    "......o....MMK......",
    "............M.......",
]

# ------------------------------------------------------------------ effects
_DISCO = [
    "...k...",
    "...k...",
    "..kkk..",
    ".kwgwk.",
    "kgwgwgk",
    "kwgwgwk",
    "kgwgwgk",
    ".kwgwk.",
    "..kkk..",
]
_NOTE = ["..n.", "..nn", "..n.", "nnn.", "nn.."]

FX = {
    "star": ["..y..", ".yYy.", "yYYYy", ".yYy.", "..y.."],
    "star_s": [".y.", "yYy", ".y."],
    "z": ["zzzz", "..z.", ".z..", "zzzz"],
    "z_s": ["zzz", ".z.", "zzz"],
    "drop": [".d.", "dDd", "ddd", ".d."],
    "anger": ["RR.RR", "R...R", ".....", "R...R", "RR.RR"],
    "anger_s": ["R.R", "...", "R.R"],
    "burst": [
        "y..W..y",
        ".y.y.y.",
        "..yWy..",
        "WyWWWyW",
        "..yWy..",
        ".y.y.y.",
        "y..W..y",
    ],
    "fan": ["fFfFf", "fFfFf", ".fFf.", "..k..", "..k.."],
    "laptop": ["kkkkkk", "kgGggk", "kggggk", "kkkkkk"],
    "zero": ["ccc", "c.c", "c.c", "c.c", "ccc"],
    "one": [".c.", "cc.", ".c.", ".c.", "ccc"],
    "heart": ["HH.HH", "HHHHH", ".HHH.", "..H.."],
    "lump": [".qq.", "qqqq"],
    "disco1": _DISCO,
    "disco2": [r.translate(str.maketrans("wg", "gw")) for r in _DISCO],
    "note": _NOTE,
    "note2": [r.replace("n", "N") for r in _NOTE],
    "blanket": [
        ".BBBBBBBBBBBBB.",
        "BBBBBBBBBBBBBBC",
        "BBBBBBBBBBBBBBC",
        "jjjjjjjjjjjjjjC",
        "BBBBBBBBBBBBBBC",
        "BBBBBBBBBBBBBBC",
        "jjjjjjjjjjjjjjC",
        "BBBBBBBBBBBBBBC",
    ],
    "flash1": [
        "...S...",
        ".S.y.S.",
        "..yYy..",
        "SyYwYyS",
        "..yYy..",
        ".S.y.S.",
        "...S...",
    ],
    "flash2": [
        ".......",
        ".S...S.",
        "..yYy..",
        ".yYwYy.",
        "..yYy..",
        ".S...S.",
        ".......",
    ],
    "casing": ["yO"],
    "casing_v": ["y", "O"],
    "hole1": [
        "......w......",
        "......g......",
        "..w...g...g..",
        "...g..g..g...",
        "....g.G.g....",
        ".....GKG.....",
        "wgggGKKKGgggw",
        ".....GKG.....",
        "....g.G.g....",
        "...g..g..g...",
        "..g...g...w..",
        "......g......",
        "......w......",
    ],
    "hole2": [
        ".g...........",
        "..g.....w....",
        "...g...g.....",
        "....g.g......",
        "..gggGgg.....",
        ".....GKKG....",
        "....GKKKGgggw",
        ".....GKG.g...",
        "....g.Gg..g..",
        "...g...g...g.",
        "..w....g.....",
        "........g....",
        "........w....",
    ],
    "rustle1": ["w.w.", ".w.w"],
    "rustle2": [".w.w", "w.w."],
}
for _i in range(8):
    FX[f"cane{_i}"] = _cane(_i)

PLANT = [
    "...l.l..",
    "..lLl.l.",
    ".l.lLlL.",
    ".lLl.lLl",
    "lLlLlLl.",
    ".lLLlLl.",
    "..lLLl..",
    "...lL...",
    "...lL...",
    ".oooooo.",
    ".oOOOOo.",
    "..oOOo..",
    "..oOOo..",
    "..oooo..",
]


# --------------------------------------------------------------- furniture
def rows_to_image(rows, pal):
    h, w = len(rows), max(len(r) for r in rows)
    img = QImage(w, h, QImage.Format.Format_ARGB32)
    img.fill(0)
    for y, row in enumerate(rows):
        for x, ch in enumerate(row):
            if ch != ".":
                img.setPixel(x, y, pal[ch])
    return img


def _r(p, x, y, w, h, color):
    p.fillRect(x, y, w, h, QColor(color))


def _stamp(p, rows, x, y, pal):
    for cy, row in enumerate(rows):
        for cx, ch in enumerate(row):
            if ch != ".":
                p.fillRect(x + cx, y + cy, 1, 1, QColor.fromRgba(pal[ch]))


def paint_desk_set(p, pal):
    """38 x 24: desk (top-left at 1,9), mug, closed laptop, plant."""
    x, y = 1, 9
    _r(p, x, y, 28, 2, "#c48a5a")          # top
    _r(p, x, y + 2, 28, 1, "#5a3a24")      # lip shadow
    _r(p, x + 11, y + 3, 14, 6, "#6b4630")  # back panel
    _r(p, x + 1, y + 3, 10, 10, "#a86f45")  # drawers
    _r(p, x + 1, y + 7, 10, 1, "#7a4b2d")
    _r(p, x + 5, y + 5, 2, 1, "#ecd9a8")
    _r(p, x + 5, y + 9, 2, 1, "#ecd9a8")
    _r(p, x + 1, y + 13, 2, 2, "#5a3a24")   # foot
    _r(p, x + 25, y + 3, 2, 12, "#7a4b2d")  # leg
    _r(p, 12, 8, 6, 1, "#8f94a8")           # closed laptop
    _r(p, 3, 5, 3, 4, "#f3e6c4")            # mug
    _r(p, 3, 5, 3, 1, "#6b4630")
    _r(p, 6, 6, 1, 2, "#f3e6c4")
    _stamp(p, PLANT, 30, 10, pal)


def paint_bed(p):
    """36 x 28: headboard on the right, pillow, folded blanket."""
    _r(p, 30, 2, 5, 25, "#7a4b2d")   # headboard
    _r(p, 29, 1, 7, 2, "#8f5e3a")
    _r(p, 31, 5, 3, 18, "#8f5e3a")
    _r(p, 2, 14, 3, 13, "#7a4b2d")   # footboard
    _r(p, 1, 13, 5, 2, "#8f5e3a")
    _r(p, 5, 18, 25, 4, "#eef0f7")   # mattress
    _r(p, 5, 22, 25, 4, "#8f5e3a")   # frame
    _r(p, 5, 26, 25, 1, "#5a3a24")
    _r(p, 23, 15, 6, 3, "#ffffff")   # pillow
    _r(p, 23, 17, 6, 1, "#c9cde0")
    _r(p, 6, 16, 15, 1, "#5a7fc2")   # folded blanket
    _r(p, 5, 17, 17, 5, "#5a7fc2")
    _r(p, 5, 19, 17, 1, "#7b9bd6")
    _r(p, 21, 17, 1, 5, "#43629b")


def paint_closet(p, open_):
    """22 x 34 wardrobe. Open: 30 wide, body at x=4, doors swung out to the sides."""
    o = 4 if open_ else 0
    _r(p, o, 0, 22, 2, "#8f5e3a")          # crown
    _r(p, o + 1, 2, 20, 1, "#5a3a24")
    _r(p, o, 3, 22, 30, "#6b4630")          # carcass
    _r(p, o, 31, 22, 2, "#8f5e3a")          # plinth
    _r(p, o + 1, 33, 3, 1, "#5a3a24")       # feet
    _r(p, o + 18, 33, 3, 1, "#5a3a24")
    if open_:
        _r(p, o + 2, 4, 18, 27, "#3a2618")      # inside
        _r(p, o + 2, 6, 18, 1, "#c8cbd8")       # rail
        for i, (col, ln) in enumerate((("#8e5bc4", 9), ("#2b3150", 11), ("#a9cff2", 8), ("#5f6b3a", 10))):
            cx = o + 3 + i * 4
            _r(p, cx + 1, 5, 1, 2, "#c8cbd8")   # hanger hook
            _r(p, cx, 7, 3, ln, col)
        _r(p, o + 3, 27, 4, 2, "#1f1d27")       # shoes
        _r(p, o + 13, 27, 4, 2, "#7a4b2d")
        for x in (0, 26):                        # open doors, seen edge-on
            _r(p, x, 4, 4, 27, "#a86f45")
            _r(p, x + 1, 7, 2, 9, "#b97d50")
            _r(p, x + 1, 19, 2, 9, "#b97d50")
            _r(p, x + (3 if x == 0 else 0), 4, 1, 27, "#7a4b2d")
    else:
        _r(p, 2, 4, 9, 27, "#a86f45")           # doors
        _r(p, 12, 4, 8, 27, "#a86f45")
        _r(p, 11, 4, 1, 27, "#5a3a24")
        for x in (4, 13):
            _r(p, x, 7, 5, 9, "#b97d50")
            _r(p, x, 19, 5, 9, "#b97d50")
        _r(p, 9, 16, 1, 3, "#ecd9a8")           # knobs
        _r(p, 13, 16, 1, 3, "#ecd9a8")


class SpriteBank:
    """Builds and caches every scaled pixmap the scene needs."""

    def __init__(self, scale, colors=None):
        self.S = scale
        pal = dict(PALETTE)
        colors = colors or {}

        def use(name, key, shade_key=None):
            c = QColor(str(colors.get(name, "")))
            if c.isValid():
                pal[key] = c.name()
                if shade_key:
                    pal[shade_key] = c.darker(135).name()

        use("shirt", "t", "T")
        use("hair", "h")
        use("skin", "s")
        use("pants", "p")
        self.pal = {k: QColor(v).rgba() for k, v in pal.items()}
        self._cache = {}
        self._anchor = {}

    def _scale(self, img):
        w, h = img.width(), img.height()
        return QPixmap.fromImage(img.scaled(
            w * self.S, h * self.S,
            Qt.AspectRatioMode.IgnoreAspectRatio, Qt.TransformationMode.FastTransformation))

    def get(self, key):
        pm = self._cache.get(key)
        if pm is None:
            pm = self._cache[key] = self._build(key)
        return pm

    def anchor(self, key):
        """Art-pixel offset of a sprite's pivot (guns rotate around the grip)."""
        self.get(key)
        return self._anchor.get(key, (0, 0))

    def _painted(self, w, h, fn):
        img = QImage(w, h, QImage.Format.Format_ARGB32)
        img.fill(0)
        p = QPainter(img)
        fn(p)
        p.end()
        return self._scale(img)

    def _gun(self, key):
        _, bucket, side = key
        rows = AK if side > 0 else mirror(AK)
        img = rows_to_image(rows, self.pal)
        px = GUN_PIVOT[0] if side > 0 else img.width() - 1 - GUN_PIVOT[0]
        t = QTransform().rotate(-15 * bucket if side > 0 else 15 * bucket)
        out = img.transformed(t, Qt.TransformationMode.FastTransformation)
        pt = QImage.trueMatrix(t, img.width(), img.height()).map(QPointF(px + 0.5, GUN_PIVOT[1] + 0.5))
        self._anchor[key] = (int(math.floor(pt.x())), int(math.floor(pt.y())))
        return self._scale(out.convertToFormat(QImage.Format.Format_ARGB32))

    def _build(self, key):
        kind = key[0]
        if kind == "char":
            _, eyes, mouth, arms, legs, blush, flash, rot, outfit = key
            rows = make_char(eyes, mouth, arms, legs, blush, outfit)
            if flash:
                rows = whiten(rows)
            if rot == 1:
                rows = rotate_cw(rows)
            elif rot == -1:
                rows = rotate_ccw(rows)
            return self._scale(rows_to_image(rows, self.pal))
        if kind == "dancer":
            _, dkind, eyes, mouth, arms, sway, back, spin, flare, glow, step = key
            rows = make_dancer(dkind, eyes, mouth, arms, sway, back, spin, flare, glow, step)
            return self._scale(rows_to_image(rows, self.pal))
        if kind == "fx":
            rows = FX[key[1]]
            if len(key) > 2 and key[2]:
                rows = mirror(rows)
            return self._scale(rows_to_image(rows, self.pal))
        if kind == "gun":
            return self._gun(key)
        if kind == "deskset":
            return self._painted(DESK_SET_W, DESK_SET_H, lambda p: paint_desk_set(p, self.pal))
        if kind == "bed":
            return self._painted(BED_W, BED_H, paint_bed)
        if kind == "closet":
            return self._painted(CLOSET_W + (8 if key[1] else 0), CLOSET_H,
                                 lambda p: paint_closet(p, key[1]))
        raise KeyError(key)

    def icon_image(self, eyes="open", size=64):
        rows = make_char(eyes=eyes, mouth="smile")[:12]
        rows = ["." * 16] * 3 + ["." + r + "." for r in rows] + ["." * 16]
        img = rows_to_image(rows, self.pal)
        return img.scaled(size, size, Qt.AspectRatioMode.IgnoreAspectRatio,
                          Qt.TransformationMode.FastTransformation)
