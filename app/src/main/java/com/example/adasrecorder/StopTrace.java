package com.example.adasrecorder;
import java.io.File;
import java.io.FileWriter;
import org.json.JSONObject;
final class StopTrace {
 static void write(File directory,String phase){
  if(directory==null)return;
  try(FileWriter out=new FileWriter(new File(directory,"stop_trace.jsonl"),true)){
   JSONObject row=new JSONObject();row.put("elapsedNs",android.os.SystemClock.elapsedRealtimeNanos());row.put("wallMs",System.currentTimeMillis());row.put("phase",phase);out.write(row.toString()+"\n");
  }catch(Exception e){android.util.Log.w("ADASStopTrace","Trace write failed",e);}
 }
}
