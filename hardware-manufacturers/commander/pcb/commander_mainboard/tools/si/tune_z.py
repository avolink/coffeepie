"""tune.py SRC DST PLAN.json [--amax 1.0] [--skip-layers In1.Cu,In3.Cu]   (KiCad's Python)

Skew tuning: adds delay to nets by turning straight track pieces on their signal path into serpentines.
PLAN: [{"net": NAME, "ps": delay to add}, ...]  (or {"alts": [NET, ...], "ps": x}: spread over those nets as room allows)
Rules: serpentine legs >= 3 track widths apart (centre to centre, at least 0.30 mm); every point of the new copper keeps
the board's clearances to everything else on its layer (other nets: net-class clearance + 0.02 mm; holes 0.20 mm; its
own net: one track width; board edge 0.25 mm); corners chamfered; layers with copper pours are not used.
Nothing is removed until every serpentine has been computed (KiCad's Python objects do not survive removals)."""
import collections, json, math, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cunet
import pcbnew
from pcbnew import FromMM, ToMM, VECTOR2I

src, dst, planf = sys.argv[1:4]
args = sys.argv[4:]
AMAX = float(args[args.index("--amax") + 1]) if "--amax" in args else 1.0
SAFE = 0.02
AMIN_OPT = float(args[args.index("--amin") + 1]) if "--amin" in args else None
MINSEG = float(args[args.index("--minseg") + 1]) if "--minseg" in args else 1.0
HOLE = 0.2
EDGE = 0.25
B = cunet.Board(src)
b = B.b
plan = json.load(open(planf, encoding="utf-8-sig"))
pro = json.load(open(os.path.splitext(src)[0] + ".kicad_pro", encoding="utf-8"))
CLS = {c["name"]: c for c in pro["net_settings"]["classes"]}
nets = b.GetNetsByName()
_ncl = {}
def net_cl(n):
    if n not in _ncl:
        try:
            cn = str(nets[n].GetNetClassName()).split(",")[0]
        except Exception:
            cn = "Default"
        _ncl[n] = float(CLS.get(cn, CLS.get("Default", {})).get("clearance", 0.1))
    return _ncl[n]

# layers that carry pours are not used for serpentines
import re
pour_layers = set()
local_zones = collections.defaultdict(list)     # small pours on signal layers: obstacles
_bb = b.GetBoardEdgesBoundingBox(); _barea = float(_bb.GetWidth()) * _bb.GetHeight()
for z in b.Zones():
    if not z.GetIsRuleArea():
        zb = z.GetBoundingBox()
        big = float(zb.GetWidth()) * zb.GetHeight() > 0.3 * _barea
        for l in z.GetLayerSet().Seq():
            if big:
                pour_layers.add(l)
            else:
                local_zones[l].append((z, (ToMM(zb.GetLeft()), ToMM(zb.GetTop()), ToMM(zb.GetRight()), ToMM(zb.GetBottom())), z.GetNetname()))
for _l, _zs in list(local_zones.items()):       # a layer with many supply corridors is a plane layer: not used
    if len(_zs) >= 5:
        pour_layers.add(_l)
ISO = re.compile(r"POE_(?!SEC$|SNUB$).*|TR._48V|PHY_MDI._[PN]|BS.?")      # beyond the isolation barrier: 2 mm
if "--skip-layers" in args:
    for nm in args[args.index("--skip-layers") + 1].split(","):
        pour_layers.add(b.GetLayerID(nm))
keepouts = [z for z in b.Zones() if z.GetIsRuleArea() and z.GetDoNotAllowTracks()]

# ---------------------------------------------------------------- obstacles, bucketed per layer
CELL = 1.0
grid = collections.defaultdict(list)        # (layer, ix, iy) -> [obs]
class O:
    __slots__ = ("a", "b", "r", "rect", "net", "need", "uid", "dead")
def put(layer, o):
    if o.rect:
        x0, y0, x1, y1 = o.rect
    else:
        x0, x1 = min(o.a[0], o.b[0]) - o.r, max(o.a[0], o.b[0]) + o.r
        y0, y1 = min(o.a[1], o.b[1]) - o.r, max(o.a[1], o.b[1]) + o.r
    pad_ = 0.6
    for ix in range(int((x0 - pad_) // CELL), int((x1 + pad_) // CELL) + 1):
        for iy in range(int((y0 - pad_) // CELL), int((y1 + pad_) // CELL) + 1):
            grid[(layer, ix, iy)].append(o)
def mk(a, c, r, net, need=None, uid=None, rect=None):
    o = O(); o.a, o.b, o.r, o.net, o.need, o.uid, o.rect, o.dead = a, c, r, net, need, uid, rect, False
    return o
byuid = {}
for net, items in B.tracks.items():
    for it in items:
        if it["kind"] == "s":
            o = mk(it["a"], it["b"], it["hw"], net, uid=it["u"]); put(it["layer"], o); byuid[it["u"]] = o
        else:
            for l in B.cu:
                if B.z[it["top"]] - 1e-9 <= B.z[l] <= B.z[it["bot"]] + 1e-9:
                    put(l, mk(it["p"], it["p"], it["r"], net))
                put(l, mk(it["p"], it["p"], ToMM(it["obj"].GetDrillValue()) / 2, "__hole__", need=HOLE))
for fp in b.GetFootprints():
    for p in fp.Pads():
        bb = p.GetBoundingBox()
        rect = (ToMM(bb.GetLeft()), ToMM(bb.GetTop()), ToMM(bb.GetRight()), ToMM(bb.GetBottom()))
        pc = (ToMM(p.GetPosition().x), ToMM(p.GetPosition().y))
        npth = p.GetAttribute() == pcbnew.PAD_ATTRIB_NPTH
        for l in B.cu:
            if p.IsOnLayer(l) and not npth:
                put(l, mk(pc, pc, 0.0, p.GetNetname(), rect=rect))
            if p.GetDrillSize().x > 0:
                d = p.GetDrillSize()
                put(l, mk(pc, pc, ToMM(max(d.x, d.y)) / 2, "__hole__", need=(EDGE if npth else HOLE)))
edge = []
ol = pcbnew.SHAPE_POLY_SET(); b.GetBoardPolygonOutlines(ol, True)
for i in range(ol.OutlineCount()):
    rings = [ol.COutline(i)] + [ol.CHole(i, h) for h in range(ol.HoleCount(i))]
    for rg in rings:
        pts = [(ToMM(rg.CPoint(k).x), ToMM(rg.CPoint(k).y)) for k in range(rg.PointCount())]
        for k in range(len(pts)):
            o = mk(pts[k - 1], pts[k], 0.0, "__edge__", need=EDGE)
            for l in B.cu:
                put(l, o)

def dist(o, x, y):
    if o.rect:
        dx = max(o.rect[0] - x, 0.0, x - o.rect[2]); dy = max(o.rect[1] - y, 0.0, y - o.rect[3])
        return math.hypot(dx, dy)
    ax, ay = o.a; bx, by = o.b
    vx, vy = bx - ax, by - ay; L2 = vx * vx + vy * vy
    u = 0.0 if L2 == 0 else max(0.0, min(1.0, ((x - ax) * vx + (y - ay) * vy) / L2))
    return math.hypot(x - ax - u * vx, y - ay - u * vy) - o.r

def free(layer, x, y, hw, net, cl, skip):
    for o in grid.get((layer, int(x // CELL), int(y // CELL)), ()):
        if o.dead or o.uid in skip:
            continue
        if o.need is not None:
            need = o.need
        elif o.net == net:
            need = 2 * hw
        else:
            need = 2.0 if ISO.fullmatch(o.net or "") else max(cl, net_cl(o.net)) + SAFE
        if dist(o, x, y) - hw < need:
            return False
    for z, zb, zn in local_zones.get(layer, ()):
        if zn == net:
            continue
        need = (2.0 if ISO.fullmatch(zn or "") else max(cl, net_cl(zn)) + SAFE) + hw
        if zb[0] - need <= x <= zb[2] + need and zb[1] - need <= y <= zb[3] + need:
            if z.HitTestFilledArea(layer, VECTOR2I(FromMM(x), FromMM(y)), FromMM(need)):
                return False
    if keepouts:
        pt = VECTOR2I(FromMM(x), FromMM(y))
        for z in keepouts:
            if z.IsOnLayer(layer) and z.Outline().Contains(pt):
                return False
    return True

def chamfer(pts, c):
    out = [pts[0]]
    for k in range(1, len(pts) - 1):
        p0, p1, p2 = pts[k - 1], pts[k], pts[k + 1]
        d1, d2 = math.dist(p0, p1), math.dist(p1, p2)
        cc = min(c, d1 / 3, d2 / 3)
        if cc < 0.01:
            out.append(p1); continue
        out.append((p1[0] + (p0[0] - p1[0]) * cc / d1, p1[1] + (p0[1] - p1[1]) * cc / d1))
        out.append((p1[0] + (p2[0] - p1[0]) * cc / d2, p1[1] + (p2[1] - p1[1]) * cc / d2))
    out.append(pts[-1])
    return out

def plen(pts):
    return sum(math.dist(pts[k], pts[k + 1]) for k in range(len(pts) - 1))

def serpentine(seg, want_mm, net):
    """-> (polyline, added_mm) for track dict seg, adding up to want_mm"""
    a, c = seg["a"], seg["b"]; L = math.dist(a, c)
    w = 2 * seg["hw"]; layer = seg["layer"]; cl = net_cl(net)
    g = max(3 * w, 0.30); m0 = 0.35 if MINSEG >= 1.0 else 0.2; AMIN = AMIN_OPT or max(3 * w, 0.30)
    K = int((L - 2 * m0) / g)
    if K < 1:
        return None, 0.0
    ux, uy = (c[0] - a[0]) / L, (c[1] - a[1]) / L
    nx, ny = -uy, ux
    skip = {seg["u"]}
    s0 = (L - K * g) / 2
    def P(s, t):
        return (a[0] + ux * s + nx * t, a[1] + uy * s + ny * t)
    step = 0.03
    H = []
    for k in range(K):
        hk = []
        for sgn in (+1, -1):
            h = 0.0
            t = step
            while t <= AMAX + 1e-9:
                ok = True
                s = s0 + k * g
                while s <= s0 + (k + 1) * g + 1e-9:
                    x, y = P(s, sgn * t)
                    if not free(layer, x, y, seg["hw"], net, cl, skip):
                        ok = False; break
                    s += step
                if not ok:
                    break
                h = t; t += step
            hk.append(h if h >= AMIN else 0.0)
        H.append(hk)
    # levels: alternate sides where both are free, else one-sided bumps on every other slot
    def build(f):
        lev = []
        for k in range(K):
            up, dn = H[k][0] * f, H[k][1] * f
            if k % 2 == 0:
                t = up if up >= AMIN else (-dn if dn >= AMIN and (not lev or lev[-1] >= 0) else 0.0)
            else:
                t = -dn if dn >= AMIN else (up if up >= AMIN and (not lev or lev[-1] <= 0) else 0.0)
            # a slot on the same side as the previous one would merge into one long bump: keep it flat instead
            if lev and t * lev[-1] > 0:
                t = 0.0
            lev.append(t)
        pts = [a, P(s0, 0.0)]
        cur = 0.0
        for k in range(K):
            if lev[k] != cur:
                pts.append(P(s0 + k * g, cur)); pts.append(P(s0 + k * g, lev[k])); cur = lev[k]
        if cur != 0.0:
            pts.append(P(s0 + K * g, cur))
        pts.append(P(s0 + K * g, 0.0)); pts.append(c)
        # drop repeated points
        q = [pts[0]]
        for p in pts[1:]:
            if math.dist(p, q[-1]) > 1e-6:
                q.append(p)
        q = chamfer(q, 0.08)
        return q, plen(q) - L
    full, addmax = build(1.0)
    if addmax < 0.05:
        return None, 0.0
    if addmax <= want_mm:
        return full, addmax
    lo, hi = 0.0, 1.0
    for _ in range(40):
        mid = (lo + hi) / 2
        _, ad = build(mid)
        if ad < want_mm:
            lo = mid
        else:
            hi = mid
    q, ad = build(hi)
    if ad - want_mm > 0.05:      # amplitudes fell under the minimum at this scale: take the smaller result
        q2, ad2 = build(lo)
        if ad2 > 0.02:
            return q2, ad2
        return None, 0.0
    return q, ad

new_tracks = []         # (net, layer, width, a, b)
dead = []
report = []
def tune_net(net, ps):
    """-> ps actually added"""
    ep = cunet.far_pair(B, net)
    if not ep:
        return 0.0
    r = B.path(net, ep[0][2], ep[1][2])
    if not r:
        return 0.0
    segs = {it["u"]: it for it in B.tracks[net] if it["kind"] == "s"}
    cand = [segs[u] for u in r["segs"] if u in segs and not segs[u]["arc"] and segs[u]["layer"] not in pour_layers
            and segs[u]["L"] >= MINSEG and u not in used_segs]
    cand.sort(key=lambda s: -s["L"])
    got = 0.0
    for s in cand:
        rem = ps - got
        if rem < 0.3:
            break
        tpd = B.tpd(s["layer"])
        poly, added = serpentine(s, rem / tpd, net)
        if not poly:
            continue
        used_segs.add(s["u"])
        byuid[s["u"]].dead = True
        dead.append(s["obj"])
        for k in range(len(poly) - 1):
            new_tracks.append((net, s["layer"], 2 * s["hw"], poly[k], poly[k + 1]))
            put(s["layer"], mk(poly[k], poly[k + 1], s["hw"], net))
        got += added * tpd
    return got
used_segs = set()
for item in plan:
    want = float(item["ps"])
    alts = item.get("alts") or [item["net"]]
    got = 0.0; parts = []
    for n in alts:
        if want - got < 0.3:
            break
        g_ = tune_net(n, want - got)
        if g_ > 0:
            parts.append("%s +%.1f" % (n, g_))
        got += g_
    report.append((alts[0], want, got, parts))
    print("%-24s want %6.1f ps  got %6.1f ps  %s" % (alts[0][:24], want, got, "; ".join(parts)), flush=True)
for net, layer, w, a, c in new_tracks:
    t = pcbnew.PCB_TRACK(b); t.SetNet(nets[net]); t.SetLayer(layer); t.SetWidth(FromMM(w))
    t.SetStart(VECTOR2I(FromMM(a[0]), FromMM(a[1]))); t.SetEnd(VECTOR2I(FromMM(c[0]), FromMM(c[1]))); b.Add(t)
for t in dead:
    b.Remove(t)
pcbnew.ZONE_FILLER(b).Fill(b.Zones())
pcbnew.SaveBoard(dst, b)
tot_w = sum(r[1] for r in report); tot_g = sum(r[2] for r in report)
print("tuned %d items: wanted %.0f ps, added %.0f ps; %d not fully met; %d track pieces replaced by %d" % (
    len(report), tot_w, tot_g, sum(1 for r in report if r[1] - r[2] > 1.0), len(dead), len(new_tracks)))
