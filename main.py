#!/usr/bin/env python3
"""Deny Everything: The Cat on the Keyboard.

A one-frame editorial cartoon drawn procedurally with the Python standard
library only.  The scene is rendered at twice the final size and box
downsampled to a 1024x1024 PNG, which keeps the bold shapes and the
screen text crisp at thumbnail size.

The gag, in one glance: an orange tabby sits squarely on a big keyboard,
one front paw still planted on the glowing ENTER key, the other paw
raised in a "wasn't me" stop gesture, a crooked halo over its head and
huge innocent eyes turned to the viewer -- while the monitor behind it
shows the gibberish it just sent to the whole 47-person group chat,
next to a sticky note that reads DO NOT SIT ON KEYS!
"""

import math
import os
import struct
import zlib

SS = 2                      # supersampling factor
W = H = 1024                # final image size
CW, CH = W * SS, H * SS     # canvas size

# ---------------------------------------------------------------- palette
INK = (74, 44, 20)          # warm dark-brown cartoon outline
WALL_TOP = (38, 52, 92)
WALL_BOT = (18, 26, 48)
DESK_TOP = (146, 94, 52)
DESK_BOT = (96, 58, 30)
MON_FRAME = (34, 38, 48)
SCREEN_TOP = (232, 250, 255)
SCREEN_BOT = (168, 224, 242)
CHAT_HEAD = (255, 255, 255)
BUBBLE_HUMAN = (226, 232, 240)
BUBBLE_CAT = (190, 242, 196)
CHAT_INK = (30, 44, 60)
CAT = (244, 156, 60)
CAT_DARK = (214, 116, 32)
CAT_STRIPE = (186, 92, 24)
CREAM = (255, 240, 214)
PINK = (248, 150, 160)
BEAN = (240, 120, 138)
AMBER = (245, 176, 48)
GOLD = (252, 206, 64)
KEY_TOP = (238, 232, 216)
KEY_SIDE = (176, 168, 148)
KEY_GLOW = (170, 232, 250)
KB_BASE = (43, 50, 66)
KB_FACE = (58, 67, 88)
ENTER = (240, 96, 64)
ENTER_DARK = (198, 66, 40)
NOTE = (255, 224, 92)
TEAL = (44, 150, 158)
WHITE = (255, 255, 255)
BLACK = (24, 20, 18)


def lerp(a, b, t):
    return tuple(int(round(a[i] + (b[i] - a[i]) * t)) for i in range(3))


class Canvas:
    """An RGB raster with cartoon shape primitives (1024-space coords)."""

    def __init__(self):
        self.rows = [bytearray(CW * 3) for _ in range(CH)]

    # -- low level ------------------------------------------------------
    def span(self, y, x0, x1, color):
        """Fill one canvas row segment [x0, x1)."""
        if y < 0 or y >= CH:
            return
        x0 = max(0, x0)
        x1 = min(CW, x1)
        if x1 <= x0:
            return
        self.rows[y][x0 * 3:x1 * 3] = bytes(color) * (x1 - x0)

    @staticmethod
    def s(v):
        return int(round(v * SS))

    # -- shapes ---------------------------------------------------------
    def rect(self, x0, y0, x1, y1, color):
        for y in range(self.s(y0), self.s(y1)):
            self.span(y, self.s(x0), self.s(x1), color)

    def gradient_rect(self, x0, y0, x1, y1, top, bot):
        ya, yb = self.s(y0), self.s(y1)
        for y in range(ya, yb):
            t = (y - ya) / max(1, yb - ya - 1)
            self.span(y, self.s(x0), self.s(x1), lerp(top, bot, t))

    def rrect(self, x0, y0, x1, y1, r, color):
        ya, yb = self.s(y0), self.s(y1)
        xa, xb, rr = self.s(x0), self.s(x1), self.s(r)
        for y in range(ya, yb):
            dy = 0
            if y < ya + rr:
                dy = ya + rr - y
            elif y >= yb - rr:
                dy = y - (yb - rr) + 1
            inset = 0
            if dy:
                inset = rr - int(math.sqrt(max(0, rr * rr - dy * dy)))
            self.span(y, xa + inset, xb - inset, color)

    def rrect_outline(self, x0, y0, x1, y1, r, lw, fill, outline=INK):
        self.rrect(x0, y0, x1, y1, r, outline)
        self.rrect(x0 + lw, y0 + lw, x1 - lw, y1 - lw,
                   max(1, r - lw), fill)

    def ellipse(self, cx, cy, rx, ry, color):
        ya, yb = self.s(cy - ry), self.s(cy + ry)
        cxp, rxp, ryp = self.s(cx), self.s(rx), self.s(ry)
        for y in range(ya, yb):
            t = (y - self.s(cy)) / max(1, ryp)
            if abs(t) >= 1:
                continue
            half = int(rxp * math.sqrt(1 - t * t))
            self.span(y, cxp - half, cxp + half, color)

    def ellipse_outline(self, cx, cy, rx, ry, lw, fill, outline=INK):
        self.ellipse(cx, cy, rx, ry, outline)
        self.ellipse(cx, cy, rx - lw, ry - lw, fill)

    def poly(self, pts, color):
        """Scanline polygon fill."""
        p = [(self.s(x), self.s(y)) for x, y in pts]
        ys = [q[1] for q in p]
        for y in range(min(ys), max(ys)):
            nodes = []
            for i in range(len(p)):
                x0, y0 = p[i]
                x1, y1 = p[(i + 1) % len(p)]
                if (y0 <= y < y1) or (y1 <= y < y0):
                    nodes.append(x0 + (y - y0) * (x1 - x0) / (y1 - y0))
            nodes.sort()
            for i in range(0, len(nodes) - 1, 2):
                self.span(y, int(nodes[i]), int(nodes[i + 1]), color)

    def stamp(self, cx, cy, r, color):
        self.ellipse(cx, cy, r, r, color)

    def line(self, x0, y0, x1, y1, width, color):
        """Thick round-capped line, stamped along its length."""
        dist = math.hypot(x1 - x0, y1 - y0)
        steps = max(1, int(dist / max(1.0, width * 0.16)))
        for i in range(steps + 1):
            t = i / steps
            self.stamp(x0 + (x1 - x0) * t, y0 + (y1 - y0) * t,
                       width / 2, color)

    def curve(self, pts, width, color):
        """Smooth stroke through points (Catmull-Rom sampling)."""
        if len(pts) < 3:
            self.line(pts[0][0], pts[0][1], pts[1][0], pts[1][1],
                      width, color)
            return
        ext = [pts[0]] + list(pts) + [pts[-1]]
        for i in range(len(ext) - 3):
            p0, p1, p2, p3 = ext[i:i + 4]
            steps = 24
            prev = None
            for j in range(steps + 1):
                t = j / steps
                t2, t3 = t * t, t * t * t
                x = 0.5 * ((2 * p1[0]) + (-p0[0] + p2[0]) * t +
                           (2 * p0[0] - 5 * p1[0] + 4 * p2[0] - p3[0]) * t2 +
                           (-p0[0] + 3 * p1[0] - 3 * p2[0] + p3[0]) * t3)
                y = 0.5 * ((2 * p1[1]) + (-p0[1] + p2[1]) * t +
                           (2 * p0[1] - 5 * p1[1] + 4 * p2[1] - p3[1]) * t2 +
                           (-p0[1] + 3 * p1[1] - 3 * p2[1] + p3[1]) * t3)
                if prev is not None:
                    self.line(prev[0], prev[1], x, y, width, color)
                prev = (x, y)

    def arc(self, cx, cy, rx, ry, a0, a1, width, color):
        steps = max(8, int(abs(a1 - a0) * max(rx, ry) / 6))
        prev = None
        for i in range(steps + 1):
            a = a0 + (a1 - a0) * i / steps
            x, y = cx + rx * math.cos(a), cy + ry * math.sin(a)
            if prev is not None:
                self.line(prev[0], prev[1], x, y, width, color)
            prev = (x, y)

    def ring_tilted(self, cx, cy, rx, ry, tilt, width, color):
        steps = 90
        prev = None
        first = None
        for i in range(steps + 1):
            a = 2 * math.pi * i / steps
            ex, ey = rx * math.cos(a), ry * math.sin(a)
            x = cx + ex * math.cos(tilt) - ey * math.sin(tilt)
            y = cy + ex * math.sin(tilt) + ey * math.cos(tilt)
            if first is None:
                first = (x, y)
            if prev is not None:
                self.line(prev[0], prev[1], x, y, width, color)
            prev = (x, y)

    # -- text -----------------------------------------------------------
    def text(self, x, y, s, scale, color, bold=False):
        cx = x
        for ch in s:
            glyph = FONT.get(ch.upper())
            if glyph:
                for gy, row in enumerate(glyph):
                    for gx, bit in enumerate(row):
                        if bit == "#":
                            self.rect(cx + gx * scale, y + gy * scale,
                                      cx + (gx + 1) * scale,
                                      y + (gy + 1) * scale, color)
                            if bold:
                                self.rect(cx + gx * scale + scale * 0.45,
                                          y + gy * scale,
                                          cx + (gx + 1) * scale + scale * 0.45,
                                          y + (gy + 1) * scale, color)
            cx += 6 * scale
        return cx - x

    def text_width(self, s, scale):
        return len(s) * 6 * scale - scale

    def text_centered(self, cx, y, s, scale, color, bold=False):
        self.text(cx - self.text_width(s, scale) / 2, y, s, scale,
                  color, bold)


# ------------------------------------------------------------ 5x7 font
_FONT_SRC = {
    "A": ".###./#...#/#...#/#####/#...#/#...#/#...#",
    "B": "####./#...#/#...#/####./#...#/#...#/####.",
    "C": ".####/#..../#..../#..../#..../#..../.####",
    "D": "####./#...#/#...#/#...#/#...#/#...#/####.",
    "E": "#####/#..../#..../####./#..../#..../#####",
    "F": "#####/#..../#..../####./#..../#..../#....",
    "G": ".####/#..../#..../#.###/#...#/#...#/.###.",
    "H": "#...#/#...#/#...#/#####/#...#/#...#/#...#",
    "I": ".###./..#../..#../..#../..#../..#../.###.",
    "J": "..###/...#./...#./...#./...#./#..#./.##..",
    "K": "#...#/#..#./#.#../##.../#.#../#..#./#...#",
    "L": "#..../#..../#..../#..../#..../#..../#####",
    "M": "#...#/##.##/#.#.#/#.#.#/#...#/#...#/#...#",
    "N": "#...#/##..#/#.#.#/#..##/#...#/#...#/#...#",
    "O": ".###./#...#/#...#/#...#/#...#/#...#/.###.",
    "P": "####./#...#/#...#/####./#..../#..../#....",
    "Q": ".###./#...#/#...#/#...#/#.#.#/#..#./.##.#",
    "R": "####./#...#/#...#/####./#.#../#..#./#...#",
    "S": ".####/#..../#..../.###./....#/....#/####.",
    "T": "#####/..#../..#../..#../..#../..#../..#..",
    "U": "#...#/#...#/#...#/#...#/#...#/#...#/.###.",
    "V": "#...#/#...#/#...#/#...#/#...#/.#.#./..#..",
    "W": "#...#/#...#/#...#/#.#.#/#.#.#/##.##/#...#",
    "X": "#...#/.#.#./..#../..#../..#../.#.#./#...#",
    "Y": "#...#/#...#/.#.#./..#../..#../..#../..#..",
    "Z": "#####/....#/...#./..#../.#.../#..../#####",
    "0": ".###./#..##/#.#.#/##..#/#...#/#...#/.###.",
    "1": "..#../.##../..#../..#../..#../..#../.###.",
    "2": ".###./#...#/....#/...#./..#../.#.../#####",
    "3": "#####/...#./..#../...#./....#/#...#/.###.",
    "4": "...#./..##./.#.#./#..#./#####/...#./...#.",
    "5": "#####/#..../####./....#/....#/#...#/.###.",
    "6": "..#../.#.../#..../####./#...#/#...#/.###.",
    "7": "#####/....#/...#./..#../..#../..#../..#..",
    "8": ".###./#...#/#...#/.###./#...#/#...#/.###.",
    "9": ".###./#...#/#...#/.####/....#/...#./..#..",
    ";": "...../..#../..#../...../..#../..#../.#...",
    ":": "...../..#../..#../...../..#../..#../.....",
    "'": "..#../..#../.#.../...../...../...../.....",
    "!": "..#../..#../..#../..#../..#../...../..#..",
    "?": ".###./#...#/....#/...#./..#../...../..#..",
    ".": "...../...../...../...../...../.##../.##..",
    ",": "...../...../...../...../.##../.##../.#...",
    "-": "...../...../...../#####/...../...../.....",
    "(": "...#./..#../.#.../.#.../.#.../..#../...#.",
    ")": ".#.../..#../...#./...#./...#./..#../.#...",
    "[": "..###/..#../..#../..#../..#../..#../..###",
    "]": "###../..#../..#../..#../..#../..#../###..",
    "#": ".#.#./.#.#./#####/.#.#./#####/.#.#./.#.#.",
    "/": "....#/....#/...#./..#../.#.../#..../#....",
    "=": "...../...../#####/...../#####/...../.....",
    "+": "...../..#../..#../#####/..#../..#../.....",
    " ": "...../...../...../...../...../...../.....",
}
FONT = {k: v.split("/") for k, v in _FONT_SRC.items()}


# ---------------------------------------------------------------- scene
def draw_room(c):
    c.gradient_rect(0, 0, W, 720, WALL_TOP, WALL_BOT)
    # faint wall panels and a warm lamp glow on the right
    for x in (150, 880):
        c.rect(x, 0, x + 4, 720, (30, 42, 74))
    for r, col in ((240, (40, 52, 88)), (175, (48, 60, 96)),
                   (118, (58, 68, 102))):
        c.ellipse(952, 196, r, r * 0.9, col)
    # pendant lamp the glow comes from
    c.line(952, 0, 952, 108, 6, (24, 30, 48))
    c.poly([(892, 176), (1012, 176), (978, 104), (926, 104)],
           (240, 170, 72))
    c.poly([(892, 176), (1012, 176), (1002, 192), (902, 192)],
           (198, 128, 44))
    c.ellipse(952, 196, 26, 14, (255, 226, 140))
    c.gradient_rect(0, 700, W, H, DESK_TOP, DESK_BOT)
    c.rect(0, 700, W, 712, (172, 118, 68))
    for y in (790, 880, 965):
        c.rect(0, y, W, y + 3, (110, 68, 36))
    # rug of light spilling from the screen onto the desk
    c.ellipse(330, 752, 260, 42, (160, 110, 66))


def draw_monitor(c):
    # glow halo, stand, frame
    for i, col in enumerate(((44, 66, 104), (58, 88, 128),
                             (76, 116, 152))):
        pad = 26 - i * 8
        c.rrect(46 - pad, 64 - pad, 668 + pad, 566 + pad, 34, col)
    c.rect(322, 560, 392, 648, MON_FRAME)
    c.ellipse_outline(357, 652, 120, 20, 4, (52, 58, 72), MON_FRAME)
    c.rrect(46, 64, 668, 566, 26, MON_FRAME)
    c.gradient_rect(74, 92, 640, 512, SCREEN_TOP, SCREEN_BOT)
    c.rrect(74, 92, 640, 512, 10, SCREEN_TOP)
    c.gradient_rect(78, 96, 636, 508, SCREEN_TOP, SCREEN_BOT)
    # chat header
    c.rrect(78, 96, 636, 150, 10, CHAT_HEAD)
    c.rect(78, 132, 636, 150, CHAT_HEAD)
    for i, col in enumerate(((240, 96, 80), (250, 196, 64),
                             (96, 204, 110))):
        c.ellipse(108 + i * 34, 122, 11, 11, col)
    c.text(222, 108, "#GENERAL - 47 PEOPLE", 3.4, CHAT_INK, bold=True)
    # the human's message
    c.rrect(100, 168, 448, 226, 16, BUBBLE_HUMAN)
    c.poly([(128, 222), (112, 248), (162, 224)], BUBBLE_HUMAN)
    c.text(124, 184, "WHO TYPED THIS??", 3.6, CHAT_INK, bold=True)
    # the cat's masterpiece, already sent
    c.rrect(150, 258, 614, 424, 18, BUBBLE_CAT)
    c.poly([(566, 420), (592, 448), (530, 422)], BUBBLE_CAT)
    gib = ("ASDFGHJKL;;;;", "QWERTYUIOP]]]]", "ZZZZZZZZZZZZ")
    for i, line in enumerate(gib):
        c.text(178, 278 + i * 44, line, 4.6, (24, 84, 44), bold=True)
    c.text(178, 398, "SENT TO EVERYONE", 2.6, (24, 110, 60), bold=True)
    # typing bar, still filling with semicolons
    c.rrect(96, 446, 618, 498, 14, WHITE)
    c.text(116, 458, ";;;;;;;;;;;;", 4.2, (90, 104, 120), bold=True)
    c.rect(430, 456, 436, 490, CHAT_INK)
    c.rrect(520, 454, 606, 492, 10, (64, 140, 240))
    c.text_centered(563, 462, "SEND", 3.2, WHITE, bold=True)
    # sticky note the cat is ignoring, stuck on the monitor's corner
    c.rrect(58, 500, 172, 616, 6, (196, 168, 60))
    c.rrect(52, 492, 166, 608, 6, NOTE)
    c.rect(52, 492, 166, 510, (244, 204, 70))
    for i, word in enumerate(("DO NOT", "SIT ON", "KEYS!")):
        c.text_centered(109, 520 + i * 30, word, 2.7, (120, 84, 10),
                        bold=True)


def key_quad(c, x0, y0, x1, y1, skew, top, side, label, scale,
             label_color, label_dy=0, label_dx=0):
    """One perspective keycap: side face, top face, legend.

    The top edge is inset by ``skew`` on both sides, so each cap is a
    trapezoid narrowing toward the back of the keyboard.
    """
    c.poly([(x0 + skew, y0 + 7), (x1 - skew, y0 + 7), (x1, y1 + 7),
            (x0, y1 + 7)], side)
    c.poly([(x0 + skew, y0), (x1 - skew, y0), (x1, y1), (x0, y1)], top)
    if label:
        c.text_centered((x0 + x1) / 2 + label_dx,
                        (y0 + y1) / 2 - 3.5 * scale + label_dy, label,
                        scale, label_color, bold=True)


def draw_keyboard(c):
    # base with a soft shadow on the desk
    c.ellipse(545, 1006, 450, 30, (84, 50, 26))
    c.poly([(112, 1016), (990, 1016), (915, 706), (232, 706)], KB_BASE)
    c.poly([(140, 990), (962, 990), (895, 730), (258, 730)], KB_FACE)
    rows = [
        [("1", 1), ("2", 1), ("3", 1), ("4", 1), ("5", 1), ("6", 1),
         ("7", 1), ("8", 1), ("9", 1), ("0", 1), ("-", 1), ("=", 1)],
        [("Q", 1), ("W", 1), ("E", 1), ("R", 1), ("T", 1), ("Y", 1),
         ("U", 1), ("I", 1), ("O", 1), ("P", 1), ("[", 1), ("]", 1)],
        [("A", 1), ("S", 1), ("D", 1), ("F", 1), ("G", 1), ("H", 1),
         ("J", 1), ("K", 1), ("L", 1), (";", 1), ("ENTER", 3)],
        [("Z", 1), ("X", 1), ("C", 1), ("V", 1), ("B", 1), ("N", 1),
         ("M", 1), (",", 1), (".", 1), ("/", 1), ("SHIFT", 2)],
        [("CTRL", 1.6), ("ALT", 1.4), ("", 5), ("ALT", 1.4),
         ("CTRL", 1.6)],
    ]
    glowing = set("ASDFGHJKL;QWERTY")
    # row bands in perspective: (top y, bottom y, left x, right x)
    bands = [(742, 786, 272, 880), (792, 840, 256, 905),
             (846, 898, 238, 940), (904, 946, 218, 955),
             (950, 986, 196, 970)]
    for (y0, y1, lx, rx), row in zip(bands, rows):
        units = sum(u for _, u in row)
        unit = (rx - lx) / units
        x = lx
        for label, u in row:
            w = unit * u
            gap = 5
            skew = 7
            if label == "ENTER":
                top, side, lc = ENTER, ENTER_DARK, WHITE
            elif label in glowing:
                top, side, lc = KEY_GLOW, (120, 180, 205), CHAT_INK
            else:
                top, side, lc = KEY_TOP, KEY_SIDE, (84, 76, 60)
            scale = 3.0 if len(label) == 1 else 2.2
            # the ENTER legend sits high and left, clear of the paw
            # planted on the key's right end
            dy = -6 if label == "ENTER" else 0
            dx = -22 if label == "ENTER" else 0
            key_quad(c, x + gap, y0, x + w - gap, y1, skew, top, side,
                     label, scale, lc, label_dy=dy, label_dx=dx)
            x += w
    # a keycap popped clean off, mid-flight by the paw
    c.poly([(884, 668), (932, 656), (940, 700), (892, 712)], KEY_SIDE)
    c.poly([(884, 660), (932, 648), (940, 692), (892, 704)], KEY_TOP)
    c.text_centered(912, 664, "?", 3.4, (84, 76, 60), bold=True)
    for a0 in (2.6, 3.1, 3.6):
        c.arc(912, 678, 52, 52, a0, a0 + 0.32, 5, (200, 220, 245))


def draw_mug_and_mouse(c):
    # coffee mug, mercifully still upright, paw prints leading away
    c.ellipse(168, 726, 66, 14, (84, 50, 26))
    c.arc(222, 668, 30, 34, -1.25, 1.25, 13, TEAL)
    c.rrect_outline(112, 616, 216, 724, 14, 5, TEAL)
    c.ellipse(164, 622, 46, 12, (96, 58, 30))
    c.ellipse(150, 620, 20, 6, (150, 104, 62))
    for dx in (8, 36):
        c.curve([(164 + dx, 596), (150 + dx, 566), (178 + dx, 538),
                 (162 + dx, 508)], 6, (170, 196, 226))
    for (x, y, a) in ((268, 742, 0.4), (322, 724, -0.3), (376, 740, 0.3)):
        c.ellipse(x, y, 13, 10, (110, 68, 36))
        for k in (-1, 0, 1):
            c.ellipse(x + k * 13, y - 13, 5, 6, (110, 68, 36))
    # mouse on the desk to the right, cord curling away untouched
    c.curve([(950, 724), (992, 692), (968, 648), (998, 616)], 6,
            (52, 58, 72))
    c.ellipse_outline(950, 776, 46, 56, 5, (226, 230, 238))
    c.line(950, 726, 950, 770, 5, (150, 158, 172))
    c.rrect(942, 738, 958, 762, 6, (120, 130, 148))


def draw_cat(c):
    # tail first, curling round the right side onto the keys
    tail = [(842, 806), (922, 838), (940, 916), (884, 968), (806, 962)]
    c.curve(tail, 58, INK)
    c.curve(tail, 44, CAT)
    for (x, y) in ((922, 872), (922, 926), (862, 962)):
        c.line(x - 16, y - 14, x + 14, y + 16, 13, CAT_STRIPE)
    c.ellipse_outline(798, 960, 34, 26, 5, CAT_DARK)  # tail tip
    # loaf body sitting squarely on the keyboard
    c.ellipse(655, 922, 215, 24, (38, 44, 60))       # contact shadow
    c.ellipse_outline(655, 738, 208, 182, 7, CAT)
    c.ellipse(655, 712, 180, 148, CAT)
    c.ellipse(655, 796, 126, 106, CREAM)             # belly
    for sx in (-1, 1):                               # flank stripes
        for i in range(3):
            x = 655 + sx * (172 - i * 24)
            c.curve([(x, 648 + i * 44), (x - sx * 26, 686 + i * 44),
                     (x, 724 + i * 44)], 13, CAT_STRIPE)
    # hind paws poking out in front, on the keys
    for px in (530, 735):
        c.ellipse_outline(px, 918, 60, 38, 6, CAT)
        for k in (-1, 0, 1):
            c.line(px + k * 30, 892, px + k * 30, 914, 5, INK)
    # raised "wasn't me" paw, beans to the viewer
    c.line(552, 724, 462, 596, 76, INK)
    c.line(552, 724, 462, 596, 60, CAT)
    c.ellipse_outline(448, 566, 56, 64, 6, CAT)
    c.ellipse(448, 584, 27, 21, BEAN)
    for (bx, by) in ((414, 540), (448, 528), (482, 540)):
        c.ellipse(bx, by, 12, 15, BEAN)
    # front leg down to the ENTER key, paw still planted on it
    c.line(770, 718, 902, 862, 78, INK)
    c.line(770, 718, 902, 862, 62, CAT)
    c.ellipse_outline(916, 888, 56, 42, 6, CAT)
    for k in (-1, 0, 1):
        c.line(916 + k * 32, 858, 916 + k * 32, 882, 5, INK)
    c.ellipse(916, 908, 28, 13, CREAM)
    # ears
    c.poly([(500, 316), (462, 132), (626, 228)], INK)
    c.poly([(508, 300), (480, 158), (606, 232)], CAT)
    c.poly([(518, 282), (500, 192), (574, 238)], PINK)
    c.poly([(812, 316), (852, 132), (688, 228)], INK)
    c.poly([(804, 300), (834, 158), (708, 232)], CAT)
    c.poly([(794, 282), (814, 192), (740, 238)], PINK)
    # head
    c.ellipse_outline(655, 418, 208, 188, 7, CAT)
    c.ellipse(655, 404, 182, 162, CAT)
    for dx in (-56, 0, 56):                          # forehead stripes
        c.line(655 + dx, 244, 655 + dx, 292, 14, CAT_STRIPE)
    for sx in (-1, 1):                               # cheek stripes
        c.line(655 + sx * 196, 452, 655 + sx * 152, 466, 12, CAT_STRIPE)
        c.line(655 + sx * 192, 500, 655 + sx * 150, 506, 12, CAT_STRIPE)
    # cream muzzle
    c.ellipse(655, 512, 122, 80, CREAM)
    c.ellipse(596, 492, 58, 46, CREAM)
    c.ellipse(714, 492, 58, 46, CREAM)
    # blush
    c.ellipse(512, 492, 34, 18, (250, 178, 140))
    c.ellipse(798, 492, 34, 18, (250, 178, 140))
    # huge innocent eyes, pupils slid up toward the viewer
    for ex in (572, 738):
        c.ellipse_outline(ex, 424, 54, 64, 6, WHITE)
        c.ellipse(ex - 9, 410, 35, 42, AMBER)
        c.ellipse(ex - 11, 408, 18, 26, BLACK)
        c.ellipse(ex - 20, 392, 10, 13, WHITE)
        c.ellipse(ex + 4, 428, 5, 7, WHITE)
        c.arc(ex, 424, 54, 64, math.pi * 1.08, math.pi * 1.92, 7, INK)
    # raised, pleading eyebrows (inner ends up: pure innocence)
    c.curve([(514, 352), (566, 320), (624, 328)], 10, INK)
    c.curve([(686, 328), (744, 320), (796, 352)], 10, INK)
    # nose and tiny "o" mouth
    c.poly([(632, 486), (678, 486), (655, 512)], BEAN)
    c.line(632, 486, 678, 486, 6, INK)
    c.line(655, 512, 655, 524, 6, INK)
    c.ellipse_outline(655, 542, 15, 18, 6, (150, 70, 60))
    # whiskers
    for sx in (-1, 1):
        for dy, tilt in ((-16, -26), (2, 0), (20, 26)):
            c.line(655 + sx * 92, 500 + dy, 655 + sx * 238,
                   500 + dy + tilt, 5, (255, 248, 232))
    # crooked halo: innocence, slightly askew
    c.ring_tilted(678, 146, 108, 27, -0.16, 17, (196, 148, 30))
    c.ring_tilted(678, 146, 108, 27, -0.16, 11, GOLD)
    for (x, y, r) in ((540, 108, 13), (822, 96, 10), (786, 196, 8)):
        c.poly([(x, y - r), (x + r * 0.28, y - r * 0.28), (x + r, y),
                (x + r * 0.28, y + r * 0.28), (x, y + r),
                (x - r * 0.28, y + r * 0.28), (x - r, y),
                (x - r * 0.28, y - r * 0.28)], (255, 236, 150))
    # one guilty sweat drop
    c.poly([(892, 262), (868, 312), (916, 312)], (120, 200, 245))
    c.ellipse(892, 314, 24, 22, (120, 200, 245))
    c.ellipse(884, 306, 7, 10, (220, 244, 255))


def render():
    c = Canvas()
    draw_room(c)
    draw_monitor(c)
    draw_mug_and_mouse(c)
    draw_keyboard(c)
    draw_cat(c)
    # box downsample SSxSS -> 1024x1024
    out = bytearray(W * H * 3)
    for y in range(H):
        r0 = c.rows[y * SS]
        r1 = c.rows[y * SS + 1]
        base = y * W * 3
        for x in range(W):
            i = x * SS * 3
            o = base + x * 3
            out[o] = (r0[i] + r0[i + 3] + r1[i] + r1[i + 3]) // 4
            out[o + 1] = (r0[i + 1] + r0[i + 4] + r1[i + 1] +
                          r1[i + 4]) // 4
            out[o + 2] = (r0[i + 2] + r0[i + 5] + r1[i + 2] +
                          r1[i + 5]) // 4
    return bytes(out)


def write_png(path, rgb):
    def chunk(tag, data):
        return (struct.pack(">I", len(data)) + tag + data +
                struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF))

    raw = b"".join(b"\x00" + rgb[y * W * 3:(y + 1) * W * 3]
                   for y in range(H))
    png = (b"\x89PNG\r\n\x1a\n" +
           chunk(b"IHDR", struct.pack(">IIBBBBB", W, H, 8, 2, 0, 0, 0)) +
           chunk(b"IDAT", zlib.compress(raw, 9)) +
           chunk(b"IEND", b""))
    with open(path, "wb") as fh:
        fh.write(png)
    return len(png)


def main():
    out_dir = os.environ.get("MAKEFUN_OUTPUT_DIR") or "/output"
    os.makedirs(out_dir, exist_ok=True)
    path = os.path.join(out_dir, "entry.png")
    size = write_png(path, render())
    print(f"wrote {path} ({W}x{H}, {size} bytes)")


if __name__ == "__main__":
    main()
