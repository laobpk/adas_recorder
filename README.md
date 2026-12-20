# ADAS Recorder M0/M1

Z Flip5 用作 RoadLab 采集终端。参见[蓝牙 OBD 试验版、导出与离线验证](OBD.md)。日常修改以此 Git 仓库为准，行程保存在仓库外。RoadLab 负责离线分析与仿真。

**当前项目入口：[项目说明、现状与下一步](PROJECT_GUIDE.md)**（2026-10-22整理）。先阅读此文了解最新目标、技术路线和进度；本README后续保留构建说明与历史设备验证细节，旧默认值以当前主文档和发布记录为准。

2026-10-19：新增可配置手动对焦、配置确认、ZIP导出与回收站。[0.2 APK及测试说明](releases/20261019/README.md)。

项目整体目标、当前进度、已验证范围及优先级待办见[项目总览与推进计划](PROJECT_STATUS.md)。

This is the starter Android project for the Z Flip5 + Levin Hybrid ADAS M0/M1 plan.

Implemented now:

- Session directory creation under app external files: `ADAS/<yyyyMMdd_HHmmss>/`
- `session.json` lifecycle metadata and event log
- IMU CSV from accelerometer and gyroscope using `SensorEvent.timestamp`
- GPS CSV using `Location.elapsedRealtimeNanos`
- Health CSV once per second
- Camera capability dump, Camera2 recording, `camera.mp4`, and `camera_timestamps.csv`
- Future-facing `VehicleState`, `ControlIntent`, and `SafetyGateway` interfaces
- PC-side `tools/session_check.py`

The current `CameraRecorder` uses Camera2 with a `MediaRecorder` surface to produce an H.264 MP4.
It writes `codec_pts_us` from the first observed camera sensor timestamp, so the CSV can be aligned
with IMU/GPS on the monotonic timebase.

## Build

Open `adas-recorder` in Android Studio, or run:

```powershell
.\gradlew.bat :app:assembleDebug
```

The Gradle 8.9 wrapper is included and verifies its distribution with SHA-256.
The local environment uses JDK 17, SDK Platform 35, and Build Tools 35.0.0.
Tools are installed under `%LOCALAPPDATA%\ADAS-DevTools` and the SDK under
`%LOCALAPPDATA%\Android`. `JAVA_HOME`, `ANDROID_HOME`, and the user `Path` are configured.
Open a new terminal to pick up these environment variables.

If Maven downloads are slow, set `$env:ADAS_MAVEN_MIRROR = "1"` before building
to try the optional Aliyun mirrors first.

## Device

Select a vehicle (Levin Hybrid or Lynk & Co 03) and enter an installation name before
START. Each vehicle remembers its last installation. Change the installation name/number
when moving the phone; the app creates a new mount identity. Every session stores an
immutable `vehicleProfile` snapshot in session.json. Profiles are uncalibrated until a
future calibration workflow supplies verified parameters. Existing sessions remain unknown.
See [PROJECT_PLAN.md](PROJECT_PLAN.md) for the updated multi-vehicle roadmap.

Uncheck `Record video` for a GPS/IMU-only session without opening the camera.
Enable `Low power video (720p / 15 fps)` for 1280x720, 15 fps, 3 Mbps recording;
the default video mode remains 1080p, 30 fps, 12 Mbps. Mode is saved in session events.
GPS status includes GNSS engine activity and visible/used satellite counts.
No satellite status callback is displayed as `--`, distinct from a reported zero count.

## Focus Diagnostics (2026-10-17)

Every video now appends AF mode/state, returned focus distance, lens state, exposure time,
ISO and requested AF mode/focus distance to `camera_timestamps.csv`. The original first
four columns are unchanged. Missing camera metadata is an empty field, not a zero.
`camera_capabilities.txt` records available AF modes, minimum focus distance, distance
calibration, apertures, manual-focus support, selected camera and requested policy.
Session events record `focus_policy`. Existing recordings cannot recover these missing logs.

The new optional checkbox requests experimental fixed far focus: AF OFF and focus distance
0 (infinity request). It is off on each Activity creation and is not persisted as a default.
The default mode keeps TEMPLATE_RECORD behavior unchanged. AE and AWB are not disabled.
Unsupported manual-focus hardware rejects the experimental start instead of silently falling
back to autofocus. Controls are disabled during recording; stop before changing policies.
The screen displays the selected recorder policy and returned raw focus metadata once per second.

Camera2 has no general AF distance-limit setting that excludes everything before the hood.
Focus regions select image regions, not a hard depth boundary; near droplets can overlap distant
road pixels. Fixed focus is a comparison experiment, not an assertion of road sharpness.
Focus distance is not focal length, and is not obstacle distance. Interpret physical units only
with `LENS_INFO_FOCUS_DISTANCE_CALIBRATION`; the selected Z Flip5 camera reports APPROXIMATE.
In the short test, an infinity request returned 0.1, while default continuous-video AF returned
10.0. These readings do not establish the cause of the previous rainy-video blur.

Before road use, compare default and fixed far modes while parked safely, with the same mount,
resolution and scene outside the windshield. Check nearby road details as well as distant signs.
Do not adjust the phone while driving. Water on glass, glare and motion blur can remain even
with fixed focus. Do not use this experimental recorder for vehicle control.

Device verification: two isolated approximately eight-second cache recordings, 116 CSV frames
each, clean stop; final 20 fixed-focus results have AF OFF, stationary lens and a finite returned
distance within 0..0.2 (raw), with an infinity request. No rain/optical-sharpness validation yet.
`adb shell am instrument -w -e focus true com.example.adasrecorder.test/com.example.adasrecorder.GpsThreadRegression`
runs this camera test; only run while idle. It opens the camera and stores test video in app cache.
The test holds a bounded partial wake lock, independently of the production recording service.

Official API: https://developer.android.com/reference/android/hardware/camera2/CaptureRequest#LENS_FOCUS_DISTANCE

Recording runs in a camera/location foreground service and survives activity recreation
or leaving the UI. The ongoing notification shows the session and offers STOP. Reopening
the app reconnects to the running session. A successful stop displays
`Stopped / session.json saved`; interrupted sessions are not reported as confirmed stops.
Allow notifications to see the status on the cover screen. Samsung's cover launcher still
controls whether the activity automatically appears after folding.

For this test handset, background execution was restricted (`RUN_ANY_IN_BACKGROUND: ignore`).
It was changed to `allow` and this app was added to the battery-optimization whitelist.
These per-app device settings are separate from the APK and can be reset by system settings.
Health CSV includes `uptime_ms`, `interactive`, `device_idle`,
`battery_optimization_exempt`, `wake_lock_held`, and `background_restricted` for diagnosing
screen-off interruptions. The screen timeout itself does not need to be disabled.

The user-provided Z Flip5 endpoint is:

```powershell
adb connect 192.168.0.110:34857
adb -s 192.168.0.110:34857 install -r app\build\outputs\apk\debug\app-debug.apk
```

If ADB reports connection refused, reopen wireless debugging on the phone and use the current
connection port shown by Android.

## Pull And Check A Session

```powershell
adb shell run-as com.example.adasrecorder ls files
adb pull /sdcard/Android/data/com.example.adasrecorder/files/ADAS/<session_id> .
python tools\session_check.py <session_id>
```

## Local Synchronized Replay

Run `python tools\replay\server.py` from this directory, then open
http://127.0.0.1:8765 in Edge or Chrome. The default recording root is the parent
of this project. Use `--root "D:\ADAS"` or `--port 8766` to override it.
See `tools/replay/README.md` for synchronization, gap thresholds and limitations.
