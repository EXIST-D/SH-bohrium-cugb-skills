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


def load_edit_svg(path):
    """Read an editable SVG before changing its current deliverable."""
    try:
        tree = load(path)
    except etree.XMLSyntaxError as error:
        raise ValueError("the working SVG cannot be parsed") from error
    if tree.getroot().tag != SVGNS + "svg":
        raise ValueError("the working file does not have an SVG root")
    return tree


def local(el):
    return etree.QName(el).localname if isinstance(el.tag, str) else ""


def uses_markers(tree):
    """Recognize SVG presentation attributes and marker declarations in inline or embedded CSS."""
    properties = ("marker", "marker-start", "marker-mid", "marker-end")
    declaration = re.compile(r"(?:^|[;{])\s*marker(?:-start|-mid|-end)?\s*:\s*(?:url|var)\s*\(", re.I)
    for el in tree.getroot().iter():
        if not isinstance(el.tag, str):
            continue
        if any(el.get(key, "").strip().lower().startswith(("url(", "var(")) for key in properties):
            return True
        css = "".join(el.itertext()) if local(el) == "style" else el.get("style", "")
        if declaration.search(re.sub(r"/\*.*?\*/", "", css, flags=re.S)):
            return True
    return False


def uses_css_paint(tree):
    return any(local(el) == "style" or re.search(r"(?:^|;)\s*(?:fill|stroke)\s*:", el.get("style",""), re.I)
               for el in tree.getroot().iter() if isinstance(el.tag,str))


def _inline_paint(el, key):
    """Resolve literal presentation and inline properties when Chromium is unavailable."""
    for current in (el, *el.iterancestors()):
        matches = re.findall(r"(?:^|;)\s*"+key+r"\s*:\s*([^;]+)",current.get("style",""),re.I)
        strong = [v for v in matches if re.search(r"!\s*important\s*$",v,re.I)]
        value = (strong or matches or [current.get(key,"")])[-1]
        value = re.sub(r"!\s*important\s*$","",value,flags=re.I).strip().lower()
        if value and value != "inherit":
            return value
    return "#000000" if key == "fill" else "none"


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


def protected_ids(*records):
    """Combine stable IDs protected by the case and the SVG workorder."""
    ids = []
    for record in records:
        if not isinstance(record, dict) or "protected_ids" not in record:
            continue
        values = record["protected_ids"]
        if not isinstance(values, list) or not all(isinstance(value, str) and value.strip() for value in values):
            raise ValueError("protected_ids must list explicit SVG element IDs")
        ids.extend(values)
    return list(dict.fromkeys(ids))


LOCAL_REFERENCE = re.compile(r"""url\(\s*['"]?#([^\s'"()]+)['"]?\s*\)""")
XLINK_HREF = "{http://www.w3.org/1999/xlink}href"


def protected_hashes(tree, ids):
    """Snapshot protected subtrees, inherited attributes, and local SVG references."""
    def describe(node):
        ancestors = tuple((el.tag, tuple(sorted(el.attrib.items()))) for el in node.iterancestors())
        return h(node), ancestors

    if not ids:
        return {}
    by_id = {}
    styles = []
    for node in tree.getroot().iter():
        if node.get("id"):
            by_id.setdefault(node.get("id"), []).append(node)
        if local(node) in ("style", "defs"):
            styles.append(h(node))
    shared = tuple(styles)
    protected = {}
    for key in ids:
        matches = by_id.get(key, [])
        if len(matches) != 1:
            raise ValueError("protected SVG object '%s' is missing or its ID is ambiguous" % key)
        root = matches[0]
        dependencies = {}
        pending = [root]
        while pending:
            node = pending.pop()
            for child in (*node.iter(), *node.iterancestors()):
                ref = child.get("href") or child.get(XLINK_HREF) or ""
                targets = [ref[1:]] if ref.startswith("#") else []
                for value in child.attrib.values():
                    targets.extend(LOCAL_REFERENCE.findall(value))
                for target in targets:
                    if target in dependencies:
                        continue
                    linked = by_id.get(target, [])
                    dependencies[target] = tuple(describe(el) for el in linked)
                    pending.extend(linked)
        protected[key] = describe(root), shared, dependencies
    return protected


def check_protected(tree, baseline):
    after = protected_hashes(tree, baseline)
    changed = [key for key in baseline if baseline[key] != after[key]]
    if changed:
        raise ValueError("protected SVG object(s) would change: " + ", ".join(changed))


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
        if not old:
            return False, "refused: specify the current colour in `from:`"
        if not re.fullmatch(r"#(?:[0-9a-fA-F]{3,4}|[0-9a-fA-F]{6}|[0-9a-fA-F]{8})", new):
            return False, "refused: `to:` must be a hex colour"
        scope = tree.getroot()
        if "target" in op:
            scope = find(tree, op["target"]) if op["target"] else None
            if scope is None:
                return False, "refused: selected colour target not found"
        styled = uses_css_paint(tree)
        computed = None
        if styled:
            try:
                from svg_browser import paint_matches
                els = [e for e in tree.getroot().iter() if isinstance(e.tag,str)]
                matches = paint_matches(tree,old)
                if len(matches) != len(els):
                    return False, "browser and XML element inventories differ"
                computed = dict(zip(els,matches))
            except (ImportError,OSError):
                if any(local(el) == "style" for el in tree.getroot().iter()):
                    return False, "embedded stylesheet needs Chromium to check the effective old colour"
            except ValueError as error:
                return False, str(error)
        updates = []
        for e in scope.iter():
            if local(e) not in (*DRAWN, "tspan") or local(e) in ("g","image"):
                continue
            if any(local(ancestor) in ("defs","marker","pattern","clipPath","mask","symbol") for ancestor in e.iterancestors()):
                continue
            keys = computed[e] if computed is not None else [k for k in ("fill","stroke") if _inline_paint(e,k) == old]
            updates.extend((e,k) for k in keys if not (local(e)=="line" and k=="fill"))
        if not updates:
            return False, "refused: colour %s is not used" % old
        for el, key in updates:
            el.set(key,new)
            if styled:
                # A local override keeps shared stylesheet rules and their other users intact.
                el.set("style",el.get("style","").rstrip(";")+";"+key+":"+new+" !important")
        return True, "recoloured %d paint value(s) %s -> %s" % (len(updates), old, new)
    el = find(tree, op.get("target", ""))
    if el is None:
        return False, "refused: target '%s' not found (use `inventory` to list locators)" % op.get("target")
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
        if "old" in op and el.get(name or "") != op["old"]:
            return False, "stale attribute: expected old value does not match the selected element"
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
    so = _soffice()
    if so:
        tmp = tempfile.mkdtemp(prefix="figctl_lo_")
        try:
            r = subprocess.run([so, "--headless", "--norestore", "--nolockcheck", "-env:UserInstallation=file://" + tmp, "--convert-to", "pdf", "--outdir", tmp, svg_path], capture_output=True, text=True, timeout=150)
            cand = os.path.join(tmp, os.path.splitext(os.path.basename(svg_path))[0] + ".pdf")
            if r.returncode == 0 and os.path.exists(cand):
                shutil.copy(cand, out_pdf)
                return "LibreOffice Draw (soffice)", None
        except Exception:
            pass
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
    return None


def export(svg_path, out_pdf, out_png, dpi=300, plan_width=None, browser=False):
    import pymupdf
    ext, browser_note = None, ""
    if browser:
        try:
            import svg_browser
            svg_browser.print_pdf(load(svg_path), out_pdf, plan_width)
            ext = ("Chromium", None)
        except Exception as err:
            browser_note = "Chromium unavailable (%s). " % type(err).__name__
    if not ext:
        ext = _to_pdf_external(svg_path, out_pdf)
    if browser and not ext:
        try:
            import cairosvg
            cairosvg.svg2pdf(url=svg_path, write_to=out_pdf)
            ext = ("CairoSVG", None)
        except (ImportError, OSError, ValueError):
            pass
    if ext:
        renderer = ext[0]
        caveat = ("Browser-printed vector PDF. PNG derived from the same page." if renderer == "Chromium"
                  else "Check text and markers after conversion with " + renderer)
    else:
        doc = pymupdf.open(svg_path)
        open(out_pdf, "wb").write(doc.convert_to_pdf())
        renderer = "pymupdf (SVG reader)"
        caveat = "no rsvg-convert / inkscape / LibreOffice found: pymupdf's SVG reader drew the export; it replaces fonts by Times, may drop dash patterns and misplace multi-run text - compare the PNG with the SVG in a browser before submitting"
    if plan_width:
        target = float(plan_width)*72/25.4
        with pymupdf.open(out_pdf) as source:
            size = source[0].rect
            if abs(size.width-target) > 0.01:
                with pymupdf.open() as scaled:
                    page = scaled.new_page(width=target,height=size.height*target/size.width)
                    page.show_pdf_page(page.rect,source,0)
                    scaled.save(out_pdf+".tmp")
        if os.path.exists(out_pdf+".tmp"):
            os.replace(out_pdf+".tmp",out_pdf)
    with pymupdf.open(out_pdf) as doc:
        page = doc[0]
        pix = page.get_pixmap(dpi=dpi)
        pix.save(out_png)
        fonts = sorted({f[3] for f in page.get_fonts()})
        return {"renderer": renderer, "pdf_fonts": fonts, "size_px": [pix.width, pix.height],
                "width_mm": round(page.rect.width*25.4/72, 3), "caveat": browser_note+caveat,
                "fonts_substituted": any(f.startswith("Times") for f in fonts) and renderer.startswith("pymupdf")}
