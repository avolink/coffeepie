"""plan_hub.py LANE.json PLAN.json - skew-tuning plan for the hub: each SuperSpeed lane (hub chip - capacitor - mux -
connector, both connector orientations) is brought to zero P/N skew with the least added length; USB 2 pairs only when
their skew is above 30 ps.  Prints the lane sums."""
import json, sys
d = {o["p"]: o for o in json.load(open(sys.argv[1]))}
plan = []
def s(n):
    return d[n]["skew"] if n in d else None
def nn(p):
    return d[p]["n"]
def adj(a, group, label):
    if abs(a) < 1.5:
        return
    alts = [g if a > 0 else nn(g) for g in group if g in d]
    plan.append({"alts": alts, "ps": round(abs(a), 2), "why": label})
def lane(label, common, br1, br2=None):
    names = common + br1 + (br2 or [])
    miss = [n for n in names if n not in d]
    if miss:
        print("%-12s skipped - not measured: %s" % (label, ", ".join(miss))); return
    c = sum(s(n) for n in common); b1 = sum(s(n) for n in br1)
    if br2 is None:
        print("%-12s lane skew %+6.1f ps" % (label, c + b1))
        adj(-(c + b1), common + br1, label); return
    b2 = sum(s(n) for n in br2)
    if "--balance" in sys.argv:          # branches cannot be tuned further: split what is left between the two orientations
        print("%-12s lane skew %+6.1f ps (orientation 1) %+6.1f ps (orientation 2)" % (label, c + b1, c + b2))
        adj(-(c + (b1 + b2) / 2), common, label + " common (balance)"); return
    m = max(min(-c, max(b1, b2)), min(b1, b2))
    print("%-12s lane skew %+6.1f ps (orientation 1) %+6.1f ps (orientation 2)" % (label, c + b1, c + b2))
    adj(-(c + m), common, label + " common"); adj(m - b1, br1, label + " side 1"); adj(m - b2, br2, label + " side 2")
for k in range(1, 5):
    lane("TX port %d" % k, ["HUB3_TXP%d" % k, "HUB3_TXCP%d" % k], ["SSTX1P_P%d" % k], ["SSTX2P_P%d" % k])
    lane("RX port %d" % k, ["HUB3_RXP%d" % k], ["SSRX1P_P%d" % k, "SSRX1CP_P%d" % k], ["SSRX2P_P%d" % k, "SSRX2CP_P%d" % k])
lane("upstream TX", ["HUB3_UP_TXP", "USB3_HOST1_SSRXP"], [])
lane("upstream RX", ["HUB3_UP_RXP"], [])
for p, o in d.items():
    if o["cls"] == "USB2" and abs(o["skew"]) > 30:
        print("%-12s %s %+6.1f ps" % ("USB 2", p, o["skew"]))
        adj(-o["skew"], [p], "USB2 " + p)
json.dump(plan, open(sys.argv[2], "w"), indent=1)
print("plan: %d adjustments, %.0f ps in all" % (len(plan), sum(x["ps"] for x in plan)))
