import base64
import hashlib
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock
from local_apk import find_package, package_root, install_update


class LocalApkTests(unittest.TestCase):
    def test_matching_manifest_and_tamper(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "app").mkdir()
            (root / "app/build.gradle").touch()
            release = root / "release"
            release.mkdir()
            apk = release / "NikioCam-Android-v0.6.53-nikio-debug.apk"
            apk.write_bytes(b"apk")
            manifest = {"version":"0.6.53-nikio","apk":{"file":apk.name,"sha256":hashlib.sha256(b"apk").hexdigest().upper()}}
            (release / "build-1.json").write_text(json.dumps(manifest),encoding="utf-8-sig")
            self.assertEqual(package_root(root / "app"),root)
            self.assertEqual(find_package(root,"0.6.53")[0],apk)
            apk.write_bytes(b"changed")
            with self.assertRaises(ValueError):
                find_package(root,"0.6.53")
            with self.assertRaises(ValueError):
                find_package(root,"../other")

    def reading(self, streaming):
        data = base64.urlsafe_b64encode(json.dumps({"config":{},"diagnostics":{"streaming":streaming}}).encode()).decode().rstrip("=")
        return "Broadcast completed: result=19, data=NIKIO:" + data

    def test_pinned_install(self):
        run = Mock(side_effect=["serial","package:/app/base.apk",self.reading(False)])
        execute = Mock(return_value=Mock(returncode=0,stdout="Success\n"))
        self.assertTrue(install_update("adb",run,Path("local.apk"),"serial",execute=execute))
        self.assertEqual(execute.call_args.args[0],["adb","-s","serial","install","-r","local.apk"])

    def test_streaming_or_unknown_refused(self):
        for value in (True,None):
            run = Mock(side_effect=["serial","package:/app/base.apk",self.reading(value)])
            execute = Mock()
            with self.assertRaises(RuntimeError):
                install_update("adb",run,Path("local.apk"),"serial",execute=execute)
            execute.assert_not_called()

    def test_device_change_and_missing_app(self):
        for replies in (["other"],["serial",""]):
            execute = Mock()
            with self.assertRaises(RuntimeError):
                install_update("adb",Mock(side_effect=replies),Path("local.apk"),"serial",execute=execute)
            execute.assert_not_called()

    def test_install_failure_not_retried(self):
        run = Mock(side_effect=["serial","package:/app/base.apk",self.reading(False)])
        execute = Mock(return_value=Mock(returncode=1,stdout="Failure"))
        with self.assertRaises(RuntimeError):
            install_update("adb",run,Path("local.apk"),"serial",execute=execute)
        execute.assert_called_once()
