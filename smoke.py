"""Run the separately compiled desktop harness with synthetic Codex files only."""
from pathlib import Path
import json, shutil, sqlite3, subprocess, sys, time, os
from test_board import BoardTest, IDS

src=Path(__file__).resolve().parent
build=Path(sys.argv[1]).resolve()
assert (build/"Smoke.exe").is_file() and (build/"payload/python.exe").is_file()
dest=build/("ui-"+str(time.time_ns()))
shutil.copytree(build/"payload",dest)
for file in ["Smoke.exe","board.ico"]:
    shutil.copy2(build/file,dest/file)
for file in ["board.py","updates.py","board.js","index.html","style.css","mark.svg","VERSION"]:
    shutil.copy2(src/file,dest/file)
cfg=dest/"qa"/"Calico Active Conversations"
cfg.mkdir(parents=True)
(cfg/"updates.json").write_text('{"enabled":false,"checked":0}',encoding="utf-8")
home=dest/"qa"/"fixtures"
unit=BoardTest();unit.setUp()
try:
    for i in [4,5,7]:
        unit.insert(i,unit.now-1000*60*i)
    for n,name,project in [(0,"Review launch checklist","Studio"),(4,"Prepare the weekly report","Analytics"),(5,"Refresh the spring menu","Creative"),(7,"Update the homepage","Studio")]:
        unit.write("UPDATE threads SET name=?,cwd=? WHERE id=?",(name,project,IDS[n]))
    shutil.copytree(unit.home,home)
finally:
    unit.doCleanups()
print("Test folder:",dest.name,flush=True)
if "--alert" in sys.argv:
    (dest/"test-alert").touch()
def event(target,msg,age):
    with sqlite3.connect(home/"logs_2.sqlite") as db:
        db.execute("INSERT INTO logs VALUES(NULL,?,?,?,?,?)",(IDS[0],int(time.time())-age,0,target,"turn_id="+IDS[6]+" "+msg))
    db.close()
p=subprocess.Popen([str(dest/"Smoke.exe"),"--startup"],cwd=dest)
done=set()
start=time.monotonic()
try:
    while p.poll() is None and time.monotonic()-start<80:
        for marker,target,message,age in [
            ("quiet","codex_core::stream_events_utils",'tool_name="wait"',105),
            ("question","codex_guardian_v2::async_scorer::approval",'call_id="A" reviewing approval',45),
            ("answer","codex_core::session::handlers",'operation="resolve_elicitation"',0)]:
            if marker not in done and (dest/marker).exists():
                event(target,message,age);done.add(marker)
        time.sleep(.15)
finally:
    if p.poll() is None:
        p.terminate()
        p.wait(5)
log=(dest/"test.log").read_text(encoding="utf8") if (dest/"test.log").exists() else ""
print(log)
assert p.returncode==0 and "PASS:" in log and "FAIL" not in log, p.returncode
assert (cfg/"desktop.json").is_file()
assert not json.loads((cfg/"desktop.json").read_text(encoding="utf-8-sig"))["Notifications"]
