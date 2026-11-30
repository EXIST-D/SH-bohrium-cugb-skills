# Minimal example (FICTIONAL paper; none of this is an organiser case or a score)

1. Make the paper: `python3 examples/make_example_paper.py /tmp/ex/in/example-paper.pdf` (needs pymupdf).
2. Make a starting deck with this Skill's generate mode (input dir without a starting deck: `case.json`, `artifacts/slide-workorder.json`, the PDF, `artifacts/target-template.pptx`):
```bash
SK=/path/to/this/skill
python3 $SK/scripts/pslide.py --input /tmp/ex/gen --work /tmp/ex/genw --out /tmp/ex/genout prepare
python3 $SK/scripts/pslide.py --input /tmp/ex/gen --work /tmp/ex/genw --out /tmp/ex/genout ingest --drop-auto < $SK/examples/example-generate-plan.txt
python3 $SK/scripts/pslide.py --input /tmp/ex/gen --work /tmp/ex/genw --out /tmp/ex/genout make      # -> /tmp/ex/genout/presentation.pptx = the starting deck
```
3. Edit input: copy that deck to `/tmp/ex/edit/artifacts/starting-deck.pptx`, add the PDF, `case.json` (`output_contract`: case_id, status, editable_source, export_artifact, content_map, compliance_checks, exceptions) and
   `artifacts/slide-workorder.json` = `{"mode": "edit", "total_slides": 8, "audience": "visiting high-school students", "language": "en"}`.
4. Run: `prepare` (MODE: edit), `edit < examples/example-wrong-edit.txt` (refused), `edit < examples/example-edits.txt`, `diff`, `make`. `examples/example-session.txt` is the real transcript.

Files: `example-generate-plan.txt`, `example-wrong-edit.txt`, `example-edits.txt`, `example-session.txt`, `example-result.json` (`status: success`; the refused edit is listed as "withdrawn on purpose"), `example-change_log.md`, `example-diff.md`,
`example-slide_evidence_map.md`, `example-time_plan.md`, `example-render-report.json`, `make_example_paper.py`.
