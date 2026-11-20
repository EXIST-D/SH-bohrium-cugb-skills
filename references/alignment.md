# Cross-paper alignment rules (`kgb.py add`, `align`, `merge-nodes`, `keep-separate`)

Principle: **a merge needs a reason that can be shown; similarity alone only makes a candidate.** Every merge is printed with its reason and written to `changes.jsonl`.

Normalisation used for comparison (`norm_key` / `squash_key`): lower case, accents, hyphens / underscores / slashes -> space, punctuation removed, articles dropped, simple plural removed, spaces ignored
(`ConcreteCracks-5k` = `ConcreteCracks 5k` = `concretecracks5k`; `convolutional neural networks` = `Convolutional Neural Network`).

| order | situation | action | reason recorded |
|---|---|---|---|
| 1 | same normalised name (or a verified alias of the node), compatible types | merge | `exact_normalized` / `declared_alias` |
| 1b | the name is an acronym that is only a recorded alias of the node (the paper does not define it) | merge **and flag** `acronym_unverified_here` | `acronym_defined_elsewhere` |
| 2 | this paper defines `long form (SHORT)` and the other node has the same long form or short form | merge | `acronym_defined` (paper and unit) |
| 3 | same name, incompatible types (e.g. CNN as Method vs CNN as Organization) | **two nodes**, flag `homonym` | - |
| 4 | same acronym, different defined expansions | **two nodes**, flag `acronym_conflict` | - |
| 5 | similar names: token overlap >= 0.6 or one name contains the other (>= 2 tokens each), compatible types, **same numbers** | **candidate** (not merged), listed by `align` | score and why |
| 6 | names that differ in a number (`34-layer plain net` / `18-layer plain net`) | never merged, never a candidate | - |
| 7 | none of the above | new node | - |

Compatible types: identical, or one of them is `Concept` (the more specific type wins), or `Method` / `Tool`.
Manual decisions: `merge-nodes G KEEP OTHER --reason "..."` (the old id keeps resolving through `redirects`; edges that become identical collapse and keep all evidence) and `keep-separate G A B --reason "..."` (the pair is never proposed again).
Re-adding a paper (same file hash) removes its earlier contribution first; node ids are hash-derived from type and first canonical name, so they do not change.
Edges are identified by (subject node, relation, object node, polarity); symmetric relations ignore the order. Evidence from several papers accumulates on one edge; differing conditions set `condition_varies`.

## Conflicts (`find_conflicts`)
`polarity_conflict` (same relation, opposite polarity), `reversed_comparison` (A outperforms B and B outperforms A; the conditions of both are shown, they often explain the disagreement), `support_vs_contradiction`.
Conflicts are reported, never resolved automatically.
