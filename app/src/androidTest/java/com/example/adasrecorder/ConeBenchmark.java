package com.example.adasrecorder;

import android.app.Instrumentation;
import android.os.Bundle;
import android.os.PowerManager;
import java.io.File;
import java.nio.ByteBuffer;
import java.nio.ByteOrder;
import java.nio.FloatBuffer;
import java.nio.file.Files;
import java.util.Collections;
import ai.onnxruntime.*;
import org.json.*;

/** Isolated fixed-input inference check; never starts camera or alters production preferences. */
final class ConeBenchmark {
    static void run(Instrumentation inst) {
        Bundle result=new Bundle();
        PowerManager pm=inst.getTargetContext().getSystemService(PowerManager.class);
        PowerManager.WakeLock lock=pm.newWakeLock(PowerManager.PARTIAL_WAKE_LOCK,"ADAS:ConeBenchmark");
        try {
            if("RECORDING".equals(inst.getTargetContext().getSharedPreferences("recording_status",0).getString("state","")))throw new IllegalStateException("Recording active");
            lock.acquire(120000);
            File dir=new File(inst.getTargetContext().getExternalFilesDir(null),"cone-benchmark");
            byte[] data=Files.readAllBytes(new File(dir,"input.f32").toPath());
            if(data.length!=3*416*416*4)throw new IllegalArgumentException("Input size");
            FloatBuffer input=ByteBuffer.wrap(data).order(ByteOrder.LITTLE_ENDIAN).asFloatBuffer();
            OrtEnvironment env=OrtEnvironment.getEnvironment();
            try(OrtSession.SessionOptions opts=new OrtSession.SessionOptions()) {
                opts.setIntraOpNumThreads(4);opts.setInterOpNumThreads(1);
                long begin=System.nanoTime();
                try(OrtSession session=env.createSession(new File(dir,"coneslayer.onnx").getAbsolutePath(),opts);
                    OnnxTensor tensor=OnnxTensor.createTensor(env,input,new long[]{1,3,416,416})) {
                    JSONObject out=new JSONObject();out.put("initializationMs",(System.nanoTime()-begin)/1e6);
                    JSONArray times=new JSONArray();float best=0;float[] bestRow=null;
                    for(int i=0;i<35;i++) {
                        begin=System.nanoTime();
                        try(OrtSession.Result prediction=session.run(Collections.singletonMap("images",tensor),Collections.singleton("output"))) {
                            double elapsed=(System.nanoTime()-begin)/1e6;
                            if(i>=5)times.put(elapsed);
                            if(i==34) {
                                float[][] rows=((float[][][])prediction.get(0).getValue())[0];
                                if(rows.length!=10647)throw new IllegalStateException("Output shape");
                                for(float[] row:rows)if(row[4]*row[5]>best){best=row[4]*row[5];bestRow=row;}
                            }
                        }
                    }
                    out.put("inferenceMs",times);out.put("bestScore",best);out.put("bestRow",new JSONArray(bestRow));
                    out.put("scope","fixed input, CPU 4 threads, 5 warmups/30 measured; excludes camera, preprocessing, NMS and concurrent YOLOP");
                    Files.write(new File(dir,"result.json").toPath(),out.toString(2).getBytes(java.nio.charset.StandardCharsets.UTF_8));
                    result.putString("stream",out.toString());
                }
            }
            inst.finish(-1,result);
        } catch(Throwable e){result.putString("stream",android.util.Log.getStackTraceString(e));inst.finish(0,result);}
        finally{if(lock.isHeld())lock.release();}
    }
}
