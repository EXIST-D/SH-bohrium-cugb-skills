"""deck - read and EDIT an existing .pptx without disturbing what you do not touch.

inspect(path)      slides -> shapes (kind, text paragraphs, geometry, fingerprint of the XML), notes, layout
Editor             ops that keep the deck's own master / layouts / formatting: set_title, set_text, set_bullets, set_notes, delete_slide, move_slide,
                   duplicate_slide, insert_slide, replace_picture; every op returns a record (before / after / reason / anchors / fact checks)
source_preservation(start, now, touched)   slides and shapes nobody asked to change must be byte-identical (canonical XML hash)
Needs python-pptx + lxml. Nothing here calls a model.
"""
from __future__ import annotations

import copy
import difflib
import hashlib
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


def fp(el):
    from lxml import etree
    return hashlib.sha256(etree.tostring(el, method="c14n")).hexdigest()[:16]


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


def inspect_slide(sl, n, sid):
    from template import effective_box
    shapes = []
    for sh in sl.shapes:
        kind = shape_kind(sh)
        geom = None
        try:
            geom = [int(v) for v in effective_box(sl, sh)]
        except Exception:
            pass
        d = {"id": sh.shape_id, "key": skey(sh), "name": sh.name, "kind": kind, "paras": shape_paras(sh), "geom": geom, "fp": fp(sh._element)}
        if kind == "table":
            d["cells"] = [[c.text for c in r.cells] for r in sh.table.rows]
        if kind == "picture":
            try:
                d["image_sha"] = hashlib.sha256(sh.image.blob).hexdigest()[:12]
            except Exception:
                pass
        shapes.append(d)
    notes = sl.notes_slide.notes_text_frame.text if sl.has_notes_slide else ""
    title = next((x["paras"][0]["text"] for x in shapes if x["kind"] == "title" and x["paras"]), "")
    return {"n": n, "id": sid, "layout": sl.slide_layout.name, "title": title, "shapes": shapes, "notes": notes, "notes_fp": fp(sl.notes_slide._element) if sl.has_notes_slide else None,
            "fp": hashlib.sha256(("".join(s["fp"] for s in shapes) + (notes or "")).encode()).hexdigest()[:16]}


def inspect(path, ids=None):
    from pptx import Presentation
    prs = Presentation(path)
    ids = ids or ["s%d" % (i + 1) for i in range(len(prs.slides))]
    slides = [inspect_slide(sl, i + 1, ids[i]) for i, sl in enumerate(prs.slides)]
    return {"file": os.path.basename(path), "slide_w": int(prs.slide_width), "slide_h": int(prs.slide_height), "n_masters": len(prs.slide_masters), "layouts": [l.name for l in prs.slide_layouts],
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
        pool = ""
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
        self.new_counter = sum(1 for i in self.ids if i.startswith("n"))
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
        kinds = {"title": ("title",), "body": ("body", "text"), "subtitle": ("subtitle",), "picture": ("picture",), "table": ("table",)}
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
        number = op.get("paragraph") or "1"
        if not re.fullmatch(r"[1-9]\d*", number) or int(number) > len(frame.paragraphs):
            raise ValueError("paragraph is a one-based index within the target frame")
        para = frame.paragraphs[int(number) - 1]
        match, new = op.get("match"), op.get("replacement")
        if not match or new is None or any(c in new for c in "\n\r\v"):
            raise ValueError("supply match and text for a single paragraph")
        rec = self._rec("revise_phrase", sid, shape=sh.name, shape_id=sh.shape_id,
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
        for sh in list(new.shapes):
            sh._element.getparent().remove(sh._element)
        for sh in src.shapes:
            el = copy.deepcopy(sh._element)
            for blip in el.iter(q("a:blip")):
                rid = blip.get(q("r:embed"))
                if rid:
                    part = src.part.related_part(rid)
                    blip.set(q("r:embed"), new.part.relate_to(part, "http://schemas.openxmlformats.org/officeDocument/2006/relationships/image"))
            new.shapes._spTree.append(el)
        if src.has_notes_slide:
            new.notes_slide.notes_text_frame.text = src.notes_slide.notes_text_frame.text
        self.new_counter += 1
        nid = "n%d" % self.new_counter
        self.ids.append(nid)
        rec = self._rec("duplicate_slide", nid, shape="-", before="copy of %s" % sid, after=slide_text(new)[:200], reason=op.get("reason", ""), anchors=[])
        self.touch(nid, None)
        if any(shape_kind(sh) == "chart" for sh in src.shapes):
            rec["issues"].append({"level": "warn", "code": "CHART_NOT_COPIED", "msg": "the slide has a chart: charts are not duplicated"})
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
        from PIL import Image
        sl = self.slide(sid)
        sh = self.shape(sl, shape_spec or "picture")
        if shape_kind(sh) != "picture":
            raise KeyError("shape '%s' is not a picture" % sh.name)
        before = "image %s" % hashlib.sha256(sh.image.blob).hexdigest()[:12]
        L, T, W, H = sh.left, sh.top, sh.width, sh.height
        image_part, rid = sl.part.get_or_add_image_part(file_path)
        blip = sh._element.find(".//" + q("a:blip"))
        blip.set(q("r:embed"), rid)
        with Image.open(file_path) as im:
            iw, ih = im.size
        sc = min(W / iw, H / ih)
        w, h = int(iw * sc), int(ih * sc)
        sh.left, sh.top, sh.width, sh.height = Emu(int(L + (W - w) // 2)), Emu(int(T + (H - h) // 2)), Emu(w), Emu(h)
        if op.get("alt"):
            sh._element.nvPicPr.cNvPr.set("descr", op["alt"][:250])
        self.touch(sid, skey(sh))
        rec = self._rec("replace_picture", sid, shape=sh.name, before=before, after="image %s" % hashlib.sha256(open(file_path, "rb").read()).hexdigest()[:12], reason=op.get("reason", ""), anchors=op.get("anchors", []))
        if not op.get("reason"):
            rec["issues"].append({"level": "warn", "code": "NO_REASON", "msg": "say why the picture was replaced (reason:)"})
        return rec

    def save(self, path):
        self.renumber()
        self.prs.save(path)


# ------------------------------------------------------------------------------------------------ preservation
def source_preservation(start, now, touched, deleted):
    """slides / shapes that no op touched must have the same canonical XML as in the starting deck"""
    by_now = {s["id"]: s for s in now["slides"]}
    viol, same_slides, same_shapes, checked_shapes = [], 0, 0, 0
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
        by_sh = {x["key"]: x for x in cur["shapes"]}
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
        if "notes" not in t and s["notes_fp"] and cur["notes_fp"] != s["notes_fp"]:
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
    return " / ".join(items)
