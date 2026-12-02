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


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--save-to", type=Path, help="keep the inspected decks and PDFs in a new folder")
    args = parser.parse_args()
    if args.save_to:
        args.save_to.mkdir(parents=True, exist_ok=False)
        run_test(args.save_to)
    else:
        with tempfile.TemporaryDirectory() as tmp:
            run_test(tmp)
