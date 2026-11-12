package com.example.adasrecorder;

import android.content.Context;
import android.content.Intent;
import android.content.IntentFilter;
import android.os.BatteryManager;
import android.os.Environment;
import android.os.Handler;
import android.os.HandlerThread;
import android.os.PowerManager;
import android.os.StatFs;
import android.os.SystemClock;
import android.os.Build;
import android.app.ActivityManager;
import java.util.function.BooleanSupplier;

final class HealthRecorder implements Recorder {
    private final Context context;
    private final BooleanSupplier wakeLockHeld;
    private HandlerThread thread;
    private Handler handler;
    private CsvWriter writer;
    private final Runnable tick = new Runnable() {
        @Override
        public void run() {
            writeSample();
            if (handler != null) {
                handler.postDelayed(this, 1000L);
            }
        }
    };

    HealthRecorder(Context context, BooleanSupplier wakeLockHeld) {
        this.context = context.getApplicationContext();
        this.wakeLockHeld = wakeLockHeld;
    }

    @Override
    public void start(SessionInfo session) throws Exception {
        writer = new CsvWriter(session.healthCsv,
                "elapsed_ns,battery_pct,battery_temp_c,charging,thermal_status,free_storage_mb,camera_fps,imu_rate_hz,gps_age_ms,uptime_ms,interactive,device_idle,battery_optimization_exempt,wake_lock_held,background_restricted");
        thread = new HandlerThread("adas-health");
        thread.start();
        handler = new Handler(thread.getLooper());
        handler.post(tick);
    }

    @Override
    public void stop() {
        if (handler != null) {
            handler.removeCallbacksAndMessages(null);
            handler = null;
        }
        if (writer != null) {
            try {
                writer.close();
            } catch (Exception ignored) {
            }
            writer = null;
        }
        if (thread != null) {
            thread.quitSafely();
            thread = null;
        }
    }

    private void writeSample() {
        CsvWriter w = writer;
        if (w == null) {
            return;
        }
        Intent battery = context.registerReceiver(null, new IntentFilter(Intent.ACTION_BATTERY_CHANGED));
        int pct = -1;
        float tempC = Float.NaN;
        boolean charging = false;
        if (battery != null) {
            int level = battery.getIntExtra(BatteryManager.EXTRA_LEVEL, -1);
            int scale = battery.getIntExtra(BatteryManager.EXTRA_SCALE, -1);
            pct = scale > 0 ? Math.round(level * 100f / scale) : -1;
            tempC = battery.getIntExtra(BatteryManager.EXTRA_TEMPERATURE, -1) / 10f;
            int status = battery.getIntExtra(BatteryManager.EXTRA_STATUS, -1);
            charging = status == BatteryManager.BATTERY_STATUS_CHARGING
                    || status == BatteryManager.BATTERY_STATUS_FULL;
        }
        PowerManager powerManager = (PowerManager) context.getSystemService(Context.POWER_SERVICE);
        int thermal = powerManager != null && Build.VERSION.SDK_INT >= 29
                ? powerManager.getCurrentThermalStatus() : -1;
        ActivityManager activityManager = context.getSystemService(ActivityManager.class);
        boolean restricted = Build.VERSION.SDK_INT >= 28 && activityManager.isBackgroundRestricted();
        StatFs statFs = new StatFs(Environment.getDataDirectory().getAbsolutePath());
        long freeMb = statFs.getAvailableBytes() / (1024L * 1024L);
        w.row("%d,%d,%.1f,%s,%d,%d,%.1f,%.1f,%d,%d,%s,%s,%s,%s,%s",
                MonotonicClock.elapsedRealtimeNanos(), pct, tempC, charging, thermal, freeMb,
                Double.NaN, Double.NaN, -1, SystemClock.uptimeMillis(),
                powerManager != null && powerManager.isInteractive(),
                powerManager != null && powerManager.isDeviceIdleMode(),
                powerManager != null && powerManager.isIgnoringBatteryOptimizations(context.getPackageName()),
                wakeLockHeld.getAsBoolean(), restricted);
    }
}
