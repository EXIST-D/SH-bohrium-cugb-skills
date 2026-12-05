#!/usr/bin/env python3
"""selftest - runs the shipped example end to end in a temporary folder and exercises one failure path.
exit code 0 = this install can read the example sources, verify, build, export (SVG / PNG / PDF) and refuse an invented element.
Usage: python3 scripts/selftest.py        (takes about 10-40 s; touches only a temp dir)
"""
from __future__ import annotations

import json
import csv
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from xml.etree import ElementTree

HERE = os.path.dirname(os.path.abspath(__file__))
EX = os.path.join(HERE, "..", "examples")
FIGCTL = os.path.join(HERE, "figctl.py")


def run(args, env, stdin=None):
    return subprocess.run([sys.executable, FIGCTL] + args, input=stdin, capture_output=True, encoding="utf-8",
                          env=dict(env, PYTHONIOENCODING="utf-8"), timeout=600)


def review_cases(cases, tmp, check):
    base = Path(tmp) / "review"
    inp, out = base / "input", base / "out"
    shutil.copytree(Path(EX) / "input", inp)
    (inp / "source.txt").write_text("\n\n".join(cases["source"]), encoding="utf-8")
    env = dict(os.environ, FIGCTL_INPUT=str(inp), FIGCTL_WORK=str(base / "work"), FIGCTL_OUT=str(out))
    kind = cases["kind"]
    def source_id(anchor):
        return "E%03d.1" % anchor if isinstance(anchor, int) else anchor

    blocks = ["=== figure\nwidth_mm: 120\nkind: " + kind]
    names = {}
    for _, left, _, right, anchor, _, _ in cases["checks"]:
        for name in (left, right):
            if name not in names:
                nid = "n%d" % len(names)
                names[name] = nid
                blocks.append("=== node %s\nkind: %s\nlabel: %s\nsource: @%s" %
                              (nid, "protein" if kind == "pathway" else "device", name, source_id(anchor)))
    for eid, left, relation, right, anchor, confidence, _ in cases["checks"]:
        blocks.append("=== edge %s\nfrom: %s\nto: %s\ntype: %s\nconfidence: %s\nsource: @%s" %
                      (eid, names[left], names[right], relation, confidence, source_id(anchor)))
    for nid, label, _ in cases.get("conditions", []):
        blocks.append("=== node %s\nkind: device\nlabel: %s\nalias: Sensor\nsource: @E005.1" % (nid, label))
    for cmd, stdin in ((["prepare"], None), (["spec"], "\n".join(blocks)), (["make"], None)):
        result = run(cmd, env, stdin)
        if result.returncode:
            raise RuntimeError("%s: %s %s" % (cmd, result.stdout[-800:], result.stderr[-800:]))
    cues = run(["rels"], env)
    marker = "[tentative]" if kind == "pathway" else "[signal_flow]"
    check(cues.returncode == 0 and marker in cues.stdout, "rels surfaces a reviewable source sentence for " + marker)
    svg = ElementTree.parse(out / "figure.svg")
    check(svg.getroot().get("width") == "120mm", "explicit 120 mm work specification reaches the SVG")
    elements = {e.get("id"): e for e in svg.iter() if e.get("id")}
    issues = json.loads((out / "issues.json").read_text(encoding="utf-8"))
    found = {(i["where"], i["code"]) for i in issues if i["level"] == "error"}
    res = json.loads((out / "result.json").read_text(encoding="utf-8"))
    ledger = {row["id"]: row for row in res["content_map"]["relations"]}
    check(res["status"] == "partial", "mixed verified and rejected claims produce partial status")
    for eid, _, _, _, _, _, code in cases["checks"]:
        check(("edge-" + eid in elements) == (not code) and ledger[eid].get("rendered") == (not code) and (not code or ("edge " + eid, code) in found),
              "%s: %s" % (eid, code or "drawn"))
    for nid, _, code in cases.get("conditions", []):
        check(("node-" + nid in elements) == (not code) and (not code or ("node " + nid, code) in found),
              "%s: %s" % (nid, code or "drawn"))
    if kind == "pathway":
        for key in ("edge-unsigned-head", "legend-unknown_influence-head"):
            glyph = elements.get(key)
            check(glyph is not None and len(glyph.get("points", "").split()) == 4 and glyph.get("fill") == "#ffffff", key)
        check(elements["edge-qualified-line"].get("stroke-dasharray") and "legend-qualified-label" in elements,
              "qualified evidence has a dashed line and a legend")
    else:
        with (out / "stream_register.csv").open(encoding="utf-8", newline="") as fh:
            rows = list(csv.DictReader(fh))
        expected = {("edge-" + eid, left, right, typ, "E%03d.1" % anchor)
                    for eid, left, typ, right, anchor, _, code in cases["checks"] if not code}
        check({tuple(row.values()) for row in rows} == expected, "register matches rendered streams, directions and anchors")
        strokes = []
        for eid, typ in (("water", "material_flow"), ("signal", "signal_flow"), ("light", "energy_flow")):
            dash = elements["edge-%s-line" % eid].get("stroke-dasharray")
            strokes.append(dash)
            check(dash == elements["legend-%s-line" % typ].get("stroke-dasharray"), typ + " matches the legend")
        check(len(set(strokes)) == 3, "three stream media are distinguishable in monochrome")


def check_scoped_edit(tmp, check):
    import pymupdf
    from PIL import Image

    base = Path(tmp) / "scoped-edit"
    inp, out = base / "input", base / "out"
    inp.mkdir(parents=True)
    (inp / "source.svg").write_text(
        '<svg xmlns="http://www.w3.org/2000/svg" width="200" height="100" viewBox="0 0 200 100">'
        '<rect width="200" height="100" fill="white"/>'
        '<g id="selected"><rect id="swatch" x="20" y="20" width="60" height="50" fill="#888888"/>'
        '<circle id="inline" cx="37" cy="31" r="5" style="fill: #888888 !important; stroke: #111111"/></g>'
        '<rect id="peer" x="120" y="20" width="60" height="50" fill="#888888"/>'
        '<text x="20" y="92" font-size="16">Group A and Group B</text></svg>', encoding="utf-8")
    (inp / "figure-workorder.json").write_text(
        json.dumps({"mode": "edit", "source_svg": "source.svg", "print_width": "85.5 mm",
                    "png_dpi": 450}), encoding="utf-8")
    env = dict(os.environ, FIGCTL_INPUT=str(inp), FIGCTL_WORK=str(base / "work"), FIGCTL_OUT=str(out))
    edit = ("=== edit swatch\nop: recolor\ntarget: selected\nfrom: #888888\n"
            "to: #008080\nreason: highlight Group A only\n")
    for command, stdin in (("prepare", None), ("edit", edit), ("make", None)):
        result = run([command], env, stdin)
        if result.returncode:
            raise RuntimeError("%s: %s %s" % (command, result.stdout, result.stderr))
    source = ElementTree.parse(inp / "source.svg")
    svg = ElementTree.parse(out / "figure.svg")
    check(ElementTree.tostring(source.find(".//*[@id='peer']")) ==
          ElementTree.tostring(svg.find(".//*[@id='peer']")), "local recolor preserves the other SVG swatch")
    check(svg.find(".//*[@id='swatch']").get("fill") == "#008080", "local recolor updates the selected SVG swatch")
    check("fill: #008080 !important" in svg.find(".//*[@id='inline']").get("style"),
          "local recolor updates effective inline paint")
    expected = [(0, 128, 128), (136, 136, 136)]
    with Image.open(out / "figure.png").convert("RGB") as png:
        colors = [png.getpixel((int(png.width * x), int(png.height * .43))) for x in (.25, .75)]
        check(all(max(abs(a - b) for a, b in zip(actual, target)) < 4
                  for actual, target in zip(colors, expected)),
              "PNG shows the new paint and the unchanged peer (pixels %s)" % colors)
        check(abs(png.width - 85.5 / 25.4 * 450) < 2, "edited PNG uses requested width and DPI")
    with pymupdf.open(out / "figure.pdf") as pdf:
        check(abs(pdf[0].rect.width * 25.4 / 72 - 85.5) < .01, "edited PDF uses requested print width")
        check("Group A and Group B" in pdf[0].get_text(), "PDF text remains selectable")
        image = pdf[0].get_pixmap()
        colors = [image.pixel(int(image.width * x), int(image.height * .43)) for x in (.25, .75)]
        check(all(max(abs(a - b) for a, b in zip(actual, target)) < 4
                  for actual, target in zip(colors, expected)),
              "PDF shows the new paint and the unchanged peer (pixels %s)" % colors)
    check(svg.getroot().attrib == source.getroot().attrib, "editable SVG retains the original coordinate system")
    result = json.loads((out / "result.json").read_text(encoding="utf-8"))
    check(result["export_artifact"].get("print_width_mm") == 85.5 and
          result["export_artifact"]["dpi"] == 450, "result reports measured print width and requested DPI")
    invalid = edit.replace("target: selected", "target: missing")
    result = run(["edit"], env, invalid)
    record = json.loads((out / "edit_record.json").read_text(encoding="utf-8"))
    check(result.returncode == 1 and bool(record["versions"][-1]["refused"]),
          "a missing recolor target is refused and recorded")
    check(ElementTree.tostring(ElementTree.parse(out / "figure.svg").getroot()) ==
          ElementTree.tostring(svg.getroot()), "the refused request preserves the previous edit")


def check_output_contract(tmp, check):
    base = Path(tmp) / "typed-contract"
    inp, out = base / "input", base / "out"
    inp.mkdir(parents=True)
    (inp / "source.svg").write_text(
        '<svg xmlns="http://www.w3.org/2000/svg" width="240" height="100" viewBox="0 0 240 100">'
        '<text id="label" x="20" y="60" font-size="24">Before</text></svg>', encoding="utf-8")
    (inp / "figure-workorder.json").write_text(
        '{"mode":"edit","source_svg":"source.svg"}', encoding="utf-8")
    env = dict(os.environ, FIGCTL_INPUT=str(inp), FIGCTL_WORK=str(base / "work"), FIGCTL_OUT=str(out))
    fields = {"case_id": "string", "status": "string", "editable_source": "string",
              "export_artifact": "array", "content_map": "object", "compliance_checks": "array",
              "exceptions": "array"}
    properties = {key: {"type": kind} for key, kind in fields.items()}
    schema = {"type": "object", "properties": properties, "required": list(fields)}
    case = {"case_id": "typed-contract", "output_contract": schema}

    def write_case():
        (inp / "case.json").write_text(json.dumps(case), encoding="utf-8")

    write_case()
    edit = ("=== edit label\nop: replace_text\ntarget: label\nold: Before\n"
            "text: After\nreason: Update the supplied label\n")
    for command, stdin in (("prepare", None), ("edit", edit)):
        result = run([command], env, stdin)
        check(result.returncode == 0, "contract test runs " + command)
    result = json.loads((out / "result.json").read_text(encoding="utf-8"))
    check(result.get("status") == "success" and set(fields).issubset(result),
          "JSON Schema uses its actual field names")
    editable = result.get("editable_source")
    exports = result.get("export_artifact")
    check(isinstance(editable, str) and Path(editable).is_file() and
          isinstance(exports, list) and {Path(p).suffix for p in exports} == {".png", ".pdf"} and
          all(Path(p).is_file() for p in exports), "typed artifact fields name produced files")

    properties["operator_note"] = {"type": "string"}
    schema["required"].append("operator_note")
    write_case()
    check(run(["make"], env).returncode == 0, "missing mandatory field keeps the partial deliverable")
    result = json.loads((out / "result.json").read_text(encoding="utf-8"))
    check(result.get("status") == "partial" and any("operator_note" in item for item in result.get("exceptions", [])),
          "unavailable mandatory field is reported explicitly")
    check((out / "figure.svg").is_file() and (out / "figure.pdf").is_file(), "partial result retains the files")

    case["output_contract"] = [dict(name=key, type=kind) for key, kind in fields.items()]
    case["output_contract"].append(dict(name="operator_note", type="string", required=False))
    write_case()
    check(run(["make"], env).returncode == 0, "typed field list rebuilds the result")
    result = json.loads((out / "result.json").read_text(encoding="utf-8"))
    check(result.get("status") == "success" and "operator_note" not in result,
          "unavailable optional typed field does not invalidate the result")

    case["output_contract"] = dict(schema, required=list(fields))
    properties["content_map"] = {"type": "integer"}
    write_case()
    check(run(["make"], env).returncode == 0, "incompatible field keeps the partial deliverable")
    result = json.loads((out / "result.json").read_text(encoding="utf-8"))
    check(result.get("status") == "partial" and any("content_map" in item and "integer" in item
          for item in result.get("exceptions", [])), "incompatible field type is reported explicitly")


def main():
    exp = json.load(open(os.path.join(EX, "expected.json"), encoding="utf-8"))
    tmp = tempfile.mkdtemp(prefix="figctl_selftest_")
    ok = True

    def check(cond, what):
        nonlocal ok
        print(("  ok    " if cond else "  FAIL  ") + what)
        ok = ok and bool(cond)

    try:
        inp, work, out = [os.path.join(tmp, d) for d in ("in", "work", "out")]
        shutil.copytree(os.path.join(EX, "input"), inp)
        env = dict(os.environ, FIGCTL_INPUT=inp, FIGCTL_WORK=work, FIGCTL_OUT=out)
        r = run(["prepare"], env)
        check(r.returncode == 0, "prepare runs (rc %d)" % r.returncode)
        spec = open(os.path.join(EX, "spec.txt"), encoding="utf-8").read()
        r = run(["spec"], env, spec)
        check(r.returncode == 0, "spec accepted (rc %d)" % r.returncode)
        r = run(["make"], env)
        check(r.returncode == 0, "make runs (rc %d)" % r.returncode)
        res = json.load(open(os.path.join(out, "result.json"), encoding="utf-8"))
        check(res.get("status") == exp["status"], "status %s (expected %s)" % (res.get("status"), exp["status"]))
        for f in ("figure.svg", "figure.png", "figure.pdf", "figure.source.json", "source_map.json", "edit_record.md", "result.json"):
            check(os.path.exists(os.path.join(out, f)) and os.path.getsize(os.path.join(out, f)) > 100, "file %s" % f)
        for k in ("case_id", "status", "editable_source", "export_artifact", "content_map", "compliance_checks", "exceptions"):
            check(k in res, "result.json has %s" % k)
        bad = [c for c in res.get("compliance_checks", []) if c["status"] == "fail"]
        check(not bad, "no failed compliance check%s" % ("" if not bad else ": " + ", ".join(c["check"] for c in bad)))
        if (Path(EX) / "review-cases.json").exists():
            import pymupdf
            from PIL import Image
            export = res["export_artifact"]
            mm = export["print_width_mm"]
            svg = ElementTree.parse(os.path.join(out, "figure.svg"))
            check(svg.getroot().get("width") == "%gmm" % mm, "SVG declares the intended physical width")
            with Image.open(os.path.join(out, "figure.png")) as raster:
                check(abs(raster.width - mm * raster.info["dpi"][0] / 25.4) < 1, "PNG pixels and stored DPI give the intended width")
            with pymupdf.open(os.path.join(out, "figure.pdf")) as doc:
                check(abs(doc[0].rect.width * 25.4 / 72 - mm) < 0.01, "PDF page width agrees within 0.01 mm")
            check(any(c["check"] == "deterministic_rebuild" and c["status"] == "pass" for c in res["compliance_checks"]), "identical SVG bytes after rebuild")
        # failure path: an invented element must be refused and left out of the figure
        r = run(["spec", "--label", "selftest: invented element"], env, open(os.path.join(EX, "bad-spec.txt"), encoding="utf-8").read())
        res2 = json.load(open(os.path.join(out, "result.json"), encoding="utf-8"))
        check(res2.get("status") == "partial", "invented element -> status partial (got %s)" % res2.get("status"))
        check(any(exp["bad_code"] in e for e in res2.get("exceptions", [])), "exception %s reported" % exp["bad_code"])
        svg = open(os.path.join(out, "figure.svg"), encoding="utf-8").read()
        check(exp["invented"] not in svg, "invented label '%s' is NOT in the SVG" % exp["invented"])
        cases = Path(EX) / "review-cases.json"
        if cases.exists():
            review_cases(json.loads(cases.read_text(encoding="utf-8")), tmp, check)
        check_scoped_edit(tmp, check)
        check_output_contract(tmp, check)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    print("selftest %s" % ("OK" if ok else "FAILED"))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
