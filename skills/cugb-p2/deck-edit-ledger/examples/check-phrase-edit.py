"""Exercise the shipped CLI on a native slide, table and locked page. Requires LibreOffice."""
import argparse
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path
from zipfile import ZipFile

import pymupdf
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.util import Inches, Pt


CLI = Path(__file__).resolve().parents[1] / "scripts" / "pslide.py"


def run_test(folder):
    folder = Path(folder)
    source, work, out = (folder / name for name in ("input", "work", "out"))
    assets = source / "artifacts"
    assets.mkdir(parents=True)
    ppt = Presentation()
    ppt.slide_width, ppt.slide_height = Inches(10), Inches(5.625)
    first = ppt.slides.add_slide(ppt.slide_layouts[6])
    locked = ppt.slides.add_slide(ppt.slide_layouts[6])

    def box(slide, y, size, runs):
        sh = slide.shapes.add_textbox(Inches(.65), Inches(y), Inches(8.7), Inches(.65))
        p = sh.text_frame.paragraphs[0]
        for txt, emphasis in runs:
            r = p.add_run()
            r.text = txt
            r.font.name = "Arial"
            r.font.size = Pt(size)
            r.font.bold = emphasis
            r.font.color.rgb = RGBColor.from_string("126568" if emphasis else "22354B")
        return sh

    box(first, .45, 31, [("Reservoir observations", True)])
    body = box(first, 1.55, 22, [("The ", False), ("initial", True), (" sample", False), (" is ready.", False)])
    table = first.shapes.add_table(2, 2, Inches(.75), Inches(2.8), Inches(7.8), Inches(1.2))
    for row, values in enumerate((("Location", "Review status"), ("North basin", "Pending review"))):
        for col, val in enumerate(values):
            table.table.cell(row, col).text = val
    first.notes_slide.notes_text_frame.text = "Keep the location and review status together."
    box(locked, .45, 31, [("Reference description", True)])
    box(locked, 1.55, 22, [("The sample came from the north basin.", False)])
    locked.notes_slide.notes_text_frame.text = "This slide is locked."
    start = assets / "starting-deck.pptx"
    ppt.save(start)
    with pymupdf.open() as doc:
        doc.new_page().insert_text((45, 70), "North basin. A reviewed sample is ready. Review status: Reviewed.")
        doc.save(source / "paper.pdf")
    (source / "case.json").write_text(json.dumps({"case_id": "phrase-regression", "output_contract":
        ["case_id", "status", "editable_source", "export_artifact", "content_map", "compliance_checks", "exceptions"]}), encoding="utf8")
    (assets / "slide-workorder.json").write_text(json.dumps({"mode": "edit", "total_slides": 2}), encoding="utf8")

    def cli(command, data=None, expect=0):
        result = subprocess.run([sys.executable, str(CLI), "--input", str(source), "--work", str(work), "--out", str(out), command],
                                input=data, capture_output=True, encoding="utf8", env=dict(os.environ, PYTHONUTF8="1"), timeout=300)
        (folder / ("last-" + command + ".txt")).write_text(result.stdout + result.stderr, encoding="utf8")
        assert result.returncode == expect, result.stdout[-900:] + result.stderr[-900:]

    cli("prepare")
    pdf = out / "presentation.pdf"
    before_pdf = (folder / "before.pdf")
    before_pdf.write_bytes(pdf.read_bytes())
    phrase = ("=== edit phrase\nop: revise_phrase\nslide: s1\nshape: #%d\nmatch: initial sample\n"
              "text: reviewed sample\nreason: correct the sample description\n" % body.shape_id)
    cell = ("=== edit cell\nop: revise_phrase\nslide: s1\nshape: #%d\ncell: 2,2\nmatch: Pending review\n"
            "text: Reviewed\nreason: use the reviewed status\n" % table.shape_id)
    cli("edit", phrase + cell)
    deck_file = out / "presentation.pptx"

    def xml(file):
        with ZipFile(file) as z:
            return {name: z.read(name) for name in z.namelist() if name.endswith((".xml", ".rels"))}

    old, edited = xml(start), xml(deck_file)
    assert old.keys() == edited.keys()
    assert [key for key in old if old[key] != edited[key]] == ["ppt/slides/slide1.xml"]
    revised = Presentation(deck_file)
    shapes = {s.shape_id: s for s in revised.slides[0].shapes}
    runs = shapes[body.shape_id].text_frame.paragraphs[0].runs
    assert [r.text for r in runs] == ["The ", "reviewed", " sample", " is ready."]
    assert [r.font.bold for r in runs] == [False, True, False, False]
    assert shapes[table.shape_id].table.cell(1, 1).text == "Reviewed"
    assert shapes[table.shape_id].table.cell(1, 0).text == "North basin"
    with pymupdf.open(before_pdf) as before, pymupdf.open(pdf) as after:
        assert len(before) == len(after) == 2
        assert before[1].get_pixmap().samples == after[1].get_pixmap().samples
        assert before[0].get_pixmap().samples != after[0].get_pixmap().samples
        assert "reviewed sample" in after[0].get_text() and "Reviewed" in after[0].get_text()
    cli("edit", phrase, expect=2)
    assert xml(deck_file) == edited
    assert json.loads((out / "result.json").read_text(encoding="utf8"))["status"] == "partial"
    assert "PHRASE_MATCH" in (folder / "last-edit.txt").read_text(encoding="utf8")
    print("PASS: native run styles, table cell, exact XML scope, locked-page pixels, stale-edit rejection")


def check_duplicate(folder):
    from pptx.chart.data import CategoryChartData
    from pptx.enum.chart import XL_CHART_TYPE

    folder = Path(folder)
    inp, work, out = (folder / name for name in ("input", "work", "out"))
    assets = inp / "artifacts"
    assets.mkdir(parents=True)
    prs = Presentation()
    first = prs.slides.add_slide(prs.slide_layouts[6])
    second = prs.slides.add_slide(prs.slide_layouts[6])
    data = CategoryChartData()
    data.categories = ["North", "South"]
    data.add_series("Reading", [3, 5])
    first.shapes.add_chart(XL_CHART_TYPE.COLUMN_CLUSTERED, Inches(1), Inches(2), Inches(7), Inches(3), data)
    title = first.shapes.add_textbox(Inches(1), Inches(.6), Inches(8), Inches(.6))
    run = title.text_frame.paragraphs[0].add_run()
    run.text = "Source report"
    run.hyperlink.address = "https://example.org/report"
    title.click_action.target_slide = second
    first.notes_slide.notes_text_frame.text = "North and South readings."
    first.background.fill.solid()
    first.background.fill.fore_color.rgb = RGBColor.from_string("E9F4F1")
    second.shapes.add_textbox(Inches(1), Inches(1), Inches(8), Inches(1)).text = "Protected reference slide"
    original = assets / "starting-deck.pptx"
    prs.save(original)
    properties = {"case_id": {"type": "string"}, "status": {"type": "string"},
                  "editable_source": {"type": "string"}, "export_artifact": {"type": "array"},
                  "exceptions": {"type": "array"}, "operator_note": {"type": "string"}}
    schema = {"type": "object", "properties": properties, "required": list(properties)}
    (inp/"case.json").write_text(json.dumps({"case_id": 'duplicate-regression', "output_contract": schema}), encoding="utf-8")
    (assets / "slide-workorder.json").write_text('{"mode":"edit","total_slides":3}', encoding="utf8")

    for command, data in (("prepare", None), ("edit", "=== edit copy\nop: duplicate_slide\nslide: s1\nafter: s2\nreason: Reuse the measurement slide\n")):
        result = subprocess.run([sys.executable, str(CLI), "--input", str(inp), "--work", str(work),
                                 "--out", str(out), command], input=data, capture_output=True,
                                encoding="utf8", env=dict(os.environ, PYTHONUTF8="1"), timeout=300)
        (folder / (command+".log")).write_text(result.stdout+result.stderr, encoding="utf8")
        assert result.returncode == 0, result.stdout[-1200:] + result.stderr[-1200:]
        if command == "prepare":
            (folder/"before.pdf").write_bytes((out/"presentation.pdf").read_bytes())
    result = json.loads((out/"result.json").read_text(encoding="utf-8"))
    assert result["status"] == "partial" and result["case_id"] == 'duplicate-regression', result
    assert Path(result["editable_source"]).is_file(), result["editable_source"]
    assert Path(out/"presentation.pdf") in [Path(path) for path in result["export_artifact"]]
    assert any("operator_note" in message for message in result["exceptions"]), result["exceptions"]
    saved = Presentation(out/"presentation.pptx")
    assert len(saved.slides) == 3
    original_chart = saved.slides[0].shapes[0].chart
    clone = saved.slides[2]
    cloned_chart = clone.shapes[0].chart
    assert list(cloned_chart.series[0].values) == [3, 5]
    assert cloned_chart.part is not original_chart.part
    old_book = original_chart.part.chart_workbook.xlsx_part
    new_book = cloned_chart.part.chart_workbook.xlsx_part
    assert new_book is not old_book and new_book.blob == old_book.blob
    copied_title = clone.shapes[1]
    assert copied_title.click_action.target_slide == saved.slides[1]
    assert copied_title.text_frame.paragraphs[0].runs[0].hyperlink.address == "https://example.org/report"
    assert clone.notes_slide.notes_text_frame.text == "North and South readings."
    assert clone.background.fill.fore_color.rgb == RGBColor.from_string("E9F4F1")
    with pymupdf.open(folder/"before.pdf") as before, pymupdf.open(out/"presentation.pdf") as after:
        assert len(after) == 3
        assert all(before[i].get_pixmap().samples == after[i].get_pixmap().samples for i in range(2))
        assert all(label in after[2].get_text() for label in ("North", "South", "Reading"))
    report = json.loads((work/"render_report.json").read_text(encoding="utf-8"))
    assert not any(issue["code"] == "BLANK_SLIDE" for issue in report["issues"]), report["issues"]
    sys.path.insert(0, str(CLI.parent))
    from deck import Editor
    editor = Editor(out/"presentation.pptx", ["s1", "s2", "n2"])
    editor.duplicate_slide("s1", {"reason": "Repeat after a previously deleted copy"})
    assert editor.ids == ["s1", "s2", "n2", "n3"], editor.ids
    print("PASS: duplicate has its own editable chart/workbook, links, background and notes; original pages render identically")


def check_chart_update(folder):
    from pptx.chart.data import CategoryChartData
    from pptx.enum.chart import XL_CHART_TYPE
    from pptx.oxml.ns import qn

    inp, work, out = (Path(folder) / name for name in ("input", "work", "out"))
    inp.mkdir()
    start = inp / "starting-deck.pptx"
    prs = Presentation()
    first = prs.slides.add_slide(prs.slide_layouts[6])
    second = prs.slides.add_slide(prs.slide_layouts[6])
    data = CategoryChartData()
    data.categories = ["North", "South"]
    data.add_series("Reading", [3, 5], number_format="0.0")
    data.add_series("Baseline", [1, 2], number_format="0.0")
    a = first.shapes.add_chart(XL_CHART_TYPE.COLUMN_CLUSTERED, Inches(1), Inches(1), Inches(7), Inches(4), data)
    b = second.shapes.add_chart(XL_CHART_TYPE.COLUMN_CLUSTERED, Inches(1), Inches(1), Inches(7), Inches(4), data)
    a.chart.has_title = True
    a.chart.chart_title.text_frame.text = "Basin observations"
    a.chart.series[0].format.fill.solid()
    a.chart.series[0].format.fill.fore_color.rgb = RGBColor.from_string("126568")
    first.notes_slide.notes_text_frame.text = "Reading and reference from the data supplied in the workorder."
    b_chart = b._element.find(".//" + qn("c:chart"))
    b_chart.set(qn("r:id"), second.part.relate_to(a.chart.part, second.part.rels[b_chart.get(qn("r:id"))].reltype))
    prs.save(start)
    (inp / "slide-workorder.json").write_text('{"mode":"edit","total_slides":2,"locked_pages":[2]}', encoding="utf-8")
    csv = inp / "measurements.csv"
    csv.write_text("basin,measured,ref\nNorth,12,2\nSouth,15,4\n", encoding="utf-8")

    def cli(command, data=None, expect=0):
        result = subprocess.run([sys.executable, str(CLI), "--input", str(inp), "--work", str(work),
                                 "--out", str(out), command], input=data, capture_output=True,
                                encoding="utf-8", timeout=300)
        assert result.returncode == expect, result.stdout[-1200:] + result.stderr[-1200:]
        return result.stdout

    cli("prepare")
    old_chart = Presentation(start).slides[0].shapes[0].chart
    previous = old_chart.part.chart_workbook.xlsx_part.blob
    old_hash = json.loads((work / "start_snapshot.json").read_text())["slides"][0]["shapes"][0].get("fp")
    order = ("=== edit chart\nop: replace_chart_data\nslide: s1\nshape: #%d\nfile: measurements.csv\n"
             "category: basin\nseries: {\"Reading\":\"measured\",\"Baseline\":\"ref\"}\n"
             "expect: %s\nreason: apply the supplied measurements\n") % (a.shape_id, old_hash)
    assert "CHART_CHANGED" in cli("edit", order.replace(old_hash, "0" * 64), expect=2)
    cli("edit", order)
    saved = Presentation(out / "presentation.pptx")
    new_chart, preserved = [slide.shapes[0].chart for slide in saved.slides]
    assert new_chart.chart_title.text_frame.text == "Basin observations"
    assert new_chart.series[0].format.fill.fore_color.rgb == RGBColor.from_string("126568")
    assert new_chart.series[0]._element.xpath(".//c:numCache/c:formatCode")[0].text == "0.0"
    assert [series.name for series in new_chart.series] == ["Reading", "Baseline"]
    assert [list(series.values) for series in new_chart.series] == [[12, 15], [2, 4]]
    assert [list(series.values) for series in preserved.series] == [[3, 5], [1, 2]]
    assert new_chart.part is not preserved.part
    assert preserved.part.chart_workbook.xlsx_part.blob == previous
    from io import BytesIO
    from lxml import etree
    with ZipFile(BytesIO(new_chart.part.chart_workbook.xlsx_part.blob)) as xlsx:
        worksheet = etree.fromstring(xlsx.read("xl/worksheets/sheet1.xml"))
        assert worksheet.xpath("string(//*[local-name()='c'][@r='B2']/*[local-name()='v'])") == "12"
    result = json.loads((out / "result.json").read_text(encoding="utf-8"))
    assert {r["check"]: r["status"] for r in result["compliance_checks"]}["native_chart_data_verified"] == "pass"
    assert {r["check"]: r["status"] for r in result["compliance_checks"]}["protected_pages_pixel_identical"] == "pass"
    assert result["content_map"]["slides"][0]["chart_data"][0]["file"] == "measurements.csv"
    print("PASS: CSV data, protected shared chart, stale version guard, native workbook/cache and evidence map")


def check_edit_protection(folder):
    from PIL import Image, ImageDraw
    from pptx.chart.data import CategoryChartData
    from pptx.enum.chart import XL_CHART_TYPE

    folder = Path(folder)
    inp, work, out = (folder / name for name in ("input", "work", "out"))
    inp.mkdir()
    prs = Presentation()
    first, locked, reference = [prs.slides.add_slide(prs.slide_layouts[6]) for _ in range(3)]
    old = inp / "old.png"
    Image.new("RGB", (700, 400), "blue").save(old)
    new = inp / "new.png"
    image = Image.new("RGB", (630, 360), "white")
    draw = ImageDraw.Draw(image)
    draw.rectangle((0, 0, 58, 359), fill="red")
    draw.rectangle((571, 0, 629, 359), fill="lime")
    image.save(new)
    picture = first.shapes.add_picture(str(old), Inches(1), Inches(1.5), Inches(5.25), Inches(3))
    picture.crop_left = picture.crop_right = .14
    first.notes_slide.notes_text_frame.text = "Check that both panel edges stay visible."
    label = locked.shapes.add_textbox(Inches(1), Inches(.6), Inches(8), Inches(.6))
    label.text = "Protected chart"
    data = CategoryChartData()
    data.categories = ["North", "South"]
    data.add_series("Reading", [3, 5])
    locked.shapes.add_chart(XL_CHART_TYPE.COLUMN_CLUSTERED, Inches(1), Inches(2), Inches(7), Inches(3), data)
    reference.shapes.add_textbox(Inches(1), Inches(.6), Inches(8), Inches(.6)).text = "Read-only source page"
    source = inp / "starting-deck.pptx"
    prs.save(source)
    (inp / "slide-workorder.json").write_text(json.dumps(
        {"mode": "edit", "locked_pages": [2], "editable_pages": [1], "total_slides": 3}), encoding="utf-8")

    def cli(cmd, edit=None, expect=0):
        result = subprocess.run([sys.executable, str(CLI), "--input", str(inp), "--work", str(work),
                                 "--out", str(out), cmd], input=edit, capture_output=True, encoding="utf-8", timeout=300)
        assert result.returncode == expect, result.stdout[-1600:] + result.stderr[-1600:]
        return result.stdout

    def check(name, expected):
        result = json.loads((out / "result.json").read_text(encoding="utf-8"))
        row = next(r for r in result["compliance_checks"] if r["check"] == name)
        assert row["status"] == expected, row
        return row

    cli("prepare")
    assert "PAGE_PROTECTED" in cli("edit", "=== edit frozen\nop: revise_phrase\nslide: s2\nshape: #%d\n"
        "match: Protected chart\ntext: Tampered chart\nreason: Exercise page lock\n" % label.shape_id, expect=2)
    assert "PAGE_PROTECTED" in cli("edit", "=== edit readonly\nop: set_notes\nslide: s3\n"
        "notes: Not authorized\nreason: Exercise allowlist\n", expect=2)
    assert "LOCKED_PAGE_POSITION" in cli("edit", "=== edit move\nop: move_slide\nslide: s1\nafter: s2\n"
        "reason: Exercise locked position\n", expect=2)
    assert "LOCKED_PAGE_POSITION" in cli("edit", "=== edit delete\nop: delete_slide\nslide: s1\n"
        "reason: Deleting before a fixed slot would shift it\n", expect=2)
    check("protected_pages_preserved", "pass")
    check("protected_pages_pixel_identical", "pass")
    cli("edit", "=== edit picture\nop: replace_picture\nslide: s1\nshape: #%d\nfile: new.png\n"
        "reason: Add pre-cropped panel from the fixture\n" % picture.shape_id)
    check("untouched_content_identical_to_start", "pass")
    saved = Presentation(out / "presentation.pptx")
    replacement = saved.slides[0].shapes[0]
    assert replacement.crop_left == replacement.crop_right == 0
    assert (replacement.left, replacement.top, replacement.width, replacement.height) == (
        picture.left, picture.top, picture.width, picture.height)
    with pymupdf.open(out / "presentation.pdf") as pdf:
        rendered = pdf[0].get_pixmap()
        red, green = rendered.pixel(78, 125), rendered.pixel(443, 125)
        assert red[0] > 240 and max(red[1:]) < 16, red
        assert green[1] > 240 and max(green[0], green[2]) < 16, green

    # Change only the protected chart payload in the working PPTX. Slide and shape XML stay the same.
    current = work / "edit" / "current.pptx"
    changed = Presentation(current)
    changed_chart = changed.slides[1].shapes[1].chart
    updated = CategoryChartData()
    updated.categories = ["North", "South"]
    updated.add_series("Reading", [30, 50])
    same_slide_xml = changed.slides[1]._element.xml
    changed_chart.replace_data(updated)
    assert changed.slides[1]._element.xml == same_slide_xml
    changed.save(current)
    cli("make")
    check("untouched_content_identical_to_start", "fail")
    assert "s2" in check("protected_pages_preserved", "fail")["detail"]
    assert "s2" in check("protected_pages_pixel_identical", "fail")["detail"]
    print("PASS: workorder authorization, locked positions, native chart audit, rendered pixel audit and uncropped replacement")


def check_delete_dependency(folder):
    inp, work, out = (Path(folder) / name for name in ("input", "work", "out"))
    inp.mkdir()
    prs = Presentation()
    first, second = [prs.slides.add_slide(prs.slide_layouts[6]) for _ in range(2)]
    linked = first.shapes.add_textbox(Inches(1), Inches(1), Inches(8), Inches(1))
    linked.text = "Jump to the measurements"
    linked.click_action.target_slide = second
    second.shapes.add_textbox(Inches(1), Inches(1), Inches(8), Inches(1)).text = "Measurements"
    prs.save(inp / "starting-deck.pptx")
    (inp / "slide-workorder.json").write_text('{"mode":"edit","editable_pages":[2],"locked_pages":[1]}', encoding="utf-8")
    command = [sys.executable, str(CLI), "--input", str(inp), "--work", str(work), "--out", str(out)]
    subprocess.run(command + ["prepare"], check=True, capture_output=True, encoding="utf-8", timeout=300)
    attempted = subprocess.run(command + ["edit"], input="=== edit delete\nop: delete_slide\nslide: s2\nreason: Remove the linked measurements.\n",
                               capture_output=True, encoding="utf-8", timeout=300)
    assert attempted.returncode == 2 and "SOURCE_DEPENDENCY" in attempted.stdout, attempted.stdout + attempted.stderr
    final = Presentation(out / "presentation.pptx")
    assert len(final.slides) == 2
    assert final.slides[0].shapes[0].click_action.target_slide == final.slides[1]
    print("PASS: deleting a linked page cannot break a protected slide's hyperlink")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--save-to", type=Path, help="keep the inspected decks and PDFs in a new folder")
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--duplicate", action="store_true", help="exercise copying a chart and links")
    modes.add_argument("--protection", action="store_true", help="exercise source page protection and pre-cropped picture replacement")
    modes.add_argument("--chart-data", action="store_true", help="exercise native chart and workbook updates from CSV")
    modes.add_argument("--delete-check", action="store_true", help="exercise dependency preservation on slide deletion")
    args = parser.parse_args()
    test = run_test
    for selected, candidate in ((args.duplicate, check_duplicate), (args.protection, check_edit_protection),
                                (args.chart_data, check_chart_update), (args.delete_check, check_delete_dependency)):
        if selected:
            test = candidate
            break
    if args.save_to:
        args.save_to.mkdir(parents=True, exist_ok=False)
        test(args.save_to)
    else:
        with tempfile.TemporaryDirectory() as tmp:
            test(tmp)
