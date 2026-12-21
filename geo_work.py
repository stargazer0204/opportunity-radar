"""Work arrangement and geography from published evidence; not visa advice."""
from collections.abc import Mapping
import re

MODES = {
    "remote": "remote", "fully remote": "remote", "100% remote": "remote",
    "work from home": "remote", "wfh": "remote", "distributed": "remote",
    "telecommute": "remote", "hybrid": "hybrid",
    "on site": "onsite", "onsite": "onsite", "in office": "onsite",
    "office": "onsite", "in person": "onsite", "not applicable": "na", "na": "na",
}
SCOPES = {"india", "worldwide", "restricted", "international", "unknown"}
NO_JOB = {"competition", "funding", "contest", "event", "hackathon"}
INDIA = re.compile(r"\b(?:india|bengaluru|bangalore|mumbai|delhi|gurugram|gurgaon|noida|hyderabad|pune|chennai|kolkata|ahmedabad|kochi|jaipur|chandigarh|navi mumbai|vadodara|indore|gujarat|maharashtra|karnataka|telangana|tamil nadu)\b", re.I)
WORLD = re.compile(r"\b(?:worldwide|world-wide|world wide|anywhere in the world|any country|all countries|globally remote|remote globally|remote global|global remote|location independent|work from anywhere)\b", re.I)
REGION = re.compile(r"\b(?:APAC|EMEA|AMER|LATAM|ASEAN|EU|EEA|Europe|Asia(?:[- ]Pacific)?|North America|South America|Latin America|Africa|Oceania|Middle East|MENA|US time zones?|UTC\s*[+-]\s*\d{1,2}(?::\d{2})?|GMT\s*[+-]\s*\d{1,2}(?::\d{2})?)\b", re.I)
FOREIGN = re.compile(r"\b(?:United States(?: of America)?|USA|U\.S(?:\.A)?|Canada|United Kingdom|UK|U\.K\.?|Germany|France|Netherlands|Spain|Portugal|Ireland|Italy|Poland|Czechia|Czech Republic|Sweden|Norway|Finland|Denmark|Austria|Switzerland|Belgium|Iceland|Greece|Turkey|Romania|Hungary|Ukraine|Serbia|Bulgaria|Croatia|Slovakia|Slovenia|Estonia|Latvia|Lithuania|Cyprus|Malta|Luxembourg|Australia|New Zealand|Singapore|Hong Kong|China|Japan|Taiwan|South Korea|Korea|Vietnam|Thailand|Malaysia|Indonesia|Philippines|Bangladesh|Pakistan|Sri Lanka|Nepal|Mexico|Brazil|Chile|Colombia|Argentina|Peru|Israel|United Arab Emirates|UAE|Saudi Arabia|Qatar|Kuwait|Egypt|South Africa|Nigeria|Kenya|Dubai|London|Berlin|Paris|Toronto|Vancouver|New York|San Francisco|Los Angeles|Seattle|Boston|Sydney|Melbourne|Tokyo|Seoul|Amsterdam|Dublin|Barcelona|Madrid)\b|\bUS\b")
REMOTE = re.compile(r"\b(?:fully remote|remote|work from home|wfh|telecommute|work from anywhere|remote-first)\b", re.I)
ON_SITE = re.compile(r"\b(?:on[- ]?site|in[- ]office|in[- ]person|office[- ]based)\b", re.I)
FUNCTION_TERMS = re.compile(
    r"\b(?:remote (?:sensing|patient monitoring|diagnostics|telemetry|control|device management|desktop support|access|procedure calls?|server administration)"
    r"|hybrid (?:cloud|cloud computing|infrastructure|powertrain|materials?|vehicles?|applications?))\b",re.I
)
HYBRID = re.compile(r"\b(?:hybrid|\d+ (?:days?|times?) (?:per|a) week in the office|office \d+ (?:days?|times?) (?:per|a) week)\b", re.I)
NEG_REMOTE = re.compile(r"\b(?:no remote|not remote|remote (?:is )?not (?:available|supported|an option|allowed|offered)|remote (?:interview|onboarding|meeting|conference|collaboration|team))\b", re.I)
NEG_INDIA = re.compile(
    r"\b(?:except|excluding|not (?:open|available) (?:to|in)|does not (?:include|cover)|must (?:be|live) outside(?: of)?|only outside(?: of)?|no)\s+(?:candidates? (?:from|in|based in|located in)\s+)?india\b"
    r"|\bindia\s+(?:(?:is|are)\s+)?(?:excluded|not (?:eligible|supported|available))\b", re.I)
LIMIT = re.compile(r"\b(?:only|except|excluding|restricted|limited|based in|reside|located in|within|eligible in|applications? from|must be in|work authori[sz]ation|authori[sz]ed to work)\b", re.I)
MODE_LINE = re.compile(r"\b(?:work (?:is|will be)|role (?:is|will be)|this (?:job|position|role) is|candidates? (?:must|can)|open to|available to|work arrangement|workplace type|remote\s*[:(–—-]|hiring (?:in|across))\b", re.I)
REQUIRED_OFFICE = re.compile(r"\b(?:must|required to|expected to)\b.{0,50}\b(?:work on[- ]?site|be on[- ]?site|work in (?:the )?office|be in (?:the )?office|attend (?:the )?office|in[- ]person)\b", re.I)
STRUCTURED_WORLD = {"worldwide", "global", "anywhere", "any country", "all countries", "world", "all"}
INDIA_CODES = {"india", "in", "ind", "republic of india"}
COUNTRY_KEYS = ("allowed_countries", "remote_countries", "eligible_countries", "applicantLocationRequirements", "applicant_location_requirements", "countries")
PUB_REGION_WORDS = {"apac","emea","amer","asia","europe","eu","eea","latam","oceania","mena","asean","north america","latin america","south america","middle east","africa"}

def _text(value):
    if not isinstance(value, str):
        return ""
    return re.sub(r"\s+", " ", value).strip()

def _mode(value):
    value = _text(value).casefold().replace("–", "-")
    value = re.sub(r"[\s_-]+", " ", value)
    return MODES.get(value)

def _list(value):
    if isinstance(value, Mapping):
        return _list(value.get("countryCode") or value.get("code") or value.get("addressCountry") or value.get("country") or value.get("name") or value.get("value"))
    if isinstance(value, (list, tuple)):
        return [x for v in value for x in _list(v)]
    if not isinstance(value, str):
        return []
    return [s for part in re.split(r"[,;|/]", value) if (s := _text(part))]

def _matches(rx, value):
    found = rx.search(value)
    return found.group().strip() if found else ""

def _scope_country(values):
    # Restricted country/region list overrides an inconsistent 'worldwide' token.
    countries = [(v, v.casefold()) for v in values]
    bounded = [(v, k) for v, k in countries if k not in STRUCTURED_WORLD and k not in {"n/a", "unknown", "unspecified", "none", "remote", "-", "–", "—"}]
    known = [(v,k) for v,k in bounded if k in INDIA_CODES or k in PUB_REGION_WORDS or
             FOREIGN.search(v) or FOREIGN.search(v.title()) or re.fullmatch(r"[A-Z]{2,3}",v)]
    # Explicit lists may contain country names beyond the common free-text lexicon.
    if bounded:
        if any(k in INDIA_CODES for _,k in known):
            return "india", ", ".join(v for v,_ in bounded)
        return "restricted", ", ".join(v for v,_ in bounded)
    if any(k in STRUCTURED_WORLD for _,k in countries):
        return "worldwide", next(v for v,k in countries if k in STRUCTURED_WORLD)
    return "unknown", ""

def classify(row):
    """Classify a posted role; clear unreported values remain unknown."""
    if not isinstance(row, Mapping):
        return {"work_mode":"unknown","geo_scope":"unknown","work_evidence":"No source facts available."}
    kind = _text(row.get("kind") or row.get("type")).casefold()
    if kind in NO_JOB:
        return {"work_mode":"na","geo_scope":"unknown","work_evidence":"Not a job; work arrangement filters do not apply."}

    supplied_evidence = _text(row.get("work_evidence"))[:230]
    evidence = []
    loc = _text(row.get("location"))[:500]
    title = FUNCTION_TERMS.sub("",_text(row.get("title"))[:300])
    raw_scope = _text(row.get("geo_scope")).casefold()
    source = " · ".join(s for s in (_text(row.get("eligibility")), _text(row.get("note")), supplied_evidence,
                                    _text(row.get("location_requirements")), _text(row.get("remote_location"))) if s)[:3000]
    explicit_mode = next((v for key in ("work_mode","workplace_type","workplaceType","jobLocationType")
                          if (v := _mode(row.get(key)))), None)
    fields = f"{loc} · {title}"
    remote_meta = REMOTE.search(NEG_REMOTE.sub("", fields))
    onsite_meta = ON_SITE.search(fields)
    hybrid_meta = HYBRID.search(fields)
    hard_office = REQUIRED_OFFICE.search(source)
    statements = re.split(r"[.;•·\n]", source)
    explicit_notes = [s for s in statements if MODE_LINE.search(s)]
    explicit_modes = FUNCTION_TERMS.sub("", " · ".join(explicit_notes))
    hybrid_denial = bool(re.search(r"\b(?:no hybrid|not hybrid|hybrid (?:is )?not (?:available|offered|allowed))\b",fields+" · "+source,re.I))
    hybrid_offer = bool(HYBRID.search(explicit_modes) and not re.search(r"\bhybrid (?:cloud|systems?|models?|infrastructure)\b",explicit_modes,re.I))
    remote_denial = bool(NEG_REMOTE.search(fields) or re.search(r"\b(?:no remote work|remote work is not available|this is not a remote)",source,re.I))
    # A structured hybrid label is not contradicted by ordinary office requirements.
    if (hybrid_meta or explicit_mode == "hybrid" or hybrid_offer) and not (remote_denial or hybrid_denial):
        mode = "hybrid"
        evidence.append("Posting lists hybrid work.")
    elif remote_denial or hard_office:
        mode = "onsite" if onsite_meta or explicit_mode == "onsite" or hard_office else "unknown"
        evidence.append("Posting requires office attendance." if mode=="onsite" else "Remote work is not offered; office format is unreported.")
    elif explicit_mode in {"remote","onsite","na"} and ((explicit_mode=="remote" and onsite_meta) or (explicit_mode=="onsite" and remote_meta)):
        mode = "unknown"
        evidence.append("Workplace field and location/title conflict.")
    elif explicit_mode:
        mode = explicit_mode
        evidence.append("Source workplace field: " + mode + ".")
    elif remote_meta and onsite_meta:
        mode = "unknown"
        evidence.append("Posting mentions both remote and on-site; no single format is confirmed.")
    elif remote_meta:
        mode = "remote"
        evidence.append(f"Posting location/title says {remote_meta.group()}.")
    elif onsite_meta:
        mode = "onsite"
        evidence.append(f"Posting location/title says {onsite_meta.group()}.")
    else:
        text_mode = explicit_modes
        if REMOTE.search(NEG_REMOTE.sub("", text_mode)) and not ON_SITE.search(text_mode):
            mode = "remote"
            evidence.append("Role description explicitly offers remote work.")
        elif ON_SITE.search(text_mode) and not REMOTE.search(text_mode):
            mode = "onsite"
            evidence.append("Role description explicitly states office work.")
        else:
            mode = "unknown"
            evidence.append("Work arrangement not stated.")

    country_key, countries = next(((k, v) for k in COUNTRY_KEYS if (v := _list(row.get(k)))), ("",[]))
    list_scope, list_geo = _scope_country(countries)
    restrictions = [s for s in re.split(r"[;•·\n]", source) if LIMIT.search(s) or MODE_LINE.search(s)]
    explicit_requirements = " · ".join(restrictions)
    # Only use title geography when connected to workplace wording; e.g. 'India Sales Manager' isn't enough.
    place = " · ".join(s for s in (loc, title if (REMOTE.search(title) and (INDIA.search(title) or REGION.search(title) or FOREIGN.search(title) or WORLD.search(title))) else "",
                                   explicit_requirements) if s)
    excluded_india = bool(NEG_INDIA.search(place))
    def geo_place(value):
        # Office hours and timezone overlap are not candidate-location grants.
        return re.sub(r"\b(?:India|Indian)\s+(?:standard\s+)?(?:time[- ]?zone|time|hours|work(?:ing)? hours|shift)\b",
                      "",value,flags=re.I)
    india_place = geo_place(place)
    has_india = bool(INDIA.search(india_place)) and not excluded_india
    mandatory_foreign = any(
        (REGION.search(s) or FOREIGN.search(s)) and not INDIA.search(geo_place(s)) and
        re.search(r"\b(?:must (?:currently )?(?:be based|be located|live|reside)|only(?: hiring)? (?:in|from|within)|applicants? (?:must be|are required to be) (?:based|located)|work authori[sz]ation|authori[sz]ed to work)\b",s,re.I)
        for s in restrictions
    )
    explicit_india = bool(INDIA.search(geo_place(loc))) or any(INDIA.search(geo_place(s)) and LIMIT.search(s) for s in restrictions) or bool(INDIA.search(geo_place(title)) and REMOTE.search(title))

    other_place = _matches(REGION, place) or _matches(FOREIGN, place)
    worldwide_place = _matches(WORLD, place) or (loc if loc.casefold() in STRUCTURED_WORLD else "")
    # 'Global remote (Europe only)' lists a restriction. Company headquarters in a note alone doesn't override.
    bounded = bool(other_place) or excluded_india or bool(re.search(r"\b(?:except|excluding|location restrictions apply|countries only|approved countries|certain countries|time[- ]?zone overlap|must overlap|must work .{0,24}hours)\b", place, re.I))
    scope = "unknown"
    if mode == "remote":
        if excluded_india:
            scope = "restricted"
            evidence.append("Posting explicitly excludes India.")
        elif mandatory_foreign and (has_india or list_scope=="india" or raw_scope=="india"):
            scope = "restricted"
            evidence.append("India is mentioned, but a separate mandatory location requirement points outside India. Check the source.")
        elif list_scope in {"india","restricted"}:
            scope = list_scope
            evidence.append(f"Posted eligible locations: {list_geo[:125]}.")
        elif raw_scope == "restricted":
            scope = "restricted"
            evidence.append("Source reports a location restriction.")
        elif has_india and explicit_india and not (worldwide_place and other_place and LIMIT.search(place)):
            scope = "india"
            evidence.append("Posting names India/an Indian city as a remote location.")
        elif bounded:
            scope = "restricted"
            evidence.append(f"Posting names a geographic restriction{': ' + other_place if other_place else ''}.")
        elif raw_scope in {"india","worldwide","international"}:
            scope = "restricted" if raw_scope == "international" else raw_scope
            evidence.append("Source explicitly reports " + raw_scope + " scope.")
        elif list_scope == "worldwide" or worldwide_place:
            scope = "worldwide"
            evidence.append(f"Posting explicitly says {worldwide_place or list_geo}.")
        else:
            evidence.append("Remote country eligibility not stated.")
    else:
        if raw_scope in {"india","restricted","international"}:
            scope = raw_scope
            evidence.append("Source location scope: " + scope + ".")
        elif not excluded_india and (list_scope=="india" or INDIA.search(loc)):
            scope = "india"
            evidence.append("Posting lists an Indian location.")
        elif loc and FOREIGN.search(loc) and not remote_meta:
            scope = "international"
            evidence.append("Posting lists a non-Indian location.")
        elif list_scope=="restricted" or (remote_meta and other_place):
            scope = "restricted"
            evidence.append("Posting lists restricted locations; confirm work arrangement.")

    if supplied_evidence:
        evidence.append(supplied_evidence)
    return {"work_mode":mode, "geo_scope":scope, "work_evidence":" ".join(evidence)[:450]}
