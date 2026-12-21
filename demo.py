"""Offline 60-second portfolio demo with fictional, isolated local data."""
from datetime import datetime, timedelta, timezone
import os
import sys
from tempfile import TemporaryDirectory

def run():
    with TemporaryDirectory(prefix="opportunity-radar-demo-") as sandbox:
        os.environ["APPDATA"]=sandbox
        import v3app
        local_day=datetime.now(timezone(timedelta(hours=5,minutes=30))).date()
        records=[
            ("demo-1","Python SQL Data Analyst Internship","Demo Analytics Lab","Internship","Remote, India","remote","Data & AI"),
            ("demo-2","Machine Learning Research Internship","Demo Research Studio","Internship","Worldwide","remote","Data & AI"),
            ("demo-3","Product Operations Graduate","Demo Product Team","Full-time","Bengaluru, India","hybrid","Product & Strategy"),
            ("demo-4","Build a Power BI Dashboard","Demo Project Client","Freelance","Worldwide","remote","Analytics & Business"),
            ("demo-5","SQL Reporting Internship","Demo Reporting Co.","Internship","Remote, US only","remote","Analytics & Business"),
            ("demo-6","Product Case Challenge","Demo Organizing Team","Competition","Online","na","Product & Strategy"),
        ]
        jobs=[]
        for i,title,company,kind,location,mode,domain in records:
            jobs.append(dict(id=i,title=title,company=company,kind=kind,location=location,
                work_mode=mode,domain=domain,end=(local_day+timedelta(days=3)).isoformat() if i=="demo-1" else None,
                eligibility="",note="Fictional demo record. There is no real application.",url="https://example.com/"+i,
                live=True,early=True,amount=0,unit="",pay=None))
        def seed(d):
            d.update(cached=jobs,discovered={r["id"]:local_day.isoformat() for r in jobs})
            for r,stage in ((jobs[0],"Applied"),(jobs[2],"Interview"),(jobs[5],"Registered")):
                d["saved"][r["id"]]={"row":r,"stage":stage,
                    "applied_on":local_day.isoformat() if stage!="Registered" else "",
                    "next_action_on":local_day.isoformat() if stage=="Interview" else ""}
        v3app.R.mutate_state(seed)
        # Pressing Refresh manually can load real public sources; the default
        # demo launch itself makes no outbound job feed calls.
        sys.argv=[sys.argv[0],"--no-refresh",*(["--no-open"] if "--no-open" in sys.argv else [])]
        return v3app.main()

if __name__=="__main__":
    raise SystemExit(run())
