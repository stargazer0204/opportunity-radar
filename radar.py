"""Opportunity Radar India: native Tk app, no project or ChatGPT service dependency."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, time, timedelta, timezone
import json
import os
from pathlib import Path
import re
import tempfile
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener
from radar_extras import (ROLE_TERMS, role_match, TECHSNAP_FEED, CODEFORCES_FEED, TECHSNAP,
                          parse_techsnap, parse_codeforces, public_json, lookup_contact)
from radar_state import file_lock, Busy, apply_refresh

HERE = Path(__file__).resolve().parent
IST = timezone(timedelta(hours=5, minutes=30))
STATE = Path(os.environ.get("APPDATA", Path.home())) / "OpportunityRadarIndia" / "state-v5.json"
KINDS = ("All categories", "Internship", "Full-time", "Competition", "Funding", "Contract", "Freelance", "Part-time", "Unspecified")
STATUSES = ("Not saved", "Saved", "Applied", "Registered", "Interview", "Passed")
BOARDS = {
    "Greenhouse": {"earnin": "EarnIn", "stripe": "Stripe", "razorpaysoftwareprivatelimited": "Razorpay",
                   "twilio": "Twilio", "okta": "Okta", "sumologic": "Sumo Logic", "databricks": "Databricks",
                   "mongodb": "MongoDB", "coinbase": "Coinbase", "rubrik": "Rubrik", "elastic": "Elastic",
                   "gitlab": "GitLab", "fivetran": "Fivetran", "sentinellabs": "SentinelOne",
                   "cloudsek": "CloudSEK", "enterpret": "Enterpret", "karya": "Karya", "rzr": "RZR",
                   "konovo": "Konovo", "commerceiq": "CommerceIQ", "glance": "Glance"},
    "Lever": {"meesho": "Meesho"},
}
INDIA = re.compile(r"\b(india|bengaluru|bangalore|mumbai|pune|hyderabad|gurugram|gurgaon|noida|delhi|chennai|kolkata|ahmedabad|kochi|vadodara|coimbatore|jaipur|indore|bhubaneswar|chandigarh|trivandrum|thiruvananthapuram|mysuru|nagpur|lucknow|surat|mohali)\b", re.I)
INTERN = re.compile(r"\b(intern(?:ship)?|apprentice(?:ship)?|co-op)\b", re.I)
EARLY = re.compile(r"\b(new[ -]grad(?:uate)?|graduate|fresher|entry[ -]level|trainee|campus|university|junior|early career|associate|analyst|engineer i|sde[ -]?[1i])\b", re.I)
SENIOR = re.compile(r"\b(senior|lead|staff|principal|manager|head|director|architect|vp|experienced|iii|iv|sr)\b", re.I)
TYPE_PATTERNS = (("Internship", INTERN),
                 ("Freelance", re.compile(r"\bfreelance(?:r)?\b",re.I)),
                 ("Contract", re.compile(r"\b(contract(?:or)?|temporary|fixed[ -]term)\b",re.I)),
                 ("Part-time", re.compile(r"\bpart[ -]?time\b",re.I)),
                 ("Full-time", re.compile(r"\b(?:full[ -]?time|permanent)\b",re.I)))

def employment_kind(title, text):
    if INTERN.search(title):
        return "Internship"
    # A title such as "Contract Specialist" is not an employment category.
    tail = re.search(r"(?:\(|\[|[–—]|\s-\s)\s*(Freelance|Contract(?:or)?|Part[ -]?time|Full[ -]?time|Fixed[ -]term|Temporary)\s*[)\]]?\s*$",title,re.I)
    evidence = text or (tail.group(1) if tail else "")
    for kind, rule in TYPE_PATTERNS:
        if rule.search(evidence):
            return kind
    return "Unspecified"
KEYS = ("id", "kind", "title", "company", "domain", "location", "end", "eligibility", "url", "pay", "amount", "unit", "note")

def safe_url(value):
    try:
        u = urlsplit(value)
        return u.scheme == "https" and bool(u.hostname) and not u.username and not u.password
    except (ValueError, TypeError, AttributeError):
        return False

def seed_rows():
    primary=json.loads((HERE / "listings.json").read_text(encoding="utf-8"))
    extra=HERE / "extra_listings.json"
    if extra.is_file():
        primary+=json.loads(extra.read_text(encoding="utf-8"))
    return [dict(zip(KEYS, a[:13]), live=False, early=True, **(
                  {"requirements":a[13]} if len(a)>13 and isinstance(a[13],dict) else {}))
            for a in primary]

def read_state(path=STATE):
    empty = {"saved": {}, "cached": [], "stamp": "", "connected": [], "failed": [],
             "contests": [], "contest_connected": [], "contest_failed": [], "drafts": {},
             "last_attempt": "", "last_success": "", "new_ids": [], "new_day": "",
             "profile": {}, "checked_requirements": {}, "draft_rows": {},
             "global_cached": [], "global_connected": [], "global_failed": [],
             "global_last_attempt": "", "source_success": {},
             "discovered": {}, "seen_ids": {}, "presets": {}, "watch_checked": {}}
    try:
        try:
            raw=path.read_text(encoding="utf-8")
        except FileNotFoundError:
            # Older installed builds rewrite only their known schema. Fork once
            # so an old scheduled refresh cannot erase v5 workflow data.
            if path.name!="state-v5.json":
                raise
            raw=path.with_name("state.json").read_text(encoding="utf-8")
        d = json.loads(raw)
        for key, value in empty.items():
            if isinstance(d.get(key), type(value)):
                empty[key] = d[key]
    except (OSError, ValueError, AttributeError):
        pass
    return empty

def mutate_state(edit,path=STATE):
    with file_lock(path.with_suffix(".lock")):
        record=read_state(path)
        edit(record)
        write_state(record,path)
        return record

def write_state(d, path=STATE):
    path.parent.mkdir(parents=True, exist_ok=True)
    h, tmp = tempfile.mkstemp(dir=path.parent, prefix="radar-", suffix=".tmp")
    try:
        with os.fdopen(h, "w", encoding="utf-8") as file:
            json.dump(d, file, ensure_ascii=False, indent=2)
        os.replace(tmp, path)
    finally:
        Path(tmp).unlink(missing_ok=True)

def deadline(row):
    value = row.get("end")
    if not value:
        return None
    if len(value) == 10:
        return datetime.combine(datetime.fromisoformat(value).date(), time.max, IST)
    return datetime.fromisoformat(value).astimezone(IST)

def deadline_label(row):
    d = deadline(row)
    if not d:
        return "Not disclosed"
    if len(row["end"]) == 10:
        return d.strftime("%d %b %Y") + " (time not disclosed)"
    return d.strftime("%d %b %Y, %I:%M %p IST")

def visible(rows, saved, kind, query, minimum, saved_only, early_only, now=None):
    now = now or datetime.now(IST)
    result = []
    for r in rows:
        if kind != KINDS[0] and r["kind"] != kind:
            continue
        if saved_only and r["id"] not in saved:
            continue
        exp=r.get("expires_at")
        if exp and not saved_only:
            try:
                if datetime.fromisoformat(exp).astimezone(IST)<now:
                    continue
            except (TypeError,ValueError):
                pass
        if not saved_only and (deadline(r) and deadline(r) < now or
                                r.get("event_start") and datetime.fromisoformat(r["event_start"])<now):
            continue
        if early_only and not saved_only and r["live"] and not r["early"]:
            continue
        if minimum and (r["kind"] != "Internship" or r["unit"] != "monthly" or r["amount"] < minimum):
            continue
        hay = " ".join(r[k] for k in ("title","company","location","domain","eligibility","note")).casefold()
        if all(word in hay for word in query.casefold().split()):
            result.append(r)
    return sorted(result, key=lambda r: (r["live"], deadline(r) or datetime.max.replace(tzinfo=IST),
                                         r["company"].casefold(), r["title"].casefold()))

def combine(seed, cached, saved, draft_rows=None):
    rows, ids, links, labels = [], set(), set(), set()
    for r in [*seed, *cached, *(dict(item["row"], note="Saved snapshot. Check the source for current availability.")
                               for item in saved.values()), *(dict(row, note="Draft snapshot. Check the original posting for current availability.")
                               for row in (draft_rows or {}).values())]:
        if not safe_url(r["url"]):
            continue
        u = urlsplit(r["url"])
        link = (u.hostname.removeprefix("www."), u.path.rstrip("/"), next((q for q in u.query.split("&") if q.startswith("gh_jid=")), ""))
        label = (r["company"].casefold(), r["title"].casefold(), r["location"].casefold(), r["kind"])
        title_key=re.sub(r"[^a-z0-9]","",r["title"].casefold())
        # A directly checked competition takes precedence over a matching syndicated title.
        label = ("competition",title_key) if r["kind"]=="Competition" else label
        if r["id"] in ids or ((link in links or label in labels) and r["id"] not in saved and r["id"] not in (draft_rows or {})):
            continue
        ids.add(r["id"]); links.add(link); labels.add(label); rows.append(r)
    return rows

def domain(title):
    for label, pattern in (
        ("Data & AI", r"data scien|data engineer|machine learning|\bai\b|research scien"),
        ("Product & Strategy", r"product|strategy"),
        ("Analytics & Business", r"analyst|finance|growth|market|operations|sales|customer|business"),
        ("Pharma & Research", r"pharma|biolog|clinic|health"),
        ("Software", r"software|engineer|developer|tech|programming|security")):
        if re.search(pattern,title,re.I):
            return label
    return "Other"

def normalize(provider, slug, company, data):
    out = []
    items = data["jobs"] if provider == "Greenhouse" else data
    if not isinstance(items, list):
        raise ValueError("Unexpected feed response")
    for item in items:
        if not isinstance(item, dict):
            continue
        cat = item.get("categories") or {}
        title = str(item.get("title") or item.get("text") or "").strip()
        locations = cat.get("allLocations")
        location = (", ".join(str(x) for x in locations) if isinstance(locations,list) and locations
                    else str((item.get("location") or {}).get("name") or cat.get("location") or ""))
        url = item.get("absolute_url") or item.get("hostedUrl") or item.get("applyUrl")
        if not item.get("id") or not title or not safe_url(url):
            continue
        if provider == "Greenhouse" and "internal_job_id" in item and item["internal_job_id"] is None:
            continue
        fields = [str(cat.get("commitment") or ""), str(item.get("employmentType") or "")]
        for m in item.get("metadata") or []:
            if isinstance(m,dict) and re.sub(r"[^a-z]", "", str(m.get("name","")).casefold()) in ("employmenttype","jobtype","commitment","typeofemployment"):
                fields.append(str(m.get("value") or ""))
        kind=employment_kind(title, " ".join(fields).strip())
        early=kind=="Internship" or bool(EARLY.search(title) and not SENIOR.search(title))
        out.append(dict(id=f'{slug}-{item["id"]}', title=title, company=company, location=location or "Not listed",
                        url=url, kind=kind, end=None, pay=None, posted=item.get("first_published") or item.get("createdAt"),
                        amount=0, unit="", domain=domain(title), live=True, early=early, source=company,
                        work_mode=item.get("workplaceType"),
                        eligibility=("Early-career signal in title, not a verified match." if early else
                                     "Experience, degree and employment terms not confirmed."),
                        note=f"Direct {provider} employer posting. Check terms in the source."))
    return out

class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None

def fetch(provider, slug, company):
    url = (f"https://boards-api.greenhouse.io/v1/boards/{slug}/jobs" if provider == "Greenhouse" else
           f"https://api.lever.co/v0/postings/{slug}?mode=json")
    request = Request(url, headers={"Accept":"application/json","User-Agent":"OpportunityRadarIndia/1.0"})
    with build_opener(NoRedirect).open(request, timeout=7) as response:
        body = response.read((10 << 20) + 1)
        if len(body) > (10 << 20):
            raise ValueError("Feed too large")
        return normalize(provider, slug, company, json.loads(body))

def refreshed():
    rows, ok, failed = [], [], []
    with ThreadPoolExecutor(max_workers=15) as pool:
        tasks = {company:pool.submit(fetch, provider, slug, company)
                 for provider, employers in BOARDS.items() for slug, company in employers.items()}
        for company, task in tasks.items():
            try:
                rows.extend(task.result())
                ok.append(company)
            except Exception:
                failed.append(company)
    return rows, sorted(ok), sorted(failed)

def updated_sources(use_global=True):
    now=datetime.now(IST)
    from global_feeds import refresh_global
    from coverage_v5 import refresh_additional
    with ThreadPoolExecutor(max_workers=5) as pool:
        jobs=pool.submit(refreshed)
        global_jobs=pool.submit(refresh_global) if use_global else None
        additional=pool.submit(refresh_additional) if use_global else None
        items={
            "Techsnap":pool.submit(lambda:parse_techsnap(public_json(TECHSNAP_FEED,build_opener(NoRedirect)),now)),
            "Codeforces":pool.submit(lambda:parse_codeforces(public_json(CODEFORCES_FEED,build_opener(NoRedirect)),now))
        }
        rows,ok,failed=jobs.result()
        contest_rows,contest_ok,contest_failed=[],[],[]
        for name,task in items.items():
            try:
                contest_rows.extend(task.result())
                contest_ok.append(name)
            except Exception:
                contest_failed.append(name)
        extra=None
        if global_jobs and additional:
            a=global_jobs.result(); b=additional.result()
            extra=tuple(sorted([*a[i],*b[i]]) if i else [*a[i],*b[i]] for i in range(3))
        return rows,ok,failed,contest_rows,contest_ok,contest_failed,extra

def run_refresh(mode="manual",path=STATE):
    try:
        with file_lock(path.with_name("refresh.lock"),wait=0):
            current=read_state(path)
            try:
                last=datetime.fromisoformat(current["last_attempt"])
            except ValueError:
                last=None
            now=datetime.now(IST)
            if last and now-last<timedelta(minutes=(2 if mode=="manual" else 20)):
                return current,"recent"
            try:
                last_global=datetime.fromisoformat(current["global_last_attempt"])
            except ValueError:
                last_global=None
            use_global=not last_global or now-last_global>=timedelta(hours=1)
            rows,ok,failed,events,eok,efail,extra=updated_sources(use_global)
            state=mutate_state(lambda d:apply_refresh(d,rows,ok,failed,events,eok,efail,datetime.now(IST),extra=extra),path)
            return state,"ok" if ok or eok or (extra and extra[1]) else "offline"
    except Busy:
        return read_state(path),"busy"

def csv_cell(value):
    value=str(value or "")
    return "'"+value if value.lstrip().startswith(("=","+","-","@","\t","\r","\n")) else value

