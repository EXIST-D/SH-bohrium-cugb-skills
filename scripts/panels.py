"""panels - several things on one canvas: multi-panel chart figures and the graphical abstract.

compose_charts(): chart scenes on a grid with panel letters A, B, C (each chart keeps its own element ids, prefixed with the panel).
abstract():       panels in reading order (problem -> method -> result -> conclusion ...), each with a heading, claim cards that cite their sources, optional big-number callouts (value + unit),
                  an embedded chart (rebuilt at the panel's width, so its text keeps its size) and an optional mini diagram of the nodes assigned to the panel.
Every claim card is checked against its cited text: numbers and units, entity-like names, and a content-word overlap.  Nothing here calls a model.
"""
from __future__ import annotations

import base64
import hashlib
import io
import math
from pathlib import Path
import re
from decimal import Decimal, DecimalException, ROUND_HALF_UP, localcontext

import fk_text as T
import scene as S
import fsrc
from fspec import split_source
import nlib
import charts as CH
import figdraw as FD

ROLE_FILL = {"problem": "#FDECEA", "method": "#E8F1FA", "result": "#E8F5E9", "conclusion": "#FFF4D6", "context": "#F1EDF7", "other": "#F2F2F2"}
ROLE_EDGE = {"problem": "#C0392B", "method": "#1F6FB2", "result": "#2E7D32", "conclusion": "#B7791F", "context": "#6A3D9A", "other": "#666666"}
STOP = set("the and for that with from this were was are has have had its their into onto than then which while when after before between during using used use within without under over these those also both each other such been being can may more most not only per via our".split())


def issue(level, code, where, msg):
    return {"level": level, "code": code, "where": where, "msg": msg}


def compose_charts(built, cols=None, gap=28, letters=True, bg="#ffffff", title=None):
    """built: list of (cid, result of charts.build); -> (Scene, issues, info)"""
    ok = [(cid, r) for cid, r in built if r.get("scene") is not None]
    issues = []
    if not ok:
        return None, [issue("error", "NO_CHART", "figure", "no chart could be drawn")], {}
    n = len(ok)
    cols = cols or (1 if n == 1 else 2 if n in (2, 4) else 3)
    rows = (n + cols - 1) // cols
    cw = [max(r["scene"].w for k, (cid, r) in enumerate(ok) if k % cols == c) for c in range(cols)]
    rh = [max(r["scene"].h for k, (cid, r) in enumerate(ok) if k // cols == rr) for rr in range(rows)]
    pad = 18
    W = sum(cw) + gap * (cols - 1) + 2 * pad
    H = sum(rh) + gap * (rows - 1) + 2 * pad + (34 if title else 0)
    sc = S.Scene(W, H, bg=bg, title=title or "Figure", lang=ok[0][1]["scene"].lang)
    x0 = pad
    pos = {}
    y = pad + (34 if title else 0)
    ys = []
    for rr in range(rows):
        ys.append(y)
        y += rh[rr] + gap
    xs = []
    x = pad
    for c in range(cols):
        xs.append(x)
        x += cw[c] + gap
    for k, (cid, r) in enumerate(ok):
        dx, dy = xs[k % cols], ys[k // cols]
        S.place(sc, r["scene"], dx, dy, "p%s-" % cid, layer_map=None)
        if letters and n > 1:
            sc.add("panel-letters", S.text("panel-letter-%s" % cid, dx + 4, dy + 22, chr(65 + k), size=20, fill="#000", anchor="start", weight="bold", role="panel-letter"))
        pos[cid] = [dx, dy, r["scene"].w, r["scene"].h]
    if title:
        sc.add("title", S.text("title", W / 2.0, 28, title, size=18, fill="#111", weight="bold"))
    return sc, issues, {"canvas": [W, H], "panels": pos, "cols": cols}


# ------------------------------------------------------------------------------------------------ graphical abstract
def measurement_decimal(value):
    """Read a numeric literal exactly, using the same comma convention as tables."""
    value = value.strip().replace("−", "-")
    match = re.fullmatch(
        r"([-+]?(?:[0-9]+(?:[.,][0-9]+)*|\.[0-9]+))([eE][-+]?[0-9]+)?",
        value,
    )
    if not match:
        return None
    mantissa, exponent = match.groups()
    if re.fullmatch(r"[-+]?[0-9]{1,3}(?:,[0-9]{3})+(?:\.[0-9]+)?", mantissa):
        mantissa = mantissa.replace(",", "")
    elif re.fullmatch(r"[-+]?[0-9]+,[0-9]+", mantissa):
        mantissa = mantissa.replace(",", ".")
    elif not re.fullmatch(r"[-+]?(?:[0-9]+(?:\.[0-9]+)?|\.[0-9]+)", mantissa):
        return None
    try:
        return Decimal(mantissa + (exponent or ""))
    except DecimalException:
        return None


def measurement_values(text):
    text = nlib.CITE_RE.sub(" ", nlib.norm(text))
    return {measurement_decimal(literal) for literal in
            re.findall(r"(?<![A-Za-z0-9_.])[-+]?(?:[0-9]+(?:[.,][0-9]+)*|\.[0-9]+)"
                       r"(?:[eE][-+]?[0-9]+)?(?![0-9]|[.,][0-9.])", text)}


def parse_item(raw):
    """'- text | source: @E003.1 @fig:2 | value: 62 % | kind: generic'  ->  dict"""
    parts = [p.strip() for p in raw.split("|")]
    it = {"text": parts[0], "anchors": [], "value": None, "unit": None, "kind": None, "raw": raw}
    for p in parts[1:]:
        m = re.match(r"^(source|src|value|unit|kind|label|context|compare|group|match|ignore|places)\s*:\s*(.*)$", p, re.I)
        if not m:
            it["anchors"] += [a for a in re.findall(r"@([\w:.\-#]+)", p)]
            continue
        k, v = m.group(1).lower(), m.group(2)
        if k in ("source", "src"):
            it["anchors"] += re.findall(r"@([\w:.\-#]+)", v)
        elif k == "value":
            mv = re.match(r"^\s*([-+−]?[0-9.][0-9.,]*(?:[eE][-+−]?[0-9]+)?)\s*(.*)$", v)
            if mv:
                it["value"], it["unit"] = mv.group(1), mv.group(2).strip() or None
            else:
                it["value"], it["unit"] = v.strip(), None
        elif k == "unit":
            it["unit"] = v.strip()
        elif k == "kind":
            it["kind"] = v.strip().lower()
        elif k == "label":
            it["label"] = v.strip()
        elif k == "context":
            it["context"] = [field.strip() for field in v.split(";") if field.strip()]
        elif k in ("compare", "group", "match", "ignore", "places"):
            it[k] = v.strip()
    return it


def content_words(s):
    return {w for w in re.findall(r"[A-Za-z][A-Za-z\-]{3,}", s.lower()) if w not in STOP}


def comparison(it, where, index, cells):
    """Derive an evidence card from two comparable measurements, preserving both records."""
    def reject(message):
        return [issue("error", "COMPARISON_INVALID", where, message)]

    method = it["compare"]
    if method not in ("difference", "percent_change") or it.get("value") is not None or it.get("unit"):
        return reject("derive the value and unit from two cells using difference or percent_change")
    if nlib.numbers(it["text"], drop_refs=False):
        return reject("give the comparison a descriptive label without a manually supplied number")
    if len(cells) != 2 or len(it["anchors"]) != 2:
        return reject("cite the baseline and comparison cells in that order")
    before, after = cells
    if any(before.get(k) != after.get(k) for k in ("table", "header", "unit")) or before["row"] == after["row"]:
        return reject("comparison requires distinct rows from one measurement column")
    table = index.table(before["table"])
    headers = table["header"]
    if len(headers) != len(set(headers)):
        return reject("duplicate column names make the source measurements ambiguous")
    left, right = [dict(zip(headers, table["rows"][c["row"] - 1])) for c in cells]
    group = it.get("group")
    column = before["header"]
    if not left.get(group) or not right.get(group) or left[group] == right[group] or group == column:
        return reject("name a grouping column with different nonempty values")
    match = [col.strip() for col in it.get("match", "").split(";") if col.strip()]
    ignored = [col.strip() for col in it.get("ignore", "").split(";") if col.strip()]
    other = set(headers) - {column, group}
    if set(match) & set(ignored) or (set(match) | set(ignored)) - other:
        return reject("match and ignore must name distinct source columns other than the measurement and group")
    if any(not left[col] or not right[col] or left[col] != right[col] for col in match):
        return reject("matched conditions differ or are missing")
    comparable = set(match)
    differing = [col for col in headers if col in other - comparable - set(ignored) and left[col] != right[col]]
    if differing:
        return reject("unexplained differing columns: %s. Match all conditions; explicitly ignore only non-condition columns such as uncertainty or record IDs" %
                      ", ".join(differing))
    places = it.get("places")
    if places is not None and not re.fullmatch(r"[0-6]", places):
        return reject("places must be an integer from 0 to 6")
    raw_unit = before.get("unit") or ""
    same_conditions = {col: left[col] for col in headers if col in other - set(ignored) and left[col] and left[col] == right[col]}
    try:
        a, b = [Decimal(c["text"].strip().replace("−", "-")) for c in cells]
        if not a.is_finite() or not b.is_finite() or (method == "percent_change" and a <= 0):
            return reject("measurements must be finite and relative change requires a positive baseline")
        with localcontext() as ctx:
            ctx.rounding = ROUND_HALF_UP
            ctx.prec = max(36, len(a.as_tuple().digits) + 8, len(b.as_tuple().digits) + 8)
            delta = b-a
            unit = "pp" if raw_unit == "%" else raw_unit
            formula = "target - baseline"
            if method == "percent_change":
                delta, unit = (delta/a)*100, "%"
                formula = "100 × (target - baseline) / baseline"
            value = format(delta, ".5g") if places is None else format(delta, ".%df" % int(places))
    except (DecimalException, ValueError):
        return reject("measurement cells and the computed comparison must be usable decimal numbers")
    if len(value) > 40 or any(len(str(v)) > 40 for v in (a, b)):
        return reject("comparison formatting is too long for a numeric card")
    it["value"], it["unit"] = value, unit
    it["caption"] = "%s, %s: %s %s%s → %s %s%s" % (column, method.replace("_", " "), left[group], a,
                                                        " "+raw_unit if raw_unit else "", right[group], b,
                                                        " "+raw_unit if raw_unit else "")
    if same_conditions:
        it["caption"] += " · " + ", ".join(k+"="+v for k, v in same_conditions.items())
    def operand(cell, record, value):
        return {"anchor": cell["anchor"], "table": cell["table"], "file": table.get("file"),
                "row": cell["row"], "column": column, "group": record[group],
                "value": str(value), "unit": raw_unit}
    it["derivation"] = {"operation": method, "formula": formula,
                        "baseline": operand(before, left, a), "target": operand(after, right, b),
                        "exact": str(delta), "display": value + (" " + unit if unit else ""),
                        "places": int(places) if places is not None else None, "matched": same_conditions,
                        "ignored": {col: [left[col], right[col]] for col in ignored}}
    return []


def verify_item(it, where, index):
    out = []
    txt, bad = "", []
    texts = []
    cells = []
    for a in it["anchors"]:
        r = index.resolve(a)
        if r:
            if r.get("kind") == "cell":
                cells.append(r)
            texts.append(r["text"] + ((" " + r["unit"]) if r.get("unit") else "") + ((" " + r["header"]) if r.get("header") else ""))
        else:
            bad.append(a)
    txt = "\n".join(texts)
    for a in bad:
        out.append(issue("error", "BAD_ANCHOR", where, "anchor '%s' does not exist in the sources" % a))
    if "compare" in it:
        return out + comparison(it, where, index, cells)
    if not it["anchors"]:
        if (it.get("kind") != "generic" or it.get("value") is not None
                or it.get("unit") or nlib.numbers(it["text"], drop_refs=False)):
            out.append(issue("error", "ITEM_NO_SOURCE", where,
                             "cite measurements and numeric claims; generic cards may contain only unquantified labels"))
        return out
    if not txt:
        return out
    ev_nums = set(nlib.numbers_ev(txt))
    displayed_label = (it.get("label") or "") if it.get("value") is not None else ""
    body_numbers = [nlib.norm_num(match.group(0)) for match in
                    re.finditer(r"(?<![A-Za-z0-9_.\-])\d+(?:[.,]\d+)?(?![A-Za-z0-9_\-])", it["text"])]
    wordings = [(n, it["text"]) for n in body_numbers]
    wordings.extend((n, displayed_label) for n in nlib.numbers(T.plain(displayed_label)))
    for n, wording in dict.fromkeys(wordings):
        if n not in ev_nums:
            out.append(issue("error", "NUMBER_NOT_IN_SOURCE", where, "number %s in '%s' is not in the cited text" % (n, wording[:60])))
    if it.get("value") is not None:
        vn = measurement_decimal(it["value"])
        if vn is None:
            return out + [issue("error", "CALLOUT_VALUE_INVALID", where, "give one numeric literal and its measurement unit")]
        matched_cells = [c for c in cells if
            measurement_decimal(c["text"]) == vn and
            (not it.get("unit") or "".join(it["unit"].split()) == "".join((c.get("unit") or "").split()))
        ]
        if cells and not matched_cells:
            out.append(issue("error", "CALLOUT_CELL_MISMATCH", where, "the callout value and unit must come from the same cited cell"))
        for name in sorted({cell["table"] for cell in matched_cells}):
            rows = sorted({cell["row"] for cell in cells if cell["table"] == name})
            if len(rows) > 1:
                out.append(issue("error", "CALLOUT_ROW_MISMATCH", where,
                                 "the measurement and its context must come from one row of %s; cited rows %s" %
                                 (name, ", ".join(map(str, rows)))))
        if it.get("context"):
            records = {(cell["table"], cell["row"]) for cell in matched_cells}
            if len(records) != 1:
                out.append(issue("error", "CALLOUT_ROW_AMBIGUOUS", where, "context needs one source row with the displayed measurement"))
            else:
                name, ri = records.pop()
                table = index.table(name)
                row = dict(zip(table["header"], table["rows"][ri-1]))
                labels = []
                for field in it["context"]:
                    column, exact, expected = field.partition("=")
                    value = row.get(column.strip())
                    if not value or (exact and expected.strip() != value):
                        out.append(issue("error", "CALLOUT_CONTEXT_MISMATCH", where, "check field '%s' in %s row %d" % (field, name, ri)))
                    else:
                        labels.append(column.strip() + " = " + value)
                it["caption"] = " · ".join([it.get("label") or matched_cells[0]["header"], *labels])
        if not cells and vn not in measurement_values(txt):
            out.append(issue("error", "VALUE_NOT_IN_SOURCE", where, "value %s is not in the cited text" % it["value"]))
        elif not cells and it.get("unit") and not re.search(re.escape(it["unit"].strip()), txt, re.I) and not re.search(re.escape(re.sub(r"\s+", "", it["unit"])), re.sub(r"\s+", "", txt), re.I):
            out.append(issue("error", "UNIT_NOT_IN_SOURCE", where, "unit '%s' of value %s does not occur in the cited text" % (it["unit"], it["value"])))
        it.setdefault("caption", displayed_label or it["text"])
    ents = []
    for m in fsrc.ENTITY.finditer(T.plain(it["text"] + " " + displayed_label)):
        e = m.group(0)
        if e in ("DNA", "RNA", "ATP", "PDF", "SVG", "PNG", "The", "In"):
            continue
        if re.fullmatch(r"[A-Z][a-z]+", e):
            continue
        ents.append(e)
    miss = [e for e in dict.fromkeys(ents) if not re.search(r"(?<![A-Za-z0-9])" + re.escape(e) + r"(?![A-Za-z0-9])", txt, re.I)]
    if miss:
        out.append(issue("error", "ENTITY_NOT_IN_SOURCE", where, "name(s) %s in the card or its displayed label do not occur in the cited text" % ", ".join(miss)))
    cw = content_words(it["text"])
    if len(cw) >= 3:
        have = content_words(txt)
        ratio = len(cw & have) / float(len(cw))
        if ratio < 0.34:
            out.append(issue("warn", "CLAIM_WEAK_SUPPORT", where, "only %d%% of the content words of '%s' occur in the cited text: check that the source says this" % (ratio * 100, it["text"][:60])))
    return out


def source_image(panel, index):
    """Embed a declared image crop without altering its measurement pixels."""
    from PIL import Image, ImageOps

    name = panel["source_image"]
    path = getattr(index, "assets", {}).get(name)
    if path is None:
        raise ValueError("name an actual PNG, JPEG or PDF relative to the input directory")
    original = Path(path).read_bytes()
    is_pdf = Path(path).suffix.lower() == ".pdf"
    page = panel.get("image_page", "")
    crop_text = panel.get("crop")
    crop = None
    if crop_text:
        parts = re.split(r"[;,\s]+", crop_text.strip())
        if len(parts) != 4:
            raise ValueError("crop needs left, top, right, bottom")
        crop = [float(part) for part in parts]
        if not all(math.isfinite(v) for v in crop) or not 0 <= crop[0] < crop[2] or not 0 <= crop[1] < crop[3]:
            raise ValueError("crop bounds must be finite, increasing and nonnegative")
    if is_pdf:
        import pymupdf
        if not re.fullmatch(r"[1-9]\d*", page):
            raise ValueError("select the PDF's one-based image_page")
        with pymupdf.open(stream=original, filetype="pdf") as document:
            number = int(page)
            if number > len(document):
                raise ValueError("image_page exceeds the PDF page count")
            source = document[number - 1]
            rectangle = pymupdf.Rect(crop) if crop else source.rect
            if not source.rect.contains(rectangle):
                raise ValueError("crop lies outside the visible PDF page")
            crop = list(rectangle)
            if rectangle.width * rectangle.height > 2_000_000:
                raise ValueError("PDF crop is too large for the 180 dpi preview")
            pixmap = source.get_pixmap(clip=rectangle, dpi=180, alpha=False)
            png = pixmap.tobytes("png")
            size = [pixmap.width, pixmap.height]
    else:
        if page:
            raise ValueError("image_page is used only with PDFs")
        with Image.open(io.BytesIO(original)) as file:
            if file.width * file.height > 20_000_000:
                raise ValueError("source image has more than 20 million pixels")
            image = ImageOps.exif_transpose(file)
            if crop and (not all(v == int(v) for v in crop) or crop[2] > image.width or crop[3] > image.height):
                raise ValueError("PNG or JPEG crop must have integer pixel bounds inside the source image")
            crop = [int(v) for v in crop] if crop else [0, 0, image.width, image.height]
            retained = image.crop(crop)
            retained = retained.convert("RGBA" if "A" in retained.getbands() or "transparency" in retained.info else "RGB")
            buf = io.BytesIO()
            retained.save(buf, format="PNG")
            png = buf.getvalue()
            size = list(retained.size)
    if not all(size):
        raise ValueError("the selected crop has no readable pixels")
    return {"record": {"source_file": name, "sha256": hashlib.sha256(original).hexdigest(),
                       "crop": crop, "crop_unit": "pt" if is_pdf else "px", "page": int(page) if page else None,
                       "pixels": size, "pixel_sha256": hashlib.sha256(png).hexdigest()},
            "png_b64": base64.b64encode(png).decode("ascii")}


LENGTH_MM = {"Å": 1e-7, "nm": 1e-6, "µm": 1e-3, "μm": 1e-3, "um": 1e-3,
             "mm": 1, "cm": 10, "m": 1000}


def bitmap_calibration(record, source, index, axis=None):
    """Resolve paired distance and pixel cells tied to a specific source bitmap."""
    anchors, quote = split_source(source)
    cells = [index.resolve(a) for a in anchors]
    if (record["crop_unit"] != "px" or len(cells) != 2 or quote
            or any(not cell or cell["kind"] != "cell" for cell in cells)):
        raise ValueError("cite a calibrated physical distance and its horizontal pixel count in the bitmap's source record")
    physical, pixels = cells
    if (physical["table"], physical["row"]) != (pixels["table"], pixels["row"]):
        raise ValueError("both calibration values must come from the same record")
    unit = physical.get("unit")
    if unit not in LENGTH_MM or pixels.get("unit") not in ("px", "pixel", "pixels"):
        raise ValueError("use source column headers with a physical length unit and an explicit pixel unit")
    source_table = index.table(physical["table"])
    columns = source_table["header"]
    if len(columns) != len(set(columns)) or "Image" not in columns:
        raise ValueError("the calibration table must have unique columns and an Image filename column")
    row = source_table["rows"][physical["row"] - 1]
    if row[columns.index("Image")] != record["source_file"]:
        raise ValueError("calibration record is for a different image")
    if axis and ("Axis" not in columns or row[columns.index("Axis")].casefold() != axis):
        raise ValueError("an equal-field comparison needs distinct X and Y calibration rows")
    values = [physical["text"], pixels["text"]]
    if not all(CH.NUMERIC_TOKEN.fullmatch(v.strip()) and "," not in v for v in values):
        raise ValueError("calibrated distance and pixel distance must be positive decimal numbers")
    distance, pixel_count = map(CH.num, values)
    if not all(v is not None and math.isfinite(v) and v > 0 for v in (distance, pixel_count)):
        raise ValueError("calibrated distance and pixel distance must be positive and finite")
    return {"anchors": anchors, "unit": unit, "distance": distance, "pixels": pixel_count}


def source_scale(panel, image, index):
    """Compute an editable scale bar from a bitmap's horizontal calibration."""
    record = image["record"]
    calibration = bitmap_calibration(record, panel.get("scale_source", ""), index,
                                     axis="x" if panel.get("comparison_group") else None)
    unit, distance, pixel_count = calibration["unit"], calibration["distance"], calibration["pixels"]
    raw_length = panel.get("scale_length", "").strip()
    if not CH.NUMERIC_TOKEN.fullmatch(raw_length) or "," in raw_length:
        raise ValueError("scale_length must be a positive decimal number")
    length = CH.num(raw_length)
    if length is None or not math.isfinite(length) or length <= 0:
        raise ValueError("scale_length must be positive and finite")
    source_pixels = length * (pixel_count / distance)
    if not 0 < source_pixels <= record["pixels"][0]:
        raise ValueError("physical bar length is outside the width of this crop")
    display_w = image["w"] * source_pixels / record["pixels"][0]
    if display_w < 4:
        raise ValueError("calibrated bar would be shorter than four display pixels")
    ident = "source-image-" + panel["id"]
    unit = unit.replace("μ", "µ")
    label = "%s %s" % (raw_length.replace("−", "-"), unit)
    return {"element": ident + "-scale", "label_element": ident + "-scale-label",
            "anchors": calibration["anchors"], "length": length, "unit": unit, "label": label,
            "calibration_distance": distance, "calibration_pixels": pixel_count,
            "source_pixels": source_pixels, "display_px": display_w}


def compare_images(cells, index, columns, max_width, max_height, fs, issues):
    """Fit independently calibrated crops to the same field without changing their bytes."""
    groups = {}
    for j, cell in enumerate(cells):
        name = (cell["p"].get("comparison_group") or "").strip()
        if name:
            groups.setdefault(name, []).append(j)
    for name, members in groups.items():
        pair = [cells[j] for j in members]
        try:
            if len(members) != 2 or members[1] != members[0] + 1 or members[0] // columns != members[1] // columns:
                raise ValueError("place exactly two adjacent image panels in the same row")
            images, fields, calibration_y, bars = [], [], [], []
            for cell in pair:
                image = cell["image"]
                scale = image["record"].get("scale_bar") if image else None
                if not scale:
                    raise ValueError("each image needs a verified horizontal scale bar")
                vertical = bitmap_calibration(image["record"], cell["p"].get("scale_y_source", ""), index, axis="y")
                px_w, px_h = image["record"]["pixels"]
                field_w = px_w * (scale["calibration_distance"] / scale["calibration_pixels"]) * LENGTH_MM[scale["unit"]]
                field_h = px_h * (vertical["distance"] / vertical["pixels"]) * LENGTH_MM[vertical["unit"]]
                if not all(math.isfinite(v) and v > 0 for v in (field_w, field_h)):
                    raise ValueError("the image field needs finite, positive physical dimensions")
                fields.append((field_w, field_h))
                calibration_y.append(vertical)
                bars.append(scale["length"] * LENGTH_MM[scale["unit"]])
                images.append(image)
            if not all(math.isclose(a, b, rel_tol=1e-6) for a, b in zip(*fields)):
                raise ValueError("the selected images have different physical fields")
            if not math.isclose(*bars, rel_tol=1e-6):
                raise ValueError("the two scale bars must represent the same physical length")
            fw, fh = fields[0]
            ratio = min(max_width / fw, max_height / fh)
            width, height = fw * ratio, fh * ratio
            if not all(math.isfinite(v) and v >= 4 for v in (width, height)):
                raise ValueError("the physical field cannot fit the panel legibly")
            common_start = max(cell["head_h"] for cell in pair)
            display_unit = images[0]["record"]["scale_bar"]["unit"]
            display_field = [v / LENGTH_MM[display_unit] for v in (fw, fh)]
            label = "Equal field: %g × %g %s" % (*display_field, display_unit)
            label_lines = T.wrap(label, max_width, fs)
            for cell, image, vertical in zip(pair, images, calibration_y):
                old_height = image["h"]
                image.update(w=width, h=height, comparison_label=label, comparison_lines=label_lines)
                scale = image["record"]["scale_bar"]
                scale["display_px"] = width * scale["source_pixels"] / image["record"]["pixels"][0]
                image["record"]["comparison"] = {
                    "group": name, "status": "equal", "field_mm": [fw, fh],
                    "display_field": display_field, "display_unit": display_unit,
                    "y_calibration": vertical, "display_px": [width, height],
                    "label_element": "source-image-" + cell["p"]["id"] + "-comparison",
                    "anchors": scale["anchors"] + vertical["anchors"],
                }
                entry = next(item for item in cell["body"] if item[0] == "source_image")
                cell["body"].remove(entry)
                lead = common_start - cell["head_h"]
                image["comparison_offset"] = lead
                added = lead + len(label_lines) * fs * 1.3 + 4
                delta = height - old_height + added
                cell["body"].insert(0, (entry[0], image, entry[2] + delta, entry[3]))
                cell["h"] += delta
        except ValueError as exc:
            issues.append(issue("error", "SOURCE_COMPARISON_INVALID", "comparison " + name, str(exc)))
            for cell in pair:
                image = cell["image"]
                if not image:
                    continue
                image["record"]["comparison"] = {"group": name, "status": "unverified", "reason": str(exc)}
                label = "Equal field unverified"
                lines = T.wrap(label, max_width, fs)
                image.update(comparison_label=label, comparison_lines=lines)
                extra = len(lines) * fs * 1.3 + 4
                cell["body"] = [(kind, value, h + extra if value is image else h, text)
                                for kind, value, h, text in cell["body"]]
                cell["h"] += extra


def abstract(spec, index, fig, cfgs):
    """-> dict(scene, issues, info, datamaps)"""
    issues = []
    panels = sorted(spec["panels"], key=lambda p: (float(p["order"]) if str(p.get("order", "")).replace(".", "", 1).isdigit() else 1e9, spec["panels"].index(p)))
    if not panels:
        return {"scene": None, "issues": [issue("error", "NO_PANELS", "figure", "a graphical abstract needs `=== panel` blocks")], "info": {}, "datamaps": {}}
    n = len(panels)
    cols = int(fig.get("columns") or (n if n <= 4 else (n + 1) // 2))
    rows = (n + cols - 1) // cols
    W = int(fig.get("width_px") or max(900, 300 * cols))
    gap, pad = 40, 20
    pw = (W - 2 * pad - gap * (cols - 1)) / float(cols)
    print_width = float(fig.get("width_mm") or 180)
    print_minimum = float(fig.get("min_font_pt") or 6)
    # Size the typography before wrapping and positioning the cards. Keep
    # compact designs usable when an unusually small page cannot fit the target.
    requested_fs = math.ceil(print_minimum * W * 25.4 / (72 * print_width)) if print_width > 0 else 13
    fs = max(13, min(20, requested_fs))
    sc = S.Scene(W, 100, bg=fig.get("bg", "#ffffff"), title=fig.get("title") or "Graphical abstract", lang=fig.get("lang", "en"))
    title = fig.get("title")
    y0 = pad
    if title:
        title_size, line_height = fs + 7, 1.25
        title_lines = T.wrap(title, W - 2 * pad, title_size, "bold")
        y0 += 46 + (len(title_lines) - 1) * title_size * line_height
        sc.add("title", S.text("title", W / 2.0, 34, title, size=title_size, fill="#111",
                               weight="bold", lines=title_lines, lh=line_height))
    cells = []
    datamaps = {}
    all_nodes, all_edges = [], []
    diagram_elements = {"node": {}, "edge": {}}
    panel_ids = {panel["id"] for panel in panels}
    node_panels = {node["id"]: node.get("group") for node in spec["nodes"]}
    for node, panel in node_panels.items():
        if panel not in panel_ids:
            issues.append(issue("error", "PANEL_NODE_UNASSIGNED", "node " + node,
                                "assign the workflow node to a panel using group: <panel id>"))
    for edge in spec["edges"]:
        origin, target = (node_panels.get(edge[end]) for end in ("from", "to"))
        if origin not in panel_ids or target not in panel_ids:
            issues.append(issue("error", "PANEL_EDGE_UNASSIGNED", "edge " + edge["id"],
                                "both workflow endpoints must be assigned to a panel"))
        elif origin != target:
            issues.append(issue("error", "PANEL_EDGE_CROSSING", "edge " + edge["id"],
                                "place both endpoints in one panel to draw this workflow link"))
    image_records = {}
    for k, p in enumerate(panels):
        role = (p.get("role") or p.get("kind") or "other").lower()
        role = role if role in ROLE_FILL else "other"
        items = [parse_item(b) for b in p.get("bullets", [])]
        for _i, it in enumerate(items):
            it["_i"] = _i
        p_anchors = p.get("anchors", [])
        inner = pw - 24
        body = []   # (kind, payload, height)
        panel_image = None
        for it in items:
            where = "panel %s item '%s'" % (p["id"], it["text"][:30])
            iss = verify_item(it, where, index)
            issues += iss
            if any(i["level"] == "error" for i in iss):
                issues.append(issue("info", "QUARANTINED", where, "this claim failed verification and is NOT drawn: fix it and resend the panel"))
                continue
            if it.get("value") is not None:
                lab_lines = T.wrap(it.get("caption") or it.get("label") or it["text"], inner - 24, fs)
                h = 44 + len(lab_lines) * fs * 1.3 + 14
                body.append(("value", it, h, lab_lines))
            else:
                lines = T.wrap(it["text"], inner - 24, fs)
                if len(lines) > 7:
                    issues.append(issue("warn", "ITEM_LONG", where, "needs %d lines: shorten it (a graphical abstract is read in seconds)" % len(lines)))
                body.append(("text", it, len(lines) * fs * 1.3 + 18, lines))
        if p.get("source_image"):
            try:
                asset = source_image(p, index)
            except (ValueError, OSError, RuntimeError) as exc:
                issues.append(issue("error", "SOURCE_IMAGE_INVALID", "panel " + p["id"], str(exc)))
            else:
                record = asset["record"]
                caption = p.get("image_caption") or "Source image"
                record["caption"] = caption
                lines = T.wrap(caption, inner - 20, fs)
                iw, ih = record["pixels"]
                ratio = min((inner - 20) / iw, min(320, inner) / ih)
                asset.update(w=iw * ratio, h=ih * ratio)
                extra_height = 0
                if p.get("scale_length") or p.get("scale_source"):
                    try:
                        calibration = source_scale(p, asset, index)
                        if T.width(calibration["label"], fs) > inner - 20:
                            raise ValueError("scale label does not fit under the image")
                        record["scale_bar"] = calibration
                    except ValueError as exc:
                        issues.append(issue("error", "SOURCE_SCALE_INVALID", "panel " + p["id"], str(exc)))
                    else:
                        extra_height = 2 * fs + 10
                body.append(("source_image", asset, ih * ratio + len(lines) * fs * 1.3 + 14 + extra_height, lines))
                image_records[p["id"]] = record
                panel_image = asset
        elif p.get("scale_length") or p.get("scale_source"):
            issues.append(issue("error", "SOURCE_SCALE_INVALID", "panel " + p["id"], "scale requires a calibrated source_image"))
        if p.get("chart"):
            cid = p["chart"].strip()
            if cid not in cfgs:
                issues.append(issue("error", "PANEL_CHART_UNKNOWN", "panel " + p["id"], "chart '%s' is not defined" % cid))
            else:
                c = dict(cfgs[cid], size="%dx%d" % (int(inner), int(min(inner * 1.0, 330))))
                r = CH.build(cid, c, index, fig)
                issues += r["issues"]
                if r["scene"] is not None:
                    chart_scene = r["scene"]
                    prefix = "chart-panel-" + p["id"] + "-"
                    datamaps.setdefault(cid, []).extend(
                        dict(mark, element=prefix + mark["element"], panel=p["id"]) for mark in r["datamap"]
                    )
                    body.append(("chart", (prefix, chart_scene), chart_scene.h + 8, None))
        pn = [n for n in spec["nodes"] if n.get("group") == p["id"]]
        if pn:
            pe = [e for e in spec["edges"] if e["from"] in {n["id"] for n in pn} and e["to"] in {n["id"] for n in pn}]
            sub = {"figure": {"kind": "schematic", "font": 13, "max_node_w": int(inner - 40), "mode": "tb", "lang": fig.get("lang", "en")}, "groups": [], "nodes": [dict(n, group=None) for n in pn], "edges": pe, "legend": {"show": False}}
            ssc, lay, info = FD.draw(sub, {"min_width": 0, "margin": 14, "gap_y": 36, "max_w": int(inner - 40)})
            body.append(("diagram", ssc, ssc.h + 8, None))
            all_nodes += pn
            all_edges += pe
        title_lines = T.wrap(p.get("title") or p["id"], pw - 58, fs + 3, "bold")
        head_h = max(40, len(title_lines) * (fs+3) * 1.25 + 16)
        hgt = head_h + 12 + sum(b[2] + 10 for b in body) + 6
        cells.append({"p": p, "role": role, "body": body, "h": hgt, "anchors": p_anchors,
                      "head_h": head_h, "title_lines": title_lines, "image": panel_image})
        if p_anchors:
            txt, bad = "", []
            for a in p_anchors:
                if not index.resolve(a):
                    issues.append(issue("error", "BAD_ANCHOR", "panel " + p["id"], "anchor '%s' does not exist" % a))
    compare_images(cells, index, cols, pw - 44, min(320, pw - 24), fs, issues)
    rowh = [max(c["h"] for j, c in enumerate(cells) if j // cols == r) for r in range(rows)]
    H = y0 + sum(rowh) + gap * (rows - 1) + pad
    sc.h = float(H)
    y = y0
    pos = []
    for r in range(rows):
        for c in range(cols):
            j = r * cols + c
            if j >= n:
                continue
            cell = cells[j]
            p, role = cell["p"], cell["role"]
            x = pad + c * (pw + gap)
            hh = rowh[r]
            kids = [S.rect("panel-%s-box" % p["id"], x, y, pw, hh, fill=ROLE_FILL[role], stroke=ROLE_EDGE[role], sw=2.0, rx=12),
                    S.rect("panel-%s-head" % p["id"], x, y, pw, cell["head_h"], fill=ROLE_EDGE[role], stroke="none", rx=12),
                    S.rect("panel-%s-headfill" % p["id"], x, y + cell["head_h"]-16, pw, 16, fill=ROLE_EDGE[role], stroke="none"),
                    S.circle("panel-%s-badge" % p["id"], x + 22, y + 20, 13, fill="#ffffff", stroke="none"),
                    S.text("panel-%s-badge-t" % p["id"], x + 22, y + 25, str(j + 1), size=fs + 2, fill=ROLE_EDGE[role], weight="bold"),
                    S.text("panel-%s-title" % p["id"], x + 44, y + 25, p.get("title", p["id"]), size=fs + 3, fill="#ffffff", anchor="start", weight="bold", lines=cell["title_lines"])]
            sc.add("panels", S.group("panel-" + p["id"], kids, src=" ".join(cell["anchors"]) or None, label=p.get("title", p["id"]), role="panel"))
            yy = y + cell["head_h"] + 12
            for kind, payload, h, lines in cell["body"]:
                if kind == "text":
                    it = payload
                    bx = [S.rect("card-%s-%d-box" % (p["id"], it["_i"]), x + 12, yy, pw - 24, h, fill="#ffffff", stroke=ROLE_EDGE[role], sw=1.0, rx=6),
                          S.text("card-%s-%d-text" % (p["id"], it["_i"]), x + 24, yy + 22, it["text"], size=fs, fill="#1a1a1a", anchor="start", lines=lines)]
                    sc.add("cards", S.group("card-%s-%d" % (p["id"], it["_i"]), bx, src=" ".join(it["anchors"]) or None, label=it["text"][:60], role="claim"))
                elif kind == "value":
                    it = payload
                    vtxt = it["value"] + (" " + it["unit"] if it.get("unit") else "")
                    bx = [S.rect("card-%s-%d-box" % (p["id"], it["_i"]), x + 12, yy, pw - 24, h, fill="#ffffff", stroke=ROLE_EDGE[role], sw=1.0, rx=6),
                          S.text("card-%s-%d-value" % (p["id"], it["_i"]), x + pw / 2.0, yy + 36, vtxt, size=30, fill=ROLE_EDGE[role], weight="bold"),
                          S.text("card-%s-%d-label" % (p["id"], it["_i"]), x + pw / 2.0, yy + 58, it.get("caption") or it.get("label") or it["text"], size=fs, fill="#222", lines=lines)]
                    if T.width(vtxt, 30) > pw - 40:
                        issues.append(issue("warn", "VALUE_WIDE", "panel " + p["id"], "'%s' is wider than the card" % vtxt))
                    g = S.group("card-%s-%d" % (p["id"], it["_i"]), bx, src=" ".join(it["anchors"]) or None, label=vtxt, role="key-value")
                    g["val"], g["unit"] = it["value"], it.get("unit")
                    sc.add("cards", g)
                elif kind == "source_image":
                    image = payload
                    record = image["record"]
                    ident = "source-image-" + p["id"]
                    loc = record["source_file"] + (("#page=%d" % record["page"]) if record["page"] else "")
                    center = x + pw / 2
                    image_y = yy
                    comparison = record.get("comparison", {})
                    if image.get("comparison_label"):
                        image_y += image.get("comparison_offset", 0)
                        sc.add("cards", S.text(ident + "-comparison", center, image_y + fs,
                                              image["comparison_label"], size=fs, fill="#222",
                                              lines=image["comparison_lines"],
                                              src=" ".join(comparison.get("anchors", [])) or None))
                        image_y += len(image["comparison_lines"]) * fs * 1.3 + 4
                    picture = S.image(ident, x + (pw - image["w"]) / 2, image_y, image["w"], image["h"],
                                      image["png_b64"], loc, record["caption"])
                    if comparison.get("status") == "equal":
                        picture["preserve_aspect"] = False
                    sc.add("source-images", picture)
                    bottom = image_y + image["h"]
                    calibration = record.get("scale_bar")
                    if calibration:
                        half = calibration["display_px"] / 2
                        src = " ".join(calibration["anchors"])
                        sc.add("cards", S.line(calibration["element"], center - half, bottom + 7, center + half, bottom + 7,
                                              stroke="#222", sw=2, src=src, role="source-image-scale"))
                        sc.add("cards", S.text(calibration["label_element"], center, bottom + fs + 11,
                                              calibration["label"],
                                              size=fs, fill="#222", src=src))
                        bottom += 2 * fs + 10
                    sc.add("cards", S.text(ident + "-caption", center, bottom + fs + 4,
                                           record["caption"], size=fs, fill="#222", lines=lines, src=loc))
                elif kind == "chart":
                    prefix, chart_scene = payload
                    S.place(sc, chart_scene, x + (pw - chart_scene.w) / 2.0, yy, prefix)
                elif kind == "diagram":
                    diagram = payload
                    prefix = "d%s-" % p["id"]
                    S.place(sc, diagram, x + (pw - diagram.w) / 2.0, yy, prefix)
                    for element in diagram.walk():
                        role = element.get("role")
                        if element["t"] == "g" and role in diagram_elements:
                            key = element["id"][len(role) + 1:]
                            diagram_elements[role][key] = {"panel": p["id"], "element": prefix + element["id"]}
                yy += h + 10
            pos.append({"panel": p["id"], "box": [x, y, pw, hh]})
        y += rowh[r] + gap
    # Connect consecutive panels through the gutters, including row breaks.
    for j, (current, following) in enumerate(zip(pos, pos[1:])):
        x, y, w, h = current["box"]
        nx, ny, nw, _ = following["box"]
        ident = "flow-%d-%d" % (j + 1, j + 2)
        if y == ny:
            pair = panels[j].get("comparison_group")
            if pair and pair == panels[j + 1].get("comparison_group"):
                continue
            ym = y + min(60, h / 2)
            poly = [(x + w + 6, ym - 14), (nx - 6, ym), (x + w + 6, ym + 14)]
            sc.add("flow", S.polygon(ident, poly, fill="#555555", role="reading-order"))
        else:
            start_x, end_x = x + w / 2, nx + nw / 2
            top, bottom = y + h, ny
            mid = (top + bottom) / 2
            tip_y, base_y = bottom - 6, bottom - 14
            points = ([(start_x, top + 6), (start_x, mid), (end_x, mid), (end_x, base_y)]
                      if start_x != end_x else [(start_x, top + 6), (end_x, base_y)])
            pieces = [S.line(ident + "-line-%d" % i, *a, *b, stroke="#555555", sw=2.5)
                      for i, (a, b) in enumerate(zip(points, points[1:]), 1)]
            head = [(end_x - 6, base_y), (end_x, tip_y), (end_x + 6, base_y)]
            pieces.append(S.polygon(ident + "-head", head, fill="#555555"))
            sc.add("flow", S.group(ident, pieces, role="reading-order"))
    # legend for diagram nodes/edges
    info = {"canvas": [W, H], "panels": pos, "legend_items": [], "source_images": image_records,
            "diagram_elements": diagram_elements}
    if all_nodes or all_edges:
        kinds, types = FD.used_legend(all_nodes, all_edges)
        items = [("node", k, FD.KIND_LABEL[k], FD.NODE_STYLE.get(k, FD.DEFAULT_NODE)) for k in kinds] + [("edge", t, FD.EDGE_LABEL[t], FD.EDGE_STYLE[t]) for t in types]
        if items:
            lf = max(11, fs)
            x, yl = 24.0, H + 14
            placed = []
            for it in items:
                w = 44 + T.width(it[2], lf) + 22
                if x + w > W - 24 and x > 24:
                    x, yl = 24.0, yl + 24
                placed.append((it, x, yl))
                x += w
            newH = yl + 42
            sc.h = float(newH)
            kids = [S.rect("legend-box", 12, H + 4, W - 24, newH - H - 20, fill="#ffffff", stroke="#B7C3D3", sw=1.0, rx=6)]
            for (kind, key, label, st), x, yl in placed:
                if kind == "node":
                    kids.append(S.rect("legend-%s-swatch" % key, x, yl + 2, 30, 15, fill=st[0] or "none", stroke=st[1] or "none", sw=1.6, rx=min(st[2], 7)))
                else:
                    color, dash, head, sw = st
                    kids.append(S.line("legend-%s-line" % key, x, yl + 10, x + 28, yl + 10, stroke=color, sw=sw, dash=dash))
                    if head in ("arrow", "arrow+P"):
                        poly, _ = FD._arrow_head((x + 36, yl + 10), (x + 20, yl + 10), 9, 7)
                        kids.append(S.polygon("legend-%s-head" % key, poly, fill=color))
                    elif head == "tee":
                        a, b = FD._tee((x + 32, yl + 10), (x + 20, yl + 10), 7)
                        kids.append(S.line("legend-%s-bar" % key, a[0], a[1], b[0], b[1], stroke=color, sw=sw + 1.2))
                kids.append(S.text("legend-%s-label" % key, x + 44, yl + 14, label, size=lf, fill="#222", anchor="start"))
                info["legend_items"].append({"kind": kind, "key": key, "label": label})
            sc.add("legend", S.group("legend", kids, role="legend", label="Legend"))
            info["canvas"] = [W, newH]
    return {"scene": sc, "issues": issues, "info": info, "datamaps": datamaps, "nodes": all_nodes, "edges": all_edges}
