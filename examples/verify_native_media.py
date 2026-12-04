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


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("workdir", type=Path)
    parser.add_argument("--skill", type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument("--external-endpoint", action="store_true")
    parser.add_argument("--sample-branding", action="store_true")
    args = parser.parse_args()
    root = args.workdir.resolve()
    root.mkdir(parents=True, exist_ok=False)
    inp, out = root / "input", root / "out"
    artifacts = inp / "artifacts"
    artifacts.mkdir(parents=True)
    source = artifacts / "starting-deck.pptx"
    template = artifacts / "target-template.pptx"
    make_source(source, args.external_endpoint)
    subprocess.run([sys.executable, str(Path(__file__).with_name("make_example_template.py")), str(template)], check=True)
    if args.sample_branding:
        add_sample_slides(template)
    (artifacts / "slide-workorder.json").write_text(json.dumps(dict(mode="adapt", total_slides=3)), encoding="utf-8")
    (inp / "case.json").write_text(json.dumps(dict(case_id="native-media-fixture")), encoding="utf-8")
    cmd = [sys.executable, str(args.skill / "scripts/pslide.py"), "--input", str(inp),
           "--work", str(root / "work"), "--out", str(out), "prepare"]
    with (root / "prepare.log").open("w", encoding="utf-8") as log:
        subprocess.run(cmd, stdout=log, stderr=subprocess.STDOUT, check=True)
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
    print(json.dumps(dict(checks=checks, workbook_sha256=hashlib.sha256(original_book).hexdigest()), indent=2))
    return 0 if all(checks.values()) else 1


if __name__ == "__main__":
    sys.exit(main())
