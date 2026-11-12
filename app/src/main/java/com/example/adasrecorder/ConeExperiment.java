package com.example.adasrecorder;
import android.os.SystemClock;
import android.util.Log;
import java.io.*;
import java.nio.FloatBuffer;
import java.util.Collections;
import ai.onnxruntime.*;
import org.json.*;
/** Optional single-worker experiment. Failures disable only this branch. No detection means unknown. */
final class ConeExperiment implements AutoCloseable {
 static volatile String status="锥桶实验未运行";
 private final File model, directory;
 private OrtSession engine;
 private OrtSession.SessionOptions options;
 private FileWriter log;
 private ConeInputConverter converter;
 private long lastStart=-1;
 private boolean disabled;
 ConeExperiment(File model,File directory){this.model=model;this.directory=directory;status="锥桶实验等待首帧";}
 boolean due(long now){return !disabled&&(lastStart<0||now-lastStart>=3000000000L);}
 void analyze(int[] pixels,int width,int height,long sensor,long received){
  if(!due(received))return;lastStart=received;
  try{
   if(log==null)log=new FileWriter(new File(directory,"cone-candidates.jsonl"));
   if(engine==null){
    if(!model.isFile())throw new IOException("Experimental cone model missing");
    options=new OrtSession.SessionOptions();options.setIntraOpNumThreads(4);options.setInterOpNumThreads(1);
    engine=OrtEnvironment.getEnvironment().createSession(model.toString(),options);converter=new ConeInputConverter();
   }
   long start=SystemClock.elapsedRealtimeNanos();float[] values=converter.convert(pixels,width,height);JSONArray boxes=new JSONArray();
   try(OnnxTensor input=OnnxTensor.createTensor(OrtEnvironment.getEnvironment(),FloatBuffer.wrap(values),new long[]{1,3,416,416});OrtSession.Result result=engine.run(Collections.singletonMap("images",input),Collections.singleton("output"))){
    for(float[] box:ConeDecoder.decode(((OnnxTensor)result.get(0)).getFloatBuffer(),width,height))boxes.put(new JSONArray(box));
   }
   long done=SystemClock.elapsedRealtimeNanos();JSONObject row=new JSONObject();row.put("schemaVersion",1);row.put("sensorTimestampNs",sensor);row.put("receivedNs",received);row.put("completedNs",done);row.put("experimental",true);row.put("scope","orange cone candidates only; no clearance inference");row.put("coordinateSpace","normalized_camera_yuv_unrotated");row.put("imageWidth",width);row.put("imageHeight",height);row.put("boxes",boxes);row.put("inferenceAndPreparationMs",(done-start)/1e6);row.put("totalFromReceivedMs",(done-received)/1e6);log.write(row.toString()+"\n");log.flush();status="锥桶实验：最近采样 "+boxes.length()+" 个候选（非确认障碍物），仅写日志";
  }catch(Exception e){status="锥桶实验已停用："+e.getMessage();disabled=true;Log.e("ADAS-Cone","Experimental branch disabled",e);try{if(log!=null){JSONObject error=new JSONObject();error.put("error",e.toString());error.put("disabled",true);error.put("sensorTimestampNs",sensor);log.write(error.toString()+"\n");log.flush();}}catch(Exception ignored){}close();}
 }
 public void close(){if(!disabled)status="锥桶实验已停止";disabled=true;try{if(engine!=null)engine.close();}catch(Exception ignored){}try{if(options!=null)options.close();}catch(Exception ignored){}try{if(log!=null)log.close();}catch(Exception ignored){}engine=null;options=null;log=null;converter=null;}
}
