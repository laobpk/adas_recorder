package com.example.adasrecorder;

import java.io.File;

final class SessionInfo {
    final String vehicleProfileJson;
    final String id;
    final File dir;
    final long startedElapsedNs;
    final long startedWallMs;
    final File cameraMp4;
    final File cameraTimestampCsv;
    final File imuCsv;
    final File gpsCsv;
    final File healthCsv;
    final File obdCsv;
    String obdTransport;
    long obdStoppedElapsedNs;
    boolean obdComplete;
    final File metadataJson;
    final File cameraCapabilitiesTxt;

    SessionInfo(String id, File dir, long startedElapsedNs, long startedWallMs) {
        this(id, dir, startedElapsedNs, startedWallMs, null);
    }

    SessionInfo(String id, File dir, long startedElapsedNs, long startedWallMs, String vehicleProfileJson) {
        this.vehicleProfileJson = vehicleProfileJson;
        this.id = id;
        this.dir = dir;
        this.startedElapsedNs = startedElapsedNs;
        this.startedWallMs = startedWallMs;
        this.cameraMp4 = new File(dir, "camera.mp4");
        this.cameraTimestampCsv = new File(dir, "camera_timestamps.csv");
        this.imuCsv = new File(dir, "imu.csv");
        this.gpsCsv = new File(dir, "gps.csv");
        this.healthCsv = new File(dir, "health.csv");
        this.obdCsv = new File(dir, "obd.csv");
        this.metadataJson = new File(dir, "session.json");
        this.cameraCapabilitiesTxt = new File(dir, "camera_capabilities.txt");
    }
}
