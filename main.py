"""One image: rain starts the second the laundry goes out.

A single frame, readable at thumbnail size: a clothesline sagging
under fresh laundry fills the middle, the first fat raindrops are
already landing on it (dark wet spots, splash crowns), a guilty sun
peeks sideways from behind the storm cloud that waited for this
moment, and the owner -- empty basket still in hand, one drop
bursting on the forehead -- stares up in betrayal. Pure standard
library: shapes are rasterised into an RGB buffer at 2x and box
downsampled, then written as a PNG with zlib.
"""

import math
import os
import struct
import sys
import zlib

W = H = 1024
S = 2  # supersample factor
BW, BH = W * S, H * S
buf = bytearray(BW * BH * 3)


def px(x, y, color):
    if 0 <= x < BW and 0 <= y < BH:
        i = (y * BW + x) * 3
        buf[i:i + 3] = bytes(color)


def span(y, x0, x1, color):
    if y < 0 or y >= BH:
        return
    x0 = max(0, x0)
    x1 = min(BW - 1, x1)
    if x1 < x0:
        return
    i = (y * BW + x0) * 3
    buf[i:i + (x1 - x0 + 1) * 3] = bytes(color) * (x1 - x0 + 1)


def blend_span(y, x0, x1, color, alpha):
    if y < 0 or y >= BH:
        return
    x0 = max(0, x0)
    x1 = min(BW - 1, x1)
    for x in range(x0, x1 + 1):
        i = (y * BW + x) * 3
        for c in range(3):
            buf[i + c] = int(buf[i + c] * (1 - alpha) + color[c] * alpha)


def rect(x, y, w, h, color):
    for yy in range(int(y * S), int((y + h) * S)):
        span(yy, int(x * S), int((x + w) * S) - 1, color)


def ellipse(cx, cy, rx, ry, color, alpha=1.0):
    for yy in range(int((cy - ry) * S), int((cy + ry) * S) + 1):
        t = (yy / S - cy) / ry
        if abs(t) > 1:
            continue
        dx = rx * math.sqrt(1 - t * t)
        if alpha >= 1.0:
            span(yy, int((cx - dx) * S), int((cx + dx) * S), color)
        else:
            blend_span(yy, int((cx - dx) * S), int((cx + dx) * S),
                       color, alpha)


def circle(cx, cy, r, color, alpha=1.0):
    ellipse(cx, cy, r, r, color, alpha)


def ring(cx, cy, rx, ry, thick, color):
    ellipse(cx, cy, rx, ry, color)
    ellipse(cx, cy, rx - thick, ry - thick * ry / rx, PUDDLE)


def polygon(points, color, alpha=1.0):
    pts = [(x * S, y * S) for x, y in points]
    ys = [p[1] for p in pts]
    for yy in range(int(min(ys)), int(max(ys)) + 1):
        nodes = []
        for i in range(len(pts)):
            x1, y1 = pts[i]
            x2, y2 = pts[(i + 1) % len(pts)]
            if (y1 <= yy < y2) or (y2 <= yy < y1):
                nodes.append(x1 + (yy - y1) * (x2 - x1) / (y2 - y1))
        nodes.sort()
        for i in range(0, len(nodes) - 1, 2):
            if alpha >= 1.0:
                span(yy, int(nodes[i]), int(nodes[i + 1]), color)
            else:
                blend_span(yy, int(nodes[i]), int(nodes[i + 1]),
                           color, alpha)


def line(x1, y1, x2, y2, thick, color):
    steps = max(2, int(math.hypot(x2 - x1, y2 - y1) * S))
    for i in range(steps + 1):
        t = i / steps
        circle(x1 + (x2 - x1) * t, y1 + (y2 - y1) * t, thick / 2, color)


def outline(points, thick, color):
    for i in range(len(points)):
        x1, y1 = points[i]
        x2, y2 = points[(i + 1) % len(points)]
        line(x1, y1, x2, y2, thick, color)


def lerp(a, b, t):
    return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))


# palette
INK = (38, 44, 66)
SUNNY_TOP, SUNNY_BOT = (126, 199, 245), (255, 236, 170)
STORM_TOP, STORM_BOT = (52, 66, 102), (112, 128, 160)
CLOUD_D, CLOUD_L = (58, 70, 102), (88, 102, 138)
SUN, SUN_D = (255, 205, 46), (244, 164, 32)
GRASS, GRASS_D = (92, 184, 92), (62, 150, 74)
PUDDLE = (140, 196, 235)
DROP, DROP_D = (52, 140, 240), (28, 96, 205)
SKIN, HAIR = (255, 196, 150), (74, 48, 36)
SHIRT_OWNER = (20, 160, 160)


def sky():
    # diagonal split: sunny left, storm right, boundary leaning over
    for y in range(H):
        t = y / H
        sunny = lerp(SUNNY_TOP, SUNNY_BOT, t)
        storm = lerp(STORM_TOP, STORM_BOT, t)
        edge = int(560 - 190 * t)
        span(y * S, 0, edge * S, sunny)
        span(y * S + 1, 0, edge * S, sunny)
        span(y * S, edge * S, BW - 1, storm)
        span(y * S + 1, edge * S, BW - 1, storm)


def sun():
    cx, cy, r = 205, 168, 104
    for k in range(12):
        a = k * math.pi / 6 + 0.25
        x1, y1 = cx + math.cos(a) * (r + 8), cy + math.sin(a) * (r + 8)
        x2, y2 = cx + math.cos(a) * (r + 52), cy + math.sin(a) * (r + 52)
        line(x1, y1, x2, y2, 22, SUN_D)
    circle(cx, cy, r, SUN)
    circle(cx, cy, r, SUN)
    # guilty side-eye toward the laundry / cloud
    for ex in (cx - 38, cx + 38):
        ellipse(ex, cy - 18, 24, 30, (255, 255, 255))
        circle(ex + 13, cy - 8, 11, INK)
    line(cx - 62, cy - 50, cx - 16, cy - 68, 11, INK)
    line(cx + 16, cy - 68, cx + 62, cy - 50, 11, INK)
    # small flat "wasn't me" mouth
    line(cx - 26, cy + 44, cx + 30, cy + 38, 10, INK)
    circle(cx - 68, cy + 26, 17, (255, 160, 90))
    circle(cx + 68, cy + 26, 17, (255, 160, 90))


def cloud():
    for cx, cy, r in [(560, 130, 130), (700, 96, 150), (845, 120, 145),
                      (955, 160, 120), (640, 190, 120), (790, 185, 135),
                      (915, 210, 110), (500, 185, 92)]:
        circle(cx, cy, r, CLOUD_D)
    for cx, cy, r in [(620, 150, 95), (770, 130, 105), (900, 165, 88)]:
        circle(cx, cy, r, CLOUD_L)
    # scalloped belly the rain is falling out of
    for cx, cy, r in [(520, 228, 66), (640, 248, 74), (765, 252, 78),
                      (890, 240, 72), (975, 222, 58)]:
        circle(cx, cy, r, CLOUD_D)


def fence_and_ground():
    for i in range(9):  # backyard fence, pale so laundry pops
        x = i * 118 - 10
        rect(x, 742, 104, 150, (214, 196, 168))
        polygon([(x, 742), (x + 52, 706), (x + 104, 742)],
                (214, 196, 168))
        rect(x + 96, 742, 8, 150, (188, 168, 138))
    rect(0, 884, W, H - 884, GRASS)
    rect(0, 884, W, 16, GRASS_D)
    for x in range(24, W, 64):  # grass tufts
        polygon([(x, 1010), (x + 12, 962), (x + 24, 1010)], GRASS_D)
        polygon([(x + 16, 1016), (x + 30, 976), (x + 40, 1016)], GRASS)


def line_y(x):
    # sagging clothesline from (36, 372) to (988, 318)
    t = (x - 36) / (988 - 36)
    return 372 + (318 - 372) * t + 46 * 4 * t * (1 - t)


def clothesline():
    for x in range(36, 989, 4):
        circle(x, line_y(x), 5, INK)
    rect(22, 330, 26, 560, (120, 84, 56))    # left pole
    rect(976, 276, 26, 614, (120, 84, 56))   # right pole
    rect(6, 356, 58, 16, (120, 84, 56))
    rect(960, 302, 58, 16, (120, 84, 56))


def pin(x):
    y = line_y(x)
    rect(x - 9, y - 26, 18, 44, (245, 176, 65))
    rect(x - 9, y - 26, 18, 10, (214, 138, 40))


def wet_spot(cx, cy, r):
    # irregular bloom, not a balloon: overlapping lobes, darkest core
    for dx, dy, rr in [(0, 0, 0.78), (-0.5, 0.22, 0.5),
                       (0.48, 0.3, 0.52), (0.1, -0.48, 0.48)]:
        circle(cx + dx * r, cy + dy * r, rr * r, (110, 150, 200),
               alpha=0.38)
    circle(cx, cy, r * 0.34, (88, 126, 180), alpha=0.45)


def splash(cx, cy, scale=1.0):
    for dx, dy in [(-30, -12), (-16, -28), (0, -34), (17, -27),
                   (32, -11)]:
        line(cx + dx * 0.45 * scale, cy + dy * 0.45 * scale,
             cx + dx * scale, cy + dy * scale, 5 * scale, DROP)
        circle(cx + dx * scale, cy + dy * scale, 6 * scale, DROP)


def laundry():
    # big white sheet, centre-left: the main victim
    sheet = [(150, 392), (470, 420), (462, 688), (398, 664),
             (326, 692), (246, 664), (168, 688)]
    polygon(sheet, (252, 252, 250))
    for fx in (215, 285, 355, 420):  # fold shading
        line(fx, 408, fx - 8, 682, 16, (222, 228, 238))
    outline(sheet, 9, INK)
    # red t-shirt
    shirt = [(512, 424), (566, 402), (640, 402), (696, 428),
             (742, 500), (678, 532), (676, 676), (528, 676),
             (528, 532), (464, 502)]
    polygon(shirt, (232, 62, 62))
    ellipse(603, 408, 42, 20, (196, 42, 48))
    line(603, 440, 603, 660, 14, (204, 48, 54))
    outline(shirt, 9, INK)
    # blue trousers, right
    pants = [(736, 402), (872, 386), (884, 640), (824, 640),
             (806, 492), (788, 640), (728, 640)]
    polygon(pants, (52, 96, 196))
    rect(734, 388, 140, 34, (38, 74, 160))
    line(806, 500, 806, 632, 12, (38, 74, 160))
    outline(pants, 9, INK)
    # yellow towel far left
    towel = [(52, 386), (138, 392), (132, 588), (58, 580)]
    polygon(towel, (255, 196, 44))
    rect(56, 520, 78, 22, (240, 150, 40))
    outline(towel, 8, INK)
    # striped socks bottom of the line, far right
    for sx, col in [(902, (255, 120, 170)), (950, (120, 220, 180))]:
        sock = [(sx, 336), (sx + 38, 332), (sx + 38, 420),
                (sx + 62, 452), (sx + 58, 492), (sx, 492)]
        polygon(sock, col)
        rect(sx, 372, 38, 16, (255, 255, 255))
        outline(sock, 7, INK)
    for x in (170, 450, 540, 664, 752, 856, 80, 916, 968):
        pin(x)
    # first hits: dark wet spots already blooming on the fresh wash
    wet_spot(310, 520, 58)
    wet_spot(408, 612, 40)
    wet_spot(218, 626, 34)
    wet_spot(604, 540, 44)
    wet_spot(806, 520, 38)
    wet_spot(96, 470, 28)
    splash(310, 478, 1.15)
    splash(604, 500, 0.95)
    splash(806, 478, 0.85)


def raindrop(cx, cy, size):
    # fat teardrop, tip up, with a speed streak above it
    line(cx, cy - size * 2.5, cx, cy - size * 1.15, size * 0.34, DROP)
    polygon([(cx, cy - size * 1.5), (cx - size * 0.72, cy + size * 0.25),
             (cx + size * 0.72, cy + size * 0.25)], DROP)
    circle(cx, cy + size * 0.28, size * 0.74, DROP)
    circle(cx - size * 0.28, cy + size * 0.05, size * 0.22,
           (205, 235, 255))
    outline([(cx, cy - size * 1.5), (cx - size * 0.72, cy + size * 0.25)],
            5, DROP_D)
    outline([(cx, cy - size * 1.5), (cx + size * 0.72, cy + size * 0.25)],
            5, DROP_D)


def rain():
    # only the first drops -- it has JUST started, that is the joke
    for cx, cy, size in [(470, 300, 40), (655, 322, 32),
                         (845, 292, 38), (955, 360, 30),
                         (560, 262, 26), (745, 250, 24),
                         (180, 742, 30), (430, 780, 26), (905, 700, 28)]:
        raindrop(cx, cy, size)


def owner():
    cx = 652  # big foreground figure, right of centre, under the line
    # legs and shoes
    rect(cx - 78, 920, 56, 78, (70, 78, 110))
    rect(cx + 24, 920, 56, 78, (70, 78, 110))
    ellipse(cx - 58, 1004, 48, 18, INK)
    ellipse(cx + 62, 1004, 48, 18, INK)
    # torso
    torso = [(cx - 118, 748), (cx + 118, 748), (cx + 96, 940),
             (cx - 96, 940)]
    polygon(torso, SHIRT_OWNER)
    outline(torso, 9, INK)
    wet_spot(cx + 52, 806, 34)
    # left arm raised, palm up, catching / questioning the sky
    line(cx - 104, 776, cx - 196, 668, 52, SHIRT_OWNER)
    line(cx - 196, 668, cx - 238, 596, 40, SKIN)
    circle(cx - 244, 588, 38, SKIN)
    for dx in (-34, -12, 12, 36):
        line(cx - 244, 576, cx - 244 + dx, 522, 17, SKIN)
    splash(cx - 244, 540, 0.85)
    # right arm down to the empty basket
    line(cx + 104, 776, cx + 168, 884, 52, SHIRT_OWNER)
    line(cx + 168, 884, cx + 150, 946, 40, SKIN)
    # head, big: the betrayal has to read at thumbnail size
    hy = 636
    circle(cx - 128, hy + 6, 30, SKIN)
    circle(cx + 128, hy + 6, 30, SKIN)
    circle(cx, hy, 132, SKIN)
    # hair cap, already getting wet and flat
    ellipse(cx, hy - 88, 128, 62, HAIR)
    ellipse(cx - 96, hy - 40, 34, 58, HAIR)
    ellipse(cx + 96, hy - 40, 34, 58, HAIR)
    wet_spot(cx + 40, hy - 104, 30)
    # eyes rolled up at the cloud
    for ex in (cx - 52, cx + 52):
        ellipse(ex, hy - 8, 33, 40, (255, 255, 255))
        circle(ex + 6, hy - 34, 15, INK)
        circle(ex + 11, hy - 40, 5, (255, 255, 255))
    # brows: raised in the middle, pure betrayal
    line(cx - 92, hy - 66, cx - 18, hy - 92, 15, HAIR)
    line(cx + 92, hy - 66, cx + 18, hy - 92, 15, HAIR)
    # nose with a drop bursting on it
    line(cx, hy + 6, cx - 14, hy + 44, 13, (238, 164, 116))
    line(cx - 14, hy + 44, cx + 12, hy + 48, 13, (238, 164, 116))
    splash(cx + 74, hy - 146, 1.05)
    raindrop(cx + 74, hy - 228, 30)
    # open wailing mouth
    ellipse(cx, hy + 92, 48, 42, INK)
    ellipse(cx, hy + 92, 41, 35, (128, 44, 48))
    ellipse(cx, hy + 110, 27, 15, (240, 120, 130))
    circle(cx - 88, hy + 62, 24, (255, 166, 140))
    circle(cx + 88, hy + 62, 24, (255, 166, 140))
    # empty laundry basket held in front: just emptied, of course
    bx, by = cx + 118, 936
    basket = [(bx - 118, by), (bx + 118, by), (bx + 92, by + 76),
              (bx - 92, by + 76)]
    polygon(basket, (245, 176, 65))
    ellipse(bx, by, 118, 26, (176, 118, 44))
    ellipse(bx, by, 96, 18, (120, 78, 36))
    for i in range(-3, 4):
        line(bx + i * 30, by + 8, bx + i * 24, by + 72, 9,
             (214, 138, 40))
    line(bx - 112, by + 34, bx + 112, by + 34, 9, (214, 138, 40))
    outline(basket, 8, INK)
    circle(bx + 34, by + 6, 26, SKIN)  # gripping hand


def puddles():
    ellipse(300, 962, 190, 40, PUDDLE)
    ring(300, 962, 120, 26, 7, (90, 160, 220))
    ring(300, 962, 62, 14, 6, (90, 160, 220))
    splash(300, 944, 0.9)
    ellipse(880, 978, 110, 26, PUDDLE)
    ring(880, 978, 58, 14, 6, (90, 160, 220))


def render():
    sky()
    sun()
    cloud()
    fence_and_ground()
    clothesline()
    laundry()
    puddles()
    owner()
    rain()


def downsample():
    out = bytearray(W * H * 3)
    for y in range(H):
        r0 = (2 * y) * BW * 3
        r1 = (2 * y + 1) * BW * 3
        o = y * W * 3
        for x in range(W):
            i0 = r0 + 6 * x
            i1 = r1 + 6 * x
            j = o + 3 * x
            out[j] = (buf[i0] + buf[i0 + 3] + buf[i1] + buf[i1 + 3]) >> 2
            out[j + 1] = (buf[i0 + 1] + buf[i0 + 4] + buf[i1 + 1]
                          + buf[i1 + 4]) >> 2
            out[j + 2] = (buf[i0 + 2] + buf[i0 + 5] + buf[i1 + 2]
                          + buf[i1 + 5]) >> 2
    return out


def chunk(tag, data):
    return (struct.pack(">I", len(data)) + tag + data
            + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF))


def png_bytes(pixels):
    raw = bytearray()
    for y in range(H):
        raw.append(0)
        raw += pixels[y * W * 3:(y + 1) * W * 3]
    ihdr = struct.pack(">IIBBBBB", W, H, 8, 2, 0, 0, 0)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr)
            + chunk(b"IDAT", zlib.compress(bytes(raw), 9))
            + chunk(b"IEND", b""))


def main(argv=None):
    render()
    data = png_bytes(downsample())
    if len(data) > 1024 * 1024:
        raise SystemExit(f"entry.png is {len(data)} bytes, gate is 1 MiB")
    for folder in ("/output", "output"):
        try:
            os.makedirs(folder, exist_ok=True)
            target = os.path.join(folder, "entry.png")
            with open(target, "wb") as handle:
                handle.write(data)
            print(f"wrote {target}: {W}x{H} PNG, {len(data)} bytes")
            return 0
        except OSError:
            continue
    raise SystemExit("no writable output folder found")


if __name__ == "__main__":
    sys.exit(main())
