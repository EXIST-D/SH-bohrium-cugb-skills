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
    contract = ["case_id","status","editable_source","export_artifact","content_map","compliance_checks","exceptions"]
    (inp/"case.json").write_text(json.dumps({"case_id":name, "output_contract":contract}), encoding="utf8")
    for key, value in files.items():
        (inp / key).write_text(value, encoding="utf8")
    env = dict(os.environ, FIGCTL_INPUT=str(inp), FIGCTL_WORK=str(folder / "work"),
               FIGCTL_OUT=str(out), PYTHONUTF8="1", PYTHONDONTWRITEBYTECODE="1")
    for op, data in [("prepare", None), (command, spec), ("make", None)]:
        result = subprocess.run([sys.executable, str(skill / "scripts/figctl.py"), op], env=env, input=data,
                                capture_output=True, encoding="utf8", timeout=120)
        (folder / (op + ".log")).write_text(result.stdout + result.stderr, encoding="utf8")
        assert result.returncode == 0, (op, result.stderr)
    result = json.loads((out/"result.json").read_text(encoding="utf8"))
    assert result["case_id"] == name and all(result.get(k) is not None for k in contract)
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
    source = "Relay activates Motor under load but inhibits Motor in standby. Sensor senses current."
    pairs = [("on","r","m","activates","under load"), ("off","r","m","inhibits","in standby"),
             ("wrong-sign","r","m","activates","in standby"), ("reverse","m","r","inhibits","in standby"),
             ("bystander","s","m","inhibits","in standby")]
    spec = "=== figure\nkind: schematic\nwidth_mm: 120\n" + node("r","Relay") + node("m","Motor") + node("s","Sensor")
    spec += "".join(edge(key,a,b,kind_, "condition: " + condition) for key,a,b,kind_,condition in pairs)
    ids, _ = inspect(run_case("shared-subject", {"source.txt":source}, spec))
    metrics["condition_labels"] = {key:" ".join("".join(ids["edge-"+key].itertext()).split())
                                   for key,*_ in pairs if "edge-"+key in ids}
    ok = ok and metrics["condition_labels"] == {"on":"under load","off":"in standby"}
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
if kind == "schematic":
    source = ("Assembly contains the Control module. Control module contains Relay and Timer. "
              "Cabinet contains Fuse. Display is a separate instrument.")
    def group(key, label, parent=None):
        return f"=== group {key}\nkind: container\nlabel: {label}\nsource: @E001\n" + (f"parent: {parent}\n" if parent else "")
    spec = ("=== figure\nkind: schematic\nwidth_mm: 120\n"
            + group("assembly", "Assembly") + group("control", "Control module", "assembly") + group("cab", "Cabinet")
            + node("relay", "Relay", "control") + "membership_source: @E001\n" + node("fuse", "Fuse", "cab")
            + node("timer", "Timer", "control") + node("display", "Display"))
    out = run_case("assembly", {"source.txt": source}, spec)
    ids, pdf = inspect(out)
    svgroot = ET.parse(out / "figure.svg").getroot()
    parent = {c.get("id"): p.get("id") for p in svgroot.iter() for c in p}
    hierarchy = {"group-control": "group-assembly", "node-relay": "group-control",
                 "node-timer": "group-control", "node-fuse": "group-cab"}
    count = sum(parent.get(k) == v for k,v in hierarchy.items())
    false_inside = [k for k in ("node-fuse-box", "node-display-box") if encloses(rect("group-assembly-box"), rect(k))]
    metrics["assembly"] = dict(nested=count, outsiders_inside=false_inside, **pdf)
    ok = ok and count == 4 and not false_inside and pdf["min_pt"] >= 6
    if count == 4:
        source_svg = (out/"figure.svg").read_text(encoding="utf8")
        fill = ids["node-relay-box"].get("fill")
        edit_out = run_case("assembly-edit", {"target.svg":source_svg,
            "figure-workorder.json":'{"mode":"edit","source_svg":"target.svg"}'},
            "=== edit highlight\nop: recolor\ntarget: group-assembly\nfrom: "+fill+
            "\nto: #83bad9\nreason: Highlight the selected assembly", "edit")
        edited, _ = inspect(edit_out)
        metrics["assembly"]["children_changed"] = all(edited[k].get("fill") == "#83bad9" for k in ("node-relay-box","node-timer-box"))
        metrics["assembly"]["peer_subtrees_equal"] = all(ET.tostring(edited[k]) == ET.tostring(ids[k]) for k in ("group-cab","node-display"))
        ok = ok and metrics["assembly"]["children_changed"] and metrics["assembly"]["peer_subtrees_equal"]
    bad = spec.replace(node("display", "Display"), node("display", "Display", "control") + "membership_source: @E001\n")
    ids, _ = inspect(run_case("disputed-membership", {"source.txt":source}, bad))
    metrics["unsupported_membership_detached"] = ("node-display" in ids
        and "node-display" not in {el.get("id") for el in ids["group-control"].iter()}
        and not encloses(rect("group-control-box"), rect("node-display-box")))
    ok = ok and metrics["unsupported_membership_detached"]
else:
    source = ("Pump outlet P1 sends water to Cell inlet W1 if sampling. "
              "Pump outlet P1 sends water to Tank inlet T1 if flushing. Cell sends readings to Logger.")
    spec = "=== figure\nkind: apparatus\nwidth_mm: 85\n" + "".join(node(n.lower(), n) for n in ("Pump", "Cell", "Tank", "Logger"))
    spec += edge("sample", "pump", "cell", "material_flow", "from_port: P1\nto_port: W1\ncondition: sampling")
    spec += edge("flush", "pump", "tank", "material_flow", "from_port: P1\nto_port: T1\ncondition: flushing")
    spec += edge("data", "cell", "logger", "signal_flow")
    out = run_case("shared-nozzle", {"source.txt": source}, spec)
    ids, pdf = inspect(out)
    def start(key):
        el = ids["edge-"+key+"-line"]
        return (el.get("points").split()[0] if el.get("points") else el.get("x1")+","+el.get("y1"))
    points = [start(k) for k in ("sample", "flush")]
    metrics["nozzle"] = dict(points=points, drawn=all("edge-"+k in ids for k in ("sample","flush","data")), **pdf)
    def shaft_part(key):
        el = ids["edge-"+key+"-line"]
        if el.get("points"):
            pts = [tuple(map(float,p.split(","))) for p in el.get("points").split()]
        else:
            pts = [(float(el.get("x"+i)),float(el.get("y"+i))) for i in ("1","2")]
        return zip(pts,pts[1:])
    def hits_caption(p, q, box):
        lo, hi = 0., 1.
        for u,v,left,width in zip(p,q,("x","y"),("width","height")):
            l = float(box.get(left)); r = l+float(box.get(width))
            if u == v:
                if not l < u < r:
                    return False
            else:
                a,b = sorted(((l-u)/(v-u),(r-u)/(v-u)))
                lo,hi = max(lo,a),min(hi,b)
        return lo < hi
    hits = [(cap,key) for cap in ("sample","flush") for key in ("sample","flush","data")
            if any(hits_caption(p,q,ids["edge-"+cap+"-label-bg"]) for p,q in shaft_part(key))]
    metrics["nozzle"]["labels_covering_shafts"] = hits
    ok = ok and not hits and len(set(points)) == 1 and metrics["nozzle"]["drawn"] and pdf["min_pt"] >= 6
    source = ("Pump sends water to Cell if not flushing. Pump does not send water to Tank. "
              "Cell may send readings to Logger.")
    spec = "=== figure\nkind: apparatus\nwidth_mm: 85\n" + "".join(node(n.lower(), n) for n in ("Pump","Cell","Tank","Logger"))
    spec += edge("open","pump","cell","material_flow","condition: not flushing")
    spec += edge("closed","pump","tank","material_flow") + edge("uncertain","cell","logger","signal_flow")
    out = run_case("states", {"source.txt":source}, spec)
    ids, _ = inspect(out)
    issues = json.loads((out / "issues.json").read_text(encoding="utf8"))
    metrics["states"] = dict(drawn=[k for k in ("open","closed","uncertain") if "edge-"+k in ids],
                             exceptions=sorted(i["code"] for i in issues if i["code"] in ("STREAM_INACTIVE","STREAM_UNCERTAIN")))
    ok = ok and metrics["states"] == {"drawn":["open"], "exceptions":["STREAM_INACTIVE","STREAM_UNCERTAIN"]}
    states = list(csv.DictReader((out / "stream_states.csv").read_text(encoding="utf8").splitlines()))
    metrics["operating_states"] = {row["edge_id"]: row["state"] for row in states}
    ok = ok and metrics["operating_states"] == {"closed":"inactive", "open":"active", "uncertain":"unknown"}

    source = ("Cell inlet W1 receives water from outlet P1 on Pump. "
              "Water is delivered to inlet T1 on Tank by outlet P2 on Pump. "
              "Pump sends water to Tank beside Monitor.")
    spec = "=== figure\nkind: apparatus\n" + "".join(
        node(name.lower(), name) for name in ("Pump", "Cell", "Tank", "Monitor"))
    spec += edge("receives", "pump", "cell", "material_flow",
                 "from_port: P1\nto_port: W1")
    spec += edge("passive", "pump", "tank", "material_flow",
                 "from_port: P2\nto_port: T1")
    spec += edge("reversed_receives", "cell", "pump", "material_flow",
                 "from_port: W1\nto_port: P1")
    spec += edge("nearby", "pump", "monitor", "material_flow")
    workorder = {"figure_kind": "apparatus", "export": {"width_mm": 85.5, "dpi": 450,
                 "min_font_pt": 7.5}}
    out = run_case("explicit-endpoints", {"source.txt": source,
                   "figure-workorder.json": json.dumps(workorder)}, spec)
    ids, print_facts = inspect(out)
    result = json.loads((out / "result.json").read_text(encoding="utf8"))
    version = json.loads((out / "figure.source.json").read_text(encoding="utf8"))
    with Image.open(out / "figure.png") as png:
        raster_dpi = png.info["dpi"][0]
    issues = json.loads((out / "issues.json").read_text(encoding="utf8"))
    outcomes = {i["where"]: i["code"] for i in issues if i["level"] == "error"}
    metrics["explicit_endpoints"] = {
        "drawn": [key for key in ("receives", "passive", "reversed_receives", "nearby") if "edge-" + key in ids],
        "reversed_issue": outcomes.get("edge reversed_receives"),
        "nearby_issue": outcomes.get("edge nearby"),
        "minimum_font_requirement": version["figure"].get("min_font_pt"),
        "reported_dpi": result["export_artifact"]["dpi"],
        "png_dpi": round(raster_dpi, 2),
        **print_facts,
    }
    ok = ok and metrics["explicit_endpoints"]["drawn"] == ["receives", "passive"]
    ok = ok and (outcomes.get("edge reversed_receives"), outcomes.get("edge nearby")) == (
        "STREAM_REVERSED", "STREAM_UNVERIFIED")
    ok = ok and (print_facts["svg_width"] == "85.5mm" and print_facts["width_mm"] == 85.5
                 and print_facts["min_pt"] >= 7.5
                 and abs(print_facts["png_width"] - 85.5 * 450 / 25.4) < 2
                 and abs(raster_dpi - 450) < 0.1 and result["export_artifact"]["dpi"] == 450
                 and version["figure"].get("min_font_pt") == 7.5)
if kind == "schematic":
    source = "Rack is composed of Relay and Motor. Relay activates Motor. Display sits beside Rack."
    spec = "=== figure\nkind: schematic\nwidth_mm: 120\n" + group("rack","Rack")
    for k, name in (("r","Relay"),("m","Motor"),("d","Display")):
        spec += node(k,name,"rack")+"membership_source: @E001\n"
    spec += edge("drive","r","m","activates")
    result_dir = run_case("mixed-composition", {"source.txt":source},spec)
    ids, _ = inspect(result_dir)
    members = {e.get("id") for e in ids["group-rack"].iter()}
    metrics["mixed_composition"] = sorted(members.intersection({"node-r","node-m","edge-drive","node-d"}))
    ok = ok and metrics["mixed_composition"] == ["edge-drive","node-m","node-r"] and "node-d" in ids

    original = ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 200 100" width="200" height="100">'
                '<rect width="200" height="100" fill="white"/>'
                '<rect id="sensor" width="60" height="60" x="20" y="20" fill="#888888" style="fill:#888888"/>'
                '<rect id="peer" width="60" height="60" x="120" y="20" fill="#888888"/>'
                '<text x="20" y="95">Sensor</text></svg>')
    dest = run_case("visible-paint", {"source.svg":original,"figure-workorder.json":'{"mode":"edit","source_svg":"source.svg"}'},
                    "=== edit selected\nop: recolor\ntarget: sensor\nfrom: #888888\nto: #008080\nreason: highlight selected sensor","edit")
    ids, _ = inspect(dest)
    with Image.open(dest/"figure.png") as im:
        png = list(im.convert("RGB").getpixel((im.width//4,im.height//2)))
        peer = list(im.convert("RGB").getpixel((3*im.width//4,im.height//2)))
    with pymupdf.open(dest/"figure.pdf") as doc:
        pix = doc[0].get_pixmap(alpha=False)
        pdf = list(pix.pixel(pix.width//4,pix.height//2))
    metrics["visible_paint"] = dict(png=png,pdf=pdf,peer=peer)
    ok = ok and all(max(abs(x-y) for x,y in zip(rgb,(0,128,128))) < 4 for rgb in (png,pdf))
    ok = ok and max(abs(x-136) for x in peer)<4 and ids["peer"].get("fill")=="#888888"
else:
    source = ("Pump sends nitrogen to Cell at an unknown rate. "
              "Cell may send water to Tank at an unknown rate. Tank sends readings to Logger.")
    spec = "=== figure\nkind: apparatus\nwidth_mm: 85\n" + "".join(node(n.lower(), n) for n in ("Pump","Cell","Tank","Logger"))
    spec += edge("gas","pump","cell","material_flow") + edge("possible","cell","tank","material_flow") + edge("read","tank","logger","signal_flow")
    dest = run_case("unknown-parameter",{"source.txt":source},spec)
    ids, pdf = inspect(dest)
    metrics["unknown_parameter"] = dict(drawn=[k for k in ("gas","possible","read") if "edge-"+k in ids], **pdf)
    ok = ok and metrics["unknown_parameter"]["drawn"]==["gas","read"] and pdf["width_mm"]==85
print(json.dumps(metrics, ensure_ascii=False), flush=True)
(root / "metrics.json").write_text(json.dumps(metrics, indent=2), encoding="utf8")
if strict:
    assert ok, metrics

