"""Conservative contact lookup using only public, verified per-post job sources.

Default requests do not follow redirects, log in, submit anything, or scan a
company site. An injected opener is intended for tests or a caller's equally
strict no-redirect opener.
"""
from html import unescape
from html.parser import HTMLParser
import json
import re
from urllib.parse import quote, unquote, urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

GREENHOUSE = {"boards.greenhouse.io", "job-boards.greenhouse.io"}
LEVER = {"jobs.lever.co"}
SCANNED_ROLES = {"Internship", "Full-time"}
CURATED_BOARDS = {"Greenhouse": {"enterpret": "Enterpret", "karya": "Karya", "rzr": "RZR",
                                  "earnin": "EarnIn", "stripe": "Stripe"}, "Lever": {}}
DOMAIN = {
    "amazon": {"amazon.com", "amazon.jobs"}, "google": {"google.com"}, "stripe": {"stripe.com"},
    "enterpret": {"enterpret.com"}, "karya": {"karya.in"}, "rzr": {"rzr.com"}, "earnin": {"earnin.com"},
    "razorpaysoftwareprivatelimited": {"razorpay.com"}, "twilio": {"twilio.com"}, "okta": {"okta.com"},
    "sumologic": {"sumologic.com"}, "databricks": {"databricks.com"}, "mongodb": {"mongodb.com"},
    "coinbase": {"coinbase.com"}, "rubrik": {"rubrik.com"}, "elastic": {"elastic.co"},
    "gitlab": {"gitlab.com"}, "fivetran": {"fivetran.com"}, "sentinellabs": {"sentinelone.com"},
    "meesho": {"meesho.com"},
}
FALLBACKS = {
    "google": ({"www.google.com", "google.com"}, r"/about/careers/applications/jobs/results/[0-9]+-[A-Za-z0-9-]+/?"),
    "citi": ({"jobs.citi.com"}, r"/job/[a-z0-9-]+/[a-z0-9-]+/[0-9]+/[0-9]+/?"),
    "iitb": ({"www.iitb.ac.in", "iitb.ac.in"}, r"/sites/default/files/2026-12/Circular%20for%20ASC%20Software%20Developer%20Intern\.pdf"),
    "fssai": ({"fssai.gov.in"}, r"/docs/footer/internship/Circular%20Eng%20Dt%2010\.12\.2026\.pdf"),
    "cdri": ({"cdri.res.in"}, r"/pdf/recruitment/ADVT_13-2026_ResearchIntern\.pdf"),
}
AMAZON_ID = "10627794"
AMAZON_URL = f"https://atoz.amazon/en-us/jobs/job/{AMAZON_ID}"
AMAZON_CANONICAL = f"https://www.amazon.jobs/en/jobs/{AMAZON_ID}/sde-i-intern-amazon-university-talent-acquisition"
UUID = r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}"
EMAIL = re.compile(r"(?<![\w.%+\-])([a-z0-9][a-z0-9._+\-]{0,63}@[a-z0-9](?:[a-z0-9.-]{0,251}[a-z0-9])?\.[a-z]{2,24})(?![\w%+\-]|\.[a-z0-9])", re.I)
NONHIRING_MAILBOX = re.compile(r"(?:^|[._+\-])(?:no.?reply|privacy|accessibility|accommodations?|legal|security|support|abuse|webmaster|info|press|dpo)(?:$|[._+\-])", re.I)
NONHIRING_TEXT = re.compile(r"accommodat|privacy|disabilit|equal opportunity|data protection|(?:security|technical)\s+(?:issues?|assistance|support)|"
                           r"do\s*not|don[’']?t|no longer|unsolicited|phishing|scam|fraud|not\s+(?:accept|send|receive|contact)|reapply online|apply online only|only accept.{0,35}online", re.I)
APPLICATION = re.compile(
    r"\b(?:send|submit|e-?mail|forward|share)\b.{0,90}\b(?:r[ée]sum[ée]|cv|application|cover letter)\b"
    r"|\b(?:applications?|r[ée]sum[ée]s?|cvs?)\b.{0,65}\b(?:send|submit|e-?mail|forward)\b"
    r"|\b(?:to apply|how to apply|apply for this (?:job|role|position))\b.{0,100}\b(?:send|submit|e-?mail|contact|write)\b"
    r"|\b(?:application|apply)\s+(?:by (?:e-?mail|writing)|email|contact)\b", re.I)
QUESTIONS = re.compile(
    r"\b(?:questions?|enquiries|inquiries)\b.{0,80}\b(?:about|on|regarding|relating to)\b.{0,75}\b(?:job|role|position|opening|posting|recruitment|hiring|application)\b.{0,75}\b(?:contact|e-?mail|write|reach)\b"
    r"|\b(?:hiring|recruiting|recruitment|talent acquisition)\s+(?:contact|enquiries|inquiries|questions|e-?mail)\b"
    r"|\b(?:contact|e-?mail|reach|write to)\b.{0,60}\b(?:hiring|recruiting|recruitment|talent acquisition)\s+(?:team|manager|recruiter|contact|coordinator)\b",
    re.I)
HEADING = re.compile(r"^(?:how to apply|application instructions|apply by e-?mail|application contact|recruit(?:ing|ment) contact|hiring contact|questions about this (?:role|job))\s*[:?]?$", re.I)


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def _safe(value):
    if not isinstance(value, str) or not value.isascii() or any(ord(c) <= 32 or ord(c) == 127 for c in value) or "\\" in value:
        return None
    try:
        u = urlsplit(value)
        # Exact HTTPS hostnames only, and no alternate port or credentials.
        return u if u.scheme == "https" and not u.username and not u.password and u.hostname == u.netloc.lower() else None
    except (ValueError, AttributeError):
        return None


def _canonical(u):
    return f"https://{u.hostname}{u.path}"


def _route(row, boards):
    u = _safe(row.get("url"))
    if not u:
        return None, None
    company = str(row.get("company") or "").strip().casefold()
    rowid = str(row.get("id") or "")
    if company == "amazon" and ((u.hostname == "atoz.amazon" and u.path == f"/en-us/jobs/job/{AMAZON_ID}") or
                               (u.hostname in {"www.amazon.jobs", "amazon.jobs"} and
                                u.path == urlsplit(AMAZON_CANONICAL).path)):
        return ("Amazon", "amazon", AMAZON_ID, _canonical(u)), _canonical(u)
    if rowid in FALLBACKS:
        hosts, pattern = FALLBACKS[rowid]
        if u.hostname in hosts and re.fullmatch(pattern, u.path):
            return None, _canonical(u)

    for provider in ("Greenhouse", "Lever"):
        employer_names = {**CURATED_BOARDS[provider], **((boards or {}).get(provider) or {})}
        for slug, human in employer_names.items():
            if slug not in DOMAIN or str(human).casefold() != company:
                continue
            if provider == "Greenhouse":
                match = None
                if u.hostname in GREENHOUSE:
                    match = re.fullmatch(rf"/{re.escape(slug)}/jobs/([0-9]{{1,20}})/?", u.path)
                elif slug == "stripe" and u.hostname in {"stripe.com", "www.stripe.com"}:
                    match = re.fullmatch(r"/careers/listing/[a-z0-9-]+/([0-9]{1,20})/?", u.path)
                if not match:
                    continue
                posting_id = match.group(1)
                if rowid.startswith(slug + "-") and rowid != f"{slug}-{posting_id}":
                    continue
                api = f"https://boards-api.greenhouse.io/v1/boards/{slug}/jobs/{posting_id}"
            else:
                match = re.fullmatch(rf"/{re.escape(slug)}/({UUID})(?:/apply)?/?", u.path) if u.hostname in LEVER else None
                if not match:
                    continue
                posting_id = match.group(1)
                if rowid.startswith(slug + "-") and rowid != f"{slug}-{posting_id}":
                    continue
                api = f"https://api.lever.co/v0/postings/{slug}/{quote(posting_id, safe='')}?mode=json"
            return (provider, slug, posting_id, api), _canonical(u)
    return None, None


class TextBlocks(HTMLParser):
    block_tags = {"p", "li", "br", "div", "h1", "h2", "h3", "h4", "section", "tr", "article"}
    skip_tags = {"script", "style", "footer", "header", "nav", "template", "form", "noscript", "svg"}
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts = []
        self.skipping = []
        self.link = None
        self.link_start = 0

    def handle_starttag(self, tag, attrs):
        if tag in self.skip_tags:
            self.skipping.append(tag)
            return
        if self.skipping:
            return
        if tag in self.block_tags:
            self.parts.append("\n")
        if tag == "a":
            href = dict(attrs).get("href", "")
            url = urlsplit(href) if href else None
            if url and url.scheme == "mailto" and not url.netloc:
                self.link = unquote(url.path)
                self.link_start = len(self.parts)

    def handle_endtag(self, tag):
        if tag in self.skipping and self.skipping[-1] == tag:
            self.skipping.pop()
            return
        if self.skipping:
            return
        if tag == "a" and self.link is not None:
            if EMAIL.fullmatch(self.link) and self.link.casefold() not in "".join(self.parts[self.link_start:]).casefold():
                self.parts.append(f" ({self.link})")
            self.link = None
        if tag in self.block_tags:
            self.parts.append("\n")

    def handle_data(self, text):
        if not self.skipping:
            self.parts.append(text)

    def blocks(self):
        return [" ".join(x.split()) for x in "".join(self.parts).splitlines() if x.strip()]


def _plain_blocks(markup):
    # Greenhouse HTML can be escaped upstream. Preserve unescaped attribute values.
    if not re.search(r"<[A-Za-z!/]", markup) and re.search(r"&lt;[A-Za-z!/]", markup, re.I):
        markup = unescape(markup)
    p = TextBlocks()
    p.feed(markup)
    p.close()
    return p.blocks()


def _quote_excerpt(text, start, end):
    left, right = max(0, start - 120), min(len(text), end + 95)
    return ("…" if left else "") + text[left:right].strip() + ("…" if right < len(text) else "")


def extract_public_contacts(fragments, domains, source):
    """Extract local candidates with an explicit use in the same text window."""
    seen = {}
    for markup in fragments:
        if not isinstance(markup, str):
            continue
        try:
            lines = _plain_blocks(markup[:300000])
        except ValueError:
            continue
        previous = ""
        for current in lines:
            if len(current) > 4000 or NONHIRING_TEXT.search(current):
                previous = ""
                continue
            # A hiring cue in an adjacent, unrelated sentence does not qualify an address.
            for part in re.split(r"(?<=[.!?])\s+", current):
                prefix = previous + " " if HEADING.fullmatch(previous) else ""
                text = prefix + part
                previous = part
                for candidate in EMAIL.finditer(text):
                    email = candidate[1]
                    local, domain = email.rsplit("@", 1)
                    if domain.casefold() not in domains or ".." in email or local.endswith(".") or NONHIRING_MAILBOX.search(local):
                        continue
                    # Wording that qualifies the address must be immediately nearby.
                    start, end = max(0, candidate.start() - 145), min(len(text), candidate.end() + 95)
                    neighborhood = text[start:end]
                    if APPLICATION.search(neighborhood):
                        kind = "application"
                    elif QUESTIONS.search(neighborhood):
                        kind = "hiring_questions"
                    elif prefix and (candidate.start() - len(prefix)) < 70 and re.search(r"\b(?:contact|e-?mail|write)\b", part, re.I):
                        kind = "application" if re.search(r"apply|application", prefix, re.I) else "hiring_questions"
                    else:
                        continue
                    key = email.casefold()
                    if key not in seen:
                        seen[key] = {"email": email, "source": source, "kind": kind,
                                     "excerpt": _quote_excerpt(text, candidate.start(), candidate.end())}
                    if len(seen) >= 8:
                        return list(seen.values())
    return list(seen.values())


class AmazonPosting(HTMLParser):
    """Extract JobPosting structured data only; nav/account emails aren't a source."""
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.capturing = False
        self.parts = []
        self.postings = []
    def handle_starttag(self, tag, attrs):
        if tag == "script" and (dict(attrs).get("type") or "").casefold() == "application/ld+json":
            self.capturing = True
            self.parts = []
    def handle_data(self, data):
        if self.capturing:
            self.parts.append(data)
    def handle_endtag(self, tag):
        if self.capturing and tag == "script":
            self.capturing = False
            try:
                self._collect(json.loads("".join(self.parts)), 0)
            except (ValueError, RecursionError):
                pass
    def _collect(self, value, depth):
        if depth > 5:
            return
        if isinstance(value, list):
            for item in value[:50]:
                self._collect(item, depth+1)
        elif isinstance(value, dict):
            kind = value.get("@type")
            if kind == "JobPosting" or (isinstance(kind, list) and "JobPosting" in kind):
                self.postings.append(value)
            self._collect(value.get("@graph"), depth+1)


def _fetch(url, opener, html=False):
    limit = 2 << 20
    req = Request(url, headers={
        "Accept": "text/html" if html else "application/json",
        "User-Agent": "OpportunityRadarIndia/3.0",
    }, method="GET")
    with opener.open(req, timeout=7) as response:
        if response.geturl() != url or response.getcode() != 200:
            raise ValueError("Unexpected posting response")
        body = response.read(limit + 1)
        if len(body) > limit:
            raise ValueError("Posting too large")
    return body.decode("utf-8", errors="strict") if html else json.loads(body)


def _supported_content(provider, payload, posting_id):
    if provider == "Amazon":
        p = AmazonPosting()
        p.feed(payload)
        p.close()
        for item in p.postings:
            identity = item.get("identifier")
            employer = item.get("hiringOrganization")
            if not isinstance(employer, dict) or not re.search(r"\bAmazon\b", str(employer.get("name", "")), re.I):
                continue
            if (isinstance(identity, dict) and str(identity.get("value", "")) == posting_id
                    and isinstance(item.get("description"), str) and item["description"].strip()):
                return [item["description"]]
        raise ValueError("No verified Amazon job description")
    if not isinstance(payload, dict) or str(payload.get("id")) != posting_id:
        raise ValueError("Posting ID does not match")
    if provider == "Greenhouse":
        fields = ("content",)
    else:
        fields = ("description", "opening", "additional", "descriptionPlain", "openingPlain", "additionalPlain")
    pages = [payload[k] for k in fields if isinstance(payload.get(k), str) and payload[k].strip()]
    if provider == "Lever" and isinstance(payload.get("lists"), list):
        pages.extend(f'<p>{item.get("text","")}</p>{item["content"]}'
                     for item in payload["lists"][:40] if isinstance(item, dict) and isinstance(item.get("content"), str))
    if not pages:
        raise ValueError("Job description was not available")
    return pages


def find_public_contacts(row, boards, opener=None):
    """Return structured posting contacts without any outreach or address guessing."""
    if not isinstance(row, dict) or row.get("kind") not in SCANNED_ROLES:
        return {"status": "unsupported", "contacts": [], "note": "Pick an internship or full-time listing.",
                "official_url": None}
    route, source = _route(row, boards)
    result = {"contacts": [], "official_url": source}
    if not route:
        return dict(result, status="unsupported",
                    note="This listing has no supported public job-description source. Apply through the official posting if available.")
    provider, slug, posting_id, endpoint = route
    try:
        data = _fetch(endpoint, opener or build_opener(NoRedirect), html=provider == "Amazon")
        fields = _supported_content(provider, data, posting_id)
        hits = extract_public_contacts(fields, DOMAIN[slug], source)
    except (OSError, ValueError, RecursionError):
        return dict(result, status="unavailable",
                    note="The official description could not be verified. Use the official posting; no address was guessed.")
    if not hits:
        return dict(result, status="no_public_contact",
                    note="No hiring email with explicit application or recruiting instructions was published in the checked description. Use the official posting.")
    if len(hits) > 1:
        return dict(result, status="multiple", contacts=hits,
                    note="Multiple addresses were listed. Review their excerpts and choose the one that matches your purpose.")
    return dict(result, status="found", contacts=hits,
                note="The posting lists this address for the use shown below. Review it before drafting outreach.")
