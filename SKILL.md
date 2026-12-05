---
name: deck-template-adapter
description: "Apply a target PowerPoint template to an existing deck (or to a paper) so that the template is REALLY used: every slide is rebuilt on one of the template's layouts, titles and bullets sit in the layout's placeholders and inherit its theme fonts, colours, footers and slide numbers, pictures / tables / charts are scaled into the layout's media area with their aspect kept (charts stay editable), notes are carried over, and nothing of the content is lost. Audits whether inheritance really happened (no hard-coded fonts or colours, no moved placeholders), whether the whole deck is consistent (same layout = same title position and size ladder, footer and slide number present, nothing out of bounds), whether every source item is still there, and whether the exported PDF matches the .pptx text; records every deviation slide by slide; allows checked, versioned fix-up edits afterwards. Use whenever a task says apply / switch / adapt / restyle a deck to a template, unit or conference format, or fit content to a master. English and Chinese."
---

# deck-template-adapter

Inputs: a **starting deck** (`starting-deck.pptx`) and a **target template** (`target-template.pptx` / `.potx`); optionally the paper behind it.
The tool rebuilds the deck **inside the template** (never edits the old master), then checks that it is true: template layouts really used, inheritance real, deck consistent, content preserved, export matching.
No paper and no template? See "Other modes". Nothing calls a model or the network.


Inspect sample slides before adaptation. Repeated edge artwork and consistent slide backgrounds on the same target layout can carry the institution branding. After rendering, compare the background, logo placement and footer text. Keep sample body content out of the delivered pages.

## Working with batches

For a chart or table in the starting deck, run `prepare` and read `content_preservation.md` after the final edit. The adapter carries the chart part and its workbook into the target package, preserves table column proportions and merged headings, then reopens the saved deck to compare chart instructions, workbook content and table grids. Chart caches alone cannot establish that PowerPoint's Edit Data operation will work. External workbook links retain their original target and require that target to remain available. A chart dependency outside the supported chart, style, theme, drawing, image and workbook parts goes through the existing render fallback and is recorded.

Titles, subtitles, body text, table cells and callouts retain soft line breaks, emphasis, strike-through, subscript, superscript and run links, including links to other adapted slides. They inherit the target visual style. The preservation report checks visible text, table cells and speaker notes separately. A value present in notes alone cannot satisfy the check for the original slide body.

For a grouped diagram, the adapter treats the group as one object in the template's media area. It preserves nested coordinates, image crops and connectors between group members. After saving, the audit reopens the group to compare the drawing and its image bytes. Connections to a retained slide title or a uniquely identifiable transferred object remain editable. If an endpoint cannot be resolved or a child requires an unsupported part, inspect the per-slide fallback in `mapping.json` and the source-region preview when source rendering succeeded.

Run `python examples/verify_native_media.py NEW_WORK_DIRECTORY` to exercise the table, chart and grouped-diagram paths through a real three-slide LibreOffice export. Run it again with a new work directory and `--external-endpoint` to verify that a connection to the slide title remains editable and attached. Public workflow used for comparison: [shaxiaoguang123, q09](https://github.com/shaxiaoguang123/bohrium-cugb-round2-skills/tree/main/q09).

Each generate-mode `ingest` saves the current plan, rebuilds the deck and refreshes the deliverables. Use `ingest --no-make` to defer a render. Once your slides cover the core roles or meet the requested count, leftover automatic slides are removed. Figure-panel references such as Figure 2c resolve to the parent figure when available. Edits and rollbacks refresh the delivered deck and its records immediately. Layout overrides via `map` also refresh the adapted deliverables. After export, inspect the render checks and any font-fit repairs recorded in `result.json`.

## Budget: 64 model requests, 900 seconds - plan for about 8-12 requests
| step | requests | what |
|-|-|-|
| 1 | 1 | `prepare`: reads workorder + task, rebuilds the deck in the template, renders it, audits it, **delivers it at once** (status shows what is still open) |
| 2 | 1-2 | read the MAPPING printout and `audit`; decide what needs a better layout or shorter text |
| 3 | 1-3 | `map` (layout overrides, rebuilds) and `edit` batches (shorten, move to notes, ...) |
| 4 | 1 | `make` |
**After ~600 s run `make` and stop.**

## Quick start (`SK` = directory of this file)
```bash
SK=/skills/weekly-skill
python3 $SK/scripts/pslide.py prepare           # MODE: adapt ; prints the workorder, the MAPPING (source slide -> kind -> layout), fallbacks and risks
python3 $SK/scripts/pslide.py audit             # inheritance / consistency / content, now
python3 $SK/scripts/pslide.py map <<'EOF'       # optional: choose another layout for a slide (the deck is rebuilt; edits made before are discarded)
=== map
slide: s2
layout: two
reason: bullets next to the callout
===
EOF
python3 $SK/scripts/pslide.py edit <<'EOF'      # optional: checked fix-ups on the adapted deck (same ops as deck-edit: set_bullets, set_notes, rewrite_slide, ...)
...
EOF
python3 $SK/scripts/pslide.py make              # render + audits + records + result.json
```
Other commands: `inspect`, `diff`, `versions`, `rollback --to v001`, `status`; layouts for `map`: `title`, `section`, `content`, `two`, `title_only`.
`map` can also select a 1-based template `prototype:` page. Supply `keep_shapes:` with the approved top-level PowerPoint shape IDs when selecting individual native artwork. See `references/template-preparation.md`. The `audit` command exits with an error if the assigned template inheritance, required placeholders, design, or source content is missing.
`prepare` prints the **raw workorder and case.json**: they fix the mode, slide count, language, footer and any template rules. The workorder wins.

## What the adaptation does (and does not)
* **Layout choice** by content: title slide -> title layout; heading-only -> section header; text -> title + content; text + media -> two-content (text left, media right); media only -> title only. Missing layouts fall back to the nearest and are listed.
* **Text**: kept verbatim with levels, bold, italic, underline, superscript and subscript. The old deck's **font names, sizes and colours are deliberately NOT carried over** (that is the point: the theme applies). Size steps down at most to 60% only when text would not fit; each step is recorded.
* **Pictures**: same image, same crop, aspect kept, alt text kept, centred in the media area; several media share the area in a grid. **Tables**: rebuilt as native tables with the same cell text. **Charts**: cloned with their embedded data (still editable) and re-coloured by the new theme; if cloning fails the chart becomes a picture of the old slide region, flagged as not editable.
* **Grouped diagrams** retain editable shapes, nested groups, internal connectors, pictures and external hyperlink targets. The group scales uniformly into its template slot. **Free callouts and labels** use the theme font in scaled text boxes. Unsupported standalone objects such as SmartArt are reported.
* **Notes** are copied; **footer and slide number** come from the layout.
* The slide order and count are those of the starting deck (the workorder count is checked).

## What is audited (`references/audit-checks.md`)
| check | meaning |
|-|-|
| template_layouts_really_used | each slide matches its assigned layout, master and theme, including layouts with the same display name |
| template_sample_design_retained | approved prototype artwork and backgrounds retain their geometry, style and asset identity |
| placeholders_inherited / no_hardcoded_fonts_or_colours | share of text in placeholders, placeholder geometry overrides, runs with explicit fonts / colours (sizes = fit steps) |
| batch_consistency | same layout -> same title position and a title / body size ladder of at most 3-4 sizes; footer and slide number present; nothing out of bounds; media not overlapping; theme contrast |
| content_preserved_from_source | titles, paragraphs, table cells, notes, free text, pictures, tables, charts of the source are all on the adapted slide (documented removals by an edit with a reason are listed, not counted as loss) |
| export_matches_pptx_text | words on each rendered PDF page vs the words of the slide |
| render checks | page count, overflow, blank glyphs, pictures, fonts substituted |
| slide_count_matches_workorder, template_inherited_no_new_master, version_history_kept, ... | as in the edit checks |

## Fix-up edits (optional; same rules as deck-edit)
`=== edit` blocks (`references/edit-ops.md`): every edit needs a `reason:`; numbers and units of the replaced text stay unless `drop:` declares them; numbers that appear must be in the original slide or a cited source; **an edit that breaks a rule is refused and the deck is left as it was**; `op: abandon` withdraws a refused edit; each batch is a version, `v000` = the adapted deck.

## Outputs (`/app/output`)
`presentation.pptx` (editable), `presentation.pdf`, `preview/slide-NN.png` (real renders), `before/slide-NN.png` (the source deck rendered), `mapping.md|json`, `deviations.md|json`, `inheritance_audit.json`, `consistency.md`, `content_preservation.md`,
`export_parity.md`, `change_log.md`, `version_history.json`, `diff.md`, `slide_evidence_map.json|md`, `time_plan.md|json`, `plan.json`, `result.json` (all `output_contract` fields + `case_id`).
`status`: `success` only if every check passed and a real render exists; `partial` (reasons in `exceptions`); `failed` (no deck); `cannot_determine` (generate mode without a readable paper).

## Exceptions to report, never hide
layout missing in the template (fallback) - chart cloned as picture - free shape not carried over - text that needed size steps or may still overflow - fonts substituted at render - theme contrast low - no renderer - python-pptx missing - slide count differs from the workorder - content removed on purpose (with the edit's reason). All land in `result.json` -> `exceptions`.

## Other modes (same tool)
* starting deck only (no template): **edit** mode (`references/edit-ops.md`): checked, versioned edits on the deck itself;
* paper + template, no starting deck: **generate** mode: `read`, `cues`, `ingest --drop-auto`, `make` (`references/plan-format.md`), built inside the template with the same audits available through `result.json` checks.

## Dependencies
Python 3.9+, `python-pptx` (`probe` tries `pip install` once), `pymupdf`, `Pillow`, LibreOffice `soffice` (`PSLIDE_SOFFICE=/path|none`), optional OCR. `pslide.py probe` reports what exists. Env: `PSLIDE_INPUT`, `PSLIDE_WORK`, `PSLIDE_OUT`, `PSLIDE_NO_PIP`.

## Example and honesty notes
`examples/` has generators for an invented messy 4:3 deck and a 16:9 example template, the map and edit files, the real transcript and every record of that run (examples, not organiser cases, not scores). `README.md` lists what was tested and what was not.
