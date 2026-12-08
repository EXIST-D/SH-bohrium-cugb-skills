---
name: paper-kg-builder
description: Build a queryable, evidence-bound knowledge graph from one or several research papers (PDF, Word, Markdown/text, LaTeX, JSON; or a pasted paragraph). Entities (researchers, methods, tools, tasks, datasets, materials, metrics, results, conclusions, concepts) must be named by the paper itself and carry a verified mention; edges are typed relations with direction, polarity, conditions, hedge/attribution and a computed evidence strength, each bound to a verbatim quote with page, section, bbox and character offsets. Entities are aligned across papers conservatively (case/hyphen/plural variants and defined acronyms are merged with a recorded reason; homonyms, different acronym expansions and merely similar names are kept apart or listed as merge candidates); conflicts are detected; node and edge ids stay stable when papers are added; queries (node, neighbours, path, comparison, filters, provenance, undetermined) return the sub-graph, the supporting quotes and what cannot be determined. Exports JSON, CSV, GraphML, Cypher, Mermaid and a report, with an integrity validator. Use whenever a task asks to turn papers into nodes and edges, align entities across papers, add papers incrementally, or answer questions from a literature graph with evidence.
---

# paper-kg-builder

You read the papers and decide which entities and relations they state. The tool makes every entity and edge **checkable** (verbatim quote, exact offsets,
the entity really occurs in the paper, relation worded and directed as in the text, no co-occurrence-only edges, cited work not presented as the paper's own),
**aligns entities across papers with reasons**, keeps ids stable under incremental updates, answers queries **with evidence and an explicit "undetermined"
list**, and exports the graph with an integrity check.

## When to use
A batch of papers (or one paper) must become nodes and edges that can be queried and traced back to the source: entity / relation extraction, alias and
acronym alignment, evidence binding, graph export, relation queries, incremental updates. English and Chinese papers. Not for free-form chat answers
without evidence.

## Quick start (`SK` = directory of this file, installed as `/skills/weekly-skill`; `W1, W2, ...` = one work dir per paper; `G=/app/work/kg` = the graph)
```bash
python3 $SK/scripts/kgb.py inputs --case /input/case.json    # list the papers of the case (several papers: one prepare per paper)
python3 $SK/scripts/kgb.py prepare /input/paper1.pdf --work /app/work/p1 [--case /input/case.json]   # per paper: units, sections, abbreviations, source metadata
python3 $SK/scripts/kgb.py candidates $W1                  # sentences that look like key results / relations (not yet covered)
python3 $SK/scripts/kgb.py atoms $W1 E104.1 E105.1          # hints: clauses, relation verbs, entity candidates, scope, numbers, hedges, citations
python3 $SK/scripts/kgb.py read $W1 --sec 3 --sentences    # read with unit / sentence ids
python3 $SK/scripts/kgb.py ingest $W1 <<'EOF'              # entities and edges (format below): verified immediately
=== entity
...
=== edge
...
EOF
python3 $SK/scripts/kgb.py next $W1                        # failing items, guessed types, uncovered key sentences
python3 $SK/scripts/kgb.py add $W1 --graph $G              # merge into the graph: new / merged (with reason) / candidates / conflicts
python3 $SK/scripts/kgb.py align $G                        # merge candidates, homonyms, conflicts: decide with merge-nodes / keep-separate
python3 $SK/scripts/kgb.py query $G node "BERT"            # also: neighbors, path, between, edges --rel outperforms --on SQuAD, type, provenance, undetermined
python3 $SK/scripts/kgb.py export $G --out /app/output --case /input/case.json
python3 $SK/scripts/kgb.py validate $G
```
`prepare` options: `--pages 3-9`, `--lang zh|en`, `--ocr auto|off|force`. Also: `find`, `outline`, `meta W [--set key=value]`, `drop W ID`, `status W|G`.
`query` options: `--rel`, `--s`, `--o`, `--on TEXT`, `--polarity`, `--depth N`, `--max-len N`, `--min-strength strong|moderate|weak|speculative`, `--format md|json|mermaid`.

## Procedure (budget: 64 model requests; about 4-6 per paper plus 5-8 for alignment, queries and export)
1. **Read the task** (`/input/case.json`, `task.md`): which papers, which entity / relation types, which queries, the exact `output_contract`. Prepare **every** paper first
   (`prepare` per paper); it prints the task text, the abbreviations each paper defines ("CNN = Convolutional Neural Network"), the source metadata found and what is missing.
2. **Per paper** (priority: abstract results, main results, conclusions, method choices, datasets, metrics): `candidates`, `atoms`, `read --sentences`, then **one `ingest` batch** of 8-20 edges plus
   the entities that need a type, aliases or a definition. Fix only the failing items (resubmit with `id=`); warnings are things to look at, not things to delete.
3. **`add` each verified paper** into the same graph `G` right away: it reports new nodes, merges (with the reason), merge candidates, flags and conflicts. Re-adding a paper replaces its
   contribution and keeps all node ids.
4. **Alignment**: run `align G`. Decide every candidate: `merge-nodes G KEEP OTHER --reason "..."` (only with textual evidence, e.g. the papers define the same acronym) or `keep-separate G A B --reason "..."`.
   Never merge by similarity alone; never leave a homonym merged. A merge that used `acronym_defined_elsewhere` must be mentioned in the final answer.
5. **Queries**: run at least the queries the task asks for (at least 3 real queries if none are named): who/what is connected to X (`neighbors`), how A relates to B (`between`, `path`), which methods beat X on Y
   (`edges --rel outperforms --o X --on Y`), where does a fact come from (`provenance`), what is uncertain (`undetermined`). Every answer lists its sub-graph, the quotes and the undetermined items; quote them,
   and say "not in this graph" for empty results - never "does not exist".
6. **Export** early (after the first paper) and again at the end; read `uncertainty` in `result.json`. Unfilled contract fields: put your values in `/app/work/answers.json`, re-run with `--answers`.
7. **Report honestly**: status (`success` only if nodes and edges exist and the integrity check passes; else `partial` with reasons), what is weak / speculative / conflicting, decisions you took, papers or pages not processed.

## Block format (no JSON escaping)
```
=== entity
name: Transformer                     <- the paper's own name for it (canonical form you choose); never a concept from common knowledge
type: Method                          <- Researcher Organization Method Tool Task Dataset Material Metric Result Conclusion Concept
surface: Transformer                  <- optional: the exact wording in the paper (default: name); must occur in the paper
aliases: self-attention model, TF     <- other wordings in THIS paper (each must occur in the paper); acronym definitions are detected automatically
ev: E027.1                            <- where it appears (unit or sentence)
definition: optional one-line definition taken from the paper
=== edge id=X3                         <- id optional (reuse it to replace an edge)
s: Transformer                        <- subject: entity name or alias; if it was not declared, give s_type: (otherwise the type is guessed and reported)
p: outperforms                        <- relation (list below); direction matters: subject is the one that is better / uses / measured ...
o: best previously reported models    <- object
cond: WMT 2014 English-to-German; by more than 2.0 BLEU      <- conditions that make it true (dataset, setting, margin, population)
ev: E104.1                            <- evidence anchor(s): sentence E104.1, unit E104, range E104-E106
quote: "outperforms the best previously reported models (including ensembles) by more than 2.0 BLEU"   <- verbatim minimal span; several separated by |||
polarity: negative                    <- the paper says the relation does NOT hold
origin: cited                         <- the authors report it from other work ([12], "Smith et al."); default is derived from the sentence
modality: hedged | hypothesis         <- default derived from the wording (may, suggest, propose ...)
value: 28.4  unit: BLEU               <- numeric object / measurement
evtype: indirect                      <- inferred from several statements (cite all of them)
status: unsupported  note: ...        <- the paper gives no support: kept out of the graph, listed as uncertain
```
Relations (`references/relations.md`): `uses evaluated_on trained_on applies_to outperforms compares_with measured_by has_value proposed_by derived_from part_of is_a supports contradicts
increases decreases activates inhibits regulates causes prevents treats associated_with interacts_with located_in consistent_with differs_from produces requires enables predicts detects other`.
Comparisons: the subject is the better one ("B is worse than A" = `A outperforms B`). Negation is `polarity: negative`. Tables of types and signatures: `references/entity-types.md`.

## What is enforced (`references/checks.md`)
- **Entities (error)**: surface not found in the paper (concepts supplied from common knowledge), only in references / acknowledgements, bad type, unknown anchor. Warnings: type looks different from the name, alias not in the paper, mention elsewhere.
- **Edges (error)**: quote not verbatim or with numbers the source does not have, number not in the evidence, subject / object not in the evidence, causal relation backed only by an association sentence, **co-occurrence only (no
  relation wording)**, unknown anchor, endpoint entity failed, several coordinated relations in one edge. Warnings: direction reversed, scope dropped, hedge / negation not reflected, claim belongs to a cited work, type signature,
  evidence not minimal, indirect evidence, duplicates.
- **Strength of evidence (computed, never declared)**: `strong` = the authors' own statement, direct, verified quote, asserted; `moderate` = hedged, indirect or with warnings; `weak` = reported from cited / background work;
  `speculative` = hypothesis. An edge's strength is the best of its evidence; queries can filter with `--min-strength`.
- **Alignment (`add`)**: merged only for (1) the same name after normalising case / hyphens / spacing / plural, (2) a declared alias that occurs in the paper, (3) a defined acronym <-> long form. Same name with different
  types = homonym (two nodes); same acronym with different defined expansions = two nodes; similar names (token overlap, containment; differing numbers never) = candidate for a decision.

## Exceptions
| Situation | Behaviour | You do |
|---|---|---|
| scanned / image-only PDF | OCR (rapidocr or tesseract) if installed; low-confidence text flagged | say OCR was used; no OCR engine -> report pages as not processed |
| encrypted / corrupt / not a PDF | `prepare` stops with the parser's message | report that paper as `failed`; continue with the others |
| entity not named in the paper | `entity_not_in_paper` error | use the paper's wording, or leave the entity out |
| two entities, same name, different meaning | homonym: two nodes, flag in `add` | do not merge; mention in the answer |
| edge supported only by a citation | `origin: cited` -> strength `weak`, reference attached | do not present it as a finding of this paper |
| papers disagree | conflict listed (`reversed_comparison`, `polarity_conflict`, `support_vs_contradiction`) with the differing conditions | report both sides; do not pick a winner |
| query has no result | `no_result` + "not in this graph" | say so; never claim absence in the literature |
| paper missing / unreadable / no title | metadata stays unknown, listed in `uncertainty` | never invent title / authors / year |
| very long paper | `outline`, `--sec`, `--pages` | cover headline results first, export, report the rest as not covered |

## Dependencies
Python 3.8+, standard library only for the graph workflow. PDFs use the bundled `scripts/parse_pdf.py` (needs `pymupdf`, falls back to `pdfplumber` / `pypdf`); scans need `rapidocr` or `tesseract`. Markdown, text, LaTeX, `.docx`
and `.json` need nothing extra. No network at run time (`meta --crossref` is optional).

## Honesty rules (hard)
Never invent entities, relations, numbers, pages or bibliographic data; never turn co-occurrence, a literature review sentence or a speculation into a direct edge; never merge by similarity alone; never claim a query result
that the graph does not contain; say what the checks cannot prove (the report lists what a human must confirm); never state benchmark scores - the platform records those.

More: `README.md` (guide and measured results), `references/` (relations, entity types, checks, alignment rules, queries, field dictionary, failure modes, method notes), `examples/` (four fictional papers, entity / edge files,
real run output).
