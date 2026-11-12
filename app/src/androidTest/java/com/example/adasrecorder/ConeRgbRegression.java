package com.example.adasrecorder;
import android.app.Instrumentation;
import android.os.*;
import java.io.File;
import java.nio.*;
import java.nio.file.Files;
import java.nio.charset.StandardCharsets;
import java.util.*;
import ai.onnxruntime.*;
import org.json.*;
final class ConeRgbRegression {
 static void run(Instrumentation inst){
  Bundle bundle=new Bundle();PowerManager.WakeLock wake=inst.getTargetContext().getSystemService(PowerManager.class).newWakeLock(PowerManager.PARTIAL_WAKE_LOCK,"ADAS:ConeRgb");
  try{
   if(!"IDLE".equals(inst.getTargetContext().getSharedPreferences("recording_status",0).getString("state","")))throw new IllegalStateException("Recorder must be IDLE");
   wake.acquire(60000);File dir=new File(inst.getTargetContext().getExternalFilesDir(null),"cone-benchmark");OrtEnvironment env=OrtEnvironment.getEnvironment();JSONArray references=new JSONArray(new String(Files.readAllBytes(new File(dir,"inference-comparison.json").toPath()),StandardCharsets.UTF_8));JSONArray reports=new JSONArray();
   try(OrtSession.SessionOptions opts=new OrtSession.SessionOptions()){
    opts.setIntraOpNumThreads(4);opts.setInterOpNumThreads(1);
    try(OrtSession session=env.createSession(new File(dir,"coneslayer.onnx").toString(),opts)){
     ConeInputConverter converter=new ConeInputConverter();
     for(int test=0;test<2;test++){
      int width=test==0?1280:640,height=test==0?720:360;String name=test==0?"road1280":"road640";byte[] rgb=Files.readAllBytes(new File(dir,name+".rgb").toPath());if(rgb.length!=width*height*3)throw new AssertionError("RGB size");int[] pixels=new int[width*height];
      for(int i=0;i<pixels.length;i++)pixels[i]=0xff000000|((rgb[3*i]&255)<<16)|((rgb[3*i+1]&255)<<8)|(rgb[3*i+2]&255);
      long start=System.nanoTime();float[] tensorValues=converter.convert(pixels,width,height);double prepareMs=(System.nanoTime()-start)/1e6;
      FloatBuffer desktop=ByteBuffer.wrap(Files.readAllBytes(new File(dir,name+".f32").toPath())).order(ByteOrder.LITTLE_ENDIAN).asFloatBuffer();if(desktop.remaining()!=tensorValues.length)throw new AssertionError("Tensor size");
      for(float value:tensorValues)if(Float.floatToIntBits(value)!=Float.floatToIntBits(desktop.get()))throw new AssertionError("Tensor mismatch");
      start=System.nanoTime();
      try(OnnxTensor input=OnnxTensor.createTensor(env,FloatBuffer.wrap(tensorValues),new long[]{1,3,416,416});OrtSession.Result result=session.run(Collections.singletonMap("images",input),Collections.singleton("output"))){
       ArrayList<float[]> boxes=ConeDecoder.decode(((OnnxTensor)result.get(0)).getFloatBuffer(),width,height);boxes.sort((a,b)->Float.compare(a[0]+a[2],b[0]+b[2]));double inferenceDecodeMs=(System.nanoTime()-start)/1e6;JSONArray expected=references.getJSONObject(test).getJSONArray("javaInput");if(boxes.size()!=expected.length())throw new AssertionError("Box count");double error=0;JSONArray decoded=new JSONArray();
       for(int i=0;i<boxes.size();i++){float[] box=boxes.get(i);decoded.put(new JSONArray(box));JSONObject ref=expected.getJSONObject(i);for(int j=0;j<5;j++)error=Math.max(error,Math.abs(box[j]-(j==4?ref.getDouble("score"):ref.getJSONArray("box").getDouble(j))));}
       if(!Double.isFinite(error)||error>1e-5)throw new AssertionError("Output mismatch "+error);JSONObject report=new JSONObject();report.put("name",name);report.put("boxes",decoded);report.put("tensorBitExact",true);report.put("maxOutputDifference",error);report.put("prepareMs",prepareMs);report.put("inferenceDecodeMs",inferenceDecodeMs);reports.put(report);
      }
     }
    }
   }
   Files.write(new File(dir,"rgb-result.json").toPath(),reports.toString(2).getBytes(StandardCharsets.UTF_8));bundle.putString("stream","PASS: both real RGB sizes; exact tensors and matching boxes");inst.finish(-1,bundle);
  }catch(Throwable e){bundle.putString("stream",android.util.Log.getStackTraceString(e));inst.finish(0,bundle);}finally{if(wake.isHeld())wake.release();}
 }
}
