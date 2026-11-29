"""place.py SRC DST REF:x,y,rot[,B|F] [...] [--show REF,REF]   (KiCad's Python)
Sets parts down at x,y (mm) with the given orientation; ",B" / ",F" puts the part on that face (flipping it when it is
on the other one).  Copper is not touched (the router lays the connections again).  --show prints pad positions."""
import sys
import pcbnew
from pcbnew import FromMM, ToMM, VECTOR2I
b = pcbnew.LoadBoard(sys.argv[1])
args = sys.argv[3:]
show = args[args.index("--show") + 1].split(",") if "--show" in args else []
for a in args:
    if ":" not in a or a.startswith("--"):
        continue
    ref, spec = a.split(":")
    f = spec.split(",")
    fp = b.FindFootprintByReference(ref)
    if len(f) > 3:
        want_b = f[3].upper() == "B"
        if fp.IsFlipped() != want_b:
            fp.SetLayerAndFlip(pcbnew.B_Cu if want_b else pcbnew.F_Cu)
    fp.SetPosition(VECTOR2I(FromMM(float(f[0])), FromMM(float(f[1]))))
    fp.SetOrientationDegrees(float(f[2]))
    cy = fp.GetCourtyard(pcbnew.B_CrtYd if fp.IsFlipped() else pcbnew.F_CrtYd).BBox()
    print("%-6s %s at (%.2f, %.2f) rot %.0f courtyard [%.2f %.2f %.2f %.2f]" % (ref, "B" if fp.IsFlipped() else "F", float(f[0]), float(f[1]), fp.GetOrientationDegrees(),
          ToMM(cy.GetLeft()), ToMM(cy.GetTop()), ToMM(cy.GetRight()), ToMM(cy.GetBottom())))
for ref in show:
    fp = b.FindFootprintByReference(ref)
    print(ref, ":", "  ".join("%s(%.2f,%.2f)%s" % (q.GetNumber(), ToMM(q.GetPosition().x), ToMM(q.GetPosition().y), "=" + q.GetNetname()[:10]) for q in fp.Pads() if q.GetNumber()))
pcbnew.SaveBoard(sys.argv[2], b)
