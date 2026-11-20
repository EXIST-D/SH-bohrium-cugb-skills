#!/usr/bin/env python3
"""Sanity check of the relation type-signature table (vocab.SIGNATURES) on the public SciERC annotations (Luan et al. 2018; 500 CS abstracts).

SciERC entity types are mapped to this tool's types (Task, Method, Metric, Material, OtherScientificTerm -> Concept; Generic is skipped) and SciERC relations
to the closest tool relation:
  USED-FOR(A, B)      -> uses(B, A)            HYPONYM-OF(A, B) -> is_a(A, B)       PART-OF(A, B) -> part_of(A, B)       COMPARE(A, B) -> compares_with(A, B)
  EVALUATE-FOR(A, B)  -> measured_by(B, A) if A is a Metric, evaluated_on(B, A) otherwise
We report how many gold relation instances satisfy the signature (a mismatch is only a warning in the tool). Data: dev/ref/scierc/processed_data/json/{train,dev,test}.json
(download: http://nlp.cs.washington.edu/sciIE/data/sciERC_processed.tar.gz, JSON files only); the data is not redistributed here.
"""
import collections
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "submission", "scripts"))
import vocab  # noqa: E402

TMAP = {"Task": "Task", "Method": "Method", "Metric": "Metric", "Material": "Material", "OtherScientificTerm": "Concept"}


def main():
    tot, ok, bad = collections.Counter(), collections.Counter(), collections.Counter()
    for sp in ("train", "dev", "test"):
        for ln in open(os.path.join(HERE, "ref", "scierc", "processed_data", "json", sp + ".json"), encoding="utf-8"):
            o = json.loads(ln)
            for ner, rels in zip(o["ner"], o["relations"]):
                ents = {(a, b): t for a, b, t in ner}
                for a, b, c, d, r in rels:
                    ta, tb = TMAP.get(ents.get((a, b))), TMAP.get(ents.get((c, d)))
                    if not ta or not tb:
                        continue
                    if r == "USED-FOR":
                        rel, s, ob = "uses", tb, ta
                    elif r == "EVALUATE-FOR":
                        rel, s, ob = ("measured_by" if ta == "Metric" else "evaluated_on"), tb, ta
                    elif r == "HYPONYM-OF":
                        rel, s, ob = "is_a", ta, tb
                    elif r == "PART-OF":
                        rel, s, ob = "part_of", ta, tb
                    elif r == "COMPARE":
                        rel, s, ob = "compares_with", ta, tb
                    else:
                        continue
                    tot[r] += 1
                    sig = vocab.SIGNATURES.get(rel)
                    if sig is None or (s in sig[0] and ob in sig[1]):
                        ok[r] += 1
                    else:
                        bad[(r, s, ob)] += 1
    n, k = sum(tot.values()), sum(ok.values())
    print("gold relation instances with typed endpoints: %d; consistent with the signature table: %d (%.0f%%)" % (n, k, 100.0 * k / n))
    for r in tot:
        print("  %-13s %4d / %4d  (%.0f%%)" % (r, ok[r], tot[r], 100.0 * ok[r] / tot[r]))
    print("most frequent mismatches:", bad.most_common(5))


if __name__ == "__main__":
    main()
