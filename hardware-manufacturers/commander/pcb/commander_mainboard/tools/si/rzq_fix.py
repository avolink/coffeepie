"""rzq_fix.py SRC DST - after the ground via for U1.D2 took the old gate of DDR_RZQ on the top layer: turn R1 round
(its DDR_RZQ pad to the open side), ground its other pad at the new via, and lay DDR_RZQ below the via column."""
import sys
import pcbnew
from pcbnew import FromMM, ToMM, VECTOR2I
b = pcbnew.LoadBoard(sys.argv[1])
r1 = b.FindFootprintByReference("R1")
r1.SetOrientationDegrees(r1.GetOrientationDegrees() + 180)
p = {q.GetNumber(): q for q in r1.Pads()}
def box(q, g=0.0):
    bb = q.GetBoundingBox()
    return ToMM(bb.GetLeft()) - g, ToMM(bb.GetTop()) - g, ToMM(bb.GetRight()) + g, ToMM(bb.GetBottom()) + g
print("R1 pads now:", {k: (round(ToMM(q.GetPosition().x), 3), round(ToMM(q.GetPosition().y), 3), q.GetNetname(), [round(v, 2) for v in box(q)]) for k, q in p.items()})
rz = next(q for q in p.values() if q.GetNetname() == "DDR_RZQ"); gd = next(q for q in p.values() if q.GetNetname() == "GND")
x0, y0, x1, y1 = box(rz, 0.12)
gone = []
for t in b.GetTracks():
    if t.Type() != pcbnew.PCB_VIA_T and t.GetLayer() == pcbnew.F_Cu and t.GetNetname() == "GND":
        for e in (t.GetStart(), t.GetEnd()):
            if x0 <= ToMM(e.x) <= x1 and y0 <= ToMM(e.y) <= y1:
                gone.append(t); break
for t in gone:
    print("ground track piece taken off the DDR_RZQ pad: (%.3f, %.3f)-(%.3f, %.3f)" % (ToMM(t.GetStart().x), ToMM(t.GetStart().y), ToMM(t.GetEnd().x), ToMM(t.GetEnd().y)))
    b.Remove(t)
def track(net, pts, w=0.09):
    ni = b.FindNet(net)
    for a, c in zip(pts[:-1], pts[1:]):
        t = pcbnew.PCB_TRACK(b); t.SetStart(VECTOR2I(FromMM(a[0]), FromMM(a[1]))); t.SetEnd(VECTOR2I(FromMM(c[0]), FromMM(c[1])))
        t.SetWidth(FromMM(w)); t.SetLayer(pcbnew.F_Cu); t.SetNet(ni); b.Add(t)
gx, gy = ToMM(gd.GetPosition().x), ToMM(gd.GetPosition().y)
track("GND", [(50.725, 144.794), (gx, gy)])
rx, ry = ToMM(rz.GetPosition().x), ToMM(rz.GetPosition().y)
track("DDR_RZQ", [(49.700, 144.900), (50.300, 145.545), (50.950, 145.545), (rx - 0.08, ry + 0.10)])
pcbnew.ZONE_FILLER(b).Fill(b.Zones())
pcbnew.SaveBoard(sys.argv[2], b)
print("saved", sys.argv[2])
