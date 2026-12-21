"""Global listings from public documented employer APIs and publisher-supplied feeds.

Jobicy's published fair use requires one automated sync pass per hour at most.
Call refresh_global() only when that cooldown expires. A source failure is not
a closure signal. Preserve the visible source name and canonical link in UI.
Sources: developers.ashbyhq.com/docs/public-job-posting-api,
github.com/Jobicy/remote-jobs-api, weworkremotely.com/remote-job-rss-feed,
and jobs.wordpress.net/feed/ (advertised by the publisher's home page).
"""
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from hashlib import sha256
from html import unescape
from html.parser import HTMLParser
import json
import re
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener
import xml.etree.ElementTree as ET

ASHBY = {
    "ramp":"Ramp", "cohere":"Cohere", "notion":"Notion", "clickhouse":"ClickHouse",
    "g2":"G2", "posthog":"PostHog", "linear":"Linear", "amplify":"Amplify"
}
SOURCE_INFO = {**{name:f"https://jobs.ashbyhq.com/{slug}" for slug,name in ASHBY.items()},
               "Jobicy":"https://jobicy.com/jobs-rss-feed",
               "We Work Remotely":"https://weworkremotely.com/remote-job-rss-feed",
               "WordPress Jobs":"https://jobs.wordpress.net/"}
JOBICY = "https://jobicy.com/api/jobs?count=100"
WWR = "https://weworkremotely.com/remote-jobs.rss"
WORDPRESS = "https://jobs.wordpress.net/feed/"
LIMIT = 16 * 1024 * 1024
INTERN = re.compile(r"\b(intern(?:ship)?|apprentice(?:ship)?|co[- ]?op)\b",re.I)
EARLY = re.compile(r"\b(new[ -]grad(?:uate)?|fresher|early[ -]career|entry[ -]level|junior|trainee)\b",re.I)
SENIOR = re.compile(r"\b(senior|staff|principal|director|head|vp|lead)\b", re.I)
WORLD = re.compile(r"^(?:remote[ ,/•·–-]+)?(?:worldwide|anywhere(?: in the world)?|global)\.?$", re.I)

class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None

def _fetch(url,fmt):
    request=Request(url,headers={
        "Accept":"application/json" if fmt=="json" else "application/rss+xml, application/xml, text/xml",
        "User-Agent":"OpportunityRadar/4.0"})
    with build_opener(_NoRedirect).open(request,timeout=9) as response:
        output=response.read(LIMIT+1)
    if len(output)>LIMIT:
        raise ValueError("Feed response exceeded size limit")
    return json.loads(output) if fmt=="json" else output

def _safe_url(raw, host, prefix):
    if not isinstance(raw,str) or any(ord(ch)<32 or ch=="\\" for ch in raw):
        return None
    try:
        u=urlsplit(raw)
        if u.scheme!="https" or u.hostname!=host or u.username or u.password or u.port not in (None,443):
            return None
        path_matches = (u.path.casefold().startswith(prefix.casefold()) if host=="jobs.ashbyhq.com" else u.path.startswith(prefix))
        if not path_matches or len(u.path)<=len(prefix):
            return None
    except ValueError:
        return None
    return raw

def _clean(s, maximum=260):
    s=unescape(str(s or ""))
    return " ".join(s.split())[:maximum]

def _mode(value):
    return {"remote":"Remote","hybrid":"Hybrid","onsite":"Onsite"}.get(
        re.sub(r"[^a-z]","",_clean(value).casefold()), "Not disclosed")

def _domain(name):
    for label,rx in (
        ("Data & AI",r"data scien|data engin|machine learning|analytics|\bai\b|research scien"),
        ("Pharma & Research",r"pharma|biolog|clinical|healthcare"),
        ("Product & Strategy",r"product|strategy"),
        ("Software",r"software|developer|engineer|devops|wordpress|\bqa\b"),
        ("Analytics & Business",r"sales|finance|market|operations|analyst|business"),
    ):
        if re.search(rx,name,re.I): return label
    return "Other"

def _kind(title,*types):
    words = " ".join(_clean(x) for x in types).casefold()
    if INTERN.search(title+" "+words):
        return "Internship"
    if re.search(r"\b(freelanc(?:e|er|ing)|project.based)\b",words):
        return "Freelance"
    if re.search(r"\b(contract(?:or)?|temporary|fixed.term)\b",words):
        return "Contract"
    if re.search(r"\bpart[ -]?time\b",words):
        return "Part-time"
    if re.search(r"\bfull[ -]?time\b",words):
        return "Full-time"
    return "Unspecified"

def _row(*, title, company, source, ident, location, url, kind, mode, pay=None,
         evidence="", note="", level="", employment=None, countries=(), expires=None, published=None):
    return dict(
        id=ident,kind=kind,title=title,company=company,domain=_domain(title),
        location=location or ("Remote; hiring region not disclosed" if mode=="Remote" else "Not disclosed"),
        end=None,
        eligibility="Check the source for country, work authorization, degree, and experience requirements.",
        url=url,pay=pay,amount=0,unit="",note=note,live=True,
        early=(kind=="Internship" or (not SENIOR.search(title) and bool(EARLY.search(title) or re.search(r"\b(entry[ -]level|junior)\b",level,re.I)))),
        source=source,feed=source,source_url=SOURCE_INFO[source],work_mode=mode,
        work_evidence=evidence,employment=employment or kind,
        allowed_countries=list(countries),expires_at=expires,published_at=published)

def _time(s):
    if not s: return None
    try: dt=datetime.fromisoformat(str(s).replace("Z","+00:00"))
    except ValueError:
        try: dt=parsedate_to_datetime(str(s))
        except (ValueError, TypeError, OverflowError): return None
    return dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt.astimezone(timezone.utc)

def _iso(s):
    d=_time(s)
    return d.isoformat() if d else None

def _active(exp, now):
    d=_time(exp)
    return not d or d > now

def _list(data,key):
    if not isinstance(data,dict) or not isinstance(data.get(key),list):
        raise ValueError("Unrecognized JSON feed")
    return (x for x in data[key] if isinstance(x,dict))

def parse_ashby(data,slug):
    company=ASHBY[slug]
    for j in _list(data,"jobs"):
        title,ident = _clean(j.get("title")),_clean(j.get("id"),80)
        url=_safe_url(j.get("jobUrl"),"jobs.ashbyhq.com",f"/{slug}/")
        if not title or not ident or not url or j.get("isListed") is not True:
            continue
        locs=[j]
        if isinstance(j.get("secondaryLocations"),list):
            locs.extend(x for x in j["secondaryLocations"] if isinstance(x,dict))
        places=[]; countries=[]
        for loc in locs:
            place=_clean(loc.get("location"))
            address=loc.get("address") or {}
            postal=(address.get("postalAddress") or {}) if isinstance(address,dict) else {}
            country=_clean(postal.get("addressCountry")) if isinstance(postal,dict) else ""
            if place and place not in places: places.append(place)
            if country and country not in countries: countries.append(country)
        location="; ".join(places)[:400]
        mode=_mode(j.get("workplaceType"))
        if mode=="Not disclosed" and j.get("isRemote") is True:
            mode="Remote"
        comp=j.get("compensation")
        pay=None
        if isinstance(comp,dict) and j.get("shouldDisplayCompensationOnJobPostings") is not False:
            pay=_clean(comp.get("compensationTierSummary") or comp.get("scrapeableCompensationSalarySummary")) or None
        kind=_kind(title,j.get("employmentType"))
        yield _row(title=title,company=company,source=company,ident=f"ashby-{slug}-{ident}",
                   location=location,url=url,kind=kind,mode=mode,pay=pay,countries=countries,
                   evidence=location,note="Official employer posting via Ashby. Remote roles may still have country restrictions.",
                   published=_iso(j.get("publishedAt")))

def _salary(j):
    low,high=(j.get("salaryMin"), j.get("salaryMax"))
    currency=_clean(j.get("salaryCurrency"),12)
    if not re.fullmatch(r"[A-Z]{3}",currency):
        return None
    vals=[v for v in (low,high) if type(v) in (int,float) and 0<v<10**11]
    if not vals: return None
    value=f"{min(vals):,.2f}".removesuffix(".00")
    if min(vals)!=max(vals): value+="–"+f"{max(vals):,.2f}".removesuffix(".00")
    period=_clean(j.get("salaryPeriod"),22)
    return f"{currency} {value}"+(f" · {period}" if period else "")

def parse_jobicy(data, now=None):
    now=now or datetime.now(timezone.utc)
    for j in _list(data,"jobs"):
        title,ident=_clean(j.get("jobTitle")),_clean(j.get("id"),60)
        company=_clean(j.get("companyName"))
        url=_safe_url(j.get("url"),"jobicy.com","/jobs/")
        if not title or not ident or not company or not url or not _active(j.get("expiryDate"),now):
            continue
        loc=_clean(j.get("jobGeo"),400)
        types=j.get("jobTypeSlugs") or j.get("jobType") or ""
        if isinstance(types,list): types=" ".join(_clean(x) for x in types)
        kind=_kind(title,types)
        yield _row(title=title,company=company,source="Jobicy",ident=f"jobicy-{ident}",
                   location=loc,url=url,kind=kind,mode="Remote",pay=_salary(j),
                   evidence=loc,level=_clean(j.get("jobLevel")),published=_iso(j.get("pubDate")),
                   expires=_iso(j.get("expiryDate")),
                   note="Cross-company remote listing via Jobicy. Allowed locations are as published; confirm before applying.")

def _rss(raw):
    # Reject XML entity declarations rather than allowing arbitrary expansion.
    if not isinstance(raw,bytes) or len(raw)>LIMIT or re.search(br"<!\s*(?:DOCTYPE|ENTITY)\b",raw,re.I):
        raise ValueError("Unsafe or oversized RSS document")
    root=ET.fromstring(raw)
    chan=root.find("channel")
    if root.tag!="rss" or chan is None: raise ValueError("Unrecognized RSS feed")
    return chan.findall("item")

def parse_wwr(raw,now=None):
    now=now or datetime.now(timezone.utc)
    for j in _rss(raw):
        title=_clean(j.findtext("title"))
        company,sep,role=title.partition(": ")
        if not sep: company,role="Employer not identified",title
        url=_safe_url(j.findtext("link"),"weworkremotely.com","/remote-jobs/")
        exp=j.findtext("expires_at")
        if not role or not url or not _active(exp,now): continue
        # A separately published country restriction overrides any generic region.
        countries=_clean(j.findtext("country"),400)
        region=_clean(j.findtext("region"),400)
        loc=countries or region
        stable=urlsplit(url).path
        yield _row(title=role,company=company,source="We Work Remotely",
                   ident=f"wwr-{stable.rsplit('/',1)[-1]}",location=loc,url=url,
                   kind=_kind(role,j.findtext("type")),mode="Remote",evidence=loc,
                   expires=_iso(exp),published=_iso(j.findtext("pubDate")),
                   note="Cross-company remote listing via We Work Remotely. Confirm regional limits and terms on the listing.")

class _Text(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts=[]
    def handle_data(self,data):
        self.parts.append(data)

def _plain(html):
    p=_Text()
    p.feed(str(html or "")[:12000])
    return _clean(" ".join(p.parts),6000)

def parse_wordpress(raw,now=None):
    now=now or datetime.now(timezone.utc)
    for j in _rss(raw):
        title=_clean(j.findtext("title"))
        url=_safe_url(j.findtext("link"),"jobs.wordpress.net","/job/")
        published=_time(j.findtext("pubDate"))
        if not title or not url or not published or published+timedelta(days=21)<=now:
            continue
        # Only transform the publisher's feed, not job-page HTML. Don't store raw
        # excerpts, poster names, emails, or instructions from third-party listings.
        body=_plain(j.findtext("{http://purl.org/rss/1.0/modules/content/}encoded") or j.findtext("description"))
        if re.search(r"\b(exploit|vulnerability|penetration test|security audit|bypass|phishing)\b",title,re.I):
            continue
        kind="Unspecified"; project=False
        if re.search(r"\b(ongoing monthly|long.term contractor|paid contract|contractor position)\b",body,re.I):
            kind="Contract"
        elif re.search(r"\b(fixed.price|one.time project|one.off project|project overview|project scope|deliverables for this project|freelanc(?:e|er) to (?:build|design|clean up|translate))\b",title+" "+body[:3200],re.I):
            if not re.search(r"\b(pro bono|unpaid|volunteer)\b",body,re.I):
                kind,project="Freelance",True
        elif re.search(r"\bfull[ -]time\b",title+" "+body[:700],re.I):
            kind="Full-time"
        elif re.search(r"\bpart[ -]time\b",title+" "+body[:700],re.I):
            kind="Part-time"
        if kind=="Unspecified":
            # Don't infer open scope, pay, or work arrangement from a bare RSS item.
            continue
        evidence=""
        explicit=re.search(r"\b(?:based in|must be based in|open to professionals based in) (the United States|the UK|United Kingdom|Canada|Australia|Latin America|Europe|India)\b",body,re.I)
        if explicit:
            evidence=_clean(explicit[1])
        # “Remote candidates considered” is not an unconditional remote commitment.
        mode="Remote" if re.search(r"\b(?:fully remote|remote (?:position|contractor position|role)|100% remote)\b",body,re.I) else "Not disclosed"
        yield _row(title=title,company="Client listed on WordPress Jobs",source="WordPress Jobs",
                   ident="wpjobs-"+sha256(urlsplit(url).path.encode()).hexdigest()[:18],
                   location=evidence,url=url,kind=kind,mode=mode,evidence=evidence,
                   employment="Freelance project" if project else kind,
                   published=published.isoformat(),
                   note=("Project listing via WordPress Jobs. Verify scope, budget, and client before proposing."
                         if project else "Listing via WordPress Jobs. Verify location and contract terms before replying."))

def refresh_global():
    """Fetch the supplementary sources; source statuses are distinct from row scope."""
    tasks={
        **{name:(f"https://api.ashbyhq.com/posting-api/job-board/{slug}?includeCompensation=true",
                 "json",lambda data,s=slug: list(parse_ashby(data,s))) for slug,name in ASHBY.items()},
        "Jobicy":(JOBICY,"json",lambda d:list(parse_jobicy(d))),
        "We Work Remotely":(WWR,"rss",lambda d:list(parse_wwr(d))),
        "WordPress Jobs":(WORDPRESS,"rss",lambda d:list(parse_wordpress(d))),
    }
    def get(spec):
        url,fmt,parser=spec
        return parser(_fetch(url,fmt))
    rows=[]; ok=[]; failed=[]
    with ThreadPoolExecutor(max_workers=9) as pool:
        running={pool.submit(get,spec): name for name,spec in tasks.items()}
        for task in as_completed(running):
            name=running[task]
            try:
                rows.extend(task.result())
                ok.append(name)
            except (OSError, ValueError, TypeError, ET.ParseError, OverflowError):
                failed.append(name)
    keys=set(); unique=[]
    for row in sorted(rows,key=lambda x:(x["feed"].casefold(),x["id"])):
        if row["id"] not in keys:
            unique.append(row)
            keys.add(row["id"])
    return unique,sorted(ok),sorted(failed)
