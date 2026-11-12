package com.example.adasrecorder;

import android.content.Context;
import android.hardware.Sensor;
import android.hardware.SensorEvent;
import android.hardware.SensorEventListener;
import android.hardware.SensorManager;
import android.os.Handler;
import android.os.HandlerThread;

final class ImuRecorder implements Recorder, SensorEventListener {
    private final SensorManager sensorManager;
    private HandlerThread thread;
    private CsvWriter writer;

    ImuRecorder(Context context) {
        sensorManager = (SensorManager) context.getSystemService(Context.SENSOR_SERVICE);
    }

    @Override
    public void start(SessionInfo session) throws Exception {
        writer = new CsvWriter(session.imuCsv, "sensor_timestamp_ns,type,x,y,z,accuracy");
        thread = new HandlerThread("adas-imu");
        thread.start();
        Handler handler = new Handler(thread.getLooper());
        register(Sensor.TYPE_ACCELEROMETER, handler);
        register(Sensor.TYPE_GYROSCOPE, handler);
    }

    private void register(int sensorType, Handler handler) {
        Sensor sensor = sensorManager.getDefaultSensor(sensorType);
        if (sensor != null) {
            sensorManager.registerListener(this, sensor, SensorManager.SENSOR_DELAY_GAME, handler);
        }
    }

    @Override
    public void stop() {
        sensorManager.unregisterListener(this);
        if (writer != null) {
            try {
                writer.close();
            } catch (Exception ignored) {
            }
            writer = null;
        }
        if (thread != null) {
            thread.quitSafely();
            thread = null;
        }
    }

    @Override
    public void onSensorChanged(SensorEvent event) {
        CsvWriter w = writer;
        if (w == null) {
            return;
        }
        String type = event.sensor.getType() == Sensor.TYPE_GYROSCOPE ? "gyro" : "accel";
        w.row("%d,%s,%.8f,%.8f,%.8f,%d",
                event.timestamp, type, event.values[0], event.values[1], event.values[2], event.accuracy);
    }

    @Override
    public void onAccuracyChanged(Sensor sensor, int accuracy) {
    }
}
