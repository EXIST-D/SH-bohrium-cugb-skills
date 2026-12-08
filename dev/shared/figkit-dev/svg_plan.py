"""Replay evidence-linked revisions against a selected SVG. All edits are made on a private tree."""
import csv
import hashlib
import json
import re
from decimal import Decimal, InvalidOperation
from pathlib import Path

from lxml import etree


def require(test, message):
    if not test:
        raise ValueError(message)


def source_file(root, name):
    root = Path(root).resolve()
    path = (root / name).resolve()
    require(path.is_relative_to(root) and path.is_file(), "Missing input file: " + str(name))
    return path


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def evidence(root, citation):
    path = source_file(root, citation["file"])
    text = path.read_text(encoding="utf-8-sig")
    value = text
    if "pointer" in citation:
        value = json.loads(text)
        require(not citation["pointer"] or citation["pointer"].startswith("/"), "Invalid JSON Pointer")
        for token in citation["pointer"].split("/")[1:]:
            token = token.replace("~1", "/").replace("~0", "~")
            value = value[int(token)] if isinstance(value, list) else value[token]
        text = json.dumps(value, ensure_ascii=False) if not isinstance(value, str) else value
    quote = citation["quote"].strip()
    require(quote and text.count(quote) == 1, "Evidence quotation missing or ambiguous in " + path.name)
    return value, dict(citation, sha256=sha(path))


def unique_ids(tree):
    result = {}
    for el in tree.xpath("//*[@id]"):
        key = el.get("id")
        require(key not in result, "Ambiguous SVG id: " + key)
        result[key] = el
    return result


def tag(el):
    return etree.QName(el).localname


def style(el, key, value):
    """Override this element only, including an existing inline or stylesheet declaration."""
    el.set(key, value)
    fields = [f for f in el.get("style", "").split(";") if f.strip() and f.partition(":")[0].strip().lower() != key]
    fields.append(key + ":" + value + " !important")
    el.set("style", ";".join(fields))


def number(s):
    try:
        n = Decimal(str(s))
    except InvalidOperation as err:
        raise ValueError("Expected a finite decimal: " + str(s)) from err
    require(n.is_finite(), "Expected a finite decimal: " + str(s))
    return n


def paint_view(ids, view, label, color, claimed):
    text_id, chip_id = view["text"], view["swatch"]
    require(text_id != chip_id and not ({text_id, chip_id} & claimed), "Conflicting view IDs: " + text_id)
    claimed.update((text_id, chip_id))
    el, chip = ids[text_id], ids[chip_id]
    require(tag(el) in ("text", "tspan") and not len(el), "Select the individual text run: " + text_id)
    require(tag(chip) in ("circle", "ellipse", "rect", "polygon", "path", "line", "polyline"), "Select a painted shape: " + chip_id)
    color_field = view.get("paint", "fill")
    require(color_field in ("fill", "stroke"), "paint must be fill or stroke")
    el.text = label
    style(chip, color_field, color)


def data_legend(ids, binding, inp, claimed):
    _, citation = evidence(inp, binding["citation"])
    bands, targets = binding["bands"], binding["targets"]
    require(bool(bands) and bool(targets), "Define bands and at least one entity")
    require(len(set(b["code"] for b in bands)) == len(bands), "Band codes must be unique")
    category = binding.get("category_column")
    bounds = [] if category else [number(b["below"]) for b in bands[:-1]]
    if category:
        categories = [b["equals"] for b in bands]
        require(len(set(categories)) == len(bands), "Category values must be unique")
    else:
        require("below" not in bands[-1] and all(a < b for a, b in zip(bounds, bounds[1:])), "Bounds must increase and end with an open band")
        cited_numbers = {number(v) for v in re.findall(r"[-+]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][-+]?\d+)?",citation["quote"])}
        require(set(bounds) <= cited_numbers, "Classification threshold absent from the cited rule")
    for band in bands:
        require(re.fullmatch(r"#[0-9A-Fa-f]{6}", band["color"]), "Band color must be #RRGGBB")
    path = source_file(inp, binding["csv"])
    counts = [0] * len(bands)
    seen, units, records = set(), set(), []
    with path.open(encoding="utf-8-sig", newline="") as f:
        sample = f.read(8192)
        f.seek(0)
        try:
            dialect = csv.Sniffer().sniff(sample, delimiters=",;\t")
        except csv.Error:
            dialect = csv.excel_tab if path.suffix.lower()==".tsv" else csv.excel
        rows = csv.DictReader(f, dialect=dialect)
        key, value, filters = binding["key"], binding["value"], binding.get("where", {})
        unit_col = binding.get("unit_column")
        needed = {key, value, *filters}
        if unit_col:
            needed.add(unit_col)
        if category:
            needed.add(category)
        headers = rows.fieldnames or []
        require(len(set(headers)) == len(headers) and needed <= set(headers), "Missing or ambiguous CSV headers")
        for row in rows:
            if any(row[k] != str(v) for k, v in filters.items()):
                continue
            name = row[key]
            require(name in targets and name not in seen, "Unbound or duplicate entity: " + str(name))
            seen.add(name)
            raw = row[value].strip()
            require(raw, "Missing value: " + name)
            unit = row[unit_col].strip() if unit_col else binding.get("unit", "")
            require("unit" not in binding or unit == binding["unit"], "Unit mismatch: " + name)
            units.add(unit)
            require(len(units) == 1, "Cannot share legend thresholds across mixed units")
            if category:
                require(row[category] in categories, "Unmapped source category: " + str(row[category]))
                i = categories.index(row[category])
            else:
                n = number(raw)
                i = next((j for j, limit in enumerate(bounds) if n < limit), len(bounds))
            band = bands[i]
            label = binding.get("label", "{value} {unit}  [{code}]").format(value=raw, unit=unit, code=band["code"], entity=name).strip()
            require(targets[name], "No SVG view for " + name)
            for view in targets[name]:
                paint_view(ids, view, label, band["color"], claimed)
            counts[i] += 1
            records.append(dict(entity=name, csv_line=rows.line_num, column=value, value=raw, unit=unit,
                                category=band["code"], source_category=row[category] if category else None, targets=targets[name]))
    require(seen == set(targets), "Bound entities missing from filtered data: " + ", ".join(sorted(set(targets)-seen)))
    for i, (band, count) in enumerate(zip(bands, counts)):
        if category:
            interval = str(band["equals"])
        elif len(bands) == 1:
            interval = "all"
        elif i == 0:
            interval = "< " + str(bounds[i])
        elif i == len(bounds):
            interval = "≥ " + str(bounds[i-1])
        else:
            interval = str(bounds[i-1]) + " ≤ x < " + str(bounds[i])
        label = band.get("legend", "[{code}] {interval} {unit}   (n={count})").format(
            code=band["code"], interval=interval, unit=next(iter(units)), count=count)
        paint_view(ids, band, label, band["color"], claimed)
    return dict(op="data_legend", source=citation, table=binding["csv"], table_sha256=sha(path), rows=records,
                counts={b["code"]: n for b, n in zip(bands, counts)})


def apply(tree, plan, inp, source_hash):
    require(plan.get("source_sha256", source_hash) == source_hash, "Plan refers to a different original SVG")
    ids, claimed = unique_ids(tree), set()
    def fingerprints():
        return [(el.get("id"), el.tag, tuple(sorted(el.attrib.items())), el.text, el.tail)
                for el in tree.getroot().iter() if isinstance(el.tag, str)]
    before = fingerprints()
    protected = {k: etree.tostring(ids[k], method="c14n") for k in plan.get("protected", [])}
    records = []
    if "data_legend" in plan:
        records.append(data_legend(ids, plan["data_legend"], inp, claimed))
    for route in plan.get("routes", []):
        from svg_ports import reconnect
        records.append(reconnect(tree, ids, route, inp, claimed))
    require(records, "Plan needs data_legend or routes")
    for key, original in protected.items():
        require(etree.tostring(ids[key], method="c14n") == original, "Protected SVG object changed: " + key)
    untouched = [r for r in before if r[0] not in claimed]
    require(untouched == [r for r in fingerprints() if r[0] not in claimed], "An unselected object changed")
    return {"source_sha256": source_hash, "protected": sorted(protected), "target_ids": sorted(claimed),
            "unchanged_outside_selection": len(untouched), "operations": records}
