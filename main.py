#!/usr/bin/env python3
"""Night Shift Operator - retro-futuristic mission patch.

Pure-stdlib renderer: analytic shapes rasterised at 2x supersampling,
box-downsampled to 1024x1024, written as a PNG with zlib/struct only.
Deterministic: every star and stitch is placed from fixed tables/formulae.
"""
import math
import os
import struct
import zlib

S = 2                      # supersample factor
W = H = 1024
NAVY = (20, 33, 61)
DEEP = (11, 16, 32)
CREAM = (246, 235, 215)
ORANGE = (240, 100, 35)
RED = (199, 62, 44)
TEAL = (21, 145, 123)
DTEAL = (16, 92, 96)
CYAN = (111, 227, 212)
MUSTARD = (242, 177, 52)
RAY = (27, 52, 92)


class Canvas:
    def __init__(self, w, h, bg):
        self.w, self.h = w * S, h * S
        self.px = bytearray(bytes(bg) * (self.w * self.h))
        self.clip = None          # (cx, cy, r) in design coords

    def _span(self, y, x0, x1, col):
        if y < 0 or y >= self.h:
            return
        if self.clip:
            cx, cy, r = self.clip
            dy = (y + 0.5) / S - cy
            if abs(dy) >= r:
                return
            half = math.sqrt(r * r - dy * dy)
            x0 = max(x0, int((cx - half) * S))
            x1 = min(x1, int((cx + half) * S))
        x0 = max(0, x0)
        x1 = min(self.w, x1)
        if x1 <= x0:
            return
        i = (y * self.w + x0) * 3
        self.px[i:i + (x1 - x0) * 3] = bytes(col) * (x1 - x0)

    def poly(self, pts, col):
        """Scanline polygon fill, pts in design coords."""
        p = [(x * S, y * S) for x, y in pts]
        ys = [q[1] for q in p]
        y0, y1 = max(0, int(min(ys))), min(self.h - 1, int(max(ys)))
        n = len(p)
        for y in range(y0, y1 + 1):
            yc = y + 0.5
            xs = []
            for i in range(n):
                x1, yy1 = p[i]
                x2, yy2 = p[(i + 1) % n]
                if (yy1 <= yc < yy2) or (yy2 <= yc < yy1):
                    xs.append(x1 + (yc - yy1) * (x2 - x1) / (yy2 - yy1))
            xs.sort()
            for i in range(0, len(xs) - 1, 2):
                self._span(y, int(round(xs[i])), int(round(xs[i + 1])), col)

    def circle(self, cx, cy, r, col):
        self.ellipse(cx, cy, r, r, col)

    def ellipse(self, cx, cy, rx, ry, col, rot=0.0):
        pts = []
        for i in range(96):
            a = 2 * math.pi * i / 96
            x, y = rx * math.cos(a), ry * math.sin(a)
            pts.append((cx + x * math.cos(rot) - y * math.sin(rot),
                        cy + x * math.sin(rot) + y * math.cos(rot)))
        self.poly(pts, col)

    def ring(self, cx, cy, r, width, col, a0=0.0, a1=2 * math.pi):
        steps = max(24, int(abs(a1 - a0) / 0.02))
        outer = [(cx + (r + width / 2) * math.cos(a0 + (a1 - a0) * i / steps),
                  cy + (r + width / 2) * math.sin(a0 + (a1 - a0) * i / steps))
                 for i in range(steps + 1)]
        inner = [(cx + (r - width / 2) * math.cos(a0 + (a1 - a0) * i / steps),
                  cy + (r - width / 2) * math.sin(a0 + (a1 - a0) * i / steps))
                 for i in range(steps, -1, -1)]
        self.poly(outer + inner, col)

    def thick_line(self, x0, y0, x1, y1, width, col):
        dx, dy = x1 - x0, y1 - y0
        ln = math.hypot(dx, dy) or 1.0
        nx, ny = -dy / ln * width / 2, dx / ln * width / 2
        self.poly([(x0 + nx, y0 + ny), (x1 + nx, y1 + ny),
                   (x1 - nx, y1 - ny), (x0 - nx, y0 - ny)], col)
        self.circle(x0, y0, width / 2, col)
        self.circle(x1, y1, width / 2, col)

    def rrect(self, x, y, w, h, r, col):
        pts = []
        for cx, cy, a0 in ((x + w - r, y + r, -90), (x + w - r, y + h - r, 0),
                           (x + r, y + h - r, 90), (x + r, y + r, 180)):
            for i in range(13):
                a = math.radians(a0 + 90 * i / 12)
                pts.append((cx + r * math.cos(a), cy + r * math.sin(a)))
        self.poly(pts, col)

    def star4(self, cx, cy, r, col, waist=0.22):
        pts = []
        for i in range(8):
            a = math.pi / 2 + i * math.pi / 4
            rad = r if i % 2 == 0 else r * waist
            pts.append((cx + rad * math.cos(a), cy - rad * math.sin(a)))
        self.poly(pts, col)

    def star5(self, cx, cy, r, col, rot=-math.pi / 2):
        pts = []
        for i in range(10):
            a = rot + i * math.pi / 5
            rad = r if i % 2 == 0 else r * 0.45
            pts.append((cx + rad * math.cos(a), cy + rad * math.sin(a)))
        self.poly(pts, col)

    def wedge(self, cx, cy, r, a0, a1, col):
        pts = [(cx, cy)]
        steps = max(4, int(abs(a1 - a0) / 0.03))
        for i in range(steps + 1):
            a = a0 + (a1 - a0) * i / steps
            pts.append((cx + r * math.cos(a), cy + r * math.sin(a)))
        self.poly(pts, col)

    def downsample_png(self, path):
        w, h, src = self.w // S, self.h // S, self.px
        raw = bytearray()
        for y in range(h):
            raw.append(0)
            r0 = (2 * y) * self.w * 3
            r1 = (2 * y + 1) * self.w * 3
            for x in range(w):
                i = x * 6
                raw += bytes(((src[r0 + i] + src[r0 + i + 3] +
                               src[r1 + i] + src[r1 + i + 3] + 2) >> 2,
                              (src[r0 + i + 1] + src[r0 + i + 4] +
                               src[r1 + i + 1] + src[r1 + i + 4] + 2) >> 2,
                              (src[r0 + i + 2] + src[r0 + i + 5] +
                               src[r1 + i + 2] + src[r1 + i + 5] + 2) >> 2))

        def chunk(tag, data):
            c = struct.pack(">I", len(data)) + tag + data
            return c + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)

        png = (b"\x89PNG\r\n\x1a\n"
               + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0))
               + chunk(b"IDAT", zlib.compress(bytes(raw), 9))
               + chunk(b"IEND", b""))
        with open(path, "wb") as f:
            f.write(png)
        return len(png)


# 5x7 block font, rows top-to-bottom, '#' = ink. Only glyphs the patch uses.
FONT = {
    "A": [".###.", "#...#", "#...#", "#####", "#...#", "#...#", "#...#"],
    "E": ["#####", "#....", "#....", "####.", "#....", "#....", "#####"],
    "F": ["#####", "#....", "#....", "####.", "#....", "#....", "#...."],
    "G": [".####", "#....", "#....", "#.###", "#...#", "#...#", ".###."],
    "H": ["#...#", "#...#", "#...#", "#####", "#...#", "#...#", "#...#"],
    "I": ["#####", "..#..", "..#..", "..#..", "..#..", "..#..", "#####"],
    "N": ["#...#", "##..#", "##..#", "#.#.#", "#..##", "#..##", "#...#"],
    "O": [".###.", "#...#", "#...#", "#...#", "#...#", "#...#", ".###."],
    "P": ["####.", "#...#", "#...#", "####.", "#....", "#....", "#...."],
    "R": ["####.", "#...#", "#...#", "####.", "#.#..", "#..#.", "#...#"],
    "S": [".####", "#....", "#....", ".###.", "....#", "....#", "####."],
    "T": ["#####", "..#..", "..#..", "..#..", "..#..", "..#..", "..#.."],
    "U": ["#...#", "#...#", "#...#", "#...#", "#...#", "#...#", ".###."],
    "0": [".###.", "#..##", "#.#.#", "##..#", "#...#", "#...#", ".###."],
    "3": ["####.", "....#", "....#", ".###.", "....#", "....#", "####."],
    ":": [".....", "..#..", "..#..", ".....", "..#..", "..#..", "....."],
    " ": ["....."] * 7,
}


def arc_text(cv, text, cx, cy, radius, cell, col, top=True):
    """Letters standing on a circular band; bottom text reads left-to-right
    with glyph tops pointing at the centre, as on a sewn patch."""
    advance = 6.4 * cell
    total = advance * len(text) - 1.4 * cell
    for idx, ch in enumerate(text):
        s = -total / 2 + idx * advance + 2.5 * cell   # arc offset from centre
        if top:
            a = -math.pi / 2 + s / radius
            up = (math.cos(a), math.sin(a))           # away from centre
        else:
            a = math.pi / 2 - s / radius
            up = (-math.cos(a), -math.sin(a))         # toward centre
        right = (-up[1], up[0])
        gx = cx + radius * math.cos(a)
        gy = cy + radius * math.sin(a)
        for row, line in enumerate(FONT[ch]):
            for col_i, mark in enumerate(line):
                if mark != "#":
                    continue
                # cell centre in glyph space: x right, y up from band centre
                lx = (col_i - 2) * cell
                ly = (3 - row) * cell
                px = gx + right[0] * lx + up[0] * ly
                py = gy + right[1] * lx + up[1] * ly
                hcell = cell * 0.54
                pts = [(px + right[0] * dx + up[0] * dy,
                        py + right[1] * dx + up[1] * dy)
                       for dx, dy in ((-hcell, -hcell), (hcell, -hcell),
                                      (hcell, hcell), (-hcell, hcell))]
                cv.poly(pts, col)


def flat_text(cv, text, cx, cy, cell, col):
    advance = 6.2 * cell
    x = cx - (advance * len(text) - 1.2 * cell) / 2
    for ch in text:
        for row, line in enumerate(FONT[ch]):
            for col_i, mark in enumerate(line):
                if mark == "#":
                    cv.poly([(x + col_i * cell, cy + (row - 3.5) * cell),
                             (x + (col_i + 1.08) * cell, cy + (row - 3.5) * cell),
                             (x + (col_i + 1.08) * cell, cy + (row - 2.42) * cell),
                             (x + col_i * cell, cy + (row - 2.42) * cell)], col)
        x += advance


def orbit_point(t):
    """Point on the tilted orbit ellipse around the operator."""
    cx, cy, rx, ry, rot = 512, 545, 332, 118, -0.32
    x, y = rx * math.cos(t), ry * math.sin(t)
    return (cx + x * math.cos(rot) - y * math.sin(rot),
            cy + x * math.sin(rot) + y * math.cos(rot))


def draw_orbit(cv, t0, t1, col=ORANGE, r=8):
    steps = max(8, int(abs(t1 - t0) * 90))
    for i in range(steps + 1):
        x, y = orbit_point(t0 + (t1 - t0) * i / steps)
        cv.circle(x, y, r, col)


def scene():
    cv = Canvas(W, H, DEEP)
    # sparse stars in the dark corners outside the patch
    for x, y, r in ((52, 70, 4), (110, 180, 3), (950, 90, 4), (905, 210, 3),
                    (70, 900, 4), (150, 965, 3), (955, 905, 4), (880, 970, 3),
                    (40, 480, 3), (982, 520, 3)):
        cv.circle(x, y, r, CREAM)

    # ---- patch body: cream rim, orange pinstripe, lettering band ----
    cv.circle(512, 512, 494, NAVY)
    cv.circle(512, 512, 490, CREAM)
    # stitched seam dashes around the rim
    for i in range(72):
        a = 2 * math.pi * i / 72
        cx, cy = 512 + 476 * math.cos(a), 512 + 476 * math.sin(a)
        tx, ty = -math.sin(a), math.cos(a)          # tangent
        rx, ry = math.cos(a), math.sin(a)           # radial
        cv.poly([(cx + tx * dx + rx * dy, cy + ty * dx + ry * dy)
                 for dx, dy in ((-9, -3), (9, -3), (9, 3), (-9, 3))], NAVY)
    cv.circle(512, 512, 462, ORANGE)
    cv.circle(512, 512, 448, CREAM)
    cv.circle(512, 512, 368, ORANGE)

    # ---- night field inside the band ----
    cv.circle(512, 512, 356, NAVY)
    cv.clip = (512, 512, 356)
    # mid-century sunburst rays behind the operator
    for i in range(24):
        a0 = 2 * math.pi * i / 24
        if i % 2 == 0:
            cv.wedge(512, 560, 580, a0, a0 + math.pi / 24, RAY)
    # fixed star field
    for x, y, r in ((225, 300, 5), (300, 215, 4), (420, 195, 5), (610, 190, 4),
                    (720, 230, 5), (805, 330, 4), (215, 470, 4), (820, 520, 5),
                    (250, 640, 4), (790, 680, 4), (360, 250, 3), (665, 300, 3),
                    (195, 580, 3), (845, 430, 3)):
        cv.circle(x, y, r, CREAM)
    for x, y, r in ((330, 330, 20), (700, 180, 16), (800, 610, 18), (230, 720, 15)):
        cv.star4(x, y, r, MUSTARD)
    # big crescent moon halo behind the helmet
    cv.circle(415, 445, 225, CREAM)
    cv.circle(482, 410, 198, NAVY)
    # retro horizon stripes behind the shoulders
    for y, h, col in ((698, 22, ORANGE), (726, 20, RED), (752, 22, MUSTARD)):
        cv.poly([(120, y), (904, y), (904, y + h), (120, y + h)], col)
    # orbit ring, far side
    draw_orbit(cv, math.pi, 2 * math.pi)

    # ---- antenna + beacon star ----
    cv.thick_line(512, 345, 512, 258, 15, CREAM)
    cv.thick_line(512, 345, 512, 258, 7, ORANGE)
    cv.star4(512, 230, 44, ORANGE)
    cv.star4(512, 230, 24, MUSTARD)
    cv.circle(512, 230, 8, CREAM)

    # ---- helmet dome ----
    cv.circle(512, 505, 198, NAVY)
    cv.circle(512, 505, 186, CREAM)
    cv.ring(512, 505, 172, 30, ORANGE, math.pi * 1.04, math.pi * 1.96)
    cv.ring(512, 505, 172, 8, MUSTARD, math.pi * 1.20, math.pi * 1.80)

    # ---- torso / flight jacket ----
    torso = [(298, 885), (312, 748), (378, 696), (512, 672),
             (646, 696), (712, 748), (726, 885)]
    cv.poly([(512 + (x - 512) * 1.045, 790 + (y - 790) * 1.045)
             for x, y in torso], NAVY)
    cv.poly(torso, DTEAL)
    cv.poly([(430, 682), (512, 770), (594, 682), (594, 716),
             (512, 806), (430, 716)], CREAM)                    # collar V
    cv.poly([(462, 694), (512, 752), (562, 694), (562, 716),
             (512, 776), (462, 716)], ORANGE)                   # inner V
    cv.thick_line(512, 790, 512, 885, 9, NAVY)                   # zip
    # chest mission badge (viewer left) and pressure gauge (viewer right)
    cv.circle(388, 780, 38, NAVY)
    cv.circle(388, 780, 32, CREAM)
    cv.star5(388, 780, 24, ORANGE)
    cv.circle(636, 780, 34, NAVY)
    cv.circle(636, 780, 28, CREAM)
    cv.thick_line(636, 780, 654, 762, 6, RED)
    cv.circle(636, 780, 6, NAVY)
    for a in (2.6, 3.6, 4.6, 5.6):
        cv.circle(636 + 20 * math.cos(a), 780 + 20 * math.sin(a), 3, NAVY)

    # ---- visor face ----
    cv.ellipse(512, 522, 152, 116, NAVY)
    cv.ellipse(512, 522, 140, 104, (16, 42, 74))
    # glass sheen streaks
    cv.poly([(408, 486), (470, 428), (498, 428), (436, 486)], RAY)
    cv.poly([(448, 500), (528, 426), (544, 426), (464, 500)], RAY)
    # status lights
    for x, col in ((472, MUSTARD), (512, ORANGE), (552, CYAN)):
        cv.circle(x, 448, 10, col)
    # glowing eyes
    for x in (455, 569):
        cv.ellipse(x, 518, 21, 32, CYAN)
        cv.circle(x - 7, 504, 7, CREAM)
    # cheek lamps and mouth grille
    cv.circle(398, 578, 12, ORANGE)
    cv.circle(626, 578, 12, ORANGE)
    cv.rrect(470, 578, 84, 28, 14, DTEAL)
    for x in (488, 503, 518, 533):
        cv.rrect(x, 584, 7, 16, 3, CREAM)

    # ---- headset ear cups + boom microphone ----
    for x in (292, 656):
        cv.rrect(x, 452, 76, 154, 36, NAVY)
        cv.rrect(x + 12, 464, 52, 130, 26, ORANGE)
        cv.circle(x + 38, 529, 14, CYAN)
        cv.circle(x + 38, 529, 6, NAVY)
    mic = [(694, 592), (668, 632), (628, 650), (604, 646)]
    for (x0, y0), (x1, y1) in zip(mic, mic[1:]):
        cv.thick_line(x0, y0, x1, y1, 12, NAVY)
    cv.circle(598, 645, 19, NAVY)
    cv.circle(598, 645, 13, ORANGE)

    # ---- orbit ring, near side sweeping across the jacket ----
    draw_orbit(cv, 0.05, math.pi - 0.05)
    # little satellite riding the orbit, upper right
    sx, sy = orbit_point(-0.62)
    for sgn in (-1, 1):
        cv.poly([(sx + sgn * 18, sy - 16), (sx + sgn * 62, sy - 16),
                 (sx + sgn * 62, sy + 16), (sx + sgn * 18, sy + 16)], NAVY)
        cv.poly([(sx + sgn * 22, sy - 12), (sx + sgn * 58, sy - 12),
                 (sx + sgn * 58, sy + 12), (sx + sgn * 22, sy + 12)], TEAL)
        cv.thick_line(sx + sgn * 40, sy - 12, sx + sgn * 40, sy + 12, 4, NAVY)
    cv.circle(sx, sy, 23, NAVY)
    cv.circle(sx, sy, 18, CREAM)
    cv.circle(sx, sy, 8, ORANGE)

    # ---- 03:00 shift tag on the jacket ----
    cv.rrect(428, 800, 168, 54, 16, NAVY)
    cv.rrect(434, 806, 156, 42, 13, ORANGE)
    flat_text(cv, "03:00", 512, 828, 4.4, CREAM)
    cv.clip = None

    # ---- lettering band + separator stars ----
    arc_text(cv, "NIGHT SHIFT", 512, 512, 402, 10, NAVY, top=True)
    arc_text(cv, "OPERATOR", 512, 512, 402, 10, NAVY, top=False)
    for x in (110, 914):
        cv.star5(x, 512, 30, ORANGE)
        cv.star5(x, 512, 13, MUSTARD)
    return cv


def main():
    out = "/output/entry.png"
    if not os.path.isdir("/output"):
        out = os.path.join(os.path.dirname(os.path.abspath(__file__)), "entry.png")
    size = scene().downsample_png(out)
    print(f"wrote {out} {W}x{H} {size} bytes")


if __name__ == "__main__":
    main()
