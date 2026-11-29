"""shorten.py SRC DST NET PS [--tol 2.0]   (KiCad's Python)
Takes delay OUT of a net: replaces a stretch of its signal path (one layer, between two track joints) by the straight
chord, where that chord keeps every clearance (obstacle model of tune_z.py; the replaced pieces do not count).
Picks the stretch whose saving comes nearest to PS without exceeding it by more than --tol ps."""
import math, os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
src, dst, net, want = sys.argv[1], sys.argv[2], sys.argv[3], float(sys.argv[4])
tol = float(sys.argv[sys.argv.index("--tol") + 1]) if "--tol" in sys.argv else 2.0
code = open(os.path.join(HERE, "tune_z.py"), encoding="utf-8").read().split("def chamfer(")[0]
stub = os.path.join(HERE, "_empty_plan.json"); open(stub, "w").write("[]")
sys.argv = [sys.argv[0], src, dst, stub]
g = {"__name__": "obs", "__file__": os.path.join(HERE, "tune_z.py")}
exec(compile(code, "tune_z_head", "exec"), g)
b, B, free, nets, cunet, pcbnew = g["b"], g["B"], g["free"], g["nets"], g["cunet"], g["pcbnew"]
FromMM, VECTOR2I = g["FromMM"], g["VECTOR2I"]
ep = cunet.far_pair(B, net)
pads = [x for x in B.pads[net] if x[0] in ("U1", "U10")]
if len(pads) == 2:
    ep = (pads[0], pads[1])
r = B.path(net, ep[0][2], ep[1][2])
nodes = r["nodes"]
segs = {it["u"]: it for it in B.tracks[net] if it["kind"] == "s"}
cl = g["net_cl"](net)
# cumulative length along the path nodes
cum = [0.0]
for k in range(1, len(nodes)):
    a, c = nodes[k - 1], nodes[k]
    d = math.dist(a[1], c[1]) if a[1] and c[1] and a[2] == c[2] else 0.0
    cum.append(cum[-1] + d)
best = None
idx = [k for k, n in enumerate(nodes) if n[0] == "s"]
for ii, i in enumerate(idx):
    li = nodes[i][2]; tpd = B.tpd(li); hw = segs[nodes[i][3]]["hw"]
    for j in idx[ii + 2:]:
        if any(nodes[k][2] != li or nodes[k][0] in ("v", "p") for k in range(i, j + 1)):
            break
        chord = math.dist(nodes[i][1], nodes[j][1])
        save = (cum[j] - cum[i] - chord) * tpd
        if save < 1.0 or save > want + tol:
            continue
        if best is not None and abs(want - save) >= abs(want - best[0]):
            continue
        skip = {nodes[k][3] for k in range(i, j + 1)}
        n_ = max(2, int(chord / 0.03)); ok = True
        (x0, y0), (x1, y1) = nodes[i][1], nodes[j][1]
        for q in range(n_ + 1):
            x, y = x0 + (x1 - x0) * q / n_, y0 + (y1 - y0) * q / n_
            if not free(li, x, y, hw, net, cl, skip):
                ok = False; break
        if ok:
            best = (save, i, j, li, hw, skip)
if not best:
    print("%s: no stretch can be straightened for about %.1f ps" % (net, want)); sys.exit(3)
save, i, j, li, hw, skip = best
# pieces to remove: those lying wholly between the two joints (both ends are path nodes in i..j)
inside = {nodes[k][1] for k in range(i, j + 1)}
def near(p):
    return any(math.dist(p, q) < 1e-4 for q in inside)
gone = [segs[u] for u in skip if u in segs and near(segs[u]["a"]) and near(segs[u]["b"])]
t = pcbnew.PCB_TRACK(b); t.SetNet(nets[net]); t.SetLayer(li); t.SetWidth(FromMM(2 * hw))
t.SetStart(VECTOR2I(FromMM(nodes[i][1][0]), FromMM(nodes[i][1][1]))); t.SetEnd(VECTOR2I(FromMM(nodes[j][1][0]), FromMM(nodes[j][1][1]))); b.Add(t)
print("%s: %.1f ps taken out on %s: %.2f mm of path between (%.3f, %.3f) and (%.3f, %.3f) replaced by a %.2f mm chord; %d pieces removed" % (
    net, save, b.GetLayerName(li), cum[j] - cum[i], nodes[i][1][0], nodes[i][1][1], nodes[j][1][0], nodes[j][1][1], math.dist(nodes[i][1], nodes[j][1]), len(gone)))
for s in gone:
    b.Remove(s["obj"])
pcbnew.ZONE_FILLER(b).Fill(b.Zones())
pcbnew.SaveBoard(dst, b)
