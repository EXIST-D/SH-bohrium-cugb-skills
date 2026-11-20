#!/usr/bin/env python3
"""Regenerate submission/examples/example_output/ and examples/minimal-example.md from REAL runs of the tool on the four fictional example papers."""
import os
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, "..", "submission")
KGB = os.path.join(ROOT, "scripts", "kgb.py")
WORK = os.path.join(HERE, "..", "work", "example_work")
EXD = os.path.join(ROOT, "examples")
OUT = os.path.join(EXD, "example_output")
PAPERS = [("a", "paper_a_cnn_cracks"), ("b", "paper_b_edge_devices"), ("c", "paper_c_news"), ("d", "paper_d_followup")]
shutil.rmtree(WORK, ignore_errors=True)
shutil.rmtree(OUT, ignore_errors=True)
os.makedirs(WORK)


def run(*args, cut=None, keep=None):
    r = subprocess.run([sys.executable, "-W", "ignore", KGB, *args], capture_output=True, text=True, cwd=EXD)
    out = (r.stdout + r.stderr).strip().replace(WORK, "W")
    lines = out.splitlines()
    if keep:
        lines = [l for l in lines if keep(l)]
    return "\n".join((l[:cut] if cut else l) for l in lines)


md = ["# Minimal example (real output of the tool on FICTIONAL papers)", "",
      "`papers/*.md` are four invented papers written for this example: their findings, numbers, DOIs and the dataset name are not real. Everything below is the output of the commands (long lines shortened with `...`). `example_output/` holds the files `export` wrote. "
      "Nothing here is a result of a platform case.", ""]
G = os.path.join(WORK, "G")
for k, name in PAPERS:
    w = os.path.join(WORK, name)
    o1 = run("prepare", "papers/%s.md" % name, "--work", w, cut=330)
    o2 = run("ingest", w, "kg_paper_%s.txt" % k, cut=300)
    o3 = run("add", w, "--graph", G, cut=330)
    md += ["## Paper %s: `%s`" % (k.upper(), name), "```bash", "python3 scripts/kgb.py prepare papers/%s.md --work W%s" % (name, k), "python3 scripts/kgb.py ingest W%s kg_paper_%s.txt" % (k, k), "python3 scripts/kgb.py add W%s --graph G" % k, "```", "```text", o1, "", o2, "", o3, "```", ""]
md += ["## Alignment review", "```bash", "python3 scripts/kgb.py align G", "```", "```text", run("align", G, cut=260), "```", ""]
queries = [("Which methods outperform Otsu thresholding, and is that settled? (edges + conflict)", ["query", G, "edges", "--rel", "outperforms", "--o", "Otsu thresholding"], "query G edges --rel outperforms --o 'Otsu thresholding'"),
           ("What is known about CNN? (ambiguous name: two nodes)", ["query", G, "node", "CNN"], "query G node CNN"),
           ("How are the Jetson-X board and Convolutional Neural Network connected?", ["query", G, "path", "Jetson-X board", "ConcreteCracks-5k", "--max-len", "4"], "query G path 'Jetson-X board' 'ConcreteCracks-5k' --max-len 4"),
           ("Where does the claim about the dataset's author come from? (provenance + strength)", ["query", G, "edges", "--rel", "proposed_by"], "query G edges --rel proposed_by"),
           ("What is undetermined?", ["query", G, "undetermined"], "query G undetermined")]
for i, (title, args, shown) in enumerate(queries, 1):
    md += ["## Query %d: %s" % (i, title), "```bash", "python3 scripts/kgb.py " + shown, "```", "```text", run(*args, cut=300), "```", ""]
md += ["## Export and integrity check", "```bash", "python3 scripts/kgb.py export G --out example_output", "python3 scripts/kgb.py validate G", "```", "```text", run("export", G, "--out", OUT, cut=420), run("validate", G, cut=300), "```", "",
       "## Mermaid sub-graph of the strongest edges (`example_output/graph.mmd`)", "```mermaid", open(os.path.join(OUT, "graph.mmd"), encoding="utf-8").read().strip(), "```", ""]
open(os.path.join(EXD, "minimal-example.md"), "w", encoding="utf-8").write("\n".join(md))
print("example written:", sorted(os.listdir(OUT)))
