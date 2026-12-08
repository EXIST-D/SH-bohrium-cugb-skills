#!/usr/bin/env python3
"""kgquery.py - queries over the graph. Every answer carries its sub-graph, the evidence of each edge (paper, section, page, quote) and an explicit list of what could
NOT be determined (weak / speculative / conflicting edges, missing links). 'No result' means 'not in this graph', never 'does not exist in the literature'."""
from __future__ import annotations

import re
from collections import defaultdict, deque

import kgitems as K
import kgstore as S
import vocab

RANK = S.STRENGTH_RANK


def find_nodes(g, query):
    """id / old id / exact name / alias / normalised name -> list of node ids (several when the name is ambiguous)"""
    q = (query or "").strip()
    nid = S.resolve(g, q)
    if nid in g["nodes"]:
        return [nid]
    sq = K.squash_key(q)
    exact = [i for i, n in g["nodes"].items() if sq in {K.squash_key(x) for x in [n["name"]] + n["aliases"]}]
    if exact:
        return exact
    ab = [i for i, n in g["nodes"].items() if any(x["short"].lower() == q.lower() for x in n["abbrevs"])]
    if ab:
        return ab
    toks = set(K.norm_key(q).split())
    part = [(len(toks & set(K.norm_key(n["name"]).split())) / max(1, len(toks)), i) for i, n in g["nodes"].items() if toks & set(K.norm_key(n["name"]).split())]
    part.sort(reverse=True)
    return [i for sc, i in part[:5] if sc >= 0.5]


def edge_ok(e, min_strength):
    return RANK[e["strength"]] >= RANK[min_strength]


def short_ev(g, e, n=2):
    out = []
    for x in e["evidence"][:n]:
        q = dict(x["quotes"][0]) if x["quotes"] else {}
        if len(x["quotes"]) > 1:
            q["quote"] = " ||| ".join(z["quote"] for z in x["quotes"][:3])
        out.append({"paper": x["paper"], "paper_title": (g["papers"].get(x["paper"]) or {}).get("title"), "strength": x["strength"], "origin": x["origin"], "modality": x["modality"], "conditions": x["conditions"],
                    "section": q.get("section_path"), "page": q.get("page"), "unit": q.get("unit"), "sentences": q.get("sentences"), "quote": q.get("quote")})
    return out


def edge_view(g, e, ev=2):
    return {"id": e["id"], "s": e["s"], "s_name": g["nodes"][e["s"]]["name"], "p": e["p"], "polarity": e["polarity"], "o": e["o"], "o_name": g["nodes"][e["o"]]["name"], "strength": e["strength"],
            "conditions": e.get("conditions", []), "papers": e["papers"], "condition_varies": e.get("condition_varies", False), "evidence": short_ev(g, e, ev)}


def node_view(g, nid):
    n = g["nodes"][nid]
    return {"id": nid, "name": n["name"], "type": n["type"], "aliases": n["aliases"], "papers": n["papers"], "definition": n.get("definition")}


def subgraph(g, edges):
    nodes = {}
    for e in edges:
        for k in ("s", "o"):
            nodes[e[k]] = node_view(g, e[k])
    return {"nodes": list(nodes.values()), "edges": [edge_view(g, e) for e in edges]}


def undetermined_for(g, edges):
    out = []
    conflict_edges = {x for c in g["conflicts"] for x in c["edges"]}
    for e in edges:
        why = []
        if e["strength"] in ("weak", "speculative"):
            why.append("strength=%s (%s)" % (e["strength"], "reported by the authors from cited work" if e["strength"] == "weak" else "hypothesis / speculation"))
        if e["id"] in conflict_edges:
            why.append("conflicting edge in the graph: " + "; ".join(c["detail"] for c in g["conflicts"] if e["id"] in c["edges"])[:200])
        if e.get("condition_varies"):
            why.append("holds under different conditions in different papers: " + " | ".join(e["conditions"])[:200])
        if why:
            out.append({"edge": e["id"], "label": "%s -%s-> %s" % (g["nodes"][e["s"]]["name"], e["p"], g["nodes"][e["o"]]["name"]), "why": why})
    return out


def result(q, g, edges, nodes_only=None, note=None, extra=None):
    edges = list(edges)
    unc = undetermined_for(g, edges)
    sg = subgraph(g, edges)
    if nodes_only:
        for nid in nodes_only:
            if nid not in {n["id"] for n in sg["nodes"]}:
                sg["nodes"].append(node_view(g, nid))
    r = {"query": q, "status": "answered" if edges else ("partial" if nodes_only else "no_result"), "subgraph": sg, "undetermined": unc, "note": note or ""}
    if not edges:
        r["note"] = (note or "") + (" No matching edge in this graph (this does not mean that the relation does not exist in the literature: only %d papers are loaded)." % len(g["papers"]))
    if extra:
        r.update(extra)
    return r


# ------------------------------------------------------------------------------------------------ query kinds
def q_node(g, name, min_strength="speculative"):
    ids = find_nodes(g, name)
    if not ids:
        return {"query": "node " + name, "status": "no_result", "note": "no node named or aliased '%s'; similar: %s" % (name, ", ".join(n["name"] for n in list(g["nodes"].values())[:0]) or "none"), "subgraph": {"nodes": [], "edges": []}, "undetermined": []}
    edges = [e for e in g["edges"].values() if (e["s"] in ids or e["o"] in ids) and edge_ok(e, min_strength)]
    extra = {"nodes": [dict(node_view(g, i), mentions=g["nodes"][i]["mentions"][:6], abbrevs=g["nodes"][i]["abbrevs"]) for i in ids]}
    note = ("ambiguous name: %d nodes (%s)" % (len(ids), "; ".join("%s %s" % (i, g["nodes"][i]["type"]) for i in ids))) if len(ids) > 1 else ""
    return result("node " + name, g, edges, nodes_only=ids, note=note, extra=extra)


def q_neighbors(g, name, rel=None, direction="both", depth=1, min_strength="speculative"):
    ids = find_nodes(g, name)
    if not ids:
        return result("neighbors " + name, g, [], note="unknown node '%s'" % name)
    frontier, seen_n, seen_e = set(ids), set(ids), {}
    for _ in range(depth):
        nxt = set()
        for e in g["edges"].values():
            if rel and e["p"] != rel or not edge_ok(e, min_strength):
                continue
            if direction in ("both", "out") and e["s"] in frontier or direction in ("both", "in") and e["o"] in frontier:
                seen_e[e["id"]] = e
                nxt |= {e["s"], e["o"]}
        frontier = nxt - seen_n
        seen_n |= nxt
    return result("neighbors %s%s depth %d" % (name, " rel=" + rel if rel else "", depth), g, seen_e.values(), nodes_only=ids)


def q_path(g, a, b, max_len=4, min_strength="speculative", k=3):
    A, B = find_nodes(g, a), find_nodes(g, b)
    if not A or not B:
        return result("path %s %s" % (a, b), g, [], note="unknown node '%s'" % (a if not A else b))
    adj = defaultdict(list)
    for e in g["edges"].values():
        if edge_ok(e, min_strength):
            adj[e["s"]].append((e["o"], e))
            adj[e["o"]].append((e["s"], e))
    paths = []
    dq = deque([(A[0], [A[0]], [])])
    while dq and len(paths) < k:
        cur, nodes, es = dq.popleft()
        if cur == B[0] and es:
            paths.append((nodes, es))
            continue
        if len(es) >= max_len:
            continue
        for nb, e in adj[cur]:
            if nb not in nodes:
                dq.append((nb, nodes + [nb], es + [e]))
    allv = [e for _, es in paths for e in es]
    r = result("path %s -> %s (<= %d hops)" % (a, b, max_len), g, {e["id"]: e for e in allv}.values(), nodes_only=[A[0], B[0]])
    r["paths"] = [{"nodes": [g["nodes"][n]["name"] for n in nodes], "edges": [e["id"] for e in es], "weakest": min((e["strength"] for e in es), key=lambda s_: RANK[s_]),
                   "text": " ".join("%s -[%s%s]-> " % (g["nodes"][nodes[i]]["name"], es[i]["p"], "(neg)" if es[i]["polarity"] == "negative" else "") if es[i]["s"] == nodes[i] else "%s <-[%s%s]- " % (g["nodes"][nodes[i]]["name"], es[i]["p"], "(neg)" if es[i]["polarity"] == "negative" else "") for i in range(len(es))) + g["nodes"][nodes[-1]]["name"]} for nodes, es in paths]
    if not paths:
        r["note"] = "no path of <= %d hops between the nodes in this graph (strength >= %s): the link is undetermined, not refuted" % (max_len, min_strength)
        r["status"] = "no_result"
    return r


def q_between(g, a, b, min_strength="speculative"):
    A, B = find_nodes(g, a), find_nodes(g, b)
    edges = [e for e in g["edges"].values() if edge_ok(e, min_strength) and ((e["s"] in A and e["o"] in B) or (e["s"] in B and e["o"] in A))]
    return result("between %s %s" % (a, b), g, edges, nodes_only=(A[:1] + B[:1]) if A and B else None)


def q_edges(g, rel=None, s=None, o=None, polarity=None, on=None, min_strength="speculative", ntype=None):
    S_ = set(find_nodes(g, s)) if s else None
    O_ = set(find_nodes(g, o)) if o else None
    edges = []
    for e in g["edges"].values():
        if rel and e["p"] != rel or not edge_ok(e, min_strength):
            continue
        if S_ is not None and e["s"] not in S_ or O_ is not None and e["o"] not in O_:
            continue
        if polarity and e["polarity"] != polarity:
            continue
        if on and not any(on.lower() in (x.get("conditions") or "").lower() or on.lower() in (x.get("text") or "").lower() for x in e["evidence"]):
            continue
        edges.append(e)
    edges.sort(key=lambda e: (-RANK[e["strength"]], -len(e["papers"])))
    return result("edges rel=%s s=%s o=%s%s" % (rel, s, o, " on=" + on if on else ""), g, edges)


def q_type(g, ntype):
    ids = [i for i, n in g["nodes"].items() if n["type"].lower() == ntype.lower()]
    r = result("nodes of type " + ntype, g, [], nodes_only=ids)
    r["status"] = "answered" if ids else "no_result"
    r["note"] = "%d node(s)" % len(ids)
    return r


def q_provenance(g, ident):
    nid = S.resolve(g, ident)
    if ident in g["edges"]:
        e = g["edges"][ident]
        r = result("provenance of edge " + ident, g, [e])
        r["evidence_full"] = e["evidence"]
        return r
    if nid in g["nodes"]:
        n = g["nodes"][nid]
        r = result("provenance of node " + nid, g, [], nodes_only=[nid])
        r["mentions"] = n["mentions"]
        r["abbrevs"] = n["abbrevs"]
        r["status"] = "answered"
        return r
    return result("provenance " + ident, g, [], note="unknown id")


def q_undetermined(g, min_edges=1):
    edges = list(g["edges"].values())
    unc = undetermined_for(g, edges)
    r = {"query": "undetermined", "status": "answered" if unc else "no_result", "subgraph": {"nodes": [], "edges": []}, "undetermined": unc, "note": "%d edge(s) are weak, speculative, conflicting or condition-dependent; %d merge candidate(s) await a decision" % (len(unc), len(g["candidates"]))}
    r["candidates"] = g["candidates"]
    r["conflicts"] = g["conflicts"]
    return r


# ------------------------------------------------------------------------------------------------ rendering
def to_mermaid(sg, title=None):
    ids = {}
    L = ["flowchart LR"]
    for n in sg["nodes"]:
        ids[n["id"]] = "n%d" % len(ids)
        L.append('  %s["%s<br/><i>%s</i>"]' % (ids[n["id"]], n["name"].replace('"', "'"), n["type"]))
    for e in sg["edges"]:
        lab = "%s%s [%s]" % ("NOT " if e["polarity"] == "negative" else "", e["p"], e["strength"])
        arrow = "-.->" if e["strength"] in ("weak", "speculative") else "-->"
        L.append('  %s %s|"%s"| %s' % (ids[e["s"]], arrow, lab, ids[e["o"]]))
    return "\n".join(L)


def render_md(r):
    L = ["### Query: %s" % r["query"], "status: **%s**%s" % (r["status"], (" - " + r["note"]) if r.get("note") else "")]
    for n in r.get("nodes", []):
        L.append("- node `%s` **%s** (%s) aliases: %s; papers: %s%s" % (n["id"], n["name"], n["type"], ", ".join(n["aliases"]) or "-", ", ".join(n["papers"]), ("; definition: " + n["definition"]) if n.get("definition") else ""))
    for p in r.get("paths", []):
        L.append("- path (weakest link %s): %s" % (p["weakest"], p["text"]))
    for e in r["subgraph"]["edges"]:
        L.append("- `%s` **%s** -%s%s-> **%s** [%s]%s" % (e["id"], e["s_name"], "NOT " if e["polarity"] == "negative" else "", e["p"], e["o_name"], e["strength"], ("  conditions: " + " | ".join(e["conditions"])) if e["conditions"] else ""))
        for x in e["evidence"]:
            L.append("    - %s (%s%s, %s%s): \"%s\"" % (x["paper"], x.get("paper_title") or "?", "", x.get("section") or "-", (", p%s" % x["page"]) if x.get("page") else "", (x.get("quote") or "")[:200]))
    if r.get("undetermined"):
        L.append("undetermined:")
        for u in r["undetermined"][:10]:
            L.append("- %s: %s" % (u["label"] if "label" in u else u.get("edge"), "; ".join(u["why"])))
    return "\n".join(L)
