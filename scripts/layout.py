"""layout - positions and routes for a node-edge figure.

layout(nodes, edges, groups, opts) -> dict(nodes={id: box}, groups={id: box}, edges={id: route}, canvas=(w, h), issues=[...])
modes:  'bands'   groups of kind compartment/band are stacked rows (top to bottom in `order`); rows inside a band follow the edge order      (pathways, cell compartments)
        'tb'      layered top -> bottom; groups are containers drawn around their members                                                      (schematics)
        'lr'      layered left -> right; groups of kind lane are rows; other groups are containers                                           (apparatus, technical routes)
Layering = longest path after breaking cycles (feedback / association / part_of / binds edges do not layer); order inside a layer = barycentre sweeps constrained by group.
Edges: straight when free, otherwise orthogonal with one detour; port spreading on shared sides. Issues: node overlap, edge through a node, crossings, group overlap, text that cannot fit.
Standard library + fk_text. Nothing here calls a model.
"""
from __future__ import annotations

import math

import fk_text as T

NO_LAYER = {"feedback", "association", "part_of"}


def node_size(n, size, max_w, pad_x=12, pad_y=9, min_w=96, lh=1.25):
    label = T.plain(n.get("label", ""))
    inner = max_w - 2 * pad_x
    style = "italic" if n.get("italic") else "normal"
    lines = T.wrap(label, inner, size, style)
    # wrap works on the plain text; keep the markup lines in the same breaks by re-splitting the original on the same words
    src = n.get("label", "")
    if len(lines) > 1 and src != label:
        words = src.split(" ")
        per, i, mk = [len(l.split(" ")) for l in lines], 0, []
        for c in per:
            mk.append(" ".join(words[i:i + c]))
            i += c
        lines_markup = mk if len(mk) == len(lines) else lines
    else:
        lines_markup = lines if src == label else [src]
    w = max([T.width(l, size, style) for l in lines] or [0]) + 2 * pad_x
    if n.get("badge"):
        w += size * 0.6
    h = len(lines) * size * lh + 2 * pad_y
    if n.get("kind") == "decision":
        w, h = 2 * w, 2 * h
    return {"w": max(w, min_w), "h": h, "lines": lines_markup, "size": size, "pad_x": pad_x, "diamond": n.get("kind") == "decision"}


def _layering(ids, edges):
    out, preds, succ = {i: [] for i in ids}, {i: [] for i in ids}, {i: [] for i in ids}
    for e in edges:
        if e["type"] in NO_LAYER or e.get("route") == "feedback" or e["from"] == e["to"] or e["from"] not in out or e["to"] not in out:
            continue
        succ[e["from"]].append(e["to"])
    # break cycles with an iterative DFS (back edges are dropped from the layering only)
    state, back = {}, set()
    for root in ids:
        if root in state:
            continue
        stack = [(root, iter(succ[root]))]
        state[root] = 1
        while stack:
            v, it = stack[-1]
            nxt = next(it, None)
            if nxt is None:
                state[v] = 2
                stack.pop()
            elif state.get(nxt) == 1:
                back.add((v, nxt))
            elif nxt not in state:
                state[nxt] = 1
                stack.append((nxt, iter(succ[nxt])))
    for v in ids:
        for w in succ[v]:
            if (v, w) not in back:
                preds[w].append(v)
    layer, order = {}, []
    indeg = {v: len(preds[v]) for v in ids}
    queue = [v for v in ids if indeg[v] == 0]
    for v in queue:
        layer[v] = 0
    i = 0
    while i < len(queue):
        v = queue[i]
        i += 1
        order.append(v)
        for w in succ[v]:
            if (v, w) in back:
                continue
            layer[w] = max(layer.get(w, 0), layer[v] + 1)
            indeg[w] -= 1
            if indeg[w] == 0:
                queue.append(w)
    for v in ids:
        layer.setdefault(v, 0)
    # pull pure sources down next to their earliest successor (a source has no reason to sit at the very top)
    has_pred = {w for v in ids for w in succ[v] if (v, w) not in back}
    for v in ids:
        if v not in has_pred:
            nxt = [layer[w] for w in succ[v] if (v, w) not in back]
            if nxt:
                layer[v] = max(min(nxt) - 1, 0)
    # nodes that only have association / part_of / feedback edges sit in the layer of their neighbour (a sensor next to the device it watches)
    lay_edges = {v for v in ids for w in succ[v]} | {w for v in ids for w in succ[v]}
    for _ in range(2):
        for e in edges:
            if e["type"] in ("association", "part_of") and e["from"] in out and e["to"] in out:
                a, b = e["from"], e["to"]
                if a not in lay_edges and b in lay_edges:
                    layer[a] = layer[b]
                elif b not in lay_edges and a in lay_edges:
                    layer[b] = layer[a]
    return layer, back


def _separate_containers(layer, ids, nmap, groups, edges, back):
    """sibling container groups must occupy separate layers (else their boxes interleave): push later containers down, then restore edge order"""
    gmap = {g["id"]: g for g in groups}
    cont = [g for g in groups if g.get("kind") not in ("compartment", "band", "lane")]
    if len(cont) < 2:
        return layer
    members = {g["id"]: [i for i in ids if g["id"] in _group_chain(nmap[i].get("group"), gmap)] for g in cont}
    parents = {}
    for g in cont:
        if members[g["id"]]:
            parents.setdefault(g.get("parent"), []).append(g["id"])
    depth = lambda gid: len(_group_chain(gid, gmap))
    pairs = [(e["from"], e["to"]) for e in edges if e["type"] not in NO_LAYER and e.get("route") != "feedback" and e["from"] in layer and e["to"] in layer and e["from"] != e["to"] and (e["from"], e["to"]) not in back]
    for _ in range(4):
        moved = False
        for par in sorted(parents, key=lambda p_: depth(p_) if p_ else 0):
            kids = parents[par]
            if len(kids) < 2:
                continue
            spans = {k: (min(layer[i] for i in members[k]), max(layer[i] for i in members[k])) for k in kids}
            prev_max, prev_span = None, None
            for k in sorted(kids, key=lambda k: (spans[k][0], spans[k][1])):
                lo, hi = spans[k]
                if prev_span is not None and lo == hi and prev_span == (lo, hi):
                    continue  # parallel one-row groups (e.g. two target regions) stay side by side in that row
                prev_span = (lo, hi)
                if prev_max is not None and lo <= prev_max:
                    sh = prev_max + 1 - lo
                    for i in members[k]:
                        layer[i] += sh
                    spans[k] = (lo + sh, hi + sh)
                    moved = True
                prev_max = spans[k][1]
        for _r in range(len(ids) + 1):
            ch = False
            for u, v in pairs:
                if layer[v] <= layer[u]:
                    layer[v] = layer[u] + 1
                    ch = True
            if not ch:
                break
        if not moved:
            break
    return layer


def _spread(row_ids, desired, boxes, gap):
    """keep the order of row_ids sorted by desired x, place them with min spacing around the mean of their desired positions"""
    ids = sorted(row_ids, key=lambda i: desired[i])
    xs, cur = {}, None
    for i in ids:
        w = boxes[i]["w"]
        x = desired[i] - w / 2.0
        if cur is not None and x < cur:
            x = cur
        xs[i] = x
        cur = x + w + gap
    # re-centre the whole row on the mean of the desired centres
    want = sum(desired[i] for i in ids) / len(ids)
    have = sum(xs[i] + boxes[i]["w"] / 2.0 for i in ids) / len(ids)
    shift = want - have
    return {i: xs[i] + shift for i in ids}


def _group_chain(gid, groups):
    chain = []
    while gid and gid in groups and gid not in chain:
        chain.append(gid)
        gid = groups.get(gid, {}).get("parent")
    return chain


def _pack_hierarchy(nodes, groups, boxes, o):
    """Measure each subtree before placing it. Unassigned nodes are root siblings."""
    children = {}
    group_boxes = {}
    for g in sorted(groups, key=lambda g: g.get("order") or 0):
        children.setdefault(g.get("parent"), []).append(("group", g["id"]))
    for n in nodes:
        children.setdefault(n.get("group"), []).append(("node", n["id"]))
    group_map = {g["id"]: g for g in groups}
    offsets = {}
    gap = 2 * o["font"]

    def measure(gid):
        sizes = []
        for kind, key in children.get(gid, []):
            if kind == "group":
                w, h = measure(key)
            else:
                w, h = boxes[key]["w"], boxes[key]["h"]
            sizes.append((kind, key, w, h))
        pad = o["group_pad"] if gid is not None else o["margin"] * .5
        heading = max(24, 1.6 * o["font"]) if gid is not None else o["title_h"]
        label_width = T.width(group_map[gid]["label"], o["font"] - 1) + 8 if gid is not None else 0
        choices = []
        for columns in range(1, min(4, max(1, len(sizes))) + 1):
            positions, widest, y = [], 0, pad + heading
            for start in range(0, len(sizes), columns):
                row = sizes[start:start+columns]
                x = pad
                for kind, key, w, h in row:
                    positions.append((kind, key, x, y))
                    x += w + gap
                widest = max(widest, x - pad - gap)
                y += max(item[3] for item in row) + gap
            w = 2 * pad + max(widest, label_width)
            h = y + pad - (gap if sizes else 0)
            choices.append((max(w, 1.32*h), w*h, w, h, positions))
            if 1 < columns < len(sizes):
                stacks = [[] for _ in range(columns)]
                heights = [0.] * columns
                for item in sizes:
                    col = min(range(columns), key=heights.__getitem__)
                    stacks[col].append(item)
                    heights[col] += item[3] + gap
                x, positions = pad, []
                for stack in stacks:
                    y = pad + heading
                    for kind, key, w, h in stack:
                        positions.append((kind, key, x, y))
                        y += h + gap
                    x += max(item[2] for item in stack) + gap
                w = max(x-gap+pad, 2*pad+label_width)
                h = 2*pad + heading + max(heights) - gap
                choices.append((max(w, 1.32*h), w*h, w, h, positions))
        _, _, w, h, offsets[gid] = min(choices, key=lambda v: v[:2])
        if gid is not None:
            group_boxes[gid] = dict(w=w, h=h, kind=group_map[gid].get("kind"), band=False)
        return w, h

    def place(gid, left, top):
        for kind, key, dx, dy in offsets[gid]:
            x, y = left + dx, top + dy
            box = group_boxes[key] if kind == "group" else boxes[key]
            box.update(x=x, y=y)
            if kind == "group":
                place(key, x, y)

    width, height = measure(None)
    place(None, 0, 0)
    return group_boxes, width, height


def layout(nodes, edges, groups, opts):
    o = {"mode": "tb", "font": 15, "max_w": 170, "gap_x": 46, "gap_y": 64, "margin": 40, "group_pad": 22, "legend_h": 0, "title_h": 0, "band_pad": 18, "band_label_w": 0}
    o.update(opts or {})
    gmap = {g["id"]: g for g in groups}
    ids = [n["id"] for n in nodes]
    nmap = {n["id"]: n for n in nodes}
    issues = []
    boxes = {}
    for n in nodes:
        sz = n.get("font") or o["font"]
        b = node_size(n, sz, o["max_w"])
        b.update({"id": n["id"], "kind": n.get("kind"), "x": 0.0, "y": 0.0})
        boxes[n["id"]] = b
        if len(b["lines"]) > 4:
            issues.append(("warn", "LONG_LABEL", "node '%s' needs %d lines: shorten the label" % (n["id"], len(b["lines"]))))
    layer, back = _layering(ids, edges)
    mode = o["mode"]
    if mode in ("tb", "lr"):
        layer = _separate_containers(layer, ids, nmap, groups, edges, back)
    nbr = {i: [] for i in ids}
    for e in edges:
        if e["from"] in nbr and e["to"] in nbr and e["from"] != e["to"]:
            nbr[e["from"]].append(e["to"])
            nbr[e["to"]].append(e["from"])
    order_idx = {i: k for k, i in enumerate(ids)}
    gorder = {g["id"]: (g.get("order") if g.get("order") is not None else k) for k, g in enumerate(groups)}

    def band_of(nid):
        for gid in _group_chain(nmap[nid].get("group"), gmap):
            if gmap[gid].get("kind") in ("compartment", "band", "lane"):
                return gid
        return None
    gx = o["gap_x"]
    gy = o["gap_y"]
    if mode == "bands":
        bands = sorted([g["id"] for g in groups if g.get("kind") in ("compartment", "band", "lane")], key=lambda g: gorder[g])
        if not bands:
            mode = "tb"
    if mode == "hierarchy":
        gbox, W, H = _pack_hierarchy(nodes, groups, boxes, o)
    elif mode == "bands":
        members = {b: [] for b in bands}
        loose = []
        for i in ids:
            b = band_of(i)
            (members[b] if b in members else loose).append(i)
        if loose:
            issues.append(("warn", "NODE_WITHOUT_BAND", "nodes %s belong to no compartment: placed in the first one" % ", ".join(loose[:5])))
            members[bands[0]] += loose
        rows = {}  # node -> (band, row)
        for b in bands:
            ls = sorted({layer[i] for i in members[b]})
            for i in members[b]:
                rows[i] = (b, ls.index(layer[i]))
        # x: iterate barycentre placement inside each (band,row)
        keyrows = {}
        for i in ids:
            keyrows.setdefault(rows[i], []).append(i)
        cx = {}
        total_w = max(sum(boxes[i]["w"] + gx for i in r) for r in keyrows.values()) if keyrows else 400
        for k, r in keyrows.items():
            r.sort(key=lambda i: order_idx[i])
            span = sum(boxes[i]["w"] + gx for i in r) - gx
            x = (total_w - span) / 2.0
            for i in r:
                cx[i] = x + boxes[i]["w"] / 2.0
                x += boxes[i]["w"] + gx
        for _ in range(5):
            desired = {i: (sum(cx[j] for j in nbr[i]) / len(nbr[i]) if nbr[i] else cx[i]) for i in ids}
            for k, r in keyrows.items():
                pos = _spread(r, desired, boxes, gx)
                for i in r:
                    cx[i] = pos[i] + boxes[i]["w"] / 2.0
        minx = min(cx[i] - boxes[i]["w"] / 2.0 for i in ids)
        y = o["margin"] + o["title_h"]
        gbox = {}
        for b in bands:
            r_idx = sorted({rows[i][1] for i in members[b]})
            pad = o["band_pad"]
            lab_h = gmap[b].get("label_h", 26)
            ry = y + lab_h + pad
            for ri in r_idx:
                row_nodes = [i for i in members[b] if rows[i][1] == ri]
                rh = max(boxes[i]["h"] for i in row_nodes)
                for i in row_nodes:
                    boxes[i]["x"] = cx[i] - boxes[i]["w"] / 2.0 - minx + o["margin"] + o["band_label_w"]
                    boxes[i]["y"] = ry + (rh - boxes[i]["h"]) / 2.0
                ry += rh + (gy * 0.7)
            band_h = max(ry - gy * 0.7 - y + pad, lab_h + 2 * pad + 40)
            gbox[b] = {"x": o["margin"] * 0.5, "y": y, "w": None, "h": band_h, "kind": gmap[b].get("kind"), "band": True}
            y += band_h + 10
        right = max(boxes[i]["x"] + boxes[i]["w"] for i in ids) + o["margin"] + o["margin"] * 0.5
        for b in bands:
            gbox[b]["w"] = right - gbox[b]["x"] - o["margin"] * 0.5
        W, H = right, y + o["margin"] * 0.5
    else:
        lanes = sorted([g["id"] for g in groups if g.get("kind") == "lane"], key=lambda g: gorder[g]) if mode == "lr" else []
        layers = {}
        for i in ids:
            layers.setdefault(layer[i], []).append(i)
        L = sorted(layers)
        # initial order inside a layer: by group, then input order
        def gkey(i):
            ch = _group_chain(nmap[i].get("group"), gmap)
            return tuple(gorder[g] for g in reversed(ch)) or (-1,)
        for l in L:
            layers[l].sort(key=lambda i: (gkey(i), order_idx[i]))
        pos = {i: float(k) for l in L for k, i in enumerate(layers[l])}
        for _ in range(4):
            for seq in (L, L[::-1]):
                for l in seq:
                    for i in layers[l]:
                        ns = [pos[j] for j in nbr[i] if layer[j] != l]
                        pos[i] = (sum(ns) / len(ns)) if ns else pos[i]
                    layers[l].sort(key=lambda i: (gkey(i), pos[i], order_idx[i]))
                    for k, i in enumerate(layers[l]):
                        pos[i] = float(k)
        horizontal = mode == "lr"

        def cgap(cur, nxt):
            def chains(ns):
                return {g for i in ns for g in _group_chain(nmap[i].get("group"), gmap) if gmap[g].get("kind") not in ("compartment", "band", "lane")}
            a_, b_ = chains(cur), chains(nxt)
            return len(b_ - a_) * (o["group_pad"] + 24) + len(a_ - b_) * o["group_pad"]
        if not horizontal:
            y = o["margin"] + o["title_h"]
            def sep(a_, b_):  # extra room where neighbours in a row belong to different container groups (their boxes need a gap)
                ca = [g for g in _group_chain(nmap[a_].get("group"), gmap) if gmap[g].get("kind") not in ("compartment", "band", "lane")]
                cb = [g for g in _group_chain(nmap[b_].get("group"), gmap) if gmap[g].get("kind") not in ("compartment", "band", "lane")]
                return o["group_pad"] * (len(set(ca) ^ set(cb)) and 2) if ca != cb else 0
            width = {l: sum(boxes[i]["w"] for i in layers[l]) + gx * (len(layers[l]) - 1) + sum(sep(a_, b_) for a_, b_ in zip(layers[l], layers[l][1:])) for l in L}
            W0 = max(width.values()) if width else 300
            for li, l in enumerate(L):
                rh = max(boxes[i]["h"] for i in layers[l])
                x = o["margin"] + (W0 - width[l]) / 2.0
                for k_, i in enumerate(layers[l]):
                    boxes[i]["x"], boxes[i]["y"] = x, y + (rh - boxes[i]["h"]) / 2.0
                    x += boxes[i]["w"] + gx + (sep(i, layers[l][k_ + 1]) if k_ + 1 < len(layers[l]) else 0)
                y += rh + gy + (cgap(layers[l], layers[L[li + 1]]) if li + 1 < len(L) else 0)
            W, H = W0 + 2 * o["margin"], y - gy + o["margin"]
            gbox = {}
        else:
            x = o["margin"]
            colw = {l: max(boxes[i]["w"] for i in layers[l]) for l in L}
            lane_of = {i: band_of(i) for i in ids}
            if lanes:
                stacks = {}
                for i in ids:
                    stacks.setdefault((lane_of[i] if lane_of[i] in lanes else lanes[0], layer[i]), []).append(i)
                lane_h = {}
                for ln in lanes:
                    lane_h[ln] = max([sum(boxes[i]["h"] for i in s) + gy * 0.45 * (len(s) - 1) for (b, _), s in stacks.items() if b == ln] or [60]) + 2 * o["band_pad"] + 26
                ytop, laneY = o["margin"] + o["title_h"], {}
                for ln in lanes:
                    laneY[ln] = ytop
                    ytop += lane_h[ln] + 8
                xcol = {}
                for li, l in enumerate(L):
                    xcol[l] = x
                    x += colw[l] + gx + (cgap(layers[l], layers[L[li + 1]]) if li + 1 < len(L) else 0)
                for (b, l), s in stacks.items():
                    th = sum(boxes[i]["h"] for i in s) + gy * 0.45 * (len(s) - 1)
                    yy = laneY[b] + 26 + o["band_pad"] + (lane_h[b] - 26 - 2 * o["band_pad"] - th) / 2.0
                    for i in s:
                        boxes[i]["x"] = xcol[l] + (colw[l] - boxes[i]["w"]) / 2.0
                        boxes[i]["y"] = yy
                        yy += boxes[i]["h"] + gy * 0.45
                W = x - gx + o["margin"]
                H = ytop - 8 + o["margin"] * 0.5
                gbox = {ln: {"x": o["margin"] * 0.5, "y": laneY[ln], "w": W - o["margin"], "h": lane_h[ln], "kind": "lane", "band": True} for ln in lanes}
            else:
                hh = {l: sum(boxes[i]["h"] for i in layers[l]) + gy * 0.6 * (len(layers[l]) - 1) for l in L}
                H0 = max(hh.values()) if hh else 200
                for li, l in enumerate(L):
                    y = o["margin"] + o["title_h"] + (H0 - hh[l]) / 2.0
                    for i in layers[l]:
                        boxes[i]["x"] = x + (colw[l] - boxes[i]["w"]) / 2.0
                        boxes[i]["y"] = y
                        y += boxes[i]["h"] + gy * 0.6
                    x += colw[l] + gx + (cgap(layers[l], layers[L[li + 1]]) if li + 1 < len(L) else 0)
                W, H = x - gx + o["margin"], H0 + 2 * o["margin"] + o["title_h"]
                gbox = {}
    # container groups (everything that is not a band/lane): bbox around members + padding, children first
    for g in sorted((g for g in groups if mode != "hierarchy"), key=lambda g: -len(_group_chain(g["id"], gmap))):
        if g.get("kind") in ("compartment", "band", "lane") and mode in ("bands", "lr") and g["id"] in gbox:
            continue
        mem = [i for i in ids if g["id"] in _group_chain(nmap[i].get("group"), gmap)]
        kids = [k["id"] for k in groups if k.get("parent") == g["id"] and k["id"] in gbox]
        xs0 = [boxes[i]["x"] for i in mem] + [gbox[k]["x"] for k in kids]
        if not xs0:
            continue
        ys0 = [boxes[i]["y"] for i in mem] + [gbox[k]["y"] for k in kids]
        xs1 = [boxes[i]["x"] + boxes[i]["w"] for i in mem] + [gbox[k]["x"] + gbox[k]["w"] for k in kids]
        ys1 = [boxes[i]["y"] + boxes[i]["h"] for i in mem] + [gbox[k]["y"] + gbox[k]["h"] for k in kids]
        p = o["group_pad"]
        lab = 24 if g.get("label") else 0
        gbox[g["id"]] = {"x": min(xs0) - p, "y": min(ys0) - p - lab, "w": max(xs1) - min(xs0) + 2 * p, "h": max(ys1) - min(ys0) + 2 * p + lab, "kind": g.get("kind"), "band": False}
    # shift everything so that nothing has a negative coordinate (container padding can poke out of the margin)
    ylim = o["margin"] * 0.4 + o["title_h"]
    minx = min([b["x"] for b in list(boxes.values()) + list(gbox.values())] + [o["margin"] * 0.4])
    miny = min([b["y"] for b in list(boxes.values()) + list(gbox.values())] + [ylim])
    if minx < o["margin"] * 0.4 or miny < ylim:
        dx, dy = o["margin"] * 0.5 - minx if minx < o["margin"] * 0.4 else 0, ylim + o["margin"] * 0.1 - miny if miny < ylim else 0
        for b in list(boxes.values()) + list(gbox.values()):
            b["x"] += dx
            b["y"] += dy
        W += dx
        H += dy
    W = max([W] + [b["x"] + b["w"] + o["margin"] * 0.5 for b in boxes.values()] + [b["x"] + b["w"] + o["margin"] * 0.4 for b in gbox.values()])
    H = max([H] + [b["y"] + b["h"] + o["margin"] * 0.5 for b in boxes.values()] + [b["y"] + b["h"] + o["margin"] * 0.4 for b in gbox.values()])
    mw = o.get("min_width", 0)
    if W < mw:  # a narrow cascade is centred on a canvas wide enough for the title and the legend
        dx = (mw - W) / 2.0
        for b in boxes.values():
            b["x"] += dx
        for g in gbox.values():
            if g.get("band"):
                g["w"] += mw - W
            else:
                g["x"] += dx
        W = mw
    headers = {}
    for gid, box in gbox.items():
        label = gmap[gid].get("label")
        if label:
            headers["group " + gid] = {"x": box["x"] + 8, "y": box["y"] + 3,
                                       "w": T.width(label, o["font"] - 1) + 6, "h": o["font"] + 3}
    routes = route_edges(edges, boxes, o, mode, back, headers, (W, H))
    # ---- checks
    keys = list(boxes)
    for a in range(len(keys)):
        for b in range(a + 1, len(keys)):
            A, B = boxes[keys[a]], boxes[keys[b]]
            if A["x"] < B["x"] + B["w"] and B["x"] < A["x"] + A["w"] and A["y"] < B["y"] + B["h"] and B["y"] < A["y"] + A["h"]:
                issues.append(("error", "NODE_OVERLAP", "nodes '%s' and '%s' overlap" % (keys[a], keys[b])))
    gids = [g for g in gbox if not gbox[g].get("band")]
    for a in range(len(gids)):
        for b in range(a + 1, len(gids)):
            A, B = gbox[gids[a]], gbox[gids[b]]
            pa, pb = gmap[gids[a]].get("parent"), gmap[gids[b]].get("parent")
            if pa == pb and A["x"] < B["x"] + B["w"] and B["x"] < A["x"] + A["w"] and A["y"] < B["y"] + B["h"] and B["y"] < A["y"] + A["h"]:
                issues.append(("warn", "GROUPS_OVERLAP", "groups '%s' and '%s' overlap: their members interleave in the layout" % (gids[a], gids[b])))
    for eid, r in routes.items():
        if r.get("through"):
            issues.append(("warn", "EDGE_THROUGH_NODE", "edge '%s' passes through node(s) %s" % (eid, ", ".join(r["through"]))))
    cross = count_crossings(routes)
    if cross:
        issues.append(("info", "EDGE_CROSSINGS", "%d edge crossing(s)" % cross))
    return {"nodes": boxes, "groups": gbox, "edges": routes, "canvas": (W, H), "issues": issues, "mode": mode, "layers": layer, "back_edges": sorted("%s->%s" % b for b in back), "crossings": cross}


# ------------------------------------------------------------------------------------------------ routing
def _seg_hits_box(p, q, b, pad=3):
    x0, y0, x1, y1 = b["x"] - pad, b["y"] - pad, b["x"] + b["w"] + pad, b["y"] + b["h"] + pad
    if x0 >= x1 or y0 >= y1 or p == q:
        return False
    start, end = 0., 1.
    for a, z, low, high in ((p[0], q[0], x0, x1), (p[1], q[1], y0, y1)):
        if a == z:
            if not low < a < high:
                return False
            continue
        enter, leave = sorted(((low-a)/(z-a), (high-a)/(z-a)))
        start, end = max(start, enter), min(end, leave)
        if start >= end:
            return False
    return True


def _anchor(b, side, k=0, n=1):
    f = (k + 1.0) / (n + 1.0)
    if b.get("diamond"):
        inset = abs(f - 0.5)
        if side in ("t", "b"):
            return b["x"] + b["w"] * f, b["y"] + b["h"] * (inset if side == "t" else 1 - inset)
        return b["x"] + b["w"] * (inset if side == "l" else 1 - inset), b["y"] + b["h"] * f
    if side == "b":
        return (b["x"] + b["w"] * f, b["y"] + b["h"])
    if side == "t":
        return (b["x"] + b["w"] * f, b["y"])
    if side == "r":
        return (b["x"] + b["w"], b["y"] + b["h"] * f)
    return (b["x"], b["y"] + b["h"] * f)


def shared_segment(start, end, first, last):
    """Find the positive-length common span of two centre lines."""
    length = math.dist(start, end)
    if length < 0.05:
        return None
    dx, dy = (end[0] - start[0]) / length, (end[1] - start[1]) / length
    other = [(x - start[0], y - start[1]) for x, y in (first, last)]
    if any(abs(x * dy - y * dx) > 0.02 for x, y in other):
        return None
    lo, hi = sorted(x * dx + y * dy for x, y in other)
    lo, hi = max(0.0, lo), min(length, hi)
    if hi - lo <= 0.05:
        return None
    return tuple((round(start[0] + t * dx, 3), round(start[1] + t * dy, 3)) for t in (lo, hi))


def _detours(p, q, start_side, end_side, a, b, spacing):
    """Offer orthogonal routes with separate lanes and the original endpoints."""
    def stub(point, side):
        dx, dy = {"t": (0, -1), "b": (0, 1), "l": (-1, 0), "r": (1, 0)}[side]
        return point[0] + dx * spacing, point[1] + dy * spacing

    u, v = stub(p, start_side), stub(q, end_side)
    yield [p, u, (u[0], v[1]), v, q]
    yield [p, u, (v[0], u[1]), v, q]
    margin = spacing + 6
    for x in (min(a["x"], b["x"]) - margin, max(a["x"] + a["w"], b["x"] + b["w"]) + margin):
        yield [p, u, (x, u[1]), (x, v[1]), v, q]
    for y in (min(a["y"], b["y"]) - margin, max(a["y"] + a["h"], b["y"] + b["h"]) + margin):
        yield [p, u, (u[0], y), (v[0], y), v, q]


def route_edges(edges, boxes, o, mode, back, headers=None, bounds=None):
    horizontal = mode == "lr"
    use = {}
    plan = []
    votes = {}
    def endpoint(edge, end):
        name = edge.get(end + "_port") if o.get("physical_ports") else None
        return (edge[end], "port", name) if name else (edge[end], end, edge["id"])
    for e in edges:
        a, b = boxes.get(e["from"]), boxes.get(e["to"])
        if not a or not b or e["from"] == e["to"]:
            continue
        ac, bc = (a["x"] + a["w"] / 2, a["y"] + a["h"] / 2), (b["x"] + b["w"] / 2, b["y"] + b["h"] / 2)
        dx, dy = bc[0] - ac[0], bc[1] - ac[1]
        if horizontal and abs(dx) >= abs(dy) * 0.6 or (not horizontal and abs(dx) > abs(dy) * 2.2):
            s1, s2 = ("r", "l") if dx >= 0 else ("l", "r")
        else:
            s1, s2 = ("b", "t") if dy >= 0 else ("t", "b")
        plan.append((e, s1, s2))
        for end, side in (("from", s1), ("to", s2)):
            counts = votes.setdefault(endpoint(e, end), {})
            counts[side] = counts.get(side, 0) + 1
    sides = {key: min(counts, key=lambda side: (-counts[side], side)) for key, counts in votes.items()}
    for key, side in sides.items():
        use.setdefault((key[0], side), []).append(key)
    for keys in use.values():
        if any(key[1] == "port" for key in keys):
            keys.sort()
    routes = {}
    stream_routes = []
    lanes = {"n": 0}
    lane_step = 48 if any(e.get("label") for e in edges) else 22
    for e, suggested_start, suggested_end in plan:
        a, b = boxes[e["from"]], boxes[e["to"]]
        start, end = endpoint(e, "from"), endpoint(e, "to")
        s1, s2 = sides[start], sides[end]
        k1, n1 = use[(e["from"], s1)].index(start), len(use[(e["from"], s1)])
        k2, n2 = use[(e["to"], s2)].index(end), len(use[(e["to"], s2)])
        p, q = _anchor(a, s1, k1, n1), _anchor(b, s2, k2, n2)
        is_stream = o.get("physical_ports") and e["type"] in ("material_flow", "signal_flow", "energy_flow")
        independent = []
        if is_stream:
            independent = [part for ports, segments in stream_routes if ports.isdisjoint((start, end))
                           for part in segments]
        obstacles = {nid: bb for nid, bb in boxes.items() if nid not in (e["from"], e["to"])}
        obstacles.update(headers or {})
        pts = [p, q]
        fixed_turn = (s1, s2) != (suggested_start, suggested_end)
        orth = e.get("route") == "orth" and abs(p[0] - q[0]) > 1 and abs(p[1] - q[1]) > 1
        if orth:
            if s1 in ("b", "t"):
                my = (p[1] + q[1]) / 2.0
                pts = [p, (p[0], my), (q[0], my), q]
            else:
                mx = (p[0] + q[0]) / 2.0
                pts = [p, (mx, p[1]), (mx, q[1]), q]
        segments = list(zip(pts, pts[1:]))
        through = [nid for nid, bb in obstacles.items() if any(_seg_hits_box(i, j, bb) for i, j in segments)]
        overlaps = any(shared_segment(i, j, aa, bb) for i, j in segments for aa, bb in independent)
        if through or fixed_turn or overlaps:
            if s1 in ("b", "t"):
                my = (p[1] + q[1]) / 2.0
                cand = [[p, (p[0], my), (q[0], my), q]]
                lane = 28 + lane_step * lanes["n"]
                for off in (lane, lane + 26):
                    py = p[1] + (14 if s1 == "b" else -14)
                    qy = q[1] + (-14 if s2 == "t" else 14)
                    for x in (max(a["x"] + a["w"], b["x"] + b["w"]) + off, min(a["x"], b["x"]) - off):
                        cand.append([p, (p[0], py), (x, py), (x, qy), (q[0], qy), q])
            else:
                mx = (p[0] + q[0]) / 2.0
                cand = [[p, (mx, p[1]), (mx, q[1]), q]]
                for off in (30, 60):
                    px = p[0] + (14 if s1 == "r" else -14)
                    qx = q[0] + (-14 if s2 == "l" else 14)
                    for y in (min(a["y"], b["y"]) - off, max(a["y"] + a["h"], b["y"] + b["h"]) + off):
                        cand.append([p, (px, p[1]), (px, y), (qx, y), (qx, q[1]), q])
            if fixed_turn:
                cand = list(_detours(p, q, s1, s2, a, b, 14))
            if overlaps and not through and not fixed_turn:
                cand.insert(0, pts)

            def score_candidate(c):
                c = [pt for i, pt in enumerate(c) if i == 0 or pt != c[i-1]]
                segments = list(zip(c, c[1:]))
                hit = [nid for nid, bb in obstacles.items() if any(_seg_hits_box(i, j, bb) for i, j in segments)]
                outside = bounds and any(x < 2 or x > bounds[0]-2 or y < 2 or y > bounds[1]-2 for x, y in c)
                crosses = sum(_intersect(i, j, aa, bb) for r in routes.values() for aa, bb in zip(r["pts"], r["pts"][1:]) for i, j in segments)
                clipped = [key for key, box in ((e["from"],a), (e["to"],b)) if not box.get("diamond")
                           and any(_seg_hits_box(i,j,box,pad=-.01) for i,j in segments)]
                shared = [span for i, j in segments for aa, bb in independent
                          if (span := shared_segment(i, j, aa, bb))]
                score = (bool(outside), len(clipped)+len(hit), sum(math.dist(*s) for s in shared),
                         crosses, sum(math.dist(i, j) for i, j in segments))
                return score, c, hit + clipped

            best = min(map(score_candidate, cand), key=lambda candidate: candidate[0])
            if best[0][2]:
                # Keep the normal port stubs when their best route already clears independent streams.
                detours = (c for spacing in (20, 26, 32) for c in _detours(p, q, s1, s2, a, b, spacing))
                alternative = min(map(score_candidate, detours), key=lambda candidate: candidate[0])
                best = min(best, alternative, key=lambda candidate: candidate[0])
            _, pts, through = best
            if len(pts) > 4:
                lanes["n"] += 1
        if is_stream:
            stream_routes.append(({start, end}, list(zip(pts, pts[1:]))))
        mid = pts[len(pts) // 2] if len(pts) % 2 == 0 else pts[len(pts) // 2]
        if len(pts) == 2:
            mid = ((pts[0][0] + pts[1][0]) / 2.0, (pts[0][1] + pts[1][1]) / 2.0)
        elif len(pts) == 4:
            mid = ((pts[1][0] + pts[2][0]) / 2.0, (pts[1][1] + pts[2][1]) / 2.0)
        mid_dir = "h"
        if len(pts) > 2:
            segs = [(abs(pts[k][0] - pts[k + 1][0]) + abs(pts[k][1] - pts[k + 1][1]), k) for k in range(len(pts) - 1)]
            _, k = max(segs)
            mid = ((pts[k][0] + pts[k + 1][0]) / 2.0, (pts[k][1] + pts[k + 1][1]) / 2.0)
            mid_dir = "v" if abs(pts[k][0] - pts[k + 1][0]) < 2 else "h"
        else:
            mid_dir = "v" if abs(pts[0][0] - pts[1][0]) < 3 else "h"
        routes[e["id"]] = {"pts": pts, "mid": mid, "mid_dir": mid_dir, "sides": (s1, s2), "through": through, "back": (e["from"], e["to"]) in back}
    return routes


def _intersect(a, b, c, d):
    """Count crossings in both segment interiors. Shared ports and overlaps are audited separately."""
    def orientation(p, q, r):
        return (q[0] - p[0]) * (r[1] - p[1]) - (q[1] - p[1]) * (r[0] - p[0])

    def opposite(first, second):
        return (first < -1e-8 and second > 1e-8) or (second < -1e-8 and first > 1e-8)

    return opposite(orientation(a, b, c), orientation(a, b, d)) and opposite(orientation(c, d, a), orientation(c, d, b))


def count_crossings(routes):
    segs = []
    for eid, r in routes.items():
        for i in range(len(r["pts"]) - 1):
            segs.append((eid, r["pts"][i], r["pts"][i + 1]))
    n = 0
    for i in range(len(segs)):
        for j in range(i + 1, len(segs)):
            if segs[i][0] != segs[j][0] and _intersect(segs[i][1], segs[i][2], segs[j][1], segs[j][2]):
                n += 1
    return n
