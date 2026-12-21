"""Validated local workflow state for Opportunity Radar."""
from datetime import date, datetime, timedelta
import re
from radar_state import IST

STAGES=("Saved","Applied","Proposed","Registered","Interview","Passed","Rejected","Closed","Withdrawn")
TERMINAL={"Passed","Rejected","Closed","Withdrawn"}
FILTERS={
    "query":None,"role":None,"minPay":None,"skillQuery":None,
    "fit":{"","potential","check","not_fit"},
    "sort":{"recommended","similarity","newest","deadline","pay","alpha"},
    "workMode":{"","remote","hybrid","onsite","unknown"},
    "geoScope":{"","from_india","india","worldwide","international","unknown"},
}
FLAGS=("early","newOnly","soon")
VIEWS={"Explore","Internship","Full-time","Freelance","Other jobs","Competition","Funding","Saved","Drafts"}

def iso_day(value):
    if value == "":
        return ""
    if not isinstance(value,str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}",value):
        raise ValueError("Pick a calendar date.")
    return date.fromisoformat(value).isoformat()

def tracker(value):
    if not isinstance(value,dict):
        raise ValueError("Invalid shortlist details.")
    notes=value.get("notes","")
    if not isinstance(notes,str) or len(notes)>2000:
        raise ValueError("Notes must be 2,000 characters or fewer.")
    return dict(notes=notes.strip(), applied_on=iso_day(value.get("applied_on","")),
                next_action_on=iso_day(value.get("next_action_on","")))

def preset(name,value):
    if not isinstance(name,str) or not (1<=len(name.strip())<=60) or any(ord(x)<32 for x in name):
        raise ValueError("Enter a name of 1 to 60 characters.")
    if not isinstance(value,dict):
        raise ValueError("Invalid saved search.")
    view=value.get("view","Explore")
    if not isinstance(view,str) or view not in VIEWS:
        view="Explore"
    stamp={}
    for field,choices in FILTERS.items():
        item=value.get(field,"")
        if not isinstance(item,str) or len(item)>(180 if field=="skillQuery" else 150) or (choices is not None and item and item not in choices):
            raise ValueError("Invalid filter value.")
        if field=="minPay" and item and not re.fullmatch(r"\d{1,10}",item):
            raise ValueError("Enter an INR amount as a whole number.")
        stamp[field]=item
    for field in FLAGS:
        stamp[field]=value.get(field,False) is True
    return name.strip(),{"view":view,"filters":stamp}

def mark_seen(state, ident, today=None):
    seen=dict(state["seen_ids"])
    seen[ident]=today or datetime.now(IST).date().isoformat()
    if len(seen)>12000:
        seen=dict(sorted(seen.items(),key=lambda p:p[1],reverse=True)[:10000])
    state["seen_ids"]=seen

def track_discovery(state,before,active,now):
    if "discovered" not in state:
        return
    known=state["discovered"]
    # A v4 cache is the baseline, not thousands of falsely "new" postings.
    if not known:
        stamp=(now.date()-timedelta(days=30)).isoformat() if before else now.date().isoformat()
        for row in before:
            known[row["id"]]=stamp
    for row in active:
        known.setdefault(row["id"],now.date().isoformat())
    if len(known)>24000:
        active_ids={r["id"] for r in active}
        extras=sorted(((i,v) for i,v in known.items() if i not in active_ids),key=lambda p:p[1],reverse=True)
        state["discovered"]={**dict(extras[:10000]),**{i:known[i] for i in active_ids}}

def today_flags(row, saved, discovered, seen, now=None):
    now=now or datetime.now(IST)
    today=now.date()
    stage=saved.get("stage","")
    ongoing=bool(stage) and stage not in TERMINAL
    unread=False
    stamp=discovered.get(row["id"])
    if row.get("live") and stamp and row["id"] not in seen and not stage:
        try:
            unread=date.fromisoformat(stamp)>=today-timedelta(days=14)
        except (TypeError,ValueError):
            pass
    due=False
    if ongoing and row.get("end"):
        try:
            raw=row["end"]
            deadline=date.fromisoformat(raw) if len(raw)==10 else datetime.fromisoformat(raw).astimezone(IST).date()
            due=today<=deadline<=today+timedelta(days=7)
        except (TypeError,ValueError):
            pass
    follow=False
    if ongoing and saved.get("next_action_on"):
        try:
            follow=date.fromisoformat(saved["next_action_on"])<=today
        except (TypeError,ValueError):
            pass
    return {"unseen":unread,"deadline_soon":due,"followup_due":follow}

