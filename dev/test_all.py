#!/usr/bin/env python3
"""Regression tests (stdlib unittest): python3 dev/test_all.py   (uses submission/examples; no PDF, no network)"""
import json
import os
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
SUB = os.path.join(HERE, "..", "submission")
sys.path.insert(0, os.path.join(SUB, "scripts"))
import kgitems  # noqa: E402

KGB = os.path.join(SUB, "scripts", "kgb.py")
EX = os.path.join(SUB, "examples")
PAPERS = [("a", "paper_a_cnn_cracks"), ("b", "paper_b_edge_devices"), ("c", "paper_c_news"), ("d", "paper_d_followup")]


def kgb(*args, stdin=None):
    r = subprocess.run([sys.executable, KGB, *args], input=stdin, capture_output=True, text=True)
    return r.returncode, r.stdout + r.stderr


class Units(unittest.TestCase):
    def test_norm_key(self):
        self.assertEqual(kgitems.squash_key("ConcreteCracks 5k"), kgitems.squash_key("ConcreteCracks-5k"))
        self.assertEqual(kgitems.norm_key("Convolutional Neural Networks"), kgitems.norm_key("convolutional neural network"))
        self.assertNotEqual(kgitems.squash_key("34-layer plain net"), kgitems.squash_key("18-layer plain net"))

    def test_abbreviations(self):
        units = [{"id": "E1", "excluded": False, "type": "paragraph", "sentences": ["We use the General Language Understanding Evaluation (GLUE) benchmark.", "BERT, which stands for Bidirectional Encoder Representations from Transformers, is used."]}]
        ab = {(a["short"], a["long"]) for a in kgitems.find_abbreviations(units)}
        self.assertIn(("GLUE", "General Language Understanding Evaluation"), ab)
        self.assertIn(("BERT", "Bidirectional Encoder Representations from Transformers"), ab)


class Pipeline(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp()
        cls.G = os.path.join(cls.tmp, "G")
        cls.W = {}
        for k, name in PAPERS:
            w = os.path.join(cls.tmp, name)
            rc, out = kgb("prepare", os.path.join(EX, "papers", name + ".md"), "--work", w)
            assert rc == 0, out
            rc, out = kgb("ingest", w, os.path.join(EX, "kg_paper_%s.txt" % k))
            assert rc == 0, out
            cls.W[k] = w
        cls.reports = {}
        for k in "abcd":
            rc, out = kgb("add", cls.W[k], "--graph", cls.G)
            assert rc == 0, out
            cls.reports[k] = out
        cls.g = json.load(open(os.path.join(cls.G, "graph.json"), encoding="utf-8"))

    def test_1_alias_and_case_merges(self):
        self.assertIn("MERGED 'ConcreteCracks 5k'", self.reports["b"])
        self.assertIn("MERGED 'convolutional neural networks'", self.reports["b"])
        names = [n["name"] for n in self.g["nodes"].values()]
        self.assertEqual(sum(1 for n in names if n.lower().startswith("concretecracks")), 1)

    def test_2_acronym_merge_is_flagged_not_silent(self):
        self.assertIn("acronym_defined_elsewhere", self.reports["b"])
        self.assertIn("acronym_unverified_here", self.reports["b"])

    def test_3_homonym_kept_apart(self):
        cnn = [n for n in self.g["nodes"].values() if "CNN" in [n["name"]] + n["aliases"]]
        self.assertEqual({n["type"] for n in cnn}, {"Method", "Organization"})
        self.assertIn("homonym", self.reports["c"])

    def test_4_conflict_detected_with_conditions(self):
        kinds = {c["kind"] for c in self.g["conflicts"]}
        self.assertIn("reversed_comparison", kinds)

    def test_5_incremental_extends_edge_and_keeps_ids(self):
        self.assertIn("1 extended with more evidence", self.reports["d"])
        e = [x for x in self.g["edges"].values() if x["p"] == "outperforms" and len(x["papers"]) >= 2]
        self.assertTrue(e and e[0]["condition_varies"])
        before = set(self.g["nodes"])
        rc, out = kgb("add", self.W["a"], "--graph", self.G)  # re-adding a paper replaces its contribution, ids unchanged
        self.assertEqual(rc, 0, out)
        g2 = json.load(open(os.path.join(self.G, "graph.json"), encoding="utf-8"))
        self.assertEqual(set(g2["nodes"]), before)

    def test_6_candidates_are_not_merged(self):
        rc, out = kgb("align", self.G)
        self.assertEqual(rc, 0)
        self.assertIn("MERGE CANDIDATES", out)

    def test_7_queries_return_evidence_and_undetermined(self):
        rc, out = kgb("query", self.G, "node", "CNN")
        self.assertIn("Convolutional Neural Network", out)
        self.assertIn("ambiguous name", out)  # CNN names two nodes (method and organization)
        rc, out = kgb("query", self.G, "edges", "--rel", "outperforms", "--format", "json")
        r = json.loads(out)
        self.assertTrue(r["subgraph"]["edges"] and all(e["evidence"] for e in r["subgraph"]["edges"]))
        self.assertTrue(r["undetermined"])  # the conflicting comparison is listed
        rc, out = kgb("query", self.G, "path", "Jetson-X board", "Adeyemi")
        self.assertIn("no_result", out)
        self.assertIn("not refuted", out)

    def test_8_export_and_validate(self):
        out = os.path.join(self.tmp, "out")
        rc, txt = kgb("export", self.G, "--out", out)
        self.assertEqual(rc, 0, txt)
        self.assertTrue(json.loads(txt.splitlines()[0])["integrity_ok"])
        rc, txt = kgb("validate", self.G)
        self.assertEqual(rc, 0, txt)
        for f in ("kg.json", "nodes.csv", "edges.csv", "evidence.csv", "graph.graphml", "graph.cypher", "graph.mmd", "graph_report.md", "result.json"):
            self.assertTrue(os.path.isfile(os.path.join(out, f)), f)

    def test_9_validate_detects_tampering(self):
        bad = os.path.join(self.tmp, "Gbad")
        import shutil
        shutil.copytree(self.G, bad)
        p = os.path.join(bad, "graph.json")
        g = json.load(open(p, encoding="utf-8"))
        e = next(iter(g["edges"].values()))
        e["evidence"][0]["quotes"][0]["char_end"] += 3
        json.dump(g, open(p, "w", encoding="utf-8"))
        rc, out = kgb("validate", bad)
        self.assertEqual(rc, 2, out)

    def test_91_manual_merge_keeps_old_id_resolvable(self):
        g = self.g
        a, b = [i for i, n in g["nodes"].items() if n["name"] in ("quantised CNN", "Jetson-X board")]
        G2 = os.path.join(self.tmp, "G2")
        import shutil
        shutil.copytree(self.G, G2)
        rc, out = kgb("merge-nodes", G2, a, b, "--reason", "test")
        self.assertEqual(rc, 0, out)
        rc, out = kgb("query", G2, "provenance", b)
        self.assertIn("answered", out)


class Items(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp()
        cls.w = os.path.join(cls.tmp, "w")
        kgb("prepare", os.path.join(EX, "papers", "paper_a_cnn_cracks.md"), "--work", cls.w)

    def test_entity_from_common_knowledge_is_rejected(self):
        rc, out = kgb("ingest", self.w, stdin="=== entity\nname: gradient descent\ntype: Method\nev: E004.1\n")
        self.assertEqual(rc, 2)
        self.assertIn("entity_not_in_paper", out)

    def test_cooccurrence_is_not_an_edge(self):
        txt = "=== edge\ns: CNN\ns_type: Method\np: uses\no: ConcreteCracks-5k\no_type: Dataset\nev: E005.2\nquote: All images were captured under daylight conditions\n"
        rc, out = kgb("ingest", self.w, stdin=txt)
        self.assertEqual(rc, 2)

    def test_fabricated_quote_rejected(self):
        txt = "=== edge\ns: CNN\ns_type: Method\np: outperforms\no: Otsu thresholding\no_type: Method\nev: E004.3\nquote: It outperforms Otsu thresholding on ConcreteCracks-5k by 0.40 F1\n"
        rc, out = kgb("ingest", self.w, stdin=txt)
        self.assertEqual(rc, 2)
        self.assertIn("quote_missing", out)

    def test_cited_edge_is_weak(self):
        rc, out = kgb("ingest", self.w, os.path.join(EX, "kg_paper_a.txt"))
        items = json.load(open(os.path.join(self.w, "items.json"), encoding="utf-8"))
        weak = [e for e in items["edges"].values() if e["verification"]["strength"] == "weak"]
        self.assertTrue(weak and weak[0]["p"] == "proposed_by")

    def test_hedged_edge_is_moderate(self):
        items = json.load(open(os.path.join(self.w, "items.json"), encoding="utf-8")) if os.path.isfile(os.path.join(self.w, "items.json")) else None
        if not items or not items["edges"]:
            kgb("ingest", self.w, os.path.join(EX, "kg_paper_a.txt"))
            items = json.load(open(os.path.join(self.w, "items.json"), encoding="utf-8"))
        gen = [e for e in items["edges"].values() if "generalise" in " ".join(e["quote"])]
        self.assertEqual(gen[0]["verification"]["strength"], "moderate")


if __name__ == "__main__":
    unittest.main(verbosity=2)
