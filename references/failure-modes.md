# Failure modes -> what to do

| symptom | cause | action |
|---|---|---|
| `prepare`: not a PDF / encrypted | bad file | report that paper as failed, continue with the others |
| many units empty, `unparsed` pages | scanned PDF without OCR | `pip install rapidocr`, `--ocr force`; otherwise report the pages as not processed |
| `entity_not_in_paper` | name from common knowledge, or the paper writes it differently | use the paper's wording (`surface:`), or drop the entity |
| `cooccurrence_only` | the quote names both entities but no relation | quote the sentence that states the relation; if there is none, there is no edge |
| `relation_type` | `causes / treats ...` backed by an association sentence | use `associated_with`, or cite the effect statement |
| `quote_missing` (also: quote differs and carries other numbers) | paraphrase / edited quote | copy the span from `read --sentences` exactly |
| `endpoint_failed` / `endpoint_unknown` | an edge refers to an entity that failed or does not exist | fix / declare the entity |
| `direction` warning | object comes first in the sentence without a passive marker | check; keep if inverse comparative ("worse than") or passive, else swap |
| `type_signature` warning | e.g. `proposed_by` Method -> Concept | check the relation, direction or types |
| `add`: SKIPPED edge | failing item or missing endpoint | `next W`, fix, `add` again (it replaces the paper's contribution) |
| `add`: CANDIDATE | similar names | `align G`, then `merge-nodes` or `keep-separate` with a reason |
| `add`: FLAG homonym / acronym_conflict | same name, different meaning | nothing to do - they stay apart; mention it |
| `add`: FLAG acronym_unverified_here | acronym merged on another paper's definition | verify the meaning in this paper; `keep-separate` if it differs |
| query `no_result` | not in this graph | say so; add papers or relax `--min-strength` |
| `export`: `fewer_than_3_queries` | queries not run | run the queries the task asks for |
| `validate` errors | edited / corrupted graph files | re-run `add` for the affected papers |
