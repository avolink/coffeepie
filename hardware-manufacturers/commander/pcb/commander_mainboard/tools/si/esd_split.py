"""esd_split.py SRC DST MAP.json [--match REGEX]   (KiCad's Python)
Prepares flow-through routing of ESD arrays: every net (matching REGEX, default SuperSpeed) that has a TPD4E05U06 with
two pins on it and two end pads is split in two for the router - NET keeps one end pad + one ESD pin, NET__E gets the
other ESD pin + the other end pad (the split that gives the shorter total).  All copper of NET is taken off.
MAP.json records what esd_merge.py needs to put the names back and to link the two ESD pins under the part."""
import json, math, re, sys
import pcbnew
from pcbnew import ToMM
src, dst, mapf = sys.argv[1:4]
rx = re.compile(sys.argv[sys.argv.index("--match") + 1] if "--match" in sys.argv else r"SS(TX|RX)\d[PN]_P\d")
b = pcbnew.LoadBoard(src)
pads = {}
for fp in b.GetFootprints():
    for p in fp.Pads():
        if p.GetNetname():
            pads.setdefault(p.GetNetname(), []).append((fp, p))
xy = lambda p: (ToMM(p.GetPosition().x), ToMM(p.GetPosition().y))
out = []
todo = []
for net in sorted(pads):
    if not rx.fullmatch(net):
        continue
    esd = [(fp, p) for fp, p in pads[net] if "TPD4E05" in fp.GetValue()]
    ends = [(fp, p) for fp, p in pads[net] if "TPD4E05" not in fp.GetValue()]
    if len(esd) != 2 or len(ends) != 2 or esd[0][0].GetReference() != esd[1][0].GetReference():
        print("%s: skipped (%d ESD pins, %d end pads)" % (net, len(esd), len(ends))); continue
    d = lambda a, c: math.dist(xy(a[1]), xy(c[1]))
    # two ways to split; take the shorter
    c1 = d(ends[0], esd[0]) + d(ends[1], esd[1]); c2 = d(ends[0], esd[1]) + d(ends[1], esd[0])
    keep_end, keep_esd, move_end, move_esd = (ends[0], esd[0], ends[1], esd[1]) if c1 <= c2 else (ends[0], esd[1], ends[1], esd[0])
    todo.append((net, move_end, move_esd))
    out.append(dict(net=net, new=net + "__E", esd=esd[0][0].GetReference(), pins=[esd[0][1].GetNumber(), esd[1][1].GetNumber()],
                    a=[keep_end[0].GetReference() + "." + keep_end[1].GetNumber(), keep_esd[0].GetReference() + "." + keep_esd[1].GetNumber()],
                    e=[move_esd[0].GetReference() + "." + move_esd[1].GetNumber(), move_end[0].GetReference() + "." + move_end[1].GetNumber()],
                    est=round(min(c1, c2), 1)))
names = {o["net"] for o in out}
for net, move_end, move_esd in todo:
    ni = pcbnew.NETINFO_ITEM(b, net + "__E"); b.Add(ni)
nets = b.GetNetsByName()
for net, move_end, move_esd in todo:
    move_end[1].SetNet(nets[net + "__E"]); move_esd[1].SetNet(nets[net + "__E"])
gone = [t for t in b.GetTracks() if t.GetNetname() in names]
print("nets split: %d; copper pieces taken off: %d" % (len(out), len(gone)))
for t in gone:
    b.Remove(t)
pcbnew.ZONE_FILLER(b).Fill(b.Zones())
pcbnew.SaveBoard(dst, b)
json.dump(out, open(mapf, "w"), indent=1)
