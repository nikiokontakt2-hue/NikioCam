import unittest
from auto_tune import AutoTune


def snapshot(**kw):
    d = {"version":"0.6.61-nikio","streaming":True,"thermal_level":1,
         "thermal_protection":True,"uptime_s":30,"encoder_fps":60,
         "local_preview_active":True,"active_mbps":30,"power_limited":False,
         "native_samsung":True,"sensor_metrics":{"fresh":True,"fps":60,"exposure_ms":15}}
    d.update(kw)
    return {"diagnostics":d,"config":{"fps":60,"bitrate":30,"hevc":True,
            "no_preview":False,"dim_screen":False,"manual":False,"fixed60":False,"adaptive_ev":False}}


class AutoTuneTests(unittest.TestCase):
    def setUp(self):
        self.policy = AutoTune()
        self.policy.toggle(0)
        self.stats = {"relative_delay_ms":1000,"decode_fps":48,"decoder_backend":"CPU"}

    def run_samples(self, snap, start=20, **kw):
        out = []
        for i in range(3):
            snap["diagnostics"]["captured_at_ms"] = (start+i)*1000
            out.append(self.policy.decide(snap,self.stats,start+i*4,**kw))
        return out

    def test_three_samples_then_cooldown(self):
        s = snapshot()
        a = self.run_samples(s)
        self.assertEqual(a[:2],[None,None])
        self.assertEqual(a[2],("apply",{"no_preview":True,"bitrate":20,"hevc":False}))
        self.assertEqual(self.run_samples(s,40),[None]*3)

    def test_hot_only_receiver_refresh(self):
        self.assertEqual(self.run_samples(snapshot(thermal_level=3))[2],("refresh",{}))
        self.assertEqual(self.policy.count,0)

    def test_stopped_disarms(self):
        self.assertIsNone(self.run_samples(snapshot(streaming=False))[2])
        self.assertFalse(self.policy.enabled)

    def test_old_apk_disarms(self):
        self.assertIsNone(self.run_samples(snapshot(version="0.6.42-nikio"))[2])
        self.assertFalse(self.policy.enabled)

    def test_dirty_and_thermal_guard(self):
        self.assertEqual(self.run_samples(snapshot(),dirty=True),[None]*3)
        self.assertEqual(self.run_samples(snapshot(thermal_protection=False),40),[None]*3)
        self.assertEqual(self.run_samples(snapshot(thermal_level=4),60),[None]*3)

    def test_low_light_and_manual(self):
        s = snapshot(sensor_metrics={"fresh":True,"fps":30,"exposure_ms":30})
        self.assertNotIn("adaptive_ev",self.run_samples(s)[2][1])
        self.policy.reset()
        s["config"]["manual"] = True
        patch = self.run_samples(s,100)[2][1]
        self.assertFalse(set(patch) & {"adaptive_ev","manual","fixed60","fps","resolution","ev"})

    def test_budget_and_duplicate(self):
        s = snapshot()
        self.policy.count = 2
        self.policy.refreshes = 2
        self.assertEqual(self.run_samples(s),[None]*3)
        self.policy.reset()
        s["diagnostics"]["captured_at_ms"] = 1000
        for now in (1,5,9):
            self.assertIsNone(self.policy.decide(s,self.stats,now))

    def test_no_restart_for_already_detached_preview(self):
        s = snapshot(local_preview_active=False)
        s["config"]["bitrate"] = 20
        s["config"]["hevc"] = False
        self.stats = {"relative_delay_ms":0,"decode_fps":60,"decoder_backend":"CPU"}
        self.assertEqual(self.run_samples(s),[None]*3)

    def test_bitrate_only_live_and_no_restart(self):
        s = snapshot(local_preview_active=False)
        s["config"]["hevc"] = False
        self.stats = {"relative_delay_ms":0,"decode_fps":60,"decoder_backend":"CPU"}
        self.assertEqual(self.run_samples(s)[2],("live",{"bitrate":20}))
        self.assertEqual(self.policy.count,0)
        self.assertEqual(self.policy.live_changes,1)

    def test_no_redundant_bitrate_when_power_limited(self):
        s = snapshot(local_preview_active=False,power_limited=True)
        s["config"]["hevc"] = False
        self.stats = {"relative_delay_ms":0,"decode_fps":60,"decoder_backend":"CPU"}
        self.assertEqual(self.run_samples(s),[None]*3)

    def test_stale_receiver_resets_streak(self):
        s = snapshot()
        for n in range(3):
            s["diagnostics"]["captured_at_ms"] = 1000+n
            self.assertIsNone(self.policy.decide(s,self.stats,20+n*4,receiver_fresh=False))
        self.assertEqual(self.policy.count,0)
        self.assertEqual(self.run_samples(s,40)[2][0],"apply")

    def test_gap_breaks_confirmation(self):
        s = snapshot()
        for stamp, now in ((1,20),(2,24),(3,45)):
            s["diagnostics"]["captured_at_ms"] = stamp
            self.assertIsNone(self.policy.decide(s,self.stats,now))
        self.assertEqual(self.policy.streak,1)

    def test_compatible_previous_apk(self):
        self.assertEqual(self.run_samples(snapshot(version='0.6.49-nikio'))[2][0],'apply')
        self.assertTrue(self.policy.enabled)

    def test_missing_sensor_object(self):
        self.assertEqual(self.run_samples(snapshot(sensor_metrics=None))[2][0],'apply')

    def test_unknown_preview_and_bitrate_do_not_restart(self):
        s = snapshot(local_preview_active=None, active_mbps=None, power_limited=None)
        self.stats = {"relative_delay_ms":0,"decode_fps":60,"decoder_backend":"CPU"}
        self.assertEqual(self.run_samples(s),[None]*3)

    def test_backlog_without_cpu_pressure_refreshes(self):
        s = snapshot(local_preview_active=False,active_mbps=12)
        self.stats = {"relative_delay_ms":1100,"decode_fps":60,"decoder_backend":"GPU D3D11VA"}
        self.assertEqual(self.run_samples(s)[2],("refresh",{}))
        self.assertEqual(self.policy.count,0)

    def test_thermal_stop_disarms_even_if_streaming(self):
        self.assertEqual(self.run_samples(snapshot(thermal_stopped=True)),[None]*3)
        self.assertFalse(self.policy.enabled)

    def test_old_timestamp_cannot_count_as_new_sample(self):
        s = snapshot()
        for stamp, now in ((100,20),(99,24),(98,28),(101,32),(102,36)):
            s["diagnostics"]["captured_at_ms"] = stamp
            self.assertIsNone(self.policy.decide(s,self.stats,now))
        s["diagnostics"]["captured_at_ms"] = 103
        self.assertEqual(self.policy.decide(s,self.stats,40)[0],"apply")

    def test_live_bitrate_budget_not_bypassed_by_restart(self):
        self.policy.live_changes = 1
        s = snapshot()
        self.assertEqual(self.run_samples(s)[2],("apply",{"no_preview":True,"hevc":False}))
