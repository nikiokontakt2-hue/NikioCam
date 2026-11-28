from __future__ import annotations

import json
import queue
import sys
import threading
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

try:
    import av
except ImportError:
    av = None

try:
    import sounddevice as sd
except ImportError:
    sd = None

try:
    import pyglet
    pyglet.options["debug_gl"] = False
    import pyglet.shapes
    import pyglet.text
    import pyglet.image
    from pyglet.window import key, mouse
except ImportError:
    pyglet = None
    key = None
    mouse = None

from receiver_core import LatestFrameSlot, ReceiverConfig, RelativeDelay, LatencyRecovery
from usb_transport import USB_URL, prepare_usb
from hardware_decode import hardware_options, active_decoder
from stream_health import VideoWatchdog, frame_state
from runtime_policy import RetryBackoff, save_json_atomic
from preview_policy import preview_size, DecodeWindow
from render_policy import update_interval, saved_bool, saved_threads, saved_url, gpu_retry_on_cpu
from instance_guard import InstanceGuard
from virtual_camera import VirtualCameraBridge
from virtual_policy import MODES, PROFILES
from audio_bridge import ObsAudioBridge, DEFAULT_PORT, PCM_CHANNELS, PCM_SAMPLE_RATE
from video_bridge import ObsVideoBridge

APP_TITLE = "NikioCam"
SETTINGS_PATH = Path.home() / ".camdroid_receiver.json"
LEGACY_SETTINGS_PATH = Path.home() / ".wifi_cam_obs_receiver.json"


def _resource_path(relative_path: str) -> Path:
    """Return a bundled PyInstaller resource path or the source-tree path."""
    bundle_root = getattr(sys, "_MEIPASS", None)
    if bundle_root:
        return Path(bundle_root) / relative_path
    return Path(__file__).resolve().parent / relative_path


def _set_windows_app_identity() -> None:
    """Give the packaged host a stable Windows taskbar identity."""
    if sys.platform != "win32":
        return
    try:
        import ctypes
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(
            "CamDroid.Host"
        )
    except Exception:
        pass


@dataclass
class RuntimeStats:
    decoded_frames: int = 0
    decode_fps: float = 0.0
    width: int = 0
    height: int = 0
    codec: str = "-"
    last_frame_at: float = 0.0
    reconnects: int = 0
    audio_codec: str = "-"
    audio_rate: int = 0
    audio_channels: int = 0
    audio_drops: int = 0
    obs_packets: int = 0
    obs_frames: int = 0
    obs_drops: int = 0
    obs_video_frames: int = 0
    obs_video_drops: int = 0
    obs_video_fps: float = 0.0
    relative_delay_ms: Optional[float] = None
    decoder_threads: int = 0
    decoder_backend: str = "—"
    latency_recoveries: int = 0
    stall_recoveries: int = 0
    input_video_mbps: float = 0.0
    decode_ms_per_frame: float = 0.0
    decode_busy_percent: float = 0.0
    gpu_fallbacks: int = 0
    session_first_frame_ms: Optional[float] = None


class AudioMonitor:
    """Optional local speaker monitor. Disabled by default to avoid feedback."""

    def __init__(self) -> None:
        self.available = sd is not None
        self.enabled = False
        self._queue: queue.Queue[bytes] = queue.Queue(maxsize=8)
        self._stop = threading.Event()
        self._wake = threading.Event()
        self._thread: Optional[threading.Thread] = None
        self.drops = 0
        self.last_error = ""

    def start(self) -> None:
        if not self.available or (self._thread and self._thread.is_alive()):
            return
        self._stop.clear()
        self._thread = threading.Thread(target=self._run, name="wifi-cam-audio-monitor", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        self._wake.set()
        if self._thread and self._thread is not threading.current_thread():
            self._thread.join(timeout=1.0)
        self._thread = None
        self._clear_queue()

    def set_enabled(self, enabled: bool) -> None:
        self.enabled = bool(enabled and self.available)
        if self.enabled:
            self.start()
            self._wake.set()
        else:
            self._clear_queue()
            self._wake.set()

    def submit_pcm(self, pcm: bytes) -> None:
        if not self.enabled or not self.available or not pcm:
            return
        try:
            self._queue.put_nowait(pcm)
        except queue.Full:
            try:
                self._queue.get_nowait()
            except queue.Empty:
                pass
            self.drops += 1
            try:
                self._queue.put_nowait(pcm)
            except queue.Full:
                self.drops += 1

    def _clear_queue(self) -> None:
        while True:
            try:
                self._queue.get_nowait()
            except queue.Empty:
                break

    def _run(self) -> None:
        while not self._stop.is_set():
            if not self.enabled:
                self._wake.wait(0.2)
                self._wake.clear()
                continue
            try:
                with sd.RawOutputStream(
                    samplerate=PCM_SAMPLE_RATE,
                    channels=PCM_CHANNELS,
                    dtype="int16",
                    latency="low",
                    blocksize=0,
                ) as stream:
                    while self.enabled and not self._stop.is_set():
                        try:
                            pcm = self._queue.get(timeout=0.15)
                        except queue.Empty:
                            continue
                        stream.write(pcm)
            except Exception as exc:
                self.last_error = str(exc)
                self.enabled = False
                self._clear_queue()


class AudioPcmRouter:
    """Decode-side PCM fan-out for OBS bridge and optional PC monitoring.

    AAC is resampled exactly once to packed stereo s16/48 kHz. The same PCM block
    then goes to the localhost OBS bridge and, only when requested, to speakers.
    """

    def __init__(self, monitor: AudioMonitor, obs_bridge: ObsAudioBridge) -> None:
        self.monitor = monitor
        self.obs_bridge = obs_bridge
        self._resampler = None
        self.last_error = ""

    @property
    def enabled(self) -> bool:
        return bool(self.monitor.enabled or self.obs_bridge.enabled)

    def reset(self) -> None:
        self._resampler = None
        self.monitor._clear_queue()
        self.last_error = ""

    @staticmethod
    def _timestamp_ns(frame) -> tuple[int, bool]:
        try:
            if frame.pts is not None and frame.time_base is not None:
                return int(float(frame.pts * frame.time_base) * 1_000_000_000), True
        except Exception:
            pass
        return time.monotonic_ns(), False

    def submit(self, frame) -> None:
        if not self.enabled or av is None:
            return
        try:
            if self._resampler is None:
                self._resampler = av.AudioResampler(
                    format="s16", layout="stereo", rate=PCM_SAMPLE_RATE
                )
            output_frames = self._resampler.resample(frame)
            if output_frames is None:
                return
            if not isinstance(output_frames, (list, tuple)):
                output_frames = [output_frames]
            for out in output_frames:
                frame_count = int(out.samples)
                byte_count = frame_count * PCM_CHANNELS * 2
                pcm = bytes(out.planes[0])[:byte_count]
                if not pcm:
                    continue
                timestamp_ns, media_timestamp = self._timestamp_ns(out)
                if self.obs_bridge.enabled:
                    self.obs_bridge.submit_pcm(
                        pcm,
                        frame_count=frame_count,
                        timestamp_ns=timestamp_ns,
                        media_timestamp=media_timestamp,
                    )
                if self.monitor.enabled:
                    self.monitor.submit_pcm(pcm)
        except Exception as exc:
            self.last_error = str(exc)


class LatencyReconnect(Exception):
    """Intentional reconnect; not a decoder failure."""


class VideoStallReconnect(Exception):
    """No fresh decoded video despite incoming packets."""


class ReceiverWorker(threading.Thread):
    def __init__(self, config: ReceiverConfig, slot: LatestFrameSlot, events: queue.Queue, audio_router: AudioPcmRouter, video_bridge: ObsVideoBridge):
        super().__init__(name="wifi-cam-rtsp-receiver", daemon=True)
        self.config = config
        self.slot = slot
        self.events = events
        self.audio_router = audio_router
        self.video_bridge = video_bridge
        self.stop_event = threading.Event()
        self.container = None
        self.stats = RuntimeStats()
        self.try_gpu = config.hardware_decode
        self.gpu_fallback = False
        self.failure_stage = "transport"
        self.retry_backoff = RetryBackoff()
        self.healthy_since = None
        self.latency_recovery = LatencyRecovery() if config.latency_recovery else None

    def stop(self) -> None:
        # PyAV container belongs to the decode thread. Closing it concurrently with
        # demux/decode may crash the process; bounded RTSP timeouts let the owner exit.
        self.stop_event.set()

    def emit(self, kind: str, payload) -> None:
        try:
            self.events.put_nowait((kind, payload))
        except queue.Full:
            pass

    def run(self) -> None:
        if av is None:
            self.emit("fatal", "Brak PyAV. Najpierw uruchom skrypt instalacyjny.")
            return

        self.emit("status", "Łączenie RTSP/TCP…")
        while not self.stop_event.is_set():
            self.healthy_since = None
            self.failure_stage = "transport"
            try:
                if self.config.auto_usb and self.config.normalized_url == USB_URL:
                    self.emit("status", "Przygotowywanie USB (ADB)…")
                    prepare_usb()
                if self.stop_event.is_set():
                    break
                self._receive_once()
                if not self.stop_event.is_set():
                    raise RuntimeError("Strumień zakończony")
            except VideoStallReconnect:
                if self.stop_event.is_set():
                    break
                self.stats.reconnects += 1
                self.stats.stall_recoveries += 1
                self.emit("stats", RuntimeStats(**vars(self.stats)))
                self.emit("status", "Brak nowych klatek: odświeżam RTSP…")
            except LatencyReconnect:
                if self.stop_event.is_set():
                    break
                self.stats.reconnects += 1
                self.emit("status", "Narastające opóźnienie: odświeżam połączenie RTSP…")
            except Exception as exc:
                if self.stop_event.is_set():
                    break
                self.stats.reconnects += 1
                if self.try_gpu and gpu_retry_on_cpu(self.failure_stage):
                    self.try_gpu = False
                    self.gpu_fallback = True
                    self.stats.gpu_fallbacks += 1
                    self.emit("status", "Błąd dekodera GPU; ponawiam przez CPU.")
                # Exception text may contain the full RTSP URL or ADB serial.
                self.emit("status", f"Ponowne łączenie RTSP… {type(exc).__name__} ({self.failure_stage})")
            finally:
                # Drop retained decoded surfaces before destroying the hardware decoder.
                self.slot.clear()
                self.audio_router.reset()
                self.video_bridge.reset()
                container, self.container = self.container, None
                if container is not None:
                    try:
                        container.close()
                    except Exception:
                        pass
            if not self.stop_event.is_set():
                self.emit("audio_track", False)
                self.emit("reset_preview", None)
                self.stats.last_frame_at = 0.0
                self.stats.session_first_frame_ms = None
                self.stats.audio_codec = "-"
                self.stats.audio_rate = self.stats.audio_channels = 0
                self.stats.decode_fps = 0.0
                self.stats.input_video_mbps = 0.0
                self.stats.decode_ms_per_frame = 0.0
                self.stats.decode_busy_percent = 0.0
                self.stats.obs_video_fps = 0.0
                self.stats.relative_delay_ms = None
                self.emit("stats", RuntimeStats(**vars(self.stats)))
                healthy = 0.0 if self.healthy_since is None else max(0.0, time.monotonic() - self.healthy_since)
                delay_s = self.retry_backoff.next_delay(healthy)
                self.stop_event.wait(max(1.0, delay_s) if self.config.auto_usb else delay_s)
        self.emit("status", "Odbiornik zatrzymany")

    def _receive_once(self) -> None:
        connection_started = time.monotonic()
        self.failure_stage = "gpu_setup" if self.try_gpu else "transport"
        extra = hardware_options(av) if self.try_gpu else {}
        self.failure_stage = "transport"
        self.container = av.open(
            self.config.normalized_url,
            mode="r",
            options=self.config.ffmpeg_options,
            timeout=(4.0, 4.0),
            **extra,
        )

        video_stream = next((s for s in self.container.streams if s.type == "video"), None)
        audio_stream = next((s for s in self.container.streams if s.type == "audio"), None)
        if video_stream is None:
            raise RuntimeError("RTSP połączone, ale brak ścieżki wideo")

        if not self.try_gpu:
            try:
                video_stream.codec_context.thread_count = self.config.decoder_threads
                video_stream.codec_context.thread_type = "SLICE"
            except Exception:
                pass

        self.stats.decoder_threads = int(video_stream.codec_context.thread_count or 0)
        self.stats.decoder_backend = "GPU: oczekiwanie" if self.try_gpu else ("CPU (awaryjnie)" if self.gpu_fallback else "CPU")
        delay = RelativeDelay()
        if self.latency_recovery is not None:
            self.latency_recovery.new_connection()
        self.stats.relative_delay_ms = None
        self.stats.codec = video_stream.codec_context.name or "H.264"
        if audio_stream is not None:
            self.stats.audio_codec = audio_stream.codec_context.name or "AAC"
            self.stats.audio_rate = int(getattr(audio_stream.codec_context, "sample_rate", 0) or 0)
            channels = getattr(audio_stream.codec_context, "channels", None)
            if channels is None:
                layout = getattr(audio_stream.codec_context, "layout", None)
                channels = getattr(layout, "nb_channels", 0) if layout is not None else 0
            self.stats.audio_channels = int(channels or 0)
            self.emit("audio_track", True)
            self.emit("status", "RTSP/TCP połączone • obraz + dźwięk AAC")
        else:
            self.stats.audio_codec = "-"
            self.stats.audio_rate = 0
            self.stats.audio_channels = 0
            self.emit("audio_track", False)
            self.emit("status", "RTSP/TCP połączone • tylko obraz")

        self.audio_router.reset()
        count_window = 0
        decode_window = DecodeWindow()
        window_started = time.monotonic()
        watchdog = VideoWatchdog(window_started)
        streams = [video_stream] + ([audio_stream] if audio_stream is not None else [])

        for packet in self.container.demux(streams):
            if self.stop_event.is_set():
                break
            if packet.stream.type == "video":
                self.video_bridge.note_video_packet()
                decode_started = time.perf_counter()
                self.failure_stage = "decode"
                frames = packet.decode()
                self.failure_stage = "transport"
                decode_window.packet(int(packet.size or 0), time.perf_counter() - decode_started, len(frames))
                if frames and self.try_gpu:
                    self.stats.decoder_backend = active_decoder(video_stream.codec_context, True)
                for frame in frames:
                    if self.stop_event.is_set():
                        break
                    self.slot.publish(frame)
                    self.video_bridge.submit_frame(frame)
                    self.stats.decoded_frames += 1
                    self.stats.width = frame.width
                    self.stats.height = frame.height
                    self.stats.last_frame_at = time.monotonic()
                    watchdog.frame(self.stats.last_frame_at)
                    if self.healthy_since is None:
                        self.healthy_since = self.stats.last_frame_at
                        self.stats.session_first_frame_ms = (self.healthy_since - connection_started) * 1000
                    self.stats.relative_delay_ms = delay.observe(frame.time, self.stats.last_frame_at)
                    if self.latency_recovery is not None:
                        self.latency_recovery.observe(self.stats.relative_delay_ms)
                    count_window += 1
            elif packet.stream.type == "audio" and self.audio_router.enabled:
                try:
                    for frame in packet.decode():
                        if self.stop_event.is_set():
                            break
                        self.audio_router.submit(frame)
                except Exception as exc:
                    self.audio_router.last_error = type(exc).__name__

            now = time.monotonic()
            if not self.stop_event.is_set() and watchdog.stalled(now):
                raise VideoStallReconnect()
            elapsed = now - window_started
            if elapsed >= 1.0:
                self.stats.decode_fps = count_window / elapsed
                (self.stats.input_video_mbps, self.stats.decode_ms_per_frame,
                 self.stats.decode_busy_percent) = decode_window.metrics(elapsed)
                decode_window.reset()
                count_window = 0
                window_started = now
                self.stats.audio_drops = self.audio_router.monitor.drops
                bridge_stats = self.audio_router.obs_bridge.stats
                self.stats.obs_packets = bridge_stats.packets_sent
                self.stats.obs_frames = bridge_stats.frames_sent
                self.stats.obs_drops = bridge_stats.drops
                video_stats = self.video_bridge.snapshot_stats()
                self.stats.obs_video_frames = video_stats.frames_published
                self.stats.obs_video_drops = video_stats.frames_dropped
                self.stats.obs_video_fps = video_stats.publish_fps
                self.emit("stats", RuntimeStats(**vars(self.stats)))
                if (self.latency_recovery is not None and not self.stop_event.is_set()
                        and self.latency_recovery.finish_window(now)):
                    self.stats.latency_recoveries = self.latency_recovery.count
                    self.emit("stats", RuntimeStats(**vars(self.stats)))
                    raise LatencyReconnect()




class UnifiedReceiverWindow:
    """Single-window low-latency receiver with a cached OpenGL control overlay.

    The video path stays hot at 30/60 fps. UI geometry/text objects are created once
    and only their text is refreshed a few times per second, avoiding the expensive
    per-frame Label/Rectangle allocation that reduced the unified preview to ~30 fps.
    """

    PALETTES = {
        "dark": {
            "panel": (13, 17, 23),
            "panel_alpha": 238,
            "field": (22, 27, 34),
            "text": (240, 243, 246, 255),
            "muted": (150, 159, 171, 255),
            "accent": (47, 129, 247),
            "button": (33, 38, 45),
            "border": (63, 70, 80),
        },
        "light": {
            "panel": (246, 248, 250),
            "panel_alpha": 242,
            "field": (255, 255, 255),
            "text": (31, 35, 40, 255),
            "muted": (101, 109, 118, 255),
            "accent": (9, 105, 218),
            "button": (234, 238, 242),
            "border": (208, 215, 222),
        },
    }

    def __init__(self) -> None:
        if pyglet is None:
            raise RuntimeError("Brak pyglet. Uruchom skrypt instalacyjny.")
        if av is None:
            raise RuntimeError("Brak PyAV. Uruchom skrypt instalacyjny.")

        self.settings = self._load_settings()
        self.theme_name = self.settings.get("theme", "dark")
        if not isinstance(self.theme_name, str) or self.theme_name not in self.PALETTES:
            self.theme_name = "dark"
        self.url_text = saved_url(self.settings, "rtsp://192.168.0.5:8554/")
        self.preview_enabled = saved_bool(self.settings, "preview_enabled", True)
        self.eco_preview = saved_bool(self.settings, "eco_preview", False)
        self._last_preview_at = 0.0
        self._last_preview_arrival = 0.0
        self.window_hidden = False
        self.auto_usb = saved_bool(self.settings, "auto_usb", False)
        self.hardware_decode = saved_bool(self.settings, "hardware_decode", False)
        self.latency_recovery_enabled = saved_bool(self.settings, "latency_recovery", False)
        self.decoder_threads = saved_threads(self.settings)
        mode = self.settings.get("video_output", "bridge")
        self.video_output = mode if mode in MODES else "bridge"
        profile = self.settings.get("virtual_profile", 0)
        self.virtual_profile = profile if type(profile) is int and 0 <= profile < len(PROFILES) else 0

        self.window = pyglet.window.Window(
            width=1280,
            height=720,
            caption=APP_TITLE,
            resizable=True,
            vsync=False,
        )

        # Use native-sized Windows icons. Supplying multiple sizes prevents
        # Windows from shrinking a large 1024px image into a nearly invisible
        # 16px title-bar icon.
        self._app_icons = []
        try:
            for icon_size in (16, 32, 48, 64):
                icon_path = _resource_path(f"assets/CamDroid-{icon_size}.png")
                if icon_path.exists():
                    self._app_icons.append(pyglet.image.load(str(icon_path)))
            if self._app_icons:
                self.window.set_icon(*self._app_icons)
        except Exception:
            self._app_icons = []
        # A janela acompanha a orientação do vídeo. Um mínimo quadrado/baixo evita
        # que a restrição antiga 720x405 impeça o formato 9:16 no modo retrato.
        self.window.set_minimum_size(520, 445)
        self.slot = LatestFrameSlot(enabled=self.preview_enabled and not self.window_hidden)
        self.events: queue.Queue = queue.Queue(maxsize=100)
        self.audio_monitor = AudioMonitor()
        self.obs_audio_bridge = ObsAudioBridge(port=DEFAULT_PORT)
        self.obs_video_bridge = self._new_video_output()
        self.obs_audio_bridge.set_enabled(saved_bool(self.settings, "obs_audio", True))
        self.audio_monitor.set_enabled(saved_bool(self.settings, "pc_monitor", False))
        self.audio_router = AudioPcmRouter(self.audio_monitor, self.obs_audio_bridge)
        self.worker: Optional[ReceiverWorker] = None
        self.stopping_worker = False
        self.closing = False
        self.last_stats = RuntimeStats()
        self.has_audio_track = False

        self.controls_visible = True
        self.editing_url = False
        self.status_text = "Gotowy do połączenia"
        self.hitboxes: dict[str, tuple[int, int, int, int]] = {}

        self.texture = None
        self.texture_w = 0
        self.texture_h = 0
        self._video_orientation: Optional[str] = None
        self._preview_crop = (0, 0, 0, 0)
        self._preview_texture = None
        self._aspect_probe_last = 0.0
        self._aspect_candidate: Optional[str] = None
        self._aspect_candidate_hits = 0
        self.last_seq = 0
        self.display_fps = 0.0
        self.handoff_ms = 0.0
        self.upload_ms = 0.0
        self.overwritten = 0
        self._frame_count = 0
        self._fps_started = time.perf_counter()
        self._last_audio_error = ""

        # Cached overlay. Rebuilding text/shapes every video frame was the cause of
        # the ~30-35 fps regression in the first unified-window implementation.
        self.ui_batch = None
        self.ui_objects = []
        self.ui_labels: dict[str, object] = {}
        self.ui_rects: dict[str, object] = {}
        self._ui_dirty = True
        self._last_ui_refresh = 0.0

        self.window.push_handlers(self)
        self._update_interval = 0.1
        pyglet.clock.schedule_interval(self.update, self._update_interval)

    def _load_settings(self) -> dict:
        for path in (SETTINGS_PATH, LEGACY_SETTINGS_PATH):
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
                if not isinstance(data, dict):
                    continue
                if path == LEGACY_SETTINGS_PATH and not SETTINGS_PATH.exists():
                    try:
                        save_json_atomic(SETTINGS_PATH, data)
                    except Exception:
                        pass
                return data
            except Exception:
                continue
        return {}

    def _save_settings(self) -> None:
        try:
            save_json_atomic(SETTINGS_PATH, {
                        "theme": self.theme_name,
                        "preview_enabled": self.preview_enabled,
                        "eco_preview": self.eco_preview,
                        "auto_usb": self.auto_usb,
                        "hardware_decode": self.hardware_decode,
                        "latency_recovery": self.latency_recovery_enabled,
                        "decoder_threads": self.decoder_threads,
                        "video_output": self.video_output,
                        "virtual_profile": self.virtual_profile,
                        "url": self.url_text,
                        "obs_audio": self.obs_audio_bridge.enabled if hasattr(self, "obs_audio_bridge") else True,
                        "pc_monitor": self.audio_monitor.enabled if hasattr(self, "audio_monitor") else False,
                    })
        except Exception:
            pass

    def _new_video_output(self):
        if self.video_output == "bridge":
            bridge = ObsVideoBridge(enabled=False)
            bridge.enabled = True
            return bridge
        return VirtualCameraBridge(self.video_output, PROFILES[self.virtual_profile])

    def _change_video_output(self, profile_only=False):
        if self.closing or self.stopping_worker or (self.worker and self.worker.is_alive()):
            self.status_text = "Rozłącz odbiornik przed zmianą wyjścia obrazu."
            return
        if profile_only and self.video_output == "bridge":
            self.status_text = "Najpierw wybierz kamerę Windows jako wyjście."
            return
        if not self.obs_video_bridge.close(wait=0.1):
            self.status_text = "Poprzednie wyjście jeszcze się zamyka. Ponów."
            return
        if profile_only:
            self.virtual_profile = (self.virtual_profile + 1) % len(PROFILES)
        else:
            self.video_output = MODES[(MODES.index(self.video_output) + 1) % len(MODES)]
        self.obs_video_bridge = self._new_video_output()
        self.status_text = "Wyjście obrazu zmienione. Połącz telefon."
        self._save_settings()
        self._ui_dirty = True

    @property
    def palette(self) -> dict:
        return self.PALETTES[self.theme_name]

    def update(self, _dt: float) -> None:
        interval = update_interval(active=bool(self.worker and self.worker.is_alive()),
                                   preview=self.preview_enabled, hidden=self.window_hidden,
                                   eco=self.eco_preview, closing=self.closing or self.stopping_worker)
        if interval != self._update_interval:
            pyglet.clock.unschedule(self.update)
            self._update_interval = interval
            pyglet.clock.schedule_interval(self.update, interval)
        if self.closing:
            if self.worker is not None and self.worker.is_alive():
                self._draw_if_dirty(_dt)
                return
            if not self.obs_video_bridge.close(wait=0.0):
                self._draw_if_dirty(_dt)
                return
            self.audio_monitor.stop()
            self.obs_audio_bridge.close()
            pyglet.clock.unschedule(self.update)
            self.window.close()
            pyglet.app.exit()
            return
        if self.stopping_worker:
            if self.worker is None or not self.worker.is_alive():
                self.worker = None
                self.stopping_worker = False
                self.status_text = "Rozłączono"
                self._clear_preview()
                self.has_audio_track = False
                self.last_stats = RuntimeStats()
                self._ui_dirty = True
            # Ignore any queued events from the retiring connection.
        else:
            self._poll_events()
        now = time.monotonic()
        preview_due = not self.eco_preview or now - self._last_preview_at >= 1 / 30.0
        frame_changed = self._consume_latest_frame() if self.preview_enabled and not self.window_hidden and not self.stopping_worker and preview_due else False
        if frame_changed:
            self._last_preview_at = now
            self._last_preview_arrival = now
        elif self.texture is not None and now - self._last_preview_arrival >= 2.0:
            self._clear_preview()
        ui_changed = False

        audio_error = self.audio_router.last_error or self.audio_monitor.last_error
        if audio_error and audio_error != self._last_audio_error:
            self._last_audio_error = audio_error
            self.status_text = "Dźwięk: " + audio_error[:100]
            self._ui_dirty = True
            ui_changed = True

        now = time.monotonic()
        if not self.window_hidden and now - self._last_ui_refresh >= 0.25:
            self._last_ui_refresh = now
            if self._ui_dirty:
                self._rebuild_ui_cache()
            else:
                self._refresh_ui_text()
            ui_changed = True

        # Let pyglet redraw only when there is a new frame or changed UI. The old
        # implementation invalidated at 120 Hz even when nothing changed.
        if frame_changed or ui_changed:
            self.window.invalid = True
        self._draw_if_dirty(_dt)

    def _draw_if_dirty(self, dt: float) -> None:
        if not self.window_hidden and self.window.invalid:
            self.window.invalid = False
            self.window.draw(dt)

    def on_expose(self):
        self.window.invalid = True

    def _poll_events(self) -> None:
        while True:
            try:
                kind, payload = self.events.get_nowait()
            except queue.Empty:
                break
            if kind == "status":
                self.status_text = str(payload)
            elif kind == "stats":
                self.last_stats = payload
            elif kind == "audio_track":
                self.has_audio_track = bool(payload)
            elif kind == "reset_preview":
                self._clear_preview()
            elif kind == "fatal":
                self.status_text = str(payload)
                self.stop_receiver()

    def _clear_preview(self) -> None:
        self.texture = None
        self._preview_texture = None
        self.texture_w = self.texture_h = 0
        self.display_fps = self.handoff_ms = self.upload_ms = 0.0
        self._frame_count = 0
        self._fps_started = time.perf_counter()
        self._last_preview_at = 0.0
        self.window.invalid = True

    def _consume_latest_frame(self) -> bool:
        item = self.slot.take_if_new(self.last_seq)
        if item is None:
            return False
        seq, frame, decoded_at, overwritten = item
        self.last_seq = seq
        started = time.perf_counter()
        try:
            width, height = preview_size(frame.width, frame.height, self.eco_preview)
            rgb = frame.reformat(width=width, height=height, format="rgb24")
            plane = rgb.planes[0]
            raw_rgb = bytes(plane)
            line_size = int(plane.line_size)
            image = pyglet.image.ImageData(
                rgb.width, rgb.height, "RGB", raw_rgb, pitch=-line_size
            )
            texture_changed = self.texture is None or self.texture_w != rgb.width or self.texture_h != rgb.height
            if texture_changed:
                self.texture = pyglet.image.Texture.create(rgb.width, rgb.height)
                self.texture_w, self.texture_h = rgb.width, rgb.height
                self._preview_crop = (0, 0, rgb.width, rgb.height)
                self._preview_texture = self.texture
                self._video_orientation = None
                self._aspect_candidate = None
                self._aspect_candidate_hits = 0
                self._aspect_probe_last = 0.0
            self.texture.blit_into(image, 0, 0, 0)
            self._sync_window_to_visible_video(
                rgb.width, rgb.height, raw_rgb, line_size, force=texture_changed
            )
        except Exception as exc:
            self.status_text = f"Błąd podglądu OpenGL: {exc}"
            self._ui_dirty = True
            return False

        now = time.perf_counter()
        self.handoff_ms = max(0.0, (time.monotonic() - decoded_at) * 1000.0)
        self.upload_ms = max(0.0, (now - started) * 1000.0)
        self.overwritten = overwritten
        self._frame_count += 1
        elapsed = now - self._fps_started
        if elapsed >= 1.0:
            self.display_fps = self._frame_count / elapsed
            self._frame_count = 0
            self._fps_started = now
        return True

    def on_hide(self):
        self.window_hidden = True
        self.slot.set_enabled(False)
        self._clear_preview()

    def on_show(self):
        self.window_hidden = False
        self.window.invalid = True
        self.slot.set_enabled(self.preview_enabled and not self.stopping_worker and not self.closing)
        self._last_preview_at = 0.0
        self._frame_count = 0
        self._fps_started = time.perf_counter()
        self._ui_dirty = True

    def on_draw(self) -> None:
        self.window.clear()
        self._draw_video()
        if self._ui_dirty:
            self._rebuild_ui_cache()
        if self.ui_batch is not None:
            self.ui_batch.draw()

    def on_resize(self, _width: int, _height: int):
        self._ui_dirty = True
        self.window.invalid = True
        return None

    def _screen_size(self) -> tuple[int, int]:
        """Return the current/default screen size without making display lookup fatal."""
        try:
            display = pyglet.display.get_display()
            screen = display.get_default_screen()
            return max(1, int(screen.width)), max(1, int(screen.height))
        except Exception:
            return 1920, 1080

    @staticmethod
    def _aspect_window_size(video_w: int, video_h: int, screen_w: int, screen_h: int) -> tuple[int, int]:
        """Choose a comfortable client size with exactly the video's aspect ratio.

        Landscape keeps the familiar 1280x720 ceiling. Portrait uses up to 960 px
        of client height, which becomes 540x960 for a 9:16 stream on a 1080p
        desktop. On smaller displays the same ratio is scaled down to fit.
        """
        video_w = max(1, int(video_w))
        video_h = max(1, int(video_h))
        screen_w = max(1, int(screen_w))
        screen_h = max(1, int(screen_h))
        aspect = video_w / video_h

        # Leave room for title bar/taskbar instead of trying to occupy the full
        # physical screen. These are client-area sizes; the OS adds decorations.
        usable_w = max(360, screen_w - 120)
        usable_h = max(360, screen_h - 120)

        if video_h > video_w:
            target_h = min(960, usable_h)
            target_w = max(1, int(round(target_h * aspect)))
            if target_w > usable_w:
                target_w = usable_w
                target_h = max(1, int(round(target_w / aspect)))
        else:
            target_w = min(1280, usable_w)
            target_h = max(1, int(round(target_w / aspect)))
            if target_h > usable_h:
                target_h = usable_h
                target_w = max(1, int(round(target_h * aspect)))

        return target_w, target_h

    @staticmethod
    def _column_is_black(raw_rgb: bytes, width: int, height: int, stride: int, x: int) -> bool:
        """Return True when a sampled RGB column is effectively a uniform black bar."""
        if not raw_rgb or width <= 0 or height <= 0 or stride < width * 3:
            return False
        x = max(0, min(width - 1, int(x)))
        # Avoid only checking the very top/bottom where a real scene can be dark.
        samples = (0.08, 0.18, 0.30, 0.42, 0.50, 0.58, 0.70, 0.82, 0.92)
        dark = 0
        for fy in samples:
            y = min(height - 1, max(0, int(height * fy)))
            off = y * stride + x * 3
            if off + 2 >= len(raw_rgb):
                continue
            r = raw_rgb[off]
            g = raw_rgb[off + 1]
            b = raw_rgb[off + 2]
            # Encoder letterbox bars are essentially zero. Keep this threshold low
            # so a genuinely dark room is not mistaken for a bar.
            if max(r, g, b) <= 12 and (r + g + b) <= 24:
                dark += 1
        return dark >= 8

    @staticmethod
    def _row_is_black(raw_rgb: bytes, width: int, height: int, stride: int, y: int) -> bool:
        """Return True when a sampled RGB row is effectively a uniform black bar."""
        if not raw_rgb or width <= 0 or height <= 0 or stride < width * 3:
            return False
        y = max(0, min(height - 1, int(y)))
        samples = (0.08, 0.18, 0.30, 0.42, 0.50, 0.58, 0.70, 0.82, 0.92)
        dark = 0
        valid = 0
        for fx in samples:
            x = min(width - 1, max(0, int(width * fx)))
            off = y * stride + x * 3
            if off + 2 >= len(raw_rgb):
                continue
            valid += 1
            r = raw_rgb[off]
            g = raw_rgb[off + 1]
            b = raw_rgb[off + 2]
            if max(r, g, b) <= 12 and (r + g + b) <= 24:
                dark += 1
        return valid >= 8 and dark >= 8

    @classmethod
    def _looks_like_letterboxed_landscape(
        cls, raw_rgb: bytes, width: int, height: int, stride: int
    ) -> bool:
        """Detect a centered 16:9 landscape image inside a portrait frame.

        Some Camera2 rotation paths keep the encoded stream at 720x1280/1080x1920
        after rotating the phone back to landscape. The actual landscape image is
        then centered vertically with black bars above and below.
        """
        if height <= width or width <= 0:
            return False

        expected_content_h = int(round(width * 9.0 / 16.0))
        if expected_content_h <= 0 or expected_content_h >= height:
            return False

        expected_top = (height - expected_content_h) // 2
        expected_bottom = expected_top + expected_content_h - 1
        margin = max(8, height // 100)

        top_probes = (
            margin,
            max(margin, expected_top // 2),
            max(margin, expected_top - margin),
        )
        bottom_probes = (
            min(height - 1 - margin, expected_bottom + margin),
            min(height - 1 - margin, (expected_bottom + height) // 2),
            height - 1 - margin,
        )

        top_black = sum(
            cls._row_is_black(raw_rgb, width, height, stride, y)
            for y in top_probes
        )
        bottom_black = sum(
            cls._row_is_black(raw_rgb, width, height, stride, y)
            for y in bottom_probes
        )
        if top_black < 2 or bottom_black < 2:
            return False

        content_probes = (
            expected_top + max(2, margin),
            height // 2,
            expected_bottom - max(2, margin),
        )
        active = sum(
            not cls._row_is_black(raw_rgb, width, height, stride, y)
            for y in content_probes
        )
        return active >= 1

    @classmethod
    def _looks_like_letterboxed_portrait(
        cls, raw_rgb: bytes, width: int, height: int, stride: int
    ) -> bool:
        """Detect Android's portrait-inside-landscape output without touching Android.

        On this pipeline the encoded frame can remain 1280x720/1920x1080 while the
        rotated 9:16 camera image is centered inside it with true black side bars.
        Width/height alone therefore cannot identify portrait mode.
        """
        if width <= height or height <= 0:
            return False
        # A centered 9:16 image inside a 16:9 frame leaves very wide side bars.
        expected_content_w = int(round(height * 9.0 / 16.0))
        if expected_content_w <= 0 or expected_content_w >= width:
            return False
        expected_left = (width - expected_content_w) // 2
        expected_right = expected_left + expected_content_w - 1
        margin = max(8, width // 100)

        # Probe several points well inside each expected bar and just inside the
        # expected image. Requiring symmetric black bars makes false positives rare.
        left_probes = (
            margin,
            max(margin, expected_left // 2),
            max(margin, expected_left - margin),
        )
        right_probes = (
            min(width - 1 - margin, expected_right + margin),
            min(width - 1 - margin, (expected_right + width) // 2),
            width - 1 - margin,
        )
        left_black = sum(cls._column_is_black(raw_rgb, width, height, stride, x) for x in left_probes)
        right_black = sum(cls._column_is_black(raw_rgb, width, height, stride, x) for x in right_probes)
        if left_black < 2 or right_black < 2:
            return False

        # At least one column inside the expected content should not be a black bar.
        content_probes = (
            expected_left + max(2, margin),
            width // 2,
            expected_right - max(2, margin),
        )
        active = sum(not cls._column_is_black(raw_rgb, width, height, stride, x) for x in content_probes)
        return active >= 1

    def _apply_preview_geometry(
        self, orientation: str, crop_x: int, crop_y: int, crop_w: int, crop_h: int
    ) -> None:
        crop_w = max(1, int(crop_w))
        crop_h = max(1, int(crop_h))
        crop_x = max(0, int(crop_x))
        crop_y = max(0, int(crop_y))
        crop = (crop_x, crop_y, crop_w, crop_h)
        crop_changed = crop != self._preview_crop
        orientation_changed = orientation != self._video_orientation
        if not crop_changed and not orientation_changed:
            return

        self._preview_crop = crop
        self._video_orientation = orientation
        if self.texture is not None:
            if crop_x == 0 and crop_y == 0 and crop_w == self.texture_w and crop_h == self.texture_h:
                self._preview_texture = self.texture
            else:
                try:
                    self._preview_texture = self.texture.get_region(crop_x, crop_y, crop_w, crop_h)
                except Exception:
                    self._preview_texture = self.texture

        if orientation_changed:
            screen_w, screen_h = self._screen_size()
            target_w, target_h = self._aspect_window_size(crop_w, crop_h, screen_w, screen_h)
            try:
                self.window.set_size(target_w, target_h)
            except Exception:
                pass
        self._ui_dirty = True
        self.window.invalid = True

    def _sync_window_to_visible_video(
        self,
        video_w: int,
        video_h: int,
        raw_rgb: bytes,
        line_size: int,
        *,
        force: bool = False,
    ) -> None:
        """Follow the *visible* camera orientation, not just encoded dimensions.

        Some Android rotations keep the encoded dimensions from the previous
        orientation. This can produce either a 9:16 image inside a 16:9 frame
        (black side bars) or a 16:9 image inside a 9:16 frame (black top/bottom
        bars). Detect the visible picture in both directions and crop only the bars
        for the local preview. OBS uses the matching logic in video_bridge.py.
        """
        if video_w <= 0 or video_h <= 0:
            return
        now = time.monotonic()
        if not force and now - self._aspect_probe_last < 0.15:
            return
        self._aspect_probe_last = now

        if video_h > video_w:
            if self._looks_like_letterboxed_landscape(raw_rgb, video_w, video_h, line_size):
                candidate = "landscape_letterbox"
            else:
                candidate = "portrait"
        elif self._looks_like_letterboxed_portrait(raw_rgb, video_w, video_h, line_size):
            candidate = "portrait_letterbox"
        else:
            candidate = "landscape"

        if candidate == self._aspect_candidate:
            self._aspect_candidate_hits += 1
        else:
            self._aspect_candidate = candidate
            self._aspect_candidate_hits = 1

        # Apply immediately on a new texture; otherwise require two consecutive
        # probes (~300 ms) so a single black transition frame cannot resize the UI.
        if not force and self._aspect_candidate_hits < 2:
            return

        if candidate == "portrait_letterbox":
            crop_h = video_h
            crop_w = max(1, int(round(video_h * 9.0 / 16.0)))
            crop_x = max(0, (video_w - crop_w) // 2)
            self._apply_preview_geometry("portrait", crop_x, 0, crop_w, crop_h)
        elif candidate == "landscape_letterbox":
            crop_w = video_w
            crop_h = max(1, int(round(video_w * 9.0 / 16.0)))
            crop_y = max(0, (video_h - crop_h) // 2)
            self._apply_preview_geometry("landscape", 0, crop_y, crop_w, crop_h)
        elif candidate == "portrait":
            self._apply_preview_geometry("portrait", 0, 0, video_w, video_h)
        else:
            self._apply_preview_geometry("landscape", 0, 0, video_w, video_h)

    def _draw_video(self) -> None:
        if not self.preview_enabled:
            return
        tex = self._preview_texture or self.texture
        if tex is None:
            return
        source_w = max(1, int(getattr(tex, "width", self.texture_w)))
        source_h = max(1, int(getattr(tex, "height", self.texture_h)))
        scale = min(
            self.window.width / source_w,
            self.window.height / source_h,
        )
        draw_w = max(1, int(source_w * scale))
        draw_h = max(1, int(source_h * scale))
        x = (self.window.width - draw_w) // 2
        y = (self.window.height - draw_h) // 2
        tex.blit(x, y, width=draw_w, height=draw_h)

    def _add_rect(self, name: str, x: int, y: int, w: int, h: int, color, alpha: int = 255):
        rect = pyglet.shapes.Rectangle(x, y, w, h, color=color, batch=self.ui_batch)
        rect.opacity = alpha
        self.ui_rects[name] = rect
        self.ui_objects.append(rect)
        return rect

    def _add_label(self, name: str, text: str, x: int, y: int, size: int = 11, *, color=None,
                   emphasis: bool = False, anchor_x: str = "left", anchor_y: str = "center"):
        if color is None:
            color = self.palette["text"]
        label = pyglet.text.Label(
            text,
            x=x,
            y=y,
            font_size=size + (1 if emphasis else 0),
            color=color,
            anchor_x=anchor_x,
            anchor_y=anchor_y,
            batch=self.ui_batch,
        )
        self.ui_labels[name] = label
        self.ui_objects.append(label)
        return label

    def _add_button(self, name: str, x: int, y: int, w: int, h: int, text: str, *, accent=False, active=False) -> None:
        p = self.palette
        color = p["accent"] if accent or active else p["button"]
        self._add_rect(name + "_rect", x, y, w, h, color)
        self.hitboxes[name] = (x, y, w, h)
        text_color = (255, 255, 255, 255) if accent or active else p["text"]
        self._add_label(name + "_label", text, x + w // 2, y + h // 2, 10,
                        color=text_color, emphasis=True, anchor_x="center")

    def _rebuild_ui_cache(self) -> None:
        # Drop the previous batch as a whole; this happens only on resize/theme/control
        # state changes, never once per video frame.
        self.ui_batch = pyglet.graphics.Batch()
        self.ui_objects = []
        self.ui_labels = {}
        self.ui_rects = {}
        self.hitboxes.clear()

        if self.controls_visible:
            self._build_controls_cache()
        else:
            self._build_compact_cache()
        self._ui_dirty = False
        self._refresh_ui_text()

    def _build_controls_cache(self) -> None:
        p = self.palette
        panel_w = min(560, max(496, self.window.width - 24))
        panel_h = 416
        x = 12
        top = self.window.height - 12
        y = top - panel_h
        self._add_rect("panel", x, y, panel_w, panel_h, p["panel"], p["panel_alpha"])

        self._add_label("title", "NikioCam", x + 16, top - 24, 17, emphasis=True)
        self._add_label("subtitle", "Odbiornik lokalny · RTSP/TCP · H.264 / H.265", x + 16, top - 49, 9, color=p["muted"])

        self._add_button("theme", x + panel_w - 196, top - 42, 86, 30, "Motyw")
        self._add_button("hide", x + panel_w - 102, top - 42, 86, 30, "Ukryj")

        field_x = x + 16
        field_y = top - 99
        field_w = panel_w - 32
        self._add_rect("url_field", field_x, field_y, field_w, 34, p["field"])
        self.hitboxes["url"] = (field_x, field_y, field_w, 34)
        self._add_label("url", "", field_x + 10, field_y + 17, 10)

        button_y = top - 143
        connected = bool(self.worker and self.worker.is_alive())
        self._add_button("connect", x + 16, button_y, 118, 32,
                         "Zatrzymywanie" if self.stopping_worker else ("Rozłącz" if connected else "Połącz"), accent=not connected, active=connected)
        obs_on = self.obs_audio_bridge.enabled
        monitor_on = self.audio_monitor.enabled
        self._add_button("obs_audio", x + 144, button_y, 166, 32,
                         "Audio OBS: WŁ." if obs_on else "Audio OBS: WYŁ.", active=obs_on)
        self._add_button("pc_monitor", x + 320, button_y, 166, 32,
                         "Odsłuch PC: WŁ." if monitor_on else "Odsłuch PC: WYŁ.", active=monitor_on)

        self._add_button("preview", x + 16, top - 183, 150, 30,
                         "Podgląd: WŁ." if self.preview_enabled else "Podgląd: WYŁ.", active=self.preview_enabled)
        self._add_button("decoder", x + 176, top - 183, 150, 30,
                         f"Dekoder CPU: {self.decoder_threads}")
        self._add_button("usb", x + 336, top - 183, 150, 30, "Połącz USB")
        self._add_button("gpu", x + 16, top - 219, 150, 30,
                         "GPU: WŁ. (test)" if self.hardware_decode else "GPU: WYŁ.", active=self.hardware_decode)
        self._add_button("latency_recovery", x + 176, top - 219, 200, 30,
                         "Antylag: WŁ." if self.latency_recovery_enabled else "Antylag: WYŁ.", active=self.latency_recovery_enabled)
        self._add_button("eco", x + 386, top - 219, 100, 30,
                         "ECO 30" if self.eco_preview else "ECO: WYŁ.", active=self.eco_preview)
        output = {"bridge": "Mostek OBS", "obs": "Kamera OBS", "unitycapture": "Kamera Unity"}[self.video_output]
        w, h, fps = PROFILES[self.virtual_profile]
        self._add_button("video_output", x + 16, top - 255, 230, 30, "Wyjście: " + output)
        self._add_button("virtual_profile", x + 256, top - 255, 230, 30, f"Kamera: {w}×{h}/{fps}" if self.video_output != "bridge" else "Profil kamery (nieaktywny)")
        self._add_label("status", "", x + 16, top - 281, 9, emphasis=True)
        self._add_label("metrics", "", x + 16, top - 302, 8, color=p["muted"])
        self._add_label("obs_metrics", "", x + 16, top - 322, 8, color=p["muted"])
        self._add_label(
            "help",
            "F8: diagnostyka | F9: pomoc kamery Windows | ECO: 960 px/30 FPS",
            x + 16, top - 400, 8, color=p["muted"]
        )
        self._add_label("delay", "", x + 16, top - 342, 8, color=p["muted"])
        self._add_label("performance", "", x + 16, top - 365, 8, color=p["muted"])
        self._add_label("camera_status", "", x + 16, top - 383, 8, color=p["muted"])

    def _build_compact_cache(self) -> None:
        p = self.palette
        x, y, w, h = 12, self.window.height - 50, 42, 36
        self._add_rect("compact_panel", x, y, w, h, p["panel"], 220)
        self.hitboxes["show"] = (x, y, w, h)
        self._add_label("show_label", "☰", x + w // 2, y + h // 2, 16, anchor_x="center")

    def _refresh_ui_text(self) -> None:
        if self._ui_dirty:
            return
        if not self.controls_visible:
            return

        theme_label = self.ui_labels.get("theme_label")
        if theme_label is not None:
            theme_label.text = "Jasny" if self.theme_name == "dark" else "Ciemny"

        shown = self.url_text
        if len(shown) > 70:
            shown = "…" + shown[-69:]
        caret = "|" if self.editing_url and int(time.monotonic() * 2) % 2 == 0 else ""
        if self.ui_labels.get("url") is not None:
            self.ui_labels["url"].text = shown + caret

        if self.ui_labels.get("status") is not None:
            health = frame_state(time.monotonic(), self.last_stats.last_frame_at, bool(self.worker and self.worker.is_alive() and not self.stopping_worker))
            self.ui_labels["status"].text = (self.status_text + " | " + health)[:105]

        stats = self.last_stats
        audio = "bez audio"
        if stats.audio_codec != "-":
            audio = f"{stats.audio_codec} {stats.audio_rate or '?'} Hz"
        metrics = (
            f"{stats.width or '-'}×{stats.height or '-'} · {stats.codec} · dek. {stats.decode_fps:.1f} FPS · "
            f"podgląd {self.display_fps:.1f} FPS · {self.handoff_ms:.0f} ms · {audio} · wznowienia {stats.reconnects}"
        )
        if self.ui_labels.get("metrics") is not None:
            self.ui_labels["metrics"].text = metrics[:115]

        if self.ui_labels.get("delay") is not None:
            relative = "—" if stats.relative_delay_ms is None else f"{stats.relative_delay_ms:.0f} ms"
            self.ui_labels["delay"].text = f"Przyrost: {relative} | {stats.decoder_backend} | wątki: {stats.decoder_threads or '-'} | lag: {stats.latency_recoveries}/3 | zacięcia: {stats.stall_recoveries}"
        if self.ui_labels.get("performance") is not None:
            self.ui_labels["performance"].text = (f"Wejście: {stats.input_video_mbps:.1f} Mbps | dekod.: {stats.decode_ms_per_frame:.1f} ms/kl. "
                                                   f"| zajętość: {stats.decode_busy_percent:.0f}% (czas, nie CPU)")
        obs_state = "WŁ." if self.obs_audio_bridge.enabled else "WYŁ."
        bridge = self.obs_audio_bridge.stats
        video = self.obs_video_bridge.snapshot_stats()
        obs_metrics = (
            f"Audio OBS {obs_state} | obraz {video.last_width or '-'}×{video.last_height or '-'} "
            f"{video.publish_fps:.1f} FPS | pominięte A/V {bridge.drops}/{video.frames_dropped}"
        )
        if self.ui_labels.get("camera_status") is not None:
            info = self.obs_video_bridge.endpoint
            if video.last_error:
                info = "Błąd wyjścia: " + video.last_error
            elif self.video_output != "bridge":
                info += " | " + ("nadaje" if video.publish_fps > 0 else "oczekuje na obraz")
            self.ui_labels["camera_status"].text = info[:100]
        if self.ui_labels.get("obs_metrics") is not None:
            self.ui_labels["obs_metrics"].text = obs_metrics[:115]

    @staticmethod
    def _inside(x: int, y: int, box: tuple[int, int, int, int]) -> bool:
        bx, by, bw, bh = box
        return bx <= x <= bx + bw and by <= y <= by + bh

    def on_mouse_press(self, x: int, y: int, button: int, _modifiers: int):
        if mouse is not None and button != mouse.LEFT:
            return
        for name, box in list(self.hitboxes.items()):
            if not self._inside(x, y, box):
                continue
            if name == "show":
                self.controls_visible = True
                self._ui_dirty = True
            elif name == "hide":
                self.controls_visible = False
                self.editing_url = False
                self._ui_dirty = True
            elif name == "theme":
                self.theme_name = "light" if self.theme_name == "dark" else "dark"
                self._save_settings()
                self._ui_dirty = True
            elif name == "connect":
                self.toggle_receiver()
                self._ui_dirty = True
            elif name == "obs_audio":
                self.toggle_obs_audio()
                self._ui_dirty = True
            elif name == "pc_monitor":
                self.toggle_pc_monitor()
                self._ui_dirty = True
            elif name == "preview":
                self.preview_enabled = not self.preview_enabled
                self.slot.set_enabled(self.preview_enabled and not self.window_hidden and not self.stopping_worker and not self.closing)
                if not self.preview_enabled:
                    self._clear_preview()
                self.display_fps = 0.0
                self._frame_count = 0
                self._fps_started = time.perf_counter()
                self._save_settings()
                self._ui_dirty = True
            elif name == "eco":
                self.eco_preview = not self.eco_preview
                self._last_preview_at = 0.0
                self._save_settings()
                self._ui_dirty = True
            elif name == "video_output":
                self._change_video_output()
            elif name == "virtual_profile":
                self._change_video_output(profile_only=True)
            elif name == "decoder":
                self.decoder_threads = {1: 2, 2: 4, 4: 1}[self.decoder_threads]
                self.status_text = "Zmieniono liczbę wątków. Rozłącz i połącz ponownie."
                self._save_settings()
                self._ui_dirty = True
            elif name == "gpu":
                self.hardware_decode = not self.hardware_decode
                self.status_text = "Zmieniono GPU. Rozłącz i połącz ponownie."
                self._save_settings()
                self._ui_dirty = True
            elif name == "latency_recovery":
                self.latency_recovery_enabled = not self.latency_recovery_enabled
                self.status_text = "Zmieniono antylag. Rozłącz i połącz ponownie."
                self._save_settings()
                self._ui_dirty = True
            elif name == "usb":
                if self.worker and self.worker.is_alive():
                    self.status_text = "Najpierw rozłącz bieżące połączenie."
                else:
                    self.url_text = USB_URL
                    self.auto_usb = True
                    self.start_receiver()
                self._ui_dirty = True
            elif name == "url":
                self.editing_url = True
            self._last_ui_refresh = 0.0
            self.window.invalid = True
            return
        self.editing_url = False
        self._last_ui_refresh = 0.0

    def on_text(self, text: str):
        if not self.editing_url:
            return
        if text and all(ord(ch) >= 32 for ch in text):
            self.url_text += text
            self._last_ui_refresh = 0.0
            self.window.invalid = True

    def on_key_press(self, symbol: int, modifiers: int):
        if not self.editing_url or key is None:
            if key is not None and symbol == key.F8:
                self.export_diagnostics()
                return
            if key is not None and symbol == key.F9:
                if sys.platform == "win32":
                    import ctypes
                    ctypes.windll.user32.MessageBoxW(None, "Rozłącz odbiornik, wybierz Kamera OBS lub Unity, ustaw profil i połącz USB. W OBS dodaj Urządzenie do przechwytywania wideo. Kamera OBS wymaga sterownika OBS Virtual Camera; nie uruchamiaj jednocześnie wyjścia Virtual Camera w OBS. Unity wymaga osobnego sterownika. Kamera przesyła tylko obraz.", APP_TITLE, 0x40)
                return
            if key is not None and symbol == key.F1:
                self.controls_visible = not self.controls_visible
                self._ui_dirty = True
                self._last_ui_refresh = 0.0
                self.window.invalid = True
            return
        if symbol == key.BACKSPACE:
            self.url_text = self.url_text[:-1]
        elif symbol in (key.ENTER, key.RETURN):
            self.editing_url = False
            self._save_settings()
        elif symbol == key.ESCAPE:
            self.editing_url = False
        elif symbol == key.V and (modifiers & key.MOD_CTRL):
            try:
                clip = self.window.get_clipboard_text()
                if clip:
                    self.url_text += clip.strip()
            except Exception:
                pass
        elif symbol == key.A and (modifiers & key.MOD_CTRL):
            self.url_text = ""
        self._last_ui_refresh = 0.0
        self.window.invalid = True

    def export_diagnostics(self) -> None:
        # Explicit export only. Exclude URLs, credentials, addresses and error text.
        from datetime import datetime, timezone
        stats = dict(vars(self.last_stats))
        last_frame = stats.pop("last_frame_at", 0)
        stats["last_frame_age_ms"] = round(max(0, time.monotonic() - last_frame) * 1000) if last_frame else None
        output_stats = self.obs_video_bridge.snapshot_stats()
        report = {
            "schema": 1,
            "version": "0.6.28",
            "video_output": {"mode": self.video_output, "profile": list(PROFILES[self.virtual_profile]),
                             "published": output_stats.frames_published, "skipped": output_stats.frames_dropped,
                             "fps": output_stats.publish_fps, "error": bool(output_stats.last_error)},
            "utc": datetime.now(timezone.utc).isoformat(),
            "receiver": stats,
            "preview": {"enabled": self.preview_enabled, "eco": self.eco_preview,
                        "fps": self.display_fps, "handoff_ms": self.handoff_ms,
                        "upload_ms": self.upload_ms, "overwritten": self.overwritten,
                        "texture_width": self.texture_w if self.texture is not None else 0,
                        "texture_height": self.texture_h if self.texture is not None else 0},
            "requested": {"gpu": self.hardware_decode, "cpu_threads": self.decoder_threads,
                          "antylag": self.latency_recovery_enabled},
        }
        try:
            folder = Path.home() / "NikioCam-diagnostyka"
            folder.mkdir(exist_ok=True)
            name = datetime.now(timezone.utc).strftime("NikioCam-%Y%m%d-%H%M%S-%f.json")
            with (folder / name).open("x", encoding="utf-8") as out:
                json.dump(report, out, ensure_ascii=False, indent=2, allow_nan=False)
            self.status_text = "Zapisano: " + name
        except (OSError, ValueError) as exc:
            self.status_text = "Nie zapisano diagnostyki: " + type(exc).__name__
        self._ui_dirty = True
        self.window.invalid = True

    def toggle_obs_audio(self) -> None:
        enabled = not self.obs_audio_bridge.enabled
        self.obs_audio_bridge.set_enabled(enabled)
        self._save_settings()
        if enabled and not self.has_audio_track:
            self.status_text = "Audio OBS włączone; oczekiwanie na AAC z telefonu."
        elif enabled:
            self.status_text = f"Audio OBS włączone na {self.obs_audio_bridge.endpoint}."
        else:
            self.status_text = "Audio OBS wyłączone."

    def toggle_pc_monitor(self) -> None:
        if not self.audio_monitor.available:
            self.status_text = "Odsłuch niedostępny: brak sounddevice/PortAudio."
            return
        enabled = not self.audio_monitor.enabled
        self.audio_monitor.set_enabled(enabled)
        self._save_settings()
        if enabled and not self.has_audio_track:
            self.status_text = "Odsłuch włączony; oczekiwanie na AAC z telefonu."
        elif enabled:
            self.status_text = "Odsłuch włączony. Użyj słuchawek, aby uniknąć sprzężenia."
        else:
            self.status_text = "Odsłuch wyłączony."

    def toggle_receiver(self) -> None:
        if self.closing or self.stopping_worker:
            return
        if self.worker and self.worker.is_alive():
            self.stop_receiver()
        else:
            self.start_receiver()

    def start_receiver(self) -> None:
        if self.closing or (self.worker and self.worker.is_alive()):
            return
        self.stopping_worker = False
        config = ReceiverConfig(self.url_text, self.decoder_threads, self.auto_usb,
                                self.hardware_decode, self.latency_recovery_enabled)
        try:
            config.validate()
        except ValueError as exc:
            self.status_text = str(exc)
            return
        self._save_settings()
        self.slot = LatestFrameSlot(enabled=self.preview_enabled and not self.window_hidden)
        self.events = queue.Queue(maxsize=100)
        self.last_seq = 0
        self._last_preview_at = 0.0
        self.texture = None
        self._preview_texture = None
        self.display_fps = 0.0
        self._frame_count = 0
        self._fps_started = time.perf_counter()
        self.last_stats = RuntimeStats()
        self.audio_router.reset()
        if self.obs_video_bridge._closed:
            if not self.obs_video_bridge.close(wait=0.0):
                self.status_text = "Poprzednie wyjście jeszcze się zamyka. Spróbuj ponownie."
                return
            self.obs_video_bridge = self._new_video_output()
        self.obs_video_bridge.reset()
        self.worker = ReceiverWorker(config, self.slot, self.events, self.audio_router, self.obs_video_bridge)
        self.worker.start()
        self.status_text = "Łączenie RTSP/TCP…"
        self._ui_dirty = True

    def stop_receiver(self) -> None:
        worker = self.worker
        if worker and worker.is_alive():
            worker.stop()
            self.stopping_worker = True
            self.status_text = "Zatrzymywanie odbiornika…"
        else:
            self.worker = None
            self.stopping_worker = False
            self.status_text = "Rozłączono"
        self.slot.set_enabled(False)
        self._clear_preview()
        self.has_audio_track = False
        self.last_stats = RuntimeStats()
        self._ui_dirty = True

    def on_close(self):
        if not self.closing:
            self.closing = True
            self._save_settings()
            self.stop_receiver()
            self.status_text = "Zamykanie odbiornika…"
            self._rebuild_ui_cache()
            self.window.invalid = True
        # Keep the event loop responsive while the decoder/bridge owner shuts down.
        return pyglet.event.EVENT_HANDLED

def _startup_error(message: str) -> None:
    if sys.stderr is not None:
        print(message, file=sys.stderr)
    if sys.platform == "win32":
        try:
            import ctypes
            ctypes.windll.user32.MessageBoxW(None, message, APP_TITLE, 0x10)
        except Exception:
            pass


def _self_test() -> int:
    # Packaging smoke test: no camera, network, audio playback or shared-memory writer.
    try:
        if av is None or pyglet is None or sd is None:
            return 2
        frame = av.VideoFrame(16, 16, "yuv420p").reformat(format="rgb24")
        if frame.width != 16 or frame.height != 16:
            return 3
        if not callable(getattr(pyglet.window.Window, "draw", None)):
            return 4
        import pyvirtualcam
        import numpy
        if not hasattr(pyvirtualcam.PixelFormat, "I420"):
            return 6
        return 0
    except Exception:
        return 5


def main() -> int:
    if "--self-test" in sys.argv[1:]:
        return _self_test()
    _set_windows_app_identity()
    if pyglet is None:
        _startup_error("Brak pyglet. Uruchom skrypt instalacyjny.")
        return 2
    guard = InstanceGuard()
    try:
        if not guard.acquire():
            _startup_error("Odbiornik NikioCam jest już uruchomiony. Zamknij poprzednie okno.")
            return 3
        receiver = UnifiedReceiverWindow()
        pyglet.app.run(interval=None)
        return 0
    except Exception as exc:
        _startup_error(f"Nie udało się uruchomić {APP_TITLE}: {exc}")
        return 2
    finally:
        guard.close()


if __name__ == "__main__":
    raise SystemExit(main())
