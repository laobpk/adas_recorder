# ADAS Recorder · OBD 试验版

Z Flip5 采集视频、GPS、IMU 和可选的诊断数据。手机不做车辆控制。电脑端由另一个 Git 仓库 [RoadLab](https://github.com/laobpk/RoadLab) 只读解析每次导出的行程。两边以 `obdSchema=1` 和合成会话测试保持兼容。

## 首次使用

1. 安装 `ADAS Recorder · OBD`。调试试验包 `com.example.adasrecorder.obdtrial` 与原版分开，车辆、支架和权限需单独设置。此前的模型、录像和设置不会自动迁入。卸载试验包前先导出需要保留的数据。
2. 车修好后，先在停稳状态做一次短录。选实际车辆，填安装位置。初次检查可以取消 `Record video`，保留 GPS 和 IMU。关闭其他占用该适配器的应用。
3. 只选择自己的 ELM 兼容适配器。传统蓝牙先在系统设置中配对，再点「已配对串口」。低功耗蓝牙点「查找 BLE」，等候最多 10 秒并核对设备。只有点这两个入口才请求相关权限。选择会保存在本机，点「关闭」可清除。部分 BLE 设备地址会变，重新选择即可。
4. 点 START 核对配置，建议先录约 1 分钟。观察顶部连接信息和有效回包数。点 STOP，等状态回到 IDLE。从「录制文件 / 导出」保存该行程的 ZIP，复制到电脑。即使没有有效回包也可复核连接状态。
5. 在 RoadLab 双击 `RoadLab-OBD.cmd` 选 ZIP，或把 ZIP、解压后的单次行程目录拖到它上面。先看连接事件，再比较车辆声明、成功数、频率和间隔。报告在本机生成。原始 ZIP 内可能有行车视频和精确轨迹，应单独保存在仓库外。

## 能力边界

默认关闭。经典蓝牙使用已配对的 SPP，BLE 支持 [FFF0 / FFF1 通知 / FFF2 写入](https://support.obdlink.com/support/solutions/articles/43000746707-obdlink-cx-adapter-notes) 和 [Nordic UART](https://docs.nordicsemi.com/r/bundle/nrf5_sdk_v15.2.0/page/ble_sdk_app_nus_eval.html)。有这些服务也需要适配器理解 ELM 文本命令。其他私有协议尚未接入。权限和服务声明参考 [Android 蓝牙权限](https://developer.android.com/develop/connectivity/bluetooth/bt-permissions) 与[前台服务类型](https://developer.android.com/develop/background-work/services/fgs/service-types)。

每次连接只向适配器发送固定的格式和协议设置 `ATE0 ATL0 ATS0 ATH0 ATTP0`，对车辆只请求 [Mode 01 当前数据](https://www.csselectronics.com/pages/obd2-pid-table-on-board-diagnostics-j1979)。无自定义命令、清码、执行器或刷写入口。按 `00/20/40` 支持位图筛选以下十六进制 PID。

| PID | 信号 | 处理 |
| --- | --- | --- |
| 0D、0C | 车速、发动机转速 | km/h、rpm |
| 11 | 节气门位置 | 独立百分比，不能替代油门踏板 |
| 49、4A、4B、5A | 油门踏板 D、E、F、相对位置 | 各自保留百分比，按顺序试读，常态轮询一个可用通道 |

连续三次踏板读取失败时可换通道。每次只有一个在途请求，两次请求开始时间至少隔 125 ms，实际速度由适配器、车辆、超时和通道数量共同决定。重新连接后重新探测。冲突应答、超时和无数据不补零。没有制动信号，不能据此断定纯滑行。车速或转速为零也可能是有效回包。

## 文件约定

文件位于 `Android/data/com.example.adasrecorder.obdtrial/files/ADAS/<行程>/`。启用后 `session.json` 增加 `obdSchema`、`obdTransport`、`obdCsv`、`obdComplete`、停止时的 `obdStoppedElapsedNs`。`obdComplete` 只确认 OBD 日志已关闭。设备地址与名称不写入导出的 OBD 日志。

```csv
sent_ns,received_ns,connection,pid,signal,value,unit,status
```

请求发出和收到完整响应或失败的时间均为手机单调时钟纳秒。连接编号在每次重试时递增。连接事件 `link`、设置 `setup`、位图 `support` 与声明 `pid_XX` 不计作有效采样。只有 `status=ok` 的数据行含数值。缺少蓝牙权限或不兼容时仍可录其他传感器。协议有破坏性修改时增加格式版本，两仓分别保存兼容性用例。

## 无车验证

JDK 17、Android SDK 35、Gradle 8.9。已有 wrapper JAR 时可用以下命令。若新检出的仓库未包含该 JAR，使用本机 Gradle 8.9 运行相同任务。

```powershell
.\gradlew.bat :app:assembleObdTrial
$src = 'app/src/main/java/com/example/adasrecorder'
javac --release 8 -encoding UTF-8 -d build/obd/classes "$src/ElmCodec.java" "$src/ElmReader.java" "$src/ObdTransport.java" "$src/ObdCapture.java" tools/obd/ElmCodecTest.java tools/obd/ObdCaptureTest.java
java -cp build/obd/classes com.example.adasrecorder.ElmCodecTest
java -cp build/obd/classes com.example.adasrecorder.ObdCaptureTest build/obd/session
```

将生成的 `build/obd/session` 交给 RoadLab 复核。测试使用合成应答，只验证软件链路。车端兼容性、真实信号与频率保留到实测。
