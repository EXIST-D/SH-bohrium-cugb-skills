"""figbuild - spec -> scene -> exports -> checks -> records.  Used by figctl.

build_scene():   decides draw / chart / charts / abstract from what the spec contains and returns the scene plus every issue found on the way
export_all():    figure.svg (layered, editable text), figure.png (own renderer, dpi in the file), figure.pdf (vector, fonts embedded), figure.source.json (the spec)
checks():        scene checks (text outside / overflowing / overlapping, contrast), export checks (PNG pixels, PDF text selectable + fonts, SVG text and ids), determinism
records():       source_map, datamap, edit record, compliance list, exceptions -> result.json
Nothing here calls a model.
"""
from __future__ import annotations

import csv
import datetime
import hashlib
import json
import math
import os
import re

import charts as CH
import fk_text as T
import figdraw as FD
import fspec
import layout as LY
import panels as PN
import scene as S

CJK = re.compile(r"[㐀-鿿豈-﫿＀-￯　-〿]")


def sha(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for b in iter(lambda: fh.read(65536), b""):
            h.update(b)
    return h.hexdigest()


def issue(level, code, where, msg):
    return {"level": level, "code": code, "where": where, "msg": msg}


# ------------------------------------------------------------------------------------------------ scene
def build_scene(spec, index, default_kind="schematic"):
    """-> dict(mode, scene, issues, layout, info, datamap, charts)"""
    fig = spec["figure"]
    fig.setdefault("kind", default_kind)
    issues = []
    cfgs = {c["id"]: c for c in spec["charts"]}
    out = {"mode": None, "scene": None, "issues": issues, "layout": None, "info": {}, "datamap": {}, "charts": {}}
    if spec["panels"]:
        out["mode"] = "abstract"
        issues += fspec.verify_spec(spec, index) if spec["nodes"] else []
        verified, omitted = quarantine(spec, issues)
        for category, ids in omitted.items():
            for id_ in ids:
                issues.append(issue("info", "QUARANTINED", category + " " + id_, "omitted from the embedded panel diagram"))
        r = PN.abstract(verified, index, fig, cfgs)
        issues += r["issues"]
        out.update(scene=r["scene"], info=r["info"], datamap=r["datamaps"])
        return out
    if spec["charts"] and not spec["nodes"]:
        built = []
        for c in spec["charts"]:
            r = CH.build(c["id"], dict(c, size=c.get("size") or fig.get("chart_size") or ""), index, fig)
            issues += r["issues"]
            built.append((c["id"], r))
            out["charts"][c["id"]] = r
            out["datamap"][c["id"]] = r["datamap"]
        out["mode"] = "chart"
        cols = int(fig["columns"]) if str(fig.get("columns", "")).isdigit() else None
        if len(built) == 1 and built[0][1]["scene"] is not None:
            out["scene"], out["info"] = built[0][1]["scene"], built[0][1]["info"]
        else:
            out["scene"], iss, out["info"] = PN.compose_charts(built, cols=cols, bg=fig.get("bg", "#ffffff"), title=fig.get("title"))
            issues += iss
        return out
    out["mode"] = "draw"
    issues += fspec.verify_spec(spec, index)
    if not spec["nodes"]:
        return out
    drawn, q = quarantine(spec, issues)
    for kind_, ids in q.items():
        for i in ids:
            issues.append(issue("info", "QUARANTINED", "%s %s" % (kind_, i), "%s %s failed verification and is NOT drawn (it stays in figure.source.json): fix it and resend the block" % (kind_, i)))
    if not drawn["nodes"]:
        return out
    sc, lay, info = FD.draw(drawn)
    for lvl, code, msg in lay.get("issues", []):
        issues.append(issue(lvl, code, "layout", msg))
    out.update(scene=sc, layout=lay, info=info)
    if fig.get("draft"):
        sc.add("draft", S.text("draft-banner", sc.w / 2.0, sc.h - 8, "DRAFT: relations were read automatically from the text and are NOT verified", size=11, fill="#B71C1C", weight="bold"))
    return out


def quarantine(spec, issues):
    """nodes and edges with an error-level verification problem are left out of the drawn figure (a figure shows only what was verified)"""
    bad = {"node": set(), "edge": set(), "group": set()}
    for i in issues:
        w = i["where"].split()
        if i["level"] == "error" and len(w) >= 2 and w[0] in bad:
            bad[w[0]].add(w[1])
    detached = [i["where"].split() for i in issues if i["code"] == "MEMBERSHIP_UNVERIFIED"]
    if not any(bad.values()) and not detached:
        return spec, {}
    d = json.loads(json.dumps(spec))
    for _, category, key in detached:
        field = "group" if category == "node" else "parent"
        for item in d[category+"s"]:
            if item["id"] == key:
                item[field] = None
    if bad["group"]:
        while True:
            children = {g["id"] for g in d["groups"] if g.get("parent") in bad["group"]}
            if children <= bad["group"]:
                break
            bad["group"].update(children)
        bad["node"].update(n["id"] for n in d["nodes"] if n.get("group") in bad["group"])
        d["groups"] = [g for g in d["groups"] if g["id"] not in bad["group"]]
    d["nodes"] = [n for n in d["nodes"] if n["id"] not in bad["node"]]
    keep = {n["id"] for n in d["nodes"]}
    d["edges"] = [e for e in d["edges"] if e["id"] not in bad["edge"] and e["from"] in keep and e["to"] in keep]
    dropped_edges = sorted((bad["edge"] | {e["id"] for e in spec["edges"] if e["from"] not in keep or e["to"] not in keep}) & {e["id"] for e in spec["edges"]})
    return d, {"node": sorted(bad["node"]), "edge": dropped_edges, "group": sorted(bad["group"])}


# ------------------------------------------------------------------------------------------------ scene checks
def contains(outer, inner, tol=2.0):
    return inner[0] >= outer[0] - tol and inner[1] >= outer[1] - tol and inner[2] <= outer[2] + tol and inner[3] <= outer[3] + tol


def inter_area(a, b):
    w = min(a[2], b[2]) - max(a[0], b[0])
    h = min(a[3], b[3]) - max(a[1], b[1])
    return w * h if w > 0 and h > 0 else 0.0


def scene_checks(sc):
    out = []
    texts = [e for e in sc.walk() if e["t"] == "text" and e["label"].strip()]
    W, H = sc.w, sc.h
    for e in texts:
        b = S.text_box(e)
        if b[0] < -1 or b[1] < -1 or b[2] > W + 1 or b[3] > H + 1:
            out.append(issue("error", "TEXT_OUTSIDE_CANVAS", e["id"], "text '%s' leaves the canvas (%.0f,%.0f,%.0f,%.0f of %dx%d)" % (T.plain(e["label"])[:30], b[0], b[1], b[2], b[3], W, H)))
    # text inside its own box
    for g in sc.walk():
        if g["t"] == "g" and g.get("role") in ("node", "claim", "key-value", "panel"):
            boxes = [k for k in g["kids"] if k["t"] == "rect"]
            tx = [k for k in g["kids"] if k["t"] == "text" and k["label"].strip()]
            if boxes and tx:
                bb = (boxes[0]["x"], boxes[0]["y"], boxes[0]["x"] + boxes[0]["w"], boxes[0]["y"] + boxes[0]["h"])
                for t in tx:
                    if t["id"].endswith("-badge-t"):
                        continue
                    if not contains(bb, S.text_box(t), 3.0):
                        out.append(issue("error", "TEXT_OVERFLOWS_BOX", t["id"], "text '%s' does not fit inside its box: shorten it or widen the node" % T.plain(t["label"])[:40]))
    # text vs text
    boxes = [(e, S.text_box(e)) for e in texts]
    for i in range(len(boxes)):
        for j in range(i + 1, len(boxes)):
            (e1, b1), (e2, b2) = boxes[i], boxes[j]
            a = inter_area(b1, b2)
            if a > 0:
                small = min((b1[2] - b1[0]) * (b1[3] - b1[1]), (b2[2] - b2[0]) * (b2[3] - b2[1])) or 1.0
                if a / small > 0.25:
                    out.append(issue("error" if a / small > 0.5 else "warn", "TEXT_OVERLAP", "%s / %s" % (e1["id"], e2["id"]), "'%s' and '%s' overlap (%.0f%% of the smaller)" % (T.plain(e1["label"])[:24], T.plain(e2["label"])[:24], 100 * a / small)))
    # contrast of text on its box
    for g in sc.walk():
        if g["t"] == "g" and g.get("role") in ("node", "claim", "panel"):
            rects = [k for k in g["kids"] if k["t"] == "rect" and k.get("fill") not in (None, "none")]
            tx = [k for k in g["kids"] if k["t"] == "text" and k["label"].strip() and not k["id"].endswith("-badge-t")]
            if rects and tx:
                for t in tx:
                    c = S.contrast(t["fill"], rects[0]["fill"])
                    if c < 4.5 and not (g.get("role") == "panel"):
                        out.append(issue("warn", "LOW_CONTRAST", t["id"], "text colour %s on %s has contrast %.1f:1 (< 4.5:1)" % (t["fill"], rects[0]["fill"], c)))
    return out


# ------------------------------------------------------------------------------------------------ exports
def export_all(sc, spec, out_dir, name="figure", width_mm=None):
    fig = spec["figure"]
    dpi = int(fig.get("dpi") or 300)
    os.makedirs(out_dir, exist_ok=True)
    svg_path, png_path, pdf_path = [os.path.join(out_dir, "%s.%s" % (name, e)) for e in ("svg", "png", "pdf")]
    with open(svg_path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(S.to_svg(sc, width_mm))
    im = S.to_png(sc, dpi=dpi, width_mm=width_mm)
    im.save(png_path, dpi=(dpi, dpi))
    pdfinfo = S.to_pdf(sc, pdf_path, width_mm=width_mm)
    with open(os.path.join(out_dir, name + ".source.json"), "w", encoding="utf-8") as fh:
        json.dump(spec, fh, ensure_ascii=False, indent=1, sort_keys=True)
    return {"svg": svg_path, "png": png_path, "pdf": pdf_path, "source": os.path.join(out_dir, name + ".source.json"), "dpi": dpi, "png_size": list(im.size), "pdf_fonts": pdfinfo, "image": im}


def _shared_segment(start, end, first, last):
    """Find the positive-length common span of two SVG strokes' centre lines."""
    length = math.dist(start, end)
    if length < 0.05:
        return None
    dx, dy = (end[0] - start[0]) / length, (end[1] - start[1]) / length
    other = [(x - start[0], y - start[1]) for x, y in (first, last)]
    if any(abs(x * dy - y * dx) > 0.02 for x, y in other):
        return None
    lo, hi = sorted(x * dx + y * dy for x, y in other)
    lo, hi = max(0.0, lo), min(length, hi)
    if hi - lo <= 0.05:
        return None
    return tuple((round(start[0] + t * dx, 3), round(start[1] + t * dy, 3)) for t in (lo, hi))


def stream_overlaps(tree, edges):
    """Audit rendered stream strokes rather than inferring topology at intersections."""
    from itertools import combinations

    ids = {el.get("id"): el for el in tree.iter() if el.get("id")}
    strokes = []
    for edge in edges:
        if edge["type"] not in ("material_flow", "signal_flow", "energy_flow"):
            continue
        key = "edge-" + edge["id"]
        line = ids.get(key + "-line")
        if line is None:
            if key in ids:
                raise ValueError("%s has no rendered stroke" % key)
            continue
        try:
            tag = line.tag.rsplit("}", 1)[-1]
            if tag == "polyline":
                values = [float(token) for token in re.split(r"[\s,]+", line.get("points", "").strip())]
            elif tag == "line":
                values = [float(line.get(axis + end, "0")) for end in "12" for axis in "xy"]
            else:
                raise ValueError("expected line or polyline")
            if len(values) < 4 or len(values) % 2 or not all(map(math.isfinite, values)):
                raise ValueError("expected at least two finite coordinate pairs")
            pts = list(zip(values[::2], values[1::2]))
        except ValueError as exc:
            raise ValueError("%s has invalid stroke geometry: %s" % (key, exc)) from exc
        strokes.append((key, edge, list(zip(pts, pts[1:]))))
    shared = []
    for (key_a, a, segments_a), (key_b, b, segments_b) in combinations(strokes, 2):
        for p, q in segments_a:
            for r, s in segments_b:
                span = _shared_segment(p, q, r, s)
                if span:
                    shared.append({"edge_a": key_a, "edge_b": key_b, "start_x": span[0][0],
                                   "start_y": span[0][1], "end_x": span[1][0], "end_y": span[1][1],
                                   "length_svg": round(math.dist(*span), 3), "medium_a": a["type"],
                                   "medium_b": b["type"], "condition_a": a.get("condition") or "",
                                   "condition_b": b.get("condition") or "",
                                   "source_a": " ".join(a["anchors"]), "source_b": " ".join(b["anchors"])})
    return shared


def export_checks(sc, spec, exp, width_mm):
    out, facts = [], {}
    fig = spec["figure"]
    pc = S.check_png(exp["image"], sc, width_mm=width_mm, min_pt=float(fig.get("min_font_pt") or 6))
    facts["png"] = {k: v for k, v in pc.items() if k != "issues"}
    for lvl, code, msg in pc["issues"]:
        out.append(issue(lvl, code, "png", msg))
    # PDF: text selectable, fonts embedded
    try:
        import pymupdf
        doc = pymupdf.open(exp["pdf"])
        txt = doc[0].get_text().replace("\xa0", " ").replace("\xad", "-")
        norm = lambda x: re.sub(r"[\s\-\u2010-\u2013]+", "", x).lower()
        flat = norm(T.plain(txt))
        labels = sorted({T.plain(e["label"]).strip() for e in sc.walk() if e["t"] == "text" and e["label"].strip()})
        missing = [l for l in labels if norm(l) not in flat]
        facts["pdf"] = {"pages": doc.page_count, "size_pt": [round(doc[0].rect.width, 1), round(doc[0].rect.height, 1)], "fonts": exp["pdf_fonts"], "labels": len(labels), "labels_not_found_as_text": len(missing),
                        "vector_drawings": len(doc[0].get_drawings())}
        if labels and len(missing) / float(len(labels)) > 0.1:
            out.append(issue("error", "PDF_TEXT_NOT_SELECTABLE", "pdf", "%d of %d labels are not extractable as text from the PDF (e.g. %s)" % (len(missing), len(labels), ", ".join(missing[:3]))))
        if not exp["pdf_fonts"].get("embedded_font_files"):
            out.append(issue("warn", "PDF_FONTS_NOT_EMBEDDED", "pdf", "no font file was embedded (base-14 fonts only): non-Latin text may not display; install DejaVu / Liberation / Noto fonts"))
        if facts["pdf"]["vector_drawings"] < 3 and sc.walk:
            out.append(issue("warn", "PDF_FEW_VECTORS", "pdf", "the PDF contains few vector drawings: check that it is not a raster"))
    except Exception as e:  # noqa: BLE001
        out.append(issue("error", "PDF_CHECK_FAILED", "pdf", "could not read the exported PDF: %s" % str(e)[:100]))
    # SVG: well formed, text as text, ids, layers
    try:
        from lxml import etree
        tree = etree.parse(exp["svg"])
        ns = {"s": "http://www.w3.org/2000/svg"}
        n_text = len(tree.findall(".//s:text", ns))
        layers = [g.get("id") for g in tree.findall("./s:g", ns)]
        ids = [e.get("id") for e in tree.iter() if isinstance(e.tag, str) and e.get("id")]
        dup = sorted({i for i in ids if ids.count(i) > 1})
        facts["svg"] = {"text_elements": n_text, "layers": layers, "ids": len(ids), "duplicate_ids": dup[:5], "data_src": len([e for e in tree.iter() if isinstance(e.tag, str) and e.get("data-src")])}
        if dup:
            out.append(issue("error", "SVG_DUPLICATE_IDS", "svg", "duplicate ids %s: editors address elements by id" % ", ".join(dup[:4])))
        if n_text == 0:
            out.append(issue("error", "SVG_NO_TEXT", "svg", "the SVG has no <text> elements: labels would not be editable"))
        if len(layers) < 2:
            out.append(issue("warn", "SVG_FEW_LAYERS", "svg", "only %d layer(s)" % len(layers)))
        if fig.get("kind") in ("apparatus", "route", "flow"):
            rows = stream_overlaps(tree, spec["edges"])
            facts["stream_overlaps"] = rows
            pairs = sorted({(row["edge_a"], row["edge_b"]) for row in rows})
            for a, b in pairs:
                out.append(issue("warn", "STREAM_SEGMENT_OVERLAP", "svg",
                                 "%s and %s share a drawn segment. Check the source for a common line or separate their paths." % (a, b)))
    except Exception as e:  # noqa: BLE001
        out.append(issue("error", "SVG_INVALID", "svg", "the SVG does not parse: %s" % str(e)[:100]))
    # fonts and scripts
    fonts = T.find_fonts()
    alltext = " ".join(e["label"] for e in sc.walk() if e["t"] == "text")
    facts["fonts"] = {k: os.path.basename(v) if v else None for k, v in fonts.items()}
    if CJK.search(alltext) and not fonts.get("cjk"):
        out.append(issue("error", "CJK_FONT_MISSING", "fonts", "the figure has Chinese/Japanese/Korean text but no CJK font was found: it would render as boxes (install Noto Sans CJK or use English labels)"))
    if not fonts.get("regular"):
        out.append(issue("error", "NO_FONT", "fonts", "no usable Latin font file found: text measurement and PNG/PDF export are unreliable"))
    # determinism: the same spec must give the same SVG
    return out, facts


def deterministic(spec, index, default_kind, svg_path, width_mm=None):
    try:
        r = build_scene(json.loads(json.dumps(spec)), index, default_kind)
        if r["scene"] is None:
            return None
        with open(svg_path, "rb") as fh:
            return S.to_svg(r["scene"], width_mm).encode("utf-8") == fh.read()
    except Exception:
        return None


# ------------------------------------------------------------------------------------------------ records
def snippet(index, anchors, n=170):
    out = []
    for a in anchors:
        r = index.resolve(a)
        if r:
            t = re.sub(r"\s+", " ", r["text"]).strip()
            out.append({"anchor": a, "page": r.get("page"), "kind": r.get("kind"), "text": t[:n] + ("..." if len(t) > n else "")})
        else:
            out.append({"anchor": a, "found": False})
    return out


def source_map(spec, index, res, issues):
    """every drawn entity -> its source text, and whether verification flagged it"""
    flagged = {}
    for i in issues:
        w = i["where"].split()
        if len(w) >= 2:
            flagged.setdefault(w[1], []).append("%s %s" % (i["level"], i["code"]))
    rows = []
    for n in spec["nodes"]:
        rows.append({"type": "node", "id": n["id"], "label": T.plain(n["label"]), "kind": n["kind"], "group": n.get("group"), "anchors": n["anchors"], "sources": snippet(index, n["anchors"]), "generic": n.get("generic"), "flags": flagged.get(n["id"], []), "ack": n.get("ack")})
    for e in spec["edges"]:
        rows.append({"type": "edge", "id": e["id"], "from": e["from"], "to": e["to"], "relation": e["type"], "confidence": e.get("confidence"), "anchors": e["anchors"], "sources": snippet(index, e["anchors"]), "flags": flagged.get(e["id"], []), "ack": e.get("ack")})
    for g in spec["groups"]:
        rows.append({"type": "group", "id": g["id"], "label": g["label"], "kind": g["kind"], "anchors": g["anchors"], "sources": snippet(index, g["anchors"]), "flags": flagged.get(g["id"], [])})
    if res.get("mode") == "draw":
        layout = res.get("layout") or {}
        for row in rows:
            row["rendered"] = row["id"] in layout.get(row["type"] + "s", {})
    for cid, dm in (res.get("datamap") or {}).items():
        for m in dm:
            rows.append({"type": "mark", "chart": cid, "id": m["element"], "series": m.get("series"), "category": m.get("category"), "value": m.get("value"), "unit": m.get("unit"), "anchors": m["anchor"].split(), "error": m.get("error"),
                         "error_kind": m.get("error_kind"), "computed": m.get("computed"), "recovered": m.get("recovered")})
    for p in spec["panels"]:
        for it in p.get("bullets", []):
            pi = PN.parse_item(it)
            rows.append({"type": "claim", "panel": p["id"], "text": pi["text"], "value": pi.get("value"), "unit": pi.get("unit"), "anchors": pi["anchors"], "sources": snippet(index, pi["anchors"])})
    return rows


def write_datamap(out_dir, datamap):
    rows = []
    for cid, dm in datamap.items():
        for m in dm:
            rows.append({"chart": cid, "element": m["element"], "source_cell": m["anchor"], "series": m.get("series"), "category": m.get("category"), "value_in_source": m.get("value"), "unit": m.get("unit"),
                         "value_read_back_from_mark": m.get("recovered"), "error_bar": m.get("error"), "error_kind": m.get("error_kind"), "computed": m.get("computed") or m.get("error_computed"), "significance": m.get("sig"),
                         "sample_rows": m.get("sample_rows")})
    if not rows:
        return None
    with open(os.path.join(out_dir, "datamap.json"), "w", encoding="utf-8") as fh:
        json.dump(rows, fh, ensure_ascii=False, indent=1)
    with open(os.path.join(out_dir, "datamap.csv"), "w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)
    return os.path.join(out_dir, "datamap.csv")


def scene_index(sc):
    """element id -> hash of its own geometry/text (children excluded) for element-level diffs between versions"""
    d = {}
    for e in sc.walk():
        flat = {k: v for k, v in e.items() if k != "kids"}
        d[e["id"]] = hashlib.sha1(json.dumps(flat, sort_keys=True, default=str).encode()).hexdigest()[:10]
    return d


def diff_index(a, b):
    added = sorted(k for k in b if k not in a)
    removed = sorted(k for k in a if k not in b)
    changed = sorted(k for k in b if k in a and a[k] != b[k])
    same = sum(1 for k in b if k in a and a[k] == b[k])
    return {"added": added, "removed": removed, "changed": changed, "unchanged": same, "preserved_fraction": round(same / float(len(a)), 4) if a else 1.0}


DEFAULT_CONTRACT = ("case_id", "status", "editable_source", "export_artifact",
                    "content_map", "compliance_checks", "exceptions")


def contract_rules(case):
    schema = (case or {}).get("output_contract") or (case or {}).get("outputContract")
    if isinstance(schema, dict):
        properties = schema.get("properties")
        if isinstance(properties, dict):
            required = schema.get("required", [])
            return {name: (properties.get(name), name in required)
                    for name in dict.fromkeys([*properties, *required])}
        return {name: (rule, True) for name, rule in schema.items()}
    if isinstance(schema, list) and schema:
        fields = {}
        for item in schema:
            if isinstance(item, dict) and isinstance(item.get("name"), str):
                fields[item["name"]] = (item, item.get("required") is not False)
            elif isinstance(item, str):
                fields[item] = (None, True)
        return fields
    return dict.fromkeys(DEFAULT_CONTRACT, (None, True))


def contract_value_types(rule):
    kind = rule.get("type") if isinstance(rule, dict) else rule
    allowed = ("string", "object", "array", "number", "integer", "boolean", "null")
    if isinstance(kind, str):
        return (kind,) if kind in allowed else ()
    return tuple(item for item in kind if item in allowed) if isinstance(kind, list) else ()


def contract_category(name):
    words = set(re.findall(r"[a-z]+", name.lower()))
    if words & {"exception", "exceptions", "limits", "limitation", "uncertainty", "warnings", "issues"}:
        return "exceptions"
    if words & {"render", "export", "pdf", "preview", "png"}:
        return "export_artifact"
    if words & {"editable", "svg", "diagram", "figure", "layered"}:
        return "editable_source"
    if words & {"evidence", "map", "mapping", "content", "provenance", "source", "sources", "record", "records"}:
        return "content_map"
    if words & {"compliance", "checks", "check", "validation"}:
        return "compliance_checks"
    return name


def contract_result(case, values):
    result = {"case_id": values["case_id"], "status": values["status"]}
    missing, mismatches = [], []
    json_types = {str: "string", dict: "object", list: "array", float: "number", int: "integer", bool: "boolean"}
    for name, (rule, required) in contract_rules(case).items():
        category = name if name in values else contract_category(name)
        value = values.get(category)
        types = contract_value_types(rule)
        actual = json_types.get(type(value), "null")
        compatible = actual in types or (actual == "integer" and "number" in types)
        if types and not compatible and isinstance(value, dict):
            # The standard object fields can also provide real paths for typed artifact fields.
            if category == "editable_source":
                paths = [value.get("svg")]
            elif category == "export_artifact":
                requested = [kind for kind in ("pdf", "png", "svg") if kind in name.lower().split("_")]
                paths = [value.get(kind) for kind in (requested or ["pdf", "png"])]
            elif category == "content_map":
                paths = [value.get("file")] if "string" in types and os.path.isfile(value.get("file") or "") else []
            else:
                paths = []
            paths = [path for path in paths if isinstance(path, str) and os.path.isfile(path)]
            if paths and "array" in types:
                value, compatible = paths, True
            elif paths and "string" in types:
                value, compatible = paths[0], True
        if value is None:
            if required and name not in ("case_id", "status"):
                missing.append(name)
        elif types and not compatible:
            mismatches.append(name + " (expected " + " or ".join(types) + ")")
            value = None
        if name not in ("case_id", "status") and (value is not None or required):
            result[name] = value

    if missing:
        values["exceptions"].append("[output_contract] Required fields lacking a result: " + ", ".join(missing))
    if mismatches:
        values["exceptions"].append("[output_contract] Fields with incompatible types: " + ", ".join(mismatches))
    if missing or mismatches:
        if result["status"] == "success":
            result["status"] = "partial"
        # Preserve diagnostics even when the contract omits the standard exceptions field.
        if not isinstance(result.get("exceptions"), list):
            result.setdefault("_contract_issues", values["exceptions"])
    return result, missing + mismatches


def now():
    return datetime.datetime.utcnow().strftime("%Y-%m-%dT%H:%M:%SZ")
