#!/usr/bin/env python3
"""A guilty dog caught beside a ruined Christmas dinner.

Pure-stdlib procedural illustration: a small scanline rasteriser with
anti-aliased span edges draws the scene and encodes a 1024x1024 PNG.
Writes only to $MAKEFUN_OUTPUT_DIR/entry.png (fallback /output/entry.png).
"""
import math
import os
import struct
import zlib

W = H = 1024
buf = bytearray(W * H * 3)


def h(s):
    return (int(s[0:2], 16), int(s[2:4], 16), int(s[4:6], 16))


# palette
WALL1, WALL2 = h("14332b"), h("2f5d4b")
GLOW = h("3d7057")
FLOOR1, FLOOR2 = h("7c4c2a"), h("4c2b16")
WOOD_D = h("3a2110")
RUG, RUG2, RUG3 = h("8e2432"), h("a92d3d"), h("7e1f2c")
CREAM = h("f6e3bd")
CLOTH, CLOTH_S = h("f3e6cf"), h("ddc9a8")
TAN, TAN_S, TAN_L = h("e0aa66"), h("c68b47"), h("edbe82")
BROWN, BROWN_D = h("8a5427"), h("5f3a1a")
DARK = h("33231d")
WHITE = h("ffffff")
RED, RED_D = h("c1272d"), h("8e1b22")
GOLD, GOLD_L = h("e8a91c"), h("ffd35c")
GREEN, GREEN_D, GREEN_L = h("1e5c38"), h("14402a"), h("2e7d4a")
TURKEY, TURKEY_S, MEAT = h("a85a28"), h("7e3f16"), h("e8c39a")
GRAVY = h("6b3418")
SILVER, SILVER_L = h("b9c4c7"), h("e8eeee")
PINK = h("ef8fa3")
BLUE = h("9fd4e8")


def blend_px(x, y, col, cov):
    if cov <= 0.0 or x < 0 or x >= W or y < 0 or y >= H:
        return
    i = (y * W + x) * 3
    if cov >= 0.999:
        buf[i], buf[i + 1], buf[i + 2] = col
    else:
        keep = 1.0 - cov
        buf[i] = int(buf[i] * keep + col[0] * cov)
        buf[i + 1] = int(buf[i + 1] * keep + col[1] * cov)
        buf[i + 2] = int(buf[i + 2] * keep + col[2] * cov)


def span(y, x0, x1, col):
    if y < 0 or y >= H:
        return
    if x1 < x0:
        x0, x1 = x1, x0
    x0 = max(0.0, x0)
    x1 = min(float(W), x1)
    if x1 <= x0:
        return
    a = int(math.floor(x0))
    b = int(math.floor(x1))
    if a == b:
        blend_px(a, y, col, x1 - x0)
        return
    blend_px(a, y, col, a + 1 - x0)
    if b - 1 >= a + 1:
        i = (y * W + a + 1) * 3
        n = b - 1 - (a + 1) + 1
        buf[i:i + n * 3] = bytes(col) * n
    if b < W:
        blend_px(b, y, col, x1 - b)


def rect(x, y, w, hh, col):
    for yy in range(int(y), int(y + hh)):
        span(yy, x, x + w, col)


def vgrad(x, y, w, hh, c1, c2):
    for k in range(int(hh)):
        t = k / max(1, hh - 1)
        col = tuple(int(c1[i] + (c2[i] - c1[i]) * t) for i in range(3))
        span(int(y) + k, x, x + w, col)


def poly(pts, col):
    ys = [p[1] for p in pts]
    y0 = max(0, int(math.floor(min(ys))))
    y1 = min(H - 1, int(math.ceil(max(ys))))
    n = len(pts)
    for y in range(y0, y1 + 1):
        yc = y + 0.5
        xs = []
        for i in range(n):
            x1, yy1 = pts[i]
            x2, yy2 = pts[(i + 1) % n]
            if (yy1 <= yc < yy2) or (yy2 <= yc < yy1):
                xs.append(x1 + (yc - yy1) * (x2 - x1) / (yy2 - yy1))
        xs.sort()
        for i in range(0, len(xs) - 1, 2):
            span(y, xs[i], xs[i + 1], col)


def ellipse(cx, cy, rx, ry, col, rot=0.0):
    if rot:
        a = math.radians(rot)
        ca, sa = math.cos(a), math.sin(a)
        pts = []
        for i in range(72):
            t = 2 * math.pi * i / 72
            ex, ey = rx * math.cos(t), ry * math.sin(t)
            pts.append((cx + ex * ca - ey * sa, cy + ex * sa + ey * ca))
        poly(pts, col)
        return
    y0 = max(0, int(math.floor(cy - ry)))
    y1 = min(H - 1, int(math.ceil(cy + ry)))
    for y in range(y0, y1 + 1):
        dy = (y + 0.5 - cy) / ry
        if abs(dy) >= 1:
            continue
        dx = rx * math.sqrt(1 - dy * dy)
        span(y, cx - dx, cx + dx, col)


def circle(cx, cy, r, col):
    ellipse(cx, cy, r, r, col)


def blob(cx, cy, rx, ry, col, wob=(1.0, 0.82, 1.08, 0.9, 1.05, 0.85, 1.1, 0.92)):
    pts = []
    steps = 64
    for i in range(steps):
        t = 2 * math.pi * i / steps
        k = wob[i * len(wob) // steps % len(wob)]
        # smooth-ish radius by interpolating wobble neighbours
        f = i * len(wob) / steps
        i0 = int(f) % len(wob)
        i1 = (i0 + 1) % len(wob)
        fr = f - int(f)
        k = wob[i0] * (1 - fr) + wob[i1] * fr
        pts.append((cx + rx * k * math.cos(t), cy + ry * k * math.sin(t)))
    poly(pts, col)


def line(x1, y1, x2, y2, w, col):
    dx, dy = x2 - x1, y2 - y1
    ln = math.hypot(dx, dy) or 1.0
    px, py = -dy / ln * w / 2, dx / ln * w / 2
    poly([(x1 + px, y1 + py), (x2 + px, y2 + py),
          (x2 - px, y2 - py), (x1 - px, y1 - py)], col)
    circle(x1, y1, w / 2, col)
    circle(x2, y2, w / 2, col)


def polyline(pts, w, col):
    for i in range(len(pts) - 1):
        line(pts[i][0], pts[i][1], pts[i + 1][0], pts[i + 1][1], w, col)


def curve(p0, p1, p2, w, col, n=26):
    pts = []
    for i in range(n + 1):
        t = i / n
        mt = 1 - t
        pts.append((mt * mt * p0[0] + 2 * mt * t * p1[0] + t * t * p2[0],
                    mt * mt * p0[1] + 2 * mt * t * p1[1] + t * t * p2[1]))
    polyline(pts, w, col)
    return pts


def arc(cx, cy, rx, ry, a0, a1, w, col, n=36):
    pts = []
    for i in range(n + 1):
        t = math.radians(a0 + (a1 - a0) * i / n)
        pts.append((cx + rx * math.cos(t), cy + ry * math.sin(t)))
    polyline(pts, w, col)


def star(cx, cy, r, col, rot=-90):
    pts = []
    for i in range(10):
        rr = r if i % 2 == 0 else r * 0.45
        t = math.radians(rot + i * 36)
        pts.append((cx + rr * math.cos(t), cy + rr * math.sin(t)))
    poly(pts, col)


def sprout(cx, cy, r):
    circle(cx, cy, r, GREEN)
    arc(cx, cy, r * 0.62, r * 0.62, 200, 340, max(3, r * 0.22), GREEN_L, 14)
    circle(cx - r * 0.3, cy - r * 0.35, r * 0.2, GREEN_L)


def pawprint(cx, cy, s, col):
    ellipse(cx, cy, 16 * s, 12 * s, col, rot=-18)
    for dx, dy in ((-17, -13), (0, -18), (17, -13)):
        ellipse(cx + dx * s, cy + dy * s, 6.5 * s, 8.5 * s, col, rot=-18)


# ---- tiny stroke font (only the letters the caption needs) ----
FONT = {
    "W": [[(0, 0), (0.17, 1), (0.35, 0.38), (0.53, 1), (0.7, 0)]],
    "H": [[(0, 0), (0, 1)], [(0.7, 0), (0.7, 1)], [(0, 0.5), (0.7, 0.5)]],
    "A": [[(0, 1), (0.35, 0), (0.7, 1)], [(0.16, 0.62), (0.54, 0.62)]],
    "T": [[(0, 0), (0.7, 0)], [(0.35, 0), (0.35, 1)]],
    "U": [[(0, 0), (0, 0.68), (0.12, 0.92), (0.35, 1), (0.58, 0.92),
           (0.7, 0.68), (0.7, 0)]],
    "R": [[(0, 1), (0, 0), (0.44, 0), (0.64, 0.14), (0.64, 0.34),
           (0.44, 0.48), (0, 0.48)], [(0.36, 0.48), (0.7, 1)]],
    "K": [[(0, 0), (0, 1)], [(0.68, 0), (0.04, 0.54)],
          [(0.2, 0.4), (0.7, 1)]],
    "E": [[(0.66, 0), (0, 0), (0, 1), (0.66, 1)], [(0, 0.5), (0.52, 0.5)]],
    "Y": [[(0, 0), (0.35, 0.46), (0.7, 0)], [(0.35, 0.46), (0.35, 1)]],
    "?": [[(0.1, 0.2), (0.24, 0.04), (0.5, 0.04), (0.64, 0.22),
           (0.52, 0.42), (0.35, 0.54), (0.35, 0.72)]],
}


def draw_text(s, x, y, size, col, w=7):
    cx = x
    for ch in s:
        if ch == " ":
            cx += size * 0.55
            continue
        for stroke in FONT[ch]:
            pts = [(cx + px * size, y + py * size) for px, py in stroke]
            polyline(pts, w, col)
        if ch == "?":
            circle(cx + 0.35 * size, y + 0.96 * size, w * 0.62, col)
        cx += size * 0.88
    return cx - x


def draw():
    # ---------- room ----------
    vgrad(0, 0, W, 752, WALL2, WALL1)
    for rx, ry, col in ((540, 390, h("35654f")), (460, 330, h("3a6d55")),
                        (375, 268, GLOW)):
        ellipse(512, 392, rx, ry, col)
    rect(0, 724, W, 24, h("cbb691"))
    vgrad(0, 748, W, 276, FLOOR1, FLOOR2)
    for yy in (800, 858, 926):
        rect(0, yy, W, 4, WOOD_D)
    for xx, yy in ((180, 748), (520, 748), (860, 748), (330, 804),
                   (700, 804), (120, 862), (470, 862), (820, 862),
                   (260, 930), (640, 930)):
        rect(xx, yy, 4, 52, WOOD_D)
    # rug
    ellipse(500, 930, 478, 104, RUG3)
    ellipse(500, 928, 448, 94, RUG)
    ellipse(500, 926, 398, 78, RUG2)
    ellipse(500, 926, 352, 64, RUG)
    for i in range(14):
        t = 2 * math.pi * i / 14
        cx, cy = 500 + 422 * math.cos(t), 927 + 85 * math.sin(t)
        poly([(cx, cy - 8), (cx + 8, cy), (cx, cy + 8), (cx - 8, cy)], CREAM)

    # garland with lights across the top
    for p0, p1, p2 in (((-30, 18), (256, 128), (512, 18)),
                       ((512, 18), (768, 128), (1054, 18))):
        curve(p0, p1, p2, 17, GREEN_D)
        curve((p0[0], p0[1] - 5), (p1[0], p1[1] - 5), (p2[0], p2[1] - 5),
              8, GREEN)
    bulb_cols = [RED, GOLD_L, h("37b6a2"), PINK, h("6fb7ff")]
    for i in range(17):
        x = 28 + i * 61
        # sag of the two swags
        seg = (x % 512) / 512.0
        y = 26 + 86 * 4 * seg * (1 - seg)
        col = bulb_cols[i % len(bulb_cols)]
        circle(x, y + 14, 19, h("4a6b52"))
        circle(x, y + 14, 11, col)
        circle(x - 3, y + 10, 3.5, WHITE)

    # ---------- Christmas tree (left, behind table) ----------
    rect(148, 660, 36, 78, BROWN_D)
    poly([(112, 724), (220, 724), (202, 792), (130, 792)], RED_D)
    poly([(112, 724), (220, 724), (214, 748), (118, 748)], GOLD)
    tiers = [(166, 148, 392, 205), (166, 252, 522, 258), (166, 368, 684, 322)]
    for cx, top, base, half in tiers:
        poly([(cx, top), (cx + half, base), (cx - half, base)], GREEN_D)
        poly([(cx, top), (cx + half * 0.55, base), (cx - half, base)], GREEN)
        # scalloped branch edge
        n = 7
        for i in range(n):
            bx = cx - half + (i + 0.5) * 2 * half / n
            ellipse(bx, base - 6, half / n * 1.05, 26, GREEN_D if i % 2 else GREEN)
    # tinsel + ornaments
    for yy, half in ((330, 150), (452, 205)):
        curve((166 - half, yy - 38), (166, yy + 26), (166 + half, yy - 38),
              6, GOLD)
    orns = [(166, 250, RED), (112, 330, GOLD_L), (226, 322, h("37b6a2")),
            (90, 452, GOLD_L), (166, 428, RED), (248, 452, PINK),
            (62, 578, h("6fb7ff")), (140, 556, GOLD_L), (232, 578, RED),
            (300, 540, GOLD_L), (104, 642, RED), (262, 646, h("37b6a2"))]
    for cx, cy, col in orns:
        circle(cx, cy, 14, col)
        circle(cx - 4, cy - 5, 4, WHITE)
    star(172, 122, 46, h("b97c10"), rot=-78)
    star(166, 116, 46, GOLD_L, rot=-78)
    circle(166, 116, 9, RED)
    # fallen baubles
    for cx, cy, col in ((66, 826, RED), (216, 842, GOLD_L)):
        ellipse(cx, cy + 12, 26, 7, h("3d2113"))
        circle(cx, cy, 19, col)
        circle(cx - 6, cy - 7, 5, WHITE)
        polyline([(cx - 12, cy - 8), (cx - 2, cy + 2), (cx - 10, cy + 12)],
                 3, DARK)

    # ---------- table ----------
    ellipse(400, 922, 270, 30, h("6e2a30"))
    rect(176, 792, 28, 122, WOOD_D)
    rect(618, 768, 28, 122, WOOD_D)
    # front drape (pulled askew, wavy hem)
    poly([(140, 668), (700, 636), (688, 786), (612, 762), (528, 796),
          (442, 766), (352, 800), (262, 770), (176, 802), (152, 790)],
         CLOTH_S)
    poly([(140, 668), (700, 636), (694, 706), (146, 736)], CLOTH)
    curve((168, 788), (420, 742), (676, 772), 7, RED)
    # cloth folds, gingham checks and evidence smeared down the drape
    for fx in (238, 348, 458, 562):
        poly([(fx, 664), (fx + 34, 660), (fx + 22, 782), (fx - 8, 786)],
             h("e7d3ae"))
    for fy in (706, 744):
        curve((156, fy), (420, fy - 26), (688, fy - 8), 5, h("e3b7a8"))
    blob(300, 714, 58, 16, GRAVY)
    curve((306, 726), (300, 758), (308, 786), 12, GRAVY)
    circle(308, 792, 8, GRAVY)
    for cx, cy, r in ((238, 734, 6), (366, 730, 5), (282, 752, 5)):
        circle(cx, cy, r, GRAVY)
    blob(520, 700, 30, 13, RED_D)
    for cx, cy, r in ((472, 724, 6), (560, 730, 5), (382, 748, 6)):
        circle(cx, cy, r, RED)
    pawprint(428, 742, 1.15, GRAVY)
    # tabletop
    poly([(92, 588), (652, 558), (702, 640), (140, 672)], CLOTH)
    poly([(92, 588), (652, 558), (676, 596), (116, 628)], h("faf0da"))
    # cloth corner yanked toward the dog
    poly([(652, 558), (702, 640), (646, 768), (598, 640)], CLOTH_S)
    poly([(652, 558), (702, 640), (664, 700), (622, 606)], CLOTH)

    # ---------- ruined dinner on the table ----------
    # upright candle, back left (warm light)
    ellipse(108, 540, 30, 10, GOLD)
    rect(97, 468, 22, 70, h("f7ead2"))
    rect(97, 468, 8, 70, h("e2cfa9"))
    ellipse(108, 444, 24, 32, h("8a8548"))
    poly([(108, 412), (119, 442), (112, 464), (104, 464), (97, 442)],
         h("ff9a2e"))
    poly([(108, 430), (114, 448), (108, 460), (102, 448)], GOLD_L)
    # tipped gravy boat + spill
    blob(178, 628, 86, 20, GRAVY)
    ellipse(168, 606, 52, 30, SILVER, rot=24)
    ellipse(162, 600, 38, 20, SILVER_L, rot=24)
    blob(150, 596, 30, 13, GRAVY)
    poly([(206, 582), (240, 596), (208, 612)], SILVER)
    curve((128, 636), (118, 690), (126, 736), 13, GRAVY)
    circle(126, 742, 10, GRAVY)
    # platter + turkey with a bite taken out
    ellipse(372, 606, 192, 50, SILVER)
    ellipse(372, 600, 168, 41, SILVER_L)
    blob(372, 604, 150, 30, GRAVY)
    ellipse(348, 540, 152, 90, TURKEY, rot=-7)
    ellipse(322, 512, 108, 58, h("c17334"), rot=-12)
    ellipse(306, 548, 56, 30, h("96501f"), rot=18)      # wing
    arc(300, 556, 44, 22, 150, 330, 6, h("5f2f0e"))
    arc(306, 548, 30, 14, 150, 330, 5, h("5f2f0e"))
    for cx, cy in ((300, 486), (352, 472), (402, 486)):  # crispy speckles
        ellipse(cx, cy, 16, 8, h("8a4a1e"), rot=-14)
    # remaining drumstick on the bird
    line(238, 520, 182, 478, 17, CREAM)
    circle(176, 472, 15, CREAM)
    circle(192, 462, 13, CREAM)
    ellipse(262, 534, 46, 34, TURKEY_S, rot=38)
    ellipse(252, 524, 28, 19, TURKEY, rot=38)
    # the bite: pale meat scallops inside the silhouette, stuffing spilling
    for cx, cy, r in ((452, 498, 34), (472, 540, 38), (452, 580, 30)):
        circle(cx, cy, r, MEAT)
        arc(cx, cy, r, r, -70, 95, 6, TURKEY_S, 20)
    for cx, cy, r in ((478, 516, 10), (486, 556, 9), (466, 592, 8)):
        circle(cx, cy, r, h("d9b06a"))
    # cranberry splat + sauce dots
    blob(258, 642, 44, 15, RED_D)
    for cx, cy, r in ((214, 630, 7), (306, 634, 6), (282, 656, 5)):
        circle(cx, cy, r, RED)
    # gravy puddle where the paw stands + drips off the edge
    blob(592, 620, 92, 25, GRAVY)
    curve((612, 640), (604, 700), (610, 752), 15, GRAVY)
    circle(610, 758, 11, GRAVY)
    curve((656, 632), (660, 684), (652, 722), 12, GRAVY)
    circle(652, 728, 9, GRAVY)
    # fallen candle + smoke curl
    ellipse(528, 646, 40, 11, h("e8dcc0"))
    poly([(492, 632), (566, 618), (570, 636), (496, 650)], h("f7ead2"))
    ellipse(572, 627, 12, 10, GOLD)
    curve((578, 618), (556, 584), (584, 552), 6, h("b9c4c7"))
    curve((584, 552), (606, 528), (592, 502), 5, h("9fb0b3"))
    # pulled cracker, two halves + paper crown
    poly([(430, 648), (486, 622), (500, 644), (448, 668)], GOLD)
    poly([(486, 622), (500, 644), (470, 640)], RED)
    poly([(548, 660), (596, 640), (606, 660), (560, 680)], RED)
    poly([(596, 640), (606, 660), (578, 654)], GOLD)
    # a dinner plate sliding off the front edge, sprouts aboard
    ellipse(468, 664, 62, 17, SILVER, rot=9)
    ellipse(468, 660, 48, 12, SILVER_L, rot=9)
    sprout(446, 652, 12)
    sprout(486, 646, 11)
    # sprouts + carrots scattered
    for cx, cy, r in ((214, 596, 15), (522, 596, 14), (632, 586, 13),
                      (452, 660, 13), (150, 664, 12)):
        sprout(cx, cy, r)
    for cx, cy in ((330, 652),):
        poly([(cx - 34, cy), (cx + 30, cy - 9), (cx + 34, cy + 6),
              (cx - 28, cy + 10)], h("e87a1e"))
        polyline([(cx - 34, cy), (cx - 52, cy - 12)], 6, GREEN)
        polyline([(cx - 34, cy + 4), (cx - 54, cy + 8)], 6, GREEN_L)

    # ---------- mess on the floor ----------
    # broken plate shards
    for pts in ([(238, 872), (322, 852), (338, 892), (262, 906)],
                [(344, 884), (404, 866), (414, 898), (356, 910)],
                [(282, 918), (340, 906), (352, 932), (296, 940)]):
        poly(pts, SILVER_L)
        poly([pts[0], pts[1], pts[2]], h("ffffff"))
    polyline([(262, 884), (306, 874), (330, 892)], 4, SILVER)
    arc(292, 880, 52, 20, 160, 350, 6, h("7fa8c9"))
    arc(378, 888, 34, 14, 170, 340, 5, h("7fa8c9"))
    polyline([(300, 858), (292, 882), (312, 900)], 4, h("9fb0b3"))
    blob(452, 892, 58, 17, GRAVY)
    for cx, cy, r in ((196, 922, 15), (428, 842, 14), (512, 934, 13),
                      (96, 900, 14)):
        sprout(cx, cy, r)
    for cx, cy, r in ((388, 938, 7), (486, 862, 6), (160, 862, 6)):
        circle(cx, cy, r, RED)
    # turkey feathers still drifting in the air
    for cx, cy, rot in ((472, 436, -32), (428, 352, 24), (498, 282, -58)):
        ellipse(cx, cy, 34, 13, h("f3e6cf"), rot=rot)
        a = math.radians(rot)
        line(cx - 30 * math.cos(a), cy - 30 * math.sin(a),
             cx + 38 * math.cos(a), cy + 38 * math.sin(a), 4, h("cbb691"))
    # gravy pawprints leading from table to dog
    pawprint(486, 822, 0.9, GRAVY)
    pawprint(548, 868, 1.0, GRAVY)
    pawprint(612, 902, 1.05, h("7d421f"))

    # ---------- the dog ----------
    ellipse(782, 950, 215, 38, h("6e2a30"))
    # tail wagging behind (guilt wag)
    curve((918, 856), (1012, 782), (972, 668), 48, TAN_S)
    curve((972, 668), (962, 632), (938, 612), 40, TAN)
    arc(952, 700, 74, 96, -62, 28, 7, h("d8c9a8"))
    arc(952, 700, 102, 128, -55, 20, 6, h("b7a888"))
    # stolen drumstick hidden behind the back, peeking out
    line(942, 700, 994, 632, 19, CREAM)
    circle(1000, 624, 15, CREAM)
    circle(982, 610, 13, CREAM)
    ellipse(958, 722, 54, 44, TURKEY, rot=-32)
    ellipse(952, 706, 32, 22, h("c17334"), rot=-32)
    # (front leg onto the table is drawn after the body, below)
    # body, sitting upright
    ellipse(778, 762, 172, 188, TAN)
    ellipse(842, 772, 118, 172, TAN_S)
    ellipse(748, 792, 114, 148, CREAM)
    ellipse(668, 806, 58, 84, BROWN, rot=14)        # haunch spot
    ellipse(668, 806, 40, 62, h("9c6530"), rot=14)
    # paw gripping the hidden drumstick at the body's edge
    ellipse(930, 752, 34, 27, TAN_L, rot=-24)
    arc(930, 752, 34, 27, -70, 95, 5, BROWN_D)
    for dx in (-14, 4, 20):
        line(930 + dx, 736, 926 + dx, 760, 6, BROWN_D)
    # front leg reaching onto the table, paw planted in the gravy
    curve((700, 736), (648, 656), (568, 650), 62, TAN)
    curve((700, 736), (648, 656), (568, 650), 34, TAN_L)
    ellipse(558, 644, 52, 32, TAN, rot=-12)
    for dx in (-27, 0, 27):
        line(558 + dx, 630, 554 + dx, 656, 5, BROWN_D)
    blob(540, 660, 36, 13, GRAVY)
    circle(586, 626, 9, RED)
    # front leg down + sitting feet with pads
    curve((846, 742), (856, 842), (862, 912), 58, TAN)
    curve((872, 760), (880, 846), (884, 906), 16, TAN_S)
    ellipse(866, 928, 64, 35, TAN)
    for dx in (-30, 0, 30):
        line(866 + dx, 910, 862 + dx, 936, 5, BROWN_D)
    ellipse(640, 934, 78, 38, TAN, rot=6)
    ellipse(622, 938, 34, 20, PINK, rot=6)
    for dx, dy in ((-52, -14), (-18, -22), (18, -20)):
        ellipse(640 + dx, 934 + dy, 13, 10, PINK)
    ellipse(946, 946, 56, 28, TAN_S, rot=-6)
    # chest crumbs (evidence)
    for cx, cy, r in ((716, 700, 7), (762, 728, 6), (700, 756, 5),
                      (792, 688, 5)):
        circle(cx, cy, r, TURKEY_S)
    # neck joining head to body, chest fluff
    poly([(648, 486), (882, 486), (906, 656), (624, 656)], TAN)
    poly([(690, 560), (762, 626), (834, 560), (800, 664), (724, 664)],
         CREAM)
    # collar + bell
    arc(762, 552, 124, 72, 22, 158, 30, RED)
    circle(762, 634, 24, GOLD)
    circle(754, 626, 7, GOLD_L)
    arc(762, 640, 15, 11, 15, 165, 5, h("b97c10"))

    # ears: one flopped, one bolt upright
    ellipse(584, 372, 64, 148, BROWN, rot=16)
    ellipse(592, 386, 38, 112, h("a06a34"), rot=16)
    ellipse(958, 316, 58, 132, BROWN, rot=-38)
    ellipse(950, 324, 32, 94, PINK, rot=-38)
    # head
    ellipse(765, 368, 206, 186, TAN)
    ellipse(846, 386, 128, 158, TAN_S)
    ellipse(765, 368, 196, 176, TAN)
    ellipse(858, 312, 84, 98, h("b97c3e"), rot=-10)  # eye patch
    ellipse(648, 448, 66, 58, TAN_L)                  # cheeks
    ellipse(884, 448, 62, 56, TAN_L)
    # muzzle
    ellipse(742, 462, 128, 84, CREAM)
    ellipse(742, 440, 104, 58, h("fbf0d8"))
    # nose
    ellipse(734, 424, 54, 37, DARK)
    ellipse(716, 410, 18, 10, h("6b554b"), rot=-18)
    circle(716, 428, 6, h("17100d"))
    circle(754, 428, 6, h("17100d"))
    line(734, 458, 734, 478, 7, BROWN_D)
    # frozen grin with teeth
    poly([(668, 486), (816, 486), (806, 540), (742, 556), (678, 540)], WHITE)
    arc(742, 492, 76, 58, 8, 172, 8, DARK)
    line(668, 486, 816, 486, 8, DARK)
    for xx in (706, 742, 778):
        line(xx, 490, xx - 3, 540, 5, h("cbb691"))
    curve((668, 486), (644, 478), (632, 458), 8, DARK)   # grin corners up
    curve((816, 486), (842, 476), (852, 454), 8, DARK)
    # tongue lolling out of the grin corner
    ellipse(838, 522, 24, 38, PINK, rot=18)
    line(838, 498, 846, 548, 5, h("d96a82"))
    # gravy all over the muzzle + a drip
    blob(646, 478, 34, 20, GRAVY)
    curve((620, 452), (648, 440), (676, 448), 9, GRAVY)
    blob(700, 528, 34, 16, GRAVY)
    curve((664, 496), (658, 532), (666, 562), 12, GRAVY)
    circle(666, 568, 9, GRAVY)
    for cx, cy, r in ((812, 452, 7), (632, 428, 6), (786, 540, 6)):
        circle(cx, cy, r, TURKEY_S)
    # huge side-eye: pupils slammed away from the turkey
    ellipse(676, 332, 54, 66, WHITE)
    ellipse(828, 322, 58, 70, WHITE)
    circle(643, 314, 25, DARK)
    circle(793, 302, 27, DARK)
    circle(634, 304, 8, WHITE)
    circle(784, 292, 8, WHITE)
    arc(676, 332, 54, 66, 180, 360, 7, BROWN_D)
    arc(828, 322, 58, 70, 180, 360, 7, BROWN_D)
    # raised guilty brows + worry lines
    curve((612, 268), (668, 242), (728, 262), 13, BROWN_D)
    curve((766, 256), (828, 232), (888, 254), 13, BROWN_D)
    arc(742, 268, 66, 30, 205, 335, 6, TAN_S)
    arc(742, 246, 88, 36, 212, 328, 6, TAN_S)
    # sweat drops + shock ticks
    for cx, cy in ((548, 262), (972, 214)):
        poly([(cx, cy - 34), (cx + 19, cy + 12), (cx, cy + 28),
              (cx - 19, cy + 12)], BLUE)
        circle(cx - 6, cy + 8, 5, WHITE)
    for x1, y1, x2, y2 in ((540, 360, 500, 352), (548, 420, 510, 430),
                           (982, 380, 1014, 368), (976, 448, 1010, 458)):
        line(x1, y1, x2, y2, 8, CREAM)
    # Santa hat, knocked sideways
    poly([(618, 214), (660, 126), (782, 92), (884, 144), (902, 206),
          (760, 180), (640, 232)], RED)
    poly([(618, 214), (660, 126), (730, 104), (700, 196), (640, 232)], RED_D)
    curve((660, 126), (590, 92), (548, 136), 44, RED)
    circle(540, 146, 34, WHITE)
    circle(528, 134, 12, h("e6ddcb"))
    curve((618, 220), (758, 184), (900, 204), 40, WHITE)
    curve((618, 232), (758, 196), (900, 216), 10, h("e6ddcb"))

    # ---------- speech bubble ----------
    poly([(548, 158), (656, 278), (470, 166)], DARK)
    poly([(548, 152), (644, 266), (474, 158)], WHITE)
    ellipse(448, 104, 250, 80, DARK)
    ellipse(448, 102, 242, 73, WHITE)
    draw_text("WHAT TURKEY?", 212, 78, 45, DARK, w=8)


def save_png(path):
    raw = bytearray()
    stride = W * 3
    for y in range(H):
        raw.append(0)
        raw += buf[y * stride:(y + 1) * stride]

    def chunk(tag, data):
        c = struct.pack(">I", len(data)) + tag + data
        return c + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)

    png = b"\x89PNG\r\n\x1a\n"
    png += chunk(b"IHDR", struct.pack(">IIBBBBB", W, H, 8, 2, 0, 0, 0))
    png += chunk(b"IDAT", zlib.compress(bytes(raw), 9))
    png += chunk(b"IEND", b"")
    with open(path, "wb") as f:
        f.write(png)


def main():
    draw()
    out_dir = os.environ.get("MAKEFUN_OUTPUT_DIR") or "/output"
    os.makedirs(out_dir, exist_ok=True)
    save_png(os.path.join(out_dir, "entry.png"))


if __name__ == "__main__":
    main()
