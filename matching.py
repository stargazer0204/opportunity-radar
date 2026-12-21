"""Conservative, explainable fit signals. Not an eligibility determination."""
from datetime import date
import re
import unicodedata

MONTHS = dict(zip("jan feb mar apr may jun jul aug sep oct nov dec".split(), range(1, 13)))
MONTH = r"(jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|jun(?:e)?|jul(?:y)?|aug(?:ust)?|sep(?:t(?:ember)?)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)"
YEAR = r"(20[2-4][0-9])"
DASH = r"(?:-|to|through|and)"
DEGREES = {
    "pharmaceutical engineering": r"pharma(?:ceutical)? eng(?:ineering)?",
    "computer science": r"computer science|cse|cs",
    "computer engineering": r"computer engineering",
    "software engineering": r"software engineering",
    "information systems": r"information systems",
    "information technology": r"information technology",
    "data science": r"data science",
    "life sciences": r"life sciences?",
    "design": r"design",
    "statistics": r"statistics",
    "mathematics": r"mathematics|maths?",
    "physics": r"physics",
    "finance": r"finance",
    "accounting": r"accounting",
    "economics": r"economics",
    "engineering": r"engineering",
}

def _norm(value):
    text = unicodedata.normalize("NFKC", str(value or "")).casefold()
    return re.sub(r"[‐‑‒–—]", "-", text).replace("’", "'")

def _ym(value, end=False):
    # Date/year precision is preserved as a reversible interval.
    if not value:
        return None
    m = re.fullmatch(r"(20[2-4][0-9])(?:-(0[1-9]|1[0-2])(?:-\d{2})?)?", str(value).strip())
    return (int(m[1]), int(m[2] or (12 if end else 1))) if m else None

def _course_tags(text):
    tags = {label for label, rex in DEGREES.items() if re.search(r"\b(?:" + rex + r")\b", text)}
    if any(v != "engineering" and v.endswith("engineering") for v in tags):
        # "Computer engineering" is one field, not automatically all engineering.
        standalone = re.sub(r"(?:computer|software|pharmaceutical|pharma) engineering", "", text)
        if not re.search(r"\bengineering\b", standalone):
            tags.discard("engineering")
    return tags

def _graduation(text):
    m = re.search(r"(?:graduat(?:ing|e|ion)(?:\s+(?:date|year))?\s+(?:between|from)?\s*)"+MONTH+r"\.?\s+"+YEAR+r"\s*"+DASH+r"\s*"+MONTH+r"\.?\s+"+YEAR, text)
    if m:
        return (int(m[2]), MONTHS[m[1][:3]]), (int(m[4]), MONTHS[m[3][:3]])
    m = re.search(r"\b(?:graduat(?:ing|ion)(?:\s+year)?(?:\s+(?:in|of))?\s*[:=]?\s*|class of\s+|batch\s+)"+YEAR+r"\b(?!\s*(?:-\s*20|or\b|and\s+20))|\b"+YEAR+r"\s+(?:graduates?\s+only|batch\s+only|graduation\s+only)\b", text)
    if m:
        y = int(m[1] or m[2])
        return (y, 1), (y, 12)
    m = re.search(r"\b(?:graduat(?:e|ion|ing)|degree|obtained|completed|equivalent)\b[^.;\n]{0,50}?\bby\s+"+MONTH+r"\.?\s+"+YEAR, text)
    if m:
        return None, (int(m[2]), MONTHS[m[1][:3]])
    return None, None

def _number(value):
    try:
        n = float(value)
        return n if 0 <= n <= 70 else None
    except (ValueError, TypeError):
        return None

def _experience(text):
    found = []
    for phrase in re.split(r"[.;!?\n]", text):
        if re.search(r"\b(preferred|desirable|plus|nice to have|bonus)\b", phrase):
            continue
        m = re.search(r"\b(\d+(?:\.\d+)?)\s*(?:-|to)\s*(\d+(?:\.\d+)?)\s*(years?|months?)(?:\s+(?:of\s+)?(?:(?:professional|hands-on|relevant|work|analytics|industry)\s+){0,3}experience)\b", phrase)
        if m:
            div = 12 if m[3].startswith("month") else 1
            found.append((float(m[1])/div, float(m[2])/div))
            continue
        m = re.search(r"\b(up to|no more than|at most|maximum(?: of)?|at least|minimum(?: of)?)\s+(\d+(?:\.\d+)?)\s*(years?|months?)\b[^.;]{0,45}?\bexperience\b", phrase)
        if m:
            n = float(m[2])/(12 if m[3].startswith("month") else 1)
            found.append((None,n) if m[1] in ("up to","no more than","at most") or m[1].startswith("maximum") else (n,None))
            continue
        m = re.search(r"\b(\d+(?:\.\d+)?)\s*\+\s*(years?|months?)\b[^.;]{0,45}?\bexperience\b", phrase)
        if m:
            found.append((float(m[1])/(12 if m[2].startswith("month") else 1),None))
    # Multiple ranges could describe alternatives. Do not combine them.
    return found[0] if len(found) == 1 else (None, None)

def assess(row: dict, profile: dict) -> dict:
    """Return status, summary, and human-readable observations, with explicit evidence only.

    Structured row requirements (optional): graduation_min/max (YYYY or YYYY-MM),
    degree_fields (strings), degree_open (accepted equivalents), enrolled,
    completed_degree, experience_min_years/experience_max_years, required_note.
    Profile: graduation, graduation_confirmed, degree, enrolled, completed_degree,
    experience_years; optional experience_confirmed=False overrides an entered value.
    Completeness of application eligibility is never inferred.
    """
    req = row.get("requirements") or {}
    if not isinstance(req, dict):
        req = {}
    official = str(row.get("official_requirements_text") or "").strip()
    copied = str(row.get("eligibility") or "").strip()
    generic = ("check the employer", "signal in title", "not a verified match", "from techsnap", "see listing")
    # Prefer the official requirement excerpt, not unrelated posting text or generic boilerplate.
    source = official or ("" if any(copied.casefold().startswith(x) for x in generic) else copied)
    t = _norm(source)
    signals, gaps, hard = [], [], []
    def add(collection, message):
        if message not in collection:
            collection.append(message)
            signals.append(message)

    low, high = _graduation(t)
    low = _ym(req.get("graduation_min")) or low
    high = _ym(req.get("graduation_max"), True) or high
    gp = profile.get("graduation") or profile.get("graduation_year")
    p_low, p_high = _ym(gp), _ym(gp, True)
    if low or high:
        def ym(v):
            return str(v[0]) if v[1] in (1, 12) else f"{v[0]}-{v[1]:02}"
        label = f"{ym(low)} to {ym(high)}" if low and high and low[0] != high[0] else (ym(low) if low and high and low[0] == high[0] and low[1]==1 and high[1]==12 else
                 f"{ym(low)} to {ym(high)}" if low and high else f"from {ym(low)}" if low else f"by {ym(high)}")
        if not p_low or profile.get("graduation_confirmed") is not True:
            add(gaps, f"Posting graduation window: {label}. Confirm your graduation month or year.")
        elif (low and p_high < low) or (high and p_low > high):
            add(hard, f"Confirmed graduation date is outside the posting’s window ({label}).")
        elif (low and p_low < low) or (high and p_high > high):
            add(gaps, f"Posting graduation window: {label}. Check your graduation month.")
        else:
            add([], f"Graduation date falls within the stated window ({label}).")
    elif re.search(r"\b(?:by summer|spring|fall|winter)\s+20[2-4][0-9]\b|\b(?:third(?:-| )year|final(?:-| )year|penultimate(?: academic)?(?:-| )year)\b", t):
        add(gaps, "Confirm your academic year or exact graduation timing against the employer’s wording.")

    enrolled = req.get("enrolled")
    if enrolled is None and not re.search(r"\b(?:or (?:recently )?(?:completed|graduated)|freshers? (?:are )?(?:welcome|can apply))\b", t):
        if re.search(r"\b(?:currently (?:enrolled|pursuing)|enrolled in|pursuing (?:a|an)|open to students|college students|student teams|for enrolled)\b", t):
            enrolled = True
    if enrolled is True:
        if profile.get("enrolled") is False:
            add(hard, "Listing requires current enrollment.")
        elif profile.get("enrolled") is not True:
            add(gaps, "Confirm current enrollment.")
        else:
            add([], "Current student status matches the stated enrollment requirement.")

    completed = req.get("completed_degree")
    if completed is None and not re.search(r"\b(?:pursuing|currently enrolled|expected to graduate|enrolled in)\b",t):
        completed = bool(re.search(r"\bcompleted\s+(?:b\.?\s?e\b|b\.?\s?tech\b|life sciences? master|a\s+master|master|bachelor)|\bgraduate\s+of\b|\b(?:engineering|related)\s+graduates\s*[,;]",t))
    if completed:
        if profile.get("completed_degree") is False:
            add(hard, "Listing requires an already completed degree.")
        elif profile.get("completed_degree") is not True:
            add(gaps, "Check whether the required degree has already been awarded.")
        else:
            add([], "Profile reports a completed degree; verify the requested level and branch.")

    fields = req.get("degree_fields")
    explicit_fields = isinstance(fields, (list,tuple)) and bool(fields)
    if explicit_fields:
        fields = {_norm(x) for x in fields if _norm(x)}
    else:
        # Category names come only from clauses with a degree/pursuit discriminator.
        clauses = [s for s in re.split(r"[;\n]|\.(?:\s+|$)",t)
                   if re.search(r"\b(degree|degrees|enrolled|pursuing|graduates?|bachelor|master|field)\b|\bbs/ms\b|\bcs\s+or ",s) and not re.search(r"\b(?:preferred|desirable|bonus)\b",s)]
        fields = _course_tags(" ".join(clauses))
    any_branch = bool(re.search(r"\b(any discipline|all disciplines|across disciplines|all branches|any branch)\b",t))
    related = req.get("degree_open") is not False if not explicit_fields else req.get("degree_open") is True
    related = related or bool(re.search(r"\b(?:related|equivalent|such as|e\.g\.)\b",t))
    p_degree = _norm(profile.get("degree") or profile.get("branch"))
    p_tags = _course_tags(p_degree)
    if any_branch:
        add([], "Listing allows all academic disciplines; other requirements still apply.")
    elif fields:
        labels = ", ".join(sorted(fields))
        matches = p_degree in fields or bool(fields & p_tags) or ("engineering" in fields and "engineering" in p_degree)
        if matches:
            add([], f"Your degree field appears in the listing ({labels}).")
        elif explicit_fields and not related and p_degree:
            add(hard, f"Your degree field is outside the listing’s stated list ({labels}).")
        else:
            add(gaps, f"Check branch eligibility. Listing names {labels}; no equivalence assumed.")
    elif re.search(r"\b(?:specified|relevant) degree fields?\b|\bbranch\b",t):
        add(gaps, "Verify the exact branch or degree requirements with the source.")

    e_min,e_max = _experience(t)
    for key,n in (("experience_min_years",0),("experience_max_years",1)):
        v = _number(req.get(key))
        if v is not None:
            if n: e_max = v
            else: e_min = v
    if e_min is not None or e_max is not None:
        e = _number(profile.get("experience_years"))
        if profile.get("experience_confirmed") is False:
            e = None
        qualifier = " professional" if re.search(r"\bprofessional experience\b",t) else ""
        if e_min is not None and e_max is not None:
            bounds = f"{e_min:g}–{e_max:g} years"
        elif e_min is not None:
            bounds = f"at least {e_min:g} years"
        else:
            bounds = f"at most {e_max:g} years"
        if e is None:
            add(gaps, f"Check the experience requirement: {bounds} of{qualifier} experience.")
        elif (e_min is not None and e < e_min) or (e_max is not None and e > e_max):
            add(hard, f"Your entered experience is outside the stated limit ({bounds}{qualifier}).")
        else:
            add([], f"Entered experience is within the stated range ({bounds}{qualifier}).")
    elif re.search(r"\b(?:prior internship|project experience|work experience)\b",t):
        add(gaps, "Check the listing’s experience or project evidence requirements.")

    if req.get("required_note"):
        add(gaps, str(req["required_note"]))
    if row.get("id") == "ngsf" or re.search(r"\b(?:qualifying lab offer|lab offer outside|double.funding)\b",t):
        add(gaps, "Research funding: verify the host lab offer, approved supervisor, and no duplicate funding or host fee.")
    if not source and not signals:
        add(gaps, "The listing does not supply a clear graduation, degree or experience rule.")
    if hard:
        return {"status":"not_fit","reason": hard[0], "signals":signals}
    if gaps:
        return {"status":"check","reason":gaps[0],"signals":signals}
    if signals:
        return {"status":"potential","reason":"No conflict found in the checked rules; review full eligibility.","signals":signals}
    return {"status":"check","reason":"Not enough explicit eligibility information to determine fit.","signals":[]}
