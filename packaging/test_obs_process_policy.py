import unittest
from obs_process_policy import tasklist_idle, tasklist_status, RECEIVER_BUSY


def row(name='explorer.exe', pid=123):
    return '"%s","%s","Console","1","12,345 K"\r\n' % (name, pid)


class TasklistPolicyTests(unittest.TestCase):
    def test_status_distinguishes_busy_from_unknown(self):
        self.assertEqual(tasklist_status(row()), 'idle')
        self.assertEqual(tasklist_status(row('obs64.exe')), 'busy')
        self.assertEqual(tasklist_status(row('NikioCam.exe')), 'busy')
        self.assertEqual(tasklist_status('ERROR: access denied'), 'unknown')
        self.assertEqual(tasklist_status(row('obs64.exe') + 'broken'), 'unknown')

    def test_receiver_policy_allows_obs_but_not_receiver(self):
        for name in ('obs64.exe', 'obs32.exe', 'OBS.EXE'):
            self.assertEqual(tasklist_status(row(name), RECEIVER_BUSY), 'idle')
            self.assertEqual(tasklist_status(row(name), RECEIVER_BUSY | {name.casefold()}), 'busy')
        self.assertEqual(tasklist_status(row('obs64.exe') + row('NikioCam.exe', 456), RECEIVER_BUSY), 'busy')
        self.assertEqual(tasklist_status(row('CamDroid.exe'), RECEIVER_BUSY), 'busy')
        self.assertEqual(tasklist_status('broken', RECEIVER_BUSY), 'unknown')

    def test_idle_processes(self):
        self.assertTrue(tasklist_idle(row('System Idle Process', 0) + row()))

    def test_all_busy_processes(self):
        for name in ('OBS64.EXE', 'obs32.exe', 'obs.exe', 'NikioCam.exe', 'CamDroid.exe'):
            with self.subTest(name=name):
                self.assertFalse(tasklist_idle(row() + row(name, 456)))

    def test_busy_without_quotes(self):
        self.assertFalse(tasklist_idle('obs64.exe,123,Console,1,123 K\n'))

    def test_empty_and_info(self):
        for value in ('', '  ', 'INFO: No tasks are running which match the specified criteria.', 'ERROR: Access denied.'):
            self.assertFalse(tasklist_idle(value))

    def test_malformed_rows(self):
        for value in ('"broken', '"x","123"', '"x","pid","Console","1","1 K"', row() + 'ERROR: interrupted'):
            self.assertFalse(tasklist_idle(value))

    def test_header_not_data(self):
        self.assertFalse(tasklist_idle('"Image Name","PID","Session Name","Session#","Mem Usage"\n' + row()))

    def test_duplicate_pid(self):
        self.assertFalse(tasklist_idle(row() + row('other.exe', 123)))

    def test_localized_session_and_memory(self):
        self.assertTrue(tasklist_idle('"explorer.exe","123","Konsola","1","12 345 KB"\r\n'))


if __name__ == '__main__':
    unittest.main()
