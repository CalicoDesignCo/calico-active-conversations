"""Exercise a temporary copy of the schema. All writes stay inside a temporary folder."""
from contextlib import closing
from http.client import HTTPConnection
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread
import json
import sqlite3
import unittest
import board

IDS = [f"00000000-0000-0000-0000-{i:012d}" for i in range(8)]


class BoardTest(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.home = Path(folder.name)
        self.state = self.home / "saved" / "board.json"
        self.board = board.Board(self.home, self.state)
        self.now = board.now_ms()
        self.old = self.now - 10 * 86400000
        with closing(sqlite3.connect(self.home / "state_5.sqlite")) as db:
            db.executescript("""
              CREATE TABLE threads(id,name,cwd,created_at_ms,created_at,recency_at_ms,recency_at,updated_at,source,archived,project_id);
              CREATE TABLE projects(id,name);
            """)
        self.insert(0, self.now)
        self.insert(1, self.old)
        self.insert(2, self.now, archived=1)
        self.insert(3, self.now, source='{"subagent":{}}')
        with closing(sqlite3.connect(self.home / "thread_history_1.sqlite")) as db:
            db.execute("CREATE TABLE thread_turns(thread_id,rollout_ordinal,status,started_at)")
            db.execute("INSERT INTO thread_turns VALUES (?,?,?,?)", (IDS[0],1,"inProgress",self.now//1000))
            db.commit()
        with closing(sqlite3.connect(self.home / ".codex-global-state.sqlite")) as db:
            db.execute("CREATE TABLE settings(scope,key,value)")
            db.executemany("INSERT INTO settings VALUES ('global',?,?)", [
                ("local-projects", json.dumps({"foo":{"name":"Example team"}})),
                ("thread-project-assignments",json.dumps({IDS[0]:{"projectId":"foo"}}))
            ])
            db.commit()

    def insert(self, i, ms, source="vscode", archived=0):
        self.write("INSERT INTO threads VALUES(?,?,?,?,?,?,?,?,?,?,?)",
                   (IDS[i],"Chat "+str(i),"root",ms,ms//1000,ms,ms//1000,ms//1000,source,archived,None))

    def write(self, query, args, name="state_5.sqlite"):
        with closing(sqlite3.connect(self.home / name)) as db:
            db.execute(query,args)
            db.commit()

    def states(self):
        return {r["id"]:r["state"] for r in self.board.snapshot()["rows"]}

    def test_today_and_new(self):
        self.assertEqual(self.states(), {IDS[0]:"active", IDS[1]:"older"})
        row=self.board.snapshot()["rows"][0]
        self.assertEqual(row["project"],"Example team")
        self.assertTrue(row["working"])
        self.insert(4, self.now+6000)
        self.assertEqual(self.states()[IDS[4]],"active")
        self.write("UPDATE threads SET recency_at_ms=? WHERE id=?",(self.now+7000,IDS[1]))
        self.assertEqual(self.states()[IDS[1]],"active")

    def test_close_restart_and_new_message(self):
        self.board.snapshot("close",IDS[0],self.now)
        self.board=board.Board(self.home,self.state)
        self.write("UPDATE threads SET updated_at=?, name=? WHERE id=?", (self.now+2000,"Rename",IDS[0]))
        self.write("UPDATE thread_turns SET status='completed' WHERE thread_id=?", (IDS[0],),"thread_history_1.sqlite")
        self.assertEqual(self.states()[IDS[0]],"closed")
        self.assertFalse(self.board.snapshot()["rows"][0]["working"])
        self.write("UPDATE threads SET recency_at_ms=? WHERE id=?", (self.now+5000,IDS[0]))
        self.assertEqual(self.states()[IDS[0]],"active")
        with self.assertRaises(LookupError):
            self.board.snapshot("close",IDS[0],self.now)
        self.assertEqual(self.states()[IDS[0]],"active")

    def test_fixed_start_and_open(self):
        self.board.snapshot()
        original=self.board.load()["start"]
        self.board=board.Board(self.home,self.state)
        self.assertEqual(self.board.load()["start"],original)
        links=[]
        self.board.snapshot("open",IDS[1],self.old,links.append)
        self.assertEqual(links,["codex://threads/"+IDS[1]])
        self.assertEqual(self.states()[IDS[1]],"active")
        self.board.snapshot("close",IDS[1],self.old)
        self.assertEqual(self.states()[IDS[1]],"closed")
        self.board.snapshot("add",IDS[1])
        self.assertEqual(self.states()[IDS[1]],"active")
        self.assertNotIn("Chat 1",self.state.read_text())
        with self.assertRaises(LookupError):
            self.board.snapshot("open",IDS[2],launch=links.append)
        self.assertEqual(len(links),1)

    def test_readonly(self):
        with board.read_db(self.home / "state_5.sqlite") as db:
            self.assertEqual(db.execute("PRAGMA query_only").fetchone()[0],1)
            with self.assertRaises(sqlite3.OperationalError):
                db.execute("UPDATE threads SET name='no'")

    def test_request_limits(self):
        with board.Server((board.HOST,0),board.Handler) as server:
            server.board=self.board
            server.secret="1"
            server.updater=board.Updater(self.home)
            thread=Thread(target=server.serve_forever,daemon=True)
            thread.start()
            def request(method, path, headers, data=None):
                with closing(HTTPConnection(*server.server_address,timeout=2)) as client:
                    client.request(method,path,data,headers)
                    response=client.getresponse()
                    response.read()
                    return response.status
            safe={"X-Board":"1","Content-Type":"application/json"}
            command=json.dumps({"action":"close","id":IDS[0],"activity":self.now})
            try:
                self.assertEqual(request("GET","/api/board",{}),404)
                self.assertEqual(request("GET","/board.json",safe),404)
                self.assertEqual(request("GET","/api/board",dict(safe,Host="example.invalid")),403)
                self.assertEqual(request("POST","/api/board",dict(safe,Origin="https://example.invalid"),command),403)
                self.assertEqual(request("POST","/api/board",safe,'{"action":"open","id":"junk"}'),400)
                self.assertEqual(self.states()[IDS[0]],"active")
                self.assertEqual(request("POST","/api/board",safe,command),200)
                self.assertEqual(self.states()[IDS[0]],"closed")
            finally:
                server.shutdown()
                thread.join()


if __name__=="__main__":
    unittest.main()

