"""band_check.py BOARD Y0 Y1 - exact copper clearance check of every track segment that lies (partly) in the band
Y0..Y1, against all copper of other nets on the same layer: tracks, vias (pad ring + hole), pads (true polygon).
Rules (the board's own): copper 0.09 mm (0.15 for the 5 V / PoE / Ethernet line nets), hole to copper 0.195 mm."""
import sys, re, math, collections, pcbnew
from pcbnew import ToMM
b = pcbnew.LoadBoard(sys.argv[1]); Y0, Y1 = float(sys.argv[2]), float(sys.argv[3])
BIG = re.compile(r"VCC_SYS|VOUT_5V.*|VBUS_.*|VCC5V.*|SVC_VBUS|POE_.*|MDI.*|PHY_MDI.*|TR._48V|BS")
def clr(n1, n2):
    return 0.15 if (BIG.fullmatch(n1 or "") or BIG.fullmatch(n2 or "")) else 0.09
HOLE = 0.195

def pseg(p, a, b2):
    dx, dy = b2[0] - a[0], b2[1] - a[1]
    L = dx * dx + dy * dy
    u = 0 if L == 0 else max(0, min(1, ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / L))
    return math.hypot(p[0] - a[0] - u * dx, p[1] - a[1] - u * dy)
def cr(a, b2, c): return (b2[0] - a[0]) * (c[1] - a[1]) - (b2[1] - a[1]) * (c[0] - a[0])
def sseg(p1, p2, q1, q2):
    if cr(p1, p2, q1) * cr(p1, p2, q2) < 0 and cr(q1, q2, p1) * cr(q1, q2, p2) < 0: return 0.0
    return min(pseg(p1, q1, q2), pseg(p2, q1, q2), pseg(q1, p1, p2), pseg(q2, p1, p2))
def inpoly(p, poly):
    c = False
    for i in range(len(poly)):
        a, b2 = poly[i], poly[i - 1]
        if (a[1] > p[1]) != (b2[1] > p[1]) and p[0] < (b2[0] - a[0]) * (p[1] - a[1]) / (b2[1] - a[1]) + a[0]:
            c = not c
    return c

layers = list(b.GetEnabledLayers().CuStack())
segs = collections.defaultdict(list)        # layer -> (p1, p2, halfwidth, net)
circ = collections.defaultdict(list)        # layer -> (centre, radius, net, drill_radius)
polys = collections.defaultdict(list)       # layer -> (polygon points, net, ref)
M = 1.5
for t in b.GetTracks():
    n = t.GetNetname()
    if t.Type() == pcbnew.PCB_VIA_T:
        p = (ToMM(t.GetPosition().x), ToMM(t.GetPosition().y))
        if not (Y0 - M < p[1] < Y1 + M): continue
        for l in layers:
            if t.IsOnLayer(l):
                circ[l].append((p, ToMM(t.GetWidth(l)) / 2, n, ToMM(t.GetDrill()) / 2))
        continue
    s, e = t.GetStart(), t.GetEnd()
    a, c = (ToMM(s.x), ToMM(s.y)), (ToMM(e.x), ToMM(e.y))
    if max(a[1], c[1]) < Y0 - M or min(a[1], c[1]) > Y1 + M: continue
    segs[t.GetLayer()].append((a, c, ToMM(t.GetWidth()) / 2, n))
for f in b.GetFootprints():
    for pad in f.Pads():
        q = pad.GetPosition()
        if not (Y0 - 3 < ToMM(q.y) < Y1 + 3): continue
        for l in layers:
            if not pad.IsOnLayer(l): continue
            ps = pad.GetEffectivePolygon(l, pcbnew.ERROR_INSIDE)
            for k in range(ps.OutlineCount()):
                ol = ps.Outline(k)
                pts = [(ToMM(ol.CPoint(i).x), ToMM(ol.CPoint(i).y)) for i in range(ol.PointCount())]
                polys[l].append((pts, pad.GetNetname(), f.GetReference() + "." + pad.GetNumber()))
        if pad.GetDrillSize().x > 0:
            for l in layers:
                circ[l].append(((ToMM(q.x), ToMM(q.y)), 0.0, pad.GetNetname(), ToMM(pad.GetDrillSize().x) / 2))

bad = []
for l in layers:
    ln = b.GetLayerName(l)
    S_ = segs[l]
    mine = [s for s in S_ if not (max(s[0][1], s[1][1]) < Y0 or min(s[0][1], s[1][1]) > Y1)]
    for (a, c, hw, n) in mine:
        xa, xb = min(a[0], c[0]) - 0.6, max(a[0], c[0]) + 0.6
        ya, yb = min(a[1], c[1]) - 0.6, max(a[1], c[1]) + 0.6
        for (a2, c2, hw2, n2) in S_:
            if n2 == n or max(a2[0], c2[0]) < xa or min(a2[0], c2[0]) > xb or max(a2[1], c2[1]) < ya or min(a2[1], c2[1]) > yb: continue
            g = sseg(a, c, a2, c2) - hw - hw2
            if g < clr(n, n2) - 1e-4:
                bad.append((g, ln, "track %s ~ track %s at (%.3f,%.3f)" % (n, n2, (a[0] + c[0]) / 2, (a[1] + c[1]) / 2)))
        for (p, r, n2, dr) in circ[l]:
            if not (xa < p[0] < xb and ya < p[1] < yb): continue
            d = pseg(p, a, c) - hw
            if n2 != n and r > 0 and d - r < clr(n, n2) - 1e-4:
                bad.append((d - r, ln, "track %s ~ via/pad ring %s at (%.3f,%.3f)" % (n, n2, p[0], p[1])))
            if dr > 0 and n2 != n and d - dr < HOLE - 1e-4:
                bad.append((d - dr, ln, "track %s ~ hole %s at (%.3f,%.3f)" % (n, n2, p[0], p[1])))
        for (pts, n2, ref) in polys[l]:
            if n2 == n: continue
            if max(x for x, y in pts) < xa or min(x for x, y in pts) > xb or max(y for x, y in pts) < ya or min(y for x, y in pts) > yb: continue
            d = min(sseg(a, c, pts[i - 1], pts[i]) for i in range(len(pts)))
            if inpoly(a, pts) or inpoly(c, pts): d = 0.0
            if d - hw < clr(n, n2) - 1e-4:
                bad.append((d - hw, ln, "track %s ~ pad %s (%s)" % (n, ref, n2)))
seen = set(); out = []
for g, ln, msg in sorted(bad):
    k = (ln, msg.split(" at ")[0])
    if k in seen: continue
    seen.add(k); out.append("%-7s gap %.3f  %s" % (ln, g, msg))
print("%d clearance problems in the band" % len(out))
print("\n".join(out[:60]))
