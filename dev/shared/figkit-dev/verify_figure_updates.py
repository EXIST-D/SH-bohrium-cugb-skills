"""Run the five submission CLIs on fresh fixtures. Pass a directory for the resulting evidence."""
import csv
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from xml.etree import ElementTree as ET

BASE = Path(__file__).resolve().parents[3] / "skills" / "cugb-p2"
SKILLS = {
    "01": "sci-schematic-ledger",
    "02": "sci-chart-ledger",
    "03": "pathway-figure-ledger",
    "04": "apparatus-route-ledger",
    "05": "graphical-abstract-ledger",
}
WORK = Path(sys.argv[1]).resolve()
WORK.mkdir(parents=True, exist_ok=True)


def build(n, source, spec, table=None):
    root = Path(tempfile.mkdtemp(prefix=n+"-", dir=WORK))
    inp = root / "input"
    inp.mkdir()
    (inp / "source.txt").write_text(source, encoding="utf8")
    if table:
        (inp / "data.csv").write_text(table, encoding="utf8")
    cli = BASE / SKILLS[n] / "scripts" / "figctl.py"
    env = dict(os.environ, FIGCTL_INPUT=str(inp), FIGCTL_WORK=str(root/"work"), FIGCTL_OUT=str(root/"out"),
               PYTHONUTF8="1", PYTHONIOENCODING="utf-8", PYTHONDONTWRITEBYTECODE="1")
    for cmd, stdin in (("prepare", None), ("spec", spec), ("make", None)):
        r = subprocess.run([sys.executable, str(cli), cmd], input=stdin, encoding="utf8", env=env,
                           capture_output=True, timeout=120)
        (root / (cmd+".log")).write_text(r.stdout+r.stderr, encoding="utf8")
        if r.returncode:
            raise RuntimeError(str(root)+" "+cmd+" "+(r.stdout+r.stderr)[-400:])
    return root / "out"


def issues(out):
    return {v["code"] for v in json.loads((out/"issues.json").read_text(encoding="utf8"))}


def ids(out):
    return {el.get("id") for el in ET.parse(out/"figure.svg").iter()}


out = build("01", "The valve is visible.", """=== figure
kind: schematic
=== group shell
parent: inner
=== group inner
parent: shell
=== node valve
label: valve
source: @E001.1""")
assert "GROUP_CYCLE" in issues(out) and "node-valve" in ids(out)
sys.path.insert(0, str(BASE / SKILLS["01"] / "scripts"))
import svgedit
from lxml import etree
tree = etree.ElementTree(etree.fromstring(b'<svg xmlns="http://www.w3.org/2000/svg"><text id="label"><tspan>Flow ra</tspan><tspan font-style="italic">te</tspan> (L/s)</text></svg>'))
op = dict(id="e", op="replace_text", target="label", old="rate", text="speed", reason="copy edit")
assert svgedit.apply_op(tree, op)[0] and not svgedit.apply_op(tree, op)[0]
assert tree.xpath("string(//*[local-name()='text'])") == "Flow speed (L/s)"
assert tree.xpath("count(//*[@font-style='italic'])") == 1
print("01 cyclic groups terminate, valid node retained, cross-span replacement preserves formatting", flush=True)

out = build("02", "The error bar is SEM.", """=== figure
kind: chart
=== chart c
type: bar
data: D:data
x: Group
y: Value
sample: Sample
agg: mean
error: sem""", "Group,Sample,Value\nA,u,2\nA,u,4\nA,v,9\nB,w,8\n")
rows = json.loads((out/"datamap.json").read_text(encoding="utf8"))
a,b = sorted(rows, key=lambda r:r["category"])
assert float(a["value_in_source"]) == 6 and float(a["error_bar"]) == 3 and a["sample_rows"] == {"u":[1,2],"v":[3]}
assert not b["error_bar"]
print("02 equal-weight sample means, SEM and singleton checked against source rows", flush=True)

out = build("03", "Pigment moves from cytoplasm to nucleus.", """=== figure
kind: pathway
=== graph
group cyt | cytoplasm | compartment | 1
group nuc | nucleus | compartment | 2
node c | Pigment | molecule | cyt | @E001.1
node n | Pigment | molecule | nuc | @E001.1
c ~> n @E001.1
n ~> c @E001.1""")
assert {"node-c","node-n","edge-e_c_n"} <= ids(out) and "edge-e_n_c" not in ids(out) and "TRANSFER_LOCATIONS" in issues(out)
print("03 two compartment states persist, reversed transfer excluded", flush=True)

out = build("04", "Tank outlet P1 sends water to Basin inlet B4.", """=== figure
kind: apparatus
=== graph
node tank | Tank | device | | @E001.1
node basin | Basin | device | | @E001.1
=== edge line
from: tank
to: basin
type: material_flow
from_port: P1
to_port: B4
source: @E001.1
=== edge wrong
from: tank
to: basin
type: material_flow
from_port: B4
source: @E001.1""")
with (out/"connection_ports.csv").open(encoding="utf8",newline="") as fh:
    ports=list(csv.DictReader(fh))
assert [p["source_port"] for p in ports]==["P1","B4"] and all(p["svg_x"] and p["svg_y"] for p in ports)
assert "edge-line" in ids(out) and "edge-wrong" not in ids(out)
print("04 port ownership, direction, two drawn endpoint coordinates and rejection of a swapped port checked", flush=True)

out = build("05", "The result is reported.", """=== figure
kind: abstract
=== panel a
role: result
title: Measurement
- Time | value: 10 s | source: @D:data#r1cTime
- Impossible | value: 5 s | source: @D:data#r1cLength @D:data#r1cTime
=== node invented
label: FictionX
source: @E001.1
group: a""", "Length (cm),Time (s)\n5,10\n")
svg=(out/"figure.svg").read_text(encoding="utf8")
assert "CALLOUT_CELL_MISMATCH" in issues(out) and "Impossible" not in svg and "FictionX" not in svg and "Time" in svg
print("05 supported callout retained, mixed-cell quantity and unsupported embedded node excluded", flush=True)
