from datetime import datetime, timezone
import unittest

from global_feeds import parse_ashby, parse_jobicy, parse_wwr, parse_wordpress, SOURCE_INFO

NOW = datetime(2026,12,21,tzinfo=timezone.utc)

class GlobalFeedsTest(unittest.TestCase):
    def test_ashby_structured_mode_and_countries(self):
        j={"id":"A1","title":"Engineering Intern","location":"Bengaluru",
           "address":{"postalAddress":{"addressCountry":"India"}},
           "secondaryLocations":[{"location":"Toronto","address":{"postalAddress":{"addressCountry":"Canada"}}}],
           "jobUrl":"https://jobs.ashbyhq.com/Cohere/A1","isListed":True,
           "employmentType":"FullTime","workplaceType":"Hybrid",
           "compensation":{"compensationTierSummary":"CAD 30 per hour"}}
        rows=list(parse_ashby({"jobs":[j,{**j,"isListed":False},{**j,"jobUrl":"https://fake.example/cohere/A1"}]},"cohere"))
        self.assertEqual(len(rows),1)
        row=rows[0]
        self.assertEqual((row["kind"],row["work_mode"],row["pay"]),("Internship","Hybrid","CAD 30 per hour"))
        self.assertEqual(row["allowed_countries"],["India","Canada"])
        self.assertEqual(row["feed"],"Cohere")
        self.assertIsNone(row["end"])
    def test_jobicy_canonical_contract_and_price_units(self):
        job={"id":42,"jobTitle":"Editor","companyName":"Example","jobTypeSlugs":["contract"],
             "jobGeo":"Canada only","expiryDate":"2027-01-01T00:00:00+00:00",
             "url":"https://jobicy.com/jobs/42-example","salaryMin":25,"salaryMax":35,
             "salaryCurrency":"USD","salaryPeriod":"hourly"}
        row,=parse_jobicy({"jobs":[job,{**job,"expiryDate":"2026-12-18"},{**job,"url":"https://evil.test/jobs/42"}]},NOW)
        self.assertEqual((row["kind"],row["work_mode"],row["location"]),("Contract","Remote","Canada only"))
        self.assertEqual(row["pay"],"USD 25–35 · hourly")
        self.assertEqual(row["source_url"],SOURCE_INFO["Jobicy"])
        self.assertEqual(row["amount"],0)
        self.assertIsNone(row["end"])
    def test_cross_company_rss_preserves_narrower_location(self):
        p=b"""<rss><channel><item><title>ABC: Dev</title>
            <link>https://weworkremotely.com/remote-jobs/abc-dev</link>
            <region>Anywhere in the World</region><country>Canada, United States</country>
            <expires_at>Tue, 19 Jan 2027 16:23:58 +0000</expires_at><type>Contract</type></item></channel></rss>"""
        row,=parse_wwr(p,NOW)
        self.assertEqual(row["location"],"Canada, United States")
        self.assertEqual(row["work_evidence"],row["location"])
        self.assertEqual(row["kind"],"Contract")
    def test_wordpress_project_vs_ongoing_contract(self):
        p=b"""<rss><channel><item><title>Developer</title>
          <link>https://jobs.wordpress.net/job/developer/</link>
          <pubDate>Fri, 18 Dec 2026 06:30:38 +0000</pubDate>
          <description>One-time project. Fixed-price.</description></item>
          <item><title>Developer freelancer</title><link>https://jobs.wordpress.net/job/developer2/</link>
          <pubDate>Fri, 18 Dec 2026 06:30:38 +0000</pubDate>
          <description>Paid contract with ongoing monthly work.</description></item>
          <item><title>Old freelancer</title><link>https://jobs.wordpress.net/job/old/</link>
          <pubDate>Tue, 17 Nov 2026 06:30:38 +0000</pubDate>
          <description>One-time project.</description></item>
          <item><title>Copy editing (100 strings)</title><link>https://jobs.wordpress.net/job/word-count/</link>
          <pubDate>Fri, 18 Dec 2026 06:30:38 +0000</pubDate>
          <description>100 strings.</description></item></channel></rss>"""
        a,b=list(parse_wordpress(p,NOW))
        self.assertEqual((a["kind"],a["employment"],b["kind"]),("Freelance","Freelance project","Contract"))
        self.assertEqual(a["work_mode"],"Not disclosed")
    def test_reject_xml_doctype(self):
        with self.assertRaises(ValueError):
            list(parse_wwr(b'<!DOCTYPE foo SYSTEM "https://fake.example"><rss><channel/></rss>',NOW))

if __name__=="__main__":
    unittest.main()
