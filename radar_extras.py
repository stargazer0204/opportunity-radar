"""Public competition discovery, role filters, and published hiring contacts."""
from datetime import datetime, timedelta, timezone
from html import unescape
from html.parser import HTMLParser
import json
import re
from urllib.parse import urlsplit, unquote, quote
from urllib.request import Request

TECHSNAP="https://techsnap.in/hackathons"
TECHSNAP_FEED=TECHSNAP+"/feed.json"
CODEFORCES="https://codeforces.com"
CODEFORCES_FEED=CODEFORCES+"/api/contest.list?gym=false"
CONTEST_SOURCES={"Techsnap":TECHSNAP,"Codeforces":CODEFORCES}
IST=timezone(timedelta(hours=5,minutes=30))
ROLE_TERMS={
    "Product Management":r"\b(product|apm|product owner)\b",
    "Data Analytics / BI":r"\b(analytics|business intelligence|bi analyst|data analyst|data analysis|reporting analyst|insights analyst|excel|tableau|power bi)\b",
    "Business Analyst / Operations":r"\b(business analyst|operations?|program analyst|process analyst|business analysis|business operations|consultant|consulting|strategy)\b",
    "AI / ML / Data Science":r"\b(ai|ml|machine learning|data scien\w*|applied scien\w*|nlp|llm|deep learning)\b",
    "Data Engineering":r"\b(data engineer\w*|analytics engineer\w*|etl|data platform|data infrastructure)\b",
    "Software Engineering":r"\b(sde|software|developer|programming|backend|frontend|full[ -]stack|site reliability|devops|programmer)\b",
    "Finance / Quant / Risk":r"\b(finance|financial|fp&a|trading|quant\w*|risk|investment|banking|credit)\b",
    "Pharma / Health / Research":r"\b(pharma\w*|clinical|biotech\w*|life sciences?|healthcare|bioinformatics|research intern|medical affairs|drug safety|regulatory affairs)\b",
    "Growth / Marketing":r"\b(growth|marketing|seo|brand|customer acquisition|market research|sales)\b",
    "Design / UX":r"\b(design\w*|ux|ui|user research|figma)\b",
    "Competitive Programming":r"\b(codeforces|coding contest|competitive programming|algorithm challenge)\b",
}
def role_match(row,role):
    if role=="All roles":
        return True
    # Use title and source-supplied track tags, not incidental skills in the entire job description.
    hay=" ".join(str(row.get(k,"")) for k in ("title","track"))
    if role=="Other roles":
        return not any(re.search(p,hay,re.I) for p in ROLE_TERMS.values())
    return bool(role in ROLE_TERMS and re.search(ROLE_TERMS[role],hay,re.I))

def safe_https(value):
    try:
        u=urlsplit(value)
        return u.scheme=="https" and bool(u.hostname) and not u.username and not u.password
    except (AttributeError,TypeError,ValueError):
        return False

def compact(v,max_len=300):
    return " ".join(str(v or "").split())[:max_len]

def date_end(v):
    d=datetime.fromisoformat(v.replace("Z","+00:00"))
    if not d.tzinfo:
        if len(v)==10:
            d=d.replace(hour=23,minute=59,second=59)
        return d.replace(tzinfo=IST)
    return d

def parse_techsnap(data,now):
    if not isinstance(data,dict) or not isinstance(data.get("items"),list):
        raise ValueError("Unexpected Techsnap feed")
    results=[]
    for x in data["items"][:1500]:
        if not isinstance(x,dict) or x.get("registration_status")!="open":
            continue
        due=x.get("application_deadline")
        try:
            if not isinstance(due,str) or date_end(due)<=now or date_end(due)>now+timedelta(days=120):
                continue
        except (ValueError,OverflowError):
            continue
        mode=compact(x.get("mode"),20).casefold()
        if compact(x.get("country"),40).casefold()!="india" and mode!="online":
            continue
        info=x.get("url")
        if not safe_https(info) or urlsplit(info).hostname!="techsnap.in" or not urlsplit(info).path.startswith("/hackathons/"):
            continue
        apply=x.get("apply_url")
        title=compact(x.get("title"),150)
        if not title or re.search(r"\b(capture the flag|ctf|red team)\b",title,re.I):
            continue
        loc=compact(x.get("city"),70)
        location="Online" if mode=="online" else (loc+(" • Hybrid" if mode=="hybrid" else "") if loc else "India • Check venue")
        fee=x.get("fee_inr")
        fee_note=("Fee per source: ₹"+f"{fee:,.0f}"+"; confirm with organizer." if isinstance(fee,(int,float)) and fee>0
                  else "Listed as free; confirm with organizer." if x.get("free") is True else "Check fees with organizer.")
        team=x.get("team_size")
        team_note=(" Teams: "+str(team["min"])+"–"+str(team["max"])+"." if isinstance(team,dict)
                   and isinstance(team.get("min"),int) and isinstance(team.get("max"),int) else "")
        topics=x.get("topics")
        track=" ".join(compact(t,50) for t in topics[:10]) if isinstance(topics,list) else ""
        prize=compact(x.get("prize_text"),100)
        payout=prize+" (listed by Techsnap)" if re.search(r"prize pool",prize,re.I) else None
        results.append(dict(id="techsnap:"+urlsplit(info).path.rstrip("/").split("/")[-1],kind="Competition",title=title,
                            company=compact(x.get("organiser"),100) or "Check organizer",location=location,end=due,
                            eligibility=compact(x.get("eligibility"),230) or "Check organizer eligibility.",
                            url=apply if safe_https(apply) else info, pay=payout,amount=0,unit="",
                            note=fee_note+team_note+" Deadline and eligibility are from Techsnap; verify before registering.",
                            source="Techsnap",source_url=info,track=track,domain="Data & AI" if role_match({"title":title,"track":track},"AI / ML / Data Science") else "Software",
                            live=True,early=True))
    return results

def parse_codeforces(data,now):
    if data.get("status")!="OK" or not isinstance(data.get("result"),list):
        raise ValueError("Unexpected Codeforces response")
    out=[]
    for x in data["result"]:
        if not isinstance(x,dict) or x.get("phase")!="BEFORE" or not isinstance(x.get("id"),int):
            continue
        try:
            d=datetime.fromtimestamp(x["startTimeSeconds"],IST)
        except (KeyError,TypeError,ValueError,OverflowError,OSError):
            continue
        if not now<d<=now+timedelta(days=90):
            continue
        url=CODEFORCES+"/contest/"+str(x["id"])
        out.append(dict(id="codeforces:"+str(x["id"]),title=compact(x.get("name"),150) or "Coding contest",kind="Competition",
                        company="Codeforces",location="Online • Global",end=None,event_start=d.isoformat(),
                        eligibility="Check division and registration rules on Codeforces.",url=url,pay=None,amount=0,unit="",
                        note="Contest start is not a registration deadline.",source="Codeforces",source_url=url,domain="Software",
                        track="Competitive Programming",early=True,live=True))
    return out

def public_json(url,opener,timeout=8,limit=10<<20):
    with opener.open(Request(url,headers={"Accept":"application/json","User-Agent":"OpportunityRadarIndia/2.0"}),timeout=timeout) as response:
        body=response.read(limit+1)
        if len(body)>limit:
            raise ValueError("Feed too large")
    return json.loads(body)

class PostingText(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts=[]
    def handle_starttag(self,tag,attrs):
        if tag in ("p","li","br","div","h1","h2","h3","h4","section"):
            self.parts.append("\n")
        if tag=="a":
            link=dict(attrs).get("href") or ""
            if link.lower().startswith("mailto:"):
                self.parts.append(" "+unquote(link[7:].split("?",1)[0])+" ")
    def handle_endtag(self,tag):
        if tag in ("p","li","div","h1","h2","h3","h4","section"):
            self.parts.append("\n")
    def handle_data(self,data):
        self.parts.append(data)

MAIL=re.compile(r"(?<![\w.+-])([a-z0-9][a-z0-9._%+\-]{0,62}@[a-z0-9.-]+\.[a-z]{2,24})(?![\w-])",re.I)
CONTEXT=re.compile(r"(?:send|submit|e-?mail|forward)\b.{0,85}\b(?:resume|cv|application)\b|(?:hiring|recruiting|recruitment|talent acquisition|questions about this (?:role|job)|contact for this (?:role|job))",re.I)
EXCLUDE=re.compile(r"accommodat|privacy|disabilit|equal opportunity|data protection|security|no longer|unsolicited|do not|don.t |phishing|scam|fraud",re.I)
def extract_contact(markup,domains):
    if not isinstance(markup,str) or not domains:
        return None
    p=PostingText()
    p.feed(unescape(markup)[:250000])
    hits=set()
    for line in "".join(p.parts).splitlines():
        if not CONTEXT.search(line) or EXCLUDE.search(line):
            continue
        for m in MAIL.finditer(line):
            email=m.group(1)
            local,domain=email.rsplit("@",1)
            if (".." not in email and domain.casefold() in domains and
                not re.match(r"(?:no.?reply|privacy|accessibility|legal|security|support|abuse|webmaster|info)\b",local,re.I)):
                hits.add(email.casefold())
    return next(iter(hits)) if len(hits)==1 else None

CONTACT_DOMAINS={
    "amazon":{"amazon.com","amazon.jobs"},"google":{"google.com"},"stripe":{"stripe.com"},
    "enterpret":{"enterpret.com"},"karya":{"karya.in","karya.org"},"rzr":{"rzr.com"},
    "earnin":{"earnin.com"},"razorpaysoftwareprivatelimited":{"razorpay.com"},"twilio":{"twilio.com"},
    "okta":{"okta.com"},"sumologic":{"sumologic.com"},"databricks":{"databricks.com"},
    "mongodb":{"mongodb.com"},"coinbase":{"coinbase.com"},"rubrik":{"rubrik.com"},
    "elastic":{"elastic.co"},"gitlab":{"gitlab.com"},"fivetran":{"fivetran.com"},
    "sentinellabs":{"sentinelone.com"},"meesho":{"meesho.com"},
}
def lookup_contact(row,boards,opener):
    if row.get("kind") not in ("Internship","Full-time") or not safe_https(row.get("url")):
        return None
    post=urlsplit(row["url"])
    match=None
    for provider,slugs in boards.items():
        for slug,name in slugs.items():
            if name.casefold()!=row.get("company","").casefold():
                continue
            prefix=slug+"-"
            rid=str(row.get("id",""))
            rid=rid.removeprefix(prefix) if rid.startswith(prefix) else ""
            if provider=="Greenhouse":
                if not rid and post.hostname in {"job-boards.greenhouse.io","boards.greenhouse.io"}:
                    pattern=re.fullmatch(r"/"+re.escape(slug)+r"/jobs/(\d+)/?",post.path)
                    rid=pattern.group(1) if pattern else ""
                if not re.fullmatch(r"\d{1,20}",rid):
                    continue
                api="https://boards-api.greenhouse.io/v1/boards/"+slug+"/jobs/"+rid
            else:
                if not rid and post.hostname=="jobs.lever.co":
                    pattern=re.fullmatch(r"/"+re.escape(slug)+r"/([a-f0-9-]+)/?",post.path)
                    rid=pattern.group(1) if pattern else ""
                if not re.fullmatch(r"[a-f0-9-]{30,40}",rid):
                    continue
                api="https://api.lever.co/v0/postings/"+slug+"/"+quote(rid,safe="")+"?mode=json"
            data=public_json(api,opener,limit=1<<20)
            if not isinstance(data,dict):
                return None
            fields=("content",) if provider=="Greenhouse" else ("description","additional","descriptionPlain","additionalPlain")
            paragraphs="\n".join(str(data.get(k) or "") for k in fields)
            if provider=="Lever" and isinstance(data.get("lists"),list):
                paragraphs+="\n"+"\n".join(str(i.get("content","")) for i in data["lists"] if isinstance(i,dict))
            match=extract_contact(paragraphs,CONTACT_DOMAINS.get(slug,()))
            return {"email":match,"source":row["url"]} if match else None
    return None
