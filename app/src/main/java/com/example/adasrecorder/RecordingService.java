package com.example.adasrecorder;

import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.app.Service;
import android.content.Intent;
import android.content.SharedPreferences;
import android.content.pm.ServiceInfo;
import android.os.Binder;
import android.os.Build;
import android.os.Handler;
import android.os.IBinder;
import android.os.Looper;
import android.os.PowerManager;

import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;

public final class RecordingService extends Service {
    static final String START = "com.example.adasrecorder.START";
    static final String STOP = "com.example.adasrecorder.STOP";
    static final String PREFS = "recording_status";
    private static final String CHANNEL = "recording";
    private static final int NOTIFICATION = 1;
    private final ExecutorService worker = Executors.newSingleThreadExecutor();
    private final Handler main = new Handler(Looper.getMainLooper());
    private final LocalBinder binder = new LocalBinder();
    private RecorderCoordinator coordinator;
    private RecorderCoordinator.Listener listener;
    private PowerManager.WakeLock wakeLock;
    private RecorderCoordinator.State state = RecorderCoordinator.State.IDLE;
    private String message = "Ready";
    private SessionInfo session;
    private boolean foreground;
    private long stopRequestedNs;
    String getStopProgress(){return state==RecorderCoordinator.State.STOPPING?"正在停止并保存 · 已等待 "+((android.os.SystemClock.elapsedRealtimeNanos()-stopRequestedNs)/1000000000L)+"秒\n"+coordinator.getStopPhase()+"\n请勿重复点击或强制退出":null;}

    public final class LocalBinder extends Binder {
        RecordingService getService() { return RecordingService.this; }
    }

    @Override public void onCreate() {
        super.onCreate();
        NotificationManager manager = getSystemService(NotificationManager.class);
        manager.createNotificationChannel(new NotificationChannel(CHANNEL,
                "Recording status", NotificationManager.IMPORTANCE_LOW));
        wakeLock = getSystemService(PowerManager.class).newWakeLock(
                PowerManager.PARTIAL_WAKE_LOCK, "ADAS:Recording");
        coordinator = new RecorderCoordinator(this, () -> wakeLock.isHeld());
        coordinator.setListener((s, m, info) -> main.post(() -> update(s, m, info)));
    }

    void setListener(RecorderCoordinator.Listener value) {
        listener = value;
        if (value != null) value.onStateChanged(state, message, session);
    }

    String getGpsStatus() {
        return coordinator.getGpsStatus();
    }

    String getFocusStatus() { return coordinator.getFocusStatus(); }

    String getObdStatus() { return coordinator.getObdStatus(); }

    @Override public IBinder onBind(Intent intent) { return binder; }

    @Override public int onStartCommand(Intent intent, int flags, int startId) {
        if (intent != null && START.equals(intent.getAction())) {
            if (foreground) return START_NOT_STICKY;
            try {
                state = RecorderCoordinator.State.STARTING;
                boolean video = intent.getBooleanExtra("video", true);
                boolean lowPower = intent.getBooleanExtra("lowPower", false);
                boolean fixedFarFocus = intent.getBooleanExtra("fixedFarFocus", false);
                int exposureMode = intent.getIntExtra("exposureMode", 0);
                float focusDiopters = intent.getFloatExtra("focusDiopters", 0f);
                String profile = intent.getStringExtra("vehicleProfile");
                String target = ObdRecorder.selected(this);
                boolean bluetooth = target != null && ObdRecorder.canConnect(this);
                if (Build.VERSION.SDK_INT >= 29) {
                    int base = ServiceInfo.FOREGROUND_SERVICE_TYPE_LOCATION
                            | (video ? ServiceInfo.FOREGROUND_SERVICE_TYPE_CAMERA : 0);
                    Notification starting = notification("Starting recording");
                    if (bluetooth) {
                        try {
                            startForeground(NOTIFICATION, starting, base | ServiceInfo.FOREGROUND_SERVICE_TYPE_CONNECTED_DEVICE);
                        } catch (SecurityException e) {
                            bluetooth = false;
                        }
                    }
                    if (!bluetooth) startForeground(NOTIFICATION, starting, base);
                } else {
                    startForeground(NOTIFICATION, notification("Starting recording"));
                }
                foreground = true;
                if (!wakeLock.isHeld()) wakeLock.acquire();
                boolean allowBluetooth = bluetooth;
                worker.execute(() -> coordinator.start(video, lowPower, profile, fixedFarFocus, exposureMode,
                        focusDiopters, target, allowBluetooth));
            } catch (RuntimeException e) {
                update(RecorderCoordinator.State.ERROR, "Start failed: " + e.getMessage(), session);
            }
        } else if (intent != null && STOP.equals(intent.getAction())) {
            if(state!=RecorderCoordinator.State.RECORDING&&state!=RecorderCoordinator.State.ERROR)return START_NOT_STICKY;
            stopRequestedNs=android.os.SystemClock.elapsedRealtimeNanos();
            android.util.Log.i("ADASStopTrace","STOP intent received at "+stopRequestedNs);
            update(RecorderCoordinator.State.STOPPING,"正在停止并保存，请勿退出",session);
            worker.execute(()->{StopTrace.write(session==null?null:session.dir,"stop_intent_received_ns="+stopRequestedNs);coordinator.stop();});
        }
        // A killed camera session must not be silently restarted from the background.
        return START_NOT_STICKY;
    }

    private void update(RecorderCoordinator.State value, String text, SessionInfo info) {
        state = value;
        message = text;
        session = info;
        SharedPreferences.Editor saved = getSharedPreferences(PREFS, MODE_PRIVATE).edit();
        saved.putString("state", state.name()).putString("message", message)
                .putString("session", info == null ? "" : info.id).apply();
        if (listener != null) listener.onStateChanged(state, message, session);
        if (foreground) {
            getSystemService(NotificationManager.class).notify(NOTIFICATION,
                    notification(state.name() + (info == null ? "" : " / " + info.id)));
        }
        if (state == RecorderCoordinator.State.IDLE || state == RecorderCoordinator.State.ERROR) {
            if (wakeLock.isHeld()) wakeLock.release();
            if (foreground) stopForeground(STOP_FOREGROUND_DETACH);
            foreground = false;
            stopSelf();
        }
    }

    private Notification notification(String text) {
        PendingIntent open = PendingIntent.getActivity(this, 0,
                new Intent(this, MainActivity.class), PendingIntent.FLAG_IMMUTABLE
                        | PendingIntent.FLAG_UPDATE_CURRENT);
        PendingIntent stop = PendingIntent.getService(this, 1,
                new Intent(this, RecordingService.class).setAction(STOP),
                PendingIntent.FLAG_IMMUTABLE | PendingIntent.FLAG_UPDATE_CURRENT);
        Notification.Builder builder = new Notification.Builder(this, CHANNEL)
                .setSmallIcon(android.R.drawable.ic_menu_camera)
                .setContentTitle("ADAS Recorder").setContentText(text)
                .setContentIntent(open).setOnlyAlertOnce(true)
                .setOngoing(state != RecorderCoordinator.State.IDLE
                        && state != RecorderCoordinator.State.ERROR);
        if (state != RecorderCoordinator.State.IDLE && state != RecorderCoordinator.State.ERROR) {
            builder.addAction(new Notification.Action.Builder(
                    android.R.drawable.ic_media_pause, "STOP", stop).build());
        }
        return builder.build();
    }

    @Override public void onDestroy() {
        listener = null;
        worker.execute(() -> {
            if (coordinator.getState() == RecorderCoordinator.State.RECORDING) coordinator.stop();
        });
        worker.shutdown();
        if (wakeLock.isHeld()) wakeLock.release();
        super.onDestroy();
    }
}
