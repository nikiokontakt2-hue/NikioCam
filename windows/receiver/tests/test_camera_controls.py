import base64
import json
import unittest
from unittest.mock import Mock
from camera_controls import FIELDS, SAFE, cycle, label, changes, camera_telemetry, sensor_telemetry, telemetry_sample, undo_patch, refresh_camera_draft, camera_health_hint
from usb_transport import camera_request, PHONE_PACKAGE


class CameraControlTests(unittest.TestCase):
    def test_draft_diff(self):
        old = {"bitrate": 30, "fps": 60, "manual": False, "mic": True}
        patch, expected = changes(old, {**old, "bitrate": 20, "unknown": 1})
        self.assertEqual(patch, {"bitrate": 20})
        self.assertEqual(expected, {"bitrate": 30})
        self.assertEqual(old["bitrate"], 30)

    def test_profile_preserves_mic(self):
        self.assertNotIn("mic", SAFE)
        self.assertNotIn("no_preview", SAFE)
        self.assertEqual(SAFE["bitrate"], 20)
        self.assertEqual(SAFE["fps"], 60)
        self.assertFalse(SAFE["manual"])

    def test_cycle_and_labels(self):
        self.assertEqual(cycle("fps", 60), 30)
        self.assertEqual(cycle("manual", False), True)
        self.assertEqual(label("iso_index", 4), "1600")
        self.assertEqual(label("exposure_index", 4), "15 ms")
        self.assertEqual(len(FIELDS), 21)

    def test_read(self):
        data = {"config": {"fps": 60}, "diagnostics": {"sensor": "matryca"}}
        encoded = base64.urlsafe_b64encode(json.dumps(data).encode()).decode().rstrip("=")
        run = Mock(return_value='Broadcast completed: result=19, data="NIKIO:' + encoded + '"')
        code, _, report = camera_request("read", run, expected_serial="serial")
        self.assertEqual(code, 19)
        self.assertEqual(report, data)
        run.assert_called_once_with("-s","serial","shell","am","broadcast","--receiver-foreground","-a",PHONE_PACKAGE+".USB_READ","-p",PHONE_PACKAGE)

    def test_apply_payload(self):
        run = Mock(return_value="Broadcast completed: result=21")
        code, _, _ = camera_request("apply", run, expected_serial="serial", patch={"bitrate": 20}, expected={"bitrate":30}, restart=True)
        self.assertEqual(code, 21)
        args = run.call_args.args
        self.assertEqual(args[:2], ("-s","serial"))
        self.assertEqual(args[-3:-1], ("--es","config"))
        payload = args[-1]
        self.assertEqual(json.loads(base64.urlsafe_b64decode(payload+"="*(-len(payload)%4))), {"patch":{"bitrate":20},"expected":{"bitrate":30},"restart":True})

    def test_invalid_response(self):
        with self.assertRaises(ValueError):
            camera_request("read", Mock(return_value="Broadcast completed: result=19"))
        code, _, data = camera_request("read", Mock(return_value="Broadcast completed: result=12"))
        self.assertEqual((code,data),(12,None))

    def test_conflict(self):
        code, message, _ = camera_request("apply", Mock(return_value="Broadcast completed: result=24"), patch={"fps":30}, expected={"fps":60})
        self.assertEqual(code,24)
        self.assertIn("Odczytaj ponownie",message)

    def test_capability_choices(self):
        choices = {"camera_id":[{"value":"0","label":"Tylny"},{"value":"1","label":"Przedni"}]}
        self.assertEqual(cycle("camera_id","0",choices),"1")
        self.assertEqual(cycle("camera_id","1",choices),"0")
        self.assertEqual(cycle("audio_input","auto",{}),"auto")
        self.assertEqual(label("camera_id","1",choices),"Przedni")
        self.assertEqual(label("camera_id","3",choices),"Niedostępne")

    def test_live_telemetry(self):
        self.assertIn("30 FPS", camera_telemetry({"diagnostics":{"streaming":True,"encoder_fps":30,"active_mbps":20,"thermal_level":2}}))
        self.assertIn("zatrzymana", camera_telemetry({"diagnostics":{"streaming":False}}))

    def test_sensor_and_history(self):
        snapshot = {"diagnostics":{"streaming":True,"encoder_fps":30,"sensor_metrics":{"fresh":True,"fps":29.9,"exposure_ms":31.0,"iso":800}}}
        self.assertIn("29.9 FPS", sensor_telemetry(snapshot))
        self.assertIn("31.0 ms", sensor_telemetry(snapshot))
        self.assertIn("ISO 800", sensor_telemetry(snapshot))
        self.assertIn("brak", sensor_telemetry({"diagnostics":{"sensor_metrics":{"fresh":False}}}))
        sample = telemetry_sample(snapshot,"test",30,5)
        self.assertEqual(sample["sensor"]["iso"],800)
        self.assertEqual(sample["decode_fps"],30)
        self.assertNotIn("config",sample)

    def test_undo_only_acknowledged_fields(self):
        before = {"fps":60,"bitrate":30,"manual":False}
        actual = {"fps":60,"bitrate":20,"manual":False}
        self.assertEqual(undo_patch(before,actual,{"bitrate":20,"manual":True}),{"bitrate":30})
        self.assertEqual(undo_patch(before,actual,{"fps":60}),{})

    def test_passive_snapshot_seeds_and_preserves_edits(self):
        config = {"fps": 60, "bitrate": 30}
        self.assertTrue(refresh_camera_draft({}, {}, None, "phone", config))
        self.assertFalse(refresh_camera_draft(config, config, "phone", "phone", config))
        self.assertTrue(refresh_camera_draft(config, config, "phone", "phone", {"fps": 30, "bitrate": 30}))
        self.assertFalse(refresh_camera_draft(config, {"fps": 60, "bitrate": 20}, "phone", "phone", {"fps": 30, "bitrate": 30}))
        self.assertTrue(refresh_camera_draft(config, {"fps": 60, "bitrate": 20}, "phone", "other", config))
        self.assertTrue(refresh_camera_draft(config, {"fps": 60, "bitrate": 20}, "phone", "phone", config, explicit=True))
        self.assertFalse(refresh_camera_draft({}, {}, None, "phone", {}))
        self.assertFalse(refresh_camera_draft({}, {}, None, None, config))

    def test_thermal_and_delay_hints(self):
        self.assertIn("STOP termiczny", camera_telemetry({"diagnostics":{"streaming":False,"thermal_stopped":True}}))
        self.assertIn("prawdopodobny STOP termiczny", camera_telemetry({"diagnostics":{"streaming":False},"last_session":{"thermal_level":4}}))
        self.assertIn("zatrzymana", camera_telemetry({"diagnostics":{"streaming":False,"thermal_stopped":False},"last_session":{"thermal_level":4}}))
        self.assertIn("zatrzymana", camera_telemetry({"diagnostics":{"streaming":False},"last_session":{"thermal_level":2}}))
        self.assertIn("krytyczna", camera_health_hint({"diagnostics":{"thermal_level":4}}, None)[0])
        self.assertIn("podgląd", camera_health_hint({"diagnostics":{"thermal_level":3}}, 1200)[0])
        self.assertIn("1200 ms", camera_health_hint({},1200)[1])
        self.assertEqual(camera_health_hint({}, 20), ("", ""))
        self.assertEqual(camera_health_hint(None, None), ("", ""))

    def test_fixed60_visible_and_editable(self):
        from camera_controls import field_text, edit_field
        draft = {"fixed60": False}
        self.assertEqual(field_text("fixed60", draft), "Stałe 60 (test): WYŁ.")
        self.assertTrue(edit_field("fixed60", draft))
        self.assertEqual(field_text("fixed60", draft), "Stałe 60 (test): WŁ.")
        self.assertFalse(edit_field("manual", draft))
        self.assertEqual(field_text("manual", draft), "Ręczna eksp.: Odczytaj")

    def test_tripod_black_requires_active_safe_session(self):
        from camera_controls import tripod_black_ready
        d = {"streaming": True, "black_screen": False, "thermal_level": 3, "encoder_fps": 60}
        self.assertTrue(tripod_black_ready({"diagnostics": d}))
        for update in ({"streaming": False}, {"black_screen": True}, {"thermal_level": 4}, {"encoder_fps": None}, {"thermal_stopped": True}):
            self.assertFalse(tripod_black_ready({"diagnostics": {**d, **update}}))
        self.assertFalse(tripod_black_ready(None))

    def test_battery_labels_and_sample(self):
        from camera_controls import battery_labels
        snap = {"diagnostics":{"battery":{"percent":71,"temp_c":39.2,"plugged":2,"status":2,"average_ma":-350,"charging":True},"local_preview_active":False}}
        line, hint = battery_labels(snap)
        self.assertIn("71%", line)
        self.assertIn("39.2°C", line)
        self.assertIn("USB", line)
        self.assertIn("-350 mA netto", hint)
        self.assertIn("oddaje energię", hint)
        self.assertEqual(telemetry_sample(snap,"test",60,10)["battery"]["percent"],71)
        self.assertFalse(telemetry_sample(snap,"test",60,10)["local_preview_active"])
        self.assertEqual(battery_labels(None), ("Bateria: brak danych",""))
        self.assertIn("zasilanie ?", battery_labels({"diagnostics":{"battery":{"plugged":None}}})[0])
