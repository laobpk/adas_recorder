package com.example.adasrecorder;
import android.app.Instrumentation;
import android.os.*;
import java.io.File;
import java.nio.*;
import java.nio.file.Files;
import java.util.*;
import ai.onnxruntime.*;
import org.json.*;

/** Paired fixed-input measurements, no camera and no production settings change. */
final class JointModelBenchmark {
 static OnnxTensor input(OrtEnvironment env,File file,int size)throws Exception {
  byte[] bytes=Files.readAllBytes(file.toPath());if(bytes.length!=3*size*size*4)throw new IllegalArgumentException("Input length");
  return OnnxTensor.createTensor(env,ByteBuffer.wrap(bytes).order(ByteOrder.LITTLE_ENDIAN).asFloatBuffer(),new long[]{1,3,size,size});
 }
 static void run(Instrumentation inst) {
  Bundle bundle=new Bundle();PowerManager.WakeLock lock=inst.getTargetContext().getSystemService(PowerManager.class).newWakeLock(PowerManager.PARTIAL_WAKE_LOCK,"ADAS:JointBench");
  try {
   String state=inst.getTargetContext().getSharedPreferences("recording_status",0).getString("state","");
   if(!"IDLE".equals(state))throw new IllegalStateException("Recorder must be IDLE");
   lock.acquire(120000);File root=inst.getTargetContext().getExternalFilesDir(null),dir=new File(root,"cone-benchmark");OrtEnvironment env=OrtEnvironment.getEnvironment();
   try(OrtSession.SessionOptions opts=new OrtSession.SessionOptions()) {
    opts.setIntraOpNumThreads(4);opts.setInterOpNumThreads(1);
    try(OrtSession vehicle=env.createSession(new File(root,"yolop-640.onnx").toString(),opts);
        OrtSession cone=env.createSession(new File(dir,"coneslayer.onnx").toString(),opts);
        OnnxTensor v=input(env,new File(dir,"vehicle-input.f32"),640);
        OnnxTensor c=input(env,new File(dir,"input.f32"),416)) {
     JSONArray samples=new JSONArray();
     for(int i=0;i<25;i++) {
      // Alternate order to avoid assigning every later/hotter measurement to one mode.
      for(int j=0;j<2;j++) {
       boolean combined=(i+j)%2==0;long start=System.nanoTime();
       try(OrtSession.Result r=vehicle.run(Collections.singletonMap(vehicle.getInputNames().iterator().next(),v))) {if(r.size()<2)throw new IllegalStateException("Missing vehicle outputs");}
       long mid=System.nanoTime();
       if(combined)try(OrtSession.Result r=cone.run(Collections.singletonMap("images",c),Collections.singleton("output"))) {if(r.size()!=1)throw new IllegalStateException("Missing cone output");}
       long end=System.nanoTime();
       if(i>=5){JSONObject row=new JSONObject();row.put("pair",i-5);row.put("combined",combined);row.put("vehicleMs",(mid-start)/1e6);row.put("coneMs",(end-mid)/1e6);row.put("totalMs",(end-start)/1e6);samples.put(row);}
      }
     }
     JSONObject out=new JSONObject();out.put("samples",samples);out.put("scope","Both models resident, alternating YOLOP-only vs sequential YOLOP+cone, 5 warmup pairs/20 measured pairs. Fixed input, no camera/preprocessing/NMS, no sampling interval.");
     Files.write(new File(dir,"joint-result.json").toPath(),out.toString(2).getBytes(java.nio.charset.StandardCharsets.UTF_8));bundle.putString("stream","PASS: 20 paired measurements saved");
    }
   }
   inst.finish(-1,bundle);
  }catch(Throwable e){bundle.putString("stream",android.util.Log.getStackTraceString(e));inst.finish(0,bundle);}finally{if(lock.isHeld())lock.release();}
 }
}
