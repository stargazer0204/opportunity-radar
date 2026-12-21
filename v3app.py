"""Opportunity Radar's local-only desktop backend (Python standard library)."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import re
from secrets import token_urlsafe
import shutil
import subprocess
import sys
import threading
import time
from urllib.parse import urlsplit
import webbrowser

import radar as R
from matching import assess
from radar_extras import ROLE_TERMS, role_match, public_json, PostingText, compact
from contact_lookup import find_public_contacts
import workflow_v5 as WF
from insights import summarize

HERE=Path(__file__).resolve().parent
ASSETS=HERE/"ui"
DEFAULT_PROFILE={"graduation":"","graduation_confirmed":False,"degree":"",
                 "degree_level":"other","enrolled":None,"completed_degree":None,"experience_years":None,"experience_confirmed":False}
PROFILES={"degree","degree_level","graduation","graduation_confirmed","enrolled","experience_years","completed_degree","experience_confirmed"}
HTML={"":"index.html","app.js":"app.js","relevance.js":"relevance.js","styles.css":"styles.css","mark.svg":"mark.svg"}
STATUSES=WF.STAGES
JOB_KINDS=("Internship","Full-time","Unspecified","Contract","Part-time")
EXPLICIT=re.compile(r"graduat|class of 20|batch of 20|degree|b\.tech|m\.tech|bachelor|master.s|ph\.?d|years? of experience|penultimate|final.year|year of study|currently enrolled|CGPA|GPA",re.I)
NOISE=re.compile(r"equal opportunity employer|EEO statement|reasonable accommodation|privacy notice|affirmative action|diversity and inclusion",re.I)
# Retain only brief requirement passages, not the full posting.
WORK_RULE=re.compile(r"\b(?:remote|on[- ]?site|hybrid|in[- ]office|office attendance|home office|work authori[sz]ation|work permit|visa sponsorship|sponsor|based in|must (?:reside|be located))\b",re.I)
WORK_FACT=re.compile(r"\b(?:workplace|work location|work arrangement|location|days? (?:a|per) week|this (?:role|position|job)|(?:remote|onsite|on-site|hybrid) role|must|eligible|authorized|visa|based in|approval)\b",re.I)

def posting_fragments(text):
    from html import unescape
    p=PostingText();p.feed(unescape(str(text)[:300000]))
    return re.split(r"\n|(?<=[.!?])\s+(?=[A-Z])","".join(p.parts))

def requirements_excerpt(text):
    return "\n".join(dict.fromkeys(compact(x,360) for x in posting_fragments(text) if EXPLICIT.search(x) and not NOISE.search(x)))[:1100]

def place_excerpt(text):
    return "\n".join(dict.fromkeys(compact(x,230) for x in posting_fragments(text)
                     if len(x.strip())<=450 and WORK_RULE.search(x) and WORK_FACT.search(x) and not NOISE.search(x)))[:700]

def official_job_api(row):
    rid=str(row.get("id","")); post=urlsplit(row["url"])
    for provider,boards in R.BOARDS.items():
        for slug,name in boards.items():
            if name.casefold()!=row.get("company","").casefold():
                continue
            prefix=slug+"-"
            ident=rid[len(prefix):] if rid.startswith(prefix) else None
            if provider=="Greenhouse":
                if not ident and post.hostname in ("job-boards.greenhouse.io","boards.greenhouse.io"):
                    m=re.fullmatch(r"/"+re.escape(slug)+r"/jobs/(\d+)/?",post.path)
                    ident=m.group(1) if m else None
                if ident and re.fullmatch(r"\d{1,20}",ident):
                    return "https://boards-api.greenhouse.io/v1/boards/"+slug+"/jobs/"+ident
            if provider=="Lever":
                if not ident and post.hostname=="jobs.lever.co":
                    m=re.fullmatch(r"/"+re.escape(slug)+r"/([a-f0-9-]+)/?",post.path)
                    ident=m.group(1) if m else None
                if ident and re.fullmatch(r"[a-f0-9-]{30,40}",ident):
                    return "https://api.lever.co/v0/postings/"+slug+"/"+ident+"?mode=json"
    return None

def doc_requirements(r):
    endpoint=official_job_api(r)
    if not endpoint:
        return {"code":"unsupported","text":""}
    try:
        data=public_json(endpoint,R.build_opener(R.NoRedirect),limit=2<<20)
        raw="\n".join(str(data.get(key) or "") for key in ("content","description","additional","descriptionPlain","additionalPlain"))
        raw+="\n"+"\n".join(str(i.get("text",""))+"\n"+str(i.get("content","")) for i in (data.get("lists") or []) if isinstance(i,dict))
        return {"code":"checked","text":requirements_excerpt(raw),"location_text":place_excerpt(raw),"asof":datetime.now(R.IST).isoformat()}
    except Exception:
        return {"code":"unavailable","text":""}

def profile_from(value):
    if not isinstance(value,dict):
        raise ValueError("Invalid profile")
    result={}
    for key in PROFILES:
        v=value.get(key,DEFAULT_PROFILE[key])
        if key in ("graduation_confirmed","enrolled","completed_degree","experience_confirmed"):
            if type(v) is not bool and not (v is None and key in ("enrolled","completed_degree")):
                raise ValueError("Invalid profile flag")
        elif key=="experience_years":
            if v is not None and (type(v) not in (int,float) or not 0<=v<=65):
                raise ValueError("Enter experience from 0 to 65 years")
        elif not isinstance(v,str) or len(v)>120:
            raise ValueError("Invalid profile field")
        if key=="graduation" and v and not re.fullmatch(r"20\d\d(?:-(?:0[1-9]|1[0-2]))?",v):
            raise ValueError("Use a graduation year or month, e.g. 2028 or 2028-05")
        result[key]=v
    if result["graduation_confirmed"] and not result["graduation"]:
        raise ValueError("Add your graduation date before confirming it")
    return result

def draft_from(value):
    if not isinstance(value,dict):
        raise ValueError("Invalid draft")
    clean={}
    for field,limit in (("recipient",254),("subject",300),("body",8000)):
        val=value.get(field,"")
        if not isinstance(val,str) or len(val)>limit or "\x00" in val or (field!="body" and ("\r" in val or "\n" in val)):
            raise ValueError("Draft has invalid or overlong fields")
        clean[field]=val
    return clean

class Local:
    def __init__(self):
        self.key=token_urlsafe(26)
        self.last=time.monotonic()
        self.closing=threading.Event()
        self.refreshing=False
        self.sync_code=""
        self.sync_lock=threading.Lock()
        self.pool=ThreadPoolExecutor(max_workers=2)
        self.enriching=set()
        self.contact_cache={}
        self.base=R.seed_rows()

    def queue_refresh(self,mode):
        with self.sync_lock:
            if self.refreshing:
                return
            self.refreshing=True
        def work():
            try:
                _,self.sync_code=R.run_refresh(mode)
            except Exception:
                self.sync_code="error"
            finally:
                self.refreshing=False
            # Prime a bounded set of real early-career roles; all others can be checked on demand.
            state=R.read_state()
            cached=state.get("checked_requirements",{})
            candidates=[r for r in state["cached"] if r.get("early") and official_job_api(r)
                        and not fresh(cached.get(r["id"]))]
            for row in candidates[:12]:
                self.queue_check(row)
        threading.Thread(target=work,daemon=True).start()

    def queue_check(self,row):
        rid=row["id"]
        if not official_job_api(row):
            return "unsupported"
        with self.sync_lock:
            if rid in self.enriching:
                return "checking"
            if len(self.enriching)>=20:
                return "busy"
            self.enriching.add(rid)
        def work():
            try:
                result=doc_requirements(row)
                if "asof" not in result:
                    result["asof"]=datetime.now(R.IST).isoformat()
                def save(d):
                    d["checked_requirements"][rid]=result
                    if len(d["checked_requirements"])>1500:
                        old=min(d["checked_requirements"], key=lambda k:d["checked_requirements"][k].get("asof",""))
                        d["checked_requirements"].pop(old,None)
                R.mutate_state(save)
            except OSError:
                pass
            finally:
                with self.sync_lock:
                    self.enriching.discard(rid)
        self.pool.submit(work)
        return "checking"

    def rows(self,record):
        return R.combine(self.base,[*record["cached"],*record["contests"],*record["global_cached"]],record["saved"],record["draft_rows"])

    def revision(self):
        try:
            stamp=R.STATE.stat()
            state_key=f"{stamp.st_mtime_ns:x}-{stamp.st_size:x}"
        except OSError:
            state_key="empty"
        with self.sync_lock:
            checks="-".join(sorted(self.enriching))
        # The deadline clock can change with no disk update.
        from hashlib import sha256
        return sha256(f"{state_key}/{int(time.time()//60)}/{self.refreshing}/{self.sync_code}/{checks}".encode()).hexdigest()[:24]

    def data(self):
        from geo_work import classify
        from global_feeds import SOURCE_INFO
        from coverage_v5 import get_watchlist, ADDITIONAL_SOURCE_INFO
        state=R.read_state();profile={**DEFAULT_PROFILE,**state["profile"]}
        all_rows=self.rows(state)
        present_ids={r["id"] for r in [*self.base,*state["cached"],*state["contests"],*state["global_cached"]]}
        active=R.visible([r for r in all_rows if r["id"] in present_ids],state["saved"],R.KINDS[0],"",0,False,False)
        active_ids={r["id"] for r in active}
        new=set(state["new_ids"])
        items=[]
        now=datetime.now(R.IST)
        for r in all_rows:
            record=state["checked_requirements"].get(r["id"],{})
            row=dict(r)
            if record.get("location_text"):
                row["location_requirements"]=record["location_text"]
            if record.get("text"):
                row["official_requirements_text"]=record["text"]
            fit=assess(row,profile) if row["kind"]!="Freelance" else {"status":"check","reason":"Check the project scope, terms and payment with the source before proposing.","signals":[]}
            if row.get("id") not in present_ids and row.get("live"):
                row["note"]="Saved snapshot. This listing is no longer in the latest feed. Check the original source."
            item={k:row.get(k) for k in ("id","kind","title","company","location","end","event_start","eligibility","url","pay","amount","unit","note","source","domain","live","early","source_url","employment","posted","currency")}
            item["posted"]=row.get("published_at") or row.get("posted")
            item.update(classify(row))
            source_key=row.get("feed") or (row.get("source") if row["kind"]=="Competition" else row["company"])
            item["stale"]=source_key in state["global_failed"]+state["failed"]+state["contest_failed"]
            item["source_checked"]=state["source_success"].get(source_key)
            saved=state["saved"].get(row["id"],{})
            item.update(WF.today_flags(row,saved,state["discovered"],state["seen_ids"],now))
            item.update(fit=fit,active=row["id"] in active_ids,new=row["id"] in new,
                        role_tags=[t for t in ROLE_TERMS if role_match(row,t)],
                        stage=saved.get("stage",""), notes=saved.get("notes",""),
                        applied_on=saved.get("applied_on",""),next_action_on=saved.get("next_action_on",""),
                        draft=bool(state["drafts"].get(row["id"])),
                        check_status="checking" if row["id"] in self.enriching else (record.get("code") or ("ready" if official_job_api(row) else "unsupported")),
                        requirements_excerpt=record.get("text",""),location_excerpt=record.get("location_text",""))
            items.append(item)
        active_data=[r for r in items if r["active"]]
        return {
            "profile":profile,"items":items,"insights":summarize(items),
            "presets":state["presets"],
            "watchlist":[{**x,"checked_on":state["watch_checked"].get(x["id"],"")} for x in get_watchlist()],
            "today":{"unseen":sum(r["unseen"] and (r["early"] or r["kind"] in ("Competition","Freelance")) for r in active_data),
                     "deadlines":sum(r["deadline_soon"] for r in items),"followups":sum(r["followup_due"] for r in items)},
            "roles":list(ROLE_TERMS),
            "stat":{"active":len(active_data),"matching":sum(r["fit"]["status"]=="potential" for r in active_data if r["kind"] in JOB_KINDS),
                    "competitions":sum(r["kind"]=="Competition" for r in active_data),"saved":len(state["saved"]),
                    "new":sum(r["new"] for r in active_data),"checked":len(state["checked_requirements"])},
            "feeds":{"job_total":sum(map(len,R.BOARDS.values())),"job":state["connected"],"failed":state["failed"],
                     "global":state["global_connected"],"global_failed":state["global_failed"],"global_sources":{**SOURCE_INFO,**ADDITIONAL_SOURCE_INFO},"global_last_attempt":state["global_last_attempt"],"source_success":state["source_success"],
                     "competition":state["contest_connected"],"competition_failed":state["contest_failed"],
                     "last_attempt":state["last_attempt"],"last_success":state["last_success"],
                     "refreshing":self.refreshing,"code":self.sync_code}
        }

def fresh(d):
    try:
        return datetime.now(R.IST)-datetime.fromisoformat(d["asof"]) < timedelta(days=3 if d.get("code")=="checked" else 0,hours=1)
    except (KeyError,TypeError,ValueError):
        return False

class Handler(BaseHTTPRequestHandler):
    server_version="OpportunityRadar"
    def log_message(self,*_):
        return
    def response(self,code,data,mime):
        self.send_response(code)
        for k,v in {"Content-Type":mime,"Content-Length":str(len(data)),"Cache-Control":"no-store",
                    "X-Content-Type-Options":"nosniff","Referrer-Policy":"no-referrer",
                    "Cross-Origin-Resource-Policy":"same-origin","X-Frame-Options":"DENY",
                    "Content-Security-Policy":"default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; connect-src 'self'; base-uri 'none'; frame-ancestors 'none'; object-src 'none'; form-action 'none'"}.items():
            self.send_header(k,v)
        self.end_headers()
        self.wfile.write(data)

    def json(self,data,code=200):
        self.response(code,json.dumps(data,ensure_ascii=False).encode(),"application/json; charset=utf-8")

    def route(self,post=False):
        if self.headers.get("Host")!=self.server.host_header:
            self.json({"error":"Not found"},404);return None
        state=self.server.local
        url=urlsplit(self.path)
        prefix="/"+state.key+"/"
        if not url.path.startswith(prefix):
            self.json({"error":"Not found"},404);return None
        if post and (self.headers.get("Origin")!="http://"+self.server.host_header
                     or self.headers.get("Content-Type","").split(";",1)[0]!="application/json"
                     or self.headers.get("X-Radar-Client")!="desktop"):
            self.json({"error":"Local desktop origin required"},403);return None
        state.last=time.monotonic()
        return url.path[len(prefix):]

    def do_GET(self):
        name=self.route()
        if name is None:return
        if name=="api/revision":
            self.json({"revision":self.server.local.revision()})
        elif name=="api/data":
            try:self.json(self.server.local.data())
            except Exception:self.json({"error":"Could not load the dashboard."},500)
        elif name in HTML:
            typ={"":"text/html","app.js":"text/javascript","relevance.js":"text/javascript","styles.css":"text/css","mark.svg":"image/svg+xml"}[name]
            self.response(200,(ASSETS/HTML[name]).read_bytes(),typ+"; charset=utf-8")
        else:self.json({"error":"Not found"},404)

    def do_POST(self):
        name=self.route(True)
        if name is None:return
        local=self.server.local
        try:
            size=int(self.headers.get("Content-Length","0"))
            if not 0<size<=18000:
                raise ValueError("Request is too large or missing")
            body=json.loads(self.rfile.read(size))
            if not isinstance(body,dict):
                raise ValueError("Expected a JSON object")
            if name=="api/refresh":
                local.queue_refresh("manual");self.json({"ok":True});return
            if name=="api/profile":
                p=profile_from(body)
                R.mutate_state(lambda d:d.__setitem__("profile",p))
                self.json({"ok":True});return
            if name=="api/close":
                self.json({"ok":True});local.closing.set();return
            if name=="api/schedule":
                action=body.get("action")
                if action not in ("enable","disable"):
                    raise ValueError("Invalid schedule action")
                if os.name!="nt":
                    self.json({"error":"Daily scheduling can only be set on your Windows PC."},400);return
                script=HERE/"daily_setup.py"
                exe=Path(sys.executable)
                console=exe.with_name("python.exe")
                runner=str(console if console.is_file() else exe)
                env=dict(os.environ,PYTHONUTF8="1")
                p=subprocess.run([runner,str(script),action],capture_output=True,timeout=25,
                                  creationflags=subprocess.CREATE_NO_WINDOW, cwd=str(HERE),env=env)
                info=(p.stdout or p.stderr).decode("utf-8",errors="replace").strip()
                result={"ok":p.returncode==0,"note":info or "Windows Task Scheduler did not confirm the change."}
                self.json(result);return
            if name=="api/preset":
                key,value=WF.preset(body.get("name"),body.get("value",{}))
                def edit(d):
                    presets=d["presets"]
                    if body.get("remove") is True:
                        presets.pop(key,None)
                    elif len(presets)<30 or key in presets:
                        presets[key]=value
                    else:
                        raise ValueError("Keep up to 30 saved searches.")
                R.mutate_state(edit)
                self.json({"ok":True});return
            if name=="api/watch":
                from coverage_v5 import get_watchlist
                ident=body.get("id")
                if not any(x["id"]==ident for x in get_watchlist()):
                    raise ValueError("Unknown watchlist source.")
                def edit_watch(d):
                    if body.get("clear") is True:
                        d["watch_checked"].pop(ident,None)
                    else:
                        d["watch_checked"][ident]=datetime.now(R.IST).date().isoformat()
                R.mutate_state(edit_watch)
                self.json({"ok":True});return
            state=R.read_state()
            row=next((x for x in local.rows(state) if x["id"]==body.get("id")),None)
            if not row:
                self.json({"error":"Listing not found."},404);return
            rid=row["id"]
            if name=="api/stage":
                stage=body.get("stage","")
                if stage and stage not in STATUSES:
                    raise ValueError("Invalid shortlist status")
                def change(d):
                    if stage:
                        previous=d["saved"].get(rid,{})
                        values=WF.tracker(body["tracker"]) if "tracker" in body else {k:previous.get(k,"") for k in ("notes","applied_on","next_action_on")}
                        if stage=="Applied" and not values["applied_on"] and "tracker" not in body:
                            values["applied_on"]=datetime.now(R.IST).date().isoformat()
                        d["saved"][rid]={"stage":stage,"row":row,**values}
                        WF.mark_seen(d,rid)
                    else:
                        d["saved"].pop(rid,None)
                R.mutate_state(change)
                self.json({"ok":True});return
            if name=="api/seen":
                if rid not in state["seen_ids"]:
                    R.mutate_state(lambda d:WF.mark_seen(d,rid))
                self.json({"ok":True});return
            if name=="api/draft":
                if "draft" in body:
                    draft=draft_from(body["draft"])
                    def save_draft(d):
                        d["drafts"][rid]=draft
                        d["draft_rows"][rid]=row
                    R.mutate_state(save_draft)
                else:draft=state["drafts"].get(rid,{})
                self.json({"draft":draft});return
            if name=="api/check":
                self.json({"code":local.queue_check(row)});return
            if name=="api/contact":
                if row["kind"] not in JOB_KINDS:
                    raise ValueError("Choose an employer job listing")
                now=time.monotonic()
                cached=local.contact_cache.get(rid)
                if cached and now-cached[0]<1800:
                    result=cached[1]
                else:
                    result=find_public_contacts(row,R.BOARDS)
                    if result.get("status")!="unavailable":
                        local.contact_cache[rid]=(now,result)
                self.json(result);return
            self.json({"error":"Not found"},404)
        except (ValueError,OSError,subprocess.TimeoutExpired) as e:
            self.json({"error":str(e)[:500]},400)
        except Exception:
            self.json({"error":"This action could not be completed."},500)

def open_window(url):
    if os.name=="nt":
        for folder in (os.environ.get("ProgramFiles(x86)"),os.environ.get("ProgramFiles"),os.environ.get("LOCALAPPDATA")):
            if not folder:continue
            edge=Path(folder)/"Microsoft"/"Edge"/"Application"/"msedge.exe"
            if edge.is_file():
                try:
                    subprocess.Popen([str(edge),"--app="+url,"--no-first-run"],creationflags=subprocess.CREATE_NO_WINDOW)
                    return 0
                except OSError:
                    pass
        try:os.startfile(url);return 0
        except OSError:pass
    if webbrowser.open(url):return 0
    raise RuntimeError("Could not open the local dashboard in a web browser.")

def serve_desktop(a,publish=None):
    from desktop_lifecycle import should_serve
    local=Local()
    server=ThreadingHTTPServer(("127.0.0.1",a.port),Handler)
    server.daemon_threads=True
    server.local=local
    server.host_header="127.0.0.1:"+str(server.server_port)
    url="http://"+server.host_header+"/"+local.key+"/"
    try:
        if publish:publish(url)
        if sys.stdout:print(url,flush=True)
        if not a.no_open:open_window(url)
        if not a.no_refresh:local.queue_refresh("startup")
        server.timeout=1
        while not local.closing.is_set() and should_serve(local.last,no_open=a.no_open):
            server.handle_request()
    finally:
        server.server_close()
        local.pool.shutdown(wait=False,cancel_futures=True)
    return 0

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--refresh-only",action="store_true")
    parser.add_argument("--no-open",action="store_true")
    parser.add_argument("--no-refresh",action="store_true")
    parser.add_argument("--port",type=int,default=0)
    a=parser.parse_args()
    if a.refresh_only:
        _,code=R.run_refresh("daily")
        if sys.stdout:print(code)
        return 2 if code=="offline" else 0
    if a.no_open:
        return serve_desktop(a)
    from desktop_lifecycle import launch_once
    return launch_once(R.STATE.parent,lambda publish:serve_desktop(a,publish),open_window)

if __name__=="__main__":
    try:sys.exit(main())
    except Exception as error:
        if sys.stderr:raise
        if os.name=="nt":
            import ctypes
            ctypes.windll.user32.MessageBoxW(0,str(error),"Opportunity Radar could not open",0x10)
        sys.exit(1)
