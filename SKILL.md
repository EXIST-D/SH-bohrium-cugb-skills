---
name: talk-organizer-ledger
description: "Organise a research paper into an academic talk for a stated goal, audience and time: write an explicit brief (goal, success test, audience expertise, likely concerns, minutes), pick one claim per slide with its evidence anchor (figure / table / section / page) and an evidence-strength label, budget seconds per slide, prepare a question bank with anchored answers and backup slides, keep a record of what was left out and why, and deliver an editable deck built inside the given PowerPoint template with speaker notes, a real rendered PDF/PNG preview and an honest result.json. Use whenever a task asks to plan, organise, structure or prepare a talk / defence / progress report / journal-club presentation from a paper or research material, not just to convert text to slides. English and Chinese."
---

# talk-organizer-ledger

A talk is shaped by **its goal, its audience and its clock**, not by the paper's table of contents. You make those explicit; the scripts keep you honest:
every statement must trace to the paper (quote verbatim, numbers + units present in the cited text, figure kind), every claim carries a **strength** the cited
evidence can support, the **seconds** must add up to the talk, the **question bank** must cover mechanism / data / control / limitation with anchored answers, and
**what you left out** is recorded. The deck is built inside the template, rendered for real, and `result.json` says exactly what was and was not verified.
Nothing calls a model or the network. Not for: reading the paper for you, polishing prose, drawing new figures.


Before finalizing, read `time_plan.md` against the original workorder. Subtract any explicit Q&A reserve from the session and schedule the main talk within the remaining allowance. Rehearse the notes, plain-language definitions and transitions against each cumulative time, shorten any overruns and re-ingest. Backup slides stay outside the main clock. Review `qa_bank.md` and make each jump point to the slide that cites the answer's evidence.

## Working with batches

Each generate-mode `ingest` saves the current plan, rebuilds the deck and refreshes the deliverables. Use `ingest --no-make` to defer a render. Once your slides cover the core roles or meet the requested count, leftover automatic slides are removed. Figure-panel references such as Figure 2c resolve to the parent figure when available. After export, inspect the render checks and any font-fit repairs recorded in `result.json`.

## Budget: 64 model requests, 900 seconds - plan for about 25 requests
| step | requests | what |
|-|-|-|
| 1 | 1 | `prepare` (parse, evidence, template, auto-draft deck saved at once) |
| 2 | 5-8 | read the workorder printout, then `read` the sections the cues point to; read the captions you will show |
| 3 | 1-2 | `ingest` the **brief** and the storyline |
| 4 | 3-5 | `ingest` slides in batches of 3-5 (with seconds / strength), the `=== qa` bank and the `=== omit` log |
| 5 | 2-4 | `make`, fix what it reports (errors first) |
**After ~600 s run `make` and stop.** The auto-draft in `/app/output` is a real deck from second ~20 (status `partial`).

## Quick start (`SK` = directory of this file)
```bash
SK=/skills/weekly-skill
python3 $SK/scripts/pslide.py prepare                  # /input -> /app/work/pslide -> /app/output  (--input --work --out to override)
python3 $SK/scripts/pslide.py cues --kind result,limitation --top 12
python3 $SK/scripts/pslide.py read --sec sec:3         # also --ids E010-E030 | --page 5 | --fig fig:3 | --tab tab:2
python3 $SK/scripts/pslide.py ingest --drop-auto <<'EOF'
...blocks (below)...
EOF
python3 $SK/scripts/pslide.py make                     # build + render + finalize
```
`prepare` prints the **raw workorder and case.json** (they fix slide count, mode, audience, duration, language, footer: read them first), the paper outline with anchors, figures (kind hints), tables, template layouts and the strongest sentences.

## The workflow
1. **Brief first** (`=== brief`): `goal` = what the audience must believe, decide or do afterwards (not "present the paper"); `success_test` = how you would know; `audience` + `expertise` (novice | mixed | expert);
   `concerns` = the 2-3 doubts this audience will have; `minutes` from the workorder; `narrative` only if you deliberately depart from problem -> approach -> evidence -> limits -> conclusion.
2. **Budget the clock**: roughly 5 s per word you would say. Experts: background <= 20% of the time. Novices: >= 25% and gloss every acronym on first use (`gloss: CNN = a network that learns from local patterns`). Leave 5-15% for transitions.
3. **Choose the line, then cut**: problem, approach, 2-4 findings, the authors' own limits, conclusion. Everything else goes to a backup slide or the omit log with a reason. Do not walk through the paper's sections.
4. **One claim per slide**: title = the claim (<= 20 words), 2-4 bullets, one figure or one table. Every bullet has `@anchors`; copy numbers and units exactly (`!derived` if computed).
5. **Label strength** on result and conclusion slides: `strong` (own data, unhedged, stated plainly), `moderate` (own data but one dataset / hedged / indicative), `weak` (suggested, preliminary, background only). The checker caps it by what the cited text supports;
   the conclusion can never be stronger than the weakest result. Say it in the talk too ("this is indicative").
6. **Notes** (40-90 words) say what the slide does not: why it matters to *this* audience, how to read the figure, the hand-over (`transition:`). `seconds:` on every main slide; the notes must be speakable in that time.
7. **Question bank** (`=== qa`): at least one each of mechanism, data, control (comparison), limitation, plus one per audience concern; each answer anchored, numbers from the paper, `jump:` = the slide (main or backup) to show. Backup slides = `role: backup`, listed after the main slides.
8. **Selection record** (`=== omit`): `- fig:7 :: reason` for the figures/tables/sections you deliberately left out. Strong result sentences that are neither used nor listed are flagged.
9. `make`; fix every ERROR; re-send a slide with the **same id** to replace it.

## Block format (details: `references/plan-format.md`)
```
=== brief
goal: Convince the panel that ... and say where it fails.
success_test: A panelist can restate the idea and the main limitation in one sentence each.
venue: thesis committee      audience: seismology faculty      expertise: expert
concerns: generalisation to other networks; false alarms; label bias
minutes: 12                  narrative: (optional)
=== story
problem: ... @E003.1        approach: ... @E004.2      finding: ... @E005.2      limit: ... @E006.2      conclusion: ... @E007.1
=== slide s4
role: result            seconds: 90          strength: moderate
title: The fused model reaches 91.2% accuracy, above both baselines
- Fused model: 91.2% overall accuracy @E005.2 || "The fused model reaches 91.2%"
figure: fig:2 own        (or table: tab:1)
gloss: RF = random forest, many small decision trees voting
notes: Read the bars left to right ... (what the slide does not say)
transition: Does it also find the landslides?
=== qa q3
category: control       concern: (optional, one of your concerns)
q: Would another threshold beat it?
a: STA/LTA never exceeds 67% precision at the thresholds tried. @E050.1
jump: b1
=== omit
- fig:7 :: training curves say little about test performance
- tab:2 :: 46-row list, not legible on a slide
===
```
Roles: title, problem, context, method, result, limitation, conclusion, backup, section. Anchors: `E012.3`, `fig:3`, `tab:2`, `sec:3`, `p:7`.

## What the checks mean (`references/checks.md`: every code)
Evidence checks (quotes, numbers+units, figure kind, notes not a copy, density, anchors) as in the paper-to-slides family, plus the talk layer:
| code | fix |
|-|-|
| BRIEF_INCOMPLETE / VAGUE_GOAL / NO_SUCCESS_TEST | send goal, audience, expertise, minutes; make the goal about the audience's belief or decision |
| TIME_BUDGET / NO_SECONDS / NOTES_LONGER_THAN_TIME | seconds must sum to 85-105% of the talk; shorten notes or give the slide more time |
| AUDIENCE_BALANCE / UNEXPLAINED_ACRONYM | move time between background and results for this audience; add `gloss:` for novices |
| STRENGTH_OVERSTATED / STRENGTH_MISSING | lower the label, cite stronger evidence, or hedge the wording |
| CONCLUSION_ABOVE_EVIDENCE / CONCLUSION_ABOVE_CAP | make the conclusion no stronger than the weakest result (or the brief's cap) |
| QA_COVERAGE / CONCERN_UNANSWERED / QA_* | add questions for the missing category or concern; anchor answers; fix `jump:` |
| SELECTION_UNACCOUNTED / FIGURES_UNACCOUNTED | use it, or list it in `=== omit` with a reason |
| ARC_ORDER / NARRATIVE_MIRRORS_PAPER | open with the problem, end with the conclusion; if you follow the paper's order deliberately, say why in `narrative:` |

## Template, outputs, statuses
Built inside the template's layouts (titles and bullets in placeholders, theme fonts/colours/footers inherited; text measured, size steps down to 60% at most; figures cropped from the PDF; small tables native; Source line + notes on every slide; backups last). `/app/output`:
`presentation.pptx` (editable), `presentation.pdf`, `preview/slide-NN.png`, **`brief.md`, `time_plan.md|json`, `qa_bank.md|json`, `selection_log.md`**, `plan.json`, `slide_evidence_map.json|md` (read back from the PPTX, with seconds and strength),
`change_log.md`, `result.json` (all `output_contract` fields + `case_id`; extra records listed in `_meta.records`). `status`: `success` only if every check passed and a real render exists; `partial` (reasons in `exceptions`);
`failed` (no deck); `cannot_determine` (no readable paper). Never report success you did not verify.

## Exceptions to report, never hide
no template (plain master) - missing layout - figure not extractable - table too large (excerpt/reference) - equations only as images - scanned PDF (OCR) - encrypted PDF - font substitution - no renderer - python-pptx missing - `!derived` values - slide count differs from the workorder - talk longer or shorter than the clock - claims whose strength you could not support. All land in `result.json` -> `exceptions`.

## Dependencies
Python 3.9+, `python-pptx` (`probe` tries `pip install` once), `pymupdf`, `Pillow`, LibreOffice `soffice` (`PSLIDE_SOFFICE=/path|none`), optional OCR (`rapidocr_onnxruntime` / `tesseract`). `pslide.py probe` reports what exists. Env: `PSLIDE_INPUT`, `PSLIDE_WORK`, `PSLIDE_OUT`, `PSLIDE_NO_PIP`.

## Example and honesty notes
`examples/` has a fictional paper generator, the brief + slides + question bank written for it, and the real outputs of that run (examples, not organiser cases, not scores). `README.md` lists what was tested and what was not.
