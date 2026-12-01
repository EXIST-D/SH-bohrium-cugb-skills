# sci-schematic-ledger

Scientific schematic / relationship diagram with a source ledger - a Skill for agents (SKILL.md) plus the scripts it calls. Part of the "SH" figure-ledger family (same engine, five task-specific Skills). MIT licence.

## What it is
A source-bound figure builder: you (the agent) read the case's sources, write the figure as short text blocks, and the tool verifies every element against the sources, lays the figure out, exports SVG / PNG / PDF from one scene, checks the exports and writes the records
(source map, edit record, `result.json`). It never calls a model; it refuses what the sources do not support instead of drawing it.

## Install / run
Copy this folder to `/skills/weekly-skill` (or anywhere). `python3 scripts/figctl.py probe` then `python3 scripts/selftest.py`. Dependencies: Python 3.9+, pymupdf, Pillow, lxml, numpy (optional openpyxl; LibreOffice / rsvg-convert / inkscape only for exporting an SVG that came with the task).
Fonts: Arial / Liberation Sans / DejaVu Sans for Latin; a CJK font (Noto Sans CJK, PingFang, Heiti, SimHei) for Chinese labels.

## Files
`SKILL.md` (how an agent uses it) - `scripts/` (`figctl.py` CLI; `fsrc` sources and anchors; `fspec` blocks and verification; `layout`, `figdraw` layered layout and drawing; `charts` data -> marks with read-back; `panels` multi-panel and abstract; `svgedit` in-place SVG edit; `figbuild` exports, checks, records;
`scene` own SVG / PNG / PDF exporters; `fk_text` font metrics; `evid`, `nlib`, `parse_pdf` PDF -> evidence units with anchors; `selftest`) - `references/` (`spec-format.md`, `checks.md`, `export-presets.md`) - `examples/` - `skill.json`.

## Method in one page
1. **Anchors.** PDFs are parsed into paragraphs / sentences (`E012.3`), captions (`fig:3`), tables (`tab:2`); data tables get cell anchors (`D:table#r4cValue`). Anything drawn cites anchors.
2. **Verification by rules** (no model): label in cited text, both endpoints in the cited sentence with a relation word of the right family, direction vs voice, numbers and units, error-bar meaning, entity-like names in claims, compartments, step order.
3. **Quarantine.** An element with an error is left out of the drawn figure, kept in the source spec, and listed in `exceptions`.
4. **One scene, three exports.** SVG (named layers, text as `<text>`, ids and `data-src` on every entity), PNG (own renderer, dpi in the file), PDF (vector, TTF fonts embedded). Checks read the exports back (pixels, selectable text, fonts).
5. **Records.** `source_map` (element -> source text), `datamap` (mark -> cell, read-back value), `edit_record` (versions, element-level diff, reasons), `result.json` with every `output_contract` field.
6. **Honest status.** `success` only when nothing failed; otherwise `partial` / `failed` / `cannot_determine` with the reasons.

## Tested (all inputs are invented or public; none is an organiser case; no score is claimed)
* A real open-access paper (eLife, CC BY): a relationship schematic of the findings behind its Figure 3 (event contrasts -> cerebellar and cerebral regions, 8 relations) written as one `graph` block in 3 calls; the verifier caught a label that its sentence did not contain ("lateral cerebellar hemispheres" vs "cerebellar hemispheres") and an alias fixed it; parallel target groups are laid out side by side.
* Fictional "monitoring platform" text: nested containers (platform > edge layer / cloud layer), flows with labels, sibling containers separated, title and container labels not overlapping; status `success`, 0 errors.
* Failure paths: invented component name (`NODE_NOT_IN_SOURCE`, left out of the SVG), edge whose sentence does not mention an endpoint, wrong anchor, relation type contradicting the sentence, duplicate labels.
* Exports: SVG valid and layered, PNG pixel checks, PDF text selectable + fonts embedded, rebuild identical (deterministic), selftest 100%.
* Edit of an SVG in place (set_text / recolor / delete; refused edits for an invented number and an unknown target; 91% of leaf elements untouched), LibreOffice export of the edited SVG.
* Chinese labels with a CJK font (PNG and PDF).

## Not tested / known limits
* Only invented inputs and one public open-access PDF (parse + index + relation candidates, no mechanism figure was drawn from it) were used: the real cases may contain layouts the verifier is too strict or too lax about (use `ack:` / `alias:`).
* Relation cues are word lists (English and Chinese); a relation stated in other words gets `RELATION_NOT_STATED` (a warning) and needs your reading. Direction checks understand simple active / passive sentences only.
* The layout engine handles layered flows with bands and containers; very dense graphs (> ~25 nodes) may show edge detours and crossings (reported as `EDGE_CROSSINGS` / `EDGE_THROUGH_NODE`).
* Editing a foreign SVG is element-level (text, attributes, colours, moves, deletes), not a redraw; the export of such an SVG depends on the renderer found (LibreOffice / rsvg / inkscape / pymupdf) and is flagged.
* CMYK TIFF is a naive conversion (no ICC); EPS needs ghostscript. No Illustrator / Inkscape project files.
* Data files: CSV / TSV (also `;`-separated with decimal commas like `1,5`), JSON lists of records (also inside `material.json`) and XLSX are read; XLSX without `openpyxl` goes through a minimal reader that was not tested on real workbooks; numbers such as `1.234,5` are refused (flagged, not drawn).
* The skill does not do statistics (no tests, no p-values; a mean / SD of listed duplicate rows only when you ask) and does not judge scientific correctness beyond what the source text says.

## Real run
`examples/run_transcript.md` is the console output of the example run (invented material).

## Licence
MIT (LICENSE.txt). Public repository: see GITHUB_URL.txt.
