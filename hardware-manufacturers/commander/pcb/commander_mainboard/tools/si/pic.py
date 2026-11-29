"""pic.py BOARD x0 y0 x1 y1 OUT.png [--layers B.Cu,F.Cu] [--scale 50] [--hl NETREGEX] [--marks x,y;x,y]   (KiCad's Python)
A plain picture of the copper in a window: first layer named is drawn brightest.  Pads filled, vias white rings,
nets matching --hl in yellow, --marks as magenta crosses.  A 1 mm grid with the coordinates along the edge is not
drawn (no text): the window corners are the arguments."""
import re, struct, sys, zlib
import numpy as np
import pcbnew
from pcbnew import ToMM
a = sys.argv
b = pcbnew.LoadBoard(a[1]); x0, y0, x1, y1 = (float(v) for v in a[2:6]); out = a[6]
opt = lambda k, d: a[a.index(k) + 1] if k in a else d
layers = opt("--layers", "B.Cu,F.Cu").split(","); S = float(opt("--scale", "50"))
hl = re.compile(opt("--hl", "^$")); marks = [tuple(float(v) for v in m.split(",")) for m in opt("--marks", "").split(";") if m]
W, H = int((x1 - x0) * S), int((y1 - y0) * S)
img = np.zeros((H, W, 3), np.float32) + 18
xs = (x0 + (np.arange(W) + 0.5) / S)[None, :]; ys = (y0 + (np.arange(H) + 0.5) / S)[:, None]
COL = {0: (70, 120, 255), 1: (230, 70, 60), 2: (60, 170, 90), 3: (190, 140, 50)}
lid = {str(b.GetStandardLayerName(l)): int(l) for l in b.GetEnabledLayers().CuStack()}
def paint(mask, col, alpha=1.0):
    for k in range(3):
        img[..., k] = np.where(mask, img[..., k] * (1 - alpha) + col[k] * alpha, img[..., k])
def seg(ax, ay, bx, by, r):
    if max(ax, bx) < x0 - r or min(ax, bx) > x1 + r or max(ay, by) < y0 - r or min(ay, by) > y1 + r:
        return None
    vx, vy = bx - ax, by - ay; ll = vx * vx + vy * vy
    t = np.clip(((xs - ax) * vx + (ys - ay) * vy) / ll, 0, 1) if ll > 0 else 0.0
    return (xs - ax - t * vx) ** 2 + (ys - ay - t * vy) ** 2 < r * r
for k in range(len(layers) - 1, -1, -1):
    L = lid[layers[k]]; col = COL[k]
    for t in b.GetTracks():
        if t.Type() == pcbnew.PCB_VIA_T or int(t.GetLayer()) != L:
            continue
        m = seg(ToMM(t.GetStart().x), ToMM(t.GetStart().y), ToMM(t.GetEnd().x), ToMM(t.GetEnd().y), ToMM(t.GetWidth()) / 2)
        if m is not None:
            paint(m, (255, 230, 40) if hl.fullmatch(t.GetNetname()) else col, 0.85 if k == 0 else 0.55)
    for fp in b.GetFootprints():
        for p in fp.Pads():
            if not (p.IsOnLayer(L) or p.HasHole()):
                continue
            bb = p.GetBoundingBox(); r = (ToMM(bb.GetLeft()), ToMM(bb.GetTop()), ToMM(bb.GetRight()), ToMM(bb.GetBottom()))
            if r[2] < x0 or r[0] > x1 or r[3] < y0 or r[1] > y1:
                continue
            m = (xs >= r[0]) & (xs <= r[2]) & (ys >= r[1]) & (ys <= r[3])
            c2 = (255, 230, 40) if hl.fullmatch(p.GetNetname()) else ((150, 150, 150) if p.GetNetname() == "GND" else tuple(min(255, v + 70) for v in col))
            paint(m, c2, 1.0 if k == 0 else 0.6)
            edge = m & ~((xs >= r[0] + 1.5 / S) & (xs <= r[2] - 1.5 / S) & (ys >= r[1] + 1.5 / S) & (ys <= r[3] - 1.5 / S))
            paint(edge, (255, 255, 255) if k == 0 else (120, 120, 120))
for t in b.GetTracks():
    if t.Type() == pcbnew.PCB_VIA_T:
        x, y = ToMM(t.GetPosition().x), ToMM(t.GetPosition().y)
        if x0 - 1 < x < x1 + 1 and y0 - 1 < y < y1 + 1:
            d2 = (xs - x) ** 2 + (ys - y) ** 2; r = ToMM(t.GetWidth(pcbnew.F_Cu)) / 2; h = ToMM(t.GetDrillValue()) / 2
            paint((d2 < r * r) & (d2 >= h * h), (255, 230, 40) if hl.fullmatch(t.GetNetname()) else ((150, 150, 150) if t.GetNetname() == "GND" else (235, 235, 235)))
            paint(d2 < h * h, (0, 0, 0))
for gx in range(int(x0), int(x1) + 1):          # 1 mm ticks along the top / left edges, longer every 5 mm
    px = int((gx - x0) * S)
    if 0 <= px < W:
        img[0:(14 if gx % 5 == 0 else 6), px, :] = 255
for gy in range(int(y0), int(y1) + 1):
    py = int((gy - y0) * S)
    if 0 <= py < H:
        img[py, 0:(14 if gy % 5 == 0 else 6), :] = 255
for mx, my in marks:
    px, py = int((mx - x0) * S), int((my - y0) * S)
    for d in range(-7, 8):
        for qx, qy in ((px + d, py + d), (px + d, py - d)):
            if 0 <= qx < W and 0 <= qy < H:
                img[qy, qx, :] = (255, 0, 255)
raw = b"".join(b"\x00" + img[j].astype(np.uint8).tobytes() for j in range(H))
def chunk(tag, data):
    c = struct.pack(">I", len(data)) + tag + data
    return c + struct.pack(">I", zlib.crc32(tag + data) & 0xffffffff)
open(out, "wb").write(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", W, H, 8, 2, 0, 0, 0)) + chunk(b"IDAT", zlib.compress(raw, 6)) + chunk(b"IEND", b""))
print("picture", W, "x", H, "->", out)
