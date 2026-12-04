"""panels - several things on one canvas: multi-panel chart figures and the graphical abstract.

compose_charts(): chart scenes on a grid with panel letters A, B, C (each chart keeps its own element ids, prefixed with the panel).
abstract():       panels in reading order (problem -> method -> result -> conclusion ...), each with a heading, claim cards that cite their sources, optional big-number callouts (value + unit),
                  an embedded chart (rebuilt at the panel's width, so its text keeps its size) and an optional mini diagram of the nodes assigned to the panel.
Every claim card is checked against its cited text: numbers and units, entity-like names, and a content-word overlap.  Nothing here calls a model.
"""
from __future__ import annotations

import re

import fk_text as T
import scene as S
import fsrc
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
def parse_item(raw):
    """'- text | source: @E003.1 @fig:2 | value: 62 % | kind: generic'  ->  dict"""
    parts = [p.strip() for p in raw.split("|")]
    it = {"text": parts[0], "anchors": [], "value": None, "unit": None, "kind": None, "raw": raw}
    for p in parts[1:]:
        m = re.match(r"^(source|src|value|unit|kind|label|context|compare|group|match)\s*:\s*(.*)$", p, re.I)
        if not m:
            it["anchors"] += [a for a in re.findall(r"@([\w:.\-#]+)", p)]
            continue
        k, v = m.group(1).lower(), m.group(2)
        if k in ("source", "src"):
            it["anchors"] += re.findall(r"@([\w:.\-#]+)", v)
        elif k == "value":
            mv = re.match(r"^\s*([-+−]?\d+(?:[.,]\d+)?(?:[eE][-+]?\d+)?)\s*(.*)$", v)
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
        elif k in ("compare", "group", "match"):
            it[k] = v.strip()
    return it


def content_words(s):
    return {w for w in re.findall(r"[A-Za-z][A-Za-z\-]{3,}", s.lower()) if w not in STOP}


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
        from decimal import Decimal, InvalidOperation
        def reject(message):
            return out + [issue("error", "COMPARISON_INVALID", where, message)]
        if it["compare"] not in ("difference", "percent_change") or it.get("value") or it.get("unit"):
            return reject("derive the value and unit from two cells using difference or percent_change")
        if len(cells) != 2 or len(it["anchors"]) != 2:
            return reject("cite the baseline and comparison cells in that order")
        before, after = cells
        if any(before.get(k) != after.get(k) for k in ("table", "header", "unit")) or before["row"] == after["row"]:
            return reject("comparison requires distinct rows from one measurement column")
        table = index.table(before["table"])
        left, right = [dict(zip(table["header"], table["rows"][c["row"]-1])) for c in cells]
        group = it.get("group")
        if not left.get(group) or not right.get(group) or left[group] == right[group] or group == before["header"]:
            return reject("name a grouping column with different nonempty values")
        matched = [s.strip() for s in it.get("match", "").split(";") if s.strip()]
        if any(not left.get(k) or left[k] != right[k] for k in matched):
            return reject("matched conditions differ or are missing")
        try:
            a, b = [Decimal(c["text"].strip().replace("−", "-")) for c in cells]
        except InvalidOperation:
            return reject("both measurement cells must contain decimal numbers")
        if not a.is_finite() or not b.is_finite() or (it["compare"] == "percent_change" and a <= 0):
            return reject("measurements must be finite and relative change requires a positive baseline")
        raw_unit = before.get("unit") or ""
        delta = b-a
        unit = "pp" if raw_unit == "%" else raw_unit
        if it["compare"] == "percent_change":
            delta, unit = (delta/a)*100, "%"
        it["value"] = format(delta, ".5g")
        it["unit"] = unit
        it["caption"] = "%s, %s: %s %s%s → %s %s%s" % (before["header"], it["compare"].replace("_", " "), left[group], a, " "+raw_unit if raw_unit else "", right[group], b, " "+raw_unit if raw_unit else "")
        if matched:
            it["caption"] += " · " + ", ".join(k+"="+left[k] for k in matched)
        return out
    if not it["anchors"]:
        if it.get("kind") != "generic":
            out.append(issue("error", "ITEM_NO_SOURCE", where, "'%s' has no source: cite it, or mark `kind: generic` for wording that is yours" % it["text"][:60]))
        return out
    if not txt:
        return out
    ev_nums = set(nlib.numbers_ev(txt))
    for n in [nlib.norm_num(m.group(0)) for m in re.finditer(r"(?<![A-Za-z0-9_.\-])\d+(?:[.,]\d+)?(?![A-Za-z0-9_\-])", it["text"])]:
        if n not in ev_nums:
            out.append(issue("error", "NUMBER_NOT_IN_SOURCE", where, "number %s in '%s' is not in the cited text" % (n, it["text"][:60])))
    if it.get("value") is not None:
        vn = nlib.norm_num(it["value"])
        matched_cells = [c for c in cells if
            nlib.norm_num(c["text"].strip()) == vn and
            (not it.get("unit") or "".join(it["unit"].split()) == "".join((c.get("unit") or "").split()))
        ]
        if cells and not matched_cells:
            out.append(issue("error", "CALLOUT_CELL_MISMATCH", where, "the callout value and unit must come from the same cited cell"))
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
        if re.match(r"^[-+−]?\d", str(it["value"])) and vn not in ev_nums:
            out.append(issue("error", "VALUE_NOT_IN_SOURCE", where, "value %s is not in the cited text" % it["value"]))
        elif it.get("unit") and not re.search(re.escape(it["unit"].strip()), txt, re.I) and not re.search(re.escape(re.sub(r"\s+", "", it["unit"])), re.sub(r"\s+", "", txt), re.I):
            out.append(issue("error", "UNIT_NOT_IN_SOURCE", where, "unit '%s' of value %s does not occur in the cited text" % (it["unit"], it["value"])))
    ents = []
    for m in fsrc.ENTITY.finditer(it["text"]):
        e = m.group(0)
        if e in ("DNA", "RNA", "ATP", "PDF", "SVG", "PNG", "The", "In"):
            continue
        if re.fullmatch(r"[A-Z][a-z]+", e):
            continue
        ents.append(e)
    miss = [e for e in dict.fromkeys(ents) if not re.search(r"(?<![A-Za-z0-9])" + re.escape(e) + r"(?![A-Za-z0-9])", txt, re.I)]
    if miss:
        out.append(issue("error", "ENTITY_NOT_IN_SOURCE", where, "name(s) %s in '%s' do not occur in the cited text" % (", ".join(miss), it["text"][:60])))
    cw = content_words(it["text"])
    if len(cw) >= 3:
        have = content_words(txt)
        ratio = len(cw & have) / float(len(cw))
        if ratio < 0.34:
            out.append(issue("warn", "CLAIM_WEAK_SUPPORT", where, "only %d%% of the content words of '%s' occur in the cited text: check that the source says this" % (ratio * 100, it["text"][:60])))
    return out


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
    fs = 13
    sc = S.Scene(W, 100, bg=fig.get("bg", "#ffffff"), title=fig.get("title") or "Graphical abstract", lang=fig.get("lang", "en"))
    y0 = pad + (46 if fig.get("title") else 0)
    cells = []
    datamaps = {}
    all_nodes, all_edges = [], []
    for k, p in enumerate(panels):
        role = (p.get("role") or p.get("kind") or "other").lower()
        role = role if role in ROLE_FILL else "other"
        items = [parse_item(b) for b in p.get("bullets", [])]
        for _i, it in enumerate(items):
            it["_i"] = _i
        p_anchors = p.get("anchors", [])
        inner = pw - 24
        body = []   # (kind, payload, height)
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
        if p.get("chart"):
            cid = p["chart"].strip()
            if cid not in cfgs:
                issues.append(issue("error", "PANEL_CHART_UNKNOWN", "panel " + p["id"], "chart '%s' is not defined" % cid))
            else:
                c = dict(cfgs[cid], size="%dx%d" % (int(inner), int(min(inner * 1.0, 330))))
                r = CH.build(cid, c, index, fig)
                issues += r["issues"]
                datamaps[cid] = r["datamap"]
                if r["scene"] is not None:
                    body.append(("chart", (cid, r), r["scene"].h + 8, None))
        pn = [n for n in spec["nodes"] if n.get("group") == p["id"]]
        if pn:
            pe = [e for e in spec["edges"] if e["from"] in {n["id"] for n in pn} and e["to"] in {n["id"] for n in pn}]
            sub = {"figure": {"kind": "schematic", "font": 13, "max_node_w": int(inner - 40), "mode": "tb", "lang": fig.get("lang", "en")}, "groups": [], "nodes": [dict(n, group=None) for n in pn], "edges": pe, "legend": {"show": False}}
            ssc, lay, info = FD.draw(sub, {"min_width": 0, "margin": 14, "gap_y": 36, "max_w": int(inner - 40)})
            body.append(("diagram", (ssc, pn, pe), ssc.h + 8, None))
            all_nodes += pn
            all_edges += pe
        title_lines = T.wrap(p.get("title") or p["id"], pw - 58, fs + 3, "bold")
        head_h = max(40, len(title_lines) * (fs+3) * 1.25 + 16)
        hgt = head_h + 12 + sum(b[2] + 10 for b in body) + 6
        cells.append({"p": p, "role": role, "body": body, "h": hgt, "anchors": p_anchors, "head_h": head_h, "title_lines": title_lines})
        if p_anchors:
            txt, bad = "", []
            for a in p_anchors:
                if not index.resolve(a):
                    issues.append(issue("error", "BAD_ANCHOR", "panel " + p["id"], "anchor '%s' does not exist" % a))
    rowh = [max(c["h"] for j, c in enumerate(cells) if j // cols == r) for r in range(rows)]
    H = y0 + sum(rowh) + gap * (rows - 1) + pad
    sc.h = float(H)
    if fig.get("title"):
        sc.add("title", S.text("title", W / 2.0, 34, fig["title"], size=fs + 7, fill="#111", weight="bold"))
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
                elif kind == "chart":
                    cid, rb = payload
                    S.place(sc, rb["scene"], x + (pw - rb["scene"].w) / 2.0, yy, "p%s-" % cid)
                elif kind == "diagram":
                    ssc, pn, pe = payload
                    S.place(sc, ssc, x + (pw - ssc.w) / 2.0, yy, "d%s-" % p["id"])
                yy += h + 10
            pos.append({"panel": p["id"], "box": [x, y, pw, hh]})
        y += rowh[r] + gap
    # reading-order arrows between neighbours in a row
    for r in range(rows):
        for c in range(cols - 1):
            j = r * cols + c
            if j + 1 >= n:
                continue
            x = pad + c * (pw + gap) + pw
            ym = y0 + sum(rowh[:r]) + gap * r + 60
            poly = [(x + 6, ym - 14), (x + gap - 6, ym), (x + 6, ym + 14)]
            sc.add("flow", S.polygon("flow-%d-%d" % (j + 1, j + 2), poly, fill="#555555", role="reading-order"))
    # legend for diagram nodes/edges
    info = {"canvas": [W, H], "panels": pos, "legend_items": []}
    if all_nodes or all_edges:
        kinds, types = FD.used_legend(all_nodes, all_edges)
        items = [("node", k, FD.KIND_LABEL[k], FD.NODE_STYLE.get(k, FD.DEFAULT_NODE)) for k in kinds] + [("edge", t, FD.EDGE_LABEL[t], FD.EDGE_STYLE[t]) for t in types]
        if items:
            lf = 11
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
