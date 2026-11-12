# Z Flip5（内屏已拆）健康检查

2026-11-05 20:30–20:45。用户拆除了损坏的内屏，外屏与开机正常，要求确认是否影响使用。**没有修改任何系统设置、没有解锁、没有重启**。

## 设备

- 型号 SM-F7310，Android 16，构建 `BP4A.251205.006.F7310ZCS9GZH5`
- ADB 设备 `R5CX50KPHGM` 在线
- 已装 ADASRecorder 0.3，最后更新时间 2026-11-04 23:36（含 `laneRows` 的构建）

## 显示

| 显示 | 分辨率 | 当前状态 |
|---|---|---|
| display 0（内屏，实体已拆） | 1080×1920（拆前 1080×2640） | OFF |
| display 1（外屏） | 748×720 | DOZE / 亮屏时正常 |

- 系统仍**枚举**内屏并把分辨率降到 1080×1920 的回退模式；
- 自开机以来 display 0 仍出现 **30 次 ON / 75 次 OFF** 的电源切换，并伴随 **192 条** `SDM: DisplayBase::CommitOrPrepare: Prepare failed: 3` 警告——典型的“面板不在、显示栈仍在提交”；
- 这是警告不是崩溃：没有 SurfaceFlinger/DisplayManager 致命错误，也没有反复重启界面。

## 电源、温度、内存

- 空闲时 `mWakefulness=Dozing`，`mHoldingDisplaySuspendBlocker=false`，没有异常持有唤醒锁；
- 电量 73%，电池 30.3°C，thermalservice 各温度正常（AP 30.3°C、BAT 30.3°C、USB 28.6°C），thermal status 0；
- 内存：总 7.3 GB，空闲 4.7 GB（含缓存），无异常占用。

## 相机（关键项，已通过）

用 instrumentation 直接开相机录两段各约 8 秒（不经过界面，锁屏下可跑）：

```
PASS: focus request/readback and recording stop (not optical sharpness)
frames=116  status=Focus: record default   AF 3/2  Focus req/read 0.0/3.24D
frames=116  status=Focus: manual 0.0 D     AF 0/0  Focus req/read 0.0/0.1D
Exposure 19,982,648 ns  ISO 244 / 240
```

说明拆内屏后相机、对焦、曝光、录像停止都正常，和拆前一致。

## 没能做的一项

想再用界面 START/STOP 跑一段，但设备当前 **keyguard 显示中**（`isKeyguardShowing=true`，焦点在 `SubHomeActivity`），没有 PIN 无法解锁，所以没跑成。这不是故障，只是测试条件限制；相机链路已由上面的 instrumentation 覆盖。

## 结论

- 拆内屏后**可以正常使用**：开机、ADB、相机、录像、外屏界面都正常；
- 唯一可观察的影响是显示栈仍会驱动不存在的内屏，产生周期性 `Prepare failed` 警告和少量无效电源切换；未发现崩溃、唤醒锁泄漏或温度异常；
- 建议观察一天耗电。没有受支持的方式停用该显示（见下节验证）；保持现状即可，面板已不在、display 0 实际不会被点亮。

## 能否真的停用 display 0（2026-11-05 验证）

用户要求直接停用。逐项验证后结论是**这台机器做不到（无 root）**：

| 尝试 | 结果 |
|---|---|
| `adb shell cmd display set-user-disabled 0 true` | 该子命令不存在（`cmd display help` 无此项） |
| `adb shell dumpsys display` | 只有状态转储，没有停用命令 |
| `adb root` | `adbd cannot run as root in production builds` |
| `adb shell which su` | 无（`no-su`） |
| `ro.build.type` / `ro.secure` | `user` / `1` |

所以没有受支持的方式停用物理显示；要做得靠解锁 bootloader + root/改 ROM，不值得（会触发 Knox、影响保修与 OTA，而且面板已经不在、display 0 本来就保持 OFF）。

实际影响已经很小：display 0 的 ON 请求会立刻以 `Prepare failed` 结束，没有真实面板被点亮；保持现状即可。若只是不想让 scrcpy 选错屏，用 `scrcpy --display-id=1`。

## 停用 display 0 与 scrcpy（2026-11-05 补充）

用户问：停用 display 0 有什么影响、停用后还能不能用 scrcpy。实测与结论：

- **这个 Android 16 构建没有可用的停用命令**：`cmd display help` 里只有亮度、HDR、白平衡等子命令，没有 `set-user-disabled`（那是部分 Android 14 构建才有的）。无 root 时没有受支持的 ADB 方式停用物理显示。
- 若真能停用（借用旧版命令或改 ROM）：DisplayManager 不再把 display 0 当作可用显示，应用/桌面不会投到它；但**面板丢失导致的 SDM 提交失败来自 HWC 驱动层，未必会随之消失**。风险是折叠/展开判断、默认显示选择和某些按 display 0 取窗口的应用行为变化，收益只是少一点电源切换与警告，不值得。
- **scrcpy 现状**：`scrcpy --list-displays` 同时列出 `--display-id=0 (1080x1920)` 与 `--display-id=1 (748x720)`；用 `screencap -d <内屏 SurfaceFlinger ID>` 抓内屏得到 1080×1920 全黑图（面板不在，帧缓冲仍可合成）。所以 scrcpy 可以分别镜像任一块屏，用户当前正常使用说明外屏链路没问题。
- **如果 display 0 被停用**：它会从 `--list-displays` 消失，`--display-id=0` 会失败；但 `--display-id=1` 仍可镜像外屏，`--new-display` 会创建不依赖物理屏的虚拟显示，scrcpy 本身不会不可用。默认（不带 `--display-id`）可能回落到外屏，必要时显式指定。

结论：不建议为了消警告去动 display 0；如果只是日常看外屏，用 `scrcpy --display-id=1` 最稳。


- 本文件；命令输出见会话记录（dumpsys display/power/thermalservice、logcat 统计、instrumentation 结果）
- 测试 APK：`app/build/outputs/apk/androidTest/debug/app-debug-androidTest.apk`
