"""Exercise the normal template-adaptation entry point on a fictional chart and merged table.

Run: python examples/verify_native_media.py NEW_WORK_DIRECTORY
Requires the skill runtime and a working LibreOffice export.
"""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys

import pymupdf
from pptx import Presentation
from pptx.chart.data import CategoryChartData
from pptx.enum.chart import XL_CHART_TYPE, XL_LEGEND_POSITION
from pptx.util import Inches


def make_source(path):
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
    prs.save(path)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("workdir", type=Path)
    parser.add_argument("--skill", type=Path, default=Path(__file__).resolve().parents[1])
    args = parser.parse_args()
    root = args.workdir.resolve()
    root.mkdir(parents=True, exist_ok=False)
    inp, out = root / "input", root / "out"
    artifacts = inp / "artifacts"
    artifacts.mkdir(parents=True)
    source = artifacts / "starting-deck.pptx"
    template = artifacts / "target-template.pptx"
    make_source(source)
    subprocess.run([sys.executable, str(Path(__file__).with_name("make_example_template.py")), str(template)], check=True)
    (artifacts / "slide-workorder.json").write_text(json.dumps(dict(mode="adapt", total_slides=2)), encoding="utf-8")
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
        "rendered_content": len(text) == 2 and "Response (mV)" in text[0] and all(v in text[1] for v in ("North", "South", "Initial", "Final")),
    }
    print(json.dumps(dict(checks=checks, workbook_sha256=hashlib.sha256(original_book).hexdigest()), indent=2))
    return 0 if all(checks.values()) else 1


if __name__ == "__main__":
    sys.exit(main())
