package com.wificamobs.app;

import android.annotation.SuppressLint;
import android.content.Context;
import android.hardware.camera2.CameraCaptureSession;
import android.hardware.camera2.CameraCharacteristics;
import android.hardware.camera2.CameraConstrainedHighSpeedCaptureSession;
import android.hardware.camera2.CameraDevice;
import android.hardware.camera2.CameraManager;
import android.hardware.camera2.CaptureRequest;
import android.hardware.camera2.params.StreamConfigurationMap;
import android.media.MediaCodec;
import android.media.MediaCodecInfo;
import android.media.MediaFormat;
import android.os.Handler;
import android.os.HandlerThread;
import android.util.Range;
import android.util.Size;
import android.view.Surface;

import java.util.Collections;
import java.util.List;
import java.util.concurrent.atomic.AtomicBoolean;

/**
 * Short, isolated proof-of-capability for constrained high-speed Camera2.
 *
 * It deliberately does NOT stream to RTSP. It opens the selected camera in a real
 * CameraConstrainedHighSpeedCaptureSession, targets a hardware H.264 encoder Surface,
 * runs for a few seconds, and counts encoded frames. This tells us whether the device
 * can actually sustain >=120 fps through the public Camera2 + MediaCodec path before
 * we restructure the stable RTSP pipeline around it.
 */
public final class HighSpeedProbe {

    public interface Callback {
        void onStarted(Range<Integer> cameraRange, int encoderFps);
        void onFinished(Result result);
        void onError(Throwable error);
    }

    public static final class Result {
        public final String cameraId;
        public final Size size;
        public final Range<Integer> cameraRange;
        public final int encoderTargetFps;
        public final int encodedFrames;
        public final double elapsedSeconds;
        public final double encodedFps;

        Result(String cameraId, Size size, Range<Integer> cameraRange, int encoderTargetFps,
               int encodedFrames, double elapsedSeconds) {
            this.cameraId = cameraId;
            this.size = size;
            this.cameraRange = cameraRange;
            this.encoderTargetFps = encoderTargetFps;
            this.encodedFrames = encodedFrames;
            this.elapsedSeconds = elapsedSeconds;
            this.encodedFps = elapsedSeconds > 0.0 ? encodedFrames / elapsedSeconds : 0.0;
        }
    }

    private final Context context;
    private final String cameraId;
    private final Size size;
    private final long durationMs;
    private final Callback callback;

    private final AtomicBoolean stopping = new AtomicBoolean(false);
    private HandlerThread cameraThread;
    private Handler cameraHandler;
    private CameraDevice cameraDevice;
    private CameraConstrainedHighSpeedCaptureSession session;
    private MediaCodec encoder;
    private Surface encoderSurface;
    private Thread drainThread;
    private Range<Integer> selectedRange;
    private int encoderTargetFps;
    private volatile long startedNs;

    public HighSpeedProbe(Context context, String cameraId, Size size, long durationMs, Callback callback) {
        this.context = context.getApplicationContext();
        this.cameraId = cameraId;
        this.size = size;
        this.durationMs = Math.max(2000L, durationMs);
        this.callback = callback;
    }

    @SuppressLint("MissingPermission")
    public void start() {
        if (cameraThread != null) throw new IllegalStateException("Test już uruchomiony");
        try {
            CameraManager manager = (CameraManager) context.getSystemService(Context.CAMERA_SERVICE);
            CameraCharacteristics characteristics = manager.getCameraCharacteristics(cameraId);
            StreamConfigurationMap map = characteristics.get(CameraCharacteristics.SCALER_STREAM_CONFIGURATION_MAP);
            if (map == null) throw new IllegalStateException("Brak StreamConfigurationMap");

            selectedRange = chooseRange(map.getHighSpeedVideoFpsRangesFor(size));
            if (selectedRange == null) {
                throw new IllegalStateException("Nenhuma faixa high-speed >=120 FPS para " + size.getWidth() + "x" + size.getHeight());
            }
            encoderTargetFps = selectedRange.getUpper();

            prepareEncoder(encoderTargetFps);

            cameraThread = new HandlerThread("wifi-cam-high-speed-probe");
            cameraThread.start();
            cameraHandler = new Handler(cameraThread.getLooper());

            manager.openCamera(cameraId, new CameraDevice.StateCallback() {
                @Override
                public void onOpened(CameraDevice camera) {
                    cameraDevice = camera;
                    createHighSpeedSession();
                }

                @Override
                public void onDisconnected(CameraDevice camera) {
                    fail(new IllegalStateException("Aparat rozłączony podczas testu high-speed"));
                }

                @Override
                public void onError(CameraDevice camera, int error) {
                    fail(new IllegalStateException("Camera2 onError=" + error));
                }
            }, cameraHandler);
        } catch (Throwable t) {
            fail(t);
        }
    }

    private void prepareEncoder(int fps) throws Exception {
        MediaFormat format = MediaFormat.createVideoFormat(MediaFormat.MIMETYPE_VIDEO_AVC, size.getWidth(), size.getHeight());
        format.setInteger(MediaFormat.KEY_COLOR_FORMAT, MediaCodecInfo.CodecCapabilities.COLOR_FormatSurface);
        // Probe bitrate: enough headroom for 720p/1080p at high frame rate without trying to optimize quality.
        int bitrate = size.getWidth() * size.getHeight() >= 1920 * 1080 ? 24_000_000 : 14_000_000;
        format.setInteger(MediaFormat.KEY_BIT_RATE, bitrate);
        format.setInteger(MediaFormat.KEY_FRAME_RATE, fps);
        format.setInteger(MediaFormat.KEY_I_FRAME_INTERVAL, 1);

        encoder = MediaCodec.createEncoderByType(MediaFormat.MIMETYPE_VIDEO_AVC);
        encoder.configure(format, null, null, MediaCodec.CONFIGURE_FLAG_ENCODE);
        encoderSurface = encoder.createInputSurface();
        encoder.start();
    }

    private void createHighSpeedSession() {
        try {
            cameraDevice.createConstrainedHighSpeedCaptureSession(
                    Collections.singletonList(encoderSurface),
                    new CameraCaptureSession.StateCallback() {
                        @Override
                        public void onConfigured(CameraCaptureSession configured) {
                            if (!(configured instanceof CameraConstrainedHighSpeedCaptureSession)) {
                                fail(new IllegalStateException("Android nie zwrócił CameraConstrainedHighSpeedCaptureSession"));
                                return;
                            }
                            session = (CameraConstrainedHighSpeedCaptureSession) configured;
                            startRepeatingBurst();
                        }

                        @Override
                        public void onConfigureFailed(CameraCaptureSession failedSession) {
                            fail(new IllegalStateException("Błąd konfiguracji sesji high-speed"));
                        }
                    },
                    cameraHandler
            );
        } catch (Throwable t) {
            fail(t);
        }
    }

    private void startRepeatingBurst() {
        try {
            CaptureRequest.Builder builder = cameraDevice.createCaptureRequest(CameraDevice.TEMPLATE_RECORD);
            builder.addTarget(encoderSurface);
            builder.set(CaptureRequest.CONTROL_AE_TARGET_FPS_RANGE, selectedRange);
            CaptureRequest request = builder.build();
            List<CaptureRequest> burst = session.createHighSpeedRequestList(request);
            session.setRepeatingBurst(burst, null, cameraHandler);
            startedNs = System.nanoTime();
            if (callback != null) callback.onStarted(selectedRange, encoderTargetFps);
            startDrainLoop();
        } catch (Throwable t) {
            fail(t);
        }
    }

    private void startDrainLoop() {
        drainThread = new Thread(() -> {
            MediaCodec.BufferInfo info = new MediaCodec.BufferInfo();
            int frames = 0;
            long deadlineNs = startedNs + durationMs * 1_000_000L;
            try {
                while (!stopping.get() && System.nanoTime() < deadlineNs) {
                    int index = encoder.dequeueOutputBuffer(info, 20_000);
                    if (index >= 0) {
                        if (info.size > 0 && (info.flags & MediaCodec.BUFFER_FLAG_CODEC_CONFIG) == 0) {
                            frames++;
                        }
                        encoder.releaseOutputBuffer(index, false);
                    }
                }
                long endNs = System.nanoTime();
                double elapsed = Math.max(0.001, (endNs - startedNs) / 1_000_000_000.0);
                Result result = new Result(cameraId, size, selectedRange, encoderTargetFps, frames, elapsed);
                finish(result, null);
            } catch (Throwable t) {
                finish(null, t);
            }
        }, "wifi-cam-high-speed-drain");
        drainThread.start();
    }

    public void stop() {
        finish(null, new IllegalStateException("Teste high-speed cancelado"));
    }

    private void fail(Throwable error) {
        finish(null, error);
    }

    private void finish(Result result, Throwable error) {
        if (!stopping.compareAndSet(false, true)) return;

        try {
            if (session != null) {
                try { session.stopRepeating(); } catch (Exception ignored) { }
                try { session.abortCaptures(); } catch (Exception ignored) { }
                session.close();
            }
        } catch (Exception ignored) { }
        session = null;

        try { if (cameraDevice != null) cameraDevice.close(); } catch (Exception ignored) { }
        cameraDevice = null;

        try { if (encoder != null) encoder.stop(); } catch (Exception ignored) { }
        try { if (encoder != null) encoder.release(); } catch (Exception ignored) { }
        encoder = null;

        try { if (encoderSurface != null) encoderSurface.release(); } catch (Exception ignored) { }
        encoderSurface = null;

        if (cameraThread != null) {
            cameraThread.quitSafely();
            cameraThread = null;
            cameraHandler = null;
        }

        if (callback != null) {
            if (error != null) callback.onError(error);
            else if (result != null) callback.onFinished(result);
        }
    }

    private static Range<Integer> chooseRange(Range<Integer>[] ranges) {
        if (ranges == null || ranges.length == 0) return null;
        Range<Integer> bestFixed = null;
        Range<Integer> bestAny = null;
        for (Range<Integer> range : ranges) {
            if (range == null || range.getUpper() < 120) continue;
            if (range.getLower().equals(range.getUpper())) {
                if (bestFixed == null || range.getUpper() < bestFixed.getUpper()) bestFixed = range;
            }
            if (bestAny == null || range.getUpper() < bestAny.getUpper()) bestAny = range;
        }
        return bestFixed != null ? bestFixed : bestAny;
    }
}
