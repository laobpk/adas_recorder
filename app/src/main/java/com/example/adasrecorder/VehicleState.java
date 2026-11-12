package com.example.adasrecorder;

final class VehicleState {
    final long timestampNs;
    final Float speedMps;
    final Float steeringWheelDeg;
    final Float yawRateRadS;
    final Boolean brakeApplied;
    final Float acceleratorPct;

    VehicleState(long timestampNs, Float speedMps, Float steeringWheelDeg,
                 Float yawRateRadS, Boolean brakeApplied, Float acceleratorPct) {
        this.timestampNs = timestampNs;
        this.speedMps = speedMps;
        this.steeringWheelDeg = steeringWheelDeg;
        this.yawRateRadS = yawRateRadS;
        this.brakeApplied = brakeApplied;
        this.acceleratorPct = acceleratorPct;
    }
}
