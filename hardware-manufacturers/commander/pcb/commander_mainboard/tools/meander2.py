"""meander2.py SRC DST YC D [--s 0.36] [--ramp 2.5] [--dry]

Length-matches the LPDDR4 bus inside the band opened by stretch.py (y from YC to YC+D).

Every net crosses the band as one straight vertical (made by stretch.py).  Per copper layer the verticals keep their
order; each gets a slot whose width grows with the length its net lacks.  Inside the band a net is drawn as horizontal
runs spaced --s apart (a serpentine).  Near the top and bottom of the band (--ramp mm) the run width grows from 0 and
the centre drifts from the net's entry x to its slot centre, so adjacent nets keep at least the clearance at every
height (linear interpolation of two feasible end states stays feasible).  Non-bus nets get no runs, only the drift.

Targets: every member of a byte lane gets the lane's longest length; command / address and the clock pair of a channel
share the channel's longest length (Rockchip RK3566: DQ/DM to DQS +-0.25 mm, pair halves +-0.13 mm, CA to CK +-1.3 mm).
"""
import sys, re, math, collections, pcbnew
from pcbnew import FromMM, ToMM, VECTOR2I
a = sys.argv[1:]
src, dst, YC, D = a[0], a[1], float(a[2]), float(a[3])
opt = lambda k, d: float(a[a.index(k) + 1]) if k in a else d
S = opt("--s", 0.36)           # centre spacing of runs: 0.09 track + 0.27 gap (3W)
R = opt("--ramp", 2.5)         # ramp height at top and bottom
DRY = "--dry" in a
TW, CL = 0.09, 0.09
PITCH = TW + CL
GAPM = opt("--gapm", 0.26)     # centre spacing kept between neighbours' run ends (clearance plus slant margin)
EPS = 1e-6
b = pcbnew.LoadBoard(src)
Y0, Y1 = YC, YC + D

def group(n):
    s = n[len("LPDDR4_"):]
    ch = s[-1]
    m = re.match(r"(DQS|DM)(\d)", s)
    if m: return ch + " byte" + m.group(2)
    m = re.match(r"DQ(\d+)", s)
    if m: return ch + " byte%d" % (int(m.group(1)) // 8)
    return ch + " cmd+clk"

length = collections.defaultdict(float)
verts = collections.defaultdict(list)
for t in b.GetTracks():
    if t.Type() == pcbnew.PCB_VIA_T:
        continue
    n = t.GetNetname()
    if n.startswith("LPDDR4_"):
        length[n] += ToMM(t.GetLength())
    s, e = t.GetStart(), t.GetEnd()
    if s.x == e.x and abs(min(ToMM(s.y), ToMM(e.y)) - Y0) < 2e-3 and abs(max(ToMM(s.y), ToMM(e.y)) - Y1) < 2e-3:
        verts[t.GetLayer()].append((ToMM(s.x), n, t))
bus = {n for n in length if re.search(r"_[AB]$", n)}
G = collections.defaultdict(list)
for n in bus:
    G[group(n)].append(n)

edge = b.GetBoardEdgesBoundingBox()
XLO, XHI = ToMM(edge.GetLeft()) + 0.6, ToMM(edge.GetRight()) - 0.6

# run levels and their ramp factor (shared by every net, so neighbours' runs line up)
STUB = 0.3                     # straight piece kept at both ends of the band (clear of the vias right outside it)
K = int((D - 2 * STUB - S) // S) + 1
levels = [Y0 + STUB + (D - 2 * STUB - (K - 1) * S) / 2 + k * S for k in range(K)]
def ramp(y):
    return max(0.0, min(1.0, (y - Y0 - STUB) / R, (Y1 - STUB - y) / R))
BIGNET = re.compile(r"VCC_SYS|VOUT_5V.*|VBUS_.*|VCC5V.*|SVC_VBUS|POE_.*|MDI.*|PHY_MDI.*|TR._48V|BS")
F = [ramp(y) for y in levels]
SUMF = sum(F)

EXTRA = collections.defaultdict(float)     # (layer, left net) -> extra centre spacing to its right neighbour

def place(xs, ws, lo, hi, extra=None):
    n = len(xs)
    gaps = [(ws[i] + ws[i + 1]) / 2 + (extra[i] if extra else 0.0) for i in range(n - 1)]
    off = [0.0] * n
    for i in range(1, n): off[i] = off[i - 1] + gaps[i - 1]
    cl = []
    for i in range(n):
        cl.append([i, i, xs[i]])
        while True:
            c = cl[-1]
            c[2] = sum(xs[j] - (off[j] - off[c[0]]) for j in range(c[0], c[1] + 1)) / (c[1] - c[0] + 1)
            c[2] = max(c[2], lo + ws[c[0]] / 2)
            c[2] = min(c[2], hi - ws[c[1]] / 2 - (off[c[1]] - off[c[0]]))
            if len(cl) > 1:
                p = cl[-2]
                if c[2] - (p[2] + off[p[1]] - off[p[0]]) < gaps[p[1]] - 1e-9:
                    cl.pop(); p[1] = c[1]; continue
            break
    cs = [0.0] * n
    for st, en, pos in cl:
        for j in range(st, en + 1): cs[j] = pos + off[j] - off[st]
    if cs[0] - ws[0] / 2 < lo - 1e-6 or cs[-1] + ws[-1] / 2 > hi + 1e-6:
        return None
    return cs

def path(x0, c, afull):
    pts = [(x0, Y0), (x0, Y0 + STUB)]
    side = -1
    first = True
    last_ctr = None
    for k, y in enumerate(levels):
        f = F[k]
        ctr = x0 + (c - x0) * f
        h = afull * f / 2
        if h < 1e-4:
            pts.append((ctr, y))
            continue
        if first:
            pts.append((ctr, y)); first = False     # enter the serpentine from its centre line
        pts.append((ctr + side * h, y))
        side = -side
        pts.append((ctr + side * h, y))
        last_ctr = (ctr, y)
    if last_ctr is not None:
        pts.append(last_ctr)                        # and leave it from its centre line
    pts.append((x0, Y1 - STUB))
    pts.append((x0, Y1))
    out = []
    for p in pts:
        if not out or abs(out[-1][0] - p[0]) > 1e-6 or abs(out[-1][1] - p[1]) > 1e-6:
            out.append(p)
    # merge collinear runs of points (a drift-only path becomes 3 straight pieces)
    simp = [out[0]]
    for i in range(1, len(out) - 1):
        a, p, c = simp[-1], out[i], out[i + 1]
        if abs((p[0] - a[0]) * (c[1] - a[1]) - (p[1] - a[1]) * (c[0] - a[0])) < 1e-6:
            continue
        simp.append(p)
    simp.append(out[-1])
    return chamfer(simp)

CH = opt("--chamfer", 0.10)      # 45-degree chamfer leg at every right-angle-ish corner

def chamfer(p):
    """Replace each corner turning by more than 60 deg with two points CH back along each leg (never more than 40 %
    of the shorter leg), i.e. a 45-degree mitre on the serpentine's square corners."""
    if CH <= 0 or len(p) < 3:
        return p
    out = [p[0]]
    for i in range(1, len(p) - 1):
        a, v, c = out[-1], p[i], p[i + 1]
        u1 = (v[0] - a[0], v[1] - a[1]); u2 = (c[0] - v[0], c[1] - v[1])
        l1, l2 = math.hypot(*u1), math.hypot(*u2)
        if l1 < 1e-6 or l2 < 1e-6:
            out.append(v); continue
        cosang = (u1[0] * u2[0] + u1[1] * u2[1]) / (l1 * l2)
        if cosang > 0.5:                       # gentle bend: leave it
            out.append(v); continue
        k = min(CH, 0.4 * l1, 0.4 * l2)
        out.append((v[0] - u1[0] / l1 * k, v[1] - u1[1] / l1 * k))
        out.append((v[0] + u2[0] / l2 * k, v[1] + u2[1] / l2 * k))
    out.append(p[-1])
    return out

def plen(p):
    return sum(math.hypot(p[i + 1][0] - p[i][0], p[i + 1][1] - p[i][1]) for i in range(len(p) - 1))

def seg_dist(p1, p2, q1, q2):
    def pd(p, a, b):
        dx, dy = b[0] - a[0], b[1] - a[1]
        L = dx * dx + dy * dy
        u = 0 if L == 0 else max(0, min(1, ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / L))
        return math.hypot(p[0] - a[0] - u * dx, p[1] - a[1] - u * dy)
    def cr(a, b, c): return (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])
    if cr(p1, p2, q1) * cr(p1, p2, q2) < 0 and cr(q1, q2, p1) * cr(q1, q2, p2) < 0:
        return 0.0
    return min(pd(p1, q1, q2), pd(p2, q1, q2), pd(q1, p1, p2), pd(q2, p1, p2))

def poly_dist(A, B):
    best = 9e9
    for i in range(len(A) - 1):
        ay0, ay1 = min(A[i][1], A[i + 1][1]), max(A[i][1], A[i + 1][1])
        for j in range(len(B) - 1):
            if max(B[j][1], B[j + 1][1]) < ay0 - 0.4 or min(B[j][1], B[j + 1][1]) > ay1 + 0.4: continue
            best = min(best, seg_dist(A[i], A[i + 1], B[j], B[j + 1]))
    return best

def solve(want):
    """want: net -> extra length wanted in the band (beyond D).  Returns paths, report, problems."""
    out, rep, prob = {}, [], []
    for layer, L in sorted(verts.items()):
        L.sort()
        ln = b.GetLayerName(layer)
        xs = [x for x, n, t in L]
        need = [max(0.0, want.get(n, 0.0)) for x, n, t in L]
        afull = [d / SUMF * 1.02 for d in need]                 # first guess; refined per net below
        ws = [af + GAPM + (0.12 if BIGNET.fullmatch(n) else 0.0) + 2 * max(0.0, ToMM(t.GetWidth()) - TW)
              for af, (x, n, t) in zip(afull, L)]
        ex = [EXTRA[(layer, L[i][1])] for i in range(len(L) - 1)]
        if "--fixnonbus" in a:
            # non-bus lines (except GND) stay where they are; bus lines are placed in the stretches between them
            fixed = [i for i, (x, n, t) in enumerate(L) if n not in bus and n != "GND"]
            cs = list(xs)
            bounds = [-1] + fixed + [len(L)]
            ok = True
            for k in range(len(bounds) - 1):
                i0, i1 = bounds[k] + 1, bounds[k + 1]
                if i1 <= i0: continue
                lo = XLO if bounds[k] < 0 else xs[bounds[k]] + (ws[bounds[k]] + ws[i0]) / 2 - ws[i0] / 2 + ex[bounds[k]]
                hi = XHI if bounds[k + 1] >= len(L) else xs[bounds[k + 1]] - (ws[bounds[k + 1]] + ws[i1 - 1]) / 2 + ws[i1 - 1] / 2 - ex[i1 - 1]
                sub = place(xs[i0:i1], ws[i0:i1], lo, hi, ex[i0:i1 - 1])
                if sub is None:
                    ok = False; break
                cs[i0:i1] = sub
            if not ok: cs = None
        else:
            cs = place(xs, ws, XLO, XHI, ex)
        if cs is None:
            prob.append("%s: slots %.1f mm wide do not fit in %.1f" % (ln, sum(ws), XHI - XLO)); continue
        paths = []
        for i, (x, n, t) in enumerate(L):
            base = plen(path(x, cs[i], 0.0)) - D
            target = need[i]
            if target <= base + 1e-3 or need[i] < 1e-3:
                af = 0.0
            else:
                lo, hi = 0.0, afull[i] * 1.5 + 0.05
                for _ in range(60):
                    mid = (lo + hi) / 2
                    if plen(path(x, cs[i], mid)) - D < target: lo = mid
                    else: hi = mid
                af = hi
            paths.append(path(x, cs[i], af))
            out[(layer, n)] = (paths[-1], t, plen(paths[-1]) - D, af, cs[i])
        for i in range(len(L) - 1):
            d = poly_dist(paths[i], paths[i + 1])
            need_c = (ToMM(L[i][2].GetWidth()) + ToMM(L[i + 1][2].GetWidth())) / 2 + \
                     (0.15 if (BIGNET.fullmatch(L[i][1]) or BIGNET.fullmatch(L[i + 1][1])) else CL)
            entry = xs[i + 1] - xs[i]
            if entry < need_c:          # already this close where the line enters the band: an older issue, keep it
                need_c = entry
            if d < need_c - 1e-4:
                prob.append("%s: %s / %s only %.3f mm apart" % (ln, L[i][1], L[i + 1][1], d))
                EXTRA[(layer, L[i][1])] += 0.02
        rep.append("%s: %d nets, slots %.1f of %.1f mm, max drift %.2f mm" % (ln, len(L), sum(ws), XHI - XLO,
                   max(abs(cs[i] - xs[i]) for i in range(len(xs)))))
    return out, rep, prob

# targets: group max of (length + what the band adds); iterate because drift adds length to every net
want = {}
for it in range(8):
    out, rep, prob = solve(want)
    newlen = dict(length)
    for (layer, n), (p, t, got, af, c) in out.items():
        if n in bus: newlen[n] = length[n] + got
    change = 0.0
    for g, ns in G.items():
        top = max(newlen[n] for n in ns)
        for n in ns:
            cur = newlen[n] - length[n]                  # what the band gives now
            w = top - length[n]
            change = max(change, abs(w - want.get(n, 0.0)))
            want[n] = w
    if change < 0.002:
        break
for _ in range(15):                     # widen only the pairs that came out too close, re-solve
    out, rep, prob = solve(want)
    if not prob:
        break
    for it in range(4):
        newlen = dict(length)
        for (layer, n), (p, t, got, af, c) in out.items():
            if n in bus: newlen[n] = length[n] + got
        for g, ns in G.items():
            top = max(newlen[n] for n in ns)
            for n in ns: want[n] = top - length[n]
        saved = dict(EXTRA)
        out, rep, prob2 = solve(want)
        EXTRA.clear(); EXTRA.update(saved)
out, rep, prob = solve(want)
final = dict(length)
for (layer, n), (p, t, got, af, c) in out.items():
    if n in bus: final[n] = length[n] + got
print("\n".join(rep))
print("problems:", len(prob)); print("\n".join(prob[:20]))
print("--- groups after matching (routed track length, mm)")
for g in sorted(G):
    v = sorted((final[n], n) for n in G[g])
    print("  %-12s %7.3f .. %7.3f  spread %.3f   (shortest %s)" % (g, v[0][0], v[-1][0], v[-1][0] - v[0][0], v[0][1]))
if DRY or prob:
    sys.exit(0 if DRY else 1)
for (layer, n), (p, t, got, af, c) in out.items():
    if len(p) == 2:                     # still the straight vertical: leave the original track alone
        continue
    w, net = t.GetWidth(), t.GetNet()
    b.Remove(t)
    for i in range(len(p) - 1):
        nt = pcbnew.PCB_TRACK(b)
        nt.SetLayer(layer); nt.SetWidth(w); nt.SetNet(net)
        nt.SetStart(VECTOR2I(FromMM(p[i][0]), FromMM(p[i][1])))
        nt.SetEnd(VECTOR2I(FromMM(p[i + 1][0]), FromMM(p[i + 1][1])))
        b.Add(nt)
b.Save(dst)
print("saved", dst)
