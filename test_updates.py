import hashlib
import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch
import updates


def release_fixture(version, contents):
    release = dict(tag_name="v"+version, draft=False, prerelease=False, assets=[])
    urls = {}
    for name, data in contents.items():
        url = "https://github.com/"+updates.REPO+"/releases/download/v"+version+"/"+name
        release["assets"].append(dict(name=name, browser_download_url=url, state="uploaded",
            size=len(data), digest="sha256:"+hashlib.sha256(data).hexdigest()))
        urls[url]=data
    urls[updates.API]=json.dumps(release).encode()
    return release, lambda url, limit: urls[url]


class UpdateTests(unittest.TestCase):
    def setUp(self):
        self.payload = {updates.FILE:b"sample", updates.FILE+".sig":b"sample signature"}
        self.release, self.get = release_fixture("1.10.0", self.payload)
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.folder=Path(self.tmp.name)

    def test_only_newer_stable(self):
        self.assertEqual(updates.select(self.release,"1.9.9")[0],"1.10.0")
        for flag in ["prerelease","draft"]:
            self.assertIsNone(updates.select(dict(self.release, **{flag:True}),"1.9.9"))
        for version in ("1.10.0","2.0.0"):
            self.assertIsNone(updates.select(self.release,version))
        for tag in ("latest","v1.0.1-rc1","v1.2","v1.2.65536","v02.3.4"):
            with self.assertRaises(ValueError):
                updates.select(dict(self.release,tag_name=tag),"0.9.9")

    def test_exact_assets(self):
        for change in (dict(size=10**10),dict(state="new"),dict(browser_download_url="https://example.invalid/")):
            assets=[dict(self.release["assets"][0], **change),self.release["assets"][1]]
            with self.assertRaises(ValueError):
                updates.select(dict(self.release,assets=assets),"0.9.9")
        for assets in [self.release["assets"][:1],self.release["assets"]*2]:
            with self.assertRaises(ValueError):
                updates.select(dict(self.release,assets=assets),"0.9.9")

    def test_reject_invalid_signature_and_digest(self):
        attempts=[]
        with patch.object(updates,"verify",side_effect=subprocess.CalledProcessError(1,"verify")):
            with self.assertRaises(subprocess.CalledProcessError):
                updates.upgrade("1.0.0",self.folder,self.get,attempts.append)
        for bad in (b"x",b"broken"):
            def damaged(url,limit):
                return bad if url.endswith(".exe") else self.get(url,limit)
            with self.assertRaises(ValueError):
                updates.upgrade("1.0.0",self.folder,damaged,attempts.append)
        self.assertFalse(attempts)
        self.assertFalse(list(self.folder.iterdir()))

    def test_offline_and_preference(self):
        u=updates.Updater(self.folder)
        u.request("disable")
        self.assertFalse(updates.Updater(self.folder).status()["automatic"])
        with patch.object(updates,"upgrade",side_effect=OSError("Offline")):
            u.worker(True)
        self.assertIn("unavailable",u.status()["message"])
        self.assertFalse(u.request("enable")["busy"])
        self.assertTrue(updates.Updater(self.folder).status()["automatic"])

    def test_release_handoff(self):
        installed=[]
        with patch.object(updates,"verify") as verifier:
            result=updates.upgrade("1.0.0",self.folder,self.get,lambda p:installed.append(p.read_bytes()))
        self.assertEqual("1.10.0",result)
        verifier.assert_called_once()
        self.assertEqual([b"sample"],installed)
        self.assertFalse(list(self.folder.iterdir()))


if __name__=="__main__":
    unittest.main()

