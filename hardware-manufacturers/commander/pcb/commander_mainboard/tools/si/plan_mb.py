"""plan_mb.py LANE.json PLAN.json [--ddr-groups] [--balance] - skew-tuning plan for the mainboard.
default: P/N skew of each lane to zero - HDMI (SoC - series part - connector), USB 3 host TX (SoC - capacitor -
         socket) and RX, the LPDDR4 strobe / clock pairs, USB 2 pairs above 30 ps.
--ddr-groups: (after the pairs) every LPDDR4 data / mask line that arrives earlier than its byte's strobe, and every
         command / address line earlier than its clock, gets the difference added (lines that arrive later stay)."""
import json, os, sys
lanef, planf = sys.argv[1], sys.argv[2]
d = {o["p"]: o for o in json.load(open(lanef))}
plan = []
def adj(a, group, label):
    if abs(a) < 1.5:
        return
    alts = [g if a > 0 else d[g]["n"] for g in group if g in d]
    plan.append({"alts": alts, "ps": round(abs(a), 2), "why": label})
def lane(label, nets_):
    miss = [n for n in nets_ if n not in d]
    if miss:
        print("%-14s skipped - not measured: %s" % (label, ", ".join(miss))); return
    s = sum(d[n]["skew"] for n in nets_)
    print("%-14s lane skew %+6.1f ps" % (label, s))
    adj(-s, nets_, label)
if "--ddr-groups" not in sys.argv:
    for k in "012":
        lane("HDMI data %s" % k, ["HDMI_TX_D%sP" % k, "HDMI_TX%sP_PORT" % k])
    lane("HDMI clock", ["HDMI_TX_CLKP", "HDMI_TXCLKP_PORT"])
    lane("USB3 host TX", ["USB3_HOST1_SSTXP", "HUB3_UP_RXP"])
    lane("USB3 host RX", ["USB3_HOST1_SSRXP"])
    for p in sorted(d):
        if p.startswith("LPDDR4_"):
            lane("DDR " + p[7:], [p])
    for p, o in d.items():
        if o["cls"] == "USB2" and abs(o["skew"]) > 30:
            print("%-14s %s %+6.1f ps" % ("USB 2", p, o["skew"]))
            adj(-o["skew"], [p], "USB2 " + p)
else:
    ddr = json.load(open(lanef + ".ddr.json"))
    G = {}
    for x in ddr:
        G.setdefault(x["group"], []).append(x)
    def ref_of(g):
        ch = g[0]
        if "byte" in g:
            return [x["delay"] for x in G[g] if "DQS" in x["net"]]
        return [x["delay"] for x in G.get(ch + " clock", [])]
    for g in sorted(G):
        if "clock" in g or g.startswith("?"):
            continue
        r = ref_of(g)
        if len(r) != 2:
            print("group %-12s no strobe / clock reference" % g); continue
        ref = sum(r) / 2
        ds = [x["delay"] for x in G[g] if "DQS" not in x["net"]]
        print("group %-12s reference %.1f ps; lines %+.1f .. %+.1f ps around it" % (g, ref, min(ds) - ref, max(ds) - ref))
        for x in G[g]:
            if "DQS" in x["net"]:
                continue
            if ref - x["delay"] > 2.0:
                plan.append({"net": x["net"], "ps": round(ref - x["delay"], 2), "why": g})
json.dump(plan, open(planf, "w"), indent=1)
print("plan: %d adjustments, %.0f ps in all" % (len(plan), sum(x["ps"] for x in plan)))
