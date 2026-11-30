# Real transcript of the example run (invented material; commands run in order; times and temp paths vary)

## $ figctl.py prepare

```
== TASK ==
EXAMPLE task (fictional): draw the figure described by the source material.


WORKORDER (raw; it wins over everything here):
{"workorder": "editable_relationship_schematic", "note": "EXAMPLE work order written by the skill author; the real figure-workorder.json of a case has its own fields"}

case.json:
{"case_id": "EX-SCHEMATIC", "kind": "example-fictional-NOT-A-CASE", "output_contract": ["case_id", "status", "editable_source", "export_artifact", "content_map", "compliance_checks", "exceptions"]}

KIND: schematic (workorder/case text: 'relationship').  change with: figctl mode kind=<schematic|pathway|apparatus|route|chart|abstract>
export constraints found: {"formats": []}
(sources indexed in 0s)

text sources: source.txt
  E001  Fictional example for tests only (not a real paper).
  E002  The monitoring platform consists of an edge layer and a cloud layer. The edge layer contains temperature senso
  E003  Temperature sensors send readings to the gateway. The gateway uploads the readings to the time-series database

(no auto-draft: no unambiguous two-entity relation sentence found)

NEXT: read what matters (`figctl read E012 fig:2 D:table`), then submit the figure as blocks:  figctl spec <<'EOF' ... EOF   (see SKILL.md: block format).  Then `figctl make`.
[elapsed 0s of 900]
```

## $ figctl.py spec  < blocks

```
figure: kind, title
  group platform added
  group edge added
  group cloud added
  node s added
  node g added
  node db added
  node an added
  node op added
  edge a added
  edge b added
  edge c added
  edge d added
figure built [draw]: canvas 560x847 | 5 nodes, 4 edges, 3 groups, 0 charts, 0 panels | saved as v001
  warn  RELATION_NOT_STATED        edge a - the sentence names both endpoints but no relation verb (Temperature sensors send readings to the gateway.): check that 'flows' is really what the source says
  warn  RELATION_NOT_STATED        edge b - the sentence names both endpoints but no relation verb (The gateway uploads the readings to the time-series database.): check that 'flows' is really what the source says
  warn  RELATION_NOT_STATED        edge c - the sentence names both endpoints but no relation verb (The analytics service reads the time-series database and sends alerts to the ope): check that 'flows' is really what the source says
  warn  RELATION_NOT_STATED        edge d - the sentence names both endpoints but no relation verb (The analytics service reads the time-series database and sends alerts to the ope): check that 'flows' is really what the source says
  -> 0 error(s), 4 open warning(s).  files in /tmp/example/out
[elapsed 0s of 900]
```

## $ figctl.py make

```
figure built [draw]: canvas 560x847 | 5 nodes, 4 edges, 3 groups, 0 charts, 0 panels
  warn  RELATION_NOT_STATED        edge a - the sentence names both endpoints but no relation verb (Temperature sensors send readings to the gateway.): check that 'flows' is really what the source says
  warn  RELATION_NOT_STATED        edge b - the sentence names both endpoints but no relation verb (The gateway uploads the readings to the time-series database.): check that 'flows' is really what the source says
  warn  RELATION_NOT_STATED        edge c - the sentence names both endpoints but no relation verb (The analytics service reads the time-series database and sends alerts to the ope): check that 'flows' is really what the source says
  warn  RELATION_NOT_STATED        edge d - the sentence names both endpoints but no relation verb (The analytics service reads the time-series database and sends alerts to the ope): check that 'flows' is really what the source says
  -> 0 error(s), 4 open warning(s).  files in /tmp/example/out

result.json status: success
  [pass] source_grounding: no problem found
  [warn] relation_type_and_direction: RELATION_NOT_STATED: the sentence names both endpoints but no relation verb (Temperature sensors send readings to the gateway.): ch; RELATION_NOT_STAT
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
  [pass] png_facts: [1750, 2649] px at 300 dpi, ink 7.5%, min text 10.9 pt at print width
  [pass] pdf_facts: 1 page, [420.0, 635.8] pt, fonts embedded: Arial Bold.ttf, Arial.ttf, 17/17 labels selectable
exceptions (4):
  - [warn RELATION_NOT_STATED] edge a: the sentence names both endpoints but no relation verb (Temperature sensors send readings to the gateway.): check that 'flows' is really what the source says
  - [warn RELATION_NOT_STATED] edge b: the sentence names both endpoints but no relation verb (The gateway uploads the readings to the time-series database.): check that 'flows' is really what the source says
  - [warn RELATION_NOT_STATED] edge c: the sentence names both endpoints but no relation verb (The analytics service reads the time-series database and sends alerts to the ope): check that 'flows' is really what the source s
  - [warn RELATION_NOT_STATED] edge d: the sentence names both endpoints but no relation verb (The analytics service reads the time-series database and sends alerts to the ope): check that 'flows' is really what the source s
[elapsed 1s of 900]
```

## $ figctl.py spec --label invented element on purpose  < blocks

```
node zz added
  edge zze added
figure built [draw]: canvas 560x847 | 6 nodes, 5 edges, 3 groups, 0 charts, 0 panels | 2 NOT drawn (failed verification) | saved as v002
  ERROR NODE_NOT_IN_SOURCE         node zz - 'Zzzq9 server' (or its aliases) does not occur in the cited text: fix the label, the alias list or the anchor
  ERROR EDGE_NOT_IN_SOURCE         edge zze - the cited text does not mention 'Zzzq9 server': the relation cannot come from it
  warn  RELATION_NOT_STATED        edge a - the sentence names both endpoints but no relation verb (Temperature sensors send readings to the gateway.): check that 'flows' is really what the source says
  warn  RELATION_NOT_STATED        edge b - the sentence names both endpoints but no relation verb (The gateway uploads the readings to the time-series database.): check that 'flows' is really what the source says
  warn  RELATION_NOT_STATED        edge c - the sentence names both endpoints but no relation verb (The analytics service reads the time-series database and sends alerts to the ope): check that 'flows' is really what the source says
  warn  RELATION_NOT_STATED        edge d - the sentence names both endpoints but no relation verb (The analytics service reads the time-series database and sends alerts to the ope): check that 'flows' is really what the source says
  -> 2 error(s), 4 open warning(s).  files in /tmp/example/out
[elapsed 2s of 900]
```

## $ figctl.py rollback --to v001

```
figure built [draw]: canvas 560x847 | 5 nodes, 4 edges, 3 groups, 0 charts, 0 panels | saved as v003
  warn  RELATION_NOT_STATED        edge a - the sentence names both endpoints but no relation verb (Temperature sensors send readings to the gateway.): check that 'flows' is really what the source says
  warn  RELATION_NOT_STATED        edge b - the sentence names both endpoints but no relation verb (The gateway uploads the readings to the time-series database.): check that 'flows' is really what the source says
  warn  RELATION_NOT_STATED        edge c - the sentence names both endpoints but no relation verb (The analytics service reads the time-series database and sends alerts to the ope): check that 'flows' is really what the source says
  warn  RELATION_NOT_STATED        edge d - the sentence names both endpoints but no relation verb (The analytics service reads the time-series database and sends alerts to the ope): check that 'flows' is really what the source says
  -> 0 error(s), 4 open warning(s).  files in /tmp/example/out
```

## $ figctl.py make

```
figure built [draw]: canvas 560x847 | 5 nodes, 4 edges, 3 groups, 0 charts, 0 panels
  warn  RELATION_NOT_STATED        edge a - the sentence names both endpoints but no relation verb (Temperature sensors send readings to the gateway.): check that 'flows' is really what the source says
  warn  RELATION_NOT_STATED        edge b - the sentence names both endpoints but no relation verb (The gateway uploads the readings to the time-series database.): check that 'flows' is really what the source says
  warn  RELATION_NOT_STATED        edge c - the sentence names both endpoints but no relation verb (The analytics service reads the time-series database and sends alerts to the ope): check that 'flows' is really what the source says
  warn  RELATION_NOT_STATED        edge d - the sentence names both endpoints but no relation verb (The analytics service reads the time-series database and sends alerts to the ope): check that 'flows' is really what the source says
  -> 0 error(s), 4 open warning(s).  files in /tmp/example/out

result.json status: success
  [pass] source_grounding: no problem found
  [warn] relation_type_and_direction: RELATION_NOT_STATED: the sentence names both endpoints but no relation verb (Temperature sensors send readings to the gateway.): ch; RELATION_NOT_STAT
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
  [pass] png_facts: [1750, 2649] px at 300 dpi, ink 7.5%, min text 10.9 pt at print width
  [pass] pdf_facts: 1 page, [420.0, 635.8] pt, fonts embedded: Arial Bold.ttf, Arial.ttf, 17/17 labels selectable
exceptions (4):
  - [warn RELATION_NOT_STATED] edge a: the sentence names both endpoints but no relation verb (Temperature sensors send readings to the gateway.): check that 'flows' is really what the source says
  - [warn RELATION_NOT_STATED] edge b: the sentence names both endpoints but no relation verb (The gateway uploads the readings to the time-series database.): check that 'flows' is really what the source says
  - [warn RELATION_NOT_STATED] edge c: the sentence names both endpoints but no relation verb (The analytics service reads the time-series database and sends alerts to the ope): check that 'flows' is really what the source s
  - [warn RELATION_NOT_STATED] edge d: the sentence names both endpoints but no relation verb (The analytics service reads the time-series database and sends alerts to the ope): check that 'flows' is really what the source s
[elapsed 3s of 900]
```
