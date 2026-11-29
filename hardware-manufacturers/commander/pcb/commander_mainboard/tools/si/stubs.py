"""stubs.py BOARD [REGEX] - for every net with an ESD part tapped on it: how far the ESD pad hangs off the signal
path (stub length = (path end1-ESD + path ESD-end2 - path end1-end2) / 2); 0 means the signal runs through the pad."""
import os, re, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cunet
B = cunet.Board(sys.argv[1])
rx = re.compile(sys.argv[2] if len(sys.argv) > 2 else r"SS|USB|HDMI")
rows = []
for net in sorted(B.pads):
    if not rx.search(net):
        continue
    esd = [x for x in B.pads[net] if cunet.ESD.search(x[3])]
    if not esd:
        continue
    ep = cunet.far_pair(B, net)
    if not ep:
        continue
    main = B.path(net, ep[0][2], ep[1][2])
    if not main:
        continue
    best = None
    for e in esd:
        a = B.path(net, ep[0][2], e[2]); c = B.path(net, e[2], ep[1][2])
        if a and c:
            stub = (a["length"] + c["length"] - main["length"]) / 2
            if best is None or stub < best[0]:
                best = (stub, e[0] + "." + e[1])
    if best:
        rows.append((best[0], net, best[1], main["length"]))
rows.sort(reverse=True)
for s, net, pad, L in rows:
    print("%-20s stub %5.2f mm to %-9s (signal path %.1f mm)%s" % (net, s, pad, L, "  <<" if s > 2.0 else ""))
print("%d nets with ESD taps; stubs over 2 mm: %d; longest %.2f mm" % (len(rows), sum(1 for r in rows if r[0] > 2.0), rows[0][0] if rows else 0))
