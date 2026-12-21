import io
import json
import unittest
from urllib.error import HTTPError

from contact_lookup import find_public_contacts

BOARDS = {"Greenhouse":{"enterpret":"Enterpret"}, "Lever":{"meesho":"Meesho"}}
POST = {"id":"enterpret-7723230003", "kind":"Internship", "company":"Enterpret",
        "url":"https://job-boards.greenhouse.io/enterpret/jobs/7723230003"}
SOURCE = "https://boards-api.greenhouse.io/v1/boards/enterpret/jobs/7723230003"

class Response(io.BytesIO):
    def __init__(self, url, payload, status=200):
        super().__init__(payload.encode("utf-8") if isinstance(payload,str) else json.dumps(payload).encode("utf-8"))
        self.url, self.status = url, status
    def geturl(self):
        return self.url
    def getcode(self):
        return self.status

class Opener:
    def __init__(self, payload, *, final=None, fail=None):
        self.payload = payload
        self.final = final
        self.fail = fail
        self.requests = []
    def open(self, req, timeout):
        self.requests.append(req)
        if self.fail:
            raise HTTPError(req.full_url, self.fail, "Unavailable", {}, None)
        return Response(self.final or req.full_url, self.payload)

class FinderTests(unittest.TestCase):
    def greenhouse(self, html, **opts):
        return Opener({"id":7723230003, "content":html}, **opts)
    def test_verified_single_article_with_mailto(self):
        opener = self.greenhouse('&lt;p&gt;Please send your resume to &lt;a href="mailto:jobs@enterpret.com"&gt;our hiring team&lt;/a&gt;.&lt;/p&gt;')
        r = find_public_contacts(POST, BOARDS, opener)
        self.assertEqual(r["status"], "found")
        self.assertEqual(r["official_url"], POST["url"])
        self.assertEqual(opener.requests[0].method,"GET")
        self.assertEqual(opener.requests[0].full_url,SOURCE)
        self.assertEqual(r["contacts"][0]["email"],"jobs@enterpret.com")
        self.assertEqual(r["contacts"][0]["kind"],"application")
        self.assertEqual(r["contacts"][0]["source"],POST["url"])
        self.assertIn("send your resume",r["contacts"][0]["excerpt"])

    def test_multiple_contacts_and_dedupe(self):
        r = find_public_contacts(POST, BOARDS, self.greenhouse(
           "<p>Submit your application to jobs@enterpret.com. Personal address: ceo@enterpret.com.</p>"
           "<p>Recruitment contact: recruiter@enterpret.com.</p>"
           "<p>Send your resume to jobs@enterpret.com.</p>"))
        self.assertEqual(r["status"],"multiple")
        self.assertEqual([(c["email"],c["kind"]) for c in r["contacts"]],[
             ("jobs@enterpret.com","application"),("recruiter@enterpret.com","hiring_questions")])

    def test_exclusions_never_become_contacts(self):
        r = find_public_contacts(POST,BOARDS,self.greenhouse(
             "<footer>Send your resume to footer@enterpret.com.</footer>"
             "<script>Send your resume to code@enterpret.com.</script>"
             "<p>Send your resume to outside@example.org.</p>"
             "<p>Apply by email: support@enterpret.com.</p>"
             "<p>For hiring accommodation, contact recruiting@enterpret.com.</p>"
             "<p>Do not send your resume to j@example.com or jobs@enterpret.com.</p>"
             "<p>Contact our recruiting team.</p><p>Press: reporter@enterpret.com.</p>"
             "<p>Find out more at executive@enterpret.com.</p>"))
        self.assertEqual(r["status"],"no_public_contact")
        self.assertEqual(r["contacts"],[])

    def test_statuses_and_safe_endpoint(self):
        unknown = Opener({})
        for url in ("https://example.com/enterpret/jobs/7723230003","https://job-boards.greenhouse.io.evil.test/enterpret/jobs/7723230003",
                    "https://u@job-boards.greenhouse.io/enterpret/jobs/7723230003",
                    "https://job-boards.greenhouse.io:777/enterpret/jobs/7723230003",
                    "https://job-boards.greenhouse.io/enterpret/jobs/00000001",
                    "http://job-boards.greenhouse.io/enterpret/jobs/7723230003"):
            self.assertEqual(find_public_contacts(dict(POST,url=url),BOARDS,unknown)["status"],"unsupported")
        self.assertEqual(unknown.requests,[])
        fake = Opener({"id":1,"content":"Email your resume to jobs@enterpret.com."})
        self.assertEqual(find_public_contacts(POST,BOARDS,fake)["status"],"unavailable")
        for options in ({"fail":403},{"fail":302},{"final":"https://example.com/"},{"fail":429}):
            self.assertEqual(find_public_contacts(POST,BOARDS,self.greenhouse("<p>Contact our hiring team</p>",**options))["status"],"unavailable")
        self.assertEqual(find_public_contacts(dict(POST,kind="Competition"),BOARDS,unknown)["status"],"unsupported")

    def test_lever_current_board_api_identifier_required(self):
        pid = "a255eddd-cf17-4a12-ba36-dfba3d83e815"
        row = {"id":"meesho-"+pid,"kind":"Full-time","company":"Meesho","url":"https://jobs.lever.co/meesho/"+pid+"/apply"}
        opener = Opener({"id":pid, "lists":[{"text":"How to apply","content":"<li>Email careers@meesho.com for this opening.</li>"}]})
        r = find_public_contacts(row,BOARDS,opener)
        self.assertEqual(r["status"],"found")
        self.assertEqual(opener.requests[0].full_url,"https://api.lever.co/v0/postings/meesho/"+pid+"?mode=json")
        self.assertEqual(r["contacts"][0]["email"],"careers@meesho.com")

    def test_only_verified_amazon_job_description(self):
        row = {"id":"amazon", "kind":"Internship","company":"Amazon","url":"https://atoz.amazon/en-us/jobs/job/10627794"}
        artifact = {"@type":"JobPosting","identifier":{"value":"10627794"},"hiringOrganization":{"name":"Amazon"},
                    "description":"<p>To apply, email your CV to university@amazon.com.</p>"}
        page = '<script type="application/ld+json">' + json.dumps(artifact) + '</script>'
        self.assertEqual(find_public_contacts(row,BOARDS,Opener(page))["status"],"found")
        self.assertEqual(find_public_contacts(row,BOARDS,Opener(page.replace("10627794","12345")))["status"],"unavailable")
        self.assertEqual(find_public_contacts(row,BOARDS,Opener('<footer>Send your CV to finance@amazon.com</footer>'))["status"],"unavailable")

    def test_unsupported_curated_official_link_remains(self):
        row = {"id":"citi","kind":"Full-time","company":"Citi","url":"https://jobs.citi.com/job/mumbai/test/287/104674273664"}
        opener = Opener({})
        r = find_public_contacts(row,BOARDS,opener)
        self.assertEqual(r["official_url"],row["url"])
        self.assertEqual(r["status"],"unsupported")
        self.assertEqual(opener.requests,[])

if __name__ == '__main__':
    unittest.main()
