"""drcq.py BOARD [--copy-from MASTER_DIR/PRJ] [--refill] - make sure .kicad_pro/.kicad_dru sit beside BOARD (copied from
the master project if missing), run kicad-cli DRC to BOARD_drc.json and print counts per type + unconnected."""
import collections, json, os, shutil, subprocess, sys
brd = sys.argv[1]
stem = os.path.splitext(brd)[0]
if "--copy-from" in sys.argv:
    m = sys.argv[sys.argv.index("--copy-from") + 1]
    for ext in (".kicad_pro", ".kicad_dru"):
        if os.path.exists(m + ext) and not os.path.exists(stem + ext):
            shutil.copyfile(m + ext, stem + ext)
cli = r"C:\Program Files\KiCad\10.0\bin\kicad-cli.exe"
out = stem + "_drc.json"
cmd = [cli, "pcb", "drc", "--format", "json", "--severity-all", "--units", "mm", "-o", out, brd]
if "--refill" in sys.argv:
    cmd.insert(3, "--refill-zones")
subprocess.run(cmd, capture_output=True, text=True)
d = json.load(open(out, encoding="utf-8"))
c = collections.Counter(v["type"] for v in d["violations"])
print("DRC %s: %s | unconnected %d" % (os.path.basename(brd), ", ".join("%s %d" % kv for kv in sorted(c.items())), len(d["unconnected_items"])))
if "-v" in sys.argv:
    for u in d["unconnected_items"]:
        print("   open:", " | ".join(i["description"] for i in u["items"]))
    for v in d["violations"]:
        if v["type"] in sys.argv:
            print("   %s: %s | %s" % (v["type"], v["description"][-60:], " | ".join(i["description"] for i in v["items"])))
