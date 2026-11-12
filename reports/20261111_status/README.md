# 当前状态与“直接拿已有视频跑”的可行性（2026-11-11）

## 一句话结论

**可以**。现在一条命令就能把某段已有录像跑成 LDW 事件页（`/run-demo/<会话>/`）。前提是两件事：车道行数据的来源，以及该会话有没有做标定。没有标定也能跑，但结果会带跨日/跨道路偏差。

## 当前能跑什么

| 模块 | 状态 | 证据 | 缺口 |
|---|---|---|---|
| 手机采集 | 可用 | 11-06 全段 52,787 帧、0 错误、34.9°C、STOP 608ms | 15 行新版待实车验证 |
| 车道行 | 11-06 有手机日志；其余会话用 PC 车道头 | 15 行（0.50–0.92） | PC 1Hz 跑全段约 0.4s/帧 |
| 标定 | 11-06 左右两侧人工两点 + 全线段拟合 | 左偏差 27.7px、右 2.0px | 其余会话无标定文件 |
| LDW | 41 事件（左 19/右 22）、unknown 48.9% | 贴线时刻左 −4.0px、右 −34.2px | 弯道/无标线仍有误报 |
| 低速门控 | 15 km/h，GPS 只用过去样本 | 车库 0km/h、停车场 8.5km/h 均 unknown | GPS 缺失判 unknown |
| FCW/TTC | 不可用 | 1Hz 五个事件在 5/10Hz 下全部不复现 | 需更高更新率或米制距离 |
| 回放/页面 | 可用 | 8765 服务；`/ldw-state/`、`/commute-review/`、`/run-demo/` | — |
| 回归 | 188 项通过、1 跳过 | `run_core_checks.py` | — |

## 三种“直接跑”的情况

### A. 有手机 laneRows 的会话（目前只有 11-06）

```powershell
cd adas-recorder
tools\replay\.venv\Scripts\python.exe tools\replay\run_session.py --session 20261106_073531
```

秒级完成，输出 `reports/20261111_run_demo/<会话>/`：`events.json`、`frames.jsonl`、`index.html`。
打开 `http://127.0.0.1:8765/run-demo/20261106_073531/`。

实测：3,385 帧、41 个事件（左 19/右 22）、`calibrationSource=session`，与 `/ldw-state/` 一致。

### B. 没有 laneRows 的会话（其余 21 段）

用 PC 车道头按 1 Hz 重新生成行，再跑同一套状态机：

```powershell
tools\replay\.venv\Scripts\python.exe tools\replay\run_session.py --session 20261104_073801 --mode pc --start 600 --end 780
```

实测（11-04 高速 600–780s）：180 帧、10 个事件全部在右侧、标定用的是 default。这正是跨日偏差的体现（右侧偏内 10–25px），**不是**该段的真实压线。

全段耗时估算：1 小时录像约 3,600 帧 × 0.4 秒 ≈ 24 分钟（单线程 CPU）；建议先跑 2–5 分钟窗口。

### C. 想消除跨日偏差

先在 `/calibrate.html` 对该会话的贴线帧点左右各一次（或只点右线），写入 `calibration/sessions/<会话>.json`，再跑 A 或 B；`events.json` 里会显示 `calibrationSource=session`。

## 现在能“看”到什么、看不到什么

能看：

- LDW 每帧每侧的 clear/near/crossed/unknown、像素距离、不确定度、UNKNOWN 原因；
- 事件列表、持续时间、最近距离、贴线时刻对照；
- 事件帧原图（`/api/calibration/frame`）与视频定位。

看不到（或不可信）：

- 米制车距、TTC、ACC 闭环——没有米制标定，FCW 的 1Hz 结果已被 5/10Hz 对照否定；
- 弯道上的车道归属（固定直线边界 + 无方向盘角）；
- 夜间/雨天（没有样本）。

## 环境与入口

- 数据根：`C:\Users\17998\Documents\deepseek-harness\adasrecorder`，22 段会话；
- 服务：8765（`run_session` 生成的页面需要它提供视频与帧）；
- 关键工具：`run_session.py`（本次新增）、`shadow_ldw.py`、`calibrate.html`、`session_calibration.py`；
- 文档：`calibration/README.md`、`reports/20261108_ldw_state/`、`reports/20261108_latency/`、`reports/20261111_calibration_compare/`。

## 建议的下一步

1. 给 11-04 做一次两点标定，再跑同一窗口，对比 10 个右侧事件是否消失——这是验证“标定能消除跨日偏差”的最直接实验；
2. 下次正常通勤验证 15 行 APK（行数、体积、UNKNOWN 是否下降）；
3. 若要做米制/FCW，先做同路段贴线 + 轮距，再谈距离与 TTC。
