# Real transcript of the example run (invented material; commands run in order; times and temp paths vary)

## $ figctl.py prepare

```
== TASK ==
EXAMPLE task (fictional): draw the figure described by the source material.


WORKORDER (raw; it wins over everything here):
{"workorder": "graphical_abstract", "note": "EXAMPLE work order written by the skill author; the real figure-workorder.json of a case has its own fields"}

case.json:
{"case_id": "EX-ABSTRACT", "kind": "example-fictional-NOT-A-CASE", "output_contract": ["case_id", "status", "editable_source", "export_artifact", "content_map", "compliance_checks", "exceptions"]}

KIND: abstract (workorder/case text: 'graphical_abstract').  change with: figctl mode kind=<schematic|pathway|apparatus|route|chart|abstract>
export constraints found: {"formats": []}
(sources indexed in 0s)

text sources: source.txt
  E001  Fictional example for tests only (not a real paper).
  E002  The ligand Wnx7 is secreted into the extracellular space and binds the membrane receptor Frzl2. Binding of Wnx
  E003  Active Dvlx inhibits the destruction complex Axn-GSK. Because the destruction complex is inhibited, the transc
  E004  Accumulated Bcat1 translocates into the nucleus, where it binds the transcription factor Tcf9 and activates th

data table D:viability  (viability.csv)  8 rows
   column Compound             unit -        e.g. Vehicle, Drug Q1, Drug Q2, Drug Q3
   column Cell line            unit -        e.g. A549, A549, A549, A549
   column Viability            unit %        e.g. 100, 82, 47, 21
   column SD                   unit %        e.g. 4.1, 5.2, 6.0, 3.3
   column Sig                  unit -        e.g. , *, **, ***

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
  figure: columns, kind, title
  chart c1 saved
  panel p1 saved
  node wnx7 added
  node frzl2 added
  node dvlx added
  edge e1 added
  edge e2 added
  panel p2 saved
  panel p3 saved
figure built [abstract]: canvas 900x538 | 3 nodes, 2 edges, 0 groups, 1 charts, 3 panels | saved as v002
  -> 0 error(s), 0 open warning(s).  files in /tmp/example/out
[elapsed 1s of 900]
```

## $ figctl.py make

```
figure built [abstract]: canvas 900x538 | 3 nodes, 2 edges, 0 groups, 1 charts, 3 panels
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
  [pass] legend_present: 3 legend item(s), built from what is drawn
  [pass] deterministic_rebuild: rebuilding from the saved spec gives the identical SVG
  [pass] edit_record_present: edit_record.json / .md list every version with its element-level diff
  [pass] png_facts: [2812, 1684] px at 300 dpi, ink 54.4%, min text 6.2 pt at print width
  [pass] pdf_facts: 1 page, [675.0, 404.2] pt, fonts embedded: Arial Bold.ttf, Arial.ttf, 29/29 labels selectable
[elapsed 2s of 900]
```

## $ figctl.py spec --label invented element on purpose  < blocks

```
panel p4 saved
figure built [abstract]: canvas 900x636 | 3 nodes, 2 edges, 0 groups, 1 charts, 4 panels | 1 NOT drawn (failed verification) | saved as v003
  ERROR NUMBER_NOT_IN_SOURCE       panel p4 item 'Zzzq9 raised the output by 88 ' - number 88 in 'Zzzq9 raised the output by 88 mg' is not in the cited text
  ERROR ENTITY_NOT_IN_SOURCE       panel p4 item 'Zzzq9 raised the output by 88 ' - name(s) Zzzq9 in 'Zzzq9 raised the output by 88 mg' do not occur in the cited text
  warn  CLAIM_WEAK_SUPPORT         panel p4 item 'Zzzq9 raised the output by 88 ' - only 0% of the content words of 'Zzzq9 raised the output by 88 mg' occur in the cited text: check that the source says this
  -> 2 error(s), 1 open warning(s).  files in /tmp/example/out
[elapsed 2s of 900]
```

## $ figctl.py rollback --to v002

```
figure built [abstract]: canvas 900x538 | 3 nodes, 2 edges, 0 groups, 1 charts, 3 panels | saved as v004
  -> 0 error(s), 0 open warning(s).  files in /tmp/example/out
```

## $ figctl.py make

```
figure built [abstract]: canvas 900x538 | 3 nodes, 2 edges, 0 groups, 1 charts, 3 panels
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
  [pass] legend_present: 3 legend item(s), built from what is drawn
  [pass] deterministic_rebuild: rebuilding from the saved spec gives the identical SVG
  [pass] edit_record_present: edit_record.json / .md list every version with its element-level diff
  [pass] png_facts: [2812, 1684] px at 300 dpi, ink 54.4%, min text 6.2 pt at print width
  [pass] pdf_facts: 1 page, [675.0, 404.2] pt, fonts embedded: Arial Bold.ttf, Arial.ttf, 29/29 labels selectable
[elapsed 4s of 900]
```
