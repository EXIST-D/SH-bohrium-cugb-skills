---
name: pathway-figure-ledger
description: "Draw a biological mechanism or signalling pathway from a paper PDF or text (genes, proteins, complexes, ligands, compartments, activation / inhibition / binding / phosphorylation / translocation / feedback) as a layered editable SVG plus PNG and PDF. Check named endpoints against a cited clause, including supported active/passive, negated and tentative predicates. Draw unsigned influence with a hollow diamond. Compartment bands (extracellular, membrane, cytoplasm, nucleus ...), gene-vs-protein typography, location cues, step order, legend, text fit and export checks, element-level edit record. Use for pathway / mechanism / cascade / regulatory-network figure tasks. English and Chinese."
---

# pathway-figure-ledger

Biological mechanism / signalling pathway figure with a source ledger. Input: the case's source material (paper PDF, text, data tables, an SVG to edit) and `artifacts/figure-workorder.json`. Output (`/app/output`): `figure.svg` (layered, editable text), `figure.png`, `figure.pdf`, `figure.source.json` (the spec that rebuilds it),
`source_map.md|json` (every element -> the source text it came from), `edit_record.md|json` (versions + element diff), `issues.json`, `result.json` (all `output_contract` fields + `case_id`).
**Arrow semantics decide whether the figure is right: activation `->`, inhibition `-|`, binding `o-o`, phosphorylation `->(P)`, translocation dashed, feedback dashed; type and direction come from the source sentence.** Nothing here calls a model or the network; every element is checked against the sources by rules, and an element that fails is left out of the figure and listed.


同一实体在两个区室时，在 graph 块分别声明不同 ID，例如 node c | Pigment | molecule | cyt 和 node n | Pigment | molecule | nuc。用 c ~> n 及原文锚点表示转运，锚点须给出实体和从起始区室到目标区室的移动。区室名称采用原文用词。

### Correct one connection and the corresponding legend on an existing SVG

Run inventory first. Locate the connection ID, its legend sample and the two existing marker definitions. Give figctl edit one block with `op: set_marker`, `target: edge-A`, `legend_target: key-A`, `end: end`, `old: arrow`, `new: bar`, `source: @E001.1`, an exact `quote:` from that source and a `reason:`. The two markers are updated together after checking their effective old values, including local inline CSS. Shared definitions stay intact. List locked elements by ID in the case or workorder's protected_ids array. A lock covers nested local <use> instances and their targets, including targets outside <defs>. Run make and verify protected_ids_preserved in result.json, then review the rendered figure and changed IDs in edit_record.json. A refused attempt is recorded; correct the inputs before delivery.

In edit mode, `prepare` exports the original SVG to PDF and PNG so its baseline is available before any changes. Re-running it with the same source retains edits. `check` reopens and verifies the current editable result and its exports. Use `versions` to list saved SVGs, `diff` to compare the original with the current version, and `rollback --to v000` to restore the original with fresh exports. Older versions remain available and the source map follows the selected version.

When several SVGs are supplied, use the workorder's `source_svg` field or `prepare --source-svg INPUT_RELATIVE_PATH` to identify the original. The edit record retains the selected input-relative path and its hash. If an explicitly named original cannot be resolved uniquely, correct the path before editing.

Use a unique SVG object ID from `inventory` for each edit. An ID already used anywhere in the source, including in `defs`, cannot name a new label. If an inherited file repeats an ID, check the report and resolve that ambiguity before editing the named objects.

The editor refuses to delete a subtree or rename an ID while its local fragment is still referenced by another SVG object. When changing a visible instance of a shared graphic, select that instance and use `retarget_use` with the expected current and replacement IDs. `check` also reports new unresolved fragments in SVGs edited outside the CLI.

Use `set_text` to replace a whole label and keep its first positioned run. Use `replace_text` with an exact old substring for a local correction that preserves the other styled runs.

For print delivery from an edited SVG, request TIFF, CMYK TIFF or EPS in the workorder. The export record lists files generated from the current PNG or PDF at the requested resolution and width. CMYK TIFF uses an unprofiled conversion and needs the printer's ICC profile for colour-critical delivery.

When the workorder gives a minimum print font size, check `edit_print_font_size` in the result. It measures selectable text in the final PDF at the requested physical width. Small text or unavailable measurements leave a partial result and preserve the files for review.

For a scoped SVG edit, use any `edit_regions` in the case or workorder. Each entry has an `id` and `box: [left, top, right, bottom]` normalized to the full, unchanged image (upper-left origin). If the input has no boxes, put workorder-approved inspection regions in a JSON file and run `figctl.py make --regions FILE`. Read `edit_region_report.json` and open its before, after and difference images. Every region must show a change, and the tool counts changed pixels outside their union. The source file and renderer must match the comparison baseline. For a single SVG `<use>` instance, `op: retarget_use` takes its exact `target` ID, current `old` ID, existing local `new` ID, and a `reason`. Other instances and shared definitions stay intact. See `references/checks.md` for the visual proof format and its scope.

## Budget: 64 model requests, 900 seconds - plan for about 8-12 requests
| step | requests | what |
|-|-|-|
| 1 | 1 | `prepare`: prints the work order, finds and indexes the sources, lists candidate relations / tables, and **delivers a first figure at once** (flagged DRAFT until you replace it) |
| 2 | 1-3 | `read` the sentences / cells that matter (`read E012 fig:2 D:table`) |
| 3 | 1-3 | `spec` blocks (the whole figure in one or two calls); read the verification printout and fix errors |
| 4 | 1 | `make` (final build, records, `result.json`) |
**After ~600 s run `make` and stop.** `status` shows the time used.

## Quick start (`SK` = directory of this file)
```bash
SK=/skills/weekly-skill
python3 $SK/scripts/figctl.py prepare            # work order, sources (sections / figures / tables / data tables), relation candidates, KIND, export constraints
python3 $SK/scripts/figctl.py read E012 fig:2    # exact source text, by anchor (D:table#r3cValue for data cells)
python3 $SK/scripts/figctl.py spec <<'EOF'       # the figure; verified against the sources and rebuilt + saved at once
=== figure
kind: pathway
title: What the figure shows
=== graph
group g1 | First zone | compartment | 1
in g1: Name A
Name A -> Name B @E012.1
Name B -| Name C : label on the arrow @E012.3
EOF
python3 $SK/scripts/figctl.py make               # final: exports + source map + edit record + result.json
```
**A complete worked spec** (with its invented source in `examples/input/`) is `examples/spec.txt`: read it before writing yours; `examples/output/` shows the records it produced.
Other commands: `cites 3` / `cites Wnx7` (every sentence that mentions Figure 3 / a name: start here when the work order names a figure), `format` (all block fields), `rels` (relation candidate sentences), `check`, `status`, `versions`, `diff`, `rollback --to v002`, `inventory` + `edit` (SVG that came with the task), `probe`, `mode kind=<kind>`; `python3 $SK/scripts/selftest.py` (about 20 s).
`prepare` prints the **raw work order and case.json**: they fix the kind of figure, formats, size and any constraints. **The work order wins.** Paths: `FIGCTL_INPUT` `/input`, `FIGCTL_WORK` `/app/work/figctl`, `FIGCTL_OUT` `/app/output`.

## Spec blocks (all fields: `figctl.py format` or `references/spec-format.md`)
**`=== graph` is the fast way**: one line per relation, `A -> B @E012.3` (`->` activates, `-|` inhibits, `--` binds, `-P->` phosphorylates, `~>` transports, `=>` flows, `..>` indirect, `-[type]->` any type), `group <id> | <label> | <kind> | <order>`, `in <group>: A, B`, `node <id> | <label> | <kind> | <group> | @anchors | alias: x; y | badge: 3`. Nodes named in relation lines are created with that line's anchors.
Also: `=== figure` (kind, title, width_mm, dpi) | `=== group <id>` | `=== node <id>` | `=== edge <id>` (the long form, one field per line) | `=== chart <id>` | `=== panel <id>` | `=== drop <id>`.
A block with an existing id replaces it. **`source: @anchor` is required** on every node, edge and claim: the label must occur in the cited text, an edge needs both endpoints in the cited sentence with the stated relation word, numbers and units must be the source's.
Your own wording: `generic: yes` (allowed, listed in `exceptions`). A deliberate choice that triggers a warning: `ack: reason`.

## What is verified (full list: `references/checks.md`)
| check | meaning |
|-|-|
| source_grounding | every node / edge / group / card has an anchor that exists; label (or alias) occurs in the cited text; endpoints of an edge occur in the cited text; quotes are verbatim |
| relation_type_and_direction | the edge type matches the relation word of the sentence (activates / inhibits / binds / ...), direction vs active / passive voice, location cues, step order, flow start / end |
| numbers_units_provenance | numbers, units, error-bar kind in labels / callouts / charts are in the cited text or the table |
| data_mapping_readback | charts: each mark read back through the axis equals its table cell; zero-based bars, clipped axes, duplicates, legend = series |
| layout_and_text_fit | nothing overlaps, text fits its box and the canvas, containers do not interleave, edges avoid nodes |
| contrast_and_print_size | text contrast >= 4.5:1, smallest text in pt at the print width |
| png / pdf / svg export, fonts | pixels not blank / clipped; PDF vector, text selectable, fonts embedded; SVG valid, layered, unique ids, text editable; CJK font present when needed |
| deterministic_rebuild, edit_record | the saved spec rebuilds the identical SVG; every version has an element-level diff |
**An element with an error is NOT drawn** (it stays in `figure.source.json`): fix it and resend the block. The figure never shows what the sources do not support.

## Pathway: specifics
* For condition-specific signs use a separate named edge block with `condition: <exact source phrase>` and `source: @E…`. The edge caption keeps the condition visible. The source must name both endpoints and the condition in the same assertion. Compare two conditions separately before interpreting opposing signs.
* **Compartments** are `group` blocks with `kind: compartment` and an `order:` from outside to inside (1 extracellular, 2 membrane, 3 cytoplasm, 4 nucleus ...); the cascade is laid out along that order. An upstream node placed below its target gets `UPSTREAM_BELOW`.
* **Edge types.** `activates` (promotes, induces, upregulates), `inhibits` (represses, blocks, antagonises), `binds` (interacts, recruits, dimerises), `phosphorylates`, `transports` (translocates, imports), `produces`, `feedback`. The source sentence must carry a cue word of that family; a sentence that says *activates* under an `inhibits` edge is `RELATION_TYPE_MISMATCH`.
* **Direction and sign.** For an explicit predicate such as 'Rilo is inhibited by Pavo', draw Pavo to Rilo with a T-bar. A negated predicate, a reversed simple claim or endpoints split across independent clauses receives an error. Other phrasings use cue-based checks and need review.
* **Uncertainty.** Use `A -[unknown_influence]-> B @E003.2` for a stated influence whose sign is unspecified. The edge and legend use a hollow diamond. For 'may activate', keep the positive direction, label it 'proposed' and set `confidence: weak` in the edge block. See [notation and evidence examples](references/domain-guide.md).
* **Genes vs proteins.** `kind: gene` is italic; human symbols are CAPITALS, mouse symbols capitalised (`species: human|mouse` in the figure block); protein names are not italic.
* **Feedback.** Mark the closing edge of a loop with `route: feedback` (drawn dashed, kept out of the layering) so that the cascade still reads top to bottom.
* **Location.** A receptor in the cytoplasm band, or a node placed where the cited clause says otherwise, gives `LOCATION_CHECK`.
* **Indirect / inferred** relations: `confidence: indirect` draws the edge dashed; say so in the label or legend.

## Editing
* **Own figure**: resend the blocks that change (`=== node a` ... or `=== drop a`); add `reason:` to the block. `figctl.py diff` shows the element ids added / removed / changed; unchanged elements keep geometry, text and source anchors.
* **An SVG that came with the task** is the source: `figctl.py inventory` lists elements, `figctl.py edit` applies `=== edit` blocks (set_text, set_attr, recolor, move, delete, add_text) **in place**, refuses an edit that invents a number, and `make` proves the rest is byte-identical (`edit_record.md`: leaf elements untouched).

## Outputs
`figure.svg` `figure.png` `figure.pdf` (+ `figure.tiff` / `.eps` only when the work order asks) `figure.source.json` `source_map.json|md` `datamap.csv|json` (charts) `edit_record.json|md` `issues.json` `change_log.md` `result.json`.
`status`: `success` only if nothing failed and the figure is not a draft; `partial` (reasons in `exceptions`); `failed` (no figure); `cannot_determine` (no readable source).

## Exceptions to report, never hide
a draft not yet replaced - elements left out because verification failed - generic labels - warnings not acknowledged - values computed (mean of listed rows) - cells not drawn (empty / non-numeric) - fonts missing or substituted - EPS / CMYK limits - print size too small - parser warnings. All land in `result.json` -> `exceptions`.

## Dependencies
Python 3.9+, `pymupdf`, `Pillow`, `lxml`, `numpy` (optional: `openpyxl` for XLSX, OCR for scanned PDFs, LibreOffice / rsvg-convert / inkscape only to export an SVG that came with the task). `figctl.py probe` reports what exists. A Latin font file (Arial, Liberation Sans or DejaVu) is needed; a CJK font for Chinese labels.

## Examples and honesty notes
`examples/` has an invented source, the spec, the failure-path spec, and the real outputs of that run (an example, not an organiser case, not a score). `README.md` lists what was tested and what was not.
