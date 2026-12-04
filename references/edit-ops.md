# Edit operations (`pslide.py edit`, edit mode)

Blocks start with `=== edit <id>`; a bare `===` ends the last one. Operations are applied **in order**, each **all or nothing**: if it breaks a rule (ERROR) the deck is restored to the state before that op,
the op is kept in the record as *rejected*, and the reply tells you why. Whatever was applied is saved as the next version (`v001`...). `v000` = the starting deck.

## Common fields
`slide:` stable id (`s1`...`sN` = the starting deck's order; inserted slides `n1...`) - `op:` - `reason:` (why: required, warned if missing) - `source:` `@anchors` of the paper that justify new content (`@E050.2`, `@fig:3`, `@tab:1`) -
`terms:` words that must stay in the new text (`;` or `,` separated) - `drop:` numbers you remove on purpose (`drop: 45, 40, 5`).
Bullets are `- text` lines; `@anchors` inline are added to the sources. `\n` in `text:` makes a new paragraph.

## Operations

### Reflow a source slide

#### Restore a template body

For a page-wide layout repair, use the stable ID printed by `prepare` or the collision report. In this fictional example the workorder allows reorganizing the contents of slide `s2`. Run from the skill directory after `prepare`. Replace the slide ID and reason with the actual workorder values.

```bash
python3 scripts/pslide.py edit <<'EOF'
=== edit layout
op: restore_layout
slide: s2
reason: Separate the approved body and source below the title.
===
EOF
```

The editor reads the single content area from the active slide layout. It can place the body and source across one column, or place an existing figure or native table and its caption alongside the body. Picture aspect and crop are preserved. Native table cells remain editable, with their relative column widths and row heights retained. The slide title, footer and notes keep their existing objects. The edit log lists each moved object and its old and new geometry. Read the new preview and the render report, including any remaining overflow or fit adjustments.

If a workorder names exact objects, include `shapes: #3 #4` with the complete expected set. A mismatch rejects the operation. Use individual object edits where only part of a slide is authorized, or for groups, charts, rotated or ambiguous objects, multiple body slots and dense tables. The examples use author-created slides.

#### Place an individual object

After inspecting the rendered PDF, locate each authorized text box or picture by slide ID and shape ID in `work/start_snapshot.json`. Use `place_shape` to place that native object into a rectangle. For example, `box: 49,24,45,43` starts 49% across and 24% down the page and allocates a region 45% wide and 43% high. The picture keeps its image data, visible aspect ratio and crop. Text stays in its existing PowerPoint shape, with its original paragraphs and runs. Use a separate edit block for each requested object. Inspect the new rendering for collisions after placing the boxes.

The original Beehive example has an existing layout defect on source slide s5. When the workorder authorizes reorganizing that slide, apply `examples/example-results-layout.txt` after the content edits. Inspect the source deck before using its example IDs elsewhere. A locked source slide with an existing defect must remain in the preservation report until the workorder authorizes an edit.

For layouts with a repeated placeholder index, the renderer check consults the unique matching layout placeholder type when the slide carries no explicit transform. This leaves the deck unchanged during inspection. [Placeholder inheritance](https://python-pptx.readthedocs.io/en/latest/user/placeholders-understanding.html) · [DrawingML placeholder shape](https://learn.microsoft.com/en-us/dotnet/api/documentformat.openxml.presentation.placeholdershape)

The render report lists `TEXT_COLLISION` when distinct native objects have strongly intersecting text lines in the PDF. Open the numbered page, compare it with the source, and use the reported shape IDs for an authorized correction. A `review` entry remains visible even when all mandatory checks pass. For a new slide with bullets and a table, the editor splits a single content placeholder to reserve room for both. Verify that the rendered page shows the requested table rows.

### Correct a label or table entry

For a local correction, read `start_snapshot.json` in the work directory and identify the slide, shape ID and paragraph. Text boxes and native table cells support the same operation. Omit `cell` for a text box.

```text
=== edit status
op: revise_phrase
slide: s1
shape: #5
cell: 2,2
paragraph: 1
match: Pending review
text: Reviewed
reason: apply the requested table correction
===
```

The old phrase must occur exactly once in that paragraph. Use a longer phrase to distinguish repeated text. The operation can span styled text runs. Unchanged characters retain their own run and replacements inherit the style at the edited position. The edit history identifies the cell, paragraph and number of changed runs. Numeric edits use the same source and dropped-value checks as other text edits. A match containing a hyperlink, break or live field is rejected. Group children and chart labels need their own editing path.

Run `python examples/check-phrase-edit.py` to generate and render a two-page fixture. This checks styled runs, neighbouring cells, package XML, a locked page and retrying an outdated edit. Set `PSLIDE_SOFFICE` to the LibreOffice executable if needed.

| op | fields | notes |
|-|-|-|
| `rewrite_slide` | `title:`, bullets, `notes:` (each optional) | three edits in one; `terms:` is checked on the whole slide |
| `set_title` | `text:` | title placeholder |
| `set_text` (aliases `rewrite`, `compress`, `expand`, `translate`, `audience`, `replace_text`) | `shape:` (`title`, `body`, `subtitle`, a shape name, `#id`), `text:` or bullets | formatting of the existing paragraph is copied |
| `set_bullets` | `shape:` (default body), bullets | paragraph levels follow the old paragraphs |
| `set_notes` | `notes:` | creates the notes page if missing |
| `delete_slide` | - | the slide's part is dropped; ids of the others do not change |
| `move_slide` | `to:` (position) or `after:` (id) | |
| `duplicate_slide` | `after:` (optional) | text and pictures copied; charts are not (warning) |
| `insert_slide` | `at:` (position or id to insert after), `layout:` content / two / title_only, `title:`, bullets, `figure:` / `table:`, `notes:` | uses the deck's own layouts; adds footer, slide number, Source line, caption |
| `replace_picture` | `shape:` (default first picture), `file:` (path, relative to /input) or `figure:` anchor, `alt:` | keeps the box, fits the aspect |
| `abandon` | `reason:` | withdraws a refused edit on purpose |

## What is checked on text edits
| code | level | meaning |
|-|-|-|
| FACT_DROPPED | error | numbers of the replaced text are missing from the new text and not listed in `drop:` |
| UNIT_DROPPED | warn | a value+unit pair disappeared (e.g. `120 samples`): listed in the record |
| NUMBER_UNSOURCED | error | a number that is neither in the old text nor in the cited source |
| BAD_ANCHOR | error | unknown source anchor |
| TERM_MISSING | error | a required term is not in the new text |
| NO_REASON | warn | no `reason:` |
| OVERFLOW_RISK | warn | the new text may not fit its box (rough estimate; the render check is the real test) |
| CHART_NOT_COPIED | warn | duplicate_slide of a slide with a chart |
| FIGURE_NOT_EXTRACTED / BAD_FIGURE | warn / error | the figure could not be cropped / no such anchor |

## Whole-deck checks (`result.json` -> `compliance_checks`)
`starting_deck_opened`, `untouched_content_identical_to_start`, `facts_preserved_or_declared`, `new_numbers_have_a_source`, `required_terms_kept`, `every_edit_has_a_reason`, `all_requested_ops_applied` (refused edits count as unresolved
until a later op on the same slide is applied or the slide's edit is abandoned), `slide_count_matches_workorder`, `template_inherited_no_new_master`, render checks (page count, overflow, glyphs, pictures, fonts), `changed_slides_have_notes`, `version_history_kept`.

## Example
```
=== edit e1
op: rewrite_slide
slide: s2
title: Can a computer spot a landslide with very few examples?
- Most landslide maps are made from thousands of hand-labelled examples @E003.2
- This study tries it with only 120 examples @E003.3
notes: Start with a question school students can picture ...
reason: school audience: a question instead of a technical problem statement
=== edit e2
op: delete_slide
slide: s4
reason: the data-split details are too technical for this audience
=== edit e3
op: rewrite_slide
slide: s7
title: 植被稀疏的地方，精度会降到 76%
- 植被覆盖度低于 15% 时，精度降到 76% @E006.2
terms: 76%, 15%
reason: limitation slide in Chinese for the visiting teacher; the numbers are unchanged
===
```
