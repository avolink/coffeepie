"""esd_merge.py SRC DST MAP.json   (KiCad's Python) - after routing the split nets: NET__E copper and pads get NET's
name back, and the two ESD pins of each net are linked by a short track under the part (pad centre to pad centre)."""
import json, sys
import pcbnew
from pcbnew import FromMM
src, dst, mapf = sys.argv[1:4]
m = json.load(open(mapf))
b = pcbnew.LoadBoard(src)
nets = b.GetNetsByName()
back = {o["new"]: o["net"] for o in m}
n = 0
for fp in b.GetFootprints():
    for p in fp.Pads():
        if p.GetNetname() in back:
            p.SetNet(nets[back[p.GetNetname()]]); n += 1
for t in b.GetTracks():
    if t.GetNetname() in back:
        t.SetNet(nets[back[t.GetNetname()]]); n += 1
links = 0
for o in m:
    fp = b.FindFootprintByReference(o["esd"])
    pp = [p for p in fp.Pads() if p.GetNumber() in o["pins"]]
    if len(pp) != 2:
        continue
    t = pcbnew.PCB_TRACK(b); t.SetNet(nets[o["net"]]); t.SetLayer(pcbnew.B_Cu if fp.IsFlipped() else pcbnew.F_Cu)
    t.SetStart(pp[0].GetPosition()); t.SetEnd(pp[1].GetPosition()); t.SetWidth(FromMM(0.15)); b.Add(t); links += 1
pcbnew.ZONE_FILLER(b).Fill(b.Zones())
pcbnew.SaveBoard(dst, b)
print("items renamed back: %d; ESD pin links added: %d" % (n, links))
