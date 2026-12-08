"""fk_text - fonts and text measurement for figures (PIL metrics of real font files; the same files are embedded in the PDF export).

find_fonts()            regular / italic / bold Latin font and a CJK font found on this machine (or None)
width(text, size, style)  width in px of one line;   wrap(text, max_w, size, style)  -> lines;   runs_width(runs, size)
Standard library + Pillow. Nothing here calls a model.
"""
from __future__ import annotations

import os
import re

CJK_RE = re.compile(r"[㐀-鿿豈-﫿＀-￯、-〿]")
LATIN = {
    "regular": ["/System/Library/Fonts/Supplemental/Arial.ttf", "/Library/Fonts/Arial.ttf", "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
                "/usr/share/fonts/liberation/LiberationSans-Regular.ttf", "/usr/share/fonts/TTF/DejaVuSans.ttf", "C:/Windows/Fonts/arial.ttf"],
    "italic": ["/System/Library/Fonts/Supplemental/Arial Italic.ttf", "/Library/Fonts/Arial Italic.ttf", "/usr/share/fonts/truetype/liberation/LiberationSans-Italic.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans-Oblique.ttf",
               "/usr/share/fonts/liberation/LiberationSans-Italic.ttf", "/usr/share/fonts/TTF/DejaVuSans-Oblique.ttf", "C:/Windows/Fonts/ariali.ttf"],
    "bold": ["/System/Library/Fonts/Supplemental/Arial Bold.ttf", "/Library/Fonts/Arial Bold.ttf", "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
             "/usr/share/fonts/liberation/LiberationSans-Bold.ttf", "/usr/share/fonts/TTF/DejaVuSans-Bold.ttf", "C:/Windows/Fonts/arialbd.ttf"],
}
CJK = ["/System/Library/Fonts/STHeiti Light.ttc", "/System/Library/Fonts/Hiragino Sans GB.ttc", "/System/Library/Fonts/Supplemental/Songti.ttc", "/System/Library/Fonts/Songti.ttc",
       "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc", "/usr/share/fonts/noto-cjk/NotoSansCJK-Regular.ttc", "/usr/share/fonts/truetype/noto/NotoSansCJK-Regular.ttc",
       "/usr/share/fonts/truetype/wqy/wqy-microhei.ttc", "/usr/share/fonts/truetype/droid/DroidSansFallbackFull.ttf", "C:/Windows/Fonts/msyh.ttc", "C:/Windows/Fonts/simsun.ttc"]
_F = {"found": None, "cache": {}}


def find_fonts(refresh=False):
    if _F["found"] is None or refresh:
        f = {}
        for k, cands in LATIN.items():
            f[k] = next((p for p in cands if os.path.exists(p)), None)
        f["cjk"] = next((p for p in CJK if os.path.exists(p)), None)
        if not f["regular"]:  # last resort: any dejavu / liberation file under the usual roots
            for root in ("/usr/share/fonts", "/usr/local/share/fonts", os.path.expanduser("~/.fonts")):
                for dp, _, files in os.walk(root) if os.path.isdir(root) else []:
                    for n in files:
                        if n.lower().endswith((".ttf", ".otf")) and re.search(r"dejavusans\.|liberationsans-regular|arial\.", n.lower()):
                            f["regular"] = os.path.join(dp, n)
                            break
                    if f["regular"]:
                        break
        if not f["regular"]:  # fontconfig, then fonts bundled inside python packages (matplotlib ships DejaVu)
            try:
                import subprocess
                out = subprocess.run(["fc-list", ":lang=en", "file"], capture_output=True, text=True, timeout=15).stdout
                files = [ln.split(":")[0].strip() for ln in out.splitlines() if ln.strip()]
                pick = [p for p in files if re.search(r"(dejavusans|liberationsans|notosans|arial|helvet|freesans|opensans|roboto)[^/]*\.(ttf|otf)$", p.lower()) and "bold" not in p.lower() and "italic" not in p.lower() and "oblique" not in p.lower() and "mono" not in p.lower()]
                f["regular"] = pick[0] if pick else None
            except Exception:
                pass
        if not f["regular"]:
            import sys as _sys
            for root in [p for p in _sys.path if p and os.path.isdir(p)]:
                for sub in ("matplotlib/mpl-data/fonts/ttf", "reportlab/fonts", "fpdf/font", "pygame", "docx/templates"):
                    d = os.path.join(root, sub)
                    if os.path.isdir(d):
                        for n in sorted(os.listdir(d)):
                            if re.fullmatch(r"(DejaVuSans|Vera|LiberationSans-Regular)\.(ttf|otf)", n, re.I):
                                f["regular"] = os.path.join(d, n)
                                for kk, nn in (("italic", n.replace("Sans.", "Sans-Oblique.")), ("bold", n.replace("Sans.", "Sans-Bold."))):
                                    if os.path.exists(os.path.join(d, nn)):
                                        f[kk] = os.path.join(d, nn)
                                break
                    if f["regular"]:
                        break
                if f["regular"]:
                    break
        if not f["cjk"]:
            try:
                import subprocess
                out = subprocess.run(["fc-list", ":lang=zh", "file"], capture_output=True, text=True, timeout=15).stdout
                files = [ln.split(":")[0].strip() for ln in out.splitlines() if ln.strip()]
                pick = [p for p in files if re.search(r"\.(ttf|otf|ttc)$", p.lower()) and "bold" not in p.lower()]
                f["cjk"] = pick[0] if pick else None
            except Exception:
                pass
        for k in ("italic", "bold"):
            f[k] = f[k] or f["regular"]
        _F["found"] = f
    return _F["found"]


def _font(kind, size):
    from PIL import ImageFont
    f = find_fonts()
    path = f.get(kind) or f.get("regular")
    key = (path, round(size * 4))
    if key not in _F["cache"]:
        try:
            _F["cache"][key] = ImageFont.truetype(path, max(int(round(size * 4)), 4)) if path else ImageFont.load_default(max(int(round(size * 4)), 4))  # Pillow >= 10.1 bundles a scalable default font
        except Exception:
            _F["cache"][key] = None
    return _F["cache"][key]


def width(text, size, style="normal"):
    """px width of one line at font size `size` (px); CJK characters measured with the CJK font"""
    if not text:
        return 0.0
    kind = "italic" if style == "italic" else ("bold" if style == "bold" else "regular")
    cjk_chars = CJK_RE.findall(text)
    total = 0.0
    if cjk_chars:
        fc = _font("cjk", size)
        total += (sum(fc.getlength(c) for c in cjk_chars) / 4.0) if fc else len(cjk_chars) * size
        text = CJK_RE.sub("", text)
    if text:
        f = _font(kind, size)
        total += (f.getlength(text) / 4.0) if f else len(text) * size * 0.55
    return total


def wrap(text, max_w, size, style="normal", markup=False):
    """greedy wrap on spaces (CJK anywhere); returns lines; a single over-long word stays on its own line"""
    lines = []
    for para in str(text).split("\n"):
        if markup:
            token = r"\*[^*]+\*|_\{[^}]*\}|\^\{[^}]*\}|[^\s㐀-鿿豈-﫿]"
            toks = re.findall(r"[㐀-鿿豈-﫿]|(?:" + token + r")+|\s+", para)
        else:
            toks = re.findall(r"[㐀-鿿豈-﫿]|[^\s㐀-鿿豈-﫿]+|\s+", para)
        # keep a number and its unit together ("50 mL/min", "450 °C", "(n = 3)") so a line never ends between them
        merged = []
        for t in toks:
            if len(merged) >= 2 and merged[-1].isspace() and re.search(r"\d$", merged[-2]) and re.match(r"^[A-Za-zµμ°%‰Ω][^\s]{0,9}$", t):
                merged[-2] = merged[-2] + " " + t
                merged.pop()
                continue
            merged.append(t)
        toks = merged
        cur = ""
        for t in toks:
            if t.isspace():
                if cur:
                    cur += " "
                continue
            trial = cur + t
            if markup:
                runs = parse_runs(trial.rstrip(), style == "italic")
                if style == "bold":
                    runs = [(value, dict(formatting, style="bold") if formatting["style"] == "normal" else formatting)
                            for value, formatting in runs]
                measured = runs_width(runs, size)
            else:
                measured = width(trial.rstrip(), size, style)
            if measured <= max_w or not cur.strip():
                cur = trial
            else:
                lines.append(cur.rstrip())
                cur = t
        lines.append(cur.rstrip())
    return [l for l in lines] or [""]


def runs_width(runs, size):
    """runs = [(text, {'style': 'italic', 'script': 'sub'|'sup'|None})]"""
    w = 0.0
    for text, st in runs:
        s = size * (0.7 if st.get("script") else 1.0)
        w += width(text, s, st.get("style", "normal"))
    return w


def parse_runs(label, italic=False):
    """tiny markup for labels: *italic*, _{sub}, ^{sup}; plain text otherwise -> runs"""
    runs = []
    pos = 0
    for m in re.finditer(r"\*([^*]+)\*|_\{([^}]*)\}|\^\{([^}]*)\}", label):
        if m.start() > pos:
            runs.append((label[pos:m.start()], {"style": "italic" if italic else "normal"}))
        if m.group(1) is not None:
            runs.append((m.group(1), {"style": "italic"}))
        elif m.group(2) is not None:
            runs.append((m.group(2), {"style": "italic" if italic else "normal", "script": "sub"}))
        else:
            runs.append((m.group(3), {"style": "italic" if italic else "normal", "script": "sup"}))
        pos = m.end()
    if pos < len(label):
        runs.append((label[pos:], {"style": "italic" if italic else "normal"}))
    return runs or [("", {"style": "normal"})]


def plain(label):
    return "".join(t for t, _ in parse_runs(label))
