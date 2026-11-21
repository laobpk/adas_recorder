package com.example.adasrecorder;
import android.content.Context;
import android.content.SharedPreferences;
import android.media.*;
import android.graphics.*;
import android.os.*;
import ai.onnxruntime.*;
import java.io.*;
import java.nio.*;
import java.util.*;
import org.json.*;
final class PhonePerception {
 static volatile ObservationFrame latest;
 static volatile String status="离线观察未开启";
 final HandlerThread worker=new HandlerThread("adas-inference");
 final ImageReader reader;
 volatile boolean closed;
 final int analysisIntervalMs;
 final boolean renderPreview;
 final AnalysisCadence cadence;
 final YuvInputConverter converter=new YuvInputConverter();
 OrtSession engine;
 OrtSession.SessionOptions options;
 FileWriter log;
 ConeExperiment cones;
 File sampleDir; boolean dumpInput;
 final float[] laneScores=new float[640*640*2];
 PhonePerception(Context context, SessionInfo session) throws Exception {
  this(context,session,context.getSharedPreferences("phone_perception",0),1000,4);
 }
 PhonePerception(Context context, SessionInfo session, int intervalMs, int inferenceThreads) throws Exception {
  this(context,session,null,intervalMs,inferenceThreads);
 }
 private PhonePerception(Context context, SessionInfo session, SharedPreferences prefs,
                         int intervalMs, int inferenceThreads) throws Exception {
  if(inferenceThreads<2||inferenceThreads>4)throw new IllegalArgumentException("Inference requires 2–4 benchmark threads");
  renderPreview=prefs!=null&&prefs.getBoolean("renderPreview",true);
  analysisIntervalMs=prefs==null?intervalMs:AnalysisCadence.normalize(prefs.getInt("intervalMs",1000));
  cadence=prefs==null?AnalysisCadence.forBenchmark(intervalMs):new AnalysisCadence(analysisIntervalMs);
  boolean coneExperiment=prefs!=null&&prefs.getBoolean("coneExperiment",false);
  JSONObject configuration=new JSONObject();configuration.put("analysisIntervalMs",analysisIntervalMs);configuration.put("inferenceThreads",inferenceThreads);configuration.put("renderPreview",renderPreview);configuration.put("samplingPolicy","minimum_start_to_start_no_backlog");configuration.put("observationExpiryMs",2500);configuration.put("coneExperiment",coneExperiment);configuration.put("coneIntervalMs",3000);configuration.put("coneTimingPolicy","sequential after vehicle log; separate completion timestamp");configuration.put("laneLog","rows-15 normalized runs; same lane_line_seg output as preview; not an ego-lane claim");
  try(FileWriter config=new FileWriter(new File(session.dir,"perception-config.json"))){config.write(configuration.toString(2));}
  sampleDir=session.dir;dumpInput=prefs!=null&&prefs.getBoolean("dumpInput",false);
  if(prefs!=null)prefs.edit().putBoolean("dumpInput",false).commit();
  latest=null;status="模型加载中";
  File model=new File(context.getExternalFilesDir(null),"yolop-640.onnx");
  if(!model.isFile())throw new IOException("请先安装YOLOP模型");
  options=new OrtSession.SessionOptions();options.setIntraOpNumThreads(inferenceThreads);options.setInterOpNumThreads(1);
  try{engine=OrtEnvironment.getEnvironment().createSession(model.toString(),options);}catch(Exception e){options.close();throw e;}
  try{log=new FileWriter(new File(session.dir,"perception.jsonl"));}catch(Exception e){engine.close();options.close();throw e;}
  if(coneExperiment)cones=new ConeExperiment(new File(context.getExternalFilesDir(null),"cone-benchmark/coneslayer.onnx"),session.dir);
  reader=ImageReader.newInstance(640,360,ImageFormat.YUV_420_888,2);
  worker.start();reader.setOnImageAvailableListener(r->{
   try(Image image=r.acquireLatestImage()) {
    if(image==null||closed)return;
    long now=SystemClock.elapsedRealtimeNanos();if(!cadence.accept(now))return;
    analyze(image,now);
   }catch(Exception e){status="分析暂停: "+e.getMessage();latest=null;closed=true;
    try{JSONObject failure=new JSONObject();failure.put("error",e.toString());failure.put("stack",android.util.Log.getStackTraceString(e));log.write(failure.toString()+"\n");log.flush();}catch(Exception ignored){}
   }
  },new Handler(worker.getLooper()));
 }
 int component(Image.Plane p,int x,int y){return p.getBuffer().get(y*p.getRowStride()+x*p.getPixelStride())&255;}
 void analyze(Image image,long received) throws Exception {
  long prepareStart=SystemClock.elapsedRealtimeNanos(),prepareCpuStart=Debug.threadCpuTimeNanos();
  int w=image.getWidth(),h=image.getHeight();Image.Plane[] p=image.getPlanes();boolean coneDue=cones!=null&&cones.due(received);int[] pixels=(renderPreview||dumpInput||coneDue)?new int[w*h]:null;
  // Cache plane metadata once: Image.Plane getters need not run for each pixel.
  ByteBuffer yBuffer=p[0].getBuffer(),uBuffer=p[1].getBuffer(),vBuffer=p[2].getBuffer();
  int yStride=p[0].getRowStride(),uStride=p[1].getRowStride(),vStride=p[2].getRowStride();
  int yPixel=p[0].getPixelStride(),uPixel=p[1].getPixelStride(),vPixel=p[2].getPixelStride();
  long conversionStart=SystemClock.elapsedRealtimeNanos();
  float[] input=converter.convert(w,h,yBuffer,yStride,yPixel,uBuffer,uStride,uPixel,vBuffer,vStride,vPixel,pixels);
  long conversionEnd=SystemClock.elapsedRealtimeNanos();
  Bitmap bitmap=null;if(renderPreview||dumpInput){bitmap=Bitmap.createBitmap(w,h,Bitmap.Config.ARGB_8888);bitmap.setPixels(pixels,0,w,0,0,w,h);}if(dumpInput){
   JSONObject meta=new JSONObject();meta.put("width",w);meta.put("height",h);meta.put("sensorTimestampNs",image.getTimestamp());meta.put("receivedNs",received);JSONArray planes=new JSONArray();
   for(int c=0;c<3;c++){ByteBuffer source=p[c].getBuffer().duplicate();int position=source.position();byte[] bytes=new byte[source.remaining()];source.get(bytes);try(FileOutputStream file=new FileOutputStream(new File(sampleDir,"plane-"+c+".bin"))){file.write(bytes);}JSONObject plane=new JSONObject();plane.put("rowStride",p[c].getRowStride());plane.put("pixelStride",p[c].getPixelStride());plane.put("position",position);plane.put("bytes",bytes.length);planes.put(plane);}
   meta.put("planes",planes);try(FileWriter file=new FileWriter(new File(sampleDir,"input-sample.json"))){file.write(meta.toString(2));}
   try(FileOutputStream file=new FileOutputStream(new File(sampleDir,"converted-rgb.png"))){bitmap.compress(Bitmap.CompressFormat.PNG,100,file);}dumpInput=false;
  }
  Canvas canvas=renderPreview?new Canvas(bitmap):null;Paint paint=new Paint();paint.setStyle(Paint.Style.STROKE);paint.setStrokeWidth(2);paint.setColor(Color.YELLOW);
  long begin=SystemClock.elapsedRealtimeNanos(),prepareCpuEnd=Debug.threadCpuTimeNanos();int vehicles=0;JSONArray vehicleBoxes=new JSONArray();JSONArray laneRows=new JSONArray();
  long tensorReadyNs;
  long modelFinishedNs;
  try(OnnxTensor tensor=OnnxTensor.createTensor(OrtEnvironment.getEnvironment(),FloatBuffer.wrap(input),new long[]{1,3,640,640})) {
   tensorReadyNs=SystemClock.elapsedRealtimeNanos();
   try(OrtSession.Result result=engine.run(Collections.singletonMap(engine.getInputNames().iterator().next(),tensor))) {
   modelFinishedNs=SystemClock.elapsedRealtimeNanos();
   FloatBuffer det=((OnnxTensor)result.get("det_out").get()).getFloatBuffer();
   ArrayList<float[]> kept=VehicleDecoder.decode(det,w,h,140,.35f);
   for(float[] box:kept){if(canvas!=null){canvas.drawRect(box[0],box[1],box[2],box[3],paint);paint.setStyle(Paint.Style.FILL);paint.setTextSize(14);String vehicleLabel="机动车 "+Math.round(box[4]*100)+"%";canvas.drawText(vehicleLabel,Math.max(0,Math.min(box[0],w-paint.measureText(vehicleLabel))),Math.min(h-3,box[3]+16),paint);paint.setStyle(Paint.Style.STROKE);}JSONArray entry=new JSONArray();for(float value:box)entry.put((double)value);vehicleBoxes.put(entry);}
   vehicles=kept.size();if(canvas!=null){FloatBuffer lane=((OnnxTensor)result.get("lane_line_seg").get()).getFloatBuffer();paint.setColor(Color.CYAN);paint.setStrokeWidth(2);
   for(int y=126;y<316;y+=3)for(int x=0;x<w;x+=3){int a=(y+140)*640+x;if(lane.get(640*640+a)>lane.get(a))canvas.drawPoint(x,y,paint);}}
   {FloatBuffer laneLog=((OnnxTensor)result.get("lane_line_seg").get()).getFloatBuffer();laneLog.get(laneScores);for(int yi=0;yi<15;yi++){int row=140+(int)Math.round((0.50+yi*0.03)*360);if(row<140||row>=500)continue;java.util.List<float[]> found=LaneRowsDecoder.runsAt(laneScores,row,640,640,2);if(!found.isEmpty()){JSONArray runs=new JSONArray();for(float[] run:found){JSONArray pair=new JSONArray();pair.put((double)run[0]);pair.put((double)run[1]);runs.put(pair);}JSONObject item=new JSONObject();item.put("y",(row-140)/360.0);item.put("runs",runs);laneRows.put(item);}}}
   }
  }
  long done=SystemClock.elapsedRealtimeNanos();
  JSONObject row=new JSONObject();row.put("sensorTimestampNs",image.getTimestamp());row.put("receivedNs",received);row.put("completedNs",done);row.put("renderPreview",renderPreview);row.put("inputAllocationMs",(conversionStart-prepareStart)/1e6);row.put("colorConversionMs",(conversionEnd-conversionStart)/1e6);row.put("previewPreparationMs",(begin-conversionEnd)/1e6);row.put("prepareThreadCpuMs",(prepareCpuEnd-prepareCpuStart)/1e6);row.put("preprocessMs",(begin-received)/1e6);row.put("pipelineMs",(done-received)/1e6);row.put("inferenceAndDecodeMs",(done-begin)/1e6);
  row.put("inputTensorMs",(tensorReadyNs-begin)/1e6);
  row.put("modelRunMs",(modelFinishedNs-tensorReadyNs)/1e6);
  row.put("outputDecodeAndReleaseMs",(done-modelFinishedNs)/1e6);
  row.put("vehicleCandidates",vehicles);row.put("schemaVersion",2);row.put("coordinateSpace","camera_yuv_unrotated");row.put("imageWidth",w);row.put("imageHeight",h);row.put("vehicleBoxes",vehicleBoxes);row.put("laneRows",laneRows);row.put("yuvPolicy","BT601 limited experimental; not yet calibrated");log.write(row.toString()+"\n");log.flush();
  if(coneDue&&!closed)cones.analyze(pixels,w,h,image.getTimestamp(),received);
  if(!closed){String label="低频观察帧（间隔至少"+(analysisIntervalMs/1000.0)+"秒） 车辆候选 "+vehicles+" / "+(done-received)/1000000+"ms";latest=renderPreview?new ObservationFrame(bitmap,received,done,label):null;status=label+(renderPreview?"":" · 画面显示已关闭");if(!renderPreview&&bitmap!=null)bitmap.recycle();}
 }
 static int clamp(int v){return Math.min(255,Math.max(0,v));}
 static float iou(float[] a,float[] b){float area=Math.max(0,Math.min(a[2],b[2])-Math.max(a[0],b[0]))*Math.max(0,Math.min(a[3],b[3])-Math.max(a[1],b[1]));return area/Math.max(1,(a[2]-a[0])*(a[3]-a[1])+(b[2]-b[0])*(b[3]-b[1])-area);}
 void close(){closed=true;latest=null;reader.setOnImageAvailableListener(null,null);new Handler(worker.getLooper()).post(()->{reader.close();if(cones!=null)cones.close();try{engine.close();options.close();log.close();}catch(Exception ignored){}worker.quitSafely();});try{worker.join(10000);}catch(InterruptedException e){Thread.currentThread().interrupt();}latest=null;status="观察已停止";}
}

