"""dev: the naive 'apply the template' baseline = paste the old shapes unchanged onto blank-ish slides of the new template (old explicit fonts, sizes, positions kept; charts cannot be pasted this way).
Measured with the SAME audits as the Skill's output. usage: baseline_paste.py SOURCE.pptx TEMPLATE.pptx OUTDIR"""
import copy, os, sys, json
sys.path.insert(0, "contests/cugb-p2/p2-09-ppt-template-adaptation/submission/scripts")
import adapt, audit, deck, render, template as tpl
from pptx import Presentation
src_path, tpl_path, outdir = sys.argv[1:4]
os.makedirs(outdir, exist_ok=True)
src = adapt.read_source(src_path)
prs = Presentation(tpl_path)
import build
if len(prs.slides): build._remove_slides(prs)
tm = tpl.analyze_prs(prs, tpl_path)
lay = tpl.layout_obj(prs, tm["roles"]["title_only"] if "title_only" in tm["roles"] else tm["roles"]["content"])
for s in src["slides"]:
    sl = prs.slides.add_slide(lay)
    for sh in list(sl.shapes): sh._element.getparent().remove(sh._element)
    for sh in s["src"].shapes:
        if getattr(sh, "has_chart", False) and sh.has_chart: continue   # a chart cannot be pasted by copying XML
        el = copy.deepcopy(sh._element)
        for blip in el.iter("{http://schemas.openxmlformats.org/drawingml/2006/main}blip"):
            rid = blip.get("{http://schemas.openxmlformats.org/officeDocument/2006/relationships}embed")
            if rid:
                part = s["src"].part.related_part(rid)
                blip.set("{http://schemas.openxmlformats.org/officeDocument/2006/relationships}embed", sl.part.relate_to(part, "http://schemas.openxmlformats.org/officeDocument/2006/relationships/image"))
        sl.shapes._spTree.append(el)
    if s["notes"]: sl.notes_slide.notes_text_frame.text = s["notes"]
p = os.path.join(outdir, "presentation.pptx"); prs.save(p)
r = render.export_pdf(p, outdir); rep = render.check(p, r["pdf"], outdir) if r["ok"] else {"issues": []}
prs2 = Presentation(p); tm2 = tpl.analyze(tpl_path)
inh = audit.inheritance_audit(prs2, tm2)["totals"]; con = audit.consistency_audit(prs2, tm2); pres = audit.content_preservation(src, prs2)
print(json.dumps({"deck": "naive paste", "slides": len(prs2.slides), "text_in_placeholders": "%d/%d" % (inh["placeholder_text_shapes"], inh["text_shapes"]), "explicit_font_runs": inh["explicit_font_runs"], "explicit_color_runs": inh["explicit_color_runs"],
                  "consistency_warnings": len([i for i in con["issues"] if i["level"] in ("warn", "error")]), "out_of_bounds": len([i for i in con["issues"] if i["code"] == "OUT_OF_BOUNDS"]), "missing_content_items": pres["missing_items"],
                  "render_overflow_slides": len({i["slide"] for i in rep["issues"] if i["code"] in ("OVERFLOW", "OFF_PAGE")}), "notes_kept": sum(1 for sl in prs2.slides if sl.has_notes_slide and sl.notes_slide.notes_text_frame.text.strip())}))
