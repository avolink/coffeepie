"""stretch.py SRC DST YC D - cut the board along y=YC and move everything below it down by D mm.

Footprints and vias move by their centre.  A track whose one end moves and other does not is split at the cut and
gets a vertical piece of length D, so every connection survives.  Zone outlines, board outline and drawings are
stretched point by point (points below the cut move).  Zones are refilled afterwards by DRC --refill-zones."""
import sys, pcbnew
from pcbnew import FromMM, ToMM, VECTOR2I
src, dst, yc_mm, d_mm = sys.argv[1], sys.argv[2], float(sys.argv[3]), float(sys.argv[4])
b = pcbnew.LoadBoard(src)
YC, D = FromMM(yc_mm), FromMM(d_mm)
DV = VECTOR2I(0, D)
below = lambda p: p.y > YC

# 1. decide footprints / vias first, and remember which pad / via positions move (for track-end association)
moved_pts, fixed_pts = [], []        # (position, radius) of pads / vias
fps = list(b.GetFootprints())
fmove = {}
for f in fps:
    fmove[f.GetReference() + "@" + str(f.GetPosition().x)] = below(f.GetPosition())
for f in fps:
    mv = fmove[f.GetReference() + "@" + str(f.GetPosition().x)]
    for p in f.Pads():
        r = max(p.GetSize(pcbnew.F_Cu).x, p.GetSize(pcbnew.F_Cu).y) // 2
        (moved_pts if mv else fixed_pts).append((VECTOR2I(p.GetPosition()), r, p, p.GetNetCode()))
tracks = list(b.GetTracks())
for t in tracks:
    if t.Type() == pcbnew.PCB_VIA_T:
        (moved_pts if below(t.GetPosition()) else fixed_pts).append((VECTOR2I(t.GetPosition()), t.GetWidth(pcbnew.F_Cu) // 2, 1, t.GetNetCode()))

CELL = FromMM(1.0)
grid = {}
for flag, lst in ((True, moved_pts), (False, fixed_pts)):
    for q, r, kind, net in lst:
        for gx in range((q.x - r) // CELL, (q.x + r) // CELL + 1):
            for gy in range((q.y - r) // CELL, (q.y + r) // CELL + 1):
                grid.setdefault((gx, gy), []).append((q, r, flag, kind, net))

def owner_move(pt, net):
    """True / False if pt sits on a pad or via OF THE SAME NET (a pad wins over a via, then the closest), else None."""
    best = None
    for q, r, flag, kind, nc in grid.get((pt.x // CELL, pt.y // CELL), ()):
        if nc != net:
            continue
        if kind == 1:
            hit = (q.x - pt.x) ** 2 + (q.y - pt.y) ** 2 <= r * r
        else:
            hit = kind.HitTest(pt, 0)                  # the pad's real shape
        if hit:
            k = (0 if kind != 1 else 1, (q.x - pt.x) ** 2 + (q.y - pt.y) ** 2)
            if best is None or k < best[0]: best = (k, flag)
    return None if best is None else best[1]

def decide(pt, net):
    o = owner_move(pt, net)
    return below(pt) if o is None else o

# 2. tracks (decisions taken on the ORIGINAL geometry, before anything moves)
plan = []
for t in tracks:
    if t.Type() == pcbnew.PCB_VIA_T:
        continue
    nc = t.GetNetCode()
    kind = "arc" if t.Type() == pcbnew.PCB_ARC_T else "seg"
    plan.append((kind, t, decide(t.GetStart(), nc), decide(t.GetEnd(), nc)))

# vias that sit inside a pad of their own net which stays put: they move with the rest below the cut, so bridge them
# back to the pad with a vertical piece on the pad's copper layer
via_bridges = []
for t in tracks:
    if t.Type() != pcbnew.PCB_VIA_T or not below(t.GetPosition()):
        continue
    q = VECTOR2I(t.GetPosition())
    for item in grid.get((q.x // CELL, q.y // CELL), ()):
        qq, r, flag, kind, nc = item
        if kind != 1 and not flag and nc == t.GetNetCode() and kind.HitTest(q, 0):
            lay = kind.GetLayerSet().CuStack()[0]
            via_bridges.append((q, lay, t.GetNet()))
            break

for f in fps:
    if fmove[f.GetReference() + "@" + str(f.GetPosition().x)]:
        f.Move(DV)
for q, lay, net in via_bridges:
    n = pcbnew.PCB_TRACK(b)
    n.SetLayer(lay); n.SetWidth(FromMM(0.15)); n.SetNet(net)
    n.SetStart(q); n.SetEnd(q + DV)
    b.Add(n)
print("vias in fixed pads bridged:", len(via_bridges))
for t in tracks:
    if t.Type() == pcbnew.PCB_VIA_T and below(t.GetPosition()):
        t.Move(DV)

split = slanted = arcbad = 0
for kind, t, ms, me in plan:
    if ms and me:
        t.Move(DV); continue
    if not ms and not me:
        continue
    if kind == "arc":
        arcbad += 1; continue
    s, e = VECTOR2I(t.GetStart()), VECTOR2I(t.GetEnd())
    up, dn = (s, e) if me else (e, s)            # up = fixed end, dn = moving end (original coordinates)
    if (up.y - YC) * (dn.y - YC) <= 0 and up.y != dn.y:
        x = up.x + (dn.x - up.x) * (YC - up.y) // (dn.y - up.y)
        c = VECTOR2I(int(x), YC)
        # fixed part: up -> c ; vertical: c -> c+D ; moved part: c+D -> dn+D
        if me:
            t.SetStart(up); t.SetEnd(c)
        else:
            t.SetStart(c); t.SetEnd(up)
        for a, z in ((c, c + DV), (c + DV, dn + DV)):
            if a.x == z.x and a.y == z.y:
                continue
            n = pcbnew.PCB_TRACK(b)
            n.SetLayer(t.GetLayer()); n.SetWidth(t.GetWidth()); n.SetNet(t.GetNet())
            n.SetStart(a); n.SetEnd(z)
            b.Add(n)
        split += 1
    else:
        # no crossing, but one end is held by an item on the other side: keep the track where its middle is and
        # bridge the odd end with a vertical piece of length D (the gap is the only thing between them)
        mid_below = (s.y + e.y) / 2 > YC
        if mid_below:
            t.Move(DV)
        odd = (s if ms != mid_below else e)          # the end whose holder decided differently
        a = odd + DV if mid_below else odd          # where the track end now is
        z = odd if mid_below else odd + DV          # where the holder now is
        n = pcbnew.PCB_TRACK(b)
        n.SetLayer(t.GetLayer()); n.SetWidth(t.GetWidth()); n.SetNet(t.GetNet())
        n.SetStart(a); n.SetEnd(z)
        b.Add(n)
        slanted += 1

def stretch_shape(sh):
    st = sh.GetShape()
    if st == pcbnew.SHAPE_T_POLY:
        poly = sh.GetPolyShape()
        for i in range(poly.TotalVertices()):
            v = poly.CVertex(i)
            if v.y > YC:
                poly.SetVertex(i, VECTOR2I(v.x, v.y + D))
        return
    if st == pcbnew.SHAPE_T_ARC:
        pts = [sh.GetStart(), sh.GetArcMid(), sh.GetEnd()]
        if all(below(p) for p in pts):
            sh.Move(DV)
        return
    if st in (pcbnew.SHAPE_T_CIRCLE, pcbnew.SHAPE_T_RECTANGLE) or True:
        s, e = VECTOR2I(sh.GetStart()), VECTOR2I(sh.GetEnd())
        if st == pcbnew.SHAPE_T_CIRCLE:
            if below(s): sh.Move(DV)
            return
        if below(s): sh.SetStart(s + DV)
        if below(e): sh.SetEnd(e + DV)

for dwg in list(b.GetDrawings()):
    if isinstance(dwg, pcbnew.PCB_SHAPE) or dwg.GetClass() == "PCB_SHAPE":
        stretch_shape(dwg.Cast() if hasattr(dwg, "Cast") else dwg)
    elif below(dwg.GetPosition()):
        dwg.Move(DV)

for z in b.Zones():
    o = z.Outline()
    for i in range(o.TotalVertices()):
        v = o.CVertex(i)
        if v.y > YC:
            o.SetVertex(i, VECTOR2I(v.x, v.y + D))
    z.UnFill()

b.Save(dst)
print("tracks split at the cut: %d, ends that followed a moved pad/via without crossing: %d, arcs left: %d" % (split, slanted, arcbad))
