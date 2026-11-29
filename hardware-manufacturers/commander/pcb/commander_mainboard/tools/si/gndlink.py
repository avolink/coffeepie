"""gndlink.py SRC DST REF.PAD [REF.PAD ...] [--w 0.09] [--reach 4.0] [--safe 0.005]   (KiCad's Python)
Joins a pad to other copper of its own net on the pad's own (outer) layer with one track, if a path with full
clearances exists within --reach mm (breadth-first search on a 0.025 mm grid, obstacle model of tune_z.py).
Targets: pads, tracks and vias of the same net that are not the listed pads themselves."""
import collections, math, os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
src, dst = sys.argv[1], sys.argv[2]
rest = sys.argv[3:]
def opt(name, default):
    return float(rest[rest.index(name) + 1]) if name in rest else default
W, REACH, SAFE_ = opt("--w", 0.09), opt("--reach", 4.0), opt("--safe", 0.005)
jobs = [a for i, a in enumerate(rest) if "." in a and not a.startswith("--") and (i == 0 or rest[i - 1] not in ("--w", "--reach", "--safe"))]
code = open(os.path.join(HERE, "tune_z.py"), encoding="utf-8").read().split("def chamfer(")[0]
plan_stub = os.path.join(HERE, "_empty_plan.json")
open(plan_stub, "w").write("[]")
sys.argv = [sys.argv[0], src, dst, plan_stub]
g = {"__name__": "obs", "__file__": os.path.join(HERE, "tune_z.py")}
exec(compile(code, "tune_z_head", "exec"), g)
g["SAFE"] = SAFE_
b, B, free, put, mk, nets = g["b"], g["B"], g["free"], g["put"], g["mk"], g["nets"]
pcbnew = g["pcbnew"]; ToMM, FromMM, VECTOR2I = g["ToMM"], g["FromMM"], g["VECTOR2I"]
grid, dist_o, net_cl, ISO, local_zones, keepouts, CELL = g["grid"], g["dist"], g["net_cl"], g["ISO"], g["local_zones"], g["keepouts"], g["CELL"]
HOLE_NPTH = 0.25
def free(layer, x, y, hw, net, cl, skip):
    """as tune_z.free, but copper of the same net is no obstacle (the link is meant to reach it)"""
    for o in grid.get((layer, int(x // CELL), int(y // CELL)), ()):
        if o.dead or o.net == net:
            continue
        if o.need is not None:
            need = o.need
        else:
            need = 2.0 if ISO.fullmatch(o.net or "") else max(cl, net_cl(o.net)) + SAFE_
        if dist_o(o, x, y) - hw < need:
            return False
    for z, zb, zn in local_zones.get(layer, ()):
        if zn == net:
            continue
        need = (2.0 if ISO.fullmatch(zn or "") else max(cl, net_cl(zn)) + SAFE_) + hw
        if zb[0] - need <= x <= zb[2] + need and zb[1] - need <= y <= zb[3] + need:
            if z.HitTestFilledArea(layer, VECTOR2I(FromMM(x), FromMM(y)), FromMM(need)):
                return False
    if keepouts:
        pt = VECTOR2I(FromMM(x), FromMM(y))
        for z in keepouts:
            if z.IsOnLayer(layer) and z.Outline().Contains(pt):
                return False
    return True
G = 0.025
added = 0
skip_pads = set()
for j in jobs:
    ref, num = j.split(".", 1)
    skip_pads.add((ref, num))
for j in jobs:
    ref, num = j.split(".", 1)
    fp = b.FindFootprintByReference(ref)
    pad = [p for p in fp.Pads() if p.GetNumber() == num][0]
    net = pad.GetNetname(); layer = pcbnew.B_Cu if fp.IsFlipped() else pcbnew.F_Cu
    pc = (ToMM(pad.GetPosition().x), ToMM(pad.GetPosition().y))
    bb = pad.GetBoundingBox()
    prect = (ToMM(bb.GetLeft()), ToMM(bb.GetTop()), ToMM(bb.GetRight()), ToMM(bb.GetBottom()))
    # targets: same-net copper on this layer (pads other than the floating ones, tracks, vias)
    targets = []
    for x in B.pads.get(net, []):
        if (x[0], x[1]) in skip_pads or not x[2].IsOnLayer(layer):
            continue
        q = (ToMM(x[2].GetPosition().x), ToMM(x[2].GetPosition().y))
        if math.dist(q, pc) <= REACH + 1:
            targets.append(("pad " + x[0] + "." + x[1], q, q, 0.08))
    for it in B.tracks.get(net, []):
        if it["kind"] == "s" and it["layer"] == layer:
            if min(math.dist(it["a"], pc), math.dist(it["b"], pc)) <= REACH + 1:
                targets.append(("track", it["a"], it["b"], 0.0))
        elif it["kind"] == "v" and math.dist(it["p"], pc) <= REACH + 1:
            targets.append(("via", it["p"], it["p"], 0.05))
    def tdist(x, y):
        best = (9e9, None)
        for name, a, c, r in targets:
            vx, vy = c[0] - a[0], c[1] - a[1]; L2 = vx * vx + vy * vy
            u = 0.0 if L2 == 0 else max(0.0, min(1.0, ((x - a[0]) * vx + (y - a[1]) * vy) / L2))
            d = math.hypot(x - a[0] - u * vx, y - a[1] - u * vy) - r
            if d < best[0]:
                best = (d, name)
        return best
    cl = g["net_cl"](net)
    n = int(REACH / G)
    start = (0, 0)
    prev = {start: None}
    dq = collections.deque([start]); goal = None
    def ok(i, jx):
        x, y = pc[0] + i * G, pc[1] + jx * G
        if prect[0] <= x <= prect[2] and prect[1] <= y <= prect[3]:
            return True
        return free(layer, x, y, W / 2, net, cl, ())
    while dq:
        cur = dq.popleft()
        x, y = pc[0] + cur[0] * G, pc[1] + cur[1] * G
        d, name = tdist(x, y)
        if d <= 0.0 and cur != start:
            goal = (cur, name); break
        for di, dj in ((1, 0), (-1, 0), (0, 1), (0, -1), (1, 1), (1, -1), (-1, 1), (-1, -1)):
            nx_, ny_ = cur[0] + di, cur[1] + dj
            if abs(nx_) > n or abs(ny_) > n or (nx_, ny_) in prev:
                continue
            if not ok(nx_, ny_):
                continue
            if di and dj and (not ok(cur[0] + di, cur[1]) or not ok(cur[0], cur[1] + dj)):
                continue
            prev[(nx_, ny_)] = cur; dq.append((nx_, ny_))
    if not goal:
        print("%s: no path on %s within %.1f mm (%d cells reached, %d targets)" % (j, b.GetLayerName(layer), REACH, len(prev), len(targets)))
        continue
    cells = []
    c = goal[0]
    while c is not None:
        cells.append(c); c = prev[c]
    cells.reverse()
    pts = [(pc[0] + i * G, pc[1] + jx * G) for i, jx in cells]
    # merge collinear steps
    simp = [pts[0]]
    for k in range(1, len(pts) - 1):
        a, m, c2 = simp[-1], pts[k], pts[k + 1]
        if abs((m[0] - a[0]) * (c2[1] - m[1]) - (m[1] - a[1]) * (c2[0] - m[0])) > 1e-9:
            simp.append(m)
    simp.append(pts[-1])
    L = sum(math.dist(simp[k], simp[k + 1]) for k in range(len(simp) - 1))
    for k in range(len(simp) - 1):
        t = pcbnew.PCB_TRACK(b); t.SetNet(nets[net]); t.SetLayer(layer); t.SetWidth(FromMM(W))
        t.SetStart(VECTOR2I(FromMM(simp[k][0]), FromMM(simp[k][1]))); t.SetEnd(VECTOR2I(FromMM(simp[k + 1][0]), FromMM(simp[k + 1][1]))); b.Add(t)
        put(layer, mk(simp[k], simp[k + 1], W / 2, net))
    added += 1
    print("%s: joined to %s with %.2f mm of track on %s (%d pieces)" % (j, goal[1], L, b.GetLayerName(layer), len(simp) - 1))
if added:
    pcbnew.ZONE_FILLER(b).Fill(b.Zones())
    pcbnew.SaveBoard(dst, b)
print("links added:", added)
