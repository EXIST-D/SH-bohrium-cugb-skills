"""adaptfinal - records and result.json for ADAPT mode (a starting deck rebuilt inside a target template).

mapping.md|json               source slide -> kind -> layout used, media placed (scaled from -> to), free shapes kept or not
deviations.md|json            per slide everything that differs from a plain layout: fallbacks, geometry overrides, font-size steps, overflow risks, converted charts, hard-coded runs
inheritance_audit.json        layout from the template, placeholders inherited, explicit fonts / sizes / colours counts
consistency.md                same layout -> same title position and size ladder, footer and slide number, bounds, overlaps, theme contrast
content_preservation.md       every title / paragraph / table cell / note / picture / chart of the source is on the adapted slide
export_parity.md              words of each slide in the .pptx vs the rendered PDF page
plus the edit records (change_log.md, version_history.json, diff.md ...) of editfinal for any edits made after the adaptation
"""
from __future__ import annotations

import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import audit  # noqa: E402
import editfinal  # noqa: E402
import finalize as fin  # noqa: E402


def _w(path, txt):
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(txt)


def _j(path, obj):
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(obj, fh, ensure_ascii=False, indent=1, default=str)


def waived_from_log(edit_log):
    """text removed by an applied edit that has a reason is a documented decision, not a loss"""
    waived, removed = {}, []
    for r in edit_log:
        op = r.get("op")
        if r.get("rejected") or not r.get("reason"):
            continue
        before, after = r.get("before") or "", r.get("after") or ""
        if op == "replace_picture" and before.startswith("image "):
            waived.setdefault(r["slide"], {}).setdefault("pictures", set()).add((r["shape"], before[6:18]))
            removed.append("%s: replaced source picture %s" % (r["slide"], r["shape"]))
            continue
        if op not in ("set_text", "set_bullets", "set_title", "rewrite_slide", "set_notes"):
            continue
        category = "notes" if op == "set_notes" else "visible"
        old_items = [before] if category == "notes" else before.split("\n")
        current = {tuple(audit._norm_tokens(line)) for line in
                   ([after] if category == "notes" else after.split("\n"))}
        for line in old_items:
            tokens = tuple(audit._norm_tokens(line))
            if tokens and tokens not in current:
                removed.append("%s: %s" % (r["slide"], line[:70]))
                waived.setdefault(r["slide"], {}).setdefault(category, set()).add(tokens)
    return waived, removed


def finalize_adapt(w, out_dir, case, constraints, ev, ix, start_adapted, now, touched, deleted, edit_log, versions, render_rep, before_dir, state, adapt_report, src_model, tm, prs_now, pptx, pdf, src_file, tpl_file):
    res, rows = editfinal.finalize_edit(w, out_dir, case, constraints, ev, ix, start_adapted, now, touched, deleted, edit_log, versions, render_rep, before_dir, state, require_ops=False, apply_output_contract=False)
    ids = [slide["id"] for slide in now["slides"]]
    inh = audit.inheritance_audit(prs_now, tm, adapt_report["slides"], ids)
    con = audit.consistency_audit(prs_now, tm)
    waived, removed_items = waived_from_log(edit_log)
    deliberate_deletions = {r["slide"] for r in edit_log if
                            r.get("op") == "delete_slide" and r.get("reason") and not r.get("rejected")} & deleted
    removed_items += ["%s: deleted source slide by request" % sid for sid in sorted(deliberate_deletions)]
    pres = audit.content_preservation(src_model, prs_now, waived, ids=ids, deleted=deliberate_deletions)
    pres["waived_by_edits"] = removed_items
    par = audit.export_parity(pptx, pdf)
    # ---- records
    mp = os.path.join(out_dir, "mapping.json")
    _j(mp, {"template": tpl_file, "source_deck": src_file, "slides": adapt_report["slides"], "layout_use": adapt_report["layout_use"], "template_notes": adapt_report["template_notes"]})
    lines = ["# Mapping: source slide -> template layout", "", "Template: %s (%s) | source deck: %s (%s)" % (tpl_file, adapt_report["aspect"], src_file, adapt_report["source_aspect"]), "",
             "| source | kind | was layout | now layout | media | free shapes | notes |", "|-|-|-|-|-|-|-|"]
    for r in adapt_report["slides"]:
        med = "; ".join("%s%s" % (m["kind"], (" %s->%s in" % (m["from"], m["scaled_to"])) if m.get("scaled_to") else (" editable" if m.get("editable") else (" as picture" if m.get("editable") is False else ""))) for m in r["media"]) or "-"
        lines.append("| %s (#%d) | %s | %s | %s | %s | %s | %s |" % (r["id"], r["source_n"], r["kind"], r["source_layout"], r["layout"], med.replace("|", "/"), "; ".join(f["kept_as"] for f in r["free_shapes"]) or "-", ("; ".join(r["fallbacks"])[:90]) if r["fallbacks"] else ""))
    _w(os.path.join(out_dir, "mapping.md"), "\n".join(lines) + "\n")
    dev = []
    inh_by = {s["id"]: s for s in inh["per_slide"]}
    for r in adapt_report["slides"]:
        i = inh_by.get(r["id"], {})
        dev.append({"slide": r["source_n"], "id": r["id"], "layout": r["layout"], "fallbacks": r["fallbacks"], "geometry_overrides": r["geometry_overrides"] + i.get("geometry_overrides", []), "font_steps": r["adjust"],
                    "overflow_risks": r["overflow_risk"], "explicit_fonts": i.get("explicit_fonts", []), "explicit_sizes": i.get("explicit_sizes", 0), "explicit_colors": i.get("explicit_colors", 0),
                    "converted": [m for m in r["media"] if m.get("editable") is False], "dropped_source_formatting": "fonts, sizes and colours of the source were not carried over (theme inheritance)"})
    _j(os.path.join(out_dir, "deviations.json"), dev)
    dl = ["# Deviations from the plain template layout, slide by slide", "", "| slide | layout | fallbacks | geometry overrides | font steps | overflow risks | converted |", "|-|-|-|-|-|-|-|"]
    for d in dev:
        dl.append("| %d | %s | %s | %s | %s | %s | %s |" % (d["slide"], d["layout"], "; ".join(d["fallbacks"])[:90] or "-", ", ".join(d["geometry_overrides"]) or "-", "; ".join(d["font_steps"]) or "-", "; ".join(d["overflow_risks"])[:70] or "-", ", ".join(m["name"] for m in d["converted"]) or "-"))
    _w(os.path.join(out_dir, "deviations.md"), "\n".join(dl) + "\n")
    _j(os.path.join(out_dir, "inheritance_audit.json"), inh)
    cl = ["# Consistency audit", "", "Layouts: " + "; ".join("%s -> slides %s, title sizes %s pt, body sizes %s pt, %d title position(s)" % (g["layout"], g["slides"], g["title_sizes_pt"], g["body_sizes_pt"], g["title_positions"]) for g in con["groups"]), "", "Theme text/background contrast: %s" % con["theme_contrast_ratio"], ""]
    cl += ["- %s %s%s: %s" % (i["level"].upper(), i["code"], (" slide %s" % i["slide"]) if i.get("slide") else "", i["msg"]) for i in con["issues"]] or ["No consistency issues found."]
    _w(os.path.join(out_dir, "consistency.md"), "\n".join(cl) + "\n")
    pl = ["# Content preservation (source deck -> adapted deck)", "", "Slides: %d -> %d | missing items: %d | removed on purpose by edits with a reason: %d" % (pres["slides_src"], pres["slides_new"], pres["missing_items"], len(removed_items)), "", "| slide | pictures | charts | tables | missing |", "|-|-|-|-|-|"]
    for r in pres["slides"]:
        pl.append("| %s | %s/%s | %s/%s | %s/%s | %s |" % (r["id"], r["pictures"][1], r["pictures"][0], r.get("charts", (0, 0))[1], r.get("charts", (0, 0))[0], r.get("tables", (0, 0))[1], r.get("tables", (0, 0))[0], "; ".join(r["missing"])[:120] or "-"))
    if removed_items:
        pl += ["", "Removed on purpose (edit with a reason):"] + ["- " + x for x in removed_items]
    _w(os.path.join(out_dir, "content_preservation.md"), "\n".join(pl) + "\n")
    el = ["# Export parity (PPTX slide vs rendered PDF page)", ""]
    if par.get("ok"):
        el += ["Expected slide size: %g × %g pt" % tuple(par["pptx_canvas_pt"]), ""]
        el += ["| slide | rendered page size (pt) | canvas matches | share of PPTX text occurrences found | missing words or values | missing numeric values |",
               "|-|-|-|-|-|-|"]
        el += ["| %d | %g × %g | %s | %.2f | %s | %s |" % (r["n"], *r["pdf_canvas_pt"],
               "yes" if r["canvas_matches"] else "no", r["ratio"], ", ".join(r["missing"]) or "-",
               ", ".join(r["missing_numbers"]) or "-") for r in par["slides"]]
    else:
        el.append("not checked: %s" % par.get("error"))
    _w(os.path.join(out_dir, "export_parity.md"), "\n".join(el) + "\n")
    # ---- add adapt checks to result.json
    checks = res["compliance_checks"]

    def add(name, status, detail=""):
        checks.append({"check": name, "status": status, "detail": detail})
    t = inh["totals"]
    add("template_layouts_really_used",
        "pass" if t["slides_with_expected_layout"] == t["slides"] and t["slides"] else "fail",
        "%d of %d slides match their assigned template layout, master and theme" %
        (t["slides_with_expected_layout"], t["slides"]))
    missing_ph = t["missing_required_placeholders"] + t["unmatched_layout_placeholders"]
    add("placeholders_inherited", "fail" if missing_ph else
        ("substituted" if t["placeholder_geometry_overrides"] else "pass"),
        "%d of %d text shapes are placeholders, %d geometry override(s), %d required placeholder mismatch(es)" %
        (t["placeholder_text_shapes"], t["text_shapes"], t["placeholder_geometry_overrides"], missing_ph))
    add("template_sample_design_retained", "fail" if t["missing_sample_design"] else "pass",
        "%d missing or changed template sample design object(s)" % t["missing_sample_design"])
    for row in inh["per_slide"]:
        if row["lineage_differences"]:
            res["exceptions"].append("[template] %s: inherited %s differs from its assigned template" %
                                     (row["id"], ", ".join(row["lineage_differences"])))
        if row["missing_required_placeholders"] or row["unmatched_layout_placeholders"]:
            res["exceptions"].append("[template] %s: required placeholder is missing or no longer inherits its layout" % row["id"])
        if row["missing_sample_design"]:
            res["exceptions"].append("[template] %s: missing or changed sample design object(s): %s" %
                                     (row["id"], ", ".join(row["missing_sample_design"])))
    add("no_hardcoded_fonts_or_colours", "pass" if t["explicit_font_runs"] == 0 and t["explicit_color_runs"] == 0 else "substituted", "%d run(s) with an explicit font%s, %d with an explicit colour, %d with an explicit size (sizes are the fit steps)" % (
        t["explicit_font_runs"], (" (%s)" % ", ".join(sorted(t["fonts_off_theme"]))) if t["fonts_off_theme"] else "", t["explicit_color_runs"], t["explicit_size_runs"]))
    cerr = [i for i in con["issues"] if i["level"] == "error"]
    cwarn = [i for i in con["issues"] if i["level"] == "warn"]
    add("batch_consistency", "fail" if cerr else ("substituted" if cwarn else "pass"), "; ".join("%s%s" % (i["code"], (" s%s" % i["slide"]) if i.get("slide") else "") for i in (cerr + cwarn)[:6]))
    add("content_preserved_from_source", "pass" if pres["missing_items"] == 0 else "fail", "%d missing item(s)%s" % (pres["missing_items"], (": " + "; ".join("%s %s" % (r["id"], m) for r in pres["slides"] for m in r["missing"][:1])[:200]) if pres["missing_items"] else ""))
    if par.get("ok"):
        number_pages = [str(row["n"]) for row in par["slides"] if row["missing_numbers"]]
        wrong_canvas = [row for row in par["slides"] if not row["canvas_matches"]]
        detail = "min share %.2f" % par["min_ratio"]
        if number_pages:
            detail += "; missing numeric values on slide(s) " + ", ".join(number_pages)
        if wrong_canvas:
            detail += "; PDF canvas differs on page(s) " + ", ".join(str(row["n"]) for row in wrong_canvas)
        add("export_matches_pptx_text", "pass" if par["matches"] else "fail", detail)
    else:
        add("export_matches_pptx_text", "fail" if par.get("matches") is False else "unverified", par["error"])
    if checks[-1]["status"] == "fail":
        res["exceptions"].append("[export] " + checks[-1]["detail"])
    for r in adapt_report["slides"]:
        for f in r["fallbacks"]:
            res["exceptions"].append("[adapt] slide %s: %s" % (r["id"], f))
        for o in r["overflow_risk"]:
            res["exceptions"].append("[adapt] slide %s: %s" % (r["id"], o))
    for i in con["issues"]:
        if i["level"] in ("error", "warn"):
            res["exceptions"].append("[consistency] %s%s: %s" % (i["code"], (" slide %s" % i["slide"]) if i.get("slide") else "", i["msg"]))
    for n in adapt_report["template_notes"]:
        res["exceptions"].append("[template] " + n)
    hard = any(c["status"] == "fail" for c in checks)
    if res["status"] == "success" and hard:
        res["status"] = "partial"
    if res["status"] == "partial" and not hard and render_rep and render_rep.get("ok") and render_rep.get("pages") and not [e for e in res["exceptions"] if e.startswith(("[error]", "[op rejected, UNRESOLVED]", "[op failed]", "[preservation]"))]:
        res["status"] = "success"
    res["editable_source"].update({"mode": "adapt", "template": tpl_file, "source_deck": src_file, "mapping": mp})
    res["content_map"]["mapping"] = [{"source": r["id"], "kind": r["kind"], "layout": r["layout"], "fallbacks": r["fallbacks"]} for r in adapt_report["slides"]]
    res["content_map"]["content_preservation"] = {"missing_items": pres["missing_items"], "slides_src": pres["slides_src"], "slides_new": pres["slides_new"], "removed_on_purpose": removed_items}
    for x in removed_items:
        res["exceptions"].append("[content removed on purpose] " + x)
    res["_meta"]["tool"] = "deck-template-adapter"
    res["_meta"]["mode"] = "adapt"
    res["_meta"]["records"].update({"mapping": os.path.join(out_dir, "mapping.md"), "deviations": os.path.join(out_dir, "deviations.md"), "inheritance_audit": os.path.join(out_dir, "inheritance_audit.json"),
                                     "consistency": os.path.join(out_dir, "consistency.md"), "content_preservation": os.path.join(out_dir, "content_preservation.md"), "export_parity": os.path.join(out_dir, "export_parity.md")})
    res, unfilled = fin.apply_contract(case, res)
    res["_meta"]["unfilled_fields"] = unfilled
    _j(os.path.join(out_dir, "result.json"), res)
    return res
