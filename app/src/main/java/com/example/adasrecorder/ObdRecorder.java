package com.example.adasrecorder;

import android.Manifest;
import android.bluetooth.BluetoothAdapter;
import android.bluetooth.BluetoothDevice;
import android.bluetooth.BluetoothManager;
import android.content.Context;
import android.content.pm.PackageManager;
import android.os.Build;

import java.io.IOException;

/** Optional, fail independently from the camera, GPS and IMU. */
final class ObdRecorder implements Recorder {
    private final Context context;
    private volatile ObdCapture capture;
    private volatile String note = "";
    private String target;
    private boolean allowBluetooth;
    private SessionInfo session;

    ObdRecorder(Context context) { this.context = context.getApplicationContext(); }

    static boolean canConnect(Context c) {
        return Build.VERSION.SDK_INT < 31 || c.checkSelfPermission(Manifest.permission.BLUETOOTH_CONNECT)
                == PackageManager.PERMISSION_GRANTED;
    }

    static String selected(Context c) {
        String value = c.getSharedPreferences("obd", 0).getString("target", "");
        if (!(value.startsWith("SPP|") || value.startsWith("BLE|"))) return null;
        return BluetoothAdapter.checkBluetoothAddress(value.substring(4)) ? value : null;
    }

    void configure(String target, boolean allowBluetooth) {
        this.target = target;
        this.allowBluetooth = allowBluetooth;
        note = "";
    }

    String status() {
        ObdCapture current = capture;
        return current == null ? note : current.status();
    }

    private ObdTransport open(String address, boolean allowed) throws IOException {
        if (!allowed || !canConnect(context)) throw new SecurityException();
        BluetoothManager manager = context.getSystemService(BluetoothManager.class);
        BluetoothAdapter adapter = manager == null ? null : manager.getAdapter();
        if (adapter == null) throw new IOException("unavailable");
        if (!adapter.isEnabled()) throw new IOException("bluetooth_off");
        BluetoothDevice device = adapter.getRemoteDevice(address.substring(4));
        if (address.startsWith("BLE|")) return new ObdBleTransport(context, device);
        if (device.getBondState() != BluetoothDevice.BOND_BONDED) throw new IOException("unavailable");
        return new ObdClassicTransport(device);
    }

    @Override public void start(SessionInfo info) {
        session = info;
        String address = target;
        boolean allowed = allowBluetooth;
        info.obdTransport = address.substring(0, 3);
        try {
            ObdCapture worker = new ObdCapture(info.obdCsv, () -> open(address, allowed),
                    MonotonicClock::elapsedRealtimeNanos);
            worker.start();
            capture = worker;
        } catch (RuntimeException e) {
            note = "OBD 启动失败，其他传感器继续工作";
        }
    }

    @Override public void stop() {
        if (session == null) return;
        try {
            session.obdComplete = capture != null && capture.stop();
            note = session.obdComplete ? capture.status() : "OBD 文件未确认保存";
        } catch (RuntimeException e) {
            note = "OBD 文件未确认保存";
        } finally {
            session.obdStoppedElapsedNs = MonotonicClock.elapsedRealtimeNanos();
            capture = null;
            session = null;
        }
    }
}
