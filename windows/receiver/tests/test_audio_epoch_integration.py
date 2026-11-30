import socket
import unittest
from unittest.mock import patch
from audio_bridge import ObsAudioBridge, decode_packet, HEADER


class EpochIntegrationTests(unittest.TestCase):
    def setUp(self):
        self.bridge = ObsAudioBridge()
        self.addCleanup(self.bridge.close)

    def send(self):
        return self.bridge.submit_pcm(b'\x00' * 4, frame_count=1,
                                      timestamp_ns=0, media_timestamp=True)

    def test_loopback_reset_and_toggle(self):
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as receiver:
            receiver.bind(('127.0.0.1', 0))
            receiver.settimeout(1)
            self.bridge.port = receiver.getsockname()[1]
            self.bridge.set_enabled(True)
            for seq, epoch in [(0, True), (1, False), (2, True), (3, True)]:
                if seq == 2:
                    self.bridge.reset_epoch()
                if seq == 3:
                    self.bridge.set_enabled(False)
                    self.assertFalse(self.send())
                    self.bridge.set_enabled(True)
                self.assertTrue(self.send())
                data, _ = receiver.recvfrom(65535)
                p = decode_packet(data)
                self.assertEqual(HEADER.size, 32)
                self.assertEqual((p.sequence, p.epoch, p.media_timestamp), (seq, epoch, True))
                self.assertEqual(p.timestamp_ns, 0)

    def test_failed_attempt_creates_gap_and_retains_epoch(self):
        with patch.object(self.bridge, '_ensure_socket_locked') as ensure:
            sock = ensure.return_value
            sock.sendto.side_effect = [BlockingIOError(), 36, OSError(), 36]
            self.bridge.set_enabled(True)
            self.assertFalse(self.send())
            self.assertTrue(self.send())
            self.assertFalse(self.send())
            self.assertTrue(self.send())
            packets = [decode_packet(call.args[0]) for call in sock.sendto.call_args_list]
            self.assertEqual([p.sequence for p in packets], [0, 1, 2, 3])
            self.assertEqual([p.epoch for p in packets], [True, True, False, False])
            self.assertEqual(self.bridge.stats.drops, 2)
            self.assertEqual(self.bridge.stats.packets_sent, 2)

    def test_invalid_packet_does_not_consume_sequence(self):
        with patch.object(self.bridge, '_ensure_socket_locked') as ensure:
            self.bridge.set_enabled(True)
            self.assertFalse(self.bridge.submit_pcm(b'x', frame_count=1,
                                                   timestamp_ns=0, media_timestamp=True))
            ensure.return_value.sendto.assert_not_called()
            ensure.return_value.sendto.return_value = 36
            self.assertTrue(self.send())
            p = decode_packet(ensure.return_value.sendto.call_args.args[0])
            self.assertEqual((p.sequence, p.epoch), (0, True))
