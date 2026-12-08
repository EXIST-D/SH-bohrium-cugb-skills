#!/usr/bin/env python3
"""Builds the self-made 16:9 example template (python-pptx default master widened to 16:9, theme fonts Georgia / Arial / Songti SC, two accent colours changed).
It is a plain demonstration template, not a real unit template.   usage: python3 make_example_template.py example-template.pptx"""
import re
import sys
from pptx import Presentation
from pptx.opc.constants import RELATIONSHIP_TYPE as RT
from pptx.util import Emu

out = sys.argv[1] if len(sys.argv) > 1 else "example-template.pptx"
NS = {"a": "http://schemas.openxmlformats.org/drawingml/2006/main"}
prs = Presentation()
factor = 12192000 / float(prs.slide_width)
prs.slide_width = Emu(12192000)


def fix(el):
    for off in el.iter("{%s}off" % NS["a"]):
        off.set("x", str(int(int(off.get("x")) * factor)))
    for ext in el.iter("{%s}ext" % NS["a"]):
        if ext.get("cx"):
            ext.set("cx", str(int(int(ext.get("cx")) * factor)))


for mas in prs.slide_masters:
    fix(mas._element)
    for lay in mas.slide_layouts:
        fix(lay._element)
part = prs.slide_masters[0].part.part_related_by(RT.THEME)
xml = part.blob.decode("utf-8")
xml = re.sub(r'(<a:majorFont>\s*<a:latin typeface=")[^"]*', r"\g<1>Georgia", xml)
xml = re.sub(r'(<a:minorFont>\s*<a:latin typeface=")[^"]*', r"\g<1>Arial", xml)
xml = re.sub(r'(<a:minorFont>.*?<a:ea typeface=")[^"]*', r"\g<1>Songti SC", xml, flags=re.S)
xml = re.sub(r'(<a:majorFont>.*?<a:ea typeface=")[^"]*', r"\g<1>Songti SC", xml, flags=re.S)
for k, v in {"accent1": "1F4E79", "accent2": "C55A11", "dk2": "203040"}.items():
    xml = re.sub(r'(<a:%s>\s*<a:srgbClr val=")[0-9A-Fa-f]{6}' % k, r"\g<1>" + v, xml)
part._blob = xml.encode("utf-8")
prs.save(out)
print("saved", out)
