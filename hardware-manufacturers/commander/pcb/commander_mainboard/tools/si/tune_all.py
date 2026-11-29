"""tune_all.py DIR START TAG PLANNER [--match REGEX] [--normal N] [--no-balance] [--tuner tune.py] [--plan-args ...]
measure -> plan -> tune -> DRC: N normal rounds, a relaxed round, a balance round, final measure. Compact output."""
import os, re, shutil, subprocess, sys
HERE = os.path.dirname(os.path.abspath(__file__))
PY = r"C:\Program Files\KiCad\10.0\bin\python.exe"
d, start, tag, planner = sys.argv[1:5]
args = sys.argv[5:]
match = args[args.index("--match") + 1] if "--match" in args else None
normal = int(args[args.index("--normal") + 1]) if "--normal" in args else 2
tuner = args[args.index("--tuner") + 1] if "--tuner" in args else "tune_z.py"
pargs = args[args.index("--plan-args") + 1].split() if "--plan-args" in args else []
show = re.compile(r"lane skew|USB 2|skipped|group|pair ")

def run(cmd):
    r = subprocess.run(cmd, capture_output=True, text=True, errors="replace")
    return [ln for ln in (r.stdout + r.stderr).splitlines() if "memory leak" not in ln]

def measure(name):
    cmd = [PY, "-I", os.path.join(HERE, "lane.py"), os.path.join(d, name + ".kicad_pcb"), "--json", os.path.join(HERE, name + "_lane.json")]
    if match:
        cmd += ["--match", match]
    for ln in run(cmd):
        if re.search(r"NO COPPER|^pairs|Traceback|Error", ln):
            print(ln[:200], flush=True)

def step(src, dst, plan_extra, tune_extra, quiet):
    measure(src)
    pj = os.path.join(HERE, dst + "_plan.json")
    out = run([PY, "-I", planner, os.path.join(HERE, src + "_lane.json"), pj] + pargs + plan_extra)
    for ln in out:
        if (not quiet and show.search(ln)) or "plan:" in ln or "Traceback" in ln or "Error" in ln:
            print(ln[:200], flush=True)
    for ln in run([PY, os.path.join(HERE, tuner), os.path.join(d, src + ".kicad_pcb"), os.path.join(d, dst + ".kicad_pcb"), pj] + tune_extra):
        if re.search(r"^tuned|Traceback|Error", ln):
            print(ln[:200], flush=True)
    for e in (".kicad_pro", ".kicad_dru"):
        if os.path.exists(os.path.join(d, src + e)):
            shutil.copyfile(os.path.join(d, src + e), os.path.join(d, dst + e))
    for ln in run([PY, "-I", os.path.join(HERE, "drcq.py"), os.path.join(d, dst + ".kicad_pcb")]):
        print(ln[:300], flush=True)

cur = start
for i in range(1, normal + 1):
    print("=== normal %d" % i, flush=True)
    step(cur, "%sn%d" % (tag, i), [], [], i > 1); cur = "%sn%d" % (tag, i)
print("=== relaxed", flush=True)
step(cur, tag + "r", [], ["--amin", "0.2", "--minseg", "0.7"], True); cur = tag + "r"
if "--no-balance" not in args:
    print("=== balance", flush=True)
    step(cur, tag + "b", ["--balance"], ["--amin", "0.2", "--minseg", "0.7"], True); cur = tag + "b"
print("=== final: " + cur, flush=True)
measure(cur)
for ln in run([PY, "-I", planner, os.path.join(HERE, cur + "_lane.json"), os.path.join(HERE, cur + "_resid.json")] + pargs):
    if show.search(ln) or "plan:" in ln:
        print(ln[:200], flush=True)

