# deck-template-adapter

A Skill that applies a **target PowerPoint template** to an existing deck so that the template is **really used**, and then proves it. Every slide is rebuilt on one of the template's layouts; titles and bullets sit in the layout's placeholders and inherit its theme fonts, colours, footers and slide numbers;
pictures, tables and charts are scaled into the media area with their aspect kept (charts stay editable); notes are carried over; nothing of the content is lost. Audits then check inheritance, whole-deck consistency, content preservation and export parity, and every deviation is recorded slide by slide.
Fix-ups afterwards are checked, versioned edits. No model calls, no network, no prepared answers. `SKILL.md` is the step-by-step use; this file explains method, limits and self-checks.

## Changes in 1.1

Each generate-mode `ingest` saves the current plan, rebuilds the deck and refreshes the deliverables. Use `ingest --no-make` to defer a render. Once your slides cover the core roles or meet the requested count, leftover automatic slides are removed. Figure-panel references such as Figure 2c resolve to the parent figure when available. Edits and rollbacks refresh the delivered deck and its records immediately. Layout overrides via `map` also refresh the adapted deliverables. After export, inspect the render checks and any font-fit repairs recorded in `result.json`.

## Why it exists
"Apply the template" usually means pasting the old shapes onto new slides: the old fonts, sizes and colours stay hard-coded, 4:3 positions float on a 16:9 canvas, charts and notes get lost, footers and slide numbers vanish, and nobody can show that the master was inherited.
Here the content is rebuilt on placeholders, the old formatting is dropped on purpose, and the result is audited.

## Install / dependencies
Python 3.9+, `python-pptx`, `pymupdf`, `Pillow`, LibreOffice (`soffice`) for the real render; optional OCR. `python3 scripts/pslide.py probe` reports what exists (it tries `pip install python-pptx` once; `PSLIDE_NO_PIP=1` forbids).
Tested with python-pptx 1.0.2, pymupdf 2.1, Pillow 13, LibreOffice 26.8.3. Pure scripts, no build step.

## Use
```bash
python3 scripts/pslide.py prepare       # mode adapt: rebuild in the template, print the MAPPING, render, audit, deliver
python3 scripts/pslide.py audit         # inheritance / consistency / content preservation
python3 scripts/pslide.py map < layouts.txt ; edit < fixes.txt ; diff ; versions ; rollback --to v001
python3 scripts/pslide.py make          # render + audits + records + result.json
```
Inputs (runtime layout): `/input/case.json` (`output_contract`), `/input/artifacts/slide-workorder.json`, `starting-deck.pptx`, `target-template.pptx|potx`, optionally the paper PDF. Outputs in `/app/output`: `presentation.pptx|pdf`, `preview/`, `before/`, `mapping.*`, `deviations.*`,
`inheritance_audit.json`, `consistency.md`, `content_preservation.md`, `export_parity.md`, `change_log.md`, `version_history.json`, `diff.md`, `slide_evidence_map.*`, `time_plan.*`, `plan.json`, `result.json`.

## How it works
| stage | module | what it does |
|-|-|-|
| read | `adapt.py` (`read_source`) | each source slide -> title, paragraphs with levels and basic run formatting, pictures (blob, crop, alt text), tables, charts, free shapes, notes; slide kind (title / section / text / mixed / media) |
| rebuild | `adapt.py` (`adapt_deck`) | new slides from the template's layouts; fit-measured text in placeholders; pictures aspect-fitted; tables native; charts cloned (part + embedded workbook) or, failing that, a picture of the old region; free text boxes scaled; notes, footer, slide number |
| audit | `audit.py` | inheritance (layout from template, placeholder overrides, explicit fonts / sizes / colours), consistency (position and size ladder per layout, footer / number, bounds, overlaps, theme contrast), content preservation, export parity |
| records | `adaptfinal.py`, `editfinal.py` | mapping, deviations, audits, versions, change log, diff, result.json from the runtime contract |
| fix-ups | `deck.py` | formatting-preserving edits with fact checks, all-or-nothing per op, versions and rollback |
| generate | `evid.py`, `plan.py`, `build.py`, `render.py`, `finalize.py` | paper + template without a starting deck (evidence-ledger pipeline) |

## What was tested (developer machine; the evaluation machine may differ)
* an invented messy 4:3 deck (hard-coded Courier / magenta, bold / italic / subscript runs, a picture, a table, a native chart, a callout, Chinese text, notes) into a 16:9 template with Georgia / Arial / Songti SC theme fonts: 6 of 6 slides on template layouts, chart cloned and re-coloured by the theme, `status success`;
* the same deck into a minimal template without two-content / title-only / section layouts (fallbacks listed); a `map` override (a slide moved to the two-content layout, rebuild); fix-up edits with a refused edit that moved numbers to the notes (accepted once the numbers were recognised as already on the slide) and documented removals;
* the shared pipeline's failure paths (no renderer, python-pptx missing, wrong slide count, encrypted / scanned PDF in generate mode) as in `references/failure-modes.md`.

Self-made comparison on the invented deck (naive baseline = paste the old shapes unchanged onto slides of the new template; same audits; **not a benchmark, not an organiser result**):
| | naive paste | this Skill |
|-|-|-|
| runs with a hard-coded font / colour | 17 / 17 | 4 / 1 (the theme's East-Asian font on Chinese runs, one grey callout) |
| consistency warnings (title position, size ladder, footer, slide number) | 12 | 0 |
| native chart kept, still editable | no (cannot be pasted) | yes |
| source content items missing | 1 (the chart) | 0 (3 text removals made by edits with a reason are listed, not hidden) |
| slides with rendered overflow | 1 | 0 |
| notes kept | 4 of 4 | 4 of 4 |

## Limits
* Only layouts of the template are used; a template without a media area gets the content placeholder split on the slide (recorded). Very different aspect ratios (4:3 to 16:9) are handled by layout, not by scaling the old geometry.
* Old fonts, sizes and colours are dropped on purpose; a deck whose meaning depends on colour (e.g. red = bad) needs the meaning restated in text or edited back with an explicit edit.
* Charts are cloned with their data and styling; chart text uses the chart's own fonts. If cloning fails the chart becomes a non-editable picture and is flagged.
* SmartArt, grouped shapes, animations, transitions and embedded media are not carried over (reported).
* Tables are rebuilt as native tables with the same cell text; merged cells and cell formatting are not reproduced.
* Overflow handling is the fit step-down (60% at most) plus the render check; there is no automatic re-flow across slides.
* The renderer is LibreOffice; PowerPoint may lay text out slightly differently. Not tested: decks over 100 slides, right-to-left text, password-protected files, real organiser cases.

## Self-check before trusting a run
`result.json` status and every exception; `mapping.md` (right layout for each slide?); `deviations.md`; `consistency.md`; `content_preservation.md`; open `preview/` next to `before/` for a text slide, a figure slide, a table slide and a chart slide.

## Maintenance
Layout choice (`ROLE_FOR`, `classify`) in `adapt.py`; audit thresholds in `audit.py`; every check in `references/audit-checks.md` and `references/edit-ops.md`. MIT licence (`LICENSE.txt`).
