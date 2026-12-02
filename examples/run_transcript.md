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
  E003  Active Dvlx inhibits the destruction complex Axn-GSK. Axn-GSK regulates Bcat1 in the cytoplasm. The sign of th
  E004  Accumulated Bcat1 translocates into the nucleus, where it binds the transcription factor Tcf9. Tcf9 activates 

Evidence to review (select endpoints and confirm in context):
  @E003.2    [unsigned verb] Axn-GSK regulates Bcat1 in the cytoplasm.
  @E003.3    [unsigned verb] The sign of this influence is unresolved.
  @E004.3    [tentative, passive voice] Dkkn1 may be induced by Tcf9.

RELATION CANDIDATES (cue sentences; entities are guesses; YOU decide type and direction; passive = the first-named entity may be the target):
  E002.1    binds                        ligand, Wnx7, Frzl2 | The ligand Wnx7 is secreted into the extracellular space and binds the membrane receptor F
  E002.2    activates,binds              Wnx7, Frzl2 | Binding of Wnx7 to Frzl2 activates the cytoplasmic adaptor Dvlx.
  E004.1    binds,transports             Bcat1, Tcf9 | Accumulated Bcat1 translocates into the nucleus, where it binds the transcription factor T
  E004.2    activates                    Tcf9, MYCX | Tcf9 activates MYCX.
  E004.3    activates                    PASSIVE Dkkn1, Tcf9 | Dkkn1 may be induced by Tcf9.
  E004.4    inhibits,produces            Dkkn1, Frzl2 | Dkkn1 blocks Frzl2 at the membrane, closing a feedback loop.

AUTO-DRAFT: 4 unambiguous two-entity sentences (mention order = direction; dashed = unverified) -> saved and delivered now so that something exists; it is flagged DRAFT / partial until you replace it with `spec` blocks.

NEXT: read what matters (`figctl read E012 fig:2 D:table`), then submit the figure as blocks:  figctl spec <<'EOF' ... EOF   (see SKILL.md: block format).  Then `figctl make`.
[elapsed 1s of 900]
```

## $ figctl.py spec  < blocks

```
(the auto-draft is replaced by your blocks)
  figure: kind, species, title
  graph: 8 edge(s), 7 new node(s) (Wnx7, Frzl2, Dvlx, Bcat1, Dkkn1, Tcf9, MYCX), 4 group(s)
figure built [draw]: canvas 560x1023 | 8 nodes, 8 edges, 4 groups, 0 charts, 0 panels | saved as v002
  -> 0 error(s), 0 open warning(s).  files in /app/output
[elapsed 4s of 900]
```

## $ figctl.py make

```
figure built [draw]: canvas 560x1023 | 8 nodes, 8 edges, 4 groups, 0 charts, 0 panels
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
  [pass] legend_present: 9 legend item(s), built from what is drawn
  [pass] deterministic_rebuild: rebuilding from the saved spec gives the identical SVG
  [pass] edit_record_present: edit_record.json / .md list every version with its element-level diff
  [pass] png_facts: [2126, 3886] px at 300 dpi, ink 8.3%, min text 11.8 pt at print width
  [pass] pdf_facts: 1 page, [510.2, 932.7] pt, fonts embedded: arial.ttf, arialbd.ttf, ariali.ttf, 23/23 labels selectable
[elapsed 8s of 900]
```

## $ figctl.py spec --label invented element on purpose  < blocks

```
node z1 added
  edge ze added
figure built [draw]: canvas 560x1023 | 9 nodes, 9 edges, 4 groups, 0 charts, 0 panels | 2 NOT drawn (failed verification) | saved as v003
  ERROR NODE_NOT_IN_SOURCE         node z1 - 'Zzzq9' (or its aliases) does not occur in the cited text: fix the label, the alias list or the anchor
  ERROR INFLUENCE_NO_JOINT_CLAUSE  edge ze - Cite a clause that relates these two endpoints. Their separate mentions do not establish a direct signed influence.
  -> 2 error(s), 0 open warning(s).  files in /app/output
[elapsed 11s of 900]
```

## $ figctl.py rollback --to v002

```
figure built [draw]: canvas 560x1023 | 8 nodes, 8 edges, 4 groups, 0 charts, 0 panels | saved as v004
  -> 0 error(s), 0 open warning(s).  files in /app/output
```

## $ figctl.py make

```
figure built [draw]: canvas 560x1023 | 8 nodes, 8 edges, 4 groups, 0 charts, 0 panels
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
  [pass] legend_present: 9 legend item(s), built from what is drawn
  [pass] deterministic_rebuild: rebuilding from the saved spec gives the identical SVG
  [pass] edit_record_present: edit_record.json / .md list every version with its element-level diff
  [pass] png_facts: [2126, 3886] px at 300 dpi, ink 8.3%, min text 11.8 pt at print width
  [pass] pdf_facts: 1 page, [510.2, 932.7] pt, fonts embedded: arial.ttf, arialbd.ttf, ariali.ttf, 23/23 labels selectable
[elapsed 19s of 900]
```
