# Spec block format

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

Abstract cards, source-image captions and scale labels wrap at a font size chosen for the final `width_mm` and `min_font_pt`. If a narrow layout still reports small type, use fewer columns or shorten labels, and check the final print-size report.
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
Numbers and entity names in a numeric card's rendered `label` need support from its cited anchors. The source map records the verified caption displayed under the value.

Key numbers match cited measurements by exact decimal value, so `2.50e-3 mm` can cite a cell containing `0.0025` in a millimeter column. Decimal commas are accepted, and groups of three digits after a comma follow the table reader's thousands-separator convention. The editable card retains the requested notation.
When citing a measurement and its context from the same table, cite cells from one measurement row. Use an explicit `compare` card to derive values from separate rows.
`node` blocks with `group: <panel id>` and the `edge` blocks between them are drawn as a small flow inside the panel.

For a paired result, set `compare: difference` or `compare: percent_change` on the bullet with two cells from the same measurement column, baseline first. Set `group` to the group column and list shared conditions in `match`, separated by semicolons. Use `ignore` for ancillary columns such as record IDs or uncertainty, and `places` for the displayed decimal places.

`source_image` names a PNG, JPEG or PDF relative to the inputs. Set `image_page` for a physical PDF page, `crop` for its left, top, right and bottom coordinates (pixels for bitmap images, points for PDF), and `image_caption` for editable text below the panel. Omit `crop` to use the whole image or page. For a bitmap with horizontal calibration in its displayed orientation, set `scale_length` to the desired positive length in the source unit and `scale_source` to two cells in the same row, physical distance first and pixel count second. The calibration table needs an `Image` column containing the same input-relative filename and unit-bearing headers such as `Distance (mm)` and `Pixels (px)`. The bar uses the ratio of physical distance to native pixels, scales with the image crop and has editable line and text IDs in the source map. PDF scale and source image DPI do not establish physical calibration.

Set the same `comparison_group` on two adjacent bitmap panels in one row to compare physical field sizes. Supply a matching `scale_length` in each source unit, `scale_source` from its `Axis=X` calibration row, and `scale_y_source` from its `Axis=Y` row. Apply both calibrations to the chosen original crop. Equal fields share display dimensions and equal-length editable bars, even when the original pixels represent different distances. The source map records both original axes, native crop bounds, image hashes, and displayed field. With different fields, unmatched bars or absent calibration, the source images remain visible and the equal-field caption is marked unverified.

## === edit <id>   (only `figctl.py edit`, for an SVG that came with the task)
`op` set_text | set_attr | recolor | move | delete | add_text; `target` (element id or locator such as `text[3]`; `figctl.py inventory` lists them); `text`; `name` + `value`; `from` + `to` (hex colours); `dx` + `dy`; `reason` (required); `source: @anchor`.
Numbers in new text must be in the old text or in a cited anchor; a refused edit changes nothing.

## Acknowledging a warning
Warnings (not errors) on a node / edge / group can be accepted with `ack: why this is right` on that block: they leave `exceptions` and are recorded in `source_map.md`.
