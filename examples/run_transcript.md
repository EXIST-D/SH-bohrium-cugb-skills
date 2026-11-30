# Real transcript of the example run (invented material; commands run in order; times and temp paths vary)

## $ figctl.py prepare

```
== TASK ==
EXAMPLE task (fictional): draw the figure described by the source material.


WORKORDER (raw; it wins over everything here):
{"workorder": "biological_mechanism_pathway", "note": "EXAMPLE work order written by the skill author; the real figure-workorder.json of a case has its own fields"}

case.json:
{"case_id": "EX-PATHWAY", "kind": "example-fictional-NOT-A-CASE", "output_contract": ["case_id", "status", "editable_source", "export_artifact", "content_map", "compliance_checks", "exceptions"]}

KIND: pathway (workorder/case text: 'biological_mechanism').  change with: figctl mode kind=<schematic|pathway|apparatus|route|chart|abstract>
export constraints found: {"formats": []}
(sources indexed in 0s)

text sources: source.txt
  E001  Fictional example for tests only (not a real paper).
  E002  The ligand Wnx7 is secreted into the extracellular space and binds the membrane receptor Frzl2. Binding of Wnx
  E003  Active Dvlx inhibits the destruction complex Axn-GSK. Because the destruction complex is inhibited, the transc
  E004  Accumulated Bcat1 translocates into the nucleus, where it binds the transcription factor Tcf9 and activates th

RELATION CANDIDATES (cue sentences; entities are guesses; YOU decide type and direction; passive = the first-named entity may be the target):
  E002.1    binds                        ligand, Wnx7, Frzl2 | The ligand Wnx7 is secreted into the extracellular space and binds the membrane receptor F
  E002.2    activates,binds              Wnx7, Frzl2 | Binding of Wnx7 to Frzl2 activates the cytoplasmic adaptor Dvlx.
  E003.2    inhibits,phosphorylates      destruction complex, Bcat1 | Because the destruction complex is inhibited, the transcription factor Bcat1 is no longer 
  E004.1    activates,binds,transports   Bcat1, Tcf9, MYCX | Accumulated Bcat1 translocates into the nucleus, where it binds the transcription factor T
  E004.2    activates,inhibits,produces  PASSIVE Dkkn1, Bcat1, Tcf9, Frzl2 | Expression of the inhibitor Dkkn1 is induced by Bcat1-Tcf9 and Dkkn1 blocks Frzl2 at the m

AUTO-DRAFT: 2 unambiguous two-entity sentences (mention order = direction; dashed = unverified) -> saved and delivered now so that something exists; it is flagged DRAFT / partial until you replace it with `spec` blocks.

NEXT: read what matters (`figctl read E012 fig:2 D:table`), then submit the figure as blocks:  figctl spec <<'EOF' ... EOF   (see SKILL.md: block format).  Then `figctl make`.
[elapsed 0s of 900]
```

## $ figctl.py spec  < blocks

```
(the auto-draft is replaced by your blocks)
  figure: kind, species, title
  group extra added
  group mem added
  group cyto added
  group nuc added
  node wnx7 added
  node frzl2 added
  node dvlx added
  node axn added
  node bcat1 added
  node tcf9 added
  node mycx added
  node dkkn1 added
  edge e1 added
  edge e2 added
  edge e3 added
  edge e4 added
  edge e5 added
  edge e6 added
  edge e7 added
  edge e8 added
figure built [draw]: canvas 560x971 | 8 nodes, 8 edges, 4 groups, 0 charts, 0 panels | saved as v002
  warn  UPSTREAM_BELOW             edge e7 - an upstream node sits in a lower compartment than its target: the cascade reads against the page direction (declare it as transports / feedback if it is a move)
  -> 0 error(s), 1 open warning(s).  files in /tmp/example/out
[elapsed 1s of 900]
```

## $ figctl.py make

```
figure built [draw]: canvas 560x971 | 8 nodes, 8 edges, 4 groups, 0 charts, 0 panels
  warn  UPSTREAM_BELOW             edge e7 - an upstream node sits in a lower compartment than its target: the cascade reads against the page direction (declare it as transports / feedback if it is a move)
  -> 0 error(s), 1 open warning(s).  files in /tmp/example/out

result.json status: success
  [pass] source_grounding: no problem found
  [warn] relation_type_and_direction: UPSTREAM_BELOW: an upstream node sits in a lower compartment than its target: the cascade reads against the page direction (de
  [pass] numbers_units_provenance: no problem found
  [pass] data_mapping_readback: no problem found
  [pass] layout_and_text_fit: no problem found
  [pass] contrast_and_print_size: no problem found
  [pass] png_export: no problem found
  [pass] pdf_export: no problem found
  [pass] editable_svg: no problem found
  [pass] fonts: no problem found
  [pass] legend_present: 6 legend item(s), built from what is drawn
  [pass] deterministic_rebuild: rebuilding from the saved spec gives the identical SVG
  [pass] edit_record_present: edit_record.json / .md list every version with its element-level diff
  [pass] png_facts: [1750, 3037] px at 300 dpi, ink 8.6%, min text 11.8 pt at print width
  [pass] pdf_facts: 1 page, [420.0, 728.8] pt, fonts embedded: Arial Bold.ttf, Arial Italic.ttf, Arial.ttf, 19/19 labels selectable
exceptions (1):
  - [warn UPSTREAM_BELOW] edge e7: an upstream node sits in a lower compartment than its target: the cascade reads against the page direction (declare it as transports / feedback if it is a move)
[elapsed 2s of 900]
```

## $ figctl.py spec --label invented element on purpose  < blocks

```
node z1 added
  edge ze added
figure built [draw]: canvas 560x971 | 9 nodes, 9 edges, 4 groups, 0 charts, 0 panels | 2 NOT drawn (failed verification) | saved as v003
  ERROR NODE_NOT_IN_SOURCE         node z1 - 'Zzzq9' (or its aliases) does not occur in the cited text: fix the label, the alias list or the anchor
  ERROR EDGE_NOT_IN_SOURCE         edge ze - the cited text does not mention 'Zzzq9': the relation cannot come from it
  warn  UPSTREAM_BELOW             edge e7 - an upstream node sits in a lower compartment than its target: the cascade reads against the page direction (declare it as transports / feedback if it is a move)
  -> 2 error(s), 1 open warning(s).  files in /tmp/example/out
[elapsed 2s of 900]
```

## $ figctl.py rollback --to v002

```
figure built [draw]: canvas 560x971 | 8 nodes, 8 edges, 4 groups, 0 charts, 0 panels | saved as v004
  warn  UPSTREAM_BELOW             edge e7 - an upstream node sits in a lower compartment than its target: the cascade reads against the page direction (declare it as transports / feedback if it is a move)
  -> 0 error(s), 1 open warning(s).  files in /tmp/example/out
```

## $ figctl.py make

```
figure built [draw]: canvas 560x971 | 8 nodes, 8 edges, 4 groups, 0 charts, 0 panels
  warn  UPSTREAM_BELOW             edge e7 - an upstream node sits in a lower compartment than its target: the cascade reads against the page direction (declare it as transports / feedback if it is a move)
  -> 0 error(s), 1 open warning(s).  files in /tmp/example/out

result.json status: success
  [pass] source_grounding: no problem found
  [warn] relation_type_and_direction: UPSTREAM_BELOW: an upstream node sits in a lower compartment than its target: the cascade reads against the page direction (de
  [pass] numbers_units_provenance: no problem found
  [pass] data_mapping_readback: no problem found
  [pass] layout_and_text_fit: no problem found
  [pass] contrast_and_print_size: no problem found
  [pass] png_export: no problem found
  [pass] pdf_export: no problem found
  [pass] editable_svg: no problem found
  [pass] fonts: no problem found
  [pass] legend_present: 6 legend item(s), built from what is drawn
  [pass] deterministic_rebuild: rebuilding from the saved spec gives the identical SVG
  [pass] edit_record_present: edit_record.json / .md list every version with its element-level diff
  [pass] png_facts: [1750, 3037] px at 300 dpi, ink 8.6%, min text 11.8 pt at print width
  [pass] pdf_facts: 1 page, [420.0, 728.8] pt, fonts embedded: Arial Bold.ttf, Arial Italic.ttf, Arial.ttf, 19/19 labels selectable
exceptions (1):
  - [warn UPSTREAM_BELOW] edge e7: an upstream node sits in a lower compartment than its target: the cascade reads against the page direction (declare it as transports / feedback if it is a move)
[elapsed 4s of 900]
```
