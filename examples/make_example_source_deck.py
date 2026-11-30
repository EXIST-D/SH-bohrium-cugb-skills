"""dev fixture: a deliberately messy 'someone else's' deck on python-pptx's default 4:3 template: hard-coded fonts / sizes / colours, a picture, a table, a chart, a free callout, notes, Chinese text.
All content is invented for testing."""
import io, sys
from pptx import Presentation
from pptx.util import Inches, Pt
from pptx.dml.color import RGBColor
from pptx.chart.data import CategoryChartData
from pptx.enum.chart import XL_CHART_TYPE
from PIL import Image, ImageDraw
out = sys.argv[1]
prs = Presentation()
def style(tf, size, font="Courier New", color=(0x99, 0x00, 0x33), bold=None):
    for p in tf.paragraphs:
        for r in p.runs:
            r.font.size = Pt(size); r.font.name = font; r.font.color.rgb = RGBColor(*color)
            if bold is not None: r.font.bold = bold
def img(w=900, h=500, label="invented figure"):
    im = Image.new("RGB", (w, h), "white"); d = ImageDraw.Draw(im)
    for i, v in enumerate((120, 300, 210, 380, 260)): d.rectangle([60 + i * 160, h - 60 - v, 60 + i * 160 + 110, h - 60], fill=(40 + i * 30, 90, 200 - i * 25), outline="black")
    d.line([40, h - 60, w - 30, h - 60], fill="black", width=3); d.text((w // 2 - 40, 20), label, fill="black")
    b = io.BytesIO(); im.save(b, "PNG"); b.seek(0); return b
s = prs.slides.add_slide(prs.slide_layouts[0]); s.shapes.title.text = "Soil moisture and landslide onset in an invented catchment"; s.placeholders[1].text = "Group meeting - A. Example, B. Placeholder"
style(s.shapes.title.text_frame, 40, "Courier New"); style(s.placeholders[1].text_frame, 20, "Courier New")
s.notes_slide.notes_text_frame.text = "Introduce the question: does antecedent soil moisture predict onset better than rainfall alone? 12 minutes."
s = prs.slides.add_slide(prs.slide_layouts[1]); s.shapes.title.text = "Why soil moisture?"
tf = s.placeholders[1].text_frame; tf.text = "Rainfall thresholds miss wet-antecedent events"
p = tf.add_paragraph(); r = p.add_run(); r.text = "Soil moisture integrates the previous 14 days"; r.font.bold = True
p = tf.add_paragraph(); p.level = 1; r = p.add_run(); r.text = "sensor depth 0.3 m; 15-minute sampling"; r.font.italic = True
p = tf.add_paragraph(); r = p.add_run(); r.text = "H"; r2 = p.add_run(); r2.text = "2"; r2._r.get_or_add_rPr().set("baseline", "-25000"); r3 = p.add_run(); r3.text = "O content matters for failure"
style(tf, 24, "Courier New", (0x99, 0, 0x33)); style(s.shapes.title.text_frame, 36)
s.notes_slide.notes_text_frame.text = "Rainfall alone misses events after a wet fortnight. Say the 14-day window is from the study design."
tb = s.shapes.add_textbox(Inches(6.2), Inches(5.6), Inches(3.2), Inches(0.8)); tb.text_frame.text = "Fig. 2 is on the next slide"; style(tb.text_frame, 14, "Courier New", (0, 0, 0))
s = prs.slides.add_slide(prs.slide_layouts[5]); s.shapes.title.text = "Onset probability rises with soil moisture"; style(s.shapes.title.text_frame, 32)
s.shapes.add_picture(img(), Inches(1.0), Inches(1.6), width=Inches(8.0)); s.shapes[-1]._element.nvPicPr.cNvPr.set("descr", "Bar chart: onset probability by soil-moisture class (invented)")
s.notes_slide.notes_text_frame.text = "Read the bars from left to right; the fourth class is the peak."
s = prs.slides.add_slide(prs.slide_layouts[5]); s.shapes.title.text = "Sensor summary"; style(s.shapes.title.text_frame, 32)
rows = [["Site", "Depth / m", "Events", "Median VWC / %"], ["A", "0.3", "7", "31"], ["B", "0.3", "4", "27"], ["C", "0.6", "9", "35"]]
gt = s.shapes.add_table(4, 4, Inches(0.7), Inches(1.8), Inches(8.6), Inches(2.4))
for i, r in enumerate(rows):
    for j, c in enumerate(r): gt.table.cell(i, j).text = c
s = prs.slides.add_slide(prs.slide_layouts[5]); s.shapes.title.text = "Events per month"; style(s.shapes.title.text_frame, 32)
cd = CategoryChartData(); cd.categories = ["Jun", "Jul", "Aug", "Sep"]; cd.add_series("Events", (2, 6, 9, 3)); cd.add_series("Wet-antecedent", (0, 3, 6, 1))
s.shapes.add_chart(XL_CHART_TYPE.COLUMN_CLUSTERED, Inches(0.8), Inches(1.6), Inches(8.4), Inches(4.8), cd)
s.notes_slide.notes_text_frame.text = "Events peak in August; two thirds of them follow a wet fortnight."
s = prs.slides.add_slide(prs.slide_layouts[1]); s.shapes.title.text = "局限与下一步"; s.placeholders[1].text = "仅在单一流域验证\n植被覆盖度低于 15% 时误差增大\n下一步：增加 3 个流域"
style(s.shapes.title.text_frame, 36, "Courier New"); style(s.placeholders[1].text_frame, 24, "Courier New")
prs.save(out); print("saved", out, len(prs.slides), "slides")
