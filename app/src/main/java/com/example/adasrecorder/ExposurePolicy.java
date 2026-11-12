package com.example.adasrecorder;

final class ExposurePolicy {
    private static final int[] DISPLAY_MODES = {0, 3, 1, 4, 2, 5, 6, 7};
    private ExposurePolicy() { }

    static int modeCount() { return DISPLAY_MODES.length; }

    static int modeAtPosition(int position) {
        if (position < 0 || position >= DISPLAY_MODES.length) throw new IllegalArgumentException("Invalid exposure selection");
        return DISPLAY_MODES[position];
    }

    static String[] labels() {
        String[] labels = new String[DISPLAY_MODES.length];
        for (int i = 0; i < labels.length; i++) {
            int mode = DISPLAY_MODES[i];
            labels[i] = mode == 0 ? "曝光：默认自动" : "曝光：约 "
                    + String.format(java.util.Locale.ROOT, "%.1f", targetEv(mode)) + " EV（实验）";
        }
        return labels;
    }

    static double targetEv(int mode) {
        switch (mode) {
            case 0: return 0.0;
            case 1: return -2.0 / 3.0;
            case 2: return -1.0;
            case 3: return -0.5;
            case 4: return -0.8;
            case 5: return -1.2;
            case 6: return -1.3;
            case 7: return -1.5;
            default: throw new IllegalArgumentException("Invalid exposure mode");
        }
    }

    static int steps(int mode, int lower, int upper, double step) {
        double ev = targetEv(mode);
        if (mode == 0) return 0;
        if (!Double.isFinite(step) || step <= 0 || lower > upper) {
            throw new IllegalArgumentException("Exposure compensation unsupported; select default");
        }
        long value = Math.round(ev / step);
        if (value >= 0 || value < lower || value > upper) {
            throw new IllegalArgumentException("Exposure preset outside camera range; select default");
        }
        return (int) value;
    }
}
