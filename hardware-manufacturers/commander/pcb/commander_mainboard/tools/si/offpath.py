"""offpath.py BOARD NET [NET...] - copper of a net that is NOT on the shortest pad-to-pad path: how much, where."""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cunet
B = cunet.Board(sys.argv[1])
for net in sys.argv[2:]:
    pads = [x for x in B.pads[net] if x[0] in ("U1", "U10")] or list(cunet.far_pair(B, net))
    r = B.path(net, pads[0][2], pads[1][2])
    segs = [it for it in B.tracks[net] if it["kind"] == "s"]
    tot = sum(s["L"] for s in segs)
    on = set(r["segs"])
    off = [s for s in segs if s["u"] not in on]
    print("%s: all copper %.3f mm in %d pieces; path %.3f mm (%s) + %d vias; off the path %.3f mm in %d pieces" % (
        net, tot, len(segs), r["length"], ", ".join("%s %.2f" % kv for kv in sorted(r["by_layer"].items())), r["vias"], sum(s["L"] for s in off), len(off)))
    onlen = sum(s["L"] for s in segs if s["u"] in on)
    print("   pieces touched by the path sum to %.3f mm (the path uses only part of some pieces: %.3f mm skipped inside them)" % (onlen, onlen - r["length"] + sum(0 for _ in [0])))
    off.sort(key=lambda s: -s["L"])
    for s in off[:8]:
        print("   off: %s (%.3f, %.3f)-(%.3f, %.3f) %.3f mm" % (B.b.GetLayerName(s["layer"]), s["a"][0], s["a"][1], s["b"][0], s["b"][1], s["L"]))
