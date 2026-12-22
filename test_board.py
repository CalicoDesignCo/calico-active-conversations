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
            db.execute("CREATE TABLE thread_turns(thread_id,rollout_ordinal,status,started_at,turn_id)")
            db.execute("CREATE TABLE thread_items(thread_id,turn_id,rollout_ordinal,item_type,item_json)")
            db.execute("INSERT INTO thread_turns VALUES (?,?,?,?,?)", (IDS[0],1,"inProgress",self.now//1000-120,IDS[6]))
            db.commit()
        with closing(sqlite3.connect(self.home / "logs_2.sqlite")) as db:
            db.execute("CREATE TABLE logs(id INTEGER PRIMARY KEY,thread_id,ts,ts_nanos,target,feedback_log_body)")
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

    def event(self, age, target, message, turn=6, thread=0):
        self.write("INSERT INTO logs VALUES (NULL,?,?,?,?,?)",
                   (IDS[thread],self.now//1000-age,0,target,"turn_id="+IDS[turn]+" "+message),
                   "logs_2.sqlite")

    def check_signal(self, waiting=None, working=True):
        snapshot = self.board.snapshot()
        self.assertFalse(snapshot["warnings"])
        row = next(r for r in snapshot["rows"] if r["id"] == IDS[0])
        self.assertEqual((row["waiting"], row["working"]), (waiting, working))
        self.assertNotIn("private fixture", json.dumps(snapshot))
        self.assertNotIn("private fixture", self.state.read_text())

    def test_pending_approval_and_resume(self):
        self.event(75, "codex_guardian_v2::async_scorer::approval",
                   'tool.call_id="call_A" reviewing approval reason=Policy private fixture')
        self.event(74, "codex_core::history_item_count", "history_items=8")
        self.event(73, "codex_core::tools::parallel", 'call_id="call_B" tool call completed')
        self.check_signal("approval", False)
        self.event(72, "codex_core::session::handlers", 'operation="resolve_elicitation"')
        self.check_signal()

    def test_desktop_status_and_tasks(self):
        from updates import Updater
        updater = Updater(self.state.parent)
        call = lambda action, **extra: board.desktop_reply(self.board, updater, dict(action=action, **extra))
        self.assertEqual(call("status")["running"], 1)
        self.event(74, "codex_guardian_v2::async_scorer::approval",
                   'tool.call_id="call_A" reviewing approval private fixture')
        status = call("status")
        self.assertNotIn("rows", status)
        self.assertNotIn("private fixture", json.dumps(status))
        self.assertEqual(status["pending"], [IDS[0]+"/approval"])
        self.assertEqual(call("close", id=IDS[0], activity=self.now)["pending"], [])
        self.assertEqual(call("add", id=IDS[0])["pending"], status["pending"])
        self.assertRaises(ValueError, call, "open", id="file:///wrong")
        self.assertRaises(ValueError, call, "launch")
        self.event(2, "codex_core::session::handlers", 'operation="resolve_elicitation"')
        self.assertEqual(call("poll")["pending"], [])

    def test_review_grace_completion_and_scope(self):
        review = "codex_guardian_v2::async_scorer::approval"
        marker = 'call_id="call_A" reviewing approval'
        self.event(80, review, marker, turn=7)
        self.event(65, review, marker, thread=1)
        self.event(64, "unrelated", marker)
        self.check_signal()
        self.event(60, review, marker)
        self.event(60, "codex_core::tools::parallel", 'call_id="call_A" tool call completed')
        self.event(1, review, 'call_id="call_C" reviewing approval')
        self.check_signal()

    def test_async_question_and_reply(self):
        def item(n, kind, data):
            self.write("INSERT INTO thread_items VALUES (?,?,?,?,?)",
                       (IDS[0], IDS[6], n, kind, json.dumps(data)), "thread_history_1.sqlite")
        item(1, "agentMessage", {"questions":None})
        self.check_signal()
        item(2, "agentMessage", {"questions":[{"question":"private fixture"}]})
        item(3, "agentMessage", {"questions":[]})
        self.check_signal("question", False)
        item(4, "userMessage", {})
        self.check_signal()

    def test_blocking_input_and_turn_end(self):
        self.event(5, "codex_core::stream_events_utils", 'tool_name="request_user_input_async"')
        self.check_signal()
        self.event(3, "codex_core::stream_events_utils", 'tool_name="request_user_input"')
        self.check_signal("question", False)
        self.event(2, "codex_core::tools::parallel", 'call_id="call_X" tool call completed')
        self.check_signal()
        self.event(1, "codex_core::stream_events_utils", 'tool_name="request_user_input"')
        self.write("UPDATE thread_turns SET status='completed'", (), "thread_history_1.sqlite")
        self.check_signal(None, False)

    def status_row(self):
        return next(r for r in self.board.snapshot()["rows"] if r["id"]==IDS[0])

    def test_connector_wait_and_reply(self):
        # The host can block on a connector without logging a guardian review.
        self.event(105, "codex_core::stream_events_utils", 'tool_name="wait"')
        self.event(1, "codex_core::history_item_count", "background indexing")
        self.event(2, "codex_core::tools::parallel", 'call_id="other" tool call completed',turn=7)
        row=self.status_row()
        self.assertEqual(row["check"]["reason"],"tool")
        self.assertIsNone(row["waiting"])
        self.assertFalse(row["working"])
        up=board.Updater(self.state.parent)
        self.assertEqual(board.desktop_reply(self.board,up,{"action":"status"})["pending"],[IDS[0]+"/check"])
        self.assertEqual(board.desktop_reply(self.board,up,dict(action="close",id=IDS[0],activity=self.now))["pending"],[])
        self.event(1, "codex_core::session::handlers", 'operation="resolve_elicitation"')
        self.assertIsNone(self.status_row()["check"])
        self.assertTrue(self.status_row()["working"])

    def test_wait_threshold_progress_and_completion(self):
        self.event(80, "codex_core::stream_events_utils", 'tool_name="wait"')
        self.assertIsNone(self.status_row()["check"])
        self.event(5, "codex_core::tools::parallel", 'call_id="c" tool call completed')
        self.assertIsNone(self.status_row()["check"])
        self.write("UPDATE thread_turns SET status='completed'", (), "thread_history_1.sqlite")
        row=self.status_row()
        self.assertFalse(row["working"] or row["waiting"] or row["check"])

    def test_computer_action_without_review(self):
        self.event(105,"codex_core::stream_events_utils",'tool_name="js"')
        self.event(100,"codex_guardian_v2::async_scorer::classification","Guardian classification result")
        self.assertEqual(self.status_row()["check"]["reason"],"tool")
        self.event(1,"codex_core::tools::parallel",'call_id="c" tool call completed')
        self.assertIsNone(self.status_row()["check"])

    def test_new_turn_does_not_inherit_quiet_alert(self):
        self.event(114,"codex_core::stream_events_utils",'tool_name="wait"')
        self.assertTrue(self.status_row()["check"])
        self.write("INSERT INTO thread_turns VALUES(?,?,?,?,?)",
                   (IDS[0],2,"inProgress",self.now//1000,IDS[7]),"thread_history_1.sqlite")
        self.assertIsNone(self.status_row()["check"])

    def test_idle_degrades_to_metadata_and_recovers(self):
        h="thread_history_1.sqlite"
        self.write("ALTER TABLE thread_items ADD COLUMN created_at_ms INTEGER",(),h)
        self.write("ALTER TABLE thread_items ADD COLUMN completed_at_ms INTEGER",(),h)
        self.write("UPDATE thread_turns SET started_at=?",(self.now//1000-1000,),h)
        self.write("INSERT INTO thread_items VALUES(?,?,?,?,?,?,?)",
                   (IDS[0],IDS[6],1,"mcpToolCall","{}",self.now-500000,self.now-301000),h)
        self.write("DROP TABLE logs",(),"logs_2.sqlite")
        self.assertEqual(self.status_row()["check"]["reason"],"quiet")
        self.write("UPDATE thread_items SET completed_at_ms=?",(self.now-1000,),h)
        row=self.status_row()
        self.assertIsNone(row["check"])
        self.assertTrue(row["working"])

    def test_wait_with_recent_item_is_not_idle(self):
        h="thread_history_1.sqlite"
        self.event(114, "codex_core::stream_events_utils", 'tool_name="wait"')
        self.write("ALTER TABLE thread_items ADD COLUMN created_at_ms INTEGER",(),h)
        self.write("INSERT INTO thread_items VALUES(?,?,?,?,?,?)",
                   (IDS[0],IDS[6],1,"mcpToolCall","{}",self.now-2000),h)
        self.assertIsNone(self.status_row()["check"])

    def test_review_survives_unrelated_noise_and_outranks_check(self):
        self.event(116, "codex_guardian_v2::async_scorer::approval",'call_id="abc" reviewing approval')
        self.event(100, "codex_core::stream_events_utils", 'tool_name="wait"')
        with closing(sqlite3.connect(self.home/"logs_2.sqlite")) as db:
            db.executemany("INSERT INTO logs VALUES (NULL,?,?,?,?,?)",
                           [(IDS[0],self.now//1000-80,i,"indexer","background") for i in range(140)])
            db.commit()
        row=self.status_row()
        self.assertEqual(row["waiting"],"approval")
        self.assertIsNone(row["check"])

    def test_missing_optional_sources(self):
        self.write("DROP TABLE logs", (), "logs_2.sqlite")
        result = self.board.snapshot()
        self.assertTrue(result["rows"][0]["working"])
        self.assertTrue(any("Approval" in msg for msg in result["warnings"]))
        self.write("ALTER TABLE thread_turns DROP COLUMN turn_id", (), "thread_history_1.sqlite")
        result = self.board.snapshot()
        self.assertTrue(result["rows"][0]["working"])
        self.assertTrue(any("Waiting" in msg for msg in result["warnings"]))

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

    def section_call(self, action, **extra):
        return board.desktop_reply(self.board, board.Updater(self.state.parent),
                                   dict(action=action, **extra))

    def create_section(self, name="Later"):
        return self.section_call("create_section", name=name)["sections"][-1]["id"]

    def test_local_sections_upgrade_and_restart(self):
        self.board.snapshot("close", IDS[0], self.now)
        original = self.board.load()
        self.assertNotIn("sections", original)
        one = self.create_section(" Keep handy ")
        two = self.create_section("Think about it")
        self.section_call("rename_section", section=two, name="For later ✨")
        self.section_call("collapse_section", section=two, collapsed=True)
        self.section_call("collapse_section", section="", collapsed=True)
        self.section_call("reorder_section", section=two, position=0)
        self.board = board.Board(self.home, self.state)
        data = self.board.snapshot()
        self.assertEqual(data["sections"], [
            dict(id=two, name="For later ✨", collapsed=True),
            dict(id=one, name="Keep handy", collapsed=False)])
        self.assertTrue(data["activeCollapsed"])
        self.assertEqual(self.states(), {IDS[0]:"closed", IDS[1]:"older"})
        self.assertEqual(self.board.load()["changes"], original["changes"])
        self.assertEqual(self.board.load()["start"], original["start"])
        self.assertNotIn("sections", self.section_call("status"))

    def test_placement_and_safe_section_removal(self):
        one = self.create_section()
        two = self.create_section("Soon")
        self.section_call("move_chat", id=IDS[0], section=one, activity=self.now)
        self.board = board.Board(self.home, self.state)
        self.assertEqual(self.status_row()["section"], one)
        self.board.snapshot("open", IDS[0], launch=lambda _: None)
        self.assertEqual(self.status_row()["section"], one)
        self.section_call("move_chat", id=IDS[0], section=two, activity=self.now)
        self.section_call("move_chat", id=IDS[1], section=one, activity=self.old)
        self.section_call("remove_section", section=one)
        self.assertEqual(self.status_row()["section"], two)
        self.assertEqual(self.states()[IDS[1]], "active")
        self.section_call("move_chat", id=IDS[0], section="", activity=self.now)
        self.assertNotIn("section", self.status_row())
        self.section_call("move_chat", id=IDS[0], section=two, activity=self.now)
        self.section_call("remove_section", section=two)
        self.assertFalse(self.board.load()["placements"])
        self.assertEqual(self.states(), {IDS[0]:"active", IDS[1]:"active"})
        self.assertNotIn("Chat 0", self.state.read_text())
        with closing(sqlite3.connect(self.home / "state_5.sqlite")) as db:
            self.assertEqual(db.execute("SELECT id,name,archived FROM threads WHERE id=?",
                                        (IDS[0],)).fetchone(), (IDS[0], "Chat 0", 0))

    def test_section_activity_and_notifications(self):
        one = self.create_section()
        self.section_call("move_chat", id=IDS[0], section=one, activity=self.now)
        self.section_call("collapse_section", section=one, collapsed=True)
        self.assertEqual(self.section_call("status")["running"], 1)
        self.event(74, "codex_guardian_v2::async_scorer::approval", 'tool.call_id="call" reviewing approval')
        self.assertEqual(self.section_call("status")["pending"], [IDS[0]+"/approval"])
        self.write("UPDATE threads SET updated_at=?,name=? WHERE id=?", (self.now+2000,"Rename",IDS[0]))
        self.assertEqual(self.status_row()["section"], one)
        self.write("UPDATE threads SET recency_at_ms=? WHERE id=?", (self.now+5000, IDS[0]))
        self.assertEqual(self.status_row()["section"], one)
        self.assertEqual(self.section_call("status")["pending"], [IDS[0]+"/approval"])
        with self.assertRaises(LookupError):
            self.section_call("move_chat", id=IDS[0], section=one, activity=self.now)
        self.board.snapshot("close", IDS[0], self.now+5000)
        self.assertEqual(self.section_call("status")["pending"], [])
        self.section_call("remove_section", section=one)
        self.assertEqual(self.states()[IDS[0]], "closed")
        self.write("UPDATE thread_turns SET started_at=?", (self.now//1000+10,), "thread_history_1.sqlite")
        self.assertEqual(self.states()[IDS[0]], "active")
        self.assertNotIn("section", self.status_row())

    def test_reactivate_in_saved_section_after_restart(self):
        section = self.create_section()
        self.section_call("move_chat", id=IDS[0], section=section, activity=self.now)
        self.section_call("collapse_section", section=section, collapsed=True)
        self.board.snapshot("close", IDS[0], self.now)
        self.assertEqual(self.states()[IDS[0]], "closed")
        self.assertEqual(self.section_call("status")["running"], 0)
        original = self.state.read_bytes()
        self.board = board.Board(self.home, self.state)
        self.write("UPDATE thread_turns SET started_at=?", (self.now//1000+10,), "thread_history_1.sqlite")
        row = self.status_row()
        self.assertEqual((row["state"], row["section"], row["working"]), ("active", section, True))
        self.assertTrue(self.board.snapshot()["sections"][0]["collapsed"])
        self.assertEqual(self.section_call("status")["running"], 1)
        self.assertEqual(self.state.read_bytes(), original)
        self.board.snapshot("close", IDS[0], row["activity"])
        self.write("UPDATE threads SET recency_at_ms=? WHERE id=?", (self.now+20000, IDS[0]))
        self.assertEqual(self.states()[IDS[0]], "active")
        self.assertEqual(self.status_row()["section"], section)

    def test_manual_reopen_and_change_destination(self):
        one = self.create_section()
        two = self.create_section("Important")
        self.section_call("move_chat", id=IDS[0], section=one, activity=self.now)
        for action in ("add", "open"):
            self.board.snapshot("close", IDS[0], self.now)
            self.board.snapshot(action, IDS[0], self.now, launch=lambda _: None)
            self.assertEqual(self.states()[IDS[0]], "active")
            self.assertEqual(self.status_row()["section"], one)
        self.board.snapshot("close", IDS[0], self.now)
        self.section_call("move_chat", id=IDS[0], section=two, activity=self.now)
        self.write("UPDATE threads SET recency_at_ms=? WHERE id=?", (self.now+5000, IDS[0]))
        self.assertEqual(self.status_row()["section"], two)
        self.section_call("move_chat", id=IDS[0], section="", activity=self.now+5000)
        self.write("UPDATE threads SET recency_at_ms=? WHERE id=?", (self.now+9000, IDS[0]))
        self.assertNotIn("section", self.status_row())

    def test_existing_120_placement_outlives_timestamp(self):
        section = self.create_section()
        state = self.board.load()
        state["placements"] = {IDS[0]: dict(section=section, activity=self.old)}
        self.board.save(state)
        original = self.state.read_bytes()
        self.assertEqual(self.status_row()["section"], section)
        self.assertEqual(self.state.read_bytes(), original)

    def test_section_validation(self):
        one = self.create_section()
        saved = self.state.read_bytes()
        for name in ["", "   ", "x"*65, " active ", "LATER", "a\nb", None, 3]:
            with self.assertRaises(LookupError):
                self.create_section(name)
        for action, args in [
                ("remove_section", dict(section="")),
                ("reorder_section", dict(section=one, position=-1)),
                ("reorder_section", dict(section=one, position=1)),
                ("collapse_section", dict(section=one, collapsed="false")),
                ("move_chat", dict(section="missing", id=IDS[0], activity=self.now)),
                ("move_chat", dict(section=one, id=IDS[2], activity=self.now))]:
            with self.assertRaises((LookupError, ValueError)):
                self.section_call(action, **args)
        self.assertEqual(saved, self.state.read_bytes())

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
