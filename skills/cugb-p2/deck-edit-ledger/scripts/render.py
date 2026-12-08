"""render - real export of the deck (soffice -> PDF -> PNG per slide) and the checks that need real pixels.

Checks (nothing is estimated here, everything is read back from the rendered PDF / pixels):
  PAGE_COUNT      pdf pages == slides
  GLYPH_BLANK     the PDF text layer has the words but no ink where they should be (missing CJK / symbol fonts)
  OVERFLOW        the rendered words of a text box end below / right of the box (text outgrew its placeholder)
  TEXT_COLLISION  rendered lines uniquely matched to different native objects overlap; review the identified pair
  BLANK_SLIDE     almost no ink although the slide has content
  PICTURE_MISSING pictures in the pptx but no image in the rendered page
  FONT_SUBSTITUTED requested theme font not among the fonts embedded in the PDF (listed, not an error: it explains layout drift)
No renderer -> ok=false with the reason: no preview is ever faked.
"""
from __future__ import annotations

import glob
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import nlib  # noqa: E402

SOFFICE_CANDIDATES = ["soffice", "libreoffice", "/Applications/LibreOffice.app/Contents/MacOS/soffice", os.path.expanduser("~/Applications/LibreOffice.app/Contents/MacOS/soffice"),
                      "/usr/lib/libreoffice/program/soffice", "/opt/libreoffice/program/soffice", "/usr/bin/soffice", "/snap/bin/libreoffice"]


def find_soffice():
    """PSLIDE_SOFFICE=/path/to/soffice overrides the search; PSLIDE_SOFFICE=none disables rendering (used to test the no-renderer path)"""
    ov = os.environ.get("PSLIDE_SOFFICE")
    if ov:
        return None if ov.lower() == "none" else (ov if os.path.exists(ov) else None)
    for c in SOFFICE_CANDIDATES:
        p = shutil.which(c) if os.sep not in c else (c if os.path.exists(c) else None)
        if p:
            return p
    for g in glob.glob("/opt/libreoffice*/program/soffice"):
        return g
    return None


def export_pdf(pptx, outdir, timeout=170):
    """returns {ok, pdf, seconds, error, tool}"""
    exe = find_soffice()
    if not exe:
        return {"ok": False, "error": "no LibreOffice/soffice found on this machine (looked in PATH and the usual install paths)", "tool": None}
    os.makedirs(outdir, exist_ok=True)
    pdf = os.path.join(outdir, Path(pptx).stem + ".pdf")
    t0 = time.time()
    try:
        # A fresh output directory prevents an earlier successful export masking a conversion error.
        with tempfile.TemporaryDirectory(prefix="pslide_lo_", dir=outdir) as tmp:
            profile_uri = (Path(tmp).resolve() / "profile").as_uri()
            cmd = [exe, "--headless", "--norestore", "--nolockcheck", "-env:UserInstallation=" + profile_uri,
                   "--convert-to", "pdf", "--outdir", os.path.abspath(tmp), os.path.abspath(pptx)]
            r = subprocess.run(cmd, capture_output=True, text=True, errors="replace", timeout=timeout)
            converted = Path(tmp) / Path(pdf).name
            if r.returncode or not converted.is_file() or converted.stat().st_size < 500:
                return {"ok": False, "error": "soffice conversion failed (exit %d): %s" % (r.returncode, (r.stderr or r.stdout or "")[-300:]), "tool": exe}
            os.replace(converted, pdf)
    except subprocess.TimeoutExpired:
        return {"ok": False, "error": "soffice timed out after %ds" % timeout, "tool": exe}
    except OSError as e:
        return {"ok": False, "error": "soffice export failed: %s" % e, "tool": exe}
    ver = ""
    try:
        ver = subprocess.run([exe, "--version"], capture_output=True, text=True, timeout=30).stdout.strip()[:60]
    except Exception:
        pass
    return {"ok": True, "pdf": pdf, "seconds": round(time.time() - t0, 1), "tool": exe, "version": ver}


def _mu():
    try:
        import pymupdf  # type: ignore
        return pymupdf
    except Exception:
        try:
            import fitz  # type: ignore
            return fitz
        except Exception:
            return None


def compare_pages(before_pdf, after_pdf, pairs, before_count, after_count):
    """Compare actual PDF pages matched by original slide ID, independent of page order."""
    results = {"pages": [], "error": None}
    if not pairs:
        return results
    mu = _mu()
    if not (mu and before_pdf and after_pdf):
        results["error"] = "Both PDF exports are required to compare source pages"
        return results
    try:
        with mu.open(before_pdf) as before, mu.open(after_pdf) as after:
            if len(before) != before_count or len(after) != after_count:
                results["error"] = "PDF page counts do not match the native slide order"
                return results
            for sid, source, target, can_renumber in pairs:
                old = before[source - 1].get_pixmap(dpi=80, colorspace=mu.csRGB, alpha=False)
                new = after[target - 1].get_pixmap(dpi=80, colorspace=mu.csRGB, alpha=False)
                identical = (old.width, old.height, old.digest) == (new.width, new.height, new.digest)
                status = "pass" if identical else "fail"
                old_rect, new_rect = before[source - 1].rect, after[target - 1].rect
                if not identical and source != target and can_renumber and old_rect == new_rect:
                    # Accept review only when surface changes stay inside the
                    # coordinates of a rendered number that follows page order.
                    from PIL import Image, ImageChops
                    size = (old.width, old.height)
                    if size == (new.width, new.height):
                        delta = ImageChops.difference(Image.frombytes("RGB", size, old.samples),
                                                      Image.frombytes("RGB", size, new.samples)).getbbox()
                        scale = 80 / 72
                        old_numbers = [w for w in before[source - 1].get_text("words") if w[4] == str(source)]
                        new_numbers = [w for w in after[target - 1].get_text("words") if w[4] == str(target)]
                        if delta and any(abs(a[1] - b[1]) <= 2 and abs(a[2] - b[2]) <= 24
                                         and min(a[0], b[0])*scale - 2 <= delta[0]
                                         and min(a[1], b[1])*scale - 2 <= delta[1]
                                         and max(a[2], b[2])*scale + 2 >= delta[2]
                                         and max(a[3], b[3])*scale + 2 >= delta[3]
                                         for a in old_numbers for b in new_numbers):
                            status = "review"
                results["pages"].append({"id": sid, "source_page": source, "output_page": target, "status": status})
    except (OSError, RuntimeError, ValueError) as e:
        results["error"] = "PDF comparison failed: %s" % str(e)[:160]
    return results


def rendered_panel_error(page, box, image_bytes):
    """Compare the source crop with the composited PDF page, including overlays."""
    from io import BytesIO
    from PIL import Image, ImageChops, ImageFilter, ImageStat

    mu = _mu()
    visible = page.get_pixmap(matrix=mu.Matrix(2, 2), clip=box, colorspace=mu.csRGB, alpha=False)
    actual = Image.frombytes("RGB", (visible.width, visible.height), visible.samples)
    with Image.open(BytesIO(image_bytes)) as original:
        expected = original.convert("RGB")
    scale = 360 / max(expected.size)
    dimensions = tuple(max(1, round(length * scale)) for length in expected.size)
    ref, got = (im.resize(dimensions, Image.Resampling.LANCZOS).filter(ImageFilter.GaussianBlur(1))
                for im in (expected, actual))
    delta = ImageChops.difference(ref, got)
    # Sparse plots can have a very low average ink density even when meaningful.
    ink = sum(ImageStat.Stat(ImageChops.invert(ref)).mean) / 3
    if ink < 0.05:
        raise ValueError("the source panel has no measurable visible content")
    return sum(ImageStat.Stat(delta).mean) / (3 * ink)


def check_replacement_pictures(pptx, pdf, ids, versions, strict=False):
    """Verify the final replacement media and rendered evidence on their slides."""
    import hashlib
    from pptx import Presentation

    edits = {(r["slide"], r.get("shape_id")): r for v in versions for r in v.get("ops", [])
             if r["op"] in ("replace_picture", "replace_panel_bundle") and r.get("shape_id") and r["slide"] in ids}
    if not edits:
        return []
    prs = Presentation(pptx)
    mu = _mu()
    try:
        doc = mu.open(pdf) if pdf and mu else None
    except (OSError, RuntimeError, ValueError):
        doc = None
    rows = []
    try:
        for (sid, shape_id), edit in edits.items():
            index = ids.index(sid)
            slide = prs.slides[index]
            matches = [sh for sh in slide.shapes if sh.shape_id == shape_id and hasattr(sh, "image")]
            row = {"id": sid, "shape_id": shape_id, "status": "fail"}
            rows.append(row)
            bundle = edit.get("panel_bundle")
            if edit.get("panel_source"):
                row["source_locator"] = edit["panel_source"]
            if bundle:
                requirement = bundle.get("requirement") or {}
                row.update(requirement_pointer=requirement.get("pointer"), requirement_file=requirement.get("file"),
                           citation=bundle["citation"], caption_verified=False, notes_verified=False)
            if len(matches) != 1:
                row["detail"] = "replacement picture is missing or ambiguous in the delivered PPTX"
                continue
            shape = matches[0]
            digest = hashlib.sha256(shape.image.blob).hexdigest()
            if edit["after"] != "image " + digest or any(
                    getattr(shape, "crop_" + side) for side in ("left", "right", "top", "bottom")):
                row["detail"] = "replacement media hash or its zero-crop source rectangle changed"
                continue
            if doc is None or len(doc) != len(ids):
                row.update(status="unverified", detail="replacement picture needs a corresponding PDF page")
                continue
            page = doc[index]
            sx, sy = page.rect.width / prs.slide_width, page.rect.height / prs.slide_height
            box = mu.Rect(0, 0, shape.width * sx, shape.height * sy) * mu.Matrix(shape.rotation)
            offset = mu.Point((shape.left + shape.width / 2) * sx - (box.x0 + box.x1) / 2,
                              (shape.top + shape.height / 2) * sy - (box.y0 + box.y1) / 2)
            box += (offset.x, offset.y, offset.x, offset.y)
            if not any(all(abs(a - b) <= 2 for a, b in zip(box, item["bbox"])) for item in page.get_image_info()):
                row["detail"] = "rendered PDF has no image at the replacement picture bounds"
                continue
            if edit.get("panel_source"):
                if not page.rect.contains(box) or shape.rotation:
                    row["detail"] = "pixel proof needs an unrotated source panel entirely within the PDF page"
                    continue
                try:
                    error = rendered_panel_error(page, box, shape.image.blob)
                except (OSError, RuntimeError, ValueError) as exc:
                    row["detail"] = "pixel proof could not read the panel: " + str(exc)[:120]
                    continue
                row.update(visual_error=round(error, 4), pdf_box_pt=list(box))
                if error > 0.20:
                    row["detail"] = "rendered panel pixels differ from the source crop (error %.3f); inspect obstruction, clipping or effects" % error
                    continue
            if bundle:
                caption = bundle["caption"]
                candidates = [sh for sh in slide.shapes if sh.shape_id == caption["shape_id"] and sh.has_text_frame]
                if len(candidates) == 1:
                    from template import effective_box
                    sh = candidates[0]
                    bounds = effective_box(slide, sh)
                    if all(value is not None for value in bounds):
                        l, t, w, h = bounds
                        region = mu.Rect(l * sx - 1, t * sy - 1, (l + w) * sx + 1, (t + h) * sy + 1)
                        paras = sh.text_frame.paragraphs
                        phrase = nlib.norm(bundle["caption_text"])
                        if len(paras) >= caption["paragraph"]:
                            text = paras[caption["paragraph"] - 1].text
                            valid = text == caption["after"] if strict else nlib.norm(text).count(phrase) == 1
                            row["caption_verified"] = valid and phrase in nlib.norm(page.get_text(clip=region))
                notes_frame = slide.notes_slide.notes_text_frame if slide.has_notes_slide else None
                if strict:
                    row["notes_verified"] = (notes_frame.text if notes_frame is not None else "") == bundle["notes_after"]
                elif bundle.get("notes_edit"):
                    note_edit = bundle["notes_edit"]
                    row["notes_verified"] = (notes_frame is not None and
                                             len(notes_frame.paragraphs) >= note_edit["paragraph"] and
                                             nlib.norm(notes_frame.paragraphs[note_edit["paragraph"] - 1].text).count(
                                                 nlib.norm(note_edit["text"])) == 1)
                else:
                    row["notes_verified"] = True
                if not (row["caption_verified"] and row["notes_verified"]):
                    row["detail"] = "caption text or speaker notes do not match the verified panel edit"
                    continue
            row.update(status="pass", detail="native source image and PDF bounds match" +
                       (", with verified visible pixels" if "visual_error" in row else "") +
                       (", caption and notes" if bundle else ""))
    finally:
        if doc is not None:
            doc.close()
    return rows


def check_chart_text(pptx, pdf, ids, versions):
    """Read chart-linked phrases from the actual saved deck and rendered pages."""
    from pptx import Presentation
    from template import effective_box

    current_charts, updates = {}, {}
    for version in versions:
        for op in version.get("ops", []):
            chart = op.get("chart_data")
            if not chart or op["slide"] not in ids:
                continue
            key = (op["slide"], op["shape_id"])
            current_charts[key] = chart
            for rec in chart.get("text_updates", []):
                text_key = (rec["shape_id"], rec["paragraph"], rec["cell"], rec["category"], rec["series"])
                updates.setdefault(key, {})[text_key] = rec
    if not updates:
        return []
    prs = Presentation(pptx)
    mu = _mu()
    try:
        doc = mu.open(pdf) if pdf and mu else None
    except (OSError, RuntimeError, ValueError):
        doc = None
    results = []
    try:
        for (sid, chart_id), records in updates.items():
            index = ids.index(sid)
            slide = prs.slides[index]
            chart = current_charts[sid, chart_id]
            values = {(r["category"], series): value for r in chart["rows"]
                      for series, value in zip(chart["series"], r["values"])}
            for rec in records.values():
                shape_id = rec["shape_id"]
                phrase = nlib.norm(rec["phrase"])
                row = {"id": sid, "chart_id": chart_id, "shape_id": shape_id,
                       "cell": rec["cell"], "csv_line": rec["csv_line"], "column": rec["column"],
                       "status": "fail", "detail": "stored phrase does not match the current editable deck"}
                results.append(row)
                if values.get((rec["category"], rec["series"])) != float(rec["value"]):
                    row["detail"] = "a later chart update changed the cited value without refreshing this phrase"
                    continue
                cell = None
                if shape_id is None:
                    frame = slide.notes_slide.notes_text_frame if slide.has_notes_slide else None
                else:
                    shape = next((s for s in slide.shapes if s.shape_id == shape_id), None)
                    frame = shape.text_frame if shape is not None and shape.has_text_frame else None
                    if rec["cell"]:
                        frame = None
                        if shape is not None and shape.has_table:
                            r, c = (int(i) - 1 for i in rec["cell"].split(","))
                            if r < len(shape.table.rows) and c < len(shape.table.columns):
                                cell = shape.table.cell(r, c)
                                frame = None if cell.is_spanned else cell.text_frame
                p = rec["paragraph"] - 1
                if frame is None or p >= len(frame.paragraphs) or nlib.norm(frame.paragraphs[p].text).count(phrase) != 1:
                    continue
                if shape_id is None:
                    row.update(status="pass", detail="sourced phrase found in the native speaker notes")
                elif doc is None or len(doc) != len(ids):
                    row.update(status="unverified", detail="no matching PDF page for the sourced phrase")
                else:
                    page = doc[index]
                    left, top, width, height = effective_box(slide, shape)
                    if None in (left, top, width, height):
                        row["detail"] = "the editable object's PDF bounds could not be identified"
                        continue
                    if cell is not None:
                        columns, rows = shape.table.columns, shape.table.rows
                        left += sum(columns[i].width for i in range(c))
                        top += sum(rows[i].height for i in range(r))
                        width = sum(columns[i].width for i in range(c, c + cell.span_width))
                        height = sum(rows[i].height for i in range(r, r + cell.span_height))
                    sx = page.rect.width / prs.slide_width
                    sy = page.rect.height / prs.slide_height
                    box = mu.Rect(left * sx - 1, top * sy - 1, (left + width) * sx + 1,
                                  (top + height) * sy + 1)
                    if phrase in nlib.norm(page.get_text(clip=box)):
                        row.update(status="pass", detail="sourced phrase found in the editable object and PDF")
                    else:
                        row["detail"] = "sourced phrase is missing from its rendered PDF object"
    finally:
        if doc is not None:
            doc.close()
    return results


def _norm_font(n):
    n = re.sub(r"^[A-Z]{6}\+", "", n or "")
    n = re.sub(r"[-_,](Regular|Bold|Italic|Oblique|Roman|Medium|Light|BoldItalic|MT|PS)\b", "", n, flags=re.I)
    return re.sub(r"[^a-z0-9]", "", n.lower())


def text_collisions(page, slide):
    """Return pairs of native shapes whose uniquely identifiable PDF text lines intersect."""
    def letters(value):
        return re.sub(r"[\W_]+", "", value).casefold()

    sources = {}
    for shape in slide.shapes:
        if shape.has_text_frame:
            values = [p.text for p in shape.text_frame.paragraphs]
        elif shape.has_table:
            values = [cell.text for cell in shape.table.iter_cells()]
        else:
            continue
        sources[shape.shape_id] = [letters(s) for s in values if s.strip()]
    positioned = []
    for block in page.get_text("dict", flags=_mu().TEXTFLAGS_DICT & ~_mu().TEXT_PRESERVE_IMAGES)["blocks"]:
        for line in block.get("lines", []):
            if tuple(line.get("dir", (1, 0))) != (1, 0):
                continue
            content = letters("".join(span["text"] for span in line["spans"]))
            if len(content) < 4:
                continue
            owners = [sid for sid, values in sources.items() if any(content in value for value in values)]
            if len(owners) == 1:
                positioned.append((line["bbox"], owners[0]))
    pairs = set()
    for i, ((l, t, r, b), owner) in enumerate(positioned):
        for (l2, t2, r2, b2), other in positioned[:i]:
            if owner == other:
                continue
            width = min(r, r2) - max(l, l2)
            height = min(b, b2) - max(t, t2)
            if width > max(8, .18 * min(r - l, r2 - l2)) and height > .58 * min(b - t, b2 - t2):
                pairs.add(tuple(sorted((owner, other))))
    return sorted(pairs)


def prune_previews(outdir, pages):
    """Remove only numbered previews that do not belong to the current export."""
    folder = Path(outdir) / "preview"
    if folder.is_dir() and not folder.is_symlink():
        expected = {"slide-%02d.png" % n for n in range(1, pages + 1)}
        for file in folder.iterdir():
            if re.fullmatch(r"slide-\d+\.png", file.name) and file.name not in expected and file.is_file():
                file.unlink()


def check(pptx, pdf, outdir, dpi=80):
    """-> report dict (see module doc); also writes outdir/preview/slide-NN.png"""
    from pptx import Presentation
    from template import effective_box
    mu = _mu()
    rep = {"ok": True, "pages": 0, "slides": [], "issues": [], "fonts_rendered": [], "fonts_requested": [], "unverified_boxes": 0}
    if mu is None:
        rep.update(ok=False, error="pymupdf missing: cannot read the rendered PDF")
        return rep
    prs = Presentation(pptx)
    doc = mu.open(pdf)
    rep["pages"] = len(doc)
    n = len(prs.slides)

    def add(level, code, slide, msg, **kw):
        d = {"level": level, "code": code, "slide": slide, "msg": msg}
        d.update(kw)
        rep["issues"].append(d)
    if len(doc) != n:
        add("error", "PAGE_COUNT", None, "pptx has %d slides but the PDF has %d pages" % (n, len(doc)))
    pv = os.path.join(outdir, "preview")
    os.makedirs(pv, exist_ok=True)
    prune_previews(outdir, min(n, len(doc)))
    rendered_fonts = set()
    for i in range(min(n, len(doc))):
        page = doc[i]
        sl = prs.slides[i]
        sid = i + 1
        scale = page.rect.width / (prs.slide_width / 12700.0)
        pix = page.get_pixmap(matrix=mu.Matrix(dpi / 72.0, dpi / 72.0), alpha=False)
        png = os.path.join(pv, "slide-%02d.png" % sid)
        pix.save(png)
        try:
            import numpy as np
            arr = np.frombuffer(pix.samples, dtype=np.uint8).reshape(pix.height, pix.width, pix.n)[:, :, :3].astype(int)
        except Exception:
            arr = None
        for f in page.get_fonts():
            rendered_fonts.add(f[3])
        try:  # keep words that spill past the page edge: that is exactly what an overflow check must see
            words = page.get_text("words", flags=mu.TEXTFLAGS_WORDS & ~mu.TEXT_MEDIABOX_CLIP)
        except Exception:
            words = page.get_text("words")
        k = dpi / 72.0
        ink_frac = None
        if arr is not None:
            ink_frac = float((arr.min(axis=2) < 235).mean())
        # glyph blanks: words in the text layer with no contrast at their position
        blank, tested, sample = 0, 0, []
        if arr is not None:
            for w in words[:500]:
                x0, y0, x1, y1 = [int(round(v * k)) for v in w[:4]]
                x0, y0 = max(x0, 0), max(y0, 0)
                x1, y1 = min(max(x1, x0 + 1), pix.width), min(max(y1, y0 + 1), pix.height)
                reg = arr[y0:y1, x0:x1]
                if reg.size == 0 or (y1 - y0) < 4:
                    continue
                tested += 1
                if int(reg.max() - reg.min()) < 28:
                    blank += 1
                    if len(sample) < 4:
                        sample.append(w[4])
        if tested >= 3 and blank / tested >= 0.25:
            add("error", "GLYPH_BLANK", sid, "%d of %d words have no visible glyphs (missing font for e.g. %s)" % (blank, tested, ", ".join(sample)), words=sample)
        # blank slide
        has_content = any((sh.has_text_frame and sh.text_frame.text.strip()) or
                          sh.shape_type == 13 or sh.has_chart or sh.has_table for sh in sl.shapes)
        if ink_frac is not None and ink_frac < 0.004 and has_content and tested == blank:
            add("error", "BLANK_SLIDE", sid, "slide has content but the rendered page is blank")
        # pictures
        npics = sum(1 for sh in sl.shapes if sh.shape_type == 13)
        try:
            nimg = len(page.get_image_info())
        except Exception:
            nimg = npics
        if npics and nimg < npics:
            add("error", "PICTURE_MISSING", sid, "%d pictures in the slide, %d images in the rendered page" % (npics, nimg))
        for first, second in text_collisions(page, sl):
            add("warn", "TEXT_COLLISION", sid, "Rendered text of shapes #%d and #%d overlaps; inspect the slide preview" % (first, second),
                shape_ids=[first, second])
        # overflow per text box
        order = sorted(words, key=lambda w: (round(w[1] / 6), w[0]))
        for sh in sl.shapes:
            if not sh.has_text_frame or sh.shape_type == 13:
                continue
            text = sh.text_frame.text.strip()
            if not text or sh.left is None:
                continue
            toks = text.split()
            if len(toks) < 2 and len(text) < 6:
                continue
            geometry = effective_box(sl, sh)
            if None in geometry:
                rep["unverified_boxes"] += 1
                continue
            L, T, W, H = [v / 12700.0 * scale for v in geometry]
            pool = [w for w in order if w[0] >= L - 6 and w[2] <= L + W + 40 and w[3] >= T - 6 and w[1] <= T + H + 400]
            matched, ptr = [], 0
            cjk = bool(nlib.CJK_RE.search(text))
            if cjk:
                chars = re.sub(r"\s+", "", text)
                buf = ""
                for w in pool:
                    if re.sub(r"\s+", "", w[4]) and re.sub(r"\s+", "", w[4]) in chars[len(buf):len(buf) + len(w[4]) + 8]:
                        matched.append(w)
                        buf += re.sub(r"\s+", "", w[4])
                total = len(chars)
                ok_match = len(buf) >= 0.7 * total
            else:
                nm = 0
                for w in pool:
                    for j in range(0, 4):  # tolerate a token the renderer split or hyphenated differently
                        if ptr + j < len(toks) and w[4] == toks[ptr + j]:
                            matched.append(w)
                            ptr += j + 1
                            nm += 1
                            break
                ok_match = nm >= max(2, 0.6 * len(toks))
            if not ok_match or not matched:
                rep["unverified_boxes"] += 1
                continue
            bottom = max(w[3] for w in matched)
            right = max(w[2] for w in matched)
            if bottom > T + H + 2.0:
                add("error", "OVERFLOW", sid, "text of '%s' runs %.0fpt below its box (%s...)" % (sh.name, bottom - (T + H), text[:40].replace("\n", " ")), shape=sh.name, shape_id=sh.shape_id, over_pt=round(bottom - (T + H), 1))
            if right > L + W + 3.0:
                add("warn", "OVERFLOW_X", sid, "text of '%s' sticks out %.0fpt to the right" % (sh.name, right - (L + W)), shape=sh.name)
            if bottom > page.rect.height - 1 or right > page.rect.width - 1:
                add("error", "OFF_PAGE", sid, "text of '%s' leaves the page" % sh.name, shape=sh.name, shape_id=sh.shape_id)
        rep["slides"].append({"n": sid, "png": png, "ink": None if ink_frac is None else round(ink_frac, 4), "words": len(words), "images": nimg})
    rep["fonts_rendered"] = sorted({re.sub(r"^[A-Z]{6}\+", "", f) for f in rendered_fonts})
    req = set()
    try:
        from template import analyze
        th = analyze(pptx)["theme"].get("fonts", {})
        for kind in ("major", "minor"):
            for key in ("latin", "ea"):
                v = (th.get(kind) or {}).get(key)
                if v:
                    req.add(v)
    except Exception:
        pass
    rep["fonts_requested"] = sorted(req)
    rnorm = {_norm_font(f) for f in rep["fonts_rendered"]}
    for f in sorted(req):
        nf = _norm_font(f)
        if nf and not any(nf in r or r in nf for r in rnorm if r):
            add("info", "FONT_SUBSTITUTED", None, "theme font '%s' is not among the fonts embedded in the PDF (rendered with: %s)" % (f, ", ".join(rep["fonts_rendered"][:5])))
    rep["errors"] = sum(1 for x in rep["issues"] if x["level"] == "error")
    doc.close()
    rep["warnings"] = sum(1 for x in rep["issues"] if x["level"] == "warn")
    return rep
