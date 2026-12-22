"""Run the separately compiled desktop harness with synthetic Codex files only."""
from pathlib import Path
import json, shutil, sqlite3, subprocess, sys, time, os, tempfile
from test_board import BoardTest, IDS

src=Path(__file__).resolve().parent
build=Path(sys.argv[1]).resolve()
assert (build/"Smoke.exe").is_file() and (build/"payload/python.exe").is_file()
dest=Path(tempfile.mkdtemp(prefix="CalicoQA-"))
shutil.copytree(build/"payload",dest,dirs_exist_ok=True)
for file in ["Smoke.exe","board.ico"]:
    shutil.copy2(build/file,dest/file)
for file in ["board.py","updates.py","board.js","notepad.js","index.html","style.css","mark.svg","VERSION"]:
    shutil.copy2(src/file,dest/file)
cfg=dest/"qa"/"Calico Active Conversations"
cfg.mkdir(parents=True)
# Start as a previous installation that just updated automatically in the tray.
version=(dest/"VERSION").read_text(encoding="ascii").strip()
(cfg/"updates.json").write_text(json.dumps(dict(enabled=True,checked=int(time.time()),
    message="Version "+version+" installed.")),encoding="utf-8")
(cfg/"desktop.json").write_text('{"NewsRead":"1.4.0","Notifications":true}',encoding="utf-8")
# The isolated test child can only see our generated feed. It cannot download
# installers. No test switches, release fixtures or fake URLs ship in the app.
(dest/"test_reader.py").write_text("""
from pathlib import Path
import sys,json
base=Path(__file__).resolve().parent
sys.path.insert(0,str(base))
import board,updates
def fake_fetch(url,limit):
    assert url==updates.API
    version=(base/'offer').read_text(encoding='ascii').strip()
    urls='https://github.com/'+updates.REPO+'/releases/download/v'+version+'/'
    assets=[dict(name=n,state='uploaded',size=1,browser_download_url=urls+n)
            for n in [updates.FILE,updates.FILE+'.sig']]
    return json.dumps(dict(tag_name='v'+version,draft=False,prerelease=False,assets=assets)).encode()
updates.fetch=fake_fetch
board.desktop()
""",encoding="utf-8")
major,minor,patch=map(int,version.split("."))
for offset,name in enumerate(("offer","next-offer"),start=1):
    (dest/name).write_text(f"{major}.{minor}.{patch+offset}",encoding="ascii")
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
print("Test folder:",dest,flush=True)
if "--alert" in sys.argv:
    (dest/"test-alert").touch()
if "--update-alert" in sys.argv:
    (dest/"test-update-alert").touch()
def event(target,msg,age):
    with sqlite3.connect(home/"logs_2.sqlite") as db:
        db.execute("INSERT INTO logs VALUES(NULL,?,?,?,?,?)",(IDS[0],int(time.time())-age,0,target,"turn_id="+IDS[6]+" "+msg))
    db.close()
p=subprocess.Popen([str(dest/"Smoke.exe"),"--startup"],cwd=dest)
done=set()
start=time.monotonic()
try:
    while p.poll() is None and time.monotonic()-start<185:
        if "reactivate" not in done and (dest/"reactivate").exists():
            with sqlite3.connect(home/"state_5.sqlite") as db:
                db.execute("UPDATE threads SET recency_at_ms=? WHERE id=?", (int(time.time()*1000), IDS[0]))
            db.close()
            done.add("reactivate")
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
