# NikioCam — v0.6.23-nikio
## Baseline
Upstream v0.6.2, commit 193853e91accd14d91882adc7f733b5590709b14. User observed 1080p60 at the receiver with intermittent 30 FPS, block artifacts, and inability to lock the screen. Preserve the proven Samsung native path.
## Implemented in this checkpoint (source only; pending local compilation)
- H.264 target bitrate presets 2–60 Mbps, default 16 Mbps; live update uses upstream encoder API. High values are experimental and may be rejected by device hardware. Retry at 16 or 20.
- Visible latest/average encoder FPS, target bitrate, native Samsung status. Collapsed preview shows measured/target FPS.
- Optional minimum display brightness during active streaming; restores brightness on stop. NOT actual screen lock/off.
- USB ADB forward helper, local port 18554 to phone port 8554; requires USB debugging and a running Android RTSP stream. Existing receiver/plugin unchanged. USB path not yet tested on a device.
- Android app label NikioCam, version 0.6.3-nikio; internal application ID retained to avoid changing the proven camera path. Debug signing may conflict with installed upstream APK: uninstall upstream first if Android reports a signature conflict (this removes its local settings).
- Existing local packaging script produces versioned NikioCam debug APK.
## Next priorities
1. Device validation at 1080p60, 16/20/30 Mbps on USB; compare camera sensor timestamps, encoder cadence and receiver FPS under steady light. Check thermal status, exposure and reconnection counts. Do not change the Samsung session keys blindly.
2. True screen-off: explicit camera foreground service started while activity is visible, persistent notification with stop action, headless encoder lifecycle, camera/microphone permissions and foreground service types, release resources on stop. Test lock/unlock and privacy indicators. Do not claim working until a real lock-screen test passes.
3. H.265 negotiation end-to-end, hardware decoder where feasible, bitrate capabilities and optional exposure controls; preserve H.264 fallback.
4. Polish UI, settings persistence, installer and OBS branding.
## Local build
Open repo in Android Studio and install the SDK matching app/build.gradle (37) and compatible Gradle/JDK; daemon criteria currently request JDK 25. Sync first. On Windows run `powershell -ExecutionPolicy Bypass -File packaging\build_android_package.ps1` from the repo root. Output `release\NikioCam-Android-v0.6.23-nikio-debug.apk`. For initial tests the existing CamDroid Windows receiver can be reused.
## Acceptance
Record actual receiver FPS for at least 10 minutes, test 30/60, 720/1080, both cameras, USB disconnect/reconnect, rotation, brightness restoration and OBS capture. Mark results pending until tested. Never treat a requested FPS or bitrate as measured performance.

## v0.6.4-nikio — Polish UI
Translated Android controls and main diagnostic/status texts, Windows receiver controls and metrics, RTSP validation and OBS source display name. Polish installer language selected; legacy package names, OBS source ID and bridge names remain unchanged for compatibility. Existing compiled binaries are unchanged until rebuilt locally. Camera/encoder behavior unchanged. Build/device validation pending.

## v0.6.5-nikio — exposure experiment and sensor telemetry
User confirmed USB works and latency disappeared at 20 Mbps; encoder FPS still varies 30–60 depending on lighting. Android v0.6.4 local build and install confirmed by user screenshots.
- Opt-in fixed60 experiment: native Samsung session AE [60,60] and vendor min 60 instead of stock [15,60]/15. Default stays stock. Restart stream to change; HAL may ignore/reject, and fallback can produce darker image. If rejected or quality worsens, disable option and restart. No guarantee of 60 FPS.
- Native capture result sensor cadence (timestamps), exposure ms, ISO, frame duration and AE range shown once per second; unavailable/stale labeled. Focus replacement requests retain native vendor metadata.
- Default bitrate 20 Mbps; verbose stream logging disabled. Existing RTSP/OBS compatibility unchanged.
- Manual ISO/exposure, true screen-off, H.265 still pending. Local build and hardware validation of v0.6.5 pending.

## v0.6.6 — manual exposure, performance and saved settings
- Manual ISO 100–3200 and exposure 4–15 ms on native Samsung 60 FPS, capability/range checked; sensor metadata remains the truth. Manual mode experimental, opt-in; restart to change. HAL may ignore or reject; disable to recover.
- H.265 opt-in through verified RootEncoder 2.8.0 / RTSP-Server 1.4.2 codec API; H.264 default. No physical HEVC validation yet.
- Optional no local preview (headless encoder during foreground Activity); does NOT implement lock-screen operation. NoAudioSource avoids physical microphone when disabled; audio encoder initialized as required by StreamBase but no audio track sent. Enabling microphone requires restart.
- Persist last started camera, resolution, FPS, bitrate, codec, exposure and preview settings; thermal status reported by Android, not degrees Celsius. Default 1080p60 where available, 20 Mbps.
- Local build and physical validation pending; verify manual, HEVC, video-only and no-preview independently. Keep true screen-off foreground service/lifecycle work separate.

## v0.6.7 — experimental lock-screen support
Opt-in foreground camera/microphone service with persistent notification and explicit stop, partial wake lock, no local preview, and permission gating. The Activity still owns the stream; closing/destroying it ends the session. No background auto-start or recording after reboot. This is an experimental lock-screen path, not a verified persistent service-owned pipeline. Android build and physical lock/unlock testing pending. Do not enable until notification permission is granted. Keep existing foreground mode available as fallback.

## v0.6.8 — Windows latency controls and local builder
Windows receiver can turn off RGB preview without disabling OBS video, choose 1/2/4 slice decoder threads (2 default, reconnect required), select the local USB URL, and report *relative* decoded PTS lag growth (not end-to-end delay). Added unit tests for delay tracker. Build scripts use local environment, no Actions. Android version bumped to match checkpoint. No hardware acceleration or auto USB detection yet. Windows and Android local tests pending.

## v0.6.9 — USB and receiver lifecycle
Explicit Połącz USB sets up ADB port forwarding on the receiver worker, discovers SDK/PATH, safely reuses matching forwards, refuses conflicts, retries on connection errors. Requires one authorized USB phone with ADB installed and streaming started on phone. No automatic camera start. Forward is intentionally retained to reuse existing user tunnel. Stop no longer closes PyAV concurrently with decoding; owner closes on all exits, GUI prevents overlapping workers. Unit tests cover USB setup; local Windows/device tests pending.

## v0.6.10 — exposure recovery
Added optional AE compensation -2 to +2 EV for native Samsung automatic exposure (within reported device range). It can affect frame rate and is not a shutter cap. Manual request rejection retries auto before falling back; strict native failure retries standard native configuration before constrained high-speed. Generation invalidates callbacks from closed camera; switching no longer discards the native session reference before closing. Diagnostics distinguish requested strict mode from fallback. Device/build tests pending. No claim of stable 60 FPS until physical verification.

## v0.6.11 — optional GPU decoder
Windows receiver opt-in D3D11VA via PyAV >=17, checks compiled devices, requests CPU-accessible frames for unchanged OBS shared-memory path. Any connection/decode failure with GPU requested falls back to CPU for that worker; reconnect manually to retry GPU. CPU remains default. Decoder diagnostics distinguish requested and confirmed GPU. Existing venv dependencies refreshed during EXE build. GPU/Windows performance and build pending physical test. Reference: https://pyav.basswood.io/docs/18.0/api/codec.html and https://github.com/PyAV-Org/PyAV/issues/2411.

## v0.6.12 — adaptive brightness experiment
Opt-in native automatic AE feedback uses measured sensor cadence and exposure. After two slow windows with >=15 ms exposure it lowers requested EV by approximately 0.5, bounded to 2 EV below selected baseline and camera range. Three-window cooldown; gradual recovery after eight bright/fast windows. Disabled in manual exposure, suspended after tap AF until camera session restart, stops adapting if request rejected. Not a hard shutter cap; darker output and HAL ignoring EV possible. Physical tests and Android build pending.

### Isolated Java verification
AdaptiveExposure blob df0a648fe6626b71cf2337715277cb067f78f382 compiled with javac in a standalone test environment. 3/3 tests passed: drop/cooldown, bounds/recovery, unrelated/missing samples. Reproduce from repository root with `javac -d build/adaptive-test app/src/main/java/com/wificamobs/app/AdaptiveExposure.java tests/java/com/wificamobs/app/AdaptiveExposureTest.java` then `java -cp build/adaptive-test com.wificamobs.app.AdaptiveExposureTest`. This is not an Android build, camera test, or Windows decoder test. Windows resource version aligned to 0.6.12.

## v0.6.13 — thermal protection
Enabled by default on API 29+. Polls Android thermal status every five seconds while streaming, independent of encoder callbacks. Severe status caps requested bitrate at 12 Mbps; six cool samples restore user target. Critical status stops stream, suppresses idle preview and requires manual restart after cooling. Never auto-starts. Bitrate reduction alone may not materially reduce sensor heat; no guarantee against overheating. UI reports requested vs active bitrate and no longer equates encoder near-60 FPS with measured camera 60. Local build and hardware verification pending.

## v0.6.14 — optional image controls
Native Samsung 60 only: white balance presets, bounded digital crop zoom 1/1.5/2/3x, EIS request if advertised. Default requests unchanged, controls saved at start, restart required. On synchronous request rejection retry without overrides. Digital zoom is not optical; stabilization may crop or affect FPS, and HAL may ignore requested controls. Android compilation and device tests pending. Isolated thermal policy compiled with javac and ran 4/4 scenarios (cap, cooldown, interrupted cooldown, critical stop), no Android integration test.

## v0.6.15 — bounded receiver latency recovery
Opt-in Antylag (reconnect after changing). Observe relative decoded PTS backlog in existing one-second stats windows, require >=8 valid samples and >=80% at >=750 ms for three consecutive windows. Reconnect through the decode owner's existing cleanup, without disabling GPU or dropping arbitrary H.264/H.265 packets. Minimum 30 s between policy reconnects, maximum three per manually started receiver session. Unknown timestamps do not trigger recovery. Not a measurement or guarantee of absolute latency; can interrupt OBS briefly, and reconnect may not fix upstream or constant lag. Default off. Android version aligned only; no capture changes. Added four policy tests. Local Windows/Android builds and real streaming tests pending.

## v0.6.16 — receiver health, preview ECO and diagnostic export
Actual HEAD at start was v0.6.15 (bounded Antylag already present). Watchdog detects no decoded video for 8 seconds at startup or 5 seconds after a frame when packets still arrive; existing 4 s RTSP read timeout handles silent transport. Reconnect on decoder owner thread, retain GPU selection on watchdog reconnect. This detects lack of fresh decoded frames, not identical image content. Reset stale receiver FPS/lag on reconnect. ECO limits only local RGB conversion/upload to at most 30 FPS; OBS bridge stays unchanged. F8 explicitly exports a JSON snapshot under ~/NikioCam-diagnostyka without RTSP URL, errors or credentials. No automatic uploads. Added unit tests; full builds and physical validation pending.

## v0.6.17 — profiles, Android diagnostics and background UI
Explicit apply-only profiles: 720p30/8, 1080p60/20, 1080p60/30; H.264 with stock camera defaults, no auto-start, unsupported FPS falls back to 30, missing resolution leaves settings unchanged. Profiles intentionally reset experimental picture controls and preview setting. JSON clipboard snapshot omits RTSP URL, addresses, serial and errors; contains session encoder min/max/mean, thermal status, settings and sensor telemetry. Track encoder callback freshness and reject retired stream callbacks. Skip frequent diagnostic updates when Activity is paused; thermal protection remains active. Android build/hardware tests pending.

## v0.6.18 — receiver resource use, backoff and builder
Backoff 0.5–8 seconds across failures, reset after 15 seconds since first decoded frame; USB minimum 1 second, no GPU fallback for ADB setup failure. Reset audio resampler each RTSP connection, avoid per-audio-packet stats copying. Skip RGB rendering when hidden; keep OBS bridge alive. Contiguous I420 regions use one bulk copy instead of per-row slices; ABI unchanged. Receiver settings are atomically replaced, non-dict JSON ignored. Wider minimum window to fit controls. Local Windows setup checks exit codes; EXE build runs tests after dependency installation. Added combined local builder and policy tests. Performance improvements not benchmarked. Builds and hardware tests pending.

## v0.6.19 — sender congestion control, focus and simpler UI
Opt-in network adaptation uses RTSP-Server 1.4.2 RtspServerStreamClient.hasCongestion(50f), sampled with the existing thermal handler every 5 s. Two congested samples reduce ceiling by 25%, floor min(4, requested); six clear samples increase by 2 Mbps, never above request. No clients resets network ceiling, unknown readings hold cap; thermal policy independently caps or stops. Manual bitrate lowering immediate; policy cadence not accelerated by spinner. No inference from FPS or bitrate throughput. Native Samsung manual focus presets use AF_OFF and clamped diopters, default AF unchanged, tap AF disabled while manual focus is supported. Nominal distances may differ on uncalibrated lenses; sensor result displays actual reported diopters. Advanced settings collapsed by default, START/STOP moved above them. All experiments remain optional. Android integration and device testing pending.

## v0.6.20 — reduced-size preview and performance metrics
ECO preview now scales long edge to at most 960 pixels before RGB upload, preserving aspect ratio and original frame handed to OBS. Default full preview unchanged. Release texture references when preview disabled; stale preview and bridge FPS become zero after two seconds without publication. Measure compressed video payload Mbps, decode wall time per emitted frame and percent of sampling window inside decode (not CPU utilization or latency). Export metrics and texture dimensions. OBS shared-memory ABI unchanged. Added isolated policy tests. Windows/Android builds and real performance pending.

### v0.6.20 local verification and build gate
CongestionPolicy.java and its test compiled and ran with javac/java; decrease, recovery, floor, reset and unknown samples passed. Python preview_policy tests: 3/3 passed (dimensions, metrics, reset). All four tested file Git blob hashes matched the committed repository sources (1280107783ac32562a3ebe6b7939016bc33659bf, 425195736a1679f8c308342861403c076188735b, b1118c7c3baa07117b9af560c2a2e0b5330815cf, a01582478c3b79f02c13b39d157e8ebe11d504eb). Android local builder now runs all three pure Java policy harnesses before assembleDebug, fails on errors. Added explicit user notice when chosen 60 FPS path is unavailable and 30 FPS fallback is used. Builder not run on Windows here. No integrated capture/OBS validation yet.

## v0.6.21 — Android session lifecycle hardening
Generation-scoped RTSP and client callbacks, delayed lens/keyframe operations, invalidation before retiring stream release. Remove duplicate delayed camera reopen. Session health checks every 2s after 3s startup grace: terminal source error or stopped encoder ends session, no automatic camera restart. Stop non-background streams when Activity stops; opted-in foreground mode remains Activity-owned and must be tested on physical lock/unlock. Notification STOP PendingIntent identity bound to session token. Reset failed startup metrics, reject start during camera probe, no stale success claim from asynchronous native configuration. No changes to Samsung sensor request configuration. Android build/device tests pending.

## v0.6.22 — receiver teardown and frame lifetime
LatestFrameSlot can disable retaining preview surfaces; disabled/hidden preview releases texture and frame, OBS receives full-quality decoded frames unchanged. Clear old preview and audio-track state on RTSP retry/stop. Bridge writer uses a generation and serialization with reset, releases local frame reference after publish, invalidates cadence and drops pending old frames before decoder close. No ABI change; last published OBS ring image may remain until next fresh publication (existing plugin behavior). GUI close defers bridge cleanup until decoder and writer exit, no 16-second GUI join; if a native call hangs indefinitely, process may still need OS termination. Bridge close is terminal and never reopens. Four regression tests added. Full build and integration tests pending.

### v0.6.22 verification and final audit
Receiver core test suite actually executed in isolated Linux Python: 12/12 passed, including two new frame-lifetime tests. Tested Git blob hashes exactly matched committed files (receiver_core.py b435622f411256b27e66ec685bb30639636bf4ee; test_receiver_core.py 28340bc5d412aa05d66aee465755d5c1e50e1f0a). Two added video bridge tests are not executed here; run via local Windows builder. Static check found no missing R.id references in activity_main.xml. Final audit: defer callbacks to handler to avoid synchronous reentrant cleanup during initialization, exclude idle preview FPS from stream metrics, reset button on start error, clear stale local texture after 2s, register Pyglet window handlers after state initialization. No integrated Android/Windows build or physical test. Do not infer stable 60fps or screen-off reliability from these tests.

## v0.6.23 — Android startup, probe and health hardening
Cancellable foreground startup, disallow competing probe/theme changes, cancel probe on leaving Activity and invalidate callbacks, no idle preview during probe/pending start. Notification channel availability checked before and during opt-in screen-off streaming; stop when blocked. Cancel retired STOP PendingIntent. Stale encoder readings visibly expire after 3s; health tick can request one keyframe after 6s without samples with client connected (no auto restart). Native fallback reopen catches terminal runtime failure on camera thread. Default Samsung capture metadata unchanged. Still Activity-owned, physical lock-screen verification required.
