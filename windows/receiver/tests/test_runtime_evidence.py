import json
import tempfile
import unittest
from pathlib import Path
from runtime_evidence import Recorder, normalize, read_bounded, build_sha, write_snapshot

BASE = {'version': '0.7.09', 'utc': '2026-12-04T08:00:00Z'}


class RuntimeEvidenceTests(unittest.TestCase):
    def test_no_secrets(self):
        report = normalize(dict(BASE, serial='secret', url='private', build_sha='private',
                                metrics={'unknown': {'count': 1}}, receiver_counter_max={'secret': 1}))
        self.assertNotIn('secret', json.dumps(report))
        self.assertNotIn('private', json.dumps(report))

    def test_invalid_identity(self):
        for data in ({}, dict(BASE, utc='secret'), dict(BASE, version='private')):
            with self.assertRaises(ValueError): normalize(data)

    def test_missing_not_zero(self):
        result = normalize(dict(BASE, elapsed_s=float('nan'), phone_observations=True))
        self.assertNotIn('elapsed_s', result)
        self.assertNotIn('phone_observations', result)

    def test_metric_validation(self):
        good = dict(count=2, first=59, last=60, min=59, max=60, sample_mean=59.5)
        result = normalize(dict(BASE, metrics={'decode_fps': good, 'sensor_fps': dict(good, max=58),
                                               'encoder_fps': dict(good, count=True)}))
        self.assertEqual(result['metrics'], {'decode_fps': good})

    def test_identity_matching(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'identity.json'
            path.write_text(json.dumps({'sha': 'a'*40, 'version': '0.7.09'}))
            self.assertEqual(build_sha(path, '0.7.09'), 'a'*40)
            self.assertIsNone(build_sha(path, '0.7.08'))
            path.write_text('x'*16385)
            self.assertIsNone(build_sha(path, '0.7.09'))

    def test_roundtrip(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'snapshot.json'
            write_snapshot(path, dict(BASE, usb_requested=True, build_sha='a'*40))
            self.assertEqual(read_bounded(path), normalize(dict(BASE, usb_requested=True, build_sha='a'*40)))
            self.assertEqual(len(list(Path(folder).iterdir())), 1)

    def test_recorder_throttle_and_finish(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'snapshot.json'
            recorder = Recorder(path, '0.7.09', 'a'*40)
            recorder.begin(100, 10)
            recorder.observe(105, 11, {'elapsed_s': 5, 'finished': False}, True, 'bridge')
            recorder.wait(2)
            first = read_bounded(path)
            self.assertEqual(first['cpu_core_percent_mean'], 20)
            recorder.observe(110, 12, {'elapsed_s': 10}, True, 'bridge')
            self.assertEqual(read_bounded(path), first)
            recorder.observe(125, 15, {'elapsed_s': 25, 'finished': True}, True, 'bridge', final=True)
            recorder.wait(2)
            final = read_bounded(path)
            self.assertTrue(final['finished'])
            self.assertEqual(final['max_sample_gap_s'], 15)
            recorder.observe(200, 30, {'elapsed_s': 100}, True, 'bridge')
            self.assertEqual(read_bounded(path), final)

    def test_failed_write_does_not_stop_session(self):
        def fail(*args): raise OSError('disk')
        recorder = Recorder(Path('unused'), '0.7.09', write=fail)
        recorder.begin(0, 0)
        recorder.observe(5, 1, {'elapsed_s': 5}, True, 'bridge')
        recorder.wait(2)
        self.assertIsNone(recorder.thread)
        self.assertEqual(recorder.started, 0)

    def test_resource_allowlist_and_end_reason(self):
        metric = dict(count=2, first=100, last=120, min=100, max=120, sample_mean=110)
        data = dict(BASE, finished=True, end_reason='worker_exit',
                    metrics={'working_set_mib': metric, 'gpu_utilization': metric},
                    receiver_counter_max={'obs_video_drops': 3, 'audio_drops': True},
                    power_sources_observed=[2, 2, True, 8, 'secret'])
        result = normalize(data)
        self.assertEqual(result['end_reason'], 'worker_exit')
        self.assertEqual(result['metrics'], {'working_set_mib': metric})
        self.assertEqual(result['receiver_counter_max'], {'obs_video_drops': 3})
        self.assertEqual(result['power_sources_observed'], [2, 8])
        self.assertNotIn('end_reason', normalize(dict(data, finished=False)))
        self.assertNotIn('end_reason', normalize(dict(data, end_reason='secret')))
