package com.example.adasrecorder;

import java.util.List;

/** Plain-JVM check for LaneRowsDecoder: no Android runtime required. */
public final class LaneRowsDecoderCheck {
    private static final int W = 640;
    private static final int H = 640;

    private static float[] buffer() {
        float[] scores = new float[2 * W * H];
        for (int i = 0; i < scores.length; i++) scores[i] = 0.1f;
        return scores;
    }

    private static void mark(float[] scores, int row, int from, int to) {
        for (int x = from; x < to; x++) {
            scores[0 * W * H + row * W + x] = 0.1f;
            scores[1 * W * H + row * W + x] = 0.9f;
        }
    }

    private static void expect(String name, List<float[]> runs, int count, float[] first, float tolerance) {
        if (runs.size() != count) throw new AssertionError(name + ": expected " + count + " runs, got " + runs.size());
        if (count > 0) {
            if (Math.abs(runs.get(0)[0] - first[0]) > tolerance || Math.abs(runs.get(0)[1] - first[1]) > tolerance) {
                throw new AssertionError(name + ": run " + runs.get(0)[0] + "-" + runs.get(0)[1]
                        + " expected " + first[0] + "-" + first[1]);
            }
        }
        System.out.println("ok " + name + " -> " + runs.size() + " run(s)");
    }

    public static void main(String[] args) {
        float[] scores = buffer();

        mark(scores, 10, 100, 110);
        expect("middle run", LaneRowsDecoder.runsAt(scores, 10, W, H, 2), 1,
                new float[]{100f / W, 110f / W}, 1e-6f);

        mark(scores, 20, 0, 5);
        expect("run touching left edge", LaneRowsDecoder.runsAt(scores, 20, W, H, 2), 1,
                new float[]{0f, 5f / W}, 1e-6f);

        mark(scores, 30, 635, 640);
        expect("run touching right edge", LaneRowsDecoder.runsAt(scores, 30, W, H, 2), 1,
                new float[]{635f / W, 1f}, 1e-6f);

        expect("empty row", LaneRowsDecoder.runsAt(scores, 40, W, H, 2), 0, null, 0f);

        mark(scores, 50, 200, 201);
        expect("single pixel below minimum", LaneRowsDecoder.runsAt(scores, 50, W, H, 2), 0, null, 0f);
        expect("single pixel allowed", LaneRowsDecoder.runsAt(scores, 50, W, H, 1), 1,
                new float[]{200f / W, 201f / W}, 1e-6f);

        mark(scores, 60, 10, 20);
        mark(scores, 60, 300, 310);
        expect("two runs in one row", LaneRowsDecoder.runsAt(scores, 60, W, H, 2), 2,
                new float[]{10f / W, 20f / W}, 1e-6f);

        boolean threw = false;
        try {
            LaneRowsDecoder.runsAt(scores, H, W, H, 2);
        } catch (IllegalArgumentException expected) {
            threw = true;
        }
        if (!threw) throw new AssertionError("row out of range should throw");
        System.out.println("ok row out of range rejected");
        System.out.println("ALL CHECKS PASSED");
    }
}
