package com.example.adasrecorder;

import java.nio.ByteBuffer;
import java.util.Arrays;

/** Single inference worker owns this reusable input. RGB math matches the original converter. */
final class YuvInputConverter {
    final float[] input = new float[3 * 640 * 640];
    private final float[][] normalized = new float[3][256];
    private final byte[][] planes = new byte[3][];

    YuvInputConverter() {
        float[] mean = {.485f, .456f, .406f}, std = {.229f, .224f, .225f};
        for (int c = 0; c < 3; c++) {
            for (int value = 0; value < 256; value++)
                normalized[c][value] = (value / 255f - mean[c]) / std[c];
            Arrays.fill(input, c * 640 * 640, (c + 1) * 640 * 640, normalized[c][114]);
        }
    }

    private byte[] copy(int plane, ByteBuffer source) {
        // Original converter uses absolute offsets from zero, independent of position.
        int size = source.limit();
        if (planes[plane] == null || planes[plane].length != size) planes[plane] = new byte[size];
        ByteBuffer view = source.duplicate();
        view.position(0);
        view.get(planes[plane]);
        return planes[plane];
    }

    float[] convert(int w, int h, ByteBuffer y, int ys, int yp,
                    ByteBuffer u, int us, int up, ByteBuffer v, int vs, int vp, int[] pixels) {
        if (w != 640 || h != 360) throw new IllegalArgumentException("Expected 640x360 camera input");
        byte[] yyPlane = copy(0, y), uuPlane = copy(1, u), vvPlane = copy(2, v);
        for (int row = 0; row < h; row++) for (int col = 0; col < w; col++) {
            int yy = Math.max(0, (yyPlane[row * ys + col * yp] & 255) - 16);
            int uu = (uuPlane[(row / 2) * us + (col / 2) * up] & 255) - 128;
            int vv = (vvPlane[(row / 2) * vs + (col / 2) * vp] & 255) - 128;
            int red = clamp(Math.round(1.164383f * yy + 1.596027f * vv));
            int green = clamp(Math.round(1.164383f * yy - .391762f * uu - .812968f * vv));
            int blue = clamp(Math.round(1.164383f * yy + 2.017232f * uu));
            if (pixels != null) pixels[row * w + col] = 0xff000000 | red << 16 | green << 8 | blue;
            int at = (row + 140) * 640 + col;
            input[at] = normalized[0][red];
            input[640 * 640 + at] = normalized[1][green];
            input[2 * 640 * 640 + at] = normalized[2][blue];
        }
        return input;
    }

    private static int clamp(int v) { return Math.min(255, Math.max(0, v)); }
}
