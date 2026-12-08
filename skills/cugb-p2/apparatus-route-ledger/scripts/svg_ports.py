"""Endpoint-aware SVG revisions in root viewBox coordinates for affine apparatus drawings."""
import math
import re

import numpy as np

from domain_evidence import CLAUSES, _UNKNOWN_VALUE, transfer_order
from nlib import split_sentences
from svg_plan import evidence, require, style, tag


NUMBER = r"[-+]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][-+]?\d+)?"


def transform(value):
    matrix = np.eye(3)
    while value.strip(" ,\t\r\n"):
        part = re.match(r"[\s,]*([a-zA-Z]+)\s*\(([^()]*)\)", value)
        require(part, "Unsupported SVG transform: " + value)
        name, args = part.groups()
        require(not re.sub(NUMBER, "", args).strip(" ,\t\r\n"), "Invalid transform numbers")
        v = [float(n) for n in re.findall(NUMBER, args)]
        m = np.eye(3)
        if name == "matrix" and len(v) == 6:
            a,b,c,d,x,y = v
            m = np.array([[a,c,x],[b,d,y],[0,0,1]])
        elif name == "translate" and len(v) in (1,2):
            m[:2,2] = [v[0], v[1] if len(v)==2 else 0]
        elif name == "scale" and len(v) in (1,2):
            m[0,0],m[1,1] = v[0],v[-1]
        elif name == "rotate" and len(v) in (1,3):
            angle = math.radians(v[0])
            c,s = math.cos(angle),math.sin(angle)
            m[:2,:2] = [[c,-s],[s,c]]
            if len(v)==3:
                origin = np.array(v[1:])
                m[:2,2] = origin - m[:2,:2] @ origin
        elif name in ("skewX","skewY") and len(v)==1:
            i,j = (0,1) if name=="skewX" else (1,0)
            m[i,j] = math.tan(math.radians(v[0]))
        else:
            raise ValueError("Unsupported affine transform: " + part.group())
        matrix = matrix @ m
        value = value[part.end():]
    require(np.isfinite(matrix).all(), "Non-finite SVG transform")
    return matrix


def root_matrix(el):
    m = np.eye(3)
    for ancestor in reversed([el, *el.iterancestors()][:-1]):
        require(tag(ancestor) != "svg" and not re.search(r"(?:^|;)\s*transform",ancestor.get("style",""),re.I),
                "Nested viewport or CSS transform: inspect original geometry")
        m = m @ transform(ancestor.get("transform",""))
    return m


def point(value):
    p = np.asarray(value, dtype=float)
    require(p.shape == (2,) and np.isfinite(p).all(), "Expected a finite coordinate pair")
    return np.array([*p,1.])


def port(ref, ids):
    el = ids[ref["id"]]
    if "at" in ref:
        p = ref["at"]
    elif tag(el) in ("ellipse","circle"):
        p = [el.get("cx","0"), el.get("cy","0")]
    elif tag(el)=="rect":
        p = [float(el.get("x",0))+float(el.get("width"))/2, float(el.get("y",0))+float(el.get("height"))/2]
    else:
        raise ValueError("Supply local at:[x,y] for port " + ref["id"])
    return root_matrix(el) @ point(p)


def local_markers(line):
    markers = dict.fromkeys(("start","mid","end"))
    for el in reversed([line,*line.iterancestors()]):
        fields = list(el.attrib.items())
        fields += [f.split(":",1) for f in el.get("style","").split(";") if ":" in f]
        for key,value in fields:
            key = key.strip()
            if key not in ("marker","marker-start","marker-mid","marker-end"):
                continue
            value = value.replace("!important","").strip()
            match = re.fullmatch(r"url\(\s*['\"]?#([\w.-]+)['\"]?\s*\)",value)
            require(match or value=="none","Browser needed for marker style")
            for side in (markers if key=="marker" else [key.split("-")[1]]):
                markers[side] = match.group(1) if match else None
    return list(markers.values())


_FORWARD = re.compile(r"\s*(?:→|->|=>|流向|送往|接至)\s*")
_ORIGIN = re.compile(r"(?:\bfrom\s+(?:(?:the|an?)\s+)?|从|由)\s*$", re.I)
_DESTINATION = re.compile(r"\s*(?:\bto\b|into|至|向)\s*(?:(?:the|an?)\s+)?", re.I)
_UNCONFIRMED = re.compile(r"\b(?:no|not|never|neither|cannot|may|might|could|possibly|whether|unknown|unconfirmed|undetermined)\b|"
                         r"n['’]t\b|并未|未向|未送|未传|没有|可能|或许|未知|尚不明确|待确认|未报告", re.I)


def direction_claims(text, quote, names):
    """Read the assertion around the quoted text, including signs before the quote."""
    patterns = [re.compile(r"(?<![A-Za-z0-9_])" + re.escape(name) + r"(?![A-Za-z0-9_])", re.I)
                for name in names]
    sentences = [sentence for line in text.splitlines() for sentence in split_sentences(line)
                 if quote in sentence]
    states = set()
    for sentence in sentences:
        for clause in CLAUSES.split(sentence):
            for origin in patterns[0].finditer(clause):
                for dest in patterns[1].finditer(clause):
                    left, right = sorted((origin, dest), key=lambda match: match.start())
                    if left.end() > right.start():
                        continue
                    between = clause[left.end():right.start()]
                    before = clause[:left.start()]
                    explicit = _FORWARD.fullmatch(between) or (
                        _ORIGIN.search(before) and _DESTINATION.fullmatch(between))
                    sender_first = True if explicit else transfer_order(clause, left, right)
                    if sender_first is None:
                        continue
                    without_names = before + " " + between + " " + clause[right.end():]
                    if _UNCONFIRMED.search(_UNKNOWN_VALUE.sub(" ", without_names)):
                        states.add("unconfirmed")
                    elif (origin.start() < dest.start()) == sender_first:
                        states.add("reported")
                    else:
                        states.add("reverse")
    return states


def text_fields(value):
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict):
        for field in value.values():
            yield from text_fields(field)
    elif isinstance(value, list):
        for field in value:
            yield from text_fields(field)


def route_direction(value, citation, names, arrow):
    """Agree with the authoritative port pair and the requested visible direction."""
    if isinstance(value, dict):
        require(tuple(value.get(side) for side in ("from", "to")) == names,
                "Port pair conflicts with cited row")
        direction = value.get("direction")
        if arrow is None:
            require(direction == "unknown", "An unmarked route needs a cited row with direction=unknown")
            return "unknown"
        require(direction in (None, "reported"), "Source row does not confirm a directed port pair")
        require(value.get("state", "active") == "active", "Source row does not mark the directed transfer active")
        # Also catch a denial or a reverse transfer when the cited value is a note.
        quote = citation["quote"].strip()
        claims = {claim for field in text_fields(value) if quote in field
                  for claim in direction_claims(field, quote, names)}
        require(not (claims - {"reported"}), "The quoted transfer is denied, tentative or reversed")
    else:
        require(arrow is not None, "An unmarked route needs a cited row with direction=unknown")
        require(direction_claims(value, citation["quote"].strip(), names) == {"reported"},
                "Directed port pair is not supported by one confirmed forward transfer")
    return "reported"


def reconnect(tree, ids, route, inp, claimed):
    target = route["id"]
    line = ids[target]
    require(tag(line) == "path" and target not in claimed, "Select one unique path for each connection")
    claimed.add(target)
    old = route["old"]["d"]
    require(line.get("d") == old, "Stale path geometry for " + target)
    evidence_row, citation = evidence(inp, route["citation"])
    src, dst = route["from"], route["to"]
    require(src["id"] != dst["id"], "Select distinct endpoints")
    arrow = route["arrow"]
    names = tuple(ref.get("name", ref["id"]) for ref in (src, dst))
    require(all(isinstance(name, str) and name.strip() for name in names) and
            names[0].casefold() != names[1].casefold(), "Use distinct source port names")
    direction = route_direction(evidence_row, citation, names, arrow)
    if arrow is not None:
        require(isinstance(arrow, str) and re.fullmatch(r"[\w.-]+", arrow) and
                tag(ids[arrow]) == "marker", "Invalid arrow marker")
    import svg_browser
    try:
        observed = svg_browser.measure(tree, route)
    except (ImportError, OSError):
        observed = None
    if observed:
        ends = [point(v) for v in observed["ports"]]
        m = np.array(observed["matrix"])
        if "old_markers" in route:
            require(observed["markers"] == route["old_markers"], "Stale arrow markers for " + target)
    else:
        for css in tree.xpath("//*[local-name()='style']"):
            require(not re.search(r"(?:[;{]\s*)(?:transform(?:-origin)?|[cr]?[xy]|width|height|d)\s*:",css.text or "",re.I),
                    "Browser needed to resolve stylesheet geometry")
            if "old_markers" in route:
                require(not re.search(r"\bmarker(?:-(?:start|mid|end))?\s*:",css.text or ""), "Browser needed to verify stylesheet markers")
        if "old_markers" in route:
            require(local_markers(line)==route["old_markers"], "Stale arrow markers for " + target)
        ends = [port(src,ids),port(dst,ids)]
        m = root_matrix(line)
    world = [ends[0], *[point(v) for v in route.get("via",[])], ends[1]]
    require(all(np.linalg.norm(b - a) > 1e-6 for a, b in zip(world, world[1:])),
            "Adjacent route points must be distinct")
    require(abs(np.linalg.det(m))>1e-12, "Connection transform is singular")
    inv = np.linalg.inv(m)
    pairs = [(inv @ p)[:2] for p in world]
    xy = [[float(format(x,".12g")) for x in v] for v in pairs]
    path = " ".join(("M" if i==0 else "L")+" ".join(map(str,v)) for i,v in enumerate(xy))
    line.set("d",path)
    for side in ("start","mid","end"):
        style(line,"marker-"+side,"url(#"+arrow+")" if side=="end" and arrow is not None else "none")
    if observed:
        final = svg_browser.measure(tree,route)
        errors = [math.dist(p,q) for p,q in zip(final["ports"],final["points"])]
        require(final["markers"] == [None, None, arrow], "Computed arrows disagree with direction")
    else:
        errors = [float(np.linalg.norm((m @ point(xy[i]) - world[i])[:2])) for i in (0,-1)]
    require(max(errors)<0.001,"Endpoint round-trip error exceeds 0.001 SVG units")
    return dict(op="reconnect",target=target,source=citation,from_port=src["id"],to_port=dst["id"],
                before=old,after=path,world_endpoints=[world[i][:2].tolist() for i in (0,-1)],
                endpoint_errors=errors,arrow_end=arrow,direction=direction,
                geometry_check="browser" if observed else "affine")
