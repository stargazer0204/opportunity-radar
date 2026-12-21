"""Opt-in setup for the user's own low-privilege Windows daily task."""
from datetime import datetime,timedelta
import os
from pathlib import Path
import re
import subprocess
import sys
from tempfile import TemporaryDirectory
from xml.etree import ElementTree as E

NS="http://schemas.microsoft.com/windows/2004/02/mit/task"
NAME="Opportunity Radar India - Daily Refresh"
HERE=Path(__file__).resolve().parent

def task_xml(sid,python,folder,start):
    t=E.Element("Task",{"xmlns":NS,"version":"1.2"})
    def child(parent,tag,text=None,**attrs):
        e=E.SubElement(parent,tag,attrs)
        e.text=text
        return e
    registration=child(t,"RegistrationInfo")
    child(registration,"Description","Refresh public job and competition feeds. No emails are sent.")
    cal=child(child(t,"Triggers"),"CalendarTrigger")
    child(cal,"StartBoundary",start.isoformat(timespec="seconds"))
    child(cal,"Enabled","true")
    child(child(cal,"ScheduleByDay"),"DaysInterval","1")
    principal=child(child(t,"Principals"),"Principal",id="RadarUser")
    child(principal,"UserId",sid)
    child(principal,"LogonType","InteractiveToken")
    child(principal,"RunLevel","LeastPrivilege")
    settings=child(t,"Settings")
    for key,value in (("MultipleInstancesPolicy","IgnoreNew"),("DisallowStartIfOnBatteries","false"),
                      ("StopIfGoingOnBatteries","false"),("StartWhenAvailable","true"),
                      ("AllowStartOnDemand","true"),("Enabled","true"),("WakeToRun","false"),
                      ("ExecutionTimeLimit","PT4M")):
        child(settings,key,value)
    exec=child(child(t,"Actions",Context="RadarUser"),"Exec")
    child(exec,"Command",str(python))
    child(exec,"Arguments",subprocess.list2cmdline([str(folder/"v3app.py"),"--refresh-only"]))
    child(exec,"WorkingDirectory",str(folder))
    return E.tostring(t,encoding="utf-16",xml_declaration=True)

def main():
    if os.name!="nt":
        print("Daily refresh is available on Windows only.")
        return 1
    if len(sys.argv)!=2 or sys.argv[1] not in ("enable","disable"):
        print("Use the Enable or Disable Daily Refresh launcher.")
        return 1
    windows=Path(os.environ["SystemRoot"])/"System32"
    check=subprocess.run([str(windows/"whoami.exe"),"/user","/fo","csv","/nh"],capture_output=True,check=False)
    m=re.search(rb"S-1-(?:[0-9]+-)+[0-9]+",check.stdout)
    if check.returncode or not m:
        print("Couldn’t find your Windows user ID. No task was changed.")
        return 1
    sid=m.group().decode("ascii")
    exe=str(windows/"schtasks.exe")
    name=NAME+" - "+sid
    if sys.argv[1]=="disable":
        rc=subprocess.run([exe,"/Delete","/TN",name,"/F"],check=False).returncode
        if not rc:
            print("Daily refresh disabled. Shortlist, drafts and results were kept.")
        return rc
    if sys.version_info<(3,11) or not (HERE/"v3app.py").is_file():
        print("Extract all files and use Python 3.9 or later.")
        return 1
    interpreter=Path(sys.executable).resolve()
    silent=interpreter.with_name("pythonw.exe")
    interpreter=silent if silent.is_file() else interpreter
    now=datetime.now()
    when=now.replace(hour=9,minute=0,second=0,microsecond=0)
    if when<=now:
        when+=timedelta(days=1)
    with TemporaryDirectory(prefix="opportunity-radar-") as temp:
        definition=Path(temp)/"daily.xml"
        definition.write_bytes(task_xml(sid,interpreter,HERE,when))
        rc=subprocess.run([exe,"/Create","/TN",name,"/XML",str(definition),"/F"],check=False).returncode
    if rc:
        print("Windows could not register this task. No admin privileges are requested. Manual refresh still works.")
        return rc
    print("Daily refresh enabled at 9:00 AM Windows local time.")
    print("Your PC must be awake and you must be signed in. Windows can catch up on a missed run.")
    print("Rerun Enable if you move this folder. Run Disable to turn the task off.")
    return 0

if __name__=="__main__":
    sys.exit(main())
