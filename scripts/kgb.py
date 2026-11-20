#!/usr/bin/env python3
"""kgb.py - paper knowledge-graph builder.

You read the papers and decide which entities and relations they state; this tool makes every entity and every edge checkable, aligns entities across
papers conservatively (every merge has a stated reason, everything merely similar becomes a candidate), keeps node / edge ids stable when papers are added,
answers queries with sub-graph + evidence + what is undetermined, and exports the graph (JSON, CSV, GraphML, Cypher, Mermaid, report).

  kgb.py prepare [INPUT] --work W [--case /input/case.json] [--pages 1-8] [--ocr auto|off|force]      one prepared work directory per paper
  kgb.py inputs --case /input/case.json                                                               list the case's files (several papers: one prepare each)
  kgb.py outline W | read W --sec 3 [--sentences] | find W "query" | candidates W | atoms W E104.1
  kgb.py ingest W [FILE|-]            entity / edge blocks; each item is verified at once
  kgb.py next W | check W             failing items, entities typed by guess, uncovered key sentences
  kgb.py add W --graph G              merge the verified paper into graph G (creates it; ids stay stable; re-adding a paper replaces its contribution)
  kgb.py align G                      merge candidates, homonyms, acronym conflicts, decisions
  kgb.py merge-nodes G A B --reason "..." | keep-separate G A B --reason "..."
  kgb.py query G node|neighbors|path|between|edges|type|provenance|undetermined ...
  kgb.py export G --out OUT [--case ...] [--answers answers.json]
  kgb.py validate G | status W|G | drop W ID...
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time
from collections import Counter, defaultdict
from datetime import datetime, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import claims as C  # noqa: E402
import kgexport as X  # noqa: E402
import kgitems as K  # noqa: E402
import kgquery as Q  # noqa: E402
import kgstore as S  # noqa: E402
import nlib  # noqa: E402
import srcmeta  # noqa: E402
import units as U  # noqa: E402
import vocab  # noqa: E402

VERSION = "1.0.0"
SCHEMA = "paper-kg-builder/1"
jload, jsave, find_key = U.jload, U.jsave, U.find_key


def now_iso():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def load_items(work):
    return jload(os.path.join(work, "items.json"), {"entities": {}, "edges": {}})


def save_items(work, items):
    jsave(os.path.join(work, "items.json"), items)


def load(work):
    d = jload(os.path.join(work, "units.json"))
    if d is None:
        raise SystemExit("no units.json in %s: run `prepare` first" % work)
    return d, load_items(work)["edges"]


def index(d):
    return U.build_index(d)


# ------------------------------------------------------------------------------------------------ prepare
def discover_input(a):
    case = jload(a.case) if a.case and os.path.isfile(a.case) else None
    if a.input and os.path.isfile(a.input):
        return a.input, case
    cand = []
    if case:
        for k in ("file", "path", "paper", "pdf", "input_file", "material", "document", "source_file"):
            v = find_key(case, [k])
            if isinstance(v, str):
                cand.append(v)
            elif isinstance(v, list):
                cand += [x for x in v if isinstance(x, str)]
    base = os.path.dirname(os.path.abspath(a.case)) if a.case else "/input"
    for v in cand:
        for p in (v, os.path.join(base, v), os.path.join("/input", v), os.path.join("/input", os.path.basename(v))):
            if os.path.isfile(p):
                return p, case
    def scan(exts):
        found = []
        for root in dict.fromkeys((base, "/input")):
            if os.path.isdir(root):
                found += [os.path.join(root, f) for f in sorted(os.listdir(root)) if f.lower().endswith(exts) and f.lower() not in ("task.md", "readme.md", "case.json")]
        return found
    strong = scan((".pdf", ".docx", ".tex", ".html", ".htm"))
    if strong:
        if len(strong) > 1:
            print("NOTE: several candidate input files found (%s): using the first; run prepare once per paper with an explicit path if the task means another" % ", ".join(os.path.basename(x) for x in strong[:5]))
        return strong[0], case
    txt = find_key(case, ["paragraph", "passage", "text", "excerpt", "input_text", "content"]) if case else None
    if isinstance(txt, str) and len(txt) > 40:
        os.makedirs(a.work, exist_ok=True)
        p = os.path.join(a.work, "case_text.txt")
        with open(p, "w", encoding="utf-8") as fh:
            fh.write(txt)
        return p, case
    weak = scan((".md", ".txt"))
    if weak:
        return weak[0], case
    raise SystemExit("no input file found: pass INPUT, or --case with a file path / text field (looked in %s and /input)" % base)



# ------------------------------------------------------------------------------------------------ reading
def cmd_outline(a):
    d, _ = load(a.work)
    per = defaultdict(Counter)
    byu = {u["id"]: u for u in d["units"]}
    for c in d["cues"]:
        for k in c["kinds"]:
            per[byu[c["unit"]]["section"]][k] += 1
    print("OUTLINE of %s (%s, %d citable units)" % (d["meta"]["file"], d["meta"]["lang"], sum(1 for u in d["units"] if not u["excluded"])))
    for s in d["sections"]:
        ind = "  " * max(0, (s["level"] or 1) - 1)
        flags = " [excluded]" if s["excluded"] else (" [optional]" if s["optional"] else "")
        cu = " ".join("%s:%d" % (k[:3], n) for k, n in per[s["id"]].most_common(3))
        print("%s%s %s | p%s | %s..%s | %d words%s%s" % (ind, s["id"], s["title"][:50], ",".join(map(str, s["pages"][:3])) or "-", s["first"], s["last"], s["words"], flags, ("  cues: " + cu) if cu else ""))


def cmd_read(a):
    d, _ = load(a.work)
    units = d["units"]
    if a.sec:
        sid = a.sec if a.sec.startswith("§") else "§" + a.sec
        sel = [u for u in units if U.in_section(d, sid, u["id"])]
        if not sel:
            raise SystemExit("no such section: %s (see `outline`)" % sid)
    elif a.ids:
        want = {x[0] for x in U.parse_anchors(a.ids)[0]}
        sel = [u for u in units if u["id"] in want]
    elif a.page:
        sel = [u for u in units if a.page in u["pages"]]
    else:
        sel = units
    sel = [u for u in sel if not u["excluded"] or a.ids]
    out, used = [], 0
    for u in sel:
        if used and used + u["words"] > a.max_words:
            break
        out.append(u)
        used += u["words"]
    secs = U.sec_of(d)
    last = None
    for u in out:
        if u["section"] != last:
            s = secs[u["section"]]
            print("\n## %s %s (p%s)" % (s["id"], s["title"], ",".join(map(str, s["pages"][:3])) or "-"))
            last = u["section"]
        pg = ",".join(map(str, u["pages"])) or "-"
        if a.sentences and len(u["sentences"]) > 1:
            print("%s [%s p%s]" % (u["id"], u["type"], pg))
            for i, s in enumerate(u["sentences"], 1):
                print("  %s.%d %s" % (u["id"], i, s))
        else:
            print("%s [%s p%s] %s" % (u["id"], u["type"], pg, u["text"]))
    if len(out) < len(sel):
        print("\n... %d more unit(s): continue with --ids %s-%s" % (len(sel) - len(out), sel[len(out)]["id"], sel[-1]["id"]))


def cmd_find(a):
    d, _ = load(a.work)
    bm = index(d)
    for i, sc in bm.top(a.query, a.k):
        u = d["units"][i]
        if not u["excluded"]:
            print("%s [p%s %s] (%.1f) %s" % (u["id"], ",".join(map(str, u["pages"])) or "-", u["section"], sc, u["text"][:240].replace("\n", " ")))


# ------------------------------------------------------------------------------------------------ candidates and atom hints
KEY_SECTION = re.compile(r"abstract|result|conclusion|discussion|finding|summary|experiment|evaluation|analysis|contribution", re.I)
ENTITY_RE = re.compile(r"\b(?:[A-Z][A-Za-z0-9α-ω]*(?:[-/][A-Za-z0-9α-ω]+)*(?:\s+(?:of|the|and|for|in)\s+)?(?:\s+[A-Z][A-Za-z0-9α-ω-]*){0,4}|[a-z]+-[a-z]+(?:-[a-z]+)?(?=\s)|[A-Za-z]+\d+[A-Za-z0-9-]*|[A-Z]{2,}[a-z0-9-]*)\b")
CLAUSE_SPLIT = re.compile(r"\s*(?:;|,\s*(?:while|whereas|but|although|though|and\s+(?=(?:we|it|they|the|this|these|those|both)\b)|which|where|whereby|so\s+that|because|since|thus|therefore|hence)\b|\s+(?:because|whereas|while|although)\s+)\s*", re.I)


def sentence_score(u, i, s, secs):
    kinds = nlib.classify_sentence(s, secs[u["section"]].get("path", ""))
    sc = 0.0
    sc += 1.5 * ("result" in kinds) + 1.0 * ("contribution" in kinds) + 0.4 * len(re.findall(r"\d", s) and [1])
    sc += 1.0 if KEY_SECTION.search(secs[u["section"]].get("path", "") or "") else 0
    sc += 0.7 if u["type"] == "abstract" else 0
    if re.search(r"\b(observ|detect|measur|demonstrat|reveal|show(?:s|ed|n)?|find|found|confirm|establish|estimat|infer|consistent with|first direct|identif|achiev|obtain|report)", s, re.I) and re.search(r"\d|first|new|significant", s):
        sc += 1.0
    if not vocab.SELF.search(s) and srcmeta.resolve_citations(s, [], vocab.CITE_NUM, vocab.CITE_AUTHOR):
        sc -= 1.2
    if re.search(r"\b(introduction|background|related)\b", secs[u["section"]].get("path", "") or "", re.I):
        sc -= 0.8
    sc -= 1.0 if "limitation" in kinds and "result" not in kinds else 0
    sc -= 1.2 if "setting" in kinds and not re.search(r"outperform|better|worse|higher|lower|improv|achiev|surpass|than|reduc|increas|decreas|drops?|hurts?", s, re.I) else 0
    sc -= 3 if (u["type"] == "footnote" or (u["type"] == "front" and u["section"] == "§front")) else 0
    if nlib.wcount(s) < 6:
        sc -= 2
    return sc, kinds


def restated(d, claimsd, s):
    """a sentence is 'covered' when an accepted claim restates it (>= 60% of its content words occur in the claim text + conditions)"""
    sw = nlib.content_words(s)
    if len(sw) < 4:
        return False
    for c in claimsd.values():
        if c.get("status_check") == "error":
            continue
        cw = nlib.content_words(" ".join((c.get("text", ""), c.get("cond", ""), c.get("s", ""), c.get("o", ""))))
        if len(sw & cw) / len(sw) >= 0.6:
            return True
    return False


def cmd_candidates(a):
    d, claimsd = load(a.work)
    secs = U.sec_of(d)
    covered = set()
    for c in claimsd.values():
        if c.get("status_check") != "error":
            for uid, s1, s2 in U.parse_anchors(c.get("ev", ""))[0]:
                if s1:
                    covered.update((uid, k) for k in range(s1, (s2 or s1) + 1))
                else:
                    covered.update((uid, k) for k in range(1, len(next(u for u in d["units"] if u["id"] == uid)["sentences"]) + 1))
    rows = []
    for u in d["units"]:
        if u["excluded"] or u["type"] in ("heading", "table", "formula", "title") or (u["type"] == "front" and u["section"] == "§front"):
            continue
        for i, s in enumerate(u["sentences"], 1):
            sc, kinds = sentence_score(u, i, s, secs)
            if sc >= (a.min_score if a.min_score is not None else 1.5) and (u["id"], i) not in covered and not restated(d, claimsd, s):
                rows.append((sc, u, i, s, kinds))
    rows.sort(key=lambda r: -r[0])
    print("%d candidate key-conclusion sentences not yet covered by a claim (top %d; hints, not truth):" % (len(rows), a.top))
    for sc, u, i, s, kinds in rows[:a.top]:
        cites = srcmeta.resolve_citations(s, d.get("refs", []), vocab.CITE_NUM, vocab.CITE_AUTHOR)
        print("  %s.%d [p%s %s %.1f %s%s] %s" % (u["id"], i, ",".join(map(str, u["pages"])) or "-", u["section"], sc, "/".join(kinds) or "-", " cites:" + ",".join(x["marker"] for x in cites[:2]) if cites else "", s[:230]))


def clause_split(s):
    parts = [p.strip(" ,;") for p in CLAUSE_SPLIT.split(s) if p and p.strip(" ,;")]
    return parts if len(parts) > 1 else []


def sentence_hints(d, u, i, s):
    h = {"id": "%s.%d" % (u["id"], i), "page": u["page"], "section": u["section"], "text": s}
    h["clauses"] = clause_split(s)
    rels = []
    for term, rx in vocab.REL_PATTERNS.items():
        m = rx.search(s)
        if m and term not in ("has_value", "is_a"):
            rels.append("%s ('%s')" % (term, m.group(0)))
    h["relations"] = rels[:6]
    ents = []
    for m in ENTITY_RE.finditer(s):
        t = re.sub(r"^(?:On|In|At|For|The|Of|And|By|With|From|To|A|An)\s+(?:the\s+)?", "", m.group(0).strip()).strip()
        if "-of-the-" in t or t.lower() in ("of-the-art", "state-of-the-art"):
            continue
        if len(t) > 2 and t.lower() not in ("the", "this", "that", "these", "those", "we", "our", "in", "for", "and", "however", "also", "here", "such", "while", "when", "figure", "table"):
            if m.start() == 0 and len(t.split()) == 1 and t[0].isupper() and not re.search(r"[A-Z]{2}|\d", t):
                continue
            ents.append(t)
    h["entities"] = list(dict.fromkeys(ents))[:10]
    h["scope"] = [m.group(0).strip()[:70] for m in vocab.SCOPE.finditer(s)][:4]
    h["numbers"] = nlib.numbers_ev(s)[:8]
    hed = vocab.HEDGE_WORD.search(s) or nlib.HEDGE.search(s)
    h["hedge"] = hed.group(0) if hed else None
    neg = nlib.NEGATION.search(s)
    h["negation"] = neg.group(0) if neg else None
    cites = srcmeta.resolve_citations(s, d.get("refs", []), vocab.CITE_NUM, vocab.CITE_AUTHOR)
    h["citations"] = [{"marker": x["marker"], "ref": (x["ref_text"] or "")[:90]} for x in cites[:3]]
    h["origin_guess"] = "cited" if (cites and not vocab.SELF.search(s)) else ("background" if vocab.BACKGROUND.search(s) and not vocab.SELF.search(s) else "this_paper")
    h["universal"] = [m.group(0) for m in vocab.UNIVERSAL.finditer(s)][:3]
    return h


def cmd_atoms(a):
    d, _ = load(a.work)
    byu = {u["id"]: u for u in d["units"]}
    targets = []
    if a.sec:
        sid = a.sec if a.sec.startswith("§") else "§" + a.sec
        for u in d["units"]:
            if U.in_section(d, sid, u["id"]) and not u["excluded"] and u["type"] in ("paragraph", "abstract", "list_item", "caption"):
                targets += [(u, i, s) for i, s in enumerate(u["sentences"], 1)]
    else:
        for tok in a.anchors:
            anchors, bad = U.parse_anchors(tok)
            for uid, s1, s2 in anchors:
                u = byu.get(uid)
                if not u:
                    raise SystemExit("unknown unit " + uid)
                rng = range(s1, (s2 or s1) + 1) if s1 else range(1, len(u["sentences"]) + 1)
                targets += [(u, i, u["sentences"][i - 1]) for i in rng if i <= len(u["sentences"])]
    for u, i, s in targets[:a.max]:
        h = sentence_hints(d, u, i, s)
        print("%s [p%s %s] %s" % (h["id"], h["page"] if h["page"] is not None else "-", h["section"], s))
        if h["clauses"]:
            print("    clauses (split candidates): " + " || ".join(c[:90] for c in h["clauses"]))
        if h["relations"]:
            print("    relation verbs: " + "; ".join(h["relations"]))
        if h["entities"]:
            print("    entity candidates: " + "; ".join(h["entities"]))
        if h["scope"]:
            print("    scope / conditions to keep in cond: " + "; ".join(h["scope"]))
        flags = []
        if h["numbers"]:
            flags.append("numbers " + ", ".join(h["numbers"]))
        if h["hedge"]:
            flags.append("hedge '%s' -> modality=hedged" % h["hedge"])
        if h["negation"]:
            flags.append("negation '%s' -> polarity?" % h["negation"])
        if h["universal"]:
            flags.append("universal quantifier %s (keep only if the paper does)" % ",".join(h["universal"]))
        if flags:
            print("    " + " | ".join(flags))
        if h["citations"]:
            print("    cites: " + "; ".join("%s -> %s" % (c["marker"], c["ref"] or "unresolved") for c in h["citations"]))
        print("    origin guess: %s" % h["origin_guess"])
    if len(targets) > a.max:
        print("... %d more sentences: narrow with anchors or --max" % (len(targets) - a.max))



# ------------------------------------------------------------------------------------------------ source metadata
def cmd_meta(a):
    d, _ = load(a.work)
    src = d["source"]
    for kv in a.set or []:
        k, _, v = kv.partition("=")
        k = k.strip()
        if not v.strip() or k not in ("title", "authors", "year", "doi", "venue", "version", "arxiv_id", "pmid", "keywords"):
            raise SystemExit("--set key=value with key in title, authors, year, doi, venue, version, arxiv_id, pmid, keywords (got %r)" % kv)
        val = [x.strip() for x in re.split(r";", v)] if k in ("authors", "keywords") else (int(v) if k == "year" and v.strip().isdigit() else v.strip())
        src[k] = srcmeta.fld(val, "set by the agent (read from the paper text)", "medium", note="manual entry; the value must be visible in the paper")
        if k in src.get("missing", []):
            src["missing"].remove(k)
    if a.crossref:
        doi = (src.get("doi") or {}).get("value")
        if not doi:
            print("no DOI known: cannot query Crossref")
        else:
            cr = srcmeta.crossref(doi)
            if "error" in cr:
                print("Crossref unavailable (%s): metadata stays as extracted from the file" % cr["error"])
            else:
                src["crossref"] = {"retrieved": now_iso(), **cr}
                for k in ("title", "authors", "year", "venue"):
                    if cr.get(k) and k not in src:
                        src[k] = srcmeta.fld(cr[k], "Crossref (doi %s)" % doi, "high")
                        if k in src["missing"]:
                            src["missing"].remove(k)
                    elif cr.get(k) and k in src and str(src[k]["value"]).lower() != str(cr[k]).lower() and k in ("title", "year"):
                        src.setdefault("conflicts", []).append({"field": k, "file": src[k]["value"], "crossref": cr[k]})
                print("Crossref: filled missing fields; conflicts: %s" % json.dumps(src.get("conflicts", []), ensure_ascii=False)[:300])
    jsave(os.path.join(a.work, "units.json"), d)
    print(json.dumps({k: (v if k in ("file", "missing", "crossref", "conflicts") else {"value": v["value"], "origin": v["origin"], "confidence": v["confidence"]}) for k, v in src.items()}, ensure_ascii=False, indent=1))
    if src["missing"]:
        print("MISSING: %s - they are exported as unknown; do not invent them. If the paper text shows them, `meta W --set title=...`." % ", ".join(src["missing"]))




def cmd_inputs(a):
    """list the material of a case: files next to the case file and in /input, plus path fields of the case"""
    case = jload(a.case) if a.case and os.path.isfile(a.case) else None
    roots = list(dict.fromkeys([os.path.dirname(os.path.abspath(a.case)) if a.case else "/input", "/input"]))
    seen = []
    for root in roots:
        if os.path.isdir(root):
            for f in sorted(os.listdir(root)):
                p = os.path.join(root, f)
                if os.path.isfile(p) and f.lower() not in ("case.json", "task.md") and p not in seen:
                    seen.append(p)
                    print("%s  (%d bytes)" % (p, os.path.getsize(p)))
    if case:
        for k in ("file", "files", "path", "paths", "papers", "pdf", "input_file", "material", "document", "documents", "source_file"):
            v = find_key(case, [k])
            if v:
                print("case field %s: %s" % (k, json.dumps(v, ensure_ascii=False)[:300]))
        task = find_key(case, ["task", "instruction", "prompt", "question", "description"])
        if task:
            print("task: " + str(task)[:600])
    if not seen:
        print("no files found next to the case file or in /input")


# ------------------------------------------------------------------------------------------------ prepare
def cmd_prepare(a):
    os.makedirs(a.work, exist_ok=True)
    path, case = discover_input(a)
    blocks, meta = U.load_source(path, a.work, a)
    units, sections, merged = U.build_units(blocks, a)
    if not units:
        raise SystemExit("no readable text found in the input")
    body = " ".join(u["text"] for u in units if u["type"] in ("paragraph", "abstract"))
    lang = a.lang if a.lang != "auto" else nlib.detect_lang(body)
    cues = U.compute_cues(units, sections)
    source = srcmeta.extract(path, blocks, units, meta)
    refs = srcmeta.parse_references(units)
    abbrevs = K.find_abbreviations(units)
    meta.update({"lang": lang, "n_units": len(units), "n_sections": len(sections), "continuations_merged": merged, "version": VERSION, "input_path": path,
                 "task": (find_key(case, ["task", "instruction", "prompt", "question", "description"]) if case else None)})
    jsave(os.path.join(a.work, "units.json"), {"meta": meta, "units": units, "sections": sections, "cues": cues, "source": source, "refs": refs, "abbrevs": abbrevs})
    if not os.path.isfile(os.path.join(a.work, "items.json")):
        save_items(a.work, {"entities": {}, "edges": {}})
    nuse = [u for u in units if not u["excluded"]]
    print(json.dumps({"ok": True, "work": a.work, "file": meta["file"], "format": meta["format"], "lang": lang, "pages": meta.get("pages"), "units": len(units), "citable_units": len(nuse), "sections": len(sections),
                      "words": sum(u["words"] for u in nuse), "references_parsed": len(refs), "abbreviations": len(abbrevs), "parser_status": meta.get("parser_status"),
                      "source_found": {k: (v["value"] if isinstance(v.get("value"), (str, int)) else "ok") for k, v in source.items() if isinstance(v, dict) and "value" in v}, "source_missing": source["missing"]}, ensure_ascii=False))
    if abbrevs:
        print("abbreviations defined in the paper: " + "; ".join("%s = %s" % (x["short"], x["long"]) for x in abbrevs[:12]))
    for w in meta.get("parser_warnings", [])[:3]:
        print("WARNING (parser): " + w)
    if meta.get("unparsed"):
        print("WARNING: parts of the file could not be read (%s): report them as not processed." % json.dumps(meta["unparsed"][:3]))
    if meta.get("task"):
        print("TASK (from the case file): " + str(meta["task"])[:600])
    print("Next: `outline`, `candidates`, `atoms W <anchors>` (decomposition hints), write entities and edges, `ingest`, then `add W --graph G`.")


# ------------------------------------------------------------------------------------------------ ingest
def next_edge_id(edges):
    n = 1
    while "X%d" % n in edges:
        n += 1
    return "X%d" % n


def resolve_label(items, label):
    k = K.norm_key(label)
    if k in items["entities"]:
        return k
    for ek, e in items["entities"].items():
        if k in {K.norm_key(x) for x in re.split(r"[;,|]", e.get("aliases_raw", "") or "") if x.strip()} | {K.norm_key(x) for x in e.get("aliases", [])}:
            return ek
    return None


def revalidate_all(d, items, bm):
    """entities first, then edges (edges need the final entity types)"""
    refs = d.get("refs", [])
    for ek, e in items["entities"].items():
        issues, ver = K.validate_entity(d, e, refs)
        e["issues"], e["verification"], e["status_check"] = issues, ver, K.status_of(issues)
        e["aliases"] = ver.get("aliases", [])
    types = {}
    for ek, e in items["entities"].items():
        types[ek] = canon = K.canon_type(e["type"]) or "Concept"
        for al in e["aliases"]:
            types[K.norm_key(al)] = canon
    alle = list(items["edges"].values())
    for eid, e in items["edges"].items():
        issues, ver = K.validate_edge(d, bm, e, [x for x in alle if x["id"] != eid], refs, types)
        for side, lab in (("s", e.get("s")), ("o", e.get("o"))):
            ek = resolve_label(items, lab or "")
            if not ek:
                issues.append(K.sev("endpoint_unknown", "error", "%s '%s' is not a declared entity (declare it or give %s_type)" % (side, lab, side)))
            elif items["entities"][ek]["status_check"] == "error":
                issues.append(K.sev("endpoint_failed", "error", "%s '%s' failed verification: %s" % (side, lab, "; ".join(i["kind"] for i in items["entities"][ek]["issues"] if i["severity"] == "error"))))
        e["issues"], e["verification"], e["status_check"] = issues, ver, K.status_of(issues)


def cmd_ingest(a):
    d, _ = load(a.work)
    items = load_items(a.work)
    bm = index(d)
    text = sys.stdin.read() if (not a.file or a.file == "-") else open(a.file, encoding="utf-8").read()
    recs = K.parse_jsonl(text) if text.lstrip().startswith("{") else K.parse_blocks(text)
    if not recs:
        raise SystemExit("no items found: start each with '=== entity' or '=== edge' (see SKILL.md)")
    touched_e, touched_x, lines, auto = set(), set(), [], []
    for r in recs:
        if r["_kind"] == "entity":
            typ = K.canon_type(r.get("type"))
            name = (r.get("name") or "").strip()
            if not name:
                lines.append("entity block without name ignored")
                continue
            key = K.norm_key(name)
            items["entities"][key] = {"name": name, "type": typ or r.get("type") or "", "type_source": "declared", "aliases_declared": r.get("aliases", ""), "aliases": [], "surface": r.get("surface") or [], "ev": (r.get("ev") or "").strip(),
                                      "definition": (r.get("definition") or "").strip() or None, "role": r.get("role", ""), "note": r.get("note", ""), "auto": False}
            items["entities"][key]["aliases_raw"] = r.get("aliases", "")
            touched_e.add(key)
        else:
            eid = (r.get("id") or "").strip() or None
            rec = {"text": (r.get("text") or "").strip(), "s": (r.get("s") or "").strip(), "p": (r.get("p") or "").strip(), "o": (r.get("o") or "").strip(), "cond": (r.get("cond") or "").strip(), "ev": str(r.get("ev") or "").strip(),
                   "quote": C.split_quotes(r.get("quote")), "evtype": (r.get("evtype") or "").lower(), "modality": (r.get("modality") or "").lower(), "polarity": (r.get("polarity") or "").lower(), "origin": (r.get("origin") or "").strip(),
                   "conf": (r.get("conf") or "").lower(), "value": r.get("value", ""), "unit": r.get("unit", ""), "note": r.get("note", ""), "status": (r.get("status") or "reported").lower(), "s_type": r.get("s_type", ""), "o_type": r.get("o_type", ""),
                   "tags": r.get("tags", ""), "derived": r.get("derived", ""), "searched": r.get("searched", ""), "type": "finding"}
            if not eid:
                tk, to = vocab.resolve_relation(rec["p"])[0], None
                for k2, v2 in items["edges"].items():
                    if k2 not in touched_x and K.norm_key(v2["s"]) == K.norm_key(rec["s"]) and K.norm_key(v2["o"]) == K.norm_key(rec["o"]) and vocab.resolve_relation(v2["p"])[0] == tk and (v2.get("polarity") or "positive") == (rec["polarity"] or "positive") and K.norm_key(v2.get("cond", "")) == K.norm_key(rec["cond"]):
                        eid = k2
                        lines.append("%s replaced the earlier version (same subject / relation / object / polarity / conditions)" % k2)
                        break
            eid = eid or next_edge_id(items["edges"])
            rec["id"] = eid
            items["edges"][eid] = rec
            touched_x.add(eid)
    # endpoints without an entity block become entities (type: declared on the edge, else guessed - and reported)
    for eid in sorted(touched_x):
        e = items["edges"][eid]
        for side in ("s", "o"):
            lab = e[side]
            if not lab or resolve_label(items, lab):
                continue
            typ = K.canon_type(e.get(side + "_type"))
            src_ = "declared on the edge" if typ else "guessed from the name"
            typ = typ or vocab.guess_type(lab)
            items["entities"][K.norm_key(lab)] = {"name": lab, "type": typ, "type_source": src_, "aliases_declared": "", "aliases": [], "surface": [lab], "ev": e["ev"], "definition": None, "role": "", "note": "", "auto": True}
            touched_e.add(K.norm_key(lab))
            auto.append("%s (%s, %s)" % (lab, typ, src_))
    revalidate_all(d, items, bm)
    save_items(a.work, items)
    n = Counter()
    for k in touched_e:
        n["entity_" + items["entities"][k]["status_check"]] += 1
    for k in touched_x:
        n["edge_" + items["edges"][k]["status_check"]] += 1
    for k in sorted(touched_e):
        e = items["entities"][k]
        for iss in e["issues"]:
            if iss["severity"] == "error" or a.verbose:
                lines.append("entity '%s' %s %s: %s" % (e["name"], iss["severity"].upper(), iss["kind"], iss["detail"]))
    for k in sorted(touched_x, key=lambda x: int(re.sub(r"\D", "", x) or 0)):
        e = items["edges"][k]
        for iss in e["issues"]:
            if iss["severity"] == "error" or a.verbose:
                lines.append("%s %s %s: %s" % (k, iss["severity"].upper(), iss["kind"], iss["detail"]))
    acc_e = sum(1 for e in items["entities"].values() if e["status_check"] != "error")
    acc_x = sum(1 for e in items["edges"].values() if e["status_check"] != "error")
    print("stored %d entities (ok %d | warn %d | ERROR %d), %d edges (ok %d | warn %d | ERROR %d) | accepted in total: %d entities, %d edges" % (
        len(touched_e), n["entity_ok"], n["entity_warn"], n["entity_error"], len(touched_x), n["edge_ok"], n["edge_warn"], n["edge_error"], acc_e, acc_x))
    if auto:
        print("entities created from edge endpoints: " + "; ".join(auto[:12]) + ("  <- check the guessed types (declare them with `=== entity`)" if any("guessed" in x for x in auto) else ""))
    print("edge ids: " + " ".join("%s%s" % (k, "*" if items["edges"][k]["status_check"] == "error" else "") for k in sorted(touched_x, key=lambda x: int(re.sub(r"\D", "", x) or 0))) + "   (* = failing; resubmit with id=<id>)")
    for ln in lines[:40]:
        print("  " + ln)
    sys.exit(2 if (n["entity_error"] or n["edge_error"]) else 0)


# ------------------------------------------------------------------------------------------------ next / check / drop
def summary(work):
    d, edges = load(work)
    items = load_items(work)
    ents = items["entities"]
    cand = []
    secs = U.sec_of(d)
    cov = set()
    byu = {u["id"]: u for u in d["units"]}
    for e in edges.values():
        if e["status_check"] != "error":
            for uid, s1, s2 in U.parse_anchors(e.get("ev", ""))[0]:
                if uid in byu:
                    cov.update((uid, k) for k in (range(s1, (s2 or s1) + 1) if s1 else range(1, len(byu[uid]["sentences"]) + 1)))
    for u in d["units"]:
        if u["excluded"] or u["type"] in ("heading", "table", "formula", "title") or (u["type"] == "front" and u["section"] == "§front"):
            continue
        for i, s in enumerate(u["sentences"], 1):
            sc, kinds = sentence_score(u, i, s, secs)
            if sc >= 2.5 and (u["id"], i) not in cov and not restated(d, edges, s):
                cand.append((sc, "%s.%d" % (u["id"], i), s))
    cand.sort(key=lambda x: -x[0])
    kinds = Counter(i["kind"] for x in list(ents.values()) + list(edges.values()) for i in x["issues"])
    return {"entities": len(ents), "entity_errors": [e["name"] for e in ents.values() if e["status_check"] == "error"], "edges": len(edges), "edge_errors": [k for k, e in edges.items() if e["status_check"] == "error"],
            "guessed_types": [e["name"] for e in ents.values() if "guessed" in e.get("type_source", "")], "types": dict(Counter(e["type"] for e in ents.values() if e["status_check"] != "error")),
            "relations": dict(Counter(e["verification"]["relation"] for e in edges.values() if e["status_check"] != "error")), "strength": dict(Counter(e["verification"]["strength"] for e in edges.values() if e["status_check"] != "error")),
            "issue_kinds": dict(kinds), "uncovered": ["%s %s" % (x[1], x[2][:140]) for x in cand[:10]], "n_uncovered": len(cand), "abbreviations": len(d.get("abbrevs", []))}


def cmd_next(a):
    s = summary(a.work)
    d, edges = load(a.work)
    items = load_items(a.work)
    print("entities: %d (%s) | edges: %d | strength %s | relations %s" % (s["entities"], s["types"], s["edges"], s["strength"], s["relations"]))
    for k in s["entity_errors"]:
        e = next(x for x in items["entities"].values() if x["name"] == k)
        print("FIX entity '%s': %s" % (k, "; ".join(i["kind"] + ": " + i["detail"][:150] for i in e["issues"] if i["severity"] == "error")))
    for k in s["edge_errors"]:
        print("FIX %s: %s" % (k, "; ".join(i["kind"] + ": " + i["detail"][:150] for i in edges[k]["issues"] if i["severity"] == "error")))
    if s["guessed_types"]:
        print("CHECK entity types guessed from the name (declare with `=== entity`): " + ", ".join(s["guessed_types"][:10]))
    if s["edges"] == 0:
        print("TODO write edges: `candidates W` lists key sentences, `draft W E104.1` gives ready-to-edit blocks.")
    if s["n_uncovered"]:
        print("TODO %d uncovered key sentence(s), e.g.:" % s["n_uncovered"])
        for x in s["uncovered"][:5]:
            print("  " + x)
    if not s["entity_errors"] and not s["edge_errors"] and s["edges"]:
        print("Nothing blocking. `add W --graph G` merges this paper into the graph.")


def cmd_check(a):
    s = summary(a.work)
    print(json.dumps(s, ensure_ascii=False, indent=1))
    d, edges = load(a.work)
    items = load_items(a.work)
    for k, e in items["entities"].items():
        for i in e["issues"]:
            if a.all or i["severity"] == "error" or e["status_check"] == "warn":
                print("entity '%s' %s %s: %s" % (e["name"], i["severity"].upper(), i["kind"], i["detail"][:240]))
    for k, e in edges.items():
        for i in e["issues"]:
            if a.all or i["severity"] == "error" or e["status_check"] == "warn":
                print("%s %s %s: %s" % (k, i["severity"].upper(), i["kind"], i["detail"][:240]))
    sys.exit(2 if (s["entity_errors"] or s["edge_errors"]) else 0)


def cmd_drop(a):
    items = load_items(a.work)
    for k in a.ids:
        if items["edges"].pop(k, None):
            print("dropped edge " + k)
        elif items["entities"].pop(K.norm_key(k), None):
            print("dropped entity " + k)
        else:
            print("nothing named " + k)
    save_items(a.work, items)


# ------------------------------------------------------------------------------------------------ graph commands
def cmd_add(a):
    d, edges = load(a.work)
    items = load_items(a.work)
    if not items["edges"] and not items["entities"]:
        raise SystemExit("nothing to add: ingest entities / edges first")
    if any(e["status_check"] == "error" for e in items["entities"].values()) or any(e["status_check"] == "error" for e in edges.values()):
        print("NOTE: failing items are skipped (see `next %s`)" % a.work)
    rep = S.add_paper(a.graph, a.work, items, d, None)
    print("paper %s %s%s" % (rep["paper"], rep["title"] or "(no title found)", " (re-added: its earlier contribution was replaced; node ids unchanged)" if rep["replaced"] else ""))
    print("nodes: %d new, %d merged into existing | edges: %d new, %d extended with more evidence | skipped: %d" % (len(rep["new_nodes"]), len(rep["merged"]), len(rep["new_edges"]), len(rep["extended_edges"]), len(rep["skipped"])))
    for m in rep["merged"]:
        if m["into"] != m.get("self"):
            print("  MERGED '%s' -> %s '%s' [%s] %s" % (m["entity"], m["into"], m["name"], m["reason"], m["detail"][:160]))
    for f in rep["flags"]:
        print("  FLAG %s: %s" % (f["kind"], f["detail"][:200]))
    for c in rep["candidates"]:
        print("  CANDIDATE (not merged) %s ~ %s (%s): decide with `merge-nodes` or `keep-separate`" % (c["names"][0], c["names"][1], c["why"]))
    for c in rep["conflicts"]:
        print("  CONFLICT %s: %s" % (c["kind"], c["detail"][:220]))
    for s_ in rep["skipped"][:6]:
        print("  SKIPPED %s" % json.dumps(s_, ensure_ascii=False)[:160])
    sys.exit(0)


def cmd_align(a):
    g = S.load(a.graph)
    byn = g["nodes"]
    print("graph %s: %d nodes, %d edges, %d papers" % (a.graph, len(byn), len(g["edges"]), len(g["papers"])))
    print("\nMERGE CANDIDATES (similar, NOT merged: %d)" % len(g["candidates"]))
    for c in g["candidates"]:
        na, nb = byn[c["new"]], byn[c["existing"]]
        print("  %s '%s' [%s, %s]  ~  %s '%s' [%s, %s]  score %.2f (%s)" % (na["id"], na["name"], na["type"], ",".join(na["papers"]), nb["id"], nb["name"], nb["type"], ",".join(nb["papers"]), c["score"], c["why"]))
        for n in (na, nb):
            if n["mentions"]:
                m = n["mentions"][0]
                print("      %s first mention %s %s p%s: '%s'%s" % (n["id"], m["paper"], m["unit"], m["page"], m["text"], ("; abbreviations: " + ", ".join("%s=%s" % (x["short"], x["long"]) for x in n["abbrevs"])) if n["abbrevs"] else ""))
    if g["candidates"]:
        print("  decide: kgb.py merge-nodes G KEEP_ID OTHER_ID --reason '...'   or   kgb.py keep-separate G ID1 ID2 --reason '...'")
    shared = [n for n in byn.values() if len(n["papers"]) > 1]
    print("\nMERGED ACROSS PAPERS (%d nodes occur in more than one paper)" % len(shared))
    for n in shared[:25]:
        print("  %s '%s' [%s] aliases: %s | papers %s" % (n["id"], n["name"], n["type"], " | ".join(n["aliases"]) or "-", ",".join(n["papers"])))
    homs = defaultdict(set)
    for n in byn.values():
        for s_ in [n["name"]] + n["aliases"] + [x["short"] for x in n["abbrevs"]]:
            homs[K.squash_key(s_)].add(n["id"])
    print("\nHOMONYMS / SAME NAME KEPT APART")
    any_h = False
    for k, ids in homs.items():
        if len(ids) > 1:
            any_h = True
            print("  '%s': %s" % (k, "; ".join("%s '%s' %s (%s)" % (i, byn[i]["name"], byn[i]["type"], ",".join(byn[i]["papers"])) for i in sorted(ids))))
    if not any_h:
        print("  none")
    print("\nDECISIONS: %d manual merge(s), %d keep-separate; redirects: %d" % (len(g["decisions"]["merges"]), len(g["decisions"]["keep_separate"]), len(g["redirects"])))
    print("CONFLICTS (%d)" % len(g["conflicts"]))
    for c in g["conflicts"]:
        print("  %s: %s" % (c["kind"], c["detail"][:220]))


def cmd_merge_nodes(a):
    S.merge_nodes(a.graph, a.keep, a.other, a.reason)


def cmd_keep_separate(a):
    S.keep_separate(a.graph, a.a, a.b, a.reason)


def cmd_query(a):
    g = S.load(a.graph)
    k, args = a.kind, a.args
    ms = a.min_strength
    if k == "node":
        r = Q.q_node(g, " ".join(args), ms)
    elif k == "neighbors":
        r = Q.q_neighbors(g, " ".join(args), a.rel, a.direction, a.depth, ms)
    elif k == "path":
        if len(args) != 2:
            raise SystemExit("path needs two node names: query G path 'A' 'B'")
        r = Q.q_path(g, args[0], args[1], a.max_len, ms)
    elif k == "between":
        if len(args) != 2:
            raise SystemExit("between needs two node names")
        r = Q.q_between(g, args[0], args[1], ms)
    elif k == "edges":
        r = Q.q_edges(g, a.rel, a.s, a.o, a.polarity, a.on, ms)
    elif k == "type":
        r = Q.q_type(g, " ".join(args))
    elif k == "provenance":
        r = Q.q_provenance(g, " ".join(args))
    elif k == "undetermined":
        r = Q.q_undetermined(g)
    else:
        raise SystemExit("unknown query kind %s" % k)
    qs = jload(os.path.join(a.graph, "queries.json"), [])
    qs = [x for x in qs if x["query"] != r["query"]] + [r]
    jsave(os.path.join(a.graph, "queries.json"), qs)
    if a.format == "json":
        print(json.dumps(r, ensure_ascii=False, indent=1))
    elif a.format == "mermaid":
        print(Q.to_mermaid(r["subgraph"]))
    else:
        print(Q.render_md(r))
    if a.save:
        open(a.save, "w", encoding="utf-8").write(Q.to_mermaid(r["subgraph"]) if a.save.endswith(".mmd") else json.dumps(r, ensure_ascii=False, indent=1))


def cmd_validate(a):
    g = S.load(a.graph)
    v = X.validate(a.graph, g)
    print(json.dumps(v, ensure_ascii=False))
    sys.exit(0 if v["ok"] else 2)


def cmd_status(a):
    if os.path.isfile(os.path.join(a.target, "graph.json")):
        g = S.load(a.target)
        print(json.dumps({"papers": len(g["papers"]), "nodes": len(g["nodes"]), "edges": len(g["edges"]), "candidates": len(g["candidates"]), "conflicts": len(g["conflicts"]),
                          "strength": dict(Counter(e["strength"] for e in g["edges"].values()))}, ensure_ascii=False))
    else:
        print(json.dumps(summary(a.target), ensure_ascii=False, indent=1))


# ------------------------------------------------------------------------------------------------ export
def contract_fields(case):
    oc = find_key(case, ["output_contract", "outputContract", "output_schema", "outputs"]) if case else None
    fields = []

    def add(x):
        if isinstance(x, str) and x not in fields:
            fields.append(x)
    if isinstance(oc, list):
        for it in oc:
            add(it if isinstance(it, str) else (it.get("name") or it.get("field") or it.get("key")) if isinstance(it, dict) else None)
    elif isinstance(oc, dict):
        inner = oc.get("fields") or oc.get("required") or oc.get("properties") or oc.get("required_fields")
        if isinstance(inner, list):
            for it in inner:
                add(it if isinstance(it, str) else (it.get("name") or it.get("field") or it.get("key")) if isinstance(it, dict) else None)
        elif isinstance(inner, dict):
            for k in inner:
                add(k)
        else:
            for k in oc:
                if k not in ("type", "description", "title", "version", "schema", "$schema", "additionalProperties"):
                    add(k)
    return fields


def derive_field(name, ctx):
    n = name.lower()
    g = ctx["g"]
    if n in ("status", "run_status", "state", "outcome"):
        return True, ctx["status"]
    if n in ("sources", "source", "papers", "input", "inputs", "input_id", "input_files", "literature", "documents"):
        return True, list(g["papers"].values())
    if n in ("nodes", "entities", "entity_list", "vertices"):
        return True, list(g["nodes"].values())
    if n in ("edges", "relations", "relationships", "triples", "links", "relation_list"):
        return True, [Q.edge_view(g, e, 4) for e in g["edges"].values()]
    if n in ("graph", "knowledge_graph", "kg", "main_result", "result", "answer"):
        return True, {"nodes": list(g["nodes"].values()), "edges": [Q.edge_view(g, e, 4) for e in g["edges"].values()], "papers": g["papers"]}
    if n in ("evidence", "evidence_links", "provenance", "evidence_map", "locations", "sources_of_edges"):
        return True, list(X.evidence_rows(g))
    if n in ("queries", "query_results", "query", "query_answers"):
        return True, ctx["queries"]
    if n in ("alignment", "entity_alignment", "merges", "merge_decisions", "normalization", "alias_merges"):
        return True, {"merged_across_papers": [{"id": x["id"], "name": x["name"], "aliases": x["aliases"], "papers": x["papers"], "abbreviations": x["abbrevs"]} for x in g["nodes"].values() if len(x["papers"]) > 1],
                      "candidates_not_merged": g["candidates"], "manual_decisions": g["decisions"], "redirects": g["redirects"]}
    if n in ("conflicts", "contradictions", "conflicting_relations"):
        return True, g["conflicts"]
    if n in ("uncertainty", "uncertainties", "caveats", "risks", "unresolved", "uncertain_items", "limitations", "undetermined"):
        return True, ctx["uncertainty"]
    if n in ("change_records", "changes", "change_log", "modifications", "updates", "incremental_updates"):
        return True, ctx["changes"]
    if n in ("verification", "checks", "qa", "validation", "quality", "self_check"):
        return True, ctx["validation"]
    if n in ("human_review", "needs_review", "review_items", "todo", "manual_review"):
        return True, ctx["review"]
    if n in ("summary", "overview", "report"):
        return True, ctx["summary_text"]
    if n in ("files", "output_files", "artifacts", "outputs_files"):
        return True, ctx["files"]
    if n in ("entity_types", "node_types"):
        return True, dict(Counter(x["type"] for x in g["nodes"].values()))
    if n in ("relation_types", "edge_types"):
        return True, dict(Counter(e["p"] for e in g["edges"].values()))
    return False, None


def cmd_export(a):
    g = S.load(a.graph)
    out = a.out
    os.makedirs(out, exist_ok=True)
    val = X.validate(a.graph, g)
    queries = jload(os.path.join(a.graph, "queries.json"), [])
    changes = [json.loads(l) for l in open(os.path.join(a.graph, "changes.jsonl"), encoding="utf-8") if l.strip()] if os.path.isfile(os.path.join(a.graph, "changes.jsonl")) else []
    jsave(os.path.join(out, "kg.json"), {"schema": SCHEMA, "tool_version": VERSION, **g})
    for fn, rows in (("nodes.csv", X.nodes_rows(g)), ("edges.csv", X.edges_rows(g)), ("evidence.csv", X.evidence_rows(g))):
        open(os.path.join(out, fn), "w", encoding="utf-8", newline="").write(X.csv_text(rows))
    open(os.path.join(out, "graph.graphml"), "w", encoding="utf-8").write(X.graphml(g))
    open(os.path.join(out, "graph.cypher"), "w", encoding="utf-8").write(X.cypher(g))
    top = sorted(g["edges"].values(), key=lambda e: (-Q.RANK[e["strength"]], -len(e["papers"])))[:a.max_mermaid]
    open(os.path.join(out, "graph.mmd"), "w", encoding="utf-8").write(Q.to_mermaid(Q.subgraph(g, top)) + "\n")
    jsave(os.path.join(out, "queries.json"), queries)
    with open(os.path.join(out, "changes.jsonl"), "w", encoding="utf-8") as fh:
        for c in changes:
            fh.write(json.dumps(c, ensure_ascii=False) + "\n")
    open(os.path.join(out, "graph_report.md"), "w", encoding="utf-8").write(X.report_md(a.graph, g, val, queries, changes))
    files = ["kg.json", "nodes.csv", "edges.csv", "evidence.csv", "graph.graphml", "graph.cypher", "graph.mmd", "queries.json", "changes.jsonl", "graph_report.md"]
    unc = []
    for u in Q.undetermined_for(g, list(g["edges"].values()))[:40]:
        unc.append({"kind": "edge_" + ("conflicting" if any("conflicting" in w for w in u["why"]) else "weak_or_conditional"), "edge": u["edge"], "detail": u["label"] + ": " + "; ".join(u["why"])[:200]})
    for c in g["candidates"]:
        unc.append({"kind": "merge_candidate_undecided", "detail": "%s ~ %s (%s)" % (c["names"][0], c["names"][1], c["why"])})
    for c in g["conflicts"]:
        unc.append({"kind": c["kind"], "detail": c["detail"][:220]})
    for pid, p in g["papers"].items():
        if p.get("source_missing"):
            unc.append({"kind": "source_metadata_missing", "paper": pid, "detail": ", ".join(p["source_missing"])})
    if len(queries) < 3:
        unc.append({"kind": "fewer_than_3_queries", "detail": "%d stored query result(s): run the queries the task asks for with `query`" % len(queries)})
    for e in val["errors"]:
        unc.append({"kind": "integrity_error", "detail": e})
    ok = bool(g["nodes"]) and bool(g["edges"]) and val["ok"]
    status = "success" if ok and not [u for u in unc if u["kind"] in ("integrity_error",)] else ("partial" if g["nodes"] else "failed")
    summary_text = "Knowledge graph from %d paper(s): %d nodes (%s), %d edges (%s); %d node(s) shared by several papers, %d merge candidate(s), %d conflict(s); integrity check %s." % (
        len(g["papers"]), len(g["nodes"]), ", ".join("%s %d" % kv for kv in Counter(n["type"] for n in g["nodes"].values()).most_common(4)), len(g["edges"]), ", ".join("%s %d" % kv for kv in Counter(e["p"] for e in g["edges"].values()).most_common(4)),
        sum(1 for n in g["nodes"].values() if len(n["papers"]) > 1), len(g["candidates"]), len(g["conflicts"]), "OK" if val["ok"] else "FAILED")
    review = [{"edge": e["id"], "strength": e["strength"], "why": "verify direction/conditions"} for e in g["edges"].values() if e["strength"] != "strong"][:60]
    ctx = {"g": g, "status": status, "queries": queries, "uncertainty": unc, "changes": changes, "validation": val, "review": review, "files": files, "summary_text": summary_text}
    case = jload(a.case) if a.case and os.path.isfile(a.case) else None
    fields = contract_fields(case)
    answers = jload(a.answers, {}) if a.answers else {}
    cid = (find_key(case, ["case_id", "caseId"]) or find_key(case, ["id"])) if case else None
    result = {"case_id": cid}
    unfilled = []
    for fld in fields:
        if fld == "case_id":
            continue
        if fld in answers:
            result[fld] = answers[fld]
            continue
        okf, v = derive_field(fld, ctx)
        result[fld] = v if okf else None
        if not okf:
            unfilled.append(fld)
    for nm in ("status", "sources", "uncertainty", "change_records", "nodes", "edges", "queries", "alignment", "conflicts", "verification", "human_review", "files"):
        if nm not in result:
            result[nm] = answers.get(nm, derive_field(nm, ctx)[1])
    for k2, v2 in answers.items():
        result.setdefault(k2, v2)
    if case is not None and cid is None:
        unfilled.append("case_id")
    result["_meta"] = {"generator": "paper-kg-builder/kgb.py %s" % VERSION, "contract_fields": fields, "unfilled_fields": unfilled, "contract_found": bool(fields), "files": files}
    jsave(os.path.join(out, "result.json"), result)
    print(json.dumps({"written": out, "status": status, "papers": len(g["papers"]), "nodes": len(g["nodes"]), "edges": len(g["edges"]), "queries": len(queries), "integrity_ok": val["ok"], "candidates": len(g["candidates"]),
                      "conflicts": len(g["conflicts"]), "unfilled_contract_fields": unfilled, "contract_found": bool(fields)}, ensure_ascii=False))
    if not val["ok"]:
        print("INTEGRITY errors: " + "; ".join(val["errors"][:3]))
    if unfilled:
        print("UNFILLED contract fields (put them in answers.json and re-run export --answers): " + ", ".join(unfilled))
    if not fields and a.case:
        print("WARNING: no output_contract found in the case file: read /input/case.json and task.md and add the fields by hand via --answers")
    sys.exit(0 if ((not unfilled and fields) or not a.case) else 2)


# ------------------------------------------------------------------------------------------------ main
def main(argv=None):
    ap = argparse.ArgumentParser(prog="kgb.py", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)

    def P(name, fn, *args):
        p = sub.add_parser(name)
        p.set_defaults(fn=fn)
        return p
    p = P("prepare", cmd_prepare)
    p.add_argument("input", nargs="?")
    p.add_argument("--work", required=True)
    p.add_argument("--case")
    p.add_argument("--pages")
    p.add_argument("--lang", default="auto")
    p.add_argument("--ocr", default=None)
    p.add_argument("--budget", type=int, default=900)
    p = P("inputs", cmd_inputs)
    p.add_argument("--case")
    p = P("outline", lambda a: cmd_outline(argparse.Namespace(work=a.work)))
    p.add_argument("work")
    p = P("read", cmd_read)
    p.add_argument("work")
    p.add_argument("--sec")
    p.add_argument("--ids")
    p.add_argument("--page", type=int)
    p.add_argument("--sentences", action="store_true")
    p.add_argument("--max-words", type=int, default=1500)
    p = P("find", cmd_find)
    p.add_argument("work")
    p.add_argument("query")
    p.add_argument("-k", type=int, default=5)
    p = P("candidates", cmd_candidates)
    p.add_argument("work")
    p.add_argument("--top", type=int, default=25)
    p.add_argument("--min-score", type=float, default=None)
    p = P("atoms", cmd_atoms)
    p.add_argument("work")
    p.add_argument("anchors", nargs="*")
    p.add_argument("--sec")
    p.add_argument("--max", type=int, default=12)
    p = P("meta", cmd_meta)
    p.add_argument("work")
    p.add_argument("--crossref", action="store_true")
    p.add_argument("--set", action="append")
    p = P("ingest", cmd_ingest)
    p.add_argument("work")
    p.add_argument("file", nargs="?")
    p.add_argument("-v", "--verbose", action="store_true")
    p = P("next", cmd_next)
    p.add_argument("work")
    p = P("check", cmd_check)
    p.add_argument("work")
    p.add_argument("--all", action="store_true")
    p = P("drop", cmd_drop)
    p.add_argument("work")
    p.add_argument("ids", nargs="+")
    p = P("add", cmd_add)
    p.add_argument("work")
    p.add_argument("--graph", required=True)
    p = P("align", cmd_align)
    p.add_argument("graph")
    p = P("merge-nodes", cmd_merge_nodes)
    p.add_argument("graph")
    p.add_argument("keep")
    p.add_argument("other")
    p.add_argument("--reason", required=True)
    p = P("keep-separate", cmd_keep_separate)
    p.add_argument("graph")
    p.add_argument("a")
    p.add_argument("b")
    p.add_argument("--reason", required=True)
    p = P("query", cmd_query)
    p.add_argument("graph")
    p.add_argument("kind")
    p.add_argument("args", nargs="*")
    p.add_argument("--rel")
    p.add_argument("--s")
    p.add_argument("--o")
    p.add_argument("--on")
    p.add_argument("--polarity")
    p.add_argument("--direction", default="both", choices=["both", "in", "out"])
    p.add_argument("--depth", type=int, default=1)
    p.add_argument("--max-len", dest="max_len", type=int, default=4)
    p.add_argument("--min-strength", dest="min_strength", default="speculative", choices=["strong", "moderate", "weak", "speculative"])
    p.add_argument("--format", default="md", choices=["md", "json", "mermaid"])
    p.add_argument("--save")
    p = P("export", cmd_export)
    p.add_argument("graph")
    p.add_argument("--out", required=True)
    p.add_argument("--case")
    p.add_argument("--answers")
    p.add_argument("--max-mermaid", dest="max_mermaid", type=int, default=40)
    p = P("validate", cmd_validate)
    p.add_argument("graph")
    p = P("status", cmd_status)
    p.add_argument("target")
    a = ap.parse_args(argv)
    a.fn(a)


if __name__ == "__main__":
    main()
