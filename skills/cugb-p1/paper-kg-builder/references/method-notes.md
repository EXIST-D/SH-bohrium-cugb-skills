# Method notes

## Mapping of the four questions
1. **Accurate extraction** - entities need a verified mention in the paper's own text (squashed-spelling match inside a whole word; references / acknowledgements do not count); types are declared or guessed and reported; researchers appear only when the paper names them.
2. **Correct links** - an edge is a claim with the verification of the nanopublication builder (verbatim quote, numbers, endpoints in the evidence, direction with active / passive / inverse-comparative handling, wording of the relation, atomicity, dropped scope, hedge,
   negation, minimal evidence) plus type signatures and the co-occurrence guard; cited or background statements get strength `weak`, hypotheses `speculative`.
3. **Alignment** - conservative rules with recorded reasons, homonym and acronym-conflict handling, candidates instead of silent merges, reversible manual decisions (`redirects`), stable hash ids (`alignment.md`).
4. **Queries and traceability** - queries return sub-graph, quotes and undetermined items; `validate` re-checks every locator against the stored paper snapshots; exports in JSON / CSV / GraphML / Cypher / Mermaid.

## Judged by the model vs computed
Model: which entities and relations the paper states, names, types, conditions, decisions on candidates. Computed: units, offsets, quote / number verification, direction, wording, atomicity, strength, abbreviations (Schwartz-Hearst), alignment, conflicts,
queries, exports, integrity check. The checks are lexical and structural; `checks.md` lists blind spots.

## Budget
64 requests: about 4-6 per paper (read, ingest, fix, add), 2-3 for alignment, 2-4 for queries, 1-2 for export. Output of every command is compact on purpose. The numbers are estimated from the procedure, not measured on the platform.

## Known limits
- Lexical checks: a wrong relation that reuses the evidence's words (symmetric labels, subtle comparison flips) can pass; direction uses word order and markers.
- Alignment is string-based: synonyms without textual link (e.g. two names for one method that no paper equates) are not found - they stay separate (the safe error).
- Abbreviation detection finds `long form (SHORT)` and `SHORT stands for long form`; other definition styles are not detected.
- Entity types guessed from cue words are often generic (`Concept`); declare types that matter.
- Cross-paper conflicts are detected for comparisons, polarity and support / contradiction only.
- Evidence inside images or complex tables is not bound (mark `unclear`); numbers in figures are not read.
- No network at run time; ids of external registries (UniProt, GO ...) are not assigned.
