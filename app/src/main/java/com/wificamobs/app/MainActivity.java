package com.wificamobs.app;

import android.Manifest;
import android.app.Activity;
import android.content.ClipData;
import android.content.ClipboardManager;
import android.content.Context;
import android.content.BroadcastReceiver;
import android.content.Intent;
import android.content.IntentFilter;
import android.content.pm.PackageManager;
import android.content.res.Configuration;
import android.hardware.camera2.CameraCharacteristics;
import android.hardware.camera2.CameraManager;
import android.hardware.camera2.CameraMetadata;
import android.hardware.camera2.params.StreamConfigurationMap;
import android.media.MediaRecorder;
import android.media.AudioDeviceCallback;
import android.media.AudioDeviceInfo;
import android.media.AudioManager;
import android.os.Build;
import android.os.BatteryManager;
import android.graphics.SurfaceTexture;
import android.os.Bundle;
import android.util.Range;
import android.util.Size;
import android.view.SurfaceHolder;
import android.view.WindowManager;
import android.view.MotionEvent;
import android.view.Gravity;
import android.view.View;
import android.widget.FrameLayout;
import android.widget.ScrollView;
import android.widget.AdapterView;
import android.widget.ArrayAdapter;
import android.widget.Button;
import android.widget.Spinner;
import android.widget.Switch;
import android.widget.TextView;
import android.widget.Toast;

import com.pedro.common.ConnectChecker;
import com.pedro.common.VideoCodec;
import com.pedro.encoder.input.video.CameraHelper;
import com.pedro.encoder.utils.gl.AspectRatioMode;
import com.pedro.encoder.input.sources.audio.MicrophoneSource;
import com.pedro.encoder.input.sources.audio.NoAudioSource;
import com.pedro.encoder.input.sources.video.Camera2Source;
import com.pedro.encoder.input.video.CameraOpenException;
import com.pedro.library.view.OpenGlView;
import com.pedro.rtspserver.RtspServerCamera2;
import com.pedro.rtspserver.RtspServerStream;
import com.pedro.rtspserver.server.ClientListener;
import com.pedro.rtspserver.server.ServerClient;

import java.net.Inet4Address;
import java.net.InetAddress;
import java.net.NetworkInterface;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.Collections;
import java.util.Comparator;
import java.util.Enumeration;
import java.util.HashSet;
import java.util.List;
import java.util.Locale;
import java.util.Set;

public class MainActivity extends Activity implements ConnectChecker, ClientListener, SurfaceHolder.Callback {

    private static final int REQUEST_PERMISSIONS = 1001;
    private static final int RTSP_PORT = 8554;
    private static final int[] BITRATE_MBPS = {2, 4, 6, 8, 12, 16, 20, 25, 30, 40, 50, 60};
    private static final int DEFAULT_BITRATE_INDEX = 6;

    private OpenGlView previewView;
    private FrameLayout rootLayout;
    private ScrollView controlsPanel;
    private Button controlsToggleButton;
    private TextView panelDragHandle;
    private Button themeToggleButton;
    private boolean controlsVisible = true;
    private boolean darkTheme = true;
    private TextView statusText;
    private TextView urlText;
    private TextView clientText;
    private TextView previewBadge;
    private TextView cameraDiagnosticsText;
    private TextView fpsDiagnosticsText;
    private View focusIndicator;
    private Spinner cameraSpinner;
    private Spinner resolutionSpinner;
    private Spinner fpsSpinner;
    private Spinner bitrateSpinner;
    private Switch micSwitch;
    private Switch dimScreenSwitch;
    private Button blackScreenButton;
    private View blackScreenOverlay;
    private volatile boolean blackScreenActive;
    private int savedSystemUiFlags;
    private int savedStatusBarColor;
    private int savedNavigationBarColor;
    private Switch fixed60Switch;
    private Switch manualExposureSwitch;
    private Switch adaptiveExposureSwitch;
    private Switch noPreviewSwitch;
    private Switch backgroundModeSwitch;
    private Switch usbControlSwitch;
    private boolean usbControlRegistered;
    private static final String USB_UPDATE_RESERVE = "com.wificamobs.app.USB_UPDATE_RESERVE";
    private static final String USB_UPDATE_RELEASE = "com.wificamobs.app.USB_UPDATE_RELEASE";
    private static final String UPDATE_KEY = "reservation";
    private android.content.SharedPreferences updatePrefs() {
        return getSharedPreferences("nikio_update_guard", MODE_PRIVATE);
    }
    private boolean updateReserved() {
        return UpdateReservation.active(BuildConfig.VERSION_CODE, updatePrefs().getString(UPDATE_KEY, null));
    }
    private static final String USB_START = "com.wificamobs.app.USB_START";
    private static final String USB_STOP = "com.wificamobs.app.USB_STOP";
    private static final String USB_STATUS = "com.wificamobs.app.USB_STATUS";
    private static final String USB_READ = "com.wificamobs.app.USB_READ";
    private static final String USB_CONFIG = "com.wificamobs.app.USB_CONFIG";
    private org.json.JSONObject lastSessionDiagnostic;
    private boolean remoteConfigApplying;
    private static final String USB_BLACK_ON = "com.wificamobs.app.USB_BLACK_ON";
    private static final String USB_BLACK_OFF = "com.wificamobs.app.USB_BLACK_OFF";
    private static final String USB_BLACK_AUTO = "com.wificamobs.app.USB_BLACK_AUTO";
    private final BroadcastReceiver usbControlReceiver = new BroadcastReceiver() {
        @Override public void onReceive(Context context, Intent intent) {
            if (activityDestroyed || usbControlSwitch == null || !usbControlSwitch.isChecked()) {
                setResultCode(12); return;
            }
            String action = intent.getAction();
            if (USB_UPDATE_RESERVE.equals(action) || USB_UPDATE_RELEASE.equals(action)) {
                String token = intent.getStringExtra("token");
                String stored = updatePrefs().getString(UPDATE_KEY, null);
                boolean reserve = USB_UPDATE_RESERVE.equals(action);
                boolean busy = isStreamingNow() || foregroundPending || highSpeedProbeRunning
                        || highSpeedStream != null || foregroundToken != null || remoteConfigApplying;
                if (reserve) {
                    if (!UpdateReservation.canReserve(BuildConfig.VERSION_CODE, stored, token, busy)
                            || !updatePrefs().edit().putString(UPDATE_KEY, UpdateReservation.value(BuildConfig.VERSION_CODE, token)).commit()) {
                        setResultCode(42); return;
                    }
                    status(getString(R.string.ui_update_reserved));
                } else {
                    if (!UpdateReservation.canRelease(BuildConfig.VERSION_CODE, stored, token)
                            || !updatePrefs().edit().remove(UPDATE_KEY).commit()) {
                        setResultCode(42); return;
                    }
                    status(getString(R.string.ui_reservation_released));
                }
                setResultData("NIKIO_UPDATE:" + token);
                setResultCode(reserve ? 40 : 41);
                return;
            }
            if (USB_BLACK_ON.equals(action) || USB_BLACK_OFF.equals(action) || USB_BLACK_AUTO.equals(action)) {
                if (!activityResumed || foregroundPending || highSpeedProbeRunning) { setResultCode(14); return; }
                if (USB_BLACK_ON.equals(action) || USB_BLACK_AUTO.equals(action)) {
                    if (USB_BLACK_AUTO.equals(action) && (!isStreamingNow() || thermalStopped || readThermalLevel() >= 4)) { setResultCode(14); return; }
                    android.app.KeyguardManager lock = (android.app.KeyguardManager) getSystemService(KEYGUARD_SERVICE);
                    android.os.PowerManager power = (android.os.PowerManager) getSystemService(POWER_SERVICE);
                    if (lock == null || lock.isKeyguardLocked() || power == null || !power.isInteractive()) { setResultCode(13); return; }
                    enterBlackScreen();
                    setResultCode(blackScreenActive ? 27 : 14);
                } else { exitBlackScreen(true); setResultCode(28); }
                return;
            }
            if (USB_READ.equals(action) || USB_CONFIG.equals(action)) {
                try {
                    if (USB_CONFIG.equals(action)) {
                        int result = applyRemoteConfig(intent.getStringExtra("config"));
                        setResultCode(result);
                    } else {
                        setResultData("NIKIO:" + android.util.Base64.encodeToString(remoteSnapshot().toString().getBytes(java.nio.charset.StandardCharsets.UTF_8), android.util.Base64.URL_SAFE | android.util.Base64.NO_WRAP | android.util.Base64.NO_PADDING));
                        setResultCode(19);
                    }
                } catch (Exception e) { setResultCode(23); }
                return;
            }
            if (USB_STATUS.equals(action)) {
                setResultCode(foregroundPending ? 17 : isStreamingNow() ? (encoderFpsFresh() && measuredFps > 0 ? 16 : 17) : 18);
                return;
            }
            if (USB_STOP.equals(action)) {
                if (foregroundPending) stopBackgroundSupport();
                if (isStreamingNow() || highSpeedStream != null) stopStreaming();
                setResultCode(11); return;
            }
            if (!USB_START.equals(action)) return;
            if (isStreamingNow() || foregroundPending) { setResultCode(10); return; }
            android.app.KeyguardManager lock = (android.app.KeyguardManager) getSystemService(KEYGUARD_SERVICE);
            android.os.PowerManager power = (android.os.PowerManager) getSystemService(POWER_SERVICE);
            if (!activityResumed || lock == null || lock.isKeyguardLocked() || power == null || !power.isInteractive()) {
                setResultCode(13); return;
            }
            if (!cameraReady || highSpeedProbeRunning || !hasCameraPermission()) {
                setResultCode(14); return;
            }
            if (backgroundModeSwitch.isChecked() && !StreamForegroundService.notificationsAvailable(MainActivity.this)) {
                setResultCode(15); return;
            }
            startStreaming();
            setResultCode(isStreamingNow() || foregroundPending ? 10 : 14);
        }
    };
    private Switch thermalProtectionSwitch;
    private final android.os.Handler thermalHandler = new android.os.Handler(android.os.Looper.getMainLooper());
    private ThermalPolicy thermalPolicy;
    private CongestionPolicy congestionPolicy;
    private Switch autoBitrateSwitch;
    private int networkTargetMbps;
    private String networkProbe = "inactive";
    private Spinner focusDistanceSpinner;
    private View advancedPanel;
    private Button advancedButton;
    private static final float[] FOCUS_DIOPTERS = {-1f, 0f, 0.5f, 1f, 2f, 4f, 8f};
    private boolean thermalStopped;
    private int requestedBitrateMbps;
    private int thermalLevel = -1;
    private String thermalAction = "";
    private PowerPolicy powerPolicy;
    private long powerSampleAt = -1;
    private String powerAction = "";
    private final Runnable thermalTick = new Runnable() {
        @Override public void run() {
            if (!isStreamingNow() || (thermalPolicy == null && congestionPolicy == null)) return;
            long now = android.os.SystemClock.elapsedRealtime();
            thermalLevel = readThermalLevel();
            networkTargetMbps = requestedBitrateMbps;
            networkProbe = "inactive";
            if (congestionPolicy != null && highSpeedStream != null
                    && !(thermalPolicy != null && thermalLevel >= 4)) {
                Boolean connected = null;
                Boolean busy = null;
                try {
                    int count = highSpeedStream.getStreamClient().getNumClients();
                    if (count >= 0) connected = count > 0;
                    if (Boolean.TRUE.equals(connected)) busy = highSpeedStream.getStreamClient().hasCongestion(50f);
                } catch (Exception ignored) { }
                networkProbe = connected == null ? "unknown" : !connected ? "idle"
                        : busy == null ? "unknown" : busy ? "busy" : "clear";
                networkTargetMbps = congestionPolicy.sampleAt(now, requestedBitrateMbps, connected, busy);
            }
            int target = thermalPolicy == null ? networkTargetMbps : thermalPolicy.sampleAt(now, thermalLevel, networkTargetMbps);
            if (target == 0) {
                thermalStopped = true;
                exitBlackScreen(false);
                stopStreaming();
                status(getString(R.string.ui_critical_temp));
                return;
            }
            thermalAction = target < networkTargetMbps ? "Ochrona: ograniczony bitrate" : "";
            if (powerPolicy != null) {
                if (powerSampleAt < 0 || now < powerSampleAt || now - powerSampleAt >= 15000L) {
                    powerSampleAt = now;
                    samplePowerPolicy(now, target);
                }
                target = powerPolicy.cap(target);
                powerAction = powerPolicy.limited() ? "Zasilanie: utrzymujący się deficyt energii" : "";
            }
            if (target != activeBitrateMbps) {
                try {
                    applyEncoderBitrate(target);
                } catch (Exception e) {
                    thermalAction = "Nie udało się zmienić bitrate";
                }
            }
            if (activityResumed && !blackScreenActive) updateFpsDiagnostics();
            thermalHandler.postDelayed(this, 5000L);
        }
    };
    private volatile boolean activityResumed = false;
    private boolean activityDestroyed;
    private long streamGeneration;
    private boolean keyframeRecoveryRequested;
    private int probeGeneration;
    private final android.os.Handler sessionHandler = new android.os.Handler(android.os.Looper.getMainLooper());
    private final Runnable sessionHealthTick = new Runnable() {
        @Override public void run() {
            if (activityDestroyed || highSpeedStream == null || !usingStreamBase) return;
            if (!isStreamingNow()) {
                exitBlackScreen(false);
                stopStreaming();
                status(getString(R.string.ui_unexpected_end));
                return;
            }
            if (highSpeedSource != null && !highSpeedSource.isRunning()
                    && highSpeedSource.getLastError() != null) {
                String reason = highSpeedSource.getLastError();
                exitBlackScreen(false);
                stopStreaming();
                status(getString(R.string.ui_camera_error) + reason);
                return;
            }
            if (foregroundToken != null && !StreamForegroundService.notificationsAvailable(MainActivity.this)) {
                exitBlackScreen(false);
                stopStreaming();
                status(getString(R.string.ui_notification_off));
                return;
            }
            long now = android.os.SystemClock.elapsedRealtime();
            long age = now - (measuredFpsAt > 0 ? measuredFpsAt : streamStartedAt);
            if (age >= 6000L && !keyframeRecoveryRequested && currentClientCount() > 0) {
                keyframeRecoveryRequested = true;
                try { highSpeedStream.requestKeyframe(); } catch (Exception ignored) { }
            }
            if (activityResumed && !blackScreenActive) {
                updateFpsDiagnostics();
                updateMinimalPreviewBadge();
            }
            sessionHandler.postDelayed(this, 2000L);
        }
    };

    private void sessionUi(long generation, Runnable action) {
        // Never tear down a partially initialized stream from a synchronous callback.
        sessionHandler.post(() -> {
            if (!activityDestroyed && generation == streamGeneration && highSpeedStream != null) action.run();
        });
    }

    private ConnectChecker sessionChecker(long generation) {
        return new ConnectChecker() {
            @Override public void onConnectionStarted(String url) { sessionUi(generation, () -> MainActivity.this.onConnectionStarted(url)); }
            @Override public void onConnectionSuccess() { sessionUi(generation, MainActivity.this::onConnectionSuccess); }
            @Override public void onConnectionFailed(String reason) { sessionUi(generation, () -> MainActivity.this.onConnectionFailed(reason)); }
            @Override public void onDisconnect() { sessionUi(generation, MainActivity.this::onDisconnect); }
            @Override public void onAuthError() { sessionUi(generation, MainActivity.this::onAuthError); }
            @Override public void onAuthSuccess() { sessionUi(generation, MainActivity.this::onAuthSuccess); }
            // Encoder FPS and the health tick already refresh the badge.
            @Override public void onNewBitrate(long bitrate) { }
        };
    }

    private ClientListener sessionClientListener(long generation) {
        return new ClientListener() {
            private final BitrateUiGate bitrateUi = new BitrateUiGate();
            private final Runnable renderBitrate = () -> {
                long latest = bitrateUi.take();
                if (!activityDestroyed && generation == streamGeneration && highSpeedStream != null) {
                    MainActivity.this.onClientNewBitrate(latest, null);
                }
            };
            @Override public void onClientConnected(ServerClient client) { sessionUi(generation, () -> MainActivity.this.onClientConnected(client)); }
            @Override public void onClientDisconnected(ServerClient client) { sessionUi(generation, () -> MainActivity.this.onClientDisconnected(client)); }
            @Override public void onClientNewBitrate(long bitrate, ServerClient client) {
                if (!activityResumed || blackScreenActive) return;
                if (bitrateUi.offer(android.os.SystemClock.elapsedRealtime(), bitrate)
                        && !sessionHandler.post(renderBitrate)) bitrateUi.take();
            }
        };
    }

    private void scheduleKeyframe(String cameraId) {
        final long generation = streamGeneration;
        sessionHandler.postDelayed(() -> {
            if (!activityDestroyed && generation == streamGeneration && cameraId.equals(selectedCameraId)
                    && highSpeedStream != null && highSpeedStream.isStreaming()) {
                try { highSpeedStream.requestKeyframe(); } catch (Exception ignored) { }
            }
        }, 450L);
    }
    private String foregroundToken;
    private boolean foregroundPending;
    private boolean foregroundReceiverRegistered;
    private boolean foregroundMicRequested;
    private static final int REQUEST_NOTIFICATION = 1002;
    private final android.os.Handler foregroundHandler = new android.os.Handler(android.os.Looper.getMainLooper());
    private final BroadcastReceiver foregroundReceiver = new BroadcastReceiver() {
        @Override public void onReceive(Context context, Intent intent) {
            String token = intent.getStringExtra(StreamForegroundService.EXTRA_TOKEN);
            if (foregroundToken == null || !foregroundToken.equals(token)) return;
            if (StreamForegroundService.ACTION_READY.equals(intent.getAction())) {
                if (!foregroundPending) return;
                foregroundHandler.removeCallbacksAndMessages(null);
                foregroundPending = false;
                streamButton.setText(getString(R.string.ui_start));
                highSpeedTestButton.setEnabled(cameraReady && !highSpeedProbeRunning);
                if (!activityResumed || foregroundMicRequested != (micSwitch.isChecked() && hasAudioPermission())) {
                    stopBackgroundSupport();
                    streamButton.setEnabled(cameraReady);
                    status(getString(R.string.ui_restart_visible));
                    return;
                }
                streamButton.setEnabled(cameraReady);
                startStreamingInternal();
                if (!isStreamingNow()) stopBackgroundSupport();
            } else if (StreamForegroundService.ACTION_ENDED.equals(intent.getAction())) {
                boolean pending = foregroundPending;
                stopBackgroundSupport();
                if (isStreamingNow() || highSpeedStream != null) stopStreaming();
                if (pending) streamButton.setEnabled(cameraReady);
                status(getString(R.string.ui_background_ended) + (intent.hasExtra(StreamForegroundService.EXTRA_ERROR) ? " " + intent.getStringExtra(StreamForegroundService.EXTRA_ERROR) : ""));
            }
        }
    };
    private Spinner isoSpinner;
    private Spinner exposureSpinner;
    private Spinner evSpinner;
    private Spinner profileSpinner;
    private Button applyProfileButton;
    private Button diagnosticButton;
    private long streamStartedAt;
    private long measuredFpsAt;
    private long lastClientUiAt;
    private int sessionMinFps = Integer.MAX_VALUE;
    private int sessionMaxFps;
    private long sessionFpsSamples;
    private long sessionFpsSum;
    private Spinner whiteBalanceSpinner;
    private Spinner zoomSpinner;
    private Switch stabilizationSwitch;
    private static final int[] WB_MODES = {-1, CameraMetadata.CONTROL_AWB_MODE_DAYLIGHT, CameraMetadata.CONTROL_AWB_MODE_CLOUDY_DAYLIGHT, CameraMetadata.CONTROL_AWB_MODE_INCANDESCENT, CameraMetadata.CONTROL_AWB_MODE_FLUORESCENT};
    private static final float[] ZOOM_VALUES = {1f, 1.5f, 2f, 3f};
    private Spinner codecSpinner;
    private static final int[] ISO_VALUES = {100, 200, 400, 800, 1600, 3200};
    private static final long[] EXPOSURE_NS = {4_000_000L, 8_000_000L, 10_000_000L, 12_500_000L, 15_000_000L};
    private Spinner micDeviceSpinner;
    private TextView micDeviceStatusText;
    private Button streamButton;
    private Button copyButton;
    private Button highSpeedTestButton;

    // Camera2Base remains only for discovery and the idle preview. Active RTSP sessions use
    // StreamBase so rotation updates camera orientation, portrait state and preview size together.
    private RtspServerCamera2 rtspCamera;
    private RtspServerStream highSpeedStream; // active StreamBase RTSP server (30 or 60)
    private HighSpeedCamera2Source highSpeedSource;
    private Camera2Source normalStreamSource;
    private MicrophoneSource highSpeedMicSource; // shared StreamBase microphone source
    private boolean usingStreamBase = false;
    private boolean usingHighSpeedStream = false;
    private final List<CameraOption> cameraOptions = new ArrayList<>();
    private final List<ResolutionOption> resolutionOptions = new ArrayList<>();
    private final List<Integer> fpsOptions = new ArrayList<>();
    private final List<AudioInputOption> audioInputOptions = new ArrayList<>();
    private AudioManager audioManager;
    private boolean ignoreMicDeviceSelection = false;
    private AudioDeviceCallback audioDeviceCallback;

    private boolean cameraReady = false;
    private boolean ignoreCameraSelection = false;
    private boolean ignoreResolutionSelection = false;
    private boolean ignoreFpsSelection = false;
    private boolean audioWasPrepared = false;
    private boolean ignoreMicToggle = false;
    private int activeBitrateMbps = 0;
    private String selectedCameraId = null;
    private String desiredResolution = "1920×1080";
    private int desiredFps = 60;
    private boolean desiredResolutionAvailable;
    private boolean desired60Available;
    private String desiredCameraId;
    private String desiredAudioKey = "auto";
    private boolean desiredCameraAvailable = true;
    private android.content.SharedPreferences streamPrefs;
    private boolean settingsReady;
    private ResolutionOption activeResolution = null;
    private int activeFps = 0;
    private int preparedFps = 0;
    private int measuredFps = 0;
    private double measuredFpsAverage = 0.0;
    private final FpsWindow recentFpsSamples = new FpsWindow();
    private HighSpeedProbe highSpeedProbe = null;
    private boolean highSpeedProbeRunning = false;
    private Runnable focusLongPressRunnable = null;
    private boolean focusLongPressTriggered = false;
    private float focusDownX = 0f;
    private float focusDownY = 0f;
    private float panelDragStartY = 0f;
    private float panelDragStartX = 0f;
    private boolean panelDragHorizontal = false;
    private boolean panelDragging = false;
    private long lastBackAtMs = 0L;
    private int lastRootLayoutWidth = -1;
    private int lastRootLayoutHeight = -1;
    private int panelReflowToken = 0;

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        darkTheme = getSharedPreferences("wifi_cam_obs_prefs", MODE_PRIVATE).getBoolean("dark_theme", true);
        setTheme(darkTheme ? R.style.AppTheme_Dark : R.style.AppTheme_Light);
        super.onCreate(savedInstanceState);
        getWindow().addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
        setContentView(R.layout.activity_main);

        bindViews();
        findViewById(R.id.creatorLinksButton).setOnClickListener(v -> showCreatorLinks());
        IntentFilter foregroundFilter = new IntentFilter(StreamForegroundService.ACTION_READY);
        foregroundFilter.addAction(StreamForegroundService.ACTION_ENDED);
        if (Build.VERSION.SDK_INT >= 33) registerReceiver(foregroundReceiver, foregroundFilter, Context.RECEIVER_NOT_EXPORTED);
        else registerReceiver(foregroundReceiver, foregroundFilter);
        foregroundReceiverRegistered = true;
        // Only ADB shell / privileged senders holding DUMP may issue these commands.
        IntentFilter usbFilter = new IntentFilter(USB_START);
        usbFilter.addAction(USB_UPDATE_RESERVE);
        usbFilter.addAction(USB_UPDATE_RELEASE);
        usbFilter.addAction(USB_STOP);
        usbFilter.addAction(USB_STATUS);
        usbFilter.addAction(USB_READ);
        usbFilter.addAction(USB_CONFIG);
        usbFilter.addAction(USB_BLACK_ON);
        usbFilter.addAction(USB_BLACK_OFF);
        usbFilter.addAction(USB_BLACK_AUTO);
        if (Build.VERSION.SDK_INT >= 33) {
            registerReceiver(usbControlReceiver, usbFilter, android.Manifest.permission.DUMP, null, Context.RECEIVER_EXPORTED);
        } else {
            registerReceiver(usbControlReceiver, usbFilter, android.Manifest.permission.DUMP, null);
        }
        usbControlRegistered = true;
        // Samsung-like behavior: preserve camera aspect ratio across rotation.
        // The encoded canvas stays fixed; rotated content is letterboxed instead of stretched.
        try { previewView.setAspectRatioMode(AspectRatioMode.Adjust); } catch (Exception ignored) { }
        setupStaticSpinners();
        setupUiActions();
        setupPreferencePersistence();
        setupResponsivePanelLayout();
        rootLayout.post(this::updatePanelLayout);

        previewView.getHolder().addCallback(this);
        requestNeededPermissions();
    }

    private void bindViews() {
        previewView = findViewById(R.id.previewView);
        rootLayout = findViewById(R.id.rootLayout);
        controlsPanel = findViewById(R.id.controlsPanel);
        controlsToggleButton = findViewById(R.id.controlsToggleButton);
        panelDragHandle = findViewById(R.id.panelDragHandle);
        themeToggleButton = findViewById(R.id.themeToggleButton);
        statusText = findViewById(R.id.statusText);
        urlText = findViewById(R.id.urlText);
        clientText = findViewById(R.id.clientText);
        previewBadge = findViewById(R.id.previewBadge);
        cameraDiagnosticsText = findViewById(R.id.cameraDiagnosticsText);
        fpsDiagnosticsText = findViewById(R.id.fpsDiagnosticsText);
        focusIndicator = findViewById(R.id.focusIndicator);
        cameraSpinner = findViewById(R.id.cameraSpinner);
        resolutionSpinner = findViewById(R.id.resolutionSpinner);
        fpsSpinner = findViewById(R.id.fpsSpinner);
        bitrateSpinner = findViewById(R.id.bitrateSpinner);
        micSwitch = findViewById(R.id.micSwitch);
        dimScreenSwitch = findViewById(R.id.dimScreenSwitch);
        blackScreenButton = findViewById(R.id.blackScreenButton);
        blackScreenOverlay = findViewById(R.id.blackScreenOverlay);
        fixed60Switch = findViewById(R.id.fixed60Switch);
        manualExposureSwitch = findViewById(R.id.manualExposureSwitch);
        adaptiveExposureSwitch = findViewById(R.id.adaptiveExposureSwitch);
        noPreviewSwitch = findViewById(R.id.noPreviewSwitch);
        backgroundModeSwitch = findViewById(R.id.backgroundModeSwitch);
        usbControlSwitch = findViewById(R.id.usbControlSwitch);
        thermalProtectionSwitch = findViewById(R.id.thermalProtectionSwitch);
        autoBitrateSwitch = findViewById(R.id.autoBitrateSwitch);
        focusDistanceSpinner = findViewById(R.id.focusDistanceSpinner);
        advancedPanel = findViewById(R.id.advancedPanel);
        advancedButton = findViewById(R.id.advancedButton);
        isoSpinner = findViewById(R.id.isoSpinner);
        exposureSpinner = findViewById(R.id.exposureSpinner);
        evSpinner = findViewById(R.id.evSpinner);
        profileSpinner = findViewById(R.id.profileSpinner);
        applyProfileButton = findViewById(R.id.applyProfileButton);
        diagnosticButton = findViewById(R.id.diagnosticButton);
        whiteBalanceSpinner = findViewById(R.id.whiteBalanceSpinner);
        zoomSpinner = findViewById(R.id.zoomSpinner);
        stabilizationSwitch = findViewById(R.id.stabilizationSwitch);
        codecSpinner = findViewById(R.id.codecSpinner);
        micDeviceSpinner = findViewById(R.id.micDeviceSpinner);
        micDeviceStatusText = findViewById(R.id.micDeviceStatusText);
        streamButton = findViewById(R.id.streamButton);
        copyButton = findViewById(R.id.copyButton);
        highSpeedTestButton = findViewById(R.id.highSpeedTestButton);
    }

    private void setupStaticSpinners() {
        setSpinnerStrings(fpsSpinner, new String[]{"30"});
        setSpinnerStrings(profileSpinner, new String[]{getString(R.string.ui_profile_eco), getString(R.string.ui_profile_balanced), getString(R.string.ui_profile_quality)});
        profileSpinner.setSelection(1);
        applyProfileButton.setOnClickListener(v -> applyQualityProfile());
        diagnosticButton.setOnClickListener(v -> copyDiagnostics());
        String[] bitrateLabels = new String[BITRATE_MBPS.length];
        for (int i = 0; i < BITRATE_MBPS.length; i++) {
            bitrateLabels[i] = BITRATE_MBPS[i] + " Mbps";
        }
        setSpinnerStrings(bitrateSpinner, bitrateLabels);
        android.content.SharedPreferences prefs = getSharedPreferences("nikio_stream", MODE_PRIVATE);
        streamPrefs = prefs;
        profileSpinner.setSelection(Math.max(0, Math.min(2, prefs.getInt("profile_index", 1))));
        desiredResolution = SelectionPolicy.resolutionKey(prefs.getString("resolution", "1920×1080"));
        desiredFps = SelectionPolicy.fps(prefs.getInt("fps", 60));
        desiredCameraId = prefs.getString("camera", null);
        desiredAudioKey = prefs.getString("audio_input_key", "auto");
        int savedBitrate = prefs.getInt("bitrate", 20);
        autoBitrateSwitch.setChecked(prefs.getBoolean("auto_bitrate", false));
        setSpinnerStrings(focusDistanceSpinner, new String[]{getString(R.string.ui_focus_auto), getString(R.string.ui_focus_infinity), "2 m", "1 m", "50 cm", "25 cm", "12,5 cm"});
        focusDistanceSpinner.setSelection(Math.max(0, Math.min(FOCUS_DIOPTERS.length - 1, prefs.getInt("focus_index", 0))));
        advancedButton.setOnClickListener(v -> {
            boolean show = advancedPanel.getVisibility() != View.VISIBLE;
            advancedPanel.setVisibility(show ? View.VISIBLE : View.GONE);
            advancedButton.setText(show ? getString(R.string.ui_advanced_hide) : getString(R.string.ui_advanced_show));
        });
        int bitrateIndex = DEFAULT_BITRATE_INDEX;
        for (int i = 0; i < BITRATE_MBPS.length; i++) if (BITRATE_MBPS[i] == savedBitrate) bitrateIndex = i;
        bitrateSpinner.setSelection(bitrateIndex);
        setSpinnerStrings(isoSpinner, new String[]{"ISO 100", "ISO 200", "ISO 400", "ISO 800", "ISO 1600", "ISO 3200"});
        setSpinnerStrings(exposureSpinner, new String[]{"4 ms", "8 ms", "10 ms", "12,5 ms", "15 ms"});
        setSpinnerStrings(codecSpinner, new String[]{getString(R.string.ui_codec_h264), getString(R.string.ui_codec_hevc)});
        setSpinnerStrings(evSpinner, new String[]{"EV -2", "EV -1", "EV 0", "EV +1", "EV +2"});
        setSpinnerStrings(whiteBalanceSpinner, new String[]{getString(R.string.ui_wb_auto), getString(R.string.ui_wb_day), getString(R.string.ui_wb_cloud), getString(R.string.ui_wb_incandescent), getString(R.string.ui_wb_fluorescent)});
        setSpinnerStrings(zoomSpinner, new String[]{"1×", "1,5×", "2×", "3×"});
        whiteBalanceSpinner.setSelection(Math.max(0, Math.min(WB_MODES.length - 1, prefs.getInt("wb_index", 0))));
        zoomSpinner.setSelection(Math.max(0, Math.min(ZOOM_VALUES.length - 1, prefs.getInt("zoom_index", 0))));
        stabilizationSwitch.setChecked(prefs.getBoolean("eis", false));
        evSpinner.setSelection(Math.max(0, Math.min(4, prefs.getInt("ev", 0) + 2)));
        isoSpinner.setSelection(Math.max(0, Math.min(ISO_VALUES.length - 1, prefs.getInt("iso_index", 3))));
        exposureSpinner.setSelection(Math.max(0, Math.min(EXPOSURE_NS.length - 1, prefs.getInt("exposure_index", 4))));
        codecSpinner.setSelection(prefs.getBoolean("hevc", false) ? 1 : 0);
        fixed60Switch.setChecked(prefs.getBoolean("fixed60", false));
        manualExposureSwitch.setChecked(prefs.getBoolean("manual", false));
        adaptiveExposureSwitch.setChecked(prefs.getBoolean("adaptive_ev", false));
        noPreviewSwitch.setChecked(prefs.getBoolean("no_preview", false));
        backgroundModeSwitch.setChecked(prefs.getBoolean("background", false));
        usbControlSwitch.setChecked(prefs.getBoolean("usb_control", false));
        usbControlSwitch.setOnCheckedChangeListener((button, checked) -> {
            prefs.edit().putBoolean("usb_control", checked).apply();
            status(checked ? getString(R.string.ui_usb_enabled) : getString(R.string.ui_usb_disabled));
        });
        thermalProtectionSwitch.setChecked(prefs.getBoolean("thermal_protection", true));
        thermalProtectionSwitch.setEnabled(Build.VERSION.SDK_INT >= 29);
        micSwitch.setChecked(prefs.getBoolean("mic", false));
        dimScreenSwitch.setChecked(prefs.getBoolean("dim_screen", false));
        dimScreenSwitch.setEnabled(true);
        updateExposureControls(false);
    }

    private void persistSelection(String key, int value) {
        if (settingsReady) streamPrefs.edit().putInt(key, value).apply();
    }

    private void persistSwitch(String key, boolean value) {
        if (settingsReady) streamPrefs.edit().putBoolean(key, value).apply();
    }

    private void persistResolution(String key) {
        desiredResolution = SelectionPolicy.resolutionKey(key);
        if (settingsReady) streamPrefs.edit().putString("resolution", desiredResolution).apply();
    }

    private void persistFps(int fps) {
        desiredFps = SelectionPolicy.fps(fps);
        persistSelection("fps", desiredFps);
    }

    private void bindSavedSpinner(Spinner spinner, String key, int offset, boolean boolValue) {
        spinner.setOnItemSelectedListener(new AdapterView.OnItemSelectedListener() {
            @Override public void onItemSelected(AdapterView<?> parent, View view, int position, long id) {
                if (!SelectionPolicy.currentEvent(position, spinner.getSelectedItemPosition(), spinner.getCount())) return;
                if (boolValue) persistSwitch(key, position != 0);
                else persistSelection(key, position + offset);
            }
            @Override public void onNothingSelected(AdapterView<?> parent) { }
        });
    }

    private void setupPreferencePersistence() {
        // Android's positional view-state restore can conflict with stable persisted keys.
        for (View v : new View[]{cameraSpinner, resolutionSpinner, fpsSpinner, bitrateSpinner, micDeviceSpinner,
                isoSpinner, exposureSpinner, codecSpinner, evSpinner, whiteBalanceSpinner, zoomSpinner, focusDistanceSpinner,
                profileSpinner, fixed60Switch, manualExposureSwitch, adaptiveExposureSwitch, noPreviewSwitch,
                backgroundModeSwitch, thermalProtectionSwitch, autoBitrateSwitch, stabilizationSwitch, micSwitch,
                dimScreenSwitch, usbControlSwitch}) v.setSaveEnabled(false);
        bindSavedSpinner(profileSpinner, "profile_index", 0, false);
        bindSavedSpinner(isoSpinner, "iso_index", 0, false);
        bindSavedSpinner(exposureSpinner, "exposure_index", 0, false);
        bindSavedSpinner(codecSpinner, "hevc", 0, true);
        bindSavedSpinner(evSpinner, "ev", -2, false);
        bindSavedSpinner(whiteBalanceSpinner, "wb_index", 0, false);
        bindSavedSpinner(zoomSpinner, "zoom_index", 0, false);
        bindSavedSpinner(focusDistanceSpinner, "focus_index", 0, false);
        fixed60Switch.setOnCheckedChangeListener((b,c) -> persistSwitch("fixed60", c));
        adaptiveExposureSwitch.setOnCheckedChangeListener((b,c) -> persistSwitch("adaptive_ev", c));
        noPreviewSwitch.setOnCheckedChangeListener((b,c) -> persistSwitch("no_preview", c));
        backgroundModeSwitch.setOnCheckedChangeListener((b,c) -> persistSwitch("background", c));
        thermalProtectionSwitch.setOnCheckedChangeListener((b,c) -> persistSwitch("thermal_protection", c));
        autoBitrateSwitch.setOnCheckedChangeListener((b,c) -> persistSwitch("auto_bitrate", c));
        stabilizationSwitch.setOnCheckedChangeListener((b,c) -> persistSwitch("eis", c));
        settingsReady = true;
    }

    private void applyQualityProfile() {
        if (isStreamingNow() || foregroundPending || !cameraReady || resolutionOptions.isEmpty()) {
            status(getString(R.string.ui_stop_wait));
            return;
        }
        int profile = profileSpinner.getSelectedItemPosition();
        int width = profile == 0 ? 1280 : 1920;
        int height = profile == 0 ? 720 : 1080;
        int fps = profile == 0 ? 30 : 60;
        int bitrate = profile == 0 ? 8 : profile == 2 ? 30 : 20;
        int index = -1;
        for (int i = 0; i < resolutionOptions.size(); i++) {
            ResolutionOption r = resolutionOptions.get(i);
            if (r.width == width && r.height == height) { index = i; break; }
        }
        if (index < 0 || !cameraSupportsResolution(selectedCameraId, resolutionOptions.get(index))) {
            status(getString(R.string.ui_profile_resolution_missing));
            return;
        }
        if (fps == 60 && !cameraSupportsHighSpeed(selectedCameraId, resolutionOptions.get(index))) {
            status(getString(R.string.ui_profile_fps_missing));
            return;
        }
        persistResolution(resolutionOptions.get(index).toString());
        persistFps(fps);
        refreshResolutionOptions();
        refreshFpsOptions();
        for (int i = 0; i < BITRATE_MBPS.length; i++) {
            if (BITRATE_MBPS[i] == bitrate) { bitrateSpinner.setSelection(i); break; }
        }
        codecSpinner.setSelection(0);
        fixed60Switch.setChecked(false);
        manualExposureSwitch.setChecked(false);
        adaptiveExposureSwitch.setChecked(false);
        evSpinner.setSelection(2);
        zoomSpinner.setSelection(0);
        whiteBalanceSpinner.setSelection(0);
        stabilizationSwitch.setChecked(false);
        focusDistanceSpinner.setSelection(0);
        autoBitrateSwitch.setChecked(false);
        noPreviewSwitch.setChecked(profile == 0);
        // Persist the explicit preset as a single transaction even before Spinner callbacks arrive.
        streamPrefs.edit().putInt("bitrate", bitrate).putBoolean("hevc", false)
                .putBoolean("fixed60", false).putBoolean("manual", false).putBoolean("adaptive_ev", false)
                .putInt("ev", 0).putInt("zoom_index", 0).putInt("wb_index", 0).putBoolean("eis", false)
                .putInt("focus_index", 0).putBoolean("auto_bitrate", false).putBoolean("no_preview", profile == 0).apply();
        status(getString(R.string.ui_profile_applied_prefix) + width + "×" + height + " / " + fps + " FPS / " + bitrate + getString(R.string.ui_profile_applied_suffix));
        updateFpsDiagnostics();
    }

    private org.json.JSONObject remoteValues() throws org.json.JSONException {
        org.json.JSONObject c = new org.json.JSONObject();
        c.put("resolution", desiredResolution.replace('×', 'x'));
        c.put("fps", desiredFps);
        c.put("bitrate", bitrateMbpsForPosition(bitrateSpinner.getSelectedItemPosition()));
        c.put("iso_index", isoSpinner.getSelectedItemPosition());
        c.put("exposure_index", exposureSpinner.getSelectedItemPosition());
        c.put("ev", evSpinner.getSelectedItemPosition() - 2);
        c.put("wb_index", whiteBalanceSpinner.getSelectedItemPosition());
        c.put("zoom_index", zoomSpinner.getSelectedItemPosition());
        c.put("focus_index", focusDistanceSpinner.getSelectedItemPosition());
        c.put("hevc", codecSpinner.getSelectedItemPosition() == 1);
        c.put("fixed60", fixed60Switch.isChecked());
        c.put("manual", manualExposureSwitch.isChecked());
        c.put("adaptive_ev", adaptiveExposureSwitch.isChecked());
        c.put("auto_bitrate", autoBitrateSwitch.isChecked());
        c.put("eis", stabilizationSwitch.isChecked());
        c.put("no_preview", noPreviewSwitch.isChecked());
        c.put("mic", micSwitch.isChecked());
        c.put("dim_screen", dimScreenSwitch.isChecked());
        c.put("camera_id", desiredCameraId == null ? (selectedCameraId == null ? "" : selectedCameraId) : desiredCameraId);
        c.put("audio_input", audioToken(desiredAudioKey));
        c.put("background", backgroundModeSwitch.isChecked());
        return c;
    }

    private static String audioToken(String key) {
        return "auto".equals(key) ? "auto" : java.util.UUID.nameUUIDFromBytes(key.getBytes(java.nio.charset.StandardCharsets.UTF_8)).toString();
    }

    private org.json.JSONObject remoteSnapshot() throws org.json.JSONException {
        org.json.JSONObject out = new org.json.JSONObject();
        out.put("protocol", 2);
        out.put("config", remoteValues());
        org.json.JSONArray lenses = new org.json.JSONArray();
        for (CameraOption option : cameraOptions) {
            if (option == null || "Niedostępny".equals(option.facingName) || lenses.length() >= 32) continue;
            lenses.put(new org.json.JSONObject().put("value", option.id).put("label", option.facingName + " / ID " + option.id));
        }
        org.json.JSONArray inputs = new org.json.JSONArray();
        for (AudioInputOption option : audioInputOptions) {
            if (option.isUnavailable() || inputs.length() >= 32) continue;
            inputs.put(new org.json.JSONObject().put("value", audioToken(option.key)).put("label", option.isAutomatic() ? "Auto" : audioDeviceTypeName(option.device.getType()) + " #" + inputs.length()));
        }
        out.put("choices", new org.json.JSONObject().put("camera_id", lenses).put("audio_input", inputs));
        out.put("diagnostics", diagnosticSnapshot());
        if (lastSessionDiagnostic != null) out.put("last_session", lastSessionDiagnostic);
        return out;
    }

    // Only the existing opt-in, DUMP-protected receiver may reach this method.
    // The payload contains changed keys and their expected values, not arbitrary preferences.
    private int applyRemoteConfig(String encoded) throws Exception {
        if (updateReserved()) return 42;
        if (encoded == null || encoded.length() > 8192) return 23;
        if (!activityResumed || !cameraReady || foregroundPending || highSpeedProbeRunning) return 14;
        android.app.KeyguardManager lock = (android.app.KeyguardManager) getSystemService(KEYGUARD_SERVICE);
        android.os.PowerManager power = (android.os.PowerManager) getSystemService(POWER_SERVICE);
        if (lock == null || lock.isKeyguardLocked() || power == null || !power.isInteractive()) return 13;
        org.json.JSONObject payload = new org.json.JSONObject(new String(android.util.Base64.decode(encoded, android.util.Base64.URL_SAFE | android.util.Base64.NO_WRAP), java.nio.charset.StandardCharsets.UTF_8));
        org.json.JSONObject patch = payload.getJSONObject("patch");
        org.json.JSONObject expected = payload.getJSONObject("expected");
        org.json.JSONObject current = remoteValues();
        boolean automatic = payload.optBoolean("automatic", false);
        if (automatic) {
            int level = readThermalLevel();
            if (!isStreamingNow() || thermalStopped || !thermalProtectionSwitch.isChecked()
                    || level < 0 || level >= 3) return 14;
            boolean liveOnly = patch.length() == 1 && patch.has("bitrate") && !payload.optBoolean("restart", false);
            if (!liveOnly && !payload.optBoolean("restart", false)) return 14;
            java.util.Iterator<String> autoKeys = patch.keys();
            while (autoKeys.hasNext()) {
                String k = autoKeys.next();
                if (!("no_preview".equals(k) || "dim_screen".equals(k) || "bitrate".equals(k)
                        || "hevc".equals(k) || "adaptive_ev".equals(k))) return 23;
            }
        }
        if (patch.length() > current.length() || expected.length() != patch.length()) return 23;
        if (patch.length() == 0 && !payload.optBoolean("restart", false)) return 23;
        java.util.Iterator<String> keys = patch.keys();
        while (keys.hasNext()) {
            String key = keys.next();
            if (!current.has(key) || !current.get(key).equals(expected.get(key))) return 24;
            Object value = patch.get(key);
            if (current.get(key) instanceof Boolean) {
                if (!(value instanceof Boolean)) return 23;
            } else if ("camera_id".equals(key) || "audio_input".equals(key)) {
                if (!(value instanceof String) || ((String)value).length() > 128) return 23;
            } else if ("resolution".equals(key)) {
                if (!(value instanceof String) || !((String)value).matches("[1-9][0-9]{0,4}x[1-9][0-9]{0,4}")) return 23;
            } else {
                if (!(value instanceof Integer)) return 23;
                int n = (Integer)value;
                switch (key) {
                    case "fps": if (n != 30 && n != 60) return 23; break;
                    case "bitrate": boolean ok = false; for (int b : BITRATE_MBPS) if (b == n) ok = true; if (!ok) return 23; break;
                    case "iso_index": if (n < 0 || n > 5) return 23; break;
                    case "exposure_index": if (n < 0 || n > 4) return 23; break;
                    case "ev": if (n < -2 || n > 2) return 23; break;
                    case "wb_index": if (n < 0 || n > 4) return 23; break;
                    case "zoom_index": if (n < 0 || n > 3) return 23; break;
                    case "focus_index": if (n < 0 || n > 6) return 23; break;
                    default: return 23;
                }
            }
        }
        // Bitrate-only live write uses the same policy as the local spinner.
        if (isStreamingNow() && patch.length() == 1 && patch.has("bitrate")
                && !payload.optBoolean("restart", false)) {
            if (thermalProtectionSwitch.isChecked() && readThermalLevel() >= 4) return 14;
            int mbps = patch.getInt("bitrate");
            if (automatic && mbps >= current.getInt("bitrate")) return 23;
            for (int i = 0; i < BITRATE_MBPS.length; i++) if (BITRATE_MBPS[i] == mbps) bitrateSpinner.setSelection(i);
            persistSelection("bitrate", mbps);
            requestedBitrateMbps = mbps;
            try {
                if (thermalPolicy == null && congestionPolicy == null) {
                    applyEncoderBitrate(mbps);
                    networkTargetMbps = mbps;
                } else if (mbps < activeBitrateMbps) {
                    applyEncoderBitrate(mbps);
                }
            } catch (Exception e) {
                status(getString(R.string.ui_bitrate_rejected) + safeMessage(e));
                return 30;
            }
            return 31;
        }
        String wanted = patch.optString("resolution", current.getString("resolution"));
        String[] size = wanted.split("x");
        ResolutionOption resolution = new ResolutionOption(Integer.parseInt(size[0]), Integer.parseInt(size[1]));
        int fps = patch.optInt("fps", desiredFps);
        String lens = patch.optString("camera_id", current.getString("camera_id"));
        CameraOption target = findCameraOption(lens);
        if (target == null || "Niedostępny".equals(target.facingName) || (!patch.has("camera_id") && !desiredCameraAvailable) || !cameraSupportsResolution(lens, resolution)
                || (fps == 60 && !cameraSupportsHighSpeed(lens, resolution))) return 25;
        AudioInputOption audio = null;
        String audioWanted = patch.optString("audio_input", current.getString("audio_input"));
        for (AudioInputOption option : audioInputOptions) {
            if (!option.isUnavailable() && audioToken(option.key).equals(audioWanted)) { audio = option; break; }
        }
        if (patch.has("audio_input") && audio == null) return 25;
        if (patch.optBoolean("mic", micSwitch.isChecked()) && (!hasAudioPermission() || audio == null)) return 29;
        if (patch.optBoolean("background", backgroundModeSwitch.isChecked()) && !StreamForegroundService.notificationsAvailable(this)) return 15;
        if (isStreamingNow() && thermalProtectionSwitch.isChecked() && readThermalLevel() >= 4) return 14;
        boolean wasRunning = isStreamingNow();
        boolean restart = payload.optBoolean("restart", false);
        if (patch.length() == 0 && !wasRunning) return 22;
        if (wasRunning && !restart) return 22;
        remoteConfigApplying = true;
        try {
        if (wasRunning) stopStreaming();
        if (patch.has("camera_id") && !lens.equals(selectedCameraId)) {
            handleCameraSelection(target);
            if (!lens.equals(selectedCameraId)) return 25;
            revertCameraSpinner(lens);
        }
        if (patch.has("audio_input") && audio != null) {
            desiredAudioKey = audio.key;
            streamPrefs.edit().putString("audio_input_key", desiredAudioKey).apply();
            refreshAudioInputs();
        }
        if (patch.has("background")) { backgroundModeSwitch.setChecked(patch.getBoolean("background")); persistSwitch("background", patch.getBoolean("background")); }
        if (patch.has("resolution")) persistResolution(wanted);
        if (patch.has("fps")) persistFps(fps);
        refreshResolutionOptions();
        refreshFpsOptions();
        if (patch.has("bitrate")) {
            for (int i = 0; i < BITRATE_MBPS.length; i++) if (BITRATE_MBPS[i] == patch.getInt("bitrate")) bitrateSpinner.setSelection(i);
            persistSelection("bitrate", patch.getInt("bitrate"));
        }
        if (patch.has("hevc")) { codecSpinner.setSelection(patch.getBoolean("hevc") ? 1 : 0); persistSwitch("hevc", patch.getBoolean("hevc")); }
        if (patch.has("fixed60")) { fixed60Switch.setChecked(patch.getBoolean("fixed60")); persistSwitch("fixed60", patch.getBoolean("fixed60")); }
        if (patch.has("manual")) { manualExposureSwitch.setChecked(patch.getBoolean("manual")); persistSwitch("manual", patch.getBoolean("manual")); }
        if (patch.has("adaptive_ev")) { adaptiveExposureSwitch.setChecked(patch.getBoolean("adaptive_ev")); persistSwitch("adaptive_ev", patch.getBoolean("adaptive_ev")); }
        if (patch.has("auto_bitrate")) { autoBitrateSwitch.setChecked(patch.getBoolean("auto_bitrate")); persistSwitch("auto_bitrate", patch.getBoolean("auto_bitrate")); }
        if (patch.has("eis")) { stabilizationSwitch.setChecked(patch.getBoolean("eis")); persistSwitch("eis", patch.getBoolean("eis")); }
        if (patch.has("no_preview")) { noPreviewSwitch.setChecked(patch.getBoolean("no_preview")); persistSwitch("no_preview", patch.getBoolean("no_preview")); }
        if (patch.has("mic")) { micSwitch.setChecked(patch.getBoolean("mic")); persistSwitch("mic", patch.getBoolean("mic")); }
        if (patch.has("dim_screen")) { dimScreenSwitch.setChecked(patch.getBoolean("dim_screen")); persistSwitch("dim_screen", patch.getBoolean("dim_screen")); }
        if (patch.has("iso_index")) { isoSpinner.setSelection(patch.getInt("iso_index") - (0)); persistSelection("iso_index", patch.getInt("iso_index")); }
        if (patch.has("exposure_index")) { exposureSpinner.setSelection(patch.getInt("exposure_index") - (0)); persistSelection("exposure_index", patch.getInt("exposure_index")); }
        if (patch.has("ev")) { evSpinner.setSelection(patch.getInt("ev") - (-2)); persistSelection("ev", patch.getInt("ev")); }
        if (patch.has("wb_index")) { whiteBalanceSpinner.setSelection(patch.getInt("wb_index") - (0)); persistSelection("wb_index", patch.getInt("wb_index")); }
        if (patch.has("zoom_index")) { zoomSpinner.setSelection(patch.getInt("zoom_index") - (0)); persistSelection("zoom_index", patch.getInt("zoom_index")); }
        if (patch.has("focus_index")) { focusDistanceSpinner.setSelection(patch.getInt("focus_index") - (0)); persistSelection("focus_index", patch.getInt("focus_index")); }
        updateExposureControls(false);
        if (wasRunning && restart) {
            startStreaming();
            return isStreamingNow() || foregroundPending ? 21 : 26;
        }
        return 20;
        } finally {
            remoteConfigApplying = false;
            if (!isStreamingNow() && !foregroundPending) startPreviewSafely();
        }
    }

    private void showCreatorLinks() {
        String[] labels = {getString(R.string.ui_site), "TikTok: @nikio1337", "YouTube: @nikiogaming"};
        String[] urls = {"https://nikio.pl", "https://www.tiktok.com/@nikio1337", "https://www.youtube.com/@nikiogaming"};
        new android.app.AlertDialog.Builder(this)
                .setTitle("NikioCam • " + BuildConfig.VERSION_NAME)
                .setItems(labels, (dialog, which) -> {
                    try { startActivity(new Intent(Intent.ACTION_VIEW, android.net.Uri.parse(urls[which]))); }
                    catch (android.content.ActivityNotFoundException e) { toast(getString(R.string.ui_link_missing)); }
                })
                .setNegativeButton(getString(R.string.ui_close), null)
                .show();
    }

    private void samplePowerPolicy(long now, int target) {
        // Runtime protection needs only power source and net battery current.
        // Do not construct the full diagnostic JSON or read unused properties.
        int plugged = -1;
        double current = Double.NaN;
        try {
            Intent state = registerReceiver(null, new IntentFilter(Intent.ACTION_BATTERY_CHANGED));
            if (state != null) plugged = state.getIntExtra(BatteryManager.EXTRA_PLUGGED, -1);
            BatteryManager manager = (BatteryManager) getSystemService(BATTERY_SERVICE);
            if (manager != null && PowerPolicy.validPlugged(plugged) > 0) {
                current = PowerPolicy.currentMa(manager.getIntProperty(BatteryManager.BATTERY_PROPERTY_CURRENT_AVERAGE));
                if (!Double.isFinite(current)) {
                    current = PowerPolicy.currentMa(manager.getIntProperty(BatteryManager.BATTERY_PROPERTY_CURRENT_NOW));
                }
            }
        } catch (Exception ignored) {
            plugged = -1;
            current = Double.NaN;
        }
        powerPolicy.sampleAt(now, plugged, current, target);
    }

    private org.json.JSONObject batterySnapshot() throws org.json.JSONException {
        org.json.JSONObject b = new org.json.JSONObject();
        Intent state = registerReceiver(null, new IntentFilter(Intent.ACTION_BATTERY_CHANGED));
        if (state != null) {
            int level = state.getIntExtra(BatteryManager.EXTRA_LEVEL, -1);
            int scale = state.getIntExtra(BatteryManager.EXTRA_SCALE, -1);
            int temperature = state.getIntExtra(BatteryManager.EXTRA_TEMPERATURE, Integer.MIN_VALUE);
            int voltage = state.getIntExtra(BatteryManager.EXTRA_VOLTAGE, -1);
            b.put("percent", level >= 0 && scale > 0 && level <= scale ? Math.round(100.0 * level / scale) : org.json.JSONObject.NULL);
            b.put("temp_c", temperature != Integer.MIN_VALUE ? temperature / 10.0 : org.json.JSONObject.NULL);
            b.put("voltage_mv", voltage > 0 ? voltage : org.json.JSONObject.NULL);
            b.put("plugged", state.getIntExtra(BatteryManager.EXTRA_PLUGGED, -1));
            b.put("status", state.getIntExtra(BatteryManager.EXTRA_STATUS, BatteryManager.BATTERY_STATUS_UNKNOWN));
            b.put("health", state.getIntExtra(BatteryManager.EXTRA_HEALTH, BatteryManager.BATTERY_HEALTH_UNKNOWN));
        }
        BatteryManager manager = (BatteryManager) getSystemService(BATTERY_SERVICE);
        if (manager != null) {
            int current = manager.getIntProperty(BatteryManager.BATTERY_PROPERTY_CURRENT_NOW);
            int average = manager.getIntProperty(BatteryManager.BATTERY_PROPERTY_CURRENT_AVERAGE);
            b.put("current_ma", current == Integer.MIN_VALUE ? org.json.JSONObject.NULL : current / 1000.0);
            b.put("average_ma", average == Integer.MIN_VALUE ? org.json.JSONObject.NULL : average / 1000.0);
            b.put("charging", manager.isCharging());
        }
        return b;
    }

    private org.json.JSONObject diagnosticSnapshot() throws org.json.JSONException {
        long now = android.os.SystemClock.elapsedRealtime();
        org.json.JSONObject report = new org.json.JSONObject();
            report.put("version", BuildConfig.VERSION_NAME);
            report.put("captured_at_ms", System.currentTimeMillis());
            report.put("config", remoteValues());
            report.put("streaming", isStreamingNow());
            report.put("uptime_s", isStreamingNow() && streamStartedAt > 0 ? (now - streamStartedAt) / 1000 : 0);
            report.put("resolution", activeResolution == null ? "" : activeResolution.toString());
            report.put("requested_fps", desiredFps);
            report.put("active_fps", activeFps);
            report.put("requested_resolution", desiredResolution);
            report.put("requested_camera", desiredCameraId == null ? "" : desiredCameraId);
            report.put("encoder_fps", measuredFpsAt > 0 && now - measuredFpsAt < 3000 ? measuredFps : org.json.JSONObject.NULL);
            report.put("encoder_samples", sessionFpsSamples);
            report.put("encoder_min", sessionFpsSamples > 0 ? sessionMinFps : org.json.JSONObject.NULL);
            report.put("encoder_max", sessionFpsSamples > 0 ? sessionMaxFps : org.json.JSONObject.NULL);
            report.put("encoder_mean", sessionFpsSamples > 0 ? (double) sessionFpsSum / sessionFpsSamples : org.json.JSONObject.NULL);
            report.put("target_mbps", bitrateMbpsForPosition(bitrateSpinner.getSelectedItemPosition()));
            report.put("session_target_mbps", requestedBitrateMbps);
            report.put("camera_available", desiredCameraAvailable);
            report.put("resolution_available", desiredResolutionAvailable);
            report.put("fps60_available", desired60Available);
            report.put("usb_control", usbControlSwitch.isChecked());
            report.put("active_mbps", activeBitrateMbps);
            report.put("network_target_mbps", networkTargetMbps);
            report.put("network_probe", networkProbe);
            report.put("auto_bitrate", autoBitrateSwitch.isChecked());
            report.put("focus", highSpeedSource == null ? "" : highSpeedSource.getImageControlsStatus());
            report.put("thermal_level", readThermalLevel());
            report.put("thermal_stopped", thermalStopped);
            report.put("thermal_protection", thermalProtectionSwitch.isChecked());
            report.put("native_samsung", highSpeedSource != null && highSpeedSource.isSamsungNative60Active());
            report.put("sensor", highSpeedSource == null ? "" : highSpeedSource.getSensorTelemetry());
            report.put("sensor_metrics", highSpeedSource == null ? new org.json.JSONObject().put("fresh", false) : highSpeedSource.getSensorMetrics());
            report.put("manual_status", highSpeedSource == null ? "" : highSpeedSource.getManualStatus());
            report.put("adaptive_status", highSpeedSource == null ? "" : highSpeedSource.getAdaptiveStatus());
            report.put("mode", highSpeedSource == null ? "" : highSpeedSource.getModeStatus());
            report.put("background", foregroundToken != null);
            report.put("black_screen", blackScreenActive);
            report.put("local_preview_requested", !noPreviewSwitch.isChecked() && foregroundToken == null);
            report.put("local_preview_active", highSpeedStream != null && highSpeedStream.isOnPreview());
            report.put("thermal_action", thermalAction);
            report.put("power_action", powerAction);
            report.put("power_limited", powerPolicy != null && powerPolicy.limited());
            try { report.put("battery", batterySnapshot()); }
            catch (Exception ignored) { report.put("battery", new org.json.JSONObject()); }
        return report;
    }

    private void copyDiagnostics() {
        try {
            org.json.JSONObject report = diagnosticSnapshot();
            if (lastSessionDiagnostic != null) report.put("last_session", lastSessionDiagnostic);
            ClipboardManager cb = (ClipboardManager) getSystemService(Context.CLIPBOARD_SERVICE);
            if (cb == null) return;
            cb.setPrimaryClip(ClipData.newPlainText("NikioCam diagnostics", report.toString(2)));
            toast(getString(R.string.ui_diagnostics_copied));
        } catch (Exception e) { status(getString(R.string.ui_copy_failed)); }
    }

    private void setControlsVisible(boolean visible) {
        controlsVisible = visible;
        if (controlsPanel != null) {
            controlsPanel.animate().cancel();
            controlsPanel.setTranslationX(0f);
            controlsPanel.setTranslationY(0f);
            controlsPanel.setAlpha(1f);
            controlsPanel.setVisibility(visible ? View.VISIBLE : View.GONE);
        }
        if (controlsToggleButton != null) {
            controlsToggleButton.setVisibility(visible ? View.GONE : View.VISIBLE);
            FrameLayout.LayoutParams lp = (FrameLayout.LayoutParams) controlsToggleButton.getLayoutParams();
            lp.gravity = Gravity.TOP | Gravity.END;
            lp.leftMargin = 0;
            lp.topMargin = dp(14);
            lp.rightMargin = dp(14);
            controlsToggleButton.setLayoutParams(lp);
        }
        if (visible && rootLayout != null) rootLayout.post(this::updatePanelLayout);
        updateMinimalPreviewBadge();
        updateChromeLabels();
    }

    private void setupResponsivePanelLayout() {
        if (rootLayout == null) return;
        rootLayout.addOnLayoutChangeListener((view, left, top, right, bottom, oldLeft, oldTop, oldRight, oldBottom) -> {
            int width = Math.max(0, right - left);
            int height = Math.max(0, bottom - top);
            if (width <= 0 || height <= 0) return;
            if (width == lastRootLayoutWidth && height == lastRootLayoutHeight) return;
            lastRootLayoutWidth = width;
            lastRootLayoutHeight = height;

            // This callback runs only after Android has committed the new window dimensions.
            // Re-anchor the sheet here instead of trusting Configuration timing during rotation.
            view.post(() -> {
                updatePanelLayout();
                updateMinimalPreviewBadge();
            });
        });
    }

    private boolean isPortraitUi() {
        if (rootLayout != null && rootLayout.getWidth() > 0 && rootLayout.getHeight() > 0) {
            return rootLayout.getHeight() >= rootLayout.getWidth();
        }
        return getResources().getConfiguration().orientation == Configuration.ORIENTATION_PORTRAIT;
    }

    private void collapseControlsAnimated() {
        if (!controlsVisible || controlsPanel == null) return;
        controlsPanel.animate().cancel();
        boolean portrait = isPortraitUi();
        float distance = portrait
                ? Math.max(controlsPanel.getHeight(), dp(220))
                : Math.max(controlsPanel.getWidth(), dp(300));
        android.view.ViewPropertyAnimator animator = controlsPanel.animate()
                .alpha(0.18f)
                .setDuration(180L);
        if (portrait) animator.translationY(distance);
        else animator.translationX(distance);
        animator.withEndAction(() -> {
                    controlsPanel.setAlpha(1f);
                    controlsPanel.setTranslationX(0f);
                    controlsPanel.setTranslationY(0f);
                    setControlsVisible(false);
                })
                .start();
    }

    private void updatePanelLayout() {
        if (controlsPanel == null || rootLayout == null) return;
        int width = rootLayout.getWidth();
        int height = rootLayout.getHeight();
        if (width <= 0 || height <= 0) return;

        // A rotation can happen while a drag/collapse animation is in progress. Clear the
        // old axis transform first so the sheet never ends up floating at the bottom/right.
        controlsPanel.animate().cancel();
        controlsPanel.setTranslationX(0f);
        controlsPanel.setTranslationY(0f);
        controlsPanel.setAlpha(1f);
        panelDragging = false;

        boolean portrait = height >= width;
        FrameLayout.LayoutParams lp = (FrameLayout.LayoutParams) controlsPanel.getLayoutParams();
        if (portrait) {
            // Portrait = true bottom sheet. Keep it anchored to the bottom edge.
            lp.width = Math.max(dp(280), width - dp(16));
            lp.height = Math.max(dp(260), Math.min((int) (height * 0.48f), dp(500)));
            lp.gravity = Gravity.BOTTOM | Gravity.CENTER_HORIZONTAL;
        } else {
            // Landscape = side sheet pinned to the top-right corner. Never reuse the old
            // portrait height/center gravity, which was the cause of the panel dropping down.
            lp.width = Math.min(dp(360), Math.max(dp(300), (int) (width * 0.38f)));
            lp.height = Math.max(dp(260), height - dp(16));
            lp.gravity = Gravity.TOP | Gravity.END;
        }
        lp.setMargins(dp(8), dp(8), dp(8), dp(8));
        controlsPanel.setLayoutParams(lp);
        controlsPanel.requestLayout();

        // A pending drag animation from the previous orientation must never survive the reflow.
        controlsPanel.setTranslationX(0f);
        controlsPanel.setTranslationY(0f);
    }

    private void setupPanelDragGesture() {
        if (panelDragHandle == null || controlsPanel == null) return;
        panelDragHandle.setOnTouchListener((view, event) -> {
            switch (event.getActionMasked()) {
                case MotionEvent.ACTION_DOWN:
                    panelDragStartX = event.getRawX();
                    panelDragStartY = event.getRawY();
                    panelDragHorizontal = !isPortraitUi();
                    panelDragging = true;
                    controlsPanel.animate().cancel();
                    return true;
                case MotionEvent.ACTION_MOVE:
                    if (!panelDragging) return true;
                    if (panelDragHorizontal) {
                        float dx = Math.max(0f, event.getRawX() - panelDragStartX);
                        controlsPanel.setTranslationX(dx);
                        controlsPanel.setTranslationY(0f);
                    } else {
                        float dy = Math.max(0f, event.getRawY() - panelDragStartY);
                        controlsPanel.setTranslationY(dy);
                        controlsPanel.setTranslationX(0f);
                    }
                    return true;
                case MotionEvent.ACTION_UP:
                case MotionEvent.ACTION_CANCEL:
                    if (!panelDragging) return true;
                    panelDragging = false;
                    float moved = panelDragHorizontal
                            ? Math.max(0f, event.getRawX() - panelDragStartX)
                            : Math.max(0f, event.getRawY() - panelDragStartY);
                    if (moved >= dp(64)) {
                        collapseControlsAnimated();
                    } else {
                        controlsPanel.animate()
                                .translationX(0f)
                                .translationY(0f)
                                .alpha(1f)
                                .setDuration(140L)
                                .start();
                    }
                    return true;
                default:
                    return true;
            }
        });
    }

    private void updateMinimalPreviewBadge() {
        if (previewBadge == null) return;
        if (!controlsVisible && isStreamingNow()) {
            int fps = activeFps > 0 ? activeFps : selectedFpsOrDefault();
            String badge = (!encoderFpsFresh() ? "–" : Integer.toString(measuredFps)) + "/" + fps + " FPS";
            if (!android.text.TextUtils.equals(previewBadge.getText(), badge)) previewBadge.setText(badge);
            if (previewBadge.getVisibility() != View.VISIBLE) previewBadge.setVisibility(View.VISIBLE);
        } else {
            if (previewBadge.getVisibility() != View.GONE) previewBadge.setVisibility(View.GONE);
        }
    }

    private int dp(int value) {
        return Math.round(value * getResources().getDisplayMetrics().density);
    }

    private void updateChromeLabels() {
        if (controlsToggleButton != null) {
            controlsToggleButton.setText("☰");
            controlsToggleButton.setContentDescription(getString(R.string.ui_settings));
        }
        if (themeToggleButton != null) {
            themeToggleButton.setText(darkTheme ? getString(R.string.ui_theme_light) : getString(R.string.ui_theme_dark));
        }
    }

    private void setSpinnerStrings(Spinner spinner, String[] values) {
        ArrayAdapter<String> adapter = new ArrayAdapter<>(this, R.layout.spinner_item, values);
        adapter.setDropDownViewResource(R.layout.spinner_dropdown_item);
        spinner.setAdapter(adapter);
    }

    private void showUsbGuide(int step) {
        int[] pages = {R.string.ui_wizard_step1, R.string.ui_wizard_step2, R.string.ui_wizard_step3};
        if (step < 0 || step >= pages.length || activityDestroyed || isFinishing()) return;
        android.app.AlertDialog.Builder dialog = new android.app.AlertDialog.Builder(this)
                .setTitle(getString(R.string.ui_wizard_title, step + 1))
                .setMessage(pages[step])
                .setNeutralButton(R.string.ui_close, null);
        if (step > 0) dialog.setNegativeButton(R.string.ui_wizard_back, (d, w) -> showUsbGuide(step - 1));
        if (step < pages.length - 1) dialog.setPositiveButton(R.string.ui_wizard_next, (d, w) -> showUsbGuide(step + 1));
        dialog.show();
    }

    private void openAppLanguage() {
        if (isStreamingNow() || foregroundPending || highSpeedProbeRunning) {
            toast(getString(R.string.ui_language_idle));
            return;
        }
        if (Build.VERSION.SDK_INT >= 33) {
            try {
                startActivity(new Intent(android.provider.Settings.ACTION_APP_LOCALE_SETTINGS,
                        android.net.Uri.parse("package:" + getPackageName())));
                return;
            } catch (android.content.ActivityNotFoundException ignored) { }
        }
        new android.app.AlertDialog.Builder(this).setTitle(R.string.ui_language)
                .setMessage(R.string.ui_language_fallback).setPositiveButton(R.string.ui_close, null).show();
    }

    private void setupUiActions() {
        findViewById(R.id.usbGuideButton).setOnClickListener(v -> showUsbGuide(0));
        findViewById(R.id.appLanguageButton).setOnClickListener(v -> openAppLanguage());
        controlsToggleButton.setOnClickListener(v -> setControlsVisible(true));
        setupPanelDragGesture();
        themeToggleButton.setOnClickListener(v -> {
            if (isStreamingNow() || foregroundPending || highSpeedProbeRunning) {
                toast(getString(R.string.ui_theme_blocked));
                return;
            }
            darkTheme = !darkTheme;
            getSharedPreferences("wifi_cam_obs_prefs", MODE_PRIVATE)
                    .edit().putBoolean("dark_theme", darkTheme).apply();
            recreate();
        });
        setControlsVisible(true);
        streamButton.setOnClickListener(v -> {
            if (rtspCamera == null) return;
            if (foregroundPending) {
                stopBackgroundSupport();
                streamButton.setText(getString(R.string.ui_start));
                status(getString(R.string.ui_start_cancelled));
            } else if (isStreamingNow() || highSpeedStream != null) stopStreaming();
            else startStreaming();
        });

        copyButton.setOnClickListener(v -> {
            String url = urlText.getText().toString().trim();
            ClipboardManager clipboard = (ClipboardManager) getSystemService(Context.CLIPBOARD_SERVICE);
            clipboard.setPrimaryClip(ClipData.newPlainText("RTSP URL", url));
            toast(getString(R.string.ui_url_copied));
        });

        highSpeedTestButton.setOnClickListener(v -> runHighSpeedProbe());
        dimScreenSwitch.setOnCheckedChangeListener((button, checked) -> { persistSwitch("dim_screen", checked); applyScreenDim(); });
        blackScreenButton.setOnClickListener(v -> {
            if (highSpeedProbeRunning || foregroundPending) return;
            new android.app.AlertDialog.Builder(this)
                    .setTitle(getString(R.string.ui_black_title))
                    .setMessage(getString(R.string.ui_black_message))
                    .setNegativeButton(getString(R.string.ui_cancel), null)
                    .setPositiveButton(getString(R.string.ui_enable), (dialog, which) -> enterBlackScreen())
                    .show();
        });
        blackScreenOverlay.setOnClickListener(v -> exitBlackScreen(true));
        android.view.GestureDetector detector = new android.view.GestureDetector(this, new android.view.GestureDetector.SimpleOnGestureListener() {
            @Override public boolean onDown(MotionEvent e) { return true; }
            @Override public boolean onDoubleTap(MotionEvent e) {
                blackScreenOverlay.performClick();
                return true;
            }
        });
        blackScreenOverlay.setOnTouchListener((v, event) -> {
            detector.onTouchEvent(event);
            return true;
        });
        manualExposureSwitch.setOnCheckedChangeListener((button, checked) -> { persistSwitch("manual", checked); updateExposureControls(isStreamingNow()); });

        cameraSpinner.setOnItemSelectedListener(new AdapterView.OnItemSelectedListener() {
            @Override
            public void onItemSelected(AdapterView<?> parent, android.view.View view, int position, long id) {
                if (ignoreCameraSelection || !SelectionPolicy.currentEvent(position, cameraSpinner.getSelectedItemPosition(), cameraOptions.size())) return;
                handleCameraSelection(cameraOptions.get(position));
            }

            @Override
            public void onNothingSelected(AdapterView<?> parent) {
            }
        });

        resolutionSpinner.setOnItemSelectedListener(new AdapterView.OnItemSelectedListener() {
            @Override
            public void onItemSelected(AdapterView<?> parent, android.view.View view, int position, long id) {
                if (ignoreResolutionSelection || rtspCamera == null || isStreamingNow() || !SelectionPolicy.currentEvent(position, resolutionSpinner.getSelectedItemPosition(), resolutionOptions.size())) return;
                String key = resolutionOptions.get(position).toString();
                if (!key.equals(desiredResolution)) {
                    persistResolution(key);
                    refreshResolutionOptions();
                }
                refreshFpsOptions();
                updateCameraDiagnostics();
            }

            @Override
            public void onNothingSelected(AdapterView<?> parent) {
            }
        });

        fpsSpinner.setOnItemSelectedListener(new AdapterView.OnItemSelectedListener() {
            @Override
            public void onItemSelected(AdapterView<?> parent, android.view.View view, int position, long id) {
                if (ignoreFpsSelection || !SelectionPolicy.currentEvent(position, fpsSpinner.getSelectedItemPosition(), fpsOptions.size())) return;
                int requested = fpsOptions.get(position);
                if (requested == desiredFps) return;
                persistFps(requested);
                if (isStreamingNow()) {
                    handleLiveFpsChange(requested);
                } else {
                    updateFpsDiagnostics();
                    updateCameraDiagnostics();
                }
            }

            @Override
            public void onNothingSelected(AdapterView<?> parent) {
            }
        });

        bitrateSpinner.setOnItemSelectedListener(new AdapterView.OnItemSelectedListener() {
            @Override
            public void onItemSelected(AdapterView<?> parent, android.view.View view, int position, long id) {
                if (!SelectionPolicy.currentEvent(position, bitrateSpinner.getSelectedItemPosition(), bitrateSpinner.getCount())) return;
                int bitrateMbps = bitrateMbpsForPosition(position);
                persistSelection("bitrate", bitrateMbps);
                if (!isStreamingNow()) return;
                if (bitrateMbps == requestedBitrateMbps) return;
                requestedBitrateMbps = bitrateMbps;
                try {
                    if (thermalPolicy == null && congestionPolicy == null) {
                        applyEncoderBitrate(bitrateMbps);
                        networkTargetMbps = bitrateMbps;
                    } else if (bitrateMbps < activeBitrateMbps) {
                        // Lower immediately, but never accelerate the policy sampling cadence.
                        applyEncoderBitrate(bitrateMbps);
                    }
                    getSharedPreferences("nikio_stream", MODE_PRIVATE).edit().putInt("bitrate", bitrateMbps).apply();
                    updateLiveControlsStatus();
                    status(getString(R.string.ui_bitrate_requested) + bitrateMbps + getString(R.string.ui_bitrate_protection));
                } catch (Exception e) {
                    status(getString(R.string.ui_bitrate_next) + safeMessage(e));
                }
            }

            @Override
            public void onNothingSelected(AdapterView<?> parent) {
            }
        });

        micSwitch.setOnCheckedChangeListener((buttonView, isChecked) -> {
            if (ignoreMicToggle) return;
            persistSwitch("mic", isChecked);
            if (!isStreamingNow()) return;
            if (!audioWasPrepared) {
                status(getString(R.string.ui_mic_saved));
                return;
            }
            try {
                if (usingStreamBase && highSpeedMicSource != null) {
                    if (isChecked) highSpeedMicSource.unMute();
                    else highSpeedMicSource.mute();
                } else {
                    if (isChecked) rtspCamera.enableAudio();
                    else rtspCamera.disableAudio();
                }
                status(isChecked ? getString(R.string.ui_mic_enabled) : getString(R.string.ui_mic_muted));
                updateLiveControlsStatus();
            } catch (Exception e) {
                status(getString(R.string.ui_mic_change_error) + safeMessage(e));
            }
        });

        micDeviceSpinner.setOnItemSelectedListener(new AdapterView.OnItemSelectedListener() {
            @Override
            public void onItemSelected(AdapterView<?> parent, android.view.View view, int position, long id) {
                if (ignoreMicDeviceSelection || !SelectionPolicy.currentEvent(position, micDeviceSpinner.getSelectedItemPosition(), audioInputOptions.size())) return;
                AudioInputOption option = audioInputOptions.get(position);
                if (option.key.equals(desiredAudioKey)) return;
                desiredAudioKey = option.key;
                streamPrefs.edit().putString("audio_input_key", desiredAudioKey).apply();
                updateMicDeviceStatus(getString(R.string.ui_audio_selected) + option.label);
                if (!isStreamingNow()) return;

                if (usingStreamBase && highSpeedMicSource != null && audioWasPrepared) {
                    applyPreferredAudioDevice(option, true);
                } else if (!option.isAutomatic()) {
                    status(getString(R.string.ui_mic_30_restart));
                }
            }

            @Override
            public void onNothingSelected(AdapterView<?> parent) {
            }
        });

        previewView.setOnTouchListener((view, event) -> {
            switch (event.getActionMasked()) {
                case MotionEvent.ACTION_DOWN:
                    focusDownX = event.getX();
                    focusDownY = event.getY();
                    focusLongPressTriggered = false;
                    if (focusLongPressRunnable != null) view.removeCallbacks(focusLongPressRunnable);
                    focusLongPressRunnable = () -> {
                        focusLongPressTriggered = true;
                        requestPreviewFocus(view, focusDownX, focusDownY, true);
                    };
                    view.postDelayed(focusLongPressRunnable, 480L);
                    return true;

                case MotionEvent.ACTION_MOVE:
                    float dx = event.getX() - focusDownX;
                    float dy = event.getY() - focusDownY;
                    if (dx * dx + dy * dy > 36f * 36f && focusLongPressRunnable != null) {
                        view.removeCallbacks(focusLongPressRunnable);
                    }
                    return true;

                case MotionEvent.ACTION_UP:
                    if (focusLongPressRunnable != null) view.removeCallbacks(focusLongPressRunnable);
                    if (!focusLongPressTriggered) {
                        requestPreviewFocus(view, event.getX(), event.getY(), false);
                    }
                    return true;

                case MotionEvent.ACTION_CANCEL:
                    if (focusLongPressRunnable != null) view.removeCallbacks(focusLongPressRunnable);
                    return true;

                default:
                    return true;
            }
        });
    }

    private void requestPreviewFocus(View view, float x, float y, boolean deliberate) {
        boolean accepted = false;
        String detail = null;
        try {
            if (usingHighSpeedStream && highSpeedSource != null) {
                float nx = clamp01(x / Math.max(1f, view.getWidth()));
                float ny = clamp01(y / Math.max(1f, view.getHeight()));
                accepted = deliberate
                        ? highSpeedSource.longPressToFocus(nx, ny)
                        : highSpeedSource.tapToFocus(nx, ny);
                detail = highSpeedSource.getLastFocusMessage();
                if (accepted) {
                    previewView.postDelayed(() -> {
                        if (usingHighSpeedStream && highSpeedSource != null) {
                            status(highSpeedSource.getLastFocusMessage());
                        }
                    }, deliberate ? 900L : 500L);
                    previewView.postDelayed(() -> {
                        if (usingHighSpeedStream && highSpeedSource != null) {
                            status(highSpeedSource.getLastFocusMessage());
                        }
                    }, deliberate ? 1800L : 1300L);
                }
            } else if (usingStreamBase && normalStreamSource != null) {
                MotionEvent synthetic = MotionEvent.obtain(
                        android.os.SystemClock.uptimeMillis(),
                        android.os.SystemClock.uptimeMillis(),
                        MotionEvent.ACTION_UP,
                        x, y, 0
                );
                try {
                    accepted = normalStreamSource.tapToFocus(view, synthetic);
                } finally {
                    synthetic.recycle();
                }
                detail = accepted ? getString(R.string.ui_focus_requested) : getString(R.string.ui_focus_unsupported);
            } else if (rtspCamera != null) {
                // RootEncoder's standard path only exposes tapToFocus. Long press still performs
                // the same Camera2 metering request; the stronger long-press sequence is for our
                // custom high-speed path.
                MotionEvent synthetic = MotionEvent.obtain(
                        android.os.SystemClock.uptimeMillis(),
                        android.os.SystemClock.uptimeMillis(),
                        MotionEvent.ACTION_UP,
                        x, y, 0
                );
                try {
                    accepted = rtspCamera.tapToFocus(view, synthetic);
                } finally {
                    synthetic.recycle();
                }
                detail = accepted ? getString(R.string.ui_focus_requested) : getString(R.string.ui_focus_unsupported);
            }
        } catch (Exception e) {
            detail = safeMessage(e);
        }
        showFocusIndicator(x, y, accepted);
        if (detail != null) status(detail);
    }

    private void showFocusIndicator(float x, float y, boolean success) {
        if (focusIndicator == null || previewView == null) return;
        focusIndicator.animate().cancel();
        focusIndicator.setAlpha(1f);
        focusIndicator.setVisibility(View.VISIBLE);
        focusIndicator.setSelected(success);
        float px = previewView.getX() + x - focusIndicator.getWidth() / 2f;
        float py = previewView.getY() + y - focusIndicator.getHeight() / 2f;
        focusIndicator.setX(px);
        focusIndicator.setY(py);
        focusIndicator.animate().alpha(0f).setStartDelay(650L).setDuration(250L)
                .withEndAction(() -> focusIndicator.setVisibility(View.INVISIBLE)).start();
    }

    private static float clamp01(float value) {
        return Math.max(0f, Math.min(1f, value));
    }

    private void handleCameraSelection(CameraOption target) {
        if (target.id.equals(selectedCameraId)) {
            updateCameraDiagnostics();
            return;
        }

        String previousId = selectedCameraId;
        boolean streaming = isStreamingNow();

        if (streaming) {
            if (activeResolution == null) {
                revertCameraSpinner(previousId);
                status(getString(R.string.ui_camera_unknown_resolution));
                return;
            }
            if (usingHighSpeedStream) {
                if (!cameraSupportsHighSpeed(target.id, activeResolution)) {
                    revertCameraSpinner(previousId);
                    status(getString(R.string.ui_camera_id_prefix) + target.id + getString(R.string.ui_camera_highspeed_unsupported));
                    return;
                }
            } else if (!cameraSupportsResolution(target.id, activeResolution)) {
                revertCameraSpinner(previousId);
                status(getString(R.string.ui_camera_id_prefix) + target.id + getString(R.string.ui_camera_resolution_unsupported) + activeResolution + getString(R.string.ui_camera_current_kept));
                return;
            }
        }

        try {
            status(streaming ? "Zmiana aparatu podczas transmisji…" : "Zmiana aparatu…");
            if (streaming && usingHighSpeedStream && highSpeedSource != null) {
                highSpeedSource.switchCamera(target.id);
                selectedCameraId = target.id;
                highSpeedStream.requestKeyframe();
                // The new Camera2 device opens asynchronously. Ask for one more keyframe once
                // fresh frames from the new lens have had time to reach the encoder.
                scheduleKeyframe(target.id);
                updateCameraDiagnostics();
                status(getString(R.string.ui_camera_switch_highspeed) + target.id + getString(R.string.ui_camera_switch_no_disconnect));
            } else if (streaming && usingStreamBase && normalStreamSource != null) {
                normalStreamSource.openCameraId(target.id);
                selectedCameraId = target.id;
                if (highSpeedStream != null) {
                    highSpeedStream.requestKeyframe();
                    scheduleKeyframe(target.id);
                }
                updateCameraDiagnostics();
                status(getString(R.string.ui_camera_switch) + target.id + getString(R.string.ui_camera_switch_no_disconnect));
            } else {
                rtspCamera.switchCamera(target.id);
                selectedCameraId = target.id;
                if (streaming) {
                    rtspCamera.requestKeyFrame();
                    updateCameraDiagnostics();
                    status(getString(R.string.ui_camera_switch) + target.id + getString(R.string.ui_camera_switch_no_disconnect));
                } else {
                    refreshResolutionOptions();
                    refreshFpsOptions();
                    updateCameraDiagnostics();
                    status(getString(R.string.ui_camera_id_prefix) + target.id + getString(R.string.ui_camera_chosen));
                }
            }
            desiredCameraId = target.id;
            desiredCameraAvailable = true;
            streamPrefs.edit().putString("camera", desiredCameraId).apply();
        } catch (Exception e) {
            revertCameraSpinner(previousId);
            selectedCameraId = previousId;
            updateCameraDiagnostics();
            status(getString(R.string.ui_camera_switch_failed) + target.id + ": " + safeMessage(e));
        }
    }

    private void revertCameraSpinner(String cameraId) {
        if (cameraId == null) return;
        for (int i = 0; i < cameraOptions.size(); i++) {
            if (cameraId.equals(cameraOptions.get(i).id)) {
                ignoreCameraSelection = true;
                cameraSpinner.setSelection(i);
                ignoreCameraSelection = false;
                return;
            }
        }
    }

    private void requestNeededPermissions() {
        List<String> missing = new ArrayList<>();
        if (checkSelfPermission(Manifest.permission.CAMERA) != PackageManager.PERMISSION_GRANTED) {
            missing.add(Manifest.permission.CAMERA);
        }
        if (checkSelfPermission(Manifest.permission.RECORD_AUDIO) != PackageManager.PERMISSION_GRANTED) {
            missing.add(Manifest.permission.RECORD_AUDIO);
        }

        if (missing.isEmpty()) initializeCamera();
        else requestPermissions(missing.toArray(new String[0]), REQUEST_PERMISSIONS);
    }

    @Override
    public void onRequestPermissionsResult(int requestCode, String[] permissions, int[] grantResults) {
        super.onRequestPermissionsResult(requestCode, permissions, grantResults);
        if (requestCode == REQUEST_NOTIFICATION) {
            if (Build.VERSION.SDK_INT >= 33 && checkSelfPermission(Manifest.permission.POST_NOTIFICATIONS) == PackageManager.PERMISSION_GRANTED) {
                status(getString(R.string.ui_notification_granted));
            } else {
                status(getString(R.string.ui_notification_denied));
            }
            return;
        }
        if (requestCode != REQUEST_PERMISSIONS) return;

        if (checkSelfPermission(Manifest.permission.CAMERA) == PackageManager.PERMISSION_GRANTED) {
            if (checkSelfPermission(Manifest.permission.RECORD_AUDIO) != PackageManager.PERMISSION_GRANTED) {
                micSwitch.setEnabled(false);
                if (micDeviceSpinner != null) micDeviceSpinner.setEnabled(false);
                toast(getString(R.string.ui_mic_denied));
            }
            initializeCamera();
        } else {
            status(getString(R.string.ui_camera_permission));
            streamButton.setEnabled(false);
        }
    }

    private void initializeCamera() {
        if (cameraReady) return;
        try {
            rtspCamera = new RtspServerCamera2(previewView, this, RTSP_PORT);
            rtspCamera.setVideoCodec(VideoCodec.H264);
            rtspCamera.getStreamClient().setClientListener(this);
            rtspCamera.getStreamClient().setLogs(false);
            // Discovery/idle preview must never contribute to active encoder statistics.
            rtspCamera.setFpsListener(fps -> runOnUiThread(() -> {
                if (!usingStreamBase && !activityDestroyed && rtspCamera != null && rtspCamera.isStreaming()) onMeasuredFps(fps);
            }));

            loadCameraOptions();
            setupAudioDeviceDiscovery();
            refreshAudioInputs();
            refreshResolutionOptions();
            refreshFpsOptions();
            updateRtspUrl();
            updateCameraDiagnostics();

            cameraReady = true;
            streamButton.setEnabled(true);
            status(getString(R.string.ui_ready) + BuildConfig.VERSION_NAME + ".");

            if (previewView.getHolder().getSurface().isValid()) startPreviewSafely();
        } catch (Exception e) {
            status(getString(R.string.ui_camera_start_error) + safeMessage(e));
            streamButton.setEnabled(false);
        }
    }

    private void loadCameraOptions() throws Exception {
        cameraOptions.clear();
        CameraManager manager = (CameraManager) getSystemService(Context.CAMERA_SERVICE);
        String preferredBackId = null;

        for (String cameraId : manager.getCameraIdList()) {
            CameraCharacteristics c = manager.getCameraCharacteristics(cameraId);
            Integer facing = c.get(CameraCharacteristics.LENS_FACING);
            String facingName = facingName(facing);
            if (facing != null && facing == CameraCharacteristics.LENS_FACING_BACK && preferredBackId == null) {
                preferredBackId = cameraId;
            }

            float[] focals = c.get(CameraCharacteristics.LENS_INFO_AVAILABLE_FOCAL_LENGTHS);
            Set<String> physicalIds = Collections.emptySet();
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.P) {
                Set<String> ids = c.getPhysicalCameraIds();
                if (ids != null) physicalIds = new HashSet<>(ids);
            }
            Range<Integer>[] aeRanges = c.get(CameraCharacteristics.CONTROL_AE_AVAILABLE_TARGET_FPS_RANGES);

            StringBuilder label = new StringBuilder(displayFacing(facingName)).append(" • ID ").append(cameraId);
            if (focals != null && focals.length > 0) {
                label.append(" • ").append(formatFocals(focals));
            }
            if (!physicalIds.isEmpty()) {
                label.append(getString(R.string.ui_physical_ids)).append(String.join(",", physicalIds));
            }

            cameraOptions.add(new CameraOption(cameraId, label.toString(), facingName, focals, physicalIds, aeRanges));
        }

        if (cameraOptions.isEmpty()) throw new IllegalStateException(getString(R.string.ui_no_cameras));

        selectedCameraId = preferredBackId != null ? preferredBackId : cameraOptions.get(0).id;
        if (desiredCameraId == null) desiredCameraId = selectedCameraId;
        boolean foundDesired = false;
        for (CameraOption option : cameraOptions) if (option.id.equals(desiredCameraId)) foundDesired = true;
        desiredCameraAvailable = foundDesired;
        if (!foundDesired) cameraOptions.add(new CameraOption(desiredCameraId, "ID " + desiredCameraId + getString(R.string.ui_camera_missing_suffix), "Niedostępny", null, Collections.emptySet(), null));
        selectedCameraId = desiredCameraId;
        streamPrefs.edit().putString("camera", desiredCameraId).apply();
        List<String> labels = new ArrayList<>();
        int selectedIndex = 0;
        for (int i = 0; i < cameraOptions.size(); i++) {
            labels.add(cameraOptions.get(i).label);
            if (cameraOptions.get(i).id.equals(selectedCameraId)) selectedIndex = i;
        }

        ignoreCameraSelection = true;
        ArrayAdapter<String> adapter = new ArrayAdapter<>(this, R.layout.spinner_item, labels);
        adapter.setDropDownViewResource(R.layout.spinner_dropdown_item);
        cameraSpinner.setAdapter(adapter);
        cameraSpinner.setSelection(selectedIndex);
        ignoreCameraSelection = false;

        try {
            if (desiredCameraAvailable) rtspCamera.switchCamera(selectedCameraId);
        } catch (CameraOpenException ignored) {
            // Preview ainda não abriu; startPreviewSafely tentará o ID selecionado.
        }
    }

    private void refreshResolutionOptions() {
        if (rtspCamera == null || selectedCameraId == null) return;
        resolutionOptions.clear();

        try {
            List<Size> supported = new ArrayList<>(rtspCamera.getResolutions(selectedCameraId));
            supported.sort(Comparator.comparingLong((Size s) -> (long) s.getWidth() * s.getHeight()).reversed());

            addIfSupported(supported, 1920, 1080);
            addIfSupported(supported, 1280, 720);
            addIfSupported(supported, 640, 480);
            // Preserve older/custom supported sizes even when the preferred list is nonempty.
            boolean listed = false;
            for (ResolutionOption option : resolutionOptions) if (option.toString().equals(desiredResolution)) listed = true;
            if (!listed) {
                for (Size size : supported) {
                    if ((size.getWidth() + "×" + size.getHeight()).equals(desiredResolution)) {
                        resolutionOptions.add(new ResolutionOption(size.getWidth(), size.getHeight()));
                        break;
                    }
                }
            }

            if (resolutionOptions.isEmpty()) {
                Set<String> seen = new HashSet<>();
                for (Size size : supported) {
                    int max = Math.max(size.getWidth(), size.getHeight());
                    if (max > 1920) continue;
                    String key = size.getWidth() + "x" + size.getHeight();
                    if (seen.add(key)) resolutionOptions.add(new ResolutionOption(size.getWidth(), size.getHeight()));
                    if (resolutionOptions.size() >= 5) break;
                }
            }
        } catch (Exception ignored) {
        }

        List<String> keys = new ArrayList<>();
        for (ResolutionOption r : resolutionOptions) keys.add(r.toString());
        int defaultIndex = SelectionPolicy.selectedIndex(keys, desiredResolution);
        desiredResolutionAvailable = defaultIndex >= 0;
        if (!desiredResolutionAvailable) {
            String[] parts = desiredResolution.split("×");
            defaultIndex = resolutionOptions.size();
            resolutionOptions.add(new ResolutionOption(Integer.parseInt(parts[0]), Integer.parseInt(parts[1])));
        }
        List<String> labels = new ArrayList<>();
        for (ResolutionOption r : resolutionOptions) {
            labels.add(r.width + " × " + r.height + (!desiredResolutionAvailable && r.toString().equals(desiredResolution) ? getString(R.string.ui_resolution_missing_suffix) : ""));
        }

        ignoreResolutionSelection = true;
        updateSpinnerChoices(resolutionSpinner, labels, defaultIndex);
        ignoreResolutionSelection = false;
    }

    private void updateSpinnerChoices(Spinner spinner, List<String> labels, int selection) {
        boolean same = spinner.getAdapter() != null && spinner.getCount() == labels.size();
        if (same) {
            for (int i = 0; i < labels.size(); i++) {
                if (!labels.get(i).equals(spinner.getItemAtPosition(i))) { same = false; break; }
            }
        }
        if (!same) {
            ArrayAdapter<String> adapter = new ArrayAdapter<>(this, R.layout.spinner_item, labels);
            adapter.setDropDownViewResource(R.layout.spinner_dropdown_item);
            spinner.setAdapter(adapter);
        }
        if (spinner.getSelectedItemPosition() != selection) spinner.setSelection(selection);
    }

    private void refreshFpsOptions() {
        if (selectedCameraId == null) return;
        int previous = desiredFps;
        ResolutionOption resolution = selectedResolutionOrNull();
        fpsOptions.clear();
        fpsOptions.add(30);

        desired60Available = resolution != null && desiredResolutionAvailable && cameraSupportsHighSpeed(selectedCameraId, resolution);
        fpsOptions.add(60);

        List<String> labels = new ArrayList<>();
        int selection = 0;
        for (int i = 0; i < fpsOptions.size(); i++) {
            int value = fpsOptions.get(i);
            labels.add(value == 60 ? (desired60Available ? "60 FPS" : getString(R.string.ui_fps_missing)) : "30 FPS");
            if (value == previous) selection = i;
        }
        ignoreFpsSelection = true;
        updateSpinnerChoices(fpsSpinner, labels, selection);
        ignoreFpsSelection = false;
        updateFpsDiagnostics();
    }

    private ResolutionOption selectedResolutionOrNull() {
        if (resolutionSpinner == null || resolutionOptions.isEmpty()) return null;
        for (ResolutionOption option : resolutionOptions) if (option.toString().equals(desiredResolution)) return option;
        return null;
    }

    private int selectedFpsOrDefault() {
        return desiredFps;
    }

    private boolean aeRangeIncludes(CameraOption option, int fps) {
        if (option == null || option.aeRanges == null || option.aeRanges.length == 0) return fps <= 30;
        for (Range<Integer> range : option.aeRanges) {
            if (range != null && range.getLower() <= fps && range.getUpper() >= fps) return true;
        }
        return false;
    }

    private double maxFpsFromMinFrameDuration(String cameraId, ResolutionOption resolution) {
        if (cameraId == null || resolution == null) return 0.0;
        try {
            CameraManager manager = (CameraManager) getSystemService(Context.CAMERA_SERVICE);
            CameraCharacteristics c = manager.getCameraCharacteristics(cameraId);
            StreamConfigurationMap map = c.get(CameraCharacteristics.SCALER_STREAM_CONFIGURATION_MAP);
            if (map == null) return 0.0;
            Size size = new Size(resolution.width, resolution.height);
            long minDurationNs = map.getOutputMinFrameDuration(SurfaceTexture.class, size);
            if (minDurationNs <= 0L) return 0.0;
            return 1_000_000_000.0 / minDurationNs;
        } catch (Exception ignored) {
            return 0.0;
        }
    }

    private boolean cameraSupportsFpsForResolution(String cameraId, ResolutionOption resolution, int fps) {
        if (fps <= 30) return cameraSupportsResolution(cameraId, resolution);
        CameraOption option = findCameraOption(cameraId);
        if (option == null || resolution == null || !cameraSupportsResolution(cameraId, resolution)) return false;

        // RootEncoder/Camera2 normal sessions need both a suitable AE range and an output
        // configuration fast enough for the requested resolution. A small tolerance avoids
        // rejecting 59.94-ish hardware because of integer nanosecond rounding.
        boolean aeAllows = aeRangeIncludes(option, fps);
        double maxFromDuration = maxFpsFromMinFrameDuration(cameraId, resolution);
        boolean durationAllows = maxFromDuration <= 0.0 || maxFromDuration >= (fps - 2.0);
        return aeAllows && durationAllows;
    }



    private boolean cameraSupportsHighSpeed(String cameraId, ResolutionOption resolution) {
        if (cameraId == null || resolution == null) return false;
        try {
            CameraManager manager = (CameraManager) getSystemService(Context.CAMERA_SERVICE);
            CameraCharacteristics c = manager.getCameraCharacteristics(cameraId);
            StreamConfigurationMap map = c.get(CameraCharacteristics.SCALER_STREAM_CONFIGURATION_MAP);
            if (map == null) return false;
            Range<Integer>[] ranges = map.getHighSpeedVideoFpsRangesFor(new Size(resolution.width, resolution.height));
            if (ranges == null) return false;
            for (Range<Integer> range : ranges) {
                if (range != null && range.getUpper() >= 120) return true;
            }
        } catch (Exception ignored) { }
        return false;
    }

    private boolean hasCapability(int[] capabilities, int wanted) {
        if (capabilities == null) return false;
        for (int capability : capabilities) {
            if (capability == wanted) return true;
        }
        return false;
    }

    private String formatSizes(Size[] sizes, int maxItems) {
        if (sizes == null || sizes.length == 0) return "nenhum";
        List<String> values = new ArrayList<>();
        for (int i = 0; i < sizes.length && i < maxItems; i++) {
            Size size = sizes[i];
            values.add(size.getWidth() + "×" + size.getHeight());
        }
        if (sizes.length > maxItems) values.add("+" + (sizes.length - maxItems));
        return String.join(", ", values);
    }

    private String highSpeedDiagnostics(String cameraId, ResolutionOption resolution) {
        if (cameraId == null) return "High-Speed Camera2: nieznany aparat";
        try {
            CameraManager manager = (CameraManager) getSystemService(Context.CAMERA_SERVICE);
            CameraCharacteristics c = manager.getCameraCharacteristics(cameraId);
            int[] capabilities = c.get(CameraCharacteristics.REQUEST_AVAILABLE_CAPABILITIES);
            boolean constrainedHighSpeed = hasCapability(
                    capabilities,
                    CameraMetadata.REQUEST_AVAILABLE_CAPABILITIES_CONSTRAINED_HIGH_SPEED_VIDEO
            );

            StreamConfigurationMap map = c.get(CameraCharacteristics.SCALER_STREAM_CONFIGURATION_MAP);
            if (map == null) {
                return getString(R.string.ui_hs_map_missing);
            }

            Size[] highSpeedSizes;
            try {
                highSpeedSizes = map.getHighSpeedVideoSizes();
            } catch (Exception e) {
                highSpeedSizes = new Size[0];
            }

            StringBuilder out = new StringBuilder();
            out.append("High-Speed Camera2: ")
                    .append(constrainedHighSpeed ? getString(R.string.ui_hs_available) : getString(R.string.ui_hs_unavailable));
            out.append(getString(R.string.ui_hs_sizes)).append(formatSizes(highSpeedSizes, 6));

            if (resolution != null && highSpeedSizes != null) {
                Size requested = new Size(resolution.width, resolution.height);
                boolean sizeListed = false;
                for (Size size : highSpeedSizes) {
                    if (size.getWidth() == requested.getWidth() && size.getHeight() == requested.getHeight()) {
                        sizeListed = true;
                        break;
                    }
                }

                if (sizeListed) {
                    try {
                        Range<Integer>[] ranges = map.getHighSpeedVideoFpsRangesFor(requested);
                        out.append("\nHigh-Speed ").append(resolution).append(": ")
                                .append(formatRanges(ranges));
                        boolean has120OrMore = false;
                        if (ranges != null) {
                            for (Range<Integer> range : ranges) {
                                if (range != null && range.getUpper() >= 120) {
                                    has120OrMore = true;
                                    break;
                                }
                            }
                        }
                        if (has120OrMore) {
                            out.append(getString(R.string.ui_hs_possible));
                        }
                    } catch (Exception e) {
                        out.append("\nHigh-Speed ").append(resolution).append(getString(R.string.ui_hs_range_error));
                    }
                } else {
                    out.append("\nHigh-Speed ").append(resolution).append(getString(R.string.ui_hs_size_missing));
                }
            }
            return out.toString();
        } catch (Exception e) {
            return getString(R.string.ui_hs_camera_error) + safeMessage(e);
        }
    }


    private void setupAudioDeviceDiscovery() {
        if (audioManager != null) return;
        audioManager = (AudioManager) getSystemService(Context.AUDIO_SERVICE);
        if (audioManager == null || Build.VERSION.SDK_INT < Build.VERSION_CODES.M) return;

        audioDeviceCallback = new AudioDeviceCallback() {
            @Override
            public void onAudioDevicesAdded(AudioDeviceInfo[] addedDevices) {
                runOnUiThread(() -> refreshAudioInputs());
            }

            @Override
            public void onAudioDevicesRemoved(AudioDeviceInfo[] removedDevices) {
                runOnUiThread(() -> refreshAudioInputs());
            }
        };
        try {
            audioManager.registerAudioDeviceCallback(audioDeviceCallback, null);
        } catch (Exception ignored) { }
    }

    private void refreshAudioInputs() {
        if (activityDestroyed || micDeviceSpinner == null) return;
        audioInputOptions.clear();
        audioInputOptions.add(AudioInputOption.automatic(getString(R.string.ui_audio_system)));

        if (hasAudioPermission() && audioManager != null && Build.VERSION.SDK_INT >= Build.VERSION_CODES.M) {
            try {
                AudioDeviceInfo[] devices = audioManager.getDevices(AudioManager.GET_DEVICES_INPUTS);
                Arrays.sort(devices, Comparator.comparingInt(AudioDeviceInfo::getId));
                for (AudioDeviceInfo device : devices) {
                    if (device == null || !device.isSource()) continue;
                    audioInputOptions.add(new AudioInputOption(device, audioDeviceLabel(device)));
                }
            } catch (Exception e) {
                updateMicDeviceStatus(getString(R.string.ui_audio_read_failed) + safeMessage(e));
            }
        }

        List<String> labels = new ArrayList<>();
        int selectedIndex = 0;
        for (int i = 0; i < audioInputOptions.size(); i++) {
            AudioInputOption option = audioInputOptions.get(i);
            labels.add(option.label);
            if (option.key.equals(desiredAudioKey)) selectedIndex = i;
        }

        if (!audioInputOptions.get(selectedIndex).key.equals(desiredAudioKey)) {
            selectedIndex = audioInputOptions.size();
            AudioInputOption missing = new AudioInputOption(null, getString(R.string.ui_audio_saved_missing), desiredAudioKey);
            audioInputOptions.add(missing);
            labels.add(missing.label);
        }
        ignoreMicDeviceSelection = true;
        updateSpinnerChoices(micDeviceSpinner, labels, selectedIndex);
        ignoreMicDeviceSelection = false;

        AudioInputOption selected = selectedAudioInputOrAutomatic();
        updateMicDeviceStatus(selected == null ? getString(R.string.ui_audio_auto) : getString(R.string.ui_audio_selected) + selected.label);
    }

    private AudioInputOption selectedAudioInputOrAutomatic() {
        if (audioInputOptions.isEmpty()) return AudioInputOption.automatic(getString(R.string.ui_audio_system));
        for (AudioInputOption option : audioInputOptions) if (option.key.equals(desiredAudioKey)) return option;
        return new AudioInputOption(null, getString(R.string.ui_audio_saved_missing), desiredAudioKey);
    }

    private int selectedAudioDeviceId() {
        AudioInputOption option = selectedAudioInputOrAutomatic();
        return option == null || option.device == null ? -1 : option.device.getId();
    }

    private boolean applyPreferredAudioDevice(AudioInputOption option, boolean liveChange) {
        if (Build.VERSION.SDK_INT < Build.VERSION_CODES.M || highSpeedMicSource == null) return false;
        if (option != null && option.isUnavailable()) return false;
        AudioDeviceInfo device = option == null ? null : option.device;
        try {
            boolean accepted = highSpeedMicSource.setPreferredDevice(device);
            String route = device == null ? getString(R.string.ui_audio_system) : option.label;
            updateMicDeviceStatus((accepted ? "✓ " : "⚠ ") + getString(R.string.ui_audio_requested) + route);
            if (liveChange) {
                status(accepted
                        ? getString(R.string.ui_audio_route_changed) + route + "."
                        : getString(R.string.ui_audio_route_rejected));
            }
            return accepted;
        } catch (Exception e) {
            updateMicDeviceStatus(getString(R.string.ui_audio_route_failed) + safeMessage(e));
            if (liveChange) status(getString(R.string.ui_audio_change_error) + safeMessage(e));
            return false;
        }
    }

    private void updateMicDeviceStatus(String message) {
        if (micDeviceStatusText != null) runOnUiThread(() -> micDeviceStatusText.setText(message));
    }

    private String audioDeviceLabel(AudioDeviceInfo device) {
        String type = audioDeviceTypeName(device.getType());
        String product = device.getProductName() == null ? "" : device.getProductName().toString().trim();
        String address = "";
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.P) {
            String rawAddress = device.getAddress();
            address = rawAddress == null ? "" : rawAddress.trim();
        }

        StringBuilder label = new StringBuilder();
        if (!product.isEmpty()) label.append(product).append(" • ");
        label.append(type).append(" • ID ").append(device.getId());
        if (!address.isEmpty()) label.append(" • ").append(address);
        return label.toString();
    }

    private String audioDeviceTypeName(int type) {
        switch (type) {
            case AudioDeviceInfo.TYPE_BUILTIN_MIC: return getString(R.string.ui_audio_builtin);
            case AudioDeviceInfo.TYPE_WIRED_HEADSET: return getString(R.string.ui_audio_wired);
            case AudioDeviceInfo.TYPE_USB_DEVICE: return getString(R.string.ui_audio_usb);
            case AudioDeviceInfo.TYPE_USB_HEADSET: return "Headset USB";
            case AudioDeviceInfo.TYPE_BLUETOOTH_SCO: return "Bluetooth SCO";
            case AudioDeviceInfo.TYPE_TELEPHONY: return getString(R.string.ui_audio_telephony);
            case AudioDeviceInfo.TYPE_LINE_ANALOG: return getString(R.string.ui_audio_analog);
            case AudioDeviceInfo.TYPE_LINE_DIGITAL: return getString(R.string.ui_audio_digital);
            default: return getString(R.string.ui_audio_type) + type;
        }
    }

    private void runHighSpeedProbe() {
        if (updateReserved()) { status(getString(R.string.ui_update_reserved)); return; }
        if (activityDestroyed || !activityResumed || foregroundPending || highSpeedProbeRunning || rtspCamera == null) return;
        if (isStreamingNow()) {
            status(getString(R.string.ui_stop_before_test));
            return;
        }
        ResolutionOption resolution = selectedResolutionOrNull();
        if (selectedCameraId == null || resolution == null) {
            status(getString(R.string.ui_select_before_test));
            return;
        }

        try {
            if (rtspCamera.isOnPreview()) rtspCamera.stopPreview();
        } catch (Exception ignored) { }

        highSpeedProbeRunning = true;
        final int probeToken = ++probeGeneration;
        setProbeUi(true);
        fpsDiagnosticsText.setText(getString(R.string.ui_test_preparing));
        status(getString(R.string.ui_hs_test_prefix) + resolution + getString(R.string.ui_hs_test_id) + selectedCameraId + getString(R.string.ui_hs_test_suffix));

        highSpeedProbe = new HighSpeedProbe(
                this,
                selectedCameraId,
                new Size(resolution.width, resolution.height),
                5000L,
                new HighSpeedProbe.Callback() {
                    @Override
                    public void onStarted(Range<Integer> cameraRange, int encoderFps) {
                        runOnUiThread(() -> {
                            if (activityDestroyed || probeToken != probeGeneration) return;
                            fpsDiagnosticsText.setText("Trwa test high-speed • Camera2 " + cameraRange.getLower() + "–" + cameraRange.getUpper() + " • cel kodera " + encoderFps + " FPS");
                            status(getString(R.string.ui_test_measure));
                        });
                    }

                    @Override
                    public void onFinished(HighSpeedProbe.Result result) {
                        runOnUiThread(() -> {
                            if (activityDestroyed || probeToken != probeGeneration) return;
                            highSpeedProbeRunning = false;
                            highSpeedProbe = null;
                            setProbeUi(false);
                            String verdict = result.encodedFps >= 105.0
                                    ? getString(R.string.ui_hs_confirmed)
                                    : getString(R.string.ui_hs_below);
                            fpsDiagnosticsText.setText(String.format(
                                    Locale.US,
                                    getString(R.string.ui_hs_result),
                                    verdict,
                                    result.encodedFps,
                                    result.encodedFrames,
                                    result.elapsedSeconds,
                                    result.cameraRange.getLower(),
                                    result.cameraRange.getUpper()
                            ));
                            status(String.format(Locale.US, getString(R.string.ui_hs_finished), result.encodedFps));
                            startPreviewSafely();
                        });
                    }

                    @Override
                    public void onError(Throwable error) {
                        runOnUiThread(() -> {
                            if (activityDestroyed || probeToken != probeGeneration) return;
                            highSpeedProbeRunning = false;
                            highSpeedProbe = null;
                            setProbeUi(false);
                            fpsDiagnosticsText.setText(getString(R.string.ui_hs_error) + safeMessage(error));
                            status(getString(R.string.ui_test_fail) + safeMessage(error));
                            startPreviewSafely();
                        });
                    }
                }
        );
        // Give RootEncoder/Camera2 a short moment to release the normal camera session.
        previewView.postDelayed(() -> {
            if (!activityDestroyed && activityResumed && probeToken == probeGeneration && highSpeedProbe != null && highSpeedProbeRunning) highSpeedProbe.start();
        }, 350L);
    }

    private void cancelProbe() {
        ++probeGeneration;
        HighSpeedProbe old = highSpeedProbe;
        highSpeedProbe = null;
        highSpeedProbeRunning = false;
        if (old != null) try { old.stop(); } catch (Exception ignored) { }
        if (!activityDestroyed) setProbeUi(false);
    }

    private void setProbeUi(boolean running) {
        streamButton.setEnabled(!running && cameraReady);
        cameraSpinner.setEnabled(!running && cameraReady);
        resolutionSpinner.setEnabled(!running);
        fpsSpinner.setEnabled(!running);
        bitrateSpinner.setEnabled(!running && cameraReady);
        micSwitch.setEnabled(!running && hasAudioPermission());
        micDeviceSpinner.setEnabled(!running && hasAudioPermission());
        highSpeedTestButton.setEnabled(!running && cameraReady);
        highSpeedTestButton.setText(running ? getString(R.string.ui_test_running) : getString(R.string.ui_test_start));
    }

    private void handleLiveFpsChange(int requestedFps) {
        if (!isStreamingNow()) return;
        if (requestedFps == activeFps) return;

        try {
            if (usingHighSpeedStream && highSpeedStream != null) {
                // High-speed camera stays at ~120 fps. GL decides whether encoder receives 60 or 30 fresh frames.
                int limit = requestedFps >= 60 ? 60 : 30;
                highSpeedStream.getGlInterface().forceFpsLimit(limit);
                activeFps = requestedFps;
                resetFpsMeasurement();
                highSpeedStream.requestKeyframe();
                updateCameraDiagnostics();
                updateFpsDiagnostics();
                updateLiveControlsStatus();
                status(getString(R.string.ui_fps_changed) + requestedFps + getString(R.string.ui_fps_change_suffix));
                return;
            }

            status(getString(R.string.ui_fps_saved));
        } catch (Exception e) {
            status(getString(R.string.ui_fps_change_error) + safeMessage(e));
        }
    }

    private void revertFpsSpinner(int fps) {
        for (int i = 0; i < fpsOptions.size(); i++) {
            if (fpsOptions.get(i) == fps) {
                ignoreFpsSelection = true;
                fpsSpinner.setSelection(i);
                ignoreFpsSelection = false;
                return;
            }
        }
    }

    private void resetFpsMeasurement() {
        measuredFps = 0;
        measuredFpsAt = 0;
        measuredFpsAverage = 0.0;
        recentFpsSamples.clear();
    }

    private boolean cameraSupportsResolution(String cameraId, ResolutionOption resolution) {
        if (rtspCamera == null || resolution == null) return false;
        try {
            for (Size size : rtspCamera.getResolutions(cameraId)) {
                if (size.getWidth() == resolution.width && size.getHeight() == resolution.height) return true;
            }
        } catch (Exception ignored) {
        }
        return false;
    }

    private void addIfSupported(List<Size> supported, int width, int height) {
        for (Size size : supported) {
            if (size.getWidth() == width && size.getHeight() == height) {
                resolutionOptions.add(new ResolutionOption(width, height));
                return;
            }
        }
    }

    private void startPreviewSafely() {
        if (remoteConfigApplying || !desiredCameraAvailable || blackScreenActive || activityDestroyed || thermalStopped || highSpeedProbeRunning || foregroundPending || !activityResumed || rtspCamera == null || !hasCameraPermission() || isStreamingNow() || rtspCamera.isOnPreview()) return;
        try {
            if (selectedCameraId != null) rtspCamera.startPreview(selectedCameraId);
            else rtspCamera.startPreview();
            updateMinimalPreviewBadge();
        } catch (Exception e) {
            status(getString(R.string.ui_preview_error) + safeMessage(e));
        }
    }

    private void startStreaming() {
        if (updateReserved()) { status(getString(R.string.ui_update_reserved)); return; }
        if (activityDestroyed || !activityResumed || !hasCameraPermission() || rtspCamera == null || resolutionOptions.isEmpty() || foregroundPending || highSpeedProbeRunning || isStreamingNow()) return;
        if (thermalStopped || (thermalProtectionSwitch.isChecked() && readThermalLevel() >= 4)) {
            if (readThermalLevel() >= 3) {
                status(getString(R.string.ui_too_hot));
                return;
            }
            thermalStopped = false;
        }
        refreshResolutionOptions();
        refreshFpsOptions();
        if (!backgroundModeSwitch.isChecked()) {
            startStreamingInternal();
            return;
        }
        if (Build.VERSION.SDK_INT >= 33 && checkSelfPermission(Manifest.permission.POST_NOTIFICATIONS) != PackageManager.PERMISSION_GRANTED) {
            requestPermissions(new String[]{Manifest.permission.POST_NOTIFICATIONS}, REQUEST_NOTIFICATION);
            return;
        }
        if (!StreamForegroundService.notificationsAvailable(this)) {
            status(getString(R.string.ui_enable_notifications));
            return;
        }
        foregroundToken = java.util.UUID.randomUUID().toString();
        final String token = foregroundToken;
        foregroundMicRequested = micSwitch.isChecked() && hasAudioPermission();
        foregroundPending = true;
        streamButton.setText(getString(R.string.ui_cancel_start));
        streamButton.setEnabled(true);
        highSpeedTestButton.setEnabled(false);
        status(getString(R.string.ui_service_start));
        Intent service = new Intent(this, StreamForegroundService.class)
                .setAction(StreamForegroundService.ACTION_START)
                .putExtra(StreamForegroundService.EXTRA_TOKEN, token)
                .putExtra(StreamForegroundService.EXTRA_MIC, foregroundMicRequested);
        try {
            if (Build.VERSION.SDK_INT >= 26) startForegroundService(service);
            else startService(service);
            foregroundHandler.postDelayed(() -> {
                if (foregroundPending && token.equals(foregroundToken)) {
                    stopBackgroundSupport();
                    streamButton.setEnabled(cameraReady);
                    status(getString(R.string.ui_service_failed));
                }
            }, 6000L);
        } catch (Exception e) {
            stopBackgroundSupport();
            streamButton.setEnabled(cameraReady);
            status(getString(R.string.ui_service_error) + safeMessage(e));
        }
    }

    private void stopBackgroundSupport() {
        foregroundHandler.removeCallbacksAndMessages(null);
        boolean wasPending = foregroundPending;
        foregroundPending = false;
        if (wasPending && !activityDestroyed) {
            streamButton.setText(getString(R.string.ui_start));
            highSpeedTestButton.setEnabled(cameraReady && !highSpeedProbeRunning);
        }
        if (foregroundToken != null) {
            foregroundToken = null;
            stopService(new Intent(this, StreamForegroundService.class));
        }
    }

    private void startStreamingInternal() {
        if (updateReserved()) { status(getString(R.string.ui_update_reserved)); return; }
        if (activityDestroyed || !activityResumed || !hasCameraPermission() || rtspCamera == null || resolutionOptions.isEmpty() || highSpeedProbeRunning || isStreamingNow()) return;

        ResolutionOption resolution = selectedResolutionOrNull();
        if (!desiredCameraAvailable || resolution == null || !desiredResolutionAvailable || !cameraSupportsResolution(selectedCameraId, resolution)) {
            stopBackgroundSupport();
            exitBlackScreen(false);
            status(getString(R.string.ui_camera_selection_missing));
            return;
        }
        int fps = selectedFpsOrDefault();
        int bitrateMbps = bitrateMbpsForPosition(bitrateSpinner.getSelectedItemPosition());
        int bitrate = bitrateMbps * 1_000_000;
        boolean wantsAudio = micSwitch.isChecked() && hasAudioPermission();
        AudioInputOption selectedAudioInput = selectedAudioInputOrAutomatic();
        if (wantsAudio && selectedAudioInput.isUnavailable()) {
            stopBackgroundSupport();
            exitBlackScreen(false);
            status(getString(R.string.ui_mic_unavailable));
            return;
        }
        if (micSwitch.isChecked() && !wantsAudio) toast(getString(R.string.ui_mic_denied_saved));

        if (fps >= 60 && cameraSupportsHighSpeed(selectedCameraId, resolution)) {
            startHighSpeedStreaming(resolution, bitrateMbps, bitrate, wantsAudio, 60, selectedAudioInput);
            return;
        }

        if (fps >= 60) {
            stopBackgroundSupport();
            exitBlackScreen(false);
            status(getString(R.string.ui_fps60_unavailable));
            return;
        }
        // 30 FPS now uses the same StreamBase renderer as 60 FPS. StreamBase is the RootEncoder
        // path intended for runtime Activity rotation and keeps aspect state synchronized.
        startNormalStreamBaseStreaming(resolution, bitrateMbps, bitrate, wantsAudio, selectedAudioInput);
    }

    private void startNormalStreamBaseStreaming(ResolutionOption resolution, int bitrateMbps, int bitrate,
                                                boolean wantsAudio, AudioInputOption selectedAudioInput) {
        try {
            if (rtspCamera.isOnPreview()) rtspCamera.stopPreview();

            normalStreamSource = new Camera2Source(this);
            CameraOption selectedOption = findCameraOption(selectedCameraId);
            if (selectedOption != null && "Przedni".equals(selectedOption.facingName)) {
                // Camera2Source defaults to BACK. Toggle its initial facing before prepare/start.
                normalStreamSource.switchCamera();
            }

            highSpeedMicSource = wantsAudio ? new MicrophoneSource(MediaRecorder.AudioSource.DEFAULT) : null;
            final long generation = ++streamGeneration;
            highSpeedStream = new RtspServerStream(this, RTSP_PORT, sessionChecker(generation), normalStreamSource, wantsAudio ? highSpeedMicSource : new NoAudioSource());
            highSpeedStream.setVideoCodec(codecSpinner.getSelectedItemPosition() == 1 ? VideoCodec.H265 : VideoCodec.H264);
            highSpeedStream.getStreamClient().setClientListener(sessionClientListener(generation));
            highSpeedStream.getStreamClient().setLogs(false);
            final RtspServerStream sessionOwner = highSpeedStream;
            highSpeedStream.setFpsListener(fpsValue -> runOnUiThread(() -> {
                if (highSpeedStream == sessionOwner) onMeasuredFps(fpsValue);
            }));

            int rotation = CameraHelper.getCameraOrientation(this);
            boolean videoPrepared = highSpeedStream.prepareVideo(
                    resolution.width, resolution.height, bitrate, 30, 1, rotation
            );
            if (!videoPrepared) throw new IllegalStateException(getString(R.string.ui_encoder_reject_30));

            // Key orientation fix: GlStreamInterface updates camera rotation AND portrait state.
            highSpeedStream.getGlInterface().setAspectRatioMode(AspectRatioMode.Adjust);
            highSpeedStream.getGlInterface().setAutoHandleOrientation(true);

            audioWasPrepared = false;
            // StreamBase 2.8.0 always starts its audio encoder. NoAudioSource avoids opening
            // the physical microphone while keeping its required encoder initialization valid.
            boolean audioPrepared = highSpeedStream.prepareAudio(44100, false, 128000);
            if (!audioPrepared) throw new IllegalStateException(getString(R.string.ui_encoder_audio_error));
            if (wantsAudio) {
                audioWasPrepared = true;
                applyPreferredAudioDevice(selectedAudioInput, false);
                highSpeedMicSource.unMute();
            }
            highSpeedStream.getStreamClient().setOnlyVideo(!audioWasPrepared);

            resetFpsMeasurement();
            activeResolution = resolution;
            activeFps = 30;
            preparedFps = 30;
            activeBitrateMbps = bitrateMbps;
            requestedBitrateMbps = bitrateMbps;
            networkTargetMbps = bitrateMbps;
            usingStreamBase = true;
            usingHighSpeedStream = false;

            streamStartedAt = android.os.SystemClock.elapsedRealtime();
            keyframeRecoveryRequested = false;
            sessionMinFps = Integer.MAX_VALUE;
            sessionMaxFps = 0;
            sessionFpsSamples = sessionFpsSum = 0;
            lastClientUiAt = 0;
            highSpeedStream.startStream();
            if (!blackScreenActive && !noPreviewSwitch.isChecked() && foregroundToken == null) highSpeedStream.startPreview(previewView, true);

            if (selectedCameraId != null) {
                final String targetId = selectedCameraId;
                sessionHandler.postDelayed(() -> selectExactNormalStreamCamera(targetId, generation), 320L);
            }

            setStreamingUi(true);
            sessionHandler.removeCallbacks(sessionHealthTick);
            sessionHandler.postDelayed(sessionHealthTick, 3000L);
            streamButton.setText(getString(R.string.ui_stop));
            updateMinimalPreviewBadge();
            updateRtspUrl();
            updateClientCount();
            updateCameraDiagnostics();
            updateFpsDiagnostics();
            updateLiveControlsStatus();
            status(getString(R.string.ui_fps30_active));
        } catch (Exception e) {
            cleanupHighSpeedStream();
            activeResolution = null; activeFps = 0; preparedFps = 0;
            activeBitrateMbps = requestedBitrateMbps = networkTargetMbps = 0;
            streamStartedAt = 0;
            audioWasPrepared = false;
            exitBlackScreen(false);
            status(getString(R.string.ui_fps30_failed) + safeMessage(e));
            streamButton.setText(getString(R.string.ui_start));
            setStreamingUi(false);
            startPreviewSafely();
        }
    }

    private void selectExactNormalStreamCamera(String targetId, long generation) {
        try {
            if (activityDestroyed || generation != streamGeneration || !targetId.equals(selectedCameraId)
                    || !usingStreamBase || usingHighSpeedStream || normalStreamSource == null || !isStreamingNow()) return;
            normalStreamSource.openCameraId(targetId);
            if (highSpeedStream != null && highSpeedStream.isStreaming()) highSpeedStream.requestKeyframe();
        } catch (Exception ignored) { }
    }

    private void startHighSpeedStreaming(ResolutionOption resolution, int bitrateMbps, int bitrate, boolean wantsAudio,
                                        int outputFps, AudioInputOption selectedAudioInput) {
        try {
            if (rtspCamera.isOnPreview()) rtspCamera.stopPreview();

            int iso = manualExposureSwitch.isChecked() ? ISO_VALUES[Math.max(0, isoSpinner.getSelectedItemPosition())] : 0;
            long exposureNs = manualExposureSwitch.isChecked() ? EXPOSURE_NS[Math.max(0, exposureSpinner.getSelectedItemPosition())] : 0L;
            highSpeedSource = new HighSpeedCamera2Source(this, selectedCameraId, fixed60Switch.isChecked(), iso, exposureNs, evSpinner.getSelectedItemPosition() - 2, adaptiveExposureSwitch.isChecked(), WB_MODES[Math.max(0, whiteBalanceSpinner.getSelectedItemPosition())], ZOOM_VALUES[Math.max(0, zoomSpinner.getSelectedItemPosition())], stabilizationSwitch.isChecked(), FOCUS_DIOPTERS[Math.max(0, focusDistanceSpinner.getSelectedItemPosition())]);
            highSpeedMicSource = wantsAudio ? new MicrophoneSource(MediaRecorder.AudioSource.DEFAULT) : null;
            final long generation = ++streamGeneration;
            highSpeedStream = new RtspServerStream(this, RTSP_PORT, sessionChecker(generation), highSpeedSource, wantsAudio ? highSpeedMicSource : new NoAudioSource());
            highSpeedStream.setVideoCodec(codecSpinner.getSelectedItemPosition() == 1 ? VideoCodec.H265 : VideoCodec.H264);
            highSpeedStream.getStreamClient().setClientListener(sessionClientListener(generation));
            highSpeedStream.getStreamClient().setLogs(false);
            final RtspServerStream sessionOwner = highSpeedStream;
            highSpeedStream.setFpsListener(fpsValue -> runOnUiThread(() -> {
                if (highSpeedStream == sessionOwner) onMeasuredFps(fpsValue);
            }));

            int rotation = CameraHelper.getCameraOrientation(this);
            boolean videoPrepared = highSpeedStream.prepareVideo(
                    resolution.width, resolution.height, bitrate, 60, 1, rotation
            );
            if (!videoPrepared) throw new IllegalStateException(getString(R.string.ui_encoder_reject_60));

            highSpeedStream.getGlInterface().setAspectRatioMode(AspectRatioMode.Adjust);
            highSpeedStream.getGlInterface().setAutoHandleOrientation(true);

            audioWasPrepared = false;
            // StreamBase 2.8.0 always starts its audio encoder. NoAudioSource avoids opening
            // the physical microphone while keeping its required encoder initialization valid.
            boolean audioPrepared = highSpeedStream.prepareAudio(44100, false, 128000);
            if (!audioPrepared) throw new IllegalStateException(getString(R.string.ui_encoder_audio_error));
            if (wantsAudio) {
                audioWasPrepared = true;
                applyPreferredAudioDevice(selectedAudioInput, false);
                highSpeedMicSource.unMute();
            }
            highSpeedStream.getStreamClient().setOnlyVideo(!audioWasPrepared);

            resetFpsMeasurement();
            activeResolution = resolution;
            activeFps = outputFps;
            preparedFps = 60;
            activeBitrateMbps = bitrateMbps;
            requestedBitrateMbps = bitrateMbps;
            networkTargetMbps = bitrateMbps;
            usingStreamBase = true;
            usingHighSpeedStream = true;

            // autoHandle=true keeps the preview resolution synchronized across Activity rotation.
            streamStartedAt = android.os.SystemClock.elapsedRealtime();
            keyframeRecoveryRequested = false;
            sessionMinFps = Integer.MAX_VALUE;
            sessionMaxFps = 0;
            sessionFpsSamples = sessionFpsSum = 0;
            lastClientUiAt = 0;
            highSpeedStream.startStream();
            if (!blackScreenActive && !noPreviewSwitch.isChecked() && foregroundToken == null) highSpeedStream.startPreview(previewView, true);
            highSpeedStream.getGlInterface().forceFpsLimit(outputFps);

            setStreamingUi(true);
            sessionHandler.removeCallbacks(sessionHealthTick);
            sessionHandler.postDelayed(sessionHealthTick, 3000L);
            streamButton.setText(getString(R.string.ui_stop));
            updateMinimalPreviewBadge();
            updateRtspUrl();
            updateClientCount();
            updateCameraDiagnostics();
            updateFpsDiagnostics();
            updateLiveControlsStatus();
            status(outputFps + " FPS: uruchamianie aparatu.");
            sessionHandler.postDelayed(() -> {
                if (generation != streamGeneration || highSpeedSource == null || !isStreamingNow()) return;
                if (highSpeedSource.isSamsungNative60Active()) {
                    status(getString(R.string.ui_native_active));
                } else {
                    status(getString(R.string.ui_native_unconfirmed));
                }
            }, 1200L);
        } catch (Exception e) {
            cleanupHighSpeedStream();
            activeResolution = null; activeFps = 0; preparedFps = 0;
            activeBitrateMbps = requestedBitrateMbps = networkTargetMbps = 0;
            streamStartedAt = 0;
            audioWasPrepared = false;
            exitBlackScreen(false);
            status(getString(R.string.ui_hs_start_fail) + outputFps + " FPS High-Speed: " + safeMessage(e));
            streamButton.setText(getString(R.string.ui_start));
            setStreamingUi(false);
            startPreviewSafely();
        }
    }

    private void stopStreaming() {
        if (usingStreamBase) {
            cleanupHighSpeedStream();
        } else if (rtspCamera != null) {
            try { if (rtspCamera.isStreaming()) rtspCamera.stopStream(); } catch (Exception ignored) { }
        }
        usingStreamBase = false;
        usingHighSpeedStream = false;
        activeResolution = null;
        activeFps = 0;
        preparedFps = 0;
        activeBitrateMbps = 0;
        requestedBitrateMbps = 0;
        networkTargetMbps = 0;
        streamStartedAt = 0;
        resetFpsMeasurement();
        audioWasPrepared = false;
        streamButton.setText(getString(R.string.ui_start));
        updateMinimalPreviewBadge();
        setStreamingUi(false);
        updateClientCount();
        refreshResolutionOptions();
        refreshFpsOptions();
        updateCameraDiagnostics();
        status(getString(R.string.ui_camera_stopped));
        startPreviewSafely();
    }

    private void cleanupHighSpeedStream() {
        if (highSpeedStream != null && streamStartedAt > 0) {
            try { lastSessionDiagnostic = diagnosticSnapshot(); } catch (Exception ignored) { }
        }
        thermalHandler.removeCallbacksAndMessages(null);
        thermalPolicy = null;
        congestionPolicy = null;
        networkProbe = "inactive";
        powerPolicy = null;
        powerSampleAt = -1;
        powerAction = "";
        thermalAction = "";
        ++streamGeneration;
        sessionHandler.removeCallbacksAndMessages(null);
        RtspServerStream retiring = highSpeedStream;
        highSpeedStream = null;
        try { if (retiring != null) retiring.getStreamClient().setClientListener(null); } catch (Exception ignored) { }
        try { if (retiring != null && retiring.isOnPreview()) retiring.stopPreview(); } catch (Exception ignored) { }
        try { if (retiring != null && retiring.isStreaming()) retiring.stopStream(); } catch (Exception ignored) { }
        try { if (retiring != null) retiring.release(); } catch (Exception ignored) { }
        highSpeedSource = null;
        normalStreamSource = null;
        highSpeedMicSource = null;
        usingStreamBase = false;
        usingHighSpeedStream = false;
        stopBackgroundSupport();
    }

    private void setStreamingUi(boolean streaming) {
        // Camera, bitrate and microphone stay live. FPS is also live for a session prepared at 60.
        cameraSpinner.setEnabled(cameraReady);
        profileSpinner.setEnabled(!streaming);
        applyProfileButton.setEnabled(!streaming);
        resolutionSpinner.setEnabled(!streaming);
        fpsSpinner.setEnabled(!streaming || usingHighSpeedStream);
        bitrateSpinner.setEnabled(cameraReady);
        micSwitch.setEnabled(hasAudioPermission() && (!streaming || audioWasPrepared));
        micDeviceSpinner.setEnabled(hasAudioPermission() && (!streaming || (usingStreamBase && audioWasPrepared)));
        highSpeedTestButton.setEnabled(!streaming && !highSpeedProbeRunning && cameraReady);
        fixed60Switch.setEnabled(!streaming);
        noPreviewSwitch.setEnabled(!streaming);
        backgroundModeSwitch.setEnabled(!streaming);
        thermalProtectionSwitch.setEnabled(!streaming && Build.VERSION.SDK_INT >= 29);
        codecSpinner.setEnabled(!streaming);
        whiteBalanceSpinner.setEnabled(!streaming);
        zoomSpinner.setEnabled(!streaming);
        stabilizationSwitch.setEnabled(!streaming);
        focusDistanceSpinner.setEnabled(!streaming);
        autoBitrateSwitch.setEnabled(!streaming);
        updateExposureControls(streaming);
        dimScreenSwitch.setEnabled(true);
        applyScreenDim();
        updateKeepScreenOn();
        thermalHandler.removeCallbacks(thermalTick);
        thermalPolicy = streaming && Build.VERSION.SDK_INT >= 29 && thermalProtectionSwitch.isChecked() ? new ThermalPolicy() : null;
        congestionPolicy = streaming && autoBitrateSwitch.isChecked() ? new CongestionPolicy() : null;
        networkProbe = "inactive";
        powerPolicy = thermalPolicy != null ? new PowerPolicy() : null;
        powerSampleAt = -1;
        powerAction = "";
        if (thermalPolicy != null || congestionPolicy != null) thermalHandler.post(thermalTick);
    }

    private void updateExposureControls(boolean streaming) {
        manualExposureSwitch.setEnabled(!streaming);
        isoSpinner.setEnabled(!streaming && manualExposureSwitch.isChecked());
        exposureSpinner.setEnabled(!streaming && manualExposureSwitch.isChecked());
        evSpinner.setEnabled(!streaming && !manualExposureSwitch.isChecked());
        adaptiveExposureSwitch.setEnabled(!streaming && !manualExposureSwitch.isChecked());
    }

    private void applyEncoderBitrate(int mbps) {
        if (mbps == activeBitrateMbps) return;
        if (usingStreamBase && highSpeedStream != null) highSpeedStream.setVideoBitrateOnFly(mbps * 1_000_000);
        else rtspCamera.setVideoBitrateOnFly(mbps * 1_000_000);
        activeBitrateMbps = mbps;
    }

    private int readThermalLevel() {
        if (Build.VERSION.SDK_INT < 29) return -1;
        android.os.PowerManager manager = (android.os.PowerManager) getSystemService(Context.POWER_SERVICE);
        return manager == null ? -1 : manager.getCurrentThermalStatus();
    }

    private String thermalStatusText() {
        int level = thermalPolicy == null ? readThermalLevel() : thermalLevel;
        if (level < 0) return "";
        String[] labels = {getString(R.string.ui_thermal_none), getString(R.string.ui_thermal_light), getString(R.string.ui_thermal_moderate), getString(R.string.ui_thermal_severe), getString(R.string.ui_thermal_critical), getString(R.string.ui_thermal_emergency), getString(R.string.ui_thermal_shutdown)};
        return getString(R.string.ui_thermal_label) + (level < labels.length ? labels[level] : level)
                + (thermalAction.isEmpty() ? "" : " | " + thermalAction);
    }

    private void updateKeepScreenOn() {
        if (!blackScreenActive && isStreamingNow() && foregroundToken != null) {
            getWindow().clearFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
        } else {
            getWindow().addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
        }
    }

    private void enterBlackScreen() {
        if (!activityResumed || activityDestroyed || blackScreenActive || highSpeedProbeRunning || foregroundPending) return;
        View decor = getWindow().getDecorView();
        savedSystemUiFlags = decor.getSystemUiVisibility();
        savedStatusBarColor = getWindow().getStatusBarColor();
        savedNavigationBarColor = getWindow().getNavigationBarColor();
        blackScreenActive = true;
        // This is a local display layer, never part of the encoded camera image.
        blackScreenOverlay.setVisibility(View.VISIBLE);
        blackScreenOverlay.bringToFront();
        blackScreenOverlay.requestFocus();
        getWindow().setStatusBarColor(android.graphics.Color.BLACK);
        getWindow().setNavigationBarColor(android.graphics.Color.BLACK);
        decor.setSystemUiVisibility(savedSystemUiFlags
                | View.SYSTEM_UI_FLAG_FULLSCREEN
                | View.SYSTEM_UI_FLAG_HIDE_NAVIGATION
                | View.SYSTEM_UI_FLAG_IMMERSIVE_STICKY);
        updateKeepScreenOn();
        applyScreenDim();
        // StreamBase supports detaching the local preview while the encoder keeps running.
        // Do not use the legacy Camera2 stopPreview API on an active stream.
        if (isStreamingNow() && usingStreamBase && highSpeedStream != null) {
            try { if (highSpeedStream.isOnPreview()) highSpeedStream.stopPreview(); }
            catch (Exception e) { status(getString(R.string.ui_black_preview_error) + safeMessage(e)); }
        } else if (!isStreamingNow() && rtspCamera != null) {
            try { if (rtspCamera.isOnPreview()) rtspCamera.stopPreview(); } catch (Exception ignored) { }
        }
    }

    private void exitBlackScreen(boolean restorePreview) {
        if (!blackScreenActive) return;
        blackScreenActive = false;
        blackScreenOverlay.setVisibility(View.GONE);
        getWindow().getDecorView().setSystemUiVisibility(savedSystemUiFlags);
        getWindow().setStatusBarColor(savedStatusBarColor);
        getWindow().setNavigationBarColor(savedNavigationBarColor);
        updateKeepScreenOn();
        applyScreenDim();
        if (restorePreview && activityResumed) {
            updateFpsDiagnostics();
            updateMinimalPreviewBadge();
            updateClientCount();
            if (!isStreamingNow()) startPreviewSafely();
            else if (highSpeedStream != null && !noPreviewSwitch.isChecked() && foregroundToken == null
                    && previewView.getHolder().getSurface().isValid()) {
                try { if (!highSpeedStream.isOnPreview()) highSpeedStream.startPreview(previewView, true); }
                catch (Exception e) { status(getString(R.string.ui_restore_preview_error) + safeMessage(e)); }
            }
        }
    }

    private void applyScreenDim() {
        WindowManager.LayoutParams params = getWindow().getAttributes();
        float brightness = blackScreenActive || (dimScreenSwitch != null && dimScreenSwitch.isChecked() && isStreamingNow())
                ? 0.01f : WindowManager.LayoutParams.BRIGHTNESS_OVERRIDE_NONE;
        if (params.screenBrightness != brightness) {
            params.screenBrightness = brightness;
            getWindow().setAttributes(params);
        }
    }

    private int bitrateMbpsForPosition(int position) {
        if (position < 0 || position >= BITRATE_MBPS.length) return BITRATE_MBPS[DEFAULT_BITRATE_INDEX];
        return BITRATE_MBPS[position];
    }

    private void updateLiveControlsStatus() {
        updateMinimalPreviewBadge();
    }

    private void updateCameraDiagnostics() {
        CameraOption option = findCameraOption(selectedCameraId);
        if (option == null || cameraDiagnosticsText == null) return;

        StringBuilder text = new StringBuilder();
        text.append("Camera2: ID ").append(option.id)
                .append(" • LENS_FACING=").append(option.facingName.toUpperCase(Locale.US));
        if (option.focals != null && option.focals.length > 0) {
            text.append(getString(R.string.ui_diag_focal)).append(formatFocals(option.focals));
        }
        if (!option.physicalIds.isEmpty()) {
            text.append("\n" + getString(R.string.ui_diag_physical)).append(String.join(", ", option.physicalIds));
        } else {
            text.append("\n" + getString(R.string.ui_diag_physical_none));
        }
        text.append("\nAE FPS: ").append(formatRanges(option.aeRanges));
        ResolutionOption diagResolution = activeResolution != null ? activeResolution : selectedResolutionOrNull();
        if (diagResolution != null) {
            double maxFps = maxFpsFromMinFrameDuration(option.id, diagResolution);
            text.append("\n").append(diagResolution).append(getString(R.string.ui_diag_limit))
                    .append(maxFps > 0.0 ? String.format(Locale.US, "%.1f FPS", maxFps) : getString(R.string.ui_diag_no_data));
            text.append(" • 60 FPS normal ")
                    .append(cameraSupportsFpsForResolution(option.id, diagResolution, 60) ? getString(R.string.ui_diag_available) : getString(R.string.ui_diag_unavailable));
            if (cameraSupportsHighSpeed(option.id, diagResolution)) text.append(getString(R.string.ui_diag_hs_available));
        }
        text.append("\n").append(highSpeedDiagnostics(option.id, diagResolution));
        if (activeResolution != null) {
            text.append("\n" + getString(R.string.ui_diag_session)).append(preparedFps).append(getString(R.string.ui_diag_selected)).append(activeFps).append(" FPS");
        }
        cameraDiagnosticsText.setText(text.toString());
    }

    private boolean encoderFpsFresh() {
        return measuredFpsAt > 0 && android.os.SystemClock.elapsedRealtime() - measuredFpsAt < 3000L;
    }

    private void updateFpsDiagnostics() {
        if (fpsDiagnosticsText == null) return;
        int requested = activeFps > 0 ? activeFps : desiredFps;
        if (isStreamingNow()) {
            boolean fresh = encoderFpsFresh();
            String measured = !fresh ? "—" : String.format(Locale.US, "%.1f", measuredFpsAverage);
            String verdict = "";
            if (!fresh) verdict = getString(R.string.ui_diag_no_encoder);
            else if (recentFpsSamples.size() >= 3) {
                if (requested >= 60) {
                    verdict = measuredFpsAverage >= 55.0 ? getString(R.string.ui_diag_near_60) : getString(R.string.ui_diag_below_60);
                } else if (requested == 30) {
                    verdict = measuredFpsAverage >= 27.0 ? " • ✅ 30 FPS" : getString(R.string.ui_diag_below_30);
                }
            }
            String diagnostics = getString(R.string.ui_diag_selected_fps) + desiredFps + getString(R.string.ui_diag_session_fps) + requested + getString(R.string.ui_diag_encoder_fps)
                    + (!fresh ? "—" : Integer.toString(measuredFps))
                    + getString(R.string.ui_diag_average) + measured + " | bitrate: " + activeBitrateMbps + " Mbps"
                    + (requestedBitrateMbps != activeBitrateMbps ? getString(R.string.ui_diag_target) + requestedBitrateMbps + ")" : "")
                    + (congestionPolicy != null && networkTargetMbps < requestedBitrateMbps ? getString(R.string.ui_diag_queue) + networkTargetMbps : "")
                    + (highSpeedSource != null ? (highSpeedSource.isSamsungNative60Active()
                        ? getString(R.string.ui_diag_native) : getString(R.string.ui_diag_native_off)) : "")
                    + verdict + thermalStatusText()
                    + (highSpeedSource != null ? "\n" + highSpeedSource.getSensorTelemetry()
                        + " | " + highSpeedSource.getModeStatus()
                        + (highSpeedSource.getImageControlsStatus().isEmpty() ? "" : "\n" + highSpeedSource.getImageControlsStatus())
                        + (manualExposureSwitch.isChecked() ? "\n" + highSpeedSource.getManualStatus() : "")
                        + (adaptiveExposureSwitch.isChecked() && !manualExposureSwitch.isChecked() ? "\n" + highSpeedSource.getAdaptiveStatus() : "") : "");
            if (!android.text.TextUtils.equals(fpsDiagnosticsText.getText(), diagnostics)) fpsDiagnosticsText.setText(diagnostics);
        } else {
            ResolutionOption resolution = selectedResolutionOrNull();
            boolean hs60 = resolution != null && cameraSupportsHighSpeed(selectedCameraId, resolution);
            if (!desiredCameraAvailable || !desiredResolutionAvailable) fpsDiagnosticsText.setText(getString(R.string.ui_saved_selection_unavailable));
            else if (hs60) fpsDiagnosticsText.setText(getString(R.string.ui_diag_choice) + desiredFps + getString(R.string.ui_diag_choice_hs));
            else fpsDiagnosticsText.setText(getString(R.string.ui_diag_choice) + desiredFps + getString(R.string.ui_diag_choice_no_hs));
        }
    }

    private CameraOption findCameraOption(String cameraId) {
        if (cameraId == null) return null;
        for (CameraOption option : cameraOptions) {
            if (cameraId.equals(option.id)) return option;
        }
        return null;
    }

    // Internal facing names remain unchanged for camera selection and USB compatibility.
    private String displayFacing(String facing) {
        switch (facing) {
            case "Przedni": return getString(R.string.ui_facing_front);
            case "Tylny": return getString(R.string.ui_facing_back);
            case "Zewnętrzny": return getString(R.string.ui_facing_external);
            case "Niedostępny": return getString(R.string.ui_facing_unavailable);
            default: return getString(R.string.ui_facing_unknown);
        }
    }

    private String facingName(Integer facing) {
        if (facing != null && facing == CameraCharacteristics.LENS_FACING_FRONT) return "Przedni";
        if (facing != null && facing == CameraCharacteristics.LENS_FACING_BACK) return "Tylny";
        if (facing != null && facing == CameraCharacteristics.LENS_FACING_EXTERNAL) return "Zewnętrzny";
        return "Nieznany";
    }

    private String formatFocals(float[] focals) {
        if (focals == null || focals.length == 0) return "—";
        StringBuilder b = new StringBuilder();
        for (int i = 0; i < focals.length; i++) {
            if (i > 0) b.append("/");
            b.append(String.format(Locale.US, "%.1f mm", focals[i]));
        }
        return b.toString();
    }

    private String formatRanges(Range<Integer>[] ranges) {
        if (ranges == null || ranges.length == 0) return getString(R.string.ui_diag_no_data);
        List<String> values = new ArrayList<>();
        for (Range<Integer> range : ranges) {
            if (range != null) values.add(range.getLower() + "–" + range.getUpper());
        }
        return values.isEmpty() ? getString(R.string.ui_diag_no_data) : String.join(", ", values);
    }

    private void updateRtspUrl() {
        String ip = findLocalIpv4();
        urlText.setText("rtsp://" + ip + ":" + RTSP_PORT + "/");
    }

    private String findLocalIpv4() {
        String fallback = null;
        try {
            Enumeration<NetworkInterface> interfaces = NetworkInterface.getNetworkInterfaces();
            if (interfaces == null) return "0.0.0.0";
            for (NetworkInterface networkInterface : Collections.list(interfaces)) {
                if (!networkInterface.isUp() || networkInterface.isLoopback()) continue;
                Enumeration<InetAddress> addresses = networkInterface.getInetAddresses();
                for (InetAddress address : Collections.list(addresses)) {
                    if (!(address instanceof Inet4Address) || address.isLoopbackAddress()) continue;
                    String host = address.getHostAddress();
                    String name = networkInterface.getName() == null ? "" : networkInterface.getName().toLowerCase(Locale.US);
                    if (name.startsWith("wlan") || name.startsWith("wifi")) return host;
                    if (address.isSiteLocalAddress() && fallback == null) fallback = host;
                }
            }
        } catch (Exception ignored) {
        }
        return fallback != null ? fallback : "0.0.0.0";
    }

    private boolean hasCameraPermission() {
        return checkSelfPermission(Manifest.permission.CAMERA) == PackageManager.PERMISSION_GRANTED;
    }

    private boolean hasAudioPermission() {
        return checkSelfPermission(Manifest.permission.RECORD_AUDIO) == PackageManager.PERMISSION_GRANTED;
    }

    private boolean isStreamingNow() {
        if (usingStreamBase) return highSpeedStream != null && highSpeedStream.isStreaming();
        return rtspCamera != null && rtspCamera.isStreaming();
    }

    private int currentClientCount() {
        try {
            if (usingStreamBase && highSpeedStream != null) return highSpeedStream.getStreamClient().getNumClients();
            if (rtspCamera != null) return rtspCamera.getStreamClient().getNumClients();
        } catch (Exception ignored) { }
        return 0;
    }

    private void onMeasuredFps(int fps) {
        if (!isStreamingNow()) return;
        measuredFps = fps;
        measuredFpsAt = android.os.SystemClock.elapsedRealtime();
        if (fps > 0) keyframeRecoveryRequested = false;
        sessionMinFps = Math.min(sessionMinFps, fps);
        sessionMaxFps = Math.max(sessionMaxFps, fps);
        sessionFpsSamples++;
        sessionFpsSum += fps;
        recentFpsSamples.add(fps);
        measuredFpsAverage = recentFpsSamples.average();
        if (activityResumed && !blackScreenActive) {
            updateFpsDiagnostics();
            updateLiveControlsStatus();
        }
    }

    private void updateClientCount() {
        int clients = currentClientCount();
        String label = getString(R.string.ui_client_count) + clients;
        if (!android.text.TextUtils.equals(clientText.getText(), label)) clientText.setText(label);
    }

    private void status(String message) {
        runOnUiThread(() -> { if (!activityDestroyed) statusText.setText(message); });
    }

    private void toast(String message) {
        runOnUiThread(() -> Toast.makeText(this, message, Toast.LENGTH_SHORT).show());
    }

    private String safeMessage(Throwable t) {
        String message = t.getMessage();
        return message == null || message.trim().isEmpty() ? t.getClass().getSimpleName() : message;
    }

    @Override
    public void surfaceCreated(SurfaceHolder holder) {
    }

    @Override
    public void surfaceChanged(SurfaceHolder holder, int format, int width, int height) {
        startPreviewSafely();
    }

    @Override
    public void surfaceDestroyed(SurfaceHolder holder) {
        if (usingStreamBase) {
            // StreamBase owns this SurfaceView callback when startPreview(..., true) is used.
            return;
        }
        if (rtspCamera == null) return;
        try {
            if (rtspCamera.isStreaming()) rtspCamera.stopStream();
            if (rtspCamera.isOnPreview()) rtspCamera.stopPreview();
        } catch (Exception ignored) { }
    }

    private void restartIdlePreviewAfterRotation() {
        if (usingStreamBase || isStreamingNow() || rtspCamera == null || !hasCameraPermission()) return;
        try {
            if (rtspCamera.isOnPreview()) rtspCamera.stopPreview();
        } catch (Exception ignored) { }
        startPreviewSafely();
    }

    private void finishPanelReflowWhenReady(int token, boolean expectedPortrait, boolean wasVisible, int attempt) {
        if (token != panelReflowToken || rootLayout == null) return;
        int width = rootLayout.getWidth();
        int height = rootLayout.getHeight();
        boolean valid = width > 0 && height > 0;
        boolean portraitNow = valid && height >= width;

        if ((!valid || portraitNow != expectedPortrait) && attempt < 8) {
            rootLayout.postDelayed(
                    () -> finishPanelReflowWhenReady(token, expectedPortrait, wasVisible, attempt + 1),
                    40L
            );
            return;
        }

        updatePanelLayout();
        updateMinimalPreviewBadge();
        if (controlsPanel != null && wasVisible && controlsVisible) {
            controlsPanel.setTranslationX(0f);
            controlsPanel.setTranslationY(0f);
            controlsPanel.setAlpha(1f);
            controlsPanel.setVisibility(View.VISIBLE);
        }
    }

    @Override
    public void onConfigurationChanged(Configuration newConfig) {
        super.onConfigurationChanged(newConfig);

        final boolean wasVisible = controlsVisible;
        final boolean expectedPortrait = newConfig.orientation == Configuration.ORIENTATION_PORTRAIT;
        final int token = ++panelReflowToken;

        // Hide the sheet during Android's rotation animation. It is revealed only after the root
        // view reports the final orientation, already pinned to the correct bottom/right edge.
        if (controlsPanel != null) {
            controlsPanel.animate().cancel();
            controlsPanel.setTranslationX(0f);
            controlsPanel.setTranslationY(0f);
            controlsPanel.setAlpha(1f);
            if (wasVisible) controlsPanel.setVisibility(View.INVISIBLE);
        }
        panelDragging = false;
        lastRootLayoutWidth = -1;
        lastRootLayoutHeight = -1;

        if (rootLayout != null) {
            rootLayout.post(() -> finishPanelReflowWhenReady(token, expectedPortrait, wasVisible, 0));

            // Camera2Base is only the idle-preview path. Recreate it after the rotated Surface is
            // committed so width/height are swapped by Camera2Base correctly. Active RTSP uses
            // StreamBase auto orientation and is never restarted here.
            if (!usingStreamBase && !isStreamingNow()) {
                rootLayout.postDelayed(this::restartIdlePreviewAfterRotation, 180L);
            }
        }
    }

    @Override
    public void onBackPressed() {
        if (blackScreenActive) { exitBlackScreen(true); return; }
        long now = android.os.SystemClock.elapsedRealtime();
        if (controlsVisible) {
            // First back gesture while the sheet is open only minimizes the sheet.
            collapseControlsAnimated();
            lastBackAtMs = 0L;
            return;
        }
        // Only the clean camera screen uses double-back-to-exit.
        if (now - lastBackAtMs < 2200L) {
            super.onBackPressed();
        } else {
            lastBackAtMs = now;
            toast(getString(R.string.ui_back_exit));
        }
    }

    @Override
    protected void onResume() {
        super.onResume();
        activityResumed = true;
        if (isStreamingNow()) { updateFpsDiagnostics(); updateLiveControlsStatus(); updateClientCount(); }
        if (cameraReady) startPreviewSafely();
    }

    @Override
    protected void onPause() {
        activityResumed = false;
        exitBlackScreen(false);
        super.onPause();
    }

    @Override
    protected void onStop() {
        if (highSpeedProbeRunning) cancelProbe();
        if (foregroundPending) {
            stopBackgroundSupport();
            streamButton.setEnabled(cameraReady);
        }
        if (foregroundToken == null && (isStreamingNow() || highSpeedStream != null)) stopStreaming();
        if (!isStreamingNow() && rtspCamera != null) {
            try { if (rtspCamera.isOnPreview()) rtspCamera.stopPreview(); } catch (Exception ignored) { }
        }
        super.onStop();
    }

    @Override
    protected void onDestroy() {
        activityDestroyed = true;
        activityResumed = false;
        cancelProbe();
        cleanupHighSpeedStream();
        if (audioManager != null && audioDeviceCallback != null) {
            try { audioManager.unregisterAudioDeviceCallback(audioDeviceCallback); } catch (Exception ignored) { }
        }
        if (rtspCamera != null) {
            try {
                if (rtspCamera.isStreaming()) rtspCamera.stopStream();
                if (rtspCamera.isOnPreview()) rtspCamera.stopPreview();
                rtspCamera.setFpsListener(null);
            } catch (Exception ignored) { }
        }
        stopBackgroundSupport();
        if (usbControlRegistered) {
            unregisterReceiver(usbControlReceiver);
            usbControlRegistered = false;
        }
        if (foregroundReceiverRegistered) {
            unregisterReceiver(foregroundReceiver);
            foregroundReceiverRegistered = false;
        }
        super.onDestroy();
    }

    @Override
    public void onConnectionStarted(String url) {
        status(getString(R.string.ui_rtsp_start));
    }

    @Override
    public void onConnectionSuccess() {
        status(getString(R.string.ui_rtsp_wait));
    }

    @Override
    public void onConnectionFailed(String reason) {
        runOnUiThread(() -> {
            exitBlackScreen(false);
            statusText.setText(getString(R.string.ui_rtsp_error) + reason);
            if (usingStreamBase) cleanupHighSpeedStream();
            else if (rtspCamera != null && rtspCamera.isStreaming()) {
                try { rtspCamera.stopStream(); } catch (Exception ignored) { }
            }
            activeResolution = null;
            activeFps = 0;
            preparedFps = 0;
            activeBitrateMbps = 0;
            requestedBitrateMbps = networkTargetMbps = 0;
            streamStartedAt = 0;
            resetFpsMeasurement();
            audioWasPrepared = false;
            streamButton.setText(getString(R.string.ui_start));
            updateMinimalPreviewBadge();
            setStreamingUi(false);
            updateFpsDiagnostics();
            startPreviewSafely();
        });
    }

    @Override
    public void onDisconnect() {
        runOnUiThread(this::updateClientCount);
    }

    @Override
    public void onAuthError() {
        status(getString(R.string.ui_rtsp_auth_error));
    }

    @Override
    public void onAuthSuccess() {
        status(getString(R.string.ui_rtsp_auth_ok));
    }

    @Override
    public void onNewBitrate(long bitrate) {
        runOnUiThread(() -> {
            if (activityResumed && !blackScreenActive && isStreamingNow()) updateLiveControlsStatus();
        });
    }

    @Override
    public void onClientConnected(ServerClient client) {
        runOnUiThread(() -> {
            updateClientCount();
            statusText.setText(getString(R.string.ui_receiver_connected));
            if (highSpeedStream != null && highSpeedStream.isStreaming()) {
                try { highSpeedStream.requestKeyframe(); } catch (Exception ignored) { }
            }
        });
    }

    @Override
    public void onClientDisconnected(ServerClient client) {
        runOnUiThread(() -> {
            updateClientCount();
            statusText.setText(getString(R.string.ui_client_disconnected));
        });
    }

    @Override
    public void onClientNewBitrate(long bitrate, ServerClient client) {
        runOnUiThread(() -> {
            long now = android.os.SystemClock.elapsedRealtime();
            if (!activityResumed || blackScreenActive || !isStreamingNow() || now - lastClientUiAt < 1000) return;
            lastClientUiAt = now;
            clientText.setText(String.format(
                    Locale.US,
                    getString(R.string.ui_client_rate),
                    currentClientCount(),
                    bitrate / 1_000_000.0
            ));
        });
    }

    private static final class CameraOption {
        final String id;
        final String label;
        final String facingName;
        final float[] focals;
        final Set<String> physicalIds;
        final Range<Integer>[] aeRanges;

        CameraOption(String id, String label, String facingName, float[] focals, Set<String> physicalIds, Range<Integer>[] aeRanges) {
            this.id = id;
            this.label = label;
            this.facingName = facingName;
            this.focals = focals == null ? null : Arrays.copyOf(focals, focals.length);
            this.physicalIds = new HashSet<>(physicalIds);
            this.aeRanges = aeRanges == null ? null : Arrays.copyOf(aeRanges, aeRanges.length);
        }
    }

    private static final class AudioInputOption {
        final AudioDeviceInfo device;
        final String label;
        final String key;

        AudioInputOption(AudioDeviceInfo device, String label) {
            this(device, label, device == null ? "auto" : device.getType() + ":"
                    + (Build.VERSION.SDK_INT >= 28 ? device.getAddress() : "") + ":" + device.getProductName());
        }

        AudioInputOption(AudioDeviceInfo device, String label, String key) {
            this.device = device;
            this.label = label;
            this.key = key;
        }

        static AudioInputOption automatic(String label) {
            return new AudioInputOption(null, label);
        }

        boolean isAutomatic() {
            return "auto".equals(key);
        }

        boolean isUnavailable() { return device == null && !isAutomatic(); }
    }

    private static final class ResolutionOption {
        final int width;
        final int height;

        ResolutionOption(int width, int height) {
            this.width = width;
            this.height = height;
        }

        @Override
        public String toString() {
            return width + "×" + height;
        }
    }
}
