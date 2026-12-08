#!/usr/bin/env python3
"""Generate references/relations.md and references/entity-types.md from vocab.py so that documentation cannot drift from the code."""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
REF = os.path.join(HERE, "..", "submission", "references")
sys.path.insert(0, os.path.join(HERE, "..", "submission", "scripts"))
import vocab  # noqa: E402

L = ["# Relation vocabulary (`p:`)", "",
     "Each relation has a direction (subject acts on / is better than / uses the object), a definition and, where useful, a type signature (allowed entity types of subject and object; a mismatch is a warning `type_signature`, never a veto).",
     "A `closeMatch` to the OBO Relation Ontology is given only where one is close in meaning; each id was looked up in the EBI OLS service on 2026-11-20 and its label is recorded. `closeMatch` is not `exactMatch`.", "",
     "| term | reads as | directional | definition | subject types -> object types | closeMatch |", "|---|---|---|---|---|---|"]
for k, v in vocab.RELATIONS.items():
    sig = vocab.SIGNATURES.get(k)
    sg = ("%s -> %s" % ("/".join(sig[0]) if len(sig[0]) < 9 else "any non-person", "/".join(sig[1]) if len(sig[1]) < 9 else "any non-person")) if sig else "-"
    cm = "obo:%s (%s)" % (v["close"], v["map_label"]) if v["close"] else "-"
    L.append("| `%s` | subject %s object | %s | %s | %s | %s |" % (k, v["label"], "yes" if v["directional"] else "no", v["definition"], sg, cm))
L += ["", "## Choosing a term", "",
      "- **Direction**: the subject is the one that is better (`outperforms`), that uses (`uses`), that is measured (`measured_by`: task / method -> metric), that was proposed (`proposed_by`: method -> researcher). \"B is worse than A\" = `A outperforms B`.",
      "- **Negation** is `polarity: negative` (\"requires no training data\" -> `requires` + negative): a negative edge says the paper denies the relation; it is never read as the positive relation.",
      "- **Association is not causation**: `associated_with` for correlations; `causes`, `prevents`, `treats`, `increases`, `decreases` only when the evidence states the effect (the checker rejects them when the only wording is an association).",
      "- **Co-occurrence is not an edge**: two entities in one sentence without any wording that connects them are rejected (`cooccurrence_only`).",
      "- **Cited vs own**: a relation the authors report from other work is `origin: cited` (strength `weak`); the reference is attached.",
      "- `other` keeps the free text and flags the edge; prefer a controlled term.", "",
      "Aliases accepted for `p:` (case and punctuation insensitive): " + ", ".join("%s -> %s" % kv for kv in sorted(vocab.REL_ALIASES.items())) + ".", ""]
open(os.path.join(REF, "relations.md"), "w", encoding="utf-8").write("\n".join(L))
E = ["# Entity types", "", "An entity is a thing **the paper itself names**. Its surface form must occur in the paper's text (not only in references / acknowledgements); concepts supplied from common knowledge are rejected.", "",
     "| type | what it is |", "|---|---|"] + ["| `%s` | %s |" % kv for kv in vocab.ENTITY_TYPES.items()]
E += ["", "If a type is not declared, it is guessed from cue words in the name (Metric: accuracy, F1, BLEU ...; Dataset: dataset, corpus, benchmark ...; Task: translation, classification ...; Method: model, network, algorithm ...;",
      "Tool: software, instrument ...; Material: alloy, protein, cells ...; Researcher: personal-name shape; else Concept) and reported as `guessed from the name`: declare the type with `=== entity` when it matters.", "",
      "Researchers are entities only when the paper names them (an author line, \"et al.\", \"introduced by X\"). Authorship of the paper itself is source metadata (`meta`), not an edge.", ""]
open(os.path.join(REF, "entity-types.md"), "w", encoding="utf-8").write("\n".join(E))
print("written")
