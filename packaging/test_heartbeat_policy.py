import unittest
from heartbeat_policy import heartbeat_payload, normalize_metadata

HOUR = '2026-12-03T16:00:00Z'


class HeartbeatTests(unittest.TestCase):
    def test_dev_wait_allowlist(self):
        value = dict(dev_wait_sha='a'*40, dev_wait_reason='obs-running', path='SECRET')
        self.assertEqual(normalize_metadata(value), dict(dev_wait_sha='a'*40, dev_wait_reason='obs-running'))
        self.assertEqual(normalize_metadata(dict(value, dev_wait_reason='SECRET')), {})
        self.assertEqual(normalize_metadata(dict(value, dev_wait_sha='SECRET')), {})

    def test_allowed_fields(self):
        fields = dict(checkout_sha='a'*40, checkout_version='0.7.04-nikio',
                      dev_queued=129, release_queued=0, obs_snapshot_present=False,
                      android_snapshot_present=True)
        self.assertEqual(normalize_metadata(fields), fields)

    def test_unknown_and_malformed_fields(self):
        value = dict(token='secret', checkout_sha='private path', checkout_version='private',
                     dev_queued=True, release_queued=-1, obs_snapshot_present='secret')
        payload, digest = heartbeat_payload(HOUR, 'pending', value)
        self.assertEqual(normalize_metadata(value), {})
        self.assertNotIn('secret', payload['body'])
        self.assertNotIn('private', payload['body'])
        self.assertEqual(len(digest), 64)

    def test_queue_bounds(self):
        for value in (130, -1, True, 1.5, '2', None):
            self.assertEqual(normalize_metadata({'dev_queued': value}), {})
        for value in (0, 128, 129):
            self.assertEqual(normalize_metadata({'dev_queued': value}), {'dev_queued': value})

    def test_queue_changes_digest(self):
        self.assertNotEqual(heartbeat_payload(HOUR, 'pending', {'dev_queued': 2})[1],
                            heartbeat_payload(HOUR, 'pending', {'dev_queued': 1})[1])

    def test_snapshot_changes_digest(self):
        self.assertNotEqual(heartbeat_payload(HOUR, 'pending', {'obs_snapshot_present': True})[1],
                            heartbeat_payload(HOUR, 'pending', {'obs_snapshot_present': False})[1])

    def test_identical_reordered_fields(self):
        a = dict(dev_queued=1, checkout_sha='a'*40)
        b = dict(checkout_sha='a'*40, dev_queued=1, secret='never exported')
        self.assertEqual(heartbeat_payload(HOUR, 'pending', a), heartbeat_payload(HOUR, 'pending', b))

    def test_invalid_inputs(self):
        for value in (None, 'private', [], 1):
            self.assertEqual(normalize_metadata(value), {})
        for hour, status in (('secret', 'pending'), (HOUR, 'secret')):
            with self.assertRaises(ValueError):
                heartbeat_payload(hour, status, {})

    def test_new_hour_and_status(self):
        original = heartbeat_payload(HOUR, 'pending', {})[1]
        self.assertNotEqual(original, heartbeat_payload(HOUR, 'up_to_date', {})[1])
        self.assertNotEqual(original, heartbeat_payload('2026-12-03T17:00:00Z', 'pending', {})[1])

    def test_auto_fields(self):
        state = dict(release_auto_enabled=True, release_auto_sha='b'*40, release_auto_status='candidate', release_auto_code=0)
        self.assertEqual(normalize_metadata(state), state)
        state['release_auto_status'] = 'SECRET'
        self.assertEqual(normalize_metadata(state), {'release_auto_enabled': True})

    def test_sdk_setup_fields(self):
        state = dict(sdk_setup_status='failed', sdk_setup_step='packages', sdk_setup_code=1)
        self.assertEqual(normalize_metadata(state), state)
        for invalid in ('private/path', [], {}, None, True):
            self.assertEqual(normalize_metadata(dict(state, sdk_setup_step=invalid)), {})

    def test_sdk_exact_package_and_native_result(self):
        state = dict(sdk_setup_status='failed', sdk_setup_step='packages', sdk_setup_code=1,
                     sdk_setup_package='platforms;android-37', sdk_setup_reason='manager-exit',
                     sdk_setup_native_code=2, sdk_setup_missing=['platforms;android-37', 'platform-tools'])
        self.assertEqual(normalize_metadata(state), state)
        state['sdk_setup_missing'] = ['private/path']
        state['sdk_setup_package'] = 'secret'
        state['sdk_setup_reason'] = 'arbitrary output'
        result = normalize_metadata(state)
        self.assertNotIn('sdk_setup_missing', result)
        self.assertNotIn('sdk_setup_package', result)
        self.assertNotIn('sdk_setup_reason', result)

    def test_minor_sdk_package_identity(self):
        for package in ('platforms;android-37.0', 'platforms;android-37.1', 'platforms;android-36'):
            state = dict(sdk_setup_status='failed', sdk_setup_step='packages', sdk_setup_code=1,
                         sdk_setup_package=package, sdk_setup_missing=[package])
            self.assertEqual(normalize_metadata(state), state)
        for package in ('platforms;android-37.0/private', 'platforms;android-37.0.1', 'platforms;android-37.xyz'):
            state = dict(sdk_setup_status='failed', sdk_setup_step='packages', sdk_setup_code=1,
                         sdk_setup_package=package, sdk_setup_missing=[package])
            result = normalize_metadata(state)
            self.assertNotIn('sdk_setup_package', result)
            self.assertNotIn('sdk_setup_missing', result)

    def test_no_build_success_claim(self):
        payload, _ = heartbeat_payload(HOUR, 'no_reports', {})
        self.assertIn('not a build, deployment or device-test result', payload['body'])
        self.assertNotIn('success', payload['body'])


class TransportTests(unittest.TestCase):
    def setUp(self):
        import tempfile
        from pathlib import Path
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.directory = Path(directory.name)
        self.enabled = True
        self.destination = 'ready'
        self.issue = {'title': 'NikioCam | REPORTER', 'number': 5}
        self.writes = []
        self.fail = False
        self.disable_on_recheck = False
        self.reads = 0

    def call(self, method, suffix, data):
        if method == 'GET':
            if not suffix:
                self.reads += 1
                if self.disable_on_recheck and self.reads == 2:
                    self.enabled = False
                return self.destination
            return [self.issue]
        if method == 'PATCH' and suffix == '/issues/5':
            self.writes.append(data)
            if self.fail:
                raise OSError('simulated failure')
            self.issue.update(data)
            return self.issue
        raise AssertionError((method, suffix))

    def send(self, metadata=None):
        from heartbeat_policy import send_heartbeat
        return send_heartbeat(self.directory, self.call, lambda: self.enabled,
                              lambda value: value, lambda path, text: path.write_text(text),
                              HOUR, 'pending', metadata)

    def test_delivery_dedup_and_changed_queue(self):
        self.assertEqual(self.send({'dev_queued': 2}), 'sent')
        self.assertEqual(self.send({'dev_queued': 2}), 'sent')
        self.assertEqual(len(self.writes), 1)
        self.assertEqual(self.send({'dev_queued': 1}), 'sent')
        self.assertEqual(len(self.writes), 2)
        self.assertIn('dev_queued: 1', self.writes[-1]['body'])

    def test_private_gate(self):
        self.destination = 'private_required'
        self.assertEqual(self.send(), 'private_required')
        self.assertEqual(self.writes, [])

    def test_consent_recheck(self):
        self.disable_on_recheck = True
        self.assertEqual(self.send(), 'disabled')
        self.assertEqual(self.writes, [])

    def test_retry_after_failure(self):
        self.fail = True
        with self.assertRaises(OSError):
            self.send()
        self.assertFalse((self.directory / 'heartbeat-diagnostics.txt').exists())
        self.fail = False
        self.assertEqual(self.send(), 'sent')
        self.assertEqual(len(self.writes), 2)

    def test_unknown_metadata_never_transmitted(self):
        self.assertEqual(self.send({'token': 'SECRET', 'checkout_sha': 'SECRET'}), 'sent')
        self.assertNotIn('SECRET', self.writes[0]['body'])
