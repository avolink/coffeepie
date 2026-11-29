"""rj45_swap.py SRC DST LIBDIR        (KiCad's Python)
Mainboard: J12 becomes the sunk HCTL HC-RJ45-055-4 on the BOTTOM face, the outline round it is redrawn, the Bob Smith
resistors get their series capacitors (new parts C651..C654, nets BS0..BS3) and move to the top face, C400 / R400
make room for the left shield tab.  The copper of the line side round the jack is taken off: it is laid again by the
router afterwards (pf_route with the head config)."""
import math, sys
import pcbnew
from pcbnew import FromMM, ToMM, VECTOR2I

src, dst, libdir = sys.argv[1:4]
b = pcbnew.LoadBoard(src)
XC, YP = 60.0, 61.65            # centre line, line of the locating posts (front face at YP - 12.55 = 49.10)
P = lambda x, y: VECTOR2I(FromMM(x), FromMM(y))
xy = lambda v: (round(ToMM(v.x), 3), round(ToMM(v.y), 3))


def net(name):
    n = b.FindNet(name)
    if n is None:
        n = pcbnew.NETINFO_ITEM(b, name); b.Add(n)
    return n


# ---------------------------------------------------------------- 1 copper of the line side round the jack goes
gone = []
for t in b.GetTracks():
    n = t.GetNetname()
    via = t.Type() == pcbnew.PCB_VIA_T
    if n.startswith("PHY_MDI") or n in ("BS", "CHASSIS"):
        gone.append(t)
    elif n.startswith("TR") and n.endswith("_48V"):
        if via:
            x, y = xy(t.GetPosition())
            if 56.0 < x < 64.6 and 60.4 < y < 64.0:          # the two vias that stand in the new pad field
                gone.append(t)
        elif t.GetLayerName() in ("B.Cu", "F.Cu"):
            a, c = xy(t.GetStart()), xy(t.GetEnd())
            if all(53.0 < q[0] < 70.0 and 59.0 < q[1] < 68.3 for q in (a, c)):
                gone.append(t)
print("copper pieces taken off:", len(gone))
for t in gone:
    b.Remove(t)

# ---------------------------------------------------------------- 2 the jack
old = b.FindFootprintByReference("J12")
nets_old = {p.GetNumber(): p.GetNetname() for p in old.Pads()}
new = pcbnew.FootprintLoad(libdir, "RJ45_HCTL_HC-RJ45-055-4_Sunk")
new.SetReference("J12"); new.SetValue(old.GetValue()); new.SetPath(old.GetPath())
b.Add(new)
new.SetPosition(P(XC, YP))
new.Flip(new.GetPosition(), pcbnew.FLIP_DIRECTION_LEFT_RIGHT)
ok = False
for rot in (0, 180, 90, 270):
    new.SetOrientationDegrees(rot)
    pp = {p.GetNumber(): p for p in new.Pads() if p.GetNumber().isdigit()}
    x1, y1 = xy(pp["1"].GetPosition())
    if abs(x1 - (XC - 3.57)) < 0.01 and abs(y1 - (YP + 0.60)) < 0.01:
        ok = True; break
print("J12 on", "B" if new.IsFlipped() else "F", "rot", rot, "ok" if ok else "NOT PLACED AS PLANNED", "pad 1 at", (x1, y1))
for p in new.Pads():
    if p.GetNumber() in nets_old and nets_old[p.GetNumber()]:
        p.SetNet(net(nets_old[p.GetNumber()]))
b.Remove(old)
# left shield tab: its pad is narrowed towards the micro-HDMI's ground shell pad (copper x 50.85 .. 52.70)
for p in new.Pads():
    if p.GetNumber() == "SH" and ToMM(p.GetPosition().x) < XC:
        for sign in (1, -1):
            for L in (pcbnew.F_Cu,):
                p.SetSize(L, VECTOR2I(FromMM(1.85), FromMM(4.3)))
                p.SetOffset(L, VECTOR2I(FromMM(0.275 * sign), 0))
            bb = p.GetBoundingBox()
            if abs(ToMM(bb.GetLeft()) - 50.85) < 0.03:
                break
        print("left tab pad copper x %.2f .. %.2f, y %.2f .. %.2f" % (ToMM(bb.GetLeft()), ToMM(bb.GetRight()), ToMM(bb.GetTop()), ToMM(bb.GetBottom())))
print("J12 pads:", " ".join("%s(%.2f,%.2f)%s" % (p.GetNumber() or "-", *xy(p.GetPosition()), p.GetNetname()[-8:]) for p in new.Pads()))

# ---------------------------------------------------------------- 3 Bob Smith: series capacitors, parts to the top face
proto = next(f for f in b.GetFootprints() if f.GetFPID().GetLibItemName().wx_str() == "C_0402_1005Metric" and not f.IsFlipped())
chains = [("R9", "C651", "TR0_48V", "BS0", 55.9), ("R17", "C652", "TR1_48V", "BS1", 59.3),
          ("R22", "C653", "TR2_48V", "BS2", 61.7), ("R23", "C654", "TR3_48V", "BS3", 64.45)]
for rref, cref, tr, bs, x in chains:
    r = b.FindFootprintByReference(rref)
    if r.IsFlipped():
        r.SetLayerAndFlip(pcbnew.F_Cu)
    r.SetPosition(P(x, 64.20)); r.SetOrientationDegrees(90)
    for p in r.Pads():
        if p.GetNumber() == "1":
            p.SetNet(net(tr))
        elif p.GetNumber() == "2":
            p.SetNet(net(bs))
    dup = proto.Duplicate(False)                   # Duplicate() gives new ids (a plain copy keeps the placed part's)
    c = dup.Cast() if hasattr(dup, "Cast") else pcbnew.Cast_to_FOOTPRINT(dup)
    assert c.m_Uuid.AsString() != proto.m_Uuid.AsString() and all(p.m_Uuid.AsString() != q.m_Uuid.AsString() for p, q in zip(c.Pads(), proto.Pads()))
    c.SetReference(cref); c.SetValue("10nF_100V_0402")
    b.Add(c)
    c.SetPosition(P(x, 61.85)); c.SetOrientationDegrees(90)
    for p in c.Pads():
        if p.GetNumber() == "1":
            p.SetNet(net(bs))
        elif p.GetNumber() == "2":
            p.SetNet(net("BS"))
        else:
            p.SetNet(net(""))
    print(rref, [(p.GetNumber(), xy(p.GetPosition()), p.GetNetname()) for p in r.Pads() if p.GetNumber()],
          cref, [(p.GetNumber(), xy(p.GetPosition()), p.GetNetname()) for p in c.Pads() if p.GetNumber()])

# ---------------------------------------------------------------- 4 room for the left tab
c60 = b.FindFootprintByReference("C60")       # 0.25 mm away from the jack's rear corner (its pad ended on the body line)
c60.SetPosition(P(51.45, 63.40))
print("C60", [(p.GetNumber(), xy(p.GetPosition()), p.GetNetname()) for p in c60.Pads() if p.GetNumber()])
for ref in ("C400", "R400"):               # stay where they are: C400's chassis pad meets the tab pad (same net)
    f = b.FindFootprintByReference(ref)
    print(ref, [(p.GetNumber(), xy(p.GetPosition()), p.GetNetname()) for p in f.Pads() if p.GetNumber()])

# ---------------------------------------------------------------- 5 the outline
edge = [d for d in b.GetDrawings() if d.GetLayer() == pcbnew.Edge_Cuts]
width = edge[0].GetWidth()
rm = 0
for d in edge:
    bb = d.GetBoundingBox(); r = (ToMM(bb.GetLeft()), ToMM(bb.GetTop()), ToMM(bb.GetRight()), ToMM(bb.GetBottom()))
    if r[0] > 50.9 and r[2] < 70.1 and r[1] > 50.3 and r[3] < 62.1:
        b.Remove(d); rm += 1
    elif d.GetShape() == pcbnew.SHAPE_T_SEGMENT:
        s, e = xy(d.GetStart()), xy(d.GetEnd())
        for a, c, setter in ((s, e, d.SetEnd), (e, s, d.SetStart)):
            if a == (41.0, 50.4) and c == (51.0, 50.4):
                setter(P(52.25, 50.4))
            if c == (70.0, 56.8) and abs(a[0] - 70.0) < 1e-6 and a[1] > 60:
                (d.SetStart if setter is d.SetEnd else d.SetEnd)(P(70.0, 53.5)) if False else None
        if s == (70.0, 56.8):
            d.SetStart(P(70.0, 52.7))
        if e == (70.0, 56.8):
            d.SetEnd(P(70.0, 52.7))


def seg(a, c):
    s = pcbnew.PCB_SHAPE(b); s.SetShape(pcbnew.SHAPE_T_SEGMENT); s.SetStart(P(*a)); s.SetEnd(P(*c))
    s.SetLayer(pcbnew.Edge_Cuts); s.SetWidth(width); b.Add(s)


def arc(a, c, ctr):
    r = math.hypot(a[0] - ctr[0], a[1] - ctr[1])
    mx, my = (a[0] + c[0]) / 2 - ctr[0], (a[1] + c[1]) / 2 - ctr[1]
    k = r / math.hypot(mx, my)
    s = pcbnew.PCB_SHAPE(b); s.SetShape(pcbnew.SHAPE_T_ARC)
    s.SetArcGeometry(P(*a), P(ctr[0] + mx * k, ctr[1] + my * k), P(*c))
    s.SetLayer(pcbnew.Edge_Cuts); s.SetWidth(width); b.Add(s)


arc((52.25, 50.4), (53.25, 51.4), (52.25, 51.4))
seg((53.25, 51.4), (53.25, 58.85))
arc((53.25, 58.85), (53.75, 59.35), (53.75, 58.85))
seg((53.75, 59.35), (66.25, 59.35))
arc((66.25, 59.35), (66.75, 58.85), (66.25, 58.85))
seg((66.75, 58.85), (66.75, 53.2))
arc((66.75, 53.2), (67.75, 52.2), (67.75, 53.2))
seg((67.75, 52.2), (69.5, 52.2))
arc((69.5, 52.2), (70.0, 52.7), (69.5, 52.7))
ps = pcbnew.SHAPE_POLY_SET()
closed = b.GetBoardPolygonOutlines(ps, True)
print("outline: %d old items removed, closed: %s, outlines %d" % (rm, closed, ps.OutlineCount()))

# ---------------------------------------------------------------- 6 no ground plane within 2 mm of the new pads
ref_zone = next(z for z in b.Zones() if z.GetIsRuleArea() and z.GetZoneName().startswith("line area 2"))
z = pcbnew.ZONE(ref_zone)
z.SetZoneName("line area jack + 2 mm (no ground plane)")
o = z.Outline(); o.RemoveAllContours(); o.NewOutline()
for q in ((51.5, 58.5), (69.0, 58.5), (69.0, 60.2), (51.5, 60.2)):
    o.Append(FromMM(q[0]), FromMM(q[1]))
b.Add(z)
print("rule area added on", [str(b.GetStandardLayerName(l)) for l in b.GetEnabledLayers().CuStack() if z.IsOnLayer(l)])

pcbnew.ZONE_FILLER(b).Fill(b.Zones())
pcbnew.SaveBoard(dst, b)
print("saved", dst)
