"""Local evidence checks for directed influences, physical streams and method conditions."""
import re
import unicodedata
from decimal import Decimal


# Match predicates between the two named endpoints. Qualifiers and voice belong
# to this predicate, even when another assertion occurs in the same sentence.
VERBS = {
    "activates": r"activat(?:e[sd]?|ing)|promot(?:e[sd]?|ing)|stimulat(?:e[sd]?|ing)|induc(?:e[sd]?|ing)|激活|促进|诱导|上调",
    "inhibits": r"inhibit(?:s|ed|ing)?|repress(?:es|ed|ing)?|block(?:s|ed|ing)?|suppress(?:es|ed|ing)?|抑制|阻断|下调",
    "unknown_influence": r"regulat(?:e[sd]?|ing)|affect(?:s|ed|ing)?|influenc(?:e[sd]?|ing)|影响|调控",
}
PREDICATE = "|".join("(?P<%s>%s)" % item for item in VERBS.items())
MODAL = r"(?:(?:may|might|could|potentially|possibly|可能|或许)\s*)?"
NEG = r"(?:(?:not|never|no longer|并未|并不|未曾|不会|不再|没有|未|不)\s*)?"
QUAL = r"(?P<modal>" + MODAL + r")(?:(?:does|do|did|is|was|are|were|be)\s+)?(?P<neg>" + NEG + r")"
BETWEEN = re.compile(r"\s*" + QUAL + r"(?:directly\s+|直接)?" + "(?:" + PREDICATE +
                     r")\s*(?P<by>by\b)?\s*(?:the\s+)?", re.I)
ZH_PASSIVE = re.compile(r"\s*" + QUAL + r"被\s*")
ZH_TAIL = re.compile(r"\s*(?:" + PREDICATE + ")")


def separate_assertions(sentence):
    boundaries = re.compile(r"[;；]|\b(?:whereas|while|but)\b|但是|然而|(?:,\s*)?\band\b(?=\s+[\w-]+\s+(?:activates?|inhibits?|regulates?|blocks?|does|may|is)\b)", re.I)
    return [part for part in boundaries.split(sentence) if part.strip()]


def coordinated_assertions(sentence, endpoints):
    """Expand an omitted English subject only for two explicit predicates on the same pair.

    Used for verification only. The quoted evidence and source map retain the original text.
    Restrict the first object to a plain noun plus an optional nominal condition. This
    avoids carrying a subject out of a subordinate clause or through a shared negation.
    """
    parts = re.split(r"(\s*,?\s+\b(?:but|and)\s+)", sentence, flags=re.I)
    if len(parts) == 1 or not all(endpoints):
        return sentence
    terms = ["(?:" + "|".join(rx.pattern for rx in aliases) + ")" for aliases in endpoints]
    # Do not read "in a chamber where Sensor ..." as a nominal condition.
    noun = r"(?!(?:that|which|where|who|while|when|if|because|and|but)\b)[\w-]+"
    condition = r"(?:\s+(?:under|in|during|at)\s+" + noun + r"(?:\s+" + noun + r"){0,3})?"
    for i in range(2, len(parts), 2):
        for actor, target in (terms, terms[::-1]):
            left = r"(?:the\s+)?(?P<actor>" + actor + r")\s+(?:directly\s+)?(?:" + PREDICATE + r")\s+(?:the\s+)?" + target + condition
            first = re.fullmatch(left, parts[i-2].strip(), re.I)
            second = re.search(target, parts[i], re.I)
            if not first or not second:
                continue
            verb = BETWEEN.fullmatch(parts[i][:second.start()])
            if verb and not verb["by"]:
                parts[i-1] = "; "
                parts[i] = first["actor"] + " " + parts[i]
                break
    return "".join(parts)


def signed_claims(sentences, u_patterns, v_patterns):
    claims = set()
    for sentence in sentences:
        for reverse, (left, right) in enumerate(((u_patterns, v_patterns), (v_patterns, u_patterns))):
            for lp in left:
                for first in lp.finditer(sentence):
                    for rp in right:
                        for last in rp.finditer(sentence, first.end()):
                            middle = sentence[first.end():last.start()]
                            m = BETWEEN.fullmatch(middle)
                            if m:
                                pred, qualifiers, passive = m, m, bool(m["by"])
                            else:
                                qualifiers = ZH_PASSIVE.fullmatch(middle)
                                pred = ZH_TAIL.match(sentence, last.end()) if qualifiers else None
                                if not pred:
                                    continue
                                passive = True
                            relation = next(k for k in VERBS if pred[k])
                            claims.add((relation, bool(reverse) != passive, bool(qualifiers["neg"]), bool(qualifiers["modal"])))
    return claims


def signed_issue(edge, claims):
    relation = edge["type"]
    if not claims:
        if relation == "unknown_influence":
            return ("INFLUENCE_UNVERIFIED", "Cite an explicit influence between these endpoints with unspecified sign.")
        return None
    if len(claims) > 1:
        return ("INFLUENCE_AMBIGUOUS", "The citations make different assertions about this pair. Cite the sentence for the intended condition.")
    sign, reversed_, negated, tentative = next(iter(claims))
    if negated:
        return ("INFLUENCE_NEGATED", "The cited predicate is negated. A negative observation does not establish either sign.")
    if reversed_:
        return ("INFLUENCE_REVERSED", "The cited predicate runs from the proposed target to the proposed source.")
    if sign != relation:
        return ("RELATION_TYPE_MISMATCH", "The predicate linking these endpoints supports '%s'." % sign)
    if tentative and edge.get("confidence") not in ("inferred", "weak"):
        return ("INFLUENCE_TENTATIVE", "The source qualifies this influence. Set confidence to inferred or weak and retain that qualifier in the figure.")
    return None


MEDIA = {
    "material_flow": r"\b(?:water|liquid|gas|air|powder|solution|fluid|sample|slurry|material|nitrogen|hydrogen|oxygen|helium|argon|ethanol|methanol|steam|coolant|carbon dioxide)\b|水流|液体|气体|物料|溶液|样品|氮气|氢气|氧气|氦气|氩气|乙醇|甲醇|蒸汽|冷却液|二氧化碳",
    "signal_flow": r"\b(?:signal|signals|readings?|data|measurements?|pulses?|commands?)\b|信号|读数|数据|指令|脉冲",
    "energy_flow": r"\b(?:heat|energy|electricity|power|light)\b|热量|热能|电能|光能|能量|功率",
}
TRANSFER = re.compile(r"\b(?:flow\w*|send\w*|sent|transmit\w*|transfer\w*|receiv\w*|deliver\w*|suppl\w*|feed\w*|fed|pass(?:es|ed)?|pump(?:s|ed)?|rout(?:es|ed)|convey\w*)\b|流向|流入|流经|输送|传输|传递|发送|接收|供给|传至|送至|送入", re.I)
CLAUSES = re.compile(r"[;；，,]|\b(?:whereas|while|but)\b|而(?=另)|但是|\band\b(?=\s+(?:the\s+)?[\w-]+\s+(?:send|transmit|transfer|deliver|receiv|suppl|feed|pump|flow))", re.I)


def review_hints(index, kind, limit):
    """A reading queue, including sentences whose entity names the generic recognizer missed."""
    if kind not in ("pathway", "apparatus", "route", "flow") or limit <= 0:
        return
    count = 0
    for unit in index.ev["units"]:
        if unit.get("type") == "front":
            continue
        for num, sentence in enumerate(unit["sentences"], 1):
            if kind == "pathway":
                if not re.search(PREDICATE, sentence, re.I):
                    continue
                flags = [name for name, pattern in (
                    ("negation", r"\b(?:not|never|no longer)\b|并未|不再|未|没有"),
                    ("tentative", r"\b(?:may|might|could|possibly)\b|可能|或许"),
                    ("unsigned verb", VERBS["unknown_influence"]),
                    ("passive voice", r"\bby\b|被"),
                ) if re.search(pattern, sentence, re.I)]
            else:
                flags = [name for name, pattern in MEDIA.items() if TRANSFER.search(sentence) and re.search(pattern, sentence, re.I)]
            if flags:
                yield ("%s.%d" % (unit["id"], num), ", ".join(flags), sentence)
                count += 1
                if count >= limit:
                    return


_PARAMETER = r"(?:flow\s+rate|sampling\s+rate|rate|pressure|temperature|volume|concentration|frequency|speed)"
_UNKNOWN_VALUE = re.compile(
    r"\b(?:unknown|unreported|unconfirmed|unspecified|undetermined)\s+" + _PARAMETER + r"\b|"
    r"\b" + _PARAMETER + r"\s+(?:(?:is|was|remains)\s+)?(?:unknown|unreported|unspecified|not\s+(?:known|reported|specified))\b|"
    r"(?:流速|流量|压力|温度|体积|浓度|频率)(?:尚未报告|未报告|未知|不详|待确认)|(?:未知|未报告)的(?:流速|流量|压力|温度|体积|浓度|频率)", re.I)

_ORIGIN = re.compile(r"\b(?:from|by)\b|从|由", re.I)
_DESTINATION = re.compile(r"\b(?:to|into)\b|流向|流入|送至|送入|传至|至|向", re.I)
_RECEIVES = re.compile(r"\breceiv\w*\b|接收", re.I)
_IN_TRANSIT = re.compile(r"\b(?:flow\w*|pass(?:es|ed)?)\b", re.I)
_FEEDS = re.compile(r"\b(?:feed\w*|fed|suppl\w*)\b", re.I)
_ZH_DELIVERY = re.compile(r"\s*(?:输送|传输|传递|发送|供给|送出|送来|提供|流去)")
_ZH_RECEIPT = re.compile(r"\s*接收")
_PASSIVE_TRANSFER = re.compile(
    r"\b(?:is|was|are|were|be)\s+(?:\w+ly\s+)?"
    r"(?:sent|transmitted|transferred|delivered|supplied|fed|pumped|routed|conveyed)\b", re.I)
_PORT_PREFIX = re.compile(
    r"\s*(?:(?:the|a|an)\s+)?"
    r"(?:(?:inlet|outlet|input|output|port|interface)\s+[\w.-]+\s+"
    r"(?:of|on|at)\s+(?:the\s+)?)?", re.I)


def endpoint_follows(marker, text):
    """The first role marker must lead to this endpoint, optionally via a named port."""
    match = marker.search(text)
    return bool(match and _PORT_PREFIX.fullmatch(text[match.end():]))


def transfer_order(clause, left, right):
    """Return whether the first mention is the sender, or None for an unbound pair."""
    before = clause[:left.start()]
    between = clause[left.end():right.start()]
    after = clause[right.end():]
    if re.fullmatch(r"\s*(?:向|给)\s*", between) and _ZH_DELIVERY.match(after):
        return True
    if re.fullmatch(r"\s*(?:从|由)\s*", between) and _ZH_RECEIPT.match(after):
        return False
    verb = TRANSFER.search(between)
    if verb and _RECEIVES.fullmatch(verb.group()):
        return False if endpoint_follows(_ORIGIN, between[verb.end():]) else None
    if (_PASSIVE_TRANSFER.search(before) or _IN_TRANSIT.search(before)) and endpoint_follows(_DESTINATION, before):
        return False if endpoint_follows(_ORIGIN, between) else None
    if verb:
        destination = between if _DESTINATION.fullmatch(verb.group()) else between[verb.end():]
        if endpoint_follows(_DESTINATION, destination):
            # Explicit "from X" names the source even when another device is the subject.
            return True if not _ORIGIN.search(between[verb.end():]) else None
        if _FEEDS.fullmatch(verb.group()) and _PORT_PREFIX.fullmatch(destination):
            if re.match(r"\s+with\b", after):
                return True
        return None
    if TRANSFER.search(before) and endpoint_follows(_ORIGIN, before):
        return True if endpoint_follows(_DESTINATION, between) else None
    return None


def stream_issue(kind, sentences, u_patterns, v_patterns, condition=None):
    """Use only clauses naming both devices. Remove device names before identifying the medium."""
    evidence = set()
    for sentence in sentences:
        for clause in CLAUSES.split(sentence):
            us = [m for p in u_patterns for m in p.finditer(clause)]
            vs = [m for p in v_patterns for m in p.finditer(clause)]
            if not us or not vs:
                continue
            masked = list(clause)
            for m in us + vs:
                masked[m.start():m.end()] = " " * (m.end() - m.start())
            words = "".join(masked)
            # A missing operating value does not invalidate an affirmative transfer.
            words = _UNKNOWN_VALUE.sub(" ", words)
            if condition:
                # In "sends water if not sampling", negation belongs to the guard.
                guard = r"\b(?:if|when|while)\s+" + re.escape(condition.strip()) + r"(?=\W|$)"
                words = re.sub(guard, " ", words, flags=re.I)
            if not TRANSFER.search(words) or not re.search(MEDIA[kind], words, re.I):
                continue
            for a in us:
                for b in vs:
                    left, right = sorted((a, b), key=lambda m: m.start())
                    sender_first = transfer_order(clause, left, right)
                    if sender_first is None:
                        continue
                    if (a.start() < b.start()) != sender_first:
                        evidence.add("reverse")
                        continue
                    if re.search(r"\b(?:may|might|could|possibly|whether|unknown|unconfirmed)\b|可能|或许|尚不明确|未知|待确认", words, re.I):
                        evidence.add("uncertain")
                    elif re.search(r"\b(?:not|never)\b|没有|并未|未向", words):
                        evidence.add("negated")
                    else:
                        evidence.add("forward")
    if evidence == {"forward"}:
        return None
    if evidence == {"reverse"}:
        return ("STREAM_REVERSED", "The stated transfer goes in the opposite direction.")
    if evidence == {"uncertain"}:
        return ("STREAM_UNCERTAIN", "The cited transfer is only possible or unconfirmed. Record the open connection as an exception.")
    if evidence == {"negated"}:
        return ("STREAM_INACTIVE", "The source denies this transfer. Preserve the inactive state in the exceptions.")
    return ("STREAM_UNVERIFIED", "Cite a clause naming both endpoints, a transfer and the specified medium (%s)." % kind)


# Preserve case for SI prefixes. Match compound flow rates before volume or time.
UNIT = r"(?:[mµu]?L\s*/\s*(?:min|s|h)|°\s*C|℃|毫升\s*/\s*分钟|摄氏度|分钟|小时|毫克|克|秒|毫升|mg|kg|µg|ug|g|mL|µL|uL|L|min|ms|s|h|mm|cm|µm|um|m|kPa|Pa|mV|V|mA|A|mW|W|Hz|%)"
QUANTITY = re.compile(r"(?<![\w.])([+\-−]?(?:\d+(?:\.\d+)?|\.\d+))\s*(" + UNIT + r")(?![a-zA-Z/])")


def quantities(text):
    text = unicodedata.normalize("NFKC", text).replace("μ", "µ").replace("−", "-")
    # CJK often puts the number immediately after the noun.
    text = re.sub(r"(?<=[\u3400-\u9fff])(?=[+\-\d])", " ", text)
    aliases = {"毫克": "mg", "克": "g", "秒": "s", "分钟": "min", "小时": "h", "毫升": "mL",
               "毫升/分钟": "mL/min", "摄氏度": "°C", "ug": "µg", "um": "µm", "uL": "µL"}
    pairs = set()
    for m in QUANTITY.finditer(text):
        unit = re.sub(r"\s+", "", m[2]).replace("uL/", "µL/")
        pairs.add((Decimal(m[1]), aliases.get(unit, unit)))
    return pairs
