from __future__ import annotations

import json
from collections import deque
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

from media_buffers import pcm_bytes
from audio_monitor import AudioMonitor
from av_timing import AvTiming, audio_timestamp, frame_seconds
from receiver_core import LatestFrameSlot, ReceiverConfig, RelativeDelay, LatencyRecovery
from usb_transport import USB_URL, prepare_usb, phone_command, REMOTE_RESULTS, camera_request, find_adb, _run
from camera_controls import PAGES, FIELDS, SAFE, cycle, label as camera_label, changes, camera_telemetry, sensor_telemetry, telemetry_sample, undo_patch, refresh_camera_draft, camera_health_hint, field_text, edit_field, tripod_black_ready, battery_labels
from auto_tune import AutoTune
from control_policy import AutoRollback, queue_explicit, pending_for_device
from draft_merge import merge_draft, draft_conflicts, confirmed_auto_write
from session_health import SessionHealth, trend_text
from session_audit import SessionAudit
from runtime_resources import memory_reader, worker_ended
from runtime_evidence import Recorder, NAME as RUNTIME_EVIDENCE_NAME, build_sha
from diagnostic_charts import render_html
from verified_profile import VerifiedProfile
from phone_clock import PhoneClock
from tripod_policy import TripodSetup
from standby_policy import StandbyPolicy, power_advice
from quality_policy import PROFILES as CAMERA_PROFILES, stage_profile, bottlenecks
from i18n import LANGUAGES, DEFAULT, FONTS, picker_positions, saved_language, translate, AUTO_CONSENT, HELP, QUALITY_LABELS, POWER_ADVICE
import windows_startup
from hardware_decode import hardware_options, active_decoder
from decoder_policy import DecoderTrial
from stream_health import VideoWatchdog, frame_state
from receiver_cleanup import release_session
from runtime_policy import RetryBackoff, save_json_atomic, diagnostic_json
from preview_policy import DecodeWindow
from preview_work import PreviewWork
from render_policy import update_interval, saved_bool, saved_threads, saved_url, gpu_retry_on_cpu
from instance_guard import InstanceGuard
from virtual_camera import VirtualCameraBridge
from virtual_policy import MODES, PROFILES
from ui_policy import MIN_WIDTH, MIN_HEIGHT, SIDEBAR, TABS, preview_bounds, connection_state, display_address, clean_address
from messages_pl import transport_error
from usb_transport import UsbSetupError
from usb_priority import PassiveCancelled
from audio_bridge import ObsAudioBridge, DEFAULT_PORT, PCM_CHANNELS, PCM_SAMPLE_RATE
from video_bridge import ObsVideoBridge

APP_TITLE = "NikioCam"
APP_VERSION = "0.7.14"
CREATOR_LINKS = {"website": "https://nikio.pl", "tiktok": "https://www.tiktok.com/@nikio1337", "youtube": "https://www.youtube.com/@nikiogaming"}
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
            "NikioCam.Host"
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
    delay_quality: Optional[dict] = None
    av_timing: Optional[dict] = None
    decoder_threads: int = 0
    decoder_backend: str = "—"
    latency_recoveries: int = 0
    stall_recoveries: int = 0
    video_watchdog: Optional[dict] = None
    last_stall_reason: str = "—"
    cleanup_failures: tuple = ()
    cleanup_waiting: bool = False
    input_video_mbps: float = 0.0
    decode_ms_per_frame: float = 0.0
    decode_busy_percent: float = 0.0
    gpu_fallbacks: int = 0
    session_first_frame_ms: Optional[float] = None
    retry_delay_s: float = 0.0
    connection_attempts: int = 0
    decoder_trial: str = "—"
    decoder_trials: int = 0
    last_reconnect_reason: str = "—"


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
        self.obs_bridge.reset_epoch()
        self.last_error = ""

    _timestamp_ns = staticmethod(audio_timestamp)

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
                pcm = pcm_bytes(out.planes[0], byte_count)
                if not pcm:
                    continue
                if self.obs_bridge.enabled:
                    timestamp_ns, media_timestamp = self._timestamp_ns(out)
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


class ManualRefreshReconnect(Exception):
    """User requested fresh decoding session."""


class DecoderSwitchReconnect(Exception):
    """Bounded automatic decoder trial, without phone restart."""


class VideoStallReconnect(Exception):
    """No fresh decoded video; transport and decoder evidence are distinct."""


class ReceiverWorker(threading.Thread):
    def __init__(self, config: ReceiverConfig, slot: LatestFrameSlot, events: queue.Queue, audio_router: AudioPcmRouter, video_bridge: ObsVideoBridge):
        super().__init__(name="wifi-cam-rtsp-receiver", daemon=True)
        self.config = config
        self.slot = slot
        self.events = events
        self.audio_router = audio_router
        self.video_bridge = video_bridge
        self.stop_event = threading.Event()
        self.refresh_event = threading.Event()
        self.standby_event = threading.Event()
        self.container = None
        self.stats = RuntimeStats()
        self.try_gpu = config.hardware_decode and not config.auto_decoder
        self.decoder_trial = DecoderTrial(config.auto_decoder)
        self.gpu_fallback = False
        self.failure_stage = "transport"
        self.retry_backoff = RetryBackoff()
        self.healthy_since = None
        self.usb_serial = None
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

    def _waiting_for_video_owner(self, failures):
        self.stats.cleanup_failures = failures
        self.stats.cleanup_waiting = True
        self.stop_event.set()
        self.emit("stats", RuntimeStats(**vars(self.stats)))

    def run(self) -> None:
        if av is None:
            self.emit("fatal", "Brak PyAV. Najpierw uruchom skrypt instalacyjny.")
            return

        self.emit("status", "Łączenie RTSP/TCP…")
        while not self.stop_event.is_set():
            if self.standby_event.is_set():
                self.stop_event.wait(.5)
                continue
            # Consume refresh before USB discovery. Otherwise a failed discovery
            # leaves refresh set and skips every retry delay indefinitely.
            self.refresh_event.clear()
            self.healthy_since = None
            self.decoder_trial.reconnect()
            self.failure_stage = "transport"
            self.stats.connection_attempts += 1
            self.stats.retry_delay_s = 0.0
            try:
                if self.config.auto_usb and self.config.normalized_url == USB_URL:
                    self.emit("status", "Przygotowywanie USB (ADB)…")
                    self.failure_stage = "usb"
                    self.usb_serial = prepare_usb(expected_serial=self.usb_serial,
                                                  cancel=self.stop_event,
                                                  on_serial=lambda serial: setattr(self, "usb_serial", serial))
                    self.failure_stage = "transport"
                if self.stop_event.is_set():
                    break
                if self.standby_event.is_set():
                    continue
                self._receive_once()
                if not self.stop_event.is_set() and not self.standby_event.is_set():
                    if self.refresh_event.is_set():
                        raise ManualRefreshReconnect()
                    raise RuntimeError("Strumień zakończony")
            except DecoderSwitchReconnect:
                self.stats.reconnects += 1
                self.stats.last_reconnect_reason = "decoder_switch"
                self.emit("status", "GPU/CPU: AUTO")
            except ManualRefreshReconnect:
                self.stats.last_reconnect_reason = "manual_refresh"
                self.stats.reconnects += 1
                self.emit("status", "Ręczne odświeżenie dekodera…")
            except VideoStallReconnect as exc:
                if self.stop_event.is_set():
                    break
                self.stats.reconnects += 1
                self.stats.stall_recoveries += 1
                self.stats.last_stall_reason = str(exc)
                self.stats.last_reconnect_reason = "video_stall"
                # Sustained input without decoded output is evidence, not proof of GPU failure.
                if self.decoder_trial.failure(decoder_related=str(exc) == "video_packets_no_frames") == "cpu":
                    self.try_gpu = False
                    self.gpu_fallback = True
                    self.stats.gpu_fallbacks += 1
                self.emit("stats", RuntimeStats(**vars(self.stats)))
                self.emit("status", "Brak nowych klatek: odświeżam RTSP…")
            except LatencyReconnect:
                if self.stop_event.is_set():
                    break
                self.stats.reconnects += 1
                self.stats.last_reconnect_reason = "relative_delay"
                if self.decoder_trial.failure(decoder_related=self.stats.decode_busy_percent >= 85) == "cpu":
                    self.try_gpu = False
                    self.gpu_fallback = True
                    self.stats.gpu_fallbacks += 1
                self.emit("status", "Narastające opóźnienie: odświeżam połączenie RTSP…")
            except Exception as exc:
                if self.stop_event.is_set():
                    break
                self.stats.reconnects += 1
                self.stats.last_reconnect_reason = self.failure_stage
                if self.decoder_trial.failure(decoder_related=gpu_retry_on_cpu(self.failure_stage)) == "cpu":
                    self.try_gpu = False
                    self.gpu_fallback = True
                    self.stats.gpu_fallbacks += 1
                if self.try_gpu and not self.refresh_event.is_set() and gpu_retry_on_cpu(self.failure_stage):
                    self.try_gpu = False
                    self.gpu_fallback = True
                    if self.config.auto_decoder:
                        self.decoder_trial.reject()
                    self.stats.gpu_fallbacks += 1
                    self.emit("status", "Błąd dekodera GPU; ponawiam przez CPU.")
                # Exception text may contain the full RTSP URL or ADB serial.
                message = str(exc) if isinstance(exc, UsbSetupError) else transport_error(exc, self.failure_stage)
                self.emit("status", message)
            finally:
                # Retain the container on the decoder owner while a terminal output
                # may still own an in-flight decoded surface.
                container, self.container = self.container, None
                failures = release_session(self.slot, self.audio_router, self.video_bridge, container,
                                           on_video_wait=self._waiting_for_video_owner)
                container = None
                self.stats.cleanup_waiting = False
                if failures:
                    self.stats.cleanup_failures = tuple(failures)
                    self.stop_event.set()
                    self.emit("stats", RuntimeStats(**vars(self.stats)))
                    self.emit("fatal", "Błąd zamykania odbiornika. Rozłączono.")
            if not self.stop_event.is_set():
                self.emit("audio_track", False)
                self.stats.last_frame_at = 0.0
                self.stats.session_first_frame_ms = None
                self.stats.audio_codec = "-"
                self.stats.audio_rate = self.stats.audio_channels = 0
                self.stats.width = self.stats.height = 0
                self.stats.codec = "-"
                self.stats.decode_fps = 0.0
                self.stats.input_video_mbps = 0.0
                self.stats.decode_ms_per_frame = 0.0
                self.stats.decode_busy_percent = 0.0
                self.stats.obs_video_fps = 0.0
                self.stats.relative_delay_ms = None
                self.stats.delay_quality = None
                self.stats.video_watchdog = None
                self.stats.av_timing = None
                self.stats.decoder_backend = "—"
                self.stats.decoder_trial = self.decoder_trial.state if self.config.auto_decoder else 'manual'
                self.stats.decoder_trials = self.decoder_trial.attempts
                healthy = 0.0 if self.healthy_since is None else max(0.0, time.monotonic() - self.healthy_since)
                delay_s = 0.0 if self.standby_event.is_set() else self.retry_backoff.next_delay(healthy)
                self.stats.retry_delay_s = 0.0 if self.refresh_event.is_set() or self.standby_event.is_set() else (max(1.0, delay_s) if self.config.auto_usb else delay_s)
                self.emit("stats", RuntimeStats(**vars(self.stats)))
                deadline = time.monotonic() + self.stats.retry_delay_s
                while not self.refresh_event.is_set() and not self.stop_event.is_set() and not self.standby_event.is_set():
                    remaining = deadline-time.monotonic()
                    if remaining <= 0:
                        break
                    self.stop_event.wait(min(.1, remaining))
        if not self.stats.cleanup_failures:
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
        av_timing = AvTiming()
        self.stats.av_timing = None
        if self.latency_recovery is not None:
            self.latency_recovery.new_connection()
        self.stats.relative_delay_ms = None
        self.stats.delay_quality = None
        self.stats.video_watchdog = None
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
            if self.stop_event.is_set() or self.refresh_event.is_set() or self.standby_event.is_set():
                break
            if packet.stream.type == "video":
                size = int(packet.size or 0)
                watchdog.packet(time.monotonic(), size)
                self.video_bridge.note_video_packet()
                decode_started = time.perf_counter()
                self.failure_stage = "decode"
                frames = packet.decode()
                self.failure_stage = "transport"
                decode_window.packet(size, time.perf_counter() - decode_started, len(frames))
                if frames and self.try_gpu:
                    self.stats.decoder_backend = active_decoder(video_stream.codec_context, True)
                for frame in frames:
                    if self.stop_event.is_set() or self.refresh_event.is_set() or self.standby_event.is_set():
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
                    pts = frame_seconds(frame)
                    self.stats.relative_delay_ms = delay.observe(pts, self.stats.last_frame_at)
                    av_timing.observe('video', pts, self.stats.last_frame_at)
                    if self.latency_recovery is not None:
                        self.latency_recovery.observe(self.stats.relative_delay_ms, delay.generation)
                    count_window += 1
                # The mailbox/preview retain only what they actually need.
                frames = ()
                frame = None
            elif packet.stream.type == "audio" and self.audio_router.enabled:
                try:
                    for frame in packet.decode():
                        if self.stop_event.is_set() or self.refresh_event.is_set() or self.standby_event.is_set():
                            break
                        self.audio_router.submit(frame)
                        av_timing.observe('audio', frame_seconds(frame), time.monotonic())
                except Exception as exc:
                    self.audio_router.last_error = type(exc).__name__
                finally:
                    frame = None

            if self.stop_event.is_set() or self.refresh_event.is_set() or self.standby_event.is_set():
                break
            now = time.monotonic()
            reason = watchdog.reason(now)
            if reason is not None:
                self.stats.video_watchdog = watchdog.snapshot(now)
                raise VideoStallReconnect(reason)
            elapsed = now - window_started
            if elapsed >= 1.0:
                self.stats.decode_fps = count_window / elapsed
                self.stats.relative_delay_ms = delay.current(now)
                self.stats.delay_quality = delay.snapshot(now)
                self.stats.video_watchdog = watchdog.snapshot(now)
                self.stats.av_timing = av_timing.snapshot(now)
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
                if not self.stop_event.is_set() and not self.refresh_event.is_set() and not self.standby_event.is_set():
                    switch = self.decoder_trial.sample(now, self.stats.decode_fps,
                        self.stats.decode_busy_percent, self.stats.relative_delay_ms,
                        self.stats.decoder_backend, (self.stats.codec, self.stats.width, self.stats.height))
                else:
                    switch = None
                self.stats.decoder_trial = self.decoder_trial.state if self.config.auto_decoder else 'manual'
                self.stats.decoder_trials = self.decoder_trial.attempts
                self.emit("stats", RuntimeStats(**vars(self.stats)))
                if switch and not self.stop_event.is_set() and not self.refresh_event.is_set() and not self.standby_event.is_set():
                    self.try_gpu = switch == "gpu"
                    self.gpu_fallback = switch == "cpu"
                    if switch == "cpu":
                        self.stats.gpu_fallbacks += 1
                    raise DecoderSwitchReconnect()
                if (self.latency_recovery is not None and not self.stop_event.is_set()
                        and not self.refresh_event.is_set() and not self.standby_event.is_set()
                        and self.latency_recovery.finish_window(now, elapsed, fresh=self.stats.relative_delay_ms is not None)):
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
            "panel": (18, 22, 32), "panel_alpha": 255, "field": (12, 16, 24),
            "text": (240, 244, 250, 255), "muted": (161, 173, 194, 255),
            "accent": (55, 109, 224), "button": (39, 47, 64), "border": (56, 67, 87),
            "success": (80, 213, 160, 255), "warning": (249, 191, 92, 255),
            "neutral": (161, 173, 194, 255), "danger": (173, 56, 72),
        },
        "light": {
            "panel": (246, 248, 252), "panel_alpha": 255, "field": (255, 255, 255),
            "text": (29, 39, 55, 255), "muted": (82, 98, 122, 255),
            "accent": (29, 89, 199), "button": (224, 231, 242), "border": (194, 206, 224),
            "success": (0, 115, 76, 255), "warning": (142, 82, 0, 255),
            "neutral": (82, 98, 122, 255), "danger": (173, 56, 72),
        },
    }

    def __init__(self, *, self_test=False) -> None:
        if pyglet is None:
            raise RuntimeError("Brak pyglet. Uruchom skrypt instalacyjny.")
        if av is None:
            raise RuntimeError("Brak PyAV. Uruchom skrypt instalacyjny.")

        self.self_test = self_test
        self.settings = {} if self_test else self._load_settings()
        self.language = saved_language(self.settings) or DEFAULT
        self.language_selected = self_test or saved_language(self.settings) is not None
        self.language_picker = not self.language_selected
        self.theme_name = self.settings.get("theme", "dark")
        if not isinstance(self.theme_name, str) or self.theme_name not in self.PALETTES:
            self.theme_name = "dark"
        self.url_text = saved_url(self.settings, "rtsp://192.168.0.5:8554/")
        self.preview_enabled = saved_bool(self.settings, "preview_enabled", True)
        self.eco_preview = saved_bool(self.settings, "eco_preview", False)
        self.preview_work = PreviewWork(lambda: av.video.reformatter.VideoReformatter())
        self._last_preview_at = 0.0
        self._last_preview_arrival = 0.0
        self.window_hidden = False
        self.auto_usb = saved_bool(self.settings, "auto_usb", False)
        self.active_usb = False
        self.usb_on_launch = saved_bool(self.settings, "usb_on_launch", False)
        self.tripod_black = saved_bool(self.settings, "tripod_black", True)
        self.tripod_setup = TripodSetup()
        self.standby = StandbyPolicy()
        self.monitor_failures = 0
        self.tripod_black_pending = False
        self.tripod_black_status = "AMOLED: oczekiwanie"
        self.pending_field = None
        self.phone_commands = queue.Queue(maxsize=1)
        self.phone_read_cancel = None
        self.auto_tune = AutoTune()
        self.auto_on_usb = saved_bool(self.settings, "auto_on_usb", False)
        self.auto_arm_until = 0.0
        self.auto_rollback = AutoRollback()
        self.pending_manual = None
        self.auto_history = deque(maxlen=12)
        self.camera_original = {}
        self.camera_draft = {}
        self.camera_report = None
        self.camera_page = 0
        self.camera_serial = None
        self.camera_choices = {}
        self.camera_undo = {}
        self.camera_undo_serial = None
        self.camera_read_at = 0.0
        self.camera_poll_at = 0.0
        self.camera_auto_serial = None
        self.camera_report_utc = None
        self.camera_history = deque(maxlen=30)
        self.session_health = SessionHealth()
        self.session_audit = SessionAudit()
        self.runtime_memory = (lambda: {}) if self_test else memory_reader()
        self.runtime_recorder = None if self_test else Recorder(
            Path.home() / RUNTIME_EVIDENCE_NAME, APP_VERSION,
            build_sha(_resource_path('assets/nikio-build-identity.json'), APP_VERSION))
        self.verified_profile = VerifiedProfile(Path.home() / '.nikio_verified_profiles.json')
        self.phone_clock = PhoneClock()
        self.pending_diagnostics = False
        self.camera_report_serial = None
        self.phone_inflight = None
        self.phone_inflight_serial = None
        self.pending_phone_stop = False
        self.pending_phone_stop_serial = None
        self.pending_camera_request = None
        self.phone_command_busy = False
        self.phone_connect_after_start = False
        self.startup_available = not self_test and windows_startup.supported()
        self.startup_enabled = False
        if self.startup_available:
            try:
                self.startup_enabled = windows_startup.enabled(sys.executable)
            except OSError:
                self.startup_available = False
        self.phone_status = "Sterowanie wymaga zgody w telefonie."
        self.hardware_decode = saved_bool(self.settings, "hardware_decode", False)
        self.auto_decoder = saved_bool(self.settings, "auto_decoder", False)
        self.latency_recovery_enabled = saved_bool(self.settings, "latency_recovery", False)
        self.decoder_threads = saved_threads(self.settings)
        mode = self.settings.get("video_output", "bridge")
        self.video_output = mode if mode in MODES else "bridge"
        profile = self.settings.get("virtual_profile", 0)
        self.virtual_profile = profile if type(profile) is int and 0 <= profile < len(PROFILES) else 0

        self.window = pyglet.window.Window(
            width=1280,
            height=max(720, MIN_HEIGHT),
            caption=APP_TITLE,
            resizable=True,
            visible=not self_test,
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
        self.window.set_minimum_size(MIN_WIDTH, MIN_HEIGHT)
        self.slot = LatestFrameSlot(enabled=self.preview_enabled and not self.window_hidden)
        self._preview_epoch = self.slot.epoch
        self.events: queue.Queue = queue.Queue(maxsize=100)
        self.audio_monitor = AudioMonitor((lambda: sd.RawOutputStream(
            samplerate=PCM_SAMPLE_RATE, channels=PCM_CHANNELS, dtype="int16",
            latency="low", blocksize=0)) if sd is not None and not self_test else None)
        self.obs_audio_bridge = ObsAudioBridge(port=DEFAULT_PORT)
        self.obs_video_bridge = self._new_video_output()
        self.obs_audio_bridge.set_enabled(not self_test and saved_bool(self.settings, "obs_audio", True))
        self.audio_monitor.set_enabled(saved_bool(self.settings, "pc_monitor", False))
        self.audio_router = AudioPcmRouter(self.audio_monitor, self.obs_audio_bridge)
        self.worker: Optional[ReceiverWorker] = None
        self.stopping_worker = False
        self.closing = False
        self.last_stats = RuntimeStats()
        self.has_audio_track = False

        self.controls_visible = True
        self.active_tab = "connection"
        self.editing_url = False
        self.address_before_edit = self.url_text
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
        if not self_test:
            pyglet.clock.schedule_interval(self.update, self._update_interval)
            if self.usb_on_launch and self.language_selected:
                self.connect_usb()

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
        if self.self_test:
            return
        try:
            save_json_atomic(SETTINGS_PATH, {
                        "theme": self.theme_name,
                        "language": self.language if self.language_selected else None,
                        "preview_enabled": self.preview_enabled,
                        "eco_preview": self.eco_preview,
                        "auto_usb": self.auto_usb,
                        "usb_on_launch": self.usb_on_launch,
                        "tripod_black": self.tripod_black,
                        "hardware_decode": self.hardware_decode,
                        "auto_decoder": self.auto_decoder,
                        "auto_on_usb": self.auto_on_usb,
                        "latency_recovery": self.latency_recovery_enabled,
                        "decoder_threads": self.decoder_threads,
                        "video_output": self.video_output,
                        "virtual_profile": self.virtual_profile,
                        "url": self.url_text,
                        "obs_audio": self.obs_audio_bridge.enabled if hasattr(self, "obs_audio_bridge") else True,
                        "pc_monitor": self.audio_monitor.enabled if hasattr(self, "audio_monitor") else False,
                    })
        except Exception:
            if hasattr(self, "status_text"):
                self.status_text = "Nie udało się zapisać ustawień na dysku."

    def _new_video_output(self):
        if self.video_output == "bridge":
            bridge = ObsVideoBridge(enabled=False)
            bridge.enabled = True
            return bridge
        return VirtualCameraBridge(self.video_output, PROFILES[self.virtual_profile])

    def _change_video_output(self, profile_only=False, mode=None):
        if mode is not None and (mode not in MODES or mode == self.video_output):
            return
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
            self.video_output = mode if mode is not None else MODES[(MODES.index(self.video_output) + 1) % len(MODES)]
        self.obs_video_bridge = self._new_video_output()
        self.status_text = "Wyjście obrazu zmienione. Połącz telefon."
        self._save_settings()
        self._ui_dirty = True

    @property
    def palette(self) -> dict:
        return self.PALETTES[self.theme_name]

    def update(self, _dt: float) -> None:
        try:
            command, payload = self.phone_commands.get_nowait()
            request = None
            completed_serial = None
            if command == "camera_result":
                message, snapshot, serial, request, write_ok, applied = payload
                completed_serial = serial
                if request != "monitor" or snapshot is None:
                    self.phone_status = message
                if snapshot is not None and self.active_usb and self.worker is not None and self.worker.usb_serial and serial != self.worker.usb_serial:
                    snapshot = None
                    self.phone_status = "Odpowiedź innego telefonu odrzucona. Odczytaj ponownie."
                if snapshot is None:
                    self.phone_clock.missing()
                    self.session_health.missing()
                else:
                    clock = self.phone_clock.observe(serial, snapshot)
                    if clock in ("reject", "unknown"):
                        self.session_health.missing()
                        snapshot = None
                        self.phone_status = "Odczytaj stan ponownie."
                    elif clock == "epoch":
                        # Keep whole-session counters and existing standby/consent;
                        # only reset timestamp-dependent sample windows.
                        self.session_health.samples.clear()
                        self.session_health.missing()
                        self.session_health.event(time.monotonic(), "phone_clock_epoch")
                        self.camera_history.clear()
                        self.session_audit.phone_stamp = None
                        self.standby.last_stamp = None
                        self.standby.missing()
                        self.auto_tune.last_sample = None
                        self.auto_tune.missing()
                        self.verified_profile.missing()
                if snapshot is not None:
                    if self.camera_report_serial != serial:
                        self.camera_history.clear()
                        self.session_health.clear()
                    self.camera_report_serial = serial
                    self.camera_report = snapshot
                    self.camera_read_at = time.monotonic()
                    from datetime import datetime, timezone
                    self.camera_report_utc = datetime.now(timezone.utc).isoformat()
                    sample = telemetry_sample(snapshot, self.camera_report_utc, self.last_stats.decode_fps, self.last_stats.relative_delay_ms)
                    if sample is not None: self.camera_history.append(sample)
                    if self.active_usb and not self.stopping_worker and self.worker is not None and self.worker.usb_serial == serial:
                        self.session_health.add(self.camera_read_at, snapshot)
                        self.session_audit.phone(self.camera_read_at, snapshot)
                        if not self.self_test and not self.pending_phone_stop and not self.closing:
                            self.verified_profile.observe(self.camera_read_at, serial, snapshot, vars(self.last_stats))
                    actual = snapshot.get("config")
                    if isinstance(actual, dict) and actual:
                        if request == "auto_apply" and applied and self.camera_serial == serial:
                            self.auto_rollback.record(serial, self.camera_original, actual, applied)
                        self.auto_rollback.observe(serial, actual)
                    if isinstance(actual, dict) and actual and serial:
                        same = serial == self.camera_serial
                        if applied and same:
                            self.camera_undo = undo_patch(self.camera_original, actual, applied)
                            self.camera_undo_serial = serial
                        elif not same:
                            self.camera_undo = {}
                            self.camera_undo_serial = None
                        baseline, edited, conflicts = merge_draft(
                            self.camera_original, self.camera_draft, actual, FIELDS, same)
                        choices = snapshot.get("choices", self.camera_choices if same else {})
                        if (not same or baseline != self.camera_original or edited != self.camera_draft
                                or choices != self.camera_choices):
                            self.camera_original, self.camera_draft = baseline, edited
                            self.camera_choices = choices
                            self.camera_serial = serial
                            self._ui_dirty = True
                    if self.pending_field is not None and serial == self.camera_serial and request in ("read", "monitor", "combined", "report"):
                        field = self.pending_field
                        self.pending_field = None
                        if edit_field(field, self.camera_draft, self.camera_choices):
                            self.phone_status = "Zmieniono pole. Kliknij Zapisz + restart."
                            self._ui_dirty = True
                        else:
                            self.phone_status = "Pole niedostępne w konfiguracji telefonu."
                elif request == "read":
                    self.pending_field = None
            else:
                self.phone_status, completed_serial = payload
                if command == "apk_update":
                    self.camera_original = {}
                    self.camera_draft = {}
                    self.camera_choices = {}
                    self.camera_serial = None
                    self.camera_report = None
                    self.camera_read_at = 0.0
                    self.camera_report_serial = None
                    self.camera_report_utc = None
                    self.phone_clock.reset()
                    self.camera_history.clear()
                    self.session_health.clear()
                    self.camera_undo = {}
                    self.camera_undo_serial = None
                    self.auto_rollback.clear()
            self.phone_command_busy = False
            self.phone_read_cancel = None
            if command in ("black_auto", "black_on", "black_off"):
                self.tripod_black_status = self.phone_status
                if command == "black_auto":
                    self.tripod_setup.result(time.monotonic(), self.phone_status == REMOTE_RESULTS[14])
                    self.tripod_black_pending = self.tripod_setup.pending
                self.camera_poll_at = 0.0
            self.phone_inflight = None
            self.phone_inflight_serial = None
            if command != "camera_result" or request != "monitor":
                self.session_health.event(time.monotonic(), request or command)
            if command == "camera_result" and snapshot is None:
                self.verified_profile.missing()
            if command == "camera_result" and request == "monitor":
                self.monitor_failures = min(3, self.monitor_failures+1) if snapshot is None else 0
                if self.monitor_failures:
                    self.standby.missing()
                    self.camera_poll_at = time.monotonic() + 10 * self.monitor_failures
            if (command == "camera_result" and snapshot is not None and self.active_usb
                    and not self.closing and not self.stopping_worker and self.worker is not None
                    and self.worker.usb_serial == completed_serial):
                previous = self.standby.state
                now = time.monotonic()
                frame = self.last_stats.last_frame_at
                state = self.standby.observe(snapshot, bool(frame and 0 <= now-frame < 2))
                if state:
                    self.worker.standby_event.set()
                    if previous != state:
                        self.worker.refresh_event.set()
                        self.session_health.event(now, "standby_" + state)
                        self.auto_arm_until = 0.0
                        self.auto_tune.stop("AUTO: kamera zatrzymana")
                        self.tripod_setup.cancel()
                        self.tripod_black_pending = False
                        self._ui_dirty = True
                elif previous:
                    self.worker.standby_event.clear()
                    self.worker.refresh_event.set()
                    self.session_health.event(now, "standby_resume")
                    self._ui_dirty = True
            should_connect = self.phone_connect_after_start and command == "start" and self.phone_status == REMOTE_RESULTS[10]
            self.phone_connect_after_start = False
            if (command == "start" and self.phone_status == REMOTE_RESULTS[10] and self.active_usb
                    and self.worker is not None and self.worker.usb_serial == completed_serial and not self.pending_phone_stop
                    and not self.closing and not self.stopping_worker):
                self.standby.reset()
                self.worker.standby_event.clear()
                self.worker.refresh_event.set()
                self.camera_poll_at = 0.0
                self.tripod_setup.begin(time.monotonic(), self.tripod_black)
                self.tripod_black_pending = self.tripod_setup.pending
                self.auto_arm_until = time.monotonic()+120 if self.auto_on_usb else 0.0
            if command == "stop" and self.phone_status == REMOTE_RESULTS[11] and self.active_usb:
                self.stop_receiver()
            elif should_connect and not self.pending_phone_stop and not self.closing and not self.stopping_worker and not (self.worker and self.worker.is_alive()):
                self.connect_usb(expected_serial=completed_serial)
            if command != "camera_result" or request != "monitor":
                self._ui_dirty = True
            if command == "camera_result" and request == "combined":
                if self.pending_phone_stop:
                    self.pending_diagnostics = True
                else:
                    self.pending_diagnostics = False
                    self.export_diagnostics(fresh_phone=snapshot is not None)
            if self.pending_phone_stop:
                stop_serial = self.pending_phone_stop_serial or completed_serial
                self.pending_phone_stop = False
                self.pending_phone_stop_serial = None
                self.pending_camera_request = None
                self.pending_manual = None
                self.pending_field = None
                self.tripod_setup.cancel()
                self.tripod_black_pending = False
                if stop_serial:
                    self.send_phone_command("stop", pinned_serial=stop_serial)
                else:
                    self.phone_status = "STOP: telefon nierozpoznany. Ponów polecenie."
            elif self.pending_manual is not None:
                queued = pending_for_device(self.pending_manual,
                    self.worker.usb_serial if self.worker is not None else None,
                    self.active_usb, self.stopping_worker, self.closing, self.pending_phone_stop)
                self.pending_manual = None
                if queued:
                    manual, target = queued
                    self.send_phone_command(manual, pinned_serial=target)
            elif self.pending_camera_request is not None and not self.closing and not self.stopping_worker:
                pending, restart, target = self.pending_camera_request
                self.pending_camera_request = None
                if target == completed_serial and self.active_usb and self.worker is not None and self.worker.usb_serial == target:
                    self.remote_camera(pending, restart=restart, pinned_serial=target)
            elif self.pending_diagnostics and not self.closing:
                self.pending_diagnostics = False
                if self.active_usb and not self.stopping_worker and self.worker is not None and self.worker.usb_serial:
                    self.remote_camera("combined")
                else:
                    self.export_diagnostics(fresh_phone=False)
            elif (command == "camera_result" and snapshot is not None and self.tripod_black_pending
                  and self.tripod_black and self.active_usb and not self.closing and not self.stopping_worker
                  and self.worker is not None and self.worker.usb_serial == completed_serial):
                ready = self.tripod_setup.observe(time.monotonic(), snapshot)
                self.tripod_black_pending = self.tripod_setup.pending
                if ready:
                    self.send_phone_command("black_auto", pinned_serial=completed_serial)
            if self.auto_arm_until and time.monotonic() >= self.auto_arm_until:
                self.auto_arm_until = 0.0
            if (self.auto_arm_until and command == "camera_result" and request == "monitor"
                    and snapshot is not None and not self.phone_command_busy and not self.pending_phone_stop
                    and self.active_usb and not self.closing and not self.stopping_worker
                    and self.worker is not None and self.worker.usb_serial == completed_serial):
                diagnostic = snapshot.get("diagnostics", {})
                if isinstance(diagnostic, dict) and diagnostic.get("thermal_stopped") is True:
                    self.auto_arm_until = 0.0
                elif (isinstance(diagnostic, dict) and diagnostic.get("streaming") is True
                      and self.last_stats.last_frame_at and 0 <= time.monotonic()-self.last_stats.last_frame_at < 2
                      and not changes(self.camera_original, self.camera_draft)[0]):
                    self.auto_arm_until = 0.0
                    if not self.auto_tune.enabled:
                        self.auto_tune.toggle(time.monotonic())
                    self._ui_dirty = True
            if (command == "camera_result" and request == "monitor" and self.auto_tune.enabled
                    and not self.phone_command_busy and not self.pending_phone_stop):
                if snapshot is None or (self.worker is not None and self.worker.decoder_trial.state == "trial"):
                    self.auto_tune.missing()
                elif (not self.closing and not self.stopping_worker and self.active_usb
                      and self.worker is not None and self.worker.usb_serial == completed_serial
                      and self.camera_serial == completed_serial):
                    now = time.monotonic()
                    frame_at = self.last_stats.last_frame_at
                    was_enabled = self.auto_tune.enabled
                    decision = self.auto_tune.decide(snapshot, vars(self.last_stats), now,
                        dirty=bool(changes(self.camera_original, self.camera_draft)[0]),
                        receiver_fresh=bool(frame_at and 0 <= now-frame_at < 2))
                    if was_enabled != self.auto_tune.enabled:
                        self._ui_dirty = True
                    if decision:
                        action, patch = decision
                        self.auto_history.append({"action": action, "patch": patch})
                        self.session_health.event(now, "auto_" + action)
                        if action in ("apply", "live"):
                            self.remote_camera("auto_apply", restart=action == "apply", automatic_patch=patch)
                        else:
                            self.worker.refresh_event.set()
                            self._clear_preview()
            if command == "camera_result" and request == "auto_apply":
                ok = confirmed_auto_write(write_ok, applied, snapshot)
                self.auto_history.append({"result": "confirmed" if ok else "unconfirmed"})
                if not ok:
                    self.auto_tune.stop("AUTO: zapis niepotwierdzony")
                    self._ui_dirty = True
        except queue.Empty:
            pass
        if self.pending_diagnostics and not self.phone_command_busy and not self.pending_phone_stop and not self.closing:
            self.pending_diagnostics = False
            if self.active_usb and not self.stopping_worker and self.worker is not None and self.worker.usb_serial:
                self.remote_camera("combined")
            else:
                self.export_diagnostics(fresh_phone=False)
        if (not self.closing and not self.stopping_worker and not self.phone_command_busy and self.active_usb
                and self.worker is not None and self.worker.usb_serial and time.monotonic() >= self.camera_poll_at):
            serial = self.worker.usb_serial
            visible_camera = self.active_tab == "camera" and self.controls_visible and not self.window_hidden
            if self.tripod_black_pending and time.monotonic() >= self.tripod_setup.deadline:
                self.tripod_setup.cancel()
                self.tripod_black_pending = False
            # Poll a pinned phone even during an outage or with the window minimized.
            if self.worker.is_alive():
                self.camera_auto_serial = serial
                self.remote_camera("monitor")
                self.camera_poll_at = time.monotonic() + (4.0 if not self.standby.state and (visible_camera or self.auto_tune.enabled or self.auto_arm_until or self.tripod_black_pending) else 15.0)
        interval = update_interval(active=bool(self.worker and self.worker.is_alive()),
                                   preview=self.preview_enabled, hidden=self.window_hidden,
                                   eco=self.eco_preview, closing=self.closing or self.stopping_worker)
        if interval != self._update_interval:
            pyglet.clock.unschedule(self.update)
            self._update_interval = interval
            pyglet.clock.schedule_interval(self.update, interval)
        if self.worker is not None and self.worker.stats.cleanup_waiting:
            if not self.stopping_worker:
                self.stop_receiver(reason="cleanup_waiting")
            message = "Wyjście obrazu nie odpowiada. Oczekuję na zakończenie sterownika."
            if self.status_text != message:
                self.status_text = message
                self._ui_dirty = True
        if self.closing:
            if self.pending_diagnostics and not self.phone_command_busy:
                self.pending_diagnostics = False
                self.export_diagnostics(fresh_phone=False)
            if self.phone_command_busy:
                self._draw_if_dirty(_dt)
                return
            if self.worker is not None and self.worker.is_alive():
                self._draw_if_dirty(_dt)
                return
            if not self.obs_video_bridge.close(wait=0.0):
                self._draw_if_dirty(_dt)
                return
            self.audio_monitor.stop()
            self.obs_audio_bridge.close()
            pyglet.clock.unschedule(self.update)
            if self.runtime_recorder is not None:
                self.runtime_recorder.wait()
            self.window.close()
            pyglet.app.exit()
            return
        if self.stopping_worker:
            if self.worker is None or not self.worker.is_alive():
                failures = self.worker.stats.cleanup_failures if self.worker is not None else self.last_stats.cleanup_failures
                self.worker = None
                self.stopping_worker = False
                self.status_text = "Błąd zamykania odbiornika. Rozłączono." if failures else "Rozłączono"
                self.active_usb = False
                self._clear_preview()
                self.has_audio_track = False
                self.last_stats = RuntimeStats(cleanup_failures=failures)
                self._ui_dirty = True
            # Ignore any queued events from the retiring connection.
        else:
            self._poll_events()
            # Retire all terminal workers, even when the event queue dropped a fatal event.
            if worker_ended(self.worker, self.stopping_worker):
                self.stop_receiver(reason='worker_exit')
                self.status_text = "Odbiornik zakończył pracę nieoczekiwanie. Rozłączono."
        now = time.monotonic()
        if self.worker is not None and self.worker.is_alive() and not self.stopping_worker and self.session_audit.due(now):
            self.session_audit.receiver(now, vars(self.last_stats), standby=bool(self.standby.state),
                                        resources=self.runtime_memory())
            self._record_runtime(now)
        self._sync_preview_epoch()
        preview_due = not self.eco_preview or now - self._last_preview_at >= 1 / 30.0
        frame_changed = self._consume_latest_frame() if self.preview_enabled and not self.window_hidden and not self.stopping_worker and preview_due else False
        if frame_changed:
            self._last_preview_at = now
            self._last_preview_arrival = now
        elif self.texture is not None and now - self._last_preview_arrival >= 2.0:
            self._clear_preview()
        ui_changed = False

        audio_error = self.audio_router.last_error or self.audio_monitor.last_error
        if not audio_error:
            self._last_audio_error = ""
        if audio_error and audio_error != self._last_audio_error:
            self._last_audio_error = audio_error
            self.status_text = "Błąd dźwięku. Sprawdź urządzenie odtwarzania."
            self._ui_dirty = True
            ui_changed = True

        now = time.monotonic()
        if not self.window_hidden and now - self._last_ui_refresh >= 0.25:
            self._last_ui_refresh = now
            if self._ui_dirty:
                self._rebuild_ui_cache()
                ui_changed = True
            else:
                ui_changed = self._refresh_ui_text() or ui_changed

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
            elif kind == "fatal":
                self.stop_receiver(reason="fatal")
                self.status_text = str(payload)

    def _clear_preview(self) -> None:
        self.preview_work.clear_converter()
        self.preview_work.clear_metrics()
        self.texture = None
        self._preview_texture = None
        self.texture_w = self.texture_h = 0
        self.display_fps = self.handoff_ms = self.upload_ms = 0.0
        self._frame_count = 0
        self._fps_started = time.perf_counter()
        self._last_preview_at = 0.0
        self._ui_dirty = True
        self.window.invalid = True

    def _sync_preview_epoch(self) -> bool:
        epoch = self.slot.epoch
        if epoch == self._preview_epoch:
            return False
        self._preview_epoch = epoch
        self._clear_preview()
        return True

    def _consume_latest_frame(self) -> bool:
        if not self.preview_work.ready(time.monotonic()):
            return False
        rendered = self.slot.consume(self.last_seq, self._render_preview_item)
        if self._sync_preview_epoch():
            return False
        return rendered

    def _render_preview_item(self, item) -> bool:
        seq, frame, decoded_at, overwritten = item
        self.last_seq = seq
        started = time.perf_counter()
        queue_wait = max(0.0, (time.monotonic() - decoded_at) * 1000.0)
        try:
            rgb = self.preview_work.convert(frame, self.eco_preview)
            plane = rgb.planes[0]
            raw_rgb = bytes(plane)
            line_size = int(plane.line_size)
            image = pyglet.image.ImageData(
                rgb.width, rgb.height, "RGB", raw_rgb, pitch=-line_size
            )
            rgb_prepared = time.perf_counter()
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
            texture_uploaded = time.perf_counter()
            self._sync_window_to_visible_video(
                rgb.width, rgb.height, raw_rgb, line_size, force=texture_changed
            )
        except Exception as exc:
            self.preview_work.failure(time.monotonic())
            self._clear_preview()
            self.status_text = f"Błąd podglądu OpenGL: {exc}"
            self._ui_dirty = True
            return False

        now = time.perf_counter()
        self.preview_work.success(queue_wait, (rgb_prepared - started) * 1000.0,
                                  (texture_uploaded - rgb_prepared) * 1000.0)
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

        # Keep the desktop layout stable during phone rotation.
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
            self._aspect_candidate_hits = min(2, self._aspect_candidate_hits + 1)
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
        left, bottom, available_w, available_h = preview_bounds(self.window.width, self.window.height, self.controls_visible)
        scale = min(available_w / source_w, available_h / source_h)
        draw_w = max(1, int(source_w * scale))
        draw_h = max(1, int(source_h * scale))
        x = left + (available_w - draw_w) // 2
        y = bottom + (available_h - draw_h) // 2
        tex.blit(x, y, width=draw_w, height=draw_h)

    def _add_rect(self, name: str, x: int, y: int, w: int, h: int, color, alpha: int = 255):
        rect = pyglet.shapes.Rectangle(x, y, w, h, color=color, batch=self.ui_batch, group=self.ui_base if name == "panel" else self.ui_background)
        rect.opacity = alpha
        self.ui_rects[name] = rect
        self.ui_objects.append(rect)
        return rect

    def _add_label(self, name: str, text: str, x: int, y: int, size: int = 11, *, color=None,
                   emphasis: bool = False, anchor_x: str = "left", anchor_y: str = "center"):
        if color is None:
            color = self.palette["text"]
        label = pyglet.text.Label(
            self._translated(name, text),
            x=x,
            y=y,
            font_name=FONTS.get(name[12:-6] if name.startswith("choose_lang_") else self.language, "Segoe UI"),
            font_size=size + (1 if emphasis else 0),
            color=color,
            anchor_x=anchor_x,
            anchor_y=anchor_y,
            batch=self.ui_batch,
            group=self.ui_foreground,
        )
        self.ui_labels[name] = label
        self.ui_objects.append(label)
        return label

    def _add_button(self, name: str, x: int, y: int, w: int, h: int, text: str, *, accent=False, active=False, danger=False) -> None:
        p = self.palette
        color = p["danger"] if danger else p["accent"] if accent or active else p["button"]
        self._add_rect(name + "_rect", x, y, w, h, color)
        self.hitboxes[name] = (x, y, w, h)
        text_color = (255, 255, 255, 255) if accent or active or danger else p["text"]
        label = self._add_label(name + "_label", text, x + w // 2, y + h // 2, 10,
                        color=text_color, emphasis=True, anchor_x="center")
        self._fit_button(name + "_label", label)

    def _rebuild_ui_cache(self) -> None:
        # Drop the previous batch as a whole; this happens only on resize/theme/control
        # state changes, never once per video frame.
        for obj in self.ui_objects:
            try:
                obj.delete()
            except Exception:
                pass
        self.ui_batch = pyglet.graphics.Batch()
        self.ui_base = pyglet.graphics.Group(order=0)
        self.ui_background = pyglet.graphics.Group(order=1)
        self.ui_foreground = pyglet.graphics.Group(order=2)
        self.ui_objects = []
        self.ui_labels = {}
        self.ui_rects = {}
        self.hitboxes.clear()

        if self.language_picker:
            self._build_language_cache()
        elif self.controls_visible:
            self._build_controls_cache()
        else:
            self._build_compact_cache()
        self._ui_dirty = False
        self._refresh_ui_text()

    def _translated(self, name, value):
        if name == "url" or name.startswith("choose_lang_"):
            return value
        result = translate(self.language, value)
        return result[:65] if name == "status" else result[:70] if name == "phone_status" else result

    def _fit_button(self, name, label):
        if not name.endswith("_label"):
            return
        box = self.hitboxes.get(name[:-6])
        if box is None:
            return
        label.font_size = 11
        while label.content_width > box[2] - 10 and label.font_size > 8:
            label.font_size -= 1

    def _open_language(self):
        self.controls_visible = True
        self.language_picker = True
        self.editing_url = False
        self._ui_dirty = True
        self.window.invalid = True

    def _choose_language(self, language):
        if language not in LANGUAGES:
            return
        first = not self.language_selected
        self.language = language
        self.language_selected = True
        self.language_picker = False
        self._save_settings()
        self._ui_dirty = True
        self.window.invalid = True
        if first and self.usb_on_launch and not self.self_test and self.worker is None:
            self.connect_usb()

    def _build_language_cache(self):
        p = self.palette
        x, top, w = 16, self.window.height, SIDEBAR - 32
        self._add_rect("panel", 0, 0, SIDEBAR, top, p["panel"])
        self._add_rect("brand", x, top - 55, 4, 36, p["accent"])
        self._add_label("title", "NikioCam", x + 14, top - 35, 23, emphasis=True)
        self._add_label("language_title", "Language / Choose your language", x, top - 100, 15, emphasis=True)
        self._add_label("language_hint", "13 languages • Select your preferred language", x, top - 129, 10, color=p["muted"])
        for code, native, dx, dy, bw, bh in picker_positions(w):
            self._add_button("choose_lang_" + code, x + dx, top - dy, bw, bh,
                             native + ("  ✓" if code == self.language else ""), active=code == self.language)
        self._add_label("language_saved", "Your choice is saved on this computer.", x, top - 485, 10, color=p["muted"])
        if self.language_selected:
            self._add_button("language_cancel", x, top - 542, w, 38, "Cancel / Back")
        if self.active_usb:
            self._add_button("phone_stop", x, top - 594, w, 38, "Zatrzymaj kamerę", danger=True)
        self._add_label("language_site", "nikio.pl", x, 22, 10, color=p["muted"])

    def _build_controls_cache(self) -> None:
        p = self.palette
        x, top, w = 16, self.window.height, SIDEBAR - 32
        self._add_rect("panel", 0, 0, SIDEBAR, top, p["panel"])
        self._add_rect("header_surface", 0, top - 119, SIDEBAR, 119, p["field"])
        self._add_rect("separator", SIDEBAR, 0, 1, top, p["border"])
        self._add_rect("brand", x, top - 43, 4, 28, p["accent"])
        self._add_label("title", "NikioCam", x + 12, top - 28, 20, emphasis=True)
        self._add_label("version", "v" + APP_VERSION, x + 132, top - 28, 8, color=p["muted"])
        self._add_button("language", x + 188, top - 45, 100, 32, "Language · " + self.language.upper(), accent=True)
        self._add_button("theme", x + 294, top - 45, 45, 32, "Motyw")
        self._add_button("hide", x + 345, top - 45, 43, 32, "Ukryj")
        self._add_label("subtitle", "Telefon jako kamera komputerowa • nikio.pl" + (" • USB" if self.active_usb else ""), x, top - 63, 10, color=p["muted"])
        for i, (tab, label) in enumerate(zip(TABS, ("Sieć", "USB", "Kamera", "Ustaw.", "Diag.", "O nas"))):
            self._add_button("tab_" + tab, x + i * 65, top - 110, 61, 32, label, active=self.active_tab == tab)
            if self.active_tab == tab:
                self._add_rect("tab_indicator", x + i * 65 + 5, top - 114, 51, 2, p["accent"])
        self._add_label("state", "", x, top - 132, 11, emphasis=True)
        if self.active_tab != "connection" and self.worker and self.worker.is_alive():
            self._add_button("connect", x + 282, top - 143, 106, 24, "Rozłącz", danger=True)
        self._add_label("status", "", x, top - 153, 9, color=p["muted"])
        self._add_rect("line", x, top - 169, w, 1, p["border"])
        connected = bool(self.worker and self.worker.is_alive())
        on = lambda value: "WŁ." if value else "WYŁ."
        if self.active_tab == "connection":
            self._add_label("address_label", "Zapisany adres sieciowy (RTSP)", x, top - 189, 10)
            self._add_button("paste_address", x + 284, top - 197, 104, 24, "Wklej adres")
            self._add_rect("url_field", x, top - 232, w, 34, p["field"])
            self.hitboxes["url"] = (x, top - 232, w, 34)
            self._add_label("url", "", x + 9, top - 215, 10)
            self._add_button("connect", x, top - 275, 190, 35,
                "Rozłącz" if connected else "Połącz (sieć)", accent=not connected, danger=connected)
            self._add_button("usb", x + 198, top - 275, 190, 35, "Połącz przez USB")
            self._add_label("output_label", "WYJŚCIE OBRAZU", x, top - 298, 9, color=p["muted"], emphasis=True)
            for i, (mode, title) in enumerate(zip(MODES, ("Mostek OBS", "Kamera OBS", "Unity Capture"))):
                self._add_button("output_" + mode, x + 132 * i, top - 340, 124, 34, title, active=self.video_output == mode)
            pw, ph, fps = PROFILES[self.virtual_profile]
            self._add_button("virtual_profile", x, top - 382, w, 34,
                f"{pw} × {ph} / {fps} FPS  ›" if self.video_output != "bridge" else "Profil kamery (tylko kamera Windows)")
            self._add_label("camera_status", "", x, top - 402, 9, color=p["muted"])
            self._add_button("preview", x, top - 445, 190, 32, "Podgląd: " + on(self.preview_enabled), active=self.preview_enabled)
            self._add_button("eco", x + 198, top - 445, 190, 32, "Oszczędny: " + on(self.eco_preview), active=self.eco_preview)
            self._add_label("metrics", "", x, top - 469, 10)
            self._add_label("obs_metrics", "", x, top - 491, 9, color=p["muted"])
            self._add_label("battery_line", "", x, top - 525, 10)
            self._add_label("battery_hint", "", x, top - 545, 9, color=p["muted"])
            self._add_label("power_advice", "", x, top - 568, 10, emphasis=True)
        elif self.active_tab == "usb":
            self._add_label("usb_heading", "POŁĄCZENIE PRZEWODOWE", x, top - 190, 10, emphasis=True)
            self._add_button("usb_on_launch", x, top - 232, w, 34, "Automatyczne USB przy starcie: " + on(self.usb_on_launch), active=self.usb_on_launch)
            self._add_label("usb_hint", "Ponowne połączenie dotyczy tego samego telefonu.", x, top - 251, 9, color=p["muted"])
            self._add_button("usb", x, top - 293, w, 34, "Połącz przez USB (F3)", accent=True)
            self._add_label("remote_heading", "STEROWANIE TELEFONEM (ADB)", x, top - 316, 10, emphasis=True)
            self._add_button("phone_open", x, top - 357, 190, 34, "Otwórz na telefonie")
            self._add_button("phone_status", x + 198, top - 357, 190, 34, "Sprawdź stan telefonu")
            self._add_button("phone_start", x, top - 399, 190, 34, "Uruchom i połącz", accent=True)
            self._add_button("phone_stop", x + 198, top - 399, 190, 34, "Zatrzymaj kamerę", danger=True)
            self._add_label("phone_status", "", x, top - 420, 9, color=p["muted"])
            self._add_label("phone_hint", "START wymaga odblokowanego telefonu i zgody ADB.", x, top - 444, 9, color=p["muted"])
            self._add_button("windows_startup", x, top - 500, w, 34,
                "Start z Windowsem: " + on(self.startup_enabled) if self.startup_available else "Start z Windowsem (tylko EXE)", active=self.startup_enabled)
            self._add_button("tripod_black", x, top - 542, w, 34, "Auto czarny ekran: " + on(self.tripod_black), active=self.tripod_black)
            self._add_label("tripod_hint", "Podwójne dotknięcie przywraca ekran telefonu.", x, top - 560, 9, color=p["muted"])
            self._add_label("battery_line", "", x, top - 590, 10)
            self._add_label("battery_hint", "", x, top - 610, 9, color=p["muted"])
            self._add_button("apk_update", x, top - 662, w, 34, "Aktualizuj APK przez USB")
        elif self.active_tab == "camera":
            self._add_button("cam_read", x, top - 210, 124, 32, "Odczytaj", accent=True)
            self._add_button("cam_safe", x + 132, top - 210, 124, 32, "1080p60 / 20")
            self._add_button("cam_undo", x + 264, top - 210, 124, 32, "Cofnij zapis")
            for i, (title, _) in enumerate(PAGES):
                self._add_button("cam_page_" + str(i), x + i*98, top - 250, 94, 30, title, active=self.camera_page == i)
            for i, field in enumerate(PAGES[self.camera_page][1]):
                self._add_button("cam_field_" + field, x + (i%2)*198, top - 295 - (i//2)*42, 190, 34,
                                 field_text(field, self.camera_draft, self.camera_choices))
            if self.camera_page == 3:
                self._add_button("phone_black_on", x, top - 379, 190, 34, "Czarny AMOLED")
                self._add_button("phone_black_off", x + 198, top - 379, 190, 34, "Pokaż ekran")
            self._add_button("cam_apply", x, top - 426, 190, 34, "Zapisz")
            self._add_button("cam_restart", x + 198, top - 426, 190, 34, "Zapisz + restart", accent=True)
            self._add_label("phone_status", "", x, top - 449, 9, color=p["muted"])
            self._add_label("cam_dirty", "", x, top - 469, 9, color=p["muted"])
            self._add_button("cam_discard", x + 282, top - 479, 106, 24, "Odrzuć zmiany")
            self._add_button("cam_report", x, top - 509, 190, 30, "Raport telefonu")
            self._add_button("cam_flush", x + 198, top - 509, 190, 30, "Odśwież odbiornik")
            self._add_label("cam_live", "", x, top - 528, 9, color=p["muted"])
            self._add_label("cam_sensor", "", x, top - 548, 9, color=p["muted"])
            self._add_label("cam_health", "", x, top - 568, 9, color=p["muted"])
            self._add_label("cam_lag", "", x, top - 588, 9, color=p["muted"])
            self._add_button("cam_auto", x, top - 632, 190, 32, "AUTO: " + on(self.auto_tune.enabled), active=self.auto_tune.enabled)
            self._add_button("cam_restore_auto", x + 198, top - 632, 190, 32, "Cofnij AUTO")
            self._add_label("cam_auto_status", "", x, top - 648, 9, color=p["muted"])
            self._add_label("battery_line", "", x, top - 670, 10)
            self._add_label("battery_hint", "", x, top - 690, 9, color=p["muted"])
        elif self.active_tab == "settings":
            self._add_label("decode_heading", "DEKODOWANIE I OPÓŹNIENIE", x, top - 190, 9, emphasis=True, color=p["muted"])
            self._add_button("gpu", x, top - 232, 190, 34, "CPU/GPU: AUTO" if self.auto_decoder else ("GPU" if self.hardware_decode else "CPU"), active=self.hardware_decode or self.auto_decoder)
            self._add_button("decoder", x + 198, top - 232, 190, 34, f"Wątki CPU: {self.decoder_threads}")
            self._add_button("latency_recovery", x, top - 274, w, 34, "Antylag: " + on(self.latency_recovery_enabled), active=self.latency_recovery_enabled)
            self._add_label("decode_help", "Zmiany dekodera działają po ponownym połączeniu.", x, top - 293, 9, color=p["muted"])
            self._add_label("audio_heading", "DŹWIĘK", x, top - 324, 9, emphasis=True, color=p["muted"])
            self._add_button("obs_audio", x, top - 365, 190, 34, "Dźwięk OBS: " + on(self.obs_audio_bridge.enabled), active=self.obs_audio_bridge.enabled)
            self._add_button("pc_monitor", x + 198, top - 365, 190, 34, "Odsłuch: " + on(self.audio_monitor.enabled), active=self.audio_monitor.enabled)
            self._add_label("audio_help", "Kamera wirtualna przesyła tylko obraz.", x, top - 386, 9, color=p["muted"])
            self._add_label("performance_heading", "WYDAJNOŚĆ PODGLĄDU", x, top - 416, 9, emphasis=True, color=p["muted"])
            self._add_button("preview", x, top - 458, 190, 34, "Podgląd: " + on(self.preview_enabled), active=self.preview_enabled)
            self._add_button("eco", x + 198, top - 458, 190, 34, "Oszczędny: " + on(self.eco_preview), active=self.eco_preview)
            self._add_button("preset_eco", x, top - 500, 190, 30, "Małe obciążenie")
            self._add_button("preset_quality", x + 198, top - 500, 190, 30, "Pełny podgląd")
            self._add_button("verified_profile", x, top - 544, w, 30, "Ostatni sprawdzony profil")
            self._add_label("profile_heading", "PROFILE KAMERY", x, top - 557, 10, emphasis=True)
            for index, (name, _) in enumerate(CAMERA_PROFILES):
                self._add_button("camera_profile_" + str(index), x + index%2*198, top - 598 - index//2*42, 190, 34, name)
            self._add_button("auto_on_usb", x, top - 682, w, 32, "AUTO przy sesji USB: " + on(self.auto_on_usb), active=self.auto_on_usb)
        elif self.active_tab == "diagnostics":
            for i, (name, label) in enumerate((("input_fps", "DEKODER"), ("output_fps", "WYJŚCIE"), ("preview_fps", "PODGLĄD"))):
                bx = x + i * 132
                self._add_rect(name + "_card", bx, top - 244, 124, 62, p["field"])
                self._add_label(name + "_title", label, bx + 10, top - 196, 8, color=p["muted"])
                self._add_label(name, "—", bx + 10, top - 222, 16, emphasis=True)
            for name, dy in (("metrics", 264), ("obs_metrics", 286), ("delay", 308), ("performance", 330), ("camera_status", 352), ("recovery", 374)):
                self._add_label(name, "", x, top - dy, 9, color=p["muted"])
            self._add_button("export", x, top - 422, w, 34, "Zapisz diagnostykę (F8)", accent=True)
            self._add_button("folder", x, top - 464, 190, 34, "Otwórz folder")
            self._add_button("help", x + 198, top - 464, 190, 34, "Pomoc (F9)")
            self._add_label("battery_line", "", x, top - 500, 10)
            self._add_label("battery_hint", "", x, top - 520, 9, color=p["muted"])
            self._add_label("trend_title", "Δ ≤ 5 min", x, top - 552, 10, emphasis=True)
            self._add_label("trend", "", x, top - 576, 10, color=p["muted"])
            self._add_label("decoder_trial", "", x, top - 602, 10, color=p["muted"])
            self._add_label("reconnect_reason", "", x, top - 622, 9, color=p["muted"])
            self._add_label("bottleneck_title", "Możliwe przyczyny spadku FPS", x, top - 650, 10, emphasis=True)
            self._add_label("bottleneck", "", x, top - 674, 9, color=p["muted"])
            self._add_label("power_advice", "", x, top - 699, 9, emphasis=True)
        elif self.active_tab == "about":
            self._add_label("about_title", "NikioCam • " + APP_VERSION, x, top - 196, 16, emphasis=True)
            self._add_label("about_text", "Darmowa kamera do OBS • bez znaku wodnego", x, top - 224, 10)
            self._add_label("about_support", "Obserwuj twórcę i wspieraj rozwój projektu", x, top - 253, 10, color=p["muted"])
            self._add_button("brand_website", x, top - 300, w, 36, "Strona • nikio.pl", accent=True)
            self._add_button("brand_tiktok", x, top - 348, w, 36, "TikTok • @nikio1337")
            self._add_button("brand_youtube", x, top - 396, w, 36, "YouTube • @nikiogaming")
            self._add_label("about_license", "MIT • na bazie CamDroid, z zachowaniem licencji", x, top - 430, 9, color=p["muted"])
        self._add_label("footer", "F1 panel  •  F2 start/stop  •  F3 USB  •  F8 raport", x, 18, 9, color=p["muted"])
        if not self.preview_enabled or self.texture is None:
            left, _, pw, ph = preview_bounds(self.window.width, self.window.height, True)
            self._add_label("empty_title", "Podgląd wyłączony" if not self.preview_enabled else "Oczekiwanie na obraz", left + pw // 2, ph // 2 + 12, 16, color=(190, 201, 217, 255), anchor_x="center")
            self._add_label("empty_subtitle", "Wyjście kamery działa niezależnie od podglądu", left + pw // 2, ph // 2 - 16, 9, color=(150, 164, 184, 255), anchor_x="center")

    def _build_compact_cache(self) -> None:
        self._add_button("show", 12, self.window.height - 46, 114, 34, "Pokaż panel")
        self._add_button("language", 132, self.window.height - 46, 100, 34, "Language · " + self.language.upper())

    def _set_label(self, name, value):
        label = self.ui_labels.get(name)
        if label is None:
            return False
        value = self._translated(name, value)
        if label.text == value:
            return False
        label.text = value
        self._fit_button(name, label)
        return True

    def _refresh_ui_text(self) -> bool:
        if self._ui_dirty or not self.controls_visible or self.language_picker:
            return False
        changed = False
        def put(name, value):
            nonlocal changed
            changed = self._set_label(name, value) or changed
        s = self.last_stats
        video = self.obs_video_bridge.snapshot_stats()
        active = bool(self.worker and self.worker.is_alive())
        age = time.monotonic() - s.last_frame_at if s.last_frame_at else None
        label, tone = connection_state(active, self.stopping_worker, self.closing, age)
        put("state", label)
        if "state" in self.ui_labels and self.ui_labels["state"].color != self.palette[tone]:
            self.ui_labels["state"].color = self.palette[tone]
            changed = True
        status = self.status_text
        if self.standby.state and self.active_usb and not self.stopping_worker and not self.closing:
            status = QUALITY_LABELS[self.language][self.standby.state]
        put("status", status)
        put("phone_status", self.phone_status)
        battery_line, battery_hint = battery_labels(self.camera_report if time.monotonic() - self.camera_read_at < 25 else None)
        put("battery_line", battery_line)
        put("battery_hint", battery_hint)
        if self.active_tab in ("connection", "diagnostics"):
            summary = self.session_health.summary(time.monotonic()) if self.active_usb else {}
            advice = power_advice(summary) if not self.standby.state else None
            put("power_advice", POWER_ADVICE[self.language][advice] if advice else "")
            if self.active_tab == "diagnostics":
                put("trend", trend_text(summary) or "—")
        if self.active_tab == "camera":
            for field in PAGES[self.camera_page][1]:
                put("cam_field_" + field + "_label", field_text(field, self.camera_draft, self.camera_choices))
            if self.camera_original:
                conflicts = self._draft_conflicts()
                put("cam_dirty", f"Zmiany: {len(changes(self.camera_original, self.camera_draft)[0])}" + (f" • ! {len(conflicts)}" if conflicts else ""))
            else:
                put("cam_dirty", "Odczytaj")
            fresh = time.monotonic() - self.camera_read_at < 12
            put("cam_live", camera_telemetry(self.camera_report) if fresh else "Telemetria: odczytaj telefon")
            put("cam_sensor", sensor_telemetry(self.camera_report) if fresh else "Matryca: brak aktualnego pomiaru")
            thermal, lag = camera_health_hint(self.camera_report if fresh else None, s.relative_delay_ms)
            put("cam_health", thermal)
            put("cam_lag", lag)
            put("cam_auto_label", "AUTO: " + ("WŁ." if self.auto_tune.enabled else "WYŁ."))
            put("cam_auto_status", self.auto_tune.status)
            put("cam_restore_auto_label", "Cofnij AUTO" + f" ({len(self.auto_rollback.patch(self.camera_serial, self.camera_original))})")
        shown = display_address(self.url_text, self.editing_url)
        caret = "|" if self.editing_url and int(time.monotonic() * 2) % 2 == 0 else ""
        put("url", ("…" + shown[-47:] if len(shown) > 48 else shown) + caret)
        put("metrics", f"Wejście: {s.width or '—'}×{s.height or '—'}  •  {s.decode_fps:.1f} FPS  •  {s.codec}")
        put("obs_metrics", f"Wyjście: {video.publish_fps:.1f} FPS  •  pominięte: {video.frames_dropped}")
        put("input_fps", f"{s.decode_fps:.1f}")
        put("output_fps", f"{video.publish_fps:.1f}")
        put("preview_fps", f"{self.display_fps:.1f}")
        relative = "—" if s.relative_delay_ms is None else f"{s.relative_delay_ms:.0f} ms"
        put("delay", f"Przyrost opóźnienia: {relative}  •  {s.decoder_backend}")
        put("performance", f"{s.input_video_mbps:.1f} Mb/s  •  dekoder {s.decode_ms_per_frame:.1f} ms/kl.")
        put("recovery", f"Próby: {s.connection_attempts} • wznowienia: {s.reconnects} • przerwa: {s.retry_delay_s:g} s")
        put("decoder_trial", f"CPU/GPU: {s.decoder_trial} • AUTO: {s.decoder_trials}/1")
        put("reconnect_reason", f"RTSP: {s.last_reconnect_reason}")
        if self.active_tab == "diagnostics":
            codes = self._quality_codes()
            labels = [QUALITY_LABELS[self.language].get(code, code) for code in codes[:2]]
            put("bottleneck", " / ".join(labels) + (f" +{len(codes)-2}" if len(codes)>2 else ""))
        info = self.obs_video_bridge.endpoint
        if video.last_error:
            info = video.last_error if self.video_output != "bridge" else "Błąd mostka OBS. Sprawdź połączenie."
        elif self.video_output != "bridge":
            info += " • " + ("nadaje" if video.publish_fps > 0 else "oczekuje")
        put("camera_status", info[:58])
        for name in ("empty_title", "empty_subtitle"):
            if name in self.ui_labels and self.texture is not None:
                put(name, "")
        return changed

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
            if self.closing:
                return
            if name != "url" and self.editing_url:
                self.editing_url = False
                self._save_settings()
            manual_edit = name in ("cam_undo", "cam_safe", "cam_apply", "cam_restart", "cam_flush", "cam_restore_auto", "cam_discard") or name == "verified_profile" or name.startswith(("cam_field_", "camera_profile_"))
            if manual_edit:
                self.auto_arm_until = 0.0
            if self.auto_tune.enabled and manual_edit:
                self.auto_tune.stop("AUTO: przejęto sterowanie ręczne")
                self._ui_dirty = True
            if name == "language":
                self._open_language()
            elif name.startswith("choose_lang_"):
                self._choose_language(name[12:])
            elif name == "language_cancel":
                self.language_picker = False
                self._ui_dirty = True
            elif name.startswith("tab_"):
                self.active_tab = name[4:]
                if self.active_tab in ("camera", "usb", "diagnostics"):
                    self.camera_poll_at = 0.0
                self._ui_dirty = True
            elif name == "cam_read" or name == "cam_report":
                self.remote_camera("report" if name == "cam_report" else "read")
            elif name.startswith("cam_page_"):
                self.camera_page = int(name.rsplit("_",1)[1])
                self._ui_dirty = True
            elif name == "auto_on_usb":
                if self.auto_on_usb:
                    self.auto_on_usb = False
                    self.auto_arm_until = 0.0
                elif self.self_test or self._confirm_auto_usb():
                    self.auto_on_usb = True
                self._save_settings()
                self._ui_dirty = True
            elif name == "cam_auto":
                self.auto_arm_until = 0.0
                if self.auto_tune.enabled:
                    self.auto_tune.stop("AUTO wyłączone")
                elif self.active_usb and self.worker is not None and self.worker.usb_serial and not self.stopping_worker:
                    if sys.platform != "win32" or self._confirm_auto_tune():
                        self.auto_tune.toggle(time.monotonic())
                        self.camera_poll_at = 0.0
                else:
                    self.phone_status = "Najpierw uruchom kamerę i połącz USB."
                self._ui_dirty = True
            elif name == "tripod_black":
                self.tripod_black = not self.tripod_black
                self.tripod_setup.begin(time.monotonic(), self.tripod_black and self.active_usb)
                self.tripod_black_pending = self.tripod_setup.pending
                self.camera_poll_at = 0.0
                self._save_settings()
                self._ui_dirty = True
            elif name == "cam_discard":
                if not self.phone_command_busy or self.phone_inflight in ("monitor", "report", "combined", "read"):
                    self.pending_field = None
                    self.pending_camera_request = None
                    if self.camera_report_serial == self.camera_serial and isinstance(self.camera_report, dict):
                        actual = self.camera_report.get("config")
                        if isinstance(actual, dict) and actual:
                            self.camera_original = dict(actual)
                    self.camera_draft = dict(self.camera_original)
                    self.phone_status = "Odrzucono niezapisane zmiany."
                    self.camera_poll_at = 0.0
                    self._ui_dirty = True
            elif name == "cam_restore_auto":
                if self.phone_command_busy and self.phone_inflight not in ("monitor", "report", "combined", "read"):
                    self.phone_status = "Trwa polecenie USB. Spróbuj ponownie."
                elif changes(self.camera_original, self.camera_draft)[0]:
                    self.phone_status = "Najpierw zapisz lub odrzuć zmiany."
                else:
                    patch = self.auto_rollback.patch(self.camera_serial, self.camera_original)
                    if patch:
                        self.camera_draft.update(patch)
                        self.phone_status = "Przygotowano cofnięcie. Zapisz + restart."
                    else:
                        self.phone_status = "Brak zmian AUTO do cofnięcia."
                self._ui_dirty = True
            elif name == "cam_undo":
                if self.camera_undo and self.camera_undo_serial == self.camera_serial and (not self.phone_command_busy or self.phone_inflight in ("monitor", "report", "combined")):
                    self.camera_draft.update(self.camera_undo)
                    self.phone_status = "Przygotowano cofnięcie. Zapisz + restart."
                    self._ui_dirty = True
                else:
                    self.phone_status = "Brak poprzedniej konfiguracji do cofnięcia."
            elif name == "verified_profile":
                self.active_tab = "camera"
                if (self.camera_original and self.camera_serial
                        and self.camera_report_serial == self.camera_serial
                        and 0 <= time.monotonic()-self.camera_read_at < 25
                        and (not self.phone_command_busy or self.phone_inflight in ("monitor", "report", "combined"))):
                    patch = (self.verified_profile.stage(self.camera_serial, self.camera_original)
                             if self.camera_draft.get("camera_id") == self.camera_original.get("camera_id") else {})
                    if patch:
                        self.camera_draft.update(patch)
                        self.phone_status = "Profil przygotowany. Kliknij Zapisz + restart."
                    else:
                        self.phone_status = "Brak sprawdzonego profilu."
                else:
                    self.remote_camera("read")
                self._ui_dirty = True
            elif name.startswith("camera_profile_"):
                if self.auto_tune.enabled:
                    self.auto_tune.stop("AUTO: przejęto sterowanie ręczne")
                if self.camera_original and (not self.phone_command_busy or self.phone_inflight in ("monitor", "report", "combined")):
                    index = int(name.rsplit("_", 1)[1])
                    self.camera_draft.update(stage_profile(index, self.camera_original))
                    self.phone_status = "Profil przygotowany. Kliknij Zapisz + restart."
                    self.active_tab = "camera"
                else:
                    self.active_tab = "camera"
                    self.remote_camera("read")
                self._ui_dirty = True
            elif name == "cam_safe":
                if self.camera_original and (not self.phone_command_busy or self.phone_inflight in ("monitor", "report", "combined")):
                    self.camera_draft.update({k:v for k,v in SAFE.items() if k in self.camera_original})
                    self.phone_status = "Profil przygotowany. Kliknij Zapisz + restart."
                    self._ui_dirty = True
            elif name.startswith("cam_field_"):
                field = name[10:]
                if not self.phone_command_busy or self.phone_inflight in ("monitor", "report", "combined"):
                    if field in self.camera_draft:
                        if edit_field(field, self.camera_draft, self.camera_choices):
                            self.phone_status = "Zmieniono pole. Kliknij Zapisz + restart."
                            self._ui_dirty = True
                        else:
                            self.phone_status = "Brak innych dostępnych wartości."
                    else:
                        self.pending_field = field
                        self.remote_camera("read")
                else:
                    self.phone_status = "Trwa zapis lub polecenie USB. Spróbuj ponownie."
            elif name == "cam_flush":
                if self.worker and self.worker.is_alive() and not self.stopping_worker:
                    self.worker.refresh_event.set()
                    self._clear_preview()
                    self.phone_status = "Odświeżanie połączenia bez restartu telefonu…"
                else:
                    self.phone_status = "Najpierw połącz odbiornik."
            elif name in ("phone_black_on", "phone_black_off"):
                self.tripod_setup.cancel()
                self.tripod_black_pending = False
                self.send_phone_command(name[6:])
            elif name in ("cam_apply", "cam_restart"):
                self.remote_camera("apply", restart=name == "cam_restart")
            elif name == "windows_startup":
                self.toggle_windows_startup()
            elif name == "usb_on_launch":
                self.usb_on_launch = not self.usb_on_launch
                self._save_settings()
                self._ui_dirty = True
            elif name in ("phone_open", "phone_start", "phone_stop", "phone_status"):
                self.send_phone_command(name[6:])
            elif name == "apk_update":
                self.update_phone_apk()
            elif name == "export":
                self.request_combined_diagnostics()
            elif name == "folder":
                self.open_diagnostics_folder()
            elif name.startswith("brand_"):
                import webbrowser
                url = CREATOR_LINKS.get(name[6:])
                if url and not self.self_test:
                    try:
                        webbrowser.open(url)
                    except Exception:
                        self.status_text = "Nie można otworzyć przeglądarki."
            elif name == "help":
                self.show_camera_help()
            elif name == "show":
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
            elif name.startswith("output_"):
                self._change_video_output(mode=name[7:])
            elif name == "paste_address":
                self.paste_address()
            elif name in ("preset_eco", "preset_quality"):
                self.apply_preview_preset(name == "preset_eco")
            elif name == "virtual_profile":
                self._change_video_output(profile_only=True)
            elif name == "decoder":
                self.decoder_threads = {1: 2, 2: 4, 4: 1}[self.decoder_threads]
                self.status_text = "Zmieniono liczbę wątków. Rozłącz i połącz ponownie."
                self._save_settings()
                self._ui_dirty = True
            elif name == "gpu":
                if self.auto_decoder:
                    self.auto_decoder = self.hardware_decode = False
                elif self.hardware_decode:
                    self.hardware_decode = False
                    self.auto_decoder = True
                else:
                    self.hardware_decode = True
                self.status_text = "Zmieniono GPU. Rozłącz i połącz ponownie."
                self._save_settings()
                self._ui_dirty = True
            elif name == "latency_recovery":
                self.latency_recovery_enabled = not self.latency_recovery_enabled
                self.status_text = "Zmieniono antylag. Rozłącz i połącz ponownie."
                self._save_settings()
                self._ui_dirty = True
            elif name == "usb":
                self.connect_usb()
            elif name == "url":
                if not self.editing_url:
                    self.address_before_edit = self.url_text
                self.editing_url = True
            self._last_ui_refresh = 0.0
            self.window.invalid = True
            return
        if self.editing_url:
            self._save_settings()
        self.editing_url = False
        self._last_ui_refresh = 0.0
        self.window.invalid = True

    def on_text(self, text: str):
        if not self.editing_url:
            return
        if text and all(ord(ch) >= 32 for ch in text):
            self.url_text = clean_address(self.url_text + text)
            self._last_ui_refresh = 0.0
            self.window.invalid = True

    def on_key_press(self, symbol: int, modifiers: int):
        if self.closing:
            return
        if key is not None and symbol == key.F6:
            self._open_language()
            return
        if key is not None and symbol == key.F7 and self.active_usb:
            self.send_phone_command("stop")
            return
        if self.language_picker:
            if key is not None and symbol == key.F8:
                self.request_combined_diagnostics()
                return
            if key is not None and symbol == key.ESCAPE and self.language_selected:
                self.language_picker = False
                self._ui_dirty = True
                self.window.invalid = True
            return
        if not self.editing_url or key is None:
            if key is not None and symbol == key.F2:
                self.toggle_receiver()
                self._ui_dirty = True
                self.window.invalid = True
                return
            if key is not None and symbol == key.F3:
                self.connect_usb()
                return
            if key is not None and symbol == key.F4:
                self.apply_preview_preset(not self.eco_preview)
                return
            if key is not None and symbol == key.F8:
                self.request_combined_diagnostics()
                return
            if key is not None and symbol == key.F9:
                self.show_camera_help()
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
            self.url_text = self.address_before_edit
            self.editing_url = False
        elif symbol == key.V and (modifiers & key.MOD_CTRL):
            try:
                clip = self.window.get_clipboard_text()
                if clip:
                    self.url_text = clean_address(self.url_text + clip.strip())
            except Exception:
                pass
        elif symbol == key.A and (modifiers & key.MOD_CTRL):
            self.url_text = ""
        self._last_ui_refresh = 0.0
        self.window.invalid = True

    def toggle_windows_startup(self):
        if not self.startup_available:
            self.phone_status = "Autostart dostępny w zbudowanym EXE."
            return
        try:
            windows_startup.set_enabled(sys.executable, not self.startup_enabled)
            self.startup_enabled = windows_startup.enabled(sys.executable)
            self.phone_status = "Zmieniono autostart bieżącego użytkownika Windows."
        except OSError:
            self.phone_status = "Nie udało się zmienić autostartu Windows."
        self._ui_dirty = True
        self.window.invalid = True

    def _confirm_auto_usb(self):
        import ctypes
        from i18n import AUTO_USB_CONSENT
        return ctypes.windll.user32.MessageBoxW(None, AUTO_USB_CONSENT[self.language] + "\n\n" + AUTO_CONSENT[self.language], APP_TITLE, 0x24) == 6

    def _confirm_auto_tune(self):
        import ctypes
        return ctypes.windll.user32.MessageBoxW(None,
            AUTO_CONSENT[self.language], APP_TITLE, 0x24) == 6

    def _draft_conflicts(self):
        if self.camera_report_serial != self.camera_serial or not isinstance(self.camera_report, dict):
            return ()
        return draft_conflicts(self.camera_original, self.camera_draft, self.camera_report.get("config"), FIELDS)

    def remote_camera(self, command, restart=False, automatic_patch=None, pinned_serial=None):
        if self.closing:
            return
        if self.phone_command_busy:
            if command != "monitor" and self.phone_inflight in ("monitor", "report", "combined") and self.pending_camera_request is None and self.phone_inflight_serial:
                self.pending_camera_request = (command, restart, self.phone_inflight_serial)
                self.phone_status = "Polecenie oczekuje na zakończenie odczytu…"
            elif command != "monitor":
                self.phone_status = "Trwa polecenie USB. Spróbuj ponownie."
            return
        if self.worker and self.worker.is_alive() and not self.active_usb:
            self.phone_status = "Najpierw rozłącz sieć. Sterowanie przez USB."
            return
        if self.active_usb and self.worker is not None and not self.worker.usb_serial:
            self.phone_status = "Poczekaj na identyfikację telefonu USB."
            if command == "combined": self.export_diagnostics(fresh_phone=False)
            return
        patch, expected = changes(self.camera_original, self.camera_draft)
        if command == "auto_apply":
            if not self.auto_tune.enabled or patch or not automatic_patch or self.worker is None or self.camera_serial != self.worker.usb_serial:
                return
            patch = dict(automatic_patch)
            if not all(k in self.camera_original for k in patch):
                self.auto_tune.missing()
                return
            expected = {k: self.camera_original[k] for k in patch}
        if command == "apply" and self._draft_conflicts():
            self.phone_status = "Ustawienia zmieniły się na telefonie. Odczytaj ponownie."
            self._ui_dirty = True
            return
        if command == "apply" and (not self.camera_original or (not patch and not restart)):
            self.phone_status = "Brak zmian. Najpierw odczytaj telefon."
            return
        self.phone_command_busy = True
        self.camera_poll_at = time.monotonic() + 4.0
        if command != "monitor":
            self.phone_status = "Komunikacja z telefonem…"
            self._ui_dirty = True
        serial = pinned_serial or (self.worker.usb_serial if self.active_usb and self.worker is not None else None)
        previous = self.camera_serial
        self.phone_inflight = command
        self.phone_inflight_serial = serial
        cancel = threading.Event()
        self.phone_read_cancel = cancel
        def work():
            snapshot = None
            applied = {}
            write_ok = False
            target = serial
            try:
                adb = find_adb()
                run = lambda *args: _run(adb, *args)
                if target is None:
                    target = run("-d", "get-serialno").strip()
                    if not target or target == "unknown":
                        raise UsbSetupError("Nie znaleziono telefonu USB.")
                read_run = lambda *args: _run(adb, *args, cancel=cancel)
                if command in ("apply", "auto_apply"):
                    if cancel.is_set():
                        raise PassiveCancelled()
                    if previous != target:
                        raise UsbSetupError("Zmieniono telefon. Odczytaj ustawienia ponownie.")
                    code, message, _ = camera_request("apply", run, expected_serial=target, patch=patch, expected=expected, restart=restart, automatic=command == "auto_apply")
                    write_ok = code in (20,21,31)
                    if code in (20,21,24,26,30,31):
                        if code != 24:
                            applied = patch
                        try:
                            _, _, snapshot = camera_request("read", read_run, expected_serial=target)
                        except Exception:
                            snapshot = None
                        if snapshot is None:
                            message += " Odczytaj stan ponownie."
                else:
                    _, message, snapshot = camera_request("read", read_run, expected_serial=target)
                    if command == "report" and snapshot is not None:
                        from datetime import datetime
                        folder = Path.home() / "NikioCam-diagnostyka"
                        folder.mkdir(exist_ok=True)
                        path = folder / datetime.now().strftime("Telefon-%Y%m%d-%H%M%S-%f.json")
                        save_json_atomic(path, snapshot)
                        message = "Raport telefonu zapisany w folderze diagnostyki."
            except PassiveCancelled:
                message = "STOP oczekuje na zakończenie polecenia…"
            except Exception as exc:
                message = str(exc) if isinstance(exc, UsbSetupError) else "Błąd odczytu lub zapisu. Odczytaj stan telefonu."
            self.phone_commands.put_nowait(("camera_result", (message, snapshot, target, command, write_ok, applied)))
        threading.Thread(target=work, name="nikio-camera-config", daemon=True).start()

    def _quality_codes(self):
        now = time.monotonic()
        fresh = bool(self.camera_read_at and 0 <= now-self.camera_read_at < 25
                     and self.worker is not None and self.worker.usb_serial
                     and self.camera_report_serial == self.worker.usb_serial)
        frame = self.last_stats.last_frame_at
        live = bool(frame and 0 <= now-frame < 2)
        stats = vars(self.last_stats) if live else {}
        return bottlenecks(self.camera_report, stats,
                           self.last_stats.obs_video_fps if live else None,
                           fresh and self.active_usb, receiver_fresh=live,
                           output_target_fps=PROFILES[self.virtual_profile][2] if self.video_output != "bridge" else None)

    def update_phone_apk(self):
        if self.self_test or self.closing:
            return
        # The receiver's old direct install path bypassed the builder reservation,
        # pairing, signature verification and shared checkout lock.
        self.phone_status = "Zatrzymaj kamere, zamknij odbiornik i uzyj Aktualizuj Android USB w builderze."
        self._ui_dirty = True
        self.window.invalid = True

    def send_phone_command(self, command, pinned_serial=None):
        if command == "stop":
            self.auto_arm_until = 0.0
            self.tripod_setup.cancel()
            self.pending_manual = None
            self.tripod_black_pending = False
            self.pending_field = None
            self.auto_tune.stop("AUTO: ręczny STOP")
            self.pending_camera_request = None
            self._ui_dirty = True
            self.window.invalid = True
        if command == "start" and (self.stopping_worker or self.pending_phone_stop or self.phone_inflight == "stop"):
            return
        if self.closing and not (command == "stop" and pinned_serial):
            return
        if self.phone_command_busy:
            if command == "stop":
                self.pending_phone_stop = True
                if self.phone_read_cancel is not None:
                    self.phone_read_cancel.set()
                self.pending_phone_stop_serial = self.phone_inflight_serial or (self.worker.usb_serial if self.active_usb and self.worker is not None else None)
                self.phone_connect_after_start = False
                self.phone_status = "STOP oczekuje na zakończenie polecenia…"
            elif not self.pending_phone_stop and self.active_usb and self.worker is not None and (queued := queue_explicit(command, self.phone_inflight, self.worker.usb_serial, self.pending_manual)):
                self.pending_manual = queued
                if command == "start":
                    self.pending_camera_request = None
                    self.pending_field = None
                    self.auto_arm_until = 0.0
                self.phone_status = "Polecenie oczekuje na zakończenie odczytu…"
                self._ui_dirty = True
                self.window.invalid = True
            else:
                self.phone_status = "Trwa polecenie USB. Spróbuj ponownie."
            return
        if self.active_usb and self.worker is not None and not self.worker.usb_serial and pinned_serial is None:
            self.phone_status = "Poczekaj na identyfikację telefonu USB."
            return
        self.phone_command_busy = True
        if command == "start" and self.worker and self.worker.is_alive() and not self.active_usb:
            self.phone_command_busy = False
            self.phone_status = "Rozłącz sieć przed uruchomieniem przez USB."
            self._ui_dirty = True
            return
        self.phone_connect_after_start = command == "start" and not self.stopping_worker and not (self.worker and self.worker.is_alive())
        self.phone_status = "Wysyłanie polecenia do telefonu…"
        self._ui_dirty = True
        serial = pinned_serial or (self.worker.usb_serial if self.active_usb and self.worker is not None else None)
        self.phone_inflight = command
        self.phone_inflight_serial = serial
        def work():
            target = serial
            try:
                adb = find_adb()
                run = lambda *args: _run(adb, *args)
                if target is None:
                    target = run("-d", "get-serialno").strip()
                    if not target or target == "unknown":
                        target = None
                        raise UsbSetupError("Nie znaleziono telefonu USB.")
                result = phone_command(command, run, expected_serial=target)
            except UsbSetupError as exc:
                result = str(exc)
            except Exception:
                result = "Nie udało się wykonać polecenia ADB."
            self.phone_commands.put_nowait((command, (result, target)))
        threading.Thread(target=work, name="nikio-phone-command", daemon=True).start()

    def connect_usb(self, expected_serial=None):
        if self.closing or self.stopping_worker or (self.worker and self.worker.is_alive()):
            self.status_text = "Najpierw rozłącz bieżące połączenie."
        else:
            self.start_receiver(usb=True, expected_serial=expected_serial)
        self._ui_dirty = True
        self.window.invalid = True

    def paste_address(self):
        try:
            value = clean_address(self.window.get_clipboard_text().strip())
            if not value:
                return
            ReceiverConfig(value).validate()
            if self.worker and self.worker.is_alive():
                self.status_text = "Rozłącz odbiornik przed zmianą adresu."
                return
            self.url_text = value
            self.auto_usb = value == USB_URL
            self.editing_url = False
            self._save_settings()
            self.status_text = "Adres wklejony. Naciśnij Połącz."
        except Exception:
            self.status_text = "Schowek nie zawiera poprawnego adresu RTSP."
        self.window.invalid = True

    def apply_preview_preset(self, eco):
        self.preview_enabled = True
        self.eco_preview = eco
        self.slot.set_enabled(not self.window_hidden and not self.stopping_worker and not self.closing)
        self._last_preview_at = 0.0
        self.status_text = "Oszczędny podgląd: 960 px / 30 FPS." if eco else "Pełny podgląd."
        self._save_settings()
        self._ui_dirty = True
        self.window.invalid = True

    def show_camera_help(self):
        if sys.platform == "win32":
            import ctypes
            ctypes.windll.user32.MessageBoxW(None,
                HELP[self.language] + "\n\nLanguage: F6\nnikio.pl • TikTok: @nikio1337 • YouTube: @nikiogaming", APP_TITLE, 0x40)

    def open_diagnostics_folder(self):
        try:
            import os
            folder = Path.home() / "NikioCam-diagnostyka"
            folder.mkdir(exist_ok=True)
            os.startfile(str(folder))
        except (OSError, AttributeError):
            self.status_text = "Nie można otworzyć folderu diagnostyki."
        self.window.invalid = True

    def request_combined_diagnostics(self):
        if self.active_usb and not self.stopping_worker and self.worker is not None and self.worker.usb_serial:
            if self.phone_command_busy:
                self.pending_diagnostics = True
                self.phone_status = "Polecenie oczekuje na zakończenie odczytu…"
                self.window.invalid = True
            else:
                self.remote_camera("combined")
        else:
            self.export_diagnostics(fresh_phone=False)

    def export_diagnostics(self, fresh_phone=False) -> None:
        # Explicit export only. Exclude URLs, credentials, addresses and error text.
        from datetime import datetime, timezone
        stats = dict(vars(self.last_stats))
        if self.worker is not None and self.worker.stats.cleanup_waiting:
            stats["cleanup_waiting"] = True
            stats["cleanup_failures"] = self.worker.stats.cleanup_failures
        last_frame = stats.pop("last_frame_at", 0)
        stats["last_frame_age_ms"] = round(max(0, time.monotonic() - last_frame) * 1000) if last_frame else None
        output_stats = self.obs_video_bridge.snapshot_stats()
        health_summary = self.session_health.summary(time.monotonic())
        report = {
            "schema": 1,
            "version": APP_VERSION,
            "video_output": {"mode": self.video_output, "profile": list(PROFILES[self.virtual_profile]),
                             "published": output_stats.frames_published, "skipped": output_stats.frames_dropped,
                             "fps": output_stats.publish_fps, "error": bool(output_stats.last_error),
                             "lifecycle": self.obs_video_bridge.lifecycle_snapshot()},
            "utc": datetime.now(timezone.utc).isoformat(),
            "receiver": stats,
            "audio_monitor": self.audio_monitor.snapshot(),
            "phone_last_read": self.camera_report,
            "phone_read_utc": self.camera_report_utc,
            "phone_read_age_s": round(max(0, time.monotonic()-self.camera_read_at), 2) if self.camera_read_at else None,
            "phone_fresh_for_export": bool(fresh_phone),
            "phone_recent_samples": list(self.camera_history),
            "possible_bottlenecks": list(self._quality_codes()),
            "receiver_standby": self.standby.state,
            "whole_session": self.session_audit.summary(time.monotonic()),
            "recent_trends": self.session_audit.trends.snapshot(),
            "verified_profile": {"observed_this_session": self.verified_profile.saved,
                                 "available": bool(self.verified_profile.stage(self.camera_serial, self.camera_original))},
            "monitor_failures": self.monitor_failures,
            "pending_manual_command": self.pending_manual[0] if self.pending_manual else None,
            "camera_conflicts": list(self._draft_conflicts()),
            "power_advice": power_advice(health_summary) if self.active_usb and not self.standby.state else None,
            "session_health": {"summary": health_summary,
                               "samples": list(self.session_health.samples),
                               "events": list(self.session_health.events)},
            "desktop_config": {"loaded": bool(self.camera_original), "fields": sorted(self.camera_original),
                               "draft_changes": sorted(changes(self.camera_original, self.camera_draft)[0]),
                               "tripod_black": self.tripod_black, "tripod_black_status": self.tripod_black_status},
            "auto_tune": {"enabled": self.auto_tune.enabled, "status": self.auto_tune.status,
                          "restarts_requested": self.auto_tune.count, "refreshes": self.auto_tune.refreshes,
                          "live_changes": self.auto_tune.live_changes,
                          "rollback_fields": sorted(self.auto_rollback.patch(self.camera_serial, self.camera_original)),
                          "history": list(self.auto_history)},
            "preview": {"enabled": self.preview_enabled, "eco": self.eco_preview,
                        "fps": self.display_fps, "handoff_ms": self.handoff_ms,
                        "upload_ms": self.upload_ms, "overwritten": self.overwritten,
                        "work": self.preview_work.snapshot(),
                        "slot": self.slot.snapshot(),
                        "texture_width": self.texture_w if self.texture is not None else 0,
                        "texture_height": self.texture_h if self.texture is not None else 0},
            "requested": {"usb_on_launch": self.usb_on_launch, "usb": self.auto_usb, "active_usb": self.active_usb,
                          "gpu": self.hardware_decode, "auto_decoder": self.auto_decoder, "cpu_threads": self.decoder_threads,
                          "antylag": self.latency_recovery_enabled},
        }
        try:
            folder = Path.home() / "NikioCam-diagnostyka"
            folder.mkdir(exist_ok=True)
            name = datetime.now(timezone.utc).strftime("NikioCam-%Y%m%d-%H%M%S-%f.json")
            save_json_atomic(folder / name, diagnostic_json(report))
            self.status_text = "Zapisano: " + name
            # JSON is the primary report; a sidecar failure must not invalidate it.
            try:
                (folder / name).with_suffix(".html").write_text(render_html(report["recent_trends"]), encoding="utf-8")
                self.status_text += " + HTML"
            except (OSError, ValueError) as exc:
                self.status_text += " (HTML: " + type(exc).__name__ + ")"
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

    def start_receiver(self, usb=None, expected_serial=None) -> None:
        if self.closing or self.stopping_worker or self.phone_command_busy or (self.worker and self.worker.is_alive()):
            return
        self.stopping_worker = False
        use_usb = (self.url_text.strip() == USB_URL and self.auto_usb) if usb is None else bool(usb)
        config = ReceiverConfig(USB_URL if use_usb else self.url_text, self.decoder_threads, use_usb,
                                self.hardware_decode, self.latency_recovery_enabled, self.auto_decoder)
        try:
            config.validate()
        except ValueError as exc:
            self.status_text = str(exc)
            return
        # Keep the previous session diagnostics until the old output is safe to reuse.
        if self.obs_video_bridge._closed:
            if not self.obs_video_bridge.close(wait=0.0):
                self.status_text = "Poprzednie wyjście jeszcze się zamyka. Spróbuj ponownie."
                self._ui_dirty = True
                return
            self.obs_video_bridge = self._new_video_output()
        try:
            self.obs_video_bridge.reset()
        except TimeoutError:
            self.status_text = "Wyjście obrazu nie odpowiada. Spróbuj ponownie po jego zamknięciu."
            self._ui_dirty = True
            return
        self._save_settings()
        self.slot = LatestFrameSlot(enabled=self.preview_enabled and not self.window_hidden)
        self._preview_epoch = self.slot.epoch
        self.events = queue.Queue(maxsize=100)
        self.preview_work.reset()
        self.last_seq = 0
        self._last_preview_at = 0.0
        self._clear_preview()
        self._frame_count = 0
        self._fps_started = time.perf_counter()
        self.last_stats = RuntimeStats()
        self.audio_router.reset()
        self.active_usb = use_usb
        self.camera_report = None
        self.camera_read_at = 0.0
        self.camera_report_utc = None
        self.camera_history.clear()
        self.session_health.clear()
        self.standby.reset()
        self.monitor_failures = 0
        self.auto_history.clear()
        self.auto_rollback.clear()
        self.pending_manual = None
        self.camera_report_serial = None
        self.camera_auto_serial = None
        self.camera_poll_at = 0.0
        self.auto_arm_until = time.monotonic() + 120 if use_usb and self.auto_on_usb else 0.0
        self.tripod_setup.begin(time.monotonic(), use_usb and self.tripod_black)
        self.tripod_black_pending = self.tripod_setup.pending
        self.pending_field = None
        if expected_serial != self.camera_serial or not use_usb:
            self.camera_original = {}
            self.camera_draft = {}
            self.camera_choices = {}
            self.camera_serial = None
            self.camera_undo = {}
            self.camera_undo_serial = None
        self.worker = ReceiverWorker(config, self.slot, self.events, self.audio_router, self.obs_video_bridge)
        if use_usb: self.worker.usb_serial = expected_serial
        self.phone_clock.reset()
        self.verified_profile.begin()
        now = time.monotonic()
        self.session_audit.begin(now)
        if self.runtime_recorder is not None:
            self.runtime_recorder.begin(now, time.process_time())
        self.worker.start()
        self.status_text = "Łączenie RTSP/TCP…"
        self._ui_dirty = True

    def _record_runtime(self, now, final=False):
        if self.runtime_recorder is None:
            return
        try:
            self.runtime_recorder.observe(now, time.process_time(), self.session_audit.summary(now),
                                          bool(self.active_usb), self.video_output, final=final)
        except (OSError, ValueError, RuntimeError):
            pass  # diagnostic failure must not stop video or the STOP path

    def stop_receiver(self, reason='stop_requested') -> None:
        self.auto_arm_until = 0.0
        self.standby.reset()
        self.auto_tune.stop("AUTO: rozłączono")
        self.session_health.missing()
        self.session_health.event(time.monotonic(), "receiver_stop")
        now = time.monotonic()
        # Use the terminal worker's counters when it has already stopped.
        terminal_stats = self.worker.stats if worker_ended(self.worker, self.stopping_worker) else self.last_stats
        self.session_audit.finish(now, vars(terminal_stats), reason=reason)
        self._record_runtime(now, final=True)
        self.verified_profile.missing()
        if self.phone_read_cancel is not None:
            self.phone_read_cancel.set()
        self.tripod_setup.cancel()
        self.pending_manual = None
        self.tripod_black_pending = False
        self.pending_field = None
        self.pending_camera_request = None
        self.phone_connect_after_start = False
        worker = self.worker
        failures = worker.stats.cleanup_failures if worker and not worker.is_alive() else self.last_stats.cleanup_failures
        if worker and worker.is_alive():
            worker.stop()
            self.stopping_worker = True
            self.status_text = "Zatrzymywanie odbiornika…"
        else:
            self.worker = None
            self.stopping_worker = False
            self.active_usb = False
            self.status_text = "Błąd zamykania odbiornika. Rozłączono." if failures else "Rozłączono"
        self.slot.set_enabled(False)
        self._clear_preview()
        self.has_audio_track = False
        self.last_stats = RuntimeStats(cleanup_failures=failures)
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


def _write_self_test_error():
    # Optional path supplied by local builder. No credentials or device data.
    try:
        if "--self-test-log" in sys.argv:
            import traceback
            path = Path(sys.argv[sys.argv.index("--self-test-log") + 1])
            path.write_text(traceback.format_exc(), encoding="utf-8")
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
        # Verify the actual bundled GUI on Windows: no stream, no real webcam,
        # no settings writes, no audio output. Draw all tabs and both themes.
        if sys.platform == "win32":
            receiver = None
            try:
                receiver = UnifiedReceiverWindow(self_test=True)
                receiver.window.switch_to()
                receiver.window.set_size(MIN_WIDTH, MIN_HEIGHT)
                receiver.preview_enabled = True
                receiver.slot.set_enabled(True)
                source = av.VideoFrame(32, 24, "yuv420p")
                for plane in source.planes:
                    plane.update(bytes([128]) * plane.buffer_size)
                for _ in range(2):
                    receiver.slot.publish(source)
                    if not receiver._consume_latest_frame() or receiver.texture_w != 32 or receiver.texture_h != 24:
                        raise RuntimeError("Preview conversion/upload failed")
                if receiver.preview_work.snapshot()["texture_upload_ms"] is None:
                    raise RuntimeError("Missing preview upload timing")
                receiver._clear_preview()
                if receiver.preview_work.converter is not None:
                    raise RuntimeError("Preview conversion context retained")
                for lang in LANGUAGES:
                    receiver._choose_language(lang)
                    for theme in ("dark", "light"):
                        receiver.theme_name = theme
                        for tab in TABS:
                            receiver.active_tab = tab
                            receiver._ui_dirty = True
                            receiver.on_draw()
                            for name, (x,y,w,h) in receiver.hitboxes.items():
                                if min(x,y,w,h) < 0 or x+w > receiver.window.width or y+h > receiver.window.height:
                                    raise RuntimeError("Button outside window: " + lang + "/" + name)
                    receiver.on_draw()
                    if "language" not in receiver.hitboxes:
                        raise RuntimeError("Missing Language button")
                    receiver._open_language()
                    receiver.on_draw()
                    if not all("choose_lang_" + code in receiver.hitboxes for code in LANGUAGES):
                        raise RuntimeError("Missing language choices")
                    for code in LANGUAGES:
                        x,y,w,h = receiver.hitboxes["choose_lang_" + code]
                        if min(x,y,w,h) < 0 or x+w > receiver.window.width or y+h > receiver.window.height:
                            raise RuntimeError("Language outside window: " + code)
                receiver._choose_language("pl")
                for theme in ("dark", "light"):
                    receiver.theme_name = theme
                    for tab in TABS:
                        receiver.active_tab = tab
                        receiver._ui_dirty = True
                        receiver.on_draw()
                        if not receiver.hitboxes or "tab_" + tab not in receiver.hitboxes:
                            raise RuntimeError("Brak zakładki: " + tab)
                        for name, (x,y,w,h) in receiver.hitboxes.items():
                            if min(x,y,w,h) < 0 or x+w > receiver.window.width or y+h > receiver.window.height:
                                raise RuntimeError("Przycisk poza oknem: " + name)
                receiver.controls_visible = True
                receiver.active_tab = "camera"
                receiver.camera_page = 1
                receiver.camera_original = {"fixed60": False}
                receiver.camera_draft = dict(receiver.camera_original)
                receiver._ui_dirty = True
                receiver.on_draw()
                if receiver.ui_labels["cam_field_fixed60_label"].text != "Stałe 60 (test): WYŁ.":
                    raise RuntimeError("Nie wyświetlono odczytanego ustawienia fixed60")
                receiver.phone_command_busy = True
                receiver.phone_inflight = "monitor"
                bx, by, bw, bh = receiver.hitboxes["cam_field_fixed60"]
                receiver.on_mouse_press(bx+bw//2, by+bh//2, mouse.LEFT, 0)
                receiver.on_draw()
                if receiver.camera_draft["fixed60"] is not True or receiver.ui_labels["cam_field_fixed60_label"].text != "Stałe 60 (test): WŁ.":
                    raise RuntimeError("Kliknięcie fixed60 nie zmieniło ustawienia")
                receiver.phone_command_busy = False
                receiver.controls_visible = False
                receiver._ui_dirty = True
                receiver.on_draw()
                if "show" not in receiver.hitboxes or "language" not in receiver.hitboxes:
                    return 7
            except Exception:
                _write_self_test_error()
                return 7
            finally:
                if receiver is not None:
                    receiver.obs_video_bridge.close()
                    receiver.audio_monitor.stop()
                    receiver.obs_audio_bridge.close()
                    receiver.window.close()
        return 0
    except Exception:
        _write_self_test_error()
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
