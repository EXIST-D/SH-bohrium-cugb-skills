# Minimal example (INVENTED content; none of this is an organiser case or a score)

1. Make the inputs (needs python-pptx and Pillow):
   `python3 examples/make_example_source_deck.py /tmp/ex/in/artifacts/starting-deck.pptx` (a messy 4:3 deck: hard-coded Courier / magenta, bold / italic / subscript runs, a picture, a table, a native chart, a callout, Chinese text, notes)
   `python3 examples/make_example_template.py /tmp/ex/in/artifacts/target-template.pptx` (a plain 16:9 master with Georgia / Arial / Songti SC theme fonts)
2. `/tmp/ex/in/case.json` = `{"case_id": "SYN-ex-adapt", "output_contract": ["case_id","status","editable_source","export_artifact","content_map","compliance_checks","exceptions"]}`,
   `/tmp/ex/in/artifacts/slide-workorder.json` = `{"mode": "adapt", "total_slides": 6, "language": "en"}`.
3. Run:
```bash
SK=/path/to/this/skill
A="--input /tmp/ex/in --work /tmp/ex/work --out /tmp/ex/out"
python3 $SK/scripts/pslide.py $A prepare                        # MODE: adapt, MAPPING, deck delivered at once
python3 $SK/scripts/pslide.py $A map < $SK/examples/example-map.txt
python3 $SK/scripts/pslide.py $A edit < $SK/examples/example-edits.txt
python3 $SK/scripts/pslide.py $A audit
python3 $SK/scripts/pslide.py $A make
```
4. Files: `example-map.txt`, `example-edits.txt`, `example-session.txt` (real transcript), `example-result.json` (`status: success`; the three removals are listed as "removed on purpose"), `example-mapping.md`, `example-deviations.md`,
   `example-consistency.md`, `example-content_preservation.md`, `example-export_parity.md`, `example-change_log.md`, `example-render-report.json`, the two generators.
