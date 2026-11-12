package com.example.adasrecorder;
import android.app.Instrumentation;
import android.os.*;
import java.io.File;
import java.nio.file.Files;
import java.nio.charset.StandardCharsets;
import java.util.*;
import ai.onnxruntime.*;
import org.json.*;
final class ConeDecodeRegression {
 static void run(Instrumentation inst){
  Bundle bundle=new Bundle();PowerManager.WakeLock wake=inst.getTargetContext().getSystemService(PowerManager.class).newWakeLock(PowerManager.PARTIAL_WAKE_LOCK,"ADAS:ConeDecode");
  try{
   if(!"IDLE".equals(inst.getTargetContext().getSharedPreferences("recording_status",0).getString("state","")))throw new IllegalStateException("Recorder must be IDLE");
   wake.acquire(60000);File dir=new File(inst.getTargetContext().getExternalFilesDir(null),"cone-benchmark");OrtEnvironment env=OrtEnvironment.getEnvironment();
   JSONArray expected=new JSONArray(new String(Files.readAllBytes(new File(dir,"pc-decoded.json").toPath()),StandardCharsets.UTF_8));
   try(OrtSession.SessionOptions opts=new OrtSession.SessionOptions()){
    opts.setIntraOpNumThreads(4);opts.setInterOpNumThreads(1);
    try(OrtSession session=env.createSession(new File(dir,"coneslayer.onnx").toString(),opts);OnnxTensor input=JointModelBenchmark.input(env,new File(dir,"input.f32"),416);OrtSession.Result result=session.run(Collections.singletonMap("images",input),Collections.singleton("output"))){
     ArrayList<float[]> boxes=ConeDecoder.decode(((OnnxTensor)result.get(0)).getFloatBuffer(),1280,720);
     if(boxes.size()!=expected.length())throw new AssertionError("Box count differs");
     double maxError=0;JSONArray decoded=new JSONArray();
     for(int i=0;i<boxes.size();i++){float[] box=boxes.get(i);decoded.put(new JSONArray(box));for(int j=0;j<5;j++)maxError=Math.max(maxError,Math.abs(box[j]-expected.getJSONArray(i).getDouble(j)));}
     JSONObject report=new JSONObject();report.put("boxes",decoded);report.put("maxAbsDifference",maxError);report.put("scope","One precomputed real RGB input tensor; full mobile inference and Java NMS vs PC; excludes live camera resize/YUV");
     Files.write(new File(dir,"decode-result.json").toPath(),report.toString(2).getBytes(StandardCharsets.UTF_8));
     if(!Double.isFinite(maxError)||maxError>1e-5)throw new AssertionError("Difference "+maxError);
     bundle.putString("stream","PASS: "+boxes.size()+" decoded boxes maxAbs="+maxError);
    }
   }
   inst.finish(-1,bundle);
  }catch(Throwable e){bundle.putString("stream",android.util.Log.getStackTraceString(e));inst.finish(0,bundle);}finally{if(wake.isHeld())wake.release();}
 }
}
