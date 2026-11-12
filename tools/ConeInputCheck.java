package com.example.adasrecorder;
import java.nio.*;
import java.nio.file.*;
public class ConeInputCheck {
 public static void main(String[] args)throws Exception{
  byte[] rgb=Files.readAllBytes(Paths.get(args[0]));int[] pixels=new int[rgb.length/3];
  for(int i=0;i<pixels.length;i++)pixels[i]=0xff000000|((rgb[i*3]&255)<<16)|((rgb[i*3+1]&255)<<8)|(rgb[i*3+2]&255);
  ConeInputConverter converter=new ConeInputConverter();float[] input=converter.convert(pixels,Integer.parseInt(args[1]),Integer.parseInt(args[2]));
  ByteBuffer bytes=ByteBuffer.allocate(input.length*4).order(ByteOrder.LITTLE_ENDIAN);bytes.asFloatBuffer().put(input);Files.write(Paths.get(args[3]),bytes.array());
  int[] small={0xffff0000};float[] reused=converter.convert(small,1,1);if(input!=reused||reused[0]!=1||reused[416*416]!=0)throw new AssertionError("Reuse failed");
 }
}
