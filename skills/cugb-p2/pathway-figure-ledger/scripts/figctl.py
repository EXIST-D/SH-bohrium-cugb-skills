#!/usr/bin/env python3
"""figctl - source material -> verified, editable scientific figure.  One entry point for the whole workflow.

  probe      what this machine can do (python modules, fonts, soffice, ghostscript)
  format     print the spec block format (fields of figure / group / node / edge / chart / panel / edit)
  prepare    find inputs, parse the PDF / text / data tables, print the task and the sources, save an honest first deliverable
  read       read source text:  figctl read E012.3 fig:2 D:table#r4cValue  (no argument: the list of everything readable)
  cites      sentences that mention a figure / table / name:  figctl cites 3  |  figctl cites 'Table 2'  |  figctl cites Wnx7
  rels       sentences that look like relations (a help for building the spec; you decide type and direction)
  spec       submit blocks on stdin (figure / group / node / edge / legend / chart / panel / drop) - verified against the sources the moment they arrive, the figure is rebuilt and saved
  check      verify again without changing anything
  make       build + export + records + result.json (run it after every batch of changes)
  inventory | edit | diff | versions | rollback   an SVG that came with the task is edited in place (source-preserving); own figures are edited by resending blocks
  status     time used, counts, open problems
Default dirs: --input /input  --work /app/work/figctl  --out /app/output  (or FIGCTL_INPUT / FIGCTL_WORK / FIGCTL_OUT).
Nothing here calls a model or the network.
"""
from __future__ import annotations

import argparse
import copy
import csv
import domain_evidence
import glob
import json
import math
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path
from tempfile import TemporaryDirectory

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import charts as CH  # noqa: E402
import evid  # noqa: E402
import figbuild as FB  # noqa: E402
import fk_text as T  # noqa: E402
import fsrc  # noqa: E402
import fspec  # noqa: E402
import nlib  # noqa: E402
import scene as S  # noqa: E402
import svgedit  # noqa: E402

BUDGET_S = 900
jload, jsave, now = evid.jload, evid.jsave, FB.now


def P(*a):
    print(*a, flush=True)


# ------------------------------------------------------------------------------------------------ dirs, state, skill config
def skill_conf():
    for p in (os.path.join(HERE, "..", "skill.json"), os.path.join(HERE, "skill.json")):
        c = jload(p)
        if c:
            return c
    return {"name": "figure-ledger", "default_kind": "schematic", "focus": "scientific figure"}


def dirs(a):
    w = getattr(a, "work", None) or os.environ.get("FIGCTL_WORK") or "/app/work/figctl"
    saved = jload(os.path.join(w, "dirs.json"), {}) or {}
    inp = getattr(a, "input", None) or os.environ.get("FIGCTL_INPUT") or saved.get("input") or "/input"
    out = getattr(a, "out", None) or os.environ.get("FIGCTL_OUT") or saved.get("out") or "/app/output"
    os.makedirs(w, exist_ok=True)
    jsave(os.path.join(w, "dirs.json"), {"input": inp, "out": out, "work": w})
    return inp, w, out


def load_state(w):
    s = jload(os.path.join(w, "state.json"), None)
    if not s:
        s = {"t0": time.time(), "history": [], "mode": None, "kind": None}
        jsave(os.path.join(w, "state.json"), s)
    s["elapsed_s"] = int(time.time() - s["t0"])
    return s


def save_state(w, s):
    jsave(os.path.join(w, "state.json"), s)


def log(w, what):
    s = load_state(w)
    s["history"].append({"t": now(), "what": what})
    save_state(w, s)


def elapsed_note(w):
    e = load_state(w)["elapsed_s"]
    flag = "" if e < 600 else ("  !! %ds left: run `make` now and stop editing" % max(BUDGET_S - e, 0) if e < BUDGET_S else "  !! over the 900 s budget")
    return "[elapsed %ds of %d%s]" % (e, BUDGET_S, flag)


# ------------------------------------------------------------------------------------------------ probe
def cmd_probe(a):
    inp, w, out = dirs(a)
    env = {"python": sys.version.split()[0], "modules": {}, "binaries": {}, "fonts": {}}
    for m in ("pymupdf", "PIL", "lxml", "numpy", "openpyxl", "rapidocr_onnxruntime"):
        try:
            mod = __import__(m)
            env["modules"][m] = getattr(mod, "__version__", "yes")
        except Exception:
            env["modules"][m] = None
    for b in ("soffice", "gs", "pdftoppm", "rsvg-convert", "inkscape", "fc-list"):
        env["binaries"][b] = shutil.which(b)
    env["fonts"] = {k: (os.path.basename(v) if v else None) for k, v in T.find_fonts().items()}
    jsave(os.path.join(w, "env.json"), env)
    P(json.dumps(env, indent=1))
    miss = [m for m in ("pymupdf", "PIL", "lxml") if not env["modules"].get(m)]
    if miss:
        P("!! missing: %s - exports will fail (pip install pymupdf pillow lxml)" % ", ".join(miss))
    if not env["fonts"].get("regular"):
        P("!! no Latin font file found: install DejaVu or Liberation fonts")
    return 0


# ------------------------------------------------------------------------------------------------ inputs
KIND_HINTS = [("abstract", r"graphical abstract|图形摘要|visual abstract|graphical_abstract"), ("pathway", r"pathway|mechanism|signal|通路|机制|biological_mechanism"), ("apparatus", r"apparatus|setup|device|instrument|装置|仪器|apparatus_and_technical_route"),
              ("route", r"technical route|workflow|protocol|pipeline|技术路线|流程|route"), ("chart", r"chart|plot|bar graph|line graph|scatter|heatmap|source_value_chart|图表|柱状|折线|散点|热图"), ("schematic", r"schematic|diagram|示意|relationship")]


def read_task_files(inp):
    info = fsrc.discover(inp)
    case = jload(info["case"]) if info["case"] else None
    wo = jload(info["workorder"]) if info["workorder"] else None
    task = ""
    for f in info["files"]:
        if os.path.basename(f).lower() in ("task.md", "task.txt", "instruction.md"):
            task = open(os.path.join(inp, f), encoding="utf-8", errors="replace").read()
    return info, case, wo, task


def detect_kind(case, wo, task, conf):
    if isinstance(wo, dict):
        for key in ("figure_kind", "figure_type", "diagram_type", "kind", "type"):
            value = str(wo.get(key, "")).lower().replace("_", " ").strip()
            if value in ("abstract", "pathway", "apparatus", "route", "flow", "chart", "schematic"):
                return value, "workorder." + key
            matches = [kind for kind, rx in KIND_HINTS if re.search(rx, value, re.I)]
            if len(matches) == 1:
                return matches[0], "workorder." + key
    blob = " ".join([json.dumps(wo or {}, ensure_ascii=False), json.dumps(case or {}, ensure_ascii=False)])
    for k, rx in KIND_HINTS:
        m = re.search(rx, blob, re.I)
        if m:
            return k, "workorder/case text: '%s'" % m.group(0)
    for k, rx in KIND_HINTS:
        m = re.search(rx, task or "", re.I)
        if m:
            return k, "task.md: '%s'" % m.group(0)
    return conf.get("default_kind", "schematic"), "skill default"


def extract_constraints(case, wo, task):
    c = {}
    blob = " ".join([json.dumps(wo or {}, ensure_ascii=False), json.dumps(case or {}, ensure_ascii=False), task or ""])
    measures = {
        "width_mm": (("width_mm", "print_width_mm", "print_width"), r"mm|毫米"),
        "dpi": (("dpi", "png_dpi", "resolution_dpi", "resolution"), r"dpi"),
        "min_font_pt": (("min_font_pt", "minimum_font_pt", "min_font_size_pt"), r"pt|points?"),
    }
    sources = [wo, case]
    for source in sources:
        if not isinstance(source, dict):
            continue
        for section in (source.get("export"), source.get("export_constraints"), source.get("constraints"), source):
            if not isinstance(section, dict):
                continue
            for key, (aliases, unit) in measures.items():
                for alias in aliases:
                    raw = section.get(alias)
                    match = re.fullmatch(r"\s*(\d+(?:\.\d+)?)\s*(?:" + unit + r")?\s*", str(raw), re.I)
                    if not match:
                        continue
                    value = float(match[1])
                    if math.isfinite(value) and value > 0 and (key != "dpi" or value.is_integer()):
                        c.setdefault(key, int(value) if key == "dpi" else value)
                        break
    for key, (_, unit) in measures.items():
        if key not in c:
            match = re.search(r"(?<![\d.])(\d+(?:\.\d+)?)\s*(?:" + unit + r")(?![a-z])", blob, re.I)
            if match:
                value = float(match[1])
                if math.isfinite(value) and value > 0 and (key != "dpi" or value.is_integer()):
                    c[key] = int(value) if key == "dpi" else value
    c["formats"] = sorted({f.lower() for f in re.findall(r"\b(svg|pdf|png|tiff?|eps)\b", blob, re.I)})
    if re.search(r"cmyk", blob, re.I):
        c["cmyk"] = True
    fam = re.search(r"\b(Arial|Helvetica|Times New Roman|Calibri|Liberation Sans|DejaVu Sans|Noto Sans)\b", blob)
    if fam:
        c["font_family"] = fam.group(1)
    return c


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


def build_index(a, refresh_pdf=False):
    inp, w, out = dirs(a)
    info = fsrc.discover(inp)
    cache = os.path.join(w, "evidence.json")
    notes = list(info["notes"])
    inputs = {os.path.relpath(p, inp): FB.sha(p) for p in info["pdfs"] + info["texts"]}
    stamp = os.path.join(w, "indexed_sources.json")
    ev = jload(cache) if not refresh_pdf and jload(stamp) == inputs else None
    errs = []
    if ev is None:
        def pp(pdf, work):
            parsed, err = parse_pdf(pdf, work)
            if err:
                errs.append(err)
            return parsed
        idx, n2 = fsrc.build_index(info, w, pp)
        notes += n2 + errs
        jsave(cache, idx.ev)
        jsave(stamp, inputs)
        jsave(os.path.join(w, "index_notes.json"), notes)
        return idx, info, notes
    idx0, n2 = fsrc.build_index(dict(info, pdfs=[]), w, None)
    tabs = dict(idx0.tables)
    tabs.update(fsrc.pdf_tables(ev))
    idx = fsrc.Index(ev, tabs, idx0.texts)
    return idx, info, (jload(os.path.join(w, "index_notes.json"), []) or [])


def sources_digest(info):
    d = {}
    for p in info["pdfs"] + info["tables"] + info["texts"] + info["svgs"]:
        try:
            d[os.path.relpath(p, os.path.commonpath([p, os.path.dirname(p)]))] = FB.sha(p)[:16]
        except Exception:
            pass
    return d


# ------------------------------------------------------------------------------------------------ spec persistence, versions
def spec_path(w):
    return os.path.join(w, "spec.json")


def load_spec(w, kind=None):
    s = jload(spec_path(w))
    if not s:
        s = fspec.new_spec()
        if kind:
            s["figure"]["kind"] = kind
    for k, v in fspec.new_spec().items():
        s.setdefault(k, v)
    return s


def save_spec(w, spec):
    jsave(spec_path(w), spec)


def vdir(w):
    d = os.path.join(w, "versions")
    os.makedirs(d, exist_ok=True)
    return d


def list_versions(w):
    return sorted(os.path.basename(p)[:-5] for p in glob.glob(os.path.join(vdir(w), "v*.json")))


def snapshot(w, spec, sc, messages, reasons, label, data_hashes=None):
    n = len(list_versions(w)) + 1
    vid = "v%03d" % n
    jsave(os.path.join(vdir(w), vid + ".json"), {"id": vid, "t": now(), "elapsed_s": load_state(w)["elapsed_s"], "label": label, "messages": messages, "reasons": reasons, "spec": spec,
                                                 "scene_index": FB.scene_index(sc) if sc is not None else {}, "data": data_hashes or {}})
    return vid


# ------------------------------------------------------------------------------------------------ autodraft
PRIORITY = ["phosphorylates", "inhibits", "activates", "transports", "binds", "produces", "precedes"]


def slug(s):
    return re.sub(r"[^a-z0-9]+", "_", s.lower()).strip("_")[:24] or "x"


def autodraft(idx, kind, task_kind):
    """a conservative first figure: unambiguous 2-entity sentences only, flagged as unverified; or a plain chart of the first data table"""
    spec = fspec.new_spec()
    spec["figure"]["kind"] = kind
    if idx.tables and task_kind in ("chart",):
        name, t = next(iter(idx.tables.items()))
        numeric = []
        for h in t["header"][1:]:
            j = t["header"].index(h)
            vals = [r[j] for r in t["rows"] if r[j].strip()]
            if vals and sum(1 for v in vals if CH.NUMERIC_TOKEN.match(v.strip())) >= 0.8 * len(vals):
                numeric.append(h)
        if numeric:
            x = t["header"][0]
            xnum = all(CH.NUMERIC_TOKEN.match(r[0].strip()) for r in t["rows"] if r[0].strip())
            spec["charts"].append({"id": "c1", "type": "line" if xnum else "bar", "data": "D:" + name, "x": x, "y": ", ".join(numeric[:4]), "title": name, "anchors": [], "quote": None, "bullets": [], "draft": "yes"})
            spec["figure"]["draft"] = True
            return spec, "first data table, first %d numeric column(s), default chart type" % min(len(numeric), 4)
    rows = fsrc.relation_candidates(idx, limit=80)
    nodes, edges, ids = {}, [], set()
    for r in rows:
        ents = r["entities"]
        if len(ents) != 2 or r["passive"]:
            continue
        types = [t for t in PRIORITY if t in r["types"]]
        if not types or len(edges) >= 12:
            continue
        for e in ents:
            if e not in nodes:
                k = "gene" if re.fullmatch(r"[A-Z0-9\-]{3,}", e) and kind == "pathway" and False else ("protein" if kind == "pathway" else ("device" if kind == "apparatus" else "process"))
                nodes[e] = {"id": slug(e), "label": e, "kind": k, "group": None, "alias": [], "value": None, "badge": None, "generic": False, "italic": None, "fill": None, "stroke": None, "anchors": [r["anchor"]], "quote": None, "order": None, "text_color": None, "species": None, "ack": None, "reason": None}
        edges.append({"id": "e%d" % (len(edges) + 1), "from": nodes[ents[0]]["id"], "to": nodes[ents[1]]["id"], "type": types[0] if types[0] != "precedes" or kind in ("route", "apparatus") else "activates", "label": "", "anchors": [r["anchor"]], "quote": None,
                      "dashed": True, "confidence": "inferred", "route": None, "color": None, "ack": None, "reason": None})
    if len(edges) < 2:
        return None, "no unambiguous two-entity relation sentence found"
    spec["nodes"] = list(nodes.values())
    spec["edges"] = edges
    spec["figure"]["draft"] = True
    spec["figure"]["title"] = "DRAFT (auto-extracted, unverified)"
    return spec, "%d unambiguous two-entity sentences (mention order = direction; dashed = unverified)" % len(edges)


# ------------------------------------------------------------------------------------------------ issues, acknowledgements
CHECK_GROUPS = [
    ("source_grounding", {"NODE_NO_SOURCE", "NODE_NOT_IN_SOURCE", "EDGE_NO_SOURCE", "EDGE_NOT_IN_SOURCE", "BAD_ANCHOR", "ITEM_NO_SOURCE", "ENTITY_NOT_IN_SOURCE", "QUOTE_NOT_VERBATIM", "TABLE_MISSING", "COLUMN_MISSING", "CLAIM_WEAK_SUPPORT",
                          "EDGE_ENDPOINTS_SPLIT", "NODE_BAD_GROUP", "EDGE_BAD_ENDPOINT", "GROUP_BAD_PARENT", "NO_NODES", "NO_PANELS", "PANEL_CHART_UNKNOWN"}),
    ("relation_type_and_direction", {"RELATION_TYPE_MISMATCH", "DIRECTION_CHECK", "RELATION_NOT_STATED", "UPSTREAM_BELOW", "LOCATION_CHECK", "STEP_NUMBERING", "STEP_ORDER", "STEP_BADGE", "STEP_VS_SOURCE_ORDER", "FLOW_ISOLATED", "FLOW_NO_START_OR_END",
                                    "INFLUENCE_AMBIGUOUS", "INFLUENCE_UNVERIFIED", "INFLUENCE_REVERSED", "INFLUENCE_NEGATED", "INFLUENCE_TENTATIVE", "INFLUENCE_NO_JOINT_CLAUSE", "STREAM_REVERSED", "STREAM_UNVERIFIED",
                                    "GENE_SYMBOL_CASE", "PROTEIN_ITALIC", "GENE_TO_GENE", "PART_OF_SAME_GROUP", "ORPHAN_NODE", "SELF_LOOP", "DUPLICATE_EDGE", "DUPLICATE_NODE"}),
    ("numbers_units_provenance", {"NUMBER_NOT_IN_SOURCE", "VALUE_NOT_IN_SOURCE", "CONDITION_UNIT_MISMATCH", "UNIT_NOT_IN_SOURCE", "UNIT_MISMATCH", "UNIT_MISSING", "UNIT_NOT_IN_TABLE", "ERROR_KIND_UNSTATED", "ERROR_KIND_NOT_IN_SOURCE"}),
    ("data_mapping_readback", {"DATA_MAP_MISMATCH", "MARK_COUNT", "MARK_MISSING", "AXIS_CLIPS_DATA", "BAR_NOT_ZERO_BASED", "LEGEND_MISMATCH", "DUPLICATE_CATEGORY", "EMPTY_VALUE", "VALUE_NOT_NUMERIC", "NO_DATA", "NO_Y", "LOG_NONPOSITIVE",
                               "ORDER_UNKNOWN_CATEGORY", "SCALE_SPAN", "TOO_MANY_SERIES"}),
    ("layout_and_text_fit", {"TEXT_OUTSIDE_CANVAS", "TEXT_OVERFLOWS_BOX", "TEXT_OVERLAP", "NODE_OVERLAP", "GROUPS_OVERLAP", "EDGE_THROUGH_NODE", "EDGE_CROSSINGS", "LONG_LABEL", "LABEL_CROWDED", "NODE_WITHOUT_BAND", "ITEM_LONG", "PANEL_TITLE_LONG",
                             "VALUE_WIDE", "AXIS_LABEL_LONG", "AUTO_HORIZONTAL"}),
    ("contrast_and_print_size", {"LOW_CONTRAST", "SMALL_TEXT_AT_PRINT_SIZE", "TIGHT_MARGIN"}),
    ("png_export", {"BLANK_EXPORT", "INK_AT_EDGE"}),
    ("pdf_export", {"PDF_TEXT_NOT_SELECTABLE", "PDF_FONTS_NOT_EMBEDDED", "PDF_FEW_VECTORS", "PDF_CHECK_FAILED"}),
    ("editable_svg", {"SVG_DUPLICATE_IDS", "SVG_NO_TEXT", "SVG_FEW_LAYERS", "SVG_INVALID"}),
    ("fonts", {"CJK_FONT_MISSING", "NO_FONT"}),
]


def item_ids_with_ack(spec):
    acks = {}
    for key in ("nodes", "edges", "groups"):
        for it in spec[key]:
            if it.get("ack"):
                acks[it["id"]] = it["ack"]
    return acks


def classify(issues, spec):
    acks = item_ids_with_ack(spec)
    for i in issues:
        w = i["where"].split()
        i["ack"] = None
        if i["level"] == "warn" and len(w) >= 2 and w[0] in ("node", "edge", "group") and w[1] in acks:
            i["ack"] = acks[w[1]]
    return issues


def print_issues(issues, limit_e=25, limit_w=15):
    errs = [i for i in issues if i["level"] == "error"]
    warns = [i for i in issues if i["level"] == "warn" and not i.get("ack")]
    acked = [i for i in issues if i.get("ack")]
    for i in errs[:limit_e]:
        P("  ERROR %-26s %s - %s" % (i["code"], i["where"], i["msg"]))
    if len(errs) > limit_e:
        P("  ... %d more errors" % (len(errs) - limit_e))
    for i in warns[:limit_w]:
        P("  warn  %-26s %s - %s" % (i["code"], i["where"], i["msg"]))
    if len(warns) > limit_w:
        P("  ... %d more warnings" % (len(warns) - limit_w))
    if acked:
        P("  (%d warning(s) acknowledged with `ack:`)" % len(acked))
    return len(errs), len(warns)


# ------------------------------------------------------------------------------------------------ build + records
def width_mm_of(spec, constraints):
    fig = spec["figure"]
    if fig.get("width_mm"):
        return float(fig["width_mm"])
    if constraints.get("width_mm"):
        return float(constraints["width_mm"])
    return 180.0


def apply_constraints(spec, constraints):
    fig = spec["figure"]
    for k in ("dpi", "min_font_pt"):
        if k in constraints and not fig.get(k):
            fig[k] = constraints[k]


def extra_exports(constraints, exp, out_dir, name="figure"):
    notes = []
    from PIL import Image
    fm = set(constraints.get("formats", []))
    out = {}
    if fm & {"tif", "tiff"} or constraints.get("cmyk"):
        im = Image.open(exp["png"]).convert("RGB")
        p = os.path.join(out_dir, name + ".tiff")
        im.save(p, dpi=(exp["dpi"], exp["dpi"]), compression="tiff_lzw")
        out["tiff"] = p
        if constraints.get("cmyk"):
            p2 = os.path.join(out_dir, name + "-cmyk.tiff")
            im.convert("CMYK").save(p2, dpi=(exp["dpi"], exp["dpi"]), compression="tiff_lzw")
            out["tiff_cmyk"] = p2
            notes.append("CMYK TIFF was converted from sRGB without an ICC profile (naive conversion): colours shift; ask the printer's profile if colour matters")
    if "eps" in fm:
        gs = shutil.which("gs")
        if gs:
            p = os.path.join(out_dir, name + ".eps")
            r = subprocess.run([gs, "-q", "-dNOPAUSE", "-dBATCH", "-dEPSCrop", "-sDEVICE=eps2write", "-sOutputFile=" + p, exp["pdf"]], capture_output=True, text=True, timeout=60)
            if r.returncode == 0 and os.path.exists(p):
                out["eps"] = p
            else:
                notes.append("EPS was requested but ghostscript failed: the vector PDF/SVG is delivered instead")
        else:
            notes.append("EPS was requested but ghostscript is not installed: the vector PDF/SVG is delivered instead (convert with Inkscape or `gs -sDEVICE=eps2write`)")
    return out, notes


def do_build(a, final=False, label=None, messages=None, reasons=None, quiet=False):
    inp, w, out = dirs(a)
    conf = skill_conf()
    state = load_state(w)
    idx, info, notes = build_index(a)
    case, wo, task = None, None, ""
    _, case, wo, task = read_task_files(inp)
    constraints = extract_constraints(case, wo, task)
    spec = load_spec(w, state.get("kind"))
    apply_constraints(spec, constraints)
    res = FB.build_scene(spec, idx, spec["figure"].get("kind") or state.get("kind") or conf.get("default_kind"))
    issues = list(res["issues"])
    sc = res["scene"]
    if sc is None:
        classify(issues, spec)
        write_result(a, spec, idx, res, None, None, issues, {}, notes, constraints, case, state, final, [])
        if not quiet:
            P("no figure could be built yet.")
            print_issues(issues)
        return res, issues
    issues += FB.scene_checks(sc)
    print_width = width_mm_of(spec, constraints) if spec["figure"].get("kind") in ("pathway", "apparatus", "route", "flow") else None
    exp = FB.export_all(sc, spec, out, width_mm=print_width)
    ex_issues, facts = FB.export_checks(sc, spec, exp, width_mm_of(spec, constraints))
    issues += ex_issues
    more, more_notes = extra_exports(constraints, exp, out)
    exp["extra"] = more
    det = FB.deterministic(spec, idx, conf.get("default_kind"), exp["svg"], width_mm=print_width)
    facts["deterministic_rebuild"] = det
    classify(issues, spec)
    dm = FB.write_datamap(out, res.get("datamap") or {})
    exp["datamap"] = dm
    vid = None
    data_hashes = {os.path.basename(p): FB.sha(p)[:16] for p in info["tables"]}
    if label is None and final:
        vs = list_versions(w)
        last = jload(os.path.join(vdir(w), vs[-1] + ".json")) if vs else None
        if last is not None and (last.get("data") or {}) != data_hashes and data_hashes:
            changed = sorted(k for k in data_hashes if (last.get("data") or {}).get(k) != data_hashes[k])
            label, messages = "data update", ["data file(s) changed since the last version: %s: the same spec was redrawn" % ", ".join(changed)]
    if label is not None:
        vid = snapshot(w, spec, sc, messages or [], reasons or [], label, data_hashes)
    write_result(a, spec, idx, res, sc, exp, issues, facts, notes + more_notes, constraints, case, state, final, more_notes)
    exp.pop("image", None)
    jsave(os.path.join(w, "last_build.json"), {"issues": issues, "facts": facts, "mode": res["mode"], "version": vid, "t": now()})
    if not quiet:
        nq = len([i for i in issues if i["code"] == "QUARANTINED"])
        P("figure built [%s]: canvas %dx%d | %d nodes, %d edges, %d groups, %d charts, %d panels%s%s" % (res["mode"], sc.w, sc.h, len(spec["nodes"]), len(spec["edges"]), len(spec["groups"]), len(spec["charts"]), len(spec["panels"]),
                                                                                                        (" | %d NOT drawn (failed verification)" % nq) if nq else "", (" | saved as " + vid) if vid else ""))
        ne, nw = print_issues(issues)
        P("  -> %d error(s), %d open warning(s).  files in %s" % (ne, nw, out))
    return res, issues


def compliance(issues, facts, spec, exp, res, edit_present):
    checks = []
    for name, codes in CHECK_GROUPS:
        errs = [i for i in issues if i["code"] in codes and i["level"] == "error"]
        warns = [i for i in issues if i["code"] in codes and i["level"] == "warn" and not i.get("ack")]
        st = "fail" if errs else ("warn" if warns else "pass")
        detail = "; ".join("%s: %s" % (i["code"], i["msg"][:110]) for i in (errs + warns)[:3]) or "no problem found"
        checks.append({"check": name, "status": st, "detail": detail})
    n_leg = len((res.get("info") or {}).get("legend_items") or [])
    n_leg += sum(len((c.get("info") or {}).get("legend") or []) for c in (res.get("charts") or {}).values())
    multi = [cid for cid, c in (res.get("charts") or {}).items() if len((c.get("info") or {}).get("legend") or []) == 0 and len(set(m.get("series") for m in c.get("datamap", []))) > 1]
    need = res["mode"] == "draw" or bool(multi)
    checks.append({"check": "legend_present", "status": "pass" if (n_leg or not need) else "warn", "detail": "%d legend item(s), built from what is drawn%s" % (n_leg, ("; multi-series chart(s) without legend: " + ", ".join(multi)) if multi else "")})
    if facts.get("deterministic_rebuild") is not None:
        checks.append({"check": "deterministic_rebuild", "status": "pass" if facts["deterministic_rebuild"] else "warn", "detail": "rebuilding from the saved spec gives the identical SVG" if facts["deterministic_rebuild"] else "rebuild differs from the saved SVG"})
    checks.append({"check": "edit_record_present", "status": "pass" if edit_present else "warn", "detail": "edit_record.json / .md list every version with its element-level diff"})
    if facts.get("png"):
        p = facts["png"]
        checks.append({"check": "png_facts", "status": "pass", "detail": "%s px at %s dpi, ink %.1f%%, min text %s pt at print width" % (p["size_px"], exp.get("dpi") if exp else "?", 100 * p["ink_fraction"], p.get("min_text_pt_at_print"))})
    if facts.get("pdf"):
        p = facts["pdf"]
        checks.append({"check": "pdf_facts", "status": "pass", "detail": "%d page, %s pt, fonts embedded: %s, %d/%d labels selectable" % (p["pages"], p["size_pt"], ", ".join(p["fonts"].get("embedded_font_files") or ["none"]), p["labels"] - p["labels_not_found_as_text"], p["labels"])})
    return checks


def write_edit_record(w, out):
    vs = list_versions(w)
    rec = []
    prev = None
    for v in vs:
        d = jload(os.path.join(vdir(w), v + ".json"))
        dif = FB.diff_index(prev["scene_index"], d["scene_index"]) if prev else None
        rec.append({"version": v, "t": d["t"], "elapsed_s": d.get("elapsed_s"), "label": d.get("label"), "messages": d.get("messages"), "reasons": d.get("reasons"),
                    "diff_vs_previous": ({k: (x if not isinstance(x, list) else x[:30]) for k, x in dif.items()} | {"n_added": len(dif["added"]), "n_removed": len(dif["removed"]), "n_changed": len(dif["changed"])}) if dif else None,
                    "data": d.get("data")})
        prev = d
    jsave(os.path.join(out, "edit_record.json"), rec)
    with open(os.path.join(out, "edit_record.md"), "w", encoding="utf-8") as fh:
        fh.write("# Edit record (source-preserving)\n\nThe editable source is `figure.source.json` (the spec) and `figure.svg`. Every submission of blocks is one version; the diff lists element ids "
                 "that were added / removed / changed, everything else is unchanged (same geometry, same text, same source anchors).\n\n")
        for r in rec:
            fh.write("## %s  (%s, +%ss)  %s\n" % (r["version"], r["t"], r["elapsed_s"], r.get("label") or ""))
            for m in r["messages"] or []:
                fh.write("- %s\n" % m)
            for who, why in r["reasons"] or []:
                fh.write("- reason for %s: %s\n" % (who, why))
            d = r["diff_vs_previous"]
            if d:
                fh.write("- element diff: %d added, %d removed, %d changed, %d unchanged (%.0f%% preserved)\n" % (d["n_added"], d["n_removed"], d["n_changed"], d["unchanged"], 100 * d["preserved_fraction"]))
                for k in ("changed", "removed", "added"):
                    if d[k]:
                        fh.write("  - %s: %s%s\n" % (k, ", ".join(d[k][:12]), " ..." if d["n_" + k] > 12 else ""))
            if r.get("data"):
                fh.write("- data files: %s\n" % ", ".join("%s@%s" % kv for kv in r["data"].items()))
            fh.write("\n")
    return rec


def write_source_map(out, rows):
    jsave(os.path.join(out, "source_map.json"), rows)
    with open(os.path.join(out, "source_map.md"), "w", encoding="utf-8") as fh:
        fh.write("# Source map\n\nEvery drawn entity, relation, mark and claim with the source text it was drawn from.\n\n")
        for r in rows:
            head = "%s %s" % (r["type"], r.get("id") or r.get("text", "")[:40])
            if r["type"] == "node":
                head += "  [%s] '%s'" % (r["kind"], r["label"])
            elif r["type"] == "edge":
                head += "  %s -%s-> %s" % (r["from"], r["relation"], r["to"])
            if r.get("rendered") is False:
                head += " (omitted from figure)"
            if r["type"] == "mark":
                head += "  %s / %s = %s %s%s" % (r.get("series"), r.get("category"), r.get("value"), r.get("unit") or "", (" +- " + str(r["error"]) + " (" + str(r.get("error_kind")) + ")") if r.get("error") else "")
            fh.write("- **%s**%s\n" % (head, "  FLAGS: " + ", ".join(r["flags"]) if r.get("flags") else ""))
            for s in r.get("sources") or []:
                fh.write("  - `%s` (p.%s): %s\n" % (s["anchor"], s.get("page"), s.get("text", "(anchor not found)")))
            if not r.get("sources") and r.get("anchors"):
                fh.write("  - cells: %s\n" % " ".join(r["anchors"]))
            if r.get("generic"):
                fh.write("  - generic label (author's own wording, not from a source)\n")
            if r.get("ack"):
                fh.write("  - acknowledged: %s\n" % r["ack"])


def write_result(a, spec, idx, res, sc, exp, issues, facts, notes, constraints, case, state, final, more_notes):
    inp, w, out = dirs(a)
    os.makedirs(out, exist_ok=True)
    rows = FB.source_map(spec, idx, res, issues) if sc is not None else []
    if sc is not None:
        write_source_map(out, rows)
    rec = write_edit_record(w, out)
    checks = compliance(issues, facts, spec, exp, res, bool(rec)) if sc is not None else []
    exceptions = []
    for i in issues:
        if i["level"] == "error":
            exceptions.append("[%s] %s: %s" % (i["code"], i["where"], i["msg"]))
    for i in issues:
        if i["level"] == "warn" and not i.get("ack"):
            exceptions.append("[warn %s] %s: %s" % (i["code"], i["where"], i["msg"]))
    gen = [n["id"] for n in spec["nodes"] if n.get("generic")]
    if gen:
        exceptions.append("[generic labels] nodes %s are the author's own wording, not found in a source" % ", ".join(gen))
    comp = [m["element"] for dm in (res.get("datamap") or {}).values() for m in dm if m.get("computed")]
    if comp:
        exceptions.append("[computed] %d mark(s) show a mean computed from duplicate rows (rows listed in datamap.csv), not a value quoted from the table" % len(comp))
    if spec["figure"].get("draft"):
        exceptions.append("[draft] the figure was built automatically from the sources (unambiguous sentences / first data table) and has NOT been reviewed: relations, types and directions are unverified")
    for n in notes:
        exceptions.append("[input] " + str(n))
    for n in more_notes or []:
        exceptions.append("[export] " + n)
    has_src = bool(idx.ev["units"] or idx.tables)
    errs = [i for i in issues if i["level"] == "error"]
    if sc is None:
        status = "cannot_determine" if not has_src else "failed"
    elif not has_src:
        status = "cannot_determine"
    elif errs or spec["figure"].get("draft"):
        status = "partial"
    elif any(c["status"] == "fail" for c in checks):
        status = "partial"
    else:
        status = "success"
    case_id = (case or {}).get("case_id") or (case or {}).get("id") or "unknown"
    ent = [{"id": n["id"], "label": T.plain(n["label"]), "kind": n["kind"], "group": n.get("group"), "sources": n["anchors"]} for n in spec["nodes"]]
    rel = [{"id": e["id"], "from": e["from"], "to": e["to"], "type": e["type"], "confidence": e.get("confidence"), "sources": e["anchors"]} for e in spec["edges"]]
    if res.get("mode") == "draw":
        layout = res.get("layout") or {}
        for entries, name in ((ent, "nodes"), (rel, "edges")):
            for entry in entries:
                entry["rendered"] = entry["id"] in layout.get(name, {})
    svg = exp["svg"] if exp else None
    values = {
        "case_id": case_id,
        "status": status,
        "editable_source": {"svg": svg, "spec": exp["source"] if exp else None, "format": "layered SVG (named layers, text as <text>, ids and data-src on every entity) + JSON spec that rebuilds it (figctl.py make)", "layers": (facts.get("svg") or {}).get("layers"),
                            "sha256": FB.sha(svg) if svg else None, "edit_record": os.path.join(out, "edit_record.md")},
        "export_artifact": {"png": exp["png"] if exp else None, "pdf": exp["pdf"] if exp else None, "svg": svg, "extra": (exp or {}).get("extra"), "dpi": exp["dpi"] if exp else None, "png_size_px": exp["png_size"] if exp else None,
                            "print_width_mm": width_mm_of(spec, constraints), "colour_space": "sRGB (RGB)", "fonts_embedded_in_pdf": ((exp or {}).get("pdf_fonts") or {}).get("embedded_font_files"), "min_text_pt_at_print_width": (facts.get("png") or {}).get("min_text_pt_at_print"),
                            "rendered": bool(exp)},
        "content_map": {"file": os.path.join(out, "source_map.json"), "markdown": os.path.join(out, "source_map.md"), "datamap": (exp or {}).get("datamap"), "entities": ent, "relations": rel, "charts": [c["id"] for c in spec["charts"]], "panels": [p["id"] for p in spec["panels"]],
                        "figure_kind": spec["figure"].get("kind"), "mode": res.get("mode")},
        "compliance_checks": checks,
        "exceptions": exceptions,
    }
    if spec["figure"].get("kind") in ("apparatus", "route", "flow"):
        register = os.path.join(out, "stream_register.csv")
        rendered = ((res.get("layout") or {}).get("edges") or {})
        labels = {n["id"]: T.plain(n["label"]) for n in spec["nodes"]}
        with open(register, "w", newline="", encoding="utf-8") as fh:
            writer = csv.writer(fh)
            writer.writerow(("svg_id", "from_device", "to_device", "medium", "source_anchors"))
            for e in spec["edges"]:
                if e["type"] in ("material_flow", "signal_flow", "energy_flow") and e["id"] in rendered:
                    writer.writerow(("edge-" + e["id"], labels[e["from"]], labels[e["to"]], e["type"], " ".join(e["anchors"])))
        values["content_map"]["stream_register"] = register
        # Retain the original register schema and link source port names to the actual drawn endpoints separately.
        interfaces = os.path.join(out, "connection_ports.csv")
        with open(interfaces, "w", encoding="utf-8", newline="") as fh:
            writer = csv.writer(fh)
            writer.writerow(("edge_id", "endpoint", "device_id", "source_port", "drawing_side", "svg_x", "svg_y", "anchors"))
            for edge in spec["edges"]:
                path = rendered.get(edge["id"])
                if not path:
                    continue
                for end, side, pt in zip(("from", "to"), path["sides"], (path["pts"][0], path["pts"][-1])):
                    writer.writerow(("edge-" + edge["id"], end, edge[end], edge.get(end + "_port") or "",
                                     {"l": "left", "r": "right", "t": "top", "b": "bottom"}[side],
                                     round(pt[0], 3), round(pt[1], 3), " ".join(edge["anchors"])))
        values["content_map"]["connection_ports"] = interfaces
    result, unfilled = FB.contract_result(case, values)
    status = result["status"]
    result["_meta"] = {"tool": skill_conf().get("name"), "unfilled_fields": unfilled, "edit_record": os.path.join(out, "edit_record.json"), "source_map": os.path.join(out, "source_map.json"), "issues": os.path.join(out, "issues.json"),
                       "generated_at": now(), "elapsed_s": state.get("elapsed_s"), "final": bool(final), "constraints": constraints, "facts": facts}
    jsave(os.path.join(out, "result.json"), result)
    jsave(os.path.join(out, "issues.json"), issues)
    with open(os.path.join(out, "change_log.md"), "w", encoding="utf-8") as fh:
        fh.write("# Change log\n\nEvery spec submission, edit, build of this run (UTC).\n\n")
        for h in load_state(w)["history"]:
            fh.write("- %s  %s\n" % (h["t"], h["what"]))
        fh.write("\nstatus: %s | mode: %s\n" % (status, res.get("mode")))
    return result


# ------------------------------------------------------------------------------------------------ commands
def describe_sources(idx, info, notes, inp):
    ev = idx.ev
    if ev["units"] and info["pdfs"]:
        P("\nPDF: %s | %s pages | %d text units | title: %s" % (os.path.basename(max(info["pdfs"], key=os.path.getsize)), ev.get("pages"), len(ev["units"]), (ev.get("title") or "")[:90]))
        P("sections:")
        for s in ev["sections"][:30]:
            P("  %-9s %-44s units %-3d p.%s  [%s]" % (s["id"], (s["title"] or "")[:44], len(s["units"]), ",".join(str(x) for x in (s.get("pages") or [])[:3]), s.get("role")))
        if ev["figures"]:
            P("figures:")
            for f in ev["figures"]:
                P("  %-7s p.%-3s [%s] %s" % (f["id"], f["page"], f.get("kind_hint"), (f["caption"] or "")[:100]))
        if ev["tables"]:
            P("tables:")
            for t in ev["tables"]:
                P("  %-7s p.%-3s %s" % (t["id"], t["page"], (t["caption"] or "")[:100]))
    elif ev["units"]:
        P("\ntext sources: %s" % ", ".join(idx.texts) if idx.texts else "")
        for u in ev["units"][:40]:
            P("  %s  %s" % (u["id"], u["text"][:110].replace("\n", " ")))
    for name, t in idx.tables.items():
        P("\ndata table D:%s  (%s)  %d rows" % (name, t["file"], len(t["rows"])))
        for h, rh in zip(t["header"], t["raw_header"]):
            ex = [r[t["header"].index(h)] for r in t["rows"][:4]]
            P("   column %-20s unit %-8s e.g. %s" % (h, t["units"].get(h) or "-", ", ".join(ex)))
    for sv in info["svgs"]:
        try:
            t = svgedit.load_edit_svg(sv)
        except (OSError, ValueError) as exc:
            P("\nSVG input: %s (unreadable: %s)" % (os.path.relpath(sv, inp), exc))
            continue
        P("\nSVG input: %s %s" % (os.path.relpath(sv, inp), json.dumps(svgedit.stats(t))))
    for n in notes:
        P("note: " + str(n))


def requested_svg(paths, wo, task, inp):
    """Select the named original before considering prose or a sole SVG."""
    supplied = wo.get("source_svg") if isinstance(wo, dict) else None
    if supplied is not None:
        if not isinstance(supplied, str) or not supplied.strip():
            raise ValueError("workorder.source_svg must be an input-relative SVG path")
        name = os.path.normpath(supplied.strip().replace("\\", "/"))
        if os.path.isabs(name) or name == ".." or name.startswith(".." + os.sep):
            raise ValueError("workorder.source_svg must stay inside the input directory: " + supplied)
        matches = [p for p in paths if os.path.relpath(p, inp) == name]
        if not matches and "/" not in supplied and "\\" not in supplied:
            matches = [p for p in paths if os.path.basename(p) == name]
        if len(matches) == 1:
            return matches[0]
        raise ValueError("workorder.source_svg is missing or ambiguous: " + supplied)
    request = json.dumps(wo or {}, ensure_ascii=False).replace("\\\\", "/").casefold()
    def mentioned(name, text):
        return re.search(r"(?<![\w-])" + re.escape(name.casefold()) + r"(?![\w-]|\.[\w])", text)

    for text in (request, (task or "").replace("\\", "/").casefold()):
        exact_paths = [p for p in paths if os.path.dirname(os.path.relpath(p, inp))
                       and mentioned(os.path.relpath(p, inp).replace(os.sep, "/"), text)]
        if exact_paths:
            return exact_paths[0] if len(exact_paths) == 1 else None
        hits = [p for p in paths if mentioned(os.path.basename(p), text)]
        if len(hits) == 1:
            return hits[0]
    return paths[0] if len(paths) == 1 else None


def wants_svg_edit(wo, task, allow_prose=True):
    explicit = r"\b(?:edit|editing|modify|modify existing|revise|update|recolor|relabel|replace)\b|修改|改色|替换|重标|编辑(?!性)"
    def match(text):
        # A request for an editable deliverable does not ask to edit a supplied original.
        return re.search(explicit, text.replace("可编辑", ""), re.I) is not None
    if isinstance(wo, dict):
        for key in ("mode", "request_mode", "operation", "task_mode"):
            mode = str(wo.get(key, "")).replace("_", " ").lower()
            if match(mode):
                return True
            if mode in ("build", "create", "generate", "draw", "new", "生成", "新建"):
                return False
        if "source_svg" in wo:
            return True
    return allow_prose and match((task or "") + " " + json.dumps(wo or {}, ensure_ascii=False))


def cmd_prepare(a):
    inp, w, out = dirs(a)
    conf = skill_conf()
    st = load_state(w)
    info, case, wo, task = read_task_files(inp)
    P("== TASK ==")
    if task:
        P(task[:1800] + ("\n...[%d more chars in %s]" % (len(task) - 1800, "task.md") if len(task) > 1800 else ""))
    if wo is not None:
        P("\nWORKORDER (raw; it wins over everything here):\n" + json.dumps(wo, ensure_ascii=False)[:2500])
    if case is not None:
        P("\ncase.json:\n" + json.dumps(case, ensure_ascii=False)[:1500])
    for f in info["files"]:
        if os.path.basename(f) == "material.json":
            P("\nmaterial.json (raw; a list of records in it is also available as a data table D:material):\n" + open(os.path.join(inp, f), encoding="utf-8", errors="replace").read()[:1800])
    kind, why = detect_kind(case, wo, task, conf)
    constraints = extract_constraints(case, wo, task)
    st["kind"], st["constraints"] = kind, constraints
    P("\nKIND: %s (%s).  change with: figctl mode kind=<schematic|pathway|apparatus|route|chart|abstract>" % (kind, why))
    P("export constraints found: %s" % (json.dumps(constraints, ensure_ascii=False) if constraints else "none (defaults: 300 dpi PNG, vector PDF + SVG, 180 mm print width, min 6 pt)"))
    t0 = time.time()
    idx, info, notes = build_index(a, refresh_pdf=True)
    P("(sources indexed in %.0fs)" % (time.time() - t0))
    describe_sources(idx, info, notes, inp)
    source_arg = getattr(a, "source_svg", None)
    mode = "edit" if source_arg or wants_svg_edit(wo, task, allow_prose=bool(info["svgs"])) else "build"
    src = None
    if source_arg:
        requested = os.path.abspath(os.path.join(inp, a.source_svg))
        if requested not in [os.path.abspath(p) for p in info["svgs"]]:
            P("The selected --source-svg was not found among the input SVGs.")
            return 2
        src = requested
    else:
        try:
            src = requested_svg(info["svgs"], wo, task, inp)
        except ValueError as exc:
            if mode == "edit":
                P(str(exc))
                return 2
        if mode == "edit" and src is None:
            P("No unique input SVG. Set source_svg in the workorder or use prepare --source-svg with an input-relative path.")
            return 2
    if src:
        try:
            svgedit.load_edit_svg(src)
        except (OSError, ValueError) as exc:
            P("The selected original %s is unreadable: %s" % (os.path.relpath(src, inp), exc))
            if mode == "edit":
                return 2
            src = None
    st["mode"] = mode
    st["edit_source_svg"] = os.path.relpath(src, inp) if src else None
    save_state(w, st)
    if src:
        os.makedirs(os.path.join(w, "edit"), exist_ok=True)
        original = os.path.join(w, "edit", "source.svg")
        changed = not os.path.isfile(original) or FB.sha(original) != FB.sha(src)
        if changed:
            st["edit_version"] = "v000"
            st.pop("edit_last_event", None)
            save_state(w, st)
        if changed and os.path.isfile(original):
            import tempfile
            archive = tempfile.mkdtemp(prefix="previous-svg-", dir=w)
            os.rename(os.path.dirname(original), os.path.join(archive, "edit"))
            os.makedirs(os.path.dirname(original))
        shutil.copy(src, original)
        if changed or not os.path.exists(os.path.join(w, "edit", "current.svg")):
            shutil.copy(src, os.path.join(w, "edit", "current.svg"))
        P("\nAn SVG came with the task: it is the SOURCE. Edit it in place with `figctl inventory` + `figctl edit` (never redraw it); `figctl mode build` switches to drawing a new figure.")
        if mode == "edit":
            P("MODE: edit")
    if mode == "build":
        show_domain_hints(idx, kind, 8)
        rows = fsrc.relation_candidates(idx, limit=30)
        if rows and kind != "chart":
            P("\nRELATION CANDIDATES (cue sentences; entities are guesses; YOU decide type and direction; passive = the first-named entity may be the target):")
            for r in rows[:25]:
                P("  %-9s %-28s %s%s | %s" % (r["anchor"], ",".join(r["types"]), "PASSIVE " if r["passive"] else "", ", ".join(r["entities"][:5]), r["text"][:90]))
        spec, how = autodraft(idx, kind, kind)
        if spec is not None and not os.path.exists(spec_path(w)):
            save_spec(w, spec)
            P("\nAUTO-DRAFT: %s -> saved and delivered now so that something exists; it is flagged DRAFT / partial until you replace it with `spec` blocks." % how)
            log(w, "prepare: auto-draft (%s)" % how)
            do_build(a, final=False, label="auto-draft", messages=["auto-draft: " + how], quiet=True)
        elif spec is None:
            log(w, "prepare: no auto-draft (%s)" % how)
            P("\n(no auto-draft: %s)" % how)
            sp = load_spec(w, kind)
            save_spec(w, sp)
            do_build(a, final=False, quiet=True)
        P("\nNEXT: read what matters (`figctl read E012 fig:2 D:table`), then submit the figure as blocks:  figctl spec <<'EOF' ... EOF   (see SKILL.md: block format).  Then `figctl make`.")
    else:
        make_edit(a, quiet=True)
        ready = jload(os.path.join(out, "result.json"), {}) or {}
        P("\nCurrent SVG and export status are recorded in result.json (%s)." % ready.get("status", "unknown"))
        P("\nNEXT: `figctl inventory` to list elements, then `figctl edit <<'EOF'` with `=== edit` blocks, then `figctl make`.")
    log(w, "prepare (kind %s, mode %s)" % (kind, mode))
    P(elapsed_note(w))
    return 0


def cmd_read(a):
    inp, w, out = dirs(a)
    idx, info, notes = build_index(a)
    if not a.anchors:
        P("sections:")
        for s in idx.ev["sections"][:40]:
            P("  %-9s %s (%d units)" % (s["id"], (s["title"] or "")[:60], len(s["units"])))
        for f in idx.ev["figures"]:
            P("  %-7s %s" % (f["id"], (f["caption"] or "")[:100]))
        for t in idx.ev["tables"]:
            P("  %-7s %s" % (t["id"], (t["caption"] or "")[:100]))
        for n, t in idx.tables.items():
            P("  D:%-18s %d rows: %s" % (n, len(t["rows"]), " | ".join(t["raw_header"])))
        return 0
    for an in a.anchors:
        an = an.lstrip("@")
        m = re.match(r"^E(\d+)-E?(\d+)$", an)
        if m:
            for k in range(int(m.group(1)), int(m.group(2)) + 1):
                r = idx.resolve("E%03d" % k)
                if r:
                    P("--- E%03d (p.%s)\n%s" % (k, r.get("page"), r["text"]))
            continue
        r = idx.resolve(an)
        if not r:
            P("--- %s: NOT FOUND" % an)
            continue
        if r["kind"] == "text" and "." not in an:
            u = idx.ix.units[an]
            P("--- %s (p.%s)" % (an, r.get("page")))
            for k, s in enumerate(u["sentences"], 1):
                P("  [%s.%d] %s" % (an, k, s))
        else:
            P("--- %s (%s%s)\n%s" % (an, r["kind"], (", p." + str(r["page"])) if r.get("page") else "", r["text"][:3000]))
    return 0


def cmd_cites(a):
    """sentences that mention a figure / table / term: `cites 3` or `cites fig:3` or `cites "Table 2"` or `cites Wnx7`"""
    inp, w, out = dirs(a)
    idx, info, notes = build_index(a)
    q = a.query.strip()
    m = re.match(r"^(?:fig(?:ure)?:?\s*|table:?\s*|tab:?\s*)?(S?\d+[A-Za-z]?)$", q, re.I)
    if m:
        n = m.group(1)
        kind = "tab" if re.match(r"^(table|tab)", q, re.I) else "fig"
        rx = re.compile(r"(?:\b(?:Fig(?:ure)?s?\.?)\s*|图\s*)%s(?![0-9])" % re.escape(n), re.I) if kind == "fig" else re.compile(r"(?:\bTable\s*|表\s*)%s(?![0-9])" % re.escape(n), re.I)
        cap = idx.resolve("%s:%s" % (kind, n))
        if cap:
            P("--- %s:%s caption (p.%s)\n%s\n" % (kind, n, cap.get("page"), cap["text"][:700]))
    else:
        rx = re.compile(re.escape(q), re.I)
    k = 0
    for u in idx.ev["units"]:
        for j, sent in enumerate(u["sentences"], 1):
            if rx.search(sent):
                k += 1
                P("%-9s p.%-3s %s" % ("%s.%d" % (u["id"], j), u["page"], sent[:300]))
    P("%d sentence(s) mention %s" % (k, q))
    return 0


def show_domain_hints(index, kind, limit):
    hints = list(domain_evidence.review_hints(index, kind, limit))
    if hints:
        P("\nEvidence to review (select endpoints and confirm in context):")
        for anchor, flags, sentence in hints:
            P("  @%-9s [%s] %s" % (anchor, flags, sentence[:200]))


def cmd_rels(a):
    inp, w, out = dirs(a)
    idx, info, notes = build_index(a)
    show_domain_hints(idx, skill_conf().get("default_kind"), int(a.limit))
    rows = fsrc.relation_candidates(idx, limit=int(a.limit))
    for r in rows:
        P("%-9s %-28s %s%s | %s" % (r["anchor"], ",".join(r["types"]), "PASSIVE " if r["passive"] else "", ", ".join(r["entities"][:5]), r["text"]))
    P("%d candidate sentence(s). Cues are a help, not a reading: check type and direction in the sentence." % len(rows))
    return 0


def cmd_spec(a):
    inp, w, out = dirs(a)
    st = load_state(w)
    text = sys.stdin.read()
    blocks = fspec.parse_blocks(text)
    if not blocks:
        P("no `=== kind id` blocks found on stdin. Blocks: figure | group | node | edge | legend | chart | panel | drop (see SKILL.md)")
        return 1
    spec = load_spec(w, st.get("kind"))
    if spec["figure"].get("draft") and any(b["kind"] in ("node", "edge", "chart", "panel", "group", "graph") for b in blocks) and not getattr(a, "keep_draft", False):
        spec = fspec.new_spec()
        spec["figure"]["kind"] = st.get("kind") or skill_conf().get("default_kind")
        P("(the auto-draft is replaced by your blocks)")
    try:
        msgs = fspec.merge(spec, blocks)
    except ValueError as err:
        P("Spec was not saved: %s" % err)
        return 1
    reasons = []
    for b in blocks:
        f = dict(b["fields"])
        if b["kind"] in ("node", "edge", "group") and f.get("reason"):
            reasons.append([b["id"], f["reason"]])
    save_spec(w, spec)
    log(w, "spec: " + "; ".join(msgs)[:300])
    for m in msgs[:30]:
        P("  " + m)
    if len(msgs) > 30:
        P("  ... %d more" % (len(msgs) - 30))
    do_build(a, final=False, label=a.label or "spec", messages=msgs, reasons=reasons)
    P(elapsed_note(w))
    return 0


def cmd_check(a):
    _, w, _ = dirs(a)
    if load_state(w).get("mode") == "edit":
        return make_edit(a)
    do_build(a, final=False)
    return 0


def cmd_make(a):
    inp, w, out = dirs(a)
    st = load_state(w)
    if st.get("mode") == "edit":
        return make_edit(a)
    if getattr(a, "regions", None):
        P("--regions applies to an existing SVG in edit mode")
        return 2
    do_build(a, final=True, label=None)
    res_json = jload(os.path.join(out, "result.json"))
    log(w, "make: status %s" % (res_json or {}).get("status"))
    P("\nresult.json status: %s" % (res_json or {}).get("status"))
    for c in (res_json or {}).get("compliance_checks", []):
        P("  [%s] %s: %s" % (c["status"], c["check"], c["detail"][:150]))
    ex = (res_json or {}).get("exceptions", [])
    if ex:
        P("exceptions (%d):" % len(ex))
        for e in ex[:20]:
            P("  - " + e[:220])
    P(elapsed_note(w))
    return 0


def cmd_mode(a):
    inp, w, out = dirs(a)
    st = load_state(w)
    for kv in a.settings:
        if "=" in kv:
            k, v = kv.split("=", 1)
            if k == "kind":
                st["kind"] = v
                sp = load_spec(w)
                sp["figure"]["kind"] = v
                save_spec(w, sp)
        elif kv in ("edit", "build"):
            st["mode"] = kv
    save_state(w, st)
    P("mode=%s kind=%s" % (st.get("mode"), st.get("kind")))
    return 0


def cmd_status(a):
    inp, w, out = dirs(a)
    st = load_state(w)
    spec = load_spec(w, st.get("kind"))
    P("mode %s | kind %s | %d nodes, %d edges, %d groups, %d charts, %d panels | versions %d" % (st.get("mode"), st.get("kind"), len(spec["nodes"]), len(spec["edges"]), len(spec["groups"]), len(spec["charts"]), len(spec["panels"]), len(list_versions(w))))
    lb = jload(os.path.join(w, "last_build.json"))
    if lb:
        e = [i for i in lb["issues"] if i["level"] == "error"]
        wn = [i for i in lb["issues"] if i["level"] == "warn" and not i.get("ack")]
        P("last build %s: %d errors, %d open warnings" % (lb["t"], len(e), len(wn)))
        for i in e[:8]:
            P("  ERROR %s %s - %s" % (i["code"], i["where"], i["msg"][:140]))
    r = jload(os.path.join(out, "result.json"))
    P("result.json: %s" % ((r or {}).get("status") or "not written"))
    P(elapsed_note(w))
    return 0


def svg_versions(w):
    """Get the original and saved SVG editions in numeric order."""
    folder = Path(w) / "edit"
    paths = sorted(folder.glob("v*.svg"), key=lambda file: file.name)
    numbered = {file.stem: file for file in paths
                if re.fullmatch(r"v[0-9]{3,}", file.stem) and file.stem != "v000"}
    return {"v000": folder / "source.svg",
            **dict(sorted(numbered.items(), key=lambda row: int(row[0][1:])))}


def active_svg_edits(records, version):
    """Walk the ancestry of the delivered SVG, including older linear histories."""
    by_version, previous = {}, "v000"
    for item in records:
        name = item["version"]
        if name != "v000" and re.fullmatch(r"v[0-9]{3,}", name):
            by_version[name] = (item.get("parent", previous), item)
            previous = name
    path = []
    while version in by_version and len(path) < len(by_version):
        version, item = by_version[version]
        path.append(item)
    return path[::-1]


def cmd_versions(a):
    inp, w, out = dirs(a)
    state = load_state(w)
    if state.get("mode") == "edit":
        paths = svg_versions(w)
        active = state.get("edit_version", next(reversed(paths)))
        for name, path in paths.items():
            if path.is_file():
                P("%s  %s%s" % (name, FB.sha(path)[:12], "  current" if name == active else ""))
        return 0
    for v in list_versions(w):
        d = jload(os.path.join(vdir(w), v + ".json"))
        P("%s  %s  %s  %s" % (v, d["t"], d.get("label") or "", "; ".join(d.get("messages") or [])[:100]))
    return 0


def cmd_diff(a):
    inp, w, out = dirs(a)
    state = load_state(w)
    if state.get("mode") == "edit":
        paths = svg_versions(w)
        current = state.get("edit_version", next(reversed(paths)))
        v1, v2 = a.frm or "v000", a.to or current
        if v1 not in paths or v2 not in paths:
            P("Unknown SVG version. Run versions to list the available editions.")
            return 1
        d = svgedit.diff(svgedit.load_edit_svg(paths[v1]), svgedit.load_edit_svg(paths[v2]))
        P("%s -> %s: %d added, %d removed, %d changed, %d unchanged" %
          (v1, v2, len(d["added"]), len(d["removed"]), len(d["changed"]), d["unchanged"]))
        for kind in ("added", "removed", "changed"):
            if d[kind]:
                P("  %s: %s" % (kind, ", ".join(d[kind][:25])))
        return 0
    vs = list_versions(w)
    if len(vs) < 2:
        P("need at least two versions")
        return 1
    v1, v2 = (a.frm or vs[-2]), (a.to or vs[-1])
    d1, d2 = jload(os.path.join(vdir(w), v1 + ".json")), jload(os.path.join(vdir(w), v2 + ".json"))
    d = FB.diff_index(d1["scene_index"], d2["scene_index"])
    P("%s -> %s: %d added, %d removed, %d changed, %d unchanged (%.0f%% preserved)" % (v1, v2, len(d["added"]), len(d["removed"]), len(d["changed"]), d["unchanged"], 100 * d["preserved_fraction"]))
    for k in ("changed", "removed", "added"):
        if d[k]:
            P("  %s: %s" % (k, ", ".join(d[k][:25])))
    return 0


def cmd_rollback(a):
    inp, w, out = dirs(a)
    state = load_state(w)
    if state.get("mode") == "edit":
        candidate = svg_versions(w).get(a.to)
        if candidate is None or not candidate.is_file():
            P("No such SVG version: %s" % a.to)
            return 1
        svgedit.load_edit_svg(candidate)
        with TemporaryDirectory(prefix="svg-rollback-", dir=candidate.parent) as tmp:
            trial = Path(tmp) / "current.svg"
            shutil.copyfile(candidate, trial)
            os.replace(trial, candidate.parent / "current.svg")
        state["edit_version"] = a.to
        state["edit_last_event"] = "rollback"
        save_state(w, state)
        log(w, "SVG rollback to %s" % a.to)
        return make_edit(a)
    d = jload(os.path.join(vdir(w), a.to + ".json"))
    if not d:
        P("no such version: %s" % a.to)
        return 1
    save_spec(w, d["spec"])
    log(w, "rollback to %s" % a.to)
    do_build(a, final=False, label="rollback to " + a.to, messages=["rollback to " + a.to])
    return 0


# ------------------------------------------------------------------------------------------------ SVG edit mode
def cmd_inventory(a):
    inp, w, out = dirs(a)
    p = os.path.join(w, "edit", "current.svg")
    if not os.path.exists(p):
        P("no SVG to edit (none in the input). Own figures are changed by resending blocks with `figctl spec`.")
        return 1
    t = svgedit.load(p)
    P(json.dumps(svgedit.stats(t)))
    rows = svgedit.inventory(t)
    for r in rows[: int(a.limit)]:
        P("  %-34s <%s> %s%s" % (r["loc"], r["tag"], ("'%s' " % r["text"][:50]) if r["text"] else "", ("fill=%s " % r["fill"]) if r["fill"] else ""))
    if len(rows) > int(a.limit):
        P("  ... %d more (--limit)" % (len(rows) - int(a.limit)))
    return 0


def protected_ids(case, order):
    ids = []
    for record in (case, order):
        values = (record or {}).get("protected_ids", [])
        if not isinstance(values, list) or not all(isinstance(v, str) and v.strip() for v in values):
            raise ValueError("protected_ids must list explicit SVG element IDs")
        ids.extend(values)
    return list(dict.fromkeys(ids))


def check_protected(tree, baseline):
    current = svgedit.protected_hashes(tree, baseline)
    return [sid for sid in baseline if baseline[sid] != current[sid]]


def cmd_edit(a):
    inp, w, out = dirs(a)
    p = os.path.join(w, "edit", "current.svg")
    src = os.path.join(w, "edit", "source.svg")
    if not os.path.exists(p):
        P("no SVG to edit in the input.")
        return 1
    idx, info, notes = build_index(a)
    blocks = fspec.parse_blocks(sys.stdin.read())
    ops = svgedit.parse_ops(blocks)
    if not ops:
        P("no `=== edit` blocks. Fields: op, target, text, name/value, from/to, dx/dy, source (@anchor), reason (required); see SKILL.md")
        return 1
    tree = svgedit.load(p)
    before = copy.deepcopy(tree)
    case = jload(info["case"]) if info["case"] else {}
    order = jload(info["workorder"]) if info["workorder"] else {}
    try:
        baseline = svgedit.protected_hashes(svgedit.load(src), protected_ids(case, order))
    except ValueError as exc:
        P("REFUSED: " + str(exc))
        return 1
    done, refused = [], []
    for op in ops:
        trial = copy.deepcopy(tree)
        try:
            ok, msg = svgedit.apply_op(trial, op, idx)
        except ValueError as exc:
            ok, msg = False, "refused: " + str(exc)
        if ok and baseline:
            try:
                changed = check_protected(trial, baseline)
                if changed:
                    raise ValueError("protected SVG object(s) would change: " + ", ".join(changed))
            except ValueError as exc:
                ok, msg = False, "refused: " + str(exc)
        if ok:
            tree = trial
            done.append({"id": op["id"], "op": op.get("op"), "target": op.get("target"), "reason": op.get("reason"), "source": op.get("source"), "message": msg})
            P("  ok       %s: %s" % (op["id"], msg))
        else:
            refused.append({"id": op["id"], "message": msg})
            P("  REFUSED  %s: %s" % (op["id"], msg))
    recs = jload(os.path.join(w, "edit", "ops.json"), []) or []
    state = load_state(w)
    versions = svg_versions(w)
    parent = state.get("edit_version", next(reversed(versions)))
    version = "attempt-%03d" % (len(recs) + 1)
    if done:
        svgedit.save(tree, p)
        vn = int(next(reversed(versions))[1:]) + 1
        version = "v%03d" % vn
        shutil.copy(p, os.path.join(w, "edit", version + ".svg"))
        state["edit_version"] = version
    d = svgedit.diff(before, tree)
    log(w, "edit: %d op(s) applied, %d refused" % (len(done), len(refused)))
    recs.append({"version": version, "parent": parent, "t": now(), "applied": done, "refused": refused, "diff": {k: (v[:30] if isinstance(v, list) else v) for k, v in d.items()}})
    jsave(os.path.join(w, "edit", "ops.json"), recs)
    P("  element diff: %d changed, %d added, %d removed" % (len(d["changed"]), len(d["added"]), len(d["removed"])))
    state = load_state(w)
    state["mode"] = "edit"
    state["edit_version"] = version if done else parent
    state["edit_last_event"] = "edit"
    save_state(w, state)
    make_edit(a, quiet=True)
    P("  (deliverable updated in %s)" % out)
    P(elapsed_note(w))
    return 1 if refused else 0


def edit_region_proof(a, inp, w, out, case, order, src, png, exported, constraints, st, before, after):
    """Apply the workorder's visual checks to the actual deliverable, if requested."""
    owner, regions = None, None
    plan = getattr(a, "regions", None)
    for origin, document in (("workorder:/edit_regions", order), ("case:/edit_regions", case)):
        if isinstance(document, dict) and "edit_regions" in document:
            owner, regions = origin, document["edit_regions"]
            break
    report_path = Path(out) / "edit_region_report.json"
    artifact_dir = Path(out) / "edit-region-proof"
    if artifact_dir.is_dir() and not artifact_dir.is_symlink():
        for previous in artifact_dir.iterdir():
            if re.fullmatch(r"(?:\d{2,}-(?:before|after|difference)|outside-mask)\.png", previous.name):
                previous.unlink(missing_ok=True)
    if owner is None and not plan:
        report_path.unlink(missing_ok=True)
        return None, None
    report = {"status": "fail", "regions": [], "outside_changed_pixels": None}
    if owner is not None and plan:
        report["detail"] = "--regions cannot replace the edit regions declared in the input"
    else:
        try:
            if plan:
                owner = "local inspection plan"
                regions = json.loads(Path(plan).read_text(encoding="utf-8"))
            list(svgedit.region_pixel_boxes(regions, 1, 1))
        except (OSError, ValueError) as exc:
            report["detail"] = str(exc)
        else:
            path = st.get("edit_source_svg")
            try:
                if not path or FB.sha(os.path.join(inp, path)) != FB.sha(src):
                    raise ValueError("the input SVG no longer matches the prepared source; run prepare")
                if not exported:
                    raise ValueError("the edited SVG has no current PNG export")
                canvas = ("width", "height", "viewBox", "preserveAspectRatio")
                if any(before.get(key) != after.get(key) for key in canvas):
                    raise ValueError("the source and edited SVG use different canvases")
                with TemporaryDirectory(prefix="region-artifacts-", dir=out) as tmp:
                    report = svgedit.compare_edit_regions(src, png, exported["renderer"], regions,
                                                          constraints, w, Path(tmp))
                    artifact_dir.mkdir(exist_ok=True)
                    for entry in Path(tmp).iterdir():
                        os.replace(entry, artifact_dir / entry.name)
                    for row in report["regions"]:
                        row["artifacts"] = {label: str(artifact_dir / Path(file).name)
                                            for label, file in row["artifacts"].items()}
                    report["outside_mask"] = str(artifact_dir / Path(report["outside_mask"]).name)
            except (OSError, RuntimeError, ValueError, subprocess.SubprocessError) as exc:
                report = {"status": "unverified", "regions": [], "outside_changed_pixels": None, "detail": str(exc)}
    report["request"] = owner
    report["baseline_sha256"] = FB.sha(src)
    report["svg_sha256"] = FB.sha(os.path.join(out, "figure.svg"))
    report["png_sha256"] = FB.sha(png) if exported else None
    jsave(report_path, report)
    return str(report_path), report


def make_edit(a, quiet=False):
    inp, w, out = dirs(a)
    st = load_state(w)
    p, src = os.path.join(w, "edit", "current.svg"), os.path.join(w, "edit", "source.svg")
    os.makedirs(out, exist_ok=True)
    final_svg = os.path.join(out, "figure.svg")
    pdf, png = os.path.join(out, "figure.pdf"), os.path.join(out, "figure.png")
    issues, facts, extra, extra_notes = [], {}, {}, []
    t_src = svgedit.load(src)
    try:
        t_cur = svgedit.load_edit_svg(p)
        chosen = p
    except (OSError, ValueError) as exc:
        chosen, t_cur = src, t_src
        issues.append(FB.issue("error", "SVG_CURRENT_INVALID", "svg",
                               "The source was delivered as a fallback: " + str(exc)[:150]))
    shutil.copy(chosen, final_svg)
    delivered_hash = FB.sha(final_svg)
    _, case, order, task = read_task_files(inp)
    constraints = extract_constraints(case, order, task)
    dpi = int(constraints.get("dpi") or 300)
    try:
        with TemporaryDirectory(prefix="edited-svg-", dir=out) as tmp:
            trial_pdf = os.path.join(tmp, "figure.pdf")
            trial_png = os.path.join(tmp, "figure.png")
            exported = svgedit.export(final_svg, trial_pdf, trial_png, dpi, width_mm=constraints.get("width_mm"))
            os.replace(trial_pdf, pdf)
            os.replace(trial_png, png)
            facts["export"] = exported
    except Exception as e:  # noqa: BLE001
        Path(pdf).unlink(missing_ok=True)
        Path(png).unlink(missing_ok=True)
        issues.append(FB.issue("error", "SVG_EXPORT_FAILED", "export", "PDF/PNG export of the edited SVG failed: %s" % str(e)[:150]))
    for name in ("figure.tiff", "figure-cmyk.tiff", "figure.eps"):
        (Path(out) / name).unlink(missing_ok=True)
    requested = set(constraints["formats"])
    print_requested = bool(requested & {"tif", "tiff", "eps"} or constraints.get("cmyk"))
    if facts.get("export") and print_requested:
        allowed = {"tiff": "figure.tiff", "tiff_cmyk": "figure-cmyk.tiff", "eps": "figure.eps"}
        try:
            with TemporaryDirectory(prefix="edited-print-", dir=out) as tmp:
                files, extra_notes = extra_exports(constraints, {"png": png, "pdf": pdf, "dpi": dpi}, tmp)
                for kind, path in files.items():
                    destination = os.path.join(out, allowed[kind])
                    os.replace(path, destination)
                    extra[kind] = destination
        except (OSError, ValueError, subprocess.SubprocessError) as exc:
            issues.append(FB.issue("error", "SVG_PRINT_EXPORT_FAILED", "export", str(exc)[:150]))
        if "eps" in requested and "eps" not in extra:
            issues.append(FB.issue("error", "SVG_EPS_UNAVAILABLE", "export", "The requested EPS could not be produced"))
    min_font = constraints.get("min_font_pt")
    actual_font = (facts.get("export") or {}).get("min_text_pt")
    font_check = None
    if min_font is not None:
        if actual_font is None:
            detail = "No selectable PDF text was available to measure against the %.2f pt minimum" % min_font
            code = "SVG_PRINT_FONT_UNVERIFIED"
        else:
            detail = "Smallest measured PDF text %.2f pt; requested minimum %.2f pt" % (actual_font, min_font)
            code = "SVG_PRINT_TEXT_TOO_SMALL" if actual_font + 0.01 < min_font else None
        if code:
            issues.append(FB.issue("error", code, "pdf", detail))
        font_check = {"check": "edit_print_font_size", "status": "fail" if code else "pass", "detail": detail}
    t_cur = svgedit.load_edit_svg(final_svg)
    missing_fragments = svgedit.missing_local_fragments(t_cur) - svgedit.missing_local_fragments(t_src)
    if missing_fragments:
        detail = "Missing local SVG references after editing: " + ", ".join(sorted(missing_fragments))
        issues.append(FB.issue("error", "SVG_LOCAL_REFERENCE_MISSING", "svg", detail))
    protection = None
    try:
        baseline = svgedit.protected_hashes(t_src, protected_ids(case, order))
        if baseline:
            changed = check_protected(t_cur, baseline)
            detail = ("changed objects: " + ", ".join(changed) if changed else
                      "verified objects and local use targets: " + ", ".join(baseline))
            protection = {"check": "protected_ids_preserved", "status": "fail" if changed else "pass", "detail": detail}
            if changed:
                issues.append(FB.issue("error", "SVG_PROTECTED_CHANGED", "svg", detail))
    except ValueError as e:
        protection = {"check": "protected_ids_preserved", "status": "fail", "detail": str(e)}
        issues.append(FB.issue("error", "SVG_PROTECTED_INVALID", "svg", str(e)))
    region_path, region_proof = edit_region_proof(a, inp, w, out, case, order, src, png, facts.get("export"),
                                                 constraints, st, t_src.getroot(), t_cur.getroot())
    if region_proof and region_proof["status"] != "pass":
        code = "SVG_EDIT_REGIONS_FAILED" if region_proof["status"] == "fail" else "SVG_EDIT_REGIONS_UNVERIFIED"
        issues.append(FB.issue("error", code, "rendered edit regions", region_proof["detail"]))
    d = svgedit.diff(t_src, t_cur)
    facts["stats_before"], facts["stats_after"], facts["diff_vs_source"] = svgedit.stats(t_src), svgedit.stats(t_cur), {k: (v[:40] if isinstance(v, list) else v) for k, v in d.items()}
    if os.path.exists(png):
        from PIL import Image
        im = Image.open(png).convert("RGB")
        import numpy as np
        arr = np.asarray(im).astype(int)
        ink = float((np.abs(arr - 255).sum(axis=2) > 40).mean())
        facts["png"] = {"size_px": list(im.size), "ink_fraction": round(ink, 4)}
        if ink < 0.005:
            issues.append(FB.issue("error", "BLANK_EXPORT", "png", "the exported PNG is almost blank"))
    if facts["stats_after"]["texts"] == 0:
        issues.append(FB.issue("error", "SVG_NO_TEXT", "svg", "the edited SVG has no <text>"))
    if d["preserved_fraction"] < 0.5 and d["leaf_total_before"] > 4:
        issues.append(FB.issue("warn", "MANY_ELEMENTS_CHANGED", "svg", "only %.0f%% of the original leaf elements are untouched" % (100 * d["preserved_fraction"])))
    recs = jload(os.path.join(w, "edit", "ops.json"), []) or []
    refused = [r for v in recs for r in v["refused"]]
    versions = svg_versions(w)
    current_version = "v000" if chosen == src else st.get("edit_version", next(reversed(versions)))
    active_versions = active_svg_edits(recs, current_version)
    rows = []
    for v in active_versions:
        for o in v["applied"]:
            rows.append({"type": "edit", "id": o["id"], "version": v["version"], "op": o["op"], "target": o["target"], "reason": o["reason"], "anchors": re.findall(r"@([\w:.\-#]+)", o.get("source") or ""), "message": o["message"]})
    source_name = st.get("edit_source_svg") or os.path.basename(src)
    jsave(os.path.join(out, "edit_record.json"), {"source": source_name, "source_sha256": FB.sha(src), "edited_sha256": delivered_hash,
          "current_version": current_version, "versions": recs, "diff_vs_source": facts["diff_vs_source"]})
    with open(os.path.join(out, "edit_record.md"), "w", encoding="utf-8") as fh:
        fh.write("# Edit record (source-preserving)\n\nSource: `%s` (sha256 %s). Delivered: `figure.svg` (sha256 %s).\n\n" % (source_name, FB.sha(src)[:16], delivered_hash[:16]))
        fh.write("Delivered SVG version: %s.\n\n" % current_version)
        fh.write("Element-level diff vs the source: %d changed, %d added, %d removed; %d of %d leaf elements byte-identical (%.0f%%).\n\n" % (len(d["changed"]), len(d["added"]), len(d["removed"]), d["leaf_unchanged"], d["leaf_total_before"], 100 * d["preserved_fraction"]))
        for v in recs:
            fh.write("## %s (%s)\n" % (v["version"], v["t"]))
            for o in v["applied"]:
                fh.write("- %s `%s` %s: %s  - reason: %s%s\n" % (o["id"], o["op"], o.get("target") or "", o["message"], o["reason"], ("  - source: " + o["source"]) if o.get("source") else ""))
            for r in v["refused"]:
                fh.write("- REFUSED %s: %s\n" % (r["id"], r["message"]))
            fh.write("\n")
    jsave(os.path.join(out, "source_map.json"), rows)
    exceptions = ["[%s] %s: %s" % (i["code"], i["where"], i["msg"]) for i in issues]
    exceptions += ["[refused edit] %s: %s" % (r["id"], r["message"]) for r in refused]
    if facts.get("export"):
        exceptions.append("[export] renderer %s: %s" % (facts["export"]["renderer"], facts["export"]["caveat"]))
    exceptions.extend("[export] " + note for note in extra_notes)
    exceptions.append("[scope] the SVG was edited in place; scientific content beyond the edited elements was not re-verified against the sources")
    errs = [i for i in issues if i["level"] == "error"]
    latest_refused = recs[-1]["refused"] if recs and st.get("edit_last_event") != "rollback" else []
    applied = len(rows)
    status = "partial" if errs or latest_refused or not applied or (facts.get("export") or {}).get("fonts_substituted") else "success"
    if not applied:
        exceptions.append("[edit] no edit has been applied yet: the deliverable is the unchanged source")
    checks = [{"check": "source_preserved", "status": "pass" if d["preserved_fraction"] >= 0.5 or d["leaf_total_before"] <= 4 else "warn", "detail": "%.0f%% of leaf elements byte-identical to the source" % (100 * d["preserved_fraction"])},
              {"check": "text_editable", "status": "pass" if facts["stats_after"]["texts"] else "fail", "detail": "%d <text> elements" % facts["stats_after"]["texts"]},
              {"check": "edits_reasoned", "status": "fail" if latest_refused or not applied else "pass", "detail": "%d applied, %d refused across recorded attempts" % (applied, len(refused))},
              {"check": "png_pdf_export", "status": ("fail" if not facts.get("export") or any(i["code"] == "BLANK_EXPORT" for i in issues) else ("warn" if facts["export"].get("fonts_substituted") else "pass")), "detail": json.dumps(facts.get("export") or {}, ensure_ascii=False)[:220]}]
    if print_requested:
        expected = {"tiff"} if requested & {"tif", "tiff"} or constraints.get("cmyk") else set()
        if constraints.get("cmyk"):
            expected.add("tiff_cmyk")
        if "eps" in requested:
            expected.add("eps")
        missing = expected - extra.keys()
        checks.append({"check": "print_exports", "status": "fail" if missing else "pass",
                       "detail": ("Missing " + ", ".join(sorted(missing))) if missing else
                                 "Exported " + ", ".join(sorted(extra))})
    if protection:
        checks.append(protection)
    if font_check:
        checks.append(font_check)
    if region_proof:
        checks.append({"check": "svg_edit_regions", "status": region_proof["status"], "detail": region_proof["detail"]})
    values = {"case_id": (case or {}).get("case_id") or (case or {}).get("id") or "unknown", "status": status,
              "editable_source": {"svg": final_svg, "source_svg": src, "format": "SVG edited in place", "sha256": delivered_hash, "edit_record": os.path.join(out, "edit_record.md")},
              "export_artifact": {"png": png if os.path.exists(png) else None, "pdf": pdf if os.path.exists(pdf) else None, "svg": final_svg, "dpi": dpi, "extra": extra or None,
                                  "print_width_mm": (facts.get("export") or {}).get("width_mm"),
                                  "min_text_pt_at_print_width": actual_font,
                                  "renderer": (facts.get("export") or {}).get("renderer"),
                                  "fonts": (facts.get("export") or {}).get("pdf_fonts")},
              "content_map": {"file": os.path.join(out, "source_map.json"), "edits": rows},
              "compliance_checks": checks, "exceptions": exceptions}
    if region_path:
        values["content_map"]["edit_region_report"] = region_path
    result, unfilled = FB.contract_result(case, values)
    status = result["status"]
    result["_meta"] = {"tool": skill_conf().get("name"), "mode": "edit", "unfilled_fields": unfilled, "generated_at": now(), "elapsed_s": load_state(w)["elapsed_s"], "facts": facts}
    jsave(os.path.join(out, "result.json"), result)
    jsave(os.path.join(out, "issues.json"), issues)
    if not quiet:
        P("edit-mode deliverable written: status %s" % status)
        for c in checks:
            P("  [%s] %s: %s" % (c["status"], c["check"], c["detail"][:140]))
        for e in exceptions[:10]:
            P("  - " + e[:200])
    return 0


def cmd_format(a):
    for p in (os.path.join(HERE, "..", "references", "spec-format.md"), os.path.join(HERE, "spec-format.md")):
        if os.path.exists(p):
            P(open(p, encoding="utf-8").read())
            return 0
    P("blocks: === figure | group <id> | node <id> | edge <id> | legend | chart <id> | panel <id> | drop <id>;  key: value lines; node/edge need `source: @E012.3 @fig:2 @D:table#r4cCol`.  See references/spec-format.md")
    return 0


# ------------------------------------------------------------------------------------------------ main
def main(argv=None):
    ap = argparse.ArgumentParser(prog="figctl", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--input")
    ap.add_argument("--work")
    ap.add_argument("--out")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("probe")
    sub.add_parser("format")
    sub.add_parser("prepare").add_argument("--source-svg", help="input-relative name of the SVG to edit")
    p = sub.add_parser("read")
    p.add_argument("anchors", nargs="*")
    p = sub.add_parser("cites")
    p.add_argument("query")
    p = sub.add_parser("rels")
    p.add_argument("--limit", default=60)
    p = sub.add_parser("spec")
    p.add_argument("--label")
    p.add_argument("--keep-draft", action="store_true")
    sub.add_parser("check")
    p = sub.add_parser("make")
    p.add_argument("--regions", help="JSON inspection plan of normalized edit boxes when the input has no edit_regions")
    sub.add_parser("status")
    sub.add_parser("versions")
    p = sub.add_parser("diff")
    p.add_argument("--from", dest="frm")
    p.add_argument("--to")
    p = sub.add_parser("rollback")
    p.add_argument("--to", required=True)
    p = sub.add_parser("inventory")
    p.add_argument("--limit", default=80)
    sub.add_parser("edit")
    p = sub.add_parser("mode")
    p.add_argument("settings", nargs="+")
    a = ap.parse_args(argv)
    fn = {"format": cmd_format, "probe": cmd_probe, "prepare": cmd_prepare, "read": cmd_read, "cites": cmd_cites, "rels": cmd_rels, "spec": cmd_spec, "check": cmd_check, "make": cmd_make, "status": cmd_status, "versions": cmd_versions, "diff": cmd_diff,
          "rollback": cmd_rollback, "inventory": cmd_inventory, "edit": cmd_edit, "mode": cmd_mode}[a.cmd]
    return fn(a) or 0


if __name__ == "__main__":
    sys.exit(main())
