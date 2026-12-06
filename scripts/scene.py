"""scene - the figure as a scene graph, and its three exports.

Scene            layers of elements (rect, line, polyline, polygon, circle, text, group); every element has an id and optional `src` (the source anchors it was drawn from)
to_svg(scene)    editable SVG: one <g> per layer (Inkscape layers), one <g id="node-..."> per object, text kept as <text> (one element per styled run, explicit x so no renderer has to align it),
                 arrow heads as separate polygons, data-src / data-label attributes
to_png(scene)    PNG drawn straight from the scene with PIL (supersampled): authoritative pixels, no external renderer
to_pdf(scene)    vector PDF drawn with pymupdf, fonts EMBEDDED from the font files measured here
check_png(...)   pixel inspection: blank, ink touching the edge, margins, effective text size at print width, contrast
Standard library + Pillow (+ pymupdf for PDF). Nothing here calls a model.
"""
from __future__ import annotations

import base64
import io
import os
import re
import xml.sax.saxutils as sx

import fk_text as T


def esc(s):
    return sx.escape(str(s), {'"': "&quot;"})


def hex_rgb(h, default=(0, 0, 0)):
    if not h or h in ("none", "transparent"):
        return None
    h = h.lstrip("#")
    if len(h) == 3:
        h = "".join(c * 2 for c in h)
    try:
        return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))
    except Exception:
        return default


def lum(rgb):
    f = lambda c: (c / 255.0) / 12.92 if c / 255.0 <= 0.03928 else (((c / 255.0) + 0.055) / 1.055) ** 2.4
    r, g, b = [f(c) for c in rgb]
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contrast(c1, c2):
    a, b = lum(hex_rgb(c1) or (255, 255, 255)), lum(hex_rgb(c2) or (255, 255, 255))
    hi, lo = max(a, b), min(a, b)
    return (hi + 0.05) / (lo + 0.05)


class Scene:
    def __init__(self, w, h, bg="#ffffff", title="", desc="", lang="en", family="Arial, Helvetica, 'Liberation Sans', sans-serif"):
        self.w, self.h, self.bg, self.title, self.desc, self.lang, self.family = float(w), float(h), bg, title, desc, lang, family
        self.layers = []
        self.meta = {}

    def layer(self, name):
        for n, els in self.layers:
            if n == name:
                return els
        els = []
        self.layers.append((name, els))
        return els

    def add(self, layer, el):
        self.layer(layer).append(el)
        return el

    def walk(self):
        def rec(els):
            for e in els:
                yield e
                if e["t"] == "g":
                    yield from rec(e["kids"])
        for _, els in self.layers:
            yield from rec(els)


# ------------------------------------------------------------------------------------------------ constructors
def rect(id, x, y, w, h, fill="none", stroke="none", sw=1.5, rx=0, dash=None, src=None, opacity=1.0, role=None):
    return {"t": "rect", "id": id, "x": x, "y": y, "w": w, "h": h, "fill": fill, "stroke": stroke, "sw": sw, "rx": rx, "dash": dash, "src": src, "opacity": opacity, "role": role}


def line(id, x1, y1, x2, y2, stroke="#000", sw=1.5, dash=None, src=None, role=None):
    return {"t": "line", "id": id, "x1": x1, "y1": y1, "x2": x2, "y2": y2, "stroke": stroke, "sw": sw, "dash": dash, "src": src, "role": role}


def polyline(id, pts, stroke="#000", sw=1.5, dash=None, src=None, role=None):
    return {"t": "poly", "id": id, "pts": [tuple(p) for p in pts], "fill": "none", "stroke": stroke, "sw": sw, "dash": dash, "closed": False, "src": src, "role": role}


def polygon(id, pts, fill="#000", stroke="none", sw=0, src=None, role=None):
    return {"t": "poly", "id": id, "pts": [tuple(p) for p in pts], "fill": fill, "stroke": stroke, "sw": sw, "dash": None, "closed": True, "src": src, "role": role}


def circle(id, cx, cy, r, fill="none", stroke="#000", sw=1.5, src=None, role=None, dash=None):
    return {"t": "circle", "id": id, "cx": cx, "cy": cy, "r": r, "fill": fill, "stroke": stroke, "sw": sw, "src": src, "role": role, "dash": dash}


def text(id, x, y, label, size=14, fill="#111", anchor="middle", weight="normal", italic=False, lines=None, lh=1.25, src=None, role=None, bg=None):
    """label may use *italic*, _{sub}, ^{sup}; `lines` = pre-wrapped list of labels; (x, y) = anchor point and baseline of the FIRST line"""
    return {"t": "text", "id": id, "x": x, "y": y, "label": label, "lines": lines or [label], "size": size, "fill": fill, "anchor": anchor, "weight": weight, "italic": italic, "lh": lh, "src": src, "role": role, "bg": bg}


def image(id, x, y, w, h, png_b64, src, label=None):
    return {"t": "image", "id": id, "x": x, "y": y, "w": w, "h": h, "png_b64": png_b64,
            "src": src, "label": label, "role": "source-image"}


def group(id, kids, src=None, label=None, role=None):
    return {"t": "g", "id": id, "kids": kids, "src": src, "label": label, "role": role}


def text_box(el):
    """(x0, y0, x1, y1) of a text element from real font metrics"""
    size = el["size"]
    w = 0.0
    for ln in el["lines"]:
        runs = T.parse_runs(ln, el["italic"])
        w = max(w, T.runs_width([(t, dict(s, style="bold" if el["weight"] == "bold" and s.get("style") != "italic" else s.get("style"))) for t, s in runs], size))
    h = size * el["lh"] * len(el["lines"])
    x = el["x"] - (w / 2 if el["anchor"] == "middle" else (w if el["anchor"] == "end" else 0))
    y0 = el["y"] - size * 0.95
    if el.get("rot"):
        cx, cy = el["x"], el["y"]
        xs = [cy_ - cy for cy_ in (y0, y0 + h)]
        ys = [-(x_ - cx) for x_ in (x, x + w)]
        return (cx + min(xs), cy + min(ys), cx + max(xs), cy + max(ys))
    return (x, y0, x + w, y0 + h)


def bbox(el):
    t = el["t"]
    if t in ("rect", "image"):
        return (el["x"], el["y"], el["x"] + el["w"], el["y"] + el["h"])
    if t == "line":
        return (min(el["x1"], el["x2"]), min(el["y1"], el["y2"]), max(el["x1"], el["x2"]), max(el["y1"], el["y2"]))
    if t == "poly":
        xs, ys = [p[0] for p in el["pts"]], [p[1] for p in el["pts"]]
        return (min(xs), min(ys), max(xs), max(ys))
    if t == "circle":
        return (el["cx"] - el["r"], el["cy"] - el["r"], el["cx"] + el["r"], el["cy"] + el["r"])
    if t == "text":
        return text_box(el)
    if t == "g":
        bs = [bbox(k) for k in el["kids"]]
        return (min(b[0] for b in bs), min(b[1] for b in bs), max(b[2] for b in bs), max(b[3] for b in bs)) if bs else (0, 0, 0, 0)
    return (0, 0, 0, 0)


# ------------------------------------------------------------------------------------------------ text layout shared by every exporter
def text_runs_layout(el):
    """-> list of (x, y, text, size_px, style, fill, weight) absolute baselines for each run of each line (anchor already applied)"""
    out = []
    size = el["size"]
    for i, ln in enumerate(el["lines"]):
        runs = T.parse_runs(ln, el["italic"])
        runs = [(t, dict(s, style=("bold" if el["weight"] == "bold" and s.get("style", "normal") == "normal" else s.get("style", "normal")))) for t, s in runs]
        w = T.runs_width(runs, size)
        x = el["x"] - (w / 2 if el["anchor"] == "middle" else (w if el["anchor"] == "end" else 0))
        y = el["y"] + i * size * el["lh"]
        for t, s in runs:
            sc = 0.7 if s.get("script") else 1.0
            dy = size * 0.28 if s.get("script") == "sub" else (-size * 0.38 if s.get("script") == "sup" else 0)
            out.append([x, y + dy, t, size * sc, s.get("style", "normal"), el["fill"], el["weight"], 0])
            x += T.width(t, size * sc, s.get("style", "normal"))
    if el.get("rot"):  # -90: text reads bottom to top; (x, y) is the centre of the line along the axis
        cx, cy = el["x"], el["y"]
        for r in out:
            X, Y = r[0], r[1]
            r[0], r[1], r[7] = cx + (Y - cy), cy - (X - cx), -90
    return [tuple(r) for r in out]


# ------------------------------------------------------------------------------------------------ SVG
def _stroke_attrs(el):
    a = ""
    if el.get("stroke") and el["stroke"] != "none":
        a += ' stroke="%s" stroke-width="%s"' % (el["stroke"], round(el.get("sw", 1.5), 2))
        if el.get("dash"):
            a += ' stroke-dasharray="%s"' % el["dash"]
        a += ' stroke-linejoin="round" stroke-linecap="round"'
    else:
        a += ' stroke="none"'
    return a


def _attrs(el):
    s = ""
    if el.get("src"):
        s += ' data-src="%s"' % esc(el["src"] if isinstance(el["src"], str) else " ".join(el["src"]))
    if el.get("role"):
        s += ' data-role="%s"' % esc(el["role"])
    if el.get("val") is not None:
        s += ' data-value="%s"' % esc(str(el["val"]))
    if el.get("unit"):
        s += ' data-unit="%s"' % esc(el["unit"])
    return s


def _svg_el(e, ind, fam):
    t = e["t"]
    sp = " " * ind
    if t == "rect":
        op = ' opacity="%s"' % e["opacity"] if e.get("opacity", 1) != 1 else ""
        return '%s<rect id="%s" x="%.2f" y="%.2f" width="%.2f" height="%.2f" rx="%.2f" fill="%s"%s%s%s/>\n' % (sp, esc(e["id"]), e["x"], e["y"], e["w"], e["h"], e.get("rx", 0), e["fill"], _stroke_attrs(e), op, _attrs(e))
    if t == "image":
        aspect = '' if e.get("preserve_aspect", True) else ' preserveAspectRatio="none"'
        return ('%s<image id="%s" x="%.2f" y="%.2f" width="%.2f" height="%.2f" xlink:href="data:image/png;base64,%s"%s%s><title>%s</title></image>\n'
                % (sp, esc(e["id"]), e["x"], e["y"], e["w"], e["h"], e["png_b64"], aspect, _attrs(e), esc(e.get("label") or "")))
    if t == "line":
        return '%s<line id="%s" x1="%.2f" y1="%.2f" x2="%.2f" y2="%.2f"%s%s/>\n' % (sp, esc(e["id"]), e["x1"], e["y1"], e["x2"], e["y2"], _stroke_attrs(e), _attrs(e))
    if t == "poly":
        pts = " ".join("%.2f,%.2f" % p for p in e["pts"])
        tag = "polygon" if e["closed"] else "polyline"
        return '%s<%s id="%s" points="%s" fill="%s"%s%s/>\n' % (sp, tag, esc(e["id"]), pts, e["fill"], _stroke_attrs(e), _attrs(e))
    if t == "circle":
        return '%s<circle id="%s" cx="%.2f" cy="%.2f" r="%.2f" fill="%s"%s%s/>\n' % (sp, esc(e["id"]), e["cx"], e["cy"], e["r"], e["fill"], _stroke_attrs(e), _attrs(e))
    if t == "text":
        out = '%s<g id="%s" data-label="%s"%s>\n' % (sp, esc(e["id"]), esc(e["label"]), _attrs(e))
        for k, (x, y, s, size, style, fill, weight, rot) in enumerate(text_runs_layout(e)):
            if not s:
                continue
            fs = ' font-style="italic"' if style == "italic" else ""
            fw = ' font-weight="bold"' if style == "bold" or weight == "bold" else ""
            tr = ' transform="rotate(%d %.2f %.2f)"' % (rot, x, y) if rot else ""
            out += '%s  <text id="%s-r%d" x="%.2f" y="%.2f" font-size="%.2f"%s%s%s fill="%s" xml:space="preserve">%s</text>\n' % (sp, esc(e["id"]), k, x, y, size, fs, fw, tr, fill, esc(s))
        return out + sp + "</g>\n"
    if t == "g":
        out = '%s<g id="%s"%s%s>\n' % (sp, esc(e["id"]), (' data-label="%s"' % esc(e["label"])) if e.get("label") else "", _attrs(e))
        for k in e["kids"]:
            out += _svg_el(k, ind + 2, fam)
        return out + sp + "</g>\n"
    return ""


def to_svg(scene, width_mm=None):
    s = '<?xml version="1.0" encoding="UTF-8"?>\n'
    width, height = ("%dpx" % scene.w, "%dpx" % scene.h) if width_mm is None else (
        "%.6gmm" % width_mm, "%.6gmm" % (width_mm * scene.h / scene.w))
    s += '<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" xmlns:inkscape="http://www.inkscape.org/namespaces/inkscape" width="%s" height="%s" viewBox="0 0 %.4f %.4f" font-family="%s" xml:lang="%s">\n' % (
        width, height, scene.w, scene.h, esc(scene.family), scene.lang)
    s += "  <title>%s</title>\n  <desc>%s</desc>\n" % (esc(scene.title), esc(scene.desc))
    s += '  <rect id="background" x="0" y="0" width="%d" height="%d" fill="%s"/>\n' % (scene.w, scene.h, scene.bg)
    for name, els in scene.layers:
        s += '  <g id="layer-%s" inkscape:groupmode="layer" inkscape:label="%s">\n' % (esc(name), esc(name))
        for e in els:
            s += _svg_el(e, 4, scene.family)
        s += "  </g>\n"
    return s + "</svg>\n"


# ------------------------------------------------------------------------------------------------ PNG (PIL, supersampled)
def _flat(scene):
    def rec(els):
        for e in els:
            if e["t"] == "g":
                yield from rec(e["kids"])
            else:
                yield e
    for _, els in scene.layers:
        yield from rec(els)


def to_png(scene, dpi=300, ss=2, width_mm=None):
    from PIL import Image, ImageDraw, ImageFont
    scale = dpi / 96.0 if width_mm is None else dpi * width_mm / (25.4 * scene.w)
    W, H = int(round(scene.w * scale)), int(round(scene.h * scale))
    while ss > 1 and W * H * ss * ss > 40e6:  # keep the supersampled canvas below ~40 Mpx (memory)
        ss -= 1
    k = scale * ss
    im = Image.new("RGB", (W * ss, H * ss), hex_rgb(scene.bg, (255, 255, 255)))
    d = ImageDraw.Draw(im)
    fonts = T.find_fonts()

    def pil_font(style, size, cjk=False):
        path = fonts.get("cjk") if cjk else fonts.get(style if style in ("italic", "bold") else "regular")
        try:
            if path:
                return ImageFont.truetype(path, max(int(round(size * k)), 4))
            return ImageFont.load_default(max(int(round(size * k)), 4))
        except Exception:
            return ImageFont.load_default()

    def dashed(pts, color, width, dash):
        a, b = [float(x) for x in re.findall(r"[\d.]+", dash)][:2] if dash else (0, 0)
        for (x1, y1), (x2, y2) in zip(pts, pts[1:]):
            L = ((x2 - x1) ** 2 + (y2 - y1) ** 2) ** 0.5
            if L == 0:
                continue
            pos, on = 0.0, True
            while pos < L:
                seg = min(a if on else b, L - pos)
                if on:
                    p1 = (x1 + (x2 - x1) * pos / L, y1 + (y2 - y1) * pos / L)
                    p2 = (x1 + (x2 - x1) * (pos + seg) / L, y1 + (y2 - y1) * (pos + seg) / L)
                    d.line([(p1[0] * k, p1[1] * k), (p2[0] * k, p2[1] * k)], fill=color, width=max(int(round(width * k)), 1))
                pos += seg
                on = not on

    for e in _flat(scene):
        t = e["t"]
        fill = hex_rgb(e.get("fill")) if e.get("fill") not in (None, "none") else None
        stroke = hex_rgb(e.get("stroke")) if e.get("stroke") not in (None, "none") else None
        sw = max(int(round(e.get("sw", 1.5) * k)), 1)
        if t == "rect":
            box = [e["x"] * k, e["y"] * k, (e["x"] + e["w"]) * k, (e["y"] + e["h"]) * k]
            op = e.get("opacity", 1.0)
            if fill and op < 1:
                bg = hex_rgb(scene.bg, (255, 255, 255))
                fill = tuple(int(op * f + (1 - op) * b) for f, b in zip(fill, bg))
            if e.get("dash") and stroke:
                if fill:
                    d.rounded_rectangle(box, radius=e.get("rx", 0) * k, fill=fill)
                x0, y0, x1, y1 = e["x"], e["y"], e["x"] + e["w"], e["y"] + e["h"]
                dashed([(x0, y0), (x1, y0), (x1, y1), (x0, y1), (x0, y0)], stroke, e["sw"], e["dash"])
            elif e.get("rx", 0) > 0:
                d.rounded_rectangle(box, radius=e["rx"] * k, fill=fill, outline=stroke, width=sw if stroke else 0)
            else:
                d.rectangle(box, fill=fill, outline=stroke, width=sw if stroke else 0)
        elif t == "line":
            if e.get("dash") and stroke:
                dashed([(e["x1"], e["y1"]), (e["x2"], e["y2"])], stroke, e["sw"], e["dash"])
            elif stroke:
                d.line([(e["x1"] * k, e["y1"] * k), (e["x2"] * k, e["y2"] * k)], fill=stroke, width=sw)
        elif t == "poly":
            pts = [(x * k, y * k) for x, y in e["pts"]]
            if e["closed"]:
                d.polygon(pts, fill=fill)
                if stroke and sw:
                    d.line(pts + [pts[0]], fill=stroke, width=sw, joint="curve")
            elif stroke:
                if e.get("dash"):
                    dashed(e["pts"], stroke, e["sw"], e["dash"])
                else:
                    d.line(pts, fill=stroke, width=sw, joint="curve")
        elif t == "circle":
            box = [(e["cx"] - e["r"]) * k, (e["cy"] - e["r"]) * k, (e["cx"] + e["r"]) * k, (e["cy"] + e["r"]) * k]
            d.ellipse(box, fill=fill, outline=stroke, width=sw if stroke else 0)
        elif t == "image":
            with Image.open(io.BytesIO(base64.b64decode(e["png_b64"]))) as source:
                pixels = source.convert("RGBA").resize((max(1, round(e["w"] * k)), max(1, round(e["h"] * k))), Image.LANCZOS)
                im.paste(pixels, (round(e["x"] * k), round(e["y"] * k)), pixels)
        elif t == "text":
            for (x, y, s, size, style, color, weight, rot) in text_runs_layout(e):
                xx, yy = x, y
                for seg in re.findall(r"[㐀-鿿豈-﫿＀-￯、-〿]+|[^㐀-鿿豈-﫿＀-￯、-〿]+", s):
                    cj = bool(T.CJK_RE.match(seg[0]))
                    f = pil_font(style, size, cj)
                    if rot:
                        tw = int(T.width(seg, size, style) * k) + 8
                        asc = int(size * k * 1.0) + 2
                        th = int(size * k * 1.5) + 4
                        tmp = Image.new("RGBA", (tw + 8, th + 8), (0, 0, 0, 0))
                        ImageDraw.Draw(tmp).text((4, 4 + asc), seg, font=f, fill=hex_rgb(color, (0, 0, 0)) + (255,), anchor="ls")
                        tmp = tmp.rotate(90, expand=True)
                        # baseline start (4, 4+asc) -> (4+asc, w-4)
                        im.paste(tmp, (int(round(x * k)) - (4 + asc), int(round(yy * k)) - (tmp.size[1] - 4)), tmp)
                        yy -= T.width(seg, size, style)
                        continue
                    d.text((xx * k, y * k), seg, font=f, fill=hex_rgb(color, (0, 0, 0)), anchor="ls")
                    xx += T.width(seg, size, style)
    return im.resize((W, H), Image.LANCZOS) if ss > 1 else im


# ------------------------------------------------------------------------------------------------ PDF (pymupdf vector, embedded fonts)
def to_pdf(scene, path, width_mm=None):
    import pymupdf
    px = 72.0 / 96.0 if width_mm is None else 72.0 * width_mm / (25.4 * scene.w)
    doc = pymupdf.open()
    page = doc.new_page(width=scene.w * px, height=scene.h * px)
    bg = hex_rgb(scene.bg, (255, 255, 255))
    page.draw_rect(page.rect, color=None, fill=tuple(c / 255.0 for c in bg))
    fonts = T.find_fonts()
    names = {}
    embedded = set()

    def fname(style, cjk=False):
        key = "cjk" if cjk else (style if style in ("italic", "bold") else "regular")
        if key not in names:
            fp = fonts.get(key)
            nm = "F%d" % len(names)
            try:
                page.insert_font(fontname=nm, fontfile=fp)
                embedded.add(os.path.basename(fp))
            except Exception:
                nm = {"italic": "helv", "bold": "hebo"}.get(key, "helv") if not cjk else "china-s"
            names[key] = nm
        return names[key]

    def col(c):
        r = hex_rgb(c)
        return tuple(x / 255.0 for x in r) if r else None

    def dashes(d):
        if not d:
            return None
        nums = [float(x) * px for x in re.findall(r"[\d.]+", d)]
        return "[%s] 0" % " ".join("%.2f" % n for n in nums) if nums else None
    for e in _flat(scene):
        t = e["t"]
        sh = page.new_shape()
        fill, stroke = col(e.get("fill")), col(e.get("stroke"))
        w = e.get("sw", 1.5) * px
        if t == "rect":
            r = pymupdf.Rect(e["x"] * px, e["y"] * px, (e["x"] + e["w"]) * px, (e["y"] + e["h"]) * px)
            rad = min(0.5, e.get("rx", 0) / max(min(e["w"], e["h"]), 1)) if e.get("rx", 0) else None
            sh.draw_rect(r, radius=rad)
            sh.finish(color=stroke, fill=fill, width=w if stroke else 0, dashes=dashes(e.get("dash")), fill_opacity=e.get("opacity", 1.0), stroke_opacity=1.0)
        elif t == "line":
            sh.draw_line((e["x1"] * px, e["y1"] * px), (e["x2"] * px, e["y2"] * px))
            sh.finish(color=stroke, width=w, dashes=dashes(e.get("dash")), closePath=False)
        elif t == "poly":
            pts = [pymupdf.Point(x * px, y * px) for x, y in e["pts"]]
            sh.draw_polyline(pts)
            sh.finish(color=stroke, fill=fill if e["closed"] else None, width=w if stroke else 0, dashes=dashes(e.get("dash")), closePath=e["closed"])
        elif t == "circle":
            sh.draw_circle(pymupdf.Point(e["cx"] * px, e["cy"] * px), e["r"] * px)
            sh.finish(color=stroke, fill=fill, width=w if stroke else 0, dashes=dashes(e.get("dash")))
        elif t == "image":
            box = pymupdf.Rect(e["x"] * px, e["y"] * px, (e["x"] + e["w"]) * px, (e["y"] + e["h"]) * px)
            page.insert_image(box, stream=base64.b64decode(e["png_b64"]), keep_proportion=e.get("preserve_aspect", True))
            continue
        elif t == "text":
            for (x, y, s, size, style, color, weight, rot) in text_runs_layout(e):
                xx, yy = x, y
                for seg in re.findall(r"[㐀-鿿豈-﫿＀-￯、-〿]+|[^㐀-鿿豈-﫿＀-￯、-〿]+", s):
                    cj = bool(T.CJK_RE.match(seg[0]))
                    fn = fname(style, cj)
                    if rot:
                        page.insert_text(pymupdf.Point(x * px, yy * px), seg, fontname=fn, fontsize=size * px, color=col(color) or (0, 0, 0), rotate=90)
                        yy -= T.width(seg, size, style)
                        continue
                    else:
                        page.insert_text(pymupdf.Point(xx * px, y * px), seg, fontname=fn, fontsize=size * px, color=col(color) or (0, 0, 0))
                    xx += T.width(seg, size, style)
            continue
        sh.commit()
    doc.set_metadata({"title": scene.title[:120], "creator": "figure ledger", "producer": "", "creationDate": "D:20240101000000Z", "modDate": "D:20240101000000Z"})
    doc.save(path, deflate=True, garbage=3)
    fonts_in_pdf = sorted({f[3] for f in pymupdf.open(path)[0].get_fonts()})
    return {"embedded_font_files": sorted(embedded), "fonts_in_pdf": fonts_in_pdf}


# ------------------------------------------------------------------------------------------------ pixel inspection
def check_png(im, scene, width_mm=None, min_pt=6.0):
    """pixel and layout facts about the exported raster -> dict with issues"""
    import numpy as np
    a = np.asarray(im.convert("RGB")).astype(int)
    H, W = a.shape[:2]
    bg = np.array(hex_rgb(scene.bg, (255, 255, 255)))
    diff = np.abs(a - bg).sum(axis=2) > 40
    ink = float(diff.mean())
    issues = []
    ys, xs = np.where(diff)
    box = [int(xs.min()), int(ys.min()), int(xs.max()), int(ys.max())] if len(xs) else None
    if ink < 0.005:
        issues.append(("error", "BLANK_EXPORT", "the exported image is almost blank (%.2f%% ink)" % (ink * 100)))
    margin = max(int(0.01 * min(W, H)), 4)
    if box and (box[0] <= 1 or box[1] <= 1 or box[2] >= W - 2 or box[3] >= H - 2):
        issues.append(("error", "INK_AT_EDGE", "drawing touches the image edge (clipped?): bbox %s of %dx%d" % (box, W, H)))
    elif box and (box[0] < margin or box[1] < margin or box[2] > W - margin or box[3] > H - margin):
        issues.append(("warn", "TIGHT_MARGIN", "less than %d px margin around the drawing" % margin))
    colors = len({tuple(c) for c in (a.reshape(-1, 3)[:: max(1, (H * W) // 40000)] // 32)})
    sizes = [e["size"] for e in _flat(scene) if e["t"] == "text" and e["label"].strip()]
    eff = None
    if width_mm and sizes:
        pt_per_px = (width_mm / 25.4 * 72.0) / scene.w
        eff = round(min(sizes) * pt_per_px, 1)
        if eff < min_pt:
            need_mm = min_pt / (min(sizes) * 1.0) * scene.w / 72.0 * 25.4
            issues.append(("warn", "SMALL_TEXT_AT_PRINT_SIZE", "smallest text is %.1f pt at %.0f mm width (minimum %.0f pt): the current figure needs a print width of at least %.1f mm. For a fixed print width, shorten labels or enlarge the type." % (eff, width_mm, min_pt, need_mm)))
    return {"size_px": [W, H], "ink_fraction": round(ink, 4), "ink_bbox": box, "color_bins": colors, "min_text_pt_at_print": eff, "issues": issues}


# ------------------------------------------------------------------------------------------------ composition
def shift(el, dx, dy, prefix=""):
    """deep copy of an element moved by (dx, dy) with ids prefixed (to place a sub-figure on a bigger canvas)"""
    e = dict(el)
    if "id" in e:
        e["id"] = prefix + e["id"]
    t = e["t"]
    if t in ("rect", "text", "image"):
        e["x"] += dx
        e["y"] += dy
    elif t == "line":
        e["x1"] += dx
        e["x2"] += dx
        e["y1"] += dy
        e["y2"] += dy
    elif t == "poly":
        e["pts"] = [(x + dx, y + dy) for x, y in e["pts"]]
    elif t == "circle":
        e["cx"] += dx
        e["cy"] += dy
    elif t == "g":
        e["kids"] = [shift(k, dx, dy, prefix) for k in e["kids"]]
    return e


def place(parent, child, dx, dy, prefix, layer_map=None):
    """copy every layer of `child` into `parent` at (dx, dy); layer names become prefix-layer unless layer_map says otherwise"""
    for name, els in child.layers:
        tgt = (layer_map or {}).get(name, name)
        for e in els:
            parent.add(tgt, shift(e, dx, dy, prefix))
