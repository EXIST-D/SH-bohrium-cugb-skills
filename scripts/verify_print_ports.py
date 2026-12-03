"""Exercise installed 01/04 skills with source-bound counterexamples. Usage: python verify_print_ports.py SKILL OUTPUT."""
import csv
import json
import math
import os
from pathlib import Path
import subprocess
import sys
from xml.etree import ElementTree as ET

from PIL import Image
import pymupdf

skill, root = map(Path, sys.argv[1:3])
skill, root = skill.resolve(), root.resolve()
strict = "--check" in sys.argv[3:]
kind = json.loads((skill / "skill.json").read_text(encoding="utf8"))["default_kind"]


def run_case(name, files, spec, command="spec"):
    folder = root / name
    inp, out = folder / "input", folder / "out"
    inp.mkdir(parents=True)
    for key, value in files.items():
        (inp / key).write_text(value, encoding="utf8")
    env = dict(os.environ, FIGCTL_INPUT=str(inp), FIGCTL_WORK=str(folder / "work"),
               FIGCTL_OUT=str(out), PYTHONUTF8="1", PYTHONDONTWRITEBYTECODE="1")
    for op, data in [("prepare", None), (command, spec), ("make", None)]:
        result = subprocess.run([sys.executable, str(skill / "scripts/figctl.py"), op], env=env, input=data,
                                capture_output=True, encoding="utf8", timeout=120)
        (folder / (op + ".log")).write_text(result.stdout + result.stderr, encoding="utf8")
        assert result.returncode == 0, (op, result.stderr)
    return out


def inspect(out):
    svg = ET.parse(out / "figure.svg").getroot()
    with Image.open(out / "figure.png") as im:
        im.load()
        assert im.convert("L").getextrema()[0] < 200
        pixels = im.width
    with pymupdf.open(out / "figure.pdf") as doc:
        assert len(doc) == 1
        spans = [s for b in doc[0].get_text("dict")["blocks"] for l in b.get("lines", []) for s in l["spans"] if s["text"].strip()]
        pdf = {"width_mm": round(doc[0].rect.width * 25.4 / 72, 2),
               "min_pt": round(min(s["size"] for s in spans), 2) if spans else None}
    return {e.get("id"): e for e in svg.iter() if e.get("id")}, dict(svg_width=svg.get("width"), png_width=pixels, **pdf)


def node(key, name, group=None):
    return f"=== node {key}\nlabel: {name}\nkind: device\nsource: @E001\n" + (f"group: {group}\n" if group else "")


def edge(key, a, b, kind, extra=""):
    return f"=== edge {key}\nfrom: {a}\nto: {b}\ntype: {kind}\nsource: @E001\n{extra}\n"


if kind == "schematic":
    out = run_case("containment", {"source.txt": "Rack contains Relay and Motor. Motor is activated by Relay."},
                   "=== figure\nkind: schematic\nwidth_mm: 120\n=== group case\nlabel: Rack\nkind: container\nsource: @E001\n"
                   + node("r", "Relay", "case") + node("m", "Motor", "case")
                   + edge("right", "r", "m", "activates", "label: control")
                   + edge("reverse", "m", "r", "activates"))
    ids, metrics = inspect(out)
    def rect(key):
        box = ids[key]
        x, y, w, h = [float(box.get(k)) for k in ("x","y","width","height")]
        return x, y, x+w, y+h
    def encloses(a, b):
        return a[0]<=b[0] and a[1]<=b[1] and a[2]>=b[2] and a[3]>=b[3]
    metrics.update(contained=all(encloses(rect("group-case-box"), rect(k)) for k in ("node-r-box","node-m-box")),
                   forward="edge-right" in ids, reversed_drawn="edge-reverse" in ids)
    label = rect("edge-right-label-bg")
    metrics["label_hits_node"] = any(min(label[2], b[2])>max(label[0], b[0]) and min(label[3], b[3])>max(label[1], b[1])
                                      for b in (rect("node-r-box"),rect("node-m-box")))
    x, y = map(float, ids["edge-right-head"].get("points").split()[0].split(","))
    target = rect("node-m-box")
    metrics["arrow_at_motor"] = (target[0]-.02 <= x <= target[2]+.02 and target[1]-.02 <= y <= target[3]+.02 and
                                 min(abs(x-target[0]), abs(x-target[2]), abs(y-target[1]), abs(y-target[3])) < .02)
    source = ('<svg xmlns="http://www.w3.org/2000/svg" width="240" height="90" viewBox="0 0 240 90">'
              '<g id="module"><rect id="housing" x="10" y="10" width="85" height="40" fill="#888888"/></g>'
              '<rect id="protected" x="120" y="10" width="85" height="40" fill="#888888"/>'
              '<text id="caption" x="10" y="72">Relay module</text></svg>')
    out = run_case("local-edit", {"target.svg":source, "figure-workorder.json":'{"mode":"edit","source_svg":"target.svg"}'},
                   "=== edit recolor_module\nop: recolor\ntarget: module\nfrom: #888888\nto: #008080\nreason: distinguish selected module", "edit")
    after, _ = inspect(out)
    original = {e.get("id"):e for e in ET.fromstring(source).iter() if e.get("id")}
    metrics["recolored"] = after["housing"].get("fill")
    metrics["protected_equal"] = all(ET.tostring(after[k]) == ET.tostring(original[k]) for k in ("protected","caption"))
    ok = (metrics["contained"] and metrics["forward"] and metrics["arrow_at_motor"] and not metrics["reversed_drawn"] and not metrics["label_hits_node"]
          and metrics["width_mm"] == 120 and metrics["protected_equal"] and metrics["recolored"] == "#008080")
else:
    source = ("Pump outlet P1 sends water to Cell inlet W1 if sampling. "
              "Pump outlet P2 sends water to Cell inlet W2 if flushing. "
              "Cell sends readings to Logger. Logger sends data to Display.")
    spec = "=== figure\nkind: apparatus\nwidth_mm: 85\nfont: 15\n" + "".join(node(k.lower(), k) for k in ("Pump","Cell","Logger","Display"))
    for key, condition, target in [("sample","sampling","W1"),("flush","flushing","W2"),("mixed","sampling","W2")]:
        spec += edge(key,"pump","cell","material_flow",f"from_port: {'P2' if key=='flush' else 'P1'}\nto_port: {target}\ncondition: {condition}")
    spec += edge("read","cell","logger","signal_flow") + edge("log","logger","display","signal_flow")
    out = run_case("two-modes", {"source.txt":source}, spec)
    ids, metrics = inspect(out)
    metrics["edges"] = [k for k in ("sample","flush","mixed","read","log") if "edge-"+k in ids]
    metrics["ports_visible"] = all("edge-"+k in ids and t in "".join(ids["edge-"+k].itertext()) for k,t in
                                    (("sample","P1"),("sample","W1"),("flush","P2"),("flush","W2")))
    ports_file = out / "connection_ports.csv"
    ports = list(csv.DictReader(ports_file.read_text(encoding="utf8").splitlines())) if ports_file.exists() else []
    target_ports = {r["edge_id"]:r for r in ports if r["endpoint"] == "to"}
    def tip_matches(edge_id, name):
        r = target_ports.get(edge_id)
        if not r or r["source_port"] != name or edge_id+"-head" not in ids:
            return False
        tip = tuple(map(float, ids[edge_id+"-head"].get("points").split()[0].split(",")))
        return math.dist(tip, (float(r["svg_x"]),float(r["svg_y"]))) < .02
    metrics["arrow_at_ports"] = tip_matches("edge-sample","W1") and tip_matches("edge-flush","W2")
    metrics["distinct_strokes"] = ("edge-read-line" in ids and "edge-sample-line" in ids and
                                   ids["edge-read-line"].get("stroke-dasharray") != ids["edge-sample-line"].get("stroke-dasharray"))
    metrics["export_issues"] = [i["code"] for i in json.loads((out / "issues.json").read_text(encoding="utf8"))
                                if i["level"] == "error" and i["where"] != "edge mixed"]
    ok = (metrics["edges"] == ["sample","flush","read","log"] and metrics["ports_visible"] and metrics["distinct_strokes"] and metrics["arrow_at_ports"]
          and metrics["min_pt"] >= 5.995 and abs(metrics["width_mm"]-85)<0.01 and not metrics["export_issues"])
    out = run_case("decision", {"source.txt": "Inspection precedes Release if approved. Inspection precedes Hold if not approved."},
                   "=== figure\nkind: route\nwidth_mm: 140\n" + node("i","Inspection").replace("kind: device","kind: decision")
                   + node("r","Release") + node("h","Hold") + edge("release","i","r","precedes","condition: approved")
                   + edge("hold","i","h","precedes","condition: not approved") + edge("false","i","h","precedes","condition: approved")
                   + edge("reverse","h","i","precedes","condition: not approved"))
    ids, _ = inspect(out)
    metrics["decision"] = ids["node-i-box"].tag.endswith("polygon")
    metrics["signed_conditions"] = [k for k in ("release","hold","false","reverse") if "edge-"+k in ids]
    ok = ok and metrics["decision"] and metrics["signed_conditions"] == ["release","hold"]
print(json.dumps(metrics, ensure_ascii=False), flush=True)
(root / "metrics.json").write_text(json.dumps(metrics, indent=2), encoding="utf8")
if strict:
    assert ok, metrics

