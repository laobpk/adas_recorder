package com.example.adasrecorder;

import android.Manifest;
import android.app.Activity;
import android.content.pm.PackageManager;
import android.content.ComponentName;
import android.content.Context;
import android.content.Intent;
import android.content.ServiceConnection;
import android.os.IBinder;
import android.os.Build;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.view.Gravity;
import android.view.View;
import android.widget.Button;
import android.widget.CheckBox;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.TextView;
import android.widget.Spinner;
import android.widget.ArrayAdapter;
import android.widget.AdapterView;
import android.widget.EditText;
import android.text.InputFilter;

public final class MainActivity extends Activity {
    private static final int REQUEST_PERMISSIONS = 10;
    private RecordingService service;
    private boolean bound;
    private final ServiceConnection connection = new ServiceConnection() {
        @Override public void onServiceConnected(ComponentName name, IBinder binder) {
            service = ((RecordingService.LocalBinder) binder).getService();
            service.setListener((state, message, session) -> {
                if (session == null && state == RecorderCoordinator.State.IDLE) {
                    showSavedStatus();
                    return;
                }
                statusView.setText("State: " + state + "\n" + message);
                sessionView.setText(session == null ? "Session: -" : "Session: " + session.id);
                startButton.setEnabled(state == RecorderCoordinator.State.IDLE
                        || state == RecorderCoordinator.State.ERROR);
                stopButton.setEnabled(state == RecorderCoordinator.State.RECORDING);
                videoOption.setEnabled(state == RecorderCoordinator.State.IDLE || state == RecorderCoordinator.State.ERROR);
                obd.setEnabled(videoOption.isEnabled());
                if (videoOption.isEnabled() && service != null) obd.status(service.getObdStatus());
                analysisOption.setEnabled(videoOption.isEnabled());
                analysisInterval.setEnabled(videoOption.isEnabled());
                previewOption.setEnabled(videoOption.isEnabled());
                coneOption.setEnabled(videoOption.isEnabled());
                lowPowerOption.setEnabled(videoOption.isEnabled() && videoOption.isChecked());
                farFocusOption.setEnabled(videoOption.isEnabled() && videoOption.isChecked());
                exposureOption.setEnabled(videoOption.isEnabled() && videoOption.isChecked());
                focusInput.setEnabled(farFocusOption.isEnabled() && farFocusOption.isChecked());
                filesButton.setEnabled(videoOption.isEnabled());
                vehicleOption.setEnabled(videoOption.isEnabled());
                mountInput.setEnabled(videoOption.isEnabled());
                if (session != null && session.vehicleProfileJson != null) {
                    try {
                        org.json.JSONObject profile = new org.json.JSONObject(session.vehicleProfileJson);
                        sessionView.append("\n" + profile.getString("vehicleName") + " / "
                                + profile.getString("mountLabel") + " / 未标定");
                    } catch (org.json.JSONException ignored) { }
                }
            });
        }
        @Override public void onServiceDisconnected(ComponentName name) {
            service = null;
            showSavedStatus();
        }
    };
    private TextView statusView;
    private TextView sessionView;
    private TextView gpsView;
    private ObdControls obd;
    private final Handler uiHandler = new Handler(Looper.getMainLooper());
    private final Runnable refreshGps = new Runnable() {
        @Override public void run() {
            if(service!=null&&service.getStopProgress()!=null)statusView.setText(service.getStopProgress());
            gpsView.setText(service == null ? "GPS: connecting to recorder" : service.getGpsStatus());
            if (service != null && !videoOption.isEnabled()) obd.status(service.getObdStatus());
            focusView.setText(service == null ? "Focus: connecting" : service.getFocusStatus());
            if(observation!=null){ObservationFrame frame=PhonePerception.latest;long now=android.os.SystemClock.elapsedRealtimeNanos();
                boolean fresh=frame!=null&&ObservationPolicy.fresh(frame.receivedNs,frame.completedNs,now);
                observation.showFrame(fresh?frame:null);
                observation.setVisibility(fresh||stopButton.isEnabled()?View.VISIBLE:View.GONE);
                String idleNote=service==null||!stopButton.isEnabled()?"当前未录制；分析设置："+(analysisOption.isChecked()?"开启，下次录像生效":"关闭"):PhonePerception.status;
                observationStatus.setText(fresh?"录制观察 · "+frame.label+" / 接收后 "+(now-frame.receivedNs)/1000000+"ms":frame!=null?"观察帧已过期，等待新结果":idleNote);}
            if(coneStatus!=null){
                boolean selected=coneOption.isChecked();boolean modelPresent=new java.io.File(getExternalFilesDir(null),"cone-benchmark/coneslayer.onnx").isFile();
                String note=!selected?"锥桶实验关闭":!analysisOption.isChecked()||!videoOption.isChecked()?"锥桶实验需同时开启录像和车辆分析":!modelPresent?"锥桶实验模型未安装，车辆分析和录像仍可使用":stopButton.isEnabled()?ConeExperiment.status:"锥桶实验下次录像生效；至少3秒一次，仅记录候选";
                coneStatus.setText(note);
            }
            uiHandler.postDelayed(this, 1000L);
        }
    };
    private Button startButton;
    private Button stopButton;
    private CheckBox analysisOption;
    private CheckBox previewOption;
    private CheckBox coneOption;
    private TextView coneStatus;
    private Spinner analysisInterval;
    private CheckBox videoOption;
    private CheckBox lowPowerOption;
    private CheckBox farFocusOption;
    private Spinner exposureOption;
    private EditText focusInput;
    private Button filesButton;
    private TextView focusView;
    private ObservationView observation;
    private TextView observationStatus;
    private Spinner vehicleOption;
    private EditText mountInput;

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        setContentView(createUi());
        getSharedPreferences("phone_perception",0).edit().putBoolean("dumpInput",false).apply();
        requestNeededPermissions();
    }

    private View createUi() {
        LinearLayout page = new LinearLayout(this);
        page.setOrientation(LinearLayout.VERTICAL);
        page.setFitsSystemWindows(true);
        LinearLayout actions = new LinearLayout(this);
        actions.setPadding(24, 0, 24, 12);
        ScrollView scroll = new ScrollView(this);
        LinearLayout root = new LinearLayout(this);
        root.setOrientation(LinearLayout.VERTICAL);
        root.setPadding(36, 36, 36, 36);
        root.setGravity(Gravity.CENTER_HORIZONTAL);
        scroll.addView(root);

        TextView title = new TextView(this);
        title.setText(getApplicationInfo().loadLabel(getPackageManager()));
        title.setTextSize(18f);
        root.addView(title);
        obd = new ObdControls(this, root);
        analysisOption=new CheckBox(this);analysisOption.setText("实验：低频车辆/车道观察（下次录像生效）");
        analysisOption.setChecked(getSharedPreferences("phone_perception",0).getBoolean("enabled",false));
        analysisOption.setOnCheckedChangeListener((b,checked)->getSharedPreferences("phone_perception",0).edit().putBoolean("enabled",checked).apply());root.addView(analysisOption);
        previewOption=new CheckBox(this);previewOption.setText("显示识别画面（关闭后仍录制和分析，下次录像生效）");
        previewOption.setChecked(getSharedPreferences("phone_perception",0).getBoolean("renderPreview",true));
        previewOption.setOnCheckedChangeListener((b,checked)->getSharedPreferences("phone_perception",0).edit().putBoolean("renderPreview",checked).apply());root.addView(previewOption);
        coneOption=new CheckBox(this);coneOption.setText("实验：橙色锥桶候选（默认关闭，增加负载）");
        coneOption.setChecked(getSharedPreferences("phone_perception",0).getBoolean("coneExperiment",false));
        coneOption.setOnCheckedChangeListener((b,checked)->getSharedPreferences("phone_perception",0).edit().putBoolean("coneExperiment",checked).apply());root.addView(coneOption);
        TextView coneNote=new TextView(this);coneNote.setText("下次录像生效，至少3秒一次，仅保存候选日志，不绘框、不提示避让；不能覆盖黑白锥桶或其他隔离设施。");root.addView(coneNote);
        coneStatus=new TextView(this);root.addView(coneStatus);
        analysisInterval=new Spinner(this);
        analysisInterval.setAdapter(new ArrayAdapter<String>(this,android.R.layout.simple_spinner_dropdown_item,new String[]{"分析间隔：1秒（原默认）","分析间隔：2秒（较低负载）","分析间隔：3秒（较低负载）","分析间隔：0.5秒（实验，最多2次/秒）"}));
        analysisInterval.setSelection(AnalysisCadence.optionFor(getSharedPreferences("phone_perception",0).getInt("intervalMs",1000)));
        analysisInterval.setOnItemSelectedListener(new AdapterView.OnItemSelectedListener(){public void onNothingSelected(AdapterView<?> p){}public void onItemSelected(AdapterView<?> p,View v,int position,long id){getSharedPreferences("phone_perception",0).edit().putInt("intervalMs",AnalysisCadence.fromOption(position)).apply();}});root.addView(analysisInterval);
        TextView intervalNote=new TextView(this);intervalNote.setText("下次录像生效，调整分析间隔，不改变录像帧率设置。0.5秒为实验档，可能增加录像掉帧。观察超过2.5秒仍清空；3秒档会出现等待间隙。降温效果待实测。");root.addView(intervalNote);
        observationStatus=new TextView(this);root.addView(observationStatus);
        observation=new ObservationView(this);observation.setVisibility(View.GONE);root.addView(observation,new LinearLayout.LayoutParams(-1,-2));
        Spinner orientation=new Spinner(this);orientation.setAdapter(new ArrayAdapter<String>(this,android.R.layout.simple_spinner_dropdown_item,new String[]{"观察方向：原始","观察方向：顺时针90°","观察方向：180°","观察方向：270°"}));
        orientation.setSelection(getSharedPreferences("phone_perception",0).getInt("displayTurn",0)/90);
        orientation.setOnItemSelectedListener(new AdapterView.OnItemSelectedListener(){public void onNothingSelected(AdapterView<?> parent){}public void onItemSelected(AdapterView<?> parent,View view,int position,long id){observation.setTurn(position*90);getSharedPreferences("phone_perception",0).edit().putInt("displayTurn",position*90).apply();}});root.addView(orientation);
        filesButton = new Button(this);
        filesButton.setText("录制文件 / 导出");
        filesButton.setOnClickListener(v -> startActivity(new Intent(this, RecordingFilesActivity.class)));
        root.addView(filesButton);

        statusView = new TextView(this);
        statusView.setText("State: IDLE");
        statusView.setTextSize(16f);
        root.addView(statusView);

        sessionView = new TextView(this);
        sessionView.setText("Session: -");
        sessionView.setTextSize(14f);
        root.addView(sessionView);

        vehicleOption = new Spinner(this);
        ArrayAdapter<String> vehicles = new ArrayAdapter<>(this,
                android.R.layout.simple_spinner_item, VehicleProfile.NAMES);
        vehicles.setDropDownViewResource(android.R.layout.simple_spinner_dropdown_item);
        vehicleOption.setAdapter(vehicles);
        vehicleOption.setContentDescription("车辆配置");
        root.addView(vehicleOption);
        mountInput = new EditText(this);
        mountInput.setHint("安装位置/编号，例如：中控支架-01");
        mountInput.setTextSize(13f);
        mountInput.setSingleLine(true);
        mountInput.setFilters(new InputFilter[]{new InputFilter.LengthFilter(80)});
        root.addView(mountInput, new LinearLayout.LayoutParams(-1, -2));
        vehicleOption.setOnItemSelectedListener(new AdapterView.OnItemSelectedListener() {
            @Override public void onItemSelected(AdapterView<?> parent, View view, int position, long id) {
                mountInput.setText(VehicleProfile.preferences(MainActivity.this)
                        .getString(VehicleProfile.IDS[position] + ".mount", ""));
            }
            @Override public void onNothingSelected(AdapterView<?> parent) { }
        });
        String selected = VehicleProfile.preferences(this).getString("selected", "");
        for (int i = 0; i < VehicleProfile.IDS.length; i++) {
            if (VehicleProfile.IDS[i].equals(selected)) vehicleOption.setSelection(i);
        }

        gpsView = new TextView(this);
        gpsView.setText("GPS: connecting to recorder");
        gpsView.setTextSize(13f);
        gpsView.setPadding(0, 12, 0, 12);
        gpsView.setMinLines(4);
        gpsView.setGravity(Gravity.START);
        root.addView(gpsView, new LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.WRAP_CONTENT));
        videoOption = new CheckBox(this);
        videoOption.setText("Record video");
        videoOption.setChecked(getPreferences(MODE_PRIVATE).getBoolean("video", true));
        root.addView(videoOption);
        lowPowerOption = new CheckBox(this);
        lowPowerOption.setText("Low power video (720p / 15 fps)");
        lowPowerOption.setChecked(getPreferences(MODE_PRIVATE).getBoolean("lowPower", false));
        lowPowerOption.setEnabled(videoOption.isChecked());
        videoOption.setOnCheckedChangeListener((button, checked) -> {
            lowPowerOption.setEnabled(checked);
            farFocusOption.setEnabled(checked);
            exposureOption.setEnabled(checked);
            focusInput.setEnabled(checked && farFocusOption.isChecked());
        });
        root.addView(lowPowerOption);
        farFocusOption = new CheckBox(this);
        farFocusOption.setText("手动固定对焦（实验）");
        farFocusOption.setEnabled(videoOption.isChecked());
        root.addView(farFocusOption);
        focusInput = new EditText(this);
        focusInput.setInputType(android.text.InputType.TYPE_CLASS_NUMBER | android.text.InputType.TYPE_NUMBER_FLAG_DECIMAL);
        focusInput.setSingleLine(true);
        focusInput.setHint("焦距参数 D（屈光度）");
        focusInput.setText("0.05");
        focusInput.setEnabled(false);
        root.addView(focusInput, new LinearLayout.LayoutParams(-1, -2));
        farFocusOption.setOnCheckedChangeListener((button, checked) -> focusInput.setEnabled(checked && videoOption.isEnabled() && videoOption.isChecked()));
        Button focusHelp = new Button(this);
        focusHelp.setText("对焦参数说明");
        focusHelp.setOnClickListener(v -> new android.app.AlertDialog.Builder(this)
                .setTitle("对焦距离与参数")
                .setMessage("单位为屈光度 D。0 请求无穷远，已是最远端；数值越大，对焦越近。\n\n0.05约20米、0.1约10米、0.2约5米、0.5约2米、1约1米。仅在相机距离标定可靠时可作距离参考，实际回读可能被设备限制。\n\n未勾选手动时使用自动对焦。ZFlip5请求0曾回读0.1，不代表实拍一定清楚。请对准同一远处标牌比较0、0.05、0.1、0.2；保持曝光和安装位置相同。")
                .setPositiveButton("知道了", null).show());
        root.addView(focusHelp);
        exposureOption = new Spinner(this);
        ArrayAdapter<String> exposures = new ArrayAdapter<>(this,
                android.R.layout.simple_spinner_item,
                ExposurePolicy.labels());
        exposures.setDropDownViewResource(android.R.layout.simple_spinner_dropdown_item);
        exposureOption.setAdapter(exposures);
        exposureOption.setContentDescription("曝光补偿实验");
        exposureOption.setEnabled(videoOption.isChecked());
        root.addView(exposureOption, new LinearLayout.LayoutParams(-1, -2));
        focusView = new TextView(this);
        focusView.setTextSize(12f);
        focusView.setText("Focus: inactive");
        root.addView(focusView, new LinearLayout.LayoutParams(-1, -2));

        startButton = new Button(this);
        startButton.setText("START");
        startButton.setOnClickListener(v -> {
            if ((videoOption.isChecked() && checkSelfPermission(Manifest.permission.CAMERA) != PackageManager.PERMISSION_GRANTED)
                    || checkSelfPermission(Manifest.permission.ACCESS_FINE_LOCATION) != PackageManager.PERMISSION_GRANTED) {
                getSharedPreferences("phone_perception",0).edit().putBoolean("dumpInput",false).apply();
        requestNeededPermissions();
                return;
            }
            try {
                final float focus = farFocusOption.isChecked() ? FocusPolicy.validate(Float.parseFloat(focusInput.getText().toString())) : 0f;
                String summary = !videoOption.isChecked() ? "GPS / IMU" :
                        (farFocusOption.isChecked() ? "手动对焦 " + focus + " D" : "自动对焦")
                        + "\n" + exposureOption.getSelectedItem().toString()
                        + "\n" + (lowPowerOption.isChecked() ? "720p / 15 fps" : "1080p / 30 fps");
                summary += "\n" + obd.summary();
                summary += "\n锥桶实验："+(videoOption.isChecked()&&analysisOption.isChecked()&&coneOption.isChecked()?"开启（候选日志，增加负载）":"关闭");
                summary += "\n分析："+(videoOption.isChecked()&&analysisOption.isChecked()?"开启，间隔至少"+(AnalysisCadence.fromOption(analysisInterval.getSelectedItemPosition())/1000.0)+"秒（低频观察）":"关闭");
                new android.app.AlertDialog.Builder(this).setTitle("确认本次录制配置")
                        .setMessage(summary).setNegativeButton("返回修改", null)
                        .setPositiveButton("开始录制", (dialog, which) -> beginRecording(focus)).show();
            } catch (Exception e) { statusView.setText("参数无效: " + e.getMessage()); }
        });
        actions.addView(startButton, new LinearLayout.LayoutParams(0, -2, 1));

        stopButton = new Button(this);
        stopButton.setText("STOP");
        stopButton.setEnabled(false);
        stopButton.setOnClickListener(v -> {
            stopButton.setEnabled(false);
            statusView.setText("正在停止并保存，请勿退出");
            startService(new Intent(this, RecordingService.class).setAction(RecordingService.STOP));
        });
        actions.addView(stopButton, new LinearLayout.LayoutParams(0, -2, 1));

        page.addView(scroll, new LinearLayout.LayoutParams(-1, 0, 1));
        page.addView(actions, new LinearLayout.LayoutParams(-1, -2));
        return page;
    }

    private void beginRecording(float focus) {
            startButton.setEnabled(false);
            obd.setEnabled(false);
            obd.status("");
            statusView.setText("State: STARTING");
            try {
                String profile = VehicleProfile.capture(this,
                        VehicleProfile.IDS[vehicleOption.getSelectedItemPosition()], mountInput.getText().toString());
                getPreferences(MODE_PRIVATE).edit().putBoolean("video", videoOption.isChecked())
                        .putBoolean("lowPower", lowPowerOption.isChecked()).apply();
                startForegroundService(new Intent(this, RecordingService.class).setAction(RecordingService.START)
                        .putExtra("video", videoOption.isChecked()).putExtra("lowPower", lowPowerOption.isChecked())
                        .putExtra("fixedFarFocus", farFocusOption.isChecked())
                        .putExtra("focusDiopters", focus)
                        .putExtra("exposureMode", ExposurePolicy.modeAtPosition(exposureOption.getSelectedItemPosition()))
                        .putExtra("vehicleProfile", profile));
            } catch (Exception e) {
                statusView.setText("Start failed: " + e.getMessage());
                startButton.setEnabled(true);
                obd.setEnabled(true);
            }
    }

    @Override public void onRequestPermissionsResult(int code, String[] permissions, int[] results) {
        super.onRequestPermissionsResult(code, permissions, results);
        obd.permissionsResult(code);
    }

    private void requestNeededPermissions() {
        String[] permissions = {
                Manifest.permission.ACCESS_FINE_LOCATION,
                Manifest.permission.CAMERA,
                Manifest.permission.RECORD_AUDIO
        };
        if (Build.VERSION.SDK_INT >= 33) {
            permissions = new String[]{Manifest.permission.ACCESS_FINE_LOCATION,
                    Manifest.permission.ACCESS_COARSE_LOCATION, Manifest.permission.CAMERA,
                    Manifest.permission.POST_NOTIFICATIONS};
        }
        boolean missing = false;
        for (String permission : permissions) {
            missing |= checkSelfPermission(permission) != PackageManager.PERMISSION_GRANTED;
        }
        if (missing) {
            requestPermissions(permissions, REQUEST_PERMISSIONS);
        }
    }

    @Override
    protected void onStart() {
        super.onStart();
        showSavedStatus();
        bound = bindService(new Intent(this, RecordingService.class), connection, Context.BIND_AUTO_CREATE);
        uiHandler.post(refreshGps);
    }

    @Override
    protected void onStop() {
        obd.closePicker();
        uiHandler.removeCallbacks(refreshGps);
        if(observation!=null)observation.showFrame(null);
        if (service != null) service.setListener(null);
        service = null;
        if (bound) unbindService(connection);
        bound = false;
        super.onStop();
    }

    private void showSavedStatus() {
        android.content.SharedPreferences saved = getSharedPreferences(RecordingService.PREFS, MODE_PRIVATE);
        String state = saved.getString("state", "IDLE");
        boolean unfinished = state.equals("RECORDING") || state.equals("STARTING") || state.equals("STOPPING");
        statusView.setText(unfinished ? "INTERRUPTED / stop unconfirmed"
                : state + "\n" + saved.getString("message", "Ready"));
        sessionView.setText("Session: " + saved.getString("session", "-"));
        startButton.setEnabled(true);
        stopButton.setEnabled(false);
    }
}
