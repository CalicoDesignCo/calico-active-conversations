"""Signed, stable Windows releases from one public GitHub project."""
import hashlib
import hmac
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile
import threading
import time
from urllib.parse import urlsplit
from urllib.request import Request, HTTPRedirectHandler, build_opener

HERE = Path(__file__).resolve().parent
VERSION = (HERE / "VERSION").read_text(encoding="ascii").strip()
REPO = "CalicoDesignCo/calico-active-conversations"
API = "https://api.github.com/repos/" + REPO + "/releases/latest"
FILE = "CalicoActiveConversations-Setup.exe"
MAX_SETUP = 64 * 1024 * 1024
DAY = 86400


def parts(version):
    if not re.fullmatch(r"(?:0|[1-9]\d{0,4})\.(?:0|[1-9]\d{0,4})\.(?:0|[1-9]\d{0,4})", version, re.ASCII):
        raise ValueError("Invalid release version")
    nums = tuple(map(int,version.split(".")))
    if max(nums)>65535:
        raise ValueError("Version out of range")
    return nums


def select(release, installed):
    if release.get("draft") is not False or release.get("prerelease") is not False:
        return None
    tag = release["tag_name"]
    if not tag.startswith("v"):
        raise ValueError("Missing v prefix")
    version = tag[1:]
    if parts(version) <= parts(installed):
        return None
    prefix = "https://github.com/" + REPO + "/releases/download/" + tag + "/"
    selected = []
    for name, limit in [(FILE, MAX_SETUP), (FILE + ".sig", 1024)]:
        hits = [a for a in release["assets"] if a["name"] == name]
        if len(hits) != 1:
            raise ValueError("Missing or duplicate release asset")
        asset = hits[0]
        if (asset.get("state") != "uploaded" or not 0 < asset["size"] <= limit
                or asset["browser_download_url"] != prefix + name):
            raise ValueError("Unexpected asset")
        selected.append(asset)
    return version, selected


class GitHubRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        u = urlsplit(newurl)
        if u.scheme != "https" or u.netloc not in (
                "github.com", "api.github.com", "release-assets.githubusercontent.com",
                "objects.githubusercontent.com", "github-releases.githubusercontent.com"):
            raise ValueError("Unexpected release host")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def fetch(url, limit):
    request = Request(url, headers={"User-Agent":"CalicoActiveConversations/" + VERSION,
                                    "Accept":"application/vnd.github+json" if url == API else "application/octet-stream"})
    deadline = time.monotonic()+90
    with build_opener(GitHubRedirect()).open(request, timeout=18) as response:
        if response.status != 200 or int(response.headers.get("Content-Length", 0)) > limit:
            raise ValueError("Invalid response")
        data = bytearray()
        while len(data) <= limit:
            if time.monotonic()>deadline:
                raise TimeoutError
            chunk = response.read(min(65536, limit+1-len(data)))
            if not chunk:
                return bytes(data)
            data.extend(chunk)
        raise ValueError("Release asset too large")


def verify(version, setup, signature):
    subprocess.run([str(HERE/"VerifyRelease.exe"), version, str(setup), str(signature)],
                   check=True, timeout=30, creationflags=subprocess.CREATE_NO_WINDOW)


def install(setup):
    subprocess.run([str(setup), "/S", "/UPDATE"], cwd=str(setup.parent),
                   timeout=240, check=True, creationflags=subprocess.CREATE_NO_WINDOW)


def upgrade(current, directory, get=fetch, apply=install):
    found = select(json.loads(get(API, 1024*1024)), current)
    if not found:
        return None
    version, assets = found
    with tempfile.TemporaryDirectory(dir=directory, prefix="release-", ignore_cleanup_errors=True) as tmp:
        for asset in assets:
            data = get(asset["browser_download_url"], asset["size"])
            if len(data) != asset["size"]:
                raise ValueError("Truncated asset")
            digest = asset.get("digest")
            if digest and not hmac.compare_digest("sha256:"+hashlib.sha256(data).hexdigest(), digest):
                raise ValueError("Release digest mismatch")
            (Path(tmp)/asset["name"]).write_bytes(data)
        setup = Path(tmp)/FILE
        verify(version, setup, Path(tmp)/(FILE+".sig"))
        apply(setup)
        return version


class Updater:
    def __init__(self, folder):
        self.dir = folder
        self.file = folder/"updates.json"
        self.lock = threading.RLock()
        self.busy = False
        try:
            pref = json.loads(self.file.read_text(encoding="utf-8"))
            self.enabled = pref.get("enabled") is True
            self.checked = min(float(pref["checked"]),time.time())
            self.message = str(pref.get("message", ""))[:130]
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            self.enabled, self.checked, self.message = True, 0, ""
        if not self.message:
            self.message = "No update check yet."

    def save(self):
        self.dir.mkdir(parents=True, exist_ok=True)
        tmp = self.file.with_suffix(".tmp")
        tmp.write_text(json.dumps(dict(enabled=self.enabled, checked=int(self.checked),
                                       message=self.message)), encoding="utf-8")
        os.replace(tmp,self.file)

    def status(self):
        with self.lock:
            return dict(version=VERSION, automatic=self.enabled, busy=self.busy,
                        message="Checking GitHub…" if self.busy else self.message, checked=int(self.checked))

    def request(self, action="scheduled"):
        with self.lock:
            if action in ("enable","disable"):
                self.enabled = action=="enable"
                self.save()
            if self.busy or (action!="check" and (not self.enabled or time.time()-self.checked < DAY)):
                return self.status()
            self.busy=True
            threading.Thread(target=self.worker,args=(action=="check",),daemon=True).start()
            return self.status()

    def worker(self, manual):
        def apply(path):
            with self.lock:
                if not manual and not self.enabled:
                    raise RuntimeError("Automatic updates disabled")
                self.checked = time.time()
                self.message = "Restarting to complete the update…"
                self.save()
            install(path)

        try:
            self.dir.mkdir(parents=True,exist_ok=True)
            version=upgrade(VERSION,self.dir,apply=apply)
            message = "Version " + version + " installed." if version else "You’re up to date."
        except Exception:
            message = "Update unavailable. Your current version is still usable."
        with self.lock:
            self.message, self.checked, self.busy = message, time.time(), False
            try:
                self.save()
            except OSError:
                pass

