"""File locking and transactional refresh helpers shared by GUI and scheduler."""
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
import os
import time

IST=timezone(timedelta(hours=5,minutes=30))

class Busy(TimeoutError):
    pass

@contextmanager
def file_lock(path,wait=4.0):
    path.parent.mkdir(parents=True,exist_ok=True)
    with path.open("a+b") as f:
        if f.tell()==0:
            f.write(b"\0");f.flush()
        end=time.monotonic()+wait
        while True:
            f.seek(0)
            try:
                if os.name=="nt":
                    import msvcrt
                    msvcrt.locking(f.fileno(),msvcrt.LK_NBLCK,1)
                else:
                    import fcntl
                    fcntl.flock(f.fileno(),fcntl.LOCK_EX|fcntl.LOCK_NB)
                break
            except (BlockingIOError,PermissionError,OSError) as error:
                if time.monotonic()>=end:
                    raise Busy("Another Opportunity Radar process is already using this file.") from error
                time.sleep(.06)
        try:
            yield
        finally:
            f.seek(0)
            if os.name=="nt":
                msvcrt.locking(f.fileno(),msvcrt.LK_UNLCK,1)
            else:
                fcntl.flock(f.fileno(),fcntl.LOCK_UN)

def apply_refresh(state,rows,ok,failed,contest_rows,contest_ok,contest_failed,now=None,extra=None):
    now=now or datetime.now(IST)
    before=[*state["cached"],*state["contests"],*state.get("global_cached",[])]
    if "draft_rows" in state:
        for row in before:
            if row["id"] in state.get("drafts",{}):
                state["draft_rows"].setdefault(row["id"],row)
    previous_ids={r["id"] for r in before}
    if state["new_day"]!=now.date().isoformat():
        state["new_ids"]=[]
    state.update(connected=ok,failed=failed,contest_connected=contest_ok,contest_failed=contest_failed,
                 last_attempt=now.isoformat(),new_day=now.date().isoformat())
    if ok:
        state["cached"]=[r for r in state["cached"] if r["company"] not in ok]+rows
        state["stamp"]=now.strftime("%d %b %Y, %I:%M %p IST")
    if contest_ok:
        state["contests"]=[r for r in state["contests"] if r.get("source") not in contest_ok]+contest_rows
    global_ok=[]
    if extra is not None:
        global_rows,global_ok,global_failed=extra
        state.update(global_connected=global_ok,global_failed=global_failed,global_last_attempt=now.isoformat())
        if global_ok:
            state["global_cached"]=[r for r in state.get("global_cached",[]) if r.get("feed") not in global_ok]+global_rows
    active=[*state["cached"],*state["contests"],*state.get("global_cached",[])]
    from workflow_v5 import track_discovery
    track_discovery(state,before,active,now)
    active_ids={r["id"] for r in active}
    if state["last_success"]:
        state["new_ids"]=sorted((set(state["new_ids"])|(active_ids-previous_ids))&active_ids)
    if "source_success" in state:
        state["source_success"].update({name:now.isoformat() for name in [*ok,*contest_ok,*global_ok]})
    if ok or contest_ok or global_ok:
        state["last_success"]=now.isoformat()
    return state
