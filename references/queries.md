# Queries (`kgb.py query G KIND ...`)

Every answer has: `status` (`answered` / `partial` / `no_result`), the **sub-graph** (nodes, edges with strength, conditions, papers), the **evidence** of each edge (paper, title, section, page, unit, quote) and the **undetermined**
list (weak or speculative edges, conflicting edges, condition-dependent edges). `no_result` means "not in this graph", never "does not exist in the literature". Results are stored in `G/queries.json` and included in the export.

| kind | arguments / options | answers |
|---|---|---|
| `node NAME` | name, alias, acronym or id | the node card (type, aliases, mentions, abbreviations) and all its edges; ambiguous names list every candidate node |
| `neighbors NAME` | `--rel`, `--direction in/out/both`, `--depth N`, `--min-strength` | the sub-graph around the node |
| `path A B` | `--max-len N` (default 4), `--min-strength` | up to 3 shortest paths with the weakest link of each; no path -> "undetermined, not refuted" |
| `between A B` | - | every edge between the two nodes (either direction), with conditions and conflicts |
| `edges` | `--rel R --s NAME --o NAME --polarity --on TEXT --min-strength` | e.g. who outperforms X on SQuAD: `edges --rel outperforms --o X --on SQuAD`; sorted by strength and number of papers |
| `type TYPE` | an entity type | all nodes of that type |
| `provenance ID` | node id or edge id | the full evidence (all papers, quotes, locators) or the mentions of the node |
| `undetermined` | - | every weak / speculative / conflicting / condition-dependent edge, merge candidates and conflicts |

`--format md|json|mermaid`, `--save FILE` (`.mmd` writes the Mermaid sub-graph).
