"""A private, read-only view of local Codex chat metadata with independent task state."""
from contextlib import closing, ExitStack
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import RLock
from threading import Thread
import secrets
import hmac
import subprocess
import shutil
import http.client
import json
import os
import re
import sqlite3
import sys
import time

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from updates import Updater, VERSION, parts
HOME = Path.home() / ".codex"
custom_home = Path(os.environ.get("CODEX_HOME", "")).expanduser()
if custom_home.is_absolute():
    HOME = custom_home
LOCAL = Path(os.environ.get("LOCALAPPDATA", Path.home()))
STATE = LOCAL / "Calico Active Conversations" / "board.json"
HOST, PORT = "127.0.0.1", 43783
URL = f"http://{HOST}:{PORT}"
ID = re.compile(r"[0-9a-fA-F]{8}(?:-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}")
LOCK = RLock()
# Most approval reviews finish automatically. Only flag one that stays open.
REVIEW_GRACE_MS = 30_000
# A tool waiting without a result may be blocked on a connector permission.
# Neither a pause nor a lack of recorded activity proves that a prompt exists.
WAIT_CHECK_MS = 90_000
QUIET_CHECK_MS = 5 * 60_000


def now_ms():
    return time.time_ns() // 1_000_000


def read_db(path):
    # Read the live WAL as well. Never open a Codex database for writing.
    db = sqlite3.connect(path.as_uri() + "?mode=ro", uri=True, timeout=0.6)
    db.execute("PRAGMA query_only=ON")
    db.row_factory = sqlite3.Row
    return closing(db)


def versioned(home, name):
    files = [(int(p.stem[len(name) + 1:]), p) for p in home.glob(name + "_*.sqlite")
             if p.stem[len(name) + 1:].isdigit()]
    if not files:
        raise FileNotFoundError(name)
    return max(files)[1]


def project_labels(home):
    keys = ("local-projects", "thread-project-assignments", "projectless-thread-ids")
    with read_db(home / ".codex-global-state.sqlite") as db:
        info = {k: json.loads(v) for k, v in db.execute(
            "SELECT key,value FROM settings WHERE scope='global' AND key IN (?,?,?)", keys)}
    projects = info.get(keys[0], {})
    labels = {i: projects.get(ref.get("projectId"), {}).get("name")
              for i, ref in info.get(keys[1], {}).items() if isinstance(ref, dict)}
    labels.update({i: "No project" for i in info.get(keys[2], [])})
    return labels


def has_question(history, key, turn):
    # Codex records async questions as agentMessage items. Only ask SQLite for
    # the presence of a question since the user's last reply, never its text.
    return history.execute("""
        SELECT EXISTS (
            SELECT 1 FROM thread_items
            WHERE thread_id=? AND turn_id=? AND item_type='agentMessage'
              AND rollout_ordinal > coalesce((
                  SELECT max(rollout_ordinal) FROM thread_items
                  WHERE thread_id=? AND item_type='userMessage'
              ), -1)
              AND json_array_length(item_json, '$.questions') > 0
        )""", (key, turn, key)).fetchone()[0]


def pending_review(logs, key, turn, started):
    # The desktop's activeFlags aren't persisted in thread_turns. Look only at
    # recent events for this running turn. Return event metadata, never log text.
    events = logs.execute("""
        WITH recent AS (
            SELECT ts, ts_nanos, id, target, feedback_log_body AS body
            FROM logs WHERE thread_id=? AND ts>=?
                AND target IN ('codex_guardian_v2::async_scorer::approval',
                    'codex_core::tools::parallel','codex_core::session::handlers',
                    'codex_core::stream_events_utils')
            ORDER BY ts DESC, ts_nanos DESC, id DESC LIMIT 128
        )
        SELECT ts, CASE
            WHEN target='codex_core::session::handlers' AND
                (instr(body, 'operation="resolve_elicitation"') OR
                 instr(body, 'operation="exec_approval"') OR
                 instr(body, 'operation="patch_approval"') OR
                 instr(body, 'operation="user_input_answer"')) THEN 'answered'
            WHEN instr(body, ?) = 0 THEN NULL
            WHEN target='codex_guardian_v2::async_scorer::approval'
                AND instr(body, 'reviewing approval') THEN 'review'
            WHEN target='codex_core::tools::parallel'
                AND instr(body, 'tool call completed') THEN 'done'
            WHEN target='codex_core::stream_events_utils'
                AND instr(body, 'tool_name="request_user_input"') THEN 'question'
        END AS event,
        CASE WHEN instr(body, 'call_id="') THEN
            substr(body, instr(body, 'call_id="') + 9,
                   instr(substr(body, instr(body, 'call_id="') + 9), '"') - 1)
        END AS call_id
        FROM recent
        ORDER BY ts DESC, ts_nanos DESC, id DESC
        """, (key, started, "turn_id=" + turn))
    finished = set()
    for stamp, event, call in events:
        if event == "answered":
            break
        if event == "done":
            finished.add(call)
        elif event == "question":
            return "question" if not finished else None
        elif event == "review" and call and call not in finished:
            if now_ms() - stamp * 1000 >= REVIEW_GRACE_MS:
                return "approval"
            finished.add(call)  # Ignore earlier reviews of this same call.
    return None


def last_item_time(history, key, turn, columns):
    # Use indexed turn metadata. Some Codex versions omit one or more clocks.
    clocks = [name for name in ("created_at_ms", "started_at_ms", "completed_at_ms") if name in columns]
    if not clocks:
        return None
    fields = ",".join("max(" + name + ")" for name in clocks)
    row = history.execute("SELECT " + fields + " FROM thread_items WHERE thread_id=? AND turn_id=?",
                          (key, turn)).fetchone()
    return max((v for v in row if isinstance(v, int) and v > 0), default=None)


def check_signal(logs, key, turn, started, item_time, now):
    # Ignore housekeeping (indexing and reads from the UI). Only work on this
    # turn or an explicit answer advances the clock. Do not return any log text.
    event = logs.execute("""
        SELECT ts, target='codex_core::stream_events_utils' AND
                    (instr(feedback_log_body, 'tool_name="wait"') > 0 OR
                     instr(feedback_log_body, 'tool_name="js"') > 0) AS wait_request
        FROM logs
        WHERE thread_id=? AND ts>=? AND (
            (target IN ('codex_core::stream_events_utils','codex_core::tools::parallel',
                        'codex_guardian_v2::async_scorer::approval')
             AND instr(feedback_log_body, ?) > 0)
            OR (target='codex_core::session::handlers' AND
                (instr(feedback_log_body, 'operation="resolve_elicitation"') OR
                 instr(feedback_log_body, 'operation="exec_approval"') OR
                 instr(feedback_log_body, 'operation="patch_approval"') OR
                 instr(feedback_log_body, 'operation="user_input_answer"')))
        ) ORDER BY ts DESC, ts_nanos DESC, id DESC LIMIT 1
        """, (key, started, "turn_id=" + turn)).fetchone() if logs is not None else None
    if not item_time and not event:
        return None
    # A tool completion and the next wait can be recorded in the same second.
    seen = max(started * 1000, item_time or 0, event[0] * 1000 if event else 0)
    if event and event[1] and seen // 1000 == event[0] and now - seen >= WAIT_CHECK_MS:
        return {"reason":"tool", "since":seen}
    if now - seen >= QUIET_CHECK_MS:
        return {"reason":"quiet", "since":seen}
    return None


def waiting_signals(home, history, latest, warnings):
    running = {key: last for key, last in latest.items() if last["status"] == "inProgress"}
    waiting, checks = {}, {}
    if not running:
        return waiting, checks
    try:
        for key, last in running.items():
            if has_question(history, key, last["turn_id"]):
                waiting[key] = "question"
    except sqlite3.Error:
        warnings.append("Question indicators are temporarily unavailable.")
    with ExitStack() as readers:
        try:
            logs = readers.enter_context(read_db(versioned(home, "logs")))
        except (sqlite3.Error, OSError):
            warnings.append("Approval indicators are temporarily unavailable.")
            logs = None
        columns = {r["name"] for r in history.execute("PRAGMA table_info(thread_items)")}
        now = now_ms()
        for key, last in running.items():
            turn, started = last["turn_id"], last["started_at"]
            if key in waiting or not isinstance(turn, str) or not turn:
                continue
            if logs is not None:
                try:
                    signal = pending_review(logs, key, turn, started)
                except sqlite3.Error:
                    warnings.append("Approval indicators are temporarily unavailable.")
                    logs = None
                else:
                    if signal:
                        waiting[key] = signal
                        continue
            if not isinstance(started, int) or now - started * 1000 < WAIT_CHECK_MS:
                continue
            item_time = last_item_time(history, key, turn, columns)
            if item_time and now - item_time < WAIT_CHECK_MS:
                continue
            check = check_signal(logs, key, turn, started, item_time, now)
            if check:
                checks[key] = check
    return waiting, checks


def conversations(home):
    with read_db(versioned(home, "state")) as db:
        rows = db.execute("""
            SELECT t.id, t.name, t.cwd, p.name AS project,
                   coalesce(t.created_at_ms, t.created_at * 1000) AS created,
                   coalesce(nullif(t.recency_at_ms,0), t.recency_at*1000, 0) AS activity
            FROM threads t LEFT JOIN projects p ON p.id=t.project_id
            WHERE t.archived=0 AND t.source IN ('vscode','cli','appServer','app_server')
        """).fetchall()
    warnings = []
    try:
        labels = project_labels(home)
    except (sqlite3.Error, OSError, ValueError, AttributeError, TypeError):
        labels = {}
        warnings.append("Showing folder names while project names are unavailable.")
    latest, waiting, checks = {}, {}, {}
    try:
        with read_db(versioned(home, "thread_history")) as history:
            history.execute("BEGIN")
            has_turn = any(c["name"] == "turn_id" for c in history.execute("PRAGMA table_info(thread_turns)"))
            turn_column = "turn_id" if has_turn else "NULL AS turn_id"
            for row in rows:
                last = history.execute(f"""SELECT status, started_at, {turn_column} FROM thread_turns
                    WHERE thread_id=? ORDER BY rollout_ordinal DESC LIMIT 1""", (row["id"],)).fetchone()
                if last:
                    latest[row["id"]] = last
            if has_turn:
                waiting, checks = waiting_signals(home, history, latest, warnings)
            else:
                warnings.append("Waiting indicators require a newer Codex history format.")
    except (sqlite3.Error, OSError):
        warnings.append("Working indicators are temporarily unavailable.")
    result = []
    for row in rows:
        key = row["id"]
        if not ID.fullmatch(key):
            continue
        name = " ".join((row["name"] or "").split()) or "Untitled conversation"
        cwd = Path(row["cwd"])
        dated = re.fullmatch(r"\d{4}-\d{2}-\d{2}", cwd.parent.name)
        project = row["project"] or labels.get(key) or (None if dated else cwd.name) or "No project"
        last = latest.get(key)
        activity = max(row["activity"], row["created"], ((last["started_at"] or 0) * 1000 if last else 0))
        working = bool(last and last["status"] == "inProgress" and key not in waiting and key not in checks)
        result.append(dict(id=key, name=name, project=project, activity=activity,
                           working=working, waiting=waiting.get(key), check=checks.get(key)))
    return result, warnings


SECTION_ACTIONS = ("create_section", "rename_section", "remove_section", "collapse_section", "reorder_section")


def board_command(data):
    """Use the same limited board operations for the desktop and local browser."""
    action = data["action"]
    if action in SECTION_ACTIONS:
        return dict(action=action, section=data.get("section"), name=data.get("name"),
                    position=data.get("position"), collapsed=data.get("collapsed"))
    if action not in ("open", "close", "add", "move_chat") or not ID.fullmatch(data["id"]):
        raise ValueError("Invalid conversation")
    return dict(action=action, key=data["id"], seen=data.get("activity"), section=data.get("section"))


def edit_sections(state, action, section, name, position, collapsed):
    sections = state.setdefault("sections", [])
    current = next((s for s in sections if s["id"] == section), None)
    if action == "collapse_section":
        if not isinstance(collapsed, bool):
            raise ValueError("Invalid collapse state")
        if section == "":
            state["activeCollapsed"] = collapsed
            return
    if action != "create_section" and current is None:
        raise LookupError("This section is no longer available.")
    if action in ("create_section", "rename_section"):
        name = name.strip() if isinstance(name, str) else ""
        if not name or len(name) > 64 or re.search(r"[\x00-\x1f\x7f-\x9f\ud800-\udfff]", name):
            raise LookupError("Enter a section name between 1 and 64 characters.")
        if name.casefold() == "active" or any(
                s is not current and s["name"].casefold() == name.casefold() for s in sections):
            raise LookupError("That section name is already in use.")
        if current is None:
            sections.append(dict(id=secrets.token_hex(16), name=name, collapsed=False))
        else:
            current["name"] = name
    elif action == "collapse_section":
        current["collapsed"] = collapsed
    elif action == "reorder_section":
        if type(position) is not int or not 0 <= position < len(sections):
            raise LookupError("That section position is no longer available.")
        sections.remove(current)
        sections.insert(position, current)
    elif action == "remove_section":
        sections.remove(current)
        if not sections:
            state.pop("activeCollapsed", None)
        state["placements"] = {key: p for key, p in state.get("placements", {}).items()
                               if p["section"] != section}


class Board:
    def __init__(self, home=HOME, path=STATE):
        self.home, self.path = home, path

    def save(self, state):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        temp = self.path.with_suffix(".tmp")
        with temp.open("w", encoding="utf-8") as file:
            json.dump(state, file, indent=2, sort_keys=True)
            file.flush()
            os.fsync(file.fileno())
        temp.replace(self.path)

    def load(self):
        if self.path.exists():
            state = json.loads(self.path.read_text(encoding="utf-8"))
            if (state.get("version") != 1 or not isinstance(state.get("start"), int)
                    or not isinstance(state.get("changes"), dict)):
                raise ValueError("Invalid board state")
            return state
        start = datetime.now().replace(hour=0, minute=0, second=0, microsecond=0)
        state = dict(version=1, start=int(start.timestamp() * 1000), changes={})
        self.save(state)
        return state

    def snapshot(self, action=None, key=None, seen=None, launch=None, *,
                 section=None, name=None, position=None, collapsed=None):
        with LOCK:
            rows, warnings = conversations(self.home)
            state = self.load()
            changes = state["changes"]
            if action in SECTION_ACTIONS:
                edit_sections(state, action, section, name, position, collapsed)
                self.save(state)
            elif action:
                row = next((r for r in rows if r["id"] == key), None)
                if row is None:
                    raise LookupError("This chat is no longer available.")
                if action == "close" and seen != row["activity"]:
                    raise LookupError("New activity arrived. Review the chat before closing it.")
                if action == "open":
                    (launch or os.startfile)("codex://threads/" + key)
                if action == "close":
                    changes[key] = {"closed": row["activity"], "at": now_ms()}
                elif action in ("move_chat", "add", "open"):
                    mark = changes.get(key, {})
                    adding = (row["activity"] <= mark.get("closed", -1)
                              or (not mark and row["activity"] < state["start"]))
                    if action == "move_chat":
                        if seen != row["activity"]:
                            raise LookupError("New activity arrived. Review the chat before moving it.")
                        if section != "" and not any(s["id"] == section for s in state.get("sections", [])):
                            raise LookupError("This section is no longer available.")
                        if section:
                            state.setdefault("placements", {})[key] = dict(section=section, activity=seen)
                        else:
                            state.get("placements", {}).pop(key, None)
                    elif not adding:
                        action = None
                    if adding:
                        changes[key] = {"added": now_ms()}
                else:
                    raise ValueError("Unknown action")
                if action:
                    self.save(state)
            sections = state.get("sections", [])
            section_ids = {s["id"] for s in sections}
            for row in rows:
                mark = changes.get(row["id"], {})
                if row["activity"] <= mark.get("closed", -1):
                    row["state"] = "closed"
                elif row["activity"] >= state["start"] or mark:
                    row["state"] = "active"
                else:
                    row["state"] = "older"
                row["order"] = (mark["at"] if row["state"] == "closed"
                                else max(row["activity"], mark.get("added", 0)))
                placement = state.get("placements", {}).get(row["id"])
                # A placement outlives any turn, including a reactivation after close.
                # Keep reading v1.2.0 assignments even when their timestamp is older.
                if placement and placement["section"] in section_ids:
                    row["section"] = placement["section"]
            return {"rows": rows, "warnings": warnings, "sections": sections,
                    "activeCollapsed": state.get("activeCollapsed", False)}


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def setup(self):
        self.request.settimeout(5)
        super().setup()

    def reply(self, data, code=200, mime="application/json"):
        if not isinstance(data, bytes):
            data = json.dumps(data).encode()
        self.send_response(code)
        self.send_header("Content-Type", mime + "; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Cross-Origin-Resource-Policy", "same-origin")
        self.send_header("Content-Security-Policy",
                         "default-src 'self'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'; form-action 'none'")
        self.end_headers()
        self.wfile.write(data)

    def allowed(self):
        origin = "http://%s:%d" % self.server.server_address
        return (self.headers.get("Host") == origin[7:] and self.headers.get("Origin", origin) == origin
                and self.headers.get("Sec-Fetch-Site", "same-origin") in ("none", "same-origin"))

    def api(self, **args):
        try:
            result = self.server.board.snapshot(**args)
            result["updates"] = self.server.updater.status()
        except LookupError as exc:
            self.reply({"error": str(exc)}, 409)
        except (OSError, sqlite3.Error, ValueError, AttributeError, TypeError):
            self.reply({"error": "Couldn’t open the chat or read the local board. Try refreshing."}, 503)
        else:
            self.reply(result)

    def do_GET(self):
        assets = {"/": ("index.html", "text/html"), "/style.css": ("style.css", "text/css"),
                  "/notepad.js": ("notepad.js", "text/javascript"),
                  "/board.js": ("board.js", "text/javascript"), "/mark.svg": ("mark.svg", "image/svg+xml")}
        if not self.allowed() and not (self.path == "/" and self.headers.get("Host") == "%s:%d" % self.server.server_address):
            self.reply({}, 403)
        elif self.path in assets:
            name, mime = assets[self.path]
            self.reply((HERE / name).read_bytes(), mime=mime)
        elif self.path == "/health":
            challenge = self.headers.get("X-Challenge","").encode("ascii","ignore")
            self.reply({"proof": hmac.digest(self.server.secret.encode(), challenge, "sha256").hex()})
        elif self.path == "/api/board" and self.authorized():
            self.api()
        else:
            self.reply({}, 404)

    def authorized(self):
        supplied = self.headers.get("X-Board","")
        return supplied.isascii() and hmac.compare_digest(supplied,self.server.secret)

    def do_POST(self):
        if (not self.allowed() or not self.authorized() or
                self.headers.get("Content-Type") != "application/json" or self.path != "/api/board"):
            return self.reply({}, 403)
        try:
            size = int(self.headers.get("Content-Length", "0"))
            if not 0 < size <= 2048:
                raise ValueError
            data = json.loads(self.rfile.read(size))
            if data["action"] in ("enable","disable","check","install"):
                try:
                    self.server.updater.request(data["action"])
                except OSError:
                    return self.reply({"error":"Could not save update preference."},503)
                return self.api()
            args = board_command(data)
        except (KeyError, TypeError, ValueError):
            return self.reply({}, 400)
        self.api(**args)


class Server(ThreadingHTTPServer):
    allow_reuse_address = False
    daemon_threads = True


def redirect_version():
    """An installed upgrade switches the marker only after its self-test passes."""
    if HERE.name != "app-" + VERSION:
        return None
    marker = HERE.parent / "current.txt"
    try:
        version = marker.read_text(encoding="ascii").strip()
        if version == "remove":
            return False
        if parts(version)>parts(VERSION):
            target = HERE.parent / ("app-"+version)
            if (target/"board.py").is_file() and (target/"pythonw.exe").is_file():
                return target
    except (OSError, ValueError):
        pass
    return None


def migrate():
    STATE.parent.mkdir(parents=True, exist_ok=True)
    old = LOCAL / "Codex Conversation Board" / "board.json"
    if not STATE.exists() and old.is_file():
        try:
            prior = Board(path=old).load()
            Board().save(prior)
        except (OSError,ValueError,AttributeError):
            pass


def session_key():
    path=STATE.parent/"session.key"
    try:
        with path.open("x", encoding="ascii") as stream:
            stream.write(secrets.token_urlsafe(32))
    except FileExistsError:
        pass
    key=path.read_text(encoding="ascii").strip()
    if not re.fullmatch("[A-Za-z0-9_-]{43}",key):
        raise ValueError("Cannot read the board session key.")
    return key


def desktop_reply(board, updater, cmd):
    """One request over the private child process pipes. Never accept paths or URLs."""
    action = cmd.get("action")
    args = {}
    if action in ("enable", "disable", "check", "install"):
        updater.request(action)
    elif action not in ("poll", "status"):
        args = board_command(cmd)
    result = board.snapshot(**args)
    active = [r for r in result["rows"] if r["state"] == "active"]
    result["pending"] = [r["id"] + "/" + r["waiting"] for r in active if r["waiting"]]
    result["pending"].extend(r["id"] + "/check" for r in active if r["check"])
    result["running"] = sum(r["working"] for r in active)
    result["updates"] = updater.status()
    if action == "status":
        del result["rows"]
        del result["sections"]
        del result["activeCollapsed"]
    return result


def desktop():
    migrate()
    board = Board()
    updater = Updater(STATE.parent)
    for line in sys.stdin:
        try:
            if len(line) > 2048:
                raise ValueError("Bad request")
            command=json.loads(line)
            if command.get("action") in ("poll","status"):
                updater.request()
            result = desktop_reply(board, updater, command)
        except LookupError as exc:
            result = {"error": str(exc) if type(exc) is LookupError else "Refresh and try again."}
        except (OSError, sqlite3.Error, ValueError, AttributeError, TypeError):
            result = {"error": "Could not read the local board. Check Codex and try again."}
        result["updating"] = updater.status()["busy"]
        print(json.dumps(result, ensure_ascii=True, separators=(",", ":")), flush=True)


def run():
    show = "--serve" not in sys.argv
    migrate()
    key = session_key()
    url = URL + "/#" + key
    try:
        server = Server((HOST, PORT), Handler)
    except OSError:
        nonce = secrets.token_hex(24)
        conn = http.client.HTTPConnection(HOST, PORT, timeout=3)
        try:
            conn.request("GET", "/health",headers={"X-Challenge":nonce})
            expected=hmac.digest(key.encode(),nonce.encode(),"sha256").hex()
            if json.loads(conn.getresponse().read(256)).get("proof") != expected:
                raise RuntimeError("Another application is using the local board port.")
        finally:
            conn.close()
        if show:
            os.startfile(url)
        return
    with server:
        server.secret=key
        server.board=Board()
        server.board.load()
        server.updater=Updater(STATE.parent)
        worker=Thread(target=server.serve_forever,kwargs={"poll_interval":0.1},daemon=True)
        worker.start()
        if show:
            os.startfile(url)
        next_check=0
        while True:
            target=redirect_version()
            if target is not None and (not target or not server.updater.status()["busy"]):
                break
            if time.monotonic()>=next_check:
                server.updater.request()
                next_check=time.monotonic()+1
            time.sleep(0.4)
        server.shutdown()
    if target:
        subprocess.Popen([str(target/"pythonw.exe"), "-I","-B",str(target/"board.py"),"--serve"],
                         cwd=target,creationflags=subprocess.CREATE_NO_WINDOW)


if __name__ == "__main__":
    if "--self-test" in sys.argv:
        import ssl
        parts(VERSION)
        ssl.create_default_context()
        with closing(sqlite3.connect(":memory:")) as db:
            db.execute("SELECT 1")
        sys.exit(0 if all((HERE / f).is_file() for f in
            ("index.html","board.js","style.css","mark.svg","VerifyRelease.exe","pythonw.exe")) else 1)
    if "--desktop" in sys.argv:
        desktop()
        sys.exit(0)
    try:
        # 1.0.x shortcuts and the previous updater start board.py, sometimes
        # with --serve. Hand either invocation to the new single-instance app.
        host = HERE / "CalicoActiveConversations.exe"
        if host.is_file():
            subprocess.Popen([str(host)], cwd=HERE, creationflags=subprocess.CREATE_NO_WINDOW)
        else:
            run()
    except Exception as exc:
        if os.name == "nt" and "--serve" not in sys.argv:
            import ctypes
            ctypes.windll.user32.MessageBoxW(0,"Could not start the board.\n"+str(exc),
                                           "Calico Active Conversations",16)
        raise
