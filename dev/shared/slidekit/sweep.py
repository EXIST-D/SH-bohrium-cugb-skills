#!/usr/bin/env python3
"""dev sweep: run the slide Skills against many real-world templates (LibreOffice's bundled Impress templates converted to .pptx)
   generate (p2-07 scripts) with template T  ->  edit that deck (p2-07)  ->  adapt a reference deck into T (p2-09)
   usage: python sweep.py --templates DIR [--only NAME,NAME] [--skip-edit] [--skip-adapt]
"""
import argparse
import glob
import json
import os
import shutil
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
P2 = os.path.abspath(os.path.join(HERE, "../../../skills/cugb-p2"))
PY = sys.executable
S07 = os.path.join(P2, "deck-edit-ledger")
S09 = os.path.join(P2, "deck-template-adapter")
OUT = os.path.abspath(os.path.join(HERE, "../../../.build/slide-sweep"))
CASE = {"case_id": "SWEEP", "output_contract": ["case_id", "status", "editable_source", "export_artifact", "content_map", "compliance_checks", "exceptions"]}


def run(script, inp, work, out, args, stdin=None, timeout=600):
    t0 = time.time()
    r = subprocess.run([PY, "-W", "ignore", script, "--input", inp, "--work", work, "--out", out] + args, input=stdin, capture_output=True, text=True, timeout=timeout)
    return r.returncode, time.time() - t0, r.stdout + r.stderr


def result(out):
    try:
        return json.load(open(os.path.join(out, "result.json"), encoding="utf-8"))
    except Exception:
        return {}


def mkcase(d, paper, template=None, deck=None, workorder=None):
    if os.path.isdir(d):
        shutil.rmtree(d)
    os.makedirs(os.path.join(d, "artifacts"))
    shutil.copy(paper, os.path.join(d, "paper.pdf"))
    if template:
        shutil.copy(template, os.path.join(d, "artifacts", "target-template.pptx"))
    if deck:
        shutil.copy(deck, os.path.join(d, "artifacts", "starting-deck.pptx"))
    json.dump(CASE, open(os.path.join(d, "case.json"), "w"))
    json.dump(workorder or {}, open(os.path.join(d, "artifacts", "slide-workorder.json"), "w"))


def summarize(res):
    ex = res.get("exceptions") or []
    return {"status": res.get("status"), "n_exc": len(ex), "errors": [e[:160] for e in ex if e.startswith("[error]") or "error" in e[:20].lower() or "render" in e[:12]][:8]}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--templates", required=True, help="directory containing local .pptx templates")
    ap.add_argument("--only")
    ap.add_argument("--skip-edit", action="store_true")
    ap.add_argument("--skip-adapt", action="store_true")
    ap.add_argument("--skip-gen", action="store_true")
    a = ap.parse_args()
    templates = sorted(glob.glob(os.path.join(a.templates, "*.pptx")))
    if a.only:
        keep = a.only.split(",")
        templates = [t for t in templates if os.path.splitext(os.path.basename(t))[0] in keep]
    if not templates:
        ap.error("no .pptx templates matched")
    os.makedirs(OUT, exist_ok=True)
    paper = os.path.join(OUT, "example-paper.pdf")
    if not os.path.exists(paper):
        subprocess.run([PY, os.path.join(S07, "examples", "make_example_paper.py"), paper], check=True, capture_output=True)
    plan = open(os.path.join(S07, "examples", "example-generate-plan.txt"), encoding="utf-8").read()
    edits = open(os.path.join(S07, "examples", "example-edits.txt"), encoding="utf-8").read()
    summary = json.load(open(os.path.join(OUT, "summary.json"))) if os.path.exists(os.path.join(OUT, "summary.json")) else {}
    ref_deck = None
    for t in templates:
        name = os.path.splitext(os.path.basename(t))[0]
        base = os.path.join(OUT, name)
        row = summary.get(name, {})
        # ---- generate (p2-07 scripts, generate mode)
        g_in, g_w, g_o = base + "/gen-in", base + "/gen-work", base + "/gen-out"
        sc = os.path.join(S07, "scripts", "pslide.py")
        if not a.skip_gen:
            mkcase(g_in, paper, template=t, workorder={"mode": "generate", "total_slides": 8, "audience": "peers", "language": "en"})
            for d in (g_w, g_o):
                shutil.rmtree(d, ignore_errors=True)
            rc1, t1, o1 = run(sc, g_in, g_w, g_o, ["prepare"])
            rc2, t2, o2 = run(sc, g_in, g_w, g_o, ["ingest", "--drop-auto"], stdin=plan)
            rc3, t3, o3 = run(sc, g_in, g_w, g_o, ["make"])
            open(base + "/gen.log", "w").write(o1 + "\n=====\n" + o2 + "\n=====\n" + o3)
            row["gen"] = dict(summarize(result(g_o)), rc=[rc1, rc2, rc3], secs=round(t1 + t2 + t3, 1), crash=("Traceback" in o1 + o2 + o3))
        deck = os.path.join(g_o, "presentation.pptx")
        # ---- edit that deck (p2-07 edit mode)
        if not a.skip_edit and os.path.exists(deck):
            e_in, e_w, e_o = base + "/edit-in", base + "/edit-work", base + "/edit-out"
            mkcase(e_in, paper, template=t, deck=deck, workorder={"mode": "edit", "total_slides": 8, "audience": "visiting high-school students", "language": "en"})
            for d in (e_w, e_o):
                shutil.rmtree(d, ignore_errors=True)
            rc1, t1, o1 = run(sc, e_in, e_w, e_o, ["prepare"])
            rc2, t2, o2 = run(sc, e_in, e_w, e_o, ["edit"], stdin=edits)
            rc3, t3, o3 = run(sc, e_in, e_w, e_o, ["make"])
            open(base + "/edit.log", "w").write(o1 + "\n=====\n" + o2 + "\n=====\n" + o3)
            row["edit"] = dict(summarize(result(e_o)), rc=[rc1, rc2, rc3], secs=round(t1 + t2 + t3, 1), crash=("Traceback" in o1 + o2 + o3),
                               applied=o2.count("\nOK "), refused=o2.count("REFUSED") + o2.count("REJECTED"))
        # ---- adapt a reference deck (the first generated deck that worked) into this template (p2-09)
        if ref_deck is None and os.path.exists(deck) and name != "Vintage":
            ref_deck = deck
        if not a.skip_adapt and ref_deck:
            a_in, a_w, a_o = base + "/adapt-in", base + "/adapt-work", base + "/adapt-out"
            mkcase(a_in, paper, template=t, deck=ref_deck, workorder={"mode": "adapt", "total_slides": 8, "language": "en"})
            for d in (a_w, a_o):
                shutil.rmtree(d, ignore_errors=True)
            s9 = os.path.join(S09, "scripts", "pslide.py")
            rc1, t1, o1 = run(s9, a_in, a_w, a_o, ["prepare"])
            rc3, t3, o3 = run(s9, a_in, a_w, a_o, ["make"])
            open(base + "/adapt.log", "w").write(o1 + "\n=====\n" + o3)
            row["adapt"] = dict(summarize(result(a_o)), rc=[rc1, rc3], secs=round(t1 + t3, 1), crash=("Traceback" in o1 + o3))
        summary[name] = row
        json.dump(summary, open(os.path.join(OUT, "summary.json"), "w"), indent=1)
        print(name, json.dumps({k: (v.get("status"), v.get("n_exc"), v.get("crash"), v.get("rc")) for k, v in row.items()}), flush=True)


if __name__ == "__main__":
    main()
