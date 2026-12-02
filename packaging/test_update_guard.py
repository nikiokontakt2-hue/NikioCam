import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock
from update_guard import load_pair, pair, reservation


class GuardTests(unittest.TestCase):
    def test_explicit_pair_and_persistence(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / 'pair.json'
            with self.assertRaises(ValueError):
                pair(p, 'phone')
            value = pair(p, 'phone', explicit=True)
            self.assertEqual(value, load_pair(p))
            self.assertEqual(value, pair(p, 'phone'))
            with self.assertRaises(ValueError):
                pair(p, 'other', explicit=True)
            self.assertEqual(value, load_pair(p))

    def test_invalid_serials(self):
        with tempfile.TemporaryDirectory() as d:
            for serial in ('unknown', '', 'a;bad', '192.168.1.1:5555'):
                with self.assertRaises(ValueError):
                    pair(Path(d) / 'pair.json', serial, explicit=True)

    def test_malformed_pair(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / 'pair.json'
            p.write_text('{}')
            with self.assertRaises(ValueError):
                load_pair(p)

    def test_reserve_and_release(self):
        v = dict(serial='phone', token='a'*32)
        for action, code in [('RESERVE', 40), ('RELEASE', 41)]:
            run = Mock(side_effect=['phone', 'Broadcast completed: result=%d, data=NIKIO_UPDATE:%s' % (code, v['token'])])
            self.assertTrue(reservation(run, v, action))
            self.assertEqual(run.call_args.args[:3], ('-s', 'phone', 'shell'))

    def test_wrong_ack(self):
        v = dict(serial='phone', token='a'*32)
        for reply in ('result=0', 'result=40', 'result=40 data=NIKIO_UPDATE:' + 'b'*32, 'result=41 data=NIKIO_UPDATE:' + 'a'*32):
            self.assertFalse(reservation(Mock(side_effect=['phone', reply]), v, 'RESERVE'))

    def test_changed_device(self):
        run = Mock(return_value='other')
        with self.assertRaises(ValueError):
            reservation(run, dict(serial='phone', token='a'*32), 'RESERVE')
        run.assert_called_once()
