package com.example.adasrecorder;

import android.os.SystemClock;

final class MonotonicClock {
    private MonotonicClock() {
    }

    static long elapsedRealtimeNanos() {
        return SystemClock.elapsedRealtimeNanos();
    }

    static long wallTimeMillis() {
        return System.currentTimeMillis();
    }
}
