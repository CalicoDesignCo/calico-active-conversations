"""A private, read-only view of local Codex chat metadata with independent task state."""
from contextlib import closing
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
    latest = {}
    try:
        with read_db(versioned(home, "thread_history")) as history:
            history.execute("BEGIN")
            for row in rows:
                # One indexed lookup per chat, no chat messages, prompts or tool data.
                last = history.execute("""SELECT status, started_at FROM thread_turns
                    WHERE thread_id=? ORDER BY rollout_ordinal DESC LIMIT 1""", (row["id"],)).fetchone()
                if last:
                    latest[row["id"]] = last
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
        working = bool(last and last["status"] == "inProgress")
        result.append(dict(id=key, name=name, project=project, activity=activity, working=working))
    return result, warnings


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

    def snapshot(self, action=None, key=None, seen=None, launch=None):
        with LOCK:
            rows, warnings = conversations(self.home)
            state = self.load()
            changes = state["changes"]
            if action:
                row = next((r for r in rows if r["id"] == key), None)
                if row is None:
                    raise LookupError("This chat is no longer available.")
                if action == "close" and seen != row["activity"]:
                    raise LookupError("New activity arrived. Review the chat before closing it.")
                if action == "open":
                    (launch or os.startfile)("codex://threads/" + key)
                if action == "close":
                    changes[key] = {"closed": row["activity"], "at": now_ms()}
                elif action in ("add", "open"):
                    mark = changes.get(key, {})
                    if row["activity"] <= mark.get("closed", -1) or (not mark and row["activity"] < state["start"]):
                        changes[key] = {"added": now_ms()}
                    else:
                        action = None
                else:
                    raise ValueError("Unknown action")
                if action:
                    self.save(state)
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
            return {"rows": rows, "warnings": warnings}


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
            if not 0 < size <= 512:
                raise ValueError
            data = json.loads(self.rfile.read(size))
            if data["action"] in ("enable","disable","check"):
                try:
                    self.server.updater.request(data["action"])
                except OSError:
                    return self.reply({"error":"Could not save update preference."},503)
                return self.api()
            if data["action"] not in ("close", "add", "open") or not ID.fullmatch(data["id"]):
                raise ValueError
        except (KeyError, TypeError, ValueError):
            return self.reply({}, 400)
        self.api(action=data["action"], key=data["id"], seen=data.get("activity"))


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
                next_check=time.monotonic()+1800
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
    try:
        run()
    except Exception as exc:
        if os.name == "nt" and "--serve" not in sys.argv:
            import ctypes
            ctypes.windll.user32.MessageBoxW(0,"Could not start the board.\n"+str(exc),
                                           "Calico Active Conversations",16)
        raise


