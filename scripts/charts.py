"""charts - data tables -> chart scene, with a cell-level data map and a read-back check.

A chart block (see fspec): type bar | line | scatter | heat, data D:<table>, x, y (one column, a list for wide tables), series (long tables), error, error_kind, sig, agg, log, ymin, ymax, orient, values, unit ...
Every mark is a scene element whose data-src is the table cell it came from (D:table#r4cValue) and whose data-value is that cell's number.
After drawing, `recover()` reads each mark's geometry back through the axis and compares it with the cell: a chart whose bars do not say what the table says cannot be finalised.
Nothing here computes a statistic except an explicit `agg: mean` over duplicate rows (mean, SD or SEM, with the rows listed in the data map).
"""
from __future__ import annotations

from collections import Counter
from decimal import Decimal
from itertools import accumulate
import math
import re

import fk_text as T
import scene as S
import fsrc
from fspec import split_source
from nlib import norm

OKABE = ["#0072B2", "#E69F00", "#009E73", "#D55E00", "#CC79A7", "#56B4E9", "#F0E442", "#555555"]
SHAPES = ["circle", "square", "triangle", "diamond", "circle", "square", "triangle", "diamond"]
VIRIDIS = [(68, 1, 84), (59, 82, 139), (33, 145, 140), (94, 201, 98), (253, 231, 37)]
DIVERGING = [(33, 102, 172), (247, 247, 247), (178, 24, 43)]
ERR_WORDS = {"sd": r"\bSD\b|standard deviation|s\.d\.", "sem": r"\bSEM\b|standard error|s\.e\.m", "ci95": r"95\s*%?\s*(?:CI|confidence)|confidence interval", "range": r"\brange\b|min.{0,6}max"}
NUMERIC_TOKEN = re.compile(r"^[-+−]?(?:\d+(?:[.,]\d*)?|[.,]\d+)(?:[eE][-+−]?\d+)?$")
MISSING_VALUES = {"", "na", "n/a", "nan", "null", "—"}


def declared_missing_codes(cfg, index):
    """Accept explicit, source-verified aliases for a missing observation."""
    raw = cfg.get("missing_codes", "")
    source = cfg.get("missing_source", "")
    if not (raw or source):
        return set(), None
    codes = [label.strip() for label in re.split(r"[,;，；]", raw)]
    anchors, quote = split_source(source)
    ref = index.resolve(anchors[0]) if len(anchors) == 1 else None
    boundary = r"[.;。；!?！？]"
    phrase = re.escape(norm(quote).rstrip(".;。；!?！？"))
    supported = cfg["type"] == "heat" or (cfg["type"] == "line" and cfg.get("schedule"))
    if (not supported or not ref or not quote
            or not re.search(r"(?:^|" + boundary + r"\s*)" + phrase + r"(?=$|" + boundary + ")", norm(ref["text"]))
            or not all(re.fullmatch(r"[\w-]+", code) and num(code) is None for code in codes)):
        raise ValueError("missing_codes requires a heat map or scheduled line and one exact code-definition quote")
    clauses = re.split(r"[;；。!?！？]|\.\s+", norm(quote))
    english = r"\s*(?::|=|means|denotes|indicates)\s*(?:not (?:sampled|measured|collected|recorded|acquired)|no (?:reading|measurement|observation)|missing(?: observation| data| reading)?)"
    chinese = r"\s*(?::|=|表示|代表|指|为)\s*(?:未采样|未采集|未测量|未记录|无读数|缺测)"
    for code in codes:
        token = re.escape(code)
        if not any(re.fullmatch(token + "(?:" + english + "|" + chinese + r")[.。]?",
                                clause.strip(), re.IGNORECASE) for clause in clauses):
            raise ValueError("quote the explicit missing definition for '%s'; censored or qualified values need separate treatment" % code)
    return {code.casefold() for code in codes}, {"anchor": anchors[0], "quote": quote}


def sq(s):
    return re.sub(r"[\W_]+", "", str(s).lower())


def issue(level, code, where, msg):
    return {"level": level, "code": code, "where": where, "msg": msg}


def num(s):
    value = fsrc._num(s)
    return value if value is not None and math.isfinite(value) else None


def same_unit(a, b):
    return "".join(a.split()).replace("µ", "μ") == "".join(b.split()).replace("µ", "μ")


def col_index(t, name):
    if name is None:
        return None
    for names in (t["header"], t["raw_header"]):
        for i, h in enumerate(names):
            if sq(h) == sq(name):
                return i
    return None


def nice_step(span, target=5):
    if span <= 0:
        return 1.0
    raw = span / target or span
    exponent = math.floor(math.log10(raw))
    for m in (1, 2, 2.5, 5, 10):
        candidate = float("%se%d" % (m, exponent))
        if candidate >= raw:
            return candidate
    return float("1e%d" % (exponent + 1))


def fmt_tick(v, step):
    places = max(0, -Decimal(str(step)).normalize().as_tuple().exponent)
    if v != 0 and (abs(v) >= 1e6 or abs(v) < 1e-4):
        precision = min(16, max(0, math.floor(math.log10(abs(v))) + places))
        mantissa, exponent = ("%.*e" % (precision, v)).split("e")
        if "." in mantissa:
            mantissa = mantissa.rstrip("0").rstrip(".")
        return "%se%d" % (mantissa.replace("-", "−"), int(exponent))
    if v == 0 and places > 6:
        return "0"
    return ("%.*f" % (places, v)).replace("-", "−")


def tick_ids(values):
    ids = ["%g" % v for v in values]
    counts = Counter(ids)
    return [short if counts[short] == 1 else repr(value) for short, value in zip(ids, values)]


class Axis:
    def __init__(self, lo, hi, p0, p1, log=False, target=5):
        self.lo, self.hi, self.p0, self.p1, self.log, self.target = lo, hi, p0, p1, log, target

    def f(self, v):
        if self.log:
            a, b, x = math.log10(self.lo), math.log10(self.hi), math.log10(max(v, self.lo * 1e-9))
        else:
            a, b, x = self.lo, self.hi, v
        return self.p0 + (x - a) / (b - a) * (self.p1 - self.p0)

    def inv(self, p):
        t = (p - self.p0) / (self.p1 - self.p0)
        if self.log:
            a, b = math.log10(self.lo), math.log10(self.hi)
            return 10 ** (a + t * (b - a))
        return self.lo + t * (self.hi - self.lo)

    def ticks(self):
        if self.log:
            first = math.floor(math.log10(self.lo))
            last = math.floor(math.log10(self.hi))
            exponents = range(first, last + 1)
            decades = [float("1e%d" % exponent) for exponent in exponents]
            ticks = [value for value in decades if self.lo <= value <= self.hi]
            if len(ticks) < 2:
                graduations = [float("%de%d" % (mantissa, exponent)) for exponent in exponents
                               for mantissa in (1, 2, 5)]
                ticks = [value for value in graduations if self.lo <= value <= self.hi]
            return (ticks if len(ticks) >= 2 else [self.lo, self.hi]), None
        step = nice_step(self.hi - self.lo, self.target)
        k0 = math.ceil(self.lo / step - 1e-9)
        k1 = math.floor(self.hi / step + 1e-9)
        exact_step = Decimal(str(step))
        return list(dict.fromkeys(float(k * exact_step) for k in range(k0, k1 + 1))), step


def tick_label(v, step, log):
    if log:
        e = int(round(math.log10(v)))
        if abs(e) > 2 and v == float("1e%d" % e):
            return "10^{%d}" % e
        return repr(v).removesuffix(".0")
    return fmt_tick(v, step or 1)


def marker(id, shape, cx, cy, r, fill, stroke, src=None, val=None, unit=None):
    if shape == "square":
        el = S.rect(id, cx - r, cy - r, 2 * r, 2 * r, fill=fill, stroke=stroke, sw=1.2, src=src)
    elif shape == "triangle":
        # Keep the axis location at the polygon bounds center used for readback.
        el = S.polygon(id, [(cx, cy - r), (cx + r * 1.1, cy + r), (cx - r * 1.1, cy + r)],
                       fill=fill, stroke=stroke, sw=1.2, src=src)
    elif shape == "diamond":
        el = S.polygon(id, [(cx, cy - r * 1.3), (cx + r * 1.1, cy), (cx, cy + r * 1.3), (cx - r * 1.1, cy)], fill=fill, stroke=stroke, sw=1.2, src=src)
    else:
        el = S.circle(id, cx, cy, r, fill=fill, stroke=stroke, sw=1.2, src=src)
    el["val"], el["unit"] = val, unit
    return el


def interpolate_colour(t, palette):
    t = min(max(t, 0.0), 1.0) * (len(palette) - 1)
    i = min(int(t), len(palette) - 2)
    f = t - i
    c = [a + (b - a) * f for a, b in zip(palette[i], palette[i + 1])]
    return "#%02x%02x%02x" % tuple(int(round(x)) for x in c)


def chart_heading(title, width, font_size):
    if not title:
        return None, 0
    size, line_height = font_size + 4, 1.25
    lines = T.wrap(title, width - 48, size, "bold")
    return (S.text("chart-title", width / 2.0, 28, title, size=size, fill="#111",
                   weight="bold", lines=lines, lh=line_height),
            (len(lines) - 1) * size * line_height)


# ------------------------------------------------------------------------------------------------ data
def load(cfg, index, issues, cid):
    """-> dict(points, cats, series, ycols, units, table) or None"""
    name = re.sub(r"^D:", "", cfg.get("data", "")).split("#")[0]
    t = index.table(name)
    if t is None:
        issues.append(issue("error", "TABLE_MISSING", "chart " + cid, "data table '%s' not found (tables: %s)" % (name, ", ".join(index.tables) or "none")))
        return None
    try:
        missing_codes, missing_definition = declared_missing_codes(cfg, index)
    except ValueError as exc:
        issues.append(issue("error", "MISSING_CODE_SOURCE_INVALID", "chart " + cid, str(exc)))
        return None
    ycols = [c.strip() for c in re.split(r"[;,，]", cfg.get("y", "")) if c.strip()]
    xcol = cfg.get("x")
    is_heat = cfg["type"] == "heat"
    if is_heat:
        xcol = xcol or t["header"][0]
        if not ycols and not cfg.get("series"):
            ycols = [h for h in t["header"] if col_index(t, h) != col_index(t, xcol)]
    err_kw = (cfg.get("agg") or "").lower() == "mean" and (cfg.get("error") or "").lower() in ("sd", "sem")
    columns = [cfg.get("low"), cfg.get("high")]
    if any(columns) and (not all(columns) or len(ycols) != 1 or cfg.get("error") or cfg.get("agg") or cfg.get("type") not in ("bar", "scatter", "line") or cfg.get("error_kind", "").lower() not in ("ci95", "range")):
        issues.append(issue("error", "INTERVAL_SPEC", "chart " + cid, "low and high need one measured y column, a stated ci95 or range, and unaggregated data"))
        return None
    for c in [xcol] + ycols + columns + [cfg.get("series"), cfg.get("sample"), None if err_kw else cfg.get("error"), cfg.get("sig")]:
        if c:
            for part in re.split(r"[;,，]", c):
                if part.strip() and col_index(t, part.strip()) is None:
                    issues.append(issue("error", "COLUMN_MISSING", "chart " + cid, "column '%s' is not in table '%s' (columns: %s)" % (part.strip(), name, ", ".join(t["header"]))))
                    return None
    if not ycols:
        issues.append(issue("error", "NO_Y", "chart " + cid, "name the value column(s) in `y:`"))
        return None
    yindices = [col_index(t, column) for column in ycols]
    if len(set(yindices)) != len(yindices) or (len(ycols) > 1 and cfg.get("series")):
        issues.append(issue("error", "CHART_COLUMNS_AMBIGUOUS", "chart " + cid,
                            "use distinct measurement columns and choose either wide columns or a long-table series"))
        return None
    yunits = [t["units"].get(t["header"][i]) or cfg.get("unit") or "" for i in yindices]
    if any(not same_unit(yunits[0], unit) for unit in yunits[1:]):
        issues.append(issue("error", "CHART_UNIT_MISMATCH", "chart " + cid,
                            "use separate panels for measurement columns with different or unspecified units"))
        return None
    xi, si = col_index(t, xcol), col_index(t, cfg.get("series"))
    if is_heat and (xi is None or xi in yindices or (si is not None and si in [xi, *yindices])):
        issues.append(issue("error", "HEAT_COLUMNS", "chart " + cid,
                            "select distinct row and measurement columns, and a column-category field for long tables"))
        return None
    ei = None if err_kw else col_index(t, cfg.get("error"))
    gi = col_index(t, cfg.get("sig"))
    if ei is not None:
        actual_error_unit = t["units"].get(t["header"][ei])
        if actual_error_unit and yunits[0] and not same_unit(actual_error_unit, yunits[0]):
            issues.append(issue("error", "CHART_UNIT_MISMATCH", "chart " + cid,
                                "the uncertainty column and estimate must use the same unit"))
            return None
    sample_col = col_index(t, cfg.get("sample"))
    endpoints = [col_index(t, c) for c in columns] if all(columns) else []
    if endpoints:
        value_col = col_index(t, ycols[0])
        units_used = {t["units"].get(t["header"][i]) for i in [value_col, *endpoints]} - {None, ""}
        if len({value_col, *endpoints}) != 3 or len(units_used) > 1 or (cfg.get("unit") and units_used and cfg["unit"] not in units_used):
            issues.append(issue("error", "INTERVAL_COLUMNS", "chart " + cid, "use distinct estimate/lower/upper columns in the same measurement unit"))
            return None
    if sample_col is not None and (cfg.get("agg", "").lower() != "mean" or cfg.get("type") not in ("line", "bar") or cfg.get("error", "").lower() not in ("", "sd", "sem")):
        issues.append(issue("error", "SAMPLE_AGGREGATION", "chart " + cid, "sample requires a bar or line with agg: mean and optional error: sd or sem"))
        return None
    rows = t["rows"]
    pts, cats, series_names = [], [], []
    gaps, observations, heat_cells = {}, {}, {}
    for r, row in enumerate(rows, 1):
        xv = row[xi] if xi is not None else str(r)
        for yc, yi in zip(ycols, yindices):
            sname = row[si] if si is not None else (yc if len(ycols) > 1 else "")
            raw = row[yi]
            custom_missing = raw.strip().casefold() in missing_codes
            missing = custom_missing or raw.strip().casefold() in MISSING_VALUES
            if cfg.get("type") == "line" and xv not in cats:
                cats.append(xv)
            p = {"row": r, "series": sname, "x_raw": xv, "x": num(xv) if NUMERIC_TOKEN.match(xv.strip()) else None, "y_raw": raw, "y": num(raw) if NUMERIC_TOKEN.match(raw.strip()) else None,
                 "e_raw": row[ei] if ei is not None else None, "sig": row[gi] if gi is not None else None, "anchors": ["D:%s#r%dc%s" % (name, r, t["header"][yi])],
                 "x_anchor": ("D:%s#r%dc%s" % (name, r, t["header"][xi])) if xi is not None else None,
                 "e_anchor": ("D:%s#r%dc%s" % (name, r, t["header"][ei])) if ei is not None else None, "g_anchor": ("D:%s#r%dc%s" % (name, r, t["header"][gi])) if gi is not None else None, "ycol": yc}
            p["e"] = num(p["e_raw"]) if p["e_raw"] is not None and NUMERIC_TOKEN.fullmatch(p["e_raw"].strip()) else None
            if is_heat:
                column = sname if si is not None else yc
                if not xv.strip() or not column.strip():
                    issues.append(issue("error", "HEAT_CELL_INVALID", "chart " + cid,
                                        "row %d needs a nonblank row and column label" % r))
                    return None
                key = (xv, column)
                if key in heat_cells:
                    issues.append(issue("error", "DUPLICATE_CATEGORY", "chart " + cid,
                                        "heat-map row %d repeats %s / %s" % (r, *key)))
                    return None
                if p["y"] is None and not missing:
                    issues.append(issue("error", "HEAT_CELL_INVALID", "chart " + cid,
                                        "row %d contains a nonnumeric value with no explicit missing definition" % r))
                    return None
                if custom_missing:
                    p["missing_definition"] = missing_definition
                heat_cells[key] = p
                continue
            if ei is not None and p["y"] is not None:
                error_raw = p["e_raw"].strip()
                if error_raw.casefold() in MISSING_VALUES:
                    issues.append(issue("warn", "UNCERTAINTY_MISSING", "chart " + cid,
                                        "row %d has an estimate but no uncertainty value" % r))
                elif p["e"] is None or p["e"] < 0:
                    issues.append(issue("error", "UNCERTAINTY_INVALID", "chart " + cid,
                                        "row %d has nonnumeric, nonfinite or negative uncertainty" % r))
                    return None
            if cfg.get("schedule"):
                key = (sname, p["x"])
                if p["x"] is None or (si is not None and not sname):
                    issues.append(issue("error", "SCHEDULE_OBSERVATION_INVALID", "chart " + cid,
                                        "row %d needs a finite sampling time and a nonblank series" % r))
                    return None
                if p["y"] is None and not missing:
                    issues.append(issue("error", "SCHEDULE_OBSERVATION_INVALID", "chart " + cid,
                                        "row %d has an unexplained nonnumeric measurement" % r))
                    return None
                if custom_missing:
                    p["missing_definition"] = missing_definition
                observations.setdefault(key, []).append(p)
            if cfg.get("type") == "line" and p["y"] is None:
                gaps.setdefault(sname, set()).add(xv)
            if missing:
                issues.append(issue("info" if custom_missing else "warn", "EMPTY_VALUE", "chart %s %s" % (cid, p["anchors"][0]),
                                    "missing measurement: nothing is drawn on the value axis for %s / %s" % (sname or yc, xv)))
                continue
            if p["y"] is None:
                issues.append(issue("warn", "VALUE_NOT_NUMERIC", "chart %s %s" % (cid, p["anchors"][0]), "'%s' is not a number: not drawn (listed in exceptions)" % raw))
                continue
            if sample_col is not None:
                p["sample"] = row[sample_col].strip()
                if not p["sample"]:
                    issues.append(issue("error", "SAMPLE_ID_MISSING", "chart " + cid, "missing independent sample ID at row %d" % r))
                    return None
            if endpoints:
                raw_bounds = [row[i].strip() for i in endpoints]
                if any(v.casefold() in ("", "na", "n/a", "nan", "null", "—") for v in raw_bounds):
                    issues.append(issue("warn", "INTERVAL_MISSING", "chart " + cid, "row %d: kept estimate, omitted incomplete interval" % r))
                else:
                    limits = [num(v) if NUMERIC_TOKEN.fullmatch(v) else None for v in raw_bounds]
                    if not all(v is not None and math.isfinite(v) for v in limits) or not limits[0] <= p["y"] <= limits[1]:
                        issues.append(issue("error", "INTERVAL_INVALID", "chart " + cid, "row %d: check that lower <= estimate <= upper and all are finite" % r))
                        return None
                    p["limits"] = limits
                    p["limit_cells"] = ["D:%s#r%dc%s" % (name, r, t["header"][i]) for i in endpoints]
            if sname not in series_names:
                series_names.append(sname)
            if xv not in cats:
                cats.append(xv)
            pts.append(p)
    units = {"x": t["units"].get(t["header"][xi]) if xi is not None else None, "y": t["units"].get(t["header"][yindices[0]]),
             "e": t["units"].get(t["header"][ei]) if ei is not None else None}
    d = {"table": t, "name": name, "points": pts, "cats": cats, "series": series_names, "ycols": ycols, "xcol": xcol, "units": units, "xi": xi, "gaps": gaps}
    if is_heat:
        d["heat_cells"] = heat_cells
        d["cats"] = list(dict.fromkeys(row for row, _ in heat_cells))
        d["heat_columns"] = list(dict.fromkeys(col for _, col in heat_cells))
    if cfg.get("schedule") and not apply_schedule(cfg, index, d, observations, issues, cid):
        return None
    return d


def apply_schedule(cfg, index, data, observations, issues, cid):
    name = re.sub(r"^D:", "", cfg["schedule"].strip())
    table = index.table(name)

    def reject(code, message):
        issues.append(issue("error", code, "chart " + cid, message))
        return False

    if cfg["type"] != "line" or not table or not cfg.get("x") or len(data["ycols"]) != 1:
        return reject("SCHEDULE_INVALID", "a sampling schedule needs an existing table and a line chart with one y column and numeric x")
    xi = col_index(table, cfg.get("schedule_x") or cfg["x"])
    series_column = cfg.get("schedule_series") or cfg.get("series")
    si = col_index(table, series_column)
    if xi is None or (cfg.get("series") and si is None) or (si is not None and not cfg.get("series")):
        return reject("SCHEDULE_INVALID", "match the schedule's time and series columns to the observations")
    axis_name = table["header"][xi]
    schedule_unit, measurement_unit = table["units"].get(axis_name), data["units"]["x"]
    if schedule_unit and measurement_unit and not same_unit(schedule_unit, measurement_unit):
        return reject("SCHEDULE_INVALID", "sample schedule and observed x units must match")
    plan = {}
    for rownum, row in enumerate(table["rows"], 1):
        label = row[xi]
        instant = num(label) if NUMERIC_TOKEN.fullmatch(label.strip()) else None
        series = row[si] if si is not None else ""
        key = (series, instant)
        if instant is None or (si is not None and not series) or key in plan:
            return reject("SCHEDULE_INVALID", "schedule row %d has an invalid time, blank series or duplicate measurement slot" % rownum)
        plan[key] = {"category": label, "planned": "D:%s#r%dc%s" % (name, rownum, axis_name)}
    if not plan:
        return reject("SCHEDULE_INVALID", "the schedule contains no times")
    outside = next((p for key, ps in observations.items() if key not in plan for p in ps), None)
    if outside is not None:
        return reject("OUTSIDE_SCHEDULE", "observation row %d is not in the declared schedule" % outside["row"])
    data["scheduled_missing"] = {}
    for (series, instant), planned in plan.items():
        label = planned["category"]
        readings = observations.get((series, instant), [])
        for observation in readings:
            observation["x_label"] = observation["x_raw"]
            observation["x_raw"] = label
        if series not in data["series"]:
            data["series"].append(series)
        if not any(p["y"] is not None for p in readings):
            missing = dict(planned, observed=[a for p in readings for a in p["anchors"]],
                           reason="reported_missing" if readings else "planned_absence",
                           codes=list(dict.fromkeys(p["y_raw"] for p in readings)),
                           definition=next((p["missing_definition"] for p in readings if "missing_definition" in p), None))
            data["scheduled_missing"].setdefault(series, {})[label] = missing
    data["cats"] = list(dict.fromkeys(record["category"] for record in plan.values()))
    data["gaps"] = {series: set(slots) for series, slots in data["scheduled_missing"].items()}
    return True


def aggregate(cfg, d, issues, cid):
    """duplicate (series, category) rows: error unless `agg: mean`; with it, mean and SD/SEM with the rows listed"""
    groups = {}
    numeric_line = cfg.get("type") == "line" and all(p["x"] is not None for p in d["points"]) and all(
        NUMERIC_TOKEN.fullmatch(c.strip()) for c in d["cats"])

    def point_key(p):
        return p["series"], p["x"] if numeric_line else p["x_raw"]

    for p in d["points"]:
        groups.setdefault(point_key(p), []).append(p)
    dups = {k: v for k, v in groups.items() if len(v) > 1}
    if not dups and not cfg.get("sample"):
        return
    agg = (cfg.get("agg") or "").lower()
    if cfg.get("type") in ("scatter", "heat"):
        return
    if agg != "mean":
        k, v = next(iter(dups.items()))
        issues.append(issue("error", "DUPLICATE_CATEGORY", "chart " + cid, "%d (series, category) pairs have several rows (e.g. %s / %s: rows %s): add `agg: mean` (and `error: sd` or `sem`) to plot their mean, or split the series" % (len(dups), k[0] or "-", k[1], ", ".join(str(p["row"]) for p in v))))
        return
    kind = (cfg.get("error") or "").lower()
    out = []
    done = set()
    for p in d["points"]:
        k = point_key(p)
        if k in done:
            continue
        done.add(k)
        g = groups[k]
        ys = [q["y"] for q in g]
        samples = {}
        if cfg.get("sample"):
            for point in g:
                samples.setdefault(point["sample"], []).append(point)
            ys = [sum(p["y"] for p in members) / len(members) for members in samples.values()]
        m = sum(ys) / len(ys)
        sd = math.sqrt(sum((y - m) ** 2 for y in ys) / (len(ys) - 1)) if len(ys) > 1 else None
        q = dict(g[0], y=m, y_raw="%.6g" % m, anchors=[x["anchors"][0] for x in g], computed="mean of %d rows (%s)" % (len(g), ", ".join("r%d" % x["row"] for x in g)), n=len(g))
        if samples:
            q["computed"] = "equally weighted mean of %d independent sample means from %d rows" % (len(samples), len(g))
            q["n"] = len(samples)
            q["sample_rows"] = {name: [p["row"] for p in members] for name, members in samples.items()}
        if kind in ("sd", "sem"):
            q["e"] = sd if kind == "sd" or sd is None else sd / math.sqrt(len(ys))
            q["e_raw"] = "%.6g" % q["e"] if q["e"] is not None else ""
            q["e_anchor"] = None
            q["e_computed"] = "%s of rows %s" % (kind.upper(), ", ".join("r%d" % x["row"] for x in g))
            if samples:
                q["e_computed"] = "%s across %d independent sample means" % (kind.upper(), len(samples)) if sd is not None else None
        out.append(q)
    d["points"] = out
    d["agg"] = "mean"


# ------------------------------------------------------------------------------------------------ drawing
def build(cid, cfg, index, fig=None):
    """-> dict(scene, datamap, issues, info)"""
    issues = []
    typ = (cfg.get("type") or "bar").lower()
    cfg = dict(cfg, type=typ)
    d = load(cfg, index, issues, cid)
    if d is None:
        return {"scene": None, "datamap": [], "issues": issues, "info": {}}
    blocked = {"scene": None, "datamap": [], "issues": issues, "info": {}}
    if typ != "heat":
        aggregate(cfg, d, issues, cid)
        if any(i["code"] == "DUPLICATE_CATEGORY" for i in issues):
            return blocked
    ordering = [("order", "cats")]
    if typ == "heat":
        ordering.append(("column_order", "heat_columns"))
    for option, axis in ordering:
        order = [c.strip() for c in re.split(r"[;,，]", cfg.get(option, "")) if c.strip()]
        if not order:
            continue
        if len(order) != len(set(order)) or any(c not in d[axis] for c in order):
            issues.append(issue("error", "ORDER_UNKNOWN_CATEGORY", "chart " + cid,
                                "%s must contain distinct source labels (%s)" % (option, ", ".join(d[axis]))))
            if typ == "heat":
                return blocked
        else:
            d[axis] = order + [c for c in d[axis] if c not in order]
    W, H = 640, 420
    m = re.match(r"(\d+)\s*[x×]\s*(\d+)", cfg.get("size", ""))
    if m:
        W, H = int(m.group(1)), int(m.group(2))
    if W <= 0 or H <= 0:
        issues.append(issue("error", "CHART_AREA_INVALID", "chart " + cid, "canvas dimensions must be positive"))
        return blocked
    sc = S.Scene(W, H, bg=(fig or {}).get("bg", "#ffffff"), title=cfg.get("title") or cid, lang=(fig or {}).get("lang", "en"))
    fs = 12
    pts, cats, series = d["points"], d["cats"], d["series"]
    if typ != "heat" and not pts:
        issues.append(issue("error", "NO_DATA", "chart " + cid, "no numeric value to draw"))
        return {"scene": None, "datamap": [], "issues": issues, "info": {}}
    ns = len(series)
    if ns > len(OKABE):
        issues.append(issue("warn", "TOO_MANY_SERIES", "chart " + cid, "%d series but the colour-blind-safe palette has %d colours: colours repeat (use shapes / split the chart)" % (ns, len(OKABE))))
    color = {s: OKABE[i % len(OKABE)] for i, s in enumerate(series)}
    if cfg.get("colors"):
        for kv in re.split(r"[;,，]", cfg["colors"]):
            if "=" in kv:
                k, v = [x.strip() for x in kv.split("=", 1)]
                if k in color and re.fullmatch(r"#[0-9a-fA-F]{6}", v):
                    color[k] = v
    log = cfg.get("log", "").lower() in ("yes", "true", "1")
    unit_y = d["units"]["y"]
    if cfg.get("unit"):
        if unit_y and not same_unit(cfg["unit"], unit_y):
            issues.append(issue("error", "UNIT_MISMATCH", "chart " + cid, "the chart says unit '%s' but the table header says '%s'" % (cfg["unit"], unit_y)))
        unit_y = unit_y or cfg["unit"]
        if not d["units"]["y"]:
            issues.append(issue("warn", "UNIT_NOT_IN_TABLE", "chart " + cid, "unit '%s' is given by the spec only, the table does not state one: say where it comes from (source: anchor)" % cfg["unit"]))
    if not unit_y and typ != "heat":
        issues.append(issue("warn", "UNIT_MISSING", "chart " + cid, "no unit for the value axis in the table header or the spec: the axis is drawn without one (listed in exceptions)"))
    ylabel = cfg.get("ylabel") or (d["ycols"][0] if len(d["ycols"]) == 1 else "") or ""
    if unit_y and ylabel and "(" + unit_y not in ylabel:
        ylabel = "%s (%s)" % (ylabel, unit_y)
    xlabel = cfg.get("xlabel") or (d["xcol"] if typ in ("line", "scatter") else (d["xcol"] or ""))
    unit_x = d["units"]["x"]
    if unit_x and xlabel and "(" + unit_x not in xlabel:
        xlabel = "%s (%s)" % (xlabel, unit_x)
    if typ == "heat":
        return heat(cid, cfg, d, sc, issues, unit_y)
    if cfg.get("error") and not cfg.get("error_kind") and not d.get("agg"):
        issues.append(issue("error", "ERROR_KIND_UNSTATED", "chart " + cid, "error bars are drawn but `error_kind:` (sd / sem / ci95 / range) is not stated: readers cannot know what they show"))
    if cfg.get("error_kind"):
        ek = cfg["error_kind"].lower().replace("%", "").replace(" ", "")
        ek = {"standarddeviation": "sd", "stderr": "sem", "standarderror": "sem", "95ci": "ci95", "ci": "ci95"}.get(ek, ek)
        cfg["error_kind"] = ek
        txt = "\n".join((index.resolve(a) or {}).get("text", "") for a in cfg.get("anchors", []))
        hdr = " ".join(d["table"]["raw_header"])
        if ek in ERR_WORDS and not d.get("agg") and not re.search(ERR_WORDS[ek], txt + " " + hdr, re.I):
            issues.append(issue("error" if cfg.get("anchors") else "warn", "ERROR_KIND_NOT_IN_SOURCE", "chart " + cid, "'%s' is not found in the cited text or the column header: cite the caption / methods sentence that says what the error bars are%s" % (ek, "" if cfg.get("anchors") else " (listed in exceptions)")))
    numeric_x = typ in ("scatter", "line") and all(NUMERIC_TOKEN.fullmatch(c.strip()) for c in cats)
    if numeric_x and any(num(c) is None for c in cats):
        issues.append(issue("error", "AXIS_RANGE_INVALID", "chart " + cid, "numeric x values must be finite"))
        return blocked
    xbounds, xticks, xtick_step = None, [], None
    if numeric_x:
        xs = [num(c) for c in cats]
        xlo, xhi = min(xs), max(xs)
        if not math.isfinite(xhi - xlo):
            issues.append(issue("error", "AXIS_RANGE_INVALID", "chart " + cid, "numeric x values exceed a finite plotting range"))
            return blocked
        xstep = nice_step(xhi - xlo)
        xlo, xhi = math.floor(xlo / xstep + 1e-9) * xstep, math.ceil(xhi / xstep - 1e-9) * xstep
        if xhi == xlo:
            xhi += max(1, math.ulp(xlo))
        if not math.isfinite(xhi) or not math.isfinite(xlo) or not math.isfinite(xhi - xlo):
            issues.append(issue("error", "AXIS_RANGE_INVALID", "chart " + cid, "numeric x values exceed a finite plotting range"))
            return blocked
        xbounds = (xlo, xhi)
        xticks, xtick_step = Axis(xlo, xhi, 0, 1).ticks()
    scheduled = d.get("scheduled_missing", {})
    track_labels = {s: ("%s: no reading" % s if s else "No reading") for s in scheduled}
    missing_kinds = {slot["reason"] for slots in scheduled.values() for slot in slots.values()}
    explain_missing = "reported_missing" in missing_kinds
    track_height = 19 * len(track_labels) + (6 if track_labels else 0) + (20 if explain_missing else 0)
    horiz = typ == "bar" and cfg.get("orient", "v").lower().startswith("h")
    heading, extra_title_height = chart_heading(cfg.get("title"), W, fs)
    top = 52 + extra_title_height if heading else 24
    left, right, bottom = 76, 24, 64 + track_height
    if xticks:
        half_label = math.ceil(max(T.width(fmt_tick(v, xtick_step), fs) for v in xticks) / 2) + 8
        right = max(right, half_label)
    if track_labels:
        left = max(left, math.ceil(max(T.width(t, fs) for t in track_labels.values())) + 20)
    legend_bottom = ns > 1 and (cfg.get("legend", "").lower() == "bottom" or (W < 460 and cfg.get("legend", "").lower() != "right"))
    legend_height = 0
    legend_line_height = 1.25
    if ns > 1 and not legend_bottom:
        label_width = max(36, (W - left - right) * .45 - 46)
        legend_lines = [T.wrap(s, label_width, fs) for s in series]
        right += 46 + max(T.width(line, fs) for lines in legend_lines for line in lines)
        legend_offsets = list(accumulate(
            (24 + (len(lines) - 1) * fs * legend_line_height for lines in legend_lines), initial=0))
    elif legend_bottom:
        per_row = max(1, int((W - 24) // (max(T.width(s, fs) for s in series) + 52)))
        cell_width = (W - 24) / per_row
        legend_lines = [T.wrap(s, cell_width - 40, fs) for s in series]
        row_heights = [22 + (max(map(len, legend_lines[i:i + per_row])) - 1) * fs * legend_line_height
                       for i in range(0, ns, per_row)]
        legend_offsets = list(accumulate(row_heights, initial=0))
        legend_height = legend_offsets[-1]
        bottom += legend_height + 20
    # decide orientation and label fit for categorical axes
    pw = W - left - right
    if typ == "bar" and not horiz:
        slot = pw / float(len(cats))
        wrapped = {c: T.wrap(c, slot - 8, fs) for c in cats}
        if any(len(v) > 3 or any(T.width(l, fs) > slot - 4 for l in v) for v in wrapped.values()):
            horiz = True
            issues.append(issue("info", "AUTO_HORIZONTAL", "chart " + cid, "category labels do not fit under vertical bars: drawn as horizontal bars"))
    if horiz:
        label_width = max(0, (W - right - 40) * 0.48)
        horizontal_labels = [T.wrap(c, label_width, fs) for c in cats]
        left = 40 + max(T.width(line, fs) for lines in horizontal_labels for line in lines)
        pw = W - left - right
    ph = H - top - bottom
    if pw < 36 or ph < 36:
        issues.append(issue("error", "CHART_AREA_INVALID", "chart " + cid,
                            "available plotting area is too small for the requested labels and tracks"))
        return blocked
    vals = [p["y"] for p in pts]
    def bounds(p):
        return p.get("limits") or (p["y"] - (p["e"] or 0), p["y"] + (p["e"] or 0))
    limits = [v for p in pts for v in bounds(p)]
    lo, hi = min(vals + limits), max(vals + limits)
    if not (math.isfinite(lo) and math.isfinite(hi) and math.isfinite(hi - lo)):
        issues.append(issue("error", "AXIS_RANGE_INVALID", "chart " + cid, "data and uncertainty exceed a finite plotting range"))
        return blocked
    if typ == "bar" and not log:
        lo, hi = min(lo, 0), max(hi, 0)
    if log:
        pos = [v for v in vals + limits if v > 0]
        if lo <= 0:
            issues.append(issue("error", "LOG_NONPOSITIVE", "chart " + cid, "an estimate or interval reaches zero on the log axis"))
            return {"scene": None, "datamap": [], "issues": issues, "info": {}}
        lo, hi = 10 ** math.floor(math.log10(min(pos))), 10 ** math.ceil(math.log10(max(pos) * 1.0001))
        if hi == lo:
            hi = lo * 10
    else:
        step = nice_step(hi - lo)
        lo, hi = math.floor(lo / step + 1e-9) * step, math.ceil(hi / step - 1e-9) * step
        if hi == lo:
            hi = lo + 1
        if cfg.get("sig") or cfg.get("values", "").lower() in ("yes", "true"):
            hi += step * 0.6
    bounds_override = axis_bounds(cfg, lo, hi, issues, cid, log)
    if bounds_override is None:
        return blocked
    lo, hi = bounds_override
    axis_tol = max((hi - lo) * 1e-12, math.ulp(lo), math.ulp(hi))
    clipped = [p for p in pts if min(bounds(p)) < lo - axis_tol or max(bounds(p)) > hi + axis_tol]
    if clipped:
        issues.append(issue("error", "AXIS_CLIPS_DATA", "chart " + cid, "%d value(s) lie outside the axis range %g..%g (e.g. row %d = %s): fix ymin / ymax" % (len(clipped), lo, hi, clipped[0]["row"], clipped[0]["y_raw"])))
        return {"scene": None, "datamap": [], "issues": issues, "info": {}}
    if typ == "bar" and not log and not lo <= 0 <= hi:
        issues.append(issue("error", "BAR_NOT_ZERO_BASED", "chart " + cid,
                            "a linear bar chart must show the zero baseline (axis %g..%g)" % (lo, hi)))
        return blocked
    ratio = (max(abs(v) for v in vals) / max(min(abs(v) for v in vals if v) or [1e-12], 1e-12)) if any(vals) else 1
    if ratio > 1e3 and not log:
        issues.append(issue("warn", "SCALE_SPAN", "chart " + cid, "values span %.0f-fold: small bars vanish on a linear axis, consider `log: yes` or separate panels" % ratio))
    tgt = max(3, min(6, int((pw if horiz else ph) / 48)))
    if horiz:
        ax_v = Axis(lo, hi, left, left + pw, log, tgt)
    else:
        ax_v = Axis(lo, hi, top + ph, top, log, tgt)
    # category / x axis
    ax_c = Axis(*xbounds, left, left + pw) if xbounds else None
    slot = (ph if horiz else pw) / float(len(cats))

    def cpos(i):
        return (top + slot * (i + 0.5)) if horiz else (left + slot * (i + 0.5))

    # ---------------- axes, grid
    axg = []
    tvals, tstep = ax_v.ticks()
    for tv, tick_id in zip(tvals, tick_ids(tvals)):
        p = ax_v.f(tv)
        if horiz:
            axg.append(S.line("grid-" + tick_id, p, top, p, top + ph, stroke="#E3E3E3", sw=0.8))
            axg.append(S.line("tick-v-" + tick_id, p, top + ph, p, top + ph + 5, stroke="#333", sw=1.2))
            axg.append(S.text("ticklabel-v-" + tick_id, p, top + ph + 20, tick_label(tv, tstep, log), size=fs, fill="#222"))
        else:
            axg.append(S.line("grid-" + tick_id, left, p, left + pw, p, stroke="#E3E3E3", sw=0.8))
            axg.append(S.line("tick-v-" + tick_id, left - 5, p, left, p, stroke="#333", sw=1.2))
            axg.append(S.text("ticklabel-v-" + tick_id, left - 9, p + 4, tick_label(tv, tstep, log), size=fs, fill="#222", anchor="end"))
    if horiz:
        axg.append(S.line("axis-cat", left, top, left, top + ph, stroke="#222", sw=1.6))
        axg.append(S.line("axis-val", left, top + ph, left + pw, top + ph, stroke="#222", sw=1.6))
    else:
        axg.append(S.line("axis-val", left, top, left, top + ph, stroke="#222", sw=1.6))
        axg.append(S.line("axis-cat", left, top + ph, left + pw, top + ph, stroke="#222", sw=1.6))
    if numeric_x:
        for tv, tick_id in zip(xticks, tick_ids(xticks)):
            p = ax_c.f(tv)
            axg.append(S.line("tick-c-" + tick_id, p, top + ph, p, top + ph + 5, stroke="#333", sw=1.2))
            axg.append(S.text("ticklabel-c-" + tick_id, p, top + ph + 20, fmt_tick(tv, xtick_step), size=fs, fill="#222"))
    elif typ != "bar" or not horiz:
        for i, c in enumerate(cats):
            lines = T.wrap(c, slot - 8, fs)
            if len(lines) > 3 or any(T.width(l, fs) > slot - 2 for l in lines):
                issues.append(issue("warn", "LABEL_CROWDED", "chart " + cid, "category label '%s' does not fit its slot (%d px): shorten it or enlarge the figure" % (c, slot)))
            axg.append(S.line("tick-c-%d" % i, cpos(i), top + ph, cpos(i), top + ph + 5, stroke="#333", sw=1.2))
            axg.append(S.text("ticklabel-c-%d" % i, cpos(i), top + ph + 20, c, size=fs, fill="#222", lines=lines))
    else:
        line_height = 1.25
        for i, (c, lines) in enumerate(zip(cats, horizontal_labels)):
            axg.append(S.line("tick-c-%d" % i, left - 5, cpos(i), left, cpos(i), stroke="#333", sw=1.2))
            if len(lines) * fs * line_height > slot:
                issues.append(issue("warn", "LABEL_CROWDED", "chart " + cid,
                                    "category label '%s' needs more height in its row: increase the chart height" % c))
            baseline = cpos(i) + 4 - (len(lines) - 1) * fs * line_height / 2
            axg.append(S.text("ticklabel-c-%d" % i, left - 9, baseline, c, size=fs,
                              fill="#222", anchor="end", lines=lines, lh=line_height))
    sc.add("axes", S.group("axes", axg, role="axes", label="axes and ticks"))
    labs = []
    if ylabel:
        if horiz:
            labs.append(S.text("axis-label-val", left + pw / 2.0, H - 26 - legend_height, ylabel, size=fs + 2, fill="#111"))
        else:
            lw = T.width(T.plain(ylabel), fs + 2)
            if lw > ph:
                issues.append(issue("warn", "AXIS_LABEL_LONG", "chart " + cid, "the value-axis label is longer than the axis: shorten it"))
            labs.append(S.text("axis-label-val", 20, top + ph / 2.0, ylabel, size=fs + 2, fill="#111"))
            labs[-1]["rot"] = -90
    if xlabel and not horiz:
        labs.append(S.text("axis-label-cat", left + pw / 2.0, H - 26 - legend_height - track_height,
                           xlabel, size=fs + 2, fill="#111"))
    if heading:
        labs.append(heading)
    sc.add("labels", S.group("labels", labs, role="labels"))
    # ---------------- marks
    marks, errg, sigs, vals_t = [], [], [], []
    datamap = []
    bw_total = slot * 0.72
    kk = max(ns, 1)
    bw = bw_total / kk
    by_series = {s: [] for s in series}
    for p in pts:
        by_series[p["series"]].append(p)
    for si, s in enumerate(series):
        shape = SHAPES[si % len(SHAPES)]
        line_by_category = {}
        for p in sorted(by_series[s], key=lambda q: (cats.index(q["x_raw"]) if not numeric_x else q["x"])):
            ci = cats.index(p["x_raw"])
            suffix = "r%d" % p["row"] if numeric_x or typ == "scatter" else str(ci)
            mid = "mark-%s-%d-%s" % (cid, si, suffix)
            src = " ".join(p["anchors"])
            if typ == "bar":
                off = (si - (kk - 1) / 2.0) * bw
                c0 = cpos(ci) + off
                v0 = ax_v.f(0 if not log else lo)
                v1 = ax_v.f(p["y"])
                if horiz:
                    el = S.rect(mid, min(v0, v1), c0 - bw * 0.46, abs(v1 - v0), bw * 0.92, fill=color[s], stroke="#222", sw=0.8, src=src)
                else:
                    el = S.rect(mid, c0 - bw * 0.46, min(v0, v1), bw * 0.92, abs(v1 - v0), fill=color[s], stroke="#222", sw=0.8, src=src)
                el["val"], el["unit"] = p["y_raw"], unit_y
                marks.append(el)
                px, py = (v1, c0) if horiz else (c0, v1)
            else:
                cx = ax_c.f(p["x"]) if numeric_x else cpos(ci)
                cy = ax_v.f(p["y"])
                px, py = cx, cy
                mark_source = src + " " + p["x_anchor"] if numeric_x and p["x_anchor"] else src
                el = marker(mid, shape, cx, cy, 5.2, color[s], "#222", src=mark_source, val=p["y_raw"], unit=unit_y)
                key = p["x"] if numeric_x else p["x_raw"]
                line_by_category[key] = ((cx, cy), src)
                marks.append(el)
            lower, upper = bounds(p)
            recovered_bounds = None
            if p.get("limits") or p.get("e") is not None:
                e0, e1 = ax_v.f(lower), ax_v.f(upper)
                eid = "err-%s-%d-%s" % (cid, si, suffix)
                esrc = " ".join(p.get("limit_cells") or []) or p.get("e_anchor") or " ".join(p["anchors"])
                if horiz:
                    kids = [S.line(eid + "-stem", e0, c0, e1, c0, stroke="#111", sw=1.4), S.line(eid + "-cap1", e1, c0 - 4, e1, c0 + 4, stroke="#111", sw=1.4), S.line(eid + "-cap0", e0, c0 - 4, e0, c0 + 4, stroke="#111", sw=1.4)]
                else:
                    kx = px
                    kids = [S.line(eid + "-stem", kx, e0, kx, e1, stroke="#111", sw=1.4), S.line(eid + "-cap1", kx - 4, e1, kx + 4, e1, stroke="#111", sw=1.4), S.line(eid + "-cap0", kx - 4, e0, kx + 4, e0, stroke="#111", sw=1.4)]
                g = S.group(eid, kids, src=esrc, role="errorbar", label="error bar (%s) of %s" % (cfg.get("error_kind", "?"), mid))
                g["val"] = "%g .. %g" % (lower, upper) if p.get("limits") else p["e_raw"]
                axis_coord = "x" if horiz else "y"
                recovered_bounds = [ax_v.inv(kids[0][axis_coord + end]) for end in ("1", "2")]
                errg.append(g)
            top_px = py if not horiz else px
            if p.get("sig"):
                tx, ty = (ax_v.f(upper) + 14, py + 4) if horiz else (px, min(ax_v.f(upper), py) - 7)
                sigs.append(S.text("sig-%s-%d-%s" % (cid, si, suffix), tx, ty, p["sig"], size=fs + 2, fill="#111", src=p["g_anchor"], role="significance"))
            if cfg.get("values", "").lower() in ("yes", "true"):
                tx, ty = (ax_v.f(upper) + 6 + (14 if p.get("sig") else 0), py + 4) if horiz else (px, min(ax_v.f(upper), py) - (22 if p.get("sig") else 7))
                vals_t.append(S.text("value-%s-%d-%s" % (cid, si, suffix), tx, ty, p["y_raw"], size=fs - 1, fill="#222", anchor="start" if horiz else "middle", src=src))
            entry = {"element": mid, "anchor": src, "value": p["y_raw"], "unit": unit_y, "series": s, "category": p["x_raw"], "computed": p.get("computed"), "sample_rows": p.get("sample_rows"), "error": p.get("e_raw"), "error_kind": cfg.get("error_kind"), "error_computed": p.get("e_computed"),
                     "error_anchor": p.get("e_anchor"), "limit_cells": p.get("limit_cells"), "limits": p.get("limits"), "read_limits": recovered_bounds, "sig": p.get("sig"), "n": p.get("n")}
            if numeric_x and p["x_anchor"]:
                entry.update(x_anchor=p["x_anchor"], x_value=p.get("x_label", p["x_raw"]), x_unit=unit_x)
            datamap.append(entry)
        if typ == "line":
            # Only an explicit missing observation breaks the line. Series with
            # different sampling schedules need no interpolation at absent rows.
            gap_values = d["gaps"].get(s, set())
            gaps = ({num(c) for c in gap_values} if numeric_x else gap_values) - line_by_category.keys()
            order = sorted({num(c) for c in cats}) if numeric_x else cats
            runs = [[]]
            for category in order:
                if category in gaps and runs[-1]:
                    runs.append([])
                if category in line_by_category:
                    runs[-1].append(line_by_category[category])
            for part, run in enumerate(runs):
                if len(run) > 1:
                    points, sources = zip(*run)
                    id_ = "line-%s-%d" % (cid, si) + ("-seg%d" % (part+1) if gaps else "")
                    sc.add("marks-lines", S.polyline(id_, list(points), stroke=color[s], sw=2.2, role="series-line", src=" ".join(sources)))
    sc.add("marks", S.group("marks-%s" % cid, marks, role="marks", label="data marks"))
    if errg:
        sc.add("errorbars", S.group("errorbars", errg, role="errorbars"))
    if sigs:
        sc.add("significance", S.group("significance", sigs, role="significance"))
    if vals_t:
        sc.add("values", S.group("values", vals_t, role="value-labels"))
    # ---------------- legend
    info = {"canvas": [W, H], "type": typ, "orient": "h" if horiz else "v", "legend": [], "axis": {"lo": lo, "hi": hi, "log": log, "unit": unit_y}, "error_kind": cfg.get("error_kind")}
    if ns > 1:
        kids = []
        for si, (s, lines) in enumerate(zip(series, legend_lines)):
            if legend_bottom:
                lx = 12 + (si % per_row) * cell_width
                y = H - 14 - legend_height + legend_offsets[si // per_row]
            else:
                lx, y = W - right + 14, top + 6 + legend_offsets[si]
            if typ == "bar":
                kids.append(S.rect("legend-sw-%d" % si, lx, y, 16, 14, fill=color[s], stroke="#222", sw=0.8))
            else:
                kids.append(S.line("legend-ln-%d" % si, lx - 2, y + 7, lx + 22, y + 7, stroke=color[s], sw=2.2)) if typ == "line" else None
                kids.append(marker("legend-mk-%d" % si, SHAPES[si % len(SHAPES)], lx + 10, y + 7, 5.2, color[s], "#222"))
            kids.append(S.text("legend-tx-%d" % si, lx + 30, y + 12, s, size=fs, fill="#111",
                               anchor="start", lines=lines, lh=legend_line_height))
            info["legend"].append({"label": s, "color": color[s]})
        sc.add("legend", S.group("legend", [k for k in kids if k], role="legend", label="legend"))
    elif series and series[0] and False:
        pass
    # ---------------- read-back verification
    issues += recover(cid, sc, marks, datamap, ax_v, ax_c, horiz, typ, log, cfg, numeric_x, pts, series, info)
    if scheduled:
        tracks = []
        for row, (s, slots) in enumerate(scheduled.items()):
            y = H - 32 - legend_height - track_height + 20 + row * 19
            tracks.append(S.text("missing-label-%d" % row, left - 10, y + 4, track_labels[s],
                                 size=fs, fill="#222", anchor="end"))
            for ordinal, (label, slot) in enumerate(sorted(slots.items(), key=lambda item: num(item[0]))):
                x = ax_c.f(num(label))
                eid = "missing-%s-%d-%d" % (cid, row, ordinal)
                src = " ".join([slot["planned"], *slot["observed"]])
                if slot["reason"] == "reported_missing":
                    mark = S.rect(eid, x - 3.5, y - 3.5, 7, 7, fill="#fff", stroke=color[s],
                                  sw=1.6, src=src, role="scheduled-missing")
                else:
                    mark = S.circle(eid, x, y, 3.5, fill="#fff", stroke=color[s],
                                    sw=1.6, src=src, role="scheduled-missing")
                tracks.append(mark)
                datamap.append({"element": eid, "anchor": slot["planned"], "series": s, "category": label,
                                "observation_status": "scheduled_missing", "observed_cells": slot["observed"],
                                "missing_reason": slot["reason"], "missing_codes": slot["codes"],
                                "missing_definition": slot["definition"]})
        if explain_missing:
            legend_y = H - 22 - legend_height
            tracks.append(S.rect("key-reported-missing", left, legend_y - 7, 7, 7, fill="#fff", stroke="#222", sw=1.2))
            tracks.append(S.text("key-reported-missing-text", left + 12, legend_y, "Reported missing",
                                 size=fs, anchor="start"))
            if "planned_absence" in missing_kinds:
                key_x = left + 28 + T.width("Reported missing", fs)
                tracks.append(S.circle("key-planned-absence", key_x, legend_y - 3.5, 3.5, fill="#fff", stroke="#222", sw=1.2))
                tracks.append(S.text("key-planned-absence-text", key_x + 9, legend_y, "No record",
                                     size=fs, anchor="start"))
        sc.add("missing-observations", S.group("missing-observations", tracks, role="missing-observations"))
    info["n_marks"] = len(marks)
    info["n_points"] = len(pts)
    info["units"] = d["units"]
    info["table"] = d["name"]
    info["agg"] = d.get("agg")
    return {"scene": sc, "datamap": datamap, "issues": issues, "info": info}


def recover(cid, sc, marks, datamap, ax_v, ax_c, horiz, typ, log, cfg, numeric_x, pts, series, info):
    out = []
    byid = {m["id"]: m for m in marks}
    worst = 0.0
    axis_pixels = abs(ax_v.p1 - ax_v.p0)
    axis_span = ax_v.hi - ax_v.lo
    for dm in datamap:
        el = byid.get(dm["element"])
        if el is None:
            out.append(issue("error", "MARK_MISSING", "chart " + cid, "no element for %s" % dm["anchor"]))
            continue
        want = num(dm["value"])
        if el["t"] == "rect" and typ != "bar":
            got = ax_v.inv(el["y"] + el["h"] / 2.0)
        elif el["t"] == "rect":
            if horiz:
                got = ax_v.inv(el["x"] + el["w"] if want >= 0 else el["x"])
            else:
                got = ax_v.inv(el["y"] if want >= 0 else el["y"] + el["h"])
        elif el["t"] == "circle":
            got = ax_v.inv(el["cy"])
        else:
            ys = [p[1] for p in el["pts"]]
            got = ax_v.inv((min(ys) + max(ys)) / 2.0)
        if log:
            err = abs(math.log10(got) - math.log10(want)) * axis_pixels / (math.log10(ax_v.hi) - math.log10(ax_v.lo))
            bad = err > 0.6
        else:
            err = abs(got - want)
            tolerance = 2.0 if el["t"] == "poly" else (0.75 if typ == "bar" else 1.125)
            bad = err > axis_span * (tolerance / axis_pixels) + max(math.ulp(got), math.ulp(want))
        worst = max(worst, err)
        dm["recovered"] = got
        if bad:
            out.append(issue("error", "DATA_MAP_MISMATCH", "chart %s %s" % (cid, dm["anchor"]), "mark %s reads %.6g but the cell says %s" % (dm["element"], got, dm["value"])))
        if dm.get("x_anchor"):
            x_expected = num(dm["x_value"])
            mark_bounds = S.bbox(el)
            x_read = ax_c.inv((mark_bounds[0] + mark_bounds[2]) / 2)
            dm["x_recovered"] = x_read
            x_tolerance = (ax_c.hi - ax_c.lo) * (0.5 / abs(ax_c.p1 - ax_c.p0))
            if abs(x_read - x_expected) > x_tolerance + max(math.ulp(x_read), math.ulp(x_expected)):
                out.append(issue("error", "DATA_MAP_X_MISMATCH", "chart %s %s" % (cid, dm["x_anchor"]),
                                 "mark %s reads %r on x but the cell says %s" % (dm["element"], x_read, dm["x_value"])))
    info["max_readback_error"] = worst
    if len(marks) != len(pts):
        out.append(issue("error", "MARK_COUNT", "chart " + cid, "%d marks for %d data points" % (len(marks), len(pts))))
    leg = [x["label"] for x in info.get("legend", [])]
    if leg and leg != [s for s in series]:
        out.append(issue("error", "LEGEND_MISMATCH", "chart " + cid, "legend entries %s differ from the series in the data %s" % (leg, series)))
    return out


def axis_bounds(cfg, lo, hi, issues, cid, log=False):
    bounds = [lo, hi]
    for i, key in enumerate(("ymin", "ymax")):
        if cfg.get(key) not in (None, ""):
            value = num(cfg[key]) if NUMERIC_TOKEN.fullmatch(str(cfg[key]).strip()) else None
            if value is None:
                issues.append(issue("error", "BAD_" + key.upper(), "chart " + cid, "%s must be a finite number" % key))
                return None
            bounds[i] = value
    lo, hi = bounds
    if not lo < hi or not math.isfinite(hi - lo) or (log and lo <= 0):
        issues.append(issue("error", "AXIS_RANGE_INVALID", "chart " + cid,
                            "the axis limits must be increasing and finite%s" % (" and above zero" if log else "")))
        return None
    return lo, hi


def heat_missing_pattern(ident, x, y, w, h, state):
    """Use the same editable strokes in SVG and both preview renderers."""
    inset = 2
    step = max(7, max(w, h) / 14)
    x, y, w, h = x + inset, y + inset, w - 2 * inset, h - 2 * inset
    kids = []
    if state == "reported_missing":
        for i in range(1, math.ceil((w + h) / step)):
            offset = i * step
            start, end = max(0, offset - h), min(w, offset)
            kids.append(S.line("%s-hatch-%d" % (ident, i), x + start, y + offset - start,
                               x + end, y + offset - end, stroke="#a0a7ae", sw=1,
                               role="heat-missing-hatch"))
    else:
        rows, cols = max(1, math.floor(h / step)), max(1, math.floor(w / step))
        for row in range(rows):
            for col in range(cols):
                kids.append(S.circle("%s-dot-%d-%d" % (ident, row, col), x + (col + .5) * w / cols,
                                     y + (row + .5) * h / rows, 1, fill="#717c86", stroke="none",
                                     role="heat-missing-dot"))
    return S.group(ident + "-pattern", kids, role="heat-cell-status-pattern")


def heat(cid, cfg, d, sc, issues, unit):
    rows_lab, cols = d["cats"], d["heat_columns"]
    table_cells = d["heat_cells"]
    W, H = sc.w, sc.h
    fs = 12
    if not rows_lab or not cols:
        issues.append(issue("error", "NO_DATA", "chart " + cid, "the heat-map source has no rows or columns"))
        return {"scene": None, "datamap": [], "issues": issues, "info": {}}
    vals = [p["y"] for p in table_cells.values() if p["y"] is not None]
    has_missing = len(vals) != len(rows_lab) * len(cols)
    center_raw = str(cfg.get("center", "")).strip()
    center = num(center_raw) if NUMERIC_TOKEN.fullmatch(center_raw) else None
    if vals:
        lo, hi = min(vals), max(vals)
        bounds = axis_bounds(cfg, lo, hi if hi > lo else lo + 1, issues, cid)
        if bounds is None or not (bounds[0] <= lo <= hi <= bounds[1]):
            if bounds is not None:
                issues.append(issue("error", "AXIS_CLIPS_DATA", "chart " + cid, "the colour scale excludes measured values"))
            return {"scene": None, "datamap": [], "issues": issues, "info": {}}
        lo, hi = bounds
    else:
        lo, hi = None, None
        issues.append(issue("warn", "NO_DATA", "chart " + cid, "no measured numbers; only the source-record status is drawn"))
    if center_raw and (center is None or not vals or not lo < center < hi):
        issues.append(issue("error", "HEAT_CENTER_INVALID", "chart " + cid,
                            "the centre must be a finite number strictly inside the measured colour scale"))
        return {"scene": None, "datamap": [], "issues": issues, "info": {}}

    def colour(value):
        if center is None:
            return interpolate_colour((value - lo) / (hi - lo), VIRIDIS)
        if value <= center:
            position = 0.5 * (value - lo) / (center - lo)
        else:
            position = 0.5 + 0.5 * (value - center) / (hi - center)
        return interpolate_colour(position, DIVERGING)

    left = 24 + max(T.width(r, fs) for r in rows_lab) + 10
    heading, extra_title_height = chart_heading(cfg.get("title"), W, fs)
    top = 56 + extra_title_height if heading else 30
    right, bottom = 110, 24 + 22 * 2 + (28 if has_missing else 0)
    center_label = "Centre: " + center_raw.replace("-", "−")
    if center is not None:
        right = max(right, math.ceil(T.width(center_label, fs - 1)) + 60)
    cw = (W - left - right) / float(len(cols))
    ch = (H - top - bottom) / float(len(rows_lab))
    if cw < 12 or ch < 12:
        issues.append(issue("error", "CHART_AREA_INVALID", "chart " + cid, "increase the canvas size to fit the matrix and its labels"))
        return {"scene": None, "datamap": [], "issues": issues, "info": {}}
    if vals and not unit:
        issues.append(issue("warn", "UNIT_MISSING", "chart " + cid, "no unit for the colour scale: the colour bar is drawn without one"))
    cells, patterns, datamap, lab = [], [], [], []
    missing_styles = {"reported_missing": ("#e4e7eb", "NA", "Reported missing"),
                      "absent_combination": ("#ffffff", "—", "No source record")}
    seen_states = set()
    for ri, row in enumerate(rows_lab):
        for cj, col in enumerate(cols):
            p = table_cells.get((row, col))
            x, y = left + cj * cw, top + ri * ch
            key = "%s-%d-%d" % (cid, ri, cj)
            anchor = " ".join(p["anchors"]) if p else None
            state = "measured" if p and p["y"] is not None else ("reported_missing" if p else "absent_combination")
            seen_states.add(state)
            dm = {"element": "cell-" + key, "anchor": anchor, "value": None, "unit": unit,
                  "series": col, "category": row, "observation_status": state}
            if state == "measured":
                fill, label = colour(p["y"]), p["y_raw"]
                border = "#ffffff"
                dm.update(value=label, fill=fill)
            else:
                fill, label, _ = missing_styles[state]
                border = "#89939a"
                dm.update(observed_cells=p["anchors"] if p else [],
                          missing_reason=state, missing_codes=[p["y_raw"]] if p else [],
                          missing_definition=p.get("missing_definition") if p else None)
            dm["fill"] = fill
            el = S.rect(dm["element"], x, y, cw, ch, fill=fill, stroke=border, sw=1.2, src=anchor, role=state)
            if state == "measured":
                el["val"], el["unit"] = label, unit
            else:
                patterns.append(heat_missing_pattern(el["id"], x, y, cw, ch, state))
            cells.append(el)
            tcol = "#111111" if S.contrast(fill, "#111111") >= S.contrast(fill, "#ffffff") else "#ffffff"
            if cw > T.width(label, fs) + 6 and ch > fs + 4:
                lab.append(S.text("cellval-" + key, x + cw / 2.0, y + ch / 2.0 + 4, label, size=fs - 1, fill=tcol, src=anchor))
            datamap.append(dm)
    sc.add("marks", S.group("marks-%s" % cid, cells, role="marks"))
    if patterns:
        sc.add("cell-status-patterns", S.group("cell-status-patterns", patterns))
    sc.add("values", S.group("values", lab, role="value-labels"))
    axg = []
    for ri, r in enumerate(rows_lab):
        axg.append(S.text("rowlabel-%d" % ri, left - 8, top + ri * ch + ch / 2.0 + 4, r, size=fs, fill="#222", anchor="end"))
    for cj, c in enumerate(cols):
        lines = T.wrap(c, cw - 4, fs)
        if len(lines) > 2:
            issues.append(issue("warn", "LABEL_CROWDED", "chart " + cid, "column label '%s' needs %d lines" % (c, len(lines))))
        axg.append(S.text("collabel-%d" % cj, left + cj * cw + cw / 2.0, top + len(rows_lab) * ch + 18, c, size=fs, fill="#222", lines=lines))
    cb_x, cb_y, cb_h = W - right + 28, top, H - top - bottom
    steps = 40
    cb, legend_items = [], []
    if vals:
        legend_items.append({"label": "Colour scale", "unit": unit, "lo": lo, "hi": hi, "center": center})
        for k in range(steps):
            value = lo + (hi - lo) * ((k + 0.5) / steps)
            cb.append(S.rect("cbar-%d" % k, cb_x, cb_y + cb_h * (1 - (k + 1) / float(steps)), 16, cb_h / float(steps) + 0.6, fill=colour(value), stroke="none"))
        axis = Axis(lo, hi, cb_y + cb_h, cb_y, target=4)
        ticks, step = axis.ticks()
        labels = [(value, fmt_tick(value, step)) for value in ticks]
        if center is not None:
            center_y = axis.f(center)
            labels = [(value, label) for value, label in labels if abs(axis.f(value) - center_y) >= fs + 4]
            labels.append((center, center_label))
        for k, (v, label) in enumerate(labels):
            yy = axis.f(v)
            cb.append(S.line("cbar-tick-%d" % k, cb_x + 16, yy, cb_x + 21, yy, stroke="#333", sw=1.2))
            cb.append(S.text("cbar-label-%d" % k, cb_x + 25, yy + 4, label, size=fs - 1, fill="#222", anchor="start"))
        if unit:
            cb.append(S.text("cbar-unit", cb_x, cb_y - 8, unit, size=fs, fill="#111", anchor="start"))
    key_x = 24
    for state, (fill, symbol, legend) in missing_styles.items():
        if state not in seen_states:
            continue
        key = "key-" + state
        legend_items.append({"label": legend, "style": state})
        cb.append(S.rect(key, key_x, H - 26, 15, 15, fill=fill, stroke="#89939a", sw=1.2))
        cb.append(heat_missing_pattern(key, key_x, H - 26, 15, 15, state))
        cb.append(S.text("key-label-" + state, key_x + 21, H - 14, symbol + "  " + legend, size=fs, anchor="start"))
        key_x += T.width(symbol + "  " + legend, fs) + 36
    sc.add("axes", S.group("axes", axg, role="axes"))
    sc.add("legend", S.group("legend", cb, role="legend", label="colour scale"))
    if heading:
        sc.add("labels", S.group("labels", [heading], role="labels"))
    worst = 0.0
    for dm, el in zip(datamap, cells):
        if dm["observation_status"] == "measured" and el["fill"] != colour(num(dm["value"])):
            issues.append(issue("error", "DATA_MAP_MISMATCH", "chart %s %s" % (cid, dm["anchor"]), "cell colour does not match the scale for %s" % dm["value"]))
    scale = {"lo": lo, "hi": hi, "unit": unit, "center": center}
    for dm in datamap:
        dm["colour_scale"] = scale
    info = {"canvas": [W, H], "type": "heat", "legend": legend_items, "axis": scale, "n_marks": len(cells), "n_points": len(vals), "max_readback_error": worst, "units": d["units"], "table": d["name"]}
    return {"scene": sc, "datamap": datamap, "issues": issues, "info": info}
