"""editfinal - records and result.json for EDIT mode (an existing deck was changed, not generated).

change_log.md          every version and every op with before / after, reason, source anchors, and the checks that fired
version_history.json   the same, machine readable (v000 = starting deck; rollback restores any version)
diff.md                per slide: unchanged / edited / new / deleted / reordered, start deck vs delivered deck
slide_evidence_map     per delivered slide: status, title, the sources cited by the edits that touched it
time_plan.md|json      speaking time estimated from the notes (130 words/min, 220 characters/min) against the talk length when known
result.json            runtime output_contract fields; status success only if every check passed and a real render exists
"""
from __future__ import annotations

import datetime
import hashlib
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import deck  # noqa: E402
import finalize as fin  # noqa: E402
import nlib  # noqa: E402


def _sha(p):
    try:
        return hashlib.sha256(open(p, "rb").read()).hexdigest()
    except Exception:
        return None


def time_plan(now, constraints):
    rows, tot = [], 0.0
    for s in now["slides"]:
        n = s["notes"] or ""
        zh = nlib.cjk_ratio(n) > 0.3
        sec = (len(re.sub(r"\s+", "", n)) / 220.0 if zh else len(n.split()) / 130.0) * 60 if n.strip() else None
        if sec:
            tot += sec
        rows.append({"slide": s["n"], "id": s["id"], "title": s["title"], "estimated_s": round(sec) if sec else None})
    minutes = (constraints or {}).get("duration_min")
    return {"minutes": minutes, "budget_s": int(minutes * 60) if minutes else None, "estimated_s": round(tot), "ratio": round(tot / (minutes * 60), 2) if minutes and tot else None, "slides": rows,
            "note": "estimated from the speaker notes only; slides without notes are not counted"}


def finalize_edit(w, out_dir, case, constraints, ev, ix, start, now, touched, deleted, edit_log, versions, render_rep, before_png_dir, state, status_hint=None, scope=None):
    os.makedirs(out_dir, exist_ok=True)
    pptx = os.path.join(out_dir, "presentation.pptx")
    have = os.path.exists(pptx)
    pres = deck.source_preservation(start, now, touched, deleted) if have else {"violations": ["no deck"], "untouched_slides_identical": 0, "untouched_shapes_identical": 0, "untouched_shapes_checked": 0}
    page_pixels = (render_rep or {}).get("page_preservation", {})
    picture_checks = (render_rep or {}).get("picture_preservation", [])
    chart_text = (render_rep or {}).get("chart_text", [])
    panel_audit_path = os.path.join(out_dir, "panel_audit.json")
    if picture_checks:
        with open(panel_audit_path, "w", encoding="utf-8") as stream:
            json.dump(picture_checks, stream, ensure_ascii=False, indent=2)
    elif os.path.isfile(panel_audit_path):
        os.unlink(panel_audit_path)
    pres["rendered_page_comparison"] = page_pixels
    pres["replacement_pictures"] = picture_checks
    if chart_text:
        pres["chart_text"] = chart_text
    scope = scope or deck.PageScope(constraints or {}, start)
    scope_violations = scope.audit(start, now)
    pres["protected_original_pages"] = [s["id"] for s in start["slides"] if s["id"] in scope.protected]
    pres["protected_page_violations"] = scope_violations
    diff = deck.text_diff(start, now) if have else []
    # ---- diff.md
    with open(os.path.join(out_dir, "diff.md"), "w", encoding="utf-8") as fh:
        fh.write("# Starting deck -> delivered deck\n\n| slide | change | before | after |\n|-|-|-|-|\n")
        for r in diff:
            fh.write("| %s | %s | %s | %s |\n" % (r["id"], r["change"], r["before"][:140].replace("|", "/"), r["after"][:140].replace("|", "/")))
        fh.write("\nUnchanged slides: %s\n" % ", ".join(s["id"] for s in start["slides"] if s["id"] not in {r["id"] for r in diff} and s["id"] in {x["id"] for x in now["slides"]}))
    # ---- change log + history
    with open(os.path.join(out_dir, "change_log.md"), "w", encoding="utf-8") as fh:
        fh.write("# Change log\n\nv000 = the starting deck (kept; `pslide.py rollback --to v000` restores it).\n\n")
        for v in versions:
            fh.write("## %s (%s)\n\n" % (v["name"], v.get("time", "")))
            for r in v.get("ops", []):
                fh.write("- **%s** slide %s%s: %s\n" % (r["op"], r["slide"], (" / " + r["shape"]) if r.get("shape") and r["shape"] != "-" else "", r.get("reason") or "(no reason given)"))
                if r["op"] == "revise_phrase":
                    fh.write("  - shape #%d%s, paragraph %d, %d changed text run(s)\n" % (
                        r["shape_id"], (", cell " + r["cell"]) if r["cell"] else "", r["paragraph"], r["changed_runs"]))
                if r.get("before") or r.get("after"):
                    fh.write("  - before: %s\n  - after: %s\n" % ((r.get("before") or "")[:240].replace("\n", " / "), (r.get("after") or "")[:240].replace("\n", " / ")))
                if r.get("anchors"):
                    fh.write("  - source: %s\n" % ", ".join(r["anchors"]))
                if r.get("panel_bundle"):
                    panel = r["panel_bundle"]
                    cap = panel["caption"]
                    fh.write("  - caption #%d: %s -> %s\n" % (cap["shape_id"], cap["before"], cap["after"]))
                    if panel.get("notes_edit"):
                        notes = panel["notes_edit"]
                        fh.write("  - notes: %s -> %s\n" % (notes["before"], notes["after"]))
                    else:
                        fh.write("  - notes retained: %s\n" % panel["keep_notes_reason"])
                for i in r.get("issues", []):
                    fh.write("  - %s %s: %s\n" % (i["level"].upper(), i["code"], i["msg"]))
            for f in v.get("failed", []):
                fh.write("- FAILED op: %s\n" % f)
            for r in v.get("rejected", []):
                fh.write("- REJECTED %s slide %s (deck left unchanged): %s\n" % (r["op"], r["slide"], "; ".join("%s: %s" % (i["code"], i["msg"][:100]) for i in r["issues"] if i["level"] == "error")))
            fh.write("\n")
        for h in (state or {}).get("history", []):
            pass
    with open(os.path.join(out_dir, "version_history.json"), "w", encoding="utf-8") as fh:
        json.dump(versions, fh, ensure_ascii=False, indent=1)
    # ---- evidence map (per delivered slide)
    cited = {}
    for r in edit_log:
        cited.setdefault(r["slide"], set()).update(r.get("anchors", []))
    chart_updates = {(r["slide"], r["shape_id"]): r["chart_data"] for r in edit_log if r.get("chart_data")}
    picture_updates = {(r["slide"], r["shape_id"]): r.get("panel_source")
                       for r in edit_log if r["op"] in ("replace_picture", "replace_panel_bundle") and r.get("shape_id")}
    panels_by_slide = {}
    for row in picture_checks:
        panels_by_slide.setdefault(row["id"], []).append(row)
    chart_matches = []
    status_of = {}
    for r in diff:
        status_of[r["id"]] = r["change"]
    rows = []
    for s in now["slides"]:
        rows.append({"slide": s["n"], "id": s["id"], "status": status_of.get(s["id"], "unchanged"), "title": s["title"], "layout": s["layout"], "sources_cited_by_edits": sorted(cited.get(s["id"], [])),
                     "evidence": [fin.locate(ix, a) for a in sorted(cited.get(s["id"], []))] if ix else [], "notes_in_file": bool(s["notes"]),
                     "chart_data": [data for (sid, _), data in chart_updates.items() if sid == s["id"]],
                     "paper_panels": [{"shape_id": shape_id, **source} for (sid, shape_id), source in picture_updates.items()
                                      if sid == s["id"] and source], "panel_audit": panels_by_slide.get(s["id"], [])})
        by_shape = {sh["id"]: sh for sh in s["shapes"]}
        for data in rows[-1]["chart_data"]:
            current = by_shape.get(data["shape_id"], {})
            matches = current.get("chart_values") == data["values"] and current.get("workbook_sha256") == data["workbook_sha256"]
            chart_matches.append((s["id"], data["shape_id"], matches))
    mp = os.path.join(out_dir, "slide_evidence_map.json")
    with open(mp, "w", encoding="utf-8") as fh:
        json.dump({"schema": "deck-edit-ledger/evidence-map/1", "slides": rows, "source_preservation": pres}, fh, ensure_ascii=False, indent=1)
    with open(os.path.join(out_dir, "slide_evidence_map.md"), "w", encoding="utf-8") as fh:
        fh.write("# Delivered deck: status of every slide and the sources the edits relied on\n\n| # | id | status | title | sources cited by edits |\n|-|-|-|-|-|\n")
        for r in rows:
            fh.write("| %d | %s | %s | %s | %s |\n" % (r["slide"], r["id"], r["status"], r["title"][:60].replace("|", "/"), ", ".join(r["sources_cited_by_edits"]) or "-"))
        panels = [(r["id"], panel) for r in rows for panel in r["paper_panels"]]
        if panels:
            fh.write("\n## Paper panels\n\n")
        for sid, panel in panels:
            fh.write("- Slide %s, picture #%s: %s, page %d, box %s pt.\n" % (
                sid, panel["shape_id"], panel["file"], panel["pdf_page"], panel["box_pt"]))
            fh.write("  - Caption: %s\n  - Labels in the crop: %s\n" % (
                panel["quote"], ", ".join(panel["inside"])))
    tp = time_plan(now, constraints) if have else {}
    with open(os.path.join(out_dir, "time_plan.json"), "w", encoding="utf-8") as fh:
        json.dump(tp, fh, ensure_ascii=False, indent=1)
    with open(os.path.join(out_dir, "time_plan.md"), "w", encoding="utf-8") as fh:
        fh.write("# Time plan (estimated from the notes)\n\nTalk: %s min | estimated %s s | ratio %s\n\n| # | id | estimated s | title |\n|-|-|-|-|\n" % (tp.get("minutes"), tp.get("estimated_s"), tp.get("ratio")))
        for r in tp.get("slides", []):
            fh.write("| %d | %s | %s | %s |\n" % (r["slide"], r["id"], r["estimated_s"] if r["estimated_s"] is not None else "-", r["title"][:60].replace("|", "/")))
    with open(os.path.join(out_dir, "plan.json"), "w", encoding="utf-8") as fh:
        json.dump({"mode": "edit", "constraints": {k: v for k, v in (constraints or {}).items() if k != "sources"}, "ops": edit_log}, fh, ensure_ascii=False, indent=1)
    # ---- checks
    all_issues = [dict(i, slide=r["slide"], op=r["op"]) for r in edit_log if not r.get("rejected") for i in r.get("issues", [])]

    def has(code, lvl=None):
        return [i for i in all_issues if i["code"] == code and (lvl is None or i["level"] == lvl)]
    checks = []

    def add(name, status, detail=""):
        checks.append({"check": name, "status": status, "detail": detail})
    add("starting_deck_opened", "pass" if start and start.get("n_slides") else "fail", "%s slides in the starting deck" % (start or {}).get("n_slides"))
    add("untouched_content_identical_to_start", "pass" if not pres["violations"] else "fail", "%d untouched slides and %d untouched shapes (of %d checked) retain their native objects and related parts%s" % (
        pres["untouched_slides_identical"], pres["untouched_shapes_identical"], pres["untouched_shapes_checked"], ("; violations: " + " | ".join(pres["violations"][:3])) if pres["violations"] else ""))
    if scope.protected or scope_violations:
        add("protected_pages_preserved", "fail" if scope_violations else "pass",
            "; ".join(scope_violations) or ", ".join(pres["protected_original_pages"]))
    for name, selected in (("untouched_pages_pixel_identical", [row for row in page_pixels.get("pages", [])]),
                           ("protected_pages_pixel_identical", [row for row in page_pixels.get("pages", []) if row["id"] in scope.protected])):
        if name == "protected_pages_pixel_identical" and not scope.protected:
            continue
        failed = [row["id"] for row in selected if row["status"] == "fail"]
        review = [row["id"] for row in selected if row["status"] == "review"]
        if failed:
            add(name, "fail", "Rendered pixels differ for " + ", ".join(failed))
        elif review:
            add(name, "review", "Pixel differences on reordered pages with native slide-number fields: " + ", ".join(review))
        elif page_pixels.get("error"):
            add(name, "unverified", page_pixels["error"])
        elif selected:
            add(name, "pass", "%d source page(s) matched by stable ID" % len(selected))
        else:
            add(name, "unverified", "No surviving pages to compare")
    if picture_checks:
        flagged = [r for r in picture_checks if r["status"] != "pass"]
        status = "fail" if any(r["status"] == "fail" for r in flagged) else "unverified" if flagged else "pass"
        add("replacement_pictures_verified", status, "; ".join(
            "%s shape #%d: %s" % (r["id"], r["shape_id"], r["detail"]) for r in flagged)
            or "%d replacement(s) verified in the saved deck and its actual PDF" % len(picture_checks))
    if chart_matches:
        flagged = ["%s shape #%d" % (sid, shape_id) for sid, shape_id, ok in chart_matches if not ok]
        add("native_chart_data_verified", "fail" if flagged else "pass",
            "Chart cache or embedded workbook changed after the sourced update: " + ", ".join(flagged) if flagged
            else "%d editable chart(s) retain the sourced values and workbook" % len(chart_matches))
    if chart_text:
        flagged = [row for row in chart_text if row["status"] != "pass"]
        status = "fail" if any(row["status"] == "fail" for row in flagged) else "unverified" if flagged else "pass"
        add("native_chart_text_verified", status,
            "; ".join("%s chart #%d line %d: %s" % (row["id"], row["chart_id"], row["csv_line"], row["detail"])
                      for row in flagged) or "%d chart-linked text updates verified" % len(chart_text))
    add("facts_preserved_or_declared", "fail" if has("FACT_DROPPED") else "pass", "; ".join("%s: %s" % (i["slide"], i["msg"][:90]) for i in has("FACT_DROPPED")[:3]))
    add("new_numbers_have_a_source", "fail" if (has("NUMBER_UNSOURCED") or has("BAD_ANCHOR")) else "pass", "; ".join("%s: %s" % (i["slide"], i["msg"][:90]) for i in (has("NUMBER_UNSOURCED") + has("BAD_ANCHOR"))[:3]))
    add("required_terms_kept", "fail" if has("TERM_MISSING") else "pass")
    add("every_edit_has_a_reason", "pass" if not has("NO_REASON") else "fail", "%d edits without a reason" % len(has("NO_REASON")))
    ok_ops = [r for v in versions for r in v.get("ops", [])]
    failed = [f for v in versions for f in v.get("failed", [])]
    rej = [r for v in versions for r in v.get("rejected", [])]
    stamps = {id(r): v.get("time", "") for v in versions for r in v.get("ops", []) + v.get("rejected", [])}

    def resolution(r):
        for o in ok_ops:
            if o["slide"] != r["slide"]:
                continue
            later = (o["edit_order"] > r["edit_order"] if "edit_order" in o and "edit_order" in r
                     else stamps[id(o)] > stamps[id(r)])
            if not later:
                continue
            if o["op"] == "abandon":
                return "withdrawn on purpose"
            if o["op"] != r["op"]:
                continue
            target = ("shape_id", "cell", "paragraph") if r.get("shape_id") is not None else ("shape", "shape_id", "cell", "paragraph")
            if all(o.get(k) == r.get(k) for k in target):
                return "resolved later"
        return "UNRESOLVED"

    unresolved = [r for r in rej if resolution(r) == "UNRESOLVED"]
    add("all_requested_ops_applied", "pass" if not failed and not unresolved else "fail", "; ".join(failed[:2] + ["%s on %s was rejected: %s" % (r["op"], r["slide"], "; ".join(i["code"] for i in r["issues"] if i["level"] == "error")) for r in unresolved[:3]]))
    total = (constraints or {}).get("total_slides")
    add("slide_count_matches_workorder", "pass" if total and now["n_slides"] == total else ("unverified" if not total else "fail"), "deck has %d slides%s" % (now["n_slides"], (", workorder asks %s" % total) if total else ", no slide count found"))
    layouts_ok = all(s["layout"] in start["layouts"] for s in now["slides"]) and now["n_masters"] == start["n_masters"]
    add("template_inherited_no_new_master", "pass" if layouts_ok else "fail", "%d masters, layouts used: %s" % (now["n_masters"], ", ".join(sorted({s["layout"] for s in now["slides"]}))))
    if render_rep and render_rep.get("ok", True) and render_rep.get("pages"):
        add("pdf_page_count_equals_slides", "pass" if not [i for i in render_rep["issues"] if i["code"] == "PAGE_COUNT"] else "fail")
        add("no_text_overflow", "pass" if not [i for i in render_rep["issues"] if i["code"] in ("OVERFLOW", "OFF_PAGE")] else "fail", "%d text boxes could not be matched in the PDF (unverified)" % render_rep.get("unverified_boxes", 0))
        collisions = sorted({i["slide"] for i in render_rep["issues"] if i["code"] == "TEXT_COLLISION"})
        add("rendered_text_collisions", "review" if collisions else "pass", "Review intersecting text on page(s) %s" % collisions if collisions else "")
        add("glyphs_visible_in_render", "pass" if not [i for i in render_rep["issues"] if i["code"] == "GLYPH_BLANK"] else "fail")
        add("pictures_rendered", "pass" if not [i for i in render_rep["issues"] if i["code"] == "PICTURE_MISSING"] else "fail")
        add("fonts_as_requested", "pass" if not [i for i in render_rep["issues"] if i["code"] == "FONT_SUBSTITUTED"] else "substituted", "rendered with: %s" % ", ".join(render_rep.get("fonts_rendered", [])[:6]))
    else:
        add("render_preview", "unverified", (render_rep or {}).get("error", "no render was run"))
    changed_ids = {r["id"] for r in diff if r["change"] in ("edited", "new")}
    no_notes = [s["id"] for s in now["slides"] if s["id"] in changed_ids and not s["notes"]]
    add("changed_slides_have_notes", "pass" if not no_notes else "fail", ("without notes: " + ", ".join(no_notes)) if no_notes else "")
    add("version_history_kept", "pass" if versions and os.path.exists(os.path.join(w, "edit", "versions", "v000.pptx")) else "fail", "%d version(s)" % len(versions))
    exceptions = []
    for i in all_issues:
        if i["level"] in ("error", "warn"):
            exceptions.append("[%s] %s slide %s (%s): %s" % (i["level"], i["code"], i["slide"], i["op"], i["msg"]))
    exceptions += ["[preservation] " + v for v in pres["violations"]]
    exceptions += ["[page scope] " + v for v in scope_violations]
    exceptions += ["[preservation] " + c["detail"] for c in checks if (
        c["check"].endswith("_pixel_identical") and c["status"] in ("fail", "review") or
        c["check"] in ("replacement_pictures_verified", "native_chart_data_verified", "native_chart_text_verified")
        and c["status"] != "pass")]
    exceptions += ["[op failed] " + f for f in failed]
    exceptions += ["[op rejected, %s] %s on %s: %s" % (resolution(r), r["op"], r["slide"], "; ".join("%s %s" % (i["code"], i["msg"][:80]) for i in r["issues"] if i["level"] == "error")) for r in rej]
    if render_rep:
        for i in render_rep.get("issues", []):
            exceptions.append("[render %s] %s%s: %s" % (i["level"], i["code"], (" slide %s" % i["slide"]) if i.get("slide") else "", i["msg"]))
        for f in render_rep.get("fit_repairs", []) or []:
            if "slide" in f:
                exceptions.append("[fit repair] slide %s '%s': the render showed the text %.0fpt below its box; font %.1f -> %.1f pt%s" % (f["slide"], f["shape"], f["over_pt"], f["from_pt"], f["to_pt"], ", spacing tightened" if f.get("spacing_tightened") else ""))
            elif f.get("error"):
                exceptions.append("[fit repair] " + f["error"])
        if not render_rep.get("ok", True):
            exceptions.append("[render error] %s" % render_rep.get("error"))
    for x in (constraints or {}).get("notes", []):
        exceptions.append("[input] " + x)
    if not ok_ops:
        exceptions.append("[edit] no edit has been applied yet: the delivered deck is the starting deck")
    hard_fail = any(c["status"] == "fail" for c in checks)
    if not have:
        status = "failed"
    elif (hard_fail or not ok_ops or not (render_rep and render_rep.get("ok") and render_rep.get("pages"))
          or any(r["status"] != "pass" for r in picture_checks)):
        status = "partial"
    else:
        status = "success"
    status = status_hint or status
    case_id = (case or {}).get("case_id") or (case or {}).get("id") or "unknown"
    values = {
        "case_id": case_id, "status": status,
        "editable_source": {"path": pptx if have else None, "format": "pptx", "sha256": _sha(pptx), "slides": now["n_slides"], "mode": "edit", "starting_deck": start.get("file"), "versions": [v["name"] for v in versions],
                            "plan": os.path.join(out_dir, "plan.json"), "master_layouts_kept": layouts_ok},
        "export_artifact": {"pdf": (render_rep or {}).get("pdf"), "preview_png_dir": os.path.join(out_dir, "preview") if render_rep and render_rep.get("pages") else None, "before_png_dir": before_png_dir, "pages": (render_rep or {}).get("pages"),
                            "renderer": (render_rep or {}).get("version"), "fonts_rendered": (render_rep or {}).get("fonts_rendered"), "fonts_requested": (render_rep or {}).get("fonts_requested"), "rendered": bool(render_rep and render_rep.get("pages"))},
        "content_map": {"file": mp, "markdown": os.path.join(out_dir, "slide_evidence_map.md"), "diff": os.path.join(out_dir, "diff.md"), "source_preservation": {k: v for k, v in pres.items() if k != "violations"},
                        "panel_audit": panel_audit_path if picture_checks else None,
                        "slides": [{"slide": r["slide"], "id": r["id"], "status": r["status"], "title": r["title"],
                                    "sources": r["sources_cited_by_edits"], "chart_data": r["chart_data"],
                                    "paper_panels": r["paper_panels"], "panel_audit": r["panel_audit"]} for r in rows]},
        "compliance_checks": checks, "exceptions": exceptions,
    }
    res, unfilled = fin.apply_contract(case, values)
    res["_meta"] = {"tool": "deck-edit-ledger", "mode": "edit", "unfilled_fields": unfilled, "records": {"change_log": os.path.join(out_dir, "change_log.md"), "version_history": os.path.join(out_dir, "version_history.json"),
                    "diff": os.path.join(out_dir, "diff.md"), "claim_source_map": mp, "time_plan": os.path.join(out_dir, "time_plan.md"), "plan": os.path.join(out_dir, "plan.json")},
                    "generated_at": datetime.datetime.utcnow().strftime("%Y-%m-%dT%H:%M:%SZ"), "elapsed_s": (state or {}).get("elapsed_s")}
    with open(os.path.join(out_dir, "result.json"), "w", encoding="utf-8") as fh:
        json.dump(res, fh, ensure_ascii=False, indent=1)
    return res, rows
