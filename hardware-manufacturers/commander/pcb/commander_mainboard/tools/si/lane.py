"""lane.py BOARD [--match REGEX] [--json OUT] [--ddr] - delay of each half of every differential pair along its real
copper path (pad to pad), skew in ps and in mm-equivalent; with --ddr also the LPDDR4 groups by delay."""
import collections, json, os, re, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cunet
B = cunet.Board(sys.argv[1])
args = sys.argv[2:]
rx = re.compile(args[args.index("--match") + 1]) if "--match" in args else re.compile(r"USB|SS|HDMI|MDI|HUB3|LPDDR4_(DQS|CLK)")
names = set(B.pads.keys())
out = []
print("%-22s %-10s %8s %8s %7s %7s  %s" % ("pair (P)", "class", "P ps", "N ps", "skew ps", "~mm", "path P | path N"))
def brief(r):
    return ",".join("%s %.1f" % (k.replace(".Cu", ""), v) for k, v in sorted(r["by_layer"].items())) + (" +%dv" % r["vias"] if r["vias"] else "")
for P in sorted(names):
    if not rx.search(P):
        continue
    N = cunet.partner(P, names)
    if not N:
        continue
    ep = cunet.far_pair(B, P)
    if not ep:
        continue
    # N's ends: the pads of N on the same parts as P's ends (nearest), so both halves are measured between the same parts
    (ra, na, pa, _), (rb, nb, pb, _) = ep
    epn = cunet.far_pair(B, N)
    if not epn:
        print("%-22s N has no two end pads" % P); continue
    def dd(x, pad):
        return (x[2].GetPosition() - pad.GetPosition()).EuclideanNorm()
    ma, mb = (epn[0], epn[1]) if dd(epn[0], pa) + dd(epn[1], pb) <= dd(epn[1], pa) + dd(epn[0], pb) else (epn[1], epn[0])
    if dd(ma, pa) > 6e6 or dd(mb, pb) > 6e6:
        print("%-22s ends of P and N more than 6 mm apart (%s.%s / %s.%s ; %s.%s / %s.%s)" % (P, ra, na, ma[0], ma[1], rb, nb, mb[0], mb[1])); continue
    rp = B.path(P, pa, pb); rn = B.path(N, ma[2], mb[2])
    if not rp or not rn:
        print("%-22s NO COPPER PATH (%s)" % (P, "P" if not rp else "N")); continue
    sk = rp["delay"] - rn["delay"]
    cls = str(B.b.GetNetsByName()[P].GetNetClassName()).split(",")[0]
    flag = "" if abs(sk) <= 2.0 else ("  <" if abs(sk) <= 6 else "  <<")
    print("%-22s %-10s %8.1f %8.1f %+7.1f %+7.2f  %s | %s%s" % (P[:22], cls[:10], rp["delay"], rn["delay"], sk, sk / 6.3, brief(rp), brief(rn), flag))
    out.append(dict(p=P, n=N, cls=cls, tp=rp["delay"], tn=rn["delay"], skew=sk, ends=[ra + "." + na, rb + "." + nb],
                    ends_n=[ma[0] + "." + ma[1], mb[0] + "." + mb[1]], segs_p=rp["segs"], segs_n=rn["segs"]))
big = [o for o in out if abs(o["skew"]) > 2.0]
print("pairs %d, skew > 2 ps: %d, > 6 ps: %d, worst %.1f ps" % (len(out), len(big), sum(1 for o in out if abs(o["skew"]) > 6), max([abs(o["skew"]) for o in out] or [0])))
if "--json" in args:
    json.dump(out, open(args[args.index("--json") + 1], "w"), indent=1)
DDR_JSON = []
if "--ddr" in args or ("--json" in args and any(n.startswith("LPDDR4_") for n in names)):
    G = collections.defaultdict(list)
    for n in sorted(names):
        if not n.startswith("LPDDR4_"):
            continue
        s = n[len("LPDDR4_"):]
        ch = s[-1] if re.search(r"_[AB]$", s) else "?"
        m = re.match(r"(DQS|DMI|DM)(\d)", s)
        g = "%s byte%s" % (ch, m.group(2)) if m else None
        m2 = re.match(r"DQ(\d+)", s)
        if not g and m2:
            g = "%s byte%d" % (ch, int(m2.group(1)) // 8)
        if not g:
            g = "%s clock" % ch if s.startswith("CLK") else "%s cmd/addr" % ch
        pads = [x for x in B.pads[n] if x[0] in ("U1", "U10")]
        if len(pads) != 2:
            continue
        r = B.path(n, pads[0][2], pads[1][2])
        if r:
            G[g].append((r["delay"], r["length"], n, r)); DDR_JSON.append(dict(net=n, group=g, delay=r["delay"], length=r["length"]))
        else:
            print("  %s: NO COPPER PATH" % n)
    print("%-13s %4s %9s %9s %8s %9s   fastest / slowest" % ("DDR group", "nets", "min ps", "max ps", "spread", "len spread"))
    for g in sorted(G):
        v = sorted(G[g])
        ls = [x[1] for x in v]
        print("%-13s %4d %9.1f %9.1f %8.1f %9.3f   %s / %s" % (g, len(v), v[0][0], v[-1][0], v[-1][0] - v[0][0], max(ls) - min(ls),
              v[0][2][7:] + " (" + ",".join("%s %.0f" % (k.replace(".Cu", ""), q) for k, q in sorted(v[0][3]["by_layer"].items())) + ")",
              v[-1][2][7:] + " (" + ",".join("%s %.0f" % (k.replace(".Cu", ""), q) for k, q in sorted(v[-1][3]["by_layer"].items())) + ")"))

    if "--json" in args:
        json.dump(DDR_JSON, open(args[args.index("--json") + 1] + ".ddr.json", "w"), indent=1)
