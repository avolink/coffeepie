"""dfmq.py BOARD [x,y ...] - follow-ups to JLC's DFM report:
  - hole edge to hole edge under 0.25 mm between vias and pad holes / slots (JLC: 0.2 via-via, 0.45 pad hole-pad hole);
  - pads with a negative solder-mask margin (which footprints);
  - vias inside SMD pads (count per footprint value);
  - what sits at given points (pads / tracks / zones with their nets)."""
import collections, math, sys
import pcbnew
from pcbnew import ToMM, FromMM
b = pcbnew.LoadBoard(sys.argv[1])
holes = []      # (a, b, r, label)
for t in b.GetTracks():
    if t.Type() == pcbnew.PCB_VIA_T:
        p = (ToMM(t.GetPosition().x), ToMM(t.GetPosition().y))
        holes.append((p, p, ToMM(t.GetDrillValue()) / 2, "via " + t.GetNetname(), t))
neg = collections.Counter(); vip = collections.Counter()
vias = [(h[0], h[4]) for h in holes]
for fp in b.GetFootprints():
    for p in fp.Pads():
        d = p.GetDrillSize()
        if d.x > 0:
            c = (ToMM(p.GetPosition().x), ToMM(p.GetPosition().y))
            dx, dy = ToMM(d.x), ToMM(d.y)
            ang = math.radians(p.GetOrientationDegrees() + fp.GetOrientationDegrees() * 0)
            # oval hole: long axis along the pad's local x or y, rotated by the pad orientation
            L = abs(dx - dy) / 2
            ux, uy = (1, 0) if dx > dy else (0, 1)
            a_ = math.radians(p.GetOrientationDegrees())
            vx, vy = ux * math.cos(a_) + uy * math.sin(a_), -ux * math.sin(a_) + uy * math.cos(a_)
            holes.append(((c[0] - vx * L, c[1] - vy * L), (c[0] + vx * L, c[1] + vy * L), min(dx, dy) / 2, "%s.%s hole" % (fp.GetReference(), p.GetNumber()), None))
        m = p.GetLocalSolderMaskMargin()
        if m is not None and m < 0:
            neg[(fp.GetValue()[:18], round(ToMM(m), 3))] += 1
        if p.GetAttribute() == pcbnew.PAD_ATTRIB_SMD:
            bb = p.GetBoundingBox()
            for vp, v in vias:
                if bb.GetLeft() <= FromMM(vp[0]) <= bb.GetRight() and bb.GetTop() <= FromMM(vp[1]) <= bb.GetBottom():
                    if p.HitTest(v.GetPosition()):
                        vip[fp.GetValue()[:18]] += 1
def segd(p, a, c):
    vx, vy = c[0] - a[0], c[1] - a[1]; L2 = vx * vx + vy * vy
    u = 0 if L2 == 0 else max(0, min(1, ((p[0] - a[0]) * vx + (p[1] - a[1]) * vy) / L2))
    return math.hypot(p[0] - a[0] - u * vx, p[1] - a[1] - u * vy)
close = []
slots = [h for h in holes if h[4] is None]
vs = [h for h in holes if h[4] is not None]
for s in slots:
    for v in vs:
        if abs(v[0][0] - s[0][0]) > 4 or abs(v[0][1] - s[0][1]) > 4:
            continue
        d = segd(v[0], s[0], s[1]) - v[2] - s[2]
        if d < 0.25:
            close.append((round(d, 3), s[3], v[3], round(v[0][0], 3), round(v[0][1], 3)))
close.sort()
print("via hole to pad hole / slot under 0.25 mm: %d" % len(close))
for c in close[:14]:
    print("   %.3f mm  %s  <->  %s at (%.3f, %.3f)" % c)
print("pads with negative mask margin:", dict(neg) or "none")
print("vias inside SMD pads, by part value:", dict(vip.most_common(12)) or "none")
for arg in sys.argv[2:]:
    x, y = (float(v) for v in arg.split(","))
    pt = pcbnew.VECTOR2I(FromMM(x), FromMM(y))
    print("at %s:" % arg)
    for fp in b.GetFootprints():
        for p in fp.Pads():
            if p.HitTest(pt, FromMM(0.4)):
                print("   pad %s.%s [%s] %s" % (fp.GetReference(), p.GetNumber(), p.GetNetname(), fp.GetValue()[:20]))
    for t in b.GetTracks():
        if t.HitTest(pt, FromMM(0.3)):
            print("   %s [%s] %s w %.2f" % (t.GetClass(), t.GetNetname(), b.GetLayerName(t.GetLayer()), ToMM(t.GetWidth()) if t.Type() != pcbnew.PCB_VIA_T else ToMM(t.GetWidth(pcbnew.F_Cu))))
    for z in b.Zones():
        for l in z.GetLayerSet().Seq():
            if not z.GetIsRuleArea() and z.HitTestFilledArea(l, pt, FromMM(0.2)):
                print("   zone fill [%s] on %s" % (z.GetNetname(), b.GetLayerName(l)))
