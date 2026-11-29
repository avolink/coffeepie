"""cunet.py - copper path of a net between two pads, as KiCad's board has it (tracks, arcs, vias, pads), with the
propagation delay of that path.  Used by lane.py (skew report) and tune.py (skew tuning).

Delay model (documented, +-3 % per layer class): outer layers (microstrip under solder mask) 5.95 ps/mm, inner layers
(stripline) 6.70 ps/mm, via barrels 6.70 ps per mm of height travelled (layer heights from STACK or evenly spread)."""
import collections, heapq, math, re
import pcbnew
from pcbnew import ToMM

TPD_OUT, TPD_IN = 5.95, 6.70
ESD = re.compile(r"TPD4E|USBLC6|BTR04|AZ58|PESD|ESD|TVS|SMAJ", re.I)
# copper-to-copper heights (mm from the top copper) of the stack-ups ordered at JLCPCB
STACK = {
    6: [0.0, 0.1114, 0.2566, 0.5046, 0.6498, 0.7414],            # JLC06081H-1080 (0.78 mm; 2116 stack: 0.1514 0.2966 0.5146 0.6598 0.7914)
    12: [0.0, 0.1134, 0.2286, 0.3326, 0.4478, 0.5518, 0.667, 0.771, 0.8862, 0.9902, 1.1054, 1.199],   # JLC12121H-1080 (1.23 mm)
}


def layer_z(b):
    cu = list(b.GetEnabledLayers().CuStack())
    n = len(cu)
    if n in STACK:
        return {l: STACK[n][i] for i, l in enumerate(cu)}, cu
    T = ToMM(b.GetDesignSettings().GetBoardThickness()) - 0.07
    return {l: T * i / (n - 1) for i, l in enumerate(cu)}, cu


class Board:
    def __init__(self, path):
        self.b = pcbnew.LoadBoard(path)
        self.z, self.cu = layer_z(self.b)
        self.outer = {self.cu[0], self.cu[-1]}
        self.tracks = collections.defaultdict(list)     # net -> [dict]
        for t in self.b.GetTracks():
            n = t.GetNetname()
            if t.Type() == pcbnew.PCB_VIA_T:
                p = t.GetPosition()
                self.tracks[n].append(dict(kind="v", p=(ToMM(p.x), ToMM(p.y)), r=ToMM(t.GetWidth(pcbnew.F_Cu)) / 2,
                                           top=t.TopLayer(), bot=t.BottomLayer(), u=t.m_Uuid.AsString(), obj=t))
            else:
                a, c = t.GetStart(), t.GetEnd()
                self.tracks[n].append(dict(kind="s", a=(ToMM(a.x), ToMM(a.y)), b=(ToMM(c.x), ToMM(c.y)), L=ToMM(t.GetLength()),
                                           hw=ToMM(t.GetWidth()) / 2, layer=t.GetLayer(), u=t.m_Uuid.AsString(), obj=t,
                                           arc=(t.Type() == pcbnew.PCB_ARC_T)))
        self.pads = collections.defaultdict(list)       # net -> [(ref, num, pad, value)]
        for fp in self.b.GetFootprints():
            for p in fp.Pads():
                if p.GetNetname():
                    self.pads[p.GetNetname()].append((fp.GetReference(), p.GetNumber(), p, fp.GetValue()))

    def tpd(self, layer):
        return TPD_OUT if layer in self.outer else TPD_IN

    def endpoints(self, net):
        """pads that are ends of the signal path (ESD parts are taps)"""
        return [x for x in self.pads.get(net, []) if not ESD.search(x[3])]

    def path(self, net, padA, padB):
        """shortest-delay copper path between two pads -> dict(delay, length, by_layer {name: mm}, via_mm, vias, segs [uuid, ...])
        or None if the copper does not join them"""
        items = self.tracks.get(net, [])
        segs = [it for it in items if it["kind"] == "s"]
        vias = [it for it in items if it["kind"] == "v"]
        adj = collections.defaultdict(list)             # node -> [(node2, delay, kind, layer, mm, uuid)]

        def edge(n1, n2, delay, kind, layer, mm, u=None):
            adj[n1].append((n2, delay, kind, layer, mm, u)); adj[n2].append((n1, delay, kind, layer, mm, u))

        def proj(p, s):
            ax, ay = s["a"]; bx, by = s["b"]
            vx, vy = bx - ax, by - ay; L2 = vx * vx + vy * vy
            u = 0.0 if L2 == 0 else max(0.0, min(1.0, ((p[0] - ax) * vx + (p[1] - ay) * vy) / L2))
            return u, math.hypot(p[0] - ax - u * vx, p[1] - ay - u * vy)

        att = collections.defaultdict(list)             # seg index -> [(u, node)]
        for i, s in enumerate(segs):
            att[i] += [(0.0, ("s", i, 0)), (1.0, ("s", i, 1))]
        # segment ends touching other segments
        bylayer = collections.defaultdict(list)
        for i, s in enumerate(segs):
            bylayer[s["layer"]].append(i)
        for ly, idx in bylayer.items():
            for i in idx:
                si = segs[i]
                for j in idx:
                    if i == j:
                        continue
                    sj = segs[j]
                    for e, pt in ((0, sj["a"]), (1, sj["b"])):
                        if min(pt[0], pt[0]) < min(si["a"][0], si["b"][0]) - 1 or pt[0] > max(si["a"][0], si["b"][0]) + 1:
                            continue
                        u, d = proj(pt, si)
                        if d <= si["hw"] + 0.5 * sj["hw"]:
                            node = ("j", i, round(u, 6))
                            att[i].append((u, node))
                            edge(node, ("s", j, e), d * self.tpd(ly), "jn", ly, d)
        # vias
        for k, v in enumerate(vias):
            lays = [l for l in self.cu if self.z[v["top"]] - 1e-9 <= self.z[l] <= self.z[v["bot"]] + 1e-9]
            for a_, c_ in zip(lays, lays[1:]):
                dz = abs(self.z[c_] - self.z[a_])
                edge(("v", k, a_), ("v", k, c_), dz * TPD_IN, "via", None, dz, v["u"])
            for i, s in enumerate(segs):
                if s["layer"] not in lays:
                    continue
                u, d = proj(v["p"], s)
                if d <= max(v["r"], s["hw"]):
                    node = ("j", i, round(u, 6))
                    att[i].append((u, node))
                    edge(node, ("v", k, s["layer"]), d * self.tpd(s["layer"]), "jn", s["layer"], d)
        # pads
        ends = [("A", padA), ("B", padB)]
        for q, x in enumerate(self.pads.get(net, [])):      # every other pad of the net conducts too (pass-through)
            if x[2] is not padA and x[2] is not padB and x[2].m_Uuid != padA.m_Uuid and x[2].m_Uuid != padB.m_Uuid:
                ends.append(("x%d" % q, x[2]))
        for name, pad in ends:
            pc = (ToMM(pad.GetPosition().x), ToMM(pad.GetPosition().y))
            for i, s in enumerate(segs):
                if not pad.IsOnLayer(s["layer"]):
                    continue
                for e, pt in ((0, s["a"]), (1, s["b"])):
                    if pad.HitTest(pcbnew.VECTOR2I(pcbnew.FromMM(pt[0]), pcbnew.FromMM(pt[1])), pcbnew.FromMM(s["hw"] * 0.9)):
                        dd = math.dist(pt, pc)
                        edge(("p", name), ("s", i, e), dd * self.tpd(s["layer"]), "pad", s["layer"], dd)
            # a track that runs across the pad without ending in it joins it too
            bbp = pad.GetBoundingBox(); half = min(ToMM(bbp.GetWidth()), ToMM(bbp.GetHeight())) / 2
            for i, s in enumerate(segs):
                if not pad.IsOnLayer(s["layer"]):
                    continue
                u, d = proj(pc, s)
                if 0.0 < u < 1.0 and d <= half:
                    node = ("j", i, round(u, 6))
                    att[i].append((u, node))
                    edge(("p", name), node, d * self.tpd(s["layer"]), "pad", s["layer"], d)
            for k, v in enumerate(vias):
                if pad.HitTest(pcbnew.VECTOR2I(pcbnew.FromMM(v["p"][0]), pcbnew.FromMM(v["p"][1]))):
                    for l in self.cu:
                        if pad.IsOnLayer(l) and self.z[v["top"]] - 1e-9 <= self.z[l] <= self.z[v["bot"]] + 1e-9:
                            dd = math.dist(v["p"], pc)
                            edge(("p", name), ("v", k, l), dd * self.tpd(l), "pad", l, dd)
        for i, s in enumerate(segs):
            pts = sorted(set(att[i]), key=lambda x: x[0])
            for (u1, n1), (u2, n2) in zip(pts, pts[1:]):
                mm = (u2 - u1) * s["L"]
                edge(n1, n2, mm * self.tpd(s["layer"]), "trk", s["layer"], mm, s["u"])
        # Dijkstra
        src, dst = ("p", "A"), ("p", "B")
        dist = {src: 0.0}; prev = {}
        pq = [(0.0, 0, src)]; cnt = 0
        while pq:
            d, _, n = heapq.heappop(pq)
            if n == dst:
                break
            if d > dist.get(n, 1e18):
                continue
            for (m, w, kind, ly, mm, u) in adj[n]:
                nd = d + w
                if nd < dist.get(m, 1e18):
                    dist[m] = nd; prev[m] = (n, kind, ly, mm, u); cnt += 1
                    heapq.heappush(pq, (nd, cnt, m))
        if dst not in dist:
            return None
        by = collections.defaultdict(float); via_mm = 0.0; nv = set(); used = []
        def coord(nd):
            if nd[0] == "s":
                s_ = segs[nd[1]]
                return ("s", s_["a"] if nd[2] == 0 else s_["b"], s_["layer"], s_["u"])
            if nd[0] == "j":
                s_ = segs[nd[1]]; u_ = nd[2]
                return ("j", (s_["a"][0] + (s_["b"][0] - s_["a"][0]) * u_, s_["a"][1] + (s_["b"][1] - s_["a"][1]) * u_), s_["layer"], s_["u"])
            if nd[0] == "v":
                return ("v", vias[nd[1]]["p"], nd[2], vias[nd[1]]["u"])
            return ("p", None, None, None)
        nodes = [coord(dst)]
        n = dst
        while n != src:
            nodes.append(coord(prev[n][0]))
            n = prev[n][0]
        nodes.reverse()
        n = dst
        while n != src:
            n0, kind, ly, mm, u = prev[n]
            if kind in ("trk", "pad", "jn"):
                by[self.b.GetLayerName(ly)] += mm
                if kind == "trk" and u not in used:
                    used.append(u)
            elif kind == "via":
                via_mm += mm; nv.add(u)
            n = n0
        return dict(delay=dist[dst], length=sum(by.values()), by_layer=dict(by), via_mm=via_mm, vias=len(nv), segs=used, nodes=nodes)


def partner(n, names):
    for i in range(len(n) - 1, -1, -1):
        if n[i] == "P":
            m = n[:i] + "N" + n[i + 1:]
            if m in names:
                return m
    if "DP" in n and n.replace("DP", "DM") in names:
        return n.replace("DP", "DM")
    return None


def far_pair(B, net):
    """the two end pads of a net: its non-ESD pads; with more than two, the two farthest apart along the copper"""
    eps = B.endpoints(net)
    if len(eps) < 2:
        return None
    if len(eps) == 2:
        return eps[0], eps[1]
    best = None
    for i in range(len(eps)):
        for j in range(i + 1, len(eps)):
            r = B.path(net, eps[i][2], eps[j][2])
            if r and (best is None or r["delay"] > best[0]):
                best = (r["delay"], eps[i], eps[j])
    return (best[1], best[2]) if best else None
