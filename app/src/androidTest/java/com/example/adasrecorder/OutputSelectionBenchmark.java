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
/** Same session/input paired output selection experiment. Does not alter production settings. */
final class OutputSelectionBenchmark {
 static void run(Instrumentation inst){
  Bundle bundle=new Bundle(); PowerManager.WakeLock wake=inst.getTargetContext().getSystemService(PowerManager.class).newWakeLock(PowerManager.PARTIAL_WAKE_LOCK,"ADAS:OutputBench");
  try{
   if(!"IDLE".equals(inst.getTargetContext().getSharedPreferences("recording_status",0).getString("state","")))throw new IllegalStateException("Recorder must be IDLE");
   wake.acquire(120000);File root=inst.getTargetContext().getExternalFilesDir(null),dir=new File(root,"cone-benchmark");OrtEnvironment env=OrtEnvironment.getEnvironment();
   try(OrtSession.SessionOptions opts=new OrtSession.SessionOptions()){
    opts.setIntraOpNumThreads(4);opts.setInterOpNumThreads(1);
    try(OrtSession session=env.createSession(new File(root,"yolop-640.onnx").toString(),opts);OnnxTensor input=JointModelBenchmark.input(env,new File(dir,"vehicle-input.f32"),640)){
     Map<String,OnnxTensor> inputs=Collections.singletonMap(session.getInputNames().iterator().next(),input);
     float[] reference=null;double maxError=0;JSONArray samples=new JSONArray();
     for(int i=0;i<18;i++)for(int j=0;j<2;j++){
      boolean selected=(i+j)%2==0;long start=System.nanoTime();
      try(OrtSession.Result result=selected?session.run(inputs,Collections.singleton("det_out")):session.run(inputs)){
       long end=System.nanoTime();FloatBuffer buffer=((OnnxTensor)result.get("det_out").get()).getFloatBuffer();float[] output=new float[buffer.remaining()];buffer.get(output);
       if(reference==null)reference=output;
       if(output.length!=reference.length)throw new AssertionError("Shape changed");
       for(int k=0;k<output.length;k++){double error=Math.abs((double)output[k]-reference[k]);if(!Double.isFinite(error))throw new AssertionError("Nonfinite");maxError=Math.max(maxError,error);}
       if(i>=3){JSONObject sample=new JSONObject();sample.put("pair",i-3);sample.put("selected",selected);sample.put("ms",(end-start)/1e6);samples.put(sample);}
      }
     }
     JSONObject report=new JSONObject();report.put("samples",samples);report.put("maxAbsDetectionDifference",maxError);report.put("scope","One fixed input, alternating all outputs versus det_out only, 3 warmup and 15 measured pairs; no camera/preprocessing/decode");
     Files.write(new File(dir,"output-selection.json").toPath(),report.toString(2).getBytes(StandardCharsets.UTF_8));
     if(maxError>1e-5)throw new AssertionError("Detection difference "+maxError);
     bundle.putString("stream","PASS: paired output selection; maxAbs="+maxError);
    }
   }
   inst.finish(-1,bundle);
  }catch(Throwable e){bundle.putString("stream",android.util.Log.getStackTraceString(e));inst.finish(0,bundle);}finally{if(wake.isHeld())wake.release();}
 }
}
