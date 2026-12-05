"""Exercise native chart, merged table and grouped drawing adaptation on a fictional deck.

Run: python examples/verify_native_media.py NEW_WORK_DIRECTORY
Requires the skill runtime and a working LibreOffice export.
"""
import argparse
import hashlib
import io
import json
from pathlib import Path
import subprocess
import sys

import pymupdf
from pptx import Presentation
from pptx.chart.data import CategoryChartData
from pptx.enum.chart import XL_CHART_TYPE, XL_LEGEND_POSITION
from pptx.enum.shapes import MSO_CONNECTOR, MSO_SHAPE, MSO_SHAPE_TYPE
from PIL import Image, ImageDraw
from pptx.util import Inches


def make_source(path, external_endpoint=False):
    prs = Presentation()
    layout = prs.slide_layouts[5]
    slide = prs.slides.add_slide(layout)
    slide.shapes.title.text = "Calibration readings"
    tbl = slide.shapes.add_table(4, 3, Inches(1), Inches(2), Inches(8), Inches(3)).table
    for col, width in zip(tbl.columns, (4, 2, 2)):
        col.width = Inches(width)
    tbl.cell(0, 1).merge(tbl.cell(0, 2))
    for row, values in enumerate((("Sensor", "Response (mV)", ""), ("Run", "Initial", "Final"),
                                  ("North", "12", "16"), ("South", "9", "13"))):
        for col, value in enumerate(values):
            if value:
                tbl.cell(row, col).text = value

    slide = prs.slides.add_slide(layout)
    slide.shapes.title.text = "Initial and final response"
    data = CategoryChartData()
    data.categories = ["North", "South"]
    data.add_series("Initial", [12, 9])
    data.add_series("Final", [16, 13])
    chart = slide.shapes.add_chart(XL_CHART_TYPE.COLUMN_CLUSTERED, Inches(1), Inches(2),
                                   Inches(8), Inches(4), data).chart
    chart.value_axis.minimum_scale, chart.value_axis.maximum_scale = 0, 20
    chart.has_legend = True
    chart.legend.position = XL_LEGEND_POSITION.BOTTOM
    slide.notes_slide.notes_text_frame.text = "Fictional calibration example."
    slide = prs.slides.add_slide(layout)
    slide.shapes.title.text = "Signal path"
    nodes = []
    for x, name in ((1.25, "Probe"), (6.0, "Monitor")):
        node = slide.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, Inches(x), Inches(2.4), Inches(2.6), Inches(1.2))
        node.text = node.name = name
        nodes.append(node)
    arrow = slide.shapes.add_connector(MSO_CONNECTOR.STRAIGHT, Inches(3.85), Inches(3), Inches(6), Inches(3))
    arrow.begin_connect(nodes[0], 3)
    arrow.end_connect(nodes[1], 1)
    # An image in a nested group tests recursive enumeration and cross-package media.
    icon = Image.new("RGB", (120, 24), "white")
    ImageDraw.Draw(icon).line([(0, 13), (32, 13), (38, 4), (44, 20), (50, 13), (119, 13)], fill="#23485A", width=3)
    buffer = io.BytesIO()
    icon.save(buffer, format="PNG")
    buffer.seek(0)
    pic = slide.shapes.add_picture(buffer, Inches(6.1), Inches(3.8), Inches(2.4), Inches(0.48))
    pic.crop_left, pic.crop_right = 0.05, 0.05
    subgroup = slide.shapes.add_group_shape([pic])
    outer = slide.shapes.add_group_shape([*nodes, arrow, subgroup])
    outer.name = "Measurement circuit"
    if external_endpoint:
        # The other endpoint belongs to a separate object, outside the group's coordinate space.
        arrow._element.xpath(".//a:endCxn")[0].set("id", str(slide.shapes.title.shape_id))
    prs.save(path)


def add_sample_slides(template):
    """Some institutions put the publication imprint on example slides, outside layouts."""
    from pptx.dml.color import RGBColor
    from pptx.util import Pt
    prs = Presentation(template)
    logo = io.BytesIO()
    symbol = Image.new("RGB", (65, 40), "#176d72")
    ImageDraw.Draw(symbol).polygon(((10, 30), (26, 8), (42, 30)), fill="#ffffff")
    symbol.save(logo, "PNG")
    for n in range(2):
        slide = prs.slides.add_slide(prs.slide_layouts[5])
        slide.shapes.title.text = "SAMPLE CONTENT %d" % n
        bg = slide.background.fill
        bg.solid()
        bg.fore_color.rgb = RGBColor.from_string("F2F6F3")
        band = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, 0, Inches(7.04), prs.slide_width, Inches(0.46))
        band.fill.solid()
        band.fill.fore_color.rgb = RGBColor.from_string("D7EAE2")
        band.line.fill.background()
        logo.seek(0)
        slide.shapes.add_picture(logo, Inches(0.3), Inches(7.10), Inches(0.43), Inches(0.27))
        footer = slide.shapes.add_textbox(Inches(0.8), Inches(7.06), Inches(3.8), Inches(0.36))
        rr = footer.text_frame.paragraphs[0].add_run()
        rr.text = "Oakfield Research Forum"
        rr.font.size = Pt(12)
        # Repeating sample data in the middle must never become a design element.
        slide.shapes.add_textbox(Inches(3), Inches(2), Inches(3), Inches(1)).text = "SAMPLE DATA 999"
        # Different footer text on each example is not a recurring brand imprint.
        slide.shapes.add_textbox(Inches(7), Inches(7.04), Inches(3), Inches(.4)).text = "Sample batch %d" % n
    prs.save(template)


def add_single_prototype(template):
    prs = Presentation(template)
    slide = prs.slides.add_slide(prs.slide_layouts[5])
    slide.shapes.title.text = "SAMPLE TITLE"
    logo = io.BytesIO()
    Image.new("RGB", (65, 40), "#176d72").save(logo, "PNG")
    wordmark = slide.shapes.add_picture(logo, Inches(6.0), Inches(0.9), Inches(1.3), Inches(0.8))
    wordmark.name = "Institutional wordmark"
    slide.shapes.add_textbox(Inches(3), Inches(2), Inches(3), Inches(1)).text = "SAMPLE CONTENT"
    prs.save(template)
    return wordmark.name


def picture_replacement(slide, shape, rgb):
    from pptx.oxml.ns import qn
    replacement = io.BytesIO()
    Image.new("RGB", (65, 40), rgb).save(replacement, "PNG")
    _, rid = slide.part.get_or_add_image_part(replacement)
    shape._element.xpath(".//a:blip")[0].set(qn("r:embed"), rid)


def verify_template_integrity(skill, root, source, template, out):
    from pptx.dml.color import RGBColor
    from pptx.opc.constants import RELATIONSHIP_TYPE as RT
    from pptx.oxml.ns import qn
    from lxml import etree

    sys.path.insert(0, str(skill/"scripts"))
    import adapt
    import audit
    import template as tpl

    original = Presentation(template)
    tm = tpl.analyze(template)
    output = out/"presentation.pptx"
    adapted = Presentation(output)
    mapping = json.loads((out/"mapping.json").read_text(encoding="utf-8"))["slides"]
    baseline = json.loads((out/"inheritance_audit.json").read_text(encoding="utf-8"))
    result = json.loads((out/"result.json").read_text(encoding="utf-8"))
    by_check = {row["check"]: row["status"] for row in result["compliance_checks"]}
    checks = {
        "untampered_lineage": baseline["totals"]["slides_with_layout_from_template"] == 3,
        "final_result_lineage_and_design": by_check["template_layouts_really_used"] ==
                                           by_check["template_sample_design_retained"] == "pass",
        "central_wordmark": all(any(sh.name == "Institutional wordmark" and sh.image.blob ==
                                    original.slides[0].shapes[1].image.blob
                                    for sh in sl.shapes) for sl in adapted.slides),
    }
    with pymupdf.open(out/"presentation.pdf") as doc:
        checks["rendered_wordmark_and_no_sample_copy"] = all(
            "SAMPLE" not in page.get_text() and (23, 109, 114) in
            (page.get_pixmap().pixel(int(x * 72), int(1.1 * 72)) for x in (6.1, 6.4, 7.1))
            for page in doc
        )
    ids = [r["id"] for r in mapping]

    def measure(name, mutate, check):
        altered = Presentation(output)
        mutate(altered)
        path = root/(name+".pptx")
        altered.save(path)
        checks[name] = check(audit.inheritance_audit(Presentation(path), tm, mapping, ids))

    def background(prs):
        master = prs.slides[0].slide_layout.slide_master
        master.background.fill.solid()
        master.background.fill.fore_color.rgb = RGBColor.from_string("234567")

    def move_slot(prs):
        title = next(ph for ph in prs.slides[0].slide_layout.placeholders
                     if "TITLE" in ph.placeholder_format.type.name)
        title.left += Inches(0.1)

    def theme(prs):
        part = prs.slides[0].slide_layout.slide_master.part.part_related_by(RT.THEME)
        xml = etree.fromstring(part.blob)
        xml.find(".//a:clrScheme/a:accent1/a:srgbClr", tpl.NS).set("val", "654321")
        part.blob = etree.tostring(xml)

    def replace_brand(prs):
        slide = prs.slides[0]
        picture = next(sh for sh in slide.shapes if sh.name == "Institutional wordmark")
        picture_replacement(slide, picture, "#af245a")

    def remove_title(prs):
        element = prs.slides[0].shapes.title._element
        element.getparent().remove(element)

    def wrong_same_name_layout(prs):
        slide = prs.slides[0]
        old_layout = slide.slide_layout
        other = next(lay for lay in original.slide_masters[0].slide_layouts if lay.name == old_layout.name
                     and lay.part.partname != old_layout.part.partname)
        idx = list(original.slide_masters[0].slide_layouts).index(other)
        rels = slide.part.rels
        rid = next(r.rId for r in rels.values() if r.reltype == RT.SLIDE_LAYOUT)
        slide.part.drop_rel(rid)
        slide.part.relate_to(prs.slide_masters[0].slide_layouts[idx].part, RT.SLIDE_LAYOUT)

    if not checks["central_wordmark"]:
        print(json.dumps(checks, indent=2), flush=True)
    measure("master_background_mutation", background,
            lambda r: "master" in r["per_slide"][0]["lineage_differences"])
    measure("layout_slot_mutation", move_slot,
            lambda r: "layout" in r["per_slide"][0]["lineage_differences"])
    measure("theme_mutation", theme,
            lambda r: "theme" in r["per_slide"][0]["lineage_differences"])
    measure("template_picture_substitution", replace_brand,
            lambda r: r["per_slide"][0]["missing_sample_design"] == ["Institutional wordmark"])
    measure("required_title_missing", remove_title,
            lambda r: any(ph["type"] == "TITLE" for ph in r["per_slide"][0]["missing_required_placeholders"]))
    measure("wrong_same_name_layout", wrong_same_name_layout,
            lambda r: not r["per_slide"][0]["matches_expected_layout"])
    reordered = Presentation(output)
    slots = reordered.slides._sldIdLst
    slot = slots[0]
    slots.remove(slot)
    slots.append(slot)
    reordered.save(root/"reordered.pptx")
    reordered = Presentation(root/"reordered.pptx")
    ordered_ids = ids[1:] + ids[:1]
    reordered_audit = audit.inheritance_audit(reordered, tm, mapping, ordered_ids)
    checks["reordered_layout_and_source_content"] = (
        reordered_audit["totals"]["slides_with_expected_layout"] == 3 and
        audit.content_preservation(adapt.read_source(source), reordered, ids=ordered_ids)["missing_items"] == 0
    )

    model = adapt.read_source(source)
    slide = adapted.slides[1]
    picture = next(sh for sh in slide.shapes if sh.name == "Source microscope image")
    picture_replacement(slide, picture, "#ef8100")
    loss = audit.content_preservation(model, adapted, ids=ids)
    checks["source_picture_substitution"] = any("picture" in message and picture.name in message
                                                 for message in loss["slides"][1]["missing"])
    cropped = Presentation(output)
    picture = next(sh for sh in cropped.slides[1].shapes if sh.name == "Source microscope image")
    expected_picture = next(sh for sh in Presentation(source).slides[1].shapes if sh.name == picture.name)
    checks["crop_and_orientation_preserved"] = (
        picture.crop_left == expected_picture.crop_left and picture.rotation == expected_picture.rotation
    )
    picture.crop_left = .3
    checks["source_picture_crop_mutation"] = audit.content_preservation(model, cropped, ids=ids)["missing_items"] == 1
    install = [sys.executable, str(skill/"scripts/pslide.py"), "--input", str(root/"input"),
               "--work", str(root/"work"), "--out", str(out)]
    active = root/"work"/"edit"/"current.pptx"
    current = active.read_bytes()
    try:
        active.write_bytes((root/"master_background_mutation.pptx").read_bytes())
        failed = subprocess.run(install+["audit"], text=True, capture_output=True)
        checks["cli_audit_reports_inheritance_error"] = failed.returncode == 1 and "differs: master" in failed.stdout
        (root/"negative-audit.log").write_text(failed.stdout + failed.stderr, encoding="utf-8")
    finally:
        active.write_bytes(current)
    cmd = "=== map\nslide: s1\nprototype: 1\nkeep_shapes: %s\nreason: keep approved stamp\n===\n"
    stamp = next(sh for sh in original.slides[0].shapes if sh.name == "Approval stamp")
    prior_history = (root/"work"/"edit"/"versions"/"v000.pptx").read_bytes()
    bad_selection = subprocess.run(install+["map"], input=cmd % 999, text=True, capture_output=True)
    checks["invalid_selection_is_atomic"] = (
        bad_selection.returncode != 0 and
        (root/"work"/"edit"/"versions"/"v000.pptx").read_bytes() == prior_history and
        json.loads((root/"work"/"overrides.json").read_text()) == {}
    )
    good_selection = subprocess.run(install+["map"], input=cmd % stamp.shape_id, text=True, capture_output=True)
    after = Presentation(out/"presentation.pptx")
    checks["explicit_prototype_selection"] = good_selection.returncode == 0 and (
        all(any(sh.name == "Approval stamp" for sh in sl.shapes) == (i == 0)
            for i, sl in enumerate(after.slides))
        and not any(sh.name == "Institutional wordmark" for sh in after.slides[0].shapes)
    )
    with pymupdf.open(out/"presentation.pdf") as doc:
        checks["explicit_prototype_renders"] = (
            "Reviewed imprint" in doc[0].get_text() and
            all("Reviewed imprint" not in page.get_text() for page in list(doc)[1:])
        )
    log = root/"explicit-map.log"
    log.write_text(good_selection.stdout + good_selection.stderr, encoding="utf-8")
    print(json.dumps(checks, indent=2))
    return 0 if all(checks.values()) else 1


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("workdir", type=Path)
    parser.add_argument("--skill", type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument("--external-endpoint", action="store_true")
    parser.add_argument("--sample-branding", action="store_true")
    parser.add_argument("--text-fidelity", action="store_true")
    parser.add_argument("--template-integrity", action="store_true")
    args = parser.parse_args()
    root = args.workdir.resolve()
    root.mkdir(parents=True, exist_ok=False)
    inp, out = root / "input", root / "out"
    artifacts = inp / "artifacts"
    artifacts.mkdir(parents=True)
    source = artifacts / "starting-deck.pptx"
    template = artifacts / "target-template.pptx"
    if args.text_fidelity:
        prs = Presentation()
        slide = prs.slides.add_slide(prs.slide_layouts[1])
        slide.shapes.title.text = "Calibration readings"
        body = slide.placeholders[1]
        body.text = "North 5 mV\vSouth 7 mV"
        body.text_frame.paragraphs[0].runs[-1].hyperlink.address = "https://example.org/readings"
        slide.notes_slide.notes_text_frame.text = "North 5 mV and South 7 mV"
        prs.save(source)
        Presentation().save(template)
        (artifacts / "slide-workorder.json").write_text('{"mode":"adapt","total_slides":1}', encoding="utf-8")
        properties = {"case_id": {"type": "string"}, "status": {"type": "string"},
                      "editable_source": {"type": "string"}, "export_artifact": {"type": "array"},
                      "exceptions": {"type": "array"}, "operator_note": {"type": "string"}}
        schema = {"type": "object", "properties": properties, "required": list(properties)}
        (inp/"case.json").write_text(json.dumps({"case_id": 'adapt-text-fidelity', "output_contract": schema}), encoding="utf-8")
        cmd = [sys.executable, str(args.skill/"scripts/pslide.py"), "--input", str(inp),
               "--work", str(root/"work"), "--out", str(out), "prepare"]
        with (root/"prepare.log").open("w", encoding="utf-8") as log:
            subprocess.run(cmd, stdout=log, stderr=subprocess.STDOUT, check=True)
        result = json.loads((out/"result.json").read_text(encoding="utf-8"))
        assert result["status"] == "partial" and result["case_id"] == 'adapt-text-fidelity', result
        assert Path(result["editable_source"]).is_file(), result["editable_source"]
        assert Path(out/"presentation.pdf") in [Path(path) for path in result["export_artifact"]]
        assert any("operator_note" in message for message in result["exceptions"]), result["exceptions"]
        target = Presentation(out/"presentation.pptx")
        tf = next(sh.text_frame for sh in target.slides[0].shapes if sh.has_text_frame and "North" in sh.text)
        assert tf.text == "North 5 mV\vSouth 7 mV", repr(tf.text)
        assert tf.paragraphs[0].runs[-1].hyperlink.address == "https://example.org/readings"
        with pymupdf.open(out/"presentation.pdf") as document:
            lines = document[0].get_text().splitlines()
            assert "North 5 mV" in lines and "South 7 mV" in lines, lines
        sys.path.insert(0, str(args.skill/"scripts"))
        import adapt
        import audit
        model = adapt.read_source(source)
        assert audit.content_preservation(model, target)["missing_items"] == 0
        tf.paragraphs[0].runs[-1].text = "South mV"
        loss = audit.content_preservation(model, target)
        assert loss["missing_items"] == 1 and "7" in loss["slides"][0]["missing"][0], loss
        print("PASS: soft break and hyperlink survive migration; a missing body value is found despite the notes")
        return 0
    make_source(source, args.external_endpoint)
    subprocess.run([sys.executable, str(Path(__file__).with_name("make_example_template.py")), str(template)], check=True)
    if args.sample_branding:
        add_sample_slides(template)
    if args.template_integrity:
        prs = Presentation(template)
        prs.slide_layouts[6]._element.cSld.set("name", prs.slide_layouts[5].name)
        prs.save(template)
        add_single_prototype(template)
        prs = Presentation(template)
        stamp = prs.slides[0].shapes.add_textbox(Inches(2), Inches(5.6), Inches(3), Inches(.6))
        stamp.name = "Approval stamp"
        stamp.text = "Reviewed imprint"
        prs.save(template)
        prs = Presentation(source)
        slide = prs.slides[1]
        rgb = io.BytesIO()
        Image.new("RGB", (65, 40), "#304055").save(rgb, "PNG")
        picture = slide.shapes.add_picture(rgb, Inches(4), Inches(1.2), Inches(1.3), Inches(0.8))
        picture.name = "Source microscope image"
        picture.crop_left = 0.1
        picture.rotation = 12
        prs.save(source)
    (artifacts / "slide-workorder.json").write_text(json.dumps(dict(mode="adapt", total_slides=3)), encoding="utf-8")
    (inp / "case.json").write_text(json.dumps(dict(case_id="native-media-fixture")), encoding="utf-8")
    cmd = [sys.executable, str(args.skill / "scripts/pslide.py"), "--input", str(inp),
           "--work", str(root / "work"), "--out", str(out), "prepare"]
    with (root / "prepare.log").open("w", encoding="utf-8") as log:
        subprocess.run(cmd, stdout=log, stderr=subprocess.STDOUT, check=True)
    if args.template_integrity:
        return verify_template_integrity(args.skill, root, source, template, out)
    src, adapted = Presentation(source), Presentation(out / "presentation.pptx")
    old = next(s.chart for s in src.slides[1].shapes if s.has_chart)
    new = next(s.chart for s in adapted.slides[1].shapes if s.has_chart)
    table = next(s.table for s in adapted.slides[0].shapes if s.has_table)
    original_book = old.part.chart_workbook.xlsx_part.blob
    try:
        new_book = new.part.chart_workbook.xlsx_part.blob
    except (AttributeError, KeyError):
        new_book = b""
    with pymupdf.open(out / "presentation.pdf") as pdf:
        text = [p.get_text() for p in pdf]
    checks = {
        "target_canvas": adapted.slide_width == Presentation(template).slide_width,
        "table_header": table.cell(0, 1).span_width == 2 and table.cell(0, 2).is_spanned,
        "table_proportions": abs(table.columns[0].width / table.columns[1].width - 2) < 0.01,
        "embedded_workbook": new_book == original_book,
        "chart_series": [(s.name, list(s.values)) for s in new.series] == [(s.name, list(s.values)) for s in old.series],
        "chart_scale": new.value_axis.maximum_scale == 20 and new.value_axis.minimum_scale == 0,
        "notes": adapted.slides[1].notes_slide.notes_text_frame.text == src.slides[1].notes_slide.notes_text_frame.text,
        "rendered_content": len(text) == 3 and "Response (mV)" in text[0] and all(v in text[1] for v in ("North", "South", "Initial", "Final")),
    }
    mapping = json.loads((out / "mapping.json").read_text(encoding="utf-8"))
    report = json.loads((out / "result.json").read_text(encoding="utf-8"))
    media = mapping["slides"][2]["media"]
    if args.sample_branding:
        from pptx.dml.color import RGBColor
        checks["sample_background"] = all(not sl.follow_master_background and
            sl.background.fill.fore_color.rgb == RGBColor.from_string("F2F6F3") for sl in adapted.slides)
        checks["sample_footer_and_counterexamples"] = all(
            "Oakfield Research Forum" in page and "SAMPLE DATA" not in page
            and "SAMPLE CONTENT" not in page and "Sample batch" not in page for page in text)
        sample = Presentation(template).slides[0]
        logo = next(sh for sh in sample.shapes if sh.shape_type == MSO_SHAPE_TYPE.PICTURE)
        checks["logo_bytes_and_position"] = all(any(sh.shape_type == MSO_SHAPE_TYPE.PICTURE and
            sh.image.blob == logo.image.blob and (sh.left, sh.top) == (logo.left, logo.top)
            for sh in sl.shapes) for sl in adapted.slides)
        with pymupdf.open(out / "presentation.pdf") as pdf:
            checks["rendered_background_and_strip"] = all(
                max(abs(a-b) for a,b in zip(page.get_pixmap().pixel(8, y), rgb)) < 4
                for page in pdf for y, rgb in [(8, (242, 246, 243)), (int(page.rect.height)-5, (215, 234, 226))])
    groups = [sh for sh in adapted.slides[2].shapes if sh.shape_type == MSO_SHAPE_TYPE.GROUP]
    if args.external_endpoint:
        checks["cross_group_reference_reported"] = (
            not groups and any(m.get("picture") and m["editable"] is False for m in media)
            and report["status"] == "partial")
    else:
        checks["editable_group"] = len(groups) == 1 and report["content_map"]["content_preservation"]["missing_items"] == 0
        checks["rendered_labels"] = all(label in text[2] for label in ("Probe", "Monitor"))
        if groups:
            group = groups[0]
            ids = {s.name: str(s.shape_id) for s in group.shapes}
            checks["attached_endpoints"] = (group._element.xpath(".//a:stCxn/@id") == [ids["Probe"]]
                                           and group._element.xpath(".//a:endCxn/@id") == [ids["Monitor"]])
            all_ids = adapted.slides[2].shapes._spTree.xpath(".//p:cNvPr/@id")
            checks["unique_ids"] = len(all_ids) == len(set(all_ids))
            original = next(s for s in src.slides[2].shapes if s.shape_type == MSO_SHAPE_TYPE.GROUP)
            inner_pic = group.shapes[-1].shapes[0]
            checks["nested_picture"] = (inner_pic.image.blob == original.shapes[-1].shapes[0].image.blob
                                        and inner_pic.crop_left == inner_pic.crop_right == 0.05)
            checks["diagram_aspect"] = abs(group.width / group.height - original.width / original.height) < 0.00001
    sys.path.insert(0, str(args.skill/"scripts"))
    import adapt
    import audit
    expected = adapt.read_source(source)
    cell_a, cell_b = table.cell(2, 1), table.cell(2, 2)
    cell_a.text, cell_b.text = cell_b.text, cell_a.text
    altered = audit.content_preservation(expected, adapted)
    checks["swapped_cells_detected"] = any("table cells" in message for message in altered["slides"][0]["missing"])
    print(json.dumps(dict(checks=checks, workbook_sha256=hashlib.sha256(original_book).hexdigest()), indent=2))
    return 0 if all(checks.values()) else 1


if __name__ == "__main__":
    sys.exit(main())
