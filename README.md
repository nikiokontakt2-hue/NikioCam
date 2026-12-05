# NikioCam

**[nikio.pl](https://nikio.pl) • [TikTok @nikio1337](https://www.tiktok.com/@nikio1337) • [YouTube @nikiogaming](https://www.youtube.com/@nikiogaming)**

NikioCam is a fork of CamDroid (MIT). Existing Android package and OBS bridge identifiers are retained for compatibility. Windows UI: English default, Polish, German, Spanish, French, Portuguese, Italian, Dutch, Ukrainian, Russian, Turkish, Simplified Chinese and Japanese. Choose on first launch or click Language / F6 at any time. Android remains Polish for now. Current local Windows build: `windows/receiver/dist/NikioCam/NikioCam.exe`. Previous CamDroid build is left untouched; update your shortcut. Local APK is debug-signed. Installer requires separate validation.

NikioCam is an open-source Android webcam project that sends a phone camera and optional microphone audio to a PC over the local network, with a native OBS Studio source for direct video + audio capture.

Current release checkpoint: **v0.6.2 — Android + Windows release packaging, native OBS video/audio and robust orientation handling**.

> **Compatibility:** NikioCam is designed for broad 30 FPS compatibility on Camera2-compatible Android devices. Native 60 FPS depends on capabilities and vendor controls exposed by the manufacturer to third-party Camera2 apps and cannot be guaranteed on every device.

## Current features

- Android camera preview with portrait/landscape rotation handling.
- 720p and 1080p streaming.
- 30 FPS and native 60 FPS modes on supported devices.
- H.264 video over RTSP/TCP.
- Optional AAC microphone audio.
- Camera switching, tap-to-focus and press/hold focus.
- Configurable bitrate.
- Windows/Linux Python receiver with low-latency preview.
- Native OBS Studio source named **NikioCam** with direct video + audio.
- Local audio bridge: PCM 48 kHz stereo s16 over localhost UDP.
- Local video bridge: I420 frames over shared memory.
- Automatic crop of black bars when Android keeps the encoded dimensions from the previous orientation.
- Native Samsung 60 FPS path that avoids the blur observed with the old constrained-high-speed 120→60 approach.
- Windows installer that deploys the NikioCam Host, bundled runtime and native OBS plugin.

## Architecture

```text
Android Camera2
   ↓
RootEncoder / H.264 + optional AAC
   ↓
RTSP over TCP / local Wi-Fi
   ↓
NikioCam receiver
   ├─ local preview
   ├─ audio: AAC -> PCM -> UDP 127.0.0.1:44560
   └─ video: decoded I420 -> shared memory CamDroidVideoV1
                            ↓
                     native OBS plugin
                            ↓
                     source: NikioCam
                      video + audio
```

The native OBS path does not use Window Capture and does not require a virtual audio cable.

## Portrait / landscape behavior

Some Android Camera2 rotation paths keep the H.264 encoded dimensions from the previous orientation.

NikioCam handles both cases on the PC side:

- portrait picture inside a landscape frame, with black side bars;
- landscape picture inside a portrait frame, with black bars above and below.

The receiver detects the visible picture, crops only the black bars for its preview and applies the corresponding crop before publishing I420 frames to the OBS shared-memory bridge. OBS therefore receives the real visible aspect ratio in both orientations.

This handling intentionally stays on the PC side so the validated Android rotation and native 60 FPS camera path do not need to be changed.

## Samsung native 60 FPS camera path

On supported Samsung devices, the validated 60 FPS path uses a **NORMAL Camera2 recording session** rather than the generic constrained-high-speed 120→60 path.

The working path keeps these pieces together:

- Samsung private camera helper parameters with `shootingmode=3` and `recording-fps=60`.
- Recording stream use case `0x410000`.
- Session-time vendor keys:
  - `samsung.android.control.shootingMode = 3`
  - `samsung.android.control.recordingMinFps = 15`
  - `samsung.android.control.recordingMaxFps = 60`
- Session AE range `[15,60]`.
- Repeating request AE range `[60,60]`.

This path was physically validated on supported Samsung hardware with front/rear cameras at 720p60 and 1080p60 without the blur produced by the previous constrained-high-speed approach.

60 FPS is still manufacturer/HAL dependent. A phone may offer 60 FPS in its stock camera while not exposing the same capability to third-party Camera2 applications.

See [`docs/CAMERA_60FPS_SAMSUNG.md`](docs/CAMERA_60FPS_SAMSUNG.md) for the technical record.

## End-user installation

### Android

Public release APKs are distributed through the GitHub Releases page.

The Android application keeps the internal application ID `com.wificamobs.app` for compatibility with the validated camera pipeline.

Release signing material is intentionally **not** stored in the repository.

### Windows

For end users, use:

```text
NikioCam-Setup-v0.6.47.exe
```

The installer deploys:

- NikioCam Host and bundled runtime to `Program Files\NikioCam`;
- the native OBS plugin to `ProgramData\obs-studio\plugins\camdroid-audio`;
- a Start Menu shortcut;
- an optional Desktop shortcut;
- an uninstaller.

Normal use after installation:

1. Open **NikioCam** on the PC.
2. Start streaming from the Android app.
3. Open OBS Studio.
4. Add a source: **NikioCam**.

No Python, CMake, Visual Studio, PowerShell install script, Window Capture or virtual audio cable is required by the end user.

## Development setup

### Android

Requirements:

- Android Studio
- JDK 17 or newer
- Android SDK compatible with `app/build.gradle`
- Android 6.0 / API 23 or newer device

Open the repository root in Android Studio, let Gradle Sync finish, connect the phone with USB debugging enabled, and press **Run**.

`local.properties`, `.gradle/`, `.idea/`, signing material and build outputs are intentionally excluded from the repository.

### Receiver — Windows

```powershell
cd windows\receiver
.\setup_windows.ps1
.\run_receiver.bat
```

### Receiver — Linux

```bash
cd windows/receiver
./setup_linux.sh
./run_receiver.sh
```

Python dependencies are listed in `windows/receiver/requirements.txt`.

The Linux source path exists, but the native Linux OBS release package should be considered experimental until it is physically validated on real Linux hardware.

## Native OBS plugin — Windows development build

Requirements:

- Visual Studio 2022 or 2026 with Desktop development with C++
- Windows 10/11 SDK
- CMake 3.28+
- Internet access on the first build

```powershell
cd obs-plugin
.\build_windows.ps1 -Clean
.\install_windows.ps1
```

The build script recreates `obs-plugin/.build-bootstrap/` locally. That directory can grow to several gigabytes and is intentionally ignored by Git.

See [`obs-plugin/README.md`](obs-plugin/README.md) for plugin details.

## Windows release build

The official Windows release route uses Inno Setup 6:

```powershell
cd windows\receiver
.\build_exe.ps1

cd ..\..\obs-plugin
.\build_windows.ps1

cd ..\packaging
.\build_installer.ps1
```

Output:

```text
release\NikioCam-Setup-v0.6.47.exe
release\NikioCam-Setup-v0.6.47-SHA256.txt
```

See [`packaging/README_RELEASE_V0.6.2.md`](packaging/README_RELEASE_V0.6.2.md).

## Repository layout

```text
app/                       Android app
windows/receiver/          Windows/Linux receiver and bridges
obs-plugin/                Native OBS source plugin
packaging/                 Build and release packaging scripts
docs/                      Current technical documentation
docs/history/              Development / investigation checkpoints
gradle/                    Gradle wrapper metadata
```

## Tests

Receiver tests:

```bash
python -m unittest discover -s windows/receiver/tests -v
```

## Open-source stack

The project uses open-source components including Android SDK / Camera2, RootEncoder, RTSP-Server, PyAV, Pyglet, sounddevice/PortAudio, OBS Studio APIs and Inno Setup.

See [`THIRD_PARTY_NOTICES.md`](THIRD_PARTY_NOTICES.md) for project notices.

## License

NikioCam is released under the MIT License. See [`LICENSE`](LICENSE).


## Development instructions

For continuation of NikioCam development, see [START_HERE](docs/ai-context/START_HERE.md), [NIKIO STANDARD 2.8](docs/ai-context/NIKIO_STANDARD_FULL.md), [workflow](docs/ai-context/WORKFLOW_RULES.md), [AGENTS.md](AGENTS.md), and the [current checkpoint](docs/ai-context/CONTINUATION.md). These instructions apply only to NikioCam. The required actual ChatGPT conversation title is `NikioCam`; verify it at the start and end when possible and report honestly if unavailable. Documentation-only changes do not increment the application version.

## System camera priority (DEV)
The normal Windows video capture device named NikioCam, independent of OBS/Unity installations, is now the primary target. Initial x64 DirectShow source candidate and local build/registration path: [virtual-camera/README.md](virtual-camera/README.md). Windows build, actual camera enumeration/video and bundled binary remain pending. Existing phone/receiver and native bridge remain usable.

Camera DEV v0.7.29: automatic local preparation after verified DEV, source-keyed DLL/probe cache, actual COM enumeration check and optimized frame conversion. First verified Windows binary and physical capture still pending. No production RELEASE or OBS plugin required for the system-camera path.
