#!/usr/bin/env python3
"""kgitems.py - entities and edges extracted from ONE paper: parsing, abbreviation detection, verification.

An entity must be a thing the paper itself names: its surface form has to occur in the anchored text (never a concept supplied from common knowledge).
An edge is a claim (subject - relation - object + conditions) bound to evidence; it is verified with the same checks as the nanopublication claims
(verbatim quote, numbers, entities in the evidence, relation direction / wording, atomicity, scope, hedge, negation, attribution, minimal evidence) plus
type signatures and a co-occurrence guard. Strength of evidence is computed, never declared.
"""
from __future__ import annotations

import re
from collections import Counter

import claims as C
import nlib
import units as U
import vocab

HEAD_ENT = ("entity", "node")
HEAD_EDGE = ("edge", "relation", "rel", "link", "triple", "claim")
EKEYS = dict(C.KEYS)
EKEYS.update({"name": "name", "label": "name", "surface": "surface", "mention": "surface", "aliases": "aliases", "alias": "aliases", "also": "aliases", "definition": "definition", "role": "role",
              "s_type": "s_type", "subject_type": "s_type", "o_type": "o_type", "object_type": "o_type", "entity_type": "type", "kind": "type", "type": "type", "acronym": "aliases"})
STRENGTHS = ("strong", "moderate", "weak", "speculative")


def norm_key(name):
    """canonical comparison key: case, accents, punctuation, hyphens, articles, simple plural"""
    s = (name or "").strip().lower()
    s = re.sub(r"[‐-―_/]", " ", s)
    s = re.sub(r"\([^)]*\)", " ", s) if re.search(r"[a-z]{3,}\s*\(", s) else s
    s = re.sub(r"[^\w\s.+#]", " ", s)
    s = re.sub(r"\b(?:the|a|an)\b", " ", s)
    toks = [t for t in s.split() if t]
    toks = [t[:-1] if len(t) > 3 and t.endswith("s") and not t.endswith(("ss", "us", "is")) else t for t in toks]
    return " ".join(toks)


def squash_key(name):
    return norm_key(name).replace(" ", "")


def is_acronym(s):
    s = (s or "").strip()
    return bool(re.fullmatch(r"[A-Z][A-Za-z0-9+-]{1,9}", s)) and sum(c.isupper() for c in s) >= 2


# ------------------------------------------------------------------------------------------------ parsing
def parse_blocks(text):
    recs, cur, key = [], None, None
    for ln in text.splitlines():
        s = ln.rstrip()
        if re.match(r"^\s*```\w*\s*$", s):
            continue
        m = re.match(r"^\s*[#=*]{2,}\s*([a-z_]+)\b(.*?)[*=#]*\s*$", s, re.I)
        if m and m.group(1).lower() in HEAD_ENT + HEAD_EDGE:
            cur = {"_kind": "entity" if m.group(1).lower() in HEAD_ENT else "edge", "attrs": {}, "fields": {}}
            for kv in re.findall(r"([a-z_]+)=((?:\"[^\"]*\")|\S+)", m.group(2)):
                cur["attrs"][EKEYS.get(kv[0], kv[0])] = kv[1].strip('"')
            recs.append(cur)
            key = None
            continue
        if cur is None:
            continue
        mk = re.match(r"^\s*(?:[-*]\s*)?([A-Za-z_]+)\s*[:：]\s*(.*)$", s)
        if mk and mk.group(1).lower() in EKEYS:
            key = EKEYS[mk.group(1).lower()]
            cur["fields"].setdefault(key, [])
            if mk.group(2).strip():
                cur["fields"][key].append(mk.group(2).strip())
            continue
        if key and s.strip():
            cur["fields"][key].append(s.strip())
    out = []
    for r in recs:
        f = {k: (" ".join(v) if k not in ("quote", "surface") else v) for k, v in r["fields"].items()}
        f.update({k: v for k, v in r["attrs"].items() if k not in f})
        f["_kind"] = r["_kind"]
        out.append(f)
    return out


def parse_jsonl(text):
    import json
    out = []
    for ln in text.splitlines():
        ln = ln.strip()
        if not ln.startswith("{"):
            continue
        try:
            o = json.loads(ln)
        except ValueError:
            continue
        kind = "entity" if (o.get("kind") in HEAD_ENT or ("name" in o and "p" not in o and "relation" not in o)) else "edge"
        r = {EKEYS.get(k, k): v for k, v in o.items() if k != "kind"}
        if kind == "entity" and o.get("kind") in ENTITY_KINDS:
            r["type"] = o["kind"]
        if isinstance(r.get("ev"), list):
            r["ev"] = ", ".join(map(str, r["ev"]))
        if isinstance(r.get("aliases"), list):
            r["aliases"] = ", ".join(r["aliases"])
        if isinstance(r.get("quote"), str):
            r["quote"] = [r["quote"]]
        r["_kind"] = kind
        out.append(r)
    return out


ENTITY_KINDS = set(vocab.ENTITY_TYPES)


def canon_type(t):
    t = (t or "").strip()
    for k in vocab.ENTITY_TYPES:
        if k.lower() == t.lower():
            return k
    alias = {"person": "Researcher", "author": "Researcher", "scientist": "Researcher", "org": "Organization", "institution": "Organization", "algorithm": "Method", "model": "Method",
             "technique": "Method", "software": "Tool", "instrument": "Tool", "problem": "Task", "corpus": "Dataset", "benchmark": "Dataset", "substance": "Material", "organism": "Material",
             "measure": "Metric", "finding": "Result", "outcome": "Result", "claim": "Conclusion", "term": "Concept", "phenomenon": "Concept", "theory": "Method", "process": "Concept"}
    return alias.get(t.lower())


# ------------------------------------------------------------------------------------------------ abbreviations (Schwartz & Hearst 2003, simplified)
def _match_short(short, long_):
    s_i, l_i = len(short) - 1, len(long_) - 1
    while s_i >= 0:
        c = short[s_i].lower()
        if not c.isalnum():
            s_i -= 1
            continue
        while l_i >= 0 and (long_[l_i].lower() != c or (s_i == 0 and l_i > 0 and long_[l_i - 1].isalnum())):
            l_i -= 1
        if l_i < 0:
            return None
        l_i -= 1
        s_i -= 1
    return l_i + 1


def find_abbreviations(units):
    """-> [{short, long, unit, sentence}] definitions of the form 'long form (SHORT)' found in the paper's own text"""
    out, seen = [], set()
    for u in units:
        if u["excluded"] or u["type"] in ("heading", "table", "formula"):
            continue
        for i, sent in enumerate(u["sentences"], 1):
            for m in re.finditer(r"\(\s*([A-Za-z][A-Za-z0-9+-]{1,9}s?)\s*\)", sent):
                short = m.group(1)
                if not (sum(c.isupper() for c in short) >= 2 or (short.isupper() and len(short) >= 2)):
                    continue
                before = sent[:m.start()].rstrip()
                words = before.split()
                maxw = min(len(short) + 5, len(words))
                cand = " ".join(words[-maxw:])
                k = _match_short(short.rstrip("s") if short.endswith("s") and short[:-1].isupper() else short, cand)
                if k is None:
                    continue
                long_ = cand[k:]
                nw = len(long_.split())
                if nw < 2 and len(short) > 2 and not long_[:1].isupper():
                    continue
                if nw > len(short) + 3 or len(long_) < 3:
                    continue
                key = (short, norm_key(long_))
                if key in seen:
                    continue
                seen.add(key)
                out.append({"short": short, "long": long_.strip(" ,;:\"'\u201c\u201d\u2018\u2019"), "unit": u["id"], "sentence": i})
            for m in re.finditer(r"\b([A-Z][A-Za-z0-9+-]{1,9})\s*,?\s+(?:which\s+)?stands\s+for\s+([A-Z][^,.;()]{4,80})", sent):
                key = (m.group(1), norm_key(m.group(2)))
                if key not in seen:
                    seen.add(key)
                    out.append({"short": m.group(1), "long": m.group(2).strip(), "unit": u["id"], "sentence": i})
    return out


# ------------------------------------------------------------------------------------------------ validation
def sev(kind, severity, detail):
    return {"severity": severity, "kind": kind, "detail": detail}


def status_of(issues):
    return C.status_of(issues)


def paper_squash(d):
    """squashed text of the citable units (cached) for 'does this surface occur in the paper' checks"""
    if "_psq" not in d:
        d["_psq"] = {u["id"]: nlib.squash(u["text"]) for u in d["units"] if not u["excluded"]}
        d["_psq_ex"] = {u["id"]: nlib.squash(u["text"]) for u in d["units"] if u["excluded"]}
    return d["_psq"], d["_psq_ex"]


def find_surface(d, surface, anchors=None):
    """-> mention locator of `surface` (first whole-word occurrence; anchored units first) or None"""
    byu = {u["id"]: u for u in d["units"]}
    order = [a[0] for a in (anchors or []) if a[0] in byu] + [u["id"] for u in d["units"] if not u["excluded"]]
    sq = nlib.squash(surface)
    if len(sq) < 2:
        return None
    seen = set()
    for uid in order:
        if uid in seen:
            continue
        seen.add(uid)
        u = byu[uid]
        if u["excluded"]:
            continue
        st, idx = C.alnum_map(u["text"])
        pos = st.find(sq)
        while pos >= 0:
            a, b = idx[pos], idx[pos + len(sq) - 1] + 1
            q = surface.strip()
            if q and not q[-1].isalnum() and b < len(u["text"]) and u["text"][b] == q[-1]:
                b += 1
            before = u["text"][a - 1] if a > 0 else " "
            after = u["text"][b] if b < len(u["text"]) else " "
            if not ((before.isalnum() and surface[:1].isalnum()) or (after.isalnum() and surface[-1:].isalnum())):
                return {"unit": uid, "char_start": a, "char_end": b, "text": u["text"][a:b], "page": u["page"], "section": u["section"]}
            pos = st.find(sq, pos + 1)
    return None


def validate_entity(d, e, refs):
    """e: dict(name, type, surface[list], aliases, ev, definition, role). -> (issues, ver)"""
    issues, ver = [], {}
    byu = {u["id"]: u for u in d["units"]}
    name = (e.get("name") or "").strip()
    if not name:
        return [sev("incomplete", "error", "entity without name")], ver
    typ = canon_type(e.get("type"))
    if not typ:
        issues.append(sev("entity_type", "error", "type '%s' is not one of: %s" % (e.get("type"), ", ".join(vocab.ENTITY_TYPES))))
    else:
        g = vocab.guess_type(name)
        compat = {("Method", "Tool"), ("Tool", "Method"), ("Dataset", "Material"), ("Material", "Dataset"), ("Concept", "Method"), ("Method", "Concept"), ("Task", "Concept"), ("Concept", "Task"),
                  ("Concept", "Result"), ("Result", "Concept"), ("Concept", "Material"), ("Material", "Concept"), ("Tool", "Dataset"), ("Dataset", "Tool"), ("Result", "Conclusion"), ("Conclusion", "Result"),
                  ("Concept", "Metric"), ("Metric", "Concept"), ("Concept", "Dataset"), ("Dataset", "Concept"), ("Concept", "Tool"), ("Tool", "Concept"), ("Method", "Task"), ("Task", "Method")}
        if g not in ("Concept", typ) and (g, typ) not in compat and typ not in ("Result", "Conclusion"):
            issues.append(sev("type_hint", "warn", "'%s' reads like a %s but is typed %s: check the type" % (name, g, typ)))
    anchors, bad = U.parse_anchors(e.get("ev", ""))
    anchors = [a for a in anchors if a[0] in byu and not byu[a[0]]["excluded"]]
    if e.get("ev") and not anchors:
        issues.append(sev("anchor_unknown", "error", "evidence anchor(s) '%s' do not exist or are in references/acknowledgements" % e.get("ev")))
    surfaces = e.get("surface") or []
    surfaces = [s.strip().strip('"“”') for s in (surfaces if isinstance(surfaces, list) else [surfaces]) if s and s.strip()] or [name]
    mention = None
    for s in surfaces:
        mention = find_surface(d, s, anchors)
        if mention:
            ver["surface"] = s
            break
    if not mention:
        psq, psq_ex = paper_squash(d)
        sq = nlib.squash(surfaces[0])
        in_ex = any(sq in t for t in psq_ex.values())
        issues.append(sev("entity_not_in_paper", "error", "'%s' does not occur in the paper's text%s: an entity must be named by the paper itself (no concepts supplied from common knowledge); use the paper's wording as `surface:`" % (
            surfaces[0], " (only in references/acknowledgements)" if in_ex else "")))
    ver["mention"] = mention
    if mention and anchors and mention["unit"] not in {a[0] for a in anchors}:
        issues.append(sev("mention_elsewhere", "warn", "'%s' is not in the anchored unit(s); it occurs in %s: cite that unit" % (ver["surface"], mention["unit"])))
    # aliases must occur in the paper, too
    al_ok, al_bad = [], []
    raw_al = e.get("aliases_raw") or e.get("aliases_declared") or (e.get("aliases") if isinstance(e.get("aliases"), str) else "") or ""
    for a in [x.strip() for x in re.split(r"[;,|]", raw_al) if x.strip()]:
        (al_ok if find_surface(d, a) else al_bad).append(a)
    ver["aliases"] = al_ok
    if al_bad:
        issues.append(sev("alias_not_in_paper", "warn", "alias(es) not found in the paper and ignored: %s" % ", ".join(al_bad[:4])))
    # who states it: author or cited work
    role = "author"
    if mention:
        u = byu[mention["unit"]]
        sent = next((s for s in u["sentences"] if mention["text"].lower() in s.lower()), "")
        after = u["text"][mention["char_end"]:mention["char_end"] + 18]
        if re.match(r"\s*(?:\[\s*\d|\(\s*[A-Z][A-Za-z-]+.{0,25}\d{4}|et al)", after) and not vocab.SELF.search(sent):
            role = "cited"
    ver["role"] = role
    if (e.get("role") or "").lower() in ("author", "cited") and e["role"].lower() != role:
        issues.append(sev("role", "warn", "role=%s declared but the text suggests %s (citation marker right after the mention)" % (e["role"], role)))
    if typ == "Researcher" and mention is None:
        pass
    return issues, ver


LOOSE = {"evaluated_on": r"\bon\b|test|evaluat|benchmark|task|dataset", "trained_on": r"\bon\b|train|fit", "measured_by": r"score|measure|metric|accuracy|error|f1|bleu|rate|in terms of|\bby\b|\bin\b",
         "applies_to": r"\bfor\b|\bto\b|\bon\b|task", "compares_with": r"than|versus|\bvs\b|compar|against|\bwith\b", "proposed_by": r"\bby\b|et al", "part_of": r"\bof\b|\bin\b|within|consist|compris|contain",
         "uses": r"\bwith\b|\bvia\b|\bon\b|based|employ|rel", "derived_from": r"\bfrom\b|same|based|follow|similar|like|\bas\b", "produces": r"\bto\b|yield|give|result", "supports": r"\bfor\b|evidence|show|indicat", "contradicts": r"\bnot\b|unlike|contrast|however"}
EXPLICIT_VERBS = re.compile("|".join("(?:%s)" % v["syn"] for k, v in vocab.RELATIONS.items() if k not in ("other", "has_value", "is_a", "detects")), re.I)


def validate_edge(d, bm, e, others, refs, types):
    """e: edge dict; types: {label_key: type}. -> (issues, ver). Reuses claims.validate_claim, then adds signature + strength."""
    c = dict(e)
    if not (c.get("text") or "").strip() and c.get("s") and c.get("p") and c.get("o"):
        term = vocab.resolve_relation(c["p"])[0]
        c["text"] = "%s / %s" % (c["s"], c["o"])  # neutral text: the relation word must not be 'checked' against the evidence as if the author had written it
    c["quote"] = " ||| ".join(c["quote"]) if isinstance(c.get("quote"), list) else (c.get("quote") or "")
    issues, ver = C.validate_claim(d, bm, c, others, refs)
    term = ver["relation"]
    st, ot = types.get(norm_key(e.get("s", ""))), types.get(norm_key(e.get("o", "")))
    sig = vocab.SIGNATURES.get(term)
    if sig and st and ot and (st not in sig[0] or ot not in sig[1]):
        issues.append(sev("type_signature", "warn", "'%s' normally links %s -> %s; here %s -> %s: check the relation, the direction or the entity types" % (term, "/".join(sig[0]), "/".join(sig[1]), st, ot)))
    ver["types"] = [st, ot]
    # co-occurrence guard: no relation wording of ANY kind in the evidence span = the two entities merely co-occur
    anchors, _ = U.parse_anchors(e.get("ev", ""))
    byu = {u["id"]: u for u in d["units"]}
    if anchors and term not in ("has_value", "is_a", "other", "associated_with") and not any(i["kind"] in ("anchor_unknown", "no_evidence") for i in issues):
        quotes = C.split_quotes(e.get("quote"))
        span = " ".join(quotes) if quotes else " ".join(C.best_sentences(byu, anchors, nlib.content_words(c.get("text", "")), 1, d)[i][1] for i in range(1) if C.best_sentences(byu, anchors, nlib.content_words(c.get("text", "")), 1, d))
        if span and not EXPLICIT_VERBS.search(span) and not (term in LOOSE and re.search(LOOSE[term], span, re.I)):
            issues.append(sev("cooccurrence_only", "error", "no wording of any relation in the evidence span: the entities only co-occur there, and co-occurrence is not an edge (quote the sentence that states the relation, or use associated_with only if the text says 'associated/correlated')"))
    # strength of evidence
    origin = ver["origin"] if not (e.get("origin") or "").strip() else ("cited" if e["origin"].lower().startswith("cited") else e["origin"].lower())
    mod = ver["modality"] if (e.get("modality") or "asserted") == "asserted" else e["modality"]
    conf = ver["confidence"]["level"]
    if origin in ("cited", "background"):
        strength = "weak"
    elif mod == "hypothesis":
        strength = "speculative"
    elif mod == "hedged" or ver["evtype"] == "indirect" or conf != "high":
        strength = "moderate"
    else:
        strength = "strong"
    ver["strength"], ver["origin_final"], ver["modality_final"] = strength, origin, mod
    return issues, ver
