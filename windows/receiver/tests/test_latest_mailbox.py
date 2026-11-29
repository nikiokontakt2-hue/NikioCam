import threading
import unittest
import weakref
from latest_mailbox import LatestMailbox


class MailboxTests(unittest.TestCase):
    def test_latest_and_exact_drops(self):
        box = LatestMailbox()
        self.assertEqual(box.offer(1), (True, False))
        self.assertEqual(box.offer(2), (True, True))
        self.assertEqual(box.take(), (0, 2))
        self.assertEqual(box.offer(3), (True, False))
        self.assertEqual(box.take(), (0, 3))

    def test_reset_discards_and_wakes(self):
        box = LatestMailbox(); box.offer(1)
        self.assertEqual(box.reset(), 1)
        self.assertEqual(box.take(), (1, None))
        box.offer(2)
        self.assertEqual(box.take(), (1, 2))

    def test_reset_then_frame(self):
        box = LatestMailbox(); box.offer(1); box.reset(); box.offer(2)
        self.assertEqual(box.take(), (1, 2))

    def test_close_terminal(self):
        box = LatestMailbox(); box.offer(1); box.close(); box.reset()
        self.assertIsNone(box.take())
        self.assertEqual(box.offer(2), (False, False))
        box.close()

    def test_waiter_woken_on_reset_and_close(self):
        for operation, expected in (("reset", (1, None)), ("close", None)):
            box = LatestMailbox(); result = []; entered = threading.Event()
            def consume():
                entered.set(); result.append(box.take())
            t = threading.Thread(target=consume, daemon=True); t.start()
            self.assertTrue(entered.wait(1)); getattr(box, operation)()
            t.join(1); self.assertFalse(t.is_alive()); self.assertEqual(result, [expected])

    def test_releases_replaced_and_reset_frames(self):
        class Frame: pass
        box = LatestMailbox(); a = Frame(); ref = weakref.ref(a)
        box.offer(a); del a; box.offer(Frame()); self.assertIsNone(ref())
        b = Frame(); ref = weakref.ref(b); box.offer(b); del b
        box.reset(); self.assertIsNone(ref())

    def test_concurrent_accounting(self):
        box = LatestMailbox(); seen = []; drops = 0
        def consume():
            while True:
                item = box.take()
                if item is None: return
                seen.append(item[1])
                if item[1] == 99999: return
        t = threading.Thread(target=consume, daemon=True); t.start()
        for n in range(100000):
            accepted, replaced = box.offer(n)
            self.assertTrue(accepted); drops += replaced
        t.join(5); box.close()
        self.assertFalse(t.is_alive())
        self.assertEqual(len(seen) + drops, 100000)
        self.assertEqual(seen, sorted(set(seen)))
        self.assertEqual(seen[-1], 99999)

    def test_none_rejected(self):
        with self.assertRaises(ValueError): LatestMailbox().offer(None)
