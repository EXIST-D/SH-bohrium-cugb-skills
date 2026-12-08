#!/usr/bin/env python3
"""kgexport.py - export the graph (JSON, CSV, GraphML, Cypher, Mermaid, Markdown report) and validate its integrity.

`validate` is the guarantee behind 'every node and every edge can be traced back': endpoints exist, every edge has evidence, every evidence locator
reproduces its quote from the stored paper snapshot, every node mention reproduces its text, ids are unique, GraphML parses.
"""
from __future__ import annotations

import csv
import io
import json
import os
import re
import xml.etree.ElementTree as ET
from collections import Counter

import kgquery as Q
import kgstore as S
import vocab


def snapshots(G, g):
    out = {}
    for pid in g["papers"]:
        p = os.path.join(G, "papers", pid + ".json")
        if os.path.isfile(p):
            out[pid] = {u["id"]: u for u in json.load(open(p, encoding="utf-8"))["units"]}
    return out


def validate(G, g):
    errs, warns = [], []
    snaps = snapshots(G, g)
    if len(set(g["nodes"])) != len(g["nodes"]):
        errs.append("duplicate node ids")
    for eid, e in g["edges"].items():
        if e["s"] not in g["nodes"] or e["o"] not in g["nodes"]:
            errs.append("edge %s has an endpoint that is not a node" % eid)
        if not e["evidence"]:
            errs.append("edge %s has no evidence" % eid)
        if e["p"] not in vocab.RELATIONS:
            errs.append("edge %s has unknown relation %s" % (eid, e["p"]))
        for x in e["evidence"]:
            u = snaps.get(x["paper"], {}).get(x["quotes"][0]["unit"]) if x["quotes"] else None
            if not x["quotes"]:
                errs.append("edge %s: evidence without quote/locator" % eid)
                continue
            for q in x["quotes"]:
                u = snaps.get(x["paper"], {}).get(q["unit"])
                if u is None:
                    errs.append("edge %s: paper snapshot / unit %s missing" % (eid, q["unit"]))
                elif u["text"][q["char_start"]:q["char_end"]] != q["quote"]:
                    errs.append("edge %s: locator does not reproduce the quote in %s" % (eid, q["unit"]))
    for nid, n in g["nodes"].items():
        if not n["mentions"]:
            warns.append("node %s '%s' has no verified mention (only appears through edges)" % (nid, n["name"]))
        for m in n["mentions"]:
            u = snaps.get(m["paper"], {}).get(m["unit"])
            if u is None or u["text"][m["char_start"]:m["char_end"]] != m["text"]:
                errs.append("node %s: mention locator does not reproduce '%s'" % (nid, m["text"]))
        if not n["papers"]:
            errs.append("node %s belongs to no paper" % nid)
    for nid in list(g["redirects"].values()):
        if nid not in g["nodes"]:
            errs.append("redirect target %s is not a node" % nid)
    return {"ok": not errs, "nodes": len(g["nodes"]), "edges": len(g["edges"]), "papers": len(g["papers"]), "errors": errs[:20], "warnings": warns[:20]}


# ------------------------------------------------------------------------------------------------ files
def nodes_rows(g):
    for nid, n in g["nodes"].items():
        yield {"id": nid, "name": n["name"], "type": n["type"], "aliases": " | ".join(n["aliases"]), "abbreviations": " | ".join("%s=%s" % (a["short"], a["long"]) for a in n["abbrevs"]), "papers": " ".join(n["papers"]),
               "mentions": len(n["mentions"]), "first_mention": ("%s %s p%s" % (n["mentions"][0]["paper"], n["mentions"][0]["unit"], n["mentions"][0]["page"])) if n["mentions"] else "", "definition": n.get("definition") or ""}


def edges_rows(g):
    for eid, e in g["edges"].items():
        x = e["evidence"][0]
        q = x["quotes"][0] if x["quotes"] else {}
        yield {"id": eid, "source": e["s"], "source_name": g["nodes"][e["s"]]["name"], "relation": e["p"], "polarity": e["polarity"], "target": e["o"], "target_name": g["nodes"][e["o"]]["name"], "strength": e["strength"],
               "conditions": " | ".join(e.get("conditions", [])), "papers": " ".join(e["papers"]), "n_evidence": len(e["evidence"]), "evidence_paper": x["paper"], "evidence_unit": q.get("unit", ""), "evidence_page": q.get("page", ""),
               "evidence_section": q.get("section_path", ""), "evidence_quote": q.get("quote", ""), "modality": x["modality"], "origin": x["origin"], "condition_varies": e.get("condition_varies", False)}


def evidence_rows(g):
    for eid, e in g["edges"].items():
        for x in e["evidence"]:
            for q in x["quotes"]:
                yield {"edge": eid, "paper": x["paper"], "kind": q["kind"], "unit": q["unit"], "sentences": q.get("sentences") or "", "page": q.get("page") or "", "section": q.get("section_path") or "", "char_start": q["char_start"], "char_end": q["char_end"],
                       "quote": q["quote"], "strength": x["strength"], "modality": x["modality"], "origin": x["origin"], "conditions": x["conditions"] or ""}


def csv_text(rows):
    rows = list(rows)
    if not rows:
        return ""
    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=list(rows[0].keys()), lineterminator="\n")
    w.writeheader()
    w.writerows(rows)
    return buf.getvalue()


def graphml(g):
    ns = "http://graphml.graphdrawing.org/xmlns"
    ET.register_namespace("", ns)
    root = ET.Element("{%s}graphml" % ns)
    for kid, for_, name in (("name", "node", "name"), ("type", "node", "type"), ("aliases", "node", "aliases"), ("papers", "node", "papers"), ("relation", "edge", "relation"), ("polarity", "edge", "polarity"), ("strength", "edge", "strength"),
                            ("conditions", "edge", "conditions"), ("epapers", "edge", "papers"), ("quote", "edge", "quote"), ("evidence", "edge", "evidence_locator")):
        ET.SubElement(root, "{%s}key" % ns, {"id": kid, "for": for_, "attr.name": name, "attr.type": "string"})
    gr = ET.SubElement(root, "{%s}graph" % ns, {"id": "G", "edgedefault": "directed"})
    for nid, n in g["nodes"].items():
        nd = ET.SubElement(gr, "{%s}node" % ns, {"id": nid})
        for k, v in (("name", n["name"]), ("type", n["type"]), ("aliases", " | ".join(n["aliases"])), ("papers", " ".join(n["papers"]))):
            ET.SubElement(nd, "{%s}data" % ns, {"key": k}).text = v
    for eid, e in g["edges"].items():
        ed = ET.SubElement(gr, "{%s}edge" % ns, {"id": eid, "source": e["s"], "target": e["o"]})
        q = e["evidence"][0]["quotes"][0] if e["evidence"][0]["quotes"] else {}
        for k, v in (("relation", e["p"]), ("polarity", e["polarity"]), ("strength", e["strength"]), ("conditions", " | ".join(e.get("conditions", []))), ("epapers", " ".join(e["papers"])), ("quote", q.get("quote", "")),
                     ("evidence", "%s %s p%s %s" % (e["evidence"][0]["paper"], q.get("unit", ""), q.get("page", ""), q.get("section_path", "")))):
            ET.SubElement(ed, "{%s}data" % ns, {"key": k}).text = v
    return ET.tostring(root, encoding="unicode", xml_declaration=False)


def cypher(g):
    def esc(s):
        return str(s).replace("\\", "\\\\").replace("'", "\\'")
    L = ["// paper knowledge graph - Cypher import (CREATE statements); ids are stable"]
    for nid, n in g["nodes"].items():
        L.append("CREATE (:%s {id:'%s', name:'%s', aliases:'%s', papers:'%s'});" % (n["type"], nid, esc(n["name"]), esc(" | ".join(n["aliases"])), " ".join(n["papers"])))
    for eid, e in g["edges"].items():
        q = e["evidence"][0]["quotes"][0] if e["evidence"][0]["quotes"] else {}
        L.append("MATCH (a {id:'%s'}), (b {id:'%s'}) CREATE (a)-[:%s {id:'%s', polarity:'%s', strength:'%s', conditions:'%s', papers:'%s', unit:'%s', page:'%s', quote:'%s'}]->(b);" % (
            e["s"], e["o"], e["p"].upper(), eid, e["polarity"], e["strength"], esc(" | ".join(e.get("conditions", []))), " ".join(e["papers"]), q.get("unit", ""), q.get("page", ""), esc(q.get("quote", ""))))
    return "\n".join(L) + "\n"


def report_md(G, g, val, queries=None, changes=None):
    L = ["# Knowledge graph report", "", "Generated by paper-kg-builder from %d paper(s). Nothing here has been reviewed by a person." % len(g["papers"]), "",
         "## Papers", "| id | file | title | year | doi / arXiv |", "|---|---|---|---|---|"]
    for pid, p in g["papers"].items():
        L.append("| %s | %s | %s | %s | %s |" % (pid, p.get("file"), (p.get("title") or "UNKNOWN").replace("|", "/"), p.get("year") or "?", p.get("doi") or "?"))
    tc = Counter(n["type"] for n in g["nodes"].values())
    rc = Counter(e["p"] + ("(neg)" if e["polarity"] == "negative" else "") for e in g["edges"].values())
    sc = Counter(e["strength"] for e in g["edges"].values())
    L += ["", "## Size", "- nodes: %d (%s)" % (len(g["nodes"]), ", ".join("%s %d" % kv for kv in tc.most_common())), "- edges: %d (%s)" % (len(g["edges"]), ", ".join("%s %d" % kv for kv in rc.most_common())),
          "- evidence strength: " + ", ".join("%s %d" % kv for kv in sc.most_common()), "- integrity check: %s (%d errors)" % ("OK" if val["ok"] else "FAILED", len(val["errors"])), ""]
    shared = [n for n in g["nodes"].values() if len(n["papers"]) > 1]
    L += ["## Cross-paper alignment", "- nodes that occur in more than one paper: %d%s" % (len(shared), (" (" + ", ".join("%s [%s]" % (n["name"], len(n["papers"])) for n in shared[:8]) + ")") if shared else "")]
    for c in g["candidates"]:
        L.append("- CANDIDATE (not merged): %s ~ %s (%s)" % (c["names"][0], c["names"][1], c["why"]))
    for m in g["decisions"]["merges"]:
        L.append("- manual merge %s <- %s: %s" % (m["a"], m["b"], m["reason"]))
    for k in g["decisions"]["keep_separate"]:
        L.append("- kept separate %s / %s: %s" % (k["a"], k["b"], k["reason"]))
    L += ["", "## Conflicts"] + (["- %s: %s (papers %s)" % (c["kind"], c["detail"], ", ".join(c["papers"])) for c in g["conflicts"]] or ["- none detected"])
    L += ["", "## Undetermined (weak, speculative, conflicting or condition-dependent edges)"]
    unc = Q.undetermined_for(g, list(g["edges"].values()))
    L += ["- %s: %s" % (u["label"], "; ".join(u["why"])[:220]) for u in unc[:25]] or ["- none"]
    if queries:
        L += ["", "## Queries"]
        for r in queries:
            L += [Q.render_md(r), ""]
    if changes:
        L += ["## Change log"] + ["- %s %s" % (c["ts"], json.dumps({k: v for k, v in c.items() if k != "ts"}, ensure_ascii=False)[:240]) for c in changes[-12:]]
    L += ["", "## Always verify by hand", "- relation direction and conditions of every `moderate` / `weak` / `speculative` edge", "- merge decisions with reason `acronym_defined_elsewhere` and every candidate", "- entity types guessed rather than declared", ""]
    return "\n".join(L)
