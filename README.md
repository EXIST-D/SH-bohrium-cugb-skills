# talk-organizer-ledger

A Skill that organises a research paper into a **talk for a stated goal, audience and clock** and delivers it as an **editable deck inside the given PowerPoint template** with a page-level evidence map, speaker notes, a real rendered preview and an honest `result.json`.
It adds to the paper-to-slides evidence ledger the part that makes a talk a talk: a **brief** (goal, success test, audience, expertise, concerns, minutes), a **time budget** per slide, an **evidence-strength label** per claim, a **question bank** with anchored answers and backup slides,
and a **selection record** of what was left out and why. The model chooses; scripts check. No model calls, no network, no prepared answers. `SKILL.md` is the step-by-step use; this file explains method, limits and self-checks.

## Changes in 1.1

Each generate-mode `ingest` saves the current plan, rebuilds the deck and refreshes the deliverables. Use `ingest --no-make` to defer a render. Once your slides cover the core roles or meet the requested count, leftover automatic slides are removed. Figure-panel references such as Figure 2c resolve to the parent figure when available. After export, inspect the render checks and any font-fit repairs recorded in `result.json`.

## Why it exists
Typical failures are not "no slides": the abstract and Results pasted page by page, a page count unrelated to the speaking time, figures that do not match the claim, notes that repeat the slide, conclusions stronger than the data, and no preparation for the first hard question.
Each is made visible here: goal and audience are explicit, the seconds must add up, strength is capped by what the cited text supports, every answer in the question bank is anchored to the paper and to a slide, and the omit log shows the cut.

## Install / dependencies
Python 3.9+, `python-pptx`, `pymupdf`, `Pillow`, LibreOffice (`soffice`) for the real render; optional OCR (`rapidocr_onnxruntime` / `tesseract`). `python3 scripts/pslide.py probe` reports what exists (it tries `pip install python-pptx` once; `PSLIDE_NO_PIP=1` forbids).
Tested with python-pptx 1.0.2, pymupdf 2.1, Pillow 13, LibreOffice 26.8.3. Pure scripts, no build step.

## Use
```bash
python3 scripts/pslide.py prepare       # parse, evidence, template, auto-draft deck + result.json saved immediately
python3 scripts/pslide.py read --sec sec:3 ; cues ; outline
python3 scripts/pslide.py ingest --drop-auto < talk.txt     # brief, story, slides, qa, omit (references/plan-format.md)
python3 scripts/pslide.py make          # build + render + finalize
```
Inputs (runtime layout): `/input/case.json` (`output_contract`), `/input/artifacts/slide-workorder.json`, the paper PDF, `target-template.pptx|potx`. Outputs in `/app/output`: `presentation.pptx|pdf`, `preview/slide-NN.png`,
`brief.md`, `time_plan.md|json`, `qa_bank.md|json`, `selection_log.md`, `plan.json`, `slide_evidence_map.json|md`, `change_log.md`, `result.json`.

## How it works
| stage | module | what it does |
|-|-|-|
| read | `parse_pdf.py`, `evid.py` | PDF -> evidence units `E012.3`, sections with roles, figures/tables keyed by caption number (`Fig. 3`, `Table II`, `图2`, `表1`), continuation paragraphs re-joined, strongest sentences ranked |
| plan | `plan.py` | block parser; per-slide checks (anchors, verbatim quotes, numbers + units in the cited text, figure kind, notes not a copy, density) |
| talk | `talk.py` | brief, time budget (notes speakable in the seconds), audience balance and acronym glosses, strength ceilings and conclusion rule, question-bank coverage and anchoring, omit log, arc and narrative checks; writes the talk records |
| template, build, render | `template.py`, `build.py`, `render.py` | slides inside the template's layouts, text measured, figures cropped from the PDF, native small tables, Source line, notes with time / strength / plain-word glosses / backup question; real soffice render read back (overflow, blank glyphs, pictures, fonts) |
| finish | `finalize.py` | evidence map read back from the .pptx, records, `result.json` from the runtime contract, status `success` only if every check passed |

## What was tested (developer machine; the evaluation machine may differ)
* a 10-page open-access (CC BY) physics-style paper: full talk with brief, 9 slides + 1 backup, 6 questions, 12-item omit log, 12 min / 9 main slides at 700 s: `status success`;
* the fictional English example (8 slides, template with Georgia / Songti SC theme fonts): `status success`;
* a fictional Chinese paper with Chinese brief, notes and questions: `status success` (this run found and fixed a number-extraction bug with digits glued to Chinese characters);
* rule tests with deliberately wrong plans: strength `strong` on hedged evidence (ERROR), 970 s planned for a 720 s talk (ERROR), a conclusion stronger than its results (ERROR), notes that repeat the slide (ERROR), a question with a number not in its evidence and a jump to a missing slide (ERROR);
* failure paths of the shared pipeline (no PDF, corrupt / encrypted / scanned PDF, no template, no renderer, python-pptx missing, wrong slide count) behave as in `references/failure-modes.md`.

Self-made comparison on the physics-style paper (naive baseline = first paragraph of each section pasted into the template's content placeholder; **not a benchmark, not an organiser result**; the authored talk was written by the developer with the tools, so it shows what the pipeline guarantees, not what a model will write):
| | naive baseline | this Skill (authored talk) |
|-|-|-|
| slides with overflow (real render) | 1 of 6 | 0 of 10 |
| slides with speaker notes | 0 | 10 of 10 |
| slides with a source line | 0 | 9 of 10 (title slide has none) |
| main slides with a time budget (sum vs talk) | 0 | 9 of 9 (700 s of 720 s) |
| result / conclusion slides with a strength label | 0 | 4 of 4 |
| prepared questions with anchored answers and a slide to jump to | 0 | 6 |
| omitted figures/tables/sections with a recorded reason | 0 | 12 |

## Limits
* The checks prove traceability, arithmetic of time, and consistency of claims with evidence; they do not prove the goal is the right one or that the chosen findings are the ones that matter.
* Strength ceilings are heuristics (hedge words, presence of data of this paper, derived values): a hedged sentence can still carry a strong claim, a plain sentence can be weak science. Read the cited sentence.
* Audience balance uses background share of time and acronyms as proxies for expertise fit; jargon that is not an acronym is not detected.
* The auto-draft is extractive and flagged; it keeps `status partial`.
* Wide or very long tables are excerpted or referenced; equations and images-only figures are cropped or cited, never transcribed.
* Renderer is LibreOffice; PowerPoint may lay text out slightly differently. Not tested: PDFs over 60 pages, right-to-left scripts, real organiser cases.

## Self-check before trusting a run
`result.json` status and every exception line; `time_plan.md` (ratio, background share); `selection_log.md` (no "NOT ACCOUNTED" you care about); `qa_bank.md` (each answer's evidence); open two `preview/slide-NN.png`; `python3 scripts/pslide.py check` returns no errors.

## Maintenance
Thresholds in `plan.py` (`DEFAULT_LIMITS`) and `talk.py` (strength ceilings, speaking rates `WPM_EN`, `CPM_ZH`, audience ranges); every code in `references/checks.md`. MIT licence (`LICENSE.txt`).
