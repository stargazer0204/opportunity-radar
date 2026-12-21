import http.client
import json
import os
from pathlib import Path
import queue
import subprocess
import sys
import tempfile
import threading
import unittest

import desktop_lifecycle as d

ROOT=Path(__file__).resolve().parent
ENTRY="""
import sys
import v3app
from test_fixtures import listing
baseline=v3app.Local.__init__
def simulated_idle(self):
    baseline(self)
    self.base=[listing()]
    self.last-=601
v3app.Local.__init__=simulated_idle
v3app.open_window=lambda url: print("OPENED "+url,flush=True) or 0
sys.argv=["v3app.py","--no-refresh"]
raise SystemExit(v3app.main())
"""

def line(p):
    q=queue.Queue()
    threading.Thread(target=lambda:q.put(p.stdout.readline()),daemon=True).start()
    return q.get(timeout=8).strip()

def request(url,resource,body=None):
    port,key=d.local_parts(url)
    c=http.client.HTTPConnection("127.0.0.1",port,timeout=4)
    try:
        headers={"Origin":f"http://127.0.0.1:{port}","Content-Type":"application/json","X-Radar-Client":"desktop"}
        c.request("POST" if body is not None else "GET",f"/{key}/api/{resource}",headers=headers,
                  body=json.dumps(body) if body is not None else None)
        r=c.getresponse()
        return r.status,json.loads(r.read())
    finally:c.close()

class DesktopLifecycleTests(unittest.TestCase):
    def test_idle_budget_is_independent_of_browser_heartbeat(self):
        self.assertTrue(d.should_serve(100,now=100+601))
        self.assertTrue(d.should_serve(100,now=100+12*60*60))
        self.assertFalse(d.should_serve(100,now=100+24*60*60))
        self.assertTrue(d.should_serve(100,no_open=True,now=100+50*60*60))

    def test_descriptor_rejects_external_or_corrupt_urls(self):
        with tempfile.TemporaryDirectory() as t:
            p=Path(t)/d.SESSION_INFO
            for url in ("https://example.com/"+("a"*28)+"/","http://127.0.0.1:8010/"+("a"*28)+"/?x=y",
                        "http://127.0.0.1:99999/"+("a"*28)+"/","http://127.0.0.1:8010/short/"):
                with self.assertRaises(ValueError):d.write_info(p,url)
                p.write_text(json.dumps({"url":url}),encoding="utf-8")
                self.assertIsNone(d.ready_url(p))

    def test_real_entry_survives_minimize_reuses_and_quits_preserving_saved(self):
        args=[sys.executable,"-c",ENTRY]
        with tempfile.TemporaryDirectory() as t:
            state_dir=Path(t)/"OpportunityRadarIndia"
            env={**os.environ,"APPDATA":t}
            first=subprocess.Popen(args,cwd=ROOT,env=env,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True)
            try:
                url=line(first)
                self.assertIsNotNone(d.local_parts(url),url)
                self.assertEqual(line(first),"OPENED "+url)
                status,data=request(url,"revision")
                self.assertEqual(status,200,data)
                self.assertEqual(request(url,"stage",{"id":"enterpret","stage":"Saved"})[0],200)
                self.assertEqual(request(url,"draft",{"id":"enterpret","draft":{"subject":"My saved subject","body":"My saved draft."}})[0],200)
                self.assertEqual(d.ready_url(state_dir/d.SESSION_INFO),url)
                again=subprocess.run(args,cwd=ROOT,env=env,capture_output=True,text=True,timeout=10)
                self.assertEqual(again.returncode,0,again.stderr)
                self.assertEqual(again.stdout.strip(),"OPENED "+url)
                self.assertEqual(request(url,"close",{})[0],200)
                self.assertEqual(first.wait(timeout=5),0)
                self.assertFalse((state_dir/d.SESSION_INFO).exists())
                fresh=subprocess.Popen(args,cwd=ROOT,env=env,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True)
                try:
                    new=line(fresh)
                    self.assertIsNotNone(d.local_parts(new),new)
                    self.assertNotEqual(new,url)
                    self.assertEqual(request(new,"draft",{"id":"enterpret"})[1]["draft"]["body"],"My saved draft.")
                    self.assertEqual(json.loads((state_dir/"state-v5.json").read_text())["saved"]["enterpret"]["stage"],"Saved")
                    self.assertEqual(request(new,"close",{})[0],200)
                    self.assertEqual(fresh.wait(timeout=5),0)
                finally:
                    if fresh.poll() is None:fresh.kill()
                    fresh.communicate(timeout=5)
            finally:
                if first.poll() is None:first.kill()
                first.communicate(timeout=5)

if __name__=="__main__":unittest.main()
