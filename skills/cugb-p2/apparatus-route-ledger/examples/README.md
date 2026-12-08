# Examples (fictional - not organiser cases, no scores)

* `input/` - an invented source (`source.txt` / CSV tables), `case.json`, `figure-workorder.json`, `task.md` written by the skill author.
* `spec.txt` - the blocks submitted with `figctl.py spec`.
* `bad-spec.txt` - blocks with an invented element: refused, left out of the figure, status `partial`.
* `expected.json` - what `scripts/selftest.py` expects.
* `output/` - `result.example.json`, `figure.example.svg.txt` (an SVG, renamed .txt because the platform pre-check accepts text types only), `source_map.example.md`, `edit_record.example.md` from the run in `run_transcript.md`.

Run it yourself: `python3 scripts/selftest.py`, or copy `input/` to a folder and use `FIGCTL_INPUT=<that folder> python3 scripts/figctl.py prepare`.
