"""V5 official-program watchlist and bounded, public SmartRecruiters internship scan.

Program pages and manual marketplaces are separate from live application rows.
Posting API: https://developers.smartrecruiters.com/reference/v1listpostings
"""
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
import json
import re
from urllib.parse import urlencode
from urllib.request import HTTPRedirectHandler, Request, build_opener

WATCHLIST_CATEGORIES = ("India early careers", "Global research", "Open-source programs", "Freelance marketplaces")
_WATCH_KEYS = ("id", "title", "organization", "category", "region", "url", "coverage", "caveat")
_WATCHLIST = (
    ("gs-india", "Summer Analyst Program", "Goldman Sachs", "India early careers", "India",
     "https://www.goldmansachs.com/careers/students/programs-and-internships/india/summer-analyst-program/",
     "Official program page", "Check the posted graduation batch, division, office and current application status."),
    ("microsoft-university", "Global University Internships", "Microsoft", "India early careers", "India and other countries",
     "https://careers.microsoft.com/v2/global/en/universityinternship",
     "Official program page", "Eligibility differs by country and program. Check remaining semesters and the location-specific listing."),
    ("visa-early", "Student and Early Careers Programs", "Visa", "India early careers", "Global offices",
     "https://corporate.visa.com/en/careers/early-careers.html",
     "Official program page", "Internships and graduate programs are separate. Check work authorization and the specific office."),
    ("dr-reddys-early", "Summer Internships and Early Careers", "Dr. Reddy’s", "India early careers", "India",
     "https://careers.drreddys.com/early-careers",
     "Official program page", "Campus and hiring competition eligibility may differ by institute, branch and cycle."),
    ("cipla-campus", "Campus Programs and TechOps", "Cipla", "India early careers", "India",
     "https://www.cipla.com/careers/campus",
     "Official program page", "TechOps and MBA summer internships are separate pathways. Check the role, campus route and degree requirement."),
    ("niti-internship", "NITI Aayog Internship Scheme", "NITI Aayog", "India early careers", "India",
     "https://www.niti.gov.in/work-niti/opportunities",
     "Official program page", "This scheme is unpaid. Check the official guidelines, application window and academic requirements."),
    ("cern-summer", "Summer Studentship", "CERN", "Global research", "Geneva, Switzerland",
     "https://careers.cern/programmes/summer-studentship/",
     "Official program page", "Check applicable degree fields, completed semesters, continued enrollment and the current call."),
    ("cern-openlab", "Openlab Summer Student Programme", "CERN openlab", "Global research", "Geneva, Switzerland",
     "https://openlab.cern/cern-openlab-summer-student-programme",
     "Official program page", "Requires the specified study progress and a strong computing profile. Review official branch guidance; do not assume eligibility."),
    ("oist-research", "Research Internship", "OIST", "Global research", "Okinawa, Japan",
     "https://www.oist.jp/admissions/research-internship/apply-research-internship",
     "Official program page", "Check degree stage, host research availability, written materials and application fee on the official page."),
    ("ista-scientific", "Year-round Scientific Internships", "ISTA", "Global research", "Austria",
     "https://phd.ista.ac.at/scientific-internships/",
     "Official program page", "This is not the separate summer fellowship. Placement depends on research group match, funding and institutional approval."),
    ("gsoc", "Google Summer of Code", "Google", "Open-source programs", "Online",
     "https://summerofcode.withgoogle.com/get-started",
     "Official program page", "Stipended open-source contribution, not employment. Check the contributor eligibility and current cycle."),
    ("outreachy", "Outreachy Internships", "Outreachy", "Open-source programs", "Remote",
     "https://www.outreachy.org/apply/",
     "Official program page", "Paid remote program with applicant-specific eligibility, availability, school-calendar and contribution rules."),
    ("lfx", "LFX Mentorship", "Linux Foundation", "Open-source programs", "Varies by project",
     "https://lfx.linuxfoundation.org/tools/mentorship/",
     "Official program page", "Some projects offer stipends and others do not. Verify each project’s requirements and current intake."),
    ("upwork-browse", "Browse Freelance Jobs", "Upwork", "Freelance marketplaces", "Marketplace; eligibility varies",
     "https://www.upwork.com/freelance-jobs/",
     "Manual browse only", "Not an imported feed. Check the client, fees, permitted location and funded milestones on Upwork."),
    ("freelancer-browse", "Browse Freelance Jobs & Contests", "Freelancer.com", "Freelance marketplaces", "Marketplace; eligibility varies",
     "https://www.freelancer.com/jobs",
     "Manual browse only", "Not an imported feed. Projects, local work and contests differ; check fees and payout rules."),
    ("contra-browse", "Find Freelance Jobs", "Contra", "Freelance marketplaces", "Marketplace; eligibility varies",
     "https://contra.com/features/find-freelance-jobs",
     "Manual browse only", "Not an imported feed. Some projects may require a portfolio, account or location-specific payout eligibility."),
    ("peopleperhour-browse", "Browse Freelance Projects", "PeoplePerHour", "Freelance marketplaces", "Marketplace; eligibility varies",
     "https://www.peopleperhour.com/freelance-jobs",
     "Manual browse only", "Not an imported feed. Verify seller approval, project scope, fees and payment terms on the platform."),
)
def get_watchlist(category=None):
    """Return distinct copies in display order; no listing availability inferred."""
    return [dict(zip(_WATCH_KEYS, row)) for row in _WATCHLIST
            if not category or category == "All" or row[3] == category]

_ORGS = {"CERN":"CERN internships", "BoschGroup":"Bosch internships", "WesternDigital":"Western Digital internships"}
ADDITIONAL_SOURCE_INFO = {label:f"https://jobs.smartrecruiters.com/{slug}" for slug,label in _ORGS.items()}
_QUERY = {
    "CERN": ({"q":"intern"}, {"q":"studentship"}),
    "BoschGroup": ({"q":"internship"}, {"q":"intern", "country":"in"}),
    "WesternDigital": ({"q":"intern"},),
}
_CORE = re.compile(r"\b(intern(?:ship)?|studentships?|co[ -]?op|apprentice(?:ship)?)\b",re.I)
_ID = re.compile(r"^\d{8,22}$")

def _string(s, n=300):
    return " ".join(str(s or "").split())[:n]

def _posting_date(s):
    try:
        dt=datetime.fromisoformat(s.replace("Z","+00:00"))
        return dt.astimezone(timezone.utc).isoformat() if dt.tzinfo else None
    except (AttributeError, TypeError, ValueError):
        return None

def _domain(title):
    for label,rx in (
        ("Data & AI",r"machine learning|data sci|analytics|robotics|\bai\b|big data"),
        ("Software",r"software|developer|\bIT\b|computing|information technology"),
        ("Pharma & Research",r"physics|laboratory|medical|bioengineering|research"),
        ("Product & Strategy",r"product management|strategy"),
        ("Analytics & Business",r"finance|tax|marketing|operation|analyst"),
        ("Engineering",r"engineering|engineer|manufactur"),
    ):
        if re.search(rx,title,re.I): return label
    return "Other"

def _public_rows(payload,slug):
    if not isinstance(payload,dict) or not isinstance(payload.get("content"),list):
        raise ValueError("Unrecognized public posting format")
    feed= _ORGS[slug]
    for item in payload["content"]:
        if not isinstance(item,dict): continue
        raw_vis=item.get("visibility")
        if not isinstance(raw_vis,str) or raw_vis.casefold()!="public": continue
        ident=_string(item.get("id"),30)
        title=_string(item.get("name"))
        employment=item.get("typeOfEmployment")
        if not isinstance(employment,dict): employment={}
        if not _ID.fullmatch(ident) or not title or not (
            _string(employment.get("id")).casefold()=="intern" or _CORE.search(title)
        ): continue
        location=item.get("location") or {}
        if not isinstance(location,dict): location={}
        country=_string(location.get("country"),10).upper()
        place=_string(location.get("fullLocation")) or ", ".join(
            x for x in (_string(location.get("city")), _string(location.get("region")), country) if x)
        if location.get("hybrid") is True:
            mode="Hybrid"
        elif location.get("remote") is True:
            mode="Remote"
        elif location.get("remote") is False and location.get("hybrid") is False and place:
            mode="Onsite"
        else:
            mode="Not disclosed"
        company=_string((item.get("company") or {}).get("name")) if isinstance(item.get("company"),dict) else ""
        yield {
            "id":f"smart-{slug.casefold()}-{ident}", "kind":"Internship", "title":title,
            "company":company or feed.removesuffix(" internships"), "domain":_domain(title),
            "location":place or "Not disclosed", "end":None, "eligibility":
                "Check degree, academic year and work authorization on the public employer posting.",
            "url":f"https://jobs.smartrecruiters.com/{slug}/{ident}", "pay":None, "amount":0, "unit":"",
            "note":"Official employer posting via SmartRecruiters. Limited internship search, not the full career board.",
            "live":True, "early":True, "source":feed, "source_url":ADDITIONAL_SOURCE_INFO[feed], "feed":feed,
            "work_mode":mode, "work_evidence":place, "allowed_countries":[country] if re.fullmatch("[A-Z]{2}",country) else [],
            "employment":"Internship", "published_at":_posting_date(item.get("releasedDate")),
        }

class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(self,req,fp,code,msg,headers,newurl):
        return None

def _request(slug, params):
    url=f"https://api.smartrecruiters.com/v1/companies/{slug}/postings?"+urlencode({
        "destination":"PUBLIC", "limit":100, **params})
    request=Request(url,headers={"Accept":"application/json","User-Agent":"OpportunityRadar/5.0"})
    with build_opener(_NoRedirect).open(request,timeout=8) as r:
        body=r.read((4<<20)+1)
    if len(body)>4<<20:
        raise ValueError("Posting response exceeded size limit")
    return json.loads(body)

def refresh_additional():
    """Return (rows, connected source labels, failed source labels)."""
    def fetch_query(slug, params):
        return list(_public_rows(_request(slug,params),slug))
    rows={slug:{} for slug in _ORGS}
    bad=set()
    with ThreadPoolExecutor(max_workers=5) as pool:
        active={pool.submit(fetch_query,slug,params):slug
                for slug,queries in _QUERY.items() for params in queries}
        for fut in as_completed(active):
            slug=active[fut]
            try:
                for item in fut.result():
                    rows[slug][item["id"]]=item
            except (OSError,ValueError,TypeError):
                bad.add(slug)
    # A partially fetched source is not authoritative for replacing its cache.
    return ([row for slug in _ORGS if slug not in bad
             for _,row in sorted(rows[slug].items())],
            sorted(_ORGS[s] for s in _ORGS if s not in bad),
            sorted(_ORGS[s] for s in bad))
