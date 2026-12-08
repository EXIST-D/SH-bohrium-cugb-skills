#!/usr/bin/env python3
"""pslide - paper -> editable academic slides, with a page-level evidence ledger. One entry point for the whole workflow.

  probe      what this machine can do (python-pptx, pymupdf, soffice, fonts) -> work/env.json
  prepare    find inputs, parse the PDF, build the evidence layer, read the template, save an honest AUTO-DRAFT deck + result.json
  outline    the paper's skeleton, figures/tables (with kind hints), constraints, high-signal sentences
  read       read evidence:  --sec sec:3 | --ids E010-E020 | --page 5 | --fig fig:3 | --tab tab:2
  cues       strongest result / limitation / contribution sentences
  ingest     submit meta / story / slide blocks on stdin (verified the moment they arrive)
  check      re-verify the whole plan
  build      plan -> presentation.pptx inside the template
  render     soffice -> PDF + PNG previews + render checks
  make       build + render + finalize (run it after every batch of changes)
  finalize   result.json, slide_evidence_map.*, change_log.md
  status     time used, slides, open problems
EDIT MODE (a starting deck is given): inspect | edit (ops on stdin) | diff | rollback --to vNNN | versions | mode edit|generate ; `make` then delivers the edited deck
Default dirs: --input /input  --work /app/work/pslide  --out /app/output  (or PSLIDE_INPUT / PSLIDE_WORK / PSLIDE_OUT).
Nothing here calls a model or the network.
"""
from __future__ import annotations

import argparse
import datetime
import glob
import json
import os
import re
import shutil
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import evid  # noqa: E402
import nlib  # noqa: E402
import plan as planlib  # noqa: E402
import deck  # noqa: E402

BUDGET_S = 900


def now():
    return datetime.datetime.utcnow().strftime("%Y-%m-%dT%H:%M:%SZ")


def P(*a):
    print(*a, flush=True)


def jload(p, d=None):
    return evid.jload(p, d)


def jsave(p, o):
    evid.jsave(p, o)


# ------------------------------------------------------------------------------------------------ dirs / state
def dirs(a):
    w = getattr(a, "work", None) or os.environ.get("PSLIDE_WORK") or "/app/work/pslide"
    saved = jload(os.path.join(w, "dirs.json"), {}) or {}
    inp = getattr(a, "input", None) or os.environ.get("PSLIDE_INPUT") or saved.get("input") or "/input"
    out = getattr(a, "out", None) or os.environ.get("PSLIDE_OUT") or saved.get("out") or "/app/output"
    os.makedirs(w, exist_ok=True)
    jsave(os.path.join(w, "dirs.json"), {"input": inp, "out": out, "work": w})
    return inp, w, out


def load_state(w):
    s = jload(os.path.join(w, "state.json"), None)
    if not s:
        s = {"t0": time.time(), "history": []}
        jsave(os.path.join(w, "state.json"), s)
    s["elapsed_s"] = int(time.time() - s["t0"])
    return s


def log(w, what):
    s = load_state(w)
    s["history"].append({"t": now(), "what": what})
    jsave(os.path.join(w, "state.json"), s)


def elapsed_note(w):
    e = load_state(w)["elapsed_s"]
    flag = "" if e < 600 else ("  !! %ds left: run `make` now and stop editing" % max(BUDGET_S - e, 0) if e < BUDGET_S else "  !! over the 900 s budget")
    return "[elapsed %ds of %d%s]" % (e, BUDGET_S, flag)


# ------------------------------------------------------------------------------------------------ probe
CJK_FONT_HINTS = ["Noto Sans CJK", "Noto Serif CJK", "Source Han", "WenQuanYi", "SimSun", "SimHei", "Microsoft YaHei", "PingFang", "Songti", "STHeiti", "Hiragino Sans GB", "Droid Sans Fallback", "AR PL", "Arial Unicode", "FZ", "Heiti"]


def cmd_probe(a):
    inp, w, out = dirs(a)
    env = {"python": sys.version.split()[0], "modules": {}, "binaries": {}, "cjk_fonts": [], "font_dirs": []}
    for m in ("pptx", "pymupdf", "fitz", "PIL", "lxml", "numpy", "pdfplumber", "pypdf", "rapidocr_onnxruntime"):
        try:
            mod = __import__(m)
            env["modules"][m] = getattr(mod, "__version__", "yes")
        except Exception:
            env["modules"][m] = None
    if env["modules"].get("pptx") is None and not os.environ.get("PSLIDE_NO_PIP"):
        try:
            r = subprocess.run([sys.executable, "-m", "pip", "install", "--quiet", "--disable-pip-version-check", "python-pptx"], capture_output=True, text=True, timeout=75)
            env["pip_install_pptx"] = "ok" if r.returncode == 0 else "failed: " + (r.stderr or r.stdout)[-120:].strip()
        except Exception as e:  # noqa: BLE001
            env["pip_install_pptx"] = "failed: %s" % str(e)[:80]
        try:
            import importlib
            importlib.invalidate_caches()
            mod = __import__("pptx")
            env["modules"]["pptx"] = getattr(mod, "__version__", "yes")
        except Exception:
            pass
    sys.path.insert(0, HERE)
    import render
    so = render.find_soffice()
    env["binaries"]["soffice"] = so
    for b in ("pdftoppm", "pdftotext", "pdffonts", "tesseract", "fc-list"):
        env["binaries"][b] = shutil.which(b)
    if so:
        try:
            env["soffice_version"] = subprocess.run([so, "--version"], capture_output=True, text=True, timeout=40).stdout.strip()[:70]
        except Exception:
            env["soffice_version"] = "?"
    found = set()
    if env["binaries"]["fc-list"]:
        try:
            r = subprocess.run(["fc-list", ":lang=zh", "family"], capture_output=True, text=True, timeout=20)
            for ln in r.stdout.splitlines():
                fam = ln.split(",")[0].strip()
                if fam:
                    found.add(fam)
        except Exception:
            pass
    dirs_ = ["/usr/share/fonts", "/usr/local/share/fonts", os.path.expanduser("~/.fonts"), os.path.expanduser("~/.local/share/fonts"), "/Library/Fonts", "/System/Library/Fonts", "/System/Library/Fonts/Supplemental", "C:/Windows/Fonts"]
    env["font_dirs"] = [d for d in dirs_ if os.path.isdir(d)]
    for d in env["font_dirs"]:
        for root, _, files in os.walk(d):
            for f in files:
                for h in CJK_FONT_HINTS:
                    if h.replace(" ", "").lower() in f.replace(" ", "").replace("-", "").lower():
                        found.add(os.path.splitext(f)[0])
            if len(found) > 40:
                break
    env["cjk_fonts"] = sorted(found)[:12]
    env["can"] = {"build_pptx": bool(env["modules"].get("pptx")), "read_pdf": bool(env["modules"].get("pymupdf") or env["modules"].get("fitz")), "render_preview": bool(so and (env["modules"].get("pymupdf") or env["modules"].get("fitz"))),
                  "crop_figures": bool(env["modules"].get("pymupdf") or env["modules"].get("fitz")), "ocr": bool(env["modules"].get("rapidocr_onnxruntime") or env["binaries"]["tesseract"])}
    jsave(os.path.join(w, "env.json"), env)
    P("probe: python %s | pptx=%s pymupdf=%s PIL=%s | soffice=%s | CJK fonts: %s" % (env["python"], env["modules"]["pptx"], env["modules"]["pymupdf"] or env["modules"]["fitz"], env["modules"]["PIL"], "yes" if so else "NO", ", ".join(env["cjk_fonts"][:4]) or "none found"))
    P("can: " + ", ".join("%s=%s" % kv for kv in env["can"].items()))
    if not env["can"]["build_pptx"]:
        P("  !! python-pptx missing: try `pip install python-pptx`; without it the deck cannot be built (result will say status=failed)")
    if not env["can"]["render_preview"]:
        P("  !! no renderer: the deck is built but NOT previewed; result says so (status=partial)")
    return env


# ------------------------------------------------------------------------------------------------ inputs
def walk_json(o, path=()):
    if isinstance(o, dict):
        for k, v in o.items():
            yield from walk_json(v, path + (str(k),))
    elif isinstance(o, list):
        for i, v in enumerate(o):
            yield from walk_json(v, path + (str(i),))
    else:
        yield path, o


def extract_constraints(case, workorder, taskmd):
    c = {"sources": {}, "notes": []}
    leafs = []
    for src, obj in (("workorder", workorder), ("case", case)):
        if obj is not None:
            leafs += [(src, p, v) for p, v in walk_json(obj)]

    def setc(key, val, src):
        if key not in c:
            c[key] = val
            c["sources"][key] = src
    for src, p, v in leafs:
        last = p[-1].lower() if p else ""
        if isinstance(v, bool):
            continue
        if re.search(r"(slide|page).*(count|total|num|limit|max|exact|target|budget)|(total|num|max|exact|target|n_).*(slide|page)", last):
            count = int(v.strip()) if isinstance(v, str) and re.fullmatch(r"[0-9]{1,2}", v.strip()) else v
            if isinstance(count, (int, float)) and 1 <= count <= 80 and count == int(count):
                setc("total_slides", int(count), "%s:%s" % (src, ".".join(p)))
        if isinstance(v, (int, float)) and 1 <= v <= 240 and re.search(r"minute|duration|time_?limit|talk_?time|min$", last):
            setc("duration_min", v, "%s:%s" % (src, ".".join(p)))
        if isinstance(v, str) and v.strip():
            if re.search(r"audience", last):
                setc("audience", v.strip(), "%s:%s" % (src, ".".join(p)))
            elif re.search(r"^lang|language", last):
                setc("language", v.strip().lower(), "%s:%s" % (src, ".".join(p)))
            elif re.search(r"(^|_)mode$|task_?type|operation", last):
                setc("mode", v.strip(), "%s:%s" % (src, ".".join(p)))
            elif re.search(r"footer", last):
                setc("footer", v.strip(), "%s:%s" % (src, ".".join(p)))
            elif re.search(r"template", last) and re.search(r"\.(pptx|potx)$", v, re.I):
                setc("template_ref", v.strip(), "%s:%s" % (src, ".".join(p)))
        if isinstance(v, (int, float)) and re.search(r"max.*bullet|bullets?.*(max|limit)", last):
            setc("max_bullets", int(v), "%s:%s" % (src, ".".join(p)))
    text = taskmd or ""
    if "total_slides" not in c:
        count = r"(?<![\d.+\-−])([0-9]{1,2})\s*(?:slides?\b|pages?\b|[页頁张張])"
        qualifier = r"(?:\b(?:exactly|total of|no more than|at most)\b|不超过|共|恰好|总计)"
        for pattern in (qualifier + r"\s*" + count, count):
            match = next((m for m in re.finditer(pattern, text, re.I) if 1 <= int(m.group(1)) <= 80), None)
            if match:
                setc("total_slides", int(match.group(1)), "task.md text")
                break
    m = re.search(r"(\d{1,3})\s*(?:min(?:ute)?s?|分钟)", text, re.I)
    if m and "duration_min" not in c:
        setc("duration_min", int(m.group(1)), "task.md text")
    if "language" not in c:
        if re.search(r"中文|汉语|Chinese|zh\b", text):
            setc("language", "zh", "task.md text")
    if "total_slides" not in c:
        c["notes"].append("no slide count found in case.json / workorder / task.md: the deck length is the author's choice (default 10) - check the task text yourself")
    return c


def page_scope(case, workorder):
    """Read structured source-page limits, preserving workorder precedence."""
    aliases = {"locked_pages": ("locked_pages", "locked_slides", "protected_pages", "protected_slides"),
               "editable_pages": ("editable_pages", "editable_slides"),
               "layout_revision_pages": ("layout_revision_pages",)}

    def collect(obj, path=()):
        if isinstance(obj, dict):
            for name, val in obj.items():
                yield path + (re.sub(r"(?<=[a-z])(?=[A-Z])", "_", name).lower(),), val
                yield from collect(val, path + (name,))
        elif isinstance(obj, list):
            for i, val in enumerate(obj):
                yield from collect(val, path + (str(i),))

    scope = {}
    for src, obj in (("workorder", workorder), ("case", case)):
        fields = sorted(collect(obj), key=lambda field: len(field[0]))
        for key, names in aliases.items():
            if key in scope:
                continue
            found = next(((path, val) for path, val in fields if path[-1] in names), None)
            if found is not None:
                path, val = found
                scope[key] = (val, "%s:%s" % (src, ".".join(path)))
    return scope


def discover(inp):
    res = {"input": inp, "files": [], "notes": []}
    if not os.path.isdir(inp):
        res["notes"].append("input dir %s does not exist" % inp)
        return res
    for root, _, files in os.walk(inp):
        for f in files:
            res["files"].append(os.path.relpath(os.path.join(root, f), inp))
            if len(res["files"]) > 600:
                break
    fl = res["files"]

    def first(pred):
        for f in fl:
            if pred(f):
                return os.path.join(inp, f)
        return None
    res["case_path"] = first(lambda f: os.path.basename(f) == "case.json")
    res["workorder_path"] = first(lambda f: re.search(r"workorder.*\.json$", os.path.basename(f), re.I) is not None)
    res["material_path"] = first(lambda f: os.path.basename(f) == "material.json")
    res["task_md"] = first(lambda f: os.path.basename(f).lower() in ("task.md", "task.txt", "instruction.md"))
    case = jload(res["case_path"]) if res["case_path"] else None
    wo = jload(res["workorder_path"]) if res["workorder_path"] else None
    mat = jload(res["material_path"]) if res["material_path"] else None
    refs = []
    for obj in (case, wo, mat):
        if obj is not None:
            refs += [str(v) for _, v in walk_json(obj) if isinstance(v, str) and re.search(r"\.(pdf|pptx|potx)$", v, re.I)]
    pdfs = [f for f in fl if f.lower().endswith(".pdf")]
    pick = None
    for r in refs:
        for f in pdfs:
            if os.path.basename(f) == os.path.basename(r):
                pick = f
    if not pick and pdfs:
        pick = sorted(pdfs, key=lambda f: (not re.search(r"paper|source|material|manuscript", f, re.I), -os.path.getsize(os.path.join(inp, f))))[0]
    res["pdf"] = os.path.join(inp, pick) if pick else None
    if len(pdfs) > 1:
        res["notes"].append("several PDFs in the input (%s): using %s - check this is the paper" % (", ".join(pdfs[:4]), pick))
    pp = [f for f in fl if re.search(r"\.(pptx|potx)$", f, re.I)]
    tmpl = None
    for r in refs:
        for f in pp:
            if os.path.basename(f) == os.path.basename(r) and "start" not in f.lower():
                tmpl = f
    if not tmpl:
        cand = [f for f in pp if re.search(r"template|target|master|theme", f, re.I) and "starting" not in f.lower()]
        tmpl = cand[0] if cand else next((f for f in pp if "start" not in f.lower()), None)
    res["template"] = os.path.join(inp, tmpl) if tmpl else None
    res["starting_deck"] = next((os.path.join(inp, f) for f in pp if "start" in f.lower()), None)
    taskmd = open(res["task_md"], encoding="utf-8", errors="replace").read() if res["task_md"] else ""
    res["constraints"] = extract_constraints(case, wo, taskmd)
    for key, (value, src) in page_scope(case, wo).items():
        res["constraints"][key] = value
        res["constraints"]["sources"][key] = src
    res["case"] = case
    res["workorder"] = wo
    res["taskmd_head"] = taskmd[:1500]
    return res


# ------------------------------------------------------------------------------------------------ prepare
def parse_pdf(pdf, w):
    outd = os.path.join(w, "parsed")
    cmd = [sys.executable, os.path.join(HERE, "parse_pdf.py"), pdf, "--out", outd, "--ocr", "auto", "--ocr-budget", "150"]
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=420)
    except subprocess.TimeoutExpired:
        return None, "PDF parsing timed out (420 s)"
    try:
        summ = json.loads(r.stdout.strip().splitlines()[-1])
    except Exception:
        return None, "PDF parser gave no result: %s" % ((r.stdout + r.stderr)[-300:])
    if summ.get("status") == "failed":
        return None, "PDF parsing failed: %s" % json.dumps(summ, ensure_ascii=False)[:300]
    return jload(os.path.join(outd, "parsed.json")), None


def load_all(w):
    ev = jload(os.path.join(w, "evidence.json"))
    if not ev:
        raise SystemExit("no evidence yet: run `pslide.py prepare` first")
    return ev, evid.Index(ev)


def plan_path(w):
    return os.path.join(w, "plan.json")


def load_plan(w):
    return jload(plan_path(w), {"meta": {}, "slides": [], "story": {}}) or {"meta": {}, "slides": [], "story": {}}


def save_plan(w, pl):
    jsave(plan_path(w), pl)


def all_issues(pl, ix, constraints):
    lim = planlib.limits_from(constraints)
    out = []
    for s in pl["slides"]:
        out += planlib.verify_slide(s, ix, lim)
    out += planlib.check_plan(pl, ix, constraints, lim)
    return out


# ------------------------------------------------------------------------------------------------ EDIT MODE
GEN_WORDS = re.compile(r"\b(generate|create|from scratch|new deck|build a deck|paper to (?:slides|ppt))\b|从零|新建|生成", re.I)


def decide_mode(cons, d):
    """a starting deck means edit/adapt unless the task says to generate a new deck; no starting deck means generate"""
    if not d.get("starting_deck"):
        return "edit" if str(cons.get("mode", "")).lower() in ("edit", "adapt", "revise") and d.get("template") and not d.get("pdf") else "generate"
    text = " ".join([str(cons.get("mode", "")), d.get("taskmd_head") or ""])[:900]
    return "generate" if GEN_WORDS.search(text) and d.get("pdf") and not re.search(r"\b(edit|revise|modify|adapt|update|compress|translate|rewrite)\b", text, re.I) else "edit"


def edit_dir(w):
    p = os.path.join(w, "edit")
    os.makedirs(os.path.join(p, "versions"), exist_ok=True)
    return p


def get_mode(w):
    return (jload(os.path.join(w, "mode.json"), {}) or {}).get("mode", "generate")


def edit_init(w, deck_path):
    ed = edit_dir(w)
    shutil.copy(deck_path, os.path.join(ed, "versions", "v000.pptx"))
    shutil.copy(deck_path, os.path.join(ed, "current.pptx"))
    snap = deck.inspect(deck_path)
    jsave(os.path.join(w, "start_snapshot.json"), snap)
    ids = [s["id"] for s in snap["slides"]]
    jsave(os.path.join(ed, "ids.json"), ids)
    jsave(os.path.join(ed, "versions", "v000.json"), {"name": "v000", "ops": [], "ids": ids, "touched": {}, "deleted": [], "time": now(), "note": "starting deck"})
    return snap


def edit_state(w):
    ed = edit_dir(w)
    ids = jload(os.path.join(ed, "ids.json"), [])
    vs = []
    for f in sorted(glob.glob(os.path.join(ed, "versions", "v[0-9][0-9][0-9].json"))):
        vs.append(jload(f))
    for f in sorted(glob.glob(os.path.join(ed, "versions", "attempt-*.json"))):
        vs.append(jload(f))
    real = [v for v in vs if "ids" in v]
    last = real[-1] if real else {"touched": {}, "deleted": []}
    touched = {k: (set(v) if v != "ALL" else {None}) for k, v in last.get("touched", {}).items()}
    for k, v in list(touched.items()):
        touched[k] = {None if x == "__slide__" else x for x in v}
    return os.path.join(ed, "current.pptx"), ids, touched, set(last.get("deleted", [])), vs


def _ser_touched(touched):
    return {k: sorted((("__slide__" if x is None else x) for x in v), key=str) for k, v in touched.items()}


def starting_snapshot(w):
    path = os.path.join(w, "start_snapshot.json")
    start = jload(path)
    if not start or start.get("fingerprint_version") != 2:
        start = deck.inspect(os.path.join(edit_dir(w), "versions", "v000.pptx"))
        jsave(path, start)
    return start


def edit_scope(inp, w, start):
    constraints = jload(os.path.join(w, "constraints.json"), {}) or {}
    # Inspect can initialize editing without prepare. Read the workorder in that
    # case as well as in work directories created before page-scope validation.
    inputs = jload(os.path.join(w, "inputs.json")) or discover(inp)
    case = jload(inputs["case_path"]) if inputs.get("case_path") else None
    workorder = jload(inputs["workorder_path"]) if inputs.get("workorder_path") else None
    for key, (value, _) in page_scope(case, workorder).items():
        constraints.setdefault(key, value)
    return deck.PageScope(constraints, start)


def render_before(w, out):
    import render
    vdir = os.path.join(w, "edit", "before")
    os.makedirs(vdir, exist_ok=True)
    src = os.path.join(w, "edit", "versions", "v000.pptx")
    mu = render._mu()
    if mu is None:
        return None, None
    pdf = os.path.join(vdir, "v000.pdf")
    stamp_path = os.path.join(vdir, "renderer.json")
    renderer = render.find_soffice()
    if not renderer:
        return None, None
    stamp = {"exe": renderer, "modified": os.path.getmtime(renderer)}
    if not (os.path.isfile(pdf) and os.path.getmtime(pdf) >= os.path.getmtime(src) and jload(stamp_path) == stamp):
        r = render.export_pdf(src, vdir)
        if not r["ok"]:
            return None, None
        jsave(stamp_path, stamp)
    pv = os.path.join(out, "before")
    os.makedirs(pv, exist_ok=True)
    try:
        with mu.open(pdf) as doc:
            for i, pg in enumerate(doc):
                preview = os.path.join(pv, "slide-%02d.png" % (i + 1))
                if not os.path.isfile(preview) or os.path.getmtime(preview) < os.path.getmtime(pdf):
                    pg.get_pixmap(dpi=50, alpha=False).save(preview)
    except (OSError, RuntimeError, ValueError):
        if os.path.isfile(pdf):
            os.remove(pdf)
        return None, None
    return pv, pdf


def parse_edit_block(b):
    f = {}
    for k, v in b["fields"]:
        f[k] = (f[k] + " " + v) if k in ("text", "notes") and k in f else v
    bullets, anchors = [], []
    for raw in b["bullets"]:
        t, an = planlib.split_anchors(raw)
        bullets.append(t.strip(" ;"))
        anchors += an
    anchors += planlib.ANCH_TOKEN.findall(f.get("source", ""))
    anchors = list(dict.fromkeys(anchors))
    op = {"id": b["id"], "op": (f.get("op") or "").strip().lower(), "slide": (f.get("slide") or "").strip(), "shape": f.get("shape", "").strip(), "text": f.get("text", "").replace("\\n", "\n"), "title": f.get("title", ""),
          "bullets": bullets, "notes": f.get("notes", ""), "reason": f.get("reason", ""), "anchors": anchors, "terms": [x.strip() for x in re.split(r"[;,，；]", f.get("terms", "")) if x.strip()], "drop": f.get("drop", ""),
          "to": f.get("to", ""), "after": f.get("after", ""), "at": f.get("at", ""), "layout": f.get("layout", ""), "figure": (f.get("figure") or "").split(" ")[0].lstrip("@"), "table": (f.get("table") or "").split(" ")[0].lstrip("@"),
          "file": f.get("file", ""), "alt": f.get("alt", "")}
    if op["op"] == "place_shape":
        op["box"] = f.get("box", "")
    if op["op"] == "restore_layout":
        op["shapes"] = f.get("shapes", "")
    if op["op"] == "revise_phrase":
        op.update(match=f.get("match"), replacement=op["text"] if "text" in f else None,
                  cell=f.get("cell"), paragraph=f.get("paragraph"))
    if op["op"] == "replace_chart_data":
        op.update(category=f.get("category", ""), series=f.get("series", ""), expect=f.get("expect", ""))
        if "text_updates" in f:
            op["chart_text"] = f["text_updates"]
    if op["op"] == "replace_panel_bundle" or (
            op["op"] in ("replace_picture", "swap_picture") and any(k in f for k in ("box_pt", "pdf_page", "inside"))):
        op["panel"] = {key: f.get(key, "") for key in ("box_pt", "pdf_page", "inside", "quote", "expect")}
    if op["op"] == "replace_panel_bundle":
        op["bundle"] = {key: f[key] for key in ("caption_shape", "caption_match", "caption_text", "caption_paragraph",
                        "notes_match", "notes_text", "notes_paragraph", "keep_notes_reason",
                        "citation", "requirement_pointer") if key in f}
    return op


def resolve_pointer(document, pointer):
    """Resolve a JSON Pointer against the actual case or workorder."""
    if not pointer.startswith("/") or re.search(r"~(?![01])", pointer):
        raise ValueError("requirement_pointer must address a field or array item using JSON Pointer")
    for part in pointer[1:].split("/"):
        key = part.replace("~1", "/").replace("~0", "~")
        if isinstance(document, list) and re.fullmatch(r"0|[1-9][0-9]*", key) and int(key) < len(document):
            document = document[int(key)]
        elif isinstance(document, dict) and key in document:
            document = document[key]
        else:
            raise ValueError("requirement_pointer does not exist in the selected input")
    return document


def apply_panel_bundle(ed, op, inp, w, ix, pdf):
    data = op["bundle"]
    pointer = data.get("requirement_pointer")
    inputs = jload(os.path.join(w, "inputs.json"), {}) or discover(inp)
    field = "workorder_path"
    if pointer is not None and pointer.startswith("case:"):
        field, pointer = "case_path", pointer[5:]
    requirement = None
    if pointer is not None:
        path = inputs.get(field)
        if not path:
            raise ValueError("no requested workorder or case was discovered for requirement_pointer")
        requirement = {"file": os.path.relpath(path, inp), "pointer": pointer, "value": resolve_pointer(jload(path), pointer)}
    if op["bullets"] or not data.get("caption_match") or not data.get("caption_text"):
        raise ValueError("supply the old and new caption phrases in the panel operation")
    citation = nlib.norm(data.get("citation", ""))
    numbered_reference = re.search(r"\d|(?:Fig(?:ure)?\.?\s+)[A-Z]$|图\s*[甲乙丙丁一二三四五六七八九十]+$", citation)
    literal_reference = r"(?<![A-Za-z0-9_])" + re.escape(citation) + r"(?![A-Za-z0-9_]|\.\d)"
    if not numbered_reference or not all(re.search(literal_reference, nlib.norm(t))
                                        for t in (data["caption_text"], op["panel"]["quote"])):
        raise ValueError("citation must match the complete figure reference in the source quote and new caption")
    change_notes = "notes_match" in data or "notes_text" in data
    if change_notes:
        if not data.get("notes_match") or not data.get("notes_text") or data.get("keep_notes_reason"):
            raise ValueError("supply both old and new notes phrases, or give a reason to retain the notes")
    elif not data.get("keep_notes_reason") or "notes_paragraph" in data:
        raise ValueError("record an explicit keep_notes_reason when the existing notes are retained")
    if any(not ix.resolve(a) for a in op["anchors"]):
        raise ValueError("the operation contains an unknown source anchor")

    source_op = dict(op, op="replace_picture")
    picture = apply_edit_op(ed, source_op, inp, w, ix, pdf)[0]
    picture["op"] = "replace_panel_bundle"
    text_op = dict(op, _verified_text=picture["panel_source"]["quote"])
    cap = ed.revise_phrase(op["slide"], dict(text_op, shape=data.get("caption_shape", ""),
                           paragraph=data.get("caption_paragraph"), match=data["caption_match"], replacement=data["caption_text"]))
    picture["issues"].extend(cap["issues"])
    slide = ed.slide(op["slide"])
    proof = {"citation": citation, "caption": {k: cap[k] for k in ("shape_id", "paragraph", "before", "after")},
             "caption_text": data["caption_text"], "requirement": requirement}
    if change_notes:
        notes = ed.revise_notes_phrase(op["slide"], dict(text_op, paragraph=data.get("notes_paragraph"),
                                      match=data["notes_match"], replacement=data["notes_text"]))
        picture["issues"].extend(notes["issues"])
        proof["notes_edit"] = {k: notes[k] for k in ("paragraph", "before", "after")}
        proof["notes_edit"]["text"] = data["notes_text"]
    else:
        proof["keep_notes_reason"] = data["keep_notes_reason"]
    proof["notes_after"] = (slide.notes_slide.notes_text_frame.text if
                            slide.has_notes_slide and slide.notes_slide.notes_text_frame is not None else "")
    picture["panel_bundle"] = proof
    return [picture]


def apply_edit_op(ed, op, inp, w, ix, pdf):
    kind = op["op"]
    sid = op["slide"]
    op = dict(op, _ix=ix)
    recs = []
    if kind in ("set_title", "title"):
        recs.append(ed.set_text(sid, "title", op["text"] or op["title"], op))
    elif kind == "place_shape":
        recs.append(ed.place_shape(sid, op))
    elif kind == "restore_layout":
        recs.extend(ed.restore_layout(sid, op))
    elif kind == "revise_phrase":
        recs.append(ed.revise_phrase(sid, op))
    elif kind in ("set_text", "rewrite", "compress", "expand", "translate", "audience", "replace_text"):
        if op["bullets"]:
            recs.append(ed.set_bullets(sid, op["shape"] or "body", op["bullets"], op))
        else:
            recs.append(ed.set_text(sid, op["shape"] or "body", op["text"], op))
    elif kind in ("set_bullets", "bullets"):
        recs.append(ed.set_bullets(sid, op["shape"] or "body", op["bullets"], op))
    elif kind == "rewrite_slide":
        sub = dict(op, terms=[])  # required terms are checked once on the whole rewritten slide, not on each piece
        if op["title"]:
            recs.append(ed.set_text(sid, "title", op["title"], dict(sub, op="set_title")))
        if op["bullets"]:
            recs.append(ed.set_bullets(sid, op["shape"] or "body", op["bullets"], sub))
        if op["notes"]:
            recs.append(ed.set_notes(sid, op["notes"], sub))
        whole = " ".join([op["title"], " ".join(op["bullets"]), op["notes"]]).lower()
        for term in op["terms"]:
            if term and term.lower() not in whole and recs:
                recs[-1]["issues"].append({"level": "error", "code": "TERM_MISSING", "msg": "required term '%s' is not in the rewritten slide (title, bullets, notes)" % term})
    elif kind == "set_notes":
        recs.append(ed.set_notes(sid, op["notes"] or op["text"], op))
    elif kind == "abandon":  # withdraw a refused edit on purpose: kept in the record, no longer counted as unresolved
        r = ed._rec("abandon", sid, shape="-", before="", after="", reason=op["reason"], anchors=[])
        if not op["reason"]:
            r["issues"].append({"level": "warn", "code": "NO_REASON", "msg": "say why the refused edit is withdrawn (reason:)"})
        recs.append(r)
    elif kind == "delete_slide":
        recs.append(ed.delete_slide(sid, op))
    elif kind == "move_slide":
        recs.append(ed.move_slide(sid, to=op["to"] or None, after=op["after"] or None, op=op))
    elif kind == "duplicate_slide":
        recs.append(ed.duplicate_slide(sid, op))
    elif kind == "insert_slide":
        recs.append(ed.insert_slide(op, ix=ix, pdf_path=pdf, crops_dir=os.path.join(w, "crops")))
    elif kind == "replace_panel_bundle":
        return apply_panel_bundle(ed, op, inp, w, ix, pdf)
    elif kind in ("replace_picture", "swap_picture"):
        path = op["file"]
        panel = op.get("panel")
        provenance = None
        if panel is not None:
            if path or op["figure"] or not re.fullmatch(r"#\d+", op["shape"]) or not op["alt"] or not op["reason"]:
                raise ValueError("an exact panel needs one picture shape ID, alt and reason, using only the PDF source")
            slide = ed.slide(sid)
            matches = [shape for shape in slide.shapes if str(shape.shape_id) == op["shape"][1:]]
            if len(matches) != 1:
                raise ValueError("picture ID must identify one top-level picture")
            shape = matches[0]
            if (not shape._element.xpath("./p:nvPicPr") or shape.rotation
                    or shape._element.xpath(".//a:blip[@r:link] | .//a:blip/a:extLst | .//a:xfrm[@flipH='1' or @flipV='1' or @flipH='true' or @flipV='true']")):
                raise ValueError("an exact panel needs an unrotated, unmirrored embedded picture shape")
            native = deck.NativeFingerprints({sl.part: sid for sl, sid in zip(ed.prs.slides, ed.ids)})
            shape_fp = native.element(shape._element, slide.part)
            if panel["expect"] != shape_fp:
                raise ValueError("picture fingerprint differs; inspect the current deck and refresh expect")
            import build
            path, provenance = build.checked_panel_crop(pdf, int(panel["pdf_page"]), json.loads(panel["box_pt"]),
                                                         json.loads(panel["inside"]), panel["quote"], os.path.join(w, "crops"))
        if path and not os.path.isabs(path):
            path = os.path.join(inp, path)
        if not path and op["figure"] and ix is not None and ix.figs.get(op["figure"]) and pdf:
            import build
            f = ix.figs[op["figure"]]
            bb = build.figure_region(ix.ev, f, pdf)
            c = build.crop_png(pdf, f["page"], bb, os.path.join(w, "crops", op["figure"].replace(":", "-") + ".png")) if bb else None
            path = c["png"] if c else None
        if not path or not os.path.exists(path):
            raise FileNotFoundError("replace_picture needs file: <path> or a figure: anchor that can be cropped (got %r)" % op["file"])
        rec = ed.replace_picture(sid, op["shape"] or "picture", path, op)
        if provenance:
            rec["panel_source"] = provenance
        recs.append(rec)
    elif kind == "replace_chart_data":
        path = op["file"]
        if not path.lower().endswith(".csv"):
            raise ValueError("replace_chart_data needs file: pointing to a source CSV")
        if not os.path.isabs(path):
            path = os.path.join(inp, path)
        recs.append(ed.replace_chart_data(sid, path, op))
    else:
        raise ValueError("unknown op '%s' (see references/edit-ops.md)" % kind)
    return recs


def verify_panel_bundle(ed, snapshot, record, w):
    """Render a prospective edit before publishing it to the edit history."""
    import tempfile
    import render

    with tempfile.TemporaryDirectory(dir=w, prefix="panel-review-") as tmp:
        before = os.path.join(tmp, "before.pptx")
        after = os.path.join(tmp, "after.pptx")
        with open(before, "wb") as stream:
            stream.write(snapshot[0])
        ed.save(after)
        old = deck.inspect(before, ed.ids)
        new = deck.inspect(after, ed.ids)
        sid = record["slide"]
        allowed = {record["shape_id"], record["panel_bundle"]["caption"]["shape_id"]}
        target = next(s for s in old["slides"] if s["id"] == sid)
        fields = {s["key"] for s in target["shapes"] if s["id"] in allowed}
        if record["panel_bundle"].get("notes_edit"):
            fields.add("notes")
        differences = deck.source_preservation(old, new, {sid: fields}, set())["violations"]
        if differences:
            raise ValueError("panel operation changes retained objects: " + "; ".join(differences[:3]))
        old_pdf = render.export_pdf(before, tmp)
        new_pdf = render.export_pdf(after, tmp)
        if not old_pdf["ok"] or not new_pdf["ok"]:
            raise ValueError("cannot verify the panel export: " + (old_pdf.get("error") or new_pdf["error"]))
        panels = render.check_replacement_pictures(after, new_pdf["pdf"], ed.ids, [{"ops": [record]}], strict=True)
        if len(panels) != 1 or panels[0]["status"] != "pass":
            raise ValueError("panel render did not pass: " + (panels[0]["detail"] if panels else "no verification record"))
        pairs = [(s["id"], s["n"], s["n"], False) for s in old["slides"] if s["id"] != sid]
        comp = render.compare_pages(old_pdf["pdf"], new_pdf["pdf"], pairs, len(ed.ids), len(ed.ids))
        if comp["error"] or any(row["status"] != "pass" for row in comp["pages"]):
            raise ValueError("panel edit changed a page outside the request: " + (
                comp["error"] or ", ".join(row["id"] for row in comp["pages"] if row["status"] != "pass")))


def cmd_inspect(a):
    inp, w, out = dirs(a)
    d = jload(os.path.join(w, "inputs.json"), {}) or {}
    src = getattr(a, "deck", None) or d.get("starting_deck")
    if not src or not os.path.exists(src):
        raise SystemExit("no starting deck found (looked for a .pptx with 'start' in its name); pass --deck PATH")
    if not os.path.exists(os.path.join(edit_dir(w), "current.pptx")) or getattr(a, "deck", None):
        snap = edit_init(w, src)
        jsave(os.path.join(w, "mode.json"), {"mode": "edit", "reason": "starting deck inspected"})
    else:
        snap = jload(os.path.join(w, "start_snapshot.json"))
    P("STARTING DECK %s: %d slides, %d master(s), layouts: %s" % (snap["file"], snap["n_slides"], snap["n_masters"], ", ".join(snap["layouts"][:12])))
    for ln in deck.outline_lines(snap):
        P(ln)
    P(elapsed_note(w))


def cmd_edit(a):
    inp, w, out = dirs(a)
    cur, ids, touched, deleted, vs = edit_state(w)
    if not os.path.exists(cur):
        raise SystemExit("no starting deck loaded: run `prepare` (or `inspect --deck PATH`) first")
    ev = jload(os.path.join(w, "evidence.json")) or {"units": [], "sections": [], "figures": [], "tables": [], "formulas": [], "cues": [], "pages": 0}
    ix = evid.Index(ev)
    pdf = (jload(os.path.join(w, "inputs.json"), {}) or {}).get("pdf")
    blocks = [b for b in planlib.parse_blocks(sys.stdin.read()) if b["kind"] == "edit"]
    if not blocks:
        P("no `=== edit` blocks found (see references/edit-ops.md)")
        return 2
    ed = deck.Editor(cur, ids)
    ed.touched = {k: set(v) for k, v in touched.items()}
    scope = edit_scope(inp, w, starting_snapshot(w))
    done, failed, rejected, nerr, nwarn = [], [], [], 0, 0
    for ordinal, b in enumerate(blocks):
        op = parse_edit_block(b)
        snap = ed.snapshot()
        try:
            issue = scope.rejection(op)
            if issue:
                recs = [{"op": op["op"], "slide": op["slide"], "issues": [issue]}]
            else:
                before_delete = (deck.inspect_prs(ed.prs, os.path.basename(cur), ed.ids)
                                 if op["op"] == "delete_slide" else None)
                recs = apply_edit_op(ed, op, inp, w, ix, pdf)
                if op["op"] == "replace_panel_bundle" and not any(i["level"] == "error" for i in recs[0]["issues"]):
                    verify_panel_bundle(ed, snap, recs[0], w)
                if op["op"] in {"delete_slide", "move_slide", "duplicate_slide", "insert_slide"}:
                    changed_slots = scope.shifted_locked_pages(ed.ids)
                    if changed_slots:
                        recs[0]["issues"].append({"level": "error", "code": "LOCKED_PAGE_POSITION",
                                                 "msg": "operation changes the original position of " + ", ".join(changed_slots)})
                    elif before_delete is not None:
                        current = deck.inspect_prs(ed.prs, os.path.basename(cur), ed.ids)
                        detached = deck.source_preservation(before_delete, current, {}, {op["slide"]})["violations"]
                        if detached:
                            recs[0]["issues"].append({"level": "error", "code": "SOURCE_DEPENDENCY",
                                                     "msg": "deletion also changes retained source content: " + " | ".join(detached[:3])})
        except Exception as e:  # noqa: BLE001
            target = re.fullmatch(r"#(\d+)", op["shape"])
            if op.get("panel") is not None and target and isinstance(e, (ValueError, KeyError)):
                recs = [{"op": "replace_panel_bundle" if op.get("bundle") is not None else "replace_picture",
                         "slide": op["slide"], "shape_id": int(target[1]),
                         "issues": [{"level": "error", "code": "PANEL_INPUT", "msg": str(e)[:200]}]}]
            elif op.get("chart_text") is not None and target and isinstance(e, (ValueError, KeyError)):
                recs = [{"op": "replace_chart_data", "slide": op["slide"], "shape_id": int(target[1]),
                         "issues": [{"level": "error", "code": "CHART_TEXT_INPUT", "msg": str(e)[:200]}]}]
            else:
                ed.restore(snap)
                msg = "%s on %s: %s" % (op["op"] or "?", op["slide"] or "?", str(e)[:200])
                failed.append(msg)
                P("FAILED  %s" % msg)
                continue
        for rec in recs:
            rec["edit_order"] = [len(vs), ordinal]
        errs = [i for r in recs for i in r["issues"] if i["level"] == "error"]
        if errs:  # all-or-nothing: the deck stays as it was, the op is kept in the log as rejected
            ed.restore(snap)
            for r in recs:
                r["rejected"] = True
                rejected.append(r)
            P("REJECTED %-13s %-5s the deck was left as it was; send a corrected op%s" % (op["op"], op["slide"], ("  <- " + (op.get("reason") or "")[:60]) if op.get("reason") else ""))
            for r in recs:
                for i in r["issues"]:
                    P("   %s %s: %s" % (i["level"].upper(), i["code"], i["msg"]))
            nerr += len(errs)
            continue
        for r in recs:
            done.append(r)
            wn = [i for i in r["issues"] if i["level"] == "warn"]
            nwarn += len(wn)
            P("%-6s %-15s %-5s %s%s" % ("OK", r["op"], r["slide"], (r.get("shape") or "") if r.get("shape") != "-" else "", ("  <- " + (r.get("reason") or "")[:70]) if r.get("reason") else ""))
            for i in r["issues"]:
                P("   %s %s: %s" % (i["level"].upper(), i["code"], i["msg"]))
    if not done:
        if rejected or failed:  # keep the attempt in the history so the record shows what was refused and why
            name = "v%03d-rejected" % len(vs)
            jsave(os.path.join(edit_dir(w), "versions", "attempt-%s.json" % name), {"name": name, "ops": [], "rejected": rejected, "failed": failed, "time": now()})
        P("nothing was applied (%d rejected, %d failed)" % (len(rejected), len(failed)))
        make(a, quiet=True)
        return 2
    n = len([v for v in vs if "ids" in v])
    name = "v%03d" % n
    path = os.path.join(edit_dir(w), "versions", name + ".pptx")
    ed.save(path)
    shutil.copy(path, cur)
    jsave(os.path.join(edit_dir(w), "ids.json"), ed.ids)
    deleted2 = set(deleted) | {r["slide"] for r in done if r["op"] == "delete_slide"}
    jsave(os.path.join(edit_dir(w), "versions", name + ".json"), {"name": name, "ops": done, "rejected": rejected, "failed": failed, "ids": ed.ids, "touched": _ser_touched(ed.touched), "deleted": sorted(deleted2), "time": now()})
    log(w, "edit %s: %d op(s), %d failed, %d errors" % (name, len(done), len(failed), nerr))
    P("saved %s (%d slides now: %s). %d op(s) applied, %d rejected, %d failed, %d error(s), %d warning(s). Fix an op by sending it again; `rollback --to v%03d` undoes the last batch. %s" % (name, len(ed.ids), " ".join(ed.ids), len(done), len(rejected), len(failed), nerr, nwarn, n - 1, elapsed_note(w)))
    return make(a, quiet=True)


def cmd_diff(a):
    inp, w, out = dirs(a)
    cur, ids, touched, deleted, vs = edit_state(w)
    start = starting_snapshot(w)
    now_snap = deck.inspect(cur, ids)
    rows = deck.text_diff(start, now_snap)
    for r in rows:
        P("%-8s %-9s %s\n          -> %s" % (r["id"], r["change"], r["before"][:130], r["after"][:130]))
    pres = deck.source_preservation(start, now_snap, touched, deleted)
    P("untouched: %d slides and %d/%d shapes identical to the starting deck; violations: %s" % (pres["untouched_slides_identical"], pres["untouched_shapes_identical"], pres["untouched_shapes_checked"], pres["violations"] or "none"))


def cmd_rollback(a):
    inp, w, out = dirs(a)
    name = a.to
    vj = jload(os.path.join(edit_dir(w), "versions", name + ".json"))
    src = os.path.join(edit_dir(w), "versions", name + ".pptx")
    if not vj or not os.path.exists(src):
        raise SystemExit("no such version %s (see `versions`)" % name)
    shutil.copy(src, os.path.join(edit_dir(w), "current.pptx"))
    jsave(os.path.join(edit_dir(w), "ids.json"), vj["ids"])
    for f in glob.glob(os.path.join(edit_dir(w), "versions", "v*.json")):
        nm = os.path.basename(f)[:-5]
        if nm > name:
            for ext in (".json", ".pptx"):
                try:
                    os.rename(os.path.join(edit_dir(w), "versions", nm + ext), os.path.join(edit_dir(w), "versions", "rolled-back-" + nm + ext))
                except OSError:
                    pass
    log(w, "rolled back to %s" % name)
    P("rolled back to %s (%d slides). Later versions were kept as rolled-back-*." % (name, len(vj["ids"])))
    return make(a, quiet=True)


def cmd_versions(a):
    inp, w, out = dirs(a)
    cur, ids, touched, deleted, vs = edit_state(w)
    for v in vs:
        P("%s  %s  %d op(s)%s  slides: %s" % (v["name"], v.get("time", ""), len(v.get("ops", [])), ("  (%d rejected)" % len(v.get("rejected", []))) if v.get("rejected") else "", " ".join(v.get("ids", [])) or "-"))


def cmd_mode(a):
    inp, w, out = dirs(a)
    jsave(os.path.join(w, "mode.json"), {"mode": a.value, "reason": "set by the agent"})
    P("mode = %s" % a.value)


def make_edit(a, quiet=False):
    inp, w, out = dirs(a)
    import editfinal
    import render
    os.makedirs(out, exist_ok=True)
    cur, ids, touched, deleted, vs = edit_state(w)
    if not os.path.exists(cur):
        raise SystemExit("no starting deck loaded")
    start = starting_snapshot(w)
    scope = edit_scope(inp, w, start)
    pptx = os.path.join(out, "presentation.pptx")
    shutil.copy(cur, pptx)
    allowed = {}
    for i, sid in enumerate(ids, 1):
        if sid in scope.protected or scope.errors:
            continue
        changed = touched.get(sid, set())
        if None in changed or sid.startswith("n"):
            allowed[i] = None
        elif changed:
            allowed[i] = {key.rsplit("|", 1)[-1] for key in changed if "|" in key}
    rep = do_render(w, out, quiet=quiet, allowed=allowed)
    collisions = sorted({item["slide"] for item in rep["issues"] if item["code"] == "TEXT_COLLISION"})
    if collisions:
        P("Review intersecting text: " + ", ".join("%s (page %d)" % (ids[n-1], n) for n in collisions) +
          ". For an authorized slide-wide repair, send op: restore_layout on its stable slide ID. For a single object, use place_shape.")
    before, before_pdf = render_before(w, out)
    cons = jload(os.path.join(w, "constraints.json"), {})
    inputs = jload(os.path.join(w, "inputs.json"), {})
    case = jload(inputs.get("case_path")) if inputs.get("case_path") else None
    ev = jload(os.path.join(w, "evidence.json")) or {"units": [], "sections": [], "figures": [], "tables": [], "formulas": [], "cues": [], "pages": 0}
    ix = evid.Index(ev)
    now_snap = deck.inspect(pptx, ids)
    jsave(os.path.join(w, "current_snapshot.json"), deck.inspect(cur, ids))
    # Relative order can change in permitted structural edits. Compare the
    # corresponding source page, and report dynamic-number pixels separately.
    delivered = {s["id"]: s["n"] for s in now_snap["slides"]}
    pairs = [(s["id"], s["n"], delivered[s["id"]], s["has_live_number"] and s["id"] not in scope.locked)
             for s in start["slides"] if s["id"] in delivered and (s["id"] not in touched or s["id"] in scope.protected)]
    rep["page_preservation"] = render.compare_pages(before_pdf, rep.get("pdf"), pairs,
                                                    start["n_slides"], now_snap["n_slides"])
    rep["picture_preservation"] = render.check_replacement_pictures(pptx, rep.get("pdf"), ids, vs)
    rep["chart_text"] = render.check_chart_text(pptx, rep.get("pdf"), ids, vs)
    jsave(os.path.join(w, "render_report.json"), rep)
    edit_log = [r for v in vs for r in v.get("ops", [])]
    res, rows = editfinal.finalize_edit(w, out, case, cons, ev, ix, start, now_snap, touched, deleted,
                                      edit_log, vs, rep, before, load_state(w), scope=scope)
    log(w, "edit-mode make: %d slides, status %s" % (now_snap["n_slides"], res["status"]))
    if quiet:
        P("  early-save: deck=%s status=%s (current edit version; result.json written)" % (pptx, res.get("status")))
    else:
        P("result.json: status=%s | %d exceptions | failing checks: %s" % (res["status"], len(res["exceptions"]), [c["check"] for c in res["compliance_checks"] if c["status"] == "fail"] or "none"))
        for e in res["exceptions"][:10]:
            P("  - " + e[:200])
        P(elapsed_note(w))
    return 0


def prepare_edit(a, inp, w, out, d, cons, env):
    """EDIT MODE: the starting deck is the master copy; the paper (if any) is the source for new claims"""
    jsave(os.path.join(w, "mode.json"), {"mode": "edit", "reason": "starting deck found"})
    ev = {"title": "", "units": [], "sections": [], "figures": [], "tables": [], "formulas": [], "cues": [], "pages": 0, "language": "en", "source": {}, "parser_warnings": [], "unparsed": []}
    if d.get("pdf"):
        parsed, err = parse_pdf(d["pdf"], w)
        if parsed is None:
            cons["notes"].append("the paper could not be read (%s): edits can keep or reword existing text but cannot cite the paper" % err[:120])
            P("  note:", cons["notes"][-1])
        else:
            ev = evid.build(parsed)
    else:
        cons["notes"].append("no paper in the input: new claims cannot be checked against a source (every number you add will be reported as unsourced)")
    jsave(os.path.join(w, "evidence.json"), ev)
    jsave(os.path.join(w, "constraints.json"), cons)
    snap = edit_init(w, d["starting_deck"])
    scope = edit_scope(inp, w, snap)
    if scope.protected:
        P("protected original slides:", ", ".join(sorted(scope.protected, key=lambda sid: int(sid[1:]))))
    for problem in scope.errors:
        P("page scope error:", problem)
    if d.get("template") and d["template"] != d["starting_deck"]:
        try:
            import template as tpl
            tm = tpl.analyze(d["template"])
            have = set(snap["layouts"])
            miss = [L["name"] for L in tm["layouts"] if L["name"] not in have]
            note = "target template %s supplied: the starting deck %s its layout names%s" % (os.path.basename(d["template"]), "contains all of" if not miss else "lacks some of", (" (missing: %s)" % ", ".join(miss[:5])) if miss else "")
            cons["notes"].append(note)
            P("  note:", note)
        except Exception as e:  # noqa: BLE001
            cons["notes"].append("target template could not be read: %s" % str(e)[:80])
    jsave(os.path.join(w, "constraints.json"), cons)
    P("\nMODE: edit  (starting deck %s; slide count asked: %s; paper: %s)" % (os.path.basename(d["starting_deck"]), cons.get("total_slides", "not stated"), "yes" if ev["units"] else "none"))
    for ln in deck.outline_lines(snap):
        P(ln)
    if ev["units"]:
        P("\nPAPER: %s | %d pages | %d units | figures %s | tables %s" % (ev["title"][:80], ev["pages"], len(ev["units"]), ", ".join(f["id"] for f in ev["figures"][:10]), ", ".join(t["id"] for t in ev["tables"][:6])))
    P("\nNext: decide the edits the task asks for, send them as `=== edit` blocks (references/edit-ops.md), then `make`. Keep every number and unit unless you declare `drop:`; give every edit a `reason:`. " + elapsed_note(w))
    P("\n-- early save: the starting deck is delivered unchanged until your edits arrive --")
    make_edit(a, quiet=True)
    return 0


def cmd_prepare(a):
    inp, w, out = dirs(a)
    state = load_state(w)
    log(w, "prepare started")
    env = cmd_probe(a)
    d = discover(inp)
    cons = d["constraints"]
    jsave(os.path.join(w, "constraints.json"), cons)
    jsave(os.path.join(w, "inputs.json"), {k: v for k, v in d.items() if k not in ("case", "workorder")})
    P("inputs: pdf=%s | template=%s | workorder=%s | case=%s" % (d.get("pdf"), d.get("template"), d.get("workorder_path"), d.get("case_path")))
    for n in d["notes"]:
        P("  note:", n)
    if d.get("workorder") is not None:
        P("workorder (read it - it fixes the slide count, mode and audience):\n" + json.dumps(d["workorder"], ensure_ascii=False)[:2500])
    if d.get("case") is not None:
        P("case.json:\n" + json.dumps(d["case"], ensure_ascii=False)[:1200])
    P("constraints found:", json.dumps({k: v for k, v in cons.items() if k not in ("sources", "notes")}, ensure_ascii=False), "| from:", json.dumps(cons["sources"], ensure_ascii=False))
    for n in cons["notes"]:
        P("  note:", n)
    mode = decide_mode(cons, d)
    jsave(os.path.join(w, "mode.json"), {"mode": mode, "reason": "decided from the input"})
    if mode == "edit":
        return prepare_edit(a, inp, w, out, d, cons, env)
    P("MODE: generate (no starting deck: a new deck is built from the paper)")
    if not d.get("pdf"):
        P("!! no PDF found in %s - nothing to convert. Writing a failed result." % inp)
        _write_failed(w, out, d, "no PDF paper found in the input directory", "cannot_determine")
        return 2
    parsed, err = parse_pdf(d["pdf"], w)
    if parsed is None:
        P("!! " + err)
        _write_failed(w, out, d, err, "cannot_determine")
        return 2
    ev = evid.build(parsed)
    if not ev["units"]:
        P("!! the PDF has no text layer and OCR found none: cannot determine the paper's content")
        _write_failed(w, out, d, "no extractable text (scanned or encrypted PDF, OCR unavailable or empty)", "cannot_determine")
        return 2
    jsave(os.path.join(w, "evidence.json"), ev)
    ix = evid.Index(ev)
    # template
    tpath = d.get("template")
    tnote = None
    tm = {"file": "", "aspect": "?", "roles": {}, "theme": {}, "layouts": [], "notes": []}
    if not env["can"]["build_pptx"]:
        tnote = "python-pptx is not installed (and could not be installed): no template can be read and no .pptx can be built"
        tpath = None
    else:
        import template as tpl
        if tpath and tpath.lower().endswith(".potx"):
            conv = os.path.join(w, "template.pptx")
            tpl.potx_to_pptx(tpath, conv)
            tpath = conv
        if tpath:
            try:
                tm = tpl.analyze(tpath)
            except Exception as e:  # noqa: BLE001
                tnote = "template %s could not be read (%s): a plain 16:9 master was used instead" % (os.path.basename(d["template"]), str(e)[:80])
                tpath = None
        if not tpath:
            tnote = tnote or "no template was supplied in the input: a plain 16:9 master was used (no unit/conference styling)"
            tpath = tpl.make_default(os.path.join(w, "default-template.pptx"))
            tm = tpl.analyze(tpath)
    if tnote:
        cons["notes"].append(tnote)
        P("  note:", tnote)
    jsave(os.path.join(w, "template_map.json"), tm)
    jsave(os.path.join(w, "template_path.json"), {"path": tpath})
    # draft plan
    pl = load_plan(w)
    meta = pl.get("meta") or {}
    meta.setdefault("title", ev["title"])
    meta.setdefault("language", cons.get("language") or ev["language"])
    if cons.get("audience"):
        meta.setdefault("audience", cons["audience"])
    if cons.get("duration_min"):
        meta.setdefault("duration_min", cons["duration_min"])
    if cons.get("footer"):
        meta.setdefault("footer", cons["footer"])
    if not pl["slides"] and not a.no_draft:
        import autodraft
        pl = autodraft.autodraft(ev, ix, cons, meta)
        log(w, "auto-draft created: %d slides (extractive, status=auto)" % len(pl["slides"]))
    else:
        pl["meta"] = meta
    save_plan(w, pl)
    jsave(os.path.join(w, "constraints.json"), cons)
    _outline(ev, ix, cons, tm, w)
    if not a.no_draft and not a.no_build:
        P("\n-- early save: building the auto-draft so a real deck exists from the start --")
        make(a, quiet=True)
    P("\nNext: read the paper (`read --sec ...`), then `ingest` your own slides replacing the auto ones, then `make`. " + elapsed_note(w))
    return 0


def _write_failed(w, out, d, msg, status):
    import finalize
    ev = {"title": "", "units": [], "sections": [], "figures": [], "tables": [], "formulas": [], "cues": [], "pages": 0, "source": {"file": os.path.basename(d.get("pdf") or "")}, "parser_warnings": [], "unparsed": []}
    ix = evid.Index(ev)
    pl = {"meta": {}, "slides": []}
    cons = {"notes": [msg]}
    finalize.finalize(pl, ev, ix, cons, d.get("case"), None, None, None, out, [], load_state(w), status_hint=status, parse_ok=False)
    res = jload(os.path.join(out, "result.json"))
    if res is not None:
        res["exceptions"] = list(res.get("exceptions") or []) + ["[fatal] " + msg]
        jsave(os.path.join(out, "result.json"), res)


# ------------------------------------------------------------------------------------------------ outline / read / cues
def _outline(ev, ix, cons, tm, w):
    P("\nPAPER: %s | %d pages | language %s | %d evidence units" % (ev["title"][:100], ev["pages"], ev["language"], len(ev["units"])))
    P("SECTIONS (id, role, pages, words, units):")
    for s in ev["sections"]:
        if s["role"] == "back" and not s["units"]:
            continue
        ids = (s["units"][0] + "-" + s["units"][-1]) if s["units"] else "-"
        P("  %-9s %-10s p%-6s %5dw  %-11s %s%s" % (s["id"], s["role"], "-".join(str(x) for x in (s["pages"][:1] + s["pages"][-1:])) if s["pages"] else "?", s["words"], ids, "  " * (s["level"] - 1), s["title"][:56]))
    P("FIGURES (kind hint: own = data, schematic = diagram, prior = taken from earlier work):")
    for f in ev["figures"]:
        P("  %-8s p%-3s %-9s %s" % (f["id"], f["page"], f["kind_hint"], f["caption"][:80].replace("\n", " ")))
    P("TABLES:")
    for t in ev["tables"]:
        P("  %-9s p%-3s %sx%s  %s" % (t["id"], t["page"], t.get("n_rows"), t.get("n_cols"), (t["caption"] or "(no caption)")[:70].replace("\n", " ")))
    P("TEMPLATE: %s | %s | roles: %s | theme fonts: %s" % (os.path.basename(tm["file"]), tm["aspect"], ", ".join("%s=%s" % (k, v["name"]) for k, v in tm["roles"].items()), json.dumps((tm["theme"].get("fonts") or {}).get("major", {}).get("latin"))))
    for n in tm.get("notes", []):
        P("  template note:", n)
    top = sorted(ev["cues"], key=lambda c: -c["score"])[:8]
    P("HIGH-SIGNAL SENTENCES (read these first):")
    for c in top:
        P("  %-8s p%-3s %-22s %s" % (c["id"], c["page"], ",".join(c["kinds"][:3]), c["text"][:100].replace("\n", " ")))


def cmd_outline(a):
    inp, w, out = dirs(a)
    ev, ix = load_all(w)
    _outline(ev, ix, jload(os.path.join(w, "constraints.json"), {}), jload(os.path.join(w, "template_map.json")), w)
    P(elapsed_note(w))


def _expand_ids(spec):
    ids = []
    for part in re.split(r"[,\s]+", spec.strip()):
        m = re.fullmatch(r"E(\d+)-E?(\d+)", part)
        if m:
            ids += ["E%03d" % i for i in range(int(m.group(1)), int(m.group(2)) + 1)]
        elif part:
            ids.append(part.split(".")[0])
    return ids


def cmd_read(a):
    inp, w, out = dirs(a)
    ev, ix = load_all(w)
    budget = a.words
    shown = 0
    units = []
    if a.sec:
        for sid in a.sec.split(","):
            s = ix.sections.get(sid if sid.startswith("sec:") else "sec:" + sid)
            if not s:
                P("no such section:", sid)
                continue
            P("== %s %s (pages %s)" % (s["id"], s["title"], s["pages"]))
            units += [ix.units[u] for u in s["units"]]
    if a.ids:
        units += [ix.units[i] for i in _expand_ids(a.ids) if i in ix.units]
    if a.page:
        units += [u for u in ev["units"] if u["page"] == a.page]
    for u in units:
        if shown >= budget:
            P("... budget of %d words reached; continue with --ids %s-" % (budget, u["id"]))
            break
        line = " ".join("%s.%d %s" % (u["id"], i, s) for i, s in enumerate(u["sentences"], 1)) if len(u["sentences"]) > 1 else "%s %s" % (u["id"], u["text"])
        P("[p%s] %s" % (u["page"], line))
        shown += nlib.wcount(line)
    for lab in ([a.fig] if a.fig else []) + ([a.tab] if a.tab else []):
        r = ix.resolve(lab)
        if not r:
            P("no such anchor:", lab)
            continue
        P("[%s p%s %s] %s" % (lab, r["page"], r.get("hint", ""), r["text"][:1800]))
    if not (units or a.fig or a.tab):
        P("nothing selected: use --sec / --ids / --page / --fig / --tab")
    P(elapsed_note(w))


def cmd_cues(a):
    inp, w, out = dirs(a)
    ev, ix = load_all(w)
    kinds = set(a.kind.split(",")) if a.kind else None
    rows = [c for c in sorted(ev["cues"], key=lambda c: -c["score"]) if (not kinds or kinds & set(c["kinds"])) and (not a.sec or c["section"] == a.sec)][: a.top]
    for c in rows:
        P("%-8s p%-3s %-5.1f %-24s %s" % (c["id"], c["page"], c["score"], ",".join(c["kinds"][:3]), c["text"][:140].replace("\n", " ")))


# ------------------------------------------------------------------------------------------------ ingest / check
STORY_KEYS = ("problem", "approach", "finding", "limit", "conclusion")


def cmd_ingest(a):
    inp, w, out = dirs(a)
    ev, ix = load_all(w)
    cons = jload(os.path.join(w, "constraints.json"), {})
    pl = load_plan(w)
    text = sys.stdin.read()
    blocks = planlib.parse_blocks(text)
    if not blocks:
        P("no blocks found: start each block with `=== meta`, `=== story`, `=== slide sN` (see references/plan-format.md)")
        return 2
    lim = planlib.limits_from(cons)
    touched, nerr, nwarn = [], 0, 0
    for b in blocks:
        if b["kind"] == "meta":
            pl["meta"].update({k: v for k, v in b["fields"] if v})
            log(w, "meta updated: " + ", ".join(k for k, _ in b["fields"]))
            P("meta ok: " + ", ".join(k for k, _ in b["fields"]))
        elif b["kind"] == "story":
            story = {}
            for k, v in b["fields"]:
                t, an = planlib.split_anchors(v)
                bad = [x for x in an if not ix.resolve(x)]
                story.setdefault(k, []).append({"text": t.strip(), "anchors": an})
                if bad:
                    P("  story %s: unknown anchors %s" % (k, bad))
                    nerr += 1
            pl["story"] = story
            miss = [k for k in STORY_KEYS if k not in story]
            log(w, "storyline saved")
            P("story saved (%s)%s" % (", ".join("%s x%d" % (k, len(v)) for k, v in story.items()), ("  MISSING: " + ", ".join(miss)) if miss else ""))
        elif b["kind"] == "drop":
            target = b["id"]
            before = len(pl["slides"])
            pl["slides"] = [s for s in pl["slides"] if not (s["id"] == target or (target == "auto" and s.get("status") == "auto"))]
            log(w, "dropped %s (%d slides)" % (target, before - len(pl["slides"])))
            P("dropped %d slide(s) (%s)" % (before - len(pl["slides"]), target))
        elif b["kind"] == "slide":
            ids = [s["id"] for s in pl["slides"]]
            sid = b["id"] or "s%d" % (len(ids) + 1)
            s = planlib.slide_from_block(dict(b, id=sid), sid)
            order_f = next((v for k, v in b["fields"] if k == "order"), None)
            if sid in ids:
                old = pl["slides"][ids.index(sid)]
                s["order"] = float(order_f) if order_f and re.fullmatch(r"\d+(\.\d+)?", order_f) else old.get("order", ids.index(sid) + 1)
                pl["slides"][ids.index(sid)] = s
                verb = "replaced"
            else:
                s["order"] = float(order_f) if order_f and re.fullmatch(r"\d+(\.\d+)?", order_f) else (max([x.get("order", 0) for x in pl["slides"]] or [0]) + 1)
                pl["slides"].append(s)
                verb = "added"
            iss = planlib.verify_slide(s, ix, lim)
            touched.append(sid)
            e = [i for i in iss if i["level"] == "error"]
            wn = [i for i in iss if i["level"] == "warn"]
            nerr += len(e)
            nwarn += len(wn)
            log(w, "slide %s %s (%s): %d errors, %d warnings" % (sid, verb, s["role"], len(e), len(wn)))
            P("slide %s %s [%s] '%s' -> %s" % (sid, verb, s["role"], s["title"][:50], "OK" if not iss else "%d error(s), %d warning(s)" % (len(e), len(wn))))
            for i in iss:
                P("   %s %s: %s" % (i["level"].upper(), i["code"], i["msg"]))
    remove_auto = a.drop_auto or auto_drop_reason(pl, cons)
    if remove_auto:
        original = len(pl["slides"])
        pl["slides"] = [slide for slide in pl["slides"] if slide.get("status") != "auto"]
        P("dropped %d remaining auto-draft slide(s)" % (original - len(pl["slides"])))
    save_plan(w, pl)
    auto = [s["id"] for s in pl["slides"] if s.get("status") == "auto"]
    P("plan: %d slides (%d still auto-drafted%s) | this batch: %d errors, %d warnings. Fix errors by re-sending the slide with the same id. %s" % (len(pl["slides"]), len(auto), (": " + ",".join(auto)) if auto else "", nerr, nwarn, elapsed_note(w)))
    if a.no_make:
        return 0
    return make(a, quiet=True)


def auto_drop_reason(pl, cons):
    """leftover auto-draft slides go once the model's own slides carry the talk: every required role present among them, or the slide budget reached"""
    own = [s for s in pl["slides"] if s.get("status") != "auto"]
    if not own or not any(s.get("status") == "auto" for s in pl["slides"]):
        return None
    roles = {s["role"] for s in own}
    need = ("problem", "method", "result", "conclusion")
    if all(r in roles for r in need):
        return "your slides now cover %s" % ", ".join(need)
    target = cons.get("total_slides")
    if target and len(own) >= int(target):
        return "your slides reach the slide count %s" % target
    return None


def cmd_check(a):
    inp, w, out = dirs(a)
    ev, ix = load_all(w)
    cons = jload(os.path.join(w, "constraints.json"), {})
    pl = load_plan(w)
    iss = all_issues(pl, ix, cons)
    by = {}
    for i in iss:
        by.setdefault(i["slide"] or "(deck)", []).append(i)
    for k in sorted(by, key=lambda x: (x == "(deck)", x)):
        for i in by[k]:
            P("%-6s %-8s %-24s %s" % (k, i["level"].upper(), i["code"], i["msg"]))
    ne = sum(1 for i in iss if i["level"] == "error")
    P("check: %d slides, %d errors, %d warnings, %d info. %s" % (len(pl["slides"]), ne, sum(1 for i in iss if i["level"] == "warn"), sum(1 for i in iss if i["level"] == "info"), elapsed_note(w)))
    return 1 if ne else 0


# ------------------------------------------------------------------------------------------------ build / render / finalize
def do_build(w, out, quiet=False):
    import build
    ev, ix = load_all(w)
    inputs = jload(os.path.join(w, "inputs.json"), {})
    tpath = (jload(os.path.join(w, "template_path.json"), {}) or {}).get("path")
    env = jload(os.path.join(w, "env.json"), {})
    pl = load_plan(w)
    pptx = os.path.join(out, "presentation.pptx")
    rep = build.build_deck(pl, ev, inputs.get("pdf"), tpath, pptx, env=env, crops_dir=os.path.join(w, "crops"))
    jsave(os.path.join(w, "build_report.json"), rep)
    log(w, "built presentation.pptx: %d slides, sha256 %s" % (rep["n_slides"], rep["sha256"][:12]))
    if not quiet:
        P("built %s: %d slides on template '%s' (%s)" % (pptx, rep["n_slides"], rep["template"], rep["aspect"]))
        for r in rep["slides"]:
            flags = r["adjust"] + ["RISK: " + x for x in r["overflow_risk"]] + ["fallback: " + x for x in r["fallbacks"]]
            if flags:
                P("  slide %d (%s): %s" % (r["n"], r["id"], "; ".join(flags)))
        for f in rep["fallbacks"]:
            P("  fallback:", f)
    return rep


def do_render(w, out, quiet=False, repair=True, allowed=None):
    """export with LibreOffice, read the PDF back; text that overflowed its box in the real render is shrunk on that box only
    (render-feedback, at most two rounds, never below 10 pt body / 16 pt title) and the deck is rendered again. `allowed` = slide numbers that may be repaired."""
    import render
    import tempfile
    from finalize import sha
    pptx = os.path.join(out, "presentation.pptx")
    r = render.export_pdf(pptx, out)
    if not r["ok"]:
        pdf = os.path.join(out, "presentation.pdf")
        if os.path.isfile(pdf):
            os.unlink(pdf)
        render.prune_previews(out, 0)
        rep = {"ok": False, "error": r["error"], "pages": 0, "issues": [], "slides": []}
        jsave(os.path.join(w, "render_report.json"), rep)
        log(w, "render failed: " + r["error"][:100])
        P("render: FAILED - %s (the deck exists but has no preview)" % r["error"])
        return rep
    rep = render.check(pptx, r["pdf"], out)
    fixes = []
    if repair and os.environ.get("PSLIDE_NO_FITREPAIR") != "1":
        try:
            import fixfit
            for rnd in (1, 2):
                ov = [i for i in rep["issues"] if i["code"] in ("OVERFLOW", "OFF_PAGE") and i.get("shape") and
                      (allowed is None or (i.get("slide") in allowed and (allowed[i["slide"]] is None or
                       str(i.get("shape_id")) in allowed[i["slide"]])))]
                if not ov:
                    break
                # Publish a repair only after the changed deck has a matching, readable PDF.
                with tempfile.TemporaryDirectory(dir=w) as tmp:
                    candidate = os.path.join(tmp, "presentation.pptx")
                    shutil.copyfile(pptx, candidate)
                    fx = fixfit.repair(candidate, r["pdf"], ov, round_no=rnd)
                    if not fx:
                        break
                    trial = render.export_pdf(candidate, tmp)
                    if not trial["ok"]:
                        fixes.append({"error": "fit repair discarded: " + trial["error"]})
                        break
                    checked = render.check(candidate, trial["pdf"], tmp)
                    if not checked.get("ok"):
                        fixes.append({"error": "fit repair discarded: PDF check failed"})
                        break
                    os.replace(candidate, pptx)
                    os.replace(trial["pdf"], r["pdf"])
                    rep = render.check(pptx, r["pdf"], out)
                    fixes.extend(fx)
        except Exception as e:  # noqa: BLE001
            fixes.append({"error": "fit repair skipped: %s" % str(e)[:120]})
    rep["fit_repairs"] = fixes
    if fixes:
        log(w, "fit repair after render: %d text box(es) shrunk" % len([f for f in fixes if "slide" in f]))
    rep["pdf"] = r["pdf"]
    rep["pptx_sha256"] = sha(pptx)
    rep["pdf_sha256"] = sha(r["pdf"])
    rep["version"] = r.get("version")
    rep["seconds"] = r.get("seconds")
    jsave(os.path.join(w, "render_report.json"), rep)
    log(w, "rendered: %d pages, %d errors, %d warnings (%s)" % (rep["pages"], rep.get("errors", 0), rep.get("warnings", 0), r.get("version", "")))
    if not quiet or rep.get("errors"):
        P("render: %d pages in %ss | %d errors, %d warnings | unverified boxes %d" % (rep["pages"], r.get("seconds"), rep.get("errors", 0), rep.get("warnings", 0), rep.get("unverified_boxes", 0)))
        for i in rep["issues"]:
            if i["level"] in ("error", "warn"):
                P("  %s %s slide %s: %s" % (i["level"].upper(), i["code"], i.get("slide"), i["msg"]))
    return rep


def do_finalize(w, out, quiet=False, status_hint=None):
    import finalize
    ev, ix = load_all(w)
    cons = jload(os.path.join(w, "constraints.json"), {})
    inputs = jload(os.path.join(w, "inputs.json"), {})
    case = jload(inputs.get("case_path")) if inputs.get("case_path") else None
    pl = load_plan(w)
    pptx = os.path.join(out, "presentation.pptx")
    rr = jload(os.path.join(w, "render_report.json"))
    br = jload(os.path.join(w, "build_report.json"))
    iss = all_issues(pl, ix, cons)
    res, rows = finalize.finalize(pl, ev, ix, cons, case, pptx if os.path.exists(pptx) else None, rr, br, out, iss, load_state(w), status_hint=status_hint)
    if not quiet:
        P("result.json: status=%s | %d exceptions | unfilled contract fields: %s" % (res.get("status"), len(res.get("exceptions") or []), res["_meta"]["unfilled_fields"] or "none"))
    return res


def make(a, quiet=False):
    inp, w, out = dirs(a)
    os.makedirs(out, exist_ok=True)
    if get_mode(w) == "edit":
        return make_edit(a, quiet=quiet)
    cons = jload(os.path.join(w, "constraints.json"), {})
    pl = load_plan(w)
    why = auto_drop_reason(pl, cons)
    if why:
        n0 = len(pl["slides"])
        pl["slides"] = [s for s in pl["slides"] if s.get("status") != "auto"]
        save_plan(w, pl)
        log(w, "auto-draft slides dropped automatically at make (%s)" % why)
        P("dropped %d leftover auto-draft slide(s): %s" % (n0 - len(pl["slides"]), why))
    try:
        rep = do_build(w, out, quiet=quiet)
    except Exception as e:  # noqa: BLE001
        import traceback
        P("build FAILED: %s" % e)
        P(traceback.format_exc()[-600:])
        log(w, "build failed: %s" % str(e)[:120])
        res = do_finalize(w, out, quiet=True, status_hint="failed")
        res = jload(os.path.join(out, "result.json"))
        res["exceptions"] = list(res.get("exceptions") or []) + ["[build error] %s" % str(e)[:300]]
        jsave(os.path.join(out, "result.json"), res)
        return 1
    if not getattr(a, "no_render", False):
        do_render(w, out, quiet=quiet)
    res = do_finalize(w, out, quiet=quiet)
    if quiet:
        P("  early-save: deck=%s status=%s (result.json written)" % (os.path.join(out, "presentation.pptx"), res.get("status")))
    else:
        P(elapsed_note(w))
    return 0


def cmd_build(a):
    inp, w, out = dirs(a)
    if get_mode(w) == "edit":
        return make_edit(a)
    os.makedirs(out, exist_ok=True)
    do_build(w, out)
    return 0


def cmd_render(a):
    inp, w, out = dirs(a)
    if get_mode(w) == "edit":
        return make_edit(a)
    do_render(w, out)
    return 0


def cmd_finalize(a):
    inp, w, out = dirs(a)
    if get_mode(w) == "edit":
        return make_edit(a)
    do_finalize(w, out)
    return 0


def cmd_make(a):
    return make(a)


def cmd_status(a):
    inp, w, out = dirs(a)
    if get_mode(w) == "edit":
        cur, ids, touched, deleted, vs = edit_state(w)
        P("EDIT MODE: %d slides now (%s) | versions: %s | touched slides: %d" % (len(ids), " ".join(ids), ", ".join(v["name"] for v in vs), len(touched)))
        res = jload(os.path.join(out, "result.json"))
        if res:
            P("result.json status: %s" % res.get("status"))
        P(elapsed_note(w))
        return
    pl = load_plan(w)
    ev, ix = load_all(w)
    cons = jload(os.path.join(w, "constraints.json"), {})
    iss = all_issues(pl, ix, cons)
    auto = [s["id"] for s in pl["slides"] if s.get("status") == "auto"]
    P("slides: %d (target %s) | auto-drafted left: %s | plan errors %d, warnings %d" % (len(pl["slides"]), cons.get("total_slides", "not fixed"), ",".join(auto) or "none", sum(1 for i in iss if i["level"] == "error"), sum(1 for i in iss if i["level"] == "warn")))
    rr = jload(os.path.join(w, "render_report.json"))
    if rr:
        P("last render: %s pages, %s errors" % (rr.get("pages"), rr.get("errors")))
    res = jload(os.path.join(out, "result.json"))
    if res:
        P("result.json status: %s" % res.get("status"))
    P(elapsed_note(w))


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--input")
    ap.add_argument("--work")
    ap.add_argument("--out")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("probe")
    p = sub.add_parser("prepare")
    p.add_argument("--no-draft", action="store_true")
    p.add_argument("--no-build", action="store_true")
    p.add_argument("--no-render", action="store_true")
    sub.add_parser("outline")
    p = sub.add_parser("read")
    p.add_argument("--sec")
    p.add_argument("--ids")
    p.add_argument("--page", type=int)
    p.add_argument("--fig")
    p.add_argument("--tab")
    p.add_argument("--words", type=int, default=1800)
    p = sub.add_parser("cues")
    p.add_argument("--kind")
    p.add_argument("--sec")
    p.add_argument("--top", type=int, default=12)
    p = sub.add_parser("ingest")
    p.add_argument("--drop-auto", action="store_true")
    p.add_argument("--no-make", action="store_true", help="save the plan now and defer rendering until make")
    sub.add_parser("check")
    sub.add_parser("build")
    p = sub.add_parser("render")
    p = sub.add_parser("make")
    p.add_argument("--no-render", action="store_true")
    sub.add_parser("finalize")
    sub.add_parser("status")
    p = sub.add_parser("inspect")
    p.add_argument("--deck")
    sub.add_parser("edit")
    sub.add_parser("diff")
    sub.add_parser("versions")
    p = sub.add_parser("rollback")
    p.add_argument("--to", required=True)
    p = sub.add_parser("mode")
    p.add_argument("value", choices=["edit", "generate"])
    a = ap.parse_args(argv)
    fn = {"probe": cmd_probe, "prepare": cmd_prepare, "outline": cmd_outline, "read": cmd_read, "cues": cmd_cues, "ingest": cmd_ingest, "check": cmd_check, "build": cmd_build,
          "render": cmd_render, "make": cmd_make, "finalize": cmd_finalize, "status": cmd_status, "inspect": cmd_inspect, "edit": cmd_edit, "diff": cmd_diff, "versions": cmd_versions,
          "rollback": cmd_rollback, "mode": cmd_mode}[a.cmd]
    if a.cmd == "probe":
        fn(a)
        return 0
    return fn(a) or 0


if __name__ == "__main__":
    sys.exit(main())
