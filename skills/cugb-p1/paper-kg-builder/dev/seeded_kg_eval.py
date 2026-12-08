#!/usr/bin/env python3
"""Seeded-defect evaluation of the entity / edge verifier (development tool, not part of the Skill runtime).

Takes prepared work directories whose items.json holds correct, hand-written entities and edges (see dev/*_kg.txt and examples/kg_paper_*.txt), injects ONE
defect at a time into otherwise correct items, runs the same validate_entity() / validate_edge() that `ingest` uses and reports how often the defect is caught
(any issue / error level), plus the false-alarm level on the unmodified items.   usage: seeded_kg_eval.py WORK_DIR [WORK_DIR ...]
"""
import os
import random
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "submission", "scripts"))
import claims as C  # noqa: E402
import kgitems as K  # noqa: E402
import nlib  # noqa: E402
import units as U  # noqa: E402
import vocab  # noqa: E402

COMMON = ["gradient descent", "backpropagation", "ImageNet-21k", "Adam optimizer", "support vector machine", "random forest", "dropout", "word2vec", "k-means clustering", "Monte Carlo simulation"]


def main(works):
    rnd = random.Random(11)
    rows = {}
    base = {"n": 0, "err": 0, "warn": 0}

    def tally(name, iss):
        r = rows.setdefault(name, [0, 0, 0])
        r[0] += 1
        r[1] += bool(iss)
        r[2] += any(i["severity"] == "error" for i in iss)
    for work in works:
        d = U.jload(os.path.join(work, "units.json"))
        items = U.jload(os.path.join(work, "items.json"))
        bm = U.build_index(d)
        refs = d.get("refs", [])
        types = {}
        for k, e in items["entities"].items():
            types[k] = K.canon_type(e["type"]) or "Concept"
            for al in e.get("aliases", []):
                types[K.norm_key(al)] = types[k]
        edges = list(items["edges"].values())
        pool = [u for u in d["units"] if not u["excluded"] and u["type"] in ("paragraph", "list_item") and len(u["text"].split()) > 20]

        def vedge(e, mod):
            m = dict(e)
            m.update(mod)
            return K.validate_edge(d, bm, m, [x for x in edges if x["id"] != e["id"]], refs, types)[0]
        for e in edges:
            iss = vedge(e, {})
            base["n"] += 1
            base["err"] += any(i["severity"] == "error" for i in iss)
            base["warn"] += bool(iss)
            cur = {a[0] for a in U.parse_anchors(e["ev"])[0]}
            other = [u for u in pool if u["id"] not in cur]
            q = " ".join(e["quote"]).split()
            if len(q) >= 5:
                q2 = list(q)
                q2[len(q2) // 2], q2[-1] = "remarkably", "universally"
                tally("fabricated quote (2 words changed)", vedge(e, {"quote": [" ".join(q2)]}))
            if other:
                u = rnd.choice(other)
                tally("evidence anchor points to another place (with quote)", vedge(e, {"ev": u["id"]}))
                tally("evidence anchor points to another place (no quote)", vedge(e, {"ev": u["id"], "quote": []}))
                words = re.findall(r"[A-Z][A-Za-z0-9-]{3,}", rnd.choice(other)["text"])
                if words:
                    tally("subject replaced by an entity named elsewhere", vedge(e, {"s": words[0]}))
                    tally("object replaced by an entity named elsewhere", vedge(e, {"o": words[-1]}))
            if vocab.RELATIONS[vocab.resolve_relation(e["p"])[0]]["directional"] and vocab.resolve_relation(e["p"])[0] in ("outperforms", "increases", "decreases", "causes", "inhibits", "activates", "supports"):
                tally("subject and object swapped (direction error)", vedge(e, {"s": e["o"], "o": e["s"]}))
            tally("polarity flipped", vedge(e, {"polarity": "negative" if (e.get("polarity") or "positive") == "positive" else "positive"}))
            if vocab.resolve_relation(e["p"])[0] != "causes":
                tally("relation replaced by 'causes' (relation type error)", vedge(e, {"p": "causes"}))
            tally("relation replaced by 'proposed_by' (type signature)", vedge(e, {"p": "proposed_by"}))
            tally("evidence replaced by a random sentence of the paper (co-occurrence at best)", vedge(e, {"ev": rnd.choice(pool)["id"] if pool else e["ev"], "quote": []}))
        ents = [e for e in items["entities"].values()]
        for e in ents:
            iss, _ = K.validate_entity(d, e, refs)
            base["n"] += 1
            base["err"] += any(i["severity"] == "error" for i in iss)
            base["warn"] += bool(iss)
            c = rnd.choice(COMMON)
            m = dict(e, name=c, surface=[c], aliases_raw="", aliases=[])
            tally("entity supplied from common knowledge (not in the paper)", K.validate_entity(d, m, refs)[0])
            tally("entity with a fabricated alias", K.validate_entity(d, dict(e, aliases_raw=(e.get("aliases_raw") or "") + ", " + rnd.choice(COMMON)), refs)[0])
            tally("entity anchored in the wrong unit", K.validate_entity(d, dict(e, ev=rnd.choice(pool)["id"]), refs)[0] if pool else [])
    print("items checked: %d | unmodified items: error-level false alarms %d (%.0f%%), any warning %d (%.0f%%)" % (base["n"], base["err"], 100.0 * base["err"] / base["n"], base["warn"], 100.0 * base["warn"] / base["n"]))
    print("%-72s %6s %9s %11s" % ("injected defect", "cases", "caught", "caught(err)"))
    for name, (n, h, e) in rows.items():
        print("%-72s %6d %8.0f%% %10.0f%%" % (name, n, 100.0 * h / n, 100.0 * e / n))


if __name__ == "__main__":
    main(sys.argv[1:])
