package com.example.adasrecorder;

import java.nio.FloatBuffer;
import java.util.ArrayList;

/** Experimental Coneslayer decoded output, normalized source coordinates, not clearance. */
final class ConeDecoder {
    static ArrayList<float[]> decode(FloatBuffer raw, int width, int height) {
        if (raw.limit() != 10647 * 6 || width <= 0 || height <= 0)
            throw new IllegalArgumentException("Invalid cone dimensions");
        double scale = Math.min(416.0 / width, 416.0 / height);
        int resizedWidth = (int) Math.rint(width * scale), resizedHeight = (int) Math.rint(height * scale);
        int left = (int) Math.rint((416 - resizedWidth) / 2.0 - .1);
        int top = (int) Math.rint((416 - resizedHeight) / 2.0 - .1);
        ArrayList<float[]> candidates = new ArrayList<>();
        for (int i = 0; i < raw.limit(); i += 6) {
            for (int j = 0; j < 6; j++)
                if (!Float.isFinite(raw.get(i + j))) throw new IllegalArgumentException("Nonfinite cone output");
            float score = raw.get(i + 4) * raw.get(i + 5);
            // OpenCV NMSBoxes uses a strict score threshold after the initial >= selection.
            if (score <= .54f || raw.get(i + 2) <= 0 || raw.get(i + 3) <= 0) continue;
            float x = raw.get(i) - raw.get(i + 2) / 2, y = raw.get(i + 1) - raw.get(i + 3) / 2;
            candidates.add(new float[]{x, y, raw.get(i + 2), raw.get(i + 3), score});
        }
        candidates.sort((a, b) -> Float.compare(b[4], a[4]));
        ArrayList<float[]> kept = new ArrayList<>(), output = new ArrayList<>();
        for (float[] b : candidates) {
            boolean overlap = false;
            for (float[] a : kept) if (iou(a, b) > .5) { overlap = true; break; }
            if (overlap) continue;
            kept.add(b);
            float[] box = {(float) Math.max(0, (b[0] - left) / scale / width),
                (float) Math.max(0, (b[1] - top) / scale / height),
                (float) Math.min(1, (b[0] + b[2] - left) / scale / width),
                (float) Math.min(1, (b[1] + b[3] - top) / scale / height), b[4]};
            if (box[2] > box[0] && box[3] > box[1]) output.add(box);
        }
        return output;
    }

    private static double iou(float[] a, float[] b) {
        // OpenCV Rect2d performs NMS geometry in double precision on float-derived xywh.
        double intersection = Math.max(0, Math.min((double) a[0]+a[2], (double) b[0]+b[2])-Math.max(a[0], b[0]))
            * Math.max(0, Math.min((double) a[1]+a[3], (double) b[1]+b[3])-Math.max(a[1], b[1]));
        return intersection / ((double) a[2]*a[3] + (double) b[2]*b[3] - intersection);
    }
}
