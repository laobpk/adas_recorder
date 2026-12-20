package com.example.adasrecorder;

import android.content.Context;

import org.json.JSONArray;
import org.json.JSONException;
import org.json.JSONObject;

import java.io.File;
import java.io.FileWriter;
import java.io.IOException;
import java.text.SimpleDateFormat;
import java.util.Date;
import java.util.Locale;

final class SessionManager {
    private final Context context;

    SessionManager(Context context) {
        this.context = context.getApplicationContext();
    }

    SessionInfo createSession(String profile) throws IOException, JSONException {
        long startedWallMs = MonotonicClock.wallTimeMillis();
        long startedElapsedNs = MonotonicClock.elapsedRealtimeNanos();
        String id = new SimpleDateFormat("yyyyMMdd_HHmmss", Locale.US).format(new Date(startedWallMs));
        File root = new File(context.getExternalFilesDir(null), "ADAS");
        File dir = new File(root, id);
        if (!dir.mkdirs()) {
            throw new IOException("Cannot create session dir: " + dir);
        }
        SessionInfo session = new SessionInfo(id, dir, startedElapsedNs, startedWallMs, profile);
        writeSessionJson(session, "STARTING", new JSONArray());
        return session;
    }

    void update(SessionInfo session, String status, JSONArray events) throws IOException, JSONException {
        writeSessionJson(session, status, events);
    }

    private void writeSessionJson(SessionInfo session, String status, JSONArray events)
            throws IOException, JSONException {
        JSONObject json = new JSONObject();
        json.put("id", session.id);
        json.put("vehicleProfile", session.vehicleProfileJson == null
                ? JSONObject.NULL : new JSONObject(session.vehicleProfileJson));
        json.put("status", status);
        json.put("startedElapsedNs", session.startedElapsedNs);
        json.put("startedWallMs", session.startedWallMs);
        json.put("dir", session.dir.getAbsolutePath());
        json.put("cameraMp4", session.cameraMp4.getName());
        json.put("cameraTimestampCsv", session.cameraTimestampCsv.getName());
        json.put("imuCsv", session.imuCsv.getName());
        json.put("gpsCsv", session.gpsCsv.getName());
        json.put("healthCsv", session.healthCsv.getName());
        if (session.obdTransport != null) {
            json.put("obdSchema", 1);
            json.put("obdTransport", session.obdTransport);
            json.put("obdCsv", session.obdCsv.getName());
            json.put("obdComplete", session.obdComplete);
            if (session.obdStoppedElapsedNs > 0) json.put("obdStoppedElapsedNs", session.obdStoppedElapsedNs);
        }
        json.put("cameraCapabilitiesTxt", session.cameraCapabilitiesTxt.getName());
        json.put("events", events);
        try (FileWriter writer = new FileWriter(session.metadataJson, false)) {
            writer.write(json.toString(2));
            writer.write('\n');
        }
    }
}
