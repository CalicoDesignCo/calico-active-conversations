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
NOTICE_SECONDS = 60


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


def discover(current, get=None):
    return select(json.loads((get or fetch)(API, 1024*1024)), current)


def upgrade(current, directory, get=fetch, apply=install):
    found = discover(current,get)
    return apply_release(found,directory,get,apply) if found else None


def apply_release(found,directory,get,apply):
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
    """Discover releases separately from the verified installation step."""
    def __init__(self, folder):
        self.dir = folder
        self.file = folder/"updates.json"
        self.lock = threading.RLock()
        self.busy = False
        self.installing = False
        self.available = ""
        self.install_at = 0
        self.enabled, self.checked, self.message = True, 0, ""
        try:
            pref = json.loads(self.file.read_text(encoding="utf-8"))
            self.enabled = pref.get("enabled") is True
            self.checked = min(float(pref["checked"]), time.time())
            self.message = str(pref.get("message", ""))[:130]
            candidate = pref.get("available")
            if candidate and parts(candidate) > parts(VERSION):
                self.available = candidate
                if self.enabled:
                    self.install_at = min(float(pref.get("installAt", 0)), time.time()+NOTICE_SECONDS)
            elif candidate or self.message.startswith("Version ") or self.message.startswith("Restarting"):
                self.message = "Version "+VERSION+" installed."
        except (OSError, ValueError, TypeError, AttributeError, KeyError):
            pass
        if not self.message:
            self.message = "No update check yet."

    def save(self):
        self.dir.mkdir(parents=True,exist_ok=True)
        tmp=self.file.with_suffix(".tmp")
        tmp.write_text(json.dumps(dict(enabled=self.enabled, checked=int(self.checked),
                                       message=self.message, available=self.available,
                                       installAt=self.install_at)), encoding="utf-8")
        os.replace(tmp,self.file)

    def status(self):
        with self.lock:
            message = self.message
            if self.busy:
                message = "Verifying and installing…" if self.installing else "Checking GitHub…"
            return dict(version=VERSION, automatic=self.enabled, busy=self.busy, installing=self.installing,
                        message=message, checked=int(self.checked), available=self.available,
                        installAt=self.install_at)

    def request(self, action="scheduled"):
        with self.lock:
            now=time.time()
            if action in ("enable","disable"):
                self.enabled = action=="enable"
                self.install_at = now+NOTICE_SECONDS if self.enabled and self.available else 0
                self.save()
                return self.status()
            if self.busy:
                return self.status()
            due = self.enabled and self.available and self.install_at and now>=self.install_at
            if action=="scheduled" and not due and now-self.checked<DAY:
                return self.status()
            if action=="install" and not self.available:
                return self.status()
            self.installing = action=="install" or (action=="scheduled" and bool(due))
            self.busy=True
            threading.Thread(target=self.worker,args=(action=="install",),daemon=True).start()
            return self.status()

    def worker(self, manual=False):
        # Recheck the version before installing. An offer cannot authorize a
        # different release, even if GitHub Latest changes after discovery.
        with self.lock:
            target = self.available if self.installing else ""
        def apply(path):
            with self.lock:
                if not manual and not self.enabled:
                    raise RuntimeError("Automatic updates disabled")
                self.checked = time.time()
                self.install_at = 0
                self.message = "Restarting to complete the update…"
                self.save()
            install(path)

        try:
            self.dir.mkdir(parents=True,exist_ok=True)
            found=discover(VERSION)
            candidate=found[0] if found else ""
            if target and candidate==target:
                apply_release(found,self.dir,fetch,apply)
                message="Version "+target+" installed."
                candidate=""
            else:
                message="Update available." if candidate else "You’re up to date."
            with self.lock:
                if not self.enabled or not candidate:
                    self.install_at=0
                elif self.available!=candidate or not self.install_at:
                    self.install_at=time.time()+NOTICE_SECONDS
                self.available=candidate
        except Exception:
            with self.lock:
                # Retain the last known offer offline, but never loop on a
                # failed download, rejected signature or unreachable feed.
                self.install_at=0
            message="Update unavailable. Your current version is still usable."
        with self.lock:
            self.message, self.checked = message, time.time()
            self.busy=self.installing=False
            try:
                self.save()
            except OSError:
                pass
