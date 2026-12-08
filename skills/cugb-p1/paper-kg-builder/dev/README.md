# dev/ - tests and evaluations of paper-kg-builder (not part of the Skill runtime)

| file | what |
|---|---|
| `test_all.py` | 17 regression tests (stdlib `unittest`) on the fictional example papers: alias / case / hyphen merges, acronym merge with flag, homonym, conflict with conditions, incremental update (extended evidence, stable ids on re-adding), candidates not merged, queries with evidence and undetermined items, export + validate, tamper detection, manual merge with redirect, common-knowledge entity rejected, co-occurrence rejected, fabricated quote rejected, cited edge weak, hedged edge moderate. `python3 dev/test_all.py` |
| `seeded_kg_eval.py` | inject one defect at a time into correct entities / edges and measure how often `ingest` catches it; result in `seeded_kg_result.txt` |
| `scierc_signature_eval.py` | check of the relation type-signature table against the public SciERC annotations; result in `scierc_signature_result.txt` |
| `attention_kg.txt`, `bert_kg.txt`, `gpt3_kg.txt`, `resnet_kg.txt` | hand-written entities and edges for four real papers (evidence ids refer to the parse of the arXiv PDFs below) |
| `make_example.py`, `make_docs.py` | regenerate `examples/minimal-example.md`, `examples/example_output/` and `references/relations.md`, `references/entity-types.md` from real runs / the vocabulary module |

## Reproduce the seeded-defect evaluation
Papers (open access): Attention Is All You Need (arXiv 1706.03762), BERT (arXiv 1810.04805, NAACL version), Language Models are Few-Shot Learners (arXiv 2005.14165, pages 1-12: `--pages 1-12`), Deep Residual Learning (arXiv 1512.03385);
the four fictional papers are in `examples/papers/` (`kg_paper_a.txt` ... `kg_paper_d.txt`).
```bash
python3 scripts/kgb.py prepare attention.pdf --work work/attention && python3 scripts/kgb.py ingest work/attention dev/attention_kg.txt     # likewise bert, gpt3 (--pages 1-12), resnet
for k in a:cnn_cracks b:edge_devices c:news d:followup; do ...; done        # see test_all.py for the fictional papers
python3 dev/seeded_kg_eval.py work/attention work/bert work/gpt3 work/resnet work/paper_a work/paper_b work/paper_c work/paper_d
```
The items were written by the tool's author while developing the checks: the numbers are optimistic. Quotes are short excerpts used for testing.

## Reproduce the SciERC check
SciERC (Luan et al. 2018; http://nlp.cs.washington.edu/sciIE/data/sciERC_processed.tar.gz, JSON files only): unpack `processed_data/json/{train,dev,test}.json` to `dev/ref/scierc/` and run `python3 dev/scierc_signature_eval.py`. The data is not redistributed here.
The signature table was widened on this very data (71 % -> 99.6 % fit), so the result is a fit, not an independent test.

## References used while building
- Schwartz & Hearst (2003) abbreviation-definition algorithm (simplified in `kgitems.find_abbreviations`).
- OBO Relation Ontology ids in `scripts/vocab.py` were looked up in EBI OLS on 2026-11-20 (labels in `references/relations.md`).
