#!/usr/bin/env python3
"""kgstore.py - the persistent graph: nodes, edges, evidence, cross-paper alignment, conflicts, incremental updates.

Directory layout of a graph `G`:
  graph.json        nodes, edges (with evidence), papers, decisions, candidates, redirects
  papers/<pid>.json snapshot of every paper's units (so that every evidence locator can be re-checked later)
  changes.jsonl     one line per update: what was added / merged / left as candidate / conflicting

Alignment is conservative: two entities are merged only when a rule below gives a reason that is recorded with its evidence; everything that is merely
similar becomes a *merge candidate* that a person (or the agent, with a stated reason) decides on; different types or different acronym expansions are
kept apart and reported as homonyms / acronym conflicts. Node ids are stable (hash of the first canonical name and type) and survive re-runs; merged ids
stay resolvable through `redirects`.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import time
from collections import Counter, defaultdict

import claims as C
import kgitems as K
import nlib
import units as U
import vocab

SCHEMA = "paper-kg/1"
STRENGTH_RANK = {"strong": 3, "moderate": 2, "weak": 1, "speculative": 0}
COMPAT = {frozenset(x) for x in (("Method", "Tool"),)}


def now():
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def compatible(t1, t2):
    return t1 == t2 or "Concept" in (t1, t2) or frozenset((t1, t2)) in COMPAT


def more_specific(t1, t2):
    return t2 if t1 == "Concept" else t1


def sha(s):
    return hashlib.sha1(s.encode("utf-8")).hexdigest()


# ------------------------------------------------------------------------------------------------ io
def empty():
    return {"schema": SCHEMA, "created": now(), "updated": now(), "papers": {}, "nodes": {}, "edges": {}, "redirects": {}, "decisions": {"forbid": [], "keep_separate": [], "merges": []}, "candidates": [], "conflicts": []}


def load(G, must=True):
    p = os.path.join(G, "graph.json")
    if not os.path.isfile(p):
        if must:
            raise SystemExit("no graph in %s: create it with `add` (first paper)" % G)
        return empty()
    return json.load(open(p, encoding="utf-8"))


def save(G, g):
    os.makedirs(os.path.join(G, "papers"), exist_ok=True)
    g["updated"] = now()
    tmp = os.path.join(G, "graph.json.tmp")
    json.dump(g, open(tmp, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    os.replace(tmp, os.path.join(G, "graph.json"))


def log_change(G, entry):
    os.makedirs(G, exist_ok=True)
    with open(os.path.join(G, "changes.jsonl"), "a", encoding="utf-8") as fh:
        fh.write(json.dumps({"ts": now(), **entry}, ensure_ascii=False) + "\n")


def resolve(g, nid):
    seen = 0
    while nid in g["redirects"] and seen < 50:
        nid, seen = g["redirects"][nid], seen + 1
    return nid


def node_id(typ, key):
    return "N" + sha("%s|%s" % (typ, key))[:8]


def edge_id(s, term, o, pol):
    return "X" + sha("%s|%s|%s|%s" % (s, term, o, pol))[:10]


# ------------------------------------------------------------------------------------------------ evidence
def evidence_of(d, item, ver, paper):
    """evidence records with locators for one edge item of paper `paper`"""
    byu = {u["id"]: u for u in d["units"]}
    secs = U.sec_of(d)
    out = []

    def mk(uid, start, end, quote, kind):
        u = byu[uid]
        spans = C.sentence_spans(u)
        sidx = [i + 1 for i, (a0, b0) in enumerate(spans) if a0 < end and b0 > start]
        sec = secs[u["section"]]
        return {"paper": paper, "kind": kind, "quote": quote, "unit": uid, "sentences": ("%d" % sidx[0] if len(sidx) == 1 else "%d-%d" % (sidx[0], sidx[-1])) if sidx else None, "page": u["page"], "bbox": u["bbox"],
                "section_id": u["section"], "section_path": sec.get("path") or sec["title"], "char_start": start, "char_end": end}
    for q in ver.get("quote_locators", []):
        out.append(mk(q["unit"], q["start"], q["end"], q["quote"], "author_quote"))
    if not out:
        anchors, _ = U.parse_anchors(item.get("ev", ""))
        use = ver.get("minimal_anchors") or []
        for uid, s1, s2 in anchors:
            if uid not in byu or byu[uid]["excluded"]:
                continue
            ks = range(s1, (s2 or s1) + 1) if s1 else ([int(x.split(".")[1]) for x in use if x.startswith(uid + ".")] or [1])
            spans = C.sentence_spans(byu[uid])
            for k in ks:
                if k <= len(spans):
                    a0, b0 = spans[k - 1]
                    out.append(mk(uid, a0, b0, byu[uid]["text"][a0:b0], "anchored_sentence"))
    return out[:4]


# ------------------------------------------------------------------------------------------------ alignment
class Index:
    """lookup structures over the graph's nodes, rebuilt for every update"""

    def __init__(self, g):
        self.by_sq = defaultdict(set)
        self.by_abbr = defaultdict(set)
        self.by_long = defaultdict(set)
        for nid, n in g["nodes"].items():
            for s in [n["name"]] + n["aliases"]:
                self.by_sq[K.squash_key(s)].add(nid)
            for ab in n["abbrevs"]:
                self.by_abbr[ab["short"].lower()].add(nid)
                self.by_long[K.squash_key(ab["long"])].add(nid)
        self.g = g

    def add(self, nid):
        n = self.g["nodes"][nid]
        for s in [n["name"]] + n["aliases"]:
            self.by_sq[K.squash_key(s)].add(nid)
        for ab in n["abbrevs"]:
            self.by_abbr[ab["short"].lower()].add(nid)
            self.by_long[K.squash_key(ab["long"])].add(nid)


def forbidden(g, pid, key, nid):
    return any(f.get("paper") == pid and f.get("key") == key and f.get("node") == nid for f in g["decisions"]["forbid"])


def decided_separate(g, a, b):
    return any({x["a"], x["b"]} == {a, b} for x in g["decisions"]["keep_separate"])


def jaccard_tokens(a, b):
    ta, tb = set(K.norm_key(a).split()), set(K.norm_key(b).split())
    return (len(ta & tb) / len(ta | tb)) if ta and tb else 0.0


def align_entity(g, idx, ent, pid, abbrevs):
    """-> dict(action: new|merge, node, reason, evidence, flags[], candidates[])"""
    name, typ, key = ent["name"], ent["type"], K.norm_key(ent["name"])
    sq = K.squash_key(name)
    flags, cands = [], []
    surfaces = [name] + list(ent.get("aliases", []))
    # abbreviations defined in this paper that involve the entity
    mine = [a for a in abbrevs if K.squash_key(a["short"]) in {K.squash_key(s) for s in surfaces} or K.squash_key(a["long"]) in {K.squash_key(s) for s in surfaces}]
    ent["abbrevs"] = [dict(a, paper=pid) for a in mine]
    # a) exact normalised name / alias
    hits = set()
    for s in surfaces:
        hits |= idx.by_sq.get(K.squash_key(s), set())
    homonyms = [h for h in hits if not compatible(g["nodes"][h]["type"], typ)]
    hits = [h for h in hits if compatible(g["nodes"][h]["type"], typ) and not forbidden(g, pid, key, h)]
    # acronym conflict: same short form, different defined long form
    for a in mine:
        for h in idx.by_abbr.get(a["short"].lower(), set()):
            longs = {K.squash_key(x["long"]) for x in g["nodes"][h]["abbrevs"] if x["short"].lower() == a["short"].lower()}
            if longs and K.squash_key(a["long"]) not in longs and h in hits:
                hits.remove(h)
                flags.append({"kind": "acronym_conflict", "detail": "'%s' is defined as '%s' here but as '%s' in %s: kept as separate nodes" % (a["short"], a["long"], "; ".join(sorted({x["long"] for x in g["nodes"][h]["abbrevs"] if x["short"].lower() == a["short"].lower()})), g["nodes"][h]["papers"][0]), "other": h})
    if hits:
        h = sorted(hits)[0]
        same_case = name == g["nodes"][h]["name"]
        if K.is_acronym(name) and not mine and K.squash_key(name) not in {K.squash_key(g["nodes"][h]["name"])}:
            ab = next((x for x in g["nodes"][h]["abbrevs"] if x["short"].lower() == name.lower()), None)
            flags.append({"kind": "acronym_unverified_here", "detail": "'%s' is merged into '%s' because %s; this paper does not define the acronym: check that it means the same here" % (name, g["nodes"][h]["name"], ("%s defines it as '%s'" % (ab["paper"], ab["long"])) if ab else "it is a recorded alias")})
            return {"action": "merge", "node": h, "reason": "acronym_defined_elsewhere", "detail": "'%s' known as an alias / abbreviation of '%s'" % (name, g["nodes"][h]["name"]), "flags": flags, "homonyms": homonyms, "candidates": []}
        return {"action": "merge", "node": h, "reason": "exact_normalized" if K.squash_key(name) in {K.squash_key(g["nodes"][h]["name"])} else "declared_alias",
                "detail": "'%s' = '%s' after normalising case / hyphens / plurals%s" % (name, g["nodes"][h]["name"], "" if same_case else " (surface differs)"), "flags": flags, "homonyms": homonyms, "candidates": []}
    # b) acronym <-> long form through a definition (in this paper or recorded earlier)
    for a in mine:
        for table, probe in ((idx.by_long, K.squash_key(a["long"])), (idx.by_abbr, a["short"].lower())):
            for h in table.get(probe, set()):
                if compatible(g["nodes"][h]["type"], typ) and not forbidden(g, pid, key, h):
                    return {"action": "merge", "node": h, "reason": "acronym_defined", "detail": "%s: '%s' (%s) defined in %s %s" % (pid, a["long"], a["short"], pid, a["unit"]), "flags": flags, "homonyms": homonyms, "candidates": []}
    # c) the surface is an acronym already known from another paper's definition (weaker: reported for review)
    if K.is_acronym(name):
        known = [h for h in idx.by_abbr.get(name.lower(), set()) if compatible(g["nodes"][h]["type"], typ) and not forbidden(g, pid, key, h)]
        if len(known) == 1 and not mine:
            h = known[0]
            ab = next(x for x in g["nodes"][h]["abbrevs"] if x["short"].lower() == name.lower())
            flags.append({"kind": "acronym_unverified_here", "detail": "'%s' is merged into '%s' because %s defines it so; this paper does not define the acronym" % (name, g["nodes"][h]["name"], ab["paper"])})
            return {"action": "merge", "node": h, "reason": "acronym_defined_elsewhere", "detail": "'%s' defined as '%s' in %s" % (name, ab["long"], ab["paper"]), "flags": flags, "homonyms": homonyms, "candidates": []}
    # d) fuzzy candidates: reported, never merged automatically
    for nid, n in g["nodes"].items():
        if not compatible(n["type"], typ) or decided_separate(g, nid, "new:" + key):
            continue
        best = max(jaccard_tokens(name, s) for s in [n["name"]] + n["aliases"])
        ta, tb = K.norm_key(name).split(), K.norm_key(n["name"]).split()
        contained = len(ta) >= 2 and len(tb) >= 2 and (set(ta) <= set(tb) or set(tb) <= set(ta))
        numa, numb = {x for x in ta if any(c.isdigit() for c in x)}, {x for x in tb if any(c.isdigit() for c in x)}
        if numa != numb:  # "34-layer plain net" vs "18-layer plain net": differing numbers mean different objects
            continue
        if best >= 0.6 or contained:
            cands.append({"existing": nid, "existing_name": n["name"], "score": round(best, 2), "why": "token overlap %.2f%s" % (best, ", one name contains the other" if contained else "")})
    if homonyms:
        flags.append({"kind": "homonym", "detail": "'%s' also names %s node(s) of another type (%s): kept apart" % (name, len(homonyms), ", ".join(g["nodes"][h]["type"] for h in homonyms)), "other": homonyms[0]})
    return {"action": "new", "node": None, "reason": "no_match", "detail": "", "flags": flags, "homonyms": homonyms, "candidates": cands[:3]}


# ------------------------------------------------------------------------------------------------ add a paper
def add_paper(G, work, items, d, check_fn):
    """merge the verified items of one prepared paper into graph G. Returns a report dict."""
    g = load(G, must=False)
    src = d["source"]
    sha_ = (src.get("file") or {}).get("sha256") or sha(" ".join(u["text"] for u in d["units"][:30]))
    pid = "P" + sha_[:8]
    gv = lambda k: (src.get(k) or {}).get("value")
    replaced = pid in g["papers"]
    report = {"paper": pid, "title": gv("title"), "replaced": replaced, "new_nodes": [], "merged": [], "candidates": [], "flags": [], "new_edges": [], "extended_edges": [], "conflicts": [], "skipped": []}
    if replaced:
        remove_paper(g, pid)
    meta = {"pid": pid, "file": (src.get("file") or {}).get("file_name"), "sha256": sha_, "title": gv("title"), "authors": gv("authors"), "year": gv("year"), "doi": gv("doi") or gv("arxiv_id"), "added": now(), "source_missing": src.get("missing", []),
            "units": len(d["units"])}
    g["papers"][pid] = meta
    os.makedirs(os.path.join(G, "papers"), exist_ok=True)
    json.dump({"pid": pid, "source": {k: v for k, v in src.items() if k != "raw"}, "units": [{k: u[k] for k in ("id", "type", "text", "sentences", "pages", "page", "bbox", "section", "excluded")} for u in d["units"]],
               "sections": [{k: s[k] for k in ("id", "title", "path", "level", "parent")} for s in d["sections"]]}, open(os.path.join(G, "papers", pid + ".json"), "w", encoding="utf-8"), ensure_ascii=False)
    idx = Index(g)
    local = {}  # paper-level entity key -> node id
    ents = items["entities"]
    abbrevs = d.get("abbrevs", [])
    for ekey, ent in sorted(ents.items(), key=lambda kv: kv[0]):
        if ent["status_check"] == "error":
            report["skipped"].append({"entity": ent["name"], "why": "failed verification"})
            continue
        res = align_entity(g, idx, ent, pid, abbrevs)
        for f in res["flags"]:
            report["flags"].append(dict(f, entity=ent["name"]))
        if res["action"] == "merge":
            nid = res["node"]
            n = g["nodes"][nid]
            n["type"] = more_specific(n["type"], ent["type"])
            for s in [ent["name"]] + ent.get("aliases", []) + [ent["verification"].get("surface")]:
                if s and K.squash_key(s) not in {K.squash_key(x) for x in [n["name"]] + n["aliases"]}:
                    n["aliases"].append(s)
            report["merged"].append({"entity": ent["name"], "into": nid, "name": n["name"], "reason": res["reason"], "detail": res["detail"]})
        else:
            nid = node_id(ent["type"], K.norm_key(ent["name"]))
            if nid in g["nodes"]:  # same type+name already exists but was kept apart by a decision: disambiguate deterministically
                nid = node_id(ent["type"], K.norm_key(ent["name"]) + "|" + pid)
            g["nodes"][nid] = {"id": nid, "type": ent["type"], "name": ent["name"], "aliases": [], "abbrevs": [], "definition": ent.get("definition") or None, "mentions": [], "papers": [], "created_in": pid, "key": K.norm_key(ent["name"])}
            n = g["nodes"][nid]
            for s in ent.get("aliases", []):
                if K.squash_key(s) != K.squash_key(ent["name"]):
                    n["aliases"].append(s)
            report["new_nodes"].append({"id": nid, "name": ent["name"], "type": ent["type"]})
            for c in res["candidates"]:
                cand = {"new": nid, "existing": c["existing"], "score": c["score"], "why": c["why"], "paper": pid, "names": [ent["name"], c["existing_name"]]}
                g["candidates"].append(cand)
                report["candidates"].append(cand)
        for ab in ent.get("abbrevs", []):
            if not any(x["short"] == ab["short"] and K.squash_key(x["long"]) == K.squash_key(ab["long"]) for x in g["nodes"][nid]["abbrevs"]):
                g["nodes"][nid]["abbrevs"].append(ab)
        if ent["verification"].get("mention"):
            m = ent["verification"]["mention"]
            g["nodes"][nid]["mentions"].append({"paper": pid, "text": m["text"], "unit": m["unit"], "page": m["page"], "section": m["section"], "char_start": m["char_start"], "char_end": m["char_end"], "role": ent["verification"]["role"], "entity": ent["name"]})
        if pid not in g["nodes"][nid]["papers"]:
            g["nodes"][nid]["papers"].append(pid)
        if ent.get("definition") and not g["nodes"][nid].get("definition"):
            g["nodes"][nid]["definition"] = ent["definition"]
        idx.add(nid)
        local[ekey] = nid
        for a in ent.get("aliases", []):
            local.setdefault(K.norm_key(a), nid)
    for eid, e in sorted(items["edges"].items(), key=lambda kv: int(re.sub(r"\D", "", kv[0]) or 0)):
        if e["status_check"] == "error" or e.get("status", "reported") != "reported":
            report["skipped"].append({"edge": eid, "why": "failed verification" if e["status_check"] == "error" else "status=" + e.get("status", "")})
            continue
        s_id, o_id = local.get(K.norm_key(e["s"])), local.get(K.norm_key(e["o"]))
        if not s_id or not o_id:
            report["skipped"].append({"edge": eid, "why": "endpoint entity not in graph (failed verification?)"})
            continue
        ver = e["verification"]
        term = ver["relation"]
        pol = e.get("polarity") or "positive"
        sym = not vocab.RELATIONS[term]["directional"]
        a, b = (sorted([s_id, o_id]) if sym else [s_id, o_id])
        gid = edge_id(a, term, b, pol)
        ev = evidence_of(d, e, ver, pid)
        rec = {"paper": pid, "local_id": eid, "text": e.get("text") or "", "conditions": e.get("cond") or None, "strength": ver["strength"], "modality": ver["modality_final"], "evidence_type": ver["evtype"], "origin": ver["origin_final"],
               "cited": [{"marker": x["marker"], "ref_text": x["ref_text"], "doi": x["doi"]} for x in (ver.get("citations") or [])] if ver["origin_final"] in ("cited", "background") else [], "confidence": ver["confidence"]["level"],
               "relation_text": e["p"], "value": C.numeric_value(e["o"], e.get("value"))[0], "unit": C.numeric_value(e["o"], e.get("value"))[1] or None, "quotes": ev, "issues": [i["kind"] for i in e["issues"] if i["severity"] != "error"]}
        if gid in g["edges"]:
            g["edges"][gid]["evidence"].append(rec)
            report["extended_edges"].append(gid)
        else:
            g["edges"][gid] = {"id": gid, "s": s_id if not sym else a, "p": term, "o": o_id if not sym else b, "polarity": pol, "evidence": [rec]}
            report["new_edges"].append(gid)
        ed = g["edges"][gid]
        ed["strength"] = max((x["strength"] for x in ed["evidence"]), key=lambda k: STRENGTH_RANK[k])
        ed["papers"] = sorted({x["paper"] for x in ed["evidence"]})
        conds = sorted({x["conditions"] for x in ed["evidence"] if x["conditions"]})
        ed["conditions"] = conds
        ed["condition_varies"] = len(conds) > 1
    g["conflicts"] = find_conflicts(g)
    report["conflicts"] = [c for c in g["conflicts"] if pid in c["papers"]]
    prune_candidates(g)
    save(G, g)
    log_change(G, {"op": "add_paper", "paper": pid, "title": meta["title"], "replaced": replaced, "new_nodes": len(report["new_nodes"]), "merged": [{k: m[k] for k in ("entity", "into", "reason")} for m in report["merged"]], "candidates": len(report["candidates"]),
                   "flags": [f["kind"] for f in report["flags"]], "new_edges": len(report["new_edges"]), "extended_edges": len(report["extended_edges"]), "conflicts": [c["kind"] for c in report["conflicts"]], "skipped": len(report["skipped"])})
    return report


def remove_paper(g, pid):
    """take back everything one paper contributed (used when a paper is re-added); node ids stay stable because they are hash-derived"""
    for eid in list(g["edges"]):
        e = g["edges"][eid]
        e["evidence"] = [x for x in e["evidence"] if x["paper"] != pid]
        if not e["evidence"]:
            del g["edges"][eid]
        else:
            e["papers"] = sorted({x["paper"] for x in e["evidence"]})
            e["strength"] = max((x["strength"] for x in e["evidence"]), key=lambda k: STRENGTH_RANK[k])
    for nid in list(g["nodes"]):
        n = g["nodes"][nid]
        n["mentions"] = [m for m in n["mentions"] if m["paper"] != pid]
        n["abbrevs"] = [a for a in n["abbrevs"] if a.get("paper") != pid]
        n["papers"] = [p for p in n["papers"] if p != pid]
        if not n["papers"]:
            del g["nodes"][nid]
    g["candidates"] = [c for c in g["candidates"] if c.get("paper") != pid and c["new"] in g["nodes"] and c["existing"] in g["nodes"]]
    g["papers"].pop(pid, None)


def prune_candidates(g):
    seen = set()
    out = []
    for c in g["candidates"]:
        a, b = resolve(g, c["new"]), resolve(g, c["existing"])
        if a == b or a not in g["nodes"] or b not in g["nodes"] or decided_separate(g, a, b):
            continue
        k = frozenset((a, b))
        if k in seen:
            continue
        seen.add(k)
        out.append(c)
    g["candidates"] = out


# ------------------------------------------------------------------------------------------------ conflicts
def find_conflicts(g):
    out = []
    by_pair = defaultdict(list)
    for eid, e in g["edges"].items():
        by_pair[frozenset((e["s"], e["o"]))].append(e)
    for pair, es in by_pair.items():
        for i, a in enumerate(es):
            for b in es[i + 1:]:
                kind = None
                if a["p"] == b["p"] and a["s"] == b["s"] and a["polarity"] != b["polarity"] or (a["p"] == b["p"] and not vocab.RELATIONS[a["p"]]["directional"] and a["polarity"] != b["polarity"]):
                    kind = "polarity_conflict"
                elif a["p"] == b["p"] == "outperforms" and a["s"] == b["o"] and a["o"] == b["s"] and a["polarity"] == b["polarity"] == "positive":
                    kind = "reversed_comparison"
                elif {a["p"], b["p"]} == {"supports", "contradicts"} and a["s"] == b["s"] and a["o"] == b["o"]:
                    kind = "support_vs_contradiction"
                if kind:
                    conds = sorted({c for x in (a, b) for c in x.get("conditions", [])})
                    out.append({"kind": kind, "edges": [a["id"], b["id"]], "papers": sorted(set(a["papers"]) | set(b["papers"])), "conditions": conds,
                                "detail": "%s -%s%s-> %s versus %s -%s%s-> %s%s" % (g["nodes"][a["s"]]["name"], a["p"], "(neg)" if a["polarity"] == "negative" else "", g["nodes"][a["o"]]["name"],
                                                                             g["nodes"][b["s"]]["name"], b["p"], "(neg)" if b["polarity"] == "negative" else "", g["nodes"][b["o"]]["name"], ("; conditions differ: " + " | ".join(conds)) if len(conds) > 1 else "")})
    return out


# ------------------------------------------------------------------------------------------------ manual decisions
def merge_nodes(G, a, b, reason):
    g = load(G)
    a, b = resolve(g, a), resolve(g, b)
    if a not in g["nodes"] or b not in g["nodes"]:
        raise SystemExit("unknown node id")
    if a == b:
        raise SystemExit("already the same node")
    na, nb = g["nodes"][a], g["nodes"][b]
    if not compatible(na["type"], nb["type"]):
        print("WARNING: types differ (%s vs %s): merging anyway because you asked for it" % (na["type"], nb["type"]))
    na["type"] = more_specific(na["type"], nb["type"])
    for s in [nb["name"]] + nb["aliases"]:
        if K.squash_key(s) not in {K.squash_key(x) for x in [na["name"]] + na["aliases"]}:
            na["aliases"].append(s)
    na["abbrevs"] += [x for x in nb["abbrevs"] if x not in na["abbrevs"]]
    na["mentions"] += nb["mentions"]
    na["papers"] = sorted(set(na["papers"]) | set(nb["papers"]))
    na["definition"] = na.get("definition") or nb.get("definition")
    g["redirects"][b] = a
    del g["nodes"][b]
    for e in g["edges"].values():
        e["s"], e["o"] = resolve(g, e["s"]), resolve(g, e["o"])
    # edges that became identical collapse into one (evidence is kept)
    merged = {}
    for eid, e in list(g["edges"].items()):
        sym = not vocab.RELATIONS[e["p"]]["directional"]
        s, o = (sorted([e["s"], e["o"]]) if sym else [e["s"], e["o"]])
        nid = edge_id(s, e["p"], o, e["polarity"])
        e["s"], e["o"] = s, o
        if nid in merged:
            m = merged[nid]
            m["evidence"] += e["evidence"]
            del g["edges"][eid]
        else:
            e["id"] = nid
            merged[nid] = e
    g["edges"] = {}
    for nid, e in merged.items():
        e["papers"] = sorted({x["paper"] for x in e["evidence"]})
        e["strength"] = max((x["strength"] for x in e["evidence"]), key=lambda k: STRENGTH_RANK[k])
        e["conditions"] = sorted({x["conditions"] for x in e["evidence"] if x["conditions"]})
        e["condition_varies"] = len(e["conditions"]) > 1
        g["edges"][nid] = e
    g["decisions"]["merges"].append({"a": a, "b": b, "reason": reason, "ts": now()})
    g["conflicts"] = find_conflicts(g)
    prune_candidates(g)
    save(G, g)
    log_change(G, {"op": "merge_nodes", "kept": a, "merged": b, "reason": reason})
    print("merged %s into %s (%s); %s still resolves to %s" % (b, a, na["name"], b, a))


def keep_separate(G, a, b, reason):
    g = load(G)
    a, b = resolve(g, a), resolve(g, b)
    g["decisions"]["keep_separate"].append({"a": a, "b": b, "reason": reason, "ts": now()})
    prune_candidates(g)
    save(G, g)
    log_change(G, {"op": "keep_separate", "a": a, "b": b, "reason": reason})
    print("recorded: %s and %s stay separate (%s)" % (a, b, reason))
