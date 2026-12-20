package com.example.adasrecorder;

import android.content.Context;

import org.json.JSONArray;
import org.json.JSONObject;

import java.util.ArrayList;
import java.util.List;
import java.util.function.BooleanSupplier;

final class RecorderCoordinator {
    enum State {
        IDLE,
        STARTING,
        RECORDING,
        STOPPING,
        ERROR
    }

    interface Listener {
        void onStateChanged(State state, String message, SessionInfo session);
    }

    private final SessionManager sessionManager;
    private final GpsRecorder gpsRecorder;
    private final ObdRecorder obdRecorder;
    private final CameraRecorder cameraRecorder;
    private final List<Recorder> recorders = new ArrayList<>();
    private JSONArray events = new JSONArray();
    private volatile State state = State.IDLE;
    private SessionInfo session;
    private Listener listener;

    RecorderCoordinator(Context context, BooleanSupplier wakeLockHeld) {
        sessionManager = new SessionManager(context);
        recorders.add(new ImuRecorder(context));
        gpsRecorder = new GpsRecorder(context);
        recorders.add(gpsRecorder);
        recorders.add(new HealthRecorder(context, wakeLockHeld));
        cameraRecorder = new CameraRecorder(context);
        obdRecorder = new ObdRecorder(context);
    }

    void setListener(Listener listener) {
        this.listener = listener;
    }

    State getState() {
        return state;
    }

    String getGpsStatus() {
        return gpsRecorder.statusText();
    }

    String getStopPhase() { return cameraRecorder.stopPhase; }

    String getObdStatus() { return obdRecorder.status(); }

    String getFocusStatus() { return cameraRecorder.getFocusStatus(); }

    synchronized void start(boolean video, boolean lowPower, String profile, boolean fixedFarFocus) {
        start(video, lowPower, profile, fixedFarFocus, 0);
    }

    synchronized void start(boolean video, boolean lowPower, String profile, boolean fixedFarFocus, int exposureMode) {
        start(video, lowPower, profile, fixedFarFocus, exposureMode, 0f);
    }

    synchronized void start(boolean video, boolean lowPower, String profile, boolean fixedFarFocus, int exposureMode, float focusDiopters) {
        start(video, lowPower, profile, fixedFarFocus, exposureMode, focusDiopters, null, false);
    }

    synchronized void start(boolean video, boolean lowPower, String profile, boolean fixedFarFocus,
                            int exposureMode, float focusDiopters, String target, boolean allowBluetooth) {
        if (state != State.IDLE && state != State.ERROR) {
            return;
        }
        transition(State.STARTING, "Starting session");
        try {
            session = null;
            recorders.remove(obdRecorder);
            recorders.remove(cameraRecorder);
            if (video) recorders.add(cameraRecorder);
            obdRecorder.configure(target, allowBluetooth);
            if (target != null) recorders.add(obdRecorder);
            cameraRecorder.setLowPower(lowPower);
            cameraRecorder.setFixedFarFocus(fixedFarFocus);
            cameraRecorder.setFocusDiopters(focusDiopters);
            cameraRecorder.setExposureMode(exposureMode);
            events = new JSONArray();
            session = sessionManager.createSession(profile);
            event("session_created", session.dir.getAbsolutePath());
            event("recording_mode", !video ? "gps_imu_only" : lowPower ? "video_720p15" : "video_1080p30");
            event("focus_policy", !video ? "not_applicable" : fixedFarFocus ? "manual_diopters=" + focusDiopters : "record_template_default");
            event("exposure_policy", !video ? "not_applicable" : exposureMode == 0
                    ? "record_template_default" : "target_ev=" + ExposurePolicy.targetEv(exposureMode));
            for (Recorder recorder : recorders) {
                recorder.start(session);
                event("recorder_started", recorder.getClass().getSimpleName());
            }
            sessionManager.update(session, "RECORDING", events);
            transition(State.RECORDING, "Recording " + session.id);
        } catch (Exception e) {
            event("error", e.getClass().getSimpleName() + ": " + e.getMessage());
            tryUpdate("ERROR");
            stopRecorders();
            transition(State.ERROR, e.getMessage());
        }
    }

    synchronized void stop() {
        if (session == null || (state != State.RECORDING && state != State.ERROR)) {
            return;
        }
        StopTrace.write(session.dir,"coordinator_stop_begin");
        event("stop_requested", "worker_received");
        transition(State.STOPPING, "正在停止并保存，请勿退出");
        boolean closed = stopRecorders();
        event(closed ? "session_stopped" : "session_stop_failed", "user_request");
        StopTrace.write(session.dir,"session_save_begin");
        boolean saved = tryUpdate(closed ? "STOPPED" : "ERROR");
        StopTrace.write(session.dir,saved?"session_save_end":"session_save_failed");
        if (closed && saved) {
            transition(State.IDLE, "Stopped / session.json saved");
        } else {
            transition(State.ERROR, "Stop unconfirmed / check session files");
        }
    }

    private boolean stopRecorders() {
        boolean success = true;
        for (int i = recorders.size() - 1; i >= 0; i--) {
            try {
                StopTrace.write(session==null?null:session.dir,recorders.get(i).getClass().getSimpleName()+"_begin");
                recorders.get(i).stop();
                StopTrace.write(session==null?null:session.dir,recorders.get(i).getClass().getSimpleName()+"_end");
            } catch (Exception e) {
                success = false;
                event("stop_error", e.getClass().getSimpleName() + ": " + e.getMessage());
            }
        }
        return success;
    }

    private boolean tryUpdate(String status) {
        if (session == null) {
            return false;
        }
        try {
            sessionManager.update(session, status, events);
            return true;
        } catch (Exception ignored) {
            return false;
        }
    }

    private void event(String type, String message) {
        JSONObject event = new JSONObject();
        try {
            event.put("elapsedNs", MonotonicClock.elapsedRealtimeNanos());
            event.put("wallMs", MonotonicClock.wallTimeMillis());
            event.put("type", type);
            event.put("message", message);
            events.put(event);
        } catch (Exception ignored) {
        }
    }

    private void transition(State newState, String message) {
        state = newState;
        if (listener != null) {
            listener.onStateChanged(newState, message, session);
        }
    }
}
