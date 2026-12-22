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
        with patch.object(updates,"discover",side_effect=OSError("Offline")):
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

    def scheduled_fixture(self, automatic):
        # Execute the real request path synchronously against a local feed.
        class Inline:
            def __init__(self,target,args,daemon):
                self.run=lambda:target(*args)
            def start(self):
                self.run()
        self.getter=self.enterContext(patch.object(updates,"fetch",side_effect=self.get))
        self.installer=self.enterContext(patch.object(updates,"install"))
        self.verifier=self.enterContext(patch.object(updates,"verify"))
        self.clock=self.enterContext(patch.object(updates.time,"time",return_value=1900000000))
        self.enterContext(patch.object(updates.threading,"Thread",Inline))
        u=updates.Updater(self.folder)
        u.request("enable" if automatic else "disable")
        u.request()
        self.assertEqual(u.status()["available"],"1.10.0")
        self.assertEqual(self.getter.call_count,1)
        self.installer.assert_not_called()
        return u

    def test_manual_detection_and_install(self):
        u=self.scheduled_fixture(False)
        self.assertEqual(u.status()["installAt"],0)
        self.clock.return_value+=3600
        u=updates.Updater(self.folder)
        self.assertEqual(u.status()["available"],"1.10.0")
        u.request()
        self.assertEqual(self.getter.call_count,1)
        u.request("check")
        self.assertEqual(self.getter.call_count,2)
        self.verifier.assert_not_called()
        self.installer.assert_not_called()
        u.request("install")
        self.installer.assert_called_once()
        self.verifier.assert_called_once()
        self.assertFalse(u.status()["available"])
        self.assertFalse(u.status()["automatic"])

    def test_automatic_install_after_notice_and_restart(self):
        u=self.scheduled_fixture(True)
        self.assertEqual(u.status()["installAt"],self.clock.return_value+updates.NOTICE_SECONDS)
        self.clock.return_value+=updates.NOTICE_SECONDS-1
        u=updates.Updater(self.folder)
        u.request()
        self.installer.assert_not_called()
        self.clock.return_value+=2
        u.request()
        self.installer.assert_called_once()
        self.verifier.assert_called_once()
        self.assertEqual(u.status()["available"],"")
        self.assertIn("installed",u.status()["message"])
        u.request()
        self.installer.assert_called_once()

    def test_turn_off_during_notice(self):
        u=self.scheduled_fixture(True)
        u.request("disable")
        self.clock.return_value+=100
        u.request()
        self.assertFalse(u.status()["installAt"])
        self.installer.assert_not_called()
        self.clock.return_value+=updates.DAY
        u.request()
        self.assertEqual(self.getter.call_count,2)
        self.installer.assert_not_called()

    def test_no_stale_or_swapped_install(self):
        u=self.scheduled_fixture(False)
        self.getter.side_effect=release_fixture("1.11.0",self.payload)[1]
        u.request("install")
        self.installer.assert_not_called()
        self.assertEqual(u.status()["available"],"1.11.0")
        self.getter.side_effect=release_fixture(updates.VERSION,self.payload)[1]
        u.request("check")
        self.assertFalse(u.status()["available"])
        self.assertFalse(updates.Updater(self.folder).status()["available"])

    def test_rejected_auto_install_does_not_loop(self):
        u=self.scheduled_fixture(True)
        self.verifier.side_effect=ValueError("Rejected signature")
        self.clock.return_value+=updates.NOTICE_SECONDS
        u.request()
        self.assertIn("unavailable",u.status()["message"])
        self.assertFalse(u.status()["installAt"])
        for _ in range(4):
            u.request()
        self.verifier.assert_called_once()
        self.installer.assert_not_called()

    def test_pending_offer_cleared_on_installed_version(self):
        u=self.scheduled_fixture(True)
        with patch.object(updates,"VERSION","1.10.0"):
            next_run=updates.Updater(self.folder)
            self.assertFalse(next_run.status()["available"])
            self.assertEqual(next_run.status()["installAt"],0)
            self.assertEqual(next_run.status()["message"],"Version 1.10.0 installed.")


if __name__=="__main__":
    unittest.main()
