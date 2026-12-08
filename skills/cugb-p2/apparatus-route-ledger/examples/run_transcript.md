# Real transcript of the example run (invented material; commands run in order; times and temp paths vary)

## $ figctl.py prepare

```
== TASK ==
EXAMPLE task (fictional): draw the figure described by the source material.


WORKORDER (raw; it wins over everything here):
{"workorder": "apparatus_and_technical_route", "note": "EXAMPLE work order written by the skill author; the real figure-workorder.json of a case has its own fields"}

case.json:
{"case_id": "EX-APPARATUS", "kind": "example-fictional-NOT-A-CASE", "output_contract": ["case_id", "status", "editable_source", "export_artifact", "content_map", "compliance_checks", "exceptions"]}

KIND: apparatus (workorder/case text: 'apparatus').  change with: figctl mode kind=<schematic|pathway|apparatus|route|chart|abstract>
export constraints found: {"formats": []}
(sources indexed in 0s)

text sources: source.txt
  E001  Fictional example for tests only (not a real paper).
  E002  Nitrogen carrier gas from a gas cylinder passes through a mass flow controller (MFC) at 50 mL/min into a quart
  E003  Samples were first dried at 60 °C for 12 h, then ground and sieved to 200 µm. The sieved powder was weighed (5
  E004  Carrier gas flows from the gas cylinder to the mass flow controller. Carrier gas flows from the mass flow cont

Evidence to review (select endpoints and confirm in context):
  @E002.1    [material_flow] Nitrogen carrier gas from a gas cylinder passes through a mass flow controller (MFC) at 50 mL/min into a quartz sample chamber.
  @E002.3    [material_flow] The outlet gas flows through a cold trap and is then analysed by a quadrupole mass spectrometer.
  @E004.1    [material_flow] Carrier gas flows from the gas cylinder to the mass flow controller.
  @E004.2    [material_flow] Carrier gas flows from the mass flow controller to the sample chamber.
  @E004.3    [material_flow] Outlet gas flows from the chamber to the cold trap.
  @E004.4    [material_flow] Outlet gas flows from the cold trap to the mass spectrometer.
  @E004.5    [signal_flow] The data-logging PC receives the ion signal from the mass spectrometer.
  @E004.6    [material_flow, energy_flow] The tube furnace transfers heat to the sample chamber.

(no auto-draft: no unambiguous two-entity relation sentence found)

NEXT: read what matters (`figctl read E012 fig:2 D:table`), then submit the figure as blocks:  figctl spec <<'EOF' ... EOF   (see SKILL.md: block format).  Then `figctl make`.
[elapsed 0s of 900]
```

## $ figctl.py spec  < blocks

```
figure: font, kind, max_node_w, title, width_mm
  graph: 7 edge(s), 0 new node(s), 2 group(s)
figure built [draw]: canvas 1432x369 | 8 nodes, 7 edges, 2 groups, 0 charts, 0 panels | saved as v001
  -> 0 error(s), 0 open warning(s).  files in /app/output
[elapsed 2s of 900]
```

## $ figctl.py make

```
figure built [draw]: canvas 1432x369 | 8 nodes, 7 edges, 2 groups, 0 charts, 0 panels
  -> 0 error(s), 0 open warning(s).  files in /app/output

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
  [pass] legend_present: 5 legend item(s), built from what is drawn
  [pass] deterministic_rebuild: rebuilding from the saved spec gives the identical SVG
  [pass] edit_record_present: edit_record.json / .md list every version with its element-level diff
  [pass] png_facts: [2126, 549] px at 300 dpi, ink 16.5%, min text 6.1 pt at print width
  [pass] pdf_facts: 1 page, [510.2, 131.7] pt, fonts embedded: arial.ttf, arialbd.ttf, 23/23 labels selectable
[elapsed 4s of 900]
```

## $ figctl.py spec --label invented element on purpose  < blocks

```
node zz added
  edge zze added
figure built [draw]: canvas 1432x369 | 9 nodes, 8 edges, 2 groups, 0 charts, 0 panels | 2 NOT drawn (failed verification) | saved as v002
  ERROR NODE_NOT_IN_SOURCE         node zz - 'Zzzq9 valve' (or its aliases) does not occur in the cited text: fix the label, the alias list or the anchor
  ERROR EDGE_NOT_IN_SOURCE         edge zze - the cited text does not mention 'Zzzq9 valve': the relation cannot come from it
  -> 2 error(s), 0 open warning(s).  files in /app/output
[elapsed 6s of 900]
```

## $ figctl.py rollback --to v001

```
figure built [draw]: canvas 1432x369 | 8 nodes, 7 edges, 2 groups, 0 charts, 0 panels | saved as v003
  -> 0 error(s), 0 open warning(s).  files in /app/output
```

## $ figctl.py make

```
figure built [draw]: canvas 1432x369 | 8 nodes, 7 edges, 2 groups, 0 charts, 0 panels
  -> 0 error(s), 0 open warning(s).  files in /app/output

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
  [pass] legend_present: 5 legend item(s), built from what is drawn
  [pass] deterministic_rebuild: rebuilding from the saved spec gives the identical SVG
  [pass] edit_record_present: edit_record.json / .md list every version with its element-level diff
  [pass] png_facts: [2126, 549] px at 300 dpi, ink 16.5%, min text 6.1 pt at print width
  [pass] pdf_facts: 1 page, [510.2, 131.7] pt, fonts embedded: arial.ttf, arialbd.ttf, 23/23 labels selectable
[elapsed 10s of 900]
```
