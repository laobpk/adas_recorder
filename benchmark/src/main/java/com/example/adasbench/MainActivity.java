package com.example.adasbench;
import android.app.Activity;
import android.os.Bundle;
import android.widget.TextView;
import android.os.Debug;
import ai.onnxruntime.*;
import java.io.*;
import java.nio.*;
import java.nio.file.*;
import java.util.*;
import org.json.*;
public class MainActivity extends Activity {
 TextView status;
 public void onCreate(Bundle b) {super.onCreate(b);status=new TextView(this);status.setText("ADAS CPU benchmark: fixed tensor, no camera");setContentView(status);getWindow().addFlags(128);new Thread(this::runBench).start();}
 void runBench() { execute(this); }
 public static void execute(android.content.Context context) {
 JSONObject report=new JSONObject();
 try {
 File dir=context.getExternalFilesDir(null); OrtEnvironment env=OrtEnvironment.getEnvironment();
 JSONArray runs=new JSONArray();report.put("runs",runs);report.put("scope","CPU inference only; fixed input; no camera/preprocessing/postprocessing");
 for(String model:new String[]{"yolop-640","yolox"}) {
 byte[] bytes=Files.readAllBytes(new File(dir,model+".bin").toPath());
 FloatBuffer data=ByteBuffer.wrap(bytes).order(ByteOrder.LITTLE_ENDIAN).asFloatBuffer();
 for(int threads:new int[]{2,4}) {
 try(OrtSession.SessionOptions options=new OrtSession.SessionOptions()) {
 options.setIntraOpNumThreads(threads);options.setInterOpNumThreads(1);
 long begin=System.nanoTime();
 try(OrtSession session=env.createSession(new File(dir,model+".onnx").toString(),options);
 OnnxTensor tensor=OnnxTensor.createTensor(env,data,new long[]{1,3,640,640})) {
 JSONObject row=new JSONObject();row.put("model",model);row.put("threads",threads);row.put("loadMs",(System.nanoTime()-begin)/1e6);
 Map<String,OnnxTensor> inputs=Collections.singletonMap(session.getInputNames().iterator().next(),tensor);
 JSONArray timings=new JSONArray();JSONArray checks=new JSONArray();
 for(int i=0;i<23;i++) {
 long start=System.nanoTime();
 try(OrtSession.Result result=session.run(inputs)) {
 double ms=(System.nanoTime()-start)/1e6;if(i>=3)timings.put(ms);
 if(i==22)for(Map.Entry<String,OnnxValue> entry:result) {
 OnnxTensor output=(OnnxTensor)entry.getValue();FloatBuffer fb=output.getFloatBuffer();
 JSONObject check=new JSONObject();check.put("name",entry.getKey());check.put("size",fb.remaining());JSONArray values=new JSONArray();
 for(int n=0;n<32;n++)values.put((double)fb.get(n*(fb.limit()-1)/31));check.put("samples",values);checks.put(check);
 }
 }
 }
 row.put("samplesMs",timings);row.put("outputChecks",checks);row.put("pssKb",Debug.getPss());runs.put(row);
 Files.write(new File(dir,"report.json").toPath(),report.toString(2).getBytes("UTF-8"));
 
 }
 }
 }
 }
 report.put("status","complete");
 }catch(Throwable e){try{report.put("status","failed");report.put("error",e.toString());}catch(Exception ignored){}}
 try{Files.write(new File(context.getExternalFilesDir(null),"report.json").toPath(),report.toString(2).getBytes("UTF-8"));}catch(Exception ignored){}
 
 }
}
