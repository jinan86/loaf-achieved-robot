#!/usr/bin/env python3
"""Loaf Achieved: a flour-dusted kitchen robot proudly lifts its first
lopsided sourdough. Stdlib-only procedural illustration, 1024x1024 PNG.

Rendered with analytic span-fill shapes at 2x supersampling, then box
downscaled. Deterministic: fixed seed, no external files, no network.
"""
import math
import os
import random
import struct
import zlib

S = 2                      # supersampling factor
W = H = 1024
SW, SH = W * S, H * S
_BLEND = {}   # (color, alpha) -> translate tables


def hx(c):
    return (int(c[1:3], 16), int(c[3:5], 16), int(c[5:7], 16))


def mix(a, b, t):
    return tuple(round(a[i] + (b[i] - a[i]) * t) for i in range(3))


class Canvas:
    """RGB canvas addressed in 1024-space; stored at supersampled size."""

    def __init__(self):
        self.rows = [bytearray(SW * 3) for _ in range(SH)]

    def span(self, y, x0, x1, col, alpha=255):
        if y < 0 or y >= SH:
            return
        x0 = max(0, x0)
        x1 = min(SW - 1, x1)
        if x1 < x0:
            return
        row = self.rows[y]
        if alpha >= 255:
            row[x0 * 3:(x1 + 1) * 3] = bytes(col) * (x1 - x0 + 1)
        else:
            key = (col, alpha)
            tables = _BLEND.get(key)
            if tables is None:
                ia = 255 - alpha
                tables = tuple(bytes((c * alpha + v * ia) // 255
                                     for v in range(256)) for c in col)
                _BLEND[key] = tables
            n = x1 - x0 + 1
            for ch in range(3):
                seg = bytes(row[x0 * 3 + ch:(x1 + 1) * 3:3])
                row[x0 * 3 + ch:(x1 + 1) * 3:3] = seg.translate(tables[ch])

    def rect(self, x0, y0, x1, y1, col, alpha=255):
        for y in range(round(y0 * S), round(y1 * S)):
            self.span(y, round(x0 * S), round(x1 * S) - 1, col, alpha)

    def vgrad(self, x0, y0, x1, y1, top, bot):
        n = max(1, round((y1 - y0) * S))
        for i in range(n):
            y = round(y0 * S) + i
            self.span(y, round(x0 * S), round(x1 * S) - 1,
                      mix(top, bot, i / n))

    def ellipse(self, cx, cy, rx, ry, col, alpha=255):
        cx, cy, rx, ry = cx * S, cy * S, rx * S, ry * S
        for y in range(int(cy - ry), int(cy + ry) + 1):
            t = (y - cy) / ry
            if abs(t) >= 1:
                continue
            dx = rx * math.sqrt(1 - t * t)
            self.span(y, round(cx - dx), round(cx + dx), col, alpha)

    def rrect(self, x0, y0, x1, y1, r, col, alpha=255):
        x0, y0, x1, y1, r = x0 * S, y0 * S, x1 * S, y1 * S, r * S
        for y in range(int(y0), int(y1)):
            inset = 0.0
            if y < y0 + r:
                d = y0 + r - y
                inset = r - math.sqrt(max(0.0, r * r - d * d))
            elif y > y1 - r:
                d = y - (y1 - r)
                inset = r - math.sqrt(max(0.0, r * r - d * d))
            self.span(y, round(x0 + inset), round(x1 - inset) - 1, col, alpha)

    def poly(self, pts, col, alpha=255):
        pts = [(x * S, y * S) for x, y in pts]
        ys = [p[1] for p in pts]
        for y in range(int(min(ys)), int(max(ys)) + 1):
            xs = []
            for i in range(len(pts)):
                x_a, y_a = pts[i]
                x_b, y_b = pts[(i + 1) % len(pts)]
                if y_a == y_b:
                    continue
                if min(y_a, y_b) <= y < max(y_a, y_b):
                    xs.append(x_a + (y - y_a) * (x_b - x_a) / (y_b - y_a))
            xs.sort()
            for i in range(0, len(xs) - 1, 2):
                self.span(y, round(xs[i]), round(xs[i + 1]), col, alpha)

    def blob(self, pts, col, alpha=255, rounds=3):
        """Closed smooth shape through pts (Chaikin corner cutting)."""
        for _ in range(rounds):
            out = []
            for i in range(len(pts)):
                ax, ay = pts[i]
                bx, by = pts[(i + 1) % len(pts)]
                out.append((ax * 0.75 + bx * 0.25, ay * 0.75 + by * 0.25))
                out.append((ax * 0.25 + bx * 0.75, ay * 0.25 + by * 0.75))
            pts = out
        self.poly(pts, col, alpha)

    def capsule(self, x0, y0, x1, y1, w, col, alpha=255):
        dx, dy = x1 - x0, y1 - y0
        ln = math.hypot(dx, dy) or 1.0
        px, py = -dy / ln * w / 2, dx / ln * w / 2
        self.poly([(x0 + px, y0 + py), (x1 + px, y1 + py),
                    (x1 - px, y1 - py), (x0 - px, y0 - py)], col, alpha)
        self.ellipse(x0, y0, w / 2, w / 2, col, alpha)
        self.ellipse(x1, y1, w / 2, w / 2, col, alpha)

    def arc(self, cx, cy, r, a0, a1, w, col, alpha=255, ry=None):
        ry = r if ry is None else ry
        steps = max(8, int(abs(a1 - a0) * r / 3))
        for i in range(steps + 1):
            a = a0 + (a1 - a0) * i / steps
            self.ellipse(cx + r * math.cos(a), cy + ry * math.sin(a),
                         w / 2, w / 2, col, alpha)

    def curve(self, pts, w, col, alpha=255):
        """Smooth thick polyline through pts."""
        for i in range(len(pts) - 1):
            self.capsule(pts[i][0], pts[i][1], pts[i + 1][0],
                         pts[i + 1][1], w, col, alpha)


def star(cv, cx, cy, r, col, alpha=255):
    cv.poly([(cx, cy - r), (cx + r * 0.22, cy - r * 0.22),
             (cx + r, cy), (cx + r * 0.22, cy + r * 0.22),
             (cx, cy + r), (cx - r * 0.22, cy + r * 0.22),
             (cx - r, cy), (cx - r * 0.22, cy - r * 0.22)], col, alpha)


def flour_cloud(cv, cx, cy, scale, rng, alpha=150):
    white = hx("#ffffff")
    for _ in range(9):
        ox = rng.uniform(-46, 46) * scale
        oy = rng.uniform(-20, 20) * scale
        r = rng.uniform(14, 34) * scale
        cv.ellipse(cx + ox, cy + oy, r, r * 0.72, white, alpha)


def draw():
    cv = Canvas()
    rng = random.Random(20261214)

    # ---------- kitchen backdrop ----------
    cv.vgrad(0, 0, 1024, 800, hx("#f9e2b8"), hx("#eeb87f"))
    for i in range(14, 0, -1):                             # soft warm glow
        cv.ellipse(512, 340, 46 * i, 36 * i, hx("#fff3d0"), 7)

    # arched window, left
    cv.rrect(70, 110, 288, 440, 104, hx("#a96a3e"))
    cv.rrect(90, 130, 268, 420, 86, hx("#ffe6ac"))
    cv.ellipse(146, 200, 48, 48, hx("#fff6cf"))
    cv.ellipse(146, 200, 33, 33, hx("#ffd873"))
    cv.blob([(96, 398), (148, 336), (212, 378), (264, 332), (268, 420),
             (92, 420)], hx("#f2b879"), 160)
    cv.rect(172, 130, 186, 420, hx("#a96a3e"))
    cv.rect(90, 268, 268, 282, hx("#a96a3e"))
    cv.rrect(58, 424, 300, 448, 12, hx("#b9784a"))

    # shelf with jars, right
    cv.rrect(756, 520, 966, 540, 8, hx("#a96a3e"))
    cv.rrect(776, 452, 820, 520, 12, hx("#7fae9d"))
    cv.rrect(776, 440, 820, 458, 8, hx("#5d8a7a"))
    cv.rrect(830, 466, 868, 520, 12, hx("#d98a5f"))
    cv.rrect(830, 456, 868, 472, 8, hx("#b96a42"))
    cv.rrect(888, 476, 932, 520, 10, hx("#c96f4a"))        # plant pot
    for ang in (-0.9, -0.45, 0.0, 0.45, 0.9):
        cv.capsule(910, 478, 910 + 38 * math.sin(ang),
                   478 - 46 * math.cos(ang), 12, hx("#6d9c6a"))
    # hanging string lights
    wire = [(40 + i * 59, 26 + 40 * math.sin(i / 16 * math.pi))
            for i in range(17)]
    cv.curve(wire, 3, hx("#a96a3e"), 160)
    for i in range(1, 16, 2):
        x, y = wire[i]
        cv.ellipse(x, y + 13, 14, 14, hx("#ffd873"), 60)
        cv.ellipse(x, y + 13, 6.5, 6.5, hx("#ffca4f"))

    # counter
    cv.vgrad(0, 792, 1024, 1024, hx("#c98a54"), hx("#9c6538"))
    cv.rect(0, 792, 1024, 810, hx("#e0a566"))
    for x in (128, 300, 472, 644, 816, 960):
        cv.rect(x, 812, x + 5, 1024, hx("#8a5527"), 120)
    for x0 in (150, 420, 690):
        cv.rrect(x0, 852, x0 + 240, 966, 14, hx("#8a5527"), 70)
        cv.rrect(x0 + 8, 860, x0 + 232, 958, 12, hx("#b57a45"), 90)
        cv.ellipse(x0 + 120, 909, 13, 13, hx("#e8b07c"))

    # soft shadow under robot
    for rx, ry, a in ((300, 44, 46), (250, 36, 60), (195, 28, 74)):
        cv.ellipse(512, 856, rx, ry, hx("#6e3f1c"), a)

    # tipped flour sack, left on counter (the lost battle)
    cv.blob([(118, 842), (116, 740), (138, 676), (196, 660), (246, 690),
             (258, 842)], hx("#e8d3ac"))
    cv.blob([(118, 842), (116, 740), (138, 676), (170, 664), (176, 842)],
            hx("#d9bd8a"), 130)
    cv.blob([(140, 682), (168, 642), (196, 668), (222, 640), (244, 684),
             (210, 706), (168, 706)], hx("#f4e4c0"))
    cv.ellipse(192, 682, 34, 15, hx("#ffffff"), 240)
    cv.ellipse(188, 778, 40, 40, hx("#c96f4a"))
    cv.ellipse(188, 778, 29, 29, hx("#e8d3ac"))
    cv.capsule(188, 798, 188, 760, 5, hx("#c96f4a"))
    for dy in (0, 12, 24):
        cv.capsule(188, 766 + dy, 174, 754 + dy, 5, hx("#c96f4a"))
        cv.capsule(188, 766 + dy, 202, 754 + dy, 5, hx("#c96f4a"))
    cv.blob([(252, 848), (306, 830), (366, 838), (424, 846), (418, 862),
             (352, 872), (286, 868), (248, 860)], hx("#ffffff"), 205)
    cv.blob([(300, 856), (356, 846), (398, 856), (360, 866), (312, 866)],
            hx("#ffffff"), 190)                            # spill
    flour_cloud(cv, 292, 700, 0.65, rng, 85)

    # small bowl, right
    cv.blob([(812, 812), (900, 812), (884, 858), (828, 858)], hx("#7fae9d"))
    cv.ellipse(856, 812, 46, 12, hx("#5d8a7a"))
    cv.ellipse(856, 808, 36, 9, hx("#ffffff"), 230)

    # ---------- robot legs & feet (proud tiptoe) ----------
    teal, teal_d = hx("#4f9186"), hx("#3a7368")
    copper, cream = hx("#c97e4a"), hx("#fdf0d8")
    cv.capsule(462, 748, 452, 826, 34, teal_d)
    cv.capsule(562, 748, 588, 812, 34, teal_d)
    cv.ellipse(444, 840, 52, 22, copper)                   # flat foot
    cv.ellipse(444, 830, 52, 16, hx("#e0a566"))
    cv.blob([(556, 796), (626, 818), (644, 854), (594, 862), (558, 836)],
            copper)                                        # tiptoe foot
    cv.ellipse(616, 852, 27, 13, hx("#e0a566"))

    # ---------- arms raised to the board ----------
    for sx, ex, ey, hx_, hy in ((418, 310, 512, 282, 326),
                                (606, 714, 512, 750, 350)):
        cv.capsule(sx, 632, ex, ey, 40, teal)
        cv.capsule(ex, ey, hx_, hy, 34, teal)
        cv.ellipse(ex, ey, 27, 27, copper)                 # elbow joint
        cv.ellipse(ex, ey, 13, 13, hx("#e8b07c"))

    # ---------- body + flour-dusted apron ----------
    cv.rrect(398, 582, 626, 778, 78, teal)
    cv.rrect(398, 582, 626, 778, 78, teal_d, 0)
    cv.ellipse(462, 640, 60, 92, hx("#6aab9e"), 110)       # sheen
    cv.capsule(462, 592, 512, 636, 16, hx("#fff4df"))      # apron neck strap
    cv.capsule(562, 592, 512, 636, 16, hx("#fff4df"))
    cv.blob([(434, 618), (590, 618), (612, 700), (602, 778), (422, 778),
             (412, 700)], hx("#e0c491"))
    cv.blob([(438, 622), (586, 622), (606, 700), (598, 772), (426, 772),
             (418, 700)], hx("#fff4df"))
    cv.capsule(424, 688, 600, 688, 13, hx("#c96f4a"))      # waist strap
    cv.blob([(438, 622), (586, 622), (592, 668), (432, 668)],
            hx("#f3e2c2"), 160)
    cv.rrect(466, 700, 558, 758, 14, hx("#f3e2c2"))        # pocket
    cv.rrect(466, 700, 558, 716, 8, hx("#e6cf9f"))
    # flour splotches + handprints on apron
    for cx, cy, r in ((470, 656, 20), (550, 646, 16), (458, 730, 14),
                      (574, 728, 15)):
        cv.ellipse(cx, cy, r, r * 0.75, hx("#ffffff"), 150)
    for cx, cy in ((478, 736),):
        cv.ellipse(cx, cy, 11, 13, hx("#ffffff"), 200)
        for dx in (-12, -4, 4, 12):
            cv.ellipse(cx + dx, cy - 16, 4.5, 8, hx("#ffffff"), 200)
    cv.ellipse(512, 606, 17, 17, copper)                   # chest button
    cv.ellipse(512, 606, 8, 8, hx("#ffd873"))

    # ---------- head ----------
    cv.ellipse(512, 460, 189, 158, hx("#e2bd8f"))          # shade rim
    cv.ellipse(512, 455, 186, 156, cream)
    cv.ellipse(318, 462, 34, 46, copper)                   # ears
    cv.ellipse(706, 462, 34, 46, copper)
    cv.ellipse(318, 462, 17, 26, hx("#e8b07c"))
    cv.ellipse(706, 462, 17, 26, hx("#e8b07c"))
    # flour dollop on top of head, like a tiny chef hat gone wrong
    cv.blob([(448, 322), (470, 288), (512, 276), (556, 290), (578, 322),
             (540, 338), (484, 338)], hx("#ffffff"), 245)
    cv.ellipse(512, 292, 26, 18, hx("#ffffff"), 245)
    # face visor
    cv.rrect(384, 368, 640, 548, 84, hx("#3a3230"))
    cv.rrect(384, 368, 640, 548, 84, hx("#000000"), 0)
    cv.ellipse(452, 408, 92, 40, hx("#5a4c46"), 90)        # visor sheen
    # flour dust on face
    cv.blob([(598, 374), (636, 390), (630, 428), (600, 424), (588, 398)],
            hx("#ffffff"), 150)
    cv.ellipse(408, 520, 30, 20, hx("#ffffff"), 170)
    cv.ellipse(430, 396, 18, 12, hx("#ffffff"), 150)

    amber = hx("#ffd166")
    # left eye: round + hopeful (glow halo, then core)
    cv.ellipse(452, 452, 40, 48, amber, 70)
    cv.ellipse(452, 452, 26, 36, amber)
    cv.ellipse(462, 436, 9, 13, hx("#ffffff"))
    # right eye: proud happy squint (crescent arc)
    cv.arc(572, 462, 34, math.pi * 1.08, math.pi * 1.92, 22, amber, 70)
    cv.arc(572, 462, 34, math.pi * 1.08, math.pi * 1.92, 14, amber)
    # raised hopeful brow over round eye
    cv.arc(452, 420, 34, math.pi * 1.15, math.pi * 1.75, 9, amber, 200)
    # proud little smirk
    cv.arc(514, 492, 36, math.pi * 0.12, math.pi * 0.78, 11, amber)
    cv.ellipse(550, 506, 7, 7, amber)
    # blush
    cv.ellipse(416, 508, 30, 16, hx("#f49a8a"), 150)
    cv.ellipse(608, 508, 30, 16, hx("#f49a8a"), 150)
    # flour specks on cheeks/head
    for _ in range(46):
        a = rng.uniform(0, math.tau)
        rr = rng.uniform(0.55, 1.0)
        x = 512 + 182 * rr * math.cos(a)
        y = 455 + 152 * rr * math.sin(a)
        if 384 < x < 640 and 368 < y < 548:
            continue
        r = rng.uniform(2.5, 6)
        cv.ellipse(x, y, r, r, hx("#ffffff"), 190)

    cv.ellipse(512, 330, 210, 26, hx("#b98a5a"), 42)       # board shadow
    # ---------- board (slight tilt, sagging side lower) ----------
    cv.poly([(228, 286), (796, 306), (796, 338), (228, 318)], hx("#a96a3e"))
    cv.poly([(228, 286), (796, 306), (796, 320), (228, 300)], hx("#c98a54"))
    for i, yy in enumerate((296, 308)):
        cv.capsule(258, yy, 760, yy + 18, 4, hx("#8a5527"), 110)
    # hands gripping board underside/front
    for hx_, hy in ((282, 322), (750, 348)):
        cv.ellipse(hx_, hy, 34, 27, hx("#e2bd8f"))
        cv.ellipse(hx_, hy - 3, 32, 25, cream)
        for dx in (-22, -8, 8, 22):
            cv.capsule(hx_ + dx, hy + 4, hx_ + dx, hy - 24, 12, cream)
        cv.ellipse(hx_, hy + 8, 24, 13, hx("#ffffff"), 150)

    # ---------- the lopsided sourdough ----------
    loaf = [(286, 292), (290, 198), (352, 128), (462, 102), (584, 116),
            (684, 162), (746, 232), (756, 306), (722, 356), (680, 336),
            (652, 298), (520, 302), (400, 296), (324, 300)]
    cv.blob(loaf, hx("#b96a2e"))
    top = [(300, 268), (308, 196), (368, 140), (472, 116), (588, 124),
           (676, 164), (728, 222), (724, 268), (620, 252), (470, 250),
           (360, 258)]
    cv.blob(top, hx("#d98f3f"))
    cv.blob([(330, 210), (392, 152), (486, 130), (586, 140), (650, 176),
             (560, 196), (420, 200)], hx("#eda854"), 170)
    # sagging droop lip over the board edge
    cv.blob([(656, 254), (736, 262), (756, 308), (730, 352), (688, 342),
             (656, 300)], hx("#c47b35"))
    cv.ellipse(706, 332, 34, 16, hx("#a95e26"), 150)
    # scoring slashes
    for x0, y0, x1, y1 in ((372, 204, 458, 156), (474, 190, 562, 144),
                           (574, 202, 656, 162)):
        dx, dy = x1 - x0, y1 - y0
        ln = math.hypot(dx, dy)
        px, py = -dy / ln, dx / ln
        for wid, col, dy_off in ((13, hx("#a95e26"), 5), (11, hx("#f9e3b8"), 0)):
            pts = []
            for i in range(13):
                t = i / 12
                wdt = wid * math.sin(math.pi * t) ** 0.7
                pts.append((x0 + dx * t + px * wdt,
                            y0 + dy * t + py * wdt + dy_off))
            for i in range(12, -1, -1):
                t = i / 12
                wdt = wid * math.sin(math.pi * t) ** 0.7
                pts.append((x0 + dx * t - px * wdt,
                            y0 + dy * t - py * wdt + dy_off))
            cv.poly(pts, col)
    # flour dusting on crust
    for cx, cy, r in ((392, 172, 34), (518, 144, 40), (634, 186, 27),
                      (332, 234, 22)):
        cv.ellipse(cx, cy, r, r * 0.5, hx("#ffffff"), 78)
    for _ in range(60):
        x = rng.uniform(310, 730)
        y = rng.uniform(125, 275)
        r = rng.uniform(2, 5)
        cv.ellipse(x, y, r, r, hx("#ffffff"), 150)

    # flour clouds + falling dust + pride sparkles
    flour_cloud(cv, 232, 292, 0.7, rng, 95)
    flour_cloud(cv, 792, 322, 0.75, rng, 100)
    flour_cloud(cv, 512, 92, 0.55, rng, 65)
    for _ in range(90):
        x = rng.uniform(180, 850)
        y = rng.uniform(90, 700)
        r = rng.uniform(1.8, 4.5)
        cv.ellipse(x, y, r, r, hx("#ffffff"), rng.randint(70, 170))
    star(cv, 238, 168, 26, hx("#ffca4f"))
    star(cv, 806, 196, 20, hx("#ffca4f"))
    star(cv, 762, 108, 15, hx("#fff3d0"))
    star(cv, 196, 420, 16, hx("#fff3d0"), 220)

    return cv


def downscale(cv):
    out = []
    for y in range(H):
        top, bot = cv.rows[2 * y], cv.rows[2 * y + 1]
        row = bytearray(W * 3)
        for x in range(W):
            i, j = x * 6, x * 3
            row[j] = (top[i] + top[i + 3] + bot[i] + bot[i + 3]) >> 2
            row[j + 1] = (top[i + 1] + top[i + 4] + bot[i + 1] +
                          bot[i + 4]) >> 2
            row[j + 2] = (top[i + 2] + top[i + 5] + bot[i + 2] +
                          bot[i + 5]) >> 2
        out.append(bytes(row))
    return out


def write_png(path, rows):
    raw = b"".join(b"\x00" + r for r in rows)

    def chunk(tag, data):
        c = struct.pack(">I", len(data)) + tag + data
        return c + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)

    png = (b"\x89PNG\r\n\x1a\n"
           + chunk(b"IHDR", struct.pack(">IIBBBBB", W, H, 8, 2, 0, 0, 0))
           + chunk(b"IDAT", zlib.compress(raw, 9))
           + chunk(b"IEND", b""))
    with open(path, "wb") as f:
        f.write(png)


def main():
    rows = downscale(draw())
    try:
        os.makedirs("/output", exist_ok=True)
        write_png("/output/entry.png", rows)
    except OSError:
        write_png("entry.png", rows)


if __name__ == "__main__":
    main()
