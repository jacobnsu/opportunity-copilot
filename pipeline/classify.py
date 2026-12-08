"""Reading a posting: is it an internship, which term, which field, and who may apply.

Precision first: a wrong "open to you" costs a student an application, so every
eligibility reading keeps the employer's exact sentence, and anything ambiguous
is reported as such rather than guessed. Standard library only.
"""
from __future__ import annotations

import html
import re
from html.parser import HTMLParser
from typing import Dict, List, Optional, Tuple

# Bump when the reading rules change: the next build re-reads every posting instead of trusting cached facts.
VERSION = 3

# ---------------------------------------------------------------------------------------
# Text helpers
# ---------------------------------------------------------------------------------------

class _Text(HTMLParser):
    BLOCK = {"p", "div", "br", "li", "ul", "ol", "h1", "h2", "h3", "h4", "h5", "tr", "section", "table"}
    DROP = {"script", "style", "noscript", "template", "svg", "head"}

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.out, self.drop = [], 0

    def handle_starttag(self, tag, attrs):
        if tag in self.DROP:
            self.drop += 1
        elif not self.drop and tag in self.BLOCK:
            self.out.append("\n")

    def handle_endtag(self, tag):
        if tag in self.DROP:
            self.drop = max(0, self.drop - 1)
        elif not self.drop and tag in self.BLOCK:
            self.out.append("\n")

    def handle_data(self, data):
        if not self.drop:
            self.out.append(data)


def html_to_text(markup: Optional[str], escaped: bool = False) -> str:
    if not markup:
        return ""
    if escaped:
        markup = html.unescape(markup)
    parser = _Text()
    try:
        parser.feed(markup)
        parser.close()
        text = "".join(parser.out)
    except Exception:
        text = re.sub(r"<[^>]+>", " ", markup)
    text = text.replace("\xa0", " ")
    lines = [re.sub(r"[ \t]+", " ", l).strip() for l in text.splitlines()]
    return "\n".join(l for l in lines if l)


_ABBREV = re.compile(r"(?:\b[A-Z]\.|\b(?:e\.g|i\.e|etc|inc|jr|sr|st|no|vs|approx|dept|ph\.d|m\.s|b\.s|b\.a|u\.s|u\.k|corp|co|ltd|mr|ms|mrs|dr)\.)$", re.I)


def sentences(text: str) -> List[str]:
    """Split into sentences without breaking on abbreviations such as "U.S." or "Ph.D."."""
    out = []
    for line in (text or "").split("\n"):
        start = 0
        for m in re.finditer(r"[.!?;](?=\s+|$)", line):
            if m.group(0) == "." and _ABBREV.search(line[max(0, m.start() - 6):m.end()]):
                continue
            piece = line[start:m.end()].strip(" -•*\t")
            start = m.end()
            if 12 <= len(piece) <= 600:
                out.append(piece)
        piece = line[start:].strip(" -•*\t")
        if 12 <= len(piece) <= 600:
            out.append(piece)
    return out


# ---------------------------------------------------------------------------------------
# Is it an internship?
# ---------------------------------------------------------------------------------------

_INTERN = re.compile(r"\b(intern|interns|internship|internships|winternships?|winterships?|investment fellows?(?:hip)?|summer investment analyst|co-?op|coop|externship|apprentice(ship)?|"
                     r"summer (analyst|associate|scholar|fellow|program)|student (researcher|worker|trainee)|"
                     r"(working|work) student|werkstudent|stagiaire|praktikum|placement year|industrial placement)\b", re.I)
_PROGRAMS = re.compile(r"\b(insight (day|program|week)|discovery (day|program)|explore program|early insight|"
                       r"spring week|launch program|first[- ]year program|sophomore program|diversity program)\b", re.I)


def is_internship(title: str) -> bool:
    t = title or ""
    if re.search(r"\b(senior|sr|staff|principal|director|head of|lead|specialist|recruiter|vp|vice president)\b", t, re.I):
        return False
    if re.search(r"\b(manager|coordinator)\b", t, re.I) and not re.search(
            r"\b(coordinator|product manager)\s+intern(?:ship)?\b", t, re.I):
        return False
    if re.search(r"\b(full[- ]time|permanent)\b", t, re.I) and not re.search(r"\bintern(ship)?\b", t, re.I):
        return False
    if _PROGRAMS.search(t):
        return True
    return bool(_INTERN.search(t))


def kind_of(title: str) -> str:
    return "program" if _PROGRAMS.search(title or "") else "internship"


# ---------------------------------------------------------------------------------------
# Term (cycle)
# ---------------------------------------------------------------------------------------

_TERM = re.compile(r"\b(summer|fall|autumn|spring|winter)\s*[-'’/ ]?\s*(20\d\d)\b|\b(20\d\d)\s*[-/ ]?\s*(summer|fall|autumn|spring|winter)\b", re.I)


def terms(title: str, text: str = "", hints: Optional[List[str]] = None) -> Tuple[List[str], str]:
    """Return (["Summer 2027", ...], "stated"|"hint"|"unknown")."""
    title = re.sub(r"\bwin(?:ter|tern)ships?\b", "Winter", title or "", flags=re.I)
    found = []
    for source in (title or "", text[:4000] if text else ""):
        if source is title:
            m = re.search(r"\b(20\d\d)\b[^.\n]{1,30}?\b(summer|fall|autumn|spring|winter)\b", source, re.I)
            if m and not _TERM.search(source):
                season = "Fall" if m.group(2).lower() in ("fall", "autumn") else m.group(2).capitalize()
                return ["%s %s" % (season, m.group(1))], "stated"
        for m in _TERM.finditer(source):
            season = (m.group(1) or m.group(4)).lower()
            year = m.group(2) or m.group(3)
            season = "Fall" if season in ("fall", "autumn") else season.capitalize()
            label = "%s %s" % (season, year)
            if label not in found:
                found.append(label)
        if found:
            return found, "stated"
    hint = [h for h in (hints or []) if re.match(r"^(Summer|Fall|Spring|Winter) 20\d\d$", h or "")]
    if hint:
        return hint, "hint"
    return [], "unknown"


# ---------------------------------------------------------------------------------------
# Field / interest
# ---------------------------------------------------------------------------------------

CATEGORIES = [
    ("quant", "Quant & Trading", r"\b(quant\w*|trad(ing|er)|algorithmic|market mak\w*)\b"),
    ("data", "Data, AI & ML", r"\b(data|machine learning|ml|ai|artificial intelligence|deep learning|analytics|statistic\w*|nlp|computer vision|llm)\b"),
    ("security", "Security", r"\b(security|cyber\w*|infosec)\b"),
    ("software", "Software", r"\b(software|swe|developer|full[- ]?stack|front[- ]?end|back[- ]?end|mobile|ios|android|web|devops|sre|site reliability|cloud|platform|infrastructure|programm\w*|engineering intern)\b"),
    ("hardware", "Hardware & Electrical", r"\b(hardware|electrical|electronics?|fpga|asic|embedded|firmware|silicon|chip|rf|vlsi|semiconductor|photonic\w*)\b"),
    ("engineering", "Mechanical, Civil & Other Engineering", r"\b(mechanical|civil|chemical|aerospace|manufactur\w*|industrial|structural|materials|process engineer\w*|environmental engineer\w*|robotics|systems engineer\w*)\b"),
    ("vc", "Venture Capital", r"\b(venture capital|vc|venture (?:invest\w*|analyst|associate|fellow|scout)|startup investing)\b"),
    ("product", "Product", r"\b(product manag\w*|product owner|\bpm\b|program manag\w*|technical program)\b"),
    ("design", "Design & UX", r"\b(design\w*|ux|ui|user experience|user research|creative|graphic|visual|motion|brand designer)\b"),
    ("research", "Research & Science", r"\b(research\w*|scientist|science|lab|biolog\w*|chemist\w*|physic\w*|neuro\w*)\b"),
    ("finance", "Finance & Accounting", r"\b(finance|financial|accounting|accountant|audit|tax|treasury|investment|banking|equity|credit|actuar\w*|valuation|fp&a|wealth|asset management|summer analyst)\b"),
    ("consulting", "Consulting & Strategy", r"\b(consult\w*|strategy|strategic|business analyst|advisory|corporate development)\b"),
    ("business", "Business & Operations", r"\b(operations|business|supply chain|logistics|procurement|project manag\w*|business development|people|hr|human resources|recruit\w*|talent|customer success|sales)\b"),
    ("marketing", "Marketing & Communications", r"\b(marketing|communications|content|social media|pr|public relations|growth|seo|brand|editorial|journalis\w*|writer)\b"),
    ("health", "Health & Life Sciences", r"\b(health\w*|clinical|medical|pharma\w*|biotech|nursing|public health|patient)\b"),
    ("policy", "Policy, Legal & Public Service", r"\b(policy|legal|law|government|public sector|nonprofit|non-profit|compliance|regulatory)\b"),
]
CATEGORY_LABELS = {key: label for key, label, _ in CATEGORIES}
CATEGORY_LABELS["other"] = "Other"
_CAT_RE = [(key, re.compile(pattern, re.I)) for key, _, pattern in CATEGORIES]
_SIMPLIFY_CATEGORY = {"Software": "software", "Software Engineering": "software", "AI/ML/Data": "data",
                      "Data Science, AI & Machine Learning": "data", "Hardware": "hardware", "Product": "product",
                      "Product Management": "product", "Quant": "quant"}


def category(title: str, department: str = "", hint: Optional[str] = None, vc_firm: bool = False) -> str:
    title = title or ""
    investing = re.search(r"\b(invest(?:ing|ment|ments|or)|deal sourcing|venture scout|diligence)\b", title, re.I)
    technical = re.search(r"\b(engineer\w*|developer|software|scientist|swe|design\w*)\b", title, re.I)
    if not technical and (investing or re.search(r"\b(analyst|fellow|associate|scout|intern)\b", title, re.I)):
        if re.search(r"\b(venture capital|vc|venture investing)\b", title + " " + department, re.I) or (
                vc_firm and (investing or re.search(r"\b(summer analyst|venture fellow|scout)\b", title, re.I))):
            return "vc"
    for key, pattern in _CAT_RE:
        if pattern.search(title or ""):
            return key
    if hint in _SIMPLIFY_CATEGORY:
        return _SIMPLIFY_CATEGORY[hint]
    for key, pattern in _CAT_RE:
        if pattern.search(department or ""):
            return key
    return "other"


# ---------------------------------------------------------------------------------------
# Who may apply: graduation window, class standing, degree, sponsorship
# ---------------------------------------------------------------------------------------

_MONTHS = {m: i for i, m in enumerate(["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"], 1)}
_SEASON_MONTH = {"spring": 5, "summer": 8, "fall": 12, "autumn": 12, "winter": 12}
_DATE = r"(?:(?:the\s+)?(?P<{n}m>jan\w*|feb\w*|mar\w*|apr\w*|may|jun\w*|jul\w*|aug\w*|sep\w*|oct\w*|nov\w*|dec\w*|spring|summer|fall|autumn|winter)[ ,/]*(?:of\s+)?)?(?P<{n}y>20[2-3]\d)"
_D1, _D2 = _DATE.format(n="a"), _DATE.format(n="b")
_GRAD_CONTEXT = re.compile(r"(?<!hall of fame, )graduat\w*|class of|grad(uation)? (date|year)|expected to (complete|finish)|degree (completion|conferral)|completing (your|their) degree|finish(ing)? (your|their) (degree|studies)", re.I)
_BETWEEN = re.compile(r"(?:between|from)\s+" + _D1 + r"\s*(?:and|to|through|-|–|—)\s*" + _D2, re.I)
_RANGE = re.compile(_D1 + r"\s*(?:-|–|—|to|through)\s*" + _D2, re.I)
_ORLATER = re.compile(_D1 + r"\s*(?:or|and)\s*(?:later|after|beyond)", re.I)
_BY = re.compile(r"\b(?:by|before|no later than|prior to)\s+" + _D1, re.I)
_AFTER = re.compile(r"\b(?:after|no earlier than)\s+" + _D1, re.I)
_MONTHWORD = r"(?:jan\w*|feb\w*|mar\w*|apr\w*|may|jun\w*|jul\w*|aug\w*|sep\w*|oct\w*|nov\w*|dec\w*|spring|summer|fall|autumn|winter)"
_IN_YEARS = re.compile(r"(?:in|of|class of|year[: ]+)\s*" + _D1 + r"(?P<rest>(?:\s*(?:,|or|and|/)\s*(?:in\s+)?(?:the\s+)?(?:" + _MONTHWORD + r"[ ,/]*)*(?:of\s+)?20[2-3]\d)*)", re.I)


def _ym(month: Optional[str], year: str, edge: str) -> str:
    if month:
        key = month[:3].lower()
        m = _MONTHS.get(key) or _SEASON_MONTH.get(month.lower())
    else:
        m = 1 if edge == "start" else 12
    return "%s-%02d" % (year, m)


def grad_window(sentence: str) -> Optional[Dict[str, Optional[str]]]:
    """{"from": "YYYY-MM"|None, "to": "YYYY-MM"|None} when a sentence states a graduation window.

    Only the words right after the graduation wording are read, so a start date elsewhere in the
    sentence ("starting in January 2027") is never mistaken for a graduation date.
    """
    for context in _GRAD_CONTEXT.finditer(sentence):
        window = _window_in(sentence[context.start():context.start() + 110])
        if window:
            return window
    return None


def _window_in(s: str) -> Optional[Dict[str, Optional[str]]]:
    m = _BETWEEN.search(s) or _RANGE.search(s)
    if m:
        a = _ym(m.group("am"), m.group("ay"), "start")
        b = _ym(m.group("bm"), m.group("by"), "end")
        return {"from": min(a, b), "to": max(a, b)}
    m = _ORLATER.search(s)
    if m:
        return {"from": _ym(m.group("am"), m.group("ay"), "start"), "to": None}
    m = _BY.search(s)
    if m:
        return {"from": None, "to": _ym(m.group("am"), m.group("ay"), "end")}
    m = _AFTER.search(s)
    if m:
        return {"from": _ym(m.group("am"), m.group("ay"), "start"), "to": None}
    m = _IN_YEARS.search(s)
    if m:
        years = [m.group("ay")] + re.findall(r"20[2-3]\d", m.group("rest") or "")
        first = _ym(m.group("am"), years[0], "start")
        return {"from": first if m.group("am") else "%s-01" % min(years), "to": "%s-12" % max(years)}
    return None


_PREFERENCE = re.compile(r"\b(prefer\w*|ideal(ly)?|nice to have|bonus|a plus|strongly considered|priority|prioriti[sz]e\w*|generally)\b", re.I)


_STANDING = re.compile(
    r"\b(?:(?P<rising>rising|incoming|upcoming|entering)\s+(?:(?:the|their|your|a|an|college|undergraduate|university)\s+){0,2})?(?P<word>freshm[ae]n|first[- ]years?|1st[- ]years?|sophomores?|second[- ]years?|2nd[- ]years?|"
    r"juniors?|third[- ]years?|3rd[- ]years?|seniors?|fourth[- ]years?|final[- ]years?|penultimate[- ]years?|pre[- ]final[- ]years?|underclass\w*|upperclass\w*)\b", re.I)
_STUDENT_CONTEXT = re.compile(r"student|undergrad|college|university|enrolled|pursuing|degree|academic|class standing|rising|credits|school|of study|levels?\b|"
                              r"\b(current|open to|for) (rising |current )?(freshm|first[- ]year|sophomore|junior|senior|second[- ]year|third[- ]year)", re.I)
_NOT_STANDING_AFTER = re.compile(r"^\s*(leaders?|leadership|engineers?|management|executives?|staff|analysts?|associates?|managers?|directors?|vice|designers?|developers?|consultants?|team|members|people|professionals|scientists?|partners?|level (?:roles?|positions?))\b", re.I)
_GRAD_PROGRAM = re.compile(r"\b(mba|master'?s|m\.s\.|ms program|phd|ph\.d|doctoral|law school|j\.d|jd|medical school|md program)\b", re.I)
_PAYTALK = re.compile(r"\$\s?\d|pay range|hourly (pay|rate)|compensation|salary", re.I)
_OR_ABOVE = re.compile(r"\s*(?:\([^)]*\)\s*)?(?:or|and)\s+(above|beyond|higher|later|older|up)\b", re.I)
_ALL_YEARS = re.compile(r"\b(all (class |academic )?years|any (class |academic )?year|all levels of study|regardless of (class )?year|first[- ]year through senior|all undergraduate (students|years))\b", re.I)
_WORD_OFFSET = {  # years until graduation for someone holding this standing during the academic year of application
    "fresh": 3, "first": 3, "1st": 3, "sophomore": 2, "second": 2, "2nd": 2, "junior": 1, "third": 1, "3rd": 1,
    "senior": 0, "fourth": 0, "final": 0, "penultimate": 1, "pre": 1,
}


def _cycle_year(term_labels: List[str]) -> Optional[Tuple[str, int]]:
    for label in term_labels:
        season, year = label.split()
        return season, int(year)
    return None


def standing_years(sentence: str, term_labels: List[str]) -> Tuple[List[int], List[int]]:
    """Graduation years implied by class-standing words: (years, alternative_years).

    Model, for a posting whose program runs in `season Y`:
      * Summer Y: applicants are in the academic year ending in Y. A current K graduates in Y + offset(K);
        a rising K (next year's standing) graduates in Y + offset(K) + 1. A bare word ("sophomores") is
        ambiguous between the two readings, so the rising reading is returned as the alternative.
      * Fall Y: the program runs in the academic year ending in Y + 1, so K graduates in Y + 1 + offset(K).
      * Spring / Winter Y: the program runs in the academic year ending in Y, so K graduates in Y + offset(K).
    offset: freshman 3, sophomore 2, junior 1, senior 0; penultimate year 1, final year 0.
    """
    if not _STUDENT_CONTEXT.search(sentence) or _GRAD_PROGRAM.search(sentence) or _PAYTALK.search(sentence):
        return [], []
    # The employer's own graduation years beat any inference from class-standing words.
    explicit = sorted({int(y) for g in _GRAD_CONTEXT.finditer(sentence)
                       for y in re.findall(r"\b(20[2-3]\d)\b", sentence[g.start():g.start() + 60])})
    if explicit and _STANDING.search(sentence):
        return explicit, []
    cycle = _cycle_year(term_labels)
    if cycle is None:
        return [], []
    season, year = cycle
    years: List[int] = []
    alternatives: List[int] = []
    matches = [m for m in _STANDING.finditer(sentence) if not _NOT_STANDING_AFTER.match(sentence[m.end():])]
    rising_seen = False
    for m in matches:
        word = m.group("word").lower()
        # "rising junior or senior": the first "rising" carries across the coordinated list.
        rising = bool(m.group("rising")) or rising_seen
        rising_seen = rising_seen or bool(m.group("rising"))
        if word.startswith(("underclass", "upperclass")):
            base = year + (1 if season == "Fall" else 0)
            group = [base + 2, base + 3] if word.startswith("under") else [base, base + 1]
            years += group
            if season == "Summer":
                alternatives += [g + 1 for g in group]
            continue
        offset = _WORD_OFFSET[next(k for k in _WORD_OFFSET if word.startswith(k))]
        if season == "Summer":
            grad = year + offset + (1 if rising else 0)
            if not rising and re.split(r"[- ]", word)[0] not in ("penultimate", "final", "pre"):
                alternatives.append(year + offset + 1)
        elif season == "Fall":
            grad = year + 1 + offset
        else:  # Spring / Winter: a rising K is in standing K next year
            grad = year + offset + (1 if rising else 0)
        years.append(grad)
        # "sophomore or above", "third year or beyond": every later standing graduates sooner.
        if _OR_ABOVE.match(sentence[m.end():]):
            years += list(range(year if season != "Fall" else year + 1, grad))
    years = sorted(set(years))
    alternatives = sorted(set(a for a in alternatives if a not in years))
    return years, alternatives


_PHD_ONLY = re.compile(r"\b(currently )?(pursuing|enrolled in) (a )?(full[- ]time )?(phd|ph\.d\.?|doctoral)\b(?![^.]{0,40}\b(bachelor|undergrad|master|bs|ba)\b)", re.I)
_MS_ONLY = re.compile(r"\b(pursuing|enrolled in) (an? )?(full[- ]time )?(master'?s|ms|m\.s\.|mba)( degree| program)?\b(?![^.]{0,40}\b(bachelor|undergrad|bs|ba|phd)\b)", re.I)
_HS = re.compile(r"\bhigh school (students?|seniors?|juniors?)\b", re.I)
_NO_SPONSOR = re.compile(r"(not|unable to|cannot|can't|will not|won't|does not|do not)\s+(provide|offer|sponsor|support)\w*[^.]{0,60}\b(sponsor\w*|visa)|without (the need for )?(current or future )?(visa )?sponsorship|not (be )?(eligible|able) (for|to receive) (visa )?sponsorship|sponsorship (is|will) not (be )?(available|provided|offered)|not (currently )?considering [^.]{0,140}sponsorship|(do|does|will) not (consider|accept) [^.]{0,80}(require|need)\w* [^.]{0,40}sponsorship", re.I)
_CITIZEN = re.compile(r"\b(u\.?s\.? citizen(ship)?( is)? required|must be (a )?(u\.?s\.? )?citizen|(active |current )?(secret|top secret|ts/sci|security) clearance (is )?required|eligible (to obtain|for) (a )?(security|secret) clearance|us persons? only|u\.s\. person)\b", re.I)
_OFFERS_SPONSOR = re.compile(r"\b(will|can|do|does)\s+(provide|offer|sponsor)\w*\s+(visa\s+)?sponsorship\b|sponsorship (is )?available", re.I)
_PAY = re.compile(r"\$\s?\d[\d,]*(?:\.\d+)?\s*(?:k\b)?(?:\s*(?:-|–|—|to)\s*\$?\s?\d[\d,]*(?:\.\d+)?\s*(?:k\b)?)?\s*(?:/|per|an|a)?\s*(?:hour|hr|hourly|week|weekly|month|monthly|year|annually|annual)\b", re.I)


_TITLE_UNDERGRAD = re.compile(r"\b(bs|ba|b\.s\.|bachelor'?s?|undergrad\w*)\b", re.I)
_TITLE_PHD = re.compile(r"\b(ph\.?d\.?|doctoral|postdoc\w*)\b", re.I)
_TITLE_MASTERS = re.compile(r"\b(mba|master'?s|masters|m\.s\.|graduate student|graduate intern|grad intern)\b|\(graduate\)|- graduate\b|\bgraduate\s*\)", re.I)


def title_degree(title: str) -> Optional[str]:
    """A degree the job title itself is limited to ("Research Intern - PhD", "Summer MBA Intern"), unless it also names undergrads."""
    if _TITLE_UNDERGRAD.search(title) or re.search(r"\bnew grad", title, re.I):
        return None
    if _TITLE_MASTERS.search(title):
        return "masters"  # "Master's/PhD" is a graduate-student role either way
    if _TITLE_PHD.search(title):
        return "phd"
    return None


def eligibility(text: str, term_labels: List[str]) -> Dict[str, object]:
    """Structured reading of who may apply. Every non-empty field carries the sentence it came from."""
    out: Dict[str, object] = {}
    for s in sentences(text):
        has_standing = bool(_STANDING.search(s)) and bool(standing_years(s, term_labels)[0])
        if "window" not in out and not has_standing and _STUDENT_CONTEXT.search(s):
            window = grad_window(s)
            if window:
                out["window"], out["window_q"] = window, s
                if _PREFERENCE.search(s):
                    out["window_pref"] = True
        if "all_years" not in out and _ALL_YEARS.search(s):
            out["all_years"], out["all_years_q"] = True, s
        if "standing" not in out and has_standing:
            years, alternatives = standing_years(s, term_labels)
            if years:
                out["standing"], out["standing_q"] = years, s
                if _PREFERENCE.search(s):
                    out["standing_pref"] = True
                if alternatives:
                    out["standing_alt"] = alternatives
        if "degree" not in out:
            if _HS.search(s):
                out["degree"], out["degree_q"] = "high_school", s
            elif _PHD_ONLY.search(s):
                out["degree"], out["degree_q"] = "phd", s
            elif _MS_ONLY.search(s):
                out["degree"], out["degree_q"] = "masters", s
        if "sponsor" not in out:
            if _CITIZEN.search(s):
                out["sponsor"], out["sponsor_q"] = "citizen", s
            elif _NO_SPONSOR.search(s):
                out["sponsor"], out["sponsor_q"] = "none", s
            elif _OFFERS_SPONSOR.search(s) and not re.search(r"\bnot\b|\bno\b|unable", s, re.I):
                out["sponsor"], out["sponsor_q"] = "offered", s
        if "pay" not in out:
            m = _PAY.search(s)
            if m:
                out["pay"], out["pay_q"] = re.sub(r"\s+", " ", m.group(0)).strip(), s
    return out
