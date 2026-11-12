# 施工锥桶回放夹具（真实片段＋真实模型输出）

> 第二、第三场景夹具：`fixture_toll_2872`（收费站两枚真实锥桶，2/2/2/1/0）与 `fixture_maintenance_1942`（养护车旁锥桶，0/1/1/0/0），均由现有 11-04 素材构建，见 `../20261104_cone_mining/README.md`。

2026-11-04。上一轮遗留问题是：真实服务只验证了视频读取与状态链路，室内素材几乎全浅色且无候选，不能证明道路上的框位置。本轮不再补做合成 DOM 检查，而是用真实施工片段和真实推理结果建立固定样本，让回放面板实际取帧、实际叠框。

夹具不是手机录像，也不是一次新路测：片段由20261103_073507的36:36.5–36:52.5秒转码而来，锥桶日志由实验模型对这段真实解码帧推理得到，时间戳是为了让回放链路工作而合成的。所有来源、哈希和限制写在 `manifest.json` 与 `session.json` 中。

## 夹具内容

`fixture_construction_2204/`

| 文件 | 内容 |
|---|---|
| camera.mp4 | 240帧、15.93秒、1280×720、H.264，来自真实录像同一时段，未加框 |
| camera_timestamps.csv | 逐帧真实解码时间戳，换算为单调纳秒；不是手机原始CSV |
| cone-candidates.jsonl | 5次采样（源时间1.0/4.2/7.4/10.6/13.8秒），共23个候选框；由 coneslayer-simplified.onnx 阈值0.54 对夹具帧实际推理 |
| session.json / perception-config.json | 人工会话外壳，coneExperiment=true，标注 testFixture |
| manifest.json | 源会话、源视频SHA-256、模型SHA-256、阈值、采样步长、局限 |

生成入口 `tools/replay/build_cone_replay_fixture.py`：转码保留源帧PTS（不以固定帧率重排），再用生成片段的解码帧做推理，因此日志里的框与浏览器显示的是同一帧。接收时间按源时间+150 ms 合成，完成时间再加真实推理耗时，满足日志契约的3秒最小间隔与单调顺序。

## 浏览器验收通过

隔离服务以夹具目录为根，真实 `/api/sessions/fixture_construction_2204` 返回200，`coneQuality.status=sampled`、5条有效、0错误、0无效。无头 Edge 逐条执行：

- 面板挂在质量摘要之后，标题“手机锥桶实验”，摘要“已记录实验样本 · 有效采样 5 · 错误 0 · 无效 0”。
- 视频真实解码为1280×720、时长约16秒；每个采样点先回退清空，再点击检查，画布内部分辨率1280×720。
- 5次共23条框全部按预期位置画出橙色边框：在每个框左边缘附近取样，23/23命中描边颜色，说明绘制坐标与日志坐标一致，不是只画了画布。
- 采样过期窗口（4.283秒，上一条已超过3秒、下一条尚未完成）按钮禁用并显示“此时没有未过期的已完成锥桶采样”；首个采样完成前同样禁用。
- 切换会话后勾选与截图都清空，页面无脚本错误。

截图 `checks/canvas-0..4.png` 为面板实际输出，可直接看到近处锥桶被框住，远处锥桶为小框。

## 像素一致性

`checks/fixture-pixels.json`（`tools/replay/verify_cone_fixture.py`）：

- 画布截图与同一源时间解码帧（缩放到截图尺寸）平均绝对差≤3.03/255，差异集中在描边和标签，说明取帧时间正确。
- 23个框中22个覆盖的锥桶色像素显著高于画面背景（背景约7%–9%，框内约17%–40%，判定线取2倍背景且不低于12%）。
- 唯一例外是4.2秒得分为0.82的大框（17020像素，框内锥桶色仅0.0116）：它横跨右侧货车深色篷布与隔离锥之间，大部分不是锥体。这与既有“车辆边缘/深色设施误报”记录一致，本轮按原样保留，不调阈值掩盖。

## 局限

- 这是回放链路验收，不是手机实时性能、连续误报率、召回率或准确率；次数和框数是完整性与位置一致性统计。
- 会话外壳、采样间隔与接收/完成时间均为合成，不能当手机日志或时序证据。
- 单一施工场景、单一模型阈值；没有人工真值，不报告漏检。
- 只覆盖橙色锥桶类别，空结果仍不代表没有障碍物。

## 复现

```powershell
# 重建夹具（会重新推理，约数秒）
adas-recorder\tools\replay\.venv\Scripts\python.exe adas-recorder\tools\replay\build_cone_replay_fixture.py --session ..\20261103_073507 --start 2196.5 --end 2212.5 --out adas-recorder\reports\20261104_cone_replay_fixture\fixture_construction_2204

# 隔离服务；8766可能被上次测试进程占用，这里用8767
adas-recorder\tools\replay\.venv\Scripts\python.exe adas-recorder\tools\replay\server.py --root adas-recorder\reports\20261104_cone_replay_fixture --port 8767

# 浏览器验收（Playwright 需要 Node 20；本机用 codex-runtime 自带 node）
node adas-recorder\reports\20261104_cone_replay_fixture\check-fixture.cjs

# 像素一致性
adas-recorder\tools\replay\.venv\Scripts\python.exe adas-recorder\tools\replay\verify_cone_fixture.py adas-recorder\reports\20261104_cone_replay_fixture\fixture_construction_2204 --checks adas-recorder\reports\20261104_cone_replay_fixture\checks
```

## 下一步

1. 用另一段未参与调参的施工/锥桶路段做同样夹具，作为独立样本；本段只算开发样本。
2. 手机端长通勤开启锥桶实验，保留连续误报与车辆管线负载证据；仍不因单段通过升为默认。
3. 该夹具固定为回放面板回归用例：改动面板或日志契约后重跑浏览器与像素两个检查。
