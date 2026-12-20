#!/usr/bin/env python3
"""Wordless Christmas Eve gag, drawn from scratch with the standard library.

A reindeer has sprawled asleep on top of the gift sacks in Santa's sleigh,
one harness strap buckled and the other dangling loose with its bells, its
head pillowed on a wrapped present. Santa stands beside the sleigh with his
hands on his hips, tapping one boot, while a second, wide-awake reindeer
stares at the sleeper. No text or letters appear anywhere in the picture;
sleep is shown with rising bubbles and a breath puff instead.

The scene is rasterised at twice the final size with analytic shapes
(ellipses, polygons, capsules, arcs) and box-downsampled, which gives clean
anti-aliased edges and bold silhouettes that still read at thumbnail size.
Output: a deterministic 1024x1024 PNG at $MAKEFUN_OUTPUT_DIR/entry.png
(or /output/entry.png when the variable is unset).
"""

import math
import os
import struct
import zlib

SIZE = 1024
SS = 2  # supersampling factor
W = SIZE * SS

# Palette: deep night blues against warm sleigh reds and lantern gold.
INK = (24, 20, 44)
SKY_TOP = (9, 16, 52)
SKY_LOW = (43, 72, 122)
MOON = (250, 240, 205)
MOON_SHADE = (232, 216, 170)
PINE_FAR = (18, 52, 66)
PINE_NEAR = (12, 38, 52)
SNOW = (238, 244, 252)
SNOW_SHADE = (196, 214, 238)
SHADOW = (120, 150, 198)
SLEIGH = (178, 32, 44)
SLEIGH_DARK = (128, 20, 34)
SLEIGH_PANEL = (205, 55, 62)
GOLD = (244, 183, 64)
GOLD_DARK = (196, 132, 32)
SACK_GREEN = (38, 110, 74)
SACK_GREEN_DARK = (26, 82, 54)
SACK_PLUM = (122, 44, 84)
SACK_PLUM_DARK = (92, 30, 64)
FUR = (158, 102, 62)
FUR_DARK = (122, 74, 42)
FUR_LIGHT = (206, 158, 106)
CREAM = (246, 226, 192)
ANTLER = (222, 192, 146)
HOOF = (62, 44, 40)
STRAP = (140, 26, 38)
BELL = (252, 200, 74)
TEAL_BOX = (28, 140, 150)
PINK_BOX = (226, 96, 140)
PURPLE_BOX = (104, 74, 170)
SANTA_RED = (196, 36, 44)
SANTA_DARK = (146, 24, 34)
SKIN = (248, 196, 160)
WHITE = (252, 250, 246)
BLACK = (30, 26, 36)
BLUSH = (244, 150, 140)
BUBBLE = (205, 230, 255)
LANTERN_GLASS = (255, 214, 120)


def lerp(a, b, t):
    return tuple(round(a[i] + (b[i] - a[i]) * t) for i in range(3))


class Canvas:
    """Tiny RGB rasteriser; all coordinates are in final-image pixels."""

    def __init__(self):
        self.buf = bytearray(W * W * 3)

    def span(self, y, x0, x1, color):
        # One logical row covers SS physical rows; fill every one of them,
        # or the downsample would average the picture with black stripes.
        x0 = max(0, int(round(x0 * SS)))
        x1 = min(W - 1, int(round(x1 * SS)))
        if x1 < x0:
            return
        strip = bytes(color) * (x1 - x0 + 1)
        for k in range(SS):
            yy = int(round(y * SS)) + k
            if 0 <= yy < W:
                row = yy * W * 3
                self.buf[row + x0 * 3: row + (x1 + 1) * 3] = strip

    def rect(self, x0, y0, x1, y1, color):
        for y in range(int(math.floor(y0)), int(math.ceil(y1)) + 1):
            self.span(y, x0, x1, color)

    def ellipse(self, cx, cy, rx, ry, color, rot=0.0):
        if rot == 0.0:
            for yi in range(int(math.floor(cy - ry)), int(math.ceil(cy + ry)) + 1):
                t = (yi - cy) / ry
                if abs(t) > 1:
                    continue
                dx = rx * math.sqrt(1 - t * t)
                self.span(yi, cx - dx, cx + dx, color)
            return
        cos_r, sin_r = math.cos(rot), math.sin(rot)
        reach = math.hypot(rx, ry)
        for yi in range(int(math.floor(cy - reach)), int(math.ceil(cy + reach)) + 1):
            lo = hi = None
            for xi in range(int(math.floor(cx - reach)), int(math.ceil(cx + reach)) + 1):
                dx, dy = xi - cx, yi - cy
                u = (dx * cos_r + dy * sin_r) / rx
                v = (-dx * sin_r + dy * cos_r) / ry
                if u * u + v * v <= 1.0:
                    if lo is None:
                        lo = xi
                    hi = xi
            if lo is not None:
                self.span(yi, lo, hi, color)

    def circle(self, cx, cy, r, color):
        self.ellipse(cx, cy, r, r, color)

    def alpha_ellipse(self, cx, cy, rx, ry, color, alpha):
        """Translucent ellipse with radial falloff, so glows have no hard rim."""
        for yi in range(int(math.floor(cy - ry)), int(math.ceil(cy + ry)) + 1):
            t = (yi - cy) / ry
            if abs(t) > 1:
                continue
            dx = rx * math.sqrt(1 - t * t)
            x0 = max(0, int(round((cx - dx) * SS)))
            x1 = min(W - 1, int(round((cx + dx) * SS)))
            for k in range(SS):
                y = int(round(yi * SS)) + k
                if y < 0 or y >= W:
                    continue
                row = y * W * 3
                for x in range(x0, x1 + 1):
                    u = (x / SS - cx) / rx
                    fall = max(0.0, 1.0 - u * u - t * t)
                    a = alpha * fall
                    if a <= 0.003:
                        continue
                    keep = 1.0 - a
                    i = row + x * 3
                    self.buf[i] = round(self.buf[i] * keep + color[0] * a)
                    self.buf[i + 1] = round(self.buf[i + 1] * keep + color[1] * a)
                    self.buf[i + 2] = round(self.buf[i + 2] * keep + color[2] * a)

    def polygon(self, points, color):
        ys = [p[1] for p in points]
        for yi in range(int(math.floor(min(ys))), int(math.ceil(max(ys))) + 1):
            nodes = []
            for (x1, y1), (x2, y2) in zip(points, points[1:] + points[:1]):
                if (y1 <= yi < y2) or (y2 <= yi < y1):
                    nodes.append(x1 + (yi - y1) * (x2 - x1) / (y2 - y1))
            nodes.sort()
            for i in range(0, len(nodes) - 1, 2):
                self.span(yi, nodes[i], nodes[i + 1], color)

    def capsule(self, p, q, r, color):
        """Thick line segment with round caps."""
        x_lo = int(math.floor(min(p[0], q[0]) - r))
        x_hi = int(math.ceil(max(p[0], q[0]) + r))
        y_lo = int(math.floor(min(p[1], q[1]) - r))
        y_hi = int(math.ceil(max(p[1], q[1]) + r))
        vx, vy = q[0] - p[0], q[1] - p[1]
        length_sq = vx * vx + vy * vy or 1.0
        for yi in range(y_lo, y_hi + 1):
            lo = hi = None
            for xi in range(x_lo, x_hi + 1):
                t = max(0.0, min(1.0, ((xi - p[0]) * vx + (yi - p[1]) * vy) / length_sq))
                dx = xi - (p[0] + t * vx)
                dy = yi - (p[1] + t * vy)
                if dx * dx + dy * dy <= r * r:
                    if lo is None:
                        lo = xi
                    hi = xi
            if lo is not None:
                self.span(yi, lo, hi, color)

    def polyline(self, points, r, color):
        for p, q in zip(points, points[1:]):
            self.capsule(p, q, r, color)

    def arc(self, cx, cy, rx, ry, start_deg, end_deg, r, color):
        steps = max(12, int(abs(end_deg - start_deg) / 4))
        pts = []
        for i in range(steps + 1):
            a = math.radians(start_deg + (end_deg - start_deg) * i / steps)
            pts.append((cx + rx * math.cos(a), cy + ry * math.sin(a)))
        self.polyline(pts, r, color)

    def ring(self, cx, cy, r, width, color):
        self.arc(cx, cy, r, r, 0, 360, width, color)

    def downsampled_rows(self):
        rows = []
        buf = self.buf
        for y in range(SIZE):
            row = bytearray(SIZE * 3)
            top = (2 * y) * W * 3
            bot = (2 * y + 1) * W * 3
            for x in range(SIZE):
                i = top + 6 * x
                j = bot + 6 * x
                o = 3 * x
                row[o] = (buf[i] + buf[i + 3] + buf[j] + buf[j + 3] + 2) >> 2
                row[o + 1] = (buf[i + 1] + buf[i + 4] + buf[j + 1] + buf[j + 4] + 2) >> 2
                row[o + 2] = (buf[i + 2] + buf[i + 5] + buf[j + 2] + buf[j + 5] + 2) >> 2
            rows.append(bytes(row))
        return rows


def pine(c, cx, base_y, height, color, snow_color):
    """Layered triangular pine with a snowy cap."""
    c.rect(cx - 7, base_y - 26, cx + 7, base_y, (70, 46, 34))
    tiers = 3
    for i in range(tiers):
        top = base_y - height + i * height * 0.26
        bottom = top + height * 0.46
        half = height * (0.20 + 0.075 * i)
        c.polygon([(cx, top), (cx - half, bottom), (cx + half, bottom)], color)
    cap_top = base_y - height
    c.polygon([(cx, cap_top), (cx - height * 0.075, cap_top + height * 0.17),
               (cx + height * 0.075, cap_top + height * 0.17)], snow_color)


def present(c, cx, cy, w, h, box, ribbon, rot=0.0):
    """Wrapped gift box with crossed ribbon and a bow; never any label."""
    cos_r, sin_r = math.cos(rot), math.sin(rot)

    def place(dx, dy):
        return (cx + dx * cos_r - dy * sin_r, cy + dx * sin_r + dy * cos_r)

    corners = [place(-w / 2, -h / 2), place(w / 2, -h / 2),
               place(w / 2, h / 2), place(-w / 2, h / 2)]
    c.polygon(corners, box)
    c.capsule(place(0, -h / 2), place(0, h / 2), 7, ribbon)
    c.capsule(place(-w / 2, 0), place(w / 2, 0), 7, ribbon)
    bow = place(0, -h / 2 - 4)
    c.ellipse(bow[0] - 16, bow[1] - 8, 18, 10, ribbon, rot - 0.6)
    c.ellipse(bow[0] + 16, bow[1] - 8, 18, 10, ribbon, rot + 0.6)
    c.circle(bow[0], bow[1] - 4, 8, ribbon)


def bell(c, cx, cy, r=13):
    c.circle(cx, cy, r, BELL)
    c.circle(cx - r * 0.35, cy - r * 0.35, r * 0.32, (255, 240, 190))
    c.capsule((cx - r * 0.55, cy + r * 0.45), (cx + r * 0.55, cy + r * 0.45), 2.5, GOLD_DARK)


def antler(c, base, tip, flip):
    """Branching antler: one main beam with three tines."""
    mid = ((base[0] + tip[0]) / 2 + flip * 22, (base[1] + tip[1]) / 2)
    c.polyline([base, mid, tip], 8, ANTLER)
    for t, reach in ((0.28, 52), (0.52, 62), (0.76, 48)):
        start = (base[0] + (tip[0] - base[0]) * t + flip * 22 * math.sin(t * math.pi),
                 base[1] + (tip[1] - base[1]) * t)
        # Tines rake outward and up, never parallel to the beam, so the
        # silhouette reads as antler rather than a raised arm.
        end = (start[0] + flip * reach * 0.95, start[1] - reach * 0.72)
        c.capsule(start, end, 5.5, ANTLER)


def draw():
    c = Canvas()

    # --- Night sky, stars, moon -------------------------------------------
    for y in range(0, 830):
        c.span(y, 0, SIZE, lerp(SKY_TOP, SKY_LOW, y / 830))
    seed = 20261224
    for _ in range(170):
        seed = (seed * 1103515245 + 12345) % (2 ** 31)
        x = seed % SIZE
        seed = (seed * 1103515245 + 12345) % (2 ** 31)
        y = seed % 700
        seed = (seed * 1103515245 + 12345) % (2 ** 31)
        r = 1.6 + (seed % 3)
        if math.hypot(x - 148, y - 138) < 105:
            continue
        c.circle(x, y, r, (226, 236, 255))
        if seed % 11 == 0:
            c.capsule((x - 9, y), (x + 9, y), 1.6, (200, 220, 255))
            c.capsule((x, y - 9), (x, y + 9), 1.6, (200, 220, 255))
    c.alpha_ellipse(148, 138, 150, 150, (250, 240, 200), 0.16)
    c.circle(148, 138, 82, MOON)
    c.circle(118, 112, 16, MOON_SHADE)
    c.circle(178, 168, 12, MOON_SHADE)
    c.circle(160, 96, 9, MOON_SHADE)

    # --- Pines and snowfield ------------------------------------------------
    for cx, h in ((36, 330), (108, 250), (952, 300), (1010, 380), (884, 210)):
        pine(c, cx, 828, h, PINE_FAR, SNOW_SHADE)
    c.rect(0, 806, SIZE, SIZE, SNOW)
    c.ellipse(180, 838, 330, 62, SNOW)
    c.ellipse(850, 852, 360, 70, SNOW)
    c.ellipse(512, 1010, 640, 90, (246, 249, 255))
    for cx, h in ((64, 210), (972, 240)):
        pine(c, cx, 900, h, PINE_NEAR, SNOW)
    c.alpha_ellipse(470, 838, 360, 40, SHADOW, 0.45)
    c.alpha_ellipse(848, 884, 130, 24, SHADOW, 0.45)
    c.alpha_ellipse(150, 852, 150, 28, SHADOW, 0.4)

    # Warm lantern glow pooling around the sleigh's front corner.
    c.alpha_ellipse(728, 724, 300, 220, (255, 190, 90), 0.20)
    c.alpha_ellipse(728, 724, 180, 130, (255, 205, 110), 0.20)

    # --- The wide-awake reindeer, left, staring at the sleeper --------------
    c.ellipse(112, 706, 128, 100, FUR_DARK)          # body behind the sleigh
    c.capsule((84, 772), (78, 852), 20, FUR_DARK)    # legs in the snow
    c.capsule((182, 772), (190, 852), 20, FUR_DARK)
    c.ellipse(78, 858, 26, 13, HOOF)
    c.ellipse(190, 858, 26, 13, HOOF)
    c.capsule((142, 652), (150, 500), 38, FUR_DARK)  # upright neck, head held
    antler(c, (116, 404), (66, 272), -1)             # high and clear of the
    antler(c, (168, 398), (204, 268), 1)             # sleeper's sprawled body
    c.ellipse(88, 436, 32, 15, FUR_DARK, -0.7)       # perked ears
    c.ellipse(198, 424, 32, 15, FUR_DARK, 0.7)
    c.ellipse(144, 446, 66, 58, FUR)                 # head
    c.ellipse(198, 472, 42, 30, FUR_LIGHT)           # muzzle turned right
    c.circle(232, 460, 14, (90, 40, 44))             # nose
    c.circle(164, 428, 21, WHITE)                    # wide eye...
    c.circle(174, 428, 10, BLACK)                    # ...pupil locked right
    c.circle(177, 424, 3.5, WHITE)
    c.arc(164, 398, 26, 14, 200, 335, 5, FUR_DARK)   # raised brow
    c.arc(204, 492, 17, 10, 15, 150, 4, FUR_DARK)    # small round mouth
    c.capsule((118, 530), (190, 512), 13, STRAP)     # its harness: properly on
    bell(c, 156, 540, 14)
    bell(c, 194, 526, 12)

    # --- Gift sacks mounded in the sleigh bed --------------------------------
    c.ellipse(308, 540, 178, 132, SACK_GREEN_DARK)
    c.ellipse(308, 522, 168, 122, SACK_GREEN)
    c.ellipse(548, 552, 168, 122, SACK_PLUM_DARK)
    c.ellipse(548, 536, 158, 112, SACK_PLUM)
    c.polygon([(244, 438), (308, 378), (374, 438), (340, 474), (274, 474)], SACK_GREEN)
    c.capsule((272, 448), (346, 448), 9, GOLD_DARK)  # tied sack neck
    # Presents poking out of the sacks, clear above the sleeper's back line.
    present(c, 238, 402, 92, 76, PINK_BOX, GOLD, rot=-0.16)
    present(c, 462, 382, 80, 66, PURPLE_BOX, BUBBLE, rot=0.12)

    # --- Sleigh body and runners ---------------------------------------------
    c.polyline([(168, 820), (420, 832), (668, 826), (742, 786), (756, 724),
                (724, 692), (688, 706)], 10, GOLD_DARK)
    c.polyline([(168, 820), (420, 832), (668, 826), (742, 786), (756, 724),
                (724, 692), (688, 706)], 5, GOLD)
    for x in (262, 452, 628):
        c.capsule((x, 742), (x - 6, 822), 9, SLEIGH_DARK)
    bed = [(176, 596), (706, 596), (668, 736), (560, 764), (300, 764), (208, 724)]
    c.polygon([(x, y + 7) for x, y in bed], INK)
    c.polygon(bed, SLEIGH)
    c.polygon([(216, 628), (664, 628), (638, 712), (540, 734), (322, 734), (246, 704)],
              SLEIGH_PANEL)
    c.capsule((172, 592), (710, 592), 13, GOLD)       # top rim
    c.capsule((172, 592), (710, 592), 6, (255, 222, 140))
    c.arc(340, 676, 52, 30, 0, 360, 6, GOLD)          # painted swirls
    c.arc(520, 676, 52, 30, 0, 360, 6, GOLD)
    c.circle(430, 676, 12, GOLD)

    # The present serving as a pillow, poking over the sleigh's right end.
    present(c, 690, 548, 172, 126, TEAL_BOX, GOLD, rot=0.05)

    # --- The sleeper, sprawled across the sacks ------------------------------
    c.ellipse(448, 482, 252, 104, INK, -0.05)         # outline pass
    c.ellipse(448, 478, 244, 98, FUR, -0.05)          # barrel body
    c.ellipse(432, 522, 172, 50, FUR_LIGHT, -0.04)    # pale belly
    for dx, dy, r in ((0, 0, 30), (-22, 16, 23), (20, 18, 21)):
        c.circle(214 + dx, 498 + dy, r, CREAM)        # fluffy tail, clear of
    c.circle(206, 492, 12, FUR_LIGHT)                 # the awake deer's muzzle
    c.arc(448, 478, 224, 84, 195, 330, 7, FUR_DARK)   # back shading
    c.ellipse(322, 500, 34, 20, FUR_DARK, 0.5)        # dapple spots
    c.ellipse(486, 452, 28, 16, FUR_DARK, -0.4)

    # Legs draped bonelessly over the front of the sleigh.
    c.capsule((312, 548), (282, 664), 27, FUR)
    c.capsule((282, 664), (306, 700), 23, FUR)
    c.ellipse(318, 706, 30, 17, HOOF, 0.3)
    c.capsule((596, 548), (636, 668), 27, FUR)
    c.capsule((636, 668), (612, 704), 23, FUR)
    c.ellipse(604, 712, 30, 17, HOOF, -0.3)
    c.capsule((430, 566), (452, 652), 24, FUR_DARK)   # one hind leg flopped
    c.ellipse(458, 664, 27, 15, HOOF, 0.2)

    # Head resting sideways on the present pillow.
    antler(c, (618, 396), (556, 262), -1)
    antler(c, (676, 388), (716, 252), 1)
    c.ellipse(600, 428, 40, 18, FUR_DARK, -0.8)       # flopped ear
    c.ellipse(668, 452, 112, 84, INK, 0.30)
    c.ellipse(668, 448, 105, 78, FUR, 0.30)
    c.ellipse(742, 492, 58, 42, CREAM, 0.30)          # muzzle
    c.circle(788, 474, 19, (196, 44, 52))             # red nose
    c.circle(781, 467, 6, (255, 170, 170))
    c.arc(676, 446, 30, 18, 20, 165, 6, INK)          # closed, contented eye
    c.arc(752, 516, 20, 12, 10, 140, 5, FUR_DARK)     # sleepy smile
    c.alpha_ellipse(700, 492, 30, 18, BLUSH, 0.55)
    for dx, dy, r in ((0, 0, 17), (20, 8, 13), (-18, 9, 12)):
        c.circle(812 + dx, 512 + dy, r, (240, 248, 255))  # breath puff

    # Harness, half on: one strap buckled across the chest...
    c.capsule((566, 392), (622, 562), 17, STRAP)
    c.capsule((566, 392), (622, 562), 8, (176, 44, 56))
    c.rect(578, 462, 624, 504, GOLD)                  # buckle
    c.rect(589, 473, 613, 493, STRAP)
    bell(c, 574, 428, 14)
    bell(c, 614, 536, 14)
    # ...the other strap dangling loose over the sleigh side, bells and all.
    c.polyline([(648, 520), (676, 600), (668, 676), (700, 726)], 11, STRAP)
    c.ring(706, 738, 17, 6, GOLD)                     # unbuckled ring, swinging
    bell(c, 672, 612, 13)
    bell(c, 676, 684, 13)

    # Sleep bubbles rising from the sleeper (no letters, just bubbles).
    for cx, cy, r in ((826, 388, 16), (852, 314, 24), (892, 222, 37)):
        c.alpha_ellipse(cx, cy, r, r, BUBBLE, 0.35)
        c.ring(cx, cy, r, 5, BUBBLE)
        c.arc(cx, cy, r * 0.62, r * 0.62, 180, 265, 4, WHITE)

    # --- Santa, hands on hips, tapping one boot -------------------------------
    sx = 852
    c.capsule((sx - 34, 742), (sx - 40, 848), 25, SANTA_DARK)   # standing leg
    c.polygon([(sx - 72, 846), (sx - 8, 846), (sx - 6, 878), (sx - 78, 878)], BLACK)
    c.capsule((sx + 36, 742), (sx + 66, 826), 25, SANTA_DARK)   # tapping leg
    c.polygon([(sx + 44, 812), (sx + 104, 838), (sx + 98, 866), (sx + 38, 846)], BLACK)
    for rr in (26, 44):                                          # tap motion arcs
        c.arc(sx + 92, 884, rr, rr * 0.45, 195, 330, 5, SHADOW)
    c.ellipse(sx, 648, 96, 128, INK)                             # coat outline
    c.ellipse(sx, 644, 89, 121, SANTA_RED)
    c.polygon([(sx - 84, 700), (sx + 84, 700), (sx + 70, 786), (sx - 70, 786)],
              SANTA_RED)                                         # coat skirt
    c.capsule((sx - 78, 776), (sx + 78, 776), 12, WHITE)         # fur hem
    c.rect(sx - 82, 652, sx + 82, 692, BLACK)                    # belt
    c.rect(sx - 24, 656, sx + 24, 688, GOLD)
    c.rect(sx - 13, 665, sx + 13, 679, BLACK)
    # Arms akimbo: shoulder out to elbow, back in to hands on hips.
    for side in (-1, 1):
        shoulder = (sx + side * 72, 566)
        elbow = (sx + side * 138, 640)
        hand = (sx + side * 78, 700)
        c.polyline([shoulder, elbow, hand], 26, SANTA_RED)
        c.circle(elbow[0], elbow[1], 27, SANTA_RED)
        c.circle(hand[0], hand[1], 21, WHITE)                     # cuff
        c.circle(hand[0] - side * 6, hand[1] + 8, 16, SKIN)       # hand on hip
    c.circle(sx, 486, 56, SKIN)                                  # face
    c.ellipse(sx, 552, 62, 74, WHITE)                            # beard
    c.ellipse(sx - 26, 518, 30, 15, WHITE, 0.35)                 # moustache
    c.ellipse(sx + 26, 518, 30, 15, WHITE, -0.35)
    c.circle(sx, 500, 14, (240, 150, 130))                       # nose
    c.circle(sx - 24, 472, 7, BLACK)                             # eyes glare left
    c.circle(sx + 22, 472, 7, BLACK)
    c.capsule((sx - 42, 448), (sx - 8, 458), 6, WHITE)           # cross brows
    c.capsule((sx + 40, 448), (sx + 8, 458), 6, WHITE)
    c.alpha_ellipse(sx - 40, 498, 15, 10, BLUSH, 0.6)
    c.alpha_ellipse(sx + 40, 498, 15, 10, BLUSH, 0.6)
    c.polygon([(sx - 58, 446), (sx + 58, 446), (sx + 96, 356), (sx + 30, 372)],
              SANTA_RED)                                         # floppy hat
    c.capsule((sx - 60, 448), (sx + 60, 448), 15, WHITE)
    c.circle(sx + 100, 356, 22, WHITE)                           # pom-pom

    # --- Lantern on the snow between sleigh and Santa -------------------------
    lx, ly = 742, 812
    c.alpha_ellipse(lx, ly, 92, 80, (255, 200, 100), 0.35)
    c.arc(lx, ly - 44, 26, 22, 180, 360, 6, BLACK)
    c.polygon([(lx - 34, ly - 34), (lx + 34, ly - 34), (lx + 24, ly - 52),
               (lx - 24, ly - 52)], BLACK)
    c.rect(lx - 30, ly - 34, lx + 30, ly + 38, BLACK)
    c.rect(lx - 21, ly - 26, lx + 21, ly + 30, LANTERN_GLASS)
    c.ellipse(lx, ly + 2, 11, 18, (255, 240, 200))
    c.rect(lx - 34, ly + 38, lx + 34, ly + 50, BLACK)

    # --- Falling snow and foreground sparkle ----------------------------------
    seed = 1225
    for _ in range(120):
        seed = (seed * 1103515245 + 12345) % (2 ** 31)
        x = seed % SIZE
        seed = (seed * 1103515245 + 12345) % (2 ** 31)
        y = seed % SIZE
        seed = (seed * 1103515245 + 12345) % (2 ** 31)
        c.alpha_ellipse(x, y, 3 + seed % 4, 3 + seed % 4, WHITE, 0.75)
    for x, y in ((140, 930), (420, 962), (660, 928), (930, 950), (300, 888)):
        c.capsule((x - 12, y), (x + 12, y), 2.5, WHITE)
        c.capsule((x, y - 12), (x, y + 12), 2.5, WHITE)

    return c


def encode_png(rows):
    def chunk(kind, data):
        return (struct.pack(">I", len(data)) + kind + data
                + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF))

    raw = b"".join(b"\x00" + row for row in rows)
    ihdr = struct.pack(">IIBBBBB", SIZE, SIZE, 8, 2, 0, 0, 0)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr)
            + chunk(b"IDAT", zlib.compress(raw, 9)) + chunk(b"IEND", b""))


def main():
    os.umask(0o022)
    out_dir = os.environ.get("MAKEFUN_OUTPUT_DIR") or "/output"
    os.makedirs(out_dir, exist_ok=True)
    png = encode_png(draw().downsampled_rows())
    path = os.path.join(out_dir, "entry.png")
    with open(path, "wb") as fh:
        fh.write(png)
    try:
        os.chmod(path, 0o644)
    except OSError:
        pass


if __name__ == "__main__":
    main()
