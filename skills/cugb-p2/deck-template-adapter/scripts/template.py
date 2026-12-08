"""template - read a .pptx template (master / layouts / placeholders / theme) so slides can be built INSIDE it.

analyze(path) -> template_map dict:
  slide size, theme fonts+colors, every layout with its placeholders (type, idx, geometry in EMU, base font size),
  a role->layout assignment (title / content / two / picture / title_only / section / blank), footer rules, sample slides present.
Needs python-pptx + lxml. Nothing here calls a model.
"""
from __future__ import annotations

import copy
import hashlib
import re
from collections import Counter, defaultdict

EMU_PT = 12700
NS = {"a": "http://schemas.openxmlformats.org/drawingml/2006/main", "p": "http://schemas.openxmlformats.org/presentationml/2006/main",
      "r": "http://schemas.openxmlformats.org/officeDocument/2006/relationships"}
REL_PREFIX = "{%s}" % NS["r"]
BRAND_NAME = re.compile(r"\blogo\b|wordmark|letterhead|\bbrand(?:ing)?\b|watermark|徽标|校徽|单位标识|水印", re.I)


def _part_fingerprint(part, cache, *, skip_layout_registry=False):
    """Compare a visual part and its referenced payloads across PPTX packages."""
    from lxml import etree
    key = part, skip_layout_registry
    if key in cache:
        return cache[key]
    cache[key] = "cyclic relationship"
    blob = part.blob
    if part.content_type.endswith(("+xml", "/xml")):
        node = etree.fromstring(blob, etree.XMLParser(remove_blank_text=True))
        if skip_layout_registry:
            registry = node.find("p:sldLayoutIdLst", NS)
            if registry is not None:
                node.remove(registry)
        for child in node.iter():
            for attr, rid in list(child.attrib.items()):
                if not attr.startswith(REL_PREFIX):
                    continue
                rel = part.rels.get(rid)
                if rel is None:
                    child.set(attr, "unresolved:" + rid)
                    continue
                target = rel.target_ref if rel.is_external else _part_fingerprint(rel.target_part, cache)
                child.set(attr, rel.reltype + " " + target)
        blob = etree.tostring(node, method="c14n", exclusive=True, with_comments=False)
    fingerprint = hashlib.sha256(blob).hexdigest()
    cache[key] = fingerprint
    return fingerprint


def layout_lineage(layout, cache):
    """Use the actual layout, master and theme parts, including theme overrides."""
    from pptx.opc.constants import RELATIONSHIP_TYPE as RT
    master = layout.slide_master
    themes = {}
    for label, owner in (("master", master.part), ("layout", layout.part)):
        for rel in owner.rels.values():
            if rel.reltype in (RT.THEME, RT.THEME_OVERRIDE):
                themes[label + ":" + rel.reltype.rsplit("/", 1)[-1]] = (
                    rel.target_ref if rel.is_external else _part_fingerprint(rel.target_part, cache))
    return {"layout": _part_fingerprint(layout.part, cache),
            "master": _part_fingerprint(master.part, cache, skip_layout_registry=True),
            "theme": themes}


def _sample_key(element, part):
    """Compare drawing geometry, theme styles, literal text and image bytes across samples."""
    from lxml import etree
    from pptx.opc.constants import RELATIONSHIP_TYPE as RT
    node = copy.deepcopy(element)
    if node.xpath(".//a:fld"):
        return None
    ids = {}
    for pos, pr in enumerate(node.xpath(".//p:cNvPr"), 1):
        old = pr.get("id")
        if old is None or old in ids:
            return None
        ids[old] = str(pos)
        pr.set("id", ids[old])
        pr.attrib.pop("name", None)
    for endpoint in node.xpath(".//a:stCxn | .//a:endCxn"):
        if endpoint.get("id") not in ids:
            return None
        endpoint.set("id", ids[endpoint.get("id")])
    for child in node.iter():
        if child.tag.endswith("}creationId"):
            child.getparent().remove(child)
            continue
        for key, rid in list(child.attrib.items()):
            if not key.startswith(REL_PREFIX):
                continue
            rel = part.rels.get(rid)
            if rel and rel.is_external and rel.reltype == RT.HYPERLINK:
                child.set(key, rel.target_ref)
            elif rel and not rel.is_external and rel.reltype == RT.IMAGE:
                child.set(key, hashlib.sha256(rel.target_part.blob).hexdigest())
            else:
                return None
    return hashlib.sha256(etree.tostring(node, method="c14n", exclusive=True, with_comments=False)).hexdigest()


def _sample_brand_shape(shape, width, height, explicit=False):
    """Leave research objects in the main content area to the current source deck."""
    tag = shape._element.tag.rsplit("}", 1)[-1]
    if shape.is_placeholder or tag not in ("sp", "pic", "grpSp"):
        return False
    if tag == "grpSp" and shape._element.xpath(".//p:ph | .//p:graphicFrame"):
        return False
    x, y, w, h = shape.left, shape.top, shape.width, shape.height
    if any(v is None for v in (x, y, w, h)) or not w or not h:
        return False
    if x < -0.01 * width or y < -0.01 * height or x+w > 1.01*width or y+h > 1.01*height:
        return False
    text = shape.text.strip() if shape.has_text_frame else ""
    if re.search(r"\b(sample|lorem ipsum|placeholder)\b|示例|占位", text, re.I) or re.fullmatch(r"[\s\d/·.–-]+", text):
        return False
    return (explicit or y+h <= 0.15*height or y >= 0.85*height or x+w <= 0.12*width or x >= 0.88*width
            or (not text and w >= 0.99*width and h >= 0.99*height
                and bool(shape._element.xpath("./p:spPr/a:prstGeom[@prst='rect']"))))


def sample_designs(prs):
    """Keep consensus per exact layout part, before the sample slides are removed."""
    pages = defaultdict(list)
    for n, slide in enumerate(prs.slides, 1):
        pieces = []
        bg = slide._element.cSld.find("{%s}bg" % NS["p"])
        if bg is not None:
            pieces.append(("slide background", bg, True))
        for shape in slide.shapes:
            explicit = bool(BRAND_NAME.search(shape.name))
            if _sample_brand_shape(shape, prs.slide_width, prs.slide_height, explicit):
                pieces.append((shape.name, shape._element, explicit))
        parts = []
        for name, element, explicit in pieces:
            key = _sample_key(element, slide.part)
            if key:
                parts.append((key, name, element, slide.part, explicit))
        pages[slide.slide_layout.part.partname].append((n, parts))
    designs = {}
    for layout_name, examples in pages.items():
        common = Counter(x[0] for x in examples[0][1])
        for _, objects in examples[1:]:
            common &= Counter(x[0] for x in objects)
        kept = []
        for key, name, element, part, explicit in examples[0][1]:
            if common[key] and (len(examples) > 1 or explicit):
                kept.append((name, element, part))
                common[key] -= 1
        designs[layout_name] = ([p for p, _ in examples], kept)
    return designs


def prototype_design(prs, page, keep_shapes=None):
    """Select a template page and optionally the exact native objects to preserve."""
    if not 1 <= page <= len(prs.slides):
        raise ValueError("prototype page %d is outside the target template" % page)
    slide = prs.slides[page - 1]
    shapes = {sh.shape_id: sh for sh in slide.shapes}
    requested = set(keep_shapes) if keep_shapes is not None else None
    if requested is not None and requested - shapes.keys():
        raise ValueError("prototype page %d has no top-level shapes %s" %
                         (page, ", ".join(map(str, sorted(requested - shapes.keys())))))
    kept = []
    bg = slide._element.cSld.find("p:bg", NS)
    if bg is not None and _sample_key(bg, slide.part):
        kept.append(("slide background", bg, slide.part))
    for sid, shape in shapes.items():
        explicitly_kept = requested is not None and sid in requested
        auto_kept = requested is None and _sample_brand_shape(
            shape, prs.slide_width, prs.slide_height, bool(BRAND_NAME.search(shape.name)))
        if not (explicitly_kept or auto_kept):
            continue
        tag = shape._element.tag.rsplit("}", 1)[-1]
        supported = (not shape.is_placeholder and tag in ("sp", "pic", "grpSp")
                     and not shape._element.xpath(".//p:ph | .//p:graphicFrame"))
        if supported and _sample_key(shape._element, slide.part):
            kept.append((shape.name, shape._element, slide.part))
        elif explicitly_kept:
            raise ValueError("prototype page %d shape %d (%s) has unsupported slide dependencies" %
                             (page, sid, shape.name))
    return slide.slide_layout, ([page], kept)


def apply_sample_design(slide, design):
    """Rebind template images to this slide and put the verified design behind its content."""
    source_pages, objects = design
    copied = []
    tree = slide.shapes._spTree
    behind_content = 2  # required non-visual and group properties precede drawable shapes
    expected = []
    for name, element, src in objects:
        node = copy.deepcopy(element)
        for child in node.iter():
            for key, rid in list(child.attrib.items()):
                if key.startswith(REL_PREFIX):
                    rel = src.rels[rid]
                    target = rel.target_ref if rel.is_external else rel.target_part
                    child.set(key, slide.part.relate_to(target, rel.reltype, rel.is_external))
        if node.tag == "{%s}bg" % NS["p"]:
            slide._element.cSld.insert(0, node)
        else:
            ids = {}
            for new_id, pr in enumerate(node.xpath(".//p:cNvPr"), slide.shapes._next_shape_id):
                ids[pr.get("id")] = str(new_id)
                pr.set("id", str(new_id))
            for endpoint in node.xpath(".//a:stCxn | .//a:endCxn"):
                endpoint.set("id", ids[endpoint.get("id")])
            tree.insert(behind_content, node)
            behind_content += 1
        copied.append(name)
        expected.append({"name": name, "fingerprint": _sample_key(element, src)})
    return {"example_pages": source_pages, "retained": copied, "expected": expected}


def sample_design_losses(slide, expected):
    """Compare each retained sample object with the delivered background and native shapes."""
    if not expected:
        return []
    available = Counter(_sample_key(sh._element, slide.part) for sh in slide.shapes)
    bg = slide._element.cSld.find("p:bg", NS)
    if bg is not None:
        available[_sample_key(bg, slide.part)] += 1
    missing = []
    for item in expected:
        signature = item["fingerprint"]
        if available[signature] > 0:
            available[signature] -= 1
        else:
            missing.append(item["name"])
    return missing


def _theme(master):
    from pptx.opc.constants import RELATIONSHIP_TYPE as RT
    from lxml import etree
    out = {"fonts": {}, "colors": {}, "name": None}
    try:
        part = master.part.part_related_by(RT.THEME)
        root = etree.fromstring(part.blob)
    except Exception:
        return out
    out["name"] = root.get("name")
    fs = root.find(".//a:fontScheme", NS)
    if fs is not None:
        for kind in ("majorFont", "minorFont"):
            el = fs.find("a:%s" % kind, NS)
            if el is None:
                continue
            d = {}
            for tag in ("latin", "ea", "cs"):
                x = el.find("a:%s" % tag, NS)
                d[tag] = x.get("typeface") if x is not None else None
            sc = el.find("a:font[@script='Hans']", NS)
            d["Hans"] = sc.get("typeface") if sc is not None else None
            out["fonts"]["major" if kind == "majorFont" else "minor"] = d
    cs = root.find(".//a:clrScheme", NS)
    if cs is not None:
        for el in cs:
            tag = el.tag.split("}")[1]
            ch = el[0] if len(el) else None
            if ch is not None:
                out["colors"][tag] = ch.get("val") or ch.get("lastClr")
    return out


def _lvl1_size(txbody_el):
    if txbody_el is None:
        return None
    el = txbody_el.find(".//a:lstStyle/a:lvl1pPr/a:defRPr", NS)
    if el is not None and el.get("sz"):
        return int(el.get("sz")) / 100.0
    return None


def _master_style_size(master, ph_type):
    el = master._element
    tag = "titleStyle" if ph_type in ("TITLE", "CENTER_TITLE", "VERTICAL_TITLE") else "bodyStyle"
    x = el.find(".//p:txStyles/p:%s/a:lvl1pPr/a:defRPr" % tag, NS)
    if x is not None and x.get("sz"):
        return int(x.get("sz")) / 100.0
    return None


def _ph_info(ph, master):
    from pptx.enum.shapes import PP_PLACEHOLDER
    try:
        t = ph.placeholder_format.type
        tname = PP_PLACEHOLDER(t).name if t is not None else "OBJECT"
    except Exception:
        tname = "OBJECT"
    size = None
    try:
        size = _lvl1_size(ph._element.find("p:txBody", NS))
    except Exception:
        pass
    if size is None:
        try:
            for mph in master.placeholders:
                try:
                    if mph.placeholder_format.type == ph.placeholder_format.type:
                        size = _lvl1_size(mph._element.find("p:txBody", NS))
                        break
                except Exception:
                    continue
        except Exception:
            pass
    if size is None:
        size = _master_style_size(master, tname)
    try:
        geom = [int(ph.left), int(ph.top), int(ph.width), int(ph.height)]
    except Exception:
        geom = None
    return {"idx": ph.placeholder_format.idx, "type": tname, "name": ph.name, "geom": geom, "font_pt": size or (32.0 if "TITLE" in tname else 18.0)}


def classify_layout(phs, name):
    types = [p["type"] for p in phs]
    body = [p for p in phs if p["type"] in ("BODY", "OBJECT", "TABLE", "CHART", "MEDIA_CLIP")]
    pics = [p for p in phs if p["type"] == "PICTURE"]
    has_title = any(t in ("TITLE", "CENTER_TITLE") for t in types)
    n = name.lower()
    if "CENTER_TITLE" in types or ("SUBTITLE" in types and has_title):
        return "title"
    if re.search(r"section|divider|章节|节标题", n) or ("TITLE" in types and len(body) == 1 and body[0]["geom"] and body[0]["geom"][3] < 1500000 and not pics):
        return "section"
    if pics and has_title:
        return "picture"
    if has_title and len(body) >= 2:
        return "two"
    if has_title and len(body) == 1:
        return "content"
    if has_title and not body:
        return "title_only"
    return "blank"


def analyze(path):
    from pptx import Presentation
    return analyze_prs(Presentation(path), path)


def _content_capacity(layout, slide_w, slide_h):
    """Prefer an on-slide content layout with a separate title and a larger usable body."""
    slots = layout["placeholders"]
    title = next((p["geom"] for p in slots if p["type"] in ("TITLE", "CENTER_TITLE")), None)
    body = next((p["geom"] for p in slots if p["type"] in ("BODY", "OBJECT")), None)
    if not title or not body:
        return (False, 0)
    x, y, w, h = body
    tx, ty, tw, th = title
    overlap = max(0, min(tx + tw, x + w) - max(tx, x)) * max(0, min(ty + th, y + h) - max(ty, y))
    in_bounds = all(l >= -12700 and t >= -12700 and l + width <= slide_w + 12700 and t + height <= slide_h + 12700
                    for l, t, width, height in (title, body))
    return (in_bounds and not overlap, w * h - overlap)


def analyze_prs(prs, path=""):
    m = {"schema": "paper-slide-ledger/template/1", "file": path, "slide_w": int(prs.slide_width), "slide_h": int(prs.slide_height),
         "n_masters": len(prs.slide_masters), "sample_slides": len(prs.slides), "layouts": [], "roles": {}, "theme": {}, "notes": []}
    master = prs.slide_masters[0]
    m["theme"] = _theme(master)
    m["footer_rules"] = {"master_has_footer": False, "master_has_slide_number": False, "master_has_date": False}
    for ph in master.placeholders:
        info = _ph_info(ph, master)
        if info["type"] == "FOOTER":
            m["footer_rules"]["master_has_footer"] = True
        if info["type"] == "SLIDE_NUMBER":
            m["footer_rules"]["master_has_slide_number"] = True
        if info["type"] == "DATE":
            m["footer_rules"]["master_has_date"] = True
        if info["type"] in ("TITLE", "BODY"):
            m.setdefault("master_geom", {})[info["type"]] = info["geom"]
    cache = {}
    for mi, mas in enumerate(prs.slide_masters):
        for li, lay in enumerate(mas.slide_layouts):
            phs = [_ph_info(p, mas) for p in lay.placeholders]
            kind = classify_layout(phs, lay.name)
            m["layouts"].append({"master": mi, "index": li, "name": lay.name, "kind": kind, "placeholders": phs,
                                 "lineage": layout_lineage(lay, cache),
                                 "has_footer": any(p["type"] == "FOOTER" for p in phs), "has_slide_number": any(p["type"] == "SLIDE_NUMBER" for p in phs)})
    first = {}
    for L in m["layouts"]:
        first.setdefault(L["kind"], L)
    content = [layout for layout in m["layouts"] if layout["kind"] == "content"]
    if content:
        first["content"] = max(content, key=lambda layout: _content_capacity(layout, prs.slide_width, prs.slide_height))
    for k in ("title", "content", "two", "picture", "title_only", "section", "blank"):
        if k in first:
            m["roles"][k] = {"master": first[k]["master"], "index": first[k]["index"], "name": first[k]["name"]}
    # fallbacks / honest notes when the template cannot carry a role
    if "content" not in m["roles"]:
        alt = first.get("two") or first.get("picture") or first.get("title_only")
        if alt:
            m["roles"]["content"] = {"master": alt["master"], "index": alt["index"], "name": alt["name"], "fallback": True}
            m["notes"].append("no 'title + content' layout: using '%s' for text slides" % alt["name"])
        else:
            m["notes"].append("template has no usable content layout")
    if "title" not in m["roles"] and "content" in m["roles"]:
        m["roles"]["title"] = dict(m["roles"]["content"], fallback=True)
        m["notes"].append("no title layout: the title slide reuses the content layout")
    if "two" not in m["roles"]:
        m["notes"].append("no two-content layout: figure slides place the picture over the content area (placeholder geometry changed on the slide)")
    if "title_only" not in m["roles"] and "content" in m["roles"]:
        m["roles"]["title_only"] = dict(m["roles"]["content"], fallback=True)
    sw, sh = m["slide_w"], m["slide_h"]
    m["aspect"] = "16:9" if abs(sw / sh - 16 / 9) < 0.05 else ("4:3" if abs(sw / sh - 4 / 3) < 0.05 else "%.2f" % (sw / sh))
    return m


def layout_obj(prs, role_entry):
    return prs.slide_masters[role_entry["master"]].slide_layouts[role_entry["index"]]


def potx_to_pptx(src, dst):
    """a .potx template is a .pptx whose content type says 'template': rewrite that one entry so python-pptx can open it"""
    import zipfile
    with zipfile.ZipFile(src) as zin, zipfile.ZipFile(dst, "w", zipfile.ZIP_DEFLATED) as zout:
        for info in zin.infolist():
            data = zin.read(info.filename)
            if info.filename == "[Content_Types].xml":
                data = data.replace(b"application/vnd.openxmlformats-officedocument.presentationml.template.main+xml", b"application/vnd.openxmlformats-officedocument.presentationml.presentation.main+xml")
            zout.writestr(info, data)
    return dst


def make_default(dst):
    """last resort when no template is supplied: python-pptx's built-in master widened to 16:9 (the caller records that no template was given)"""
    from pptx import Presentation
    from pptx.util import Emu
    prs = Presentation()
    factor = 12192000 / float(prs.slide_width)
    prs.slide_width = Emu(12192000)

    def fix(el):
        for off in el.iter("{%s}off" % NS["a"]):
            off.set("x", str(int(int(off.get("x")) * factor)))
        for ext in el.iter("{%s}ext" % NS["a"]):
            if ext.get("cx"):
                ext.set("cx", str(int(int(ext.get("cx")) * factor)))
    for mas in prs.slide_masters:
        fix(mas._element)
        for lay in mas.slide_layouts:
            fix(lay._element)
    prs.save(dst)
    return dst
