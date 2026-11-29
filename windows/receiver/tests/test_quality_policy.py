import unittest
from quality_policy import stage_profile, bottlenecks, PROFILES


def snap(**kw):
    d = {"streaming":True,"thermal_level":0,"encoder_fps":60,
         "sensor_metrics":{"fresh":True,"fps":60,"exposure_ms":12}}
    d.update(kw)
    return {"diagnostics":d,"config":{"fps":60}}


class QualityTests(unittest.TestCase):
    def test_profiles_only_known_fields(self):
        for i in range(len(PROFILES)):
            self.assertEqual(set(stage_profile(i,{"fps":60})),{"fps"})
        self.assertEqual(stage_profile(2,{"resolution":"1920x1080","fps":30,"hevc":True,"focus_index":2,"no_preview":False}),{"resolution":"1280x720","fps":60})

    def test_dark_sensor_and_heat(self):
        s=snap(thermal_level=3,encoder_fps=30,sensor_metrics={"fresh":True,"fps":30,"exposure_ms":30})
        self.assertEqual(bottlenecks(s,{"decode_fps":30},30,True),("THERMAL","EXPOSURE"))

    def test_cpu_and_output(self):
        self.assertEqual(bottlenecks(snap(),{"decode_fps":40,"decode_busy_percent":95,"relative_delay_ms":800},20,True),("DECODE","BACKLOG","OUTPUT"))

    def test_stale_and_unknown(self):
        self.assertEqual(bottlenecks(snap(),{},0,False),("NO_DATA",))
        self.assertEqual(bottlenecks(snap(sensor_metrics=None),{"decode_fps":60},60,True),("NO_DATA",))

    def test_healthy_and_stopped(self):
        self.assertEqual(bottlenecks(snap(),{"decode_fps":60},60,True),("OK",))
        self.assertEqual(bottlenecks(snap(streaming=False,thermal_stopped=True),{},0,True),("THERMAL_STOP",))

    def test_encoder_and_transport(self):
        self.assertEqual(bottlenecks(snap(encoder_fps=40),{"decode_fps":20,"decode_busy_percent":20},20,True),("ENCODER","TRANSPORT_OR_DECODE"))

    def test_no_receiver_frame(self):
        self.assertEqual(bottlenecks(snap(),{},None,True,receiver_fresh=False),("NO_FRAME",))

    def test_zero_output_and_missing_output(self):
        self.assertEqual(bottlenecks(snap(),{"decode_fps":60},0,True),("OUTPUT",))
        self.assertEqual(bottlenecks(snap(),{"decode_fps":60},None,True),("NO_DATA",))

    def test_virtual_output_target(self):
        self.assertEqual(bottlenecks(snap(),{"decode_fps":60},30,True,output_target_fps=30),("OK",))
        self.assertEqual(bottlenecks(snap(),{"decode_fps":60},15,True,output_target_fps=30),("OUTPUT",))

    def test_stale_stats_ignored(self):
        self.assertEqual(bottlenecks(snap(),{"decode_fps":10,"relative_delay_ms":900},0,True,receiver_fresh=False),("NO_FRAME",))

    def test_unknown_stream_is_not_stopped(self):
        self.assertEqual(bottlenecks(snap(streaming=None),{},None,True),("NO_DATA",))
        self.assertEqual(bottlenecks(snap(streaming=False),{},None,True),("STOPPED",))

    def test_zero_encoder(self):
        self.assertEqual(bottlenecks(snap(encoder_fps=0),{},None,True),("ENCODER",))
