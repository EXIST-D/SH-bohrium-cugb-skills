# Adaptation audits (`audit.py`) and records (`adaptfinal.py`)

## Inheritance audit (`inheritance_audit.json`, check `template_layouts_really_used`, `placeholders_inherited`, `no_hardcoded_fonts_or_colours`)
Each slide is checked against the layout, master and theme recorded for its slide ID. Fingerprints cover slot geometry, master artwork, theme overrides and embedded artwork. Two layouts that share a display name can still produce different fingerprints. Required placeholders are checked by index and type. A missing required placeholder fails the check. Geometry overrides, explicit typefaces, font sizes and colours are reported separately.

The `template_sample_design_retained` check compares the retained prototype background and each transferred object using drawing fingerprints. These include the object's geometry, style, text, image bytes and supported external hyperlinks. A changed image fails even when the shape and image counts match.

`inheritance_ratio` is the share of text shapes that use placeholders, and `fonts_off_theme` lists explicit typefaces outside the theme. Fit steps may set explicit sizes. Chinese runs may use the theme's East Asian typeface explicitly for the renderer.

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
Source slides are paired by stable ID after slide moves. The audit checks visible text and speaker notes separately, checks table cells in row and column order, and compares source image bytes, crop, orientation and accessibility text. It also checks chart settings, linked data and editable diagram structure. Rendered fallbacks are recorded and require review.

Text removals, scoped picture replacements and source-slide deletions made by applied edits with a `reason:` are listed under `removed on purpose`.

## Export parity (`export_parity.md`, check `export_matches_pptx_text`)
Page counts must match. Each PDF page's visible canvas must match the native slide size within 0.5 pt to allow for export rounding. Each page must contain at least 90% of the text occurrences and every numeric occurrence from its corresponding slide. The audit reports the actual page dimensions and lists missing words and values by page. A percentage that appears twice in the deck must appear twice in the PDF. Inspect the actual page for misleading placement or altered chart labels.

## Mapping and deviations (`mapping.md|json`, `deviations.md|json`)
Mapping: source slide -> kind (title / section / text / mixed / media) -> layout used, media placed with sizes (inches, from -> to), free shapes kept or not.
Deviations per slide: fallbacks, geometry overrides, font steps, overflow risks, explicit fonts / sizes / colours, charts converted to pictures.

## Adapt-mode extras in the edit checks
`all_requested_ops_applied`, `slide_count_matches_workorder`, `untouched_content_identical_to_start` (relative to the adapted deck v000) etc. as in `references/edit-ops.md`; `no edit applied yet` is NOT an exception in adapt mode (the adaptation itself is the work).

Content preservation checks the order of visible text, the positions of values in native table cells, and the original speaker notes separately. Logged text changes are scoped to their slide and content channel.
