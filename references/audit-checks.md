# Adaptation audits (`audit.py`) and records (`adaptfinal.py`)

## Inheritance audit (`inheritance_audit.json`, check `template_layouts_really_used`, `placeholders_inherited`, `no_hardcoded_fonts_or_colours`)
Per slide: layout name in the template? placeholders, placeholder geometry overrides (an `xfrm` on a slide placeholder), runs with an explicit font (`latin` / `ea` / `cs` typeface not starting with `+`), explicit size (`sz`), explicit colour (`srgbClr`).
Totals: `inheritance_ratio` = text shapes that are placeholders / all text shapes. Fonts that are not the theme's are listed in `fonts_off_theme`. Explicit sizes are the fit steps and are expected to be few; explicit fonts or colours should be zero except the East-Asian font set from the theme for Chinese runs.

## Consistency audit (`consistency.md`, check `batch_consistency`)
| code | level | meaning |
|-|-|-|
| TITLE_POSITION_VARIES | warn | slides on the same layout have titles at different positions |
| TITLE_SIZE_LADDER / BODY_SIZE_LADDER | warn | more than 3 title sizes / 4 body sizes on one layout: the fit steps went beyond a ladder |
| SLIDE_NUMBER_MISSING / FOOTER_MISSING | warn | the layout has the placeholder, the slide does not |
| OUT_OF_BOUNDS | error | a shape extends beyond the slide |
| MEDIA_OVERLAP | warn | two pictures / charts / tables overlap by more than 10% of the smaller |
| SMALL_TEXT | info | text below 12 pt |
| LOW_CONTRAST_THEME | warn | the theme's text / background colours have contrast below 4.5 |

## Content preservation (`content_preservation.md`, check `content_preserved_from_source`)
For each source slide: title, subtitle, every paragraph, every table cell, notes and free text boxes must appear on the adapted slide (word tokens, up to 10% tolerance for typography), pictures / tables / charts counted (a chart turned into a picture counts as present, flagged).
Text removed by an applied edit that has a `reason:` is **waived and listed** (`removed on purpose`), never silently ignored.

## Export parity (`export_parity.md`, check `export_matches_pptx_text`)
For each slide: share of the .pptx words found on the rendered PDF page (>= 0.90 required); the missing words are listed (usually text clipped or replaced by the renderer).

## Mapping and deviations (`mapping.md|json`, `deviations.md|json`)
Mapping: source slide -> kind (title / section / text / mixed / media) -> layout used, media placed with sizes (inches, from -> to), free shapes kept or not.
Deviations per slide: fallbacks, geometry overrides, font steps, overflow risks, explicit fonts / sizes / colours, charts converted to pictures.

## Adapt-mode extras in the edit checks
`all_requested_ops_applied`, `slide_count_matches_workorder`, `untouched_content_identical_to_start` (relative to the adapted deck v000) etc. as in `references/edit-ops.md`; `no edit applied yet` is NOT an exception in adapt mode (the adaptation itself is the work).
