"""talk - the talk-organisation layer on top of the evidence ledger.

A talk is shaped by its goal, its audience and its clock. This module makes those explicit and checkable:
  brief      goal / success test / audience + expertise / likely concerns / minutes / narrative
  per slide  seconds (the time budget), strength (strong | moderate | weak | none) and plain-word glosses
  qa         a question bank (mechanism / data / control / limitation) with anchored answers and the slide to jump to
  omit       what was left out of the paper and why (the selection record)
Strength is checked against what the cited text can support (hedged sentences, no data of this paper, derived values cap it);
a conclusion can never be stronger than the weakest result it rests on. Nothing here calls a model.
"""
from __future__ import annotations

import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import evid  # noqa: E402
import nlib  # noqa: E402
import plan as planlib  # noqa: E402

STRENGTH = {"none": 0, "weak": 1, "moderate": 2, "strong": 3}
RANK = {v: k for k, v in STRENGTH.items()}
QA_CATS = ("mechanism", "data", "control", "limitation", "scope")
CORE_CATS = ("mechanism", "data", "control", "limitation")
EXPERTISE = ("novice", "mixed", "expert")
WPM_EN, CPM_ZH = 130.0, 220.0


# ------------------------------------------------------------------------------------------------ block parsing
def brief_from_block(b):
    f = {}
    for k, v in b["fields"]:
        f[k] = v.strip()
    out = {"goal": f.get("goal", ""), "success_test": f.get("success_test", f.get("test", "")), "venue": f.get("venue", ""), "audience": f.get("audience", ""),
           "expertise": (f.get("expertise") or "").lower().split()[0] if f.get("expertise") else "", "concerns": [x.strip() for x in re.split(r"[;,，；]", f.get("concerns", "")) if x.strip()],
           "minutes": None, "narrative": f.get("narrative", ""), "conclusion_cap": (f.get("conclusion_cap") or f.get("strength_cap") or "").lower()}
    m = re.search(r"\d+(?:\.\d+)?", f.get("minutes", "") or f.get("duration", ""))
    if m:
        out["minutes"] = float(m.group(0))
    return out


def qa_from_block(b, auto_id):
    f = {k: v for k, v in b["fields"]}
    ans, anch = planlib.split_anchors(f.get("a", f.get("answer", "")))
    q = f.get("q", f.get("question", ""))
    return {"id": b["id"] or auto_id, "category": (f.get("category") or "data").lower(), "q": q.strip(), "a": ans.strip(), "anchors": anch, "jump": (f.get("jump") or "").strip(), "concern": f.get("concern", "").strip()}


def omit_from_block(b):
    out = []
    for raw in b["bullets"]:
        item, _, reason = raw.partition("::")
        item = item.strip().lstrip("@")
        if item:
            out.append({"item": item, "reason": reason.strip()})
    for k, v in b["fields"]:
        if k == "item":
            out.append({"item": v.strip().lstrip("@"), "reason": next((vv.strip() for kk, vv in b["fields"] if kk == "reason"), "")})
    return out


# ------------------------------------------------------------------------------------------------ strength
def evidence_ceiling(s, ix):
    """highest strength the slide's cited evidence can carry, with the reasons that cap it"""
    cites = []
    for a in planlib.slide_anchors(s):
        r = ix.resolve(a)
        if r:
            r = dict(r)
            sec_id = r.get("section") or (ix.figs.get(a) or ix.tabs.get(a) or {}).get("section")
            r["role"] = (ix.sections.get(sec_id) or {}).get("role")
            cites.append(r)
    if not cites:
        return 0, ["no resolvable evidence"]
    why, ceil = [], 3
    own = [c for c in cites if (c["kind"] in ("figure",) and c.get("hint") == "own") or c["kind"] == "table"
           or (c["kind"] == "text" and c.get("role") in ("result", "abstract", "discussion", "conclusion") and re.search(r"\d", c["text"]))]
    if not own and s["role"] != "conclusion":  # a conclusion rests on the result slides (checked against them), not on numbers of its own
        ceil = 1
        why.append("no data of this paper is cited (only background, method or prior work)")
    texts = [c["text"] for c in cites if c["kind"] == "text"]
    sents = [x for t in texts for x in nlib.split_sentences(t)]
    if sents:
        hedged = sum(1 for x in sents if nlib.HEDGE.search(x))
        if hedged / len(sents) >= 0.5:
            ceil = min(ceil, 2)
            why.append("%d of %d cited sentences are hedged (may / suggest / approximately...)" % (hedged, len(sents)))
    if any(b.get("derived") for b in s["bullets"]):
        ceil = min(ceil, 2)
        why.append("contains a value you computed (!derived)")
    if s.get("figure") and (s["figure"].get("kind") in ("schematic", "prior")):
        ceil = min(ceil, 1)
        why.append("the figure is a %s, not data of this paper" % s["figure"].get("kind"))
    return ceil, why


def verify_talk_slide(s, ix, brief, limits):
    issues = []

    def add(level, code, msg):
        issues.append({"slide": s["id"], "level": level, "code": code, "msg": msg})
    role = s["role"]
    st = s.get("strength") or ""
    if st and st not in STRENGTH:
        add("error", "BAD_STRENGTH", "strength '%s' is not strong | moderate | weak | none" % st)
        st = ""
    if role in ("result", "conclusion") and not st:
        add("warn", "STRENGTH_MISSING", "say how strong the evidence for this claim is (strength: strong | moderate | weak)")
    if st and role not in ("title", "section"):
        ceil, why = evidence_ceiling(s, ix)
        if STRENGTH[st] > ceil:
            add("error", "STRENGTH_OVERSTATED", "'%s' is more than the cited evidence supports (it supports at most '%s': %s)" % (st, RANK[ceil], "; ".join(why) or "evidence thin"))
        elif ceil - STRENGTH[st] >= 2 and role == "result":
            add("info", "STRENGTH_UNDERSTATED", "evidence would support '%s', you said '%s'" % (RANK[ceil], st))
    if role == "limitation" and st not in ("", "none", "weak"):
        add("warn", "LIMITATION_STRENGTH", "a limitation slide should not claim strength")
    sec = s.get("seconds")
    if "invalid_seconds" in s:
        add("error", "INVALID_SECONDS", "%r is not a valid time slot. Use seconds, minutes or m:ss. Main slides need a positive slot." % s["invalid_seconds"])
    if sec:
        estimate = voice_seconds(s)
        if estimate > sec * 1.25:
            add("warn" if role == "backup" else "error", "NOTES_LONGER_THAN_TIME",
                "notes, definitions and transition take an estimated %d s; the slide has %d s" % (estimate, sec))
        if sec > 300:
            add("warn", "LONG_SLIDE", "%d s on one slide: split it or cut it" % sec)
    return issues


# ------------------------------------------------------------------------------------------------ deck level
ACR = re.compile(r"\b[A-Z][A-Z0-9]{1,}[a-z]?\b")


def _main(slides):
    return [x for x in planlib.order_slides(slides) if x["role"] != "backup"]


def voice_seconds(slide):
    notes = " ".join(filter(None, [slide.get("notes"), slide.get("transition"),
                                   *(g["plain"] for g in slide.get("gloss", []))]))
    cjk = re.findall(r"[\u3400-\u9fff]", notes)
    words = re.findall(r"\b[A-Za-z0-9]+(?:['’-][A-Za-z0-9]+)*\b", notes)
    return round(60 * (len(cjk) / CPM_ZH + len(words) / WPM_EN))


def clock(plan, constraints):
    minutes = (constraints or {}).get("duration_min") or (plan.get("brief") or {}).get("minutes")
    budget = round(minutes * 60) if minutes else None
    reserve = (constraints or {}).get("qa_seconds", 0)
    return minutes, budget, reserve, budget - reserve if budget is not None else None


def check_talk(plan, ix, constraints, limits):
    issues = []

    def add(level, code, msg, slide=None):
        issues.append({"slide": slide, "level": level, "code": code, "msg": msg})
    brief = plan.get("brief") or {}
    slides = plan["slides"]
    main = _main(slides)
    minutes, budget, reserve, main_budget = clock(plan, constraints)
    if minutes and brief.get("minutes") and abs(minutes * 60 - brief["minutes"] * 60) >= 1:
        add("error", "BRIEF_DURATION_CONFLICT", "workorder allows %g min; correct the %g min brief and rehearse again" % (minutes, brief["minutes"]))
    miss = [k for k, v in (("goal", brief.get("goal")), ("audience", brief.get("audience")), ("expertise", brief.get("expertise")), ("minutes", minutes)) if not v]
    if miss:
        add("error", "BRIEF_INCOMPLETE", "the brief lacks: %s (send `=== brief`: goal, success_test, audience, expertise, concerns, minutes)" % ", ".join(miss))
    if brief.get("expertise") and brief["expertise"] not in EXPERTISE:
        add("error", "BAD_EXPERTISE", "expertise '%s' is not novice | mixed | expert" % brief["expertise"])
    if brief.get("goal") and nlib.wcount(brief["goal"]) < 6:
        add("warn", "VAGUE_GOAL", "the goal is very short: state what the audience should believe, decide or do after the talk")
    if brief.get("goal") and not brief.get("success_test"):
        add("warn", "NO_SUCCESS_TEST", "add success_test: how you would check the goal was met (e.g. 'the panel can restate the novelty in one sentence')")
    # time budget
    secs = [(x["id"], x.get("seconds")) for x in main]
    missing = [sid for sid, value in secs if not value]
    if missing:
        add("error", "NO_SECONDS", "main slides without a positive time slot: %s" % ", ".join(missing))
    total_s = sum(value for _, value in secs if value)
    if budget is not None and main_budget <= 0:
        add("error", "QA_RESERVE_OVERRUN", "%d s reserved for discussion leaves no time in a %d s session" % (reserve, budget))
    elif budget is not None and total_s > main_budget:
        code = "QA_RESERVE_OVERRUN" if reserve else "TIME_BUDGET"
        add("error", code, "main slides use %d s; %d s available after the %d s discussion reserve" % (total_s, main_budget, reserve))
    elif main_budget and total_s and not missing:
        ratio = total_s / main_budget
        if ratio < 0.85:
            add("error" if ratio < 0.7 else "warn", "TIME_BUDGET",
                "main slides use %.0f%% of the %d s available after discussion; check for missing material"
                % (ratio * 100, main_budget))
    # audience balance and jargon
    ex = brief.get("expertise")
    if ex and total_s:
        bg = sum((x.get("seconds") or 0) for x in main if x["role"] in ("context", "problem"))
        share = bg / total_s
        lo, hi = {"novice": (0.25, 0.6), "mixed": (0.12, 0.32), "expert": (0.0, 0.2)}.get(ex, (0, 1))
        if share < lo or share > hi:
            add("warn", "AUDIENCE_BALANCE", "background (context + problem) takes %.0f%% of the time; for a %s audience aim at %.0f-%.0f%%" % (share * 100, ex, lo * 100, hi * 100))
    if ex in ("novice", "mixed"):
        glossed = set()
        flagged = []
        for x in main:
            glossed |= {g["term"].lower() for g in x.get("gloss", [])}
            for a in set(ACR.findall(planlib.slide_text(x))):
                if a.lower() not in glossed and a not in nlib.ACRONYM_OK and not re.fullmatch(r"\d+", a) and a.lower() not in (x["notes"] or "").lower():
                    flagged.append((x["id"], a))
                    glossed.add(a.lower())
        if flagged:
            add("warn", "UNEXPLAINED_ACRONYM", "for a %s audience explain on first use (gloss: TERM = plain meaning): %s" % (ex, ", ".join("%s on %s" % (a, i) for i, a in flagged[:8])))
    # strength: the conclusion cannot outrun its results
    res = [STRENGTH.get(x.get("strength"), None) for x in main if x["role"] == "result" and x.get("strength") in STRENGTH]
    for x in main:
        if x["role"] == "conclusion" and x.get("strength") in STRENGTH and res and STRENGTH[x["strength"]] > min(res):
            add("error", "CONCLUSION_ABOVE_EVIDENCE", "the conclusion is '%s' but the weakest result it rests on is '%s'" % (x["strength"], RANK[min(res)]), x["id"])
        cap = brief.get("conclusion_cap")
        if x["role"] == "conclusion" and cap in STRENGTH and x.get("strength") in STRENGTH and STRENGTH[x["strength"]] > STRENGTH[cap]:
            add("error", "CONCLUSION_ABOVE_CAP", "the brief caps the conclusion at '%s'" % cap, x["id"])
    # arc
    roles = [x["role"] for x in main]
    body = [r for r in roles if r not in ("title", "section")]
    if body and body[0] not in ("problem", "context"):
        add("warn", "ARC_ORDER", "the talk opens with a '%s' slide: start with the problem or context so the audience knows why it matters" % body[0])
    if "conclusion" in roles and roles.index("conclusion") != len(roles) - 1:
        add("warn", "ARC_ORDER", "the conclusion is not the last main slide")
    if "limitation" in roles and "conclusion" in roles and roles.index("limitation") > roles.index("conclusion"):
        add("warn", "ARC_ORDER", "the limitation slide comes after the conclusion")
    # mirrors the paper?
    order = {s_["id"]: i for i, s_ in enumerate(ix.ev["sections"])}
    seq = []
    for x in main:
        if x["role"] in ("title", "section"):
            continue
        first = next((a for b in x["bullets"] for a in b["anchors"] if a.startswith("E")), None)
        r = ix.resolve(first) if first else None
        if r and r.get("section") in order:
            seq.append(order[r["section"]])
    if len(seq) >= 5 and len(set(seq)) >= 5 and seq == sorted(seq) and not brief.get("narrative"):
        add("info", "NARRATIVE_MIRRORS_PAPER", "the slides follow the paper's section order one to one: if that is deliberate say why in brief.narrative, otherwise re-order for the audience")
    # Q&A bank
    qa = plan.get("qa") or []
    ids = {x["id"] for x in slides}
    qa_links = {item["id"]: item for item in qa_records(plan, ix)}
    cats = {q["category"] for q in qa}
    for q in qa:
        if q["category"] not in QA_CATS:
            add("error", "BAD_QA_CATEGORY", "qa %s: category '%s' not in %s" % (q["id"], q["category"], "/".join(QA_CATS)))
        if not q["q"] or not q["a"]:
            add("error", "QA_EMPTY", "qa %s needs both q: and a:" % q["id"])
        bad = [a for a in q["anchors"] if not ix.resolve(a)]
        if bad:
            add("error", "QA_BAD_ANCHOR", "qa %s: unknown anchors %s" % (q["id"], bad))
        if not q["anchors"]:
            add("error", "QA_NO_ANCHOR", "qa %s: the answer needs @anchors (the page you will point to)" % q["id"])
        else:
            pool = "\n".join(ix.resolve(a)["text"] for a in q["anchors"] if ix.resolve(a))
            ev_nums = set(nlib.numbers_ev(pool))
            miss_n = [n for n in nlib.numbers(q["a"]) if n not in ev_nums]
            if miss_n:
                add("error", "QA_NUMBER_NOT_IN_EVIDENCE", "qa %s: %s not in its cited evidence" % (q["id"], ", ".join(miss_n[:4])))
        if q["jump"] and q["jump"] not in ids:
            add("error", "QA_BAD_JUMP", "qa %s: jump slide '%s' does not exist" % (q["id"], q["jump"]))
        if not q["jump"]:
            add("warn", "QA_NO_JUMP", "qa %s: name the slide (main or backup) to jump to" % q["id"])
        elif q["jump"] in ids and qa_links[q["id"]]["evidence_at_jump"] is False:
            add("warn", "QA_JUMP_SOURCE", "qa %s: slide %s does not cite the answer's evidence; use the right page or cite the relevant source in its notes" % (q["id"], q["jump"]))
        pool = "\n".join(ix.resolve(a)["text"] for a in q["anchors"] if ix.resolve(a))
        source_units = planlib._norm_units(pool)
        for number, unit in sorted(planlib._norm_units(q["a"])):
            if (number, unit) not in source_units and any(n == number for n, _ in source_units):
                add("error", "QA_UNIT_MISMATCH", "qa %s: %s %s conflicts with the cited unit" % (q["id"], number, unit))
    if not qa:
        add("error", "QA_MISSING", "no question bank: send `=== qa` blocks (mechanism, data, control, limitation)")
    else:
        lack = [c for c in CORE_CATS if c not in cats]
        if lack:
            add("warn", "QA_COVERAGE", "no prepared question about: %s" % ", ".join(lack))
        for c in brief.get("concerns", []):
            words = [w for w in re.split(r"\W+", c.lower()) if len(w) > 3]
            hit = any((q.get("concern", "").lower() == c.lower()) or (words and any(w in (q["q"] + " " + q["a"]).lower() for w in words)) for q in qa)
            if not hit:
                add("warn", "CONCERN_UNANSWERED", "the audience concern '%s' has no prepared question" % c)
    backups = [x for x in slides if x["role"] == "backup"]
    if qa and not backups:
        add("info", "NO_BACKUP_SLIDES", "no backup slides: questions can only be answered from the main slides")
    # selection record
    om = plan.get("omit") or []
    for o in om:
        if not ix.resolve(o["item"]):
            add("error", "OMIT_BAD_ITEM", "omit '%s' does not exist" % o["item"])
        if not o["reason"]:
            add("warn", "OMIT_NO_REASON", "omit '%s' has no reason" % o["item"])
    cited = set()
    for x in slides:
        for a in planlib.slide_anchors(x):
            cited.add(a)
    for q in qa:
        cited.update(q["anchors"])
    cited_units = {a.split(".")[0] for a in cited if a.startswith("E")}
    omitted = {o["item"].split(".")[0] for o in om}
    top = [c for c in sorted(ix.ev["cues"], key=lambda c: -c["score"]) if "result" in c["kinds"] and c["score"] >= 4][:6]
    un = [c["id"] for c in top if c["unit"] not in cited_units and c["unit"] not in omitted and c["id"] not in cited]
    if un:
        add("warn", "SELECTION_UNACCOUNTED", "strong result sentences neither used nor listed in the omit log: %s" % ", ".join(un[:6]))
    figs = [f["id"] for f in ix.ev["figures"] if (ix.sections.get(f.get("section")) or {}).get("role") == "result" and not f["id"].startswith("fig:S")]
    unacc = [a for a in figs + [t["id"] for t in ix.ev["tables"] if (ix.sections.get(t.get("section")) or {}).get("role") == "result"] if a not in cited and a not in omitted]
    if unacc:
        add("info", "FIGURES_UNACCOUNTED", "figures/tables of the results part neither shown nor omitted on purpose: %s" % ", ".join(unacc[:8]))
    return issues


# ------------------------------------------------------------------------------------------------ records
def slide_numbers(plan):
    return {x["id"]: i for i, x in enumerate(planlib.order_slides(plan["slides"]), 1)}


def time_plan(plan, constraints):
    minutes, budget, reserve, main_budget = clock(plan, constraints)
    rows, total, complete = [], 0, True
    for index, slide in enumerate(planlib.order_slides(plan["slides"]), 1):
        slot = slide.get("seconds")
        backup = slide["role"] == "backup"
        start = total if complete and not backup else None
        if not backup:
            complete &= bool(slot)
            total += slot or 0
        rows.append({"slide": index, "id": slide["id"], "role": slide["role"], "seconds": slot,
                     "estimated_voice_s": voice_seconds(slide), "main_start_s": start,
                     "main_end_s": total if complete and not backup else None, "backup": backup, "title": slide["title"]})
    return {"minutes": minutes, "budget_s": budget, "discussion_s": reserve, "main_budget_s": main_budget,
            "margin_s": main_budget - total if complete and main_budget is not None else None,
            "planned_s": total, "plan_complete": complete and bool(rows),
            "ratio": round(total / main_budget, 2) if complete and main_budget and main_budget > 0 else None, "slides": rows}


def time_md(tp):
    out = ["# Time plan", "", "Session %s min. Main allowance %s s. Allocated %s s. Discussion %s s. Remaining %s s."
           % (tp["minutes"], tp["main_budget_s"], tp["planned_s"], tp["discussion_s"], tp["margin_s"]), "",
           "Voice estimates use %g English words/min or %g Chinese characters/min. Rehearse visuals and pauses separately." % (WPM_EN, CPM_ZH),
           "", "| # | id | role | slot (s) | estimated voice (s) | main start → end (s) | title |", "|-|-|-|-|-|-|-|"]
    for r in tp["slides"]:
        interval = ("%s → %s" % (r["main_start_s"], r["main_end_s"])) if r["main_end_s"] is not None else "-"
        out.append("| %d | %s | %s | %s | %s | %s | %s |" % (r["slide"], r["id"], r["role"], r["seconds"] if r["seconds"] is not None else "-", r["estimated_voice_s"], interval, r["title"].replace("|", "/")[:60]))
    return "\n".join(out) + "\n"


def brief_md(plan, ev):
    b = plan.get("brief") or {}
    s = plan.get("story") or {}
    out = ["# Brief", "", "Paper: %s" % ev.get("title", ""), "", "- Goal: %s" % b.get("goal", "(missing)"), "- Success test: %s" % b.get("success_test", "(missing)"), "- Venue: %s" % b.get("venue", "-"),
           "- Audience: %s (expertise: %s)" % (b.get("audience", "-"), b.get("expertise", "-")), "- Likely concerns: %s" % (", ".join(b.get("concerns", [])) or "-"), "- Minutes: %s" % b.get("minutes", "-"),
           "- Narrative: %s" % (b.get("narrative") or "default arc: problem -> approach -> evidence -> limits -> conclusion"), "", "## Storyline"]
    for k in ("problem", "approach", "finding", "limit", "conclusion"):
        for it in s.get(k, []):
            out.append("- **%s**: %s %s" % (k, it["text"], " ".join("@" + a for a in it["anchors"])))
    return "\n".join(out) + "\n"


def qa_records(plan, ix):
    ordered = planlib.order_slides(plan["slides"])
    destinations = {s["id"]: (n, s) for n, s in enumerate(ordered, 1)}
    rows = []
    for q in plan.get("qa") or []:
        page, slide = destinations.get(q["jump"], (None, None))
        checked = []
        if slide is not None:
            references = set(planlib.slide_anchors(slide))
            for anchor in q["anchors"]:
                resolved = ix.resolve(anchor)
                if not resolved:
                    continue
                unit = anchor.split(".")[0]
                # A paragraph reference supports its sentences. Merely being on
                # the same page as a different paragraph does not establish a match.
                if anchor in references or (anchor.startswith("E") and unit in references):
                    checked.append(anchor)
        source = [dict(anchor=a, page=ix.resolve(a)["page"], label=_label(ix, a))
                  for a in q["anchors"] if ix.resolve(a)]
        rows.append(dict(q, jump_page=page, jump_title=slide["title"] if slide else None,
                         source=source, linked_anchors=checked,
                         evidence_at_jump=bool(checked) if slide else None))
    return rows


def qa_md(rows):
    out = ["# Question bank", ""]
    for q in rows:
        source = ", ".join(s["label"] for s in q["source"])
        jump = "slide %d (%s)" % (q["jump_page"], q["jump_title"]) if q["jump_page"] else "-"
        if q["evidence_at_jump"] is False:
            jump += " — review evidence on destination"
        out.extend(["**[%s] %s**" % (q["category"], q["q"]), "", "Answer: %s" % q["a"], "",
                    "Evidence: %s | Jump to: %s" % (source or "-", jump), ""])
    return "\n".join(out) + "\n"


def _label(ix, a):
    r = ix.resolve(a)
    if not r:
        return None
    if a.startswith("fig:"):
        return "Fig. %s p.%s" % (a[4:], r["page"])
    if a.startswith("tab:"):
        return "Table %s p.%s" % ((ix.tabs.get(a) or {}).get("label", a[4:]), r["page"])
    return "%s p.%s" % (a, r["page"])


def selection_rows(plan, ev, ix):
    """what of the paper went where: slides, omit log, or nowhere"""
    nums = slide_numbers(plan)
    use = {}
    for x in plan["slides"]:
        for a in planlib.slide_anchors(x):
            r = ix.resolve(a)
            if not r:
                continue
            key = a if a.startswith(("fig:", "tab:")) else (r.get("section") or a)
            use.setdefault(key, set()).add(nums[x["id"]])
    om = {}
    for o in plan.get("omit") or []:
        r = ix.resolve(o["item"])
        key = o["item"] if o["item"].startswith(("fig:", "tab:")) else ((r or {}).get("section") or o["item"])
        om[key] = o["reason"]
    rows = []
    for s in ev["sections"]:
        if s["role"] in ("back", "front") or not s["units"]:
            continue
        st = "used on slides %s" % ", ".join(str(n) for n in sorted(use.get(s["id"], []))) if s["id"] in use else ("omitted: " + om[s["id"]] if s["id"] in om else "NOT ACCOUNTED")
        rows.append(("section", s["id"], s["title"][:60], st))
    for f in ev["figures"]:
        st = "used on slides %s" % ", ".join(str(n) for n in sorted(use.get(f["id"], []))) if f["id"] in use else ("omitted: " + om[f["id"]] if f["id"] in om else "NOT ACCOUNTED")
        rows.append(("figure", f["id"], f["caption"][:60], st))
    for t in ev["tables"]:
        st = "used on slides %s" % ", ".join(str(n) for n in sorted(use.get(t["id"], []))) if t["id"] in use else ("omitted: " + om[t["id"]] if t["id"] in om else "NOT ACCOUNTED")
        rows.append(("table", t["id"], (t["caption"] or "")[:60], st))
    return rows


def selection_md(plan, ev, ix):
    out = ["# Selection record: what of the paper went onto which slide, and what was left out", "", "| kind | id | what | status |", "|-|-|-|-|"]
    for k, i, w, st in selection_rows(plan, ev, ix):
        out.append("| %s | %s | %s | %s |" % (k, i, w.replace("|", "/").replace("\n", " "), st.replace("|", "/")))
    return "\n".join(out) + "\n"
