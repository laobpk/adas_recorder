package com.example.adasrecorder;

final class ControlIntent {
    final long timestampNs;
    final long validUntilNs;
    final Float desiredCurvatureInvM;
    final Float desiredAccelMps2;
    final String source;

    ControlIntent(long timestampNs, long validUntilNs, Float desiredCurvatureInvM,
                  Float desiredAccelMps2, String source) {
        this.timestampNs = timestampNs;
        this.validUntilNs = validUntilNs;
        this.desiredCurvatureInvM = desiredCurvatureInvM;
        this.desiredAccelMps2 = desiredAccelMps2;
        this.source = source;
    }
}
