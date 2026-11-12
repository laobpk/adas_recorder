package com.example.adasrecorder;
import java.nio.*;import java.nio.file.*;
public class DecoderCheck {public static void main(String[] args)throws Exception{
FloatBuffer data=ByteBuffer.wrap(Files.readAllBytes(Paths.get(args[0]))).order(ByteOrder.LITTLE_ENDIAN).asFloatBuffer();
for(float[] b:VehicleDecoder.decode(data,640,360,140,.35f))System.out.printf(java.util.Locale.US,"%.9f,%.9f,%.9f,%.9f,%.9f%n",b[0]/640,b[1]/360,b[2]/640,b[3]/360,b[4]);}}
