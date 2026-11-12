package com.example.adasrecorder;

public final class ExposurePolicyCheck {
    public static void main(String[] args) {
        check(ExposurePolicy.steps(0, 0, 0, 0) == 0);
        check(ExposurePolicy.steps(1, -6, 6, 1.0 / 3.0) == -2);
        check(ExposurePolicy.steps(2, -6, 6, 1.0 / 3.0) == -3);
        check(ExposurePolicy.steps(1, -4, 4, .5) == -1);
        check(ExposurePolicy.steps(2, -4, 4, .5) == -2);
        reject(() -> ExposurePolicy.steps(1, 0, 0, 0));
        reject(() -> ExposurePolicy.steps(2, -1, 1, .333));
        reject(() -> ExposurePolicy.steps(1, -4, 4, Double.NaN));
        reject(() -> ExposurePolicy.steps(1, -4, 4, 2));
        reject(() -> ExposurePolicy.targetEv(8));
        double[] expected = {0, -.5, -2.0/3, -.8, -1, -1.2, -1.3, -1.5};
        int[] steps = {0, -5, -7, -8, -10, -12, -13, -15};
        check(ExposurePolicy.labels().length == expected.length);
        for (int i = 0; i < expected.length; i++) {
            int mode = ExposurePolicy.modeAtPosition(i);
            check(Math.abs(ExposurePolicy.targetEv(mode)-expected[i]) < 1e-9);
            check(ExposurePolicy.steps(mode, -20, 20, .1) == steps[i]);
        }
        reject(() -> ExposurePolicy.modeAtPosition(-1));
        reject(() -> ExposurePolicy.modeAtPosition(8));
        reject(() -> ExposurePolicy.steps(7, -10, 10, .1));
        check(ExposurePolicy.steps(5, -6, 6, 1.0/3) == -4);
        System.out.println("ExposurePolicy: 31 checks passed (legacy modes, display mapping, steps and bounds)");
    }

    private static void check(boolean condition) {
        if (!condition) throw new AssertionError("Exposure conversion failed");
    }

    private static void reject(Runnable action) {
        try { action.run(); }
        catch (IllegalArgumentException expected) { return; }
        throw new AssertionError("Invalid exposure accepted");
    }
}
