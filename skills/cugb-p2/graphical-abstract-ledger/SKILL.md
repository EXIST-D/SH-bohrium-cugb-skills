---
name: graphical-abstract-ledger
description: "Compose a one-page graphical abstract (problem -> method / mechanism -> result -> conclusion panels in reading order) from a paper PDF, text and data tables, as a layered editable SVG plus PNG and PDF. Every claim card cites its source sentence or table cell and is checked for numbers, units, entity names and wording support (an invented gene name, number or unit is refused and the card is left out); key results are big-number callouts with value and unit from the source; a panel can embed a data chart (with read-back check) or a small mechanism diagram (arrow types and directions checked). Legend built from what is drawn, text fit, print size, fonts, element-level edit record. Use for graphical abstract / visual summary / TOC graphic tasks. English and Chinese."
---

# graphical-abstract-ledger

Graphical abstract with every claim traced to its source. Input: the case's source material (paper PDF, text, data tables, an SVG to edit) and `artifacts/figure-workorder.json`. Output (`/app/output`): `figure.svg` (layered, editable text), `figure.png`, `figure.pdf`, `figure.source.json` (the spec that rebuilds it),
`source_map.md|json` (every element -> the source text it came from), `edit_record.md|json` (versions + element diff), `issues.json`, `result.json` (all `output_contract` fields + `case_id`).
**A graphical abstract is read in seconds: few short claims, one key number per panel, reading order left to right, and nothing that the paper does not say.** Nothing here calls a model or the network; every element is checked against the sources by rules, and an element that fails is left out of the figure and listed.


给定数值和单位时，尽量引用同一个数据单元格。多锚点不能把不同单元格里的数字和单位拼成结论。嵌入面板的示意图也会剔除缺乏依据的节点和依赖它们的连线。

### Compare two measurements in one result card

Inside a result panel, use a bullet such as `- Voltage change | compare: percent_change | group: Group | match: Time | source: @D:data#r1cVoltage @D:data#r2cVoltage`. Cite the baseline first. Choose the grouping column and name each required shared condition in `match` (semicolon-separated). The card prints both group names, both source values and their computed change. Use `difference` for changes in the original unit or percentage points. Rebuild after updating a measurement; the caption, displayed value and source_map.json are recomputed together.

### Show an original measurement image

Set `source_image: measurement.png` on the panel and give its path relative to the inputs. Use `crop: 20, 10, 100, 70` for a region in pixel coordinates, with left, top, right and bottom in that order. For a PDF, set its physical `image_page` and give the crop in points. Set `image_caption` for editable caption text. The source map records the original file hash, the crop and whether it rendered. If the input includes a horizontal distance calibration specific to the bitmap and the crop needs a scale, set `scale_length: 10` with a real length in the calibration unit and `scale_source: @D:calibration#r1cDistance @D:calibration#r1cPixels`. The resulting editable bar sits immediately below the source image. Retain an existing valid scale and use this only when adding a new one is warranted.

For a side-by-side comparison of the same physical field, select the two original bitmap crops from the work order and put their panels next to each other in the same row. Give both `comparison_group: paired-field`. Supply X-axis calibration in `scale_source`, Y-axis calibration in `scale_y_source` and the same physical `scale_length` in the corresponding source units. The calibration table must identify each file in `Image` and each direction in `Axis` (`X` or `Y`). Check the four anchors per image, field dimensions, image hashes and actual bar widths in `source_map.json` and the rendered PDF. Equal field size alone provides no evidence of image registration or the representativeness of the chosen crops.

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
kind: schematic
title: What the figure shows
=== graph
group g1 | First zone | container | 1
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

## Graphical abstract: specifics
* On a numerical panel, append `| context: Group; Time` to select row labels from the same measurement row as the cited cell. `context: Group=control; Time` additionally checks a stated group. Use original column names. A contradictory group or ambiguous row omits only that callout. Long panel headings wrap above the body.
* **Panels** (`=== panel <id>` with `title`, `role: problem|method|result|conclusion|context`, `order`) are laid out in reading order. Arrows run between consecutive panels, including down to the next row. Adjacent panels in a calibrated comparison share the same field without a sequence arrow between them. Use `columns:` in the figure block for the layout. The editable figure title wraps above the panels. Check the final page dimensions against the work order.
* **Claim cards** are bullet lines `- text | source: @E010.2 @fig:3`; checked: anchors exist, numbers and units of the text are in the cited text, entity-like names (GENE1, p53, Wnx7 ...) occur there, and at least a third of the content words are supported (`CLAIM_WEAK_SUPPORT`).
* **Key numbers**: `- 47 | value: 47 % | label: viability under Drug Q2 | source: @D:viability#r3cViability`: the big number and its unit must be in the cited text or the table cell (and header).
* **Charts in a panel**: `chart: c1` in the panel block embeds the chart defined by `=== chart c1` (rebuilt at the panel width so its text keeps its size; all chart checks apply). `datamap.csv` identifies the panel and chart and points to the actual mark in the delivered SVG, including when a chart is placed in two panels.
* **Mini diagram in a panel**: give each workflow node `group: <panel id>`. Two endpoints in the same panel form a vertical flow link, with its rendered SVG ID and source anchor in the content map. Unassigned nodes and cross-panel links appear as omissions with a diagnostic. For a cross-panel link, place its endpoints in one mini diagram or use the panel reading order for the presentation sequence.
* **Length**: more than 7 lines in a card is `ITEM_LONG`; more than 4 panels in one row makes the text small (print-size check).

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
