# Checks and issue codes

Every verification problem has a **level** (`error` = the element is left out of the figure / the status cannot be `success`; `warn` = listed in `exceptions` unless acknowledged with `ack:`; `info`) and a **code**.
`result.json` -> `compliance_checks` groups them; `issues.json` lists every single one with its locator.

## source_grounding
- `BAD_ANCHOR` - an anchor does not exist in the sources
- `CLAIM_WEAK_SUPPORT` - few content words of a claim occur in the cited text
- `COLUMN_MISSING` - column not in the table
- `EDGE_BAD_ENDPOINT` - edge from/to is not a node id
- `EDGE_ENDPOINTS_SPLIT` - both endpoints occur in the cited text but never in one sentence
- `EDGE_NOT_IN_SOURCE` - the cited text does not mention an endpoint of the edge
- `EDGE_NO_SOURCE` - an edge has no source
- `ENTITY_NOT_IN_SOURCE` - a name in a claim does not occur in the cited text
- `GROUP_BAD_PARENT` - parent group does not exist
- `ITEM_NO_SOURCE` - a claim card has no source
- `NODE_BAD_GROUP` - group does not exist
- `NODE_NOT_IN_SOURCE` - the node label (or an alias) does not occur in the cited text
- `NODE_NO_SOURCE` - a node has no `source:` (mark `generic: yes` for your own wording)
- `NO_NODES` - the figure has no nodes
- `NO_PANELS` - an abstract needs panels
- `PANEL_CHART_UNKNOWN` - panel names an undefined chart
- `QUOTE_NOT_VERBATIM` - a `|| "quote"` is not word-for-word in its anchors
- `TABLE_MISSING` - data table not found

## relation_type_and_direction
- `DIRECTION_CHECK` - arrow direction may be reversed (active / passive reading)
- `DUPLICATE_EDGE` - same edge twice
- `DUPLICATE_NODE` - same label twice
- `FLOW_ISOLATED` - no edge touches the node
- `FLOW_NO_START_OR_END` - the flow has no start or no end
- `GENE_SYMBOL_CASE` - gene symbol case does not fit the species
- `GENE_TO_GENE` - gene-to-gene edge: consider protein nodes
- `INFLUENCE_AMBIGUOUS` - different assertions about one pair share the citation; select the sentence supporting the intended condition
- `INFLUENCE_NEGATED` - the source negates the predicate drawn as a positive finding
- `INFLUENCE_NO_JOINT_CLAUSE` - the proposed endpoints occur in different assertions
- `INFLUENCE_REVERSED` - the subject and target of an explicit signed predicate were swapped
- `INFLUENCE_TENTATIVE` - the source qualifies the finding; use a qualified edge and label
- `INFLUENCE_UNVERIFIED` - a directed influence of unspecified sign needs a source predicate linking both endpoints
- `LOCATION_CHECK` - node compartment disagrees with the cited clause
- `ORPHAN_NODE` - node without edges
- `PART_OF_SAME_GROUP` - part_of arrow inside one group
- `PROTEIN_ITALIC` - protein written in italics
- `RELATION_NOT_STATED` - the sentence names both endpoints but no relation verb
- `RELATION_TYPE_MISMATCH` - the source sentence suggests another relation than the edge type
- `SELF_LOOP` - edge from a node to itself
- `STEP_BADGE` - badge is not a number
- `STEP_NUMBERING` - badges are not 1..N
- `STEP_ORDER` - a step number goes backwards along a flow
- `STEP_VS_SOURCE_ORDER` - step order differs from the order of the source text
- `STREAM_REVERSED` - stream endpoints run against the cited transfer
- `STREAM_UNVERIFIED` - no single clause supports both endpoints, transfer and selected medium
- `UPSTREAM_BELOW` - an upstream node sits in a lower compartment than its target

## numbers_units_provenance
- `CONDITION_UNIT_MISMATCH` - a condition number and its unit do not occur together in the cited material
- `ERROR_KIND_NOT_IN_SOURCE` - error kind not found in the cited caption / header
- `ERROR_KIND_UNSTATED` - error bars without `error_kind`
- `NUMBER_NOT_IN_SOURCE` - a number is not in the cited text
- `UNIT_MISMATCH` - chart unit differs from the table header
- `UNIT_MISSING` - no unit anywhere for the value axis
- `UNIT_NOT_IN_SOURCE` - a unit is not in the cited text
- `UNIT_NOT_IN_TABLE` - unit given by the spec only
- `VALUE_NOT_IN_SOURCE` - a callout / node value is not in the cited text

## data_mapping_readback
- `AXIS_CLIPS_DATA` - values outside the axis range
- `BAR_NOT_ZERO_BASED` - bar axis does not start at 0
- `DATA_MAP_MISMATCH` - a mark read back through the axis differs from its cell
- `DUPLICATE_CATEGORY` - several rows for one category / series without `agg: mean`
- `EMPTY_VALUE` - empty cell (not drawn)
- `LEGEND_MISMATCH` - legend entries differ from the series
- `LOG_NONPOSITIVE` - log axis with zero / negative values
- `MARK_COUNT` - marks != data points
- `MARK_MISSING` - no element for a data point
- `NO_DATA` - nothing numeric to draw
- `NO_Y` - no value column named
- `ORDER_UNKNOWN_CATEGORY` - `order:` names an unknown category
- `SCALE_SPAN` - values span > 1000-fold on a linear axis
- `TOO_MANY_SERIES` - more series than palette colours
- `VALUE_NOT_NUMERIC` - non-numeric cell (not drawn)

## layout_and_text_fit
- `AUTO_HORIZONTAL` - bars drawn horizontally because labels did not fit (info)
- `AXIS_LABEL_LONG` - axis label longer than the axis
- `EDGE_CROSSINGS` - edge crossings (info)
- `EDGE_THROUGH_NODE` - an edge passes through a node
- `GROUPS_OVERLAP` - sibling groups overlap
- `ITEM_LONG` - claim card needs > 7 lines
- `LABEL_CROWDED` - axis label does not fit its slot
- `LONG_LABEL` - label needs > 4 lines
- `NODE_OVERLAP` - two nodes overlap
- `NODE_WITHOUT_BAND` - node without compartment
- `PANEL_TITLE_LONG` - panel heading wider than the panel
- `TEXT_OUTSIDE_CANVAS` - text leaves the canvas
- `TEXT_OVERFLOWS_BOX` - text does not fit its box
- `TEXT_OVERLAP` - two texts overlap
- `VALUE_WIDE` - callout wider than its card

## contrast_and_print_size
- `LOW_CONTRAST` - text / fill contrast < 4.5:1
- `SMALL_TEXT_AT_PRINT_SIZE` - smallest text below the minimum point size at the print width
- `TIGHT_MARGIN` - less than 1% margin

## png_export
- `BLANK_EXPORT` - exported PNG almost blank
- `INK_AT_EDGE` - drawing touches the PNG edge

## pdf_export
- `PDF_CHECK_FAILED` - PDF could not be read
- `PDF_FEW_VECTORS` - PDF has few vector drawings
- `PDF_FONTS_NOT_EMBEDDED` - no font file embedded in the PDF
- `PDF_TEXT_NOT_SELECTABLE` - labels not extractable as text from the PDF

## editable_svg
- `SVG_DUPLICATE_IDS` - duplicate ids in the SVG
- `SVG_FEW_LAYERS` - fewer than 2 layers
- `SVG_INVALID` - SVG does not parse
- `SVG_NO_TEXT` - SVG without <text>
- `SVG_PROTECTED_CHANGED` - the delivered SVG changes a protected object or a referenced local instance target
- `SVG_PROTECTED_INVALID` - the protection list or a protected ID or local instance target is missing, malformed, or ambiguous
- `SVG_EDIT_REGIONS_FAILED` - invalid region plan, no visible change in a requested region, or changed pixels outside the union
- `SVG_CURRENT_INVALID` - the working SVG is unreadable. The result preserves the working file for repair and delivers fresh exports of the original SVG as a partial result.
- `SVG_EDIT_REGIONS_UNVERIFIED` - the original SVG changed after prepare, the canvases or renderers differ, or a current rendering could not be read

In edit mode, the workorder's `edit_regions` takes precedence over the case's corresponding field. Each object names a unique region and sets the normalized upper-left and lower-right corners. For example, `[{"id":"caption","box":[0.04,0.66,0.70,0.91]}]`. If neither input file provides boxes, this same list can be saved locally and passed to `make --regions FILE`. The region report links separate before, after and difference crops and a whole-page outside-change mask. Bounds are rounded outwards to pixels. Every region is measured against the original SVG, rather than the preceding edit version. This check establishes the visual scope of a change in the chosen renderer. Use the source map and edit record to assess the accuracy of the edit.

## fonts
- `CJK_FONT_MISSING` - CJK text but no CJK font
- `NO_FONT` - no Latin font file

## Other facts recorded
- `legend_present`, `deterministic_rebuild` (the saved spec rebuilds the identical SVG), `edit_record_present`, `png_facts`, `pdf_facts` in `compliance_checks`.
- status: `success` only if no error-level issue and no failed check and the figure is not a draft; `partial` otherwise (reasons in `exceptions`); `failed` (no figure could be built); `cannot_determine` (no readable source).
