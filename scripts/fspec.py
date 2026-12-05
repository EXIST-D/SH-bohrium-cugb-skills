"""fspec - the figure spec: block parser, merge, and verification against the sources.

Blocks (text on stdin):  === figure | group <id> | node <id> | edge <id> | legend | chart <id> | panel <id> | drop <id> | edit <id>
Every node / edge / group should carry `source: @anchor [@anchor...] [|| "verbatim quote"]` - the text it was drawn from.
verify_spec() checks that: node labels occur in their cited text, edge endpoints occur together, the stated relation type matches the verb of that sentence and its direction,
numbers and units are the source's, quotes are verbatim, ids and groups exist; plus checks that belong to the kind of figure (pathway: compartments, naming, upstream-downstream;
apparatus / route: step numbering, flow connectivity; schematic: containment).  Nothing here calls a model.
"""
from __future__ import annotations

import os
import re
import sys
import unicodedata

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import fk_text as T  # noqa: E402
import domain_evidence as domain  # noqa: E402
import fsrc  # noqa: E402
import nlib  # noqa: E402

BLOCK = re.compile(r"^===\s*(figure|graph|group|node|edge|legend|chart|panel|drop|edit|encode)\b\s*([\w\-.:]*)\s*$", re.I)
NODE_KINDS = ("gene", "protein", "complex", "molecule", "process", "step", "decision", "device", "material", "input", "output", "cell", "organelle", "result", "text")
EDGE_TYPES = ("activates", "inhibits", "binds", "interacts", "phosphorylates", "transports", "translocates", "produces", "flows", "precedes", "feedback", "part_of", "association", "unknown_influence", *domain.MEDIA)
GROUP_KINDS = ("compartment", "band", "lane", "container", "stage", "panel")
GREEK = {"α": "alpha", "β": "beta", "γ": "gamma", "δ": "delta", "ε": "epsilon", "ζ": "zeta", "η": "eta", "θ": "theta", "κ": "kappa", "λ": "lambda", "μ": "mu", "π": "pi", "σ": "sigma", "τ": "tau", "φ": "phi", "χ": "chi", "ψ": "psi", "ω": "omega"}
LOC_CUES = {"extracellular": r"extracellular|ligand|secreted|outside the cell|serum", "membrane": r"membrane|receptor|transmembrane|plasma membrane", "cytoplasm": r"cytoplasm\w*|cytosol\w*",
            "nucleus": r"nucle\w+|promoter|transcription factor|chromatin|DNA", "mitochondria": r"mitochond\w*", "er": r"endoplasmic|\bER\b", "golgi": r"golgi"}


def fold(s):
    s = unicodedata.normalize("NFKC", str(s or "")).lower()
    for k, v in GREEK.items():
        s = s.replace(k, v)
    return s


def squash(s):
    return re.sub(r"[\W_]+", "", fold(s))


def term_regex(term):
    t = fold(T.plain(term)).strip()
    parts = [re.escape(p) for p in re.split(r"[\W_]+", t) if p]
    return re.compile(r"(?<![a-z0-9])" + r"[\W_]*".join(parts) + r"(?![a-z0-9])") if parts else None


def _all(text, term):
    rx = term_regex(term)
    return [m.start() for m in rx.finditer(fold(text))] if rx else []


def find_term(text, term):
    rx = term_regex(term)
    m = rx.search(fold(text)) if rx else None
    return m.start() if m else -1


# ------------------------------------------------------------------------------------------------ parsing
def parse_blocks(text):
    blocks, cur, last = [], None, None
    for raw in text.splitlines():
        line = raw.rstrip()
        m = BLOCK.match(line)
        if m:
            if cur:
                blocks.append(cur)
            cur = {"kind": m.group(1).lower(), "id": m.group(2) or None, "fields": [], "bullets": []}
            last = None
            continue
        if re.match(r"^===\s*$", line):
            if cur:
                blocks.append(cur)
            cur, last = None, None
            continue
        if cur is None or not line.strip():
            continue
        if cur["kind"] == "graph":  # one statement per line (see graph_items)
            cur.setdefault("lines", []).append(re.sub(r"^\s*[-•]\s+", "", line).strip())
            continue
        if re.match(r"^\s*[-•]\s+\S", line):
            cur["bullets"].append(re.sub(r"^\s*[-•]\s+", "", line))
            last = "bullet"
            continue
        k = re.match(r"^([A-Za-z_]+)\s*:\s*(.*)$", line)
        if k and not raw[:1] in (" ", "\t"):
            cur["fields"].append((k.group(1).lower(), k.group(2)))
            last = k.group(1).lower()
        elif raw[:1] in (" ", "\t") and cur["fields"] and last not in (None, "bullet"):
            kk, vv = cur["fields"][-1]
            cur["fields"][-1] = (kk, vv + " " + line.strip())
        elif k:
            cur["fields"].append((k.group(1).lower(), k.group(2)))
            last = k.group(1).lower()
    if cur:
        blocks.append(cur)
    return blocks


ANCH = re.compile(r"@((?:E\d{3,}(?:\.\d+(?:-\d+)?)?)|(?:fig:S?\d+[A-Za-z]?)|(?:tab:[A-Za-z]?\d+|tab:tbl\d+)|(?:p:\d+)|(?:sec:[\w.\-]+)|(?:eq:\d+)|(?:D:[\w.\-]+(?:#(?:r\d+)?(?:c[^\s@,;]+)?)?))")


def split_source(v):
    quote = None
    body = v
    if "||" in v:
        body, q = v.split("||", 1)
        m = re.search(r"[\"“”']\s*(.+?)\s*[\"“”']\s*$", q.strip())
        quote = (m.group(1) if m else q.strip()).strip("\"“”")
    return ANCH.findall(body), quote


def _f(b):
    d = {}
    for k, v in b["fields"]:
        d[k] = (d[k] + " " + v) if k in d and k in ("label", "title") else v
    return d


def block_to_item(b):
    f = _f(b)
    kind = b["kind"]
    anchors, quote = split_source(f.get("source", f.get("evidence", "")))
    if kind == "node":
        return {"id": b["id"], "label": f.get("label", b["id"]), "kind": (f.get("kind") or "process").lower(), "group": f.get("group") or None, "alias": [x.strip() for x in re.split(r"[;,，；]", f.get("alias", "")) if x.strip()],
                "membership_source": f.get("membership_source"),
                "value": f.get("value"), "badge": f.get("badge"), "generic": f.get("generic", "").lower() in ("yes", "true", "1"), "italic": (f.get("italic", "").lower() in ("yes", "true")) if f.get("italic") else None,
                "fill": f.get("fill"), "stroke": f.get("stroke"), "anchors": anchors, "quote": quote, "order": f.get("order"), "text_color": f.get("text_color"), "species": f.get("species"), "ack": f.get("ack"), "reason": f.get("reason")}
    if kind == "edge":
        return {"id": b["id"], "from": f.get("from"), "to": f.get("to"), "type": (f.get("type") or "activates").lower(), "label": f.get("label", ""), "anchors": anchors, "quote": quote,
                "from_port": f.get("from_port"), "to_port": f.get("to_port"), "condition": f.get("condition"),
                "dashed": f.get("confidence", "").lower() in ("indirect", "inferred", "weak") or f.get("dashed", "").lower() in ("yes", "true"), "confidence": f.get("confidence"), "route": f.get("route"), "color": f.get("color"), "ack": f.get("ack"), "reason": f.get("reason")}
    if kind == "group":
        o = f.get("order")
        return {"id": b["id"], "label": f.get("label", b["id"]), "kind": (f.get("kind") or "container").lower(), "parent": f.get("parent") or None, "order": float(o) if o and re.fullmatch(r"-?\d+(\.\d+)?", o) else None,
                "membership_source": f.get("membership_source"),
                "anchors": anchors, "quote": quote, "fill": f.get("fill"), "place": f.get("place"), "ack": f.get("ack"), "reason": f.get("reason")}
    return f


def merge(spec, blocks):
    """apply parsed blocks to the spec dict; returns list of messages"""
    msgs = []
    for b in blocks:
        k = b["kind"]
        if k == "figure":
            f = _f(b)
            for key, v in f.items():
                if key in ("font", "dpi", "max_node_w", "min_font_pt") and re.fullmatch(r"\d+(\.\d+)?", v.strip()):
                    v = float(v) if "." in v else int(v)
                if key == "size":
                    m = re.match(r"(\d+)\s*[x×]\s*(\d+)", v)
                    spec["figure"]["size"] = [int(m.group(1)), int(m.group(2))] if m else None
                    continue
                if key == "width_mm":
                    v = float(v)
                if key == "numbered_steps":
                    v = v.lower() in ("yes", "true", "1")
                spec["figure"][key] = v
            msgs.append("figure: " + ", ".join(sorted(f)))
        elif k in ("node", "edge", "group"):
            item = block_to_item(b)
            lst = spec[k + "s"]
            ids = [x["id"] for x in lst]
            if item["id"] in ids:
                lst[ids.index(item["id"])] = item
                msgs.append("%s %s replaced" % (k, item["id"]))
            else:
                lst.append(item)
                msgs.append("%s %s added" % (k, item["id"]))
        elif k == "legend":
            f = _f(b)
            spec["legend"] = {"show": f.get("show", "yes").lower() not in ("no", "false", "0"), "extra": []}
            for raw in b["bullets"]:
                parts = [p.strip() for p in raw.split("|")]
                spec["legend"]["extra"].append({"label": parts[0], "fill": parts[1] if len(parts) > 1 else "#dddddd", "stroke": parts[2] if len(parts) > 2 else "#666666"})
            msgs.append("legend: show=%s, %d extra item(s)" % (spec["legend"]["show"], len(spec["legend"]["extra"])))
        elif k in ("chart", "panel"):
            f = _f(b)
            anchors, quote = split_source(f.get("source", ""))
            item = dict(f, id=b["id"], anchors=anchors, quote=quote, bullets=list(b["bullets"]))
            lst = spec[k + "s"]
            ids = [x["id"] for x in lst]
            if b["id"] in ids:
                lst[ids.index(b["id"])] = item
            else:
                lst.append(item)
            msgs.append("%s %s saved" % (k, b["id"]))
        elif k == "graph":
            gs, ns, es, m2 = graph_items(b.get("lines", []), spec)
            for g in gs:
                ids = [x["id"] for x in spec["groups"]]
                if g["id"] in ids:
                    spec["groups"][ids.index(g["id"])] = g
                else:
                    spec["groups"].append(g)
            spec["nodes"] = ns
            for e in es:
                ids = [x["id"] for x in spec["edges"]]
                if e["id"] in ids:
                    spec["edges"][ids.index(e["id"])] = e
                else:
                    spec["edges"].append(e)
            msgs += m2
        elif k == "drop":
            target = b["id"]
            n = 0
            for key in ("nodes", "edges", "groups", "charts", "panels"):
                before = len(spec[key])
                spec[key] = [x for x in spec[key] if x["id"] != target]
                n += before - len(spec[key])
            if target:
                spec["edges"] = [e for e in spec["edges"] if e.get("from") != target and e.get("to") != target]
            msgs.append("dropped %s (%d object(s)) and the edges that touched it" % (target, n))
    return msgs


# ------------------------------------------------------------------------------------------------ compact graph block
ARROWS = [("-P->", "phosphorylates"), ("-p->", "phosphorylates"), ("..>", "indirect"), ("~>", "transports"), ("=>", "flows"), ("-|", "inhibits"), ("--|", "inhibits"), ("<->", "binds"), ("--", "binds"), ("->", "activates")]
DEFAULT_KIND = {"pathway": "protein", "apparatus": "device", "route": "step", "flow": "step", "schematic": "process", "abstract": "process"}


def _slug(s):
    t = re.sub(r"[^A-Za-z0-9]+", "_", T.plain(s)).strip("_").lower()
    return (t or "n")[:28]


def graph_items(lines, spec):
    """compact statements -> (groups, nodes, edges, messages).
    group <id> | <label> | <kind> [| <order>] [| <parent>]
    node <id> | <label> | <kind> [| <group>] [| @anchors] [| alias: a; b]
    in <group>: A, B, C                                   (put nodes into a group)
    A -> B [: label] @E012.3 [|| "quote"] [!indirect] [!feedback] [!ack why]
    arrows: -> activates   -| inhibits   -- binds   -P-> phosphorylates   ~> transports   => flows/produces   ..> indirect (dashed)   -[type]-> any type"""
    kind_fig = (spec["figure"].get("kind") or "schematic").lower()
    dkind = DEFAULT_KIND.get(kind_fig, "process")
    nodes = {n["id"]: dict(n) for n in spec["nodes"]}
    groups, edges, msgs = [], [], []
    new_nodes = []
    by_label = {squash(n["label"]): n["id"] for n in spec["nodes"]}
    id_alias = {}
    for n in spec["nodes"]:
        for a in n.get("alias") or []:
            by_label.setdefault(squash(a), n["id"])

    def node_ref(txt, anchors):
        t = txt.strip()
        m = re.match(r"^(.*?)\{(\w+)\}$", t)
        kind = None
        if m:
            t, kind = m.group(1).strip(), m.group(2).lower()
        if kind_fig == "pathway" and t not in nodes and t not in id_alias:
            matches = [nid for nid, node in nodes.items() if any(squash(t) == squash(label) for label in terms_of(node))]
            if len(matches) > 1:
                raise ValueError("Ambiguous compartment label '%s'. Use an explicit node ID: %s" % (t, ", ".join(matches)))
        nid = id_alias.get(t) or (t if t in nodes else by_label.get(squash(t)))
        if nid is None:
            nid = _slug(t)
            base, k = nid, 2
            while nid in nodes:
                nid = "%s_%d" % (base, k)
                k += 1
            nodes[nid] = {"id": nid, "label": t, "kind": kind or dkind, "group": None, "alias": [], "value": None, "badge": None, "generic": False, "italic": None, "fill": None, "stroke": None,
                          "anchors": list(anchors), "quote": None, "order": None, "text_color": None, "species": None, "ack": None, "reason": None}
            by_label[squash(t)] = nid
            new_nodes.append(nid)
        else:
            if kind:
                nodes[nid]["kind"] = kind
            for a in anchors:
                if a not in nodes[nid]["anchors"]:
                    nodes[nid]["anchors"].append(a)
        return nid
    for ln in lines:
        m = re.match(r"^group\s*:?\s*([\w\-.]+)\s*\|(.*)$", ln, re.I)
        if m:
            parts = [p.strip() for p in ANCH.sub("", m.group(2)).replace("@", "").split("|")]
            o = parts[2] if len(parts) > 2 else ""
            groups.append({"id": m.group(1), "label": parts[0] or m.group(1), "kind": (parts[1] if len(parts) > 1 and parts[1] else "container").lower(), "parent": parts[3] if len(parts) > 3 and parts[3] else None,
                           "order": float(o) if re.fullmatch(r"-?\d+(\.\d+)?", o) else None, "anchors": ANCH.findall(ln), "quote": None, "fill": None, "place": None, "ack": None, "reason": None})
            continue
        m = re.match(r"^node\s*:?\s*([\w\-.]+)\s*\|(.*)$", ln, re.I)
        if m:
            parts = [p.strip() for p in ANCH.sub("", m.group(2)).replace("@", "").split("|")]
            anchors = ANCH.findall(ln)
            alias = next((re.split(r"[;,，；]", p.split(":", 1)[1]) for p in parts if p.lower().startswith("alias")), [])
            nid = m.group(1)
            lab0 = parts[0] if parts and parts[0] else nid
            previous = nodes.get(by_label.get(squash(lab0)), {})
            separate_location = (kind_fig == "pathway" and len(parts) > 2 and previous.get("group")
                                 and parts[2] and parts[2] != previous["group"])
            if nid not in nodes and squash(lab0) in by_label and not separate_location:
                real = by_label[squash(lab0)]
                id_alias[nid] = real
                nid = real
            old = nodes.get(nid, {})
            nodes[nid] = dict(old, **{"id": nid, "label": parts[0] if parts and parts[0] else nid, "kind": (parts[1] if len(parts) > 1 and parts[1] and not parts[1].startswith("@") else old.get("kind", dkind)).lower(),
                                     "group": (parts[2] if len(parts) > 2 and parts[2] and not parts[2].startswith("@") and ":" not in parts[2] else old.get("group")), "anchors": anchors or old.get("anchors", []),
                                     "alias": [x.strip() for x in alias if x.strip()] or old.get("alias", [])})
            for p_ in parts:
                kv = re.match(r"^(badge|value|generic|italic|fill|stroke)\s*:\s*(.+)$", p_, re.I)
                if kv:
                    key_, val_ = kv.group(1).lower(), kv.group(2).strip()
                    nodes[nid][key_] = (val_.lower() in ("yes", "true", "1")) if key_ in ("generic", "italic") else val_
            for k_, v_ in (("value", None), ("badge", None), ("generic", False), ("italic", None), ("fill", None), ("stroke", None), ("quote", None), ("order", None), ("text_color", None), ("species", None), ("ack", None), ("reason", None)):
                nodes[nid].setdefault(k_, v_)
            by_label[squash(nodes[nid]["label"])] = nid
            for a in nodes[nid]["alias"]:
                by_label[squash(a)] = nid
            continue
        m = re.match(r"^in\s+([\w\-.]+)\s*:\s*(.+)$", ln, re.I)
        if m:
            for name in [x.strip() for x in m.group(2).split(",") if x.strip()]:
                nid = node_ref(name, [])
                nodes[nid]["group"] = m.group(1)
            continue
        # relation
        flags = re.findall(r"!(\w+)(?:\s+([^!@|]+))?", ln)
        body = re.sub(r"\s!\w+(?:\s+[^!@|]+)?", " ", ln)
        quote = None
        if "||" in body:
            body, q = body.split("||", 1)
            mq = re.search(r"[\"“”']\s*(.+?)\s*[\"“”']", q)
            quote = mq.group(1) if mq else q.strip()
        anchors = ANCH.findall(body)
        body = ANCH.sub("", body).replace("@", " ").strip()
        mt = re.match(r"^(.+?)\s*-\[\s*([a-z_]+)\s*\]->\s*(.+)$", body, re.I)
        typ = None
        if mt:
            a_txt, typ, rest = mt.group(1), mt.group(2).lower(), mt.group(3)
        else:
            a_txt = rest = None
            for arrow, t in ARROWS:
                ma = re.search(r"\s%s\s" % re.escape(arrow), body) or re.search(re.escape(arrow), body)
                if ma and ma.start() > 0:
                    a_txt, typ, rest = body[:ma.start()], t, body[ma.end():]
                    break
        if not a_txt:
            msgs.append("graph: line not understood (no arrow): %s" % ln[:80])
            continue
        label = ""
        if ":" in rest:
            rest, label = rest.split(":", 1)
        a_id, b_id = node_ref(a_txt, anchors), node_ref(rest, anchors)
        dashed = False
        if typ == "indirect":
            typ, dashed = "activates", True
        if typ == "flows" and kind_fig == "pathway":
            typ = "produces"
        eid = "e_%s_%s" % (a_id, b_id)
        k = 2
        while any(e["id"] == eid for e in edges):
            eid = "e_%s_%s_%d" % (a_id, b_id, k)
            k += 1
        fl = {f.lower(): (v or "").strip() for f, v in flags}
        confidence = next((flag for flag in ("weak", "inferred", "indirect") if flag in fl), "indirect" if dashed else None)
        edges.append({"id": eid, "from": a_id, "to": b_id, "type": typ, "label": label.strip(), "anchors": anchors, "quote": quote, "dashed": bool(confidence), "confidence": confidence,
                      "route": "feedback" if "feedback" in fl else None, "color": None, "ack": fl.get("ack") or None, "reason": fl.get("reason") or None})
    msgs.append("graph: %d edge(s), %d new node(s)%s, %d group(s)" % (len(edges), len(new_nodes), (" (" + ", ".join(nodes[n]["label"] for n in new_nodes[:12]) + ")") if new_nodes else "", len(groups)))
    return groups, list(nodes.values()), edges, msgs


def new_spec():
    return {"figure": {"kind": "schematic", "lang": "en"}, "groups": [], "nodes": [], "edges": [], "legend": {"show": True, "extra": []}, "charts": [], "panels": []}


# ------------------------------------------------------------------------------------------------ verification
def issue(level, code, where, msg):
    return {"level": level, "code": code, "where": where, "msg": msg}


def anchor_text(index, anchors):
    texts, bad = [], []
    for a in anchors:
        r = index.resolve(a)
        if r:
            texts.append(r["text"])
        else:
            bad.append(a)
    return "\n".join(texts), bad


def terms_of(n):
    return [T.plain(n["label"])] + list(n.get("alias") or [])


def numbers_in_label(label):
    """standalone numbers only: the 2 in 'K2' or 'TP53' belongs to the name"""
    t = T.plain(label)
    return [nlib.norm_num(m.group(0)) for m in re.finditer(r"(?<![A-Za-z0-9_.\-])\d+(?:[.,]\d+)?(?![A-Za-z0-9_\-])", t)]


def verify_spec(spec, index):
    out = []
    nodes = {n["id"]: n for n in spec["nodes"]}
    groups = {g["id"]: g for g in spec["groups"]}
    kind = spec["figure"].get("kind", "schematic")
    if not spec["nodes"]:
        out.append(issue("error", "NO_NODES", "figure", "the figure has no nodes"))
    seen_labels = {}
    for n in spec["nodes"]:
        w = "node %s" % n["id"]
        if n["kind"] not in NODE_KINDS:
            out.append(issue("warn", "NODE_KIND", w, "kind '%s' is not one of %s: drawn with the default style" % (n["kind"], ", ".join(NODE_KINDS))))
        if n.get("group") and n["group"] not in groups and n["group"] not in {p["id"] for p in spec.get("panels", [])}:
            out.append(issue("error", "NODE_BAD_GROUP", w, "group '%s' does not exist" % n["group"]))
        key = (squash(n["label"]), n.get("group") if kind == "pathway" else None)
        if key in seen_labels:
            out.append(issue("warn", "DUPLICATE_NODE", w, "same label as node %s" % seen_labels[key]))
        seen_labels[key] = n["id"]
        txt, bad = anchor_text(index, n["anchors"])
        for a in bad:
            out.append(issue("error", "BAD_ANCHOR", w, "anchor '%s' does not exist in the sources" % a))
        if not n["anchors"]:
            if not n["generic"] and n["kind"] != "text":
                out.append(issue("error", "NODE_NO_SOURCE", w, "no source: cite where '%s' comes from, or mark `generic: yes` for a label that is yours (it is then listed as an exception)" % T.plain(n["label"])))
            continue
        if not n["generic"] and txt:
            if not any(find_term(txt, t) >= 0 for t in terms_of(n)):
                out.append(issue("error", "NODE_NOT_IN_SOURCE", w, "'%s' (or its aliases) does not occur in the cited text: fix the label, the alias list or the anchor" % T.plain(n["label"])))
            nums = numbers_in_label(n["label"])
            ev_nums = set(nlib.numbers_ev(txt))
            miss = [x for x in nums if x not in ev_nums]
            if miss:
                out.append(issue("error", "NUMBER_NOT_IN_SOURCE", w, "number(s) %s in the label are not in the cited text" % ", ".join(miss)))
        if n.get("value") and txt:
            vn = [nlib.norm_num(x) for x in re.findall(r"[-+]?\d+(?:[.,]\d+)?", n["value"])]
            ev_nums = set(nlib.numbers_ev(txt))
            miss = [x for x in vn if x not in ev_nums]
            if miss:
                out.append(issue("error", "VALUE_NOT_IN_SOURCE", w, "value '%s' is not in the cited text (%s missing)" % (n["value"], ", ".join(miss))))
        if n.get("quote") and txt and nlib.squash(n["quote"]) not in nlib.squash(txt):
            out.append(issue("error", "QUOTE_NOT_VERBATIM", w, "the quote is not word-for-word in its anchors"))
    ends = set()
    seen_edges = set()
    for e in spec["edges"]:
        w = "edge %s" % e["id"]
        if e["type"] not in EDGE_TYPES:
            out.append(issue("warn", "EDGE_TYPE", w, "type '%s' is not one of %s" % (e["type"], ", ".join(EDGE_TYPES))))
        if e["from"] not in nodes or e["to"] not in nodes:
            out.append(issue("error", "EDGE_BAD_ENDPOINT", w, "from/to must be existing node ids (%s -> %s)" % (e["from"], e["to"])))
            continue
        if e["from"] == e["to"]:
            out.append(issue("warn", "SELF_LOOP", w, "an edge from a node to itself is not drawn"))
        k = (e["from"], e["to"], e["type"], e.get("condition"), e.get("from_port"), e.get("to_port"))
        if k in seen_edges:
            out.append(issue("warn", "DUPLICATE_EDGE", w, "same edge twice"))
        seen_edges.add(k)
        ends.update((e["from"], e["to"]))
        if not e["anchors"]:
            out.append(issue("error", "EDGE_NO_SOURCE", w, "no source: cite the sentence that states this relation"))
            continue
        txt, bad = anchor_text(index, e["anchors"])
        for a in bad:
            out.append(issue("error", "BAD_ANCHOR", w, "anchor '%s' does not exist in the sources" % a))
        if not txt:
            continue
        if e.get("quote") and nlib.squash(e["quote"]) not in nlib.squash(txt):
            out.append(issue("error", "QUOTE_NOT_VERBATIM", w, "the quote is not word-for-word in its anchors"))
        u, v = nodes[e["from"]], nodes[e["to"]]
        if kind == "schematic" and e["type"] in domain.VERBS and re.search(r"\b(?:and|but)\b", txt, re.I):
            endpoints = [[rx for term in terms_of(n) if (rx := term_regex(term))] for n in (u, v)]
            txt = "\n".join(domain.coordinated_assertions(fold(sent), endpoints)
                            for line in txt.splitlines() for sent in nlib.split_sentences(line))
        if e.get("condition"):
            clauses = [clause for line in txt.splitlines() for sent in nlib.split_sentences(line) for clause in domain.separate_assertions(sent)]
            qualified = [c for c in clauses if condition_matches(c, e["condition"]) and
                         all(any(find_term(c, term) >= 0 for term in terms_of(node)) for node in (u, v))]
            if not qualified:
                out.append(issue("error", "CONDITION_NOT_LINKED", w, "The stated condition and both endpoints must occur in the same source assertion."))
                continue
            txt = "\n".join(qualified)
        if kind in ("apparatus", "flow", "route") and (e.get("from_port") or e.get("to_port")):
            ports = [(terms_of(nodes[e[end]]), e[end + "_port"]) for end in ("from", "to") if e.get(end + "_port")]
            clauses = [part for line in txt.splitlines() for sent in nlib.split_sentences(line)
                       for part in domain.CLAUSES.split(sent)]
            matches = [part for part in clauses if all(any(port_of(part, name, port) for name in names)
                                                       for names, port in ports)]
            if not matches:
                out.append(issue("error", "PORT_NOT_IN_SOURCE", w, "Cite one transfer naming the selected interfaces for this operating condition."))
                continue
            txt = "\n".join(matches)
        if (kind == "pathway" and e["type"] in ("transports", "translocates") and squash(u["label"]) == squash(v["label"])
                and u.get("group") in groups and v.get("group") in groups and u["group"] != v["group"]):
            origin, dest = (groups[node["group"]]["label"] for node in (u, v))
            if not any(location_transfer(s, origin, dest) and any(find_term(s, t) >= 0 for t in terms_of(u))
                       for line in txt.splitlines() for s in nlib.split_sentences(line)):
                out.append(issue("error", "TRANSFER_LOCATIONS", w, "cite the entity moving from %s to %s in one sentence" % (origin, dest)))
            continue
        out += check_relation(e, u, v, txt, kind)
    for n in spec["nodes"]:
        if n["id"] not in ends and n["kind"] not in ("text",) and spec["edges"]:
            out.append(issue("warn", "ORPHAN_NODE", "node %s" % n["id"], "no edge touches this node"))
    for g in spec["groups"]:
        lineage = []
        cursor = g["id"]
        while cursor in groups:
            if cursor in lineage:
                out.append(issue("error", "GROUP_CYCLE", "group " + g["id"], "containment loops: " + " -> ".join(lineage + [cursor])))
                break
            lineage.append(cursor)
            cursor = groups[cursor].get("parent")
        if g.get("parent") and g["parent"] not in groups:
            out.append(issue("error", "GROUP_BAD_PARENT", "group %s" % g["id"], "parent '%s' does not exist" % g["parent"]))
        if g["kind"] not in GROUP_KINDS:
            out.append(issue("warn", "GROUP_KIND", "group %s" % g["id"], "kind '%s' is not one of %s" % (g["kind"], ", ".join(GROUP_KINDS))))
        if g["anchors"]:
            txt, bad = anchor_text(index, g["anchors"])
            for a in bad:
                out.append(issue("error", "BAD_ANCHOR", "group %s" % g["id"], "anchor '%s' does not exist" % a))
    out += domain_checks(spec, kind, nodes, groups, index)
    if kind == "schematic":
        for category, items, field in (("node", nodes, "group"), ("group", groups, "parent")):
            for child in items.values():
                citation = child.get("membership_source")
                parent = groups.get(child.get(field))
                if not parent:
                    continue
                # A container asserts physical membership. Lanes, stages and
                # other visual groupings can still organise content on the page.
                needs_proof = citation or (parent["kind"] == "container" and child["kind"] != "text")
                support, bad, conflict = membership_evidence(index, parent, child)
                if conflict or (needs_proof and (bad or not support)):
                    out.append(issue("error", "MEMBERSHIP_UNVERIFIED", "membership %s %s" % (category, child["id"]),
                                     "Cite an assertion placing this member in its immediate parent. Shown independently until verified."))
    return out


def membership_evidence(index, parent, child):
    """Resolve immediate placement and keep only anchors giving direct support."""
    citation = child.get("membership_source")
    anchors, quote = split_source(citation) if citation else (child.get("anchors", []) + parent.get("anchors", []), None)
    supporting = []
    bad = False
    conflict = False
    for anchor in dict.fromkeys(anchors):
        result = index.resolve(anchor)
        if not result:
            bad = True
            continue
        candidates = nlib.split_sentences(result["text"])
        # A conflicting clause in the cited passage cannot be erased by quoting only its affirmative part.
        conflict = conflict or any(membership_denied(line, parent, child) for line in candidates)
        if any((not quote or squash(quote) in squash(line)) and membership_stated(line, parent, child)
               for line in candidates):
            supporting.append(anchor)
    return supporting, bad, conflict


def membership_denied(sentence, parent, child):
    for clause in domain.separate_assertions(fold(sentence)):
        for outer in terms_of(parent):
            for inner in terms_of(child):
                p, c = term_regex(outer), term_regex(inner)
                if not p or not c:
                    continue
                denied = r"\s*(?:(?:does|did)\s+not\s+(?:contain|include|house)|excludes?|不包含|不包括|不含)\s*(?:the\s+)?"
                outside = r"\s*(?:(?:is|lies|remains)\s+outside|is\s+not\s+(?:inside|part\s+of)|不属于|不在)\s*(?:the\s+)?"
                if re.search(p.pattern+denied+c.pattern,clause) or re.search(c.pattern+outside+p.pattern,clause):
                    return True
    return False


def membership_stated(sentence, parent, child):
    for clause in domain.separate_assertions(fold(sentence)):
        if re.search(r"\b(?:not|never|without|may|might|could)\b|不含|不在|不属于|没有|可能|不包括|未包含", clause, re.I):
            continue
        for outer in terms_of(parent):
            for inner in terms_of(child):
                p, c = term_regex(outer), term_regex(inner)
                if not p or not c:
                    continue
                for container in p.finditer(clause):
                    for member in c.finditer(clause):
                        if container.end() <= member.start():
                            link = clause[container.end():member.start()]
                            verb = re.match(r"\s*(?:contains?\b|includes?\b|comprises?\b|consists?\s+of\b|houses?\b|(?:is|are)\s+(?:composed|made\s+up)\s+of\b|包含|包括|内含|内有)", link)
                            if not verb and re.search(r"组成|构成", clause[member.end():]):
                                verb = re.match(r"\s*(?:是)?由", link)
                            if not verb:
                                continue
                            # In a list the cited member must be an object of
                            # the containment verb, not an object of "next to".
                            prefix = link[verb.end():].strip()
                            if prefix and not re.search(r"(?:^|\band\b|[,、和与及])\s*(?:(?:a|an|the|one|two|spare|optical|electrical|main|primary|secondary|auxiliary)\b\s*)*$",prefix):
                                continue
                            if not re.search(r"\b(?:which|that|who|whose|contains?|includes?|houses?|feeds?|sends?|activates?|inhibits?|powers?|drives?|is|are|has|have|near|next\s+to|beside|outside|behind|without|to|in|by|from)\b|属于|包含|包括|内含|连接|邻近|旁边", prefix):
                                return True
                        elif member.end() <= container.start():
                            link = clause[member.end():container.start()]
                            if re.fullmatch(r"\s*(?:(?:is |are )?(?:(?:a |an )?(?:part|component|member) of|inside|within|contained in|housed in|located inside)|belongs? to|属于|位于)(?:\s+the)?\s*", link):
                                return True
    return False


def condition_matches(clause, condition):
    pattern = term_regex(condition)
    text = fold(clause)
    if not pattern:
        return False
    # "if not approved" may support the complete negative condition only.
    return any(not re.search(r"(?:\b(?:not|never|without|unless)\s+|未经|未被|未|没有|并非)$", text[:m.start()])
               for m in pattern.finditer(text))


def port_of(part, device, port):
    d, p = term_regex(device), term_regex(port)
    if not d or not p:
        return False
    # Match explicit ownership ("Tank outlet A1", "A1 on the Tank", "泵站的出口 A1").
    join = r"(?:\s|['’]s|的|[:：./-]|(?:inlet|outlet|input|output|port|interface)\b|入口|出口|接口)*"
    return bool(re.search(d.pattern + join + p.pattern, fold(part)) or
                re.search(p.pattern + r"\s+(?:on|of|at)\s+(?:the\s+)?" + d.pattern, fold(part)))


def location_transfer(sentence, origin, destination):
    text = fold(sentence)
    a, b = term_regex(origin), term_regex(destination)
    if not a or not b or re.search(r"\b(?:not|never)\b|并未|没有|未从", text):
        return False
    if not re.search(r"\b(?:mov(?:e[sd]?|ing)|translocat\w*|transport\w*|transfer\w*|diffus\w*|migrat\w*)\b|移动|转运|转移|迁移|扩散", text):
        return False
    return bool(re.search(r"(?:\bfrom\s+(?:the\s+)?|[从由]\s*)" + a.pattern +
                          r"[^.;。；]{0,80}?(?:\b(?:to|into)\s+(?:the\s+)?|[至到向]\s*)" + b.pattern, text))


def local_window(sent, pos, n):
    """the clause part of `sent` around the mention of node n at pos (text between the nearest clause boundaries)"""
    term = min([len(T.plain(t)) for t in terms_of(n)] or [0])
    left = sent[max(0, pos - 40):pos]
    right = sent[pos + term: pos + term + 70]
    lb = max([left.rfind(x) for x in (",", ";", "(", ")", " and ", " while ", " whereas ", " where ", " which ", " then ")] + [-1])
    rb = min([i for i in [right.find(x) for x in (",", ";", "(", ")", " and ", " while ", " whereas ", " where ", " which ", " then ", ". ")] if i >= 0] + [len(right)])
    return left[lb + 1:] + sent[pos:pos + term] + right[:rb]


def check_relation(e, u, v, txt, kind=None):
    """are both endpoints stated together, with the stated relation and direction?"""
    out = []
    w = "edge %s" % e["id"]
    sents = nlib.split_sentences(txt) or [txt]
    if kind in ("apparatus", "route", "flow") and e["type"] == "precedes":
        orders = set()
        for sent in sents:
            sentence = fold(sent)
            for reverse, (left, right) in enumerate(((u, v), (v, u))):
                for lterm in terms_of(left):
                    lp = term_regex(lterm)
                    for rterm in terms_of(right):
                        rp = term_regex(rterm)
                        if not lp or not rp:
                            continue
                        for a in lp.finditer(sentence):
                            for b in rp.finditer(sentence, a.end()):
                                between = sentence[a.end():b.start()].strip()
                                if re.fullmatch(r"(?:precedes?|comes before|is followed by|先于|早于)(?:\s+the)?", between):
                                    orders.add(not reverse)
                                elif re.fullmatch(r"(?:follows?|comes after|is preceded by|晚于)(?:\s+the)?", between):
                                    orders.add(bool(reverse))
        if orders:
            return [] if orders == {True} else [issue("error", "STEP_DIRECTION", w, "The cited step order conflicts with this arrow.")]
    if (kind in ("schematic", "pathway") and e["type"] in domain.VERBS) or e["type"] in domain.MEDIA:
        # Keep separate anchors separate, even if the first has no terminal period.
        sentences = [fold(s) for anchor in txt.splitlines() for s in nlib.split_sentences(anchor)]
        patterns = [[rx for t in terms_of(n) if (rx := term_regex(t))] for n in (u, v)]
        if e["type"] in domain.MEDIA:
            problem = domain.stream_issue(e["type"], sentences, *patterns, condition=e.get("condition"))
            return [issue("error", problem[0], w, problem[1])] if problem else []
        clauses = [part for s in sentences for part in domain.separate_assertions(s)]
        if not any(any(p.search(c) for p in patterns[0]) and any(p.search(c) for p in patterns[1]) for c in clauses):
            return [issue("error", "INFLUENCE_NO_JOINT_CLAUSE", w, "Cite a clause that relates these two endpoints. Their separate mentions do not establish a direct signed influence.")]
        claims = domain.signed_claims(clauses, *patterns)
        problem = domain.signed_issue(e, claims)
        if problem:
            return [issue("error", problem[0], w, problem[1])]
        if claims:
            return []
        sents = clauses
    best = None
    for s in sents:
        us = [m for t in terms_of(u) for m in _all(s, t)]
        vs = [m for t in terms_of(v) for m in _all(s, t)]
        if us and vs:
            pu, pv = min(((a, b) for a in us for b in vs), key=lambda ab: abs(ab[0] - ab[1]))
            best = (s, pu, pv)
            break
    if best is None:
        pu = any(find_term(txt, t) >= 0 for t in terms_of(u))
        pv = any(find_term(txt, t) >= 0 for t in terms_of(v))
        if pu and pv:
            out.append(issue("warn", "EDGE_ENDPOINTS_SPLIT", w, "'%s' and '%s' both occur in the cited text but never in the same sentence: cite the sentence that links them" % (T.plain(u["label"]), T.plain(v["label"]))))
        else:
            miss = [T.plain(x["label"]) for x, ok in ((u, pu), (v, pv)) if not ok]
            out.append(issue("error", "EDGE_NOT_IN_SOURCE", w, "the cited text does not mention %s: the relation cannot come from it" % " and ".join("'%s'" % m for m in miss)))
        return out
    s, pu, pv = best
    stated = e["type"]
    fam = {"interacts": "binds", "translocates": "transports", "flows": "produces", "association": None, "part_of": None, "feedback": None}
    want = fam.get(stated, stated)
    if want:
        cues = [t for t, rx in fsrc.REL_RX.items() if rx.search(s)]
        if not cues:
            out.append(issue("warn", "RELATION_NOT_STATED", w, "the sentence names both endpoints but no relation verb (%s): check that '%s' is really what the source says" % (s[:80], stated)))
        elif want not in cues and not (want == "produces" and "precedes" in cues) and not (want == "precedes" and "produces" in cues) and not (want == "activates" and "phosphorylates" in cues):
            out.append(issue("error", "RELATION_TYPE_MISMATCH", w, "the source sentence suggests %s, the edge says '%s': \"%s\"" % ("/".join(cues), stated, s[:110])))
        directional = want in ("activates", "inhibits", "phosphorylates")
        if directional:
            lo, hi = sorted((pu, pv))
            span = fold(s)[lo:hi + 1]
            passive = bool(re.search(r"\bby\b", span))
            if passive and pu < pv:
                out.append(issue("warn", "DIRECTION_CHECK", w, "the sentence looks passive ('... by ...') and mentions '%s' first: the agent may be '%s', not '%s': \"%s\"" % (T.plain(u["label"]), T.plain(v["label"]), T.plain(u["label"]), s[:100])))
            elif not passive and pu > pv:
                out.append(issue("warn", "DIRECTION_CHECK", w, "'%s' is mentioned after '%s' in an active sentence: check the arrow direction: \"%s\"" % (T.plain(u["label"]), T.plain(v["label"]), s[:100])))
    return out


# ------------------------------------------------------------------------------------------------ domain rules
def domain_checks(spec, kind, nodes, groups, index):
    out = []
    edges = spec["edges"]
    species = (spec["figure"].get("species") or "").lower()
    if kind == "pathway":
        for n in spec["nodes"]:
            w = "node %s" % n["id"]
            lab = T.plain(n["label"])
            if n["kind"] == "gene" and species in ("human", "mouse", "rat"):
                ok = re.fullmatch(r"[A-Z0-9\-]+", lab) if species == "human" else re.fullmatch(r"[A-Z][a-z0-9\-]+", lab)
                if not ok and re.fullmatch(r"[A-Za-z0-9\-]+", lab):
                    out.append(issue("warn", "GENE_SYMBOL_CASE", w, "%s gene symbols are written %s: '%s'" % (species, "ALL CAPS in italics" if species == "human" else "with a leading capital in italics", lab)))
            if n["kind"] == "protein" and n.get("italic"):
                out.append(issue("warn", "PROTEIN_ITALIC", w, "protein names are not italic (genes are)"))
            if re.search(r"receptor", lab, re.I) and n.get("group") and groups.get(n["group"], {}).get("kind") == "compartment":
                gl = groups[n["group"]]["label"].lower()
                if not re.search(r"membrane|extracellular", gl):
                    out.append(issue("warn", "LOCATION_CHECK", w, "a receptor is placed in '%s': receptors sit in the membrane (or are soluble in the extracellular space)" % groups[n["group"]]["label"]))
            txt, _ = anchor_text(index, n["anchors"])
            if txt and n.get("group") in groups and groups[n["group"]].get("kind") == "compartment":
                here = groups[n["group"]]["label"].lower()
                mine = [loc for loc, rx in LOC_CUES.items() if re.search(rx, here, re.I)]
                sent = next((s for s in nlib.split_sentences(txt) if find_term(s, n["label"]) >= 0 or any(find_term(s, a) >= 0 for a in n.get("alias", []))), "")
                pos = min([p for p in [find_term(sent, t) for t in terms_of(n)] if p >= 0] or [0]) if sent else 0
                window = local_window(sent, pos, n) if sent else ""
                said = [loc for loc, rx in LOC_CUES.items() if window and re.search(rx, window, re.I) and loc not in ("nucleus",)]
                if sent and mine and said and not set(mine) & set(said):
                    out.append(issue("warn", "LOCATION_CHECK", w, "the cited sentence mentions %s but the node is in '%s': \"%s\"" % ("/".join(said), groups[n["group"]]["label"], sent[:100])))
        comp = sorted([g for g in spec["groups"] if g["kind"] == "compartment"], key=lambda g: g["order"] if g["order"] is not None else 0)
        rank = {g["id"]: i for i, g in enumerate(comp)}
        up = 0
        for e in edges:
            a, b = nodes.get(e["from"]), nodes.get(e["to"])
            if a and b and e["type"] not in ("feedback", "transports", "translocates", "association", "part_of", "binds", "interacts") and e.get("route") != "feedback" and not e.get("confidence") and a["kind"] != "gene" and a.get("group") in rank and b.get("group") in rank and rank[b["group"]] < rank[a["group"]]:
                up += 1
                out.append(issue("warn", "UPSTREAM_BELOW", "edge %s" % e["id"], "an upstream node sits in a lower compartment than its target: the cascade reads against the page direction (declare it as transports / feedback if it is a move)"))
        for e in edges:
            a, b = nodes.get(e["from"]), nodes.get(e["to"])
            if a and b and e["type"] == "inhibits" and a["kind"] == "gene" and b["kind"] == "gene":
                out.append(issue("info", "GENE_TO_GENE", "edge %s" % e["id"], "gene-to-gene edges usually mean 'the product of A regulates B': consider protein / complex nodes between them"))
    if kind in ("apparatus", "route", "flow"):
        for n in spec["nodes"]:
            source, _ = anchor_text(index, n["anchors"])
            if not source:
                continue
            claimed = domain.quantities(T.plain(n["label"]) + " " + (n.get("value") or ""))
            for num, unit in sorted(claimed - domain.quantities(source)):
                out.append(issue("error", "CONDITION_UNIT_MISMATCH", "node %s" % n["id"],
                                 "The source does not pair %s with %s. Preserve the source unit or cite a matching condition." % (num, unit)))
        badges = [(n["id"], n.get("badge")) for n in spec["nodes"] if n.get("badge")]
        nums = []
        for nid, b in badges:
            try:
                if not re.fullmatch(r"[1-9]\d*", str(b)):
                    raise ValueError(b)
                nums.append((int(b), nid))
            except Exception:
                out.append(issue("error", "STEP_BADGE", "node %s" % nid, "badge '%s' is not a number" % b))
        if nums:
            ns = sorted(x[0] for x in nums)
            if ns != list(range(1, len(ns) + 1)):
                out.append(issue("error", "STEP_NUMBERING", "figure", "step numbers are %s: they must be 1..N without gaps or repeats (parallel branches need their own numbers or a, b)" % ns))
            num_of = {nid: n for n, nid in nums}
            for e in edges:
                if e["type"] in ("precedes", "flows", "produces", "material_flow") and e["from"] in num_of and e["to"] in num_of and num_of[e["to"]] < num_of[e["from"]] and e.get("route") != "feedback":
                    out.append(issue("error", "STEP_ORDER", "edge %s" % e["id"], "step %d flows into step %d: numbers must follow the direction of the flow (use `feedback` for a return)" % (num_of[e["from"]], num_of[e["to"]])))
            pos = {}
            for n in spec["nodes"]:
                ids = [int(re.sub(r"\D", "", a.split(".")[0]) or 0) for a in n["anchors"] if a.startswith("E")]
                if ids and n["id"] in num_of:
                    pos[num_of[n["id"]]] = min(ids)
            prev, bad = None, []
            for k in sorted(pos):
                if prev is not None and pos[k] < prev:
                    bad.append(k)
                prev = pos[k]
            if bad:
                out.append(issue("warn", "STEP_VS_SOURCE_ORDER", "figure", "steps %s are numbered later than steps whose source text comes after them: check the numbering against the order of the methods text" % bad))
        touched = {e["from"] for e in edges} | {e["to"] for e in edges}
        indeg = {n["id"]: 0 for n in spec["nodes"]}
        outdeg = {n["id"]: 0 for n in spec["nodes"]}
        for e in edges:
            if e["type"] not in ("feedback", "association", "part_of"):
                if e["to"] in indeg:
                    indeg[e["to"]] += 1
                if e["from"] in outdeg:
                    outdeg[e["from"]] += 1
        for n in spec["nodes"]:
            if n["kind"] in ("text",):
                continue
            if indeg[n["id"]] == 0 and outdeg[n["id"]] == 0 and edges and n["id"] not in touched:
                out.append(issue("warn", "FLOW_ISOLATED", "node %s" % n["id"], "nothing flows into or out of this node"))
        sources = [n["id"] for n in spec["nodes"] if indeg[n["id"]] == 0 and outdeg[n["id"]] > 0]
        sinks = [n["id"] for n in spec["nodes"] if outdeg[n["id"]] == 0 and indeg[n["id"]] > 0]
        if edges and (not sources or not sinks):
            out.append(issue("warn", "FLOW_NO_START_OR_END", "figure", "the flow has no start (%d) or no end (%d): a route needs an input and an output" % (len(sources), len(sinks))))
    if kind == "schematic":
        gm = groups
        for e in edges:
            if e["type"] == "part_of":
                a, b = nodes.get(e["from"]), nodes.get(e["to"])
                if a and b and a.get("group") and a["group"] == b.get("group"):
                    out.append(issue("info", "PART_OF_SAME_GROUP", "edge %s" % e["id"], "part_of edge between nodes of the same group: use a container group for containment instead of an arrow"))
    return out
