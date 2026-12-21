from unittest.mock import patch
import unittest
from urllib.parse import urlsplit
import coverage_v5 as c

def row(ident="744000161308760", **changes):
    j={"id":ident, "name":"Research Internship", "visibility":"PUBLIC",
       "company":{"name":"CERN"}, "releasedDate":"2026-12-17T11:00:00.120Z",
       "location":{"fullLocation":"Geneva, Switzerland","country":"ch","remote":False,"hybrid":True},
       "typeOfEmployment":{"id":"intern"}}
    j.update(changes)
    return j

class CoverageTests(unittest.TestCase):
    def test_watchlist_has_unique_no_inferred_opening(self):
        rows=c.get_watchlist()
        self.assertGreaterEqual(len(rows),8)
        self.assertEqual(len({x['id'] for x in rows}),len(rows))
        for x in rows:
            self.assertEqual(urlsplit(x['url']).scheme,'https')
            self.assertIn(x['category'],c.WATCHLIST_CATEGORIES)
            self.assertFalse(any(k in x for k in ('end','opens','eligible','live')))
            if x['category']=="Freelance marketplaces":
                self.assertEqual(x['coverage'],"Manual browse only")
                self.assertIn('Not an imported feed',x['caveat'])
        self.assertTrue(all(x['category']=="Global research" for x in c.get_watchlist("Global research")))
    def test_only_public_admitted_valid_url(self):
        payload={"content":[row(),row(visibility="INTERNAL"),row(ident="../broken"),
                            row(name="Machine Learning Engineer",typeOfEmployment={"id":"permanent"})]}
        a,=c._public_rows(payload,"CERN")
        self.assertEqual(a['url'],"https://jobs.smartrecruiters.com/CERN/744000161308760")
        self.assertEqual(a['feed'],"CERN internships")
        self.assertEqual(a['work_mode'],"Hybrid")
        self.assertEqual(a['published_at'],"2026-12-17T11:00:00.120000+00:00")
        self.assertIsNone(a['end'])
    def test_no_fake_work_mode_or_deadline(self):
        a,=c._public_rows({"content":[row(location={"fullLocation":"Some office"}, releasedDate="bad")]}, "CERN")
        self.assertEqual(a["work_mode"],"Not disclosed")
        self.assertIsNone(a["end"])
        self.assertIsNone(a["published_at"])
    def test_partial_source_not_authoritative(self):
        def request(slug,q):
            if slug=="CERN" and q["q"]=="studentship":
                raise OSError("network")
            return {"content":[row()]}
        with patch.object(c,"_request",request):
            rows,ok,bad=c.refresh_additional()
        self.assertEqual(len(rows),2)
        self.assertEqual(bad,["CERN internships"])
        self.assertEqual(ok,["Bosch internships","Western Digital internships"])

if __name__=="__main__":
    unittest.main()
