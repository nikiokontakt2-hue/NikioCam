package com.wificamobs.app;

import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.app.Service;
import android.content.Context;
import android.content.Intent;
import android.content.pm.ServiceInfo;
import android.os.Build;
import android.os.IBinder;
import android.os.PowerManager;

/** Opt-in foreground support for the Activity-owned camera session. Never restarts recording. */
public final class StreamForegroundService extends Service {
    static final String ACTION_START = "com.wificamobs.app.stream.START";
    static final String ACTION_STOP = "com.wificamobs.app.stream.STOP";
    static final String ACTION_READY = "com.wificamobs.app.stream.READY";
    static final String ACTION_ENDED = "com.wificamobs.app.stream.ENDED";
    static final String EXTRA_TOKEN = "token";
    static final String EXTRA_MIC = "mic";
    static final String EXTRA_ERROR = "error";
    private static final String CHANNEL = "nikio_camera_active";
    private static final int NOTIFICATION_ID = 8554;
    private String token;
    private PowerManager.WakeLock wakeLock;
    private PendingIntent stopAction;

    static boolean notificationsAvailable(Context context) {
        NotificationManager manager = (NotificationManager) context.getSystemService(Context.NOTIFICATION_SERVICE);
        if (manager == null) return false;
        if (Build.VERSION.SDK_INT >= 24 && !manager.areNotificationsEnabled()) return false;
        if (Build.VERSION.SDK_INT >= 26) {
            NotificationChannel channel = manager.getNotificationChannel(CHANNEL);
            if (channel != null && channel.getImportance() == NotificationManager.IMPORTANCE_NONE) return false;
        }
        return true;
    }

    @Override public IBinder onBind(Intent intent) { return null; }

    @Override public int onStartCommand(Intent intent, int flags, int startId) {
        if (intent == null) { stopSelf(); return START_NOT_STICKY; }
        String incoming = intent.getStringExtra(EXTRA_TOKEN);
        if (ACTION_STOP.equals(intent.getAction())) {
            if (token != null && token.equals(incoming)) {
                signal(ACTION_ENDED, null);
                stopSelf();
            }
            return START_NOT_STICKY;
        }
        if (!ACTION_START.equals(intent.getAction()) || incoming == null) {
            stopSelf();
            return START_NOT_STICKY;
        }
        token = incoming;
        try {
            if (!notificationsAvailable(this)) throw new IllegalStateException(getString(R.string.ui_notify_disabled));
            boolean mic = intent.getBooleanExtra(EXTRA_MIC, false);
            if (Build.VERSION.SDK_INT >= 30) {
                int type = ServiceInfo.FOREGROUND_SERVICE_TYPE_CAMERA;
                if (mic) type |= ServiceInfo.FOREGROUND_SERVICE_TYPE_MICROPHONE;
                startForeground(NOTIFICATION_ID, makeNotification(), type);
            } else {
                startForeground(NOTIFICATION_ID, makeNotification());
            }
            if (wakeLock == null) {
                PowerManager power = (PowerManager) getSystemService(Context.POWER_SERVICE);
                if (power != null) {
                    wakeLock = power.newWakeLock(PowerManager.PARTIAL_WAKE_LOCK, "NikioCam:stream");
                    wakeLock.setReferenceCounted(false);
                    wakeLock.acquire();
                }
            }
            signal(ACTION_READY, null);
        } catch (Exception e) {
            signal(ACTION_ENDED, e.getMessage() == null ? e.getClass().getSimpleName() : e.getMessage());
            stopSelf();
        }
        return START_NOT_STICKY;
    }

    private Notification makeNotification() {
        Notification.Builder builder;
        if (Build.VERSION.SDK_INT >= 26) {
            NotificationManager manager = getSystemService(NotificationManager.class);
            manager.createNotificationChannel(new NotificationChannel(CHANNEL, getString(R.string.ui_notify_channel), NotificationManager.IMPORTANCE_LOW));
            builder = new Notification.Builder(this, CHANNEL);
        } else builder = new Notification.Builder(this);
        int immutable = Build.VERSION.SDK_INT >= 23 ? PendingIntent.FLAG_IMMUTABLE : 0;
        Intent open = new Intent(this, MainActivity.class).addFlags(Intent.FLAG_ACTIVITY_SINGLE_TOP | Intent.FLAG_ACTIVITY_CLEAR_TOP);
        PendingIntent content = PendingIntent.getActivity(this, 0, open, PendingIntent.FLAG_UPDATE_CURRENT | immutable);
        Intent stop = new Intent(this, StreamForegroundService.class).setAction(ACTION_STOP)
                .setData(android.net.Uri.parse("nikiocam://stop/" + token)).putExtra(EXTRA_TOKEN, token);
        if (stopAction != null) stopAction.cancel();
        stopAction = PendingIntent.getService(this, 1, stop, PendingIntent.FLAG_CANCEL_CURRENT | immutable);
        return builder.setSmallIcon(android.R.drawable.ic_menu_camera)
                .setContentTitle(getString(R.string.ui_notify_title))
                .setContentText(getString(R.string.ui_notify_body))
                .setOngoing(true).setOnlyAlertOnce(true).setContentIntent(content)
                .addAction(new Notification.Action.Builder(android.R.drawable.ic_menu_close_clear_cancel, getString(R.string.ui_notify_stop), stopAction).build())
                .build();
    }

    private void signal(String action, String error) {
        if (token == null) return;
        Intent event = new Intent(action).setPackage(getPackageName()).putExtra(EXTRA_TOKEN, token);
        if (error != null) event.putExtra(EXTRA_ERROR, error);
        sendBroadcast(event);
    }

    @Override public void onDestroy() {
        signal(ACTION_ENDED, null);
        if (wakeLock != null && wakeLock.isHeld()) wakeLock.release();
        wakeLock = null;
        if (stopAction != null) stopAction.cancel();
        stopAction = null;
        token = null;
        if (Build.VERSION.SDK_INT >= 24) stopForeground(STOP_FOREGROUND_REMOVE);
        else stopForeground(true);
        super.onDestroy();
    }
}
