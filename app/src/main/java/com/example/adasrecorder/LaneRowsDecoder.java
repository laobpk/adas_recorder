package com.example.adasrecorder;

import java.util.ArrayList;
import java.util.List;

/**
 * Extracts lane-pixel runs from one row of the YOLOP lane_line_seg output.
 *
 * Layout is two flattened channels of size width*height (640*640 for the phone):
 * channel 0 is background, channel 1 is lane. A run is a maximal horizontal span
 * where channel 1 is strictly greater than channel 0. Coordinates are normalised
 * to the image width so the caller can scale them to the analysis frame.
 *
 * Kept free of Android imports so the same code can be checked on a plain JVM.
 */
final class LaneRowsDecoder {
    private LaneRowsDecoder() {
    }

    static List<float[]> runsAt(float[] scores, int row, int width, int height, int minimumPixels) {
        if (scores == null) throw new IllegalArgumentException("scores are required");
        if (width <= 0 || height <= 0) throw new IllegalArgumentException("invalid image size");
        if (row < 0 || row >= height) throw new IllegalArgumentException("row out of range");
        if (minimumPixels < 1) throw new IllegalArgumentException("minimum run must be positive");
        final int background = 0;
        final int lane = width * height;
        List<float[]> runs = new ArrayList<>();
        int start = -1;
        for (int x = 0; x <= width; x++) {
            boolean on = x < width && scores[lane + row * width + x] > scores[background + row * width + x];
            if (on && start < 0) {
                start = x;
            } else if (!on && start >= 0) {
                if (x - start >= minimumPixels) {
                    runs.add(new float[]{(float) start / width, (float) x / width});
                }
                start = -1;
            }
        }
        return runs;
    }
}
