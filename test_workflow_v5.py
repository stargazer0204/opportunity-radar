import http.client
import json
import tempfile
import threading
import unittest
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

import v3app as app
from test_fixtures import listing
from radar_state import IST
from workflow_v5 import iso_day, preset, today_flags, track_discovery

class WorkflowTests(unittest.TestCase):
    def test_v4_cache_migration_does_not_make_old_listings_unread(self):
        old=[{"id":"old","live":True}]
        new={"id":"new","live":True}
        state={"discovered":{}}
        now=datetime(2026,12,21,9,tzinfo=IST)
        track_discovery(state,old,[*old,new],now)
        self.assertFalse(today_flags(old[0],{},state["discovered"],{},now)["unseen"])
        three_days=datetime(2026,12,24,9,tzinfo=IST)
        self.assertTrue(today_flags(new,{},state["discovered"],{},three_days)["unseen"])
        self.assertFalse(today_flags(new,{},state["discovered"],{"new":"2026-12-23"},three_days)["unseen"])

    def test_today_dates_and_closed_statuses(self):
        now=datetime(2026,12,21,9,tzinfo=IST)
        row={"id":"r","end":"2026-12-27"}
        saved={"stage":"Applied","next_action_on":"2026-12-19"}
        actual=today_flags(row,saved,{}, {},now)
        self.assertTrue(actual["deadline_soon"])
        self.assertTrue(actual["followup_due"])
        closed=today_flags(row,{**saved,"stage":"Withdrawn"},{},{},now)
        self.assertFalse(closed["deadline_soon"] or closed["followup_due"])

    def test_validation(self):
        self.assertEqual(preset(" AI ",{"view":"Internship","workMode":"remote"})[1]["view"],"Internship")
        with self.assertRaises(ValueError):preset("bad",{"geoScope":"not-a-filter"})
        with self.assertRaises(ValueError):iso_day("2026-02-31")

    def test_migration_isolation_from_old_scheduler(self):
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/"state-v5.json"
            old=path.with_name("state.json")
            app.R.write_state({"drafts":{"example":{"body":"legacy"}}},old)
            self.assertEqual(app.R.read_state(path)["drafts"]["example"]["body"],"legacy")
            app.R.mutate_state(lambda d:d["presets"].update(Remote={"view":"Explore","filters":{}}),path)
            app.R.write_state({"drafts":{}},old)
            self.assertIn("Remote",app.R.read_state(path)["presets"])
            self.assertIn("example",app.R.read_state(path)["drafts"])

    def test_workflow_api_preserves_v4_shortlist_across_restart(self):
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/"state.json"
            read=app.R.read_state; mutate=app.R.mutate_state
            job=listing()
            mutate(lambda d:d["saved"].update(enterpret={"stage":"Saved","row":job}),path)
            with patch.object(app.R,"STATE",path),patch.object(app.R,"read_state",lambda requested=path:read(requested)),patch.object(app.R,"mutate_state",lambda edit:mutate(edit,path)):
                with app.ThreadingHTTPServer(("127.0.0.1",0),app.Handler) as srv:
                    srv.local=app.Local();srv.host_header="127.0.0.1:"+str(srv.server_port)
                    t=threading.Thread(target=srv.serve_forever,daemon=True);t.start()
                    def req(route,body=None):
                        h=http.client.HTTPConnection("127.0.0.1",srv.server_port,timeout=5)
                        headers={"Origin":"http://"+srv.host_header,"Content-Type":"application/json","X-Radar-Client":"desktop"}
                        h.request("GET" if body is None else "POST","/"+srv.local.key+"/api/"+route,body=None if body is None else json.dumps(body),headers=headers)
                        r=h.getresponse();b=json.loads(r.read());h.close()
                        self.assertEqual(r.status,200,b)
                        return b
                    try:
                        base=req("revision")["revision"]
                        preset_data={"view":"Internship","workMode":"remote","geoScope":"from_india"}
                        req("preset",{"name":"Remote for me","value":preset_data})
                        self.assertNotEqual(base,req("revision")["revision"])
                        req("stage",{"id":"enterpret","stage":"Applied","tracker":{"notes":"Follow up by email manually.","applied_on":"2026-12-19","next_action_on":"2026-12-20"}})
                        req("stage",{"id":"enterpret","stage":"Interview"})
                        self.assertEqual(read(path)["saved"]["enterpret"]["notes"],"Follow up by email manually.")
                        data=req("data")
                        self.assertEqual(data["presets"]["Remote for me"]["filters"]["workMode"],"remote")
                        self.assertEqual(next(x for x in data["items"] if x["id"]=="enterpret")["stage"],"Interview")
                        entry=data["watchlist"][0]
                        req("watch",{"id":entry["id"]})
                        self.assertIn(entry["id"],read(path)["watch_checked"])
                        req("watch",{"id":entry["id"],"clear":True})
                        self.assertEqual(read(path)["watch_checked"],{})
                        self.assertIn("enterpret",read(path)["seen_ids"])
                    finally:
                        srv.shutdown();srv.local.pool.shutdown(wait=False,cancel_futures=True)

if __name__=="__main__":
    unittest.main()
