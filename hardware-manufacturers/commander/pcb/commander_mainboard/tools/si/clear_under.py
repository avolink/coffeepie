"""clear_under.py SRC DST NETREGEX REF [REF ...]   (KiCad's Python)
Takes off the tracks / vias of the nets matching NETREGEX that come nearer than 0.13 mm (via holes 0.21) to a pad of
another net on the parts REF - copper left behind where parts were set down anew."""
import math, re, sys
import pcbnew
from pcbnew import ToMM
b = pcbnew.LoadBoard(sys.argv[1]); rx = re.compile(sys.argv[3]); refs = sys.argv[4:]
cu = [int(l) for l in b.GetEnabledLayers().CuStack()]
pads = []
for r in refs:
    fp = b.FindFootprintByReference(r)
    for p in fp.Pads():
        bb = p.GetBoundingBox()
        ls = cu if p.HasHole() else [l for l in (pcbnew.F_Cu, pcbnew.B_Cu) if p.IsOnLayer(l)]
        pads.append((p.GetNetname(), ls, (ToMM(bb.GetLeft()), ToMM(bb.GetTop()), ToMM(bb.GetRight()), ToMM(bb.GetBottom()))))
def rd(r, x, y):
    return math.hypot(max(r[0] - x, 0, x - r[2]), max(r[1] - y, 0, y - r[3]))
gone = []
for t in b.GetTracks():
    n = t.GetNetname()
    if not rx.fullmatch(n):
        continue
    if t.Type() == pcbnew.PCB_VIA_T:
        x, y = ToMM(t.GetPosition().x), ToMM(t.GetPosition().y)
        rad, hr = ToMM(t.GetWidth(pcbnew.F_Cu)) / 2, ToMM(t.GetDrillValue()) / 2
        if any(pn != n and (rd(r, x, y) - rad < 0.13 or rd(r, x, y) - hr < 0.21) for pn, ls, r in pads):
            gone.append(t)
    else:
        a, c = t.GetStart(), t.GetEnd(); w = ToMM(t.GetWidth()) / 2
        k = max(1, int(math.hypot(ToMM(c.x - a.x), ToMM(c.y - a.y)) / 0.02))
        for pn, ls, r in pads:
            if pn == n or int(t.GetLayer()) not in ls:
                continue
            if any(rd(r, ToMM(a.x) + ToMM(c.x - a.x) * i / k, ToMM(a.y) + ToMM(c.y - a.y) * i / k) - w < 0.13 for i in range(k + 1)):
                gone.append(t); break
c = {}
for t in gone:
    c[t.GetNetname()] = c.get(t.GetNetname(), 0) + 1
for t in gone:
    b.Remove(t)
pcbnew.SaveBoard(sys.argv[2], b)
print("taken off under", ",".join(refs), ":", c)
