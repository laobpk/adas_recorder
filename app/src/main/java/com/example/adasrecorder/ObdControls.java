package com.example.adasrecorder;

import android.Manifest;
import android.annotation.SuppressLint;
import android.app.Activity;
import android.app.AlertDialog;
import android.bluetooth.BluetoothAdapter;
import android.bluetooth.BluetoothDevice;
import android.bluetooth.BluetoothManager;
import android.bluetooth.le.BluetoothLeScanner;
import android.bluetooth.le.ScanCallback;
import android.bluetooth.le.ScanResult;
import android.content.pm.PackageManager;
import android.os.Build;
import android.os.Handler;
import android.os.Looper;
import android.widget.ArrayAdapter;
import android.widget.Button;
import android.widget.LinearLayout;
import android.widget.TextView;
import android.widget.Toast;

import java.util.ArrayList;
import java.util.List;

/** Device selection is explicit. Never scan while the screen is in the background. */
@SuppressLint("MissingPermission")
final class ObdControls {
    private static final int REQUEST_SPP = 6301, REQUEST_BLE = 6302;
    private final Activity activity;
    private final TextView choice, live;
    private final Button classic, ble, forget;
    private final Handler handler = new Handler(Looper.getMainLooper());
    private final Runnable timeout = this::finishScan;
    private AlertDialog picker;
    private BluetoothLeScanner scanner;
    private ScanCallback callback;
    private boolean enabled = true;

    ObdControls(Activity activity, LinearLayout root) {
        this.activity = activity;
        choice = new TextView(activity);
        choice.setTextSize(15f);
        root.addView(choice);
        LinearLayout row = new LinearLayout(activity);
        root.addView(row);
        classic = button(row, "已配对串口");
        ble = button(row, "查找 BLE");
        forget = button(row, "关闭");
        classic.setOnClickListener(v -> choose(false));
        ble.setOnClickListener(v -> choose(true));
        forget.setOnClickListener(v -> save(null));
        live = new TextView(activity);
        live.setTextSize(14f);
        live.setVisibility(android.view.View.GONE);
        root.addView(live);
        refresh();
    }

    private Button button(LinearLayout row, String title) {
        Button b = new Button(activity);
        b.setText(title);
        b.setMinWidth(0);
        row.addView(b);
        return b;
    }

    void setEnabled(boolean value) {
        enabled = value;
        classic.setEnabled(value);
        ble.setEnabled(value);
        if (!value) closePicker();
        refresh();
    }

    void status(String text) {
        if (!live.getText().toString().equals(text)) {
            live.setText(text);
            live.setVisibility(text.isEmpty() ? android.view.View.GONE : android.view.View.VISIBLE);
        }
    }

    String summary() {
        String target = ObdRecorder.selected(activity);
        if (target == null) return "OBD · 已关闭";
        return "OBD · " + target.substring(0, 3) + " · 尾号 " + target.substring(target.length()-5)
                + (ObdRecorder.canConnect(activity) ? " · 录制时只读" : " · 未授权，将跳过");
    }

    private void refresh() {
        choice.setText(summary());
        forget.setEnabled(enabled && ObdRecorder.selected(activity) != null);
    }

    private void save(String value) {
        if (!enabled) return;
        activity.getSharedPreferences("obd", 0).edit().putString("target", value).apply();
        status("");
        refresh();
    }

    private void hint(String message) {
        Toast.makeText(activity, message, Toast.LENGTH_LONG).show();
    }

    private boolean missing(String permission) {
        return activity.checkSelfPermission(permission) != PackageManager.PERMISSION_GRANTED;
    }

    private void choose(boolean isBle) {
        if (Build.VERSION.SDK_INT >= 31) {
            if (!ObdRecorder.canConnect(activity) || (isBle && missing(Manifest.permission.BLUETOOTH_SCAN))) {
                String[] permissions = isBle
                        ? new String[]{Manifest.permission.BLUETOOTH_CONNECT, Manifest.permission.BLUETOOTH_SCAN}
                        : new String[]{Manifest.permission.BLUETOOTH_CONNECT};
                activity.requestPermissions(permissions, isBle ? REQUEST_BLE : REQUEST_SPP);
                return;
            }
        } else if (isBle && missing(Manifest.permission.ACCESS_FINE_LOCATION)) {
            activity.requestPermissions(new String[]{Manifest.permission.ACCESS_FINE_LOCATION}, REQUEST_BLE);
            return;
        }
        showPicker(isBle);
    }

    void permissionsResult(int code) {
        if (code != REQUEST_SPP && code != REQUEST_BLE) return;
        boolean isBle = code == REQUEST_BLE;
        if (!ObdRecorder.canConnect(activity) || (isBle && missing(Build.VERSION.SDK_INT >= 31
                ? Manifest.permission.BLUETOOTH_SCAN : Manifest.permission.ACCESS_FINE_LOCATION))) {
            hint("未获蓝牙授权，仍可正常录制其他数据");
            refresh();
            return;
        }
        showPicker(isBle);
    }

    private void showPicker(boolean isBle) {
        if (!enabled || activity.isFinishing() || activity.isDestroyed()) return;
        closePicker();
        try {
            BluetoothManager manager = activity.getSystemService(BluetoothManager.class);
            BluetoothAdapter adapter = manager == null ? null : manager.getAdapter();
            if (adapter == null || !adapter.isEnabled()) {
                hint("请先在系统设置中打开蓝牙");
                return;
            }
            List<String> addresses = new ArrayList<>();
            ArrayAdapter<String> names = new ArrayAdapter<>(activity, android.R.layout.simple_list_item_1);
            if (!isBle) {
                for (BluetoothDevice device : adapter.getBondedDevices()) {
                    if (device.getType() != BluetoothDevice.DEVICE_TYPE_LE) add(device, addresses, names);
                }
                if (addresses.isEmpty()) {
                    hint("请先在蓝牙设置中配对 ELM 串口，低功耗设备可用「查找 BLE」");
                    return;
                }
            }
            picker = new AlertDialog.Builder(activity)
                    .setTitle(isBle ? "查找中 · 仅选择 ELM 设备" : "仅选择已配对的 ELM 设备")
                    .setAdapter(names, (dialog, index) -> save((isBle ? "BLE|" : "SPP|") + addresses.get(index)))
                    .setNegativeButton("取消", null).create();
            picker.setOnDismissListener(dialog -> { if (dialog == picker) closePicker(); });
            picker.show();
            if (!isBle) return;
            scanner = adapter.getBluetoothLeScanner();
            if (scanner == null) {
                closePicker();
                hint("当前设备无法扫描 BLE");
                return;
            }
            callback = new ScanCallback() {
                @Override public void onScanResult(int type, ScanResult result) {
                    if (this != callback) return;
                    try { add(result.getDevice(), addresses, names); }
                    catch (SecurityException e) { closePicker(); }
                }
                @Override public void onScanFailed(int error) {
                    if (this != callback) return;
                    closePicker();
                    hint("BLE 扫描失败，请稍后再试");
                }
            };
            scanner.startScan(callback);
            handler.postDelayed(timeout, 10000);
        } catch (RuntimeException e) {
            closePicker();
            hint("无法读取蓝牙设备，请检查蓝牙和附近设备权限");
        }
    }

    private void add(BluetoothDevice device, List<String> addresses, ArrayAdapter<String> names) {
        String address = device.getAddress();
        if (!BluetoothAdapter.checkBluetoothAddress(address) || addresses.contains(address)) return;
        String name = device.getName();
        addresses.add(address);
        names.add((name == null ? "未命名设备" : name) + "\n" + address);
    }

    private void finishScan() {
        handler.removeCallbacks(timeout);
        if (scanner != null && callback != null) {
            try { scanner.stopScan(callback); } catch (RuntimeException ignored) { }
        }
        scanner = null;
        callback = null;
        if (picker != null) picker.setTitle(picker.getListView().getCount() == 0
                ? "未发现设备，请检查供电" : "扫描结束 · 仅选择 ELM 设备");
    }

    void closePicker() {
        AlertDialog dialog = picker;
        picker = null;
        finishScan();
        if (dialog != null) dialog.dismiss();
    }
}
