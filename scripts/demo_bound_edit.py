"""Create a fictional input, replay a bound edit through the installed CLI and check the exported artifacts."""
import json
import os
from pathlib import Path
import subprocess
import sys

import pymupdf
from lxml import etree
from PIL import Image

scripts = Path(__file__).resolve().parent
kind = json.loads((scripts.parent/"skill.json").read_text(encoding="utf8"))["default_kind"]
root = Path(sys.argv[1]).resolve()
inp, out = root/"input", root/"out"
inp.mkdir(parents=True,exist_ok=False)
env = dict(os.environ,FIGCTL_INPUT=str(inp),FIGCTL_WORK=str(root/"work"),FIGCTL_OUT=str(out),PYTHONUTF8="1")
def write(path, data):
    path.write_text(json.dumps(data,indent=2,ensure_ascii=False),encoding="utf8")
def cli(*args):
    subprocess.run([sys.executable,str(scripts/"figctl.py"),*map(str,args)],env=env,check=True)

width = 120 if kind=="schematic" else 85
write(inp/"figure-workorder.json",{"mode":"edit","source_svg":"drawing.svg","print_width":str(width)+" mm"})
prefix = '<svg xmlns="http://www.w3.org/2000/svg" width="500" height="210" viewBox="0 0 500 210"><rect width="500" height="210" fill="white"/>'
title = '<text id="title" x="16" y="24" font-family="sans-serif" font-size="18">Optical bench</text>'
if kind=="schematic":
    parts=[prefix,title]
    views={}
    for i,(key,text) in enumerate([("main","4 mV"),("inset","4 mV"),("low","Low"),("high","High")]):
        y=52+40*i
        parts.append(f'<circle id="{key}" cx="30" cy="{y}" r="9" fill="#147d73"/><text id="{key}-t" x="54" y="{y+5}" font-size="16">{text}</text>')
        views[key]={"swatch":key,"text":key+"-t"}
    data=inp/"measure.csv"
    data.write_text("id,value,unit\nA,4,mV\n",encoding="utf8")
    quote="Below 5 mV is low; all other readings are high."
    (inp/"policy.txt").write_text(quote,encoding="utf8")
    plan={"protected":["title"],"data_legend":{"csv":"measure.csv","key":"id","value":"value","unit_column":"unit","unit":"mV",
          "citation":{"file":"policy.txt","quote":quote},"targets":{"A":[views["main"],views["inset"]]},
          "bands":[dict(views["low"],code="L",color="#147d73",below=5),dict(views["high"],code="H",color="#ba551e")]}}
else:
    parts=[prefix,title,
           '<defs><marker id="tip" viewBox="0 0 10 10" refX="10" refY="5" markerWidth="6" markerHeight="6" orient="auto"><path d="M0 0L10 5L0 10Z"/></marker></defs>',
           '<g id="source" transform="translate(30 60)"><rect width="90" height="60" fill="#e1edf2"/><text x="8" y="30">Meter</text><circle id="OUT" cx="90" cy="30" r="3"/></g>',
           '<g id="device" transform="translate(360 55)"><rect width="100" height="115" fill="#e1edf2"/><circle id="A" cy="35" r="3"/><circle id="B" cy="80" r="3"/><text x="10" y="40">A</text><text x="10" y="85">B</text></g>',
           '<g transform="scale(2)"><path id="wire" d="M60 45H180" fill="none" stroke="#20565c" stroke-width="2" style="marker-start:url(#tip)"/></g>']
    write(inp/"order.json",{"channel":{"from":"OUT","to":"B","note":"Reading goes from OUT to B."}})
    plan={"protected":["title","source","device"],"routes":[{"id":"wire","from":{"id":"OUT"},"to":{"id":"B"},
          "via":[[240,90],[240,135]],"old":{"d":"M60 45H180"},"old_markers":["tip",None,None],"arrow":"tip",
          "citation":{"file":"order.json","pointer":"/channel","quote":"Reading goes from OUT to B."}}]}
(inp/"drawing.svg").write_text("".join(parts)+"</svg>",encoding="utf8")
write(root/"plan.json",plan)
cli("prepare","--source-svg","drawing.svg")
cli("bind",root/"plan.json")
if kind=="schematic":
    data.write_text("id,value,unit\nA,6,mV\n",encoding="utf8")
cli("make")
proof=json.loads((out/"edit_proof.json").read_text(encoding="utf8"))
op=proof["operations"][0]
svg=etree.parse(str(out/"figure.svg"))
if kind=="schematic":
    assert op["counts"]=={"L":0,"H":1}
    assert all(svg.xpath("//*[@id=$key]",key=k)[0].text=="6 mV  [H]" for k in ("main-t","inset-t"))
else:
    assert op["world_endpoints"]==[[120,90],[360,135]] and max(op["endpoint_errors"])<0.001
with Image.open(out/"figure.png") as im:
    assert abs(im.width-width/25.4*300)<2
with pymupdf.open(out/"figure.pdf") as doc:
    assert len(doc)==1 and abs(doc[0].rect.width*25.4/72-width)<.01
print("Verified",kind,"at",width,"mm:",out)
