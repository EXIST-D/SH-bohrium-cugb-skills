"""deck - read and EDIT an existing .pptx without disturbing what you do not touch.

inspect(path)      slides -> shapes (kind, text paragraphs, geometry, fingerprint of the XML), notes, layout
Editor             ops that keep the deck's own master / layouts / formatting: set_title, set_text, set_bullets, set_notes, delete_slide, move_slide,
                   duplicate_slide, insert_slide, replace_picture; every op returns a record (before / after / reason / anchors / fact checks)
source_preservation(start, now, touched, deleted)   compare native objects, referenced parts, slide properties and notes
Needs python-pptx + lxml. Nothing here calls a model.
"""
from __future__ import annotations

import copy
import csv
import difflib
import hashlib
import io
import json
import math
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import nlib  # noqa: E402

NSMAP = {"a": "http://schemas.openxmlformats.org/drawingml/2006/main", "p": "http://schemas.openxmlformats.org/presentationml/2006/main", "r": "http://schemas.openxmlformats.org/officeDocument/2006/relationships"}


def q(tag):
    ns, t = tag.split(":")
    return "{%s}%s" % (NSMAP[ns], t)


def copy_slide_content(source, target, copy_parts, slide_parts):
    """Copy a slide/notes tree and rebind every Office relationship it references."""
    root = copy.deepcopy(source._element)
    mapped = {}
    for node in root.iter():
        for name, rid in list(node.attrib.items()):
            if not name.startswith("{%s}" % NSMAP["r"]) or not rid:
                continue
            if rid not in mapped:
                rel = source.part.rels[rid]
                if rel.is_external:
                    other = rel.target_ref
                elif rel.reltype.rsplit("/", 1)[-1] == "chart":
                    other = copy_parts(rel.target_part)
                else:
                    other = slide_parts.get(rel.target_part, rel.target_part)
                mapped[rid] = target.part.relate_to(other, rel.reltype, rel.is_external)
            node.set(name, mapped[rid])
    target._element.attrib.clear()
    target._element.attrib.update(root.attrib)
    target._element[:] = list(root)


def chart_part_copier(package):
    """Allocate independent chart and workbook parts for a duplicated slide."""
    from pptx.opc.packuri import PackURI
    from pptx.oxml import parse_xml

    taken = {part.partname for part in package.iter_parts()}
    copied = {}

    def clone(part):
        if part.partname in copied:
            return copied[part.partname]
        stem, suffix = os.path.splitext(part.partname)
        name, index = part.partname, 1
        while name in taken:
            name = PackURI("%s-copy%d%s" % (stem, index, suffix))
            index += 1
        taken.add(name)
        new = type(part).load(name, part.content_type, package, part.blob)
        copied[part.partname] = new
        for rel in part.rels.values():
            if not rel.is_external:
                kind = rel.reltype.rsplit("/", 1)[-1]
                if kind not in {"package", "image", "chartUserShapes", "chartStyle", "chartColorStyle", "themeOverride", "theme"}:
                    raise ValueError("Cannot duplicate chart dependency %s" % kind)
                clone(rel.target_part)
        new.rels.load_from_xml(name.baseURI, parse_xml(part.rels.xml), copied)
        return new

    return clone


def fp(el):
    from lxml import etree
    return hashlib.sha256(etree.tostring(el, method="c14n")).hexdigest()[:16]


class NativeFingerprints:
    """Fingerprint related content without using mutable ZIP part names as identity."""

    def __init__(self, slide_ids):
        self.slide_ids = slide_ids
        self.parts = {}

    def relationship(self, rel, visiting):
        kind = rel.reltype.rsplit("/", 1)[-1]
        if rel.is_external:
            value = rel.target_ref
        elif kind == "slide":
            value = self.slide_ids.get(rel.target_part, "(not in slide order)")
        else:
            value = self.part(rel.target_part, visiting)
        return (rel.reltype, rel.is_external, value)

    def part(self, part, visiting=frozenset()):
        if part in visiting:
            return "(cyclic relationship)"
        key = (part, visiting)
        if key not in self.parts:
            # Master-to-layout backreferences are a catalog. Each slide fingerprints
            # its actual layout and that layout's master/theme independently.
            rels = [(rid, self.relationship(rel, visiting | {part}))
                    for rid, rel in sorted(part.rels.items())
                    if not rel.reltype.endswith("/slideLayout") or not
                    part.content_type.endswith(".slideMaster+xml")]
            digest = hashlib.sha256(part.blob)
            digest.update(repr(rels).encode())
            self.parts[key] = digest.hexdigest()
        return self.parts[key]

    def element(self, element, part):
        names = {value for node in element.iter() for attr, value in node.attrib.items()
                 if attr.startswith("{%s}" % NSMAP["r"]) and value}
        rels = [(rid, self.relationship(part.rels[rid], frozenset())
                 if rid in part.rels else "(missing relationship)") for rid in sorted(names)]
        return hashlib.sha256(repr((fp(element), rels)).encode()).hexdigest()


def _ph_name(sh):
    try:
        return str(sh.placeholder_format.type).upper()
    except Exception:
        return ""


def shape_kind(sh):
    # A content placeholder populated with a table or chart retains its
    # placeholder metadata. Inspect its payload first so cells remain visible.
    if sh.has_table:
        return "table"
    if sh.has_chart:
        return "chart"
    if sh.is_placeholder:
        n = _ph_name(sh)
        if "TITLE" in n and "SUB" not in n:
            return "title"
        if "SUBTITLE" in n:
            return "subtitle"
        if any(x in n for x in ("SLIDE_NUMBER", "FOOTER", "DATE")):
            return "footer"
        if "PICTURE" in n:
            return "picture"
        return "body"
    if sh.shape_type == 13:
        return "picture"
    if sh.shape_type == 6:
        return "group"
    if sh.has_text_frame:
        return "text"
    return "other"


def skey(sh):
    """stable key of a shape inside one slide: name + id (ids alone can repeat in decks made by other tools)"""
    return "%s|%s" % (sh.name, sh.shape_id)


def shape_paras(sh):
    if not sh.has_text_frame:
        return []
    return [{"level": p.level, "text": p.text} for p in sh.text_frame.paragraphs]


def slide_text(sl):
    return "\n".join(x["text"] for sh in sl.shapes if sh.has_text_frame and shape_kind(sh) != "footer" for x in shape_paras(sh) if x["text"].strip())


def inspect_slide(sl, n, sid, native=None):
    from template import effective_box
    native = native or NativeFingerprints({sl.part: sid})
    shapes = []
    for sh in sl.shapes:
        kind = shape_kind(sh)
        geom = None
        try:
            geom = [int(v) for v in effective_box(sl, sh)]
        except Exception:
            pass
        d = {"id": sh.shape_id, "key": skey(sh), "name": sh.name, "kind": kind, "paras": shape_paras(sh), "geom": geom,
             "fp": native.element(sh._element, sl.part)}
        if kind == "table":
            d["cells"] = [[c.text for c in r.cells] for r in sh.table.rows]
        if kind == "chart":
            chart = sh.chart
            d["chart_values"] = chart_values(chart)
            workbook = next((rel.target_part for rel in chart.part.rels.values()
                             if not rel.is_external and rel.reltype.endswith("/package")
                             and rel.target_part.content_type.endswith("spreadsheetml.sheet")), None)
            d["workbook_sha256"] = hashlib.sha256(workbook.blob).hexdigest() if workbook else None
        if kind == "picture":
            try:
                d["image_sha"] = hashlib.sha256(sh.image.blob).hexdigest()[:12]
            except Exception:
                pass
        shapes.append(d)
    notes_slide = sl.notes_slide if sl.has_notes_slide else None
    notes = notes_slide.notes_text_frame.text if notes_slide and notes_slide.notes_text_frame else ""
    notes_fp = native.part(notes_slide.part) if notes_slide else None
    title = next((x["paras"][0]["text"] for x in shapes if x["kind"] == "title" and x["paras"]), "")
    shell = copy.deepcopy(sl._element)
    tree = shell.find(".//" + q("p:spTree"))
    for element in list(tree):
        if element.tag not in (q("p:nvGrpSpPr"), q("p:grpSpPr"), q("p:extLst")):
            tree.remove(element)
    layout_fp = native.part(sl.slide_layout.part)
    shell_fp = native.element(shell, sl.part)
    slide_fp = hashlib.sha256(repr((shell_fp, layout_fp, notes_fp, [s["fp"] for s in shapes])).encode()).hexdigest()
    number_field_tag = q("a:fld")
    inherited = (sl, sl.slide_layout, sl.slide_layout.slide_master)
    has_live_number = any(node.get("type", "").lower() == "slidenum"
                          for item in inherited for node in item._element.iter(number_field_tag))
    return {"n": n, "id": sid, "layout": sl.slide_layout.name, "title": title, "shapes": shapes,
            "notes": notes, "notes_fp": notes_fp, "layout_fp": layout_fp, "shell_fp": shell_fp,
            "has_live_number": has_live_number, "fp": slide_fp}


def inspect(path, ids=None):
    from pptx import Presentation
    return inspect_prs(Presentation(path), os.path.basename(path), ids)


def inspect_prs(prs, file_name, ids=None):
    ids = ids or ["s%d" % (i + 1) for i in range(len(prs.slides))]
    if len(prs.slides) != len(ids):
        raise ValueError("stable slide IDs do not match the native slide count")
    native = NativeFingerprints({sl.part: sid for sl, sid in zip(prs.slides, ids)})
    slides = [inspect_slide(sl, i + 1, ids[i], native) for i, sl in enumerate(prs.slides)]
    return {"file": file_name, "fingerprint_version": 2, "slide_w": int(prs.slide_width), "slide_h": int(prs.slide_height), "n_masters": len(prs.slide_masters), "layouts": [l.name for l in prs.slide_layouts],
            "n_slides": len(slides), "slides": slides}


def outline_lines(snap):
    out = []
    for s in snap["slides"]:
        kinds = {}
        for sh in s["shapes"]:
            kinds[sh["kind"]] = kinds.get(sh["kind"], 0) + 1
        body = " | ".join(p["text"][:60] for sh in s["shapes"] if sh["kind"] in ("body", "text") for p in sh["paras"] if p["text"].strip())[:150]
        out.append("%-4s #%-2d [%s] %s  {%s}%s\n        body: %s" % (s["id"], s["n"], s["layout"], s["title"][:70], ", ".join("%s:%d" % kv for kv in kinds.items()), "  +notes" if s["notes"] else "", body))
    return out


# ------------------------------------------------------------------------------------------------ fact checks
def _unit_pairs(text):
    import plan as planlib
    return planlib._norm_units(text)


def facts_check(before, after, op, ix=None):
    """numbers and units that vanish need `drop:`; numbers that appear need a source; required terms must stay"""
    issues = []
    old_n = set(nlib.numbers_ev(before))
    new_n = set(nlib.numbers_ev(after))
    declared = {nlib.norm_num(x) for x in re.findall(r"[-+]?\d+(?:[.,]\d+)?", op.get("drop", ""))}
    dropped = sorted(old_n - new_n - declared)
    if dropped and before.strip():
        issues.append(("error", "FACT_DROPPED", "numbers of the original text are missing from the new text: %s (keep them, or declare `drop: ...` with the reason)" % ", ".join(dropped[:6])))
    added = sorted(set(nlib.numbers(after)) - old_n)
    if added:
        pool = op.get("_verified_text", "")
        bad = []
        for a in op.get("anchors", []):
            r = ix.resolve(a) if ix else None
            if r:
                pool += "\n" + r["text"]
            else:
                bad.append(a)
        ev = set(nlib.numbers_ev(pool))
        un = [n for n in added if n not in ev]
        if bad:
            issues.append(("error", "BAD_ANCHOR", "unknown source anchors %s" % bad))
        if un:
            issues.append(("error", "NUMBER_UNSOURCED", "new numbers %s are neither in the original text nor in the cited source (add `source: @anchor`, or remove them)" % ", ".join(un[:6])))
    lost_units = sorted("%s %s" % p for p in (_unit_pairs(before) - _unit_pairs(after)) if p[0] not in declared)
    if lost_units and before.strip():
        issues.append(("warn", "UNIT_DROPPED", "value+unit pairs no longer present: %s" % ", ".join(lost_units[:5])))
    for term in op.get("terms", []):
        if term and term.lower() not in after.lower():
            issues.append(("error", "TERM_MISSING", "required term '%s' is not in the new text" % term))
    return issues


def chart_values(chart):
    return [{"name": series.name, "values": list(series.values)} for series in chart.series]


def read_chart_csv(file_path, category_header, series_mapping):
    with open(file_path, encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream, strict=True)
        headers = [category_header, *series_mapping.values()]
        if not reader.fieldnames or len(reader.fieldnames) != len(set(reader.fieldnames)) or not set(headers) <= set(reader.fieldnames):
            raise ValueError("CSV needs unique headers for the category and every mapped series")
        rows = []
        categories = set()
        for row in reader:
            line = reader.line_num
            if None in row or any(value is None for value in row.values()):
                raise ValueError("CSV line %d has a different length from its header" % line)
            category = row[category_header].strip()
            if not category or category in categories:
                raise ValueError("CSV line %d has a blank or duplicate category" % line)
            try:
                values = [float(row[field]) for field in series_mapping.values()]
            except ValueError as e:
                raise ValueError("CSV line %d has a missing or nonnumeric series value" % line) from e
            if not all(math.isfinite(value) for value in values):
                raise ValueError("CSV line %d contains a nonfinite value" % line)
            categories.add(category)
            rows.append({"line": line, "category": category, "values": values,
                         "display_values": [row[field].strip() for field in series_mapping.values()]})
    if not rows:
        raise ValueError("CSV contains no data rows")
    return rows


def chart_update_data(rows, names, formats):
    from pptx.chart.data import CategoryChartData
    from xlsxwriter import Workbook

    class CsvChartData(CategoryChartData):
        @property
        def xlsx_blob(self):
            # The chart formulas refer to Sheet1. Store labels as literal
            # text in the native workbook, including labels beginning with '='.
            buf = io.BytesIO()
            with Workbook(buf, {"in_memory": True, "strings_to_formulas": False, "strings_to_urls": False}) as book:
                self._workbook_writer._populate_worksheet(book, book.add_worksheet("Sheet1"))
            return buf.getvalue()

    data = CsvChartData()
    data.categories = [r["category"] for r in rows]
    for i, name in enumerate(names):
        data.add_series(name, [r["values"][i] for r in rows], number_format=formats[i])
    return data


def overflow_risk(shape, paras, default_pt=18.0):
    """rough check with the build module's text measurement; the render check is the real one"""
    try:
        import build
        if not shape.width or not shape.height:
            return None
        size = default_pt
        for p in shape.text_frame.paragraphs:
            for r in p.runs:
                if r.font.size:
                    size = r.font.size.pt
                    break
            else:
                continue
            break
        fit, ok = build.fit_size([t for _, t in paras] or [""], shape.width, shape.height, size, max(size * 0.6, 10.0))
        return None if ok else "text may not fit its box at %.0f pt (%d paragraphs)" % (size, len(paras))
    except Exception:
        return None


# ------------------------------------------------------------------------------------------------ editor
class Editor:
    def __init__(self, path, ids):
        from pptx import Presentation
        self.prs = Presentation(path)
        self.ids = list(ids)
        self.new_counter = max((int(sid[1:]) for sid in self.ids if re.fullmatch(r"n[0-9]+", sid)), default=0)
        self.touched = {}  # slide id -> set of shape ids (None = whole slide)
        self.records = []

    # -- all-or-nothing per op: an edit that breaks a fact rule is rolled back
    def snapshot(self):
        import io
        bio = io.BytesIO()
        self.prs.save(bio)
        return (bio.getvalue(), list(self.ids), {k: set(v) for k, v in self.touched.items()}, self.new_counter, len(self.records))

    def restore(self, snap):
        import io
        from pptx import Presentation
        self.prs = Presentation(io.BytesIO(snap[0]))
        self.ids = list(snap[1])
        self.touched = {k: set(v) for k, v in snap[2].items()}
        self.new_counter = snap[3]
        del self.records[snap[4]:]

    def renumber(self):
        """python-pptx names a new slide part 'slide<count+1>' and renames existing ones only when the deck is loaded: after deletions the names are not contiguous and a new slide collides.
        Give every slide part the name slide1..N in presentation order before and after any structural change."""
        from pptx.opc.packuri import PackURI
        for i, sldId in enumerate(self.prs.slides._sldIdLst, 1):
            self.prs.part.related_part(sldId.rId).partname = PackURI("/ppt/slides/slide%d.xml" % i)
        # python-pptx caches each relationship's target path on first use (a snapshot save between two ops is enough): drop the caches or the saved rels keep the OLD part names
        for part in self.prs.part.package.iter_parts():
            for rel in part.rels.values():
                rel.__dict__.pop("target_ref", None)
                rel.__dict__.pop("target_partname", None)

    # -- addressing
    def idx(self, sid):
        if sid not in self.ids:
            raise KeyError("no slide '%s' (current ids: %s)" % (sid, ", ".join(self.ids)))
        return self.ids.index(sid)

    def slide(self, sid):
        return self.prs.slides[self.idx(sid)]

    def shape(self, sl, spec, want_text=True):
        spec = (spec or "body").strip()
        shapes = list(sl.shapes)
        if spec.startswith("#"):
            for sh in shapes:
                if str(sh.shape_id) == spec[1:]:
                    return sh
        kinds = {"title": ("title",), "body": ("body", "text"), "subtitle": ("subtitle",), "picture": ("picture",), "table": ("table",), "chart": ("chart",)}
        if spec in kinds:
            for k in kinds[spec]:
                for sh in shapes:
                    if shape_kind(sh) == k:
                        return sh
        for sh in shapes:
            if sh.name == spec:
                return sh
        raise KeyError("no shape '%s' on slide (shapes: %s)" % (spec, ", ".join("%s(%s)" % (s.name, shape_kind(s)) for s in shapes)))

    def touch(self, sid, shape_id=None):
        s = self.touched.setdefault(sid, set())
        s.add(shape_id)

    def _rec(self, op, sid, **kw):
        r = {"op": op, "slide": sid, "issues": []}
        r.update(kw)
        self.records.append(r)
        return r

    # -- text, formatting kept
    def _write_paras(self, shape, paras):
        """paras = [(level, text)]; copies the first paragraph (bullet, spacing, run formatting) for every new paragraph"""
        txBody = shape.text_frame._txBody
        old = txBody.findall(q("a:p"))
        proto = copy.deepcopy(old[0]) if old else None
        by_level = {}
        for p in old:
            lvl = int(p.find(q("a:pPr")).get("lvl", 0)) if p.find(q("a:pPr")) is not None else 0
            by_level.setdefault(lvl, p)
        for p in old:
            txBody.remove(p)
        for lvl, text in paras:
            src = copy.deepcopy(by_level.get(lvl, proto)) if proto is not None else None
            if src is None:
                from lxml import etree
                src = etree.SubElement(txBody, q("a:p"))
                txBody.remove(src)
            run_proto = src.find(q("a:r"))
            rpr = copy.deepcopy(run_proto.find(q("a:rPr"))) if run_proto is not None and run_proto.find(q("a:rPr")) is not None else None
            for ch in list(src):
                if ch.tag in (q("a:r"), q("a:br"), q("a:fld")):
                    src.remove(ch)
            from lxml import etree
            r = etree.Element(q("a:r"))
            if rpr is not None:
                r.append(rpr)
            t = etree.SubElement(r, q("a:t"))
            t.text = text
            end = src.find(q("a:endParaRPr"))
            if end is not None:
                end.addprevious(r)
            else:
                src.append(r)
            ppr = src.find(q("a:pPr"))
            if lvl and ppr is None:
                ppr = etree.Element(q("a:pPr"))
                src.insert(0, ppr)
            if ppr is not None and lvl:
                ppr.set("lvl", str(lvl))
            txBody.append(src)

    def place_shape(self, sid, op):
        """Place one native shape into a box expressed as percentages of slide size."""
        from template import effective_box
        import build
        if not re.fullmatch(r"#\d+", op["shape"]):
            raise ValueError("place_shape needs an exact top-level shape ID (e.g. #3)")
        slide = self.slide(sid)
        matches = [s for s in slide.shapes if str(s.shape_id) == op["shape"][1:]]
        if len(matches) != 1:
            raise ValueError("shape ID must identify one object on this slide")
        sh = matches[0]
        if not sh.has_text_frame and sh.shape_type != 13:
            raise ValueError("place_shape supports an editable text box or existing picture")
        coords = re.split(r"[\s,]+", op.get("box", "").strip())
        if len(coords) != 4 or not all(re.fullmatch(r"(?:\d+(?:\.\d+)?|\.\d+)%?", c) for c in coords):
            raise ValueError("box needs four percentages: left, top, width, height")
        from decimal import Decimal
        x, y, width, height = [Decimal(c.rstrip("%")) for c in coords]
        if width <= 0 or height <= 0 or x + width > 100 or y + height > 100:
            raise ValueError("box must have positive size and remain on the slide")
        sw, shgt = self.prs.slide_width, self.prs.slide_height
        l, t, w, h = [int(round(value * base / 100)) for value, base in zip((x,y,width,height), (sw,shgt,sw,shgt))]
        old = effective_box(slide, sh)
        if None in old or w < 1 or h < 1:
            raise ValueError("shape or requested box has unavailable geometry")
        if sh.shape_type == 13:
            # Keep the visible aspect of media, including any existing image crop.
            if not old[2] or not old[3]:
                raise ValueError("cannot fit an object whose source has zero extent")
            ratio = min(w / old[2], h / old[3])
            nw, nh = max(1, round(old[2]*ratio)), max(1, round(old[3]*ratio))
            l, t, w, h = l + (w - nw)//2, t + (h - nh)//2, nw, nh
        build._set_geom(sh, l, t, w, h)
        self.touch(sid, skey(sh))
        return self._rec("place_shape", sid, shape=sh.name, shape_id=sh.shape_id, before=str(tuple(old)),
                         after=str((l,t,w,h)), box_percent=coords, reason=op["reason"], anchors=op["anchors"])

    def restore_layout(self, sid, op):
        import build
        from layout_restore import boxes, resize_grid
        from template import effective_box
        slide = self.slide(sid)
        placements = boxes(slide, self.prs.slide_width, self.prs.slide_height, op.get("shapes"))
        records = []
        for shape, box in placements:
            before = effective_box(slide, shape)
            if shape.has_table:
                resize_grid(shape.table.columns, "width", box[2])
                resize_grid(shape.table.rows, "height", box[3])
            build._set_geom(shape, *box)
            self.touch(sid, skey(shape))
            records.append(self._rec("restore_layout", sid, shape=shape.name, shape_id=shape.shape_id,
                                     before=str(tuple(before)), after=str(tuple(box)), reason=op["reason"], anchors=op["anchors"]))
        return records

    def set_text(self, sid, shape_spec, text, op):
        sl = self.slide(sid)
        sh = self.shape(sl, shape_spec)
        before = "\n".join(x["text"] for x in shape_paras(sh))
        paras = [(0, t) for t in text.split("\n")] if text else [(0, "")]
        if len(paras) == 1 and sh.has_text_frame and len(sh.text_frame.paragraphs) == 1:
            paras = [(sh.text_frame.paragraphs[0].level, paras[0][1])]
        self._write_paras(sh, paras)
        self.touch(sid, skey(sh))
        rec = self._rec(op.get("op", "set_text"), sid, shape=sh.name, before=before, after="\n".join(t for _, t in paras), reason=op.get("reason", ""), anchors=op.get("anchors", []))
        self._after_text(rec, sh, paras, op)
        return rec

    def revise_phrase(self, sid, op):
        """Change a unique literal in one paragraph. Equal characters keep their own run."""
        address = op["shape"]
        if not re.fullmatch(r"#\d+", address):
            raise ValueError("revise_phrase needs an exact shape ID from start_snapshot.json, e.g. #4")
        shapes = [sh for sh in self.slide(sid).shapes if str(sh.shape_id) == address[1:]]
        if len(shapes) != 1:
            raise ValueError("shape ID must identify one top-level shape on this slide")
        sh = shapes[0]
        cell = op.get("cell")
        if cell:
            coords = re.fullmatch(r"([1-9]\d*)\s*,\s*([1-9]\d*)", cell)
            if not coords or not sh.has_table:
                raise ValueError("cell needs a native table and one-based row,column")
            row, col = (int(v) - 1 for v in coords.groups())
            if row >= len(sh.table.rows) or col >= len(sh.table.columns):
                raise ValueError("cell is outside the table")
            target = sh.table.cell(row, col)
            if target.is_spanned:
                raise ValueError("select the upper-left cell of the merged area")
            frame = target.text_frame
        elif sh.has_text_frame:
            frame = sh.text_frame
        else:
            raise ValueError("select a text box or specify a native table cell")
        return self._revise_frame(sid, frame, op, sh=sh, cell=cell)

    def revise_notes_phrase(self, sid, op):
        slide = self.slide(sid)
        if not slide.has_notes_slide or slide.notes_slide.notes_text_frame is None:
            raise ValueError("this page has no speaker notes to update")
        return self._revise_frame(sid, slide.notes_slide.notes_text_frame, op)

    def _revise_frame(self, sid, frame, op, sh=None, cell=None):
        number = op.get("paragraph") or "1"
        if not re.fullmatch(r"[1-9]\d*", number) or int(number) > len(frame.paragraphs):
            raise ValueError("paragraph is a one-based index within the target frame")
        para = frame.paragraphs[int(number) - 1]
        match, new = op.get("match"), op.get("replacement")
        if not match or new is None or any(c in new for c in "\n\r\v"):
            raise ValueError("supply match and text for a single paragraph")
        rec = self._rec("revise_phrase" if sh is not None else "revise_notes_phrase", sid,
                        shape=sh.name if sh is not None else "notes", shape_id=sh.shape_id if sh is not None else None,
                        cell=cell, paragraph=int(number), match=match, before=para.text, after=para.text,
                        reason=op["reason"], anchors=op["anchors"])
        start = para.text.find(match)
        if start < 0 or para.text.find(match, start + 1) >= 0:
            rec["issues"].append({"level": "error", "code": "PHRASE_MATCH", "msg": "expected exactly one literal match; inspect the current paragraph"})
            return rec
        # Build positions from DrawingML children. A field, break, or hyperlink
        # forms a boundary: edits elsewhere in the same paragraph remain possible.
        owners, nodes = [], []
        for child in para._p:
            if child.tag == q("a:br"):
                owners.append(None)
            elif child.tag in (q("a:fld"), q("a:r")):
                text_node = child.find(q("a:t"))
                value = (text_node.text or "") if text_node is not None else ""
                editable = child.tag == q("a:r") and not any(
                    e.tag in (q("a:hlinkClick"), q("a:hlinkMouseOver")) for e in child.iter())
                owners.extend([len(nodes) if editable else None] * len(value))
                nodes.append(text_node)
        end = start + len(match)
        selected = owners[start:end]
        if len(owners) != len(para.text) or None in selected:
            rec["issues"].append({"level": "error", "code": "PROTECTED_TEXT", "msg": "the match crosses a field, break, link or unsupported text element"})
            return rec
        # Apply differences from right to left in original coordinates. Offsets
        # before each changed span are still valid, including repeated glyphs.
        offsets = {}
        for idx, owner in enumerate(owners):
            if owner is not None:
                offsets.setdefault(owner, idx)
        changed = set()
        for tag, i, j, k, l in reversed(difflib.SequenceMatcher(None, match, new, autojunk=False).get_opcodes()):
            if tag == "equal":
                continue
            replacement = new[k:l]
            if i == j:
                index = selected[max(i - 1, 0)]
                pos = start + i - offsets[index]
                value = nodes[index].text
                nodes[index].text = value[:pos] + replacement + value[pos:]
                changed.add(index)
                continue
            for index in dict.fromkeys(selected[i:j]):
                value = nodes[index].text
                first = max(0, start + i - offsets[index])
                last = min(len(value), start + j - offsets[index])
                nodes[index].text = value[:first] + replacement + value[last:]
                replacement = ""
                changed.add(index)
        expected = rec["before"][:start] + new + rec["before"][end:]
        if para.text != expected:
            raise ValueError("paragraph readback differs; restoring the operation")
        rec["after"] = para.text
        rec["changed_runs"] = len(changed)
        if sh is None:
            self.touch(sid, "notes")
            for level, code, msg in facts_check(rec["before"], rec["after"], op, op.get("_ix")):
                rec["issues"].append({"level": level, "code": code, "msg": msg})
        else:
            self.touch(sid, skey(sh))
            self._after_text(rec, sh, [(p.level, p.text) for p in frame.paragraphs], op)
        return rec

    def set_bullets(self, sid, shape_spec, bullets, op):
        sl = self.slide(sid)
        sh = self.shape(sl, shape_spec or "body")
        old = shape_paras(sh)
        before = "\n".join(x["text"] for x in old)
        paras = []
        for i, b in enumerate(bullets):
            lvl = old[i]["level"] if i < len(old) else (old[-1]["level"] if old else 0)
            paras.append((lvl, b))
        self._write_paras(sh, paras)
        self.touch(sid, skey(sh))
        rec = self._rec("set_bullets", sid, shape=sh.name, before=before, after="\n".join(t for _, t in paras), reason=op.get("reason", ""), anchors=op.get("anchors", []))
        self._after_text(rec, sh, paras, op)
        return rec

    def _after_text(self, rec, sh, paras, op):
        for lvl, code, msg in facts_check(rec["before"], rec["after"], op, op.get("_ix")):
            rec["issues"].append({"level": lvl, "code": code, "msg": msg})
        w = overflow_risk(sh, paras)
        if w:
            rec["issues"].append({"level": "warn", "code": "OVERFLOW_RISK", "msg": w})
        if not op.get("reason"):
            rec["issues"].append({"level": "warn", "code": "NO_REASON", "msg": "say why this edit was made (reason:)"})

    def set_notes(self, sid, text, op):
        sl = self.slide(sid)
        before = sl.notes_slide.notes_text_frame.text if sl.has_notes_slide else ""
        sl.notes_slide.notes_text_frame.text = text
        self.touch(sid, "notes")
        rec = self._rec("set_notes", sid, shape="notes", before=before, after=text, reason=op.get("reason", ""), anchors=op.get("anchors", []))
        for lvl, code, msg in facts_check(before, text, dict(op, drop=op.get("drop", "")), op.get("_ix")):
            if code in ("NUMBER_UNSOURCED", "BAD_ANCHOR", "TERM_MISSING"):
                rec["issues"].append({"level": lvl, "code": code, "msg": msg})
        return rec

    # -- structure
    def delete_slide(self, sid, op):
        if len(self.ids) == 1:
            raise ValueError("a presentation needs at least one slide; insert a replacement first")
        i = self.idx(sid)
        lst = self.prs.slides._sldIdLst
        sld = lst[i]
        before = slide_text(self.prs.slides[i])
        self.prs.part.drop_rel(sld.rId)
        lst.remove(sld)
        self.ids.pop(i)
        self.renumber()
        self.touch(sid, None)
        return self._rec("delete_slide", sid, shape="-", before=before[:300], after="(deleted)", reason=op.get("reason", ""), anchors=[])

    def move_slide(self, sid, to=None, after=None, op=None):
        op = op or {}
        i = self.idx(sid)
        lst = self.prs.slides._sldIdLst
        el = lst[i]
        lst.remove(el)
        self.ids.pop(i)
        if after:
            j = self.idx(after) + 1
        else:
            j = max(0, min(int(to) - 1, len(self.ids)))
        lst.insert(j, el)
        self.ids.insert(j, sid)
        self.renumber()
        return self._rec("move_slide", sid, shape="-", before="position %d" % (i + 1), after="position %d" % (j + 1), reason=op.get("reason", ""), anchors=[])

    def duplicate_slide(self, sid, op):
        src = self.slide(sid)
        self.renumber()
        new = self.prs.slides.add_slide(src.slide_layout)
        copy_parts = chart_part_copier(self.prs.part.package)
        slide_parts = {src.part: new.part}
        copy_slide_content(src, new, copy_parts, slide_parts)
        if src.has_notes_slide:
            source_notes, target_notes = src.notes_slide, new.notes_slide
            slide_parts[source_notes.part] = target_notes.part
            copy_slide_content(source_notes, target_notes, copy_parts, slide_parts)
        self.new_counter += 1
        nid = "n%d" % self.new_counter
        self.ids.append(nid)
        rec = self._rec("duplicate_slide", nid, shape="-", before="copy of %s" % sid, after=slide_text(new)[:200], reason=op.get("reason", ""), anchors=[])
        self.touch(nid, None)
        if op.get("after"):
            self.move_slide(nid, after=op["after"], op=op)
        return rec

    def insert_slide(self, op, ix=None, pdf_path=None, crops_dir=None):
        """new slide from one of the DECK'S OWN layouts (title / content / two-content), title + bullets + optional figure/table of the paper"""
        import build
        import template as tpl
        from pptx.util import Emu
        tm = tpl.analyze_prs(self.prs)
        role = op.get("layout") or ("two" if (op.get("figure") or op.get("table")) and op.get("bullets") else ("title_only" if op.get("figure") or op.get("table") else "content"))
        entry = tm["roles"].get(role) or tm["roles"].get("content")
        if not entry:
            raise RuntimeError("the deck has no usable layout for a new slide")
        layout = tpl.layout_obj(self.prs, entry)
        self.renumber()
        sl = self.prs.slides.add_slide(layout)
        try:
            import build as _b
            _b.fix_inherited_geometry(sl, layout)
        except Exception:
            pass
        phs = list(sl.placeholders)
        title_ph = next((p for p in phs if shape_kind(p) == "title"), None)
        bodies = sorted([p for p in phs if shape_kind(p) == "body"], key=lambda p: (p.left or 0, p.top or 0))
        if title_ph is not None and op.get("title"):
            base = next((i["font_pt"] for L in tm["layouts"] if L["name"] == layout.name for i in L["placeholders"] if i["type"] in ("TITLE", "CENTER_TITLE")), 32.0)
            size, ok = build.fit_size([op["title"]], title_ph.width, title_ph.height, base, max(20.0, base * 0.6), 0.0)
            build._clear_tf(title_ph.text_frame)
            build._set_paragraphs(title_ph.text_frame, [op["title"]], size if size < base else None)
        bullets = op.get("bullets", [])
        media = None
        fig = op.get("figure") or op.get("table")
        if fig and len(bodies) >= 2:
            media = [bodies[1].left, bodies[1].top, bodies[1].width, bodies[1].height]
            bodies[1]._element.getparent().remove(bodies[1]._element)
        elif fig and bodies and not bullets:
            media = [bodies[0].left, bodies[0].top, bodies[0].width, bodies[0].height]
            bodies[0]._element.getparent().remove(bodies[0]._element)
            bodies = []
        elif fig and bodies:
            media = build.split_content_for_media(bodies[0])
        if bodies and bullets:
            base = next((i["font_pt"] for L in tm["layouts"] if L["name"] == layout.name for i in L["placeholders"] if i["type"] in ("BODY", "OBJECT")), 24.0)
            size, ok = build.fit_size(bullets, bodies[0].width, bodies[0].height, base, max(14.0, base * 0.6))
            build._clear_tf(bodies[0].text_frame)
            build._set_paragraphs(bodies[0].text_frame, bullets, size if size < base else None)
        elif bodies and not bullets:
            bodies[0]._element.getparent().remove(bodies[0]._element)
        rec_issues = []
        if fig and media and ix is not None and pdf_path:
            r = ix.resolve(fig)
            if r and fig.startswith("fig:"):
                f = ix.figs[fig]
                bb = build.figure_region(ix.ev, f, pdf_path)
                c = build.crop_png(pdf_path, f["page"], bb, os.path.join(crops_dir or ".", fig.replace(":", "-") + ".png")) if bb else None
                if c:
                    build._picture_in_box(sl, c["png"], media[0], media[1], media[2], media[3] - int(0.5 * 914400), "Figure " + fig, "Figure from the paper, p.%s: %s" % (f["page"], f["caption"][:160]))
                else:
                    rec_issues.append({"level": "warn", "code": "FIGURE_NOT_EXTRACTED", "msg": "%s could not be cropped from the PDF" % fig})
            elif r and fig.startswith("tab:"):
                t = ix.tabs[fig]
                rows = t.get("rows")
                if rows:
                    keep = rows[:9]
                    height = max(1, media[3] - int(0.55 * 914400))
                    build._native_table(sl, keep, media[0], media[1], media[2], min(height, int(len(keep) * 28 * 12700)), 12, "Table " + fig)
                    if len(rows) > len(keep):
                        rec_issues.append({"level": "warn", "code": "TABLE_EXCERPT", "msg": "%s displays %d of %d source rows" % (fig, len(keep), len(rows))})
                else:
                    rec_issues.append({"level": "error", "code": "TABLE_NOT_EXTRACTED", "msg": "%s has no extracted rows" % fig})
            else:
                rec_issues.append({"level": "error", "code": "BAD_FIGURE", "msg": "no such anchor %s" % fig})
        elif fig:
            rec_issues.append({"level": "error", "code": "MEDIA_NOT_PLACED", "msg": "Could not place requested %s in layout '%s' using the supplied paper" % (fig, layout.name)})
        # source line + caption + the template's footer / slide number, like every other slide of the deck
        try:
            import plan as planlib
            pseudo = {"bullets": [{"text": x, "anchors": op.get("anchors", [])} for x in bullets], "figure": ({"anchor": fig} if fig and fig.startswith("fig:") else None), "table": ({"anchor": fig} if fig and fig.startswith("tab:") else None), "qa": [], "title": op.get("title", ""), "claim": ""}
            src = build.source_line(ix, pseudo) if ix is not None and (op.get("anchors") or fig) else ""
            body_ph = next((p for p in sl.placeholders if shape_kind(p) == "body"), None)
            if src:
                src_h = int(0.3 * 914400)
                if body_ph is not None:
                    build._set_geom(body_ph, body_ph.left, body_ph.top, body_ph.width, body_ph.height - src_h)
                    build._add_textbox(sl, body_ph.left, body_ph.top + body_ph.height, body_ph.width, src_h, build.fit_one_line(src, body_ph.width, 10.0), 10, "595959", name="Source line")
                elif media:
                    build._add_textbox(sl, media[0], media[1] + media[3] - src_h, media[2], src_h, build.fit_one_line(src, media[2], 10.0), 10, "595959", name="Source line")
            if fig and media and ix is not None and fig.startswith(("fig:", "tab:")) and ix.resolve(fig):
                r = ix.resolve(fig)
                label = ("Fig. %s" if fig.startswith("fig") else "Table %s") % fig.split(":")[1]
                first = nlib.split_sentences(re.sub(r"^\s*(?:fig(?:ure)?\.?|table)\s*[\w.]+\s*[.:|\u2014-]?\s*", "", r["text"].split("\n")[0], flags=re.I))[:1]
                cap = build.shorten_to_lines("%s (p.%s). %s" % (label, r["page"], (first[0] if first else "")[:150]), media[2] / 12700.0 - 14.4, 11.0, 2)
                build._add_textbox(sl, media[0], media[1] + media[3] - int(0.55 * 914400), media[2], int(0.55 * 914400), cap, 11, "595959", italic=True, name="Caption " + fig)
            ftxt = ""
            for other in self.prs.slides:
                for shp in other.placeholders:
                    if "FOOTER" in _ph_name(shp) and shp.has_text_frame and shp.text_frame.text.strip():
                        ftxt = shp.text_frame.text.strip()
                        break
                if ftxt:
                    break
            build._clone_footer_placeholders(sl, layout, ftxt)
        except Exception as e:  # noqa: BLE001
            rec_issues.append({"level": "warn", "code": "NEW_SLIDE_EXTRAS", "msg": "source line / footer could not be added: %s" % str(e)[:100]})
        if op.get("notes"):
            sl.notes_slide.notes_text_frame.text = op["notes"]
        self.new_counter += 1
        nid = "n%d" % self.new_counter
        self.ids.append(nid)
        self.touch(nid, None)
        rec = self._rec("insert_slide", nid, shape="-", before="(new slide, layout '%s')" % layout.name, after=op.get("title", "") + " | " + " | ".join(bullets), reason=op.get("reason", ""), anchors=op.get("anchors", []))
        rec["issues"] += rec_issues
        for lvl, code, msg in facts_check("", " ".join([op.get("title", "")] + bullets), dict(op), ix):
            if code in ("NUMBER_UNSOURCED", "BAD_ANCHOR"):
                rec["issues"].append({"level": lvl, "code": code, "msg": msg})
        if not op.get("reason"):
            rec["issues"].append({"level": "warn", "code": "NO_REASON", "msg": "say why this slide was added (reason:)"})
        pos = op.get("at") or op.get("after")
        if pos:
            if str(pos).isdigit():
                self.move_slide(nid, to=pos, op=op)
            else:
                self.move_slide(nid, after=pos, op=op)
        return rec

    def replace_picture(self, sid, shape_spec, file_path, op):
        from pptx.util import Emu
        sl = self.slide(sid)
        sh = self.shape(sl, shape_spec or "picture")
        if shape_kind(sh) != "picture" or not hasattr(sh, "image"):
            raise KeyError("shape '%s' is not a picture" % sh.name)
        old_image = hashlib.sha256(sh.image.blob).hexdigest()
        L, T, W, H = sh.left, sh.top, sh.width, sh.height
        image_part, rid = sl.part.get_or_add_image_part(file_path)
        blip = sh._element.find(".//" + q("a:blip"))
        blip.set(q("r:embed"), rid)
        # Replace the visible contents of the slot. The new source can already
        # be a cropped figure panel, so it must not inherit the old source clip.
        blip.attrib.pop(q("r:link"), None)
        source_rect = sh._element.find(".//" + q("a:srcRect"))
        if source_rect is not None:
            source_rect.getparent().remove(source_rect)
        iw, ih = image_part.image.size
        sc = min(W / iw, H / ih)
        w, h = max(1, round(iw * sc)), max(1, round(ih * sc))
        sh.left, sh.top, sh.width, sh.height = Emu(int(L + (W - w) // 2)), Emu(int(T + (H - h) // 2)), Emu(w), Emu(h)
        if op.get("alt"):
            sh._element.nvPicPr.cNvPr.set("descr", op["alt"][:250])
        self.touch(sid, skey(sh))
        new_image = hashlib.sha256(image_part.blob).hexdigest()
        rec = self._rec("replace_picture", sid, shape=sh.name, shape_id=sh.shape_id,
                        before="image " + old_image, after="image " + new_image,
                        reason=op.get("reason", ""), anchors=op.get("anchors", []))
        if not op.get("reason"):
            rec["issues"].append({"level": "warn", "code": "NO_REASON", "msg": "say why the picture was replaced (reason:)"})
        return rec

    def replace_chart_data(self, sid, file_path, op):
        from pptx.enum.chart import XL_CHART_TYPE as CT
        from pptx.oxml.ns import qn

        if not re.fullmatch(r"#\d+", op["shape"]):
            raise ValueError("replace_chart_data requires an exact chart shape ID, e.g. #4")
        slide = self.slide(sid)
        matches = [sh for sh in slide.shapes if str(sh.shape_id) == op["shape"][1:]]
        if len(matches) != 1 or not matches[0].has_chart:
            raise ValueError("chart ID must identify one top-level native chart")
        sh = matches[0]
        chart = sh.chart
        record = self._rec("replace_chart_data", sid, shape=sh.name, shape_id=sh.shape_id,
                           reason=op["reason"], anchors=op["anchors"])
        native = NativeFingerprints({sl.part: slide_id for sl, slide_id in zip(self.prs.slides, self.ids)})
        old_fp = native.element(sh._element, slide.part)
        if op["expect"] != old_fp:
            record["issues"].append({"level": "error", "code": "CHART_CHANGED",
                                     "msg": "expect: must equal the current chart shape fp. Inspect the source/version first."})
            return record
        supported = {CT.COLUMN_CLUSTERED, CT.BAR_CLUSTERED, CT.LINE, CT.LINE_MARKERS}
        if len(chart.plots) != 1 or chart.chart_type not in supported or chart._chartSpace.xpath(
                ".//c:dateAx | .//c:multiLvlStrRef | .//c:errBars | .//c:trendline | .//c:dPt | .//c:dLbl"):
            raise ValueError("chart needs one simple bar, column, or line plot without per-point overrides")
        if any(rel.is_external for rel in chart.part.rels.values()):
            raise ValueError("linked chart dependencies need a separately authorized manual edit")
        if not op["reason"]:
            record["issues"].append({"level": "error", "code": "NO_REASON", "msg": "cite why the sourced series values are changing"})
            return record
        mapping = json.loads(op["series"])
        before = chart_values(chart)
        names = [s["name"] for s in before]
        if not isinstance(mapping, dict) or not names or len(names) != len(set(names)) or set(names) != set(mapping) or not all(
                isinstance(column, str) and column for column in mapping.values()):
            raise ValueError("series: must map each existing series name to a CSV column in one JSON object")
        mapping = {name: mapping[name] for name in names}
        rows = read_chart_csv(file_path, op["category"], mapping)
        axis = chart.value_axis
        low, high = axis.minimum_scale, axis.maximum_scale
        values = [val for row in rows for val in row["values"]]
        log_axis = bool(axis._element.xpath("./c:scaling/c:logBase"))
        if (low is not None and min(values) < low or high is not None and max(values) > high
                or log_axis and min(values) <= 0):
            record["issues"].append({"level": "error", "code": "CHART_AXIS_RANGE",
                                     "msg": "CSV values (%g to %g) cannot be shown on the existing axis (%s to %s%s)."
                                            % (min(values), max(values), low, high, ", logarithmic" if log_axis else "")})
            return record
        formats = [next((n.text for n in s._element.xpath(".//c:numCache/c:formatCode")), "General") or "General"
                   for s in chart.series]
        # Chart parts and embedded workbooks may be shared by even distant slides.
        # Copy both then bind the selected graphic frame to the independent chart.
        chart_part = chart_part_copier(slide.part.package)(chart.part)
        chart_ref = sh._element.find(".//" + qn("c:chart"))
        rid = chart_ref.get(q("r:id"))
        chart_ref.set(q("r:id"), slide.part.relate_to(chart_part, slide.part.rels[rid].reltype))
        if not any(node.get(q("r:id")) == rid for node in slide._element.iter()):
            slide.part.drop_rel(rid)
        chart_part.chart.replace_data(chart_update_data(rows, names, formats))
        after = chart_values(chart_part.chart)
        if after != [{"name": name, "values": [r["values"][i] for r in rows]} for i, name in enumerate(names)]:
            raise ValueError("chart XML cache did not match the CSV")
        updated_shape = self.shape(slide, op["shape"])
        self.touch(sid, skey(updated_shape))
        workbook_hash = hashlib.sha256(chart_part.chart_workbook.xlsx_part.blob).hexdigest()
        with open(file_path, "rb") as stream:
            source_hash = hashlib.sha256(stream.read()).hexdigest()
        record.update(before=str(before), after=str(after), chart_data={
            "file": op["file"], "sha256": source_hash, "category": op["category"], "series": mapping, "rows": rows,
            "previous_shape_fp": old_fp, "shape_fp": native.element(updated_shape._element, slide.part),
            "workbook_sha256": workbook_hash, "values": after, "shape_id": updated_shape.shape_id})
        if "chart_text" in op:
            index = op.get("_ix")
            if any(index is None or index.resolve(anchor) is None for anchor in op["anchors"]):
                raise ValueError("chart text update contains an unknown source anchor")
            self.update_chart_text(sid, op, record, rows, names)
        return record

    def update_chart_text(self, sid, op, record, rows, names):
        """Keep the cited slide wording in the same version as the chart edit."""
        updates = json.loads(op["chart_text"])
        if not isinstance(updates, list) or not updates:
            raise ValueError("text_updates must be a nonempty JSON array")
        by_category = {row["category"]: row for row in rows}
        applied = record["chart_data"]["text_updates"] = []
        required = ("shape", "series", "category", "match", "text")
        for item in updates:
            if not isinstance(item, dict) or not all(isinstance(item.get(key), str) and item[key].strip() for key in required):
                raise ValueError("each text update needs shape, series, category, match and text")
            if set(item) - {*required, "paragraph", "cell"}:
                raise ValueError("unrecognized text update field")
            shape = item["shape"]
            paragraph, cell = item.get("paragraph", 1), item.get("cell")
            if type(paragraph) is not int or paragraph < 1 or (
                    cell is not None and (not isinstance(cell, str) or shape == "notes")):
                raise ValueError("paragraph must be a one-based integer and cell is for a table only")
            row, series = by_category.get(item["category"]), item["series"]
            if row is None or series not in names:
                raise ValueError("select a category and series from the updated chart")
            if item["text"].count("{value}") != 1:
                raise ValueError("the new phrase must include one {value} from the selected CSV cell")
            value = row["display_values"][names.index(series)]
            if not nlib.NUM_RE.fullmatch(value):
                value = repr(row["values"][names.index(series)])
            replacement = item["text"].replace("{value}", value)
            edit = dict(op, shape=shape, paragraph=str(paragraph), cell=cell, match=item["match"],
                        replacement=replacement, _verified_text=value)
            rev = self.revise_notes_phrase(sid, edit) if shape == "notes" else self.revise_phrase(sid, edit)
            record["issues"].extend(rev["issues"])
            applied.append({"shape_id": rev["shape_id"], "paragraph": paragraph, "cell": cell,
                            "before": rev["before"], "after": rev["after"], "phrase": replacement,
                            "category": row["category"], "series": series, "csv_line": row["line"],
                            "column": record["chart_data"]["series"][series], "value": value})
            if any(issue["level"] == "error" for issue in rev["issues"]):
                break

    def save(self, path):
        self.renumber()
        self.prs.save(path)


# ------------------------------------------------------------------------------------------------ preservation
class PageScope:
    """Page references use source IDs. Explicit locks also preserve page positions."""

    def __init__(self, constraints, start):
        self.positions = {slide["id"]: slide["n"] for slide in start["slides"]}
        self.errors = []
        restrictions = {}
        for key in ("locked_pages", "editable_pages", "layout_revision_pages"):
            if key not in constraints:
                continue
            values = constraints[key]
            if type(values) is not list:
                self.errors.append("%s must be a list of original page numbers or stable IDs" % key)
                continue
            restrictions[key] = set()
            for value in values:
                if type(value) is int or (isinstance(value, str) and value.isdecimal()):
                    value = "s" + str(value)
                if not isinstance(value, str) or value not in self.positions:
                    self.errors.append("%s contains an invalid original page: %r" % (key, value))
                    continue
                restrictions[key].add(value)
        self.locked = restrictions.get("locked_pages", set())
        editable = set(self.positions)
        for key in ("editable_pages", "layout_revision_pages"):
            if key in restrictions:
                editable.intersection_update(restrictions[key])
        self.protected = self.locked | (set(self.positions) - editable)

    def rejection(self, op):
        if op["op"] == "abandon":
            return None
        if self.errors:
            return {"level": "error", "code": "INVALID_PAGE_SCOPE", "msg": "; ".join(self.errors)}
        if op["op"] in {"duplicate_slide", "insert_slide"}:
            return None  # these add a page, and the fixed slots are checked after insertion
        if op["slide"] in self.protected:
            return {"level": "error", "code": "PAGE_PROTECTED",
                    "msg": "%s is outside the authorized edit scope" % op["slide"]}
        return None

    def shifted_locked_pages(self, ids):
        return [sid for sid in self.positions if sid in self.locked and
                (self.positions[sid] > len(ids) or ids[self.positions[sid] - 1] != sid)]

    def audit(self, start, now):
        after = {slide["id"]: slide for slide in now["slides"]}
        violations = ["%s was deleted or its native content changed" % slide["id"]
                      for slide in start["slides"] if slide["id"] in self.protected and
                      after.get(slide["id"], {}).get("fp") != slide["fp"]]
        violations.extend("%s changed its locked position" % sid for sid in self.shifted_locked_pages(list(after)))
        return self.errors + violations


def source_preservation(start, now, touched, deleted):
    """Check unchanged native objects and their referenced parts against the source."""
    by_now = {s["id"]: s for s in now["slides"]}
    viol, same_slides, same_shapes, checked_shapes = [], 0, 0, 0
    if (start["slide_w"], start["slide_h"]) != (now["slide_w"], now["slide_h"]):
        viol.append("presentation canvas dimensions changed")
    for s in start["slides"]:
        cur = by_now.get(s["id"])
        if cur is None:
            if s["id"] not in deleted:
                viol.append("slide %s disappeared without a delete_slide op" % s["id"])
            continue
        t = touched.get(s["id"])
        if t is None:
            if cur["fp"] == s["fp"]:
                same_slides += 1
            else:
                viol.append("slide %s changed but no op touched it" % s["id"])
            continue
        if None in t:
            continue
        if s.get("layout_fp") != cur.get("layout_fp") or s.get("shell_fp") != cur.get("shell_fp"):
            viol.append("slide %s: inherited layout or slide properties changed" % s["id"])
        by_sh = {x["key"]: x for x in cur["shapes"]}
        before_keys = [sh["key"] for sh in s["shapes"]]
        if list(by_sh) != before_keys:
            viol.append("slide %s: source shape membership or stacking order changed" % s["id"])
        for sh in s["shapes"]:
            if sh["key"] in t:
                continue
            checked_shapes += 1
            c = by_sh.get(sh["key"])
            if c is None:
                viol.append("slide %s: shape '%s' (untouched) is gone" % (s["id"], sh["name"]))
            elif c["fp"] == sh["fp"]:
                same_shapes += 1
            else:
                viol.append("slide %s: shape '%s' changed but was not edited" % (s["id"], sh["name"]))
        if "notes" not in t and cur["notes_fp"] != s["notes_fp"]:
            viol.append("slide %s: notes changed but were not edited" % s["id"])
    return {"violations": viol, "untouched_slides_identical": same_slides, "untouched_shapes_identical": same_shapes, "untouched_shapes_checked": checked_shapes}


def text_diff(a_snap, b_snap):
    """per-slide before/after text between two decks (slides matched by id)"""
    a = {s["id"]: s for s in a_snap["slides"]}
    b = {s["id"]: s for s in b_snap["slides"]}
    rows = []
    order_b = [s["id"] for s in b_snap["slides"]]
    for sid in [s["id"] for s in a_snap["slides"]]:
        if sid not in b:
            rows.append({"id": sid, "change": "deleted", "before": slide_text_of(a[sid]), "after": ""})
        elif a[sid]["fp"] != b[sid]["fp"]:
            rows.append({"id": sid, "change": "edited", "before": slide_text_of(a[sid]), "after": slide_text_of(b[sid]), "notes_changed": a[sid]["notes"] != b[sid]["notes"]})
    for sid in order_b:
        if sid not in a:
            rows.append({"id": sid, "change": "new", "before": "", "after": slide_text_of(b[sid])})
    pos_a = [s["id"] for s in a_snap["slides"] if s["id"] in b]
    pos_b = [i for i in order_b if i in a]
    if pos_a != pos_b:
        rows.append({"id": "(order)", "change": "reordered", "before": " ".join(pos_a), "after": " ".join(pos_b)})
    return rows


def slide_text_of(s):
    items = []
    for sh in s["shapes"]:
        if sh["kind"] in ("title", "subtitle", "body", "text"):
            items.extend(p["text"] for p in sh["paras"] if p["text"].strip())
        elif sh["kind"] == "table":
            items.extend(" | ".join(row) for row in sh["cells"])
        elif sh["kind"] == "chart":
            items.extend("%s: %s" % (s["name"], s["values"]) for s in sh.get("chart_values", []))
    return " / ".join(items)
