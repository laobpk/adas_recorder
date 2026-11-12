package com.example.adasrecorder;
import java.nio.*;
import java.nio.file.*;
import java.util.*;
public class ConeDecoderCheck {
 public static void main(String[] args)throws Exception{
  byte[] data=Files.readAllBytes(Paths.get(args[0]));FloatBuffer raw=ByteBuffer.wrap(data).order(ByteOrder.LITTLE_ENDIAN).asFloatBuffer();
  ArrayList<float[]> boxes=ConeDecoder.decode(raw,Integer.parseInt(args[1]),Integer.parseInt(args[2]));
  System.out.print("[");for(int i=0;i<boxes.size();i++){if(i>0)System.out.print(",");System.out.print(Arrays.toString(boxes.get(i)));}System.out.println("]");
 }
}
