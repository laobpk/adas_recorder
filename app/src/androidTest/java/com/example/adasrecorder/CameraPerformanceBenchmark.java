package com.example.adasrecorder;

import android.app.Activity;
import android.app.Instrumentation;
import android.content.Context;
import android.content.Intent;
import android.os.Bundle;
import android.os.PowerManager;
import android.os.SystemClock;
import android.view.WindowManager;

import org.json.JSONObject;

import java.io.File;
import java.io.FileWriter;

final class CameraPerformanceBenchmark {
    static void run(Instrumentation instrumentation, String mode, String threadsArg,
                    int intervalMs, int testSeconds) {
        Bundle result = new Bundle();
        Context context = instrumentation.getTargetContext();
        PowerManager.WakeLock wake = context.getSystemService(PowerManager.class)
                .newWakeLock(PowerManager.PARTIAL_WAKE_LOCK, "ADAS:CameraPerformance");
        Activity activity = null;
        int status = Activity.RESULT_CANCELED;
        try {
            if (!mode.equals("video") && !mode.equals("analysis")) {
                throw new IllegalArgumentException("performanceMode must be video or analysis");
            }
            boolean video = mode.equals("video");
            int threads = Integer.parseInt(threadsArg);
            if (threads < 2 || threads > 4 || intervalMs < 100 || intervalMs > 3000) {
                throw new IllegalArgumentException("Expected 2–4 threads and a 100–3000 ms cadence");
            }
            String state = context.getSharedPreferences(RecordingService.PREFS, 0).getString("state", "IDLE");
            if (state.equals("RECORDING") || state.equals("STARTING") || state.equals("STOPPING")) {
                throw new IllegalStateException("Recording active");
            }

            File root = context.getExternalFilesDir(null);
            if (root == null) throw new IllegalStateException("External app storage unavailable");
            String name = "camera-perf-" + mode + "-" + threads + "-" + System.currentTimeMillis();
            File directory = new File(root, name);
            if (!directory.mkdir()) throw new IllegalStateException("Cannot create " + directory);
            result.putString("caseDir", directory.getAbsolutePath());

            wake.acquire(120_000);
            Activity window = instrumentation.startActivitySync(new Intent(context, MainActivity.class)
                    .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK));
            activity = window;
            instrumentation.runOnMainSync(() -> window.getWindow().addFlags(
                    WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON));

            CameraRecorder recorder = new CameraRecorder(context);
            recorder.setLowPower(true);
            SessionInfo session = new SessionInfo(name, directory, SystemClock.elapsedRealtimeNanos(),
                    System.currentTimeMillis());
            long startedNs;
            long stopRequestedNs;
            long stoppedNs;
            Exception captureFailure = null;
            try {
                recorder.startBenchmark(session, video, intervalMs, threads);
                startedNs = SystemClock.elapsedRealtimeNanos();
                Thread.sleep(testSeconds * 1000L);
            } catch (Exception error) {
                captureFailure = error;
                throw error;
            } finally {
                stopRequestedNs = SystemClock.elapsedRealtimeNanos();
                try {
                    recorder.stop();
                } catch (RuntimeException error) {
                    if (captureFailure == null) throw error;
                    captureFailure.addSuppressed(error);
                }
                stoppedNs = SystemClock.elapsedRealtimeNanos();
            }
            if (video != session.cameraMp4.isFile()) {
                throw new IllegalStateException("MP4 presence does not match benchmark mode");
            }
            JSONObject config = new JSONObject();
            config.put("mode", mode);
            config.put("inferenceThreads", threads);
            config.put("intervalMs", intervalMs);
            config.put("requestedSeconds", testSeconds);
            config.put("startedNs", startedNs);
            config.put("stopRequestedNs", stopRequestedNs);
            config.put("stoppedNs", stoppedNs);
            try (FileWriter writer = new FileWriter(new File(directory, "benchmark.json"))) {
                writer.write(config.toString(2));
            }
            status = Activity.RESULT_OK;
        } catch (Exception error) {
            result.putString("error", error.toString());
        } finally {
            if (activity != null) {
                Activity window = activity;
                instrumentation.runOnMainSync(() -> window.getWindow().clearFlags(
                        WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON));
            }
            if (wake.isHeld()) wake.release();
        }
        instrumentation.finish(status, result);
    }
}
