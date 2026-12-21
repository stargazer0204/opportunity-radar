import unittest
from matching import assess

PROFILE = {"degree":"Pharmaceutical Engineering","graduation":"2028","graduation_confirmed":False,"enrolled":True,"completed_degree":False}

class FitTests(unittest.TestCase):
    def status(self,text,**extra):
        return assess({"eligibility":text},{**PROFILE,**extra})["status"]
    def test_grad_confirmation_prevents_hard_reject(self):
        self.assertEqual(self.status("2027 graduates only; any discipline."),"check")
        self.assertEqual(self.status("2027 graduates only; any discipline.",graduation_confirmed=True),"not_fit")
        self.assertEqual(self.status("2028 graduates only; any discipline.",graduation_confirmed=True),"potential")
    def test_ambiguous_branch_not_equivalent(self):
        self.assertEqual(self.status("2028 graduates only; CS, computer engineering, or related field.",graduation_confirmed=True),"check")
    def test_month_precision_prevents_silent_match(self):
        t = "Final year and graduating Dec 2026–Jun 2027; any discipline."
        self.assertEqual(self.status(t,graduation="2027",graduation_confirmed=True),"check")
        self.assertEqual(self.status(t,graduation="2027-05",graduation_confirmed=True),"potential")
        self.assertEqual(self.status(t,graduation="2027-07",graduation_confirmed=True),"not_fit")
    def test_completed_degree_needs_actual_award(self):
        self.assertEqual(self.status("Completed B.E./B.Tech in any discipline or MCA/MSc CS/IT."),"not_fit")
    def test_experience_rules_do_not_guess(self):
        t = "Requires 0–1 years of analytics experience."
        self.assertEqual(self.status(t),"check")
        self.assertEqual(self.status(t,experience_years=0),"potential")
        self.assertEqual(self.status(t,experience_years=2),"not_fit")
        self.assertEqual(self.status("At least 2 years of experience preferred.",experience_years=0),"check")
        self.assertEqual(self.status("Up to 18 months of professional experience, excluding internships.",experience_years=2),"not_fit")
    def test_official_priority_and_insufficient_info(self):
        r=assess({"eligibility":"Any discipline.","official_requirements_text":"2026 graduates only; any discipline."},{**PROFILE,"graduation_confirmed":True})
        self.assertEqual(r["status"],"not_fit")
        self.assertEqual(self.status("Early-career signal in title, not a verified match."),"check")
    def test_funding_and_explicit_branch_limit(self):
        self.assertEqual(assess({"id":"ngsf","eligibility":"Open to students across disciplines, subject to a lab offer."},PROFILE)["status"],"check")
        self.assertEqual(assess({"requirements":{"degree_fields":["Computer Science"],"degree_open":False}},PROFILE)["status"],"not_fit")
        self.assertEqual(assess({"requirements":{"degree_fields":["Computer Science"],"degree_open":True}},PROFILE)["status"],"check")

if __name__ == "__main__":
    unittest.main()
