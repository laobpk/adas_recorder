package com.example.adasrecorder;

import android.Manifest;
import android.annotation.SuppressLint;
import android.content.Context;
import android.content.pm.PackageManager;
import android.hardware.camera2.CameraCaptureSession;
import android.hardware.camera2.CameraCharacteristics;
import android.hardware.camera2.CameraDevice;
import android.hardware.camera2.CameraManager;
import android.hardware.camera2.CaptureRequest;
import android.hardware.camera2.CaptureResult;
import android.hardware.camera2.TotalCaptureResult;
import android.hardware.camera2.params.StreamConfigurationMap;
import android.media.MediaRecorder;
import android.os.Handler;
import android.os.HandlerThread;
import android.util.Range;
import android.util.Size;
import android.view.Surface;

import java.io.FileWriter;
import java.util.Arrays;
import java.util.Collections;
import java.util.Locale;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.TimeUnit;

final class CameraRecorder implements Recorder {
    private interface PerceptionFactory {
        PhonePerception create() throws Exception;
    }

    private final Context context;
    private java.io.File traceDirectory;
    volatile String stopPhase = "";
    private void traceStop(String phase){stopPhase=phase;StopTrace.write(traceDirectory,phase);}
    private PhonePerception perception;
    private HandlerThread thread;
    private Handler handler;
    private CameraDevice cameraDevice;
    private CameraCaptureSession captureSession;
    private MediaRecorder mediaRecorder;
    private CsvWriter timestampWriter;
    private long firstSensorTimestampNs = -1L;
    private long frameIndex = 0L;
    private boolean lowPower;
    private boolean fixedFarFocus;
    private float manualFocusDiopters;
    private int exposureMode;
    private volatile String focusStatus = "Focus: inactive";

    void setFixedFarFocus(boolean value) { fixedFarFocus = value; }
    void setFocusDiopters(float value) { manualFocusDiopters = FocusPolicy.validate(value); }
    void setExposureMode(int value) { ExposurePolicy.targetEv(value); exposureMode = value; }
    String getFocusStatus() { return focusStatus; }

    void setLowPower(boolean value) { lowPower = value; }

    CameraRecorder(Context context) {
        this.context = context.getApplicationContext();
    }

    @Override
    public void start(SessionInfo session) throws Exception {
        boolean enabled = context.getSharedPreferences("phone_perception",0).getBoolean("enabled",false);
        start(session, true, false, enabled ? () -> new PhonePerception(context, session) : null);
    }

    void startBenchmark(SessionInfo session, boolean recordVideo, int intervalMs, int threads) throws Exception {
        start(session, recordVideo, true, () -> new PhonePerception(context, session, intervalMs, threads));
    }

    @SuppressLint("MissingPermission")
    private void start(SessionInfo session, boolean recordVideo, boolean requireAnalysis,
                       PerceptionFactory analysis) throws Exception {
        traceDirectory=session.dir;stopPhase="";
        firstSensorTimestampNs = -1L;
        frameIndex = 0L;
        dumpCapabilities(session);
        if (context.checkSelfPermission(Manifest.permission.CAMERA) != PackageManager.PERMISSION_GRANTED) {
            throw new IllegalStateException("CAMERA not granted");
        }
        timestampWriter = new CsvWriter(session.cameraTimestampCsv,
                "frame_index,codec_pts_us,sensor_timestamp_ns,elapsed_receive_ns,af_mode,af_state,focus_distance,lens_state,exposure_time_ns,sensitivity_iso,requested_af_mode,requested_focus_distance,ae_mode,ae_state,ae_compensation_steps,requested_ae_compensation_steps,ae_compensation_step_ev");
        thread = new HandlerThread("adas-camera");
        thread.start();
        handler = new Handler(thread.getLooper());

        CameraManager manager = (CameraManager) context.getSystemService(Context.CAMERA_SERVICE);
        CameraChoice choice = chooseCamera(manager);
        CameraCharacteristics characteristics = manager.getCameraCharacteristics(choice.cameraId);
        Range<Integer> compensationRange = characteristics.get(CameraCharacteristics.CONTROL_AE_COMPENSATION_RANGE);
        android.util.Rational compensationStep = characteristics.get(CameraCharacteristics.CONTROL_AE_COMPENSATION_STEP);
        final double stepEv = compensationStep == null ? 0.0 : compensationStep.doubleValue();
        int compensation = ExposurePolicy.steps(exposureMode,
                compensationRange == null ? 0 : compensationRange.getLower(),
                compensationRange == null ? 0 : compensationRange.getUpper(), stepEv);
        if (fixedFarFocus && !supportsManualFocus(characteristics)) {
            throw new IllegalStateException("Fixed far focus unsupported; disable experimental focus mode");
        }
        if (fixedFarFocus) FocusPolicy.supported(manualFocusDiopters,
                characteristics.get(CameraCharacteristics.LENS_INFO_MINIMUM_FOCUS_DISTANCE));
        if (recordVideo) mediaRecorder = buildMediaRecorder(session, choice.size);
        Surface recordSurface = recordVideo ? mediaRecorder.getSurface() : null;
        if (analysis != null) {
            try {
                perception = analysis.create();
            } catch (Exception e) {
                if (requireAnalysis) throw e;
                PhonePerception.status = "分析不可用，继续录像: " + e.getMessage();
            }
        }

        CountDownLatch opened = new CountDownLatch(1);
        final Exception[] openError = new Exception[1];
        manager.openCamera(choice.cameraId, new CameraDevice.StateCallback() {
            @Override
            public void onOpened(CameraDevice camera) {
                cameraDevice = camera;
                opened.countDown();
            }

            @Override
            public void onDisconnected(CameraDevice camera) {
                openError[0] = new IllegalStateException("Camera disconnected");
                opened.countDown();
            }

            @Override
            public void onError(CameraDevice camera, int error) {
                openError[0] = new IllegalStateException("Camera open error " + error);
                opened.countDown();
            }
        }, handler);
        await(opened, "camera open");
        if (openError[0] != null) {
            throw openError[0];
        }

        CountDownLatch configured = new CountDownLatch(1);
        final Exception[] configureError = new Exception[1];
        Surface analysisSurface = perception == null ? null : perception.reader.getSurface();
        java.util.List<Surface> surfaces = !recordVideo ? Collections.singletonList(analysisSurface)
                : analysisSurface == null ? Collections.singletonList(recordSurface)
                : Arrays.asList(recordSurface, analysisSurface);
        cameraDevice.createCaptureSession(surfaces,
                new CameraCaptureSession.StateCallback() {
                    @Override
                    public void onConfigured(CameraCaptureSession session) {
                        captureSession = session;
                        configured.countDown();
                    }

                    @Override
                    public void onConfigureFailed(CameraCaptureSession session) {
                        configureError[0] = new IllegalStateException("Camera capture session configure failed");
                        configured.countDown();
                    }
                }, handler);
        await(configured, "camera session configure");
        if(configureError[0]!=null && perception!=null && !requireAnalysis) {
            perception.close();perception=null;PhonePerception.status="相机不支持并行分析，已退回纯录像";
            CountDownLatch fallback=new CountDownLatch(1);configureError[0]=null;
            cameraDevice.createCaptureSession(Collections.singletonList(recordSurface),new CameraCaptureSession.StateCallback(){
                public void onConfigured(CameraCaptureSession value){captureSession=value;fallback.countDown();}
                public void onConfigureFailed(CameraCaptureSession value){configureError[0]=new IllegalStateException("Fallback capture failed");fallback.countDown();}
            },handler);
            await(fallback,"record-only fallback");
        }
        if (configureError[0] != null) {
            throw configureError[0];
        }

        CaptureRequest.Builder request = cameraDevice.createCaptureRequest(CameraDevice.TEMPLATE_RECORD);
        if (recordVideo) request.addTarget(recordSurface);
        if(perception!=null)request.addTarget(perception.reader.getSurface());
        request.set(CaptureRequest.CONTROL_AE_TARGET_FPS_RANGE, choice.fpsRange);
        if (exposureMode != 0) {
            Integer aeMode = request.get(CaptureRequest.CONTROL_AE_MODE);
            if (aeMode == null || aeMode == CaptureRequest.CONTROL_AE_MODE_OFF) {
                throw new IllegalStateException("Exposure preset requires automatic exposure; select default");
            }
            request.set(CaptureRequest.CONTROL_AE_EXPOSURE_COMPENSATION, compensation);
        }
        if (fixedFarFocus) {
            request.set(CaptureRequest.CONTROL_AF_MODE, CaptureRequest.CONTROL_AF_MODE_OFF);
            request.set(CaptureRequest.LENS_FOCUS_DISTANCE, manualFocusDiopters);
        }
        try (FileWriter writer = new FileWriter(session.cameraCapabilitiesTxt, true)) {
            writer.write("selectedCameraId=" + choice.cameraId + "\n");
            writer.write("requestedFpsRange=" + choice.fpsRange + "\n");
            writer.write("sensorOrientation="+characteristics.get(CameraCharacteristics.SENSOR_ORIENTATION)+"\n");
            writer.write("timestampSource="+characteristics.get(CameraCharacteristics.SENSOR_INFO_TIMESTAMP_SOURCE)+"\n");
            writer.write("focusPolicy=" + (fixedFarFocus ? "manual_diopters_experimental" : "record_template_default") + "\n");
            writer.write("selectedFocusMaximumDiopters=" + characteristics.get(CameraCharacteristics.LENS_INFO_MINIMUM_FOCUS_DISTANCE) + "\n");
            writer.write("selectedFocusCalibration=" + characteristics.get(CameraCharacteristics.LENS_INFO_FOCUS_DISTANCE_CALIBRATION) + "\n");
            writer.write("requestedAfMode=" + request.get(CaptureRequest.CONTROL_AF_MODE) + "\n");
            writer.write("requestedFocusDistance=" + request.get(CaptureRequest.LENS_FOCUS_DISTANCE) + "\n");
            writer.write("exposurePolicy=" + (exposureMode == 0 ? "record_template_default" : "negative_ev_experimental") + "\n");
            writer.write("targetExposureEv=" + ExposurePolicy.targetEv(exposureMode) + "\n");
            writer.write("requestedAeCompensationSteps=" + request.get(CaptureRequest.CONTROL_AE_EXPOSURE_COMPENSATION) + "\n");
            writer.write("selectedAeCompensationRange=" + compensationRange + "\n");
            writer.write("selectedAeCompensationStepEv=" + stepEv + "\n");
        }
        focusStatus = "Focus: " + (fixedFarFocus ? "manual " + manualFocusDiopters + " D" : "record default") + " / awaiting result";
        captureSession.setRepeatingRequest(request.build(), new CameraCaptureSession.CaptureCallback() {
            @Override
            public void onCaptureCompleted(CameraCaptureSession session, CaptureRequest request,
                                           TotalCaptureResult result) {
                Long sensorTimestamp = result.get(CaptureResult.SENSOR_TIMESTAMP);
                if (sensorTimestamp == null || timestampWriter == null) {
                    return;
                }
                if (firstSensorTimestampNs < 0L) {
                    firstSensorTimestampNs = sensorTimestamp;
                }
                long ptsUs = (sensorTimestamp - firstSensorTimestampNs) / 1000L;
                Integer af = result.get(CaptureResult.CONTROL_AF_MODE);
                Integer state = result.get(CaptureResult.CONTROL_AF_STATE);
                Float distance = result.get(CaptureResult.LENS_FOCUS_DISTANCE);
                Integer lens = result.get(CaptureResult.LENS_STATE);
                timestampWriter.row("%d,%d,%d,%d,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s",
                        frameIndex++, ptsUs, sensorTimestamp, MonotonicClock.elapsedRealtimeNanos(),
                        value(af), value(state), value(distance), value(lens),
                        value(result.get(CaptureResult.SENSOR_EXPOSURE_TIME)),
                        value(result.get(CaptureResult.SENSOR_SENSITIVITY)),
                        value(request.get(CaptureRequest.CONTROL_AF_MODE)),
                        value(request.get(CaptureRequest.LENS_FOCUS_DISTANCE)),
                        value(result.get(CaptureResult.CONTROL_AE_MODE)),
                        value(result.get(CaptureResult.CONTROL_AE_STATE)),
                        value(result.get(CaptureResult.CONTROL_AE_EXPOSURE_COMPENSATION)),
                        value(request.get(CaptureRequest.CONTROL_AE_EXPOSURE_COMPENSATION)), stepEv);
                focusStatus = "Focus: " + (fixedFarFocus ? "manual " + manualFocusDiopters + " D" : "record default")
                        + "\nAF mode/state: " + value(af) + "/" + value(state)
                        + "  Lens: " + value(lens) + "\nFocus req/read D: "
                        + value(request.get(CaptureRequest.LENS_FOCUS_DISTANCE)) + "/" + value(distance)
                        + "\nAE steps req/read: " + value(request.get(CaptureRequest.CONTROL_AE_EXPOSURE_COMPENSATION))
                        + "/" + value(result.get(CaptureResult.CONTROL_AE_EXPOSURE_COMPENSATION))
                        + " (" + stepEv + " EV/step)"
                        + "\nExposure ns / ISO: " + value(result.get(CaptureResult.SENSOR_EXPOSURE_TIME))
                        + " / " + value(result.get(CaptureResult.SENSOR_SENSITIVITY));
            }
        }, handler);
        if (recordVideo) mediaRecorder.start();
    }

    @Override
    public void stop() {
        focusStatus = "Focus: inactive";
        RuntimeException stopError = null;
        if (captureSession != null) {
            try {
                traceStop("camera_stop_repeating_begin");captureSession.stopRepeating();traceStop("camera_stop_repeating_end");
                traceStop("camera_abort_begin");captureSession.abortCaptures();traceStop("camera_abort_end");
                traceStop("capture_session_close_begin");captureSession.close();traceStop("capture_session_close_end");
            } catch (Exception ignored) {
            }
            captureSession = null;
        }
        if (mediaRecorder != null) {
            try {
                traceStop("media_recorder_stop_begin");mediaRecorder.stop();traceStop("media_recorder_stop_end");
            } catch (RuntimeException e) {
                stopError = e;
            }
            try {
                traceStop("media_recorder_release_begin");mediaRecorder.release();traceStop("media_recorder_release_end");
            } catch (Exception ignored) {
            }
            mediaRecorder = null;
        }
        if (cameraDevice != null) {
            traceStop("camera_device_close_begin");cameraDevice.close();traceStop("camera_device_close_end");
            cameraDevice = null;
        }
        if(perception!=null){traceStop("perception_close_begin");perception.close();perception=null;traceStop("perception_close_end");}
        if (timestampWriter != null) {
            try {
                traceStop("camera_csv_close_begin");timestampWriter.close();traceStop("camera_csv_close_end");
            } catch (Exception e) {
                stopError = new IllegalStateException("Camera CSV close failed", e);
            }
            timestampWriter = null;
        }
        if (thread != null) {
            thread.quitSafely();
            thread = null;
            handler = null;
        }
        if (stopError != null) {
            throw new IllegalStateException("Camera finalization failed", stopError);
        }
    }

    private MediaRecorder buildMediaRecorder(SessionInfo session, Size size) throws Exception {
        MediaRecorder recorder = new MediaRecorder();
        recorder.setVideoSource(MediaRecorder.VideoSource.SURFACE);
        recorder.setOutputFormat(MediaRecorder.OutputFormat.MPEG_4);
        recorder.setOutputFile(session.cameraMp4.getAbsolutePath());
        recorder.setVideoEncodingBitRate(lowPower ? 3_000_000 : 12_000_000);
        recorder.setVideoFrameRate(lowPower ? 15 : 30);
        recorder.setVideoSize(size.getWidth(), size.getHeight());
        recorder.setVideoEncoder(MediaRecorder.VideoEncoder.H264);
        recorder.prepare();
        return recorder;
    }

    private CameraChoice chooseCamera(CameraManager manager) throws Exception {
        CameraChoice fallback = null;
        for (String id : manager.getCameraIdList()) {
            CameraCharacteristics c = manager.getCameraCharacteristics(id);
            Integer facing = c.get(CameraCharacteristics.LENS_FACING);
            StreamConfigurationMap map = c.get(CameraCharacteristics.SCALER_STREAM_CONFIGURATION_MAP);
            if (map == null) {
                continue;
            }
            Size size = chooseSize(map.getOutputSizes(MediaRecorder.class));
            if (size == null) {
                continue;
            }
            Range<Integer> fps = chooseFps(c.get(CameraCharacteristics.CONTROL_AE_AVAILABLE_TARGET_FPS_RANGES));
            CameraChoice choice = new CameraChoice(id, size, fps);
            if (fallback == null) {
                fallback = choice;
            }
            if (facing != null && facing == CameraCharacteristics.LENS_FACING_BACK) {
                return choice;
            }
        }
        if (fallback == null) {
            throw new IllegalStateException("No camera supports MediaRecorder output");
        }
        return fallback;
    }

    private Size chooseSize(Size[] sizes) {
        if (sizes == null || sizes.length == 0) {
            return null;
        }
        Size best = sizes[0];
        for (Size size : sizes) {
            if (size.getWidth() == (lowPower ? 1280 : 1920)
                    && size.getHeight() == (lowPower ? 720 : 1080)) {
                return size;
            }
            if (size.getWidth() * size.getHeight() > best.getWidth() * best.getHeight()) {
                best = size;
            }
        }
        return best;
    }

    private Range<Integer> chooseFps(Range<Integer>[] ranges) {
        int target = lowPower ? 15 : 30;
        if (ranges == null || ranges.length == 0) {
            return new Range<>(target, target);
        }
        Range<Integer> best = ranges[0];
        for (Range<Integer> range : ranges) {
            if (range.contains(target) && range.getUpper() <= 60) {
                if (!best.contains(target) || range.getUpper() < best.getUpper()) {
                    best = range;
                }
            }
        }
        return best;
    }

    private static void await(CountDownLatch latch, String operation) throws Exception {
        if (!latch.await(5, TimeUnit.SECONDS)) {
            throw new IllegalStateException(operation + " timed out");
        }
    }

    private void dumpCapabilities(SessionInfo session) throws Exception {
        CameraManager manager = (CameraManager) context.getSystemService(Context.CAMERA_SERVICE);
        try (FileWriter writer = new FileWriter(session.cameraCapabilitiesTxt, false)) {
            for (String id : manager.getCameraIdList()) {
                CameraCharacteristics c = manager.getCameraCharacteristics(id);
                Integer facing = c.get(CameraCharacteristics.LENS_FACING);
                writer.write("cameraId=" + id + "\n");
                writer.write("lensFacing=" + facingName(facing) + "\n");
                writer.write("afModes=" + Arrays.toString(c.get(CameraCharacteristics.CONTROL_AF_AVAILABLE_MODES)) + "\n");
                writer.write("minimumFocusDistance=" + c.get(CameraCharacteristics.LENS_INFO_MINIMUM_FOCUS_DISTANCE) + "\n");
                writer.write("focusDistanceCalibration=" + c.get(CameraCharacteristics.LENS_INFO_FOCUS_DISTANCE_CALIBRATION) + "\n");
                writer.write("availableApertures=" + Arrays.toString(c.get(CameraCharacteristics.LENS_INFO_AVAILABLE_APERTURES)) + "\n");
                writer.write("manualFocusSupported=" + supportsManualFocus(c) + "\n");
                writer.write("aeCompensationRange=" + c.get(CameraCharacteristics.CONTROL_AE_COMPENSATION_RANGE) + "\n");
                writer.write("aeCompensationStep=" + c.get(CameraCharacteristics.CONTROL_AE_COMPENSATION_STEP) + "\n");
                Range<Integer>[] fps = c.get(CameraCharacteristics.CONTROL_AE_AVAILABLE_TARGET_FPS_RANGES);
                writer.write("fpsRanges=" + Arrays.toString(fps) + "\n");
                StreamConfigurationMap map = c.get(CameraCharacteristics.SCALER_STREAM_CONFIGURATION_MAP);
                if (map != null) {
                    writer.write("mediaRecorderSizes=" + Arrays.toString(map.getOutputSizes(MediaRecorder.class)) + "\n");
                }
                writer.write("\n");
            }
        }
    }

    private static String facingName(Integer facing) {
        if (facing == null) {
            return "unknown";
        }
        if (facing == CameraCharacteristics.LENS_FACING_BACK) {
            return "back";
        }
        if (facing == CameraCharacteristics.LENS_FACING_FRONT) {
            return "front";
        }
        if (facing == CameraCharacteristics.LENS_FACING_EXTERNAL) {
            return "external";
        }
        return String.format(Locale.US, "%d", facing);
    }

    private static String value(Object value) { return value == null ? "" : value.toString(); }

    private static boolean contains(int[] values, int expected) {
        if (values != null) for (int value : values) if (value == expected) return true;
        return false;
    }

    private static boolean supportsManualFocus(CameraCharacteristics c) {
        Float minimum = c.get(CameraCharacteristics.LENS_INFO_MINIMUM_FOCUS_DISTANCE);
        java.util.List<CaptureRequest.Key<?>> keys = c.getAvailableCaptureRequestKeys();
        return minimum != null && minimum > 0 && keys != null
                && keys.contains(CaptureRequest.LENS_FOCUS_DISTANCE)
                && keys.contains(CaptureRequest.CONTROL_AF_MODE)
                && contains(c.get(CameraCharacteristics.CONTROL_AF_AVAILABLE_MODES), CaptureRequest.CONTROL_AF_MODE_OFF)
                && contains(c.get(CameraCharacteristics.REQUEST_AVAILABLE_CAPABILITIES),
                            CameraCharacteristics.REQUEST_AVAILABLE_CAPABILITIES_MANUAL_SENSOR);
    }

    private static final class CameraChoice {
        final String cameraId;
        final Size size;
        final Range<Integer> fpsRange;

        CameraChoice(String cameraId, Size size, Range<Integer> fpsRange) {
            this.cameraId = cameraId;
            this.size = size;
            this.fpsRange = fpsRange;
        }
    }
}
