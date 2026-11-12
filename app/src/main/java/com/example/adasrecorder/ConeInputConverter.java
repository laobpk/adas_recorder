package com.example.adasrecorder;

import java.util.Arrays;

/** Reusable RGB letterbox; half-pixel bilinear sampling, RGB/255 NCHW. Single worker only. */
final class ConeInputConverter {
    private final float[] input = new float[3 * 416 * 416];
    float[] convert(int[] pixels, int width, int height) {
        if (width <= 0 || height <= 0 || (long)width * height != pixels.length)
            throw new IllegalArgumentException("Invalid RGB dimensions");
        double scale = Math.min(416.0 / width, 416.0 / height);
        int nw = (int)Math.rint(width * scale), nh = (int)Math.rint(height * scale);
        if (nw == 0 || nh == 0) throw new IllegalArgumentException("Unsupported aspect ratio");
        int left = (int)Math.rint((416 - nw)/2.0 - .1), top = (int)Math.rint((416 - nh)/2.0 - .1);
        Arrays.fill(input, 114f / 255);
        for (int y=0; y<nh; y++) {
            double sy = Math.max(0, Math.min(height-1, (y+.5)*height/nh-.5));
            int y0=(int)sy, y1=Math.min(height-1,y0+1);double fy=sy-y0;
            for (int x=0; x<nw; x++) {
                double sx=Math.max(0,Math.min(width-1,(x+.5)*width/nw-.5));
                int x0=(int)sx,x1=Math.min(width-1,x0+1);double fx=sx-x0;
                int a=pixels[y0*width+x0],b=pixels[y0*width+x1],c=pixels[y1*width+x0],d=pixels[y1*width+x1];
                for(int channel=0;channel<3;channel++) {
                    int shift=16-channel*8;
                    double upper=((a>>shift)&255)*(1-fx)+((b>>shift)&255)*fx;
                    double lower=((c>>shift)&255)*(1-fx)+((d>>shift)&255)*fx;
                    int value=(int)Math.floor(upper*(1-fy)+lower*fy+.5);
                    input[channel*416*416+(y+top)*416+x+left]=value/255f;
                }
            }
        }
        return input;
    }
}
