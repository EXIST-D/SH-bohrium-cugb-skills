# Minimal example (FICTIONAL paper; none of this is an organiser case or a score)

1. `python3 examples/make_example_paper.py /tmp/ex/in/example-paper.pdf` (3-page invented study; needs pymupdf)
2. Input directory like the runtime's: `/input/case.json` = `{"case_id":"SYN-ex","output_contract":["case_id","status","editable_source","export_artifact","content_map","compliance_checks","exceptions"]}`,
   `/input/artifacts/slide-workorder.json` = `{"total_slides": 8, "duration_minutes": 10, "audience": "a geoscience journal club", "language": "en"}`, the PDF, a template `.pptx` (`artifacts/target-template.pptx`).
3. Run:
```bash
SK=/path/to/this/skill
python3 $SK/scripts/pslide.py --input /tmp/ex/in --work /tmp/ex/work --out /tmp/ex/out prepare
python3 $SK/scripts/pslide.py --input /tmp/ex/in --work /tmp/ex/work --out /tmp/ex/out ingest --drop-auto < $SK/examples/example-plan.txt
python3 $SK/scripts/pslide.py --input /tmp/ex/in --work /tmp/ex/work --out /tmp/ex/out make
```
4. Files: `example-plan.txt` (brief, storyline, 8 slides with seconds/strength, 6 questions, omit log) - `example-result.json` (real result: `status: success`) - `example-brief.md`, `example-time_plan.md`, `example-qa_bank.md`,
   `example-selection_log.md`, `example-slide_evidence_map.md` (the talk records of that run) - `example-render-report.json` - `make_example_paper.py`.
A first `prepare` alone leaves an auto-drafted deck (`status: partial`) as a safety net.
