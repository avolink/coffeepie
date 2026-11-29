"""ballvia.py SRC DST REF.PAD [REF.PAD ...] [--reach 1.2] [--dry]      (KiCad's Python)
Grounds a pad that has no way to its net on its own layer: looks for the nearest spot where a through via
(0.25 / 0.15 mm) keeps the hole clearance to every other net's copper on EVERY layer and lands on a filled zone of
the pad's net, and for a track on the pad's layer from the pad to that spot (0.09 mm, 0.09 mm clear).  Adds both."""
import heapq, math, sys
import numpy as np
import pcbnew
from pcbnew import FromMM, ToMM, VECTOR2I
a = sys.argv
b = pcbnew.LoadBoard(a[1]); dst = a[2]
targets = [t for t in a[3:] if "." in t and not t.startswith("--") and not t.replace(".", "").isdigit()]
REACH = float(a[a.index("--reach") + 1]) if "--reach" in a else 1.2
VD, VH, W, CL = 0.25, 0.15, 0.09, 0.09
HCL = ToMM(b.GetDesignSettings().m_HoleClearance) + 0.005
H2H = 0.25
G = 0.0125
cu = [int(l) for l in b.GetEnabledLayers().CuStack()]
tracks = list(b.GetTracks())
pads = [p for fp in b.GetFootprints() for p in fp.Pads()]
pcbnew.ZONE_FILLER(b).Fill(b.Zones())


def grids(cx, cy, R):
    n = int(2 * R / G) + 1
    xs = cx - R + np.arange(n) * G; ys = cy - R + np.arange(n) * G
    return xs[None, :], ys[:, None], n


def seg_d(xs, ys, ax, ay, bx, by):
    vx, vy = bx - ax, by - ay; ll = vx * vx + vy * vy
    t = np.clip(((xs - ax) * vx + (ys - ay) * vy) / ll, 0, 1) if ll > 0 else 0.0
    return np.hypot(xs - ax - t * vx, ys - ay - t * vy)


def rect_d(xs, ys, r):
    return np.hypot(np.maximum(np.maximum(r[0] - xs, xs - r[2]), 0), np.maximum(np.maximum(r[1] - ys, ys - r[3]), 0))


done = []
for tg in targets:
    ref, num = tg.split(".")
    fp = b.FindFootprintByReference(ref)
    pad = next(p for p in fp.Pads() if p.GetNumber() == num)
    net = pad.GetNetname(); L = pcbnew.B_Cu if fp.IsFlipped() else pcbnew.F_Cu
    cx, cy = ToMM(pad.GetPosition().x), ToMM(pad.GetPosition().y)
    R = REACH + 0.6
    xs, ys, n = grids(cx, cy, R)
    via_ok = np.ones((n, n), bool)          # a via centre may stand here
    trk_ok = np.ones((n, n), bool)          # a track centre on layer L may run here
    for t in tracks:
        tn = t.GetNetname()
        if t.Type() == pcbnew.PCB_VIA_T:
            x, y = ToMM(t.GetPosition().x), ToMM(t.GetPosition().y)
            if abs(x - cx) > R + 1 or abs(y - cy) > R + 1:
                continue
            d = np.hypot(xs - x, ys - y); r = ToMM(t.GetWidth(pcbnew.F_Cu)) / 2; h = ToMM(t.GetDrillValue()) / 2
            via_ok &= d >= VH / 2 + h + H2H                      # hole to hole, own net too
            if tn != net:
                via_ok &= d - r >= max(VH / 2 + HCL, VD / 2 + CL)
                via_ok &= d - h >= VD / 2 + HCL
                trk_ok &= (d - r >= W / 2 + CL) & (d - h >= W / 2 + HCL)
            continue
        if tn == net:
            continue
        s, e = t.GetStart(), t.GetEnd()
        ax, ay, bx, by = ToMM(s.x), ToMM(s.y), ToMM(e.x), ToMM(e.y)
        if max(ax, bx) < cx - R - 1 or min(ax, bx) > cx + R + 1 or max(ay, by) < cy - R - 1 or min(ay, by) > cy + R + 1:
            continue
        d = seg_d(xs, ys, ax, ay, bx, by) - ToMM(t.GetWidth()) / 2
        via_ok &= d >= max(VH / 2 + HCL, VD / 2 + CL)
        if int(t.GetLayer()) == L:
            trk_ok &= d >= W / 2 + CL
    for p in pads:
        if p is pad:
            continue
        bb = p.GetBoundingBox(); r = (ToMM(bb.GetLeft()), ToMM(bb.GetTop()), ToMM(bb.GetRight()), ToMM(bb.GetBottom()))
        if r[2] < cx - R - 1 or r[0] > cx + R + 1 or r[3] < cy - R - 1 or r[1] > cy + R + 1:
            continue
        if p.GetNetname() == net:
            continue
        on_l = p.HasHole() or p.IsOnLayer(L)
        if p.GetShape(L if p.IsOnLayer(L) else (pcbnew.F_Cu if p.IsOnLayer(pcbnew.F_Cu) else pcbnew.B_Cu)) == pcbnew.PAD_SHAPE_CIRCLE:
            d = np.hypot(xs - (r[0] + r[2]) / 2, ys - (r[1] + r[3]) / 2) - (r[2] - r[0]) / 2
        else:
            d = rect_d(xs, ys, r)
        via_ok &= d >= max(VH / 2 + HCL, VD / 2 + CL)
        if on_l:
            trk_ok &= d >= W / 2 + CL
    # a via must land on a filled zone of the net (any layer)
    zl = [(z, l) for z in b.Zones() if z.GetNetname() == net and not z.GetIsRuleArea() for l in cu if z.IsOnLayer(l)]
    # Dijkstra over the track grid from the pad
    i0, j0 = int(round(R / G)), int(round(R / G))
    dist = np.full((n, n), 1e9); dist[j0, i0] = 0; prev = {}
    pr = ToMM(pad.GetSize(L).x) / 2
    own = np.hypot(xs - cx, ys - cy) <= pr           # inside the own pad everything goes
    pq = [(0.0, j0, i0)]
    while pq:
        d0, j, i = heapq.heappop(pq)
        if d0 > dist[j, i] or d0 > REACH + 0.3:
            continue
        for dj, di, c in ((1, 0, 1), (-1, 0, 1), (0, 1, 1), (0, -1, 1), (1, 1, 1.4142), (1, -1, 1.4142), (-1, 1, 1.4142), (-1, -1, 1.4142)):
            jj, ii = j + dj, i + di
            if 0 <= jj < n and 0 <= ii < n and (trk_ok[jj, ii] or own[jj, ii]) and d0 + c * G < dist[jj, ii]:
                dist[jj, ii] = d0 + c * G; prev[(jj, ii)] = (j, i); heapq.heappush(pq, (d0 + c * G, jj, ii))
    cand = np.argwhere(via_ok & (dist < REACH))
    cand = sorted(((dist[j, i], j, i) for j, i in cand))
    best = None
    for d0, j, i in cand:
        x, y = float(xs[0, i]), float(ys[j, 0])
        pos = VECTOR2I(FromMM(x), FromMM(y))
        lays = [str(b.GetStandardLayerName(l)) for z, l in zl if z.HitTestFilledArea(l, pos, FromMM(0.02))]
        if lays:
            best = (d0, j, i, x, y, lays); break
    print("%s (%s) at (%.3f, %.3f): track cells reachable %d, via spots %d" % (tg, net, cx, cy, int((dist < REACH).sum()), len(cand)), end="")
    if not best and "--why" in a:
        print()
        reach = dist < REACH
        # (a) copper of the same net on this layer that the track can touch
        tgt = np.zeros((n, n), bool); what = {}
        b.BuildConnectivity()
        mine = {q.m_Uuid.AsString() for q in b.GetConnectivity().GetConnectedItems(pad, 0)}   # the pad's own island
        for t in tracks:
            if t.GetNetname() != net or t.m_Uuid.AsString() in mine:
                continue
            if t.Type() == pcbnew.PCB_VIA_T:
                x, y = ToMM(t.GetPosition().x), ToMM(t.GetPosition().y)
                if abs(x - cx) < R and abs(y - cy) < R:
                    tgt |= np.hypot(xs - x, ys - y) <= ToMM(t.GetWidth(pcbnew.F_Cu)) / 2
            elif int(t.GetLayer()) == L:
                s, e = t.GetStart(), t.GetEnd()
                tgt |= seg_d(xs, ys, ToMM(s.x), ToMM(s.y), ToMM(e.x), ToMM(e.y)) <= ToMM(t.GetWidth()) / 2
        for p in pads:
            if p is not pad and p.GetNetname() == net and (p.HasHole() or p.IsOnLayer(L)) and p.m_Uuid.AsString() not in mine:
                bb = p.GetBoundingBox(); r = (ToMM(bb.GetLeft()), ToMM(bb.GetTop()), ToMM(bb.GetRight()), ToMM(bb.GetBottom()))
                if not (r[2] < cx - R or r[0] > cx + R or r[3] < cy - R or r[1] > cy + R):
                    tgt |= np.hypot(xs - (r[0] + r[2]) / 2, ys - (r[1] + r[3]) / 2) <= (r[2] - r[0]) / 2
        hit = np.argwhere(tgt & reach)
        if len(hit):
            dmin, j, i = min((dist[j, i], j, i) for j, i in hit)
            print("   same-net copper on this layer reachable: %.2f mm of track to (%.3f, %.3f)" % (dmin, xs[0, i], ys[j, 0]))
            if "--link" in a:
                path = [(j, i)]
                while path[-1] in prev:
                    path.append(prev[path[-1]])
                path.reverse()
                pts = [(float(xs[0, q[1]]), float(ys[q[0], 0])) for q in path]; pts[0] = (cx, cy)
                simp = [pts[0]]
                for k in range(1, len(pts) - 1):
                    ax, ay = simp[-1]; bx, by = pts[k]; ex, ey = pts[k + 1]
                    if abs((bx - ax) * (ey - by) - (by - ay) * (ex - bx)) > 1e-9:
                        simp.append(pts[k])
                simp.append(pts[-1])
                done.append((net, L, simp, None, None))
        else:
            print("   no same-net copper on this layer within the track's reach; reach box x %.2f-%.2f y %.2f-%.2f" % (
                xs[0, np.argwhere(reach)[:, 1].min()], xs[0, np.argwhere(reach)[:, 1].max()], ys[np.argwhere(reach)[:, 0].min(), 0], ys[np.argwhere(reach)[:, 0].max(), 0]))
        # (b) the reachable spots with the fewest other nets in a via's way
        if "--link" in a and len(hit):
            continue
        rows = []
        near = []
        for t in tracks:
            q = t.GetPosition() if t.Type() == pcbnew.PCB_VIA_T else t.GetStart()
            e = t.GetPosition() if t.Type() == pcbnew.PCB_VIA_T else t.GetEnd()
            if min(ToMM(q.x), ToMM(e.x)) < cx + R + 1 and max(ToMM(q.x), ToMM(e.x)) > cx - R - 1 and min(ToMM(q.y), ToMM(e.y)) < cy + R + 1 and max(ToMM(q.y), ToMM(e.y)) > cy - R - 1:
                near.append(t)
        for j, i in np.argwhere(reach)[::5]:
            x, y = float(xs[0, i]), float(ys[j, 0]); blk = {}
            for t in near:
                tn = t.GetNetname()
                if t.Type() == pcbnew.PCB_VIA_T:
                    vx, vy = ToMM(t.GetPosition().x), ToMM(t.GetPosition().y)
                    d = math.hypot(vx - x, vy - y)
                    if d < 0.9 and (d < VH / 2 + ToMM(t.GetDrillValue()) / 2 + H2H or (tn != net and d - ToMM(t.GetWidth(pcbnew.F_Cu)) / 2 < VH / 2 + HCL)):
                        blk[tn + "/via"] = 1
                elif tn != net:
                    s, e = t.GetStart(), t.GetEnd()
                    ax, ay, bx, by = ToMM(s.x), ToMM(s.y), ToMM(e.x), ToMM(e.y)
                    if min(ax, bx) - 0.5 < x < max(ax, bx) + 0.5 and min(ay, by) - 0.5 < y < max(ay, by) + 0.5:
                        vx, vy = bx - ax, by - ay; ll = vx * vx + vy * vy
                        tt = max(0, min(1, ((x - ax) * vx + (y - ay) * vy) / ll)) if ll else 0
                        if math.hypot(x - ax - tt * vx, y - ay - tt * vy) - ToMM(t.GetWidth()) / 2 < VH / 2 + HCL:
                            blk[tn + "/" + str(b.GetStandardLayerName(t.GetLayer()))] = 1
            rows.append((len(blk), round(float(dist[j, i]), 2), round(x, 3), round(y, 3), sorted(blk)))
        rows.sort()
        for r_ in rows[:4]:
            print("   via at (%.3f, %.3f), %.2f mm of track: %d in its way: %s" % (r_[2], r_[3], r_[1], r_[0], " ".join(r_[4])[:230]))
        continue
    if not best:
        print("  -> NO spot within %.1f mm" % REACH); continue
    d0, j, i, x, y, lays = best
    print("  -> via at (%.3f, %.3f), %.2f mm of track, lands on %s" % (x, y, d0, ",".join(sorted(set(lays)))))
    path = [(j, i)]
    while path[-1] in prev:
        path.append(prev[path[-1]])
    path.reverse()
    pts = [(float(xs[0, q[1]]), float(ys[q[0], 0])) for q in path]
    pts[0] = (cx, cy)
    # merge collinear steps
    simp = [pts[0]]
    for k in range(1, len(pts) - 1):
        ax, ay = simp[-1]; bx, by = pts[k]; ex, ey = pts[k + 1]
        if abs((bx - ax) * (ey - by) - (by - ay) * (ex - bx)) > 1e-9:
            simp.append(pts[k])
    simp.append(pts[-1])
    done.append((net, L, simp, x, y))
if "--dry" not in a:
    for net, L, simp, x, y in done:
        ni = b.FindNet(net)
        for p, q in zip(simp[:-1], simp[1:]):
            t = pcbnew.PCB_TRACK(b); t.SetStart(VECTOR2I(FromMM(p[0]), FromMM(p[1]))); t.SetEnd(VECTOR2I(FromMM(q[0]), FromMM(q[1])))
            t.SetWidth(FromMM(W)); t.SetLayer(L); t.SetNet(ni); b.Add(t)
        if x is None:
            continue
        v = pcbnew.PCB_VIA(b); v.SetPosition(VECTOR2I(FromMM(x), FromMM(y))); v.SetViaType(pcbnew.VIATYPE_THROUGH)
        v.SetWidth(pcbnew.F_Cu, FromMM(VD)); v.SetDrill(FromMM(VH)); v.SetLayerPair(pcbnew.F_Cu, pcbnew.B_Cu); v.SetNet(ni); b.Add(v)
    pcbnew.ZONE_FILLER(b).Fill(b.Zones())
    pcbnew.SaveBoard(dst, b)
    print("saved", dst, "with", len(done), "pads grounded")
