package com.example.adasrecorder;

import android.app.Activity;
import android.app.Instrumentation;
import android.os.Bundle;
import android.os.Looper;
import android.location.Location;
import android.content.Intent;
import android.content.SharedPreferences;
import java.io.File;
import java.util.concurrent.atomic.AtomicReference;

public final class GpsThreadRegression extends Instrumentation {
    private boolean coneBench;
    private boolean coneDecode;
    private boolean coneRgb;
    private boolean coneFailure;
    private String coneTest;
    private int testSeconds=15;
    private String performanceMode;
    private String performanceThreads;
    private String previewTest;
    private boolean jointBench;
    private boolean outputBench;
    private boolean threadBench;
    private boolean serviceAnalysis;
    private int cadenceMs;
    private boolean viewCheck;
    private boolean inputCheck;
    private boolean phoneTest;
    private boolean screenOff;
    private boolean profiles;
    private boolean focus;
    private boolean exposure;
    private boolean sweep;
    private boolean files;
    @Override public void onCreate(Bundle arguments) {
        super.onCreate(arguments);
        testSeconds=arguments==null?15:Math.max(5,Math.min(60,Integer.parseInt(arguments.getString("testSeconds","15"))));
        performanceMode=arguments==null?null:arguments.getString("performanceMode");
        performanceThreads=arguments==null?"4":arguments.getString("inferenceThreads","4");
        previewTest=arguments==null?null:arguments.getString("previewTest");
        coneFailure=arguments!=null && "true".equals(arguments.getString("coneFailure"));
        coneTest=arguments==null?null:arguments.getString("coneTest");
        coneRgb=arguments!=null && "true".equals(arguments.getString("coneRgb"));
        coneDecode=arguments!=null && "true".equals(arguments.getString("coneDecode"));
        coneBench=arguments!=null && "true".equals(arguments.getString("coneBench"));
        threadBench=arguments!=null && "true".equals(arguments.getString("threadBench"));
        outputBench=arguments!=null && "true".equals(arguments.getString("outputBench"));
        jointBench=arguments!=null && "true".equals(arguments.getString("jointBench"));
        cadenceMs=arguments==null?0:Integer.parseInt(arguments.getString("cadenceMs","0"));
        viewCheck=arguments!=null&&"true".equals(arguments.getString("viewCheck"));
        inputCheck=arguments!=null && "true".equals(arguments.getString("inputCheck"));
        serviceAnalysis=arguments!=null && "true".equals(arguments.getString("serviceAnalysis"));
        phoneTest=arguments!=null && "true".equals(arguments.getString("phoneTest"));
        screenOff = arguments != null && "true".equals(arguments.getString("screenOff"));
        profiles = arguments != null && "true".equals(arguments.getString("profiles"));
        focus = arguments != null && "true".equals(arguments.getString("focus"));
        exposure = arguments != null && "true".equals(arguments.getString("exposure"));
        sweep = arguments != null && "true".equals(arguments.getString("sweep"));
        files = arguments != null && "true".equals(arguments.getString("files"));
        start();
    }

    @Override public void onStart() {
        if(performanceMode!=null){
            CameraPerformanceBenchmark.run(this,performanceMode,performanceThreads,cadenceMs==0?100:cadenceMs,testSeconds);
            return;
        }
        if(coneFailure){ConeFailureRegression.run(this);return;}
        if(coneRgb){ConeRgbRegression.run(this);return;}
        if(coneDecode){ConeDecodeRegression.run(this);return;}
        if(threadBench){ThreadCountBenchmark.run(this);return;}
        if(outputBench){OutputSelectionBenchmark.run(this);return;}
        if(jointBench){JointModelBenchmark.run(this);return;}
        if(coneBench){ConeBenchmark.run(this);return;}
        if(viewCheck){observationCheck();return;}
        if(phoneTest){phoneRegression();return;}
        if (files) { filesRegression(); return; }
        if (focus || exposure || sweep) {
            focusRegression();
            return;
        }
        if (profiles) {
            profileRegression();
            return;
        }
        if (screenOff) {
            recordingSmoke();
            return;
        }
        AtomicReference<Throwable> failure = new AtomicReference<>();
        Thread worker = new Thread(() -> {
            GpsRecorder recorder = new GpsRecorder(getTargetContext());
            try {
                if (Looper.myLooper() != null) throw new AssertionError("Expected no caller Looper");
                File dir = new File(getTargetContext().getCacheDir(), "gps-thread-regression");
                if (!dir.mkdirs() && !dir.isDirectory()) throw new AssertionError("Cannot create test directory");
                for (int i = 0; i < 2; i++) {
                    recorder.start(new SessionInfo("regression", dir,
                            MonotonicClock.elapsedRealtimeNanos(), MonotonicClock.wallTimeMillis()));
                    Location sample = new Location("gps");
                    sample.setLatitude(31.2);
                    sample.setLongitude(121.5);
                    sample.setAccuracy(8);
                    sample.setSpeed(2);
                    sample.setElapsedRealtimeNanos(MonotonicClock.elapsedRealtimeNanos());
                    recorder.onLocationChanged(sample);
                    String status = recorder.statusText();
                    if (!status.contains("FIX OK") || !status.contains("8.0 m")
                            || !status.contains("7.2 km/h")) {
                        throw new AssertionError("Unexpected GPS display: " + status);
                    }
                    recorder.stop();
                    if (!recorder.statusText().contains("STOPPED")) {
                        throw new AssertionError("GPS display did not reflect stop");
                    }
                }
            } catch (Throwable e) {
                failure.set(e);
            } finally {
                recorder.stop();
            }
        }, "gps-regression-no-looper");
        worker.start();
        try {
            worker.join(10000L);
        } catch (InterruptedException e) {
            failure.set(e);
            Thread.currentThread().interrupt();
        }
        if (worker.isAlive()) failure.set(new AssertionError("GPS test timed out"));
        Bundle result = new Bundle();
        result.putString("stream", failure.get() == null
                ? "PASS: GPS worker start/stop twice and live status formatting (synthetic test fix)"
                : "FAIL: " + failure.get());
        finish(failure.get() == null ? Activity.RESULT_OK : Activity.RESULT_CANCELED, result);
    }

    private void filesRegression() {
        Bundle result = new Bundle();
        try {
            for (float invalid : new float[]{-1f, Float.NaN, Float.POSITIVE_INFINITY}) {
                boolean rejected = false;
                try { FocusPolicy.validate(invalid); } catch (IllegalArgumentException expected) { rejected = true; }
                if (!rejected) throw new AssertionError("Invalid focus accepted");
            }
            boolean rejected = false;
            try { FocusPolicy.supported(11f, 10f); } catch (IllegalArgumentException expected) { rejected = true; }
            if (!rejected || FocusPolicy.supported(.05f, 10f) != .05f) throw new AssertionError("Focus range");
            File root = new File(getTargetContext().getCacheDir(), "zip-test-" + System.currentTimeMillis());
            if (!root.mkdirs()) throw new AssertionError("Test directory");
            java.nio.file.Files.write(new File(root, "sample.txt").toPath(), new byte[]{1,2,3});
            java.lang.reflect.Method method = RecordingFilesActivity.class.getDeclaredMethod("addZip", File.class, File.class, java.util.zip.ZipOutputStream.class);
            method.setAccessible(true);
            java.io.ByteArrayOutputStream buffer = new java.io.ByteArrayOutputStream();
            try (java.util.zip.ZipOutputStream zip = new java.util.zip.ZipOutputStream(buffer)) { method.invoke(null, root, root, zip); }
            try (java.util.zip.ZipInputStream zip = new java.util.zip.ZipInputStream(new java.io.ByteArrayInputStream(buffer.toByteArray()))) {
                if (!zip.getNextEntry().getName().equals(root.getName() + "/sample.txt") || zip.read() != 1 || zip.read() != 2 || zip.read() != 3 || zip.read() != -1 || zip.getNextEntry() != null) throw new AssertionError("Zip round trip");
            }
            boolean escaped = false;
            try (java.util.zip.ZipOutputStream zip = new java.util.zip.ZipOutputStream(new java.io.ByteArrayOutputStream())) {
                try { method.invoke(null, root, root.getParentFile(), zip); }
                catch (java.lang.reflect.InvocationTargetException e) { escaped = e.getCause() instanceof java.io.IOException; }
            }
            if (!escaped) throw new AssertionError("Out of root accepted");
            result.putString("stream", "PASS: focus validation/range, ZIP round trip and path containment");
            finish(Activity.RESULT_OK, result);
        } catch (Throwable e) {
            result.putString("stream", "FAIL: " + e); finish(Activity.RESULT_CANCELED, result);
        }
    }

    private void observationCheck(){Bundle result=new Bundle();try{
      long now=android.os.SystemClock.elapsedRealtimeNanos();
      if(!ObservationPolicy.fresh(now-1000000000L,now-500000000L,now)||ObservationPolicy.fresh(now-2500000000L,now-1,now)||ObservationPolicy.fresh(now+1,now+2,now)||ObservationPolicy.fresh(0,now,now))throw new AssertionError("Age boundary");
      runOnMainSync(()->{
        android.graphics.Bitmap source=android.graphics.Bitmap.createBitmap(640,360,android.graphics.Bitmap.Config.ARGB_8888);
        android.graphics.Canvas sourceCanvas=new android.graphics.Canvas(source);sourceCanvas.drawColor(android.graphics.Color.RED);
        ObservationView view=new ObservationView(getTargetContext());
        for(int turn:new int[]{0,90,180,270}){
          view.setTurn(turn);view.measure(android.view.View.MeasureSpec.makeMeasureSpec(640,android.view.View.MeasureSpec.EXACTLY),0);view.layout(0,0,view.getMeasuredWidth(),view.getMeasuredHeight());
          int expected=turn%180==0?360:1138;if(view.getHeight()!=expected)throw new AssertionError("Aspect ratio");
          android.graphics.Bitmap rendered=android.graphics.Bitmap.createBitmap(view.getWidth(),view.getHeight(),android.graphics.Bitmap.Config.ARGB_8888);android.graphics.Canvas canvas=new android.graphics.Canvas(rendered);
          long tick=android.os.SystemClock.elapsedRealtimeNanos();view.showFrame(new ObservationFrame(source,tick-1000000,tick,"test"));view.draw(canvas);
          if(rendered.getPixel(320,view.getHeight()/2)!=android.graphics.Color.RED)throw new AssertionError("Frame missing");
          view.showFrame(new ObservationFrame(source,tick-3000000000L,tick-2000000000L,"old"));view.draw(canvas);
          if(rendered.getPixel(320,view.getHeight()/2)!=android.graphics.Color.BLACK)throw new AssertionError("Stale frame");
          view.showFrame(null);rendered.recycle();
        }
      });result.putString("result","age boundaries and four rotations render/expire passed");finish(Activity.RESULT_OK,result);
    }catch(Throwable error){result.putString("error",error.toString());finish(Activity.RESULT_CANCELED,result);}}

    private void phoneRegression() {
        Bundle result=new Bundle();boolean passed=false;android.content.SharedPreferences prefs=getTargetContext().getSharedPreferences("phone_perception",0);
        boolean hadCone=prefs.contains("coneExperiment"),oldCone=prefs.getBoolean("coneExperiment",false);
        boolean hadPreview=prefs.contains("renderPreview");boolean oldPreview=prefs.getBoolean("renderPreview",true);
        boolean old=prefs.getBoolean("enabled",false);boolean hadInterval=prefs.contains("intervalMs");int oldInterval=prefs.getInt("intervalMs",1000);CameraRecorder recorder=new CameraRecorder(getTargetContext());
        android.os.PowerManager.WakeLock testWake=((android.os.PowerManager)getTargetContext().getSystemService(android.content.Context.POWER_SERVICE)).newWakeLock(android.os.PowerManager.PARTIAL_WAKE_LOCK,"adas:phone-smoke");
        testWake.acquire(180000);
        try {
            String state=getTargetContext().getSharedPreferences(RecordingService.PREFS,0).getString("state","IDLE");
            if(state.equals("RECORDING")||state.equals("STARTING")||state.equals("STOPPING"))throw new Exception("Recording active");
            Activity testActivity=startActivitySync(new Intent(getTargetContext(),MainActivity.class).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK));
            runOnMainSync(()->testActivity.getWindow().addFlags(android.view.WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON));
            for(boolean enabled:(inputCheck||cadenceMs>0)?new boolean[]{true}:new boolean[]{false,true}) {
                if(coneTest!=null)prefs.edit().putBoolean("coneExperiment",Boolean.parseBoolean(coneTest)).commit();
                if(previewTest!=null)prefs.edit().putBoolean("renderPreview",Boolean.parseBoolean(previewTest)).commit();
                if(cadenceMs>0)prefs.edit().putInt("intervalMs",cadenceMs).commit();
                prefs.edit().putBoolean("enabled",enabled).putBoolean("dumpInput",inputCheck).commit();
                File dir=new File(getTargetContext().getExternalFilesDir(null),"phone-smoke-"+enabled+"-"+System.currentTimeMillis());dir.mkdirs();
                result.putString("stage","starting "+enabled);sendStatus(1,result);recorder.setLowPower(true);recorder.start(new SessionInfo("phone-smoke",dir,MonotonicClock.elapsedRealtimeNanos(),MonotonicClock.wallTimeMillis()));
                result.putString("stage","recording "+enabled);sendStatus(1,result);
                Thread.sleep(inputCheck?5000:testSeconds*1000L);if(previewTest!=null && Boolean.parseBoolean(previewTest)!=(PhonePerception.latest!=null))throw new Exception("Preview publication mismatch");result.putString("stage","stopping "+enabled);sendStatus(1,result);recorder.stop();result.putString("stage","stopped "+enabled);sendStatus(1,result);
                if(enabled) {
                    String analysis=new String(java.nio.file.Files.readAllBytes(new File(dir,"perception.jsonl").toPath()),java.nio.charset.StandardCharsets.UTF_8);
                    if(!analysis.contains("completedNs")||analysis.contains("\"error\""))throw new Exception("No valid analysis: "+analysis);
                }
                if(cadenceMs>0){
                    org.json.JSONObject config=new org.json.JSONObject(new String(java.nio.file.Files.readAllBytes(new File(dir,"perception-config.json").toPath()),java.nio.charset.StandardCharsets.UTF_8));
                    if(config.getInt("analysisIntervalMs")!=cadenceMs)throw new AssertionError("Wrong cadence config");
                    java.util.List<String> lines=java.nio.file.Files.readAllLines(new File(dir,"perception.jsonl").toPath());
                    if(lines.size()<3)throw new AssertionError("Too few analysis records");
                    long previous=0;for(String line:lines){long received=new org.json.JSONObject(line).getLong("receivedNs");if(previous>0&&received-previous<cadenceMs*1000000L)throw new AssertionError("Cadence below configured interval");previous=received;}
                    result.putInt("cadenceMs",cadenceMs);result.putInt("analysisRecords",lines.size());
                }
                if("true".equals(coneTest)){
                    java.util.List<String> coneLines=java.nio.file.Files.readAllLines(new File(dir,"cone-candidates.jsonl").toPath());if(coneLines.size()<2)throw new Exception("Too few cone records");long last=0;
                    for(String line:coneLines){org.json.JSONObject row=new org.json.JSONObject(line);if(row.has("error"))throw new Exception("Cone error: "+line);long now=row.getLong("receivedNs");if(last>0&&now-last<3000000000L)throw new Exception("Cone interval too short");last=now;}
                    result.putInt("coneRecords",coneLines.size());
                }
                result.putString("dir"+enabled,dir.toString());
            }
            runOnMainSync(()->testActivity.getWindow().clearFlags(android.view.WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON));
            passed=true;
        }catch(Exception e){result.putString("error",e.toString());}
        finally{try{recorder.stop();}catch(Exception ignored){}if(testWake.isHeld())testWake.release();SharedPreferences.Editor restore=prefs.edit().putBoolean("enabled",old).putBoolean("dumpInput",false);if(hadInterval)restore.putInt("intervalMs",oldInterval);else restore.remove("intervalMs");if(hadCone)restore.putBoolean("coneExperiment",oldCone);else restore.remove("coneExperiment");if(hadPreview)restore.putBoolean("renderPreview",oldPreview);else restore.remove("renderPreview");restore.commit();}
        finish(passed?Activity.RESULT_OK:Activity.RESULT_CANCELED,result);
    }

    private void focusRegression() {
        Bundle result = new Bundle();
        StringBuilder summary = new StringBuilder();
        CameraRecorder recorder = new CameraRecorder(getTargetContext());
        android.os.PowerManager power = (android.os.PowerManager) getTargetContext().getSystemService(android.content.Context.POWER_SERVICE);
        android.os.PowerManager.WakeLock wake = power.newWakeLock(android.os.PowerManager.PARTIAL_WAKE_LOCK, "adas:focus-regression");
        try {
            String state = getTargetContext().getSharedPreferences(RecordingService.PREFS, 0).getString("state", "IDLE");
            if (state.equals("RECORDING") || state.equals("STARTING") || state.equals("STOPPING")) {
                throw new AssertionError("Existing recording; focus test aborted");
            }
            getTargetContext().startActivity(new Intent(getTargetContext(), MainActivity.class).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK));
            Thread.sleep(1500);
            wake.acquire(120000L);
            recorder.setLowPower(true);
            for (int mode = 0; mode < (sweep ? 4 : exposure ? ExposurePolicy.modeCount() : 2); mode++) {
                boolean far = sweep || (!exposure && mode == 1);
                float requestedFocus = sweep ? new float[]{0f, .05f, .1f, .2f}[mode] : 0f;
                recorder.setFocusDiopters(requestedFocus);
                File dir = new File(getTargetContext().getCacheDir(), (exposure ? "exposure-regression-" : "focus-regression-") + System.currentTimeMillis());
                if (!dir.mkdirs()) throw new AssertionError("Cannot create isolated test directory");
                SessionInfo session = new SessionInfo("focus-test", dir,
                        MonotonicClock.elapsedRealtimeNanos(), MonotonicClock.wallTimeMillis());
                recorder.setFixedFarFocus(far);
                recorder.setExposureMode(exposure ? mode : 0);
                recorder.start(session);
                Thread.sleep(8000);
                String status = recorder.getFocusStatus();
                recorder.stop();
                java.util.List<String> lines = java.nio.file.Files.readAllLines(session.cameraTimestampCsv.toPath());
                if (lines.size() < 31 || session.cameraMp4.length() < 1000) throw new AssertionError("Too few frames");
                for (String line : lines.subList(lines.size()-20, lines.size())) {
                    String[] cells = line.split(",", -1);
                    if (cells.length != 17) throw new AssertionError("Missing telemetry columns");
                    if (exposure) {
                        double step = Double.parseDouble(cells[16]);
                        int requested = Integer.parseInt(cells[15]);
                        int actual = Integer.parseInt(cells[14]);
                        if (step <= 0 || !Double.isFinite(step) || actual != requested
                                || Integer.parseInt(cells[12]) == 0
                                || Long.parseLong(cells[8]) <= 0 || Integer.parseInt(cells[9]) <= 0
                                || requested != Math.round(ExposurePolicy.targetEv(mode)/step)) {
                            throw new AssertionError("Exposure request/readback mismatch: " + line);
                        }
                    }
                    // This handset reports a 0.1-diopter floor for an infinity request.
                    if (far && (!cells[4].equals("0") || cells[6].isEmpty()
                            || !Float.isFinite(Float.parseFloat(cells[6]))
                            || Float.parseFloat(cells[6]) < 0 || Float.parseFloat(cells[6]) > .3f
                            || !cells[7].equals("0") || !cells[10].equals("0") || Float.parseFloat(cells[11]) != requestedFocus)) {
                        throw new AssertionError("Fixed focus request not reflected in result: " + line);
                    }
                }
                summary.append("\n").append(dir).append(" frames=").append(lines.size()-1)
                        .append(" status=").append(status).append(" last=").append(lines.get(lines.size()-1));
            }
            result.putString("stream", "PASS: " + (exposure ? "exposure" : "focus") + " request/readback and recording stop (not optical sharpness)" + summary);
            finish(Activity.RESULT_OK, result);
        } catch (Throwable error) {
            try { recorder.stop(); } catch (Throwable ignored) { }
            result.putString("stream", "FAIL: " + error + summary);
            finish(Activity.RESULT_CANCELED, result);
        } finally {
            if (wake.isHeld()) wake.release();
        }
    }

    private void recordingSmoke() {
        Bundle result = new Bundle();
        boolean success = false;
        boolean startedByTest=false;
        SharedPreferences analysisPrefs=getTargetContext().getSharedPreferences("phone_perception",0);
        boolean oldAnalysis=analysisPrefs.getBoolean("enabled",false);
        try {
            SharedPreferences prefs = getTargetContext().getSharedPreferences(RecordingService.PREFS, 0);
            if (java.util.Arrays.asList("RECORDING","STARTING","STOPPING").contains(prefs.getString("state", ""))) {
                throw new AssertionError("Existing recording; test aborted");
            }
            analysisPrefs.edit().putBoolean("enabled",serviceAnalysis).commit();
            startActivitySync(new Intent(getTargetContext(),MainActivity.class).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK));
            startedByTest=true;
            getTargetContext().startForegroundService(new Intent(getTargetContext(), RecordingService.class)
                    .setAction(RecordingService.START).putExtra("video", true).putExtra("lowPower", true));
            long deadline = android.os.SystemClock.elapsedRealtime() + 10000;
            while (!"RECORDING".equals(prefs.getString("state", ""))) {
                if (android.os.SystemClock.elapsedRealtime() > deadline) {
                    throw new AssertionError("Recording did not start: " + prefs.getString("message", ""));
                }
                Thread.sleep(200);
            }
            String id = prefs.getString("session", "");
            long begun=android.os.SystemClock.elapsedRealtime();
            result.putString("session",id);result.putString("stage","recording");sendStatus(1,result);
            for(int step=1;step<=12;step++) {
                while(android.os.SystemClock.elapsedRealtime()-begun<step*10000L)Thread.sleep(100);
                result.putLong("elapsedMs",android.os.SystemClock.elapsedRealtime()-begun);
                result.putString("analysis",PhonePerception.status);sendStatus(1,result);
            }
            getTargetContext().startService(new Intent(getTargetContext(), RecordingService.class)
                    .setAction(RecordingService.STOP));
            deadline = android.os.SystemClock.elapsedRealtime() + 10000;
            while (!"IDLE".equals(prefs.getString("state", ""))) {
                if (android.os.SystemClock.elapsedRealtime() > deadline) throw new AssertionError("Stop timed out");
                Thread.sleep(200);
            }
            result.putString("stream", "Recording smoke completed: " + id + "; inspect output continuity");
            success = true;
        } catch (Throwable e) {
            result.putString("stream", "FAIL: " + e);
        } finally {
            if(startedByTest)getTargetContext().startService(new Intent(getTargetContext(), RecordingService.class)
                    .setAction(RecordingService.STOP));
            analysisPrefs.edit().putBoolean("enabled",oldAnalysis).commit();
        }
        finish(success ? Activity.RESULT_OK : Activity.RESULT_CANCELED, result);
    }

    private void profileRegression() {
        SharedPreferences prefs = VehicleProfile.preferences(getTargetContext());
        java.util.Map<String, ?> original = prefs.getAll();
        Bundle result = new Bundle();
        boolean passed = false;
        try {
            String first = VehicleProfile.capture(getTargetContext(), "lynkco_03", "test-mount-A");
            org.json.JSONObject a = new org.json.JSONObject(first);
            org.json.JSONObject b = new org.json.JSONObject(VehicleProfile.capture(
                    getTargetContext(), "toyota_levin_hybrid", "test-mount-B"));
            org.json.JSONObject again = new org.json.JSONObject(VehicleProfile.capture(
                    getTargetContext(), "lynkco_03", "test-mount-A"));
            if (!a.getString("mountId").equals(again.getString("mountId"))) throw new AssertionError("Vehicle switch lost mount");
            org.json.JSONObject moved = new org.json.JSONObject(VehicleProfile.capture(
                    getTargetContext(), "lynkco_03", "test-mount-C"));
            if (a.getString("mountId").equals(moved.getString("mountId"))) throw new AssertionError("Moved mount reused identity");
            if (!b.getString("vehicleName").equals("雷凌双擎")) throw new AssertionError("Vehicle label encoding");
            File dir = new File(getTargetContext().getCacheDir(), "profile-regression");
            if (!dir.mkdirs() && !dir.isDirectory()) throw new AssertionError("Test directory");
            SessionInfo info = new SessionInfo("profile-test", dir, 1, 1, first);
            new SessionManager(getTargetContext()).update(info, "STOPPED", new org.json.JSONArray());
            org.json.JSONObject saved = new org.json.JSONObject(new String(
                    java.nio.file.Files.readAllBytes(info.metadataJson.toPath()), java.nio.charset.StandardCharsets.UTF_8));
            if (!saved.getJSONObject("vehicleProfile").getString("mountId").equals(a.getString("mountId"))) {
                throw new AssertionError("Historical snapshot changed");
            }
            if (!saved.getJSONObject("vehicleProfile").getString("calibrationStatus").equals("uncalibrated")) {
                throw new AssertionError("Unexpected calibration");
            }
            boolean rejected = false;
            try { VehicleProfile.capture(getTargetContext(), "", "x"); }
            catch (IllegalArgumentException expected) { rejected = true; }
            if (!rejected) throw new AssertionError("Missing vehicle accepted");
            passed = true;
            result.putString("stream", "PASS: both vehicles, mount identity, snapshot persistence, uncalibrated default, invalid selection");
        } catch (Throwable e) {
            result.putString("stream", "FAIL: " + e);
        } finally {
            SharedPreferences.Editor restore = prefs.edit().clear();
            for (java.util.Map.Entry<String, ?> entry : original.entrySet()) {
                restore.putString(entry.getKey(), (String) entry.getValue());
            }
            restore.commit();
        }
        finish(passed ? Activity.RESULT_OK : Activity.RESULT_CANCELED, result);
    }
}
