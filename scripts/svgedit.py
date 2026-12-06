"""svgedit - edit an existing SVG in place and prove everything else was left alone.

An SVG that comes with the task is the *source*: it is never redrawn.  Operations change single elements; every other element keeps its exact markup (checked by hash).
Ops include retarget_use for one instance, text, paint and attribute changes, and object moves or removal.
Targets use element IDs or locators like text[3] (third <text> in document order).
Numbers in new text must already be in the old text of that element or in a cited source anchor (an edit may not invent data).
Export: PDF and PNG through pymupdf's SVG reader (dashes may be dropped and tspans misplaced by that renderer: it says so in the record).
"""
from __future__ import annotations

import copy
import hashlib
import math
import os
import re
from pathlib import Path
from tempfile import TemporaryDirectory

from lxml import etree

import nlib

NS = {"svg": "http://www.w3.org/2000/svg"}
SVGNS = "{http://www.w3.org/2000/svg}"
XLINK_HREF = "{http://www.w3.org/1999/xlink}href"
DRAWN = ("rect", "line", "polyline", "polygon", "circle", "ellipse", "path", "text", "image", "g", "use")


def load(path):
    parser = etree.XMLParser(remove_blank_text=False, resolve_entities=False, huge_tree=False)
    return etree.parse(path, parser)


def load_edit_svg(path):
    """Read a saved edited document before replacing the deliverable."""
    try:
        tree = load(path)
    except etree.XMLSyntaxError as exc:
        raise ValueError("the working SVG cannot be parsed") from exc
    if tree.getroot().tag != SVGNS + "svg":
        raise ValueError("the working file does not have an SVG root")
    return tree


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
    matches = tree.xpath("//*[@id=$target]", target=target)
    if len(matches) > 1:
        raise ValueError("SVG target '%s' is ambiguous: more than one object has that ID" % target)
    if matches:
        return matches[0] if local(matches[0]) in DRAWN else None
    return next((el for loc, el in elements(tree) if loc == target), None)


def h(el):
    return hashlib.sha1(etree.tostring(el, method="c14n")).hexdigest()[:12]


def inventory(tree):
    rows = []
    for loc, el in elements(tree):
        t = local(el)
        rows.append({"loc": loc, "tag": t, "text": el_text(el) if t == "text" else "", "fill": el.get("fill"), "stroke": el.get("stroke"), "src": el.get("data-src"), "hash": h(el)})
    return rows


def protected_hashes(tree, ids):
    """Snapshot locked subtrees and the local SVG instances they render."""
    if not ids:
        return {}
    sheets = [h(el) for el in tree.getroot().iter() if local(el) in ("defs", "style")]

    def unique(sid, label):
        matches = tree.xpath("//*[@id=$sid]", sid=sid)
        if len(matches) != 1:
            raise ValueError("%s '%s' is missing or its ID is ambiguous" % (label, sid))
        return matches[0]

    def fingerprint(node):
        parents = [(el.tag, sorted(el.attrib.items())) for el in node.iterancestors()]
        return h(node), parents

    hashes = {}
    for sid in ids:
        label = "protected SVG object '%s' references SVG object" % sid
        pending = [(sid, unique(sid, "protected SVG object"))]
        linked = {}
        while pending:
            current_id, node = pending.pop()
            if current_id in linked:
                continue
            linked[current_id] = fingerprint(node)
            for instance in node.iter(SVGNS + "use"):
                # SVG 2 href takes precedence over the deprecated xlink:href.
                href = instance.get("href", instance.get(XLINK_HREF, "")).strip()
                if href.startswith("#") and len(href) > 1 and href[1:] not in linked:
                    pending.append((href[1:], unique(href[1:], label)))
        hashes[sid] = (linked, sheets)
    return hashes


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


LOCAL_MARKER = re.compile(r"""^url\(\s*(['"]?)#([\w.:-]+)\1\s*\)$""", re.I)


def marker_changes(node, key, old, new):
    """Plan one local marker change, respecting the SVG inline CSS cascade."""
    style = node.get("style", "")
    if any(c in style for c in ("/*", "\\")) or re.search(r"(?:^|;)\s*marker\s*:", style, re.I):
        raise ValueError("resolve shorthand or complex CSS marker declarations first")
    rule = re.compile(r"(?:^|;)\s*" + key + r"\s*:\s*([^;!]+?)(\s*!important)?\s*(?=;|$)", re.I)
    rules = list(rule.finditer(style))
    quoted = None
    changes = {}
    attr = LOCAL_MARKER.fullmatch((node.get(key) or "").strip())
    if rules:
        effective = ([m for m in rules if m[2]] or rules)[-1]
        match = LOCAL_MARKER.fullmatch(effective[1].strip())
        if match is None or match[2] != old:
            raise ValueError("effective inline marker does not match the requested old marker")
        quoted = match[1]
        start, end = effective.span(1)
        changes["style"] = style[:start] + "url(" + quoted + "#" + new + quoted + ")" + style[end:]
    elif attr is None or attr[2] != old:
        raise ValueError("existing marker attribute does not match the requested old marker")
    if attr is not None and attr[2] == old:
        changes[key] = "url(#%s)" % new
    return changes


def retarget_use(tree, instance, op):
    """Change one visible SVG instance while preserving shared definitions."""
    if instance.tag != SVGNS + "use" or not instance.get("id") or op.get("target") != instance.get("id"):
        raise ValueError("retarget_use needs an exact id of an SVG <use> instance")
    containers = {"defs", "symbol", "marker", "clipPath", "mask", "pattern"}
    if any(local(node) in containers for node in instance.iterancestors()):
        raise ValueError("select an instance in the drawing rather than editing a shared definition")
    attrs = [name for name in ("href", XLINK_HREF) if name in instance.attrib]
    old, new = (op.get(field, "").strip().removeprefix("#") for field in ("old", "new"))
    if (len(attrs) != 1 or old == new or instance.get(attrs[0]) != "#" + old
            or any(not re.fullmatch(r"[\w.:-]+", value) for value in (old, new))):
        raise ValueError("supply distinct local old and new ids matching the current reference")

    def object_for(identifier):
        matches = tree.xpath("//*[@id=$ident]", ident=identifier)
        if len(matches) != 1 or local(matches[0]) not in (*DRAWN, "symbol"):
            raise ValueError("local SVG graphic '%s' is missing, invalid, or ambiguous" % identifier)
        return matches[0]

    if object_for(instance.get("id")) is not instance:
        raise ValueError("the selected instance id is ambiguous")
    object_for(old)
    stack = [(object_for(new), frozenset())]
    visited = set()
    while stack:
        definition, parents = stack.pop()
        if definition in parents:
            raise ValueError("the replacement contains a local reference cycle")
        if definition in visited:
            continue
        visited.add(definition)
        for nested in definition.iter(SVGNS + "use"):
            if nested is instance:
                raise ValueError("a local reference cycle would be created")
            links = [nested.get(name) for name in ("href", XLINK_HREF) if name in nested.attrib]
            if len(links) != 1 or not re.fullmatch(r"#[\w.:-]+", links[0]):
                raise ValueError("replacement uses require one resolvable local reference")
            stack.append((object_for(links[0][1:]), parents | {definition}))

    instance_ancestors = {node.get("id") for node in (instance, *instance.iterancestors())}
    if any(nested is not instance and any(nested.get(key, "").removeprefix("#") in instance_ancestors
                                         for key in ("href", XLINK_HREF))
           for nested in tree.getroot().iter(SVGNS + "use")):
        raise ValueError("the selected instance is rendered by another <use>")
    instance.set(attrs[0], "#" + new)
    return "retargeted %s from #%s to #%s" % (op["target"], old, new)


def replace_full_label(text, value):
    """Replace visible label content, keeping the first positioned span if present."""
    spans = [child for child in text if local(child) == "tspan"]
    target = spans[0] if spans else text
    for child in list(target):
        if local(child) in ("title", "desc"):
            child.tail = None
        else:
            target.remove(child)
    target.text = value
    if spans:
        text.text = None
        for child in list(text):
            if child is target or local(child) in ("title", "desc"):
                child.tail = None
            else:
                text.remove(child)


def local_fragments(elements):
    """Collect SVG href and CSS url references to fragments in the same file."""
    references = set()
    for el in elements:
        if not isinstance(el.tag, str):
            continue
        href = el.get("href", el.get(XLINK_HREF, "")).strip()
        if href.startswith("#"):
            references.add(href[1:])
        values = ["".join(el.itertext())] if local(el) == "style" else el.attrib.values()
        for value in values:
            references.update(re.findall(r"""url\(\s*['"]?#([\w.:-]+)['"]?\s*\)""", value, re.I))
    return references


def references_outside(tree, target, identifiers, remove_subtree=False):
    """Return local fragment IDs that the edit would leave unresolved."""
    remaining = set(identifiers) - {None, ""}
    if not remaining:
        return []
    excluded = set(target.iter()) if remove_subtree else set()
    referenced = local_fragments(el for el in tree.getroot().iter() if el not in excluded)
    return sorted(remaining & referenced)


def missing_local_fragments(tree):
    elements = list(tree.getroot().iter())
    return local_fragments(elements) - {el.get("id") for el in elements}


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
        new_id = op.get("new_id") or "added-%s" % op["id"]
        if tree.xpath("//*[@id=$value]", value=new_id):
            return False, "refused: SVG ID '%s' already exists" % new_id
        el = etree.SubElement(parent, SVGNS + "text")
        el.set("id", new_id)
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
        scope = tree.getroot() if "target" not in op else find(tree, op["target"])
        if scope is None:
            return False, "refused: selected colour target not found"
        if tree.xpath("//processing-instruction('xml-stylesheet')") or any(
                local(el) == "style" and re.search(r"\b(?:fill|stroke)\s*:|@import", "".join(el.itertext()), re.I)
                for el in tree.getroot().iter()):
            return False, "refused: resolve stylesheet paint before applying a local recolor"
        definitions = {"defs", "symbol", "marker", "clipPath", "mask", "pattern"}
        candidates = [el for el in scope.iter()
                      if local(el) in (*DRAWN, "tspan") and not
                      any(local(parent) in definitions for parent in el.iterancestors())]
        paint_rules = {prop: re.compile(r"(?:^|;)\s*" + prop +
                       r"\s*:\s*([^;!]+?)(\s*!important)?\s*(?=;|$)", re.I)
                       for prop in ("fill", "stroke")}
        changes = []
        for el in candidates:
            style = el.get("style", "")
            replacements = []
            for prop, rule in paint_rules.items():
                matches = list(rule.finditer(style))
                if matches:
                    effective = [match for match in matches if match[2]] or matches
                    run = effective[-1]
                    if run[1].strip().lower() == old:
                        replacements.append(run.span(1))
                elif (el.get(prop) or "").strip().lower() == old:
                    changes.append((el, prop, new))
            if replacements:
                for start, stop in sorted(replacements, reverse=True):
                    style = style[:start] + new + style[stop:]
                changes.append((el, "style", style))
        if not changes:
            return False, "refused: colour %s is not used" % old
        selected_ids = {el.get("id") for el in candidates if el.get("id")}
        selected = set(candidates)
        if any((ref or "").removeprefix("#") in selected_ids for el in tree.getroot().iter()
               if local(el) == "use" and el not in selected
               for ref in (el.get("href"), el.get("{http://www.w3.org/1999/xlink}href"))):
            return False, "refused: the selected subtree is also used outside the recolor target"
        for el, prop, value in changes:
            el.set(prop, value)
        return True, "recoloured %d paint value(s) %s -> %s" % (len(changes), old, new)
    el = find(tree, op.get("target", ""))
    if el is None:
        return False, "refused: target '%s' not found (use `inventory` to list locators)" % op.get("target")
    if kind == "retarget_use":
        try:
            return True, retarget_use(tree, el, op)
        except ValueError as exc:
            return False, "refused: " + str(exc)
    if kind == "set_marker":
        quote = op.get("quote", "").strip()
        if not quote or not index or not any(quote in (index.resolve(a) or {}).get("text", "") for a in anchors):
            return False, "refused: quote the exact source clause authorizing this endpoint change"
        end = op.get("end", "end")
        old, new = (op.get(k, "").removeprefix("#") for k in ("old", "new"))
        if (end not in ("start", "end") or old == new
                or not all(re.fullmatch(r"[\w.:-]+", marker) for marker in (old, new))):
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
            try:
                changes = marker_changes(node, key, old, new)
            except ValueError as exc:
                return False, "refused: %s: %s" % (label, exc)
            elements_to_edit.append((node, changes))
        for node, changes in elements_to_edit:
            for field, value in changes.items():
                node.set(field, value)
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
            replace_full_label(kids[0], new)
            for t in kids[1:]:
                el.remove(t)
            if el.get("data-label") is not None:
                el.set("data-label", new)
            el.set("data-edited-by", op["id"])
            return True, "text of %s: '%s' -> '%s' (position of the first run kept: re-centre with a move if the width changed)" % (op["target"], old[:40], new[:40])
        replace_full_label(el, new)
        el.set("data-edited-by", op["id"])
        return True, "text of %s: '%s' -> '%s'" % (op["target"], old[:40], new[:40])
    if kind == "set_attr":
        name = op.get("name")
        if not name or name.startswith("on") or name in ("href", "xlink:href"):
            return False, "refused: attribute '%s' may not be set" % name
        value = op.get("value", "")
        if name == "id" and any(node is not el for node in tree.xpath("//*[@id=$value]", value=value)):
            return False, "refused: SVG ID '%s' already exists" % value
        if name == "id" and value != el.get("id"):
            linked = references_outside(tree, el, [el.get("id")])
            if linked:
                return False, "refused: SVG ID '%s' is still referenced" % linked[0]
        el.set(name, value)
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
        linked = references_outside(tree, el, (child.get("id") for child in el.iter()), remove_subtree=True)
        if linked:
            return False, "refused: SVG object(s) still referenced outside the deletion: " + ", ".join(linked)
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


def export(svg_path, out_pdf, out_png, dpi=300, width_mm=None):
    import pymupdf
    ext = _to_pdf_external(svg_path, out_pdf)
    if ext:
        renderer, caveat = ext[0], "check the PNG against the SVG in a browser: %s re-lays out text and may shift multi-run labels" % ext[0]
    else:
        doc = pymupdf.open(svg_path)
        open(out_pdf, "wb").write(doc.convert_to_pdf())
        renderer = "pymupdf (SVG reader)"
        caveat = "no rsvg-convert / inkscape / LibreOffice found: pymupdf's SVG reader drew the export; it replaces fonts by Times, may drop dash patterns and misplace multi-run text - compare the PNG with the SVG in a browser before submitting"
    if width_mm is not None:
        target_width = width_mm * 72 / 25.4
        scaled_path = out_pdf + ".scaled"
        with pymupdf.open(out_pdf) as original:
            size = original[0].rect
            if abs(size.width - target_width) > .01:
                with pymupdf.open() as scaled:
                    page = scaled.new_page(width=target_width, height=size.height * target_width / size.width)
                    page.show_pdf_page(page.rect, original, 0)
                    scaled.save(scaled_path)
        if os.path.isfile(scaled_path):
            os.replace(scaled_path, out_pdf)
    with pymupdf.open(out_pdf) as document:
        page = document[0]
        pix = page.get_pixmap(dpi=dpi)
        pix.save(out_png)
        fonts = sorted({f[3] for f in page.get_fonts()})
        measured_width = round(page.rect.width * 25.4 / 72, 3)
        measured_sizes = [span["size"] for block in page.get_text("dict", flags=pymupdf.TEXTFLAGS_DICT & ~pymupdf.TEXT_PRESERVE_IMAGES)["blocks"]
                          if block["type"] == 0 for line in block["lines"] for span in line["spans"]
                          if span["text"].strip() and span["size"] > 0]
    return {"renderer": renderer, "pdf_fonts": fonts, "size_px": [pix.width, pix.height], "caveat": caveat,
            "width_mm": measured_width,
            "min_text_pt": round(min(measured_sizes), 3) if measured_sizes else None,
            "fonts_substituted": any(f.startswith("Times") for f in fonts) and renderer.startswith("pymupdf")}


def region_pixel_boxes(regions, width, height):
    if not isinstance(regions, list) or not regions:
        raise ValueError("edit_regions must be a nonempty list of {id, box} objects")
    names = set()
    for region in regions:
        if not isinstance(region, dict):
            raise ValueError("each edit region needs an id and four normalized box coordinates")
        name, box = region.get("id", region.get("target")), region.get("box")
        if not isinstance(name, str) or not name.strip() or name != name.strip() or name in names:
            raise ValueError("edit region ids must be nonempty and unique")
        if (not isinstance(box, list) or len(box) != 4
                or any(type(value) not in (int, float) or not 0 <= value <= 1 for value in box)):
            raise ValueError("edit region %s needs four normalized box coordinates between 0 and 1" % name)
        left, top, right, bottom = box
        if not (left < right and top < bottom):
            raise ValueError("edit region %s must have positive width and height" % name)
        names.add(name)
        yield name, box, (math.floor(left * width), math.floor(top * height),
                          math.ceil(right * width), math.ceil(bottom * height))


def compare_edit_regions(source, final_png, final_renderer, regions, constraints, work, output):
    """Use the same export settings and engine as the actual delivered artwork."""
    from PIL import Image

    with TemporaryDirectory(prefix="region-baseline-", dir=work) as tmp:
        before = Path(tmp) / "before.png"
        baseline = export(source, str(Path(tmp) / "before.pdf"), str(before),
                          int(constraints.get("dpi") or 300), width_mm=constraints.get("width_mm"))
        if baseline["renderer"] != final_renderer:
            raise ValueError("source and delivered SVG used different renderers")
        with Image.open(before) as baseline_image, Image.open(final_png) as final_image:
            return compare_region_images(baseline_image.convert("RGB"), final_image.convert("RGB"), regions, output)


def compare_region_images(before, after, regions, output):
    from PIL import Image, ImageChops

    if before.size != after.size:
        raise ValueError("source and delivered PNG canvases differ in size")
    boxes = list(region_pixel_boxes(regions, *before.size))
    diff = ImageChops.difference(before, after)
    red, green, blue = diff.split()
    changed = ImageChops.lighter(ImageChops.lighter(red, green), blue).point([0] + [255] * 255)
    mask = Image.new("L", changed.size)
    output.mkdir(parents=True, exist_ok=True)
    rows = []
    for i, (name, normalized, box) in enumerate(boxes, 1):
        left, top, right, bottom = box
        mask.paste(255, (left, top, right, bottom))
        artifacts = {}
        for label, image in (("before", before), ("after", after), ("difference", diff)):
            path = output / ("%02d-%s.png" % (i, label))
            image.crop(box).save(path)
            artifacts[label] = str(path)
        rows.append({"id": name, "box": normalized, "pixel_box": list(box),
                     "changed_pixels": changed.crop(box).histogram()[255], "artifacts": artifacts})
    outside = ImageChops.subtract(changed, mask)
    outside_count = outside.histogram()[255]
    outside_path = output / "outside-mask.png"
    outside.save(outside_path)
    missing = [row["id"] for row in rows if not row["changed_pixels"]]
    problems = []
    if missing:
        problems.append("no visible change in " + ", ".join(missing))
    if outside_count:
        problems.append("%d changed pixel(s) outside the approved regions" % outside_count)
    return {"status": "fail" if problems else "pass",
            "detail": "; ".join(problems) or "every requested region changed, no pixel changed outside their union",
            "size_px": list(before.size), "regions": rows, "outside_changed_pixels": outside_count,
            "outside_bounds": outside.getbbox(), "outside_mask": str(outside_path)}
