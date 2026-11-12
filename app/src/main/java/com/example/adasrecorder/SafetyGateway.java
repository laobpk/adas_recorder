package com.example.adasrecorder;

final class SafetyGateway {
    private SafetyGateway() {
    }

    static boolean accepts(ControlIntent intent, long nowNs) {
        return intent != null && intent.validUntilNs >= nowNs;
    }
}
