"""buslen_groups.py BOARD - routed length of every LPDDR4 net, grouped by matching group (byte lanes, CA, clock)."""
import re, sys, collections, pcbnew
b = pcbnew.LoadBoard(sys.argv[1])
L = collections.defaultdict(float); V = collections.Counter()
for t in b.GetTracks():
    n = t.GetNetname()
    if not n.startswith("LPDDR4_"):
        continue
    if t.Type() == pcbnew.PCB_VIA_T:
        V[n] += 1
    else:
        L[n] += pcbnew.ToMM(t.GetLength())
nets = sorted(n.GetNetname() for n in b.GetNetsByName().values() if n.GetNetname().startswith("LPDDR4_"))
def group(n):
    s = n[len("LPDDR4_"):]
    ch = s[-1] if re.search(r"_[AB]$", s) else "?"
    m = re.match(r"(DQS|DMI|DM)(\d)", s)
    if m: return "%s byte%s" % (ch, m.group(2))
    m = re.match(r"DQ(\d+)", s)
    if m: return "%s byte%d" % (ch, int(m.group(1)) // 8)
    if s.startswith("CLK"): return "%s clock" % ch
    return "%s cmd/addr" % ch
G = collections.defaultdict(list)
for n in nets:
    G[group(n)].append(n)
for g in sorted(G):
    rows = [(L[n], V[n], n) for n in G[g]]
    ls = [r[0] for r in rows]
    print("%-14s %2d nets  min %7.3f  max %7.3f  spread %6.3f mm" % (g, len(rows), min(ls), max(ls), max(ls) - min(ls)))
    if "-v" in sys.argv:
        for l, v, n in sorted(rows):
            print("      %-24s %7.3f mm %d vias" % (n, l, v))
print("unrouted (0 mm):", [n for n in nets if L[n] == 0])
