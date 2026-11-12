package com.example.adasrecorder;
import android.app.Instrumentation;
import android.os.*;
import java.io.File;
import java.nio.FloatBuffer;
import java.nio.file.Files;
import java.nio.charset.StandardCharsets;
import java.util.*;
import ai.onnxruntime.*;
import org.json.*;
/** One session resident at a time, mirrored order limits ordering bias. */
final class ThreadCountBenchmark {
 static void run(Instrumentation inst){
  Bundle bundle=new Bundle();PowerManager.WakeLock wake=inst.getTargetContext().getSystemService(PowerManager.class).newWakeLock(PowerManager.PARTIAL_WAKE_LOCK,"ADAS:ThreadBench");
  try{
   if(!"IDLE".equals(inst.getTargetContext().getSharedPreferences("recording_status",0).getString("state","")))throw new IllegalStateException("Recorder must be IDLE");
   wake.acquire(180000);File root=inst.getTargetContext().getExternalFilesDir(null),dir=new File(root,"cone-benchmark");OrtEnvironment env=OrtEnvironment.getEnvironment();JSONArray samples=new JSONArray();float[] reference=null;double maxError=0;
   int block=0;
   for(int threads:new int[]{4,2,1,1,2,4}){
    try(OrtSession.SessionOptions opts=new OrtSession.SessionOptions()){
     opts.setIntraOpNumThreads(threads);opts.setInterOpNumThreads(1);
     try(OrtSession session=env.createSession(new File(root,"yolop-640.onnx").toString(),opts);OnnxTensor input=JointModelBenchmark.input(env,new File(dir,"vehicle-input.f32"),640)){
      for(int i=0;i<11;i++){
       long start=System.nanoTime();
       try(OrtSession.Result result=session.run(Collections.singletonMap(session.getInputNames().iterator().next(),input))){
        long end=System.nanoTime();FloatBuffer buffer=((OnnxTensor)result.get("det_out").get()).getFloatBuffer();float[] output=new float[buffer.remaining()];buffer.get(output);double error=0;
        if(reference==null)reference=output;
        if(output.length!=reference.length)throw new AssertionError("Shape mismatch");
        for(int k=0;k<output.length;k++){double delta=Math.abs((double)output[k]-reference[k]);if(!Double.isFinite(delta))throw new AssertionError("Nonfinite");error=Math.max(error,delta);}
        maxError=Math.max(maxError,error);
        if(i>=3){JSONObject sample=new JSONObject();sample.put("block",block);sample.put("threads",threads);sample.put("ms",(end-start)/1e6);sample.put("maxAbsDetectionDifference",error);samples.put(sample);}
       }
      }
     }
    }
    block++;
   }
   JSONObject report=new JSONObject();report.put("samples",samples);report.put("maxAbsDetectionDifference",maxError);report.put("scope","One fixed input; separate sessions sequentially 4,2,1,1,2,4 threads; 3 warmup + 8 measured each; full outputs; no camera/preprocessing/decoding; raw detection differences only");
   Files.write(new File(dir,"thread-count.json").toPath(),report.toString(2).getBytes(StandardCharsets.UTF_8));bundle.putString("stream","DONE: thread benchmark maxAbs="+maxError);inst.finish(-1,bundle);
  }catch(Throwable e){bundle.putString("stream",android.util.Log.getStackTraceString(e));inst.finish(0,bundle);}finally{if(wake.isHeld())wake.release();}
 }
}
