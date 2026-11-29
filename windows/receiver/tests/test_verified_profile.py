import tempfile
import unittest
from pathlib import Path
from verified_profile import VerifiedProfile, key_for


def sample(stamp, **kw):
    config = {"resolution":"1920x1080","fps":60,"bitrate":20,"hevc":False,"camera_id":"0","ev":0}
    d = {"captured_at_ms":stamp,"streaming":True,"thermal_stopped":False,"power_limited":False,
         "thermal_level":1,"sensor_metrics":{"fresh":True,"fps":59.8},"encoder_fps":60,"active_mbps":20}
    d.update(kw)
    return {"config":config,"diagnostics":d}


def stats(now, **kw):
    return {"last_frame_at":now-.1,"decode_fps":60,"obs_video_fps":60,"relative_delay_ms":100,
            "decoder_backend":"CPU","reconnects":0, **kw}


class VerifiedTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name)/"profiles.json"
        self.p = VerifiedProfile(self.path)

    def run_window(self, start=15, **kw):
        for n in range(8):
            now=start+n*15
            self.assertFalse(self.p.observe(now,"phone",sample(now,**kw),stats(now)))
        now=start+120
        return self.p.observe(now,"phone",sample(now,**kw),stats(now))

    def test_stable_and_persistent(self):
        self.assertTrue(self.run_window())
        self.assertEqual(VerifiedProfile(self.path).stage("phone",sample(1)["config"]),
                         {"resolution":"1920x1080","fps":60,"bitrate":20,"hevc":False})
        self.assertNotIn("phone",self.path.read_text())
        self.assertFalse(self.p.observe(150,"phone",sample(150),stats(150)))

    def test_bad_telemetry(self):
        for kw in ({"thermal_level":2},{"power_limited":True},{"encoder_fps":30},
                   {"sensor_metrics":None},{"active_mbps":12},{"thermal_stopped":True}):
            self.p.begin()
            self.assertFalse(self.run_window(**kw))
        self.assertFalse(self.path.exists())

    def test_receiver_and_output(self):
        for n in range(1,10):
            now=n*15
            self.assertFalse(self.p.observe(now,"phone",sample(now),stats(now,obs_video_fps=30)))
        self.assertFalse(self.path.exists())

    def test_gap_and_change(self):
        for n in range(1,9):
            now=n*15
            self.p.observe(now,"phone",sample(now),stats(now))
        self.assertFalse(self.p.observe(180,"phone",sample(180),stats(180)))
        self.assertEqual(self.p.count,1)
        s=sample(195); s["config"]["ev"]=1
        self.assertFalse(self.p.observe(195,"phone",s,stats(195)))
        self.assertEqual(self.p.count,1)

    def test_identity_and_staging_only(self):
        self.assertTrue(self.run_window())
        c=sample(1)["config"]
        self.assertEqual(self.p.stage("other",c),{})
        self.assertEqual(self.p.stage("phone",{**c,"camera_id":"1"}),{})
        self.assertNotIn("ev",self.p.stage("phone",c))
        self.assertIsNone(key_for(None,c))

    def test_missing_and_duplicate(self):
        self.p.observe(15,"phone",sample(15),stats(15))
        self.p.observe(30,"phone",sample(15),stats(30))
        self.assertEqual(self.p.count,0)
        self.p.observe(45,"phone",sample(45),stats(45))
        self.p.missing()
        self.assertEqual(self.p.count,0)

    def test_bounded_storage(self):
        for i in range(10):
            self.p.begin()
            for n in range(1,10):
                now=n*15
                self.p.observe(now,str(i),sample(now),stats(now))
        self.assertEqual(len(self.p.records),8)
        self.assertEqual(len(VerifiedProfile(self.path).records),8)
        self.assertEqual(self.p.stage("0",sample(1)["config"]),{})

    def test_corrupt_file(self):
        self.path.write_text('{"bad":null}')
        self.assertEqual(VerifiedProfile(self.path).records,{})

    def test_failed_save_not_reported(self):
        self.p.path = Path(self.tmp.name)/"missing"/"profiles.json"
        self.assertFalse(self.run_window())
        self.assertTrue(self.p.attempted)
        self.assertFalse(self.p.saved)
        self.assertFalse(self.p.observe(150,"phone",sample(150),stats(150)))
