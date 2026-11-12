package com.example.adasrecorder;

import android.Manifest;
import android.annotation.SuppressLint;
import android.content.Context;
import android.content.pm.PackageManager;
import android.location.Location;
import android.location.LocationListener;
import android.location.LocationManager;
import android.location.GnssStatus;
import android.os.Handler;
import android.os.Bundle;
import android.os.HandlerThread;
import java.util.Locale;

final class GpsRecorder implements Recorder, LocationListener {
    private final Context context;
    private final LocationManager locationManager;
    private CsvWriter writer;
    private HandlerThread thread;
    private volatile boolean listening;
    private volatile Location lastLocation;
    private volatile long sampleCount;
    private volatile int satellites = -1;
    private volatile int usedSatellites;
    private volatile boolean gnssStarted;
    private final GnssStatus.Callback gnssCallback = new GnssStatus.Callback() {
        @Override public void onStarted() { gnssStarted = true; }
        @Override public void onStopped() { gnssStarted = false; }
        @Override public void onSatelliteStatusChanged(GnssStatus status) {
            int used = 0;
            for (int i = 0; i < status.getSatelliteCount(); i++) {
                if (status.usedInFix(i)) used++;
            }
            usedSatellites = used;
            satellites = status.getSatelliteCount();
        }
    };

    GpsRecorder(Context context) {
        this.context = context.getApplicationContext();
        locationManager = (LocationManager) context.getSystemService(Context.LOCATION_SERVICE);
    }

    @Override
    @SuppressLint("MissingPermission")
    public void start(SessionInfo session) throws Exception {
        if (context.checkSelfPermission(Manifest.permission.ACCESS_FINE_LOCATION) != PackageManager.PERMISSION_GRANTED) {
            throw new IllegalStateException("ACCESS_FINE_LOCATION not granted");
        }
        writer = new CsvWriter(session.gpsCsv,
                "elapsed_ns,location_elapsed_ns,wall_ms,lat,lon,alt_m,speed_mps,bearing_deg,accuracy_m");
        lastLocation = null;
        sampleCount = 0;
        satellites = -1;
        usedSatellites = 0;
        gnssStarted = false;
        thread = new HandlerThread("adas-gps");
        thread.start();
        locationManager.registerGnssStatusCallback(gnssCallback, new Handler(thread.getLooper()));
        locationManager.requestLocationUpdates(LocationManager.GPS_PROVIDER, 200L, 0.0f,
                this, thread.getLooper());
        listening = true;
    }

    @Override
    public void stop() {
        locationManager.removeUpdates(this);
        locationManager.unregisterGnssStatusCallback(gnssCallback);
        listening = false;
        if (thread != null) {
            thread.quitSafely();
            try {
                thread.join(2000L);
            } catch (InterruptedException e) {
                Thread.currentThread().interrupt();
            }
            thread = null;
        }
        if (writer != null) {
            try {
                writer.close();
            } catch (Exception ignored) {
            }
            writer = null;
        }
    }

    @Override
    public void onLocationChanged(Location location) {
        CsvWriter w = writer;
        if (w == null) {
            return;
        }
        w.row("%d,%d,%d,%.8f,%.8f,%.3f,%.4f,%.3f,%.3f",
                MonotonicClock.elapsedRealtimeNanos(),
                location.getElapsedRealtimeNanos(),
                location.getTime(),
                location.getLatitude(),
                location.getLongitude(),
                location.hasAltitude() ? location.getAltitude() : Double.NaN,
                location.hasSpeed() ? location.getSpeed() : Float.NaN,
                location.hasBearing() ? location.getBearing() : Float.NaN,
                location.hasAccuracy() ? location.getAccuracy() : Float.NaN);
        sampleCount++;
        lastLocation = new Location(location);
    }

    String statusText() {
        if (context.checkSelfPermission(Manifest.permission.ACCESS_FINE_LOCATION)
                != PackageManager.PERMISSION_GRANTED) {
            return "GPS: precise location permission missing";
        }
        if (!locationManager.isProviderEnabled(LocationManager.GPS_PROVIDER)) {
            return "GPS: system location / GPS OFF";
        }
        Location fix = lastLocation;
        String satelliteText = "\nGNSS: " + (gnssStarted ? "running" : "idle")
                + " / satellites: " + (satellites < 0 ? "--" : satellites)
                + " / used: " + usedSatellites;
        if (fix == null) {
            return (listening ? "GPS: ON / listening / waiting for fix\nSamples: 0"
                    : "GPS: ON / not recording") + satelliteText;
        }
        double age = Math.max(0, (MonotonicClock.elapsedRealtimeNanos()
                - fix.getElapsedRealtimeNanos()) / 1e9);
        String accuracy = fix.hasAccuracy() ? String.format(Locale.US, "%.1f m", fix.getAccuracy()) : "--";
        String speed = fix.hasSpeed() ? String.format(Locale.US, "%.1f km/h", fix.getSpeed() * 3.6) : "--";
        return String.format(Locale.US,
                "GPS: %s / samples: %d\nAccuracy: %s / speed: %s\nAge: %.1f s\nLat: %.6f / Lon: %.6f",
                !listening ? "STOPPED" : age > 5 ? "FIX STALE" : "FIX OK",
                sampleCount, accuracy, speed, age, fix.getLatitude(), fix.getLongitude()) + satelliteText;
    }

    @Override
    public void onStatusChanged(String provider, int status, Bundle extras) {
    }
}
