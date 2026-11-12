package com.example.adasrecorder;
import android.app.Instrumentation;
import android.os.Bundle;
import java.io.File;
import java.nio.file.Files;
import org.json.JSONObject;
final class ConeFailureRegression {
 static void run(Instrumentation inst){Bundle result=new Bundle();try{
  if(!"IDLE".equals(inst.getTargetContext().getSharedPreferences("recording_status",0).getString("state","")))throw new IllegalStateException("Recorder must be IDLE");
  File root=new File(inst.getTargetContext().getExternalFilesDir(null),"cone-failure-"+System.currentTimeMillis());root.mkdirs();
  for(String mode:new String[]{"missing","invalid-input"}){
   File dir=new File(root,mode);dir.mkdirs();File model=mode.equals("missing")?new File(dir,"not-present.onnx"):new File(inst.getTargetContext().getExternalFilesDir(null),"cone-benchmark/coneslayer.onnx");
   ConeExperiment experiment=new ConeExperiment(model,dir);if(!experiment.due(1))throw new AssertionError("Not initially due");experiment.analyze(new int[0],640,360,1,1);
   if(experiment.due(9000000000L))throw new AssertionError("Failure retried");experiment.close();experiment.close();
   java.util.List<String> lines=Files.readAllLines(new File(dir,"cone-candidates.jsonl").toPath());if(lines.size()!=1)throw new AssertionError("Error log count");JSONObject row=new JSONObject(lines.get(0));if(!row.getBoolean("disabled")||!row.has("error"))throw new AssertionError("No error");
  }
  result.putString("stream","PASS: missing model and invalid RGB are isolated, no retry, close idempotent; "+root);inst.finish(-1,result);
 }catch(Throwable e){result.putString("stream",android.util.Log.getStackTraceString(e));inst.finish(0,result);}}
}
