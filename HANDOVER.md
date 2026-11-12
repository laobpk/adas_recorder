## 2026-11-08 当前整理入口与LDW更正

见 [最新总览与规划](reports/20261108_progress_review/README.md)。本次修复事件逻辑排除crossed帧及跨大时间缺口连接的问题；8项测试通过。重算43事件（42 near、1含crossed观测），不是持续越界真值。历史44 near/0crossed及其时延统计待更新，不应继续引用为当前结果。

# 交接手册

## 当前接手入口（2026-11-06）

已恢复自主推进，今日通勤20261106_073531已完整审计，无需等待补录才继续。当前结果与待确认项见 [今晚复核清单](reports/20261106_commute/EVENING_REVIEW.md)。

几何纠正：历史文档中的“主点x≈0.41”实际上是道路消失点；高度1.10m和偏移0.24m是依赖假设车道宽与简化模型的估计，尚未通过米制验证。求解器现输出principalX=null、metricValidated=false，不能将历史初值用于车距/TTC。用户报告的两处贴线发生在不同道路，不应直接假设同宽。

已完成：完整视频解码、手机车辆/锥桶日志审计、六帧车道行同源叠图、74帧锥桶道路与交通灯对照。道路掩码过滤会误伤施工锥桶；现有交通灯模型未能提供红灯误报的重叠证据，两方案均不进入默认过滤。原始数据和手机参数未改动。

后续：建立施工与红灯固定复核样本，分开统计实际障碍物存在、车道关系和类别误报；先提高观察回放的解释能力，不由弱证据自动清除障碍物。下文11月5日暂停说明和公式路线为历史记录，不能继续按其“软件已做完”或“必须补录”的结论执行。

2026-11-06 晚间独立核查：会话 52787 帧/58:40.8、2 处 >200ms（473/377ms）、3385 车辆分析与 1129 锥桶记录均 0 错误、温度 22.4→34.9°C、STOP 607.9ms；laneRows 3252/3385 非空、0 非法；复核页 `/commute-review/` 200、21 张卡 27 张图齐全；回归 161 项通过 160、1 项跳过（历史 replay 样本缺失）。**注意测试总数随会话/数据动态变化，跨日不可直接比总数。** 停工点在“候选计算上限补齐”之后，下一步仍按上一段执行。

2026-11-05 Codex接手审查见 [本次审查与交接](reports/20261105_codex_review/HANDOFF.md)。以下为11月4日历史快照，后续以新记录为准。

2026-11-05 追加：车道几何标定求解器（相机高≈1.10 m、横向偏移≈0.24 m、主点 x≈0.41，仅 2 帧初值）见 [标定报告](reports/20261105_lane_calibration/README.md)；手机 `laneRows` 的 PC 严格解析见 `tools/replay/lane_log.py`，行提取已抽成 `LaneRowsDecoder` 并有 8 项 JVM 检查；拆内屏后健康检查见 [手机健康](reports/20261105_phone_health/README.md)。固定回归 130 项通过、1 项跳过。

## 历史暂停点与恢复条件（2026-11-05 晚，已撤销）

**暂停原因**：等用户录制"贴左线／贴右线"标定视频；软件侧能做的已做完，继续推进需要这份实拍数据。

**恢复后按顺序做**：

1. 把新会话复制到数据根，确认 `camera.mp4`/`camera_timestamps.csv` 完整。
2. 标定：从贴左、贴右两段各抽 3–5 帧左右线都清晰的画面，取两段的车道线像素位置与车道中心相对画面中心的位移；用 `tools/replay/lane_calibration.py` 的同一套公式解 k、地平线、相机高、横向偏移；与现有初值（k≈1.80、offset≈0.24 m、主点 x≈0.41）对照，差异大先查画线与畸变。
   - 注意：`lane_calibration.py` 目前读的是人工手画边界（`corridor-v2/lane-check.json`）；贴线视频需要先抽帧取边界——可复用 `near_lane_corridor.py`（自动）或扩展判读页到新数据集（人工）。
3. 用标定后的 k 生成右边界：`left_anchor_corridor.py --k <标定值> --output ...`，在 phone-v1 的 20 帧真值上复核误差（目标中位 <40px）。
4. 室外 `laneRows` 验证：录 15–30 秒有车道线的片段，用 `lane_log.py` 检查非空行、段端点、记录体积与 1 秒档耗时。
5. 之后才回到"前车距离/TTC"与锥桶长通勤负载。

**恢复前的环境状态**：

- 回放服务：当前由本工作区 `tools/replay/server.py --port 8765` 提供，21 个会话；重启用 `tools/replay/start_replay.cmd`。
- 手机：SM-F7310，外屏 display id 1；已装含 `LaneRowsDecoder` 的构建；内屏已拆，display 0 无法在无 root 下停用（见手机健康报告）。
- 构建环境：JDK 17.0.13 + SDK 35 已装（路径见本手册第 3 节）。
- 回归基线：130 项通过、1 项跳过；新增测试须并入 `run_core_checks.py` 分组。

**不要在恢复前做的事**：不要用 phone-v1（30 帧）或走廊判读（20 帧）调参——它们已是开发/验收集；新参数一律用贴线视频或新片段验证。

本手册用于把项目交给另一个人或另一个会话：环境怎么装、东西在哪、现在能做什么、哪些结论有证据、下一步卡在哪。

## 0. 一页速览

- **项目**：Z Flip5 车内固定安装的 ADAS 记录与观察原型；只做观察/回放/离线分析，不连接车辆做控制。
- **阶段**：M1 采集、M2 回放与标定工具已交付；M3 感知开发中；M4 车辆信号、M5 影子模式未开始。
- **数据**：工作区根目录 21 段会话、727 分钟；其中 5 段有完整质量报告。
- **今天新增**：手机车道日志 APK（已构建安装）、锥桶第二/第三场景、手机框评估集与人工判读、走廊 v1–v5、11-04 通勤补审计、构建环境安装。
- **当前卡点**：本车道归属——右侧车道线经常不在掩码里，等贴线标定视频；供电净平衡未解决；11-04 分析耗时比 11-03 早高约 170ms，原因未定。

## 1. 目标与边界

- 做：录像/GPS/IMU/健康数据采集、离线感知与回放、驾驶相关障碍物的候选与复核。
- 不做：转向/制动/油门控制、米制车距与 TTC 结论、自动判定限速牌适用性。
- 两套车辆配置：雷凌双擎、领克03；换安装位置必须生成新的未标定 mountId。

## 2. 目录与数据布局

| 位置 | 内容 |
|---|---|
| `C:\Users\17998\Documents\deepseek-harness\adasrecorder` | 数据根（会话目录、`.adas-analysis`） |
| `adas-recorder\` | 项目代码与文档 |
| `adas-recorder\reports\` | 158 个专题报告目录（证据都在这里） |
| `adas-recorder\tools\replay\` | 回放服务、感知、评估、标注、锥桶等全部脚本 |
| `adas-recorder\releases\` | 按日期的 APK 与说明 |
| `%LOCALAPPDATA%\Android` | Android SDK（platform-tools、platforms;android-35、build-tools;35.0.0、cmdline-tools） |
| `C:\Users\17998\ADAS-DevTools\jdk-17.0.13+11` | JDK 17（今天安装） |
| `C:\Users\17998\Documents\ChatGPT\New project 2` | 原始项目副本（另一台/早期环境，结构同上） |

手机端会话目录：`/sdcard/Android/data/com.example.adasrecorder/files/ADAS/<会话ID>/`。

## 3. 环境

- Python：`adas-recorder\tools\replay\.venv\Scripts\python.exe`（3.11.9，含 av/cv2/onnxruntime/pillow）。
- JDK：`C:\Users\17998\ADAS-DevTools\jdk-17.0.13+11`（Microsoft OpenJDK 17.0.13）。
- Android SDK：`%LOCALAPPDATA%\Android`；`local.properties` 已指向该目录。
- Gradle 8.9 wrapper：项目内，缓存位于 `%USERPROFILE%\.gradle`。
- ADB：设备 `R5CX50KPHGM`；外屏是 **display id 1**，`adb shell input -d 1 tap …` 才能点到。
- 服务端口：主回放 `8765`；夹具临时服务 `8767/8768`（`8766` 可能被旧测试进程占用）。

## 4. 当前状态矩阵

| 模块 | 状态 | 最高证据 | 缺口 |
|---|---|---|---|
| 手机采集 | 可用 | 真机 67 分钟通勤（11-04，2 处 >200ms、35.5°C、STOP 596ms） | 供电净平衡、分析耗时上升原因 |
| 相机策略 | 可用 | 真机短测（0.05D、−1EV、多档曝光） | 自动昼夜策略、雨天清晰度 |
| 手机视觉 | 可用 | 近处存在性 98.5%（30 帧真值） | 框范围一致性（严格 IoU P60.4%）、右侧车道归属 |
| 手机车道日志 | 源码已装 | 真机 14s：字段存在但室内全空 | 室外非空值、体积与耗时 |
| 锥桶实验 | 可用（实验） | 三场景：施工 4/5/4/4/6、收费站 2/2/2/1/0、养护 0/1/1/0/0 | 施工占道第二样本、连续误报 |
| PC 回放 | 可用 | 服务/页面/标注/判读页多轮验收 | 整段覆盖汇总 |
| 车辆识别 | 开发中 | 12 帧人工评分 + 30 帧存在性 | 无独立验收集 |
| 车道与走廊 | 开发中 | 左边界基本可用；右侧系统性偏内 | 右侧无候选；等贴线标定 |
| 限速牌/灯 | 实验 | 结构与导出测试 | 适用性只能人工判定 |
| 标定与几何 | 部分 | 棋盘工具、候选内参 | 无验证外参、无米制距离 |
| 车辆控制 | 未开始 | — | 单独立项 |

## 5. 关键产物索引

**文档**
- 当前状态与推进顺序：`PROJECT_GUIDE.md`
- 时间线：`PROJECT_STATUS.md`；问题清单：`ISSUES.md`
- 进度总览：`reports/20261104_project_review/README.md`

**评估集与真值**
- 手机框评估集 phone-v1（30 帧、真值、手画走廊判读）：`reports/20261104_phone_eval/`
- 走廊判读页与结果：`reports/20261104_phone_eval/corridor-v2/lane-check.json`
- 旧 12 帧开发集：`reports/20261018_vehicle_eval/`

**锥桶**
- 施工夹具：`reports/20261104_cone_replay_fixture/fixture_construction_2204/`
- 收费站夹具：`.../fixture_toll_2872/`；养护夹具：`.../fixture_maintenance_1942/`
- 现有素材挖掘：`reports/20261104_cone_mining/`

**通勤审计**
- 11-04：`reports/20261104_commute/`（quality.json、README）
- 11-03 早：`reports/20261103_commute/`；11-02 静置：`reports/20261102_cooling_test/`

**手机性能与车道日志**
- 前处理优化：`reports/20261104_fast_validation/`
- 车道日志构建与真机字段验证：`reports/20261104_lane_log_device/`
- APK：`releases/20261104/ADASRecorder-lane-log-debug.apk`（SHA256 见同名 json）

**关键脚本（都在 `tools/replay/`）**
- 回放服务：`server.py`；健康检查：`check_service.py`
- 回归：`run_core_checks.py`（114 项通过、1 项跳过）
- 质量审计：`recording_quality.py --decode`
- 评测：`evaluate_phone_vehicles.py`（严格 IoU）、`phone_adas_presence.py`（存在性）、`phone_size_strata.py`
- 标注：`annotate.html?set=phone-v1`；走廊判读：`lane-check.html`
- 走廊：`near_lane_corridor.py`（v1）、`corridor_consensus.py`（v2）、`corridor_v3/v4/v5.py`、`left_anchor_width.py`、`left_anchor_corridor.py`
- 锥桶：`build_cone_replay_fixture.py`、`verify_cone_fixture.py`、`mine_cone_segments.py`

## 6. 常用操作

**启动回放**（在 `adas-recorder\` 下）
```powershell
tools\replay\start_replay.cmd          # 或 tools\replay\.venv\Scripts\python.exe tools\replay\server.py --port 8765
tools\replay\check_replay.cmd          # 打不开时先跑这个
```

**跑回归**
```powershell
tools\replay\.venv\Scripts\python.exe tools\replay\run_core_checks.py --output reports\<日期>_checks
```

**审计一段会话**（务必前台并重定向 stderr，后台管道会停滞）
```powershell
tools\replay\.venv\Scripts\python.exe tools\replay\recording_quality.py ..\<会话ID> --decode --output reports\<日期>_audit\quality.json 2> audit.err
```

**构建与安装 APK**
```powershell
$env:JAVA_HOME='C:\Users\17998\ADAS-DevTools\jdk-17.0.13+11'
$env:ANDROID_HOME="$env:LOCALAPPDATA\Android"
adas-recorder\gradlew.bat :app:assembleDebug
adb -s R5CX50KPHGM install -r adas-recorder\app\build\outputs\apk\debug\app-debug.apk
```

**手机录制**
START 会弹“确认本次录制配置”，确认后才开始；外屏点击必须 `adb shell input -d 1 tap …`。录完拉取：
```powershell
adb pull /sdcard/Android/data/com.example.adasrecorder/files/ADAS/<会话ID> .
```

**手机框标注**：`http://127.0.0.1:8765/annotate.html?set=phone-v1`
**走廊判读**：`http://127.0.0.1:8765/lane-check.html`
**锥桶夹具重建**：`build_cone_replay_fixture.py --session <会话> --start <秒> --end <秒> --out <目录>`

## 7. 已知坑

1. **中文读写**：一律用编辑器的 read/edit 工具；不要用 PowerShell `Get-Content`/`Set-Content` 读写含中文的文件，会按 ANSI 解码导致乱码/写坏。
2. **后台任务 + 解码**：`recording_quality.py --decode` 放在后台管道里会长时间停滞（CPU 个位数）；前台运行并把 stderr 重定向到文件，约 3 分钟完成。
3. **来源校验**：标注/走廊 POST 要求同主机名；本机浏览器可能发送不带端口的 Origin，已在服务端兼容，并支持 `X-Replay-Token`。
4. **端口**：`8766` 可能被上次测试进程占用；临时服务改用 `8767/8768`。
5. **下载**：GitHub 直连不通（Adoptium 会卡 0 字节）；用 Microsoft/Google CDN，curl 加 `--ssl-no-revoke`。
6. **会话目录**：不要清理或覆盖原始会话；分析输出写 `.adas-analysis` 或 `reports`。
7. **不要在路测/通勤期间安装 APK 或重启服务。**

## 8. 未完成事项与下一步

| 优先 | 事项 | 需要谁 | 完成依据 |
|---|---|---|---|
| 1 | 独立验证车道几何；优先已知尺度的静态测量或封闭场地采集 | 后续专项 | 两段不同时间的贴线画面不能仅凭质心差保证解出米制尺度；不要求日常道路刻意贴线驾驶，也不阻塞现有软件推进 |
| 2 | 室外 15 秒录像验证 `laneRows` 非空与开销 | 用户顺路 | 日志出现非空连续段，体积/耗时在可接受范围 |
| 3 | 右边界生成器接入标定 k，在新片段验收 | 开发 | 20 帧真值右侧误差中位 <40px、可用率 ≥70% |
| 4 | 供电净平衡（每次通勤都 `charging=false`） | 用户/硬件 | 同配置通勤电量不下滑 |
| 5 | 分析耗时 569ms（11-04）vs 399ms（11-03 早）原因 | 开发 | 分阶段日志对照，定位构建或场景因素 |
| 6 | 施工占道第二场景 | 顺路 | 遇到再录，不专门安排 |

## 9. 真值与数据集使用规则

- **手机框评估集 phone-v1（30 帧）**：验收集，标注完成后不可再用于调参；严格 IoU 与存在性两套口径同时报告。
- **走廊 20 帧判读**：已用于调 k 与诊断，属于开发集；最终验收必须用新片段。
- **锥桶**：施工段是开发集；收费站/养护是独立场景，可用于误报与覆盖检查，但不能互相替代。
- **旧 12 帧车辆评估**：开发诊断集，不称独立验证。

## 10. 今日变更清单（2026-11-04）

- 构建环境：安装 JDK 17.0.13 与 Android SDK 35；APK 构建安装成功，新增 `releases/20261104/ADASRecorder-lane-log-debug.apk`。
- 手机：`PhonePerception` 增加 `laneRows`（9 行车道连续段）；真机室内测试确认字段存在、值待室外验证。
- 车道：走廊 v1–v5、左锚定宽度原型（k=1.88，误差中位 42px 样本内）、判读页与 20 帧人工真值。
- 锥桶：现有素材挖出收费站与养护两个场景，新增两套夹具与三场景对照。
- 数据：11-04 早通勤补审计（2 处 >200ms、35.5°C、596ms STOP）；phone-v1 30 帧标注与判读完成。
- 文档：`PROJECT_GUIDE.md`、`PROJECT_STATUS.md`、`ISSUES.md` 同步；新增本手册。
