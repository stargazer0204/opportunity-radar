"""Single local desktop session and safe relaunch discovery."""
from contextlib import ExitStack
from http.client import HTTPConnection, HTTPException
import json
import os
from pathlib import Path
import re
import tempfile
import time

from radar_state import Busy, file_lock

IDLE_SECONDS = 24 * 60 * 60
# Increment this namespace if a future major release must not reopen this older server.
SESSION_LOCK = "desktop-session-v5.lock"
SESSION_INFO = "desktop-session-v5.json"
LOCAL_URL = re.compile(r"http://127\.0\.0\.1:([1-9]\d{0,4})/([A-Za-z0-9_-]{28,96})/")

def should_serve(last, *, no_open=False, now=None):
    """The background tab can sleep for hours without browser heartbeats."""
    return no_open or (time.monotonic() if now is None else now) - last < IDLE_SECONDS

def local_parts(url):
    found = LOCAL_URL.fullmatch(url) if isinstance(url,str) else None
    if not found:
        return None
    n = int(found.group(1))
    return (n,found.group(2)) if n<=65535 else None

def write_info(path,url):
    if not local_parts(url):
        raise ValueError("Invalid local app address.")
    with tempfile.NamedTemporaryFile(mode="w",encoding="utf-8",dir=path.parent,
                                     prefix=".desktop-",suffix=".tmp",delete=False) as f:
        pending = Path(f.name)
        json.dump({"url":url},f)
    try:
        os.replace(pending,path)
    finally:
        pending.unlink(missing_ok=True)

def ready_url(path):
    try:
        with path.open(encoding="utf-8") as handle:
            item=json.loads(handle.read(1024))
        url=item.get("url") if isinstance(item,dict) else None
        parts=local_parts(url)
        if not parts:
            return None
        port,key=parts
        conn=HTTPConnection("127.0.0.1",port,timeout=1)
        try:
            conn.request("GET","/"+key+"/api/revision")
            response=conn.getresponse()
            data=json.loads(response.read(512)) if response.status==200 else None
            if isinstance(data,dict) and isinstance(data.get("revision"),str) and re.fullmatch(r"[a-f0-9]{24}",data["revision"]):
                return url
        finally:
            conn.close()
    except (OSError,ValueError,UnicodeError,HTTPException):
        return None
    return None

def launch_once(state_dir,start,open_window,*,wait=8):
    """Own one application server or reopen its already-running browser view."""
    info=state_dir/SESSION_INFO
    lock=state_dir/SESSION_LOCK
    end=time.monotonic()+wait
    while True:
        with ExitStack() as stack:
            try:
                stack.enter_context(file_lock(lock,wait=0))
            except Busy:
                pass
            else:
                # Hold the lock until the server is closed and remove discovery data.
                try:
                    return start(lambda url:write_info(info,url))
                finally:
                    try:info.unlink(missing_ok=True)
                    except OSError:pass
        if url:=ready_url(info):
            return open_window(url)
        if time.monotonic()>=end:
            raise RuntimeError("The local app is still starting or closing. Try opening Opportunity Radar again in a few seconds.")
        time.sleep(.15)
