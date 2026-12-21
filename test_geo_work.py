import unittest
from geo_work import classify

class GeoWorkTests(unittest.TestCase):
    def check(self,work,scope,**row):
        result=classify(row)
        self.assertEqual((result["work_mode"],result["geo_scope"]),(work,scope),result)
        self.assertTrue(result["work_evidence"])
        return result

    def test_competition_is_not_a_remote_job(self):
        self.check("na","unknown",kind="Competition",location="Worldwide, online")

    def test_no_unstated_india_eligibility(self):
        self.check("remote","unknown",location="Remote")
        self.check("remote","restricted",workplaceType="remote",location="APAC")
        self.check("remote","restricted",location="Remote — EMEA and Asia")
        self.check("remote","unknown",location="Remote",note="Our company has a worldwide team.")
        self.check("remote","unknown",location="Remote, India time zone")
        self.check("remote","restricted",location="Remote — U.S. only")
        self.check("unknown","india",location="India",note="Applicant must have hybrid cloud experience.")
        self.check("unknown","unknown",title="Hybrid Cloud Engineer")
        self.check("unknown","unknown",title="Remote Patient Monitoring Engineer")
        self.check("unknown","unknown",title="Remote Sensing Scientist")
        self.check("remote","india",title="Remote Sensing Scientist (Remote, India)")
        self.check("unknown","india",location="Bengaluru",title="Software Engineer")
        self.check("unknown","international",location="London, UK")

    def test_authoritative_eligible_remote_location(self):
        self.check("remote","worldwide",location="Remote (Worldwide)")
        self.check("remote","worldwide",workplace_type="Remote",location="Global")
        self.check("remote","restricted",location="Remote worldwide (except India)")
        self.check("remote","restricted",location="Remote, India",eligibility="Candidates must be based in the US.")
        self.check("remote","restricted",location="Global remote, Europe only")
        self.check("remote","restricted",location="Global remote with US work authorization")
        self.check("remote","restricted",location="Global remote",eligibility="Candidates must have US work authorization.")
        self.check("remote","restricted",location="Remote worldwide; must overlap with UTC+8")
        self.check("remote","india",location="Remote - India")
        self.check("remote","india",location="Remote (Bengaluru, India or Toronto, Canada)")
        self.check("remote","india",location="Remote",note="This role is remote. Candidates must be based in India.")
        self.check("remote","india",workplaceType="TELECOMMUTE",applicantLocationRequirements=[{"name":"India","@type":"Country"}])
        self.check("remote","restricted",work_mode="remote",location="Worldwide",allowed_countries=["US","CA"])
        self.check("remote","india",work_mode="remote",allowed_countries=["IN","CA"])
        self.check("remote","worldwide",work_mode="remote",allowed_countries=["Worldwide"])
        self.check("remote","restricted",work_mode="remote",allowed_countries=["Worldwide","US"])

    def test_arrangement_and_conflicting_labels(self):
        self.check("onsite","international",location="London, UK",work_mode="On-site")
        self.check("hybrid","india",location="Hybrid, Mumbai")
        self.check("unknown","restricted",location="Remote, USA",work_mode="onsite")
        self.check("unknown","india",location="India on-site",workplaceType="remote")
        self.check("onsite","india",location="Mumbai, onsite only (no remote)")
        self.check("unknown","india",location="Bangalore",note="Remote interviews will be arranged.")
        self.check("onsite","india",location="Pune",workplaceType="remote",eligibility="Candidates must work in the office.")
        self.check("remote","worldwide",work_mode="remote",geo_scope="worldwide",work_evidence="Organizer lists no geography restriction.")

if __name__ == "__main__":
    unittest.main()
