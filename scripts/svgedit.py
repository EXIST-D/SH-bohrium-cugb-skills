"""svgedit - edit an existing SVG in place and prove everything else was left alone.

An SVG that comes with the task is the *source*: it is never redrawn.  Operations change single elements; every other element keeps its exact markup (checked by hash).
ops:  set_text | set_attr | recolor | move | delete | add_text            targets: an element id, or a locator like text[3] (3rd <text>, 1-based, document order)
Numbers in new text must already be in the old text of that element or in a cited source anchor (an edit may not invent data).
Export: PDF and PNG through pymupdf's SVG reader (dashes may be dropped and tspans misplaced by that renderer: it says so in the record).
"""
from __future__ import annotations

import copy
import hashlib
import os
import re

from lxml import etree

import nlib

NS = {"svg": "http://www.w3.org/2000/svg"}
SVGNS = "{http://www.w3.org/2000/svg}"
DRAWN = ("rect", "line", "polyline", "polygon", "circle", "ellipse", "path", "text", "image", "g", "use")


def load(path):
    parser = etree.XMLParser(remove_blank_text=False, resolve_entities=False, huge_tree=False)
    return etree.parse(path, parser)


def local(el):
    return etree.QName(el).localname if isinstance(el.tag, str) else ""


def elements(tree):
    """list of (locator, element) for every drawn element in document order; locator = id or tag[n]"""
    root = tree.getroot()
    counts = {}
    out = []
    for el in root.iter():
        t = local(el)
        if t not in DRAWN:
            continue
        counts[t] = counts.get(t, 0) + 1
        out.append((el.get("id") or "%s[%d]" % (t, counts[t]), el))
    return out


def el_text(el):
    return "".join(el.itertext()).strip() if local(el) in ("text", "tspan") else ""


def find(tree, target):
    for loc, el in elements(tree):
        if loc == target or el.get("id") == target:
            return el
    return None


def h(el):
    return hashlib.sha1(etree.tostring(el, method="c14n")).hexdigest()[:12]


def inventory(tree):
    rows = []
    for loc, el in elements(tree):
        t = local(el)
        rows.append({"loc": loc, "tag": t, "text": el_text(el) if t == "text" else "", "fill": el.get("fill"), "stroke": el.get("stroke"), "src": el.get("data-src"), "hash": h(el)})
    return rows


def stats(tree):
    inv = inventory(tree)
    texts = [r for r in inv if r["tag"] == "text"]
    root = tree.getroot()
    return {"elements": len(inv), "texts": len(texts), "paths": sum(1 for r in inv if r["tag"] == "path"), "images": sum(1 for r in inv if r["tag"] == "image"),
            "groups": sum(1 for r in inv if r["tag"] == "g"), "size": [root.get("width"), root.get("height")], "viewBox": root.get("viewBox"), "with_data_src": sum(1 for r in inv if r["src"])}


def diff(before, after):
    """element-level diff by locator: unchanged / changed / added / removed (children included in the hash of their parents)"""
    b = {r["loc"]: r for r in inventory(before)}
    a = {r["loc"]: r for r in inventory(after)}
    changed = sorted(k for k in a if k in b and a[k]["hash"] != b[k]["hash"])
    added = sorted(k for k in a if k not in b)
    removed = sorted(k for k in b if k not in a)
    same = sum(1 for k in a if k in b and a[k]["hash"] == b[k]["hash"])
    # leaf-level view: containers change when a child changes, so count only leaves for the preserved fraction
    leaf = lambda d: {k: v for k, v in d.items() if v["tag"] != "g"}
    lb, la = leaf(b), leaf(a)
    leaf_same = sum(1 for k in la if k in lb and la[k]["hash"] == lb[k]["hash"])
    return {"unchanged": same, "changed": changed, "added": added, "removed": removed, "leaf_total_before": len(lb), "leaf_unchanged": leaf_same,
            "preserved_fraction": round(leaf_same / float(len(lb)), 4) if lb else 1.0}


def parse_ops(blocks):
    ops = []
    for b in blocks:
        if b["kind"] != "edit":
            continue
        f = {}
        for k, v in b["fields"]:
            f[k] = v
        f["id"] = b["id"] or "e%d" % (len(ops) + 1)
        ops.append(f)
    return ops


def facts_check(old, new, anchors, index):
    """numbers of the new text must be in the old text or in a cited anchor"""
    ev = set(nlib.numbers_ev(old))
    for a in anchors or []:
        r = index.resolve(a) if index else None
        if r:
            ev |= set(nlib.numbers_ev(r["text"]))
    new_nums = [nlib.norm_num(m.group(0)) for m in re.finditer(r"(?<![A-Za-z0-9_.\-])\d+(?:[.,]\d+)?(?![A-Za-z0-9_\-])", new)]
    return [n for n in new_nums if n not in ev]


def apply_op(tree, op, index=None):
    """-> (ok, message).  Never leaves a half-applied change: the element is modified only after every check passed."""
    kind = (op.get("op") or "").lower()
    if not op.get("reason"):
        return False, "refused: every edit needs a `reason:`"
    anchors = re.findall(r"@([\w:.\-#]+)", op.get("source", ""))
    for a in anchors:
        if index and not index.resolve(a):
            return False, "refused: anchor '%s' does not exist" % a
    if kind == "add_text":
        parent = find(tree, op.get("parent")) if op.get("parent") else tree.getroot()
        if parent is None:
            return False, "refused: parent '%s' not found" % op.get("parent")
        txt = op.get("text", "")
        bad = facts_check("", txt, anchors, index)
        if bad:
            return False, "refused: number(s) %s are not in a cited source: add `source: @anchor`" % ", ".join(bad)
        el = etree.SubElement(parent, SVGNS + "text")
        el.set("id", op.get("new_id") or "added-%s" % op["id"])
        for k, v in (("x", op.get("x", "0")), ("y", op.get("y", "0")), ("font-size", op.get("size", "14")), ("fill", op.get("fill", "#111111"))):
            el.set(k, str(v))
        el.set("data-added-by", op["id"])
        if anchors:
            el.set("data-src", " ".join("@" + a for a in anchors))
        el.text = txt
        return True, "added text %s" % el.get("id")
    if kind == "recolor":
        old, new = op.get("from", "").lower(), op.get("to", "")
        if not re.fullmatch(r"#[0-9a-fA-F]{3,8}", new):
            return False, "refused: `to:` must be a hex colour"
        n = 0
        for _, e in elements(tree):
            for a in ("fill", "stroke"):
                if (e.get(a) or "").lower() == old:
                    e.set(a, new)
                    n += 1
        if not n:
            return False, "refused: colour %s is not used" % old
        return True, "recoloured %d attribute(s) %s -> %s" % (n, old, new)
    el = find(tree, op.get("target", ""))
    if el is None:
        return False, "refused: target '%s' not found (use `inventory` to list locators)" % op.get("target")
    if kind == "set_marker":
        quote = op.get("quote", "").strip()
        if not quote or not index or not any(quote in (index.resolve(a) or {}).get("text", "") for a in anchors):
            return False, "refused: quote the exact source clause authorizing this endpoint change"
        end = op.get("end", "end")
        old, new = (op.get(k, "").removeprefix("#") for k in ("old", "new"))
        if end not in ("start", "end") or old == new:
            return False, "refused: identify the changed end and two different marker IDs"
        for label in (old, new):
            defs = tree.xpath("//*[@id=$label]", label=label)
            if len(defs) != 1 or local(defs[0]) != "marker":
                return False, "refused: expected a unique local marker definition for " + label
        key = "marker-" + end
        pair = [op.get("target"), op.get("legend_target")]
        if not all(pair) or pair[0] == pair[1]:
            return False, "refused: identify both the edge and its matching legend sample"
        if tree.xpath("//processing-instruction('xml-stylesheet')") or any("marker" in "".join(s.itertext()).lower() or "@import" in "".join(s.itertext()).lower() for s in tree.xpath("//*[local-name()='style']")):
            return False, "refused: resolve stylesheet marker overrides first"
        elements_to_edit = []
        for label in pair:
            matches = tree.xpath("//*[@id=$label]", label=label)
            if len(matches) != 1 or local(matches[0]) not in ("line", "polyline", "path"):
                return False, "refused: expected a unique editable path or line for " + label
            node = matches[0]
            if any(local(parent) in ("defs", "symbol", "marker", "clipPath", "mask", "pattern") for parent in node.iterancestors()) or tree.xpath("//*[@*[local-name()='href']=$ref]", ref="#" + label):
                return False, "refused: modifying a shared definition would change other uses"
            if "marker" in node.get("style", "").lower() or node.get(key, "").strip() != "url(#%s)" % old:
                return False, "refused: existing marker on %s does not match the requested local attribute" % label
            elements_to_edit.append(node)
        for node in elements_to_edit:
            node.set(key, "url(#%s)" % new)
        return True, "%s and legend %s: %s %s -> %s; evidence: %s" % (*pair, key, old, new, quote)
    if kind == "replace_text":
        if local(el) != "text" or any(local(c) != "tspan" for c in el.iterdescendants()):
            return False, "select one SVG text element containing plain text or tspans"
        old, new = op.get("old", ""), op.get("text", "")
        runs = list(el.xpath(".//text()"))
        label = "".join(runs)
        start = label.find(old)
        if not old or start < 0 or label.find(old, start + 1) >= 0:
            return False, "old text must match exactly once in the selected label"
        if facts_check(old, new, anchors, index):
            return False, "replacement number needs a supporting source anchor"
        end = start + len(old)
        cursor = 0
        for run in runs:
            stop = cursor + len(run)
            if cursor < end and start < stop:
                prefix = run[:max(0, start - cursor)]
                suffix = run[max(0, end - cursor):]
                value = prefix + (new if cursor <= start < stop else "") + suffix
                setattr(run.getparent(), "tail" if run.is_tail else "text", value)
            cursor = stop
        el.set("data-edited-by", op["id"])
        return True, "replaced one matching substring; surrounding positioned and styled spans preserved"
    if kind == "set_text":
        kids = [c for c in el if local(c) == "text"] if local(el) == "g" else []
        if local(el) != "text" and not kids:
            return False, "refused: %s is a <%s> without text" % (op.get("target"), local(el))
        new = op.get("text", "")
        old = "".join(el_text(k) for k in kids) if kids else el_text(el)
        bad = facts_check(old, new, anchors, index)
        if bad:
            return False, "refused: number(s) %s are in neither the old text nor a cited source" % ", ".join(bad)
        if kids:  # our own text groups: one run per styled piece; the first keeps the position
            kids[0].text = new
            for t in kids[1:]:
                el.remove(t)
            if el.get("data-label") is not None:
                el.set("data-label", new)
            el.set("data-edited-by", op["id"])
            return True, "text of %s: '%s' -> '%s' (position of the first run kept: re-centre with a move if the width changed)" % (op["target"], old[:40], new[:40])
        tspans = [c for c in el if local(c) == "tspan"]
        if tspans:
            tspans[0].text = new
            for t in tspans[1:]:
                el.remove(t)
            el.text = None
        else:
            el.text = new
        el.set("data-edited-by", op["id"])
        return True, "text of %s: '%s' -> '%s'" % (op["target"], old[:40], new[:40])
    if kind == "set_attr":
        name = op.get("name")
        if not name or name.startswith("on") or name in ("href", "xlink:href"):
            return False, "refused: attribute '%s' may not be set" % name
        el.set(name, op.get("value", ""))
        el.set("data-edited-by", op["id"])
        return True, "%s@%s = %s" % (op["target"], name, op.get("value"))
    if kind == "move":
        dx, dy = float(op.get("dx", 0)), float(op.get("dy", 0))
        tr = el.get("transform", "")
        el.set("transform", (tr + " " if tr else "") + "translate(%g %g)" % (dx, dy))
        el.set("data-edited-by", op["id"])
        return True, "moved %s by (%g, %g)" % (op["target"], dx, dy)
    if kind == "delete":
        par = el.getparent()
        if par is None:
            return False, "refused: cannot delete the root"
        par.remove(el)
        return True, "deleted %s" % op["target"]
    return False, "refused: unknown op '%s' (set_text, set_attr, recolor, move, delete, add_text)" % kind


def save(tree, path):
    tree.write(path, xml_declaration=True, encoding="UTF-8")


def _soffice():
    import glob
    import shutil
    ov = os.environ.get("FIGCTL_SOFFICE")
    if ov:
        return None if ov.lower() == "none" else (ov if os.path.exists(ov) else None)
    for c in ("soffice", "libreoffice", "/Applications/LibreOffice.app/Contents/MacOS/soffice", os.path.expanduser("~/Applications/LibreOffice.app/Contents/MacOS/soffice")):
        p = shutil.which(c) if os.sep not in c else (c if os.path.exists(c) else None)
        if p:
            return p
    for g in glob.glob("/opt/libreoffice*/program/soffice"):
        return g
    return None


def _to_pdf_external(svg_path, out_pdf):
    """first of rsvg-convert, inkscape, soffice that works -> (renderer name, note) or None"""
    import shutil
    import subprocess
    import tempfile
    from pathlib import Path
    rs = shutil.which("rsvg-convert")
    if rs:
        r = subprocess.run([rs, "-f", "pdf", "-o", out_pdf, svg_path], capture_output=True, text=True, timeout=60)
        if r.returncode == 0 and os.path.exists(out_pdf):
            return "rsvg-convert", None
    ik = shutil.which("inkscape")
    if ik:
        r = subprocess.run([ik, svg_path, "--export-type=pdf", "--export-filename=" + out_pdf], capture_output=True, text=True, timeout=90)
        if r.returncode == 0 and os.path.exists(out_pdf):
            return "inkscape", None
    try:
        from vl_convert import svg_to_pdf
        source = Path(svg_path).read_text(encoding="utf-8-sig")
        if not re.search(r'(?:href|src)\s*=\s*["\x27](?!data:|#)', source, re.I):
            pdf = svg_to_pdf(source)
            if pdf.startswith(b"%PDF"):
                Path(out_pdf).write_bytes(pdf)
                return "vl-convert (resvg/svg2pdf)", None
    except (ImportError, OSError, ValueError, RuntimeError):
        pass
    so = _soffice()
    if so:
        tmp = tempfile.mkdtemp(prefix="figctl_lo_")
        try:
            r = subprocess.run([so, "-env:UserInstallation=" + Path(tmp).resolve().as_uri(), "--headless", "--norestore", "--nolockcheck", "--convert-to", "pdf", "--outdir", tmp, svg_path], capture_output=True, timeout=75)
            cand = os.path.join(tmp, os.path.splitext(os.path.basename(svg_path))[0] + ".pdf")
            if r.returncode == 0 and os.path.exists(cand):
                shutil.copy(cand, out_pdf)
                return "LibreOffice Draw (soffice)", None
        except Exception:
            pass
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
    return None


def export(svg_path, out_pdf, out_png, dpi=300):
    import pymupdf
    ext = _to_pdf_external(svg_path, out_pdf)
    if ext:
        renderer, caveat = ext[0], "check the PNG against the SVG in a browser: %s re-lays out text and may shift multi-run labels" % ext[0]
    else:
        doc = pymupdf.open(svg_path)
        open(out_pdf, "wb").write(doc.convert_to_pdf())
        renderer = "pymupdf (SVG reader)"
        caveat = "no rsvg-convert / inkscape / LibreOffice found: pymupdf's SVG reader drew the export; it replaces fonts by Times, may drop dash patterns and misplace multi-run text - compare the PNG with the SVG in a browser before submitting"
    d2 = pymupdf.open(out_pdf)
    pix = d2[0].get_pixmap(dpi=dpi)
    pix.save(out_png)
    fonts = sorted({f[3] for f in d2[0].get_fonts()})
    return {"renderer": renderer, "pdf_fonts": fonts, "size_px": [pix.width, pix.height], "caveat": caveat, "fonts_substituted": any(f.startswith("Times") for f in fonts) and renderer.startswith("pymupdf")}
