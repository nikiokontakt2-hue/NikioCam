package com.wificamobs.app;

import android.annotation.SuppressLint;
import android.content.Context;
import android.graphics.SurfaceTexture;
import android.graphics.Rect;
import android.hardware.camera2.CameraCaptureSession;
import android.hardware.camera2.CameraCharacteristics;
import android.hardware.camera2.CameraConstrainedHighSpeedCaptureSession;
import android.hardware.camera2.CameraDevice;
import android.hardware.camera2.CameraManager;
import android.hardware.camera2.CaptureRequest;
import android.hardware.camera2.CaptureResult;
import android.hardware.camera2.params.StreamConfigurationMap;
import android.hardware.camera2.params.OutputConfiguration;
import android.hardware.camera2.params.SessionConfiguration;
import android.hardware.camera2.params.MeteringRectangle;
import android.os.Handler;
import android.os.HandlerThread;
import android.os.Build;
import android.util.Log;
import android.util.Range;
import android.util.Size;
import android.view.Surface;

import dalvik.system.PathClassLoader;

import com.pedro.encoder.input.sources.video.VideoSource;

import java.lang.reflect.Method;
import java.util.Collections;
import java.util.List;
import java.util.concurrent.atomic.AtomicInteger;
import java.util.concurrent.Executor;

/**
 * Camera2 source used by the 60 FPS StreamBase path.
 *
 * On supported Samsung devices the preferred path is a NORMAL Camera2 recording session
 * with the vendor video metadata required to select the native VIDEO_60FPS sensor mode.
 * If that path cannot be created, the source falls back to the previously validated
 * constrained-high-speed pipeline. Focus and metering are shared by both paths.
 */
public final class HighSpeedCamera2Source extends VideoSource {

    private static final String TAG = "WiFiCamCamera";

    private final Context context;
    private final CameraManager cameraManager;
    private final AtomicInteger generation = new AtomicInteger(0);
    private final AtomicInteger focusSequence = new AtomicInteger(0);

    private volatile String cameraId;
    private volatile boolean running = false;
    private volatile String lastError = null;

    private int sourceWidth;
    private int sourceHeight;
    private Range<Integer> selectedRange;
    private Range<Integer> fallbackHighSpeedRange;
    private int sourceRotation;
    private Rect activeArray;
    private int maxRegionsAf = 0;
    private int maxRegionsAe = 0;
    private float minimumFocusDistance = 0f;
    private int[] availableAfModes = new int[0];
    private volatile MeteringRectangle focusRegion;
    private volatile Rect meteringCrop;
    private volatile int focusLockIssuedToken = -1;
    private volatile String lastFocusMessage = "Dotknij, aby ustawić ostrość • przytrzymaj, aby ponowić AF";

    // Samsung native 60 FPS path. The stock Camera app uses a NORMAL Camera2 session and
    // private video parameters; the repeating request is kept at [60,60] for webcam use.
    private static final Range<Integer> SAMSUNG_NATIVE_60_AE_RANGE = new Range<>(60, 60);
    // Samsung marks its recording output with streamUseCase=0x410000 (RECORD).
    private static final long SAMSUNG_STREAM_USE_CASE_RECORD = 0x410000L;
    private static final String SAMSUNG_NATIVE_60_PARAMS =
            "first-entrance=false;"
                    + "samsungcamera=true;"
                    + "factorytest=false;"
                    + "shootingmode=3;"
                    + "recording-fps=60;"
                    + "sw-vdis=false;"
                    + "video-beautyface=false;"
                    + "vtmode=0;"
                    + "operation_mode=none;"
                    + "ssm_shot_mode=0;"
                    + "recording_dr_mode=sdr;"
                    + "sw-super_vdis=false;"
                    + "stream_type=0;";

    // Critical: the helper string alone is not enough for a third-party package. These vendor
    // keys must be present in the session parameters before configureStreams and kept on the
    // repeating request, otherwise Samsung may select a 30 FPS sensor pipeline.
    private static final String SAMSUNG_KEY_SHOOTING_MODE =
            "samsung.android.control.shootingMode";
    private static final String SAMSUNG_KEY_RECORDING_MAX_FPS =
            "samsung.android.control.recordingMaxFps";
    private static final String SAMSUNG_KEY_RECORDING_MIN_FPS =
            "samsung.android.control.recordingMinFps";
    private static final Range<Integer> SAMSUNG_STOCK_SESSION_AE_RANGE = new Range<>(15, 60);

    private HandlerThread cameraThread;
    private Handler cameraHandler;
    private CameraDevice cameraDevice;
    private CameraConstrainedHighSpeedCaptureSession session;
    private CameraCaptureSession nativeSession;
    private volatile boolean samsungNative60Active = false;
    private volatile boolean forceLegacyNextOpen = false;
    private final boolean preferFixed60;
    private volatile boolean strictActive;
    private boolean manualRejected;
    private final int requestedEv;
    private final boolean adaptiveEnabled;
    private final int requestedWhiteBalance;
    private final float requestedZoom;
    private final boolean requestedStabilization;
    private final float requestedFocusDiopters;
    private int[] whiteBalanceModes = new int[0];
    private int[] stabilizationModes = new int[0];
    private float maxDigitalZoom = 1f;
    private boolean imageControlsRejected;
    private volatile String imageControlsStatus = "";
    private AdaptiveExposure adaptiveExposure;
    private boolean adaptiveRejected;
    private volatile String adaptiveStatus = "";
    private Range<Integer> compensationRange;
    private float compensationStep;
    private volatile String modeStatus = "";
    private final int manualIso;
    private final long manualExposureNs;
    private Range<Integer> manualIsoRange;
    private Range<Long> manualExposureRange;
    private boolean manualSensorSupported;
    private volatile String manualStatus = "";
    // Camera callbacks run on cameraHandler. Only the compact published snapshot crosses threads.
    private int telemetryGeneration = -1;
    private long telemetryStartNs = 0L;
    private long telemetryLastNs = 0L;
    private int telemetryIntervals = 0;
    private volatile String sensorTelemetry = "Matryca: oczekiwanie na dane";
    private volatile long sensorTelemetryAtMs = 0L;
    private volatile SensorSample sensorSample;

    private static final class SensorSample {
        final int generation;
        final long at;
        final double fps;
        final Long exposure, duration;
        final Integer iso, aeMin, aeMax;
        SensorSample(int generation, long at, double fps, Long exposure, Long duration, Integer iso, Range<Integer> ae) {
            this.generation = generation; this.at = at; this.fps = fps;
            this.exposure = exposure; this.duration = duration; this.iso = iso;
            this.aeMin = ae == null ? null : ae.getLower();
            this.aeMax = ae == null ? null : ae.getUpper();
        }
    }

    public org.json.JSONObject getSensorMetrics() throws org.json.JSONException {
        SensorSample s = sensorSample;
        if (!samsungNative60Active || s == null || s.generation != generation.get()) return new org.json.JSONObject().put("fresh", false);
        long age = Math.max(0L, android.os.SystemClock.elapsedRealtime() - s.at);
        org.json.JSONObject out = new org.json.JSONObject().put("fresh", age <= 2500L).put("age_ms", age);
        if (age > 2500L) return out;
        return out.put("fps", s.fps)
                .put("exposure_ms", s.exposure == null ? org.json.JSONObject.NULL : s.exposure / 1e6)
                .put("frame_duration_ms", s.duration == null ? org.json.JSONObject.NULL : s.duration / 1e6)
                .put("iso", s.iso == null ? org.json.JSONObject.NULL : s.iso)
                .put("ae_min", s.aeMin == null ? org.json.JSONObject.NULL : s.aeMin)
                .put("ae_max", s.aeMax == null ? org.json.JSONObject.NULL : s.aeMax);
    }
    private Surface cameraSurface;
    private SurfaceTexture inputTexture;

    public HighSpeedCamera2Source(Context context, String cameraId) {
        this(context, cameraId, false, 0, 0L);
    }

    public HighSpeedCamera2Source(Context context, String cameraId, boolean preferFixed60) {
        this(context, cameraId, preferFixed60, 0, 0L);
    }

    public HighSpeedCamera2Source(Context context, String cameraId, boolean preferFixed60, int manualIso, long manualExposureNs) {
        this(context, cameraId, preferFixed60, manualIso, manualExposureNs, 0);
    }

    public HighSpeedCamera2Source(Context context, String cameraId, boolean preferFixed60, int manualIso, long manualExposureNs, int requestedEv) {
        this(context, cameraId, preferFixed60, manualIso, manualExposureNs, requestedEv, false);
    }

    public HighSpeedCamera2Source(Context context, String cameraId, boolean preferFixed60, int manualIso, long manualExposureNs, int requestedEv, boolean adaptiveEnabled) {
        this(context, cameraId, preferFixed60, manualIso, manualExposureNs, requestedEv, adaptiveEnabled, -1, 1f, false);
    }

    public HighSpeedCamera2Source(Context context, String cameraId, boolean preferFixed60, int manualIso, long manualExposureNs, int requestedEv, boolean adaptiveEnabled, int whiteBalance, float zoom, boolean stabilization) {
        this(context, cameraId, preferFixed60, manualIso, manualExposureNs, requestedEv, adaptiveEnabled, whiteBalance, zoom, stabilization, -1f);
    }

    public HighSpeedCamera2Source(Context context, String cameraId, boolean preferFixed60, int manualIso, long manualExposureNs, int requestedEv, boolean adaptiveEnabled, int whiteBalance, float zoom, boolean stabilization, float focusDiopters) {
        this.requestedFocusDiopters = focusDiopters;
        this.requestedWhiteBalance = whiteBalance;
        this.requestedZoom = Math.max(1f, zoom);
        this.requestedStabilization = stabilization;
        this.adaptiveEnabled = adaptiveEnabled && manualIso == 0;
        this.preferFixed60 = preferFixed60;
        this.strictActive = preferFixed60;
        this.requestedEv = requestedEv;
        this.manualIso = manualIso;
        this.manualExposureNs = manualExposureNs;
        this.context = context.getApplicationContext();
        this.cameraManager = (CameraManager) this.context.getSystemService(Context.CAMERA_SERVICE);
        this.cameraId = cameraId;
    }

    public String getCameraId() {
        return cameraId;
    }

    public Range<Integer> getCaptureRange() {
        return selectedRange;
    }

    public String getLastError() {
        return lastError;
    }

    public String getLastFocusMessage() {
        return lastFocusMessage;
    }

    public boolean isSamsungNative60Active() {
        return samsungNative60Active;
    }

    public String getManualStatus() { return manualStatus; }
    public String getModeStatus() { return modeStatus; }
    public String getAdaptiveStatus() { return adaptiveStatus; }
    public String getImageControlsStatus() { return imageControlsStatus; }

    public String getSensorTelemetry() {
        if (!samsungNative60Active || sensorTelemetryAtMs == 0L
                || android.os.SystemClock.elapsedRealtime() - sensorTelemetryAtMs > 2500L) {
            return "Matryca: brak aktualnego pomiaru";
        }
        return sensorTelemetry;
    }

    private void recordSensorResult(int token, android.hardware.camera2.TotalCaptureResult result) {
        if (token != generation.get() || !samsungNative60Active) return;
        Long timestamp = result.get(CaptureResult.SENSOR_TIMESTAMP);
        if (timestamp == null || timestamp <= 0L) return;
        if (telemetryGeneration != token || telemetryStartNs == 0L) {
            telemetryGeneration = token;
            telemetryStartNs = timestamp;
            telemetryLastNs = timestamp;
            telemetryIntervals = 0;
            sensorTelemetryAtMs = 0L;
            return;
        }
        if (timestamp <= telemetryLastNs) return;
        telemetryLastNs = timestamp;
        telemetryIntervals++;
        long span = timestamp - telemetryStartNs;
        if (span < 1_000_000_000L) return;
        double fps = telemetryIntervals * 1_000_000_000.0 / span;
        Long exposure = result.get(CaptureResult.SENSOR_EXPOSURE_TIME);
        Integer iso = result.get(CaptureResult.SENSOR_SENSITIVITY);
        Long duration = result.get(CaptureResult.SENSOR_FRAME_DURATION);
        Range<Integer> actualAe = result.get(CaptureResult.CONTROL_AE_TARGET_FPS_RANGE);
        Float focus = result.get(CaptureResult.LENS_FOCUS_DISTANCE);
        sensorTelemetry = String.format(java.util.Locale.US, "Matryca: %.1f FPS | ekspozycja: %s ms | ISO: %s | klatka: %s ms | AE: %s",
                fps, exposure == null ? "—" : String.format(java.util.Locale.US, "%.1f", exposure / 1e6),
                iso == null ? "—" : iso.toString(),
                duration == null ? "—" : String.format(java.util.Locale.US, "%.1f", duration / 1e6),
                actualAe == null ? "—" : actualAe.toString())
                + (focus == null ? "" : String.format(java.util.Locale.US, " | ostrość %.2f D", focus));
        sensorTelemetryAtMs = android.os.SystemClock.elapsedRealtime();
        sensorSample = new SensorSample(token, sensorTelemetryAtMs, fps, exposure, duration, iso, actualAe);
        telemetryStartNs = timestamp;
        telemetryIntervals = 0;
        adjustAdaptiveExposure(token, fps, exposure);
    }

    private void resetAdaptiveExposure() {
        adaptiveExposure = null;
        adaptiveRejected = false;
        adaptiveStatus = adaptiveEnabled ? "Adaptacja: oczekiwanie" : "";
        if (!adaptiveEnabled) return;
        if (compensationRange == null || !(compensationStep > 0f)) {
            adaptiveStatus = "Adaptacja: brak obsługi korekty EV";
            return;
        }
        int baseline = compensationRange.clamp(Math.round(requestedEv / compensationStep));
        int min = compensationRange.clamp(baseline - Math.round(2f / compensationStep));
        adaptiveExposure = new AdaptiveExposure(baseline, min, Math.max(1, Math.round(0.5f / compensationStep)));
    }

    private void adjustAdaptiveExposure(int token, double fps, Long exposure) {
        if (!adaptiveEnabled || adaptiveRejected || adaptiveExposure == null || exposure == null
                || token != generation.get() || nativeSession == null || !samsungNative60Active) return;
        // Do not replace an AF metering/lock request. Resume on next camera session.
        if (focusRegion != null) {
            adaptiveStatus = "Adaptacja EV wstrzymana po ręcznym AF";
            return;
        }
        int before = adaptiveExposure.current();
        int after = adaptiveExposure.sample(fps, exposure);
        adaptiveStatus = String.format(java.util.Locale.US, "Adaptacja: %.2f EV (żądane)", after * compensationStep);
        if (after == before) return;
        try {
            CaptureRequest.Builder request = buildBaseRequest(null, CaptureRequest.CONTROL_AF_TRIGGER_IDLE);
            nativeSession.setRepeatingRequest(request.build(), sensorCallback(token), cameraHandler);
        } catch (Exception e) {
            adaptiveRejected = true;
            adaptiveStatus = "Adaptacja EV odrzucona; zachowano poprzednie żądanie";
        }
    }

    private CameraCaptureSession.CaptureCallback sensorCallback(int token) {
        return new CameraCaptureSession.CaptureCallback() {
            @Override public void onCaptureCompleted(CameraCaptureSession s, CaptureRequest r,
                    android.hardware.camera2.TotalCaptureResult result) {
                if (s == nativeSession) recordSensorResult(token, result);
            }
        };
    }

    @Override
    protected boolean create(int width, int height, int fps, int rotation) {
        sourceWidth = width;
        sourceHeight = height;
        sourceRotation = ((rotation % 360) + 360) % 360;
        refreshCameraCharacteristics(cameraId);
        fallbackHighSpeedRange = findHighSpeedRange(cameraId, new Size(width, height));
        selectedRange = fallbackHighSpeedRange;
        if (selectedRange == null) {
            throw new IllegalArgumentException(
                    "Aparat ID " + cameraId + " nie udostępnia high-speed >=120 FPS w " + width + "x" + height
            );
        }
        return true;
    }

    @Override
    @SuppressLint("MissingPermission")
    public synchronized void start(SurfaceTexture surfaceTexture) {
        // StreamBase can call start() and attach the preview immediately afterwards. Camera2
        // opens asynchronously, so mark the source as running *before* openCameraAsync() to
        // avoid a second concurrent open while the first session is still configuring.
        if (running) return;
        running = true;
        lastError = null;
        strictActive = preferFixed60;
        manualRejected = false;
        imageControlsRejected = false;
        imageControlsStatus = "";
        modeStatus = preferFixed60 ? "Priorytet 60: żądany" : "Tryb standardowy";
        samsungNative60Active = false;
        forceLegacyNextOpen = false;
        nativeSession = null;
        selectedRange = fallbackHighSpeedRange;
        inputTexture = surfaceTexture;
        inputTexture.setDefaultBufferSize(sourceWidth, sourceHeight);
        cameraSurface = new Surface(inputTexture);
        ensureThread();
        openCameraAsync(generation.incrementAndGet());
    }

    /** Switch physical/logical camera without touching RootEncoder or the RTSP server. */
    public synchronized void switchCamera(String newCameraId) {
        if (newCameraId == null || newCameraId.equals(cameraId)) return;
        Range<Integer> range = findHighSpeedRange(newCameraId, new Size(sourceWidth, sourceHeight));
        if (range == null) {
            throw new IllegalArgumentException(
                    "Aparat ID " + newCameraId + " nie obsługuje high-speed >=120 FPS w " + sourceWidth + "x" + sourceHeight
            );
        }
        cameraId = newCameraId;
        refreshCameraCharacteristics(newCameraId);
        fallbackHighSpeedRange = range;
        selectedRange = range;
        focusSequence.incrementAndGet();
        focusRegion = null;
        meteringCrop = null;
        focusLockIssuedToken = -1;
        lastFocusMessage = "Dotknij, aby ustawić ostrość • przytrzymaj, aby ponowić AF";
        lastError = null;
        strictActive = preferFixed60;
        manualRejected = false;
        imageControlsRejected = false;
        imageControlsStatus = "";
        modeStatus = preferFixed60 ? "Priorytet 60: żądany" : "Tryb standardowy";
        samsungNative60Active = false;
        forceLegacyNextOpen = false;
        if (inputTexture != null) {
            running = true;
            int token = generation.incrementAndGet();
            closeCameraObjects(false);
            ensureThread();
            openCameraAsync(token);
        }
    }

    @Override
    public synchronized void stop() {
        generation.incrementAndGet();
        focusSequence.incrementAndGet();
        focusLockIssuedToken = -1;
        running = false;
        samsungNative60Active = false;
        forceLegacyNextOpen = false;
        closeCameraObjects(true);
        inputTexture = null;
    }

    @Override
    public synchronized void release() {
        stop();
    }

    @Override
    public boolean isRunning() {
        return running;
    }

    private void ensureThread() {
        if (cameraThread != null) return;
        cameraThread = new HandlerThread("wifi-cam-high-speed-source");
        cameraThread.start();
        cameraHandler = new Handler(cameraThread.getLooper());
    }

    @SuppressLint("MissingPermission")
    private void openCameraAsync(final int token) {
        try {
            cameraManager.openCamera(cameraId, new CameraDevice.StateCallback() {
                @Override
                public void onOpened(CameraDevice camera) {
                    if (token != generation.get()) {
                        camera.close();
                        return;
                    }
                    cameraDevice = camera;

                    boolean legacyOnly = forceLegacyNextOpen;
                    forceLegacyNextOpen = false;
                    if (!legacyOnly && tryCreateSamsungNative60Session(token)) {
                        return;
                    }
                    createSession(token);
                }

                @Override
                public void onDisconnected(CameraDevice camera) {
                    camera.close();
                    if (token == generation.get()) {
                        running = false;
                        lastError = "Camera2 high-speed rozłączona";
                    }
                }

                @Override
                public void onError(CameraDevice camera, int error) {
                    camera.close();
                    if (token == generation.get()) {
                        running = false;
                        lastError = "Camera2 high-speed onError=" + error;
                    }
                }
            }, cameraHandler);
        } catch (Throwable t) {
            running = false;
            lastError = safeMessage(t);
            throw new IllegalStateException("Nie udało się uruchomić high-speed: " + lastError, t);
        }
    }

    private void createSession(final int token) {
        samsungNative60Active = false;
        nativeSession = null;
        selectedRange = fallbackHighSpeedRange;
        createLegacyHighSpeedSession(token);
    }

    /**
     * Try Samsung's native 60 FPS recording pipeline before using constrained high-speed.
     */
    private boolean tryCreateSamsungNative60Session(final int token) {
        if (!"samsung".equalsIgnoreCase(Build.MANUFACTURER)) {
            return false;
        }

        try {
            PathClassLoader loader = new PathClassLoader(
                    "/system/framework/scamera_sdk_util.jar", context.getClassLoader());
            Class<?> helper = Class.forName(
                    "com.samsung.android.sdk.camera.impl.internal.CustomInterfaceHelper",
                    false,
                    loader
            );
            Method method = helper.getMethod(
                    "setSamsungParameter",
                    CameraDevice.class,
                    String.class
            );
            method.invoke(null, cameraDevice, SAMSUNG_NATIVE_60_PARAMS);
        } catch (Throwable t) {
            Log.w(TAG, "Samsung native 60 helper failed cameraId=" + cameraId
                    + " error=" + t.getClass().getSimpleName() + ":" + safeMessage(t)
                    + " -> fallback 120");
            return false;
        }

        try {
            if (Build.VERSION.SDK_INT >= 33) {
                OutputConfiguration recordOutput = new OutputConfiguration(cameraSurface);
                recordOutput.setStreamUseCase(SAMSUNG_STREAM_USE_CASE_RECORD);

                Executor executor = command -> {
                    Handler h = cameraHandler;
                    if (h != null) h.post(command);
                    else command.run();
                };

                SessionConfiguration config = new SessionConfiguration(
                        SessionConfiguration.SESSION_REGULAR,
                        Collections.singletonList(recordOutput),
                        executor,
                        buildSamsungNative60SessionCallback(token, true)
                );

                CaptureRequest sessionParams = buildSamsungNative60SessionParameters();
                config.setSessionParameters(sessionParams);
                cameraDevice.createCaptureSession(config);
            } else {
                createSamsungPlainNormalSession(token);
            }
            return true;
        } catch (Throwable t) {
            Log.w(TAG, "Samsung RECORD use case create failed cameraId=" + cameraId
                    + " error=" + t.getClass().getSimpleName() + ":" + safeMessage(t)
                    + " -> retry plain NORMAL");
            try {
                createSamsungPlainNormalSession(token);
                return true;
            } catch (Throwable plainError) {
                Log.w(TAG, "Samsung plain NORMAL create failed cameraId=" + cameraId
                        + " error=" + plainError.getClass().getSimpleName() + ":" + safeMessage(plainError)
                        + " -> fallback 120");
                return false;
            }
        }
    }

    private CameraCaptureSession.StateCallback buildSamsungNative60SessionCallback(
            final int token,
            final boolean recordUseCase
    ) {
        return new CameraCaptureSession.StateCallback() {
            @Override
            public void onConfigured(CameraCaptureSession configured) {
                if (token != generation.get()) {
                    configured.close();
                    return;
                }
                nativeSession = configured;
                resetAdaptiveExposure();
                telemetryGeneration = -1;
                sensorTelemetryAtMs = 0L;
                samsungNative60Active = true;
                session = null;
                selectedRange = SAMSUNG_NATIVE_60_AE_RANGE;
                Log.i(TAG, "Samsung native 60 active cameraId=" + cameraId
                        + " session=NORMAL recordUseCase="
                        + (recordUseCase ? "0x" + Long.toHexString(SAMSUNG_STREAM_USE_CASE_RECORD) : "default"));
                startSamsungNative60Repeating(token);
            }

            @Override
            public void onConfigureFailed(CameraCaptureSession failedSession) {
                try { failedSession.close(); } catch (Throwable ignored) { }
                if (token != generation.get()) return;

                if (recordUseCase) {
                    Log.w(TAG,
                            "Samsung RECORD use case configure failed cameraId=" + cameraId
                                    + " -> retry plain NORMAL");
                    try {
                        createSamsungPlainNormalSession(token);
                    } catch (Throwable t) {
                        fallbackFromSamsungNative60(
                                token,
                                "plain NORMAL retry failed " + t.getClass().getSimpleName()
                                        + ":" + safeMessage(t)
                        );
                    }
                } else {
                    fallbackFromSamsungNative60(token, "plain normal-session configure failed");
                }
            }
        };
    }

    private void createSamsungPlainNormalSession(final int token) throws Exception {
        cameraDevice.createCaptureSession(
                Collections.singletonList(cameraSurface),
                buildSamsungNative60SessionCallback(token, false),
                cameraHandler
        );
    }

    private void startSamsungNative60Repeating(final int token) {
        try {
            CaptureRequest.Builder builder = buildBaseRequest(
                    focusRegion,
                    preferredHighSpeedAfMode(),
                    CaptureRequest.CONTROL_AF_TRIGGER_IDLE
            );
            builder.set(CaptureRequest.CONTROL_CAPTURE_INTENT,
                    CaptureRequest.CONTROL_CAPTURE_INTENT_VIDEO_RECORD);
            applySamsungNative60VendorKeys(builder, "repeating");
            CaptureRequest request = builder.build();

            nativeSession.setRepeatingRequest(request, sensorCallback(token), cameraHandler);

            if (token == generation.get()) {
                running = true;
                lastError = null;
            }
        } catch (Throwable t) {
            if (token != generation.get() || !running) return;
            if (!imageControlsRejected && hasImageOverrides()) {
                imageControlsRejected = true;
                imageControlsStatus = "Aparat odrzucił ustawienia obrazu; użyto domyślnych";
                startSamsungNative60Repeating(token);
                return;
            }
            if (manualIso > 0 && !manualRejected) {
                manualRejected = true;
                manualStatus = "HAL odrzucił ręczną ekspozycję; powrót do automatyki";
                startSamsungNative60Repeating(token);
                return;
            }
            fallbackFromSamsungNative60(
                    token,
                    "repeating failed " + t.getClass().getSimpleName() + ":" + safeMessage(t)
            );
        }
    }

    private CaptureRequest buildSamsungNative60SessionParameters() throws Exception {
        CaptureRequest.Builder params = cameraDevice.createCaptureRequest(CameraDevice.TEMPLATE_RECORD);
        params.set(CaptureRequest.CONTROL_MODE, CaptureRequest.CONTROL_MODE_AUTO);
        params.set(CaptureRequest.CONTROL_CAPTURE_INTENT,
                CaptureRequest.CONTROL_CAPTURE_INTENT_VIDEO_RECORD);
        // Match stock during configureStreams. The repeating request becomes strict [60,60]
        // only after the HAL has had a chance to choose Sensor:VIDEO_60FPS.
        params.set(CaptureRequest.CONTROL_AE_TARGET_FPS_RANGE,
                strictActive ? SAMSUNG_NATIVE_60_AE_RANGE : SAMSUNG_STOCK_SESSION_AE_RANGE);
        applySamsungNative60VendorKeys(params, "session");
        return params.build();
    }

    private void applySamsungNative60VendorKeys(CaptureRequest.Builder builder, String where) {
        if (builder == null || Build.VERSION.SDK_INT < 29) return;
        try {
            CaptureRequest.Key<Integer> key = new CaptureRequest.Key<>(
                    SAMSUNG_KEY_SHOOTING_MODE, Integer.class);
            builder.set(key, 3);
        } catch (Throwable t) {
            Log.w(TAG, "Samsung vendor " + where + " shootingMode set FAILED="
                    + t.getClass().getSimpleName() + ":" + safeMessage(t));
        }
        try {
            CaptureRequest.Key<Integer> key = new CaptureRequest.Key<>(
                    SAMSUNG_KEY_RECORDING_MIN_FPS, Integer.class);
            builder.set(key, strictActive ? 60 : 15);
        } catch (Throwable t) {
            Log.w(TAG, "Samsung vendor " + where + " recordingMinFps set FAILED="
                    + t.getClass().getSimpleName() + ":" + safeMessage(t));
        }
        try {
            CaptureRequest.Key<Integer> key = new CaptureRequest.Key<>(
                    SAMSUNG_KEY_RECORDING_MAX_FPS, Integer.class);
            builder.set(key, 60);
        } catch (Throwable t) {
            Log.w(TAG, "Samsung vendor " + where + " recordingMaxFps set FAILED="
                    + t.getClass().getSimpleName() + ":" + safeMessage(t));
        }
    }

    private void fallbackFromSamsungNative60(final int token, String reason) {
        if (token != generation.get()) return;
        boolean retryStock = strictActive;
        strictActive = false;
        modeStatus = retryStock ? "Priorytet 60 odrzucony; ponawiam tryb standardowy" : "Tryb zastępczy high-speed";
        // Invalidate callbacks from the closed camera before reopening.
        final int retryToken = generation.incrementAndGet();
        focusSequence.incrementAndGet();
        Log.w(TAG, "Samsung native 60 fallback cameraId=" + cameraId
                + " reason=" + reason + (retryStock ? " -> stock" : " -> legacy 120fps"));

        samsungNative60Active = false;
        if (!retryStock && hasImageOverrides()) imageControlsStatus = "Ustawienia obrazu niedostępne w trybie zastępczym";
        if (adaptiveEnabled && !retryStock) adaptiveStatus = "Adaptacja niedostępna w trybie zastępczym";
        if (manualIso > 0 && !retryStock) manualStatus = "Ręczna ekspozycja nieaktywna w trybie zastępczym";
        selectedRange = fallbackHighSpeedRange;

        try {
            if (nativeSession != null) {
                try { nativeSession.stopRepeating(); } catch (Throwable ignored) { }
                try { nativeSession.abortCaptures(); } catch (Throwable ignored) { }
                nativeSession.close();
            }
        } catch (Throwable ignored) { }
        nativeSession = null;

        try { if (cameraDevice != null) cameraDevice.close(); } catch (Throwable ignored) { }
        cameraDevice = null;

        forceLegacyNextOpen = !retryStock;
        Handler h = cameraHandler;
        if (h != null) {
            h.postDelayed(() -> {
                if (retryToken == generation.get() && running) {
                    try { openCameraAsync(retryToken); }
                    catch (RuntimeException failure) {
                        // openCameraAsync records the terminal source error; do not crash the HandlerThread.
                        Log.w(TAG, "Camera reopen failed", failure);
                    }
                }
            }, 140L);
        }
    }

    private void createLegacyHighSpeedSession(final int token) {
        try {
            cameraDevice.createConstrainedHighSpeedCaptureSession(
                    Collections.singletonList(cameraSurface),
                    buildHighSpeedSessionCallback(token),
                    cameraHandler
            );
        } catch (Throwable t) {
            running = false;
            lastError = safeMessage(t);
        }
    }

    private CameraCaptureSession.StateCallback buildHighSpeedSessionCallback(final int token) {
        return new CameraCaptureSession.StateCallback() {
            @Override
            public void onConfigured(CameraCaptureSession configured) {
                if (token != generation.get()) {
                    configured.close();
                    return;
                }
                if (!(configured instanceof CameraConstrainedHighSpeedCaptureSession)) {
                    configured.close();
                    running = false;
                    lastError = "Android nie zwrócił CameraConstrainedHighSpeedCaptureSession";
                    return;
                }
                session = (CameraConstrainedHighSpeedCaptureSession) configured;
                startBurst(token);
            }

            @Override
            public void onConfigureFailed(CameraCaptureSession failedSession) {
                try { failedSession.close(); } catch (Throwable ignored) { }
                if (token != generation.get()) return;
                running = false;
                lastError = "Nie udało się skonfigurować sesji Camera2 high-speed";
            }
        };
    }

    private void startBurst(int token) {
        try {
            CaptureRequest.Builder builder = buildBaseRequest(focusRegion, CaptureRequest.CONTROL_AF_TRIGGER_IDLE);
            List<CaptureRequest> burst = session.createHighSpeedRequestList(builder.build());
            session.setRepeatingBurst(burst, null, cameraHandler);
            if (token == generation.get()) {
                running = true;
                lastError = null;
            }
        } catch (Throwable t) {
            running = false;
            lastError = safeMessage(t);
        }
    }

    /**
     * Focus control for the constrained-high-speed source.
     *
     * Android's constrained high-speed pipeline may override AF mode to CONTINUOUS_VIDEO even if
     * the request asks for AUTO.  AF regions and AF_TRIGGER remain supported, so the reliable
     * sequence is: cancel -> install the metering region in CONTINUOUS_VIDEO -> let passive AF
     * converge -> trigger START to lock the current result.
     *
     * A short tap uses a quick settle window. A long press uses a longer settle window and one
     * retry before giving up; this more closely matches the deliberate "press and hold" behavior
     * users expect from the Samsung camera UI for difficult/near subjects.
     */
    public synchronized boolean tapToFocus(float normalizedX, float normalizedY) {
        return requestFocus(normalizedX, normalizedY, false);
    }

    public synchronized boolean longPressToFocus(float normalizedX, float normalizedY) {
        return requestFocus(normalizedX, normalizedY, true);
    }

    private synchronized boolean requestFocus(float normalizedX, float normalizedY, boolean deliberate) {
        if (!running || (session == null && nativeSession == null)
                || cameraDevice == null || cameraHandler == null) {
            lastFocusMessage = "Ostrość niedostępna podczas uruchamiania aparatu";
            return false;
        }
        if (samsungNative60Active && manualFocusSupported()) {
            lastFocusMessage = "Ostrość ręczna aktywna. Wybierz autofocus i uruchom kamerę ponownie.";
            return false;
        }
        if (activeArray == null || maxRegionsAf <= 0 || minimumFocusDistance <= 0f) {
            lastFocusMessage = "Ten obiektyw nie obsługuje ostrości obszarowej Camera2";
            return false;
        }
        if (!supportsAfMode(CaptureRequest.CONTROL_AF_MODE_CONTINUOUS_VIDEO)
                && !supportsAfMode(CaptureRequest.CONTROL_AF_MODE_AUTO)) {
            lastFocusMessage = "Ten obiektyw nie udostępnia autofocusa";
            return false;
        }

        final MeteringRectangle region = buildMeteringRegion(normalizedX, normalizedY);
        focusRegion = region;
        final int cameraToken = generation.get();
        final int focusToken = focusSequence.incrementAndGet();
        focusLockIssuedToken = -1;
        cameraHandler.post(() -> beginMeteredFocus(cameraToken, focusToken, region, deliberate, 0));
        lastFocusMessage = deliberate
                ? "AF insistente: procurando e travando no ponto…"
                : "Ustawianie ostrości w wybranym punkcie…";
        return true;
    }

    private void beginMeteredFocus(
            int cameraToken,
            int focusToken,
            MeteringRectangle region,
            boolean deliberate,
            int attempt
    ) {
        if (!isFocusRequestCurrent(cameraToken, focusToken)) return;
        try {
            // In constrained high-speed the HAL may override AF mode to CONTINUOUS_VIDEO. Use that
            // mode explicitly when advertised instead of repeatedly switching to AUTO.
            int mode = preferredHighSpeedAfMode();
            CaptureRequest.Builder cancel = buildBaseRequest(
                    region,
                    mode,
                    CaptureRequest.CONTROL_AF_TRIGGER_CANCEL
            );
            captureOne(cancel.build(), null);

            cameraHandler.postDelayed(
                    () -> installMeteredRepeating(cameraToken, focusToken, region, deliberate, attempt),
                    55L
            );
        } catch (Throwable t) {
            lastFocusMessage = "Błąd przygotowania AF: " + safeMessage(t);
        }
    }

    private void installMeteredRepeating(
            int cameraToken,
            int focusToken,
            MeteringRectangle region,
            boolean deliberate,
            int attempt
    ) {
        if (!isFocusRequestCurrent(cameraToken, focusToken)) return;
        try {
            int mode = preferredHighSpeedAfMode();
            CaptureRequest.Builder repeating = buildBaseRequest(
                    region,
                    mode,
                    CaptureRequest.CONTROL_AF_TRIGGER_IDLE
            );
            setRepeating(repeating.build(), new CameraCaptureSession.CaptureCallback() {
                private int lastAfState = -1;

                @Override
                public void onCaptureCompleted(
                        CameraCaptureSession cameraCaptureSession,
                        CaptureRequest request,
                        android.hardware.camera2.TotalCaptureResult result
                ) {
                    if (!isFocusRequestCurrent(cameraToken, focusToken)) return;
                    recordSensorResult(cameraToken, result);

                    Rect crop = result.get(CaptureResult.SCALER_CROP_REGION);
                    if (crop != null && crop.width() > 1 && crop.height() > 1) {
                        meteringCrop = new Rect(crop);
                    }

                    Integer stateValue = result.get(CaptureResult.CONTROL_AF_STATE);
                    if (stateValue == null) return;
                    int state = stateValue;
                    if (state == lastAfState) return;
                    lastAfState = state;

                    switch (state) {
                        case CaptureResult.CONTROL_AF_STATE_PASSIVE_SCAN:
                        case CaptureResult.CONTROL_AF_STATE_ACTIVE_SCAN:
                            lastFocusMessage = deliberate ? "AF insistente procurando…" : "AF procurando…";
                            break;
                        case CaptureResult.CONTROL_AF_STATE_PASSIVE_FOCUSED:
                            lastFocusMessage = "AF ustawił ostrość; blokowanie…";
                            // Once continuous AF has actually converged on the requested region,
                            // lock that lens position instead of firing START too early.
                            lockFocus(cameraToken, focusToken, region, deliberate, attempt);
                            break;
                        case CaptureResult.CONTROL_AF_STATE_FOCUSED_LOCKED:
                            lastFocusMessage = deliberate
                                    ? "✓ Ostrość zablokowana (dotknij i przytrzymaj)"
                                    : "✓ Ostrość zablokowana w wybranym punkcie";
                            break;
                        case CaptureResult.CONTROL_AF_STATE_NOT_FOCUSED_LOCKED:
                        case CaptureResult.CONTROL_AF_STATE_PASSIVE_UNFOCUSED:
                            if (deliberate && attempt < 1) {
                                lastFocusMessage = "AF nie ustawił ostrości; ponawianie…";
                                focusLockIssuedToken = -1;
                                cameraHandler.postDelayed(
                                        () -> beginMeteredFocus(cameraToken, focusToken, region, true, attempt + 1),
                                        180L
                                );
                            } else {
                                lastFocusMessage = "⚠ AF nie ustawił ostrości w tym punkcie";
                            }
                            break;
                        default:
                            break;
                    }
                }
            });

            // Do not trigger START immediately. Let CONTINUOUS_VIDEO move the lens toward the
            // requested region first; nearby subjects in particular benefit from this settle time.
            long settleMs = deliberate ? 1050L : 420L;
            cameraHandler.postDelayed(
                    () -> lockFocus(cameraToken, focusToken, region, deliberate, attempt),
                    settleMs
            );
        } catch (Throwable t) {
            lastFocusMessage = "Błąd ustawiania obszaru ostrości: " + safeMessage(t);
        }
    }

    private synchronized void lockFocus(
            int cameraToken,
            int focusToken,
            MeteringRectangle region,
            boolean deliberate,
            int attempt
    ) {
        if (!isFocusRequestCurrent(cameraToken, focusToken)) return;
        if (focusLockIssuedToken == focusToken) return;
        focusLockIssuedToken = focusToken;
        try {
            int mode = preferredHighSpeedAfMode();
            CaptureRequest.Builder trigger = buildBaseRequest(
                    region,
                    mode,
                    CaptureRequest.CONTROL_AF_TRIGGER_START
            );
            captureOne(trigger.build(), null);

            // Return the trigger to IDLE while preserving the same region. In continuous AF modes,
            // START locks the current focus until a later CANCEL; IDLE must not restart the trigger.
            cameraHandler.postDelayed(() -> {
                if (!isFocusRequestCurrent(cameraToken, focusToken)) return;
                try {
                    CaptureRequest.Builder hold = buildBaseRequest(
                            region,
                            mode,
                            CaptureRequest.CONTROL_AF_TRIGGER_IDLE
                    );
                    setRepeating(
                            hold.build(),
                            new CameraCaptureSession.CaptureCallback() {
                                private int lastAfState = -1;

                                @Override
                                public void onCaptureCompleted(
                                        CameraCaptureSession s,
                                        CaptureRequest r,
                                        android.hardware.camera2.TotalCaptureResult result
                                ) {
                                    if (!isFocusRequestCurrent(cameraToken, focusToken)) return;
                                    recordSensorResult(cameraToken, result);
                                    Rect crop = result.get(CaptureResult.SCALER_CROP_REGION);
                                    if (crop != null && crop.width() > 1 && crop.height() > 1) {
                                        meteringCrop = new Rect(crop);
                                    }
                                    Integer af = result.get(CaptureResult.CONTROL_AF_STATE);
                                    if (af == null || af == lastAfState) return;
                                    lastAfState = af;
                                    if (af == CaptureResult.CONTROL_AF_STATE_FOCUSED_LOCKED) {
                                        lastFocusMessage = deliberate
                                                ? "✓ Ostrość zablokowana (dotknij i przytrzymaj)"
                                                : "✓ Ostrość zablokowana w wybranym punkcie";
                                    } else if (af == CaptureResult.CONTROL_AF_STATE_NOT_FOCUSED_LOCKED) {
                                        if (deliberate && attempt < 1) {
                                            lastFocusMessage = "AF falhou; repetindo varredura…";
                                            focusLockIssuedToken = -1;
                                            cameraHandler.postDelayed(
                                                    () -> beginMeteredFocus(cameraToken, focusToken, region, true, attempt + 1),
                                                    180L
                                            );
                                        } else {
                                            lastFocusMessage = "⚠ AF zakończony bez ustawienia ostrości";
                                        }
                                    } else if (af == CaptureResult.CONTROL_AF_STATE_ACTIVE_SCAN
                                            || af == CaptureResult.CONTROL_AF_STATE_PASSIVE_SCAN) {
                                        lastFocusMessage = "AF procurando…";
                                    }
                                }
                            }
                    );
                } catch (Throwable t) {
                    lastFocusMessage = "Błąd utrzymania ostrości: " + safeMessage(t);
                }
            }, 35L);
        } catch (Throwable t) {
            focusLockIssuedToken = -1;
            lastFocusMessage = "Błąd blokowania ostrości: " + safeMessage(t);
        }
    }

    private void captureOne(
            CaptureRequest request,
            CameraCaptureSession.CaptureCallback callback
    ) throws Exception {
        if (samsungNative60Active && nativeSession != null) {
            nativeSession.capture(request, callback, cameraHandler);
            return;
        }
        if (session == null) throw new IllegalStateException("Sesja high-speed niedostępna");
        session.captureBurst(session.createHighSpeedRequestList(request), callback, cameraHandler);
    }

    private void setRepeating(
            CaptureRequest request,
            CameraCaptureSession.CaptureCallback callback
    ) throws Exception {
        if (samsungNative60Active && nativeSession != null) {
            nativeSession.setRepeatingRequest(request, callback, cameraHandler);
            return;
        }
        if (session == null) throw new IllegalStateException("Sesja high-speed niedostępna");
        session.setRepeatingBurst(
                session.createHighSpeedRequestList(request),
                callback,
                cameraHandler
        );
    }

    private int preferredHighSpeedAfMode() {
        if (supportsAfMode(CaptureRequest.CONTROL_AF_MODE_CONTINUOUS_VIDEO)) {
            return CaptureRequest.CONTROL_AF_MODE_CONTINUOUS_VIDEO;
        }
        if (supportsAfMode(CaptureRequest.CONTROL_AF_MODE_AUTO)) {
            return CaptureRequest.CONTROL_AF_MODE_AUTO;
        }
        return CaptureRequest.CONTROL_AF_MODE_OFF;
    }

    private boolean isFocusRequestCurrent(int cameraToken, int focusToken) {
        return cameraToken == generation.get()
                && focusToken == focusSequence.get()
                && (session != null || nativeSession != null)
                && cameraDevice != null;
    }

    private CaptureRequest.Builder buildBaseRequest(MeteringRectangle region, int afTrigger) throws Exception {
        return buildBaseRequest(region, preferredHighSpeedAfMode(), afTrigger);
    }

    private CaptureRequest.Builder buildBaseRequest(
            MeteringRectangle region,
            int afMode,
            int afTrigger
    ) throws Exception {
        CaptureRequest.Builder builder = cameraDevice.createCaptureRequest(CameraDevice.TEMPLATE_RECORD);
        builder.addTarget(cameraSurface);
        builder.set(CaptureRequest.CONTROL_MODE, CaptureRequest.CONTROL_MODE_AUTO);
        builder.set(CaptureRequest.CONTROL_CAPTURE_INTENT,
                CaptureRequest.CONTROL_CAPTURE_INTENT_VIDEO_RECORD);
        builder.set(CaptureRequest.CONTROL_AE_TARGET_FPS_RANGE, selectedRange);
        // Preserve native vendor metadata when focus builds a replacement request.
        if (samsungNative60Active) applySamsungNative60VendorKeys(builder, "focus/base");
        builder.set(CaptureRequest.CONTROL_AF_MODE, afMode);
        if (region != null && maxRegionsAf > 0) {
            builder.set(CaptureRequest.CONTROL_AF_REGIONS, new MeteringRectangle[]{region});
        }
        if (region != null && maxRegionsAe > 0) {
            builder.set(CaptureRequest.CONTROL_AE_REGIONS, new MeteringRectangle[]{region});
        }
        if (afMode != CaptureRequest.CONTROL_AF_MODE_OFF) {
            builder.set(CaptureRequest.CONTROL_AF_TRIGGER, afTrigger);
        }
        if (samsungNative60Active && manualIso > 0 && manualExposureNs > 0L && !manualRejected) {
            applyManualExposure(builder);
        } else if (samsungNative60Active && (requestedEv != 0 || adaptiveExposure != null) && compensationRange != null && compensationStep > 0f) {
            int steps = adaptiveExposure != null && !adaptiveRejected ? adaptiveExposure.current() : compensationRange.clamp(Math.round(requestedEv / compensationStep));
            builder.set(CaptureRequest.CONTROL_AE_EXPOSURE_COMPENSATION, steps);
        }
        if (samsungNative60Active && !imageControlsRejected && hasImageOverrides()) applyImageControls(builder);
        return builder;
    }

    private boolean hasImageOverrides() {
        return requestedWhiteBalance >= 0 || requestedZoom > 1f || requestedStabilization || requestedFocusDiopters >= 0f;
    }

    private static boolean containsMode(int[] modes, int value) {
        for (int mode : modes) if (mode == value) return true;
        return false;
    }

    private Rect requestedCrop() {
        if (activeArray == null || requestedZoom <= 1f || imageControlsRejected) return null;
        float zoom = Math.min(requestedZoom, maxDigitalZoom);
        if (zoom <= 1f) return null;
        int halfW = Math.max(2, Math.round(activeArray.width() / zoom / 2f));
        int halfH = Math.max(2, Math.round(activeArray.height() / zoom / 2f));
        return new Rect(activeArray.centerX() - halfW, activeArray.centerY() - halfH,
                activeArray.centerX() + halfW, activeArray.centerY() + halfH);
    }

    private boolean manualFocusSupported() {
        return !imageControlsRejected && requestedFocusDiopters >= 0f && minimumFocusDistance > 0f
                && supportsAfMode(CaptureRequest.CONTROL_AF_MODE_OFF);
    }

    private void applyImageControls(CaptureRequest.Builder builder) {
        StringBuilder info = new StringBuilder("Obraz (żądanie): ");
        if (requestedWhiteBalance >= 0) {
            boolean supported = containsMode(whiteBalanceModes, requestedWhiteBalance);
            if (supported) builder.set(CaptureRequest.CONTROL_AWB_MODE, requestedWhiteBalance);
            info.append(supported ? "WB ustawiony" : "WB niedostępny").append(" | ");
        }
        Rect crop = requestedCrop();
        if (requestedZoom > 1f) {
            if (crop != null) builder.set(CaptureRequest.SCALER_CROP_REGION, crop);
            info.append("zoom ").append(Math.min(requestedZoom, maxDigitalZoom)).append("x | ");
        }
        if (requestedStabilization) {
            boolean supported = containsMode(stabilizationModes, CaptureRequest.CONTROL_VIDEO_STABILIZATION_MODE_ON);
            if (supported) builder.set(CaptureRequest.CONTROL_VIDEO_STABILIZATION_MODE, CaptureRequest.CONTROL_VIDEO_STABILIZATION_MODE_ON);
            info.append(supported ? "EIS żądana" : "EIS niedostępna");
        }
        if (requestedFocusDiopters >= 0f) {
            if (manualFocusSupported()) {
                float distance = Math.min(requestedFocusDiopters, minimumFocusDistance);
                builder.set(CaptureRequest.CONTROL_AF_MODE, CaptureRequest.CONTROL_AF_MODE_OFF);
                builder.set(CaptureRequest.CONTROL_AF_TRIGGER, CaptureRequest.CONTROL_AF_TRIGGER_IDLE);
                builder.set(CaptureRequest.LENS_FOCUS_DISTANCE, distance);
                info.append(" | ostrość ").append(distance).append(" D");
            } else info.append(" | ręczna ostrość niedostępna");
        }
        imageControlsStatus = info.toString();
    }

    private void applyManualExposure(CaptureRequest.Builder builder) {
        if (!manualSensorSupported || manualIsoRange == null || manualExposureRange == null
                || manualExposureRange.getLower() > 15_000_000L) {
            manualStatus = "Ręczna ekspozycja niedostępna; pozostawiono automatykę";
            return;
        }
        int iso = manualIsoRange.clamp(manualIso);
        long exposure = manualExposureRange.clamp(Math.min(15_000_000L, manualExposureNs));
        builder.set(CaptureRequest.SENSOR_EXPOSURE_TIME, exposure);
        builder.set(CaptureRequest.SENSOR_SENSITIVITY, iso);
        builder.set(CaptureRequest.SENSOR_FRAME_DURATION, 16_666_666L);
        builder.set(CaptureRequest.CONTROL_AE_MODE, CaptureRequest.CONTROL_AE_MODE_OFF);
        manualStatus = "Ręczne żądanie: ISO " + iso + " / " + (exposure / 1_000_000.0) + " ms";
    }

    private MeteringRectangle buildMeteringRegion(float nx, float ny) {
        nx = clamp01(nx);
        ny = clamp01(ny);

        // RootEncoder rotates the GL output after Camera2. Undo display rotation first.
        float sensorX;
        float sensorY;
        switch (sourceRotation) {
            case 90:
                sensorX = ny;
                sensorY = 1f - nx;
                break;
            case 180:
                sensorX = 1f - nx;
                sensorY = 1f - ny;
                break;
            case 270:
                sensorX = 1f - ny;
                sensorY = nx;
                break;
            default:
                sensorX = nx;
                sensorY = ny;
                break;
        }

        // Camera2 AF coordinates are not simply the whole sensor when a 4:3 sensor feeds a 16:9
        // video stream.  Map the tap into the actual crop used by the stream. Prefer the crop the
        // HAL reports in CaptureResult; before the first result, derive the centered aspect crop.
        Rect crop = meteringCrop;
        if (crop == null || crop.width() <= 1 || crop.height() <= 1) {
            Rect zoomCrop = samsungNative60Active ? requestedCrop() : null;
            crop = deriveStreamCrop(zoomCrop != null ? zoomCrop : activeArray, sourceWidth, sourceHeight);
        }

        int cx = crop.left + Math.round(sensorX * Math.max(1, crop.width() - 1));
        int cy = crop.top + Math.round(sensorY * Math.max(1, crop.height() - 1));

        // Keep AF region fairly tight so a small nearby object does not share most of the region
        // with the background. Roughly 8-10% of the visible short side works well for tap focus.
        int half = Math.max(24, Math.min(crop.width(), crop.height()) / 22);
        int left = clamp(cx - half, crop.left, crop.right - 2);
        int top = clamp(cy - half, crop.top, crop.bottom - 2);
        int right = clamp(cx + half, left + 1, crop.right - 1);
        int bottom = clamp(cy + half, top + 1, crop.bottom - 1);
        return new MeteringRectangle(new Rect(left, top, right, bottom), MeteringRectangle.METERING_WEIGHT_MAX);
    }

    private static Rect deriveStreamCrop(Rect sensor, int width, int height) {
        if (sensor == null || sensor.width() <= 1 || sensor.height() <= 1 || width <= 0 || height <= 0) {
            return sensor == null ? new Rect(0, 0, 2, 2) : new Rect(sensor);
        }
        double streamAspect = (double) width / (double) height;
        double sensorAspect = (double) sensor.width() / (double) sensor.height();
        if (Math.abs(streamAspect - sensorAspect) < 0.001) return new Rect(sensor);

        if (sensorAspect > streamAspect) {
            int wantedWidth = Math.max(2, (int) Math.round(sensor.height() * streamAspect));
            int inset = Math.max(0, (sensor.width() - wantedWidth) / 2);
            return new Rect(sensor.left + inset, sensor.top, sensor.right - inset, sensor.bottom);
        } else {
            int wantedHeight = Math.max(2, (int) Math.round(sensor.width() / streamAspect));
            int inset = Math.max(0, (sensor.height() - wantedHeight) / 2);
            return new Rect(sensor.left, sensor.top + inset, sensor.right, sensor.bottom - inset);
        }
    }

    private void refreshCameraCharacteristics(String id) {
        try {
            CameraCharacteristics c = cameraManager.getCameraCharacteristics(id);
            manualSensorSupported = false;
            int[] capabilities = c.get(CameraCharacteristics.REQUEST_AVAILABLE_CAPABILITIES);
            if (capabilities != null) {
                for (int capability : capabilities) {
                    if (capability == CameraCharacteristics.REQUEST_AVAILABLE_CAPABILITIES_MANUAL_SENSOR) {
                        manualSensorSupported = true;
                        break;
                    }
                }
            }
            compensationRange = c.get(CameraCharacteristics.CONTROL_AE_COMPENSATION_RANGE);
            android.util.Rational step = c.get(CameraCharacteristics.CONTROL_AE_COMPENSATION_STEP);
            compensationStep = step == null ? 0f : step.floatValue();
            manualIsoRange = c.get(CameraCharacteristics.SENSOR_INFO_SENSITIVITY_RANGE);
            manualExposureRange = c.get(CameraCharacteristics.SENSOR_INFO_EXPOSURE_TIME_RANGE);
            manualStatus = manualIso > 0 ? "Ręczna ekspozycja: oczekiwanie na sesję natywną" : "";
            int[] awb = c.get(CameraCharacteristics.CONTROL_AWB_AVAILABLE_MODES);
            int[] eis = c.get(CameraCharacteristics.CONTROL_AVAILABLE_VIDEO_STABILIZATION_MODES);
            Float digitalZoom = c.get(CameraCharacteristics.SCALER_AVAILABLE_MAX_DIGITAL_ZOOM);
            whiteBalanceModes = awb == null ? new int[0] : awb;
            stabilizationModes = eis == null ? new int[0] : eis;
            maxDigitalZoom = digitalZoom == null ? 1f : Math.max(1f, digitalZoom);
            activeArray = c.get(CameraCharacteristics.SENSOR_INFO_ACTIVE_ARRAY_SIZE);
            Integer af = c.get(CameraCharacteristics.CONTROL_MAX_REGIONS_AF);
            Integer ae = c.get(CameraCharacteristics.CONTROL_MAX_REGIONS_AE);
            Float minFocus = c.get(CameraCharacteristics.LENS_INFO_MINIMUM_FOCUS_DISTANCE);
            int[] modes = c.get(CameraCharacteristics.CONTROL_AF_AVAILABLE_MODES);
            maxRegionsAf = af == null ? 0 : af;
            maxRegionsAe = ae == null ? 0 : ae;
            minimumFocusDistance = minFocus == null ? 0f : minFocus;
            availableAfModes = modes == null ? new int[0] : modes;
            meteringCrop = null;
        } catch (Throwable t) {
            manualSensorSupported = false;
            compensationRange = null;
            compensationStep = 0f;
            manualIsoRange = null;
            manualExposureRange = null;
            whiteBalanceModes = new int[0];
            stabilizationModes = new int[0];
            maxDigitalZoom = 1f;
            activeArray = null;
            maxRegionsAf = 0;
            maxRegionsAe = 0;
            minimumFocusDistance = 0f;
            availableAfModes = new int[0];
            meteringCrop = null;
        }
    }

    private boolean supportsAfMode(int mode) {
        for (int available : availableAfModes) if (available == mode) return true;
        return false;
    }

    private static float clamp01(float value) {
        return Math.max(0f, Math.min(1f, value));
    }

    private static int clamp(int value, int min, int max) {
        return Math.max(min, Math.min(max, value));
    }

    private Range<Integer> findHighSpeedRange(String id, Size size) {
        try {
            CameraCharacteristics c = cameraManager.getCameraCharacteristics(id);
            StreamConfigurationMap map = c.get(CameraCharacteristics.SCALER_STREAM_CONFIGURATION_MAP);
            if (map == null) return null;
            Range<Integer>[] ranges = map.getHighSpeedVideoFpsRangesFor(size);
            if (ranges == null || ranges.length == 0) return null;

            // Constrained high-speed recording is kept on a fixed high-speed range. Variable
            // ranges such as [60,120] are intended for preview-oriented use and proved unstable
            // on the Samsung recording path used by this source. Prefer the already validated
            // fixed 120 fps capture and let RootEncoder's GL stage deliver 60 fps downstream.
            Range<Integer> fixed120 = null;
            Range<Integer> bestFixed = null;
            Range<Integer> bestAny = null;
            for (Range<Integer> range : ranges) {
                if (range == null || range.getUpper() < 120) continue;
                if (range.getLower() == 120 && range.getUpper() == 120) fixed120 = range;
                if (range.getLower().equals(range.getUpper())) {
                    if (bestFixed == null || range.getUpper() < bestFixed.getUpper()) bestFixed = range;
                }
                if (bestAny == null || range.getUpper() < bestAny.getUpper()) bestAny = range;
            }
            return fixed120 != null ? fixed120 : (bestFixed != null ? bestFixed : bestAny);
        } catch (Throwable ignored) {
            return null;
        }
    }

    private synchronized void closeCameraObjects(boolean stopThread) {
        try {
            if (nativeSession != null) {
                try { nativeSession.stopRepeating(); } catch (Exception ignored) { }
                try { nativeSession.abortCaptures(); } catch (Exception ignored) { }
                nativeSession.close();
            }
        } catch (Exception ignored) { }
        nativeSession = null;
        samsungNative60Active = false;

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

        if (stopThread) {
            try { if (cameraSurface != null) cameraSurface.release(); } catch (Exception ignored) { }
            cameraSurface = null;
            if (cameraThread != null) {
                cameraThread.quitSafely();
                cameraThread = null;
                cameraHandler = null;
            }
        }
    }

    private static String safeMessage(Throwable t) {
        String message = t.getMessage();
        return message == null || message.trim().isEmpty() ? t.getClass().getSimpleName() : message;
    }
}
