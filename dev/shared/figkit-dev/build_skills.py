#!/usr/bin/env python3
"""build_skills - assemble the five drawing Skills from figkit-dev (engine + per-skill documents + real example runs).
Usage: python build_skills.py [key ...]      keys: schematic chart pathway apparatus abstract   (default: all)
Build disposable bundles in .build/figures/ using the fictional fixtures.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "../../.."))
OUTPUT = os.path.join(ROOT, ".build", "figures")
PY = os.environ.get("FIG_PY") or sys.executable
ENGINE = ["fk_text.py", "scene.py", "layout.py", "figdraw.py", "fsrc.py", "fspec.py", "domain_evidence.py", "charts.py", "panels.py", "svgedit.py", "figbuild.py", "figctl.py", "selftest.py", "evid.py", "nlib.py", "parse_pdf.py"]

SKILLS = {
    "schematic": dict(name="sci-schematic-ledger", fixture="schematic-fictional", kind="schematic",
                      title="Scientific schematic / relationship diagram with a source ledger"),
    "chart": dict(name="sci-chart-ledger", fixture="chart-fictional", kind="chart",
                  title="Source-data chart with cell-level data map and read-back check",
                  desc="Turn real source data tables (CSV / TSV / XLSX / JSON, or tables read from a paper) into publication charts - bar, grouped bar, line, scatter, heatmap, multi-panel with letters - delivered as a layered editable SVG plus PNG and PDF. "
                       "Every mark carries the table cell it came from (D:table#r4cColumn) and its value; after drawing, each mark is read back through the axis and compared with the cell, so a bar that does not say what the table says cannot ship. "
                       "Checks units from the header, error-bar meaning (SD / SEM / CI), zero-based bars, clipped axes, duplicate categories (explicit `agg: mean` with the rows listed), legend vs series, empty / non-numeric cells, label crowding, print-size and fonts. "
                       "Data change -> `make` rebuilds the same figure and the edit record shows which marks moved. Use for 'plot / redraw / restyle this data' tasks. English and Chinese.",
                  focus="The table is the truth: the chart never contains a number that is not a cell of the table (or an explicitly declared mean of listed rows).",
                  domain=[
                      "**Table anchors.** `D:viability` = the table, `#r3` = row 3, `#cViability` = column, `#r3cViability` = one cell. Columns are matched by header text; `(unit)` in a header is read as the unit (`Viability (%)`).",
                      "**Chart blocks.** `type: bar | line | scatter | heat`; wide table: `y: ColA, ColB` (each column is a series); long table: `y: Value` + `series: Group`; `error: SD` (+ `error_kind: sd`) draws +-SD from that column; `sig: Sig` prints the table's own significance marks.",
                      "**Replicates.** Several rows for the same category and series are refused (`DUPLICATE_CATEGORY`) unless you say `agg: mean` (and `error: sd` or `sem` to compute it); the rows are listed in `datamap.csv`, marks are flagged `computed`.",
                      "**Axes.** Bars start at zero (`BAR_NOT_ZERO_BASED` otherwise); `log: yes` needs positive values; the axis must contain every value (`AXIS_CLIPS_DATA`); the unit comes from the header (a different unit in the spec is `UNIT_MISMATCH`).",
                      "**Panels.** Several `=== chart` blocks are laid out on a grid with letters A, B, C (`columns:` and `chart_size: 440x340` in the `=== figure` block set the grid and cell size; check the print size).",
                      "**Update.** Replace the data file and run `figctl.py make`: the same spec is redrawn, `datamap.csv` is rewritten, and `figctl.py diff` lists the marks whose geometry changed.",
                  ]),
    "pathway": dict(name="pathway-figure-ledger", fixture="pathway-fictional", kind="pathway",
                    title="Biological mechanism / signalling pathway figure with a source ledger",
                    desc="Draw a biological mechanism or signalling pathway from a paper PDF or text (genes, proteins, complexes, ligands, compartments, activation / inhibition / binding / phosphorylation / translocation / feedback) as a layered editable SVG plus PNG and PDF. "
                         "Check named endpoints against a cited clause, including supported active/passive, negated and tentative predicates. Draw unsigned influence with a hollow diamond. "
                         "Compartment bands (extracellular, membrane, cytoplasm, nucleus ...), gene-vs-protein typography, location cues, step order, legend, text fit and export checks, element-level edit record. Use for pathway / mechanism / cascade / regulatory-network figure tasks. English and Chinese.",
                    focus="Arrow semantics decide whether the figure is right: activation `->`, inhibition `-|`, binding `o-o`, phosphorylation `->(P)`, translocation dashed, feedback dashed; type and direction come from the source sentence.",
                    domain=[
                        "**Compartments** are `group` blocks with `kind: compartment` and an `order:` from outside to inside (1 extracellular, 2 membrane, 3 cytoplasm, 4 nucleus ...); the cascade is laid out along that order. An upstream node placed below its target gets `UPSTREAM_BELOW`.",
                        "**Edge types.** `activates` (promotes, induces, upregulates), `inhibits` (represses, blocks, antagonises), `binds` (interacts, recruits, dimerises), `phosphorylates`, `transports` (translocates, imports), `produces`, `feedback`. The source sentence must carry a cue word of that family; a sentence that says *activates* under an `inhibits` edge is `RELATION_TYPE_MISMATCH`.",
                        "**Direction and sign.** For an explicit predicate such as 'Rilo is inhibited by Pavo', draw Pavo to Rilo with a T-bar. A negated predicate, a reversed simple claim or endpoints split across independent clauses receives an error. Other phrasings use cue-based checks and need review.",
                        "**Uncertainty.** Use `A -[unknown_influence]-> B @E003.2` for a stated influence whose sign is unspecified. The edge and legend use a hollow diamond. For 'may activate', keep the positive direction, label it 'proposed' and set `confidence: weak` in the edge block. See [notation and evidence examples](references/domain-guide.md).",
                        "**Genes vs proteins.** `kind: gene` is italic; human symbols are CAPITALS, mouse symbols capitalised (`species: human|mouse` in the figure block); protein names are not italic.",
                        "**Feedback.** Mark the closing edge of a loop with `route: feedback` (drawn dashed, kept out of the layering) so that the cascade still reads top to bottom.",
                        "**Location.** A receptor in the cytoplasm band, or a node placed where the cited clause says otherwise, gives `LOCATION_CHECK`.",
                        "**Indirect / inferred** relations: `confidence: indirect` draws the edge dashed; say so in the label or legend.",
                    ]),
    "apparatus": dict(name="apparatus-route-ledger", fixture="apparatus-fictional", kind="apparatus",
                      title="Experimental apparatus and technical-route diagram with a source ledger"),
    "abstract": dict(name="graphical-abstract-ledger", fixture="abstract-fictional", kind="abstract",
                     title="Graphical abstract with every claim traced to its source",
                     desc="Compose a one-page graphical abstract (problem -> method / mechanism -> result -> conclusion panels in reading order) from a paper PDF, text and data tables, as a layered editable SVG plus PNG and PDF. "
                          "Every claim card cites its source sentence or table cell and is checked for numbers, units, entity names and wording support (an invented gene name, number or unit is refused and the card is left out); key results are big-number callouts with value and unit from the source; "
                          "a panel can embed a data chart (with read-back check) or a small mechanism diagram (arrow types and directions checked). Legend built from what is drawn, text fit, print size, fonts, element-level edit record. Use for graphical abstract / visual summary / TOC graphic tasks. English and Chinese.",
                     focus="A graphical abstract is read in seconds: few short claims, one key number per panel, reading order left to right, and nothing that the paper does not say.",
                     domain=[
                         "**Panels** (`=== panel <id>` with `title`, `role: problem|method|result|conclusion|context`, `order`) are laid out in reading order with arrows between them (`columns:` in the figure block, default one row up to 4 panels).",
                         "**Claim cards** are bullet lines `- text | source: @E010.2 @fig:3`; checked: anchors exist, numbers and units of the text are in the cited text, entity-like names (GENE1, p53, Wnx7 ...) occur there, and at least a third of the content words are supported (`CLAIM_WEAK_SUPPORT`).",
                         "**Key numbers**: `- 47 | value: 47 % | label: viability under Drug Q2 | source: @D:viability#r3cViability`: the big number and its unit must be in the cited text or the table cell (and header).",
                         "**Charts in a panel**: `chart: c1` in the panel block embeds the chart defined by `=== chart c1` (rebuilt at the panel width so its text keeps its size; all chart checks apply).",
                         "**Mini diagram in a panel**: `node` blocks with `group: <panel id>` and the edges between them are drawn as a vertical flow inside the panel and verified like any pathway / schematic.",
                         "**Length**: more than 7 lines in a card is `ITEM_LONG`; more than 4 panels in one row makes the text small (print-size check).",
                     ]),
}

CODE_DOC = {
    "NODE_NO_SOURCE": "a node has no `source:` (mark `generic: yes` for your own wording)", "NODE_NOT_IN_SOURCE": "the node label (or an alias) does not occur in the cited text", "EDGE_NO_SOURCE": "an edge has no source",
    "EDGE_NOT_IN_SOURCE": "the cited text does not mention an endpoint of the edge", "BAD_ANCHOR": "an anchor does not exist in the sources", "ITEM_NO_SOURCE": "a claim card has no source", "ENTITY_NOT_IN_SOURCE": "a name in a claim does not occur in the cited text",
    "QUOTE_NOT_VERBATIM": "a `|| \"quote\"` is not word-for-word in its anchors", "TABLE_MISSING": "data table not found", "COLUMN_MISSING": "column not in the table", "CLAIM_WEAK_SUPPORT": "few content words of a claim occur in the cited text",
    "EDGE_ENDPOINTS_SPLIT": "both endpoints occur in the cited text but never in one sentence", "NODE_BAD_GROUP": "group does not exist", "EDGE_BAD_ENDPOINT": "edge from/to is not a node id", "GROUP_BAD_PARENT": "parent group does not exist",
    "NO_NODES": "the figure has no nodes", "NO_PANELS": "an abstract needs panels", "PANEL_CHART_UNKNOWN": "panel names an undefined chart",
    "RELATION_TYPE_MISMATCH": "the source sentence suggests another relation than the edge type", "DIRECTION_CHECK": "arrow direction may be reversed (active / passive reading)", "RELATION_NOT_STATED": "the sentence names both endpoints but no relation verb",
    "UPSTREAM_BELOW": "an upstream node sits in a lower compartment than its target", "LOCATION_CHECK": "node compartment disagrees with the cited clause", "STEP_NUMBERING": "badges are not 1..N", "STEP_ORDER": "a step number goes backwards along a flow",
    "STEP_BADGE": "badge is not a number", "STEP_VS_SOURCE_ORDER": "step order differs from the order of the source text", "FLOW_ISOLATED": "no edge touches the node", "FLOW_NO_START_OR_END": "the flow has no start or no end",
    "GENE_SYMBOL_CASE": "gene symbol case does not fit the species", "PROTEIN_ITALIC": "protein written in italics", "GENE_TO_GENE": "gene-to-gene edge: consider protein nodes", "PART_OF_SAME_GROUP": "part_of arrow inside one group",
    "ORPHAN_NODE": "node without edges", "SELF_LOOP": "edge from a node to itself", "DUPLICATE_EDGE": "same edge twice", "DUPLICATE_NODE": "same label twice",
    "NUMBER_NOT_IN_SOURCE": "a number is not in the cited text", "VALUE_NOT_IN_SOURCE": "a callout / node value is not in the cited text", "UNIT_NOT_IN_SOURCE": "a unit is not in the cited text", "UNIT_MISMATCH": "chart unit differs from the table header",
    "UNIT_MISSING": "no unit anywhere for the value axis", "UNIT_NOT_IN_TABLE": "unit given by the spec only", "ERROR_KIND_UNSTATED": "error bars without `error_kind`", "ERROR_KIND_NOT_IN_SOURCE": "error kind not found in the cited caption / header",
    "DATA_MAP_MISMATCH": "a mark read back through the axis differs from its cell", "MARK_COUNT": "marks != data points", "MARK_MISSING": "no element for a data point", "AXIS_CLIPS_DATA": "values outside the axis range", "BAR_NOT_ZERO_BASED": "bar axis does not start at 0",
    "LEGEND_MISMATCH": "legend entries differ from the series", "DUPLICATE_CATEGORY": "several rows for one category / series without `agg: mean`", "EMPTY_VALUE": "empty cell (not drawn)", "VALUE_NOT_NUMERIC": "non-numeric cell (not drawn)",
    "NO_DATA": "nothing numeric to draw", "NO_Y": "no value column named", "LOG_NONPOSITIVE": "log axis with zero / negative values", "ORDER_UNKNOWN_CATEGORY": "`order:` names an unknown category", "SCALE_SPAN": "values span > 1000-fold on a linear axis",
    "TOO_MANY_SERIES": "more series than palette colours", "TEXT_OUTSIDE_CANVAS": "text leaves the canvas", "TEXT_OVERFLOWS_BOX": "text does not fit its box", "TEXT_OVERLAP": "two texts overlap", "NODE_OVERLAP": "two nodes overlap",
    "GROUPS_OVERLAP": "sibling groups overlap", "EDGE_THROUGH_NODE": "an edge passes through a node", "EDGE_CROSSINGS": "edge crossings (info)", "LONG_LABEL": "label needs > 4 lines", "LABEL_CROWDED": "axis label does not fit its slot",
    "NODE_WITHOUT_BAND": "node without compartment", "ITEM_LONG": "claim card needs > 7 lines", "PANEL_TITLE_LONG": "panel heading wider than the panel", "VALUE_WIDE": "callout wider than its card", "AXIS_LABEL_LONG": "axis label longer than the axis",
    "AUTO_HORIZONTAL": "bars drawn horizontally because labels did not fit (info)", "LOW_CONTRAST": "text / fill contrast < 4.5:1", "SMALL_TEXT_AT_PRINT_SIZE": "smallest text below the minimum point size at the print width", "TIGHT_MARGIN": "less than 1% margin",
    "BLANK_EXPORT": "exported PNG almost blank", "INK_AT_EDGE": "drawing touches the PNG edge", "PDF_TEXT_NOT_SELECTABLE": "labels not extractable as text from the PDF", "PDF_FONTS_NOT_EMBEDDED": "no font file embedded in the PDF",
    "PDF_FEW_VECTORS": "PDF has few vector drawings", "PDF_CHECK_FAILED": "PDF could not be read", "SVG_DUPLICATE_IDS": "duplicate ids in the SVG", "SVG_NO_TEXT": "SVG without <text>", "SVG_FEW_LAYERS": "fewer than 2 layers", "SVG_INVALID": "SVG does not parse",
    "CJK_FONT_MISSING": "CJK text but no CJK font", "NO_FONT": "no Latin font file", "QUARANTINED": "an element failed verification and is NOT drawn (info)",
}

LICENSE = """MIT License

Copyright (c) 2026 EXIST-D

Permission is hereby granted, free of charge, to any person obtaining a copy of this software and associated documentation files (the "Software"), to deal in the Software without restriction, including without limitation the rights to use, copy, modify, merge, publish, distribute, sublicense, and/or sell copies of the Software, and to permit persons to whom the Software is furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY, FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM, OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE SOFTWARE.
"""

SPEC_FORMAT = """# Spec block format

`figctl.py spec` reads **blocks** on stdin. A block starts with `=== <kind> <id>` and holds `key: value` lines (a line that starts with a space continues the previous value). Send as many blocks as you like in one call;
a block whose id already exists **replaces** that object; `=== drop <id>` removes an object and every edge that touches it. Every call is verified against the sources, rebuilt, saved (so something is always delivered) and recorded as a version.

## Anchors (where something comes from)
| anchor | meaning |
|-|-|
| `E012` / `E012.3` | paragraph / sentence 3 of paragraph E012 of a PDF or text source (`figctl.py read E012` lists the sentences) |
| `E010-E014` | range (only for `read`) |
| `fig:3` `tab:2` `p:5` `sec:s4` | caption of figure 3 / table 2 / whole page 5 / section |
| `D:name` `D:name#r4` `D:name#cValue` `D:name#r4cValue` | a data table / row 4 / column Value / one cell (rows count from 1 below the header; the unit in a header such as `Value (mg/L)` is read as the unit). The tables of a PDF are available as `D:T1` (= `tab:1`), `D:T2` ... converted best-effort: merged cells stay as the parser found them, check with `read tab:1` |

`source: @E012.3 @fig:2` cites anchors; `source: @E012.3 || "word for word quote"` adds a verbatim quote that must occur in the anchors.

## === graph   (the fast way: one line per relation; recommended for schematics, pathways, apparatus and routes)
```
=== graph
group nuc | Nucleus | compartment | 4                 group <id> | <label> | <kind> [| <order>] [| <parent>] [| @anchors]
node axn | Axn-GSK | complex | cyto | @E003.1 | alias: destruction complex | badge: 2       node <id> | <label> | <kind> [| <group>] [| @anchors] [| alias: a; b] [| badge: n] [| value: 5 mg]
in cyto: Dvlx, Bcat1                                  put nodes into a group (creates them if needed)
Frzl2 -> Dvlx @E002.2                                 A <arrow> B [: edge label] @anchors [|| "verbatim quote"] [!indirect] [!feedback] [!ack why]
Dvlx -| axn @E003.1                                   A and B are node ids or labels; a new label creates a node (`MYCX{gene}` sets its kind)
```
arrows: `->` activates | `-|` inhibits | `--` binds | `-P->` phosphorylates | `~>` transports | `=>` flows / produces | `..>` indirect (dashed) | `-[type]->` any edge type (`-[association]->`, `-[part_of]->`, `-[precedes]->`).
A node created by a relation line gets that line's anchors (its label must occur in them); a `node` line with the label of an existing node updates it. The graph block can be sent several times: relations with the same two ends replace each other.

## === figure
`kind` schematic | pathway | apparatus | route | chart | abstract; `title`; `species` human|mouse|rat; `lang` en|zh; `width_mm` (print width, default 180); `dpi` (default 300); `min_font_pt` (default 6); `font` (px, default 15); `max_node_w`; `mode` bands|tb|lr (layout);
`direction: LR`; `columns` (chart grid / abstract panels per row); `chart_size: 440x340`; `bg`; `numbered_steps: yes`.

## === group <id>
`label`; `kind` compartment (a horizontal band, ordered by `order`) | lane | container (a dashed box around its members) | stage | panel; `parent` (nesting); `order` (number); `source`; `fill`; `reason`; `ack`.

## === node <id>
`label` (the source's words; `*italic*`, `_{sub}`, `^{sup}` markup allowed: `H_{2}O`); `alias` (synonyms that occur in the source: `alias: MFC; mass flow controller`); `kind` gene | protein | complex | molecule | process | step | device | material | input | output | cell | organelle | result | text;
`group`; `badge` (step number); `value` (a number with unit that must be in the cited text); `generic: yes` (your own wording: allowed, but listed in exceptions); `italic`; `fill`; `stroke`; `source`; `reason`; `ack`.

## === edge <id>
`from`, `to` (node ids); `type` activates | inhibits | binds | phosphorylates | transports | produces | flows | precedes | feedback | part_of | association; `label`; `confidence: indirect` (dashed); `route: feedback` (closing edge of a loop, kept out of the layering); `source` (must name BOTH endpoints in one sentence); `reason`; `ack`.

## === legend
`show: yes|no`; bullet lines `- label | #fill | #stroke` add custom entries. The legend is otherwise built from the node kinds and edge types that are drawn.

## === chart <id>
`type` bar | line | scatter | heat; `data: D:table`; `x` (category / x column); `y` (value column, or a comma list for a wide table); `series` (long tables); `error` (a column, or `sd`|`sem` with `agg: mean`); `error_kind` sd | sem | ci95 | range;
`sig` (column with significance marks); `agg: mean` (duplicate rows -> mean, rows listed); `title`; `xlabel`; `ylabel`; `unit`; `log: yes`; `ymin`; `ymax`; `orient: h`; `values: yes` (print the cells); `order: A, B, C`; `colors: Series=#009E73`; `legend: bottom|right`; `size: 640x420`; `source` (caption sentence, e.g. the one saying what the error bars are).

## === panel <id>   (graphical abstract)
`title`; `role` problem | method | result | conclusion | context; `order`; `chart: <chart id>`; bullet lines `- text | source: @E010.2 @fig:3` (claim card) or `- 47 | value: 47 % | label: what it measures | source: @D:t#r3cVal` (key number).
`node` blocks with `group: <panel id>` and the `edge` blocks between them are drawn as a small flow inside the panel.

## === edit <id>   (only `figctl.py edit`, for an SVG that came with the task)
`op` set_text | set_attr | recolor | move | delete | add_text; `target` (element id or locator such as `text[3]`; `figctl.py inventory` lists them); `text`; `name` + `value`; `from` + `to` (hex colours); `dx` + `dy`; `reason` (required); `source: @anchor`.
Numbers in new text must be in the old text or in a cited anchor; a refused edit changes nothing.

## Acknowledging a warning
Warnings (not errors) on a node / edge / group can be accepted with `ack: why this is right` on that block: they leave `exceptions` and are recorded in `source_map.md`.
"""

EXPORT_PRESETS = """# Export presets and what the checks mean

| need | how |
|-|-|
| journal single column ~85 mm / double ~180 mm | `width_mm: 85` or `180` in the figure block; the check prints the smallest text in pt at that width and the width at which it reaches the minimum |
| 300 / 600 dpi PNG | `dpi: 600`; the file carries the dpi; `png_size_px` is in `result.json` |
| vector | `figure.svg` (layered, text as `<text>`) and `figure.pdf` (vector drawing, text selectable, TTF fonts embedded) are always written |
| TIFF | write `TIFF` or `tiff` in the work order text (or `CMYK`): `figure.tiff` (LZW) is added; CMYK is a naive conversion without ICC profile and is listed in `exceptions` |
| EPS | needs ghostscript (`gs`); otherwise listed in `exceptions` and the vector PDF / SVG stand in |
| minimum font | `min_font_pt: 6` (default); `SMALL_TEXT_AT_PRINT_SIZE` when text would print smaller |
| fonts | Latin text uses Arial / Liberation Sans / DejaVu Sans (whatever `probe` finds); Chinese / Japanese text needs a CJK font (Noto Sans CJK, PingFang, Heiti ...); without one `CJK_FONT_MISSING` is an error |
| colour | sRGB; palette Okabe-Ito (colour-blind safe); series differ by shape as well as colour; text contrast >= 4.5:1 is checked on node boxes |

PNG and PDF are produced by the skill's own renderers from the same scene as the SVG, so all three agree; an SVG that came with the task is exported through rsvg-convert / inkscape / LibreOffice when present, otherwise through pymupdf (fonts replaced by Times - flagged in the record).
"""


CODE_DOC.update({
    "INFLUENCE_AMBIGUOUS": "different assertions about one pair share the citation; select the sentence supporting the intended condition",
    "INFLUENCE_UNVERIFIED": "a directed influence of unspecified sign needs a source predicate linking both endpoints",
    "INFLUENCE_NO_JOINT_CLAUSE": "the proposed endpoints occur in different assertions",
    "INFLUENCE_REVERSED": "the subject and target of an explicit signed predicate were swapped",
    "INFLUENCE_NEGATED": "the source negates the predicate drawn as a positive finding",
    "INFLUENCE_TENTATIVE": "the source qualifies the finding; use a qualified edge and label",
    "STREAM_REVERSED": "stream endpoints run against the cited transfer",
    "STREAM_UNVERIFIED": "no single clause supports both endpoints, transfer and selected medium",
    "STREAM_INACTIVE": "the source explicitly denies the transfer",
    "STREAM_UNCERTAIN": "the source leaves the transfer unconfirmed",
    "MEMBERSHIP_UNVERIFIED": "the cited assertion does not establish the member's immediate container",
    "CONDITION_UNIT_MISMATCH": "a condition number and its unit do not occur together in the cited material",
})


def checks_md():
    sys.path.insert(0, HERE)
    import figctl
    out = ["# Checks and issue codes", "", "Every verification problem has a **level** (`error` = the element is left out of the figure / the status cannot be `success`; `warn` = listed in `exceptions` unless acknowledged with `ack:`; `info`) and a **code**.",
           "`result.json` -> `compliance_checks` groups them; `issues.json` lists every single one with its locator.", ""]
    for name, codes in figctl.CHECK_GROUPS:
        out.append("## %s" % name)
        for c in sorted(codes):
            out.append("- `%s` - %s" % (c, CODE_DOC.get(c, "see the message")))
        out.append("")
    out += ["## Other facts recorded", "- `legend_present`, `deterministic_rebuild` (the saved spec rebuilds the identical SVG), `edit_record_present`, `png_facts`, `pdf_facts` in `compliance_checks`.",
            "- status: `success` only if no error-level issue and no failed check and the figure is not a draft; `partial` otherwise (reasons in `exceptions`); `failed` (no figure could be built); `cannot_determine` (no readable source).", ""]
    missing = [c for _, cs in figctl.CHECK_GROUPS for c in cs if c not in CODE_DOC]
    if missing:
        print("note: codes without a description:", ", ".join(sorted(missing)))
    return "\n".join(out)


def skill_md(k, c):
    new_workflow = {
        "chart": "Retain missing values in the original table. A line has a gap at an explicitly blank, NA, N/A or NaN observation; remaining line segments link back to their actual cells. Inspect neighbouring points in the SVG and datamap. Independently sampled series can use different x positions.",
        "pathway": "For condition-specific signs use a separate named edge block with `condition: <exact source phrase>` and `source: @E…`. The edge caption keeps the condition visible. The source must name both endpoints and the condition in the same assertion. Compare two conditions separately before interpreting opposing signs.",
        "abstract": "On a numerical panel, append `| context: Group; Time` to select row labels from the same measurement row as the cited cell. `context: Group=control; Time` additionally checks a stated group. Use original column names. A contradictory group or ambiguous row omits only that callout. Long panel headings wrap above the body.",
    }
    d = "\n".join("* " + x for x in [new_workflow[k], *c["domain"]])
    return """---
name: %(name)s
description: "%(desc)s"
---

# %(name)s

%(title)s. Input: the case's source material (paper PDF, text, data tables, an SVG to edit) and `artifacts/figure-workorder.json`. Output (`/app/output`): `figure.svg` (layered, editable text), `figure.png`, `figure.pdf`, `figure.source.json` (the spec that rebuilds it),
`source_map.md|json` (every element -> the source text it came from), `edit_record.md|json` (versions + element diff), `issues.json`, `result.json` (all `output_contract` fields + `case_id`).
**%(focus)s** Nothing here calls a model or the network; every element is checked against the sources by rules, and an element that fails is left out of the figure and listed.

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
kind: %(kind)s
title: What the figure shows
=== graph
group g1 | First zone | %(gkind)s | 1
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

## %(title_dom)s: specifics
%(domain)s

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
""" % dict(name=c["name"], desc=c["desc"].replace('"', "'"), title=c["title"], focus=c["focus"], domain=d, title_dom=k.capitalize() if k != "abstract" else "Graphical abstract",
         kind=c["kind"] if c["kind"] not in ("chart", "abstract") else "schematic", gkind="compartment" if c["kind"] == "pathway" else "container")


def readme_md(k, c, transcript_note):
    return """# %(name)s

%(title)s - a Skill for agents (SKILL.md) plus the scripts it calls. Part of the "SH" figure-ledger family (same engine, five task-specific Skills). MIT licence.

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
%(tested)s

## Not tested / known limits
* Only invented inputs and one public open-access PDF (parse + index + relation candidates, no mechanism figure was drawn from it) were used: the real cases may contain layouts the verifier is too strict or too lax about (use `ack:` / `alias:`).
* Relation cues are word lists (English and Chinese); a relation stated in other words gets `RELATION_NOT_STATED` (a warning) and needs your reading. Direction checks understand simple active / passive sentences only.
* The layout engine handles layered flows with bands and containers; very dense graphs (> ~25 nodes) may show edge detours and crossings (reported as `EDGE_CROSSINGS` / `EDGE_THROUGH_NODE`).
* Editing a foreign SVG is element-level (text, attributes, colours, moves, deletes), not a redraw; the export of such an SVG depends on the renderer found (LibreOffice / rsvg / inkscape / pymupdf) and is flagged.
* CMYK TIFF is a naive conversion (no ICC); EPS needs ghostscript. No Illustrator / Inkscape project files.
* Data files: CSV / TSV (also `;`-separated with decimal commas like `1,5`), JSON lists of records (also inside `material.json`) and XLSX are read; XLSX without `openpyxl` goes through a minimal reader that was not tested on real workbooks; numbers such as `1.234,5` are refused (flagged, not drawn).
* The skill does not do statistics (no tests, no p-values; a mean / SD of listed duplicate rows only when you ask) and does not judge scientific correctness beyond what the source text says.
%(transcript)s
## Licence
MIT (LICENSE.txt). Public repository: see GITHUB_URL.txt.
""" % dict(name=c["name"], title=c["title"], tested=TESTED[k], transcript=transcript_note)


TESTED = {
    "chart": """* Fictional tables (viability with SD and significance marks, growth curves, expression matrix): grouped bar with error bars and significance, line chart with numeric x, heatmap with colour bar, two-panel figure with letters; every mark read back (max error 0.0).
* Failure paths: missing column, duplicate categories without `agg`, `agg: mean` with computed SD and listed rows, non-numeric / empty cells, unit mismatch, bar axis not starting at zero, clipped axis, unknown category order.
* Layout: long category labels switch to horizontal bars, legend moves below narrow charts, print-size warning with the width at which the minimum point size is reached.
* Exports: SVG layered with `data-src` / `data-value` on every mark, PNG at 300 / 600 dpi, PDF vector with selectable text, rotated axis label in all three; selftest 100%.
* Data update: one changed cell, `make` redraws the same spec, the edit record lists the moved mark (`data update` version with the file hashes).
* SVG that came with the task edited in place; Chinese labels with a CJK font.""",
    "pathway": """* Fictional Wnx7 signalling text (extracellular / membrane / cytoplasm / nucleus bands, binding, activation, inhibition, feedback loop): status `success`; feedback edge drawn dashed, kept out of the layering; edge lanes for long routes.
* Failure paths: invented gene name (`NODE_NOT_IN_SOURCE`, left out of the SVG and the PNG), activation drawn as inhibition (`RELATION_TYPE_MISMATCH`), reversed arrow (`DIRECTION_CHECK`), wrong anchor, number not in source, compartment contradicting the clause (`LOCATION_CHECK`).
* Chinese pathway text (Chinese relation cues, CJK labels in PNG and PDF).
* One real open-access PDF (eLife, CC BY, 26 pages): parse, anchors, relation candidates (a neuro-imaging paper, so no pathway was drawn from it).
* Exports: SVG layered, PNG, PDF selectable text, deterministic rebuild; selftest 100%.""",
    "abstract": """* Fictional Wnx7 abstract: three panels (problem with a mini pathway diagram, mechanism claims, result with a key number and an embedded bar chart with error bars); every claim checked against its anchors; status `success`.
* Failure paths: claim with an invented gene name and number (`ENTITY_NOT_IN_SOURCE`, `NUMBER_NOT_IN_SOURCE`, card left out), unit not in source, wrong anchor, weakly supported wording.
* Embedded chart rebuilt at the panel width with the legend below; mini diagram legend merged into the figure legend.
* Exports: SVG layered, PNG, PDF selectable text, deterministic rebuild; selftest 100%.""",
}


def sh(cmd, env, stdin=None, cwd=None):
    return subprocess.run(cmd, input=stdin, capture_output=True, encoding="utf-8", env=dict(env, PYTHONIOENCODING="utf-8", PYTHONDONTWRITEBYTECODE="1"), cwd=cwd, timeout=900)


def build_one(k):
    c = SKILLS[k]
    paired = k in ("schematic", "apparatus")
    sub = os.path.join(OUTPUT, c["name"])
    if os.path.isdir(sub):
        shutil.rmtree(sub)
    for d in ("scripts", "references", "examples/input", "examples/output"):
        os.makedirs(os.path.join(sub, d))
    for f in ENGINE:
        shutil.copy(os.path.join(HERE, f), os.path.join(sub, "scripts", f))
    if paired:
        for f in ("svg_plan.py","svg_ports.py","svg_browser.py"):
            shutil.copy(os.path.join(HERE, f), os.path.join(sub, "scripts", f))
    fx = os.path.join(HERE, "fixtures", c["fixture"])
    for f in os.listdir(fx):
        if f == "domain-guide.md":
            shutil.copy(os.path.join(fx, f), os.path.join(sub, "references", f))
        elif f in ("spec.txt", "bad-spec.txt", "expected.json", "review-cases.json"):
            shutil.copy(os.path.join(fx, f), os.path.join(sub, "examples", f))
        else:
            shutil.copy(os.path.join(fx, f), os.path.join(sub, "examples", "input", f))
    version = "1.7.0" if k in ("schematic", "apparatus") else "1.3.0"
    json.dump({"name": c["name"], "default_kind": c["kind"], "focus": c["title"], "version": version, "family": "SH figure ledger"}, open(os.path.join(sub, "skill.json"), "w"), indent=1)
    open(os.path.join(sub, "LICENSE.txt"), "w").write(LICENSE)
    release_url = "https://github.com/EXIST-D/SH-bohrium-cugb-skills/tree/main/skills/cugb-p2/" + c["name"]
    open(os.path.join(sub, "GITHUB_URL.txt"), "w").write(release_url + "\n")
    guide = os.path.join(fx, "domain-guide.md")
    format_text = SPEC_FORMAT
    if k == "apparatus":
        format_text += "\nSee [apparatus flow examples](domain-guide.md) for typed transfers and interface checks.\n"
    elif os.path.exists(guide):
        with open(guide, encoding="utf-8") as fh:
            format_text += "\n\n" + fh.read()
    if paired:
        format_text = format_text.replace("set_text | set_attr", "set_text | replace_text (old + text) | set_attr")
    if k == "apparatus":
        format_text = format_text.replace(" | result | text;", " | result | decision | text;").replace(" | feedback | part_of | association; `label`;", " | feedback | part_of | association | material_flow | signal_flow | energy_flow; `label`; `from_port`; `to_port`; `condition`;")
    open(os.path.join(sub, "references", "spec-format.md"), "w", encoding="utf-8").write(format_text)
    open(os.path.join(sub, "references", "export-presets.md"), "w").write(EXPORT_PRESETS)
    open(os.path.join(sub, "references", "checks.md"), "w").write(checks_md())
    # ---- run the example for real
    work = os.path.join(OUTPUT, "_examples", k)
    shutil.rmtree(work, ignore_errors=True)
    os.makedirs(work)
    inp, wk, out = [os.path.join(work, d) for d in ("in", "work", "out")]
    shutil.copytree(os.path.join(sub, "examples", "input"), inp)
    env = dict(os.environ, FIGCTL_INPUT=inp, FIGCTL_WORK=wk, FIGCTL_OUT=out)
    fc = os.path.join(sub, "scripts", "figctl.py")
    def portable(s):
        for local, target in ((inp, "/input"), (out, "/app/output"), (wk, "/app/work/figctl"), (work, "/tmp/example")):
            s = s.replace(local, target)
        return re.sub(r"(/(?:input|app/output|app/work/figctl|tmp/example))(?:\\[\w.-]+)+", lambda m: m[0].replace("\\", "/"), s)

    def portable_values(obj):
        if isinstance(obj, str):
            return portable(obj)
        if isinstance(obj, list):
            return [portable_values(item) for item in obj]
        if isinstance(obj, dict):
            return {key: portable_values(value) for key, value in obj.items()}
        return obj
    log = []
    steps = [("prepare", ["prepare"], None), ("spec (the figure)", ["spec"], open(os.path.join(sub, "examples", "spec.txt")).read()), ("make", ["make"], None),
             ("spec (an invented element, on purpose)", ["spec", "--label", "invented element on purpose"], open(os.path.join(sub, "examples", "bad-spec.txt")).read()), ("rollback", None, None), ("make", ["make"], None)]
    good = None
    for n_, (title, args, stdin) in enumerate(steps):
        if title == "spec (an invented element, on purpose)":
            good = sorted(f[:-5] for f in os.listdir(os.path.join(wk, "versions")) if f.endswith(".json"))[-1]
        if title == "rollback":
            args = ["rollback", "--to", good]
        r = sh([PY, fc] + args, env, stdin)
        if r.returncode:
            raise RuntimeError("%s: %s\n%s" % (title, r.stdout[-800:], r.stderr[-800:]))
        log.append("## $ figctl.py %s%s\n\n```\n%s\n```\n" % (" ".join(args), "  < blocks" if stdin else "", (r.stdout + r.stderr).strip()[-3500:]))
        if n_ == 2:
            res = json.load(open(os.path.join(out, "result.json")))
            for f in ("figure.svg", "source_map.md", "edit_record.md"):
                shutil.copy(os.path.join(out, f), os.path.join(sub, "examples", "output", f.replace("figure.svg", "figure.example.svg.txt").replace("source_map.md", "source_map.example.md").replace("edit_record.md", "edit_record.example.md")))
            if k == "apparatus":
                shutil.copy(os.path.join(out, "stream_register.csv"), os.path.join(sub, "examples", "output", "stream_register.example.csv"))
            res2 = portable_values(res)
            res2["_example_notice"] = "EXAMPLE produced from invented material by the skill author - not an organiser case, not a score"
            json.dump(res2, open(os.path.join(sub, "examples", "output", "result.example.json"), "w"), ensure_ascii=False, indent=1)
            expected = json.load(open(os.path.join(sub, "examples", "expected.json")))
            print("[%s] example status: %s (expected %s)" % (k, res["status"], expected["status"]))
    open(os.path.join(sub, "examples", "run_transcript.md"), "w").write(
        "# Real transcript of the example run (invented material; commands run in order; times and temp paths vary)\n\n" + portable("\n".join(log)))
    open(os.path.join(sub, "examples", "README.md"), "w").write(
        "# Examples (fictional - not organiser cases, no scores)\n\n* `input/` - an invented source (`source.txt` / CSV tables), `case.json`, `figure-workorder.json`, `task.md` written by the skill author.\n* `spec.txt` - the blocks submitted with `figctl.py spec`.\n"
        "* `bad-spec.txt` - blocks with an invented element: refused, left out of the figure, status `partial`.\n* `expected.json` - what `scripts/selftest.py` expects.\n* `output/` - `result.example.json`, `figure.example.svg.txt` (an SVG, renamed .txt because the platform pre-check accepts text types only), `source_map.example.md`, `edit_record.example.md` from the run in `run_transcript.md`.\n"
        "\nRun it yourself: `python3 scripts/selftest.py`, or copy `input/` to a folder and use `FIGCTL_INPUT=<that folder> python3 scripts/figctl.py prepare`.\n")
    extra = {
        "chart": "若多行是同一独立样本的重复读数，在 chart 块指定 sample: 样本编号列、agg: mean 和 error: sem 或 sd。先求样本内平均，再按独立样本等权合并。datamap.json 中的 sample_rows 可逐样本核对原始行。",
        "pathway": "同一实体在两个区室时，在 graph 块分别声明不同 ID，例如 node c | Pigment | molecule | cyt 和 node n | Pigment | molecule | nuc。用 c ~> n 及原文锚点表示转运，锚点须给出实体和从起始区室到目标区室的移动。区室名称采用原文用词。",
        "abstract": "给定数值和单位时，尽量引用同一个数据单元格。多锚点不能把不同单元格里的数字和单位拼成结论。嵌入面板的示意图也会剔除缺乏依据的节点和依赖它们的连线。",
    }
    if paired:
        shutil.copy(os.path.join(HERE, "verify_print_ports.py"), os.path.join(sub, "scripts"))
        shutil.copy(os.path.join(HERE, "demo_bound_edit.py"), os.path.join(sub, "scripts"))
        shutil.copy(os.path.join(HERE, "guides", k + ".md"), os.path.join(sub, "SKILL.md"))
        readme = """# %s

[任务操作说明](SKILL.md) · [规格字段](references/spec-format.md) · [导出参数](references/export-presets.md) · [检查代码](references/checks.md)

## 安装

使用 Python 3.9 或更高版本，安装 PyMuPDF、Pillow、lxml 和 NumPy。可选安装 openpyxl 读取 XLSX。需要 OCR 的扫描件须另配识别工具。已有 SVG 的导出可使用 Inkscape、rsvg-convert 或 LibreOffice。准备可用的拉丁字体和适合材料的中文字体。运行 `python scripts/figctl.py probe` 查看本机能力。

## 本地复测

在 Skill 根目录运行 `python scripts/demo_bound_edit.py <新目录>`，可查看虚构光学案例的原图、绑定方案及最终 SVG、PNG、PDF。安装 Playwright 与 Chromium 可回读实际 CSS、端点和箭头，并按工单宽度打印矢量 PDF。程序也会查找系统 Chromium、Chrome 或 Edge。可用 `FIGCTL_BROWSER=none` 复测离线路径，查看结果中记录的导出器和限制。

在 Skill 根目录运行 `python scripts/selftest.py`。它从合成材料生成可编辑图和预览，检查已知错误输入的处理。运行 `python scripts/verify_print_ports.py . <新目录> --check` 可保留专项案例的产物和 metrics.json。最小调用、输入及一次真实运行输出见 [examples](examples/README.md)。

独立运行可设置 FIGCTL_INPUT、FIGCTL_WORK 和 FIGCTL_OUT，分别指定材料、工作文件和成品目录。分句与关系识别使用词法规则，跨句指代、复杂条件和设备别名需要回看材料。多 PDF 时默认索引最大的文件，其他来源须单独核实。外部 SVG 的文字和箭头效果依赖实际渲染器。许可证见 [LICENSE.txt](LICENSE.txt)。
""" % c["name"]
    else:
        doc = skill_md(k, c)
        insertion = doc.index("\n## ", doc.index("---", 4))
        doc = doc[:insertion] + "\n\n" + extra[k] + "\n" + doc[insertion:]
        with open(os.path.join(sub, "SKILL.md"), "w", encoding="utf-8") as fh:
            fh.write(doc)
        readme = readme_md(k, c, "\n## Real run\n`examples/run_transcript.md` is the console output of the example run (invented material).\n")
    with open(os.path.join(sub, "README.md"), "w", encoding="utf-8") as fh:
        fh.write(readme)
    # ---- selftest from the packaged copy
    r = sh([PY, os.path.join(sub, "scripts", "selftest.py")], dict(os.environ))
    print("[%s] selftest rc=%d\n%s" % (k, r.returncode, (r.stdout + r.stderr) if r.returncode else "\n".join(r.stdout.strip().splitlines()[-4:])))
    n = sum(len(f) for _, _, f in os.walk(sub))
    size = sum(os.path.getsize(os.path.join(a, f)) for a, _, fs in os.walk(sub) for f in fs)
    print("[%s] %d files, %d KB" % (k, n, size // 1024))
    return r.returncode


if __name__ == "__main__":
    keys = sys.argv[1:] or list(SKILLS)
    rc = 0
    for k in keys:
        rc |= build_one(k)
    sys.exit(rc)
