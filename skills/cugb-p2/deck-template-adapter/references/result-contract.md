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

The evidence map is **read back from the delivered .pptx** (titles, bullets, source line, pictures, notes) and joined to the plan's anchors, so it describes the file, not the intention.


## Edit mode (this Skill)
Same fields, filled from the delivered deck: `editable_source` (path, sha256, slides, mode `edit`, starting deck, versions, plan, `master_layouts_kept`), `export_artifact` (pdf, preview dir, **before dir**, renderer, fonts),
`content_map` (per slide: id, status unchanged / edited / new, title, sources cited by the edits; `source_preservation` counts), `compliance_checks` (list in `references/edit-ops.md`), `exceptions`.
Records next to it (paths in `_meta.records`): `change_log.md`, `version_history.json`, `diff.md`, `slide_evidence_map.json|md`, `time_plan.md|json`, `plan.json`.
