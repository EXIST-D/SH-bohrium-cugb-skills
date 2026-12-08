"""audit - checks that a deck REALLY uses its template and is consistent from the first slide to the last.

inheritance_audit    every slide's layout belongs to the template; placeholders are inherited (no geometry override); text runs carry no hard-coded font / size / colour
consistency_audit    same layout -> same title position and size ladder; footer and slide number present where the layout has them; nothing outside the slide; overlapping media
content_preservation every title, paragraph, table cell, picture, chart and note of the source deck is present in the adapted deck
export_parity        the words of each slide in the .pptx are the words of the rendered PDF page
Nothing here calls a model.
"""
from __future__ import annotations

from collections import Counter
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import deck  # noqa: E402
import nlib  # noqa: E402
import template as tpl  # noqa: E402

A = "http://schemas.openxmlformats.org/drawingml/2006/main"
P = "http://schemas.openxmlformats.org/presentationml/2006/main"
NUMBER_TOKEN = r"[-+]?\d+(?:[.,]\d+)?(?:e[-+]?\d+)?%?"
EMU_PER_POINT = 12_700
PAGE_SIZE_TOLERANCE_PT = 0.5


def _eff_size(shape, layout_default):
    for p in shape.text_frame.paragraphs:
        for r in p.runs:
            if r.font.size:
                return r.font.size.pt
    return layout_default


def _norm_tokens(text):
    t = nlib.norm(text).lower()
    t = re.sub(r"(?<=\d)\s+%", "%", t)
    return re.findall(NUMBER_TOKEN + r"|[^\W\d_]+|%", t)


def inheritance_audit(prs, tm, mapping=None, ids=None):
    layouts = {(L["master"], L["index"]): L for L in tm["layouts"]}
    template_lineages = [L["lineage"] for L in tm["layouts"]]
    assignments = {row["id"]: row for row in mapping or []}
    cache = {}
    slides, tot = [], {"explicit_font_runs": 0, "explicit_size_runs": 0, "explicit_color_runs": 0, "placeholder_geometry_overrides": 0, "text_shapes": 0, "placeholder_text_shapes": 0}
    fonts_seen = {}
    for i, sl in enumerate(prs.slides, 1):
        layout = sl.slide_layout
        lineage = tpl.layout_lineage(layout, cache)
        sid = ids[i - 1] if ids is not None else "s%d" % i
        row = assignments.get(sid, {})
        ref = row.get("layout_ref") or {}
        expected = layouts.get((ref.get("master"), ref.get("index")))
        matches_template = lineage in template_lineages
        if ref:
            candidates = [expected] if expected else []
        elif row:
            candidates = [item for item in tm["layouts"] if item["name"] == row.get("layout")]
        else:
            candidates = tm["layouts"]
        matches_assignment = any(item["lineage"] == lineage for item in candidates)
        differences = []
        if not matches_assignment:
            differences = [part for part, value in lineage.items()
                           if all(item["lineage"][part] != value for item in candidates)]
            differences = differences or ["layout/master/theme combination"]
        available = Counter((ph.placeholder_format.idx, ph.placeholder_format.type.name)
                            for ph in sl.placeholders)
        missing = []
        for required in row.get("required_placeholders", []):
            key = required["idx"], required["type"]
            if available[key]:
                available[key] -= 1
            else:
                missing.append(required)
        mismatched = []
        if expected:
            available_types = {(ph.placeholder_format.idx, ph.placeholder_format.type.name)
                               for ph in layout.placeholders}
            mismatched = [ph for ph in row.get("required_placeholders", [])
                          if (ph["idx"], ph["type"]) not in available_types]
        missing_design = tpl.sample_design_losses(sl, row.get("template_sample_design", {}).get("expected"))
        rec = {"n": i, "id": sid, "layout": layout.name, "lineage": lineage,
               "layout_in_template": matches_template, "matches_expected_layout": matches_assignment,
               "lineage_differences": differences, "missing_required_placeholders": missing,
               "unmatched_layout_placeholders": mismatched, "missing_sample_design": missing_design,
               "geometry_overrides": [], "explicit_fonts": [], "explicit_sizes": 0, "explicit_colors": 0,
               "placeholders": 0, "text_shapes": 0}
        for sh in sl.shapes:
            if not sh.has_text_frame:
                continue
            if deck.shape_kind(sh) == "footer":
                rec["placeholders"] += 1
                continue
            has_text = bool(sh.text_frame.text.strip())
            if sh.is_placeholder:
                rec["placeholders"] += 1
                sp = sh._element.find("{%s}spPr" % P)
                if sp is not None and sp.find("{%s}xfrm" % A) is not None:
                    rec["geometry_overrides"].append(sh.name)
                    tot["placeholder_geometry_overrides"] += 1
            if has_text:
                rec["text_shapes"] += 1
                tot["text_shapes"] += 1
                if sh.is_placeholder:
                    tot["placeholder_text_shapes"] += 1
            for r in sh._element.iter("{%s}rPr" % A):
                if r.get("sz"):
                    rec["explicit_sizes"] += 1
                    tot["explicit_size_runs"] += 1
                for tag in ("latin", "ea", "cs"):
                    f = r.find("{%s}%s" % (A, tag))
                    if f is not None and f.get("typeface") and not f.get("typeface").startswith("+"):
                        rec["explicit_fonts"].append(f.get("typeface"))
                        fonts_seen[f.get("typeface")] = fonts_seen.get(f.get("typeface"), 0) + 1
                        tot["explicit_font_runs"] += 1
                if r.find("{%s}solidFill/{%s}srgbClr" % (A, A)) is not None:
                    rec["explicit_colors"] += 1
                    tot["explicit_color_runs"] += 1
        slides.append(rec)
    theme = (tm["theme"].get("fonts") or {})
    allowed = {v for d in theme.values() for v in (d or {}).values() if v}
    off_theme = {f: n for f, n in fonts_seen.items() if f not in allowed}
    tot["slides_with_layout_from_template"] = sum(1 for s in slides if s["layout_in_template"])
    tot["slides_with_expected_layout"] = sum(1 for s in slides if s["matches_expected_layout"])
    tot["missing_required_placeholders"] = sum(len(s["missing_required_placeholders"]) for s in slides)
    tot["unmatched_layout_placeholders"] = sum(len(s["unmatched_layout_placeholders"]) for s in slides)
    tot["missing_sample_design"] = sum(len(s["missing_sample_design"]) for s in slides)
    tot["slides"] = len(slides)
    tot["inheritance_ratio"] = round(tot["placeholder_text_shapes"] / max(tot["text_shapes"], 1), 2)
    tot["fonts_off_theme"] = off_theme
    return {"per_slide": slides, "totals": tot, "theme_fonts": theme}


def consistency_audit(prs, tm):
    issues = []
    groups = {}
    layout_cache = {}
    def lineage_key(lineage):
        return lineage["master"], lineage["layout"], tuple(sorted(lineage["theme"].items()))

    template_entries = {lineage_key(L["lineage"]): L for L in tm["layouts"]}
    for i, sl in enumerate(prs.slides, 1):
        lay = sl.slide_layout
        lineage = tpl.layout_lineage(lay, layout_cache)
        identity = lineage_key(lineage)
        entry = template_entries.get(identity) or {}
        slots = {ph["type"]: ph for ph in entry.get("placeholders", [])}
        g = groups.setdefault((lay.name, identity), [])
        rec = {"n": i, "title_geom": None, "title_pt": None, "body_pt": None}
        for sh in sl.shapes:
            k = deck.shape_kind(sh)
            if k == "title" and sh.has_text_frame:
                rec["title_geom"] = [int(sh.left), int(sh.top), int(sh.width), int(sh.height)]
                dflt = (slots.get("TITLE") or slots.get("CENTER_TITLE") or {}).get("font_pt")
                rec["title_pt"] = _eff_size(sh, dflt)
            elif k == "body" and sh.has_text_frame and sh.text_frame.text.strip():
                dflt = (slots.get("OBJECT") or slots.get("BODY") or {}).get("font_pt")
                rec["body_pt"] = _eff_size(sh, dflt) if rec["body_pt"] is None else rec["body_pt"]
        g.append(rec)
        # footer / slide number present where the layout has them
        want = slots.keys()
        have = {deck._ph_name(sh) for sh in sl.placeholders}
        is_title_layout = entry.get("kind") == "title"
        if not is_title_layout:
            if "SLIDE_NUMBER" in want and not any("SLIDE_NUMBER" in h for h in have):
                issues.append({"level": "warn", "code": "SLIDE_NUMBER_MISSING", "slide": i, "msg": "the layout has a slide-number placeholder, the slide does not"})
            if "FOOTER" in want and not any("FOOTER" in h for h in have):
                issues.append({"level": "warn", "code": "FOOTER_MISSING", "slide": i, "msg": "the layout has a footer placeholder, the slide does not"})
        # out of bounds / overlaps
        W, H = int(prs.slide_width), int(prs.slide_height)
        boxes = []
        for sh in sl.shapes:
            if sh.left is None or deck.shape_kind(sh) == "footer":
                continue
            l, t, w, h = int(sh.left), int(sh.top), int(sh.width), int(sh.height)
            if l < -20000 or t < -20000 or l + w > W + 20000 or t + h > H + 20000:
                issues.append({"level": "error", "code": "OUT_OF_BOUNDS", "slide": i, "msg": "'%s' extends beyond the slide" % sh.name})
            if deck.shape_kind(sh) in ("picture", "chart", "table", "group"):
                boxes.append((sh.name, l, t, w, h))
        for a in range(len(boxes)):
            for b in range(a + 1, len(boxes)):
                n1, l1, t1, w1, h1 = boxes[a]
                n2, l2, t2, w2, h2 = boxes[b]
                ix = max(0, min(l1 + w1, l2 + w2) - max(l1, l2))
                iy = max(0, min(t1 + h1, t2 + h2) - max(t1, t2))
                if ix * iy > 0.1 * min(w1 * h1, w2 * h2):
                    issues.append({"level": "warn", "code": "MEDIA_OVERLAP", "slide": i, "msg": "'%s' and '%s' overlap" % (n1, n2)})
    summary = []
    for (name, _), recs in groups.items():
        if len(recs) < 2:
            continue
        geoms = {tuple(r["title_geom"]) for r in recs if r["title_geom"]}
        if len(geoms) > 1:
            issues.append({"level": "warn", "code": "TITLE_POSITION_VARIES", "slide": None, "msg": "layout '%s': title position differs between slides %s" % (name, ", ".join(str(r["n"]) for r in recs))})
        sizes = sorted({round(r["title_pt"]) for r in recs if r["title_pt"]})
        if len(sizes) > 3:
            issues.append({"level": "warn", "code": "TITLE_SIZE_LADDER", "slide": None, "msg": "layout '%s': %d different title sizes (%s pt): the fit steps went further than a ladder" % (name, len(sizes), ", ".join(str(x) for x in sizes))})
        bs = sorted({round(r["body_pt"]) for r in recs if r["body_pt"]})
        if len(bs) > 4:
            issues.append({"level": "warn", "code": "BODY_SIZE_LADDER", "slide": None, "msg": "layout '%s': body text uses %d different sizes (%s pt)" % (name, len(bs), ", ".join(str(x) for x in bs))})
        summary.append({"layout": name, "slides": [r["n"] for r in recs], "title_sizes_pt": sizes, "body_sizes_pt": bs, "title_positions": len(geoms)})
    small = []
    for i, sl in enumerate(prs.slides, 1):
        for sh in sl.shapes:
            if sh.has_text_frame and deck.shape_kind(sh) in ("body", "text") and sh.text_frame.text.strip() and not sh.name.startswith(("Source", "Caption")):
                for p in sh.text_frame.paragraphs:
                    for r in p.runs:
                        if r.font.size and r.font.size.pt < 12:
                            small.append((i, sh.name, r.font.size.pt))
                            break
    if small:
        issues.append({"level": "info", "code": "SMALL_TEXT", "slide": None, "msg": "text below 12 pt on slides %s" % ", ".join(sorted({str(s[0]) for s in small}))})
    # theme contrast
    th = tm["theme"].get("colors", {})
    def lum(hexc):
        try:
            rgb = [int(hexc[i:i + 2], 16) / 255.0 for i in (0, 2, 4)]
        except Exception:
            return None
        f = lambda c: c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4
        r, g, b = [f(c) for c in rgb]
        return 0.2126 * r + 0.7152 * g + 0.0722 * b
    l1, l2 = lum(th.get("dk1", "")) if th.get("dk1", "").isalnum() and len(th.get("dk1", "")) == 6 else None, lum(th.get("lt1", "")) if th.get("lt1", "").isalnum() and len(th.get("lt1", "")) == 6 else None
    ratio = None
    if l1 is not None and l2 is not None:
        hi, lo = max(l1, l2), min(l1, l2)
        ratio = round((hi + 0.05) / (lo + 0.05), 1)
        if ratio < 4.5:
            issues.append({"level": "warn", "code": "LOW_CONTRAST_THEME", "slide": None, "msg": "theme text/background contrast ratio %.1f is below 4.5" % ratio})
    return {"groups": summary, "issues": issues, "theme_contrast_ratio": ratio}


def deck_content(snap):
    """the comparable content of a deck snapshot / source model: titles, paragraphs, table cells, notes, counts of pictures and charts"""
    out = []
    for s in snap:
        out.append(s)
    return out


def chart_fingerprint(shape):
    """Identify the chart instructions, workbook and other chart dependencies."""
    from lxml.etree import XMLSyntaxError

    cache = {}
    try:
        part = shape.chart.part
        rid = part._element.xlsx_part_rId
        if rid and rid not in part.rels:
            return None
        parts = tuple(sorted((rel.reltype, rel.is_external,
                              rel.target_ref if rel.is_external else tpl._part_fingerprint(rel.target_part, cache))
                             for rel in part.rels.values()))
        return tpl._part_fingerprint(part, cache), parts
    except (AttributeError, KeyError, ValueError, XMLSyntaxError):
        return None


def _semantic_spans(runs, slide_ids):
    """Keep character offsets for explicit formatting and native text links."""
    text, spans, offset = [], [], 0
    for run in runs:
        value = "\v" if run.get("break") else run["text"]
        style = {name: run[name] for name in ("b", "i", "u", "baseline", "strike", "href", "action")
                 if run.get(name) is not None}
        if run.get("target") is not None:
            style["slide_target"] = slide_ids.get(run["target"], "(missing destination)")
        text.append(value)
        if value:
            spans.append((offset, offset + len(value), style))
        offset += len(value)
    return "".join(text), spans


def _format_preserved(source, candidate):
    text, spans = source
    if not text or not ("\v" in text or any(style for _, _, style in spans)):
        return True
    for current, styles in candidate:
        pos = current.find(text)
        while pos != -1:
            if all(actual.get(key) == value
                   for start, end, required in spans
                   for first, last, actual in styles if first < pos + end and last > pos + start
                   for key, value in required.items()):
                return True
            pos = current.find(text, pos + 1)
    return False


def content_preservation(src, prs_new, waived=None, ids=None, deleted=None):
    """src = adapt.read_source() result, prs_new = Presentation of the adapted deck -> per slide missing items"""
    rows, miss_total = [], 0
    from adapt import _runs, endpoint_keys, group_fingerprint, merged_cells, picture_content

    slides = dict(zip(ids if ids is not None else ("s%d" % i for i in range(1, len(prs_new.slides) + 1)),
                      prs_new.slides))
    source_ids = {s["src"].part: s["id"] for s in src["slides"]}
    output_ids = {s.part: sid for sid, s in slides.items()}
    for s in src["slides"]:
        if s["id"] not in slides:
            if s["id"] in (deleted or set()):
                continue
            rows.append({"id": s["id"], "missing": ["slide missing"], "pictures": (len(s["pictures"]), 0)})
            miss_total += 1
            continue
        nsl = slides[s["id"]]
        visible = [paragraph for shape in nsl.shapes
                   if shape.has_text_frame and deck.shape_kind(shape) != "footer"
                   for paragraph in shape.text_frame.paragraphs if paragraph.text.strip()]
        semantics = [_semantic_spans(_runs(p), output_ids) for p in visible]
        new_notes = nsl.notes_slide.notes_text_frame.text if nsl.has_notes_slide else ""
        missing = ["unsupported source object: " + shape["name"] for shape in s["free"] if not shape["text"]]
        want = [("title", p) for p in s.get("title_paras", [])]
        want += [("subtitle", p) for p in s.get("subtitle_paras", [])]
        want += [("paragraph", p) for p in s["paras"]]
        want += [("text box", p) for shape in s["free"] for p in shape.get("paras", [])]
        available = [tuple(_norm_tokens(p.text)) for p in visible]
        allowed_text = (waived or {}).get(s["id"], {}).get("visible", set())
        for kind, paragraph in want:
            # Keep body, notes and table cells separate. Preserve each phrase's order.
            text = paragraph["text"]
            tokens = tuple(_norm_tokens(text))
            if not tokens or tokens in allowed_text:
                continue
            match = next(((i, j) for i, line in enumerate(available)
                          for j in range(len(line) - len(tokens) + 1)
                          if line[j:j + len(tokens)] == tokens), None)
            if match is None:
                missing.append("%s: %s" % (kind, text[:60].replace("\n", " ")))
            else:
                i, j = match
                line = available[i]
                available[i:i+1] = [line[:j], line[j+len(tokens):]]
                if not _format_preserved(_semantic_spans(paragraph["runs"], source_ids), semantics):
                    missing.append("%s format or link: %s" % (kind, text[:60].replace("\v", " ")))
        old_note = tuple(_norm_tokens(s["notes"]))
        allowed_notes = (waived or {}).get(s["id"], {}).get("notes", set())
        if old_note and old_note != tuple(_norm_tokens(new_notes)) and old_note not in allowed_notes:
            missing.append("note: " + s["notes"][:60].replace("\n", " "))
        pictures = []
        for shape in nsl.shapes:
            if deck.shape_kind(shape) == "picture" and shape._element.xpath("./p:nvPicPr"):
                try:
                    pictures.append(picture_content(shape))
                except (AttributeError, KeyError, ValueError, IndexError):
                    missing.append("unresolved picture: " + shape.name)
        npic = len(pictures)
        nch = sum(1 for sh in nsl.shapes if deck.shape_kind(sh) == "chart")
        ntb = sum(1 for sh in nsl.shapes if deck.shape_kind(sh) == "table")
        src_endpoints, dst_endpoints = endpoint_keys(s["src"]), endpoint_keys(nsl)
        groups = Counter()
        for shape in nsl.shapes:
            if deck.shape_kind(shape) == "group":
                try:
                    groups[group_fingerprint(shape, dst_endpoints)] += 1
                except (ValueError, KeyError):
                    missing.append("unresolved references in output diagram: " + shape.name)
        for item in s.get("groups", []):
            try:
                signature = group_fingerprint(item["shape"], src_endpoints)
            except (ValueError, KeyError):
                signature = None
            if not groups[signature]:
                missing.append("diagram structure, endpoints or media: " + item["name"])
            else:
                groups[signature] -= 1
        charts = Counter(chart_fingerprint(sh) for sh in nsl.shapes if sh.has_chart)
        for item in s["charts"]:
            fingerprint = chart_fingerprint(item["shape"])
            if fingerprint is None or charts[fingerprint] == 0:
                missing.append("chart settings or linked data: %s" % item["name"])
            else:
                charts[fingerprint] -= 1
        grids = {}
        for shape in nsl.shapes:
            if not shape.has_table:
                continue
            table = shape.table
            grid = (tuple(tuple(tuple(_norm_tokens(cell.text)) for cell in row.cells) for row in table.rows),
                    tuple(merged_cells(table)))
            grids.setdefault(grid, []).append(table)
        for item in s["tables"]:
            grid = (tuple(tuple(tuple(_norm_tokens(cell)) for cell in row) for row in item["rows"]),
                    tuple(item["merges"]))
            candidates = grids.get(grid, [])
            if not candidates:
                missing.append("table cells, grid or merged cells: %s" % item["name"])
                continue
            for table in candidates:
                retained = all(
                    _format_preserved(_semantic_spans(p["runs"], source_ids),
                                      [_semantic_spans(_runs(dst), output_ids)
                                       for dst in table.cell(row, col).text_frame.paragraphs])
                    for row, cells in enumerate(item["cell_paras"])
                    for col, paragraphs in enumerate(cells) for p in paragraphs
                    if not table.cell(row, col).is_spanned)
                if retained:
                    candidates.remove(table)
                    break
            else:
                missing.append("table cell format or link: %s" % item["name"])
        allowed_pictures = (waived or {}).get(s["id"], {}).get("pictures", set())
        for item in s["pictures"]:
            if (item["name"], item["sha256"][:12]) in allowed_pictures:
                continue
            match = next((index for index, picture in enumerate(pictures)
                          if all(item[k] == v for k, v in picture.items())), None)
            if match is None:
                missing.append("picture payload, crop, orientation or alternative text: " + item["name"])
            else:
                pictures.pop(match)
        if ntb < len(s["tables"]):
            missing.append("tables: %d of %d" % (ntb, len(s["tables"])))
        if nch < len(s["charts"]):
            # a chart replaced by a picture shows up as one more picture
            if npic < len(s["pictures"]) + (len(s["charts"]) - nch):
                missing.append("charts: %d of %d (and no replacement picture)" % (nch, len(s["charts"])))
        rows.append({"id": s["id"], "missing": missing, "pictures": (len(s["pictures"]), npic), "charts": (len(s["charts"]), nch), "tables": (len(s["tables"]), ntb)})
        miss_total += len(missing)
    return {"slides": rows, "missing_items": miss_total, "slides_src": len(src["slides"]), "slides_new": len(prs_new.slides)}


def export_parity(pptx_path, pdf_path):
    """Compare page dimensions and visible text with the native slides."""
    from pptx import Presentation
    import render
    mu = render._mu()
    if mu is None or not pdf_path or not os.path.exists(pdf_path):
        return {"ok": False, "slides": [], "error": "no rendered PDF"}
    prs = Presentation(pptx_path)
    rows = []
    slides = len(prs.slides)
    canvas = (prs.slide_width / EMU_PER_POINT, prs.slide_height / EMU_PER_POINT)
    try:
        with mu.open(pdf_path) as doc:
            if len(doc) != slides:
                return {"ok": False, "matches": False, "slides": [], "pdf_pages": len(doc),
                        "pptx_slides": slides, "error": "PDF has %d pages for %d slides" % (len(doc), slides)}
            for i, slide in enumerate(prs.slides):
                page = doc[i]
                page_canvas = (page.rect.width, page.rect.height)
                canvas_matches = all(abs(actual - target) <= PAGE_SIZE_TOLERANCE_PT
                                     for actual, target in zip(page_canvas, canvas))
                observed = Counter(_norm_tokens(page.get_text("text")))
                expected = Counter()
                for shape in slide.shapes:
                    kind = deck.shape_kind(shape)
                    if shape.has_text_frame and kind not in ("footer", "sldnum"):
                        expected.update(_norm_tokens(shape.text_frame.text))
                    elif kind == "group":
                        paragraphs = shape._element.xpath(".//a:p")
                        for paragraph in paragraphs:
                            # DrawingML runs can split words, superscripts and units.
                            expected.update(_norm_tokens("".join(paragraph.xpath(".//a:t/text()"))))
                    elif shape.has_table:
                        for cell in shape.table.iter_cells():
                            if not cell.is_spanned:
                                expected.update(_norm_tokens(cell.text))
                total = sum(expected.values())
                missing = expected - observed
                ratio = 1 - sum(missing.values()) / total if total else 1.0
                missing_numbers = [t for t in sorted(missing) if re.fullmatch(NUMBER_TOKEN, t)]
                rows.append({"n": i + 1, "ratio": round(ratio, 3), "missing": sorted(missing)[:8],
                             "missing_numbers": missing_numbers, "canvas_matches": canvas_matches,
                             "pdf_canvas_pt": [round(value, 2) for value in page_canvas],
                             "matches": canvas_matches and ratio >= 0.9 and not missing_numbers})
    except (OSError, RuntimeError, ValueError) as exc:
        return {"ok": False, "matches": False, "slides": rows, "error": "PDF cannot be read: %s" % exc}
    return {"ok": True, "matches": all(row["matches"] for row in rows), "slides": rows,
            "pptx_canvas_pt": [round(value, 2) for value in canvas],
            "min_ratio": min((row["ratio"] for row in rows), default=1.0)}
