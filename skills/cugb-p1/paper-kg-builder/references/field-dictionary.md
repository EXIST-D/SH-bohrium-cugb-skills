# Field dictionary

## Inputs (`ingest`)
Entity block: `name` (required), `type` (required: see `entity-types.md`), `surface` (wording in the paper; default `name`; must occur in the paper), `aliases` (other wordings in the same paper, each must occur),
`ev` (anchor where it appears), `definition`, `role` (author | cited; computed from the citation marker after the mention, a differing declaration warns), `note`.
Edge block: `s`, `p`, `o` (required), `s_type` / `o_type` (when the endpoint has no entity block), `cond`, `ev` (required), `quote` (verbatim, advised), `polarity` (positive | negative), `modality` (asserted | hedged | hypothesis),
`origin` (this_paper | cited | background), `evtype` (direct | indirect), `value` / `unit`, `status` (reported | unsupported | conflict | unclear | not_reported; anything but reported needs `note` and stays out of the graph),
`text` (optional full sentence; default is a neutral `s / o`), `id`, `tags`, `note`.
Anchors: `E012` unit, `E012.3` sentence, `E012-E015` range, `E012.1-3` sentence range.

## `graph.json` (also `kg.json` in the export)
```
schema, created, updated
papers{pid: {pid, file, sha256, title, authors, year, doi, added, source_missing[], units}}
nodes{id: {id, type, name, aliases[], abbrevs[{short,long,paper,unit,sentence}], definition, mentions[{paper,text,unit,page,section,char_start,char_end,role,entity}], papers[], created_in, key}}
edges{id: {id, s, p, o, polarity, strength, papers[], conditions[], condition_varies,
           evidence[{paper, local_id, text, conditions, strength, modality, evidence_type, origin, cited[{marker,ref_text,doi}], confidence, relation_text, value, unit, issues[],
                     quotes[{paper, kind (author_quote|anchored_sentence), quote, unit, sentences, page, bbox, section_id, section_path, char_start, char_end}]}]}}
redirects{old_id: kept_id}   decisions{merges[], keep_separate[], forbid[]}   candidates[]   conflicts[{kind, edges[], papers[], conditions[], detail}]
```
Ids: nodes `N` + hash(type, first canonical name); edges `X` + hash(subject, relation, object, polarity). `papers/<pid>.json` stores the units of each paper so that every locator can be re-checked (`validate`).

## Export files (`export G --out OUT`)
`kg.json` (all of the above) - `nodes.csv` (id, name, type, aliases, abbreviations, papers, mentions, first_mention, definition) - `edges.csv` (id, source, target, relation, polarity, strength, conditions, papers, first evidence: paper / unit / page /
section / quote, modality, origin) - `evidence.csv` (one row per quote with offsets) - `graph.graphml` (nodes and edges with attributes) - `graph.cypher` (CREATE statements) - `graph.mmd` (Mermaid, strongest 40 edges) -
`queries.json` - `changes.jsonl` (incremental-update log) - `graph_report.md` - `result.json`.

## `result.json`
Contract fields come from the case's `output_contract`; derivable names (`nodes`, `edges`, `entities`, `relations`, `graph`, `evidence`, `queries`, `alignment`, `conflicts`, `uncertainty`, `change_records`, `verification`, `human_review`,
`summary`, `files`, `status`, `sources` ...) are filled, the others are `null` and listed in `_meta.unfilled_fields` (supply them with `--answers answers.json`). Always present: `case_id`, `status`, `sources`, `uncertainty`,
`change_records`, `nodes`, `edges`, `queries`, `alignment`, `conflicts`, `verification`, `human_review`, `files`, `_meta`.
`status`: `success` (nodes and edges exist, integrity check passes), `partial` (something failed), `failed` (no nodes).
