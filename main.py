#!/usr/bin/env python3
"""Deny Everything: a cat caught on the keyboard, denying it.

Stdlib-only deterministic renderer: draws at 2x with span fills, box
downsamples to 1024x1024, writes a PNG (struct+zlib) to /output/entry.png
(or ./output/entry.png when /output is not writable, for local runs).
"""
import math
import os
import struct
import zlib

W = H = 1024
S = 2                      # supersample factor
IW, IH = W * S, H * S
buf = bytearray(IW * IH * 3)


def C(hexs):
    return bytes((int(hexs[0:2], 16), int(hexs[2:4], 16), int(hexs[4:6], 16)))


# palette
NAVY_T, NAVY_B = C("1b2a4a"), C("0c1424")
DESK, DESK_D = C("7a4a2b"), C("5d371f")
BEZEL, SCREEN = C("14181f"), C("0a3038")
GIB, GIB2, GIB3 = C("7dffb0"), C("e8fff2"), C("ffd75e")
ORANGE, ORANGE_D, ORANGE_L = C("f59a3c"), C("d96f1e"), C("ffb85e")
CREAM, PINK, PINK_D = C("fff1dc"), C("ff9db4"), C("e85d82")
INK, WHITE = C("221a14"), C("ffffff")
KEY, KEY_D, KB = C("e8ecf4"), C("9aa6bd"), C("2b3242")
RED, YEL = C("ff5252"), C("ffd75e")


def span(y, x0, x1, col):
    if y < 0 or y >= IH:
        return
    x0 = max(0, x0); x1 = min(IW - 1, x1)
    if x1 < x0:
        return
    i = (y * IW + x0) * 3
    buf[i:i + (x1 - x0 + 1) * 3] = col * (x1 - x0 + 1)


def rect(x, y, w, h, col):
    x, y, w, h = int(x * S), int(y * S), int(w * S), int(h * S)
    for yy in range(y, y + h):
        span(yy, x, x + w - 1, col)


def ellipse(cx, cy, rx, ry, col):
    cx, cy, rx, ry = cx * S, cy * S, rx * S, ry * S
    for yy in range(int(cy - ry), int(cy + ry) + 1):
        t = (yy - cy) / ry
        if abs(t) >= 1:
            continue
        dx = rx * math.sqrt(1 - t * t)
        span(yy, int(cx - dx), int(cx + dx), col)


def rrect(x, y, w, h, r, col):
    rect(x + r, y, w - 2 * r, h, col)
    rect(x, y + r, w, h - 2 * r, col)
    for cx, cy in ((x + r, y + r), (x + w - r, y + r),
                   (x + r, y + h - r), (x + w - r, y + h - r)):
        ellipse(cx, cy, r, r, col)


def poly(pts, col):
    p = [(x * S, y * S) for x, y in pts]
    ys = [q[1] for q in p]
    for yy in range(int(min(ys)), int(max(ys)) + 1):
        xs = []
        for i in range(len(p)):
            x1, y1 = p[i]; x2, y2 = p[(i + 1) % len(p)]
            if (y1 <= yy < y2) or (y2 <= yy < y1):
                xs.append(x1 + (yy - y1) * (x2 - x1) / (y2 - y1))
        xs.sort()
        for i in range(0, len(xs) - 1, 2):
            span(yy, int(xs[i]), int(xs[i + 1]), col)


def line(x1, y1, x2, y2, wdt, col):
    n = max(2, int(math.hypot(x2 - x1, y2 - y1) / 3))
    for i in range(n + 1):
        t = i / n
        ellipse(x1 + (x2 - x1) * t, y1 + (y2 - y1) * t, wdt / 2, wdt / 2, col)


def arc(cx, cy, rx, ry, a0, a1, wdt, col):
    n = 60
    for i in range(n + 1):
        a = math.radians(a0 + (a1 - a0) * i / n)
        ellipse(cx + rx * math.cos(a), cy + ry * math.sin(a), wdt / 2, wdt / 2, col)


# 5x7 bitmap font, rows top->bottom, '#' = ink
FONT = {
 'A': ".###./#...#/#...#/#####/#...#/#...#/#...#",
 'B': "####./#...#/#...#/####./#...#/#...#/####.",
 'C': ".####/#..../#..../#..../#..../#..../.####",
 'D': "####./#...#/#...#/#...#/#...#/#...#/####.",
 'E': "#####/#..../#..../####./#..../#..../#####",
 'F': "#####/#..../#..../####./#..../#..../#....",
 'G': ".####/#..../#..../#.###/#...#/#...#/.###.",
 'H': "#...#/#...#/#...#/#####/#...#/#...#/#...#",
 'I': ".###./..#../..#../..#../..#../..#../.###.",
 'J': "..###/...#./...#./...#./...#./#..#./.##..",
 'K': "#...#/#..#./#.#../##.../#.#../#..#./#...#",
 'L': "#..../#..../#..../#..../#..../#..../#####",
 'M': "#...#/##.##/#.#.#/#.#.#/#...#/#...#/#...#",
 'N': "#...#/##..#/#.#.#/#..##/#...#/#...#/#...#",
 'O': ".###./#...#/#...#/#...#/#...#/#...#/.###.",
 'P': "####./#...#/#...#/####./#..../#..../#....",
 'Q': ".###./#...#/#...#/#...#/#.#.#/#..#./.##.#",
 'R': "####./#...#/#...#/####./#.#../#..#./#...#",
 'S': ".####/#..../#..../.###./....#/....#/####.",
 'T': "#####/..#../..#../..#../..#../..#../..#..",
 'U': "#...#/#...#/#...#/#...#/#...#/#...#/.###.",
 'V': "#...#/#...#/#...#/#...#/#...#/.#.#./..#..",
 'W': "#...#/#...#/#...#/#.#.#/#.#.#/##.##/#...#",
 'X': "#...#/.#.#./..#../..#../..#../.#.#./#...#",
 'Y': "#...#/#...#/.#.#./..#../..#../..#../..#..",
 'Z': "#####/....#/...#./..#../.#.../#..../#####",
 '0': ".###./#..##/#.#.#/##..#/#...#/#...#/.###.",
 '1': "..#../.##../..#../..#../..#../..#../.###.",
 '2': ".###./#...#/....#/...#./..#../.#.../#####",
 '3': "#####/...#./..#../...#./....#/#...#/.###.",
 '4': "...#./..##./.#.#./#..#./#####/...#./...#.",
 '5': "#####/#..../####./....#/....#/#...#/.###.",
 '6': ".###./#..../#..../####./#...#/#...#/.###.",
 '7': "#####/....#/...#./..#../..#../..#../..#..",
 '8': ".###./#...#/#...#/.###./#...#/#...#/.###.",
 '9': ".###./#...#/#...#/.####/....#/....#/.###.",
 ';': "...../.##../.##../...../.##../.##../.#...",
 ':': "...../.##../.##../...../.##../.##../.....",
 '.': "...../...../...../...../...../.##../.##..",
 ',': "...../...../...../...../.##../.##../.#...",
 '?': ".###./#...#/....#/...#./..#../...../..#..",
 '!': "..#../..#../..#../..#../..#../...../..#..",
 "'": "..#../..#../.#.../...../...../...../.....",
 '-': "...../...../...../#####/...../...../.....",
 '/': "....#/....#/...#./..#../.#.../#..../#....",
 ' ': "...../...../...../...../...../...../.....",
}


def text(x, y, s, scale, col):
    cx = x
    for ch in s.upper():
        g = FONT.get(ch, FONT[' ']).split('/')
        for r, row in enumerate(g):
            for c, px in enumerate(row):
                if px == '#':
                    rect(cx + c * scale, y + r * scale, scale, scale, col)
        cx += 6 * scale
    return cx


def text_w(s, scale):
    return len(s) * 6 * scale - scale


# ---------- background: night room + desk ----------
for yy in range(H):
    t = yy / H
    col = bytes(int(NAVY_T[i] + (NAVY_B[i] - NAVY_T[i]) * t) for i in range(3))
    rect(0, yy, W, 1, col)
rect(0, 812, W, H - 812, DESK)
rect(0, 812, W, 10, DESK_D)

# ---------- monitor with glowing gibberish ----------
rrect(64, 40, 896, 452, 26, BEZEL)
rrect(88, 64, 848, 404, 14, SCREEN)
for i, c in enumerate((RED, YEL, GIB)):
    ellipse(122 + i * 34, 92, 10, 10, c)
rect(88, 112, 848, 4, C("14505c"))
# gibberish the cat just typed: big, bright, obviously nonsense
text(120, 132, "ASDKFJ;LKJASD", 7, GIB)
text(120, 196, "QWERTYUIOP;;;", 7, GIB2)
text(120, 260, "ZZZZXXXX1111", 7, GIB)
text(636, 392, ";;;;;;", 7, GIB3)
text(120, 392, "ASDFASDF", 7, GIB3)
ellipse(512, 500, 60, 16, BEZEL)          # monitor neck shadow area
rect(472, 488, 80, 40, BEZEL)

# ---------- tail curling round the right side ----------
arc(760, 700, 150, 150, -70, 130, 62, ORANGE)
arc(760, 700, 150, 150, 60, 130, 62, ORANGE_D)
ellipse(888, 612, 34, 34, ORANGE_D)
ellipse(872, 596, 30, 30, ORANGE)

# ---------- cat body ----------
ellipse(472, 712, 268, 232, ORANGE)
ellipse(472, 742, 168, 178, CREAM)
for sx in (268, 676):                     # haunch stripes
    arc(sx, 720, 60, 110, -60, 60, 16, ORANGE_D)

# ---------- ears ----------
poly([(300, 330), (268, 128), (452, 238)], ORANGE)
poly([(644, 330), (676, 128), (492, 238)], ORANGE)
poly([(318, 300), (300, 178), (412, 244)], PINK)
poly([(626, 300), (644, 178), (532, 244)], PINK)

# ---------- head ----------
ellipse(472, 428, 248, 212, ORANGE)
ellipse(472, 428, 248, 212, ORANGE)       # (keeps span order simple)
# forehead tabby stripes
for dx, ln in ((-96, 74), (-34, 96), (34, 96), (96, 74)):
    line(472 + dx, 232, 472 + dx * 0.82, 232 + ln, 20, ORANGE_D)
# cheek stripes
for sgn in (-1, 1):
    for dy in (0, 44):
        line(472 + sgn * 238, 452 + dy, 472 + sgn * 168, 466 + dy, 15, ORANGE_D)

# raised eyebrows: caught!
arc(384, 356, 62, 34, 195, 345, 15, ORANGE_D)
arc(560, 356, 62, 34, 195, 345, 15, ORANGE_D)

# huge innocent eyes, pupils slid up-and-away ("who, me?")
for ex in (384, 560):
    ellipse(ex, 428, 64, 78, WHITE)
    ellipse(ex - 18, 398, 30, 40, INK)
    ellipse(ex - 28, 382, 11, 14, WHITE)
    ellipse(ex - 6, 416, 6, 8, WHITE)
    arc(ex, 428, 64, 78, 180, 360, 8, INK)

# muzzle, nose, little denying "o" mouth
ellipse(472, 552, 132, 84, CREAM)
poly([(442, 512), (502, 512), (472, 548)], PINK_D)
ellipse(472, 586, 24, 30, INK)
ellipse(472, 594, 13, 16, PINK_D)
# whiskers
for sgn in (-1, 1):
    for dy, tilt in ((-26, -34), (2, 0), (30, 34)):
        line(472 + sgn * 92, 540 + dy, 472 + sgn * 300, 540 + dy + tilt, 7, WHITE)
# blush
ellipse(318, 540, 40, 22, PINK)
ellipse(626, 540, 40, 22, PINK)

# sweat / shock marks by the head
text(196, 300, "!", 9, YEL)
text(724, 300, "!", 9, YEL)

# ---------- raised paw: "wasn't me!" ----------
line(300, 690, 196, 566, 92, ORANGE)
ellipse(186, 540, 66, 76, CREAM)
for dx, dy in ((-38, -52), (0, -66), (38, -52)):
    ellipse(186 + dx, 540 + dy, 17, 22, PINK)
ellipse(186, 552, 30, 26, PINK)
arc(186, 540, 108, 118, 150, 250, 10, WHITE)
arc(186, 540, 136, 148, 155, 245, 10, WHITE)

# ---------- keyboard in the foreground ----------
poly([(58, 1024), (966, 1024), (896, 796), (128, 796)], KB)
poly([(58, 1024), (966, 1024), (896, 796), (128, 796)], KB)
rows = ["QWERTYUIOP", "ASDFGHJKL;", "ZXCVBNM,./"]
for r, row in enumerate(rows):
    y0 = 812 + r * 58
    inset = 150 - r * 26
    kw = (1024 - 2 * inset) / len(row)
    for i, ch in enumerate(row):
        x0 = inset + i * kw
        glow = (r == 1 and ch == ';')
        rrect(x0 + 5, y0, kw - 10, 48, 9, YEL if glow else KEY)
        text(x0 + kw / 2 - 10, y0 + 10, ch, 4, INK)
rrect(330, 986, 364, 34, 10, KEY)         # spacebar

# ---------- planted paw, still on the keys ----------
line(636, 716, 758, 842, 96, ORANGE)
ellipse(776, 872, 86, 60, INK)
ellipse(776, 868, 80, 54, CREAM)
for dx in (-48, -16, 16, 48):
    arc(776 + dx, 884, 15, 18, 180, 360, 8, ORANGE_D)
    ellipse(776 + dx, 902, 14, 11, PINK)

# a key cap popped clean off, flying
poly([(884, 724), (944, 748), (926, 808), (866, 784)], KEY)
poly([(884, 724), (944, 748), (926, 808), (866, 784)], KEY)
text(892, 750, "?", 5, RED)
line(852, 820, 824, 852, 8, WHITE)
line(876, 836, 852, 866, 8, WHITE)

# ---------- speech bubble: the denial ----------
poly([(700, 268), (796, 196), (724, 330)], WHITE)
rrect(664, 72, 330, 156, 66, WHITE)
text(664 + (330 - text_w("ME?!", 12)) // 2, 108, "ME?!", 12, INK)


def downsample():
    out = bytearray(W * H * 3)
    for y in range(H):
        r0 = (2 * y) * IW * 3
        r1 = (2 * y + 1) * IW * 3
        o = y * W * 3
        for x in range(W):
            i0 = r0 + 6 * x; i1 = r1 + 6 * x; j = o + 3 * x
            out[j] = (buf[i0] + buf[i0 + 3] + buf[i1] + buf[i1 + 3]) >> 2
            out[j + 1] = (buf[i0 + 1] + buf[i0 + 4] + buf[i1 + 1] + buf[i1 + 4]) >> 2
            out[j + 2] = (buf[i0 + 2] + buf[i0 + 5] + buf[i1 + 2] + buf[i1 + 5]) >> 2
    return bytes(out)


def write_png(path, px):
    raw = b"".join(b"\x00" + px[y * W * 3:(y + 1) * W * 3] for y in range(H))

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
    px = downsample()
    for d in ("/output", "output"):
        try:
            os.makedirs(d, exist_ok=True)
            write_png(os.path.join(d, "entry.png"), px)
            return
        except OSError:
            continue
    raise SystemExit("no writable output directory")


if __name__ == "__main__":
    main()
