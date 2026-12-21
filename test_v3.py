import http.client
import json
import re
import tempfile
import threading
import unittest
from datetime import datetime
from pathlib import Path
from unittest.mock import patch
from http.server import ThreadingHTTPServer
import v3app as a
from test_fixtures import listing

class V3Tests(unittest.TestCase):
    def test_excerpt_and_validations(self):
        excerpt=a.requirements_excerpt("<p>We offer office snacks.</p><li>Bachelor’s degree in engineering</li><li>2+ years of experience</li><p>Equal opportunity employer.</p>")
        self.assertIn("2+ years",excerpt)
        self.assertNotIn("office snacks",excerpt)
        self.assertNotIn("Equal opportunity",excerpt)
        with self.assertRaises(ValueError):a.profile_from({"graduation":"2028-20"})
        with self.assertRaises(ValueError):a.draft_from({"subject":"one\r\nbcc:two"})
        self.assertFalse(a.profile_from({"graduation":"2028"})["graduation_confirmed"])
        self.assertTrue(a.profile_from({"graduation":"2028-05","graduation_confirmed":True})["graduation_confirmed"])

    def test_local_flow(self):
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/"state.json"
            read=a.R.read_state
            mutate=a.R.mutate_state
            with patch.object(a.R,"read_state",lambda requested=path:read(requested)),patch.object(a.R,"mutate_state",lambda edit:mutate(edit,path)):
                with ThreadingHTTPServer(("127.0.0.1",0),a.Handler) as srv:
                    srv.local=a.Local();srv.local.base=[listing()]
                    srv.host_header="127.0.0.1:"+str(srv.server_port)
                    token="/"+srv.local.key+"/"
                    t=threading.Thread(target=srv.serve_forever,daemon=True);t.start()
                    def req(route,body=None,headers=None):
                        h=http.client.HTTPConnection("127.0.0.1",srv.server_port,timeout=5)
                        if headers is None:headers={"Origin":"http://"+srv.host_header,"Content-Type":"application/json","X-Radar-Client":"desktop"}
                        h.request("GET" if body is None else "POST",route,body=None if body is None else json.dumps(body),headers=headers)
                        r=h.getresponse();blob=r.read();code=r.status
                        h.close()
                        return code,blob
                    try:
                        self.assertEqual(req("/api/data")[0],404)
                        self.assertEqual(req(token+"api/data",headers={"Host":"wrong.test"})[0],404)
                        self.assertEqual(req(token+"api/profile",{"degree":"X"},headers={"Origin":"http://example.com"})[0],403)
                        self.assertIn(b"Opportunity Radar",req(token)[1])
                        self.assertEqual(req(token+"api/profile",{"degree":"Pharmaceutical Engineering","graduation":"2028-05","graduation_confirmed":True})[0],200)
                        code,body=req(token+"api/data")
                        self.assertEqual(code,200,body)
                        data=json.loads(body);self.assertGreaterEqual(len(data["items"]),1)
                        self.assertTrue(data["profile"]["graduation_confirmed"])
                        rid="enterpret"
                        self.assertEqual(req(token+"api/stage",{"id":rid,"stage":"Saved"})[0],200)
                        self.assertEqual(req(token+"api/draft",{"id":rid,"draft":{"recipient":"","subject":"Test role","body":"Draft only"}})[0],200)
                        self.assertEqual(json.loads(req(token+"api/draft",{"id":rid})[1])["draft"]["body"],"Draft only")
                        self.assertEqual(read(path)["saved"][rid]["stage"],"Saved")
                        with patch.object(a,"find_public_contacts",return_value={"status":"no_public_contact","contacts":[]}):
                            self.assertEqual(json.loads(req(token+"api/contact",{"id":rid})[1])["status"],"no_public_contact")
                    finally:
                        srv.shutdown()
                        srv.local.pool.shutdown(wait=False,cancel_futures=True)

    def test_known_board_endpoint(self):
        r=listing()
        self.assertIn("/enterpret/jobs/12345",a.official_job_api(r))
        self.assertIsNone(a.official_job_api({**r,"url":"https://example.com/enterpret/jobs/12345"}))

if __name__=="__main__":
    unittest.main()
