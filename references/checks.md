# Checks (`ingest` per item, `add` per paper, `validate` per graph)

Severity: **error** = the item is not added to the graph; **warn** = added, flagged, strength lowered. Every message names the rule and the text that triggered it.

## Entities
| kind | severity | rule | blind spots |
|---|---|---|---|
| `entity_not_in_paper` | error | the surface (or name) does not occur as a whole word in any citable unit (references / acknowledgements do not count) | an entity the paper writes in a different way (use `surface:`) |
| `entity_type` / `incomplete` | error | type not in the vocabulary / no name | - |
| `anchor_unknown` | error | `ev` does not exist or is in references | - |
| `type_hint` | warn | the name reads like another type (Metric / Dataset / Task cue words) | cue list is finite |
| `alias_not_in_paper` | warn | an alias does not occur in the paper: it is ignored | - |
| `mention_elsewhere` | warn | the surface is not in the anchored unit | - |
| `role` | warn | declared author / cited differs from the citation marker next to the mention | - |

## Edges (the verification of the nanopublication builder plus)
`quote_missing` (also when a "slightly different" quote carries numbers that the source does not have), `quote_other_unit`, `numbers`, `support`, `entity_not_in_evidence` (subject / object), `direction`
(active / passive / inverse comparative aware), `relation_type` (effect relation backed only by an association), `atomicity`, `overbroad`, `overclaim`, `scope_dropped`, `modality`, `polarity`, `attribution`,
`evidence_not_minimal`, `evidence_type`, `duplicate`, plus:
| kind | severity | rule | blind spots |
|---|---|---|---|
| `cooccurrence_only` | error | the evidence span contains no wording of any relation (not the relation's own verbs / prepositions, nor those of another relation) | an implicit relation without any connecting word |
| `type_signature` | warn | subject / object types are outside the relation's signature (`relations.md`) | signatures are broad on purpose |
| `endpoint_unknown` / `endpoint_failed` | error | the edge refers to an entity that does not exist or failed verification | - |
Strength (computed): `strong` own + direct + high confidence + asserted; `moderate` hedged, indirect or with warnings; `weak` cited / background; `speculative` hypothesis.

## Graph (`add`, `validate`)
Alignment flags and conflicts: `alignment.md`. `validate`: unique ids, every edge endpoint is a node, every edge has evidence, relation known, every evidence locator reproduces its quote from the stored paper snapshot, every node mention reproduces its text,
redirect targets exist, GraphML parses (in the export).

## Measured behaviour (development tests; not platform scores)
**Seeded defects** (`dev/seeded_kg_eval.py`): 88 hand-written items (36 edges, 52 entities) from 4 real papers (Attention, BERT, GPT-3 pages 1-12, ResNet) and 4 fictional papers; one defect injected at a time, checked with the same code as `ingest`.
The items were written by the tool's author (optimistic). Unmodified items: 0 error-level false alarms, 6/88 carry a warning.

| injected defect | caught (any issue) | caught at error level |
|---|---|---|
| fabricated quote (two words changed) | 100 % | 100 % |
| evidence anchor points to another place (with quote / without quote) | 100 % / 100 % | 100 % / 90 % |
| evidence replaced by a random sentence of the paper | 100 % | 78 % |
| entity supplied from common knowledge (not in the paper) | 100 % | 92 % (the rest do occur in the paper) |
| fabricated alias | 94 % | 0 % (warning by design) |
| entity anchored in the wrong unit | 69 % | 0 % (warning by design) |
| subject replaced by an entity named elsewhere | 53 % | 40 % |
| object replaced by an entity named elsewhere | 77 % | 53 % |
| relation replaced by `causes` / `proposed_by` | 92 % / 97 % | 25 % / 25 % |
| polarity flipped | 100 % | 0 % (warning by design) |
| subject and object swapped | 73 % | 0 % (warning by design) |
Replacing an endpoint by a name that also occurs in the evidence cannot be detected by lexical rules (the low rates for subject / object replacement).

**SciERC** (public data, 500 CS abstracts, Luan et al. 2018; `dev/scierc_signature_eval.py`): gold relations were mapped to this tool's relations to test the signature table: with my first table only 71 % of 2,377 typed gold relations fitted
(`USED-FOR` 61 %); after widening `uses`, `evaluated_on`, `measured_by` to any non-person type, 2,368 / 2,377 (99.6 %) fit. The table was widened on this same data, so this is a fit, not an independent test; it shows that the signatures do not
reject common scientific relations (they mainly protect against person / organization endpoints and metric misuse).
