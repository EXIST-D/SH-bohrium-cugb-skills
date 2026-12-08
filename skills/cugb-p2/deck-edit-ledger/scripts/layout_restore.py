"""Reposition a simple academic slide inside its existing layout's body placeholder."""
import re

from deck import shape_kind
from template import effective_box

PT = 12700


def role_of(shape):
    kind = shape_kind(shape)
    if kind == "text":
        text = shape.text.strip()
        if shape.name.lower().startswith("caption ") or re.match(r"^(fig(?:ure)?\.?|table|图|表)\s*\d+", text, re.I):
            return "caption"
        if shape.name.lower() == "source line" or re.match(r"^(sources?|来源|资料来源)\s*[:：]", text, re.I):
            return "source"
    if shape.shape_type == 13 or shape.has_table:
        return "media"
    return kind


def boxes(slide, slide_width, slide_height, allowed):
    roles = {}
    fixed = []
    for shape in slide.shapes:
        role = role_of(shape)
        if role in ("footer", "title"):
            fixed.append(shape)
            continue
        if role not in ("body", "media", "caption", "source") or role in roles or shape.rotation:
            raise ValueError("ambiguous or unsupported object '%s'; use place_shape for individual targets" % shape.name)
        if role == "body" and not shape.has_text_frame:
            raise ValueError("body placeholder has no editable text frame")
        roles[role] = shape
    if "body" not in roles or ("caption" in roles and "media" not in roles):
        raise ValueError("layout restoration requires one body and a media object for any caption")
    wanted = {s.shape_id for s in roles.values()}
    if len(wanted) != len(roles) or wanted.intersection(s.shape_id for s in fixed):
        raise ValueError("content shape IDs are ambiguous on this slide")
    if allowed:
        tokens = re.split(r"[\s,]+", allowed.strip())
        if not all(re.fullmatch(r"#\d+", item) for item in tokens) or {int(item[1:]) for item in tokens} != wanted:
            raise ValueError("shapes must match all content objects on this slide: " + " ".join("#%d" % i for i in sorted(wanted)))
    slots = [s for s in slide.slide_layout.placeholders if shape_kind(s) == "body"]
    if len(slots) != 1:
        raise ValueError("layout needs one identifiable body slot; use place_shape for custom layouts")
    box = [getattr(slots[0], attr) for attr in ("left", "top", "width", "height")]
    if None in box:
        raise ValueError("template body has no usable geometry")
    x, y, w, h = box
    if x < 0 or y < 0 or x+w > slide_width or y+h > slide_height or w < 120*PT or h < 64*PT:
        raise ValueError("template body is too small or outside the canvas")
    for shape in fixed:
        fx, fy, fw, fh = effective_box(slide, shape)
        if None in (fx, fy, fw, fh) or (min(x+w, fx+fw) > max(x, fx) and min(y+h, fy+fh) > max(y, fy)):
            raise ValueError("template body intersects a title/footer or its position is unknown")
    gap = min(10*PT, int(.04*h))
    text_width = int((w-gap)*.45) if "media" in roles else w
    source_height = min(28*PT, max(18*PT, int(.10*h))) if "source" in roles else 0
    body_height = h-source_height-gap if source_height else h
    placements = [(roles["body"], (x, y, text_width, body_height))]
    if source_height:
        placements.append((roles["source"], (x, y+h-source_height, text_width, source_height)))
    if "media" not in roles:
        return placements
    media = roles["media"]
    mx, mw = x+text_width+gap, w-text_width-gap
    cap_h = min(40*PT, max(24*PT, int(.15*h))) if "caption" in roles else 0
    avail = h-cap_h-gap if cap_h else h
    if media.has_table:
        mh = min(avail, 24*PT*len(media.table.rows))
        if mh / len(media.table.rows) < 16*PT or mw / len(media.table.columns) < 32*PT:
            raise ValueError("table is too dense for this slot; use a dedicated table slide")
        width = mw
    else:
        if not media.width or not media.height:
            raise ValueError("picture has no visible extent")
        scale = min(mw/media.width, avail/media.height)
        width, mh = round(media.width*scale), round(media.height*scale)
    top = y+(avail-mh)//2
    placements.append((media, (mx+(mw-width)//2, top, width, mh)))
    if cap_h:
        placements.append((roles["caption"], (mx, top+mh+gap, mw, cap_h)))
    return placements


def resize_grid(items, attr, extent):
    """Scale cumulative boundaries to avoid rounding drift, retaining relative row/column widths."""
    sizes = [getattr(item, attr) for item in items]
    total = sum(sizes)
    if not total:
        raise ValueError("table has a zero-sized grid")
    position = boundary = 0
    for item, size in zip(items, sizes):
        position += size
        end = round(position*extent/total)
        setattr(item, attr, end-boundary)
        boundary = end
