---
name: sci-chart-ledger
description: "Turn real source data tables (CSV / TSV / XLSX / JSON, or tables read from a paper) into publication charts - bar, grouped bar, line, scatter, heatmap, multi-panel with letters - delivered as a layered editable SVG plus PNG and PDF. Every mark carries the table cell it came from (D:table#r4cColumn) and its value; after drawing, each mark is read back through the axis and compared with the cell, so a bar that does not say what the table says cannot ship. Checks units from the header, error-bar meaning (SD / SEM / CI), zero-based bars, clipped axes, duplicate categories (explicit `agg: mean` with the rows listed), legend vs series, empty / non-numeric cells, label crowding, print-size and fonts. Data change -> `make` rebuilds the same figure and the edit record shows which marks moved. Use for 'plot / redraw / restyle this data' tasks. English and Chinese."
---

# sci-chart-ledger

Source-data chart with cell-level data map and read-back check. Input: the case's source material (paper PDF, text, data tables, an SVG to edit) and `artifacts/figure-workorder.json`. Output (`/app/output`): `figure.svg` (layered, editable text), `figure.png`, `figure.pdf`, `figure.source.json` (the spec that rebuilds it),
`source_map.md|json` (every element -> the source text it came from), `edit_record.md|json` (versions + element diff), `issues.json`, `result.json` (all `output_contract` fields + `case_id`).
**The table is the truth: the chart never contains a number that is not a cell of the table (or an explicitly declared mean of listed rows).** Nothing here calls a model or the network; every element is checked against the sources by rules, and an element that fails is left out of the figure and listed.


若多行是同一独立样本的重复读数，在 chart 块指定 sample: 样本编号列、agg: mean 和 error: sem 或 sd。先求样本内平均，再按独立样本等权合并。datamap.json 中的 sample_rows 可逐样本核对原始行。

### Plotting two reported interval endpoints

If a source reports lower and upper limits, set `low: Lower`, `high: Upper` and `error_kind: ci95` (or `range`) on the chart block. Use the exact source column names with one y variable and cite the definition. The axis includes both bounds. Read source cells, numerical endpoints and the values recovered from the drawn stem together in datamap.csv. An empty endpoint leaves the observation visible with no interval.

### Comparing series with different sampling schedules

If the inputs specify planned measurement times, set `schedule: D:planned` on a line chart. Use `schedule_x: Time` and, for a long table, `schedule_series: Group` to resolve differing column names. A scheduled missing observation breaks its own series and appears in a separate no-reading track with the plan's cell in `datamap.json`. Each series follows its own schedule. Correct observations outside the plan before rebuilding. For a source-defined code such as `ND` meaning no measurement, use `missing_codes: ND` and `missing_source: @E012.1 || "ND means not sampled."` with the actual anchor and quote. A square marks a missing reading reported in the observations. A circle marks a planned slot with no source row. The map keeps the distinction, the original code, and both source locators. A code for a below-detection-limit observation needs separate treatment.

### Drawing a matrix with missing observations

Use `type: heat`, `x: Station`, `series: Period`, and `y: Signal` for a long table. For a wide table list its value headers in `y:` and omit `series:`. The matrix keeps source rows that report only missing cells. A measured zero uses the numeric colour scale, a hatched cell points to a reported missing cell, and a dotted cell marks a row/column combination with no record. Confirm the original code and anchors in `datamap.json`, and check the actual PDF legend before delivery. `order:` and `column_order:` can move selected source labels to the front. Set `ymin:` and `ymax:` to the same limits across panels when their colour scales must be comparable.

For measured differences with a meaningful reference value, add `center:` inside those limits to use a diverging scale. For example, `center: 0` makes zero neutral in a signed matrix even when the limits are asymmetric. Keep the same limits and centre across comparable panels. Check the marked reference in the PDF and the scale and cell fills in `datamap.json`.

Long chart titles wrap above the plotting area at the same font size. For numeric-x line and scatter plots, the data map includes the original x cell, value and unit alongside the x coordinate read back from the plotted mark. Check both axes when working from a numeric source table.

Long series names wrap in right and bottom legends. Keep the full names from the source so each swatch and data mark can be matched to its series. Choose a bottom legend when the series list needs more vertical room.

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

## Chart: specifics
* Retain missing values in the original table. A line has a gap at an explicitly blank, NA, N/A or NaN observation; remaining line segments link back to their actual cells. Inspect neighbouring points in the SVG and datamap. Independently sampled series can use different x positions.
* **Table anchors.** `D:viability` = the table, `#r3` = row 3, `#cViability` = column, `#r3cViability` = one cell. Columns are matched by header text; `(unit)` in a header is read as the unit (`Viability (%)`).
* **Chart blocks.** `type: bar | line | scatter | heat`; wide table: `y: ColA, ColB` (each column is a series); long table: `y: Value` + `series: Group`; `error: SD` (+ `error_kind: sd`) draws +-SD from that column; `sig: Sig` prints the table's own significance marks.
* **Replicates.** Several rows for the same category and series are refused (`DUPLICATE_CATEGORY`) unless you say `agg: mean` (and `error: sd` or `sem` to compute it); the rows are listed in `datamap.csv`, marks are flagged `computed`.
* **Axes.** Bars start at zero (`BAR_NOT_ZERO_BASED` otherwise); `log: yes` needs positive values; the axis must contain every value (`AXIS_CLIPS_DATA`); the unit comes from the header (a different unit in the spec is `UNIT_MISMATCH`). Use separate panels for different measurement units.
* **Long category labels.** Horizontal bars wrap full category names in the left margin and center each label beside its bar. Increase the chart height when a wrapped label triggers a row-height warning. The data map keeps the source category intact.
* **Panels.** Several `=== chart` blocks are laid out on a grid with letters A, B, C (`columns:` and `chart_size: 440x340` in the `=== figure` block set the grid and cell size; check the print size).
* **Update.** Replace the data file and run `figctl.py make`: the same spec is redrawn, `datamap.csv` is rewritten, and `figctl.py diff` lists the marks whose geometry changed.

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
