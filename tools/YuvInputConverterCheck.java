package com.example.adasrecorder;
import java.nio.ByteBuffer;
import java.util.Random;
public class YuvInputConverterCheck {
 static int clamp(int v){return Math.max(0,Math.min(255,v));}
 public static void main(String[] args){
  Random random=new Random(20261104); YuvInputConverter converter=new YuvInputConverter();
  float[] mean={.485f,.456f,.406f},std={.229f,.224f,.225f};
  for(int test=0;test<6;test++){
   int yp=1,cp=test%2+1,ys=640+test*8,cs=320*cp+test*8;
   ByteBuffer y=ByteBuffer.allocateDirect(ys*359+640),u=ByteBuffer.allocateDirect(cs*179+319*cp+1),v=ByteBuffer.allocateDirect(u.limit());
   for(ByteBuffer plane:new ByteBuffer[]{y,u,v}){for(int i=0;i<plane.limit();i++)plane.put(i,(byte)random.nextInt(256));plane.position(test);}
   int[] pixels=new int[640*360];
   float[] actual=converter.convert(640,360,y,ys,yp,u,cs,cp,v,cs,cp,pixels);
   for(int row=0;row<640;row++)for(int col=0;col<640;col++){
    int[] rgb={114,114,114};
    if(row>=140&&row<500){int yy=Math.max(0,(y.get((row-140)*ys+col)&255)-16),uu=(u.get(((row-140)/2)*cs+(col/2)*cp)&255)-128,vv=(v.get(((row-140)/2)*cs+(col/2)*cp)&255)-128;
     rgb=new int[]{clamp(Math.round(1.164383f*yy+1.596027f*vv)),clamp(Math.round(1.164383f*yy-.391762f*uu-.812968f*vv)),clamp(Math.round(1.164383f*yy+2.017232f*uu))};
     if(pixels[(row-140)*640+col]!=(0xff000000|rgb[0]<<16|rgb[1]<<8|rgb[2]))throw new AssertionError("pixel");
    }
    for(int c=0;c<3;c++)if(Float.floatToIntBits(actual[c*640*640+row*640+col])!=Float.floatToIntBits((rgb[c]/255f-mean[c])/std[c]))throw new AssertionError("tensor");
   }
   if(y.position()!=test||u.position()!=test||v.position()!=test)throw new AssertionError("position changed");
   if(actual!=converter.convert(640,360,y,ys,yp,u,cs,cp,v,cs,cp,null))throw new AssertionError("buffer not reused");
  }
  System.out.println("PASS: 6 layouts, all RGB pixels and tensor bits incl padding; reuse/headless/source positions");
 }
}
