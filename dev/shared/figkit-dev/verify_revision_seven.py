"""Check the five revised drawing bundles through their installed entry points."""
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
ROOT = Path(sys.argv[1]).resolve()
ROOT.mkdir(parents=True, exist_ok=True)

def fixture(n, files):
    root = Path(tempfile.mkdtemp(prefix=n+"-", dir=ROOT))
    inp = root/"input"
    inp.mkdir()
    for name, text in files.items():
        (inp/name).write_text(text, encoding="utf8")
    cli = BASE / SKILLS[n] / "scripts" / "figctl.py"
    def run(*command, data=None, code=0):
        env=dict(os.environ, FIGCTL_INPUT=str(inp), FIGCTL_OUT=str(root/"out"), FIGCTL_WORK=str(root/"work"),
                 PYTHONIOENCODING="utf-8", PYTHONDONTWRITEBYTECODE="1")
        p=subprocess.run([sys.executable,str(cli),*command],input=data,capture_output=True,encoding="utf8",env=env,timeout=120)
        with (root/"commands.txt").open("a",encoding="utf8") as f:
            f.write(str(command)+"\n"+p.stdout+p.stderr+"\n")
        assert p.returncode==code,(root,command,p.stderr[-900:])
    return root,run

def draw(n, files, spec):
    root, run = fixture(n, files)
    run("prepare")
    run("spec",data=spec)
    run("make")
    out=root/"out"
    assert (out/"figure.pdf").read_bytes()[:4]==b"%PDF" and (out/"figure.png").read_bytes()[:4]==b"\x89PNG"
    return root, run, {e.get("id"):e for e in ET.parse(out/"figure.svg").iter() if e.get("id")}

if __name__ == "__main__":
    svg = '<svg xmlns="http://www.w3.org/2000/svg"><text id="k">{}</text></svg>'
    root,run=fixture("01",{"a.svg":svg.format("logo"),"z.svg":svg.format("sample"),"figure-workorder.json":'{"mode":"edit","source_svg":"z.svg"}'})
    run("prepare")
    assert "sample" in (root/"work/edit/current.svg").read_text()
    (root/"input/figure-workorder.json").write_text('{"mode":"edit"}')
    run("prepare",code=2)
    run("prepare","--source-svg","a.svg")
    assert "logo" in (root/"work/edit/current.svg").read_text()
    (root/"input/figure-workorder.json").write_text('{"mode":"create","format":"editable SVG"}')
    run("prepare")
    assert json.loads((root/"work/state.json").read_text())["mode"]=="build"
    print("01 named target, ambiguous target, original change and editable build verified",flush=True)

    root,run,ids=draw("02",{"data.csv":"Time,Signal (V)\n0,1\n1,2\n2,NA\n3,3\n4,4\n"},"=== figure\nkind: chart\n=== chart c\ntype: line\ndata: D:data\nx: Time\ny: Signal")
    lines=[e for i,e in ids.items() if i.startswith("line-c-")]
    assert len(lines)==2 and all(len(e.get("points").split())==2 for e in lines)
    assert len(list(csv.DictReader((root/"out/datamap.csv").open(encoding="utf8"))))==4
    print("02 two disconnected polylines, four source-backed observations",flush=True)

    nodes="=== node a\nlabel: Amber\nkind: process\nsource: @E001.1\n=== node b\nlabel: Indigo\nkind: process\nsource: @E001.1\n"
    def edge(i, kind, condition):
        return f"=== edge {i}\nfrom: a\nto: b\ntype: {kind}\ncondition: {condition}\nsource: @E001.1\n"
    root,run,ids=draw("03",{"source.txt":"In daylight Amber activates Indigo."},"=== figure\nkind: pathway\n"+nodes+edge("right","activates","daylight")+edge("wrong","activates","darkness"))
    assert "daylight" in "".join(ids["edge-right-label"].itertext()) and "edge-wrong" not in ids
    (root/"input/source.txt").write_text("In darkness Amber activates Indigo.")
    run("make")
    new={e.get("id") for e in ET.parse(root/"out/figure.svg").iter()}
    assert "edge-wrong" in new and "edge-right" not in new
    print("03 rebuilt from modified source text; only the condition supported in that version is drawn",flush=True)

    root,run,ids=draw("04",{"source.txt":"Acceptance check precedes Release if approved."},"=== figure\nkind: route\n"+nodes.replace("label: Amber\nkind: process","label: Acceptance check\nkind: decision").replace("label: Indigo","label: Release")+edge("yes","precedes","approved")+edge("no","precedes","denied"))
    assert ids["node-a-box"].tag.endswith("polygon") and ids["legend-decision-swatch"].tag.endswith("polygon")
    assert "edge-yes" in ids and "edge-no" not in ids
    print("04 decision and legend are diamonds; unsupported branch withheld",flush=True)

    item="- metric | value: 7 V | label: Voltage | source: @D:data#r1cVoltage | context: Group="
    root,run,ids=draw("05",{"data.csv":"Group,Voltage (V)\nBlue,7\nRed,7\n"},"=== figure\nkind: abstract\n=== panel p\nrole: result\ntitle: Voltage\n"+item+"Blue\n"+item+"Red")
    assert "Blue" in "".join(ids["card-p-0-label"].itertext()) and "card-p-1" not in ids
    assert any(x["code"]=="CALLOUT_CONTEXT_MISMATCH" for x in json.loads((root/"out/issues.json").read_text()))
    print("05 matched group, wrong-group rejection despite identical measurement",flush=True)
