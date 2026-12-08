# result.json

Written by `finalize` (and by every `make`), always, even when the run fails. Fields come from the runtime `output_contract` in `/input/case.json`
(list of names, or an object with `fields`/`required`/`properties`); without one the seven fields below are written. `case_id` is always present.

| field | content |
|-|-|
| `case_id` | from case.json |
| `status` | `success` / `partial` / `failed` / `cannot_determine` (see SKILL.md) |
| `editable_source` | path, format, sha256, slide count, template, path of plan.json |
| `export_artifact` | pdf path, preview png dir, pages, renderer version, fonts requested / rendered, `rendered` flag |
| `content_map` | per slide: role, title, evidence `anchor (p.N)`, figure/table, source line; full map in `slide_evidence_map.json` / `.md` |
| `compliance_checks` | list of `{check, status: pass \| fail \| unverified \| substituted, detail}` |
| `exceptions` | everything that is not clean: remaining plan errors/warnings, render issues, fallbacks, template notes, auto-drafted slides, `!derived` values, input notes, parser warnings |
| other contract names | mapped by meaning (exceptions / evidence / render / checks / editable...); otherwise `null` and listed in `_meta.unfilled_fields` |
| `_meta` | tool name, source pdf + sha256, change-log path, evidence-map path, unfilled fields, time |

The evidence map matches the saved PPTX titles, bullets, media and complete speaker notes to the plan. Finalization checks the PPTX and PDF fingerprints before advertising the PDF and PNGs. Run `render` and `finalize` again after editing a saved deck. Typed contracts may name PPTX, PDF and evidence-map path strings or an array of PNG paths. An unfilled required field keeps the result at `partial`.


## Extra records (this Skill)
Written next to `result.json`, paths in `_meta.records`: `brief.md` (goal, audience, concerns, storyline), `time_plan.md|json` (per-slide estimates and cumulative main-talk times after reserving Q&A), `qa_bank.md|json` (anchored answers, numbered destinations and whether each destination cites any evidence supporting the answer),
`selection_log.md` (every section / figure / table: used on slides N, omitted with a reason, or NOT ACCOUNTED), `plan.json`, `slide_evidence_map.json|md` (with seconds and strength per slide), `change_log.md`.
Extra compliance checks: `brief_complete_goal_audience_time`, `time_budget_fits_the_talk`, `evidence_strength_not_overstated`, `question_bank_anchored`, `omit_log_valid`.
