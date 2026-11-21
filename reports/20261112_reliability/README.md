# 2026-11-12 可靠性修复与验证（执行指南第 1–6 节）

执行依据：`DEEPSEEK_EXECUTION_GUIDE_20261112.md`；审查报告：`reports/20261112_independent_review/README.md`。
本批只做一致性/可靠性修复，未改识别算法、未动原始录像与人工标定、未接车辆控制。

## 1. 基线与工作树

- 执行前 `git status`：仅 `DEEPSEEK_EXECUTION_GUIDE_20261112.md`、`reports/20261112_independent_review/` 未跟踪；无用户未提交改动。
- 基线（修复前）：

```powershell
tools/replay/.venv/Scripts/python.exe tools/replay/run_core_checks.py --output reports/20261112_reliability/baseline
```

结果：**199 项，198 通过，1 跳过**（`replay_http`：历史录像缺失），与独立审查一致。

- 复现要点（修复后逐项验证）：会话 A/B 交替、前后拖动、模型失败、无车道/无标定会话。

## 2. P1 会话隔离与缓存

**问题**：`adas_api.session_data(name)` 读所选录像，但调用无参 `sl.load_speeds()` / `sl.load_lines()`，二者固定用 `hb.SESSION=20261106_073531`。

**修改**：

- `shadow_ldw.load_speeds(folder=None)`、`load_lines(session=None)` 显式接收会话；CLI 调用保持默认不变。
- `adas_api` 新增 `DATA_ROOT`/`PROJECT`、`_session_folder()`（拒绝 `..`、`/`、`\`、`:`、隐藏名、根外路径）、`_load_lines(name)`（只读本会话标定）。
- 缓存由“按 name”改为 `{name: {signature, data}}`：GPS/perception/cone 用 `(mtime,size)`，标定/timeline 额外带 SHA256 前缀，创建/修改/删除都会失效；不哈希录像。

**验证**（`test_adas_api.py`，21 项）：

- 两个临时会话 A/B 各自 GPS 正确（10.0 vs 20.0）；
- B 不继承 A 的标定；A 有会话标定，B 为 `default` 且 `lines=None`；
- 改写标定后**无需重启**即读到新值；
- 非法/越界/未知会话全部 `ValueError`。

**实际 HTTP**：`session=20261104_073801` 返回 `calibration='default'`、LDW `unknown/calibration_unavailable`、GPS 14.89（本会话值）；`session=../etc` → 400 `invalid session id`。

## 3. P1 时间对齐与持续越界

**问题**：允许最近车道记录 ±2.5 s；“前一秒”仍取最近记录，可能重复同一条记录；过去状态用当前速度。

**修改**：

- `decode()` 返回实际解码 PTS；响应增加 `requestedTime`、`timing.decodeDelta`、`lanesSource.{sourceTime,age,offsetMs}`。
- `lane_pair()`：当前记录必须来自“目标时刻之前”（允许 50 ms 时钟抖动，`LANE_CLOCK_TOLERANCE_S`），且 `age ≤ 2.5 s`；前一条必须**严格更早**、间隔 ≥0.3 s 且 ≤2.5 s，单独一条记录不能重复计数。
- 每条记录使用自己的 GPS（`speed_sample(times, values, sourceTime)`）；GPS 只取过去样本，缺失/过期/NaN/负值显式 `unavailable` 并记录原因。
- `crossedSustained` 仅在“当前 + 前一条独立记录都为 crossed”时为真；否则 `ldwSource.sustainedPrevious` 给出 `no_distinct_previous_record` 或来源时间/间隔。

**验证**：

- `lane_pair` 单测：两条记录可配对；单条记录无前一条；断档 5 s 不桥接；过期 3 s 拒绝；未来记录忽略；50 ms 抖动容忍。
- HTTP 实测 205.4 s：`left=near`、`sourceTime=205.378/age=0.0`、`sustainedPrevious={204.312, gap 1.066}`；同一帧连续请求 5 次 `crossedSustained` 均为 false。

## 4. P1 前端旧响应

**修改**（`adas.html`，未改服务端协议）：

- 每个请求带递增 `requestGen`，只有 `latestGen` 的响应能写入 `current`；回调校验 `data.session === 请求会话` 与 `Number.isFinite(data.time)`。
- 切会话/关闭 ADAS/拖动：`reset()` 递增代次、`AbortController.abort()`、清空图层与 `current`。
- 图层超过 `MAX_LAYER_AGE=3.0 s`（视频当前时间与响应 PTS 差值）即隐藏，不把旧框当当前帧。
- 状态栏显示“实际完成频率”（最近 10 次响应间隔）与“源龄”，不再把下拉值当实测 Hz。
- 网络/HTTP/JSON 错误显示“不可用”并清空图层。

**验证**：脚本通过 `node --check`（提取 `<script>`）；页面 200。**浏览器交互项（延迟 A、切 B、快速 seek、500/坏 JSON、断网）无法在本环境自动执行，已列入 HANDOFF 待人工验收。**

## 5. P1 锥桶失败 / 空结果 / 过期

**修改**：

- `_load_cones()` 保留**空记录**，不再把“有效空”当缺口。
- `_cone_state()` 返回 `coneStatus`：`valid_nonempty`、`valid_empty`、`history`、`history_empty`、`unavailable`，附 `coneSource.{kind,sourceTime,age}`；历史回放最多 2.5 s 且明确标注。
- 模型异常只在 30 s 内记一次 stderr，不静默吞掉；不再把历史框当实时结果。
- 原始车辆/录像分支不受锥桶异常影响（异常被限定在锥桶调用内）。

**验证**（单测 5 项）：有效空≠错误；模型失败且无历史 → `unavailable`；有历史 → `history` 并带源时间/年龄；历史为空 → `history_empty`。HTTP 实测：1000 s `valid_nonempty`（2 个）、205 s `valid_empty`。

## 6. 回归与接口变化

```powershell
tools/replay/.venv/Scripts/python.exe tools/replay/run_core_checks.py --output reports/20261112_reliability/final
```

结果：**225 项，224 通过，1 跳过**（历史录像缺失），其中新增 `adas` 组 21 项、`limits` 组 5 项全过。

接口 schema 变化（`/api/adas/frame`，向后兼容地新增字段）：

| 字段 | 含义 |
|---|---|
| `requestedTime` / `timing.decodedPts` / `timing.decodeDelta` | 请求时间、实际 PTS、差值 |
| `lanesSource.{status,sourceTime,age,offsetMs}` | 车道行来源与年龄 |
| `ldwSource.{lanes,sustainedPrevious}` | 持续越界所用两条记录 |
| `ldw[side].{sourceTime,age,crossedSustained}` | 每侧来源与持续标记 |
| `gps.{value,sourceTime,age,status}` | 所用 GPS 样本与状态 |
| `coneStatus` / `coneSource` / `coneError` | 锥桶有效/历史/不可用 |
| 400 `{"error": ...}` | 非法会话、越界时间、未知会话 |

兼容影响：`adas.html` 已同步；`shadow_ldw` CLI 默认行为不变；其它脚本未改调用方式。

## 已知限制

1. 浏览器交互验收需人工执行（见 HANDOFF）。
2. 真实素材中没有“连续两帧 crossed”的事件，红色“车道偏离提示”只做了逻辑与单测，未在真实行驶中端到端触发。
3. 锥桶历史回放仅在模型失败时启用，阈值 0.5 未重调；旧红灯误报固定样本仍通过（`test_nov6_fixed_samples`）。
4. 50 ms 车道时钟容差是工程折中，不是因果放宽：超出容差的未来记录仍被拒绝。
5. 服务重启后 `/adas/` 页面需浏览器强刷，避免旧缓存。

## 下一步（第 7 节）

### 7.1 已起步：限速两层输出

新增 `tools/replay/speed_limit_evidence.py`：给定窗口内的 OCR 命中，输出

- `recognizedValue`：按牌面宽度加权的识别值；
- `candidates`：所有读数及票数、来源时间（120 与 20 同时保留）；
- `applicableLimit`：**固定为 None**，`applicability='unknown'`，`reason='lane_assignment_unverified'`。

固定测试 `test_speed_limit_evidence.py`（5 项）覆盖 1098 s 的 120/20 反例、单候选、等权冲突、空窗口、窗口外忽略；不能因为票数最多就当作本车有效限速。

### 待办

1. 把 120→20 的真实轨迹读数与裁剪保存为固定样本（当前用合成 fixture 固化规则）；
2. 多牌并排/主辅路/连续递减限速场景，输出候选而不是自动选值；
3. 锥桶/车道/车辆场景化评估；FCW 继续独立验证；
4. 手机影子版性能基线（需设备，列入 HANDOFF）。
