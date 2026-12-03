"""Text normalization, sentence boundaries, evidence numbers and bilingual source cues."""
from __future__ import annotations

import re
import unicodedata

CJK_RE = re.compile(r"[㐀-鿿豈-﫿]")
LIGATURES = {"ﬀ": "ff", "ﬁ": "fi", "ﬂ": "fl", "ﬃ": "ffi", "ﬄ": "ffl", "­": ""}


def cjk_ratio(text):
    c = len(CJK_RE.findall(text))
    l = len(re.findall(r"[A-Za-z]", text))
    return c / (c + l) if c + l else 0.0


def detect_lang(text):
    return "zh" if cjk_ratio(text) > 0.3 else "en"


def norm(s):
    """Fold typography so PDF text and a model's quote compare equal."""
    s = unicodedata.normalize("NFKC", s or "")
    for k, v in LIGATURES.items():
        s = s.replace(k, v)
    s = s.replace("’", "'").replace("‘", "'").replace("“", '"').replace("”", '"').replace("–", "-").replace("—", "-").replace("−", "-")
    s = re.sub(r"(?<=[A-Za-z])-\s*\n\s*(?=[a-z])", "", s)
    return re.sub(r"\s+", " ", s).strip()


def squash(s):
    """Letters/digits/CJK only, lower-case: robust verbatim comparison independent of spacing and punctuation."""
    return re.sub(r"[\W_]+", "", norm(s).lower())


# ------------------------------------------------------------------------------------------------ sentences
ABBR = {"e.g", "i.e", "et al", "al", "fig", "figs", "eq", "eqs", "vs", "approx", "dr", "prof", "no", "sec", "ref", "refs", "cf", "ca", "inc", "ltd", "resp", "etc", "viz",
        "st", "mr", "mrs", "ms", "jr", "sr", "vol", "pp", "ed", "eds", "dept", "univ", "col", "ch", "tab", "est", "max", "min", "avg", "ie", "eg", "p", "sp", "var"}


def split_sentences(text):
    text = text.strip()
    if not text:
        return []
    out, start, n, i = [], 0, len(text), 0
    while i < n:
        ch = text[i]
        if ch in "。！？":
            j = i + 1
            while j < n and text[j] in "”’）」』\"')":
                j += 1
            out.append(text[start:j].strip())
            start = j
            i = j
            continue
        if ch in ".!?":
            j = i + 1
            while j < n and text[j] in "\"'”’)]":
                j += 1
            if j >= n or not text[j].isspace():
                i = j
                continue
            k = j
            while k < n and text[k].isspace():
                k += 1
            if k >= n:
                i = j
                continue
            c = text[k]
            boundary = c.isupper() or c.isdigit() or c in "\"“'‘([" or CJK_RE.match(c) is not None
            if ch == ".":
                m = re.search(r"([A-Za-z.]+)$", text[start:i])
                word = (m.group(1) if m else "").lower().rstrip(".")
                if word in ABBR:
                    boundary = False
                elif len(word) == 1 and word.isalpha() and text[i - 1].isupper():
                    boundary = False
                elif re.search(r"(^|\s)\d+$", text[start:i]) and start == 0 and not out:
                    boundary = False
                elif c.islower():
                    boundary = False
            if boundary:
                out.append(text[start:j].strip())
                start = k
            i = j
            continue
        i += 1
    if start < n and text[start:].strip():
        out.append(text[start:].strip())
    return out


# ------------------------------------------------------------------------------------------------ numbers
NUM_RE = re.compile(r"(?<![A-Za-z0-9_.])[-−–+±]?\d{1,3}(?:,\d{3})+(?:\.\d+)?|(?<![A-Za-z0-9_.])[-−–+±]?\d+(?:\.\d+)?(?:[eE][-+−]?\d+)?")  # ASCII-only look-behind: a digit right after a Chinese character is still a number
CITE_RE = re.compile(r"\[\s*\d+(?:\s*[-–,;]\s*\d+)*\s*\]")


def norm_num(s):
    s = s.replace("−", "-").replace("–", "-").replace(",", "").strip()
    if s.startswith("+"):
        s = s[1:]
    if re.fullmatch(r"-?\d+\.\d+", s):
        s = s.rstrip("0").rstrip(".")
    return s


def numbers_ev(text):
    """Numbers present in EVIDENCE text: only bracketed citation markers are dropped (years, 'Table 2' etc. are legitimate evidence)."""
    t = norm(text)
    t = re.sub(r"\b10\s*\^\s*[-+]?\s*(?=\d)|\b10[-+](?=\d)", "10 ", t)
    t = CITE_RE.sub(" ", t)
    out = [norm_num(x) for x in NUM_RE.findall(t) if norm_num(x) not in ("", "-", "+")]
    for x in list(out):  # PDF text layers glue 10^13 into "1013": accept it as 10 and 13 as well
        m = re.fullmatch(r"10(\d{1,2})", x)
        if m:
            out += ["10", m.group(1).lstrip("0") or "0"]
    return out


# ------------------------------------------------------------------------------------------------ cues
CUES = {
    "limitation": re.compile(r"\b(limitations?|limited to|limits?|cannot|can not|could not|can't|fail(?:s|ed|ure)?(?: to)?|does not|do not|did not|doesn't|don't|unable|not able|only (?:works|applies|holds|valid|tested|evaluated|considers?)|"
                             r"assum(?:e|es|ed|ing|ption|ptions)|under the assumption|restricted|restricts?|constraints?|caveats?|future work|left (?:for|to)|beyond the scope|remains? (?:unclear|open|challenging|unknown)|"
                             r"drawbacks?|shortcomings?|weakness(?:es)?|trade-?offs?|sensitive to|depends? on|depending on|degrad(?:e|es|ation)|not (?:yet |been )?(?:tested|evaluated|considered|explored|investigated|addressed)|"
                             r"biases?|biased|threats? to validity|overfit(?:s|ting)?|lack(?:s|ing)? of|insufficient|small(?:er)? (?:sample|dataset)|unclear|uncertain(?:ty)?|may not|might not|not generali[sz]e|"
                             r"incomplete|miss(?:es|ed|ing)?|underestimat\w+|overestimat\w+|coarse|cannot resolve|untested|unverified|not validated|only (?:one|a single|two))\b", re.I),
    "contribution": re.compile(r"\b(we (?:propose|introduce|present|develop|show|demonstrate|find|observe|prove|derive|report|establish|describe|build|release|provide|study|investigate|analy[sz]e)|"
                               r"our (?:main |key |major )?contributions?|in this (?:paper|work|study|article)|this (?:paper|work|study|article) (?:proposes?|presents?|introduces?|shows?|investigates?|studies)|novel|new (?:method|approach|framework|model|dataset|benchmark))\b", re.I),
    "result": re.compile(r"\b(outperform(?:s|ed|ing)?|improv(?:e|es|ed|ement|ements|ing)|achiev(?:e|es|ed|ing)|reduc(?:e|es|ed|tion)|increas(?:e|es|ed|ing)|decreas(?:e|es|ed|ing)|higher|lower|better|worse|"
                          r"state-of-the-art|sota|accuracy|f1|bleu|rouge|error rate|precision|recall|auc|rmse|mae|speed-?up|faster|slower|significant(?:ly)?)\b", re.I),
    "data": re.compile(r"\b(data ?sets?|corpus|corpora|benchmark|samples?|participants|subjects|patients|collected|annotated|train(?:ing)? (?:set|data|split)|test (?:set|data|split)|validation (?:set|split)|"
                       r"evaluated on|trained on|we use the|sourced from|obtained from|stations?|specimens?|cohort|measurements?|observations?|survey)\b", re.I),
    "setting": re.compile(r"\b(learning rate|batch size|epochs?|optimi[sz]er|hyper-?parameters?|dropout|weight decay|warm-?up|layers?|hidden (?:size|dimension|units)|heads?|iterations?|steps?|seed|gpu|tpu|"
                          r"temperature|threshold|window|sampling (?:rate|frequency)|resolution|kernel|parameters)\b", re.I),
    "definition": re.compile(r"\b(we define|is defined as|are defined as|denote[sd]?|refers? to|stands? for|is called|are called|known as|termed)\b|\((?:[A-Z][A-Za-z0-9\-]{1,10}s?)\)", re.I),
    "future": re.compile(r"\b(future work|in the future|future research|we plan to|left for future|will explore|further (?:work|research|studies|investigation))\b", re.I),
    "availability": re.compile(r"\b(code|data|models?|implementation|checkpoints?) (?:is|are|will be|has been|have been)? ?(?:publicly )?(?:available|released|open-?sourced?)|github\.com|https?://|doi\.org|zenodo|supplementary|reproducib", re.I),
}


def wcount(text):
    """Word count that also works for Chinese: Latin words + CJK characters / 1.6."""
    return len(re.findall(r"[A-Za-z0-9]+(?:[-'][A-Za-z0-9]+)*", text)) + int(len(CJK_RE.findall(text)) / 1.6)


CUES_ZH = {
    "limitation": re.compile(r"局限|不足|缺点|缺陷|仅适用|仅限|只适用|只能|无法|不能|不适用|假设|假定|前提|条件下|尚未|有限|偏差|误差较大|下降|难以|未能|风险|不确定|受限|漏|不完整|不具"),
    "contribution": re.compile(r"本文提出|我们提出|本文的贡献|主要贡献|创新|首次|本文介绍|本研究|本文设计|本文构建"),
    "result": re.compile(r"准确率|精度|召回|提高|提升|优于|高于|低于|降低|达到|增加|减少|显著|误差|结果表明|实验表明"),
    "data": re.compile(r"数据集|样本|语料|采集|标注|训练集|测试集|验证集|受试者|观测|调查|测量"),
    "setting": re.compile(r"学习率|批大小|轮次|优化器|超参数|参数|层数|迭代|阈值|分辨率|采样"),
    "definition": re.compile(r"定义为|称为|是指|指的是|简称|记为|表示为"),
    "future": re.compile(r"未来|下一步|后续研究|进一步研究|今后|将继续|有待"),
    "availability": re.compile(r"开源|代码|公开|github|数据可得|补充材料"),
}


def classify_sentence(sent, section=""):
    """Cue kinds a sentence belongs to (a sentence may have several)."""
    if cjk_ratio(sent) > 0.3:
        out = []
        for k, rx in CUES_ZH.items():
            if rx.search(sent):
                if k in ("result", "setting") and not re.search(r"\d", sent):
                    continue
                if k == "limitation" and wcount(sent) < 5:
                    continue
                out.append(k)
        return out
    kinds = []
    for k, rx in CUES.items():
        if rx.search(sent):
            if k == "result" and not re.search(r"\d", sent):
                continue
            if k == "setting" and not re.search(r"\d|=", sent):
                continue
            if k == "limitation" and len(sent.split()) < 6:
                continue
            kinds.append(k)
    return kinds
