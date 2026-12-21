import tempfile
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from unittest.mock import patch

import radar
from radar_state import apply_refresh

def jobs_fixture():
    return {"jobs":[
        {"id":123,"title":"Engineering Intern", "location":{"name":"On-Site, Toronto, Canada"}, 
         "absolute_url":"https://job-boards.greenhouse.io/stripe/jobs/123", "internal_job_id":321},
        {"id":124,"title":"Graduate Analyst", "location":{"name":"Remote - India"},
         "absolute_url":"https://job-boards.greenhouse.io/stripe/jobs/124", "internal_job_id":322,
         "metadata":[{"name":"Employment Type","value":"Full-Time"}]},
        {"id":125,"title":"Contract Specialist", "location":{"name":"London, UK"},
         "absolute_url":"https://job-boards.greenhouse.io/stripe/jobs/125", "internal_job_id":323},
    ]}

class TestGlobalUpgrade(unittest.TestCase):
    def test_existing_boards_go_global_keep_identity_and_do_not_guess_type(self):
        out=radar.normalize("Greenhouse","stripe","Stripe",jobs_fixture())
        self.assertEqual([(r["id"],r["kind"]) for r in out],
                         [("stripe-123","Internship"),("stripe-124","Full-time"),("stripe-125","Unspecified")])
        self.assertTrue(out[0]["early"])
        self.assertEqual(radar.employment_kind("Designer (contract)",""),"Contract")

    def test_old_state_and_partial_refresh_preserve_saved_work(self):
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/"state.json"
            state=radar.read_state(path)
            now=datetime.now(radar.IST)
            jobs=radar.normalize("Greenhouse","stripe","Stripe",jobs_fixture())
            state["cached"]=jobs
            state["drafts"]["stripe-123"]={"body":"The original draft"}
            gig={**jobs[0],"id":"project-a","kind":"Freelance","feed":"Project board","company":"Role poster"}
            apply_refresh(state,[],[],["Stripe"],[],[],[],now,extra=([gig],["Project board"],[]))
            self.assertEqual(state["global_cached"],[gig])
            self.assertEqual(state["cached"],jobs)
            self.assertEqual(state["source_success"]["Project board"],now.isoformat())
            apply_refresh(state,[],["Stripe"],[],[],[],[],now+timedelta(hours=1),extra=([],[],["Project board"]))
            self.assertEqual(state["global_cached"],[gig])
            self.assertEqual(state["draft_rows"]["stripe-123"]["title"],"Engineering Intern")
            self.assertEqual(state["cached"],[])
            self.assertEqual(state["source_success"]["Project board"],now.isoformat())

    def test_hourly_global_source_gate_does_not_block_employers(self):
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/"state.json"
            first=([],["Stripe"],[],[],[],[],([],["Remote Board"],[]))
            recent=([],["Stripe"],[],[],[],[],None)
            with patch.object(radar,"updated_sources",side_effect=[first,recent]) as feeds:
                result,code=radar.run_refresh(path=path)
                self.assertEqual(code,"ok")
                radar.mutate_state(lambda d:d.__setitem__("last_attempt",(datetime.now(radar.IST)-timedelta(minutes=3)).isoformat()),path)
                result,code=radar.run_refresh(path=path)
                self.assertEqual(result["global_connected"],["Remote Board"])
                self.assertEqual([x.args for x in feeds.call_args_list],[(True,),(False,)])

if __name__=="__main__":
    unittest.main()
