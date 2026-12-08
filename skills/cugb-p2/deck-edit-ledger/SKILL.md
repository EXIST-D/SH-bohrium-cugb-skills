---
name: deck-edit-ledger
description: "Generate an academic slide deck from a paper OR edit an existing deck (starting-deck.pptx) without damaging it: rewrite for a new audience, compress or expand, translate, add or remove slides, insert a figure or table from the paper, replace a picture. Edits keep the deck's own master, layouts and formatting; slides nobody asked to change stay byte-identical (checked); numbers, units and required terms are preserved unless an edit declares what it drops; new numbers must cite the paper; an edit that breaks a rule is refused and the deck is left as it was; every change is versioned with before/after, reason and source, and can be rolled back. Delivers presentation.pptx, a real PDF/PNG render, change log, diff, time plan, claim-source map and an honest result.json. Use whenever a task says edit / revise / adapt / update / compress / translate a presentation, or generate slides from a paper, and the result must be editable, traceable and template-faithful. English and Chinese."
---

# deck-edit-ledger

Two modes, one tool (`pslide.py`), picked from the input:
* **edit** - a starting deck is given (`starting-deck.pptx`): you change it with small, checked operations; everything you do not touch stays exactly as it was.
* **generate** - no starting deck: build a new deck from the paper inside the template (the evidence-ledger workflow: `read` -> `ingest` slides -> `make`).

Nothing calls a model or the network. Not for: deciding the science, polishing prose beyond the task, drawing new figures.

## Working with batches

After an edit, check the printed slide IDs flagged for intersecting text. If the workorder permits reflowing the contents of an affected slide, send one `restore_layout` block for its stable ID. The operation uses the actual layout’s body rectangle to separate the body, one optional native table or picture, caption and source. The following export shows the result. If only one object is authorized, address its ID with `place_shape` instead. A content-only workorder can leave an inherited layout problem to be recorded in the exceptions. See the runnable example under **Restore a template body** in `references/edit-ops.md`.

Duplicating a slide keeps its layout, background, links and speaker notes. Supported charts and embedded workbooks are copied independently. Check the exported copy before editing it further. When a workorder supplies a CSV for an existing simple chart, use `replace_chart_data` to update the native chart and independent workbook and record the input rows. When the workorder names a specific paper panel, use `replace_picture` with the physical `pdf_page`, its `box_pt`, the required `inside` labels and a source `quote`. Use `replace_panel_bundle` when the caption and notes must agree with the new picture. It checks all three together against the saved PPTX and the real PDF before accepting the operation. See the exact panel examples in `references/edit-ops.md` and inspect `panel_audit.json`.

Each generate-mode `ingest` saves the current plan, rebuilds the deck and refreshes the deliverables. Use `ingest --no-make` to defer a render. Once your slides cover the core roles or meet the requested count, leftover automatic slides are removed. Figure-panel references such as Figure 2c resolve to the parent figure when available. Edits and rollbacks refresh the delivered deck and its records immediately. After export, inspect the render checks and any font-fit repairs recorded in `result.json`. If you change or rebuild the generated PPTX separately, run `render` and `finalize` together or run `make` to publish the matching PDF.

## Budget: 64 model requests, 900 seconds - plan for about 15 requests (edit) / 25 (generate)
| step | requests | what |
|-|-|-|
| 1 | 1 | `prepare`: reads workorder + task, picks the mode, inspects the starting deck (ids, layouts, text, notes), reads the paper if there is one, delivers the starting deck at once as the first result |
| 2 | 1-4 | read what the task asks you to change; `read` the paper only for claims you must add or check |
| 3 | 2-5 | send edits in batches (`=== edit` blocks), read the replies, correct what was refused |
| 4 | 1-2 | `diff`, then `make` |
**After ~600 s run `make` and stop.** `/app/output` holds a real, openable deck from second ~20.

## Quick start (`SK` = directory of this file)
```bash
SK=/skills/weekly-skill
python3 $SK/scripts/pslide.py prepare            # /input -> /app/work/pslide -> /app/output ; prints MODE, the workorder, the deck outline with slide ids
python3 $SK/scripts/pslide.py edit <<'EOF'       # edit mode: operations on the starting deck
=== edit e1
op: rewrite_slide
slide: s2
title: ...
- bullet @E003.2
notes: ...
reason: why
===
EOF
python3 $SK/scripts/pslide.py diff               # what changed, and what is provably untouched
python3 $SK/scripts/pslide.py make               # edit mode: deliver + render + records ; generate mode: build + render + finalize
```
Other commands: `inspect`, `versions`, `rollback --to v001`, `mode edit|generate`, `status`; generate mode also `read`, `cues`, `ingest`, `check` (see `references/plan-format.md`).
`prepare` prints the **raw workorder and case.json**: they fix the mode, slide count, audience, language, template inheritance and source-preservation rules. Read them first; the workorder wins.

## Edit mode: rules the tool enforces
1. **Slide ids are stable**: the outline shows `s1..sN` (the starting deck's order); inserted slides become `n1, n2...`; use ids, not positions.
2. **Formatting is inherited**: new text copies the first paragraph's bullet, spacing and run formatting; new slides come from the deck's own layouts with footer, slide number and Source line; no new master is ever created.
3. **Source protection**. `locked_pages` preserves the listed source pages and their original positions. If both `editable_pages` and `layout_revision_pages` are provided, an edit may change only source pages listed in both. Use original one-based numbers or stable IDs in each list. The audit compares native XML, chart/workbook and picture data, links, inherited layout and notes. It also compares the actual PDF pages by stable ID.
4. **Facts**: every number and value+unit of the text you replace must remain unless the op says `drop: 45, 40` (with a `reason:`); every number that appears must be in the original text or in a cited source (`source: @E050.2`); `terms:` lists words that must survive (acronyms, gene names, units).
5. **All or nothing**: an op that breaks a rule (ERROR) is **refused and the deck is left as it was**; the reply says why. Send a corrected op; if you give up on it, send `op: abandon` with a reason (it stays in the record).
6. **Every edit has a `reason:`**, and every changed or new slide keeps/gets speaker notes.
7. **Versions**: each batch is a version (`v001`...), `v000` is the starting deck; `rollback --to vNNN` restores any of them.

## Edit operations (details: `references/edit-ops.md`)
| op | fields | effect |
|-|-|-|
| `rewrite_slide` | slide, title, bullets, notes, reason, source, terms, drop | new title + bullets + notes in one go (the usual "audience / translate / compress" edit) |
| `revise_phrase` | slide, exact shape ID, match, text, reason, optional paragraph and table cell | Correct a phrase across native text runs. Unchanged characters retain their run formatting. Rows, columns and paragraphs are numbered from 1. |
| `place_shape` | slide, exact shape ID, box, reason | Reflow an existing text box or picture on an authorized slide. The box uses left, top, width and height as percentages of the slide. Pictures fit within the box with their current aspect and crop. |
| `restore_layout` | slide, reason, optional shapes | Restore the content objects in a single template body slot. An optional complete list of shape IDs checks that the expected set still matches. |
| `set_title` / `set_text` / `set_bullets` / `set_notes` | slide, shape (`title`, `body`, a shape name or `#id`), text or bullets | one piece of text; formatting copied from the existing paragraph |
| `delete_slide` / `move_slide` (`to:` or `after:`) / `duplicate_slide` | slide | structure |
| `insert_slide` | at (position or `sN` to insert after), layout (`content` / `two` / `title_only`), title, bullets, figure `fig:3` or table `tab:1`, notes, source | new slide from the deck's layouts; the figure is cropped from the paper's PDF |
| `replace_picture` | slide, shape, file path, figure anchor, or exact PDF panel | fits the complete new image in the existing box and can update alt text |
| `replace_panel_bundle` | exact PDF panel fields, caption shape and wording, notes wording or keep reason, figure citation | one checked edit with final PDF visibility and optional workorder pointer |
| `replace_chart_data` | slide, exact shape ID, CSV file, category column, series-to-column mapping, current fingerprint, reason, optional `text_updates` | updates the native chart and workbook, with linked captions and notes in the same edit when supplied |
| `abandon` | slide, reason | withdraws a refused edit on purpose |

## Generate mode (no starting deck)
`read` the paper (`--sec`, `--ids`, `--fig`, `--tab`, `cues`), send `=== slide` blocks (one claim per slide, every bullet with `@anchors`, figure kind `own|schematic|prior`, notes that do not repeat the slide, `transition:`) with `ingest --drop-auto`, then `make`. Checks: quotes verbatim, numbers + units in the cited text, figure kind, notes, density, required roles, slide count. Block format and every code: `references/plan-format.md`, `references/checks.md`.

## Outputs (`/app/output`)
`presentation.pptx` (editable), `presentation.pdf`, `preview/slide-NN.png` (real renders), edit mode also `before/slide-NN.png` (starting deck), `change_log.md` (every version and op: before / after / reason / source), `version_history.json`,
`diff.md`, `slide_evidence_map.json|md` (status of every slide, sources cited by the edits), `time_plan.md|json` (speaking time estimated from the notes), `plan.json`, `result.json` (all `output_contract` fields + `case_id`).
`status`: `success` only if every check passed and a real render exists; `partial` (reasons in `exceptions`: refused edits not fixed, failing checks, no renderer, wrong slide count, no edit applied yet); `failed` (no deck); `cannot_determine` (generate mode without a readable paper).

## Exceptions to report, never hide
refused edits left unresolved - units or numbers dropped (declared) - starting deck with charts that could not be duplicated - picture not replaced - font substituted at render - no renderer - python-pptx missing - slide count differs from the workorder - no paper, so new claims cannot be checked - target template supplied but the deck lacks some of its layouts - scanned or encrypted paper. All land in `result.json` -> `exceptions`.

## Dependencies
Python 3.9+, `python-pptx` (`probe` tries `pip install` once), `pymupdf`, `Pillow`, LibreOffice `soffice` (`PSLIDE_SOFFICE=/path|none`), optional OCR. `pslide.py probe` reports what exists. Env: `PSLIDE_INPUT`, `PSLIDE_WORK`, `PSLIDE_OUT`, `PSLIDE_NO_PIP`.

## Example and honesty notes
`examples/` has a fictional paper generator, the plan that generates a starting deck, the edits (including one refused edit and its withdrawal), the real transcript and outputs (examples, not organiser cases, not scores). `README.md` lists what was tested and what was not.
