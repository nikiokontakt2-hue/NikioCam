import threading
import unittest
import weakref
from preview_slot import LatestFrameSlot
from latest_mailbox import LatestMailbox
from receiver_cleanup import release_session
from video_bridge import ObsVideoBridge
from virtual_camera import VirtualCameraBridge
from unittest.mock import patch


class Frame:
    pass


class FrameOwnershipTests(unittest.TestCase):
    def test_preview_drain_waits_and_releases_before_container(self):
        slot = LatestFrameSlot()
        frame = Frame()
        ref = weakref.ref(frame)
        slot.publish(frame)
        del frame
        entered, resume, closed = (threading.Event() for _ in range(3))
        def render(item):
            entered.set()
            resume.wait(3)
            return True
        class Container:
            def close(self):
                self.released = ref() is None
                closed.set()
        container = Container()
        ui = threading.Thread(target=lambda: slot.consume(0, render))
        owner = threading.Thread(target=lambda: release_session(slot, None, None, container))
        ui.start()
        try:
            self.assertTrue(entered.wait(2))
            owner.start()
            for _ in range(1000):
                if slot.snapshot()['draining']:
                    break
                closed.wait(.001)
            self.assertTrue(slot.snapshot()['draining'])
            self.assertFalse(closed.is_set())
            self.assertEqual(slot.epoch, 1)
            self.assertEqual(slot.publish(Frame()), 1)
            self.assertFalse(slot.consume(0, lambda item: True))
        finally:
            resume.set()
            ui.join(3)
            if owner.ident is not None:
                owner.join(3)
        self.assertTrue(closed.is_set())
        self.assertTrue(container.released)
        self.assertFalse(slot.snapshot()['borrowed'])
        self.assertEqual(slot.publish(Frame()), 2)

    def test_render_failure_releases_borrow(self):
        slot = LatestFrameSlot()
        slot.publish(Frame())
        def fail(item):
            raise RuntimeError('render')
        with self.assertRaises(RuntimeError):
            slot.consume(0, fail)
        self.assertFalse(slot.snapshot()['borrowed'])
        slot.drain()
        self.assertEqual(slot.epoch, 1)

    def test_disable_during_render_does_not_end_borrow(self):
        slot = LatestFrameSlot()
        slot.publish(Frame())
        def render(item):
            slot.set_enabled(False)
            self.assertTrue(slot.snapshot()['borrowed'])
            self.assertFalse(slot.consume(0, lambda _: True))
            return True
        self.assertTrue(slot.consume(0, render))
        slot.drain()
        self.assertEqual(slot.publish(Frame()), 1)
        slot.set_enabled(True)
        self.assertEqual(slot.publish(Frame()), 2)

    def test_mailbox_wake_does_not_borrow(self):
        box = LatestMailbox()
        frame = Frame()
        ref = weakref.ref(frame)
        box.offer(frame)
        del frame
        self.assertTrue(box.wait_ready())
        self.assertEqual(box.reset(), 1)
        self.assertIsNone(ref())
        self.assertEqual(box.take_ready(), (1, None))
        self.assertIsNone(box.take_ready())
        box.close()
        self.assertFalse(box.wait_ready())

    def check_worker_wake_reset(self, bridge):
        self.addCleanup(bridge.close)
        woke, resume = threading.Event(), threading.Event()
        self.addCleanup(resume.set)
        original = bridge._mailbox.wait_ready
        def wait():
            ready = original()
            if ready:
                woke.set()
                resume.wait(3)
            return ready
        with patch.object(bridge._mailbox, 'wait_ready', side_effect=wait):
            with patch.object(bridge, '_publish_frame') as publish:
                frame = Frame()
                ref = weakref.ref(frame)
                bridge.submit_frame(frame)
                del frame
                try:
                    self.assertTrue(woke.wait(2))
                    bridge.reset()
                    self.assertIsNone(ref())
                finally:
                    resume.set()
                self.assertTrue(bridge.close())
                publish.assert_not_called()

    def test_native_reset_before_claim(self):
        bridge = ObsVideoBridge(enabled=False)
        bridge.enabled = True
        self.check_worker_wake_reset(bridge)

    def test_virtual_reset_before_claim(self):
        self.check_worker_wake_reset(VirtualCameraBridge('obs', (8, 4, 60)))

    def check_release_before_reset(self, bridge):
        self.addCleanup(bridge.close)
        entered, resume, reset_done = (threading.Event() for _ in range(3))
        self.addCleanup(resume.set)
        observed = []
        def publish(frame):
            entered.set()
            resume.wait(3)
        bridge._publish_frame = publish
        frame = Frame()
        ref = weakref.ref(frame)
        bridge.submit_frame(frame)
        del frame
        def reset():
            bridge.reset(wait=2)
            observed.append(ref() is None)
            reset_done.set()
        owner = threading.Thread(target=reset)
        try:
            self.assertTrue(entered.wait(2))
            owner.start()
            self.assertFalse(reset_done.wait(.02))
        finally:
            resume.set()
            if owner.ident is not None:
                owner.join(3)
        self.assertTrue(reset_done.is_set())
        self.assertEqual(observed, [True])
        self.assertFalse(bridge.lifecycle_snapshot()['closed'])

    def test_native_release_before_reset(self):
        bridge = ObsVideoBridge(enabled=False)
        bridge.enabled = True
        self.check_release_before_reset(bridge)

    def test_virtual_release_before_reset(self):
        self.check_release_before_reset(VirtualCameraBridge('obs', (8, 4, 60)))
