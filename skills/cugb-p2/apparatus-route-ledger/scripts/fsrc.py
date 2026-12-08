"""fsrc - the sources a figure may be drawn from, and one way to point at them.

Anchors:  E012 / E012.3   paragraph / sentence of a PDF or text source (evidence layer)      fig:3 tab:2 p:5 sec:3   caption / table / page / section of a PDF
          D:name          a data table (csv / tsv / json list / xlsx sheet)                  D:name#r4  row 4        D:name#cValue column        D:name#r4cValue  one cell
Sources are found under the input directory: PDFs, .txt/.md, .csv/.tsv, .json, .xlsx, and an existing .svg (to be edited, not redrawn).
Index.resolve(anchor) -> {"text", "page", "kind"}; Index.table(name) -> {"header", "rows", "units"}.
Nothing here calls a model.
"""
from __future__ import annotations

import csv
import io
import json
import os
import re
import subprocess
import sys
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import evid  # noqa: E402
import nlib  # noqa: E402

UNIT_IN_HEADER = re.compile(r"^(.*?)\s*[\(\[（]\s*([^\)\]）]+?)\s*[\)\]）]\s*$")
DATA_ANCHOR = re.compile(r"^D:([\w.\-]+)(?:#(?:r(\d+))?(?:c(.+))?)?$")


def stem(path):
    return re.sub(r"[^\w.\-]+", "_", os.path.splitext(os.path.basename(path))[0])


def _num(s):
    t = str(s).replace("−", "-").replace("\u00a0", "").replace(" ", "").strip()
    try:
        if re.fullmatch(r"[-+]?\d{1,3}(,\d{3})+(\.\d+)?", t):  # 1,234.5 -> thousands separators
            t = t.replace(",", "")
        elif re.fullmatch(r"[-+]?\d+,\d+", t):  # 1,5 -> decimal comma
            t = t.replace(",", ".")
        return float(t)
    except Exception:
        return None


def read_table(path):
    ext = os.path.splitext(path)[1].lower()
    rows = []
    if ext in (".csv", ".tsv"):
        raw = open(path, encoding="utf-8-sig", errors="replace").read()
        if ext == ".tsv" or raw.count("\t") > max(raw.count(","), raw.count(";")):
            dialect = csv.excel_tab
        elif raw.count(";") > raw.count(","):
            class _Semi(csv.excel):
                delimiter = ";"
            dialect = _Semi
        else:
            dialect = csv.excel
        rows = [r for r in csv.reader(io.StringIO(raw), dialect) if any(c.strip() for c in r)]
    elif ext == ".json":
        obj = json.load(open(path, encoding="utf-8"))
        if isinstance(obj, dict):
            for v in obj.values():
                if isinstance(v, list) and v and isinstance(v[0], dict):
                    obj = v
                    break
        if isinstance(obj, list) and obj and isinstance(obj[0], dict):
            keys = list(obj[0].keys())
            rows = [keys] + [[str(r.get(k, "")) for k in keys] for r in obj]
    elif ext == ".xlsx":
        rows = _xlsx_rows(path)
    if not rows:
        return None
    header = [c.strip() for c in rows[0]]
    body = [[c.strip() for c in r] + [""] * (len(header) - len(r)) for r in rows[1:]]
    units = {}
    names = []
    for h in header:
        m = UNIT_IN_HEADER.match(h)
        names.append(m.group(1).strip() if m else h)
        units[names[-1]] = m.group(2).strip() if m else None
    return {"header": names, "raw_header": header, "rows": [r[:len(header)] for r in body], "units": units}


def _xlsx_rows(path):
    try:
        import openpyxl
        wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
        ws = wb.worksheets[0]
        return [[("" if c is None else str(c)) for c in row] for row in ws.iter_rows(values_only=True) if any(c is not None for c in row)]
    except Exception:
        pass
    try:  # minimal reader: shared strings + first sheet, no formulas
        z = zipfile.ZipFile(path)
        ss = []
        if "xl/sharedStrings.xml" in z.namelist():
            ss = [re.sub(r"<[^>]+>", "", m) for m in re.findall(r"<si>(.*?)</si>", z.read("xl/sharedStrings.xml").decode("utf-8", "replace"), re.S)]
        sheet = sorted(n for n in z.namelist() if re.match(r"xl/worksheets/sheet\d+\.xml$", n))[0]
        xml = z.read(sheet).decode("utf-8", "replace")
        out = []
        for row in re.findall(r"<row[^>]*>(.*?)</row>", xml, re.S):
            cells = {}
            for ref, attrs, body in re.findall(r'<c r="([A-Z]+)\d+"([^>]*)>(.*?)</c>', row, re.S):
                v = re.search(r"<v>(.*?)</v>", body, re.S)
                val = v.group(1) if v else re.sub(r"<[^>]+>", "", body)
                if 't="s"' in attrs and v:
                    val = ss[int(val)]
                col = 0
                for ch in ref:
                    col = col * 26 + ord(ch) - 64
                cells[col - 1] = val
            if cells:
                out.append([cells.get(i, "") for i in range(max(cells) + 1)])
        return out
    except Exception:
        return []


class Index:
    """text evidence (PDF / text sources) + data tables behind one resolve()"""

    def __init__(self, ev=None, tables=None, texts=None):
        self.ev = ev or {"units": [], "sections": [], "figures": [], "tables": [], "formulas": [], "cues": [], "pages": 0}
        self.ix = evid.Index(self.ev)
        self.tables = tables or {}
        self.texts = texts or {}

    def table(self, name):
        return self.tables.get(name)

    def resolve(self, a):
        a = a.lstrip("@")
        m = DATA_ANCHOR.match(a)
        if m:
            name, r, c = m.group(1), m.group(2), m.group(3)
            t = self.tables.get(name)
            if not t:
                return None
            if r:
                ri = int(r)
                if ri < 1 or ri > len(t["rows"]):
                    return None
                row = t["rows"][ri - 1]
                if c:
                    if c not in t["header"]:
                        return None
                    return {"text": row[t["header"].index(c)], "page": None, "kind": "cell", "anchor": a, "unit": t["units"].get(c), "header": c, "table": name, "row": ri}
                return {"text": " | ".join("%s=%s" % (h, v) for h, v in zip(t["header"], row)), "page": None, "kind": "row", "anchor": a}
            if c:
                if c not in t["header"]:
                    return None
                j = t["header"].index(c)
                return {"text": c + ": " + ", ".join(r[j] for r in t["rows"]), "page": None, "kind": "column", "anchor": a, "unit": t["units"].get(c), "header": c}
            return {"text": " | ".join(t["raw_header"]) + "\n" + "\n".join(" | ".join(r) for r in t["rows"]), "page": None, "kind": "table", "anchor": a}
        return self.ix.resolve(a)


def discover(inp):
    """files under inp -> {'pdfs', 'texts', 'tables', 'svgs', 'images', 'workorder', 'case'}"""
    res = {"pdfs": [], "texts": [], "tables": [], "svgs": [], "images": [], "workorder": None, "case": None, "files": [], "notes": []}
    if not os.path.isdir(inp):
        res["notes"].append("input dir %s does not exist" % inp)
        return res
    for root, _, files in os.walk(inp):
        for f in sorted(files):
            p = os.path.join(root, f)
            rel = os.path.relpath(p, inp)
            res["files"].append(rel)
            e = os.path.splitext(f)[1].lower()
            if f == "case.json":
                res["case"] = p
            elif re.search(r"(figure|drawing|chart).*workorder.*\.json$|workorder.*\.json$", f, re.I):
                res["workorder"] = p
            elif e == ".pdf":
                res["pdfs"].append(p)
            elif e in (".txt", ".md") and f.lower() not in ("task.md", "task.txt", "instruction.md", "readme.md"):
                res["texts"].append(p)
            elif e in (".csv", ".tsv", ".xlsx"):
                res["tables"].append(p)
            elif e == ".json" and f != "case.json" and "workorder" not in f.lower():
                res["tables"].append(p)  # a list of records (also in material.json) is a data table; anything else is ignored by read_table
            elif e == ".svg":
                res["svgs"].append(p)
            elif e in (".png", ".jpg", ".jpeg"):
                res["images"].append(p)
    return res


def pdf_tables(ev):
    """tables of a parsed PDF (markdown) -> data tables named T<id> (best effort: merged cells and multi-row headers survive as they are; check with `read tab:N`)"""
    out = {}
    for t in ev.get("tables", []):
        md = t.get("markdown") or ""
        rows = []
        for ln in md.splitlines():
            ln = ln.strip()
            if not ln.startswith("|") or re.match(r"^\|\s*:?-{2,}", ln):
                continue
            cells = [c.strip() for c in ln.strip("|").split("|")]
            if any(cells):
                rows.append(cells)
        if len(rows) < 2:
            continue
        width = max(len(r) for r in rows)
        rows = [r + [""] * (width - len(r)) for r in rows]
        hi = next((i for i, r in enumerate(rows) if sum(1 for c in r if c) >= max(2, width // 2)), 0)
        header = [c or "col%d" % (j + 1) for j, c in enumerate(rows[hi])]
        names, units = [], {}
        for h in header:
            m = UNIT_IN_HEADER.match(h)
            names.append(m.group(1).strip() if m else h)
            units[names[-1]] = m.group(2).strip() if m else None
        name = "T" + re.sub(r"[^\w.\-]+", "_", t["id"].split(":")[1])
        out[name] = {"header": names, "raw_header": header, "rows": rows[hi + 1:], "units": units, "file": "PDF %s (converted from the parsed table: check alignment with `read %s`)" % (t["id"], t["id"])}
    return out


def build_index(inp_info, work, parse_pdf_fn=None):
    """parse every source; -> (Index, notes)"""
    notes = []
    ev = None
    texts = {}
    if inp_info["pdfs"]:
        pdf = max(inp_info["pdfs"], key=os.path.getsize)
        if len(inp_info["pdfs"]) > 1:
            notes.append("several PDFs: the largest (%s) is the primary source; others are not indexed" % os.path.basename(pdf))
        parsed = parse_pdf_fn(pdf, work) if parse_pdf_fn else None
        if parsed:
            ev = evid.build(parsed)
        else:
            notes.append("the PDF could not be parsed: %s" % os.path.basename(pdf))
    if ev is None:
        ev = {"title": "", "units": [], "sections": [{"id": "sec:abs", "title": "Text", "level": 1, "number": None, "role": "abstract", "units": [], "pages": [1], "words": 0, "n_units": 0}], "figures": [], "tables": [], "formulas": [], "cues": [], "pages": 1,
              "language": "en", "source": {}, "parser_warnings": [], "unparsed": []}
    for t in inp_info["texts"]:
        raw = open(t, encoding="utf-8", errors="replace").read()
        paras = [p.strip() for p in re.split(r"\n\s*\n", raw) if p.strip()]
        for p in paras:
            uid = "E%03d" % (len(ev["units"]) + 1)
            sents = nlib.split_sentences(p)
            ev["units"].append({"id": uid, "type": "paragraph", "text": p, "sentences": sents, "page": 1, "bbox": None, "section": ev["sections"][0]["id"], "words": nlib.wcount(p)})
            ev["sections"][0]["units"].append(uid)
        texts[os.path.basename(t)] = len(paras)
    ev["cues"] = evid.compute_cues(ev) if ev["units"] else []
    return Index(ev, load_tables(inp_info["tables"], ev), texts), notes


def load_tables(paths, ev):
    tables = {}
    for t in paths:
        tb = read_table(t)
        if tb:
            tables[stem(t)] = dict(tb, file=os.path.basename(t))
    tables.update(pdf_tables(ev))
    return tables


# ------------------------------------------------------------------------------------------------ relation cues (helps to build the spec; the model decides)
REL_CUES = {
    "activates": r"activat\w*|promot\w*|induc\w*|stimulat\w*|enhanc\w*|upregulat\w*|up-regulat\w*|trigger\w*|drives?|driven|positively regulat\w*|increase[sd]?\b",
    "inhibits": r"inhibit\w*|suppress\w*|repress\w*|block\w*|antagoni[sz]\w*|downregulat\w*|down-regulat\w*|negatively regulat\w*|attenuat\w*|abolish\w*|decrease[sd]?\b",
    "binds": r"bind\w*|interact\w*|associat\w*|complex(?:es)? with|dimeri[sz]\w*|recruit\w*",
    "phosphorylates": r"phosphorylat\w*",
    "transports": r"translocat\w*|import\w*|export\w*|transport\w*|shuttl\w*|migrat\w*",
    "produces": r"produc\w*|generat\w*|convert\w*|cleav\w*|release[sd]?\b|yield\w*|synthesi[sz]\w*|pass(?:es|ed|ing)?\b|flow\w*|fed\b|feed\w*|enter\w*|deliver\w*|pump\w*|inject\w*|transfer\w*|route[sd]?\b|collect\w*|supplie[sd]\b|connect\w*|send\w*|sent\b|upload\w*|download\w*|transmit\w*|forward\w*|store[sd]?\b|writes?\b|written\b|reads?\b|receiv\w*|stream\w*|outputs?\b|returns?\b|passes\b",
    "precedes": r"then\b|followed by|subsequently|next\b|after\b|before\b|first\b|finally\b|step \d+|passed (?:to|through)|flows? (?:to|into|through)",
}
REL_CUES_ZH = {
    "activates": "激活|促进|诱导|上调|增强|刺激|驱动|正向调控|提高|升高",
    "inhibits": "抑制|阻断|下调|拮抗|阻止|负向调控|减弱|降低|降解",
    "binds": "结合|相互作用|互作|招募|二聚|联合|偶联",
    "phosphorylates": "磷酸化",
    "transports": "转位|转运|入核|出核|易位|穿梭|迁移|运输",
    "produces": "产生|生成|转化|释放|合成|通过|流入|流经|进入|送入|输送|收集|供给|连接|得到|获得",
    "precedes": "然后|随后|之后|接着|首先|最后|依次|再经|经过|先",
}
REL_RX = {k: re.compile(r"\b(?:%s)|(?:%s)" % (v, REL_CUES_ZH[k]), re.I) for k, v in REL_CUES.items()}
PASSIVE = re.compile(r"\b(?:is|are|was|were|be|been|being)\s+(?:\w+\s+){0,2}\w+(?:ed|en)\s+by\b|\bby\b", re.I)
ENTITY = re.compile(r"\b(?:[A-Z][A-Za-z]*[0-9]+[A-Za-z0-9]*|[A-Z]{2,}[a-z]?[0-9]*|[A-Za-z]{1,3}-[A-Z0-9]{1,5}|p-?[A-Z][A-Za-z0-9]+)\b")
KIND_WORDS = {"receptor", "kinase", "factor", "protein", "complex", "ligand", "enzyme", "channel", "pump", "reactor", "column", "chamber", "filter", "detector", "sensor", "valve"}
ENTITY_PHRASE = re.compile(r"\b([A-Z][a-z]+(?:\s+[a-z]+){0,3}\s+(?:receptor|kinase|factor|protein|complex|ligand|enzyme|channel|pump|reactor|column|chamber|pump|filter|detector|sensor|valve))\b")


NOT_ENTITY = re.compile(r"^(?:SD|SEM|SE|CI|ANOVA|ANCOVA|MANOVA|FWE|FDR|df|DF|SPM|MNI|ROI|MRI|fMRI|EEG|PCR|PDF|SVG|PNG|DNA|RNA|ATP|The|In|We|[A-Z]\d+(?:,\d+)?|[A-Z]{1,2})$")


def relation_candidates(index, limit=60):
    """sentences with a relation cue and at least two entity-like mentions -> rows for `rels` (model verifies direction and type)"""
    rows = []
    for u in index.ev["units"]:
        if u.get("type") == "front":
            continue
        for k, s in enumerate(u["sentences"], 1):
            ents = []
            for m in ENTITY.finditer(s):
                ents.append((m.start(), m.group(0)))
            for m in ENTITY_PHRASE.finditer(s):
                ph = re.sub(r"^(?:(?:the|a|an|this|that|these|because|since|when|while|active|inactive|accumulated|activated|its|their)\s+)+", "", m.group(1), flags=re.I)
                if ph and ph.split()[-1].lower() in KIND_WORDS and not any(rx.search(ph) for rx in REL_RX.values()) and len(ph.split()) <= 4:
                    ents.append((m.start(), ph))
            ents.sort()
            seen, ordered = set(), []
            for p, e in ents:
                if e.lower() not in seen and not NOT_ENTITY.match(e):
                    seen.add(e.lower())
                    ordered.append((p, e))
            kinds = [t for t, rx in REL_RX.items() if rx.search(s)]
            if len(ordered) >= 2 and kinds:
                passive = bool(PASSIVE.search(s)) and any(t in kinds for t in ("activates", "inhibits", "phosphorylates", "produces"))
                rows.append({"anchor": "%s.%d" % (u["id"], k), "types": kinds, "entities": [e for _, e in ordered][:6], "passive": passive, "text": s[:230]})
    return rows[:limit]
