# Real transcript of the example run (invented material; commands run in order; times and temp paths vary)

## $ figctl.py prepare

```
== TASK ==
EXAMPLE task (fictional): draw the figure described by the source material.


WORKORDER (raw; it wins over everything here):
{"workorder": "source_value_chart", "note": "EXAMPLE work order written by the skill author; the real figure-workorder.json of a case has its own fields"}

case.json:
{"case_id": "EX-CHART", "kind": "example-fictional-NOT-A-CASE", "output_contract": ["case_id", "status", "editable_source", "export_artifact", "content_map", "compliance_checks", "exceptions"]}

KIND: chart (workorder/case text: 'source_value_chart').  change with: figctl mode kind=<schematic|pathway|apparatus|route|chart|abstract>
export constraints found: {"formats": []}
(sources indexed in 0s)

data table D:expr  (expr.csv)  4 rows
   column Gene                 unit -        e.g. GENE1, GENE2, GENE3, GENE4
   column Control              unit -        e.g. 5.2, 3.1, 7.7, 1.0
   column Treated              unit -        e.g. 9.8, 2.2, 7.9, 4.6
   column Rescue               unit -        e.g. 6.1, 3.0, 8.0, 1.4

data table D:growth  (growth.csv)  10 rows
   column Time                 unit h        e.g. 0, 2, 4, 6
   column OD600                unit a.u.     e.g. 0.05, 0.12, 0.35, 0.81
   column Strain               unit -        e.g. WT, WT, WT, WT

data table D:viability  (viability.csv)  8 rows
   column Compound             unit -        e.g. Vehicle, Drug Q1, Drug Q2, Drug Q3
   column Cell line            unit -        e.g. A549, A549, A549, A549
   column Viability            unit %        e.g. 100, 82, 47, 21
   column SD                   unit %        e.g. 4.1, 5.2, 6.0, 3.3
   column Sig                  unit -        e.g. , *, **, ***

AUTO-DRAFT: first data table, first 3 numeric column(s), default chart type -> saved and delivered now so that something exists; it is flagged DRAFT / partial until you replace it with `spec` blocks.

NEXT: read what matters (`figctl read E012 fig:2 D:table`), then submit the figure as blocks:  figctl spec <<'EOF' ... EOF   (see SKILL.md: block format).  Then `figctl make`.
[elapsed 0s of 900]
```

## $ figctl.py spec  < blocks

```
(the auto-draft is replaced by your blocks)
  figure: chart_size, columns, kind, width_mm
  chart a saved
  chart b saved
figure built [chart]: canvas 944x376 | 0 nodes, 0 edges, 0 groups, 2 charts, 0 panels | saved as v002
  -> 0 error(s), 0 open warning(s).  files in /tmp/example/out
[elapsed 0s of 900]
```

## $ figctl.py make

```
figure built [chart]: canvas 944x376 | 0 nodes, 0 edges, 0 groups, 2 charts, 0 panels
  -> 0 error(s), 0 open warning(s).  files in /tmp/example/out

result.json status: success
  [pass] source_grounding: no problem found
  [pass] relation_type_and_direction: no problem found
  [pass] numbers_units_provenance: no problem found
  [pass] data_mapping_readback: no problem found
  [pass] layout_and_text_fit: no problem found
  [pass] contrast_and_print_size: no problem found
  [pass] png_export: no problem found
  [pass] pdf_export: no problem found
  [pass] editable_svg: no problem found
  [pass] fonts: no problem found
  [pass] legend_present: 4 legend item(s), built from what is drawn
  [pass] deterministic_rebuild: rebuilding from the saved spec gives the identical SVG
  [pass] edit_record_present: edit_record.json / .md list every version with its element-level diff
  [pass] png_facts: [2950, 1175] px at 300 dpi, ink 8.7%, min text 6.5 pt at print width
  [pass] pdf_facts: 1 page, [708.0, 282.0] pt, fonts embedded: Arial Bold.ttf, Arial.ttf, 30/30 labels selectable
[elapsed 1s of 900]
```

## $ figctl.py spec --label invented element on purpose  < blocks

```
chart c9 saved
figure built [chart]: canvas 944x376 | 0 nodes, 0 edges, 0 groups, 3 charts, 0 panels | saved as v003
  ERROR COLUMN_MISSING             chart c9 - column 'Viabilityz' is not in table 'viability' (columns: Compound, Cell line, Viability, SD, Sig)
  -> 1 error(s), 0 open warning(s).  files in /tmp/example/out
[elapsed 2s of 900]
```

## $ figctl.py rollback --to v002

```
figure built [chart]: canvas 944x376 | 0 nodes, 0 edges, 0 groups, 2 charts, 0 panels | saved as v004
  -> 0 error(s), 0 open warning(s).  files in /tmp/example/out
```

## $ figctl.py make

```
figure built [chart]: canvas 944x376 | 0 nodes, 0 edges, 0 groups, 2 charts, 0 panels
  -> 0 error(s), 0 open warning(s).  files in /tmp/example/out

result.json status: success
  [pass] source_grounding: no problem found
  [pass] relation_type_and_direction: no problem found
  [pass] numbers_units_provenance: no problem found
  [pass] data_mapping_readback: no problem found
  [pass] layout_and_text_fit: no problem found
  [pass] contrast_and_print_size: no problem found
  [pass] png_export: no problem found
  [pass] pdf_export: no problem found
  [pass] editable_svg: no problem found
  [pass] fonts: no problem found
  [pass] legend_present: 4 legend item(s), built from what is drawn
  [pass] deterministic_rebuild: rebuilding from the saved spec gives the identical SVG
  [pass] edit_record_present: edit_record.json / .md list every version with its element-level diff
  [pass] png_facts: [2950, 1175] px at 300 dpi, ink 8.7%, min text 6.5 pt at print width
  [pass] pdf_facts: 1 page, [708.0, 282.0] pt, fonts embedded: Arial Bold.ttf, Arial.ttf, 30/30 labels selectable
[elapsed 3s of 900]
```
