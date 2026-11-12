# 当前及历史采样时间接口

2026-10-26。完成`tools/replay/causal_frames.py:CausalFrames`，供后续离线关注目标/事件模块选择输入，未改变浏览器最近帧叠框方式，尚未连接实时设备或驾驶事件。

## 规则

- 必须传入会话和源签名；与分析结果不一致时返回unknown，不泄漏另一会话的框。
- 仅选择`sourceTime <= queryTime`的最新采样，不插值，不允许容差提前使用未来帧。
- 分析覆盖区间采用左闭右开；严格递增时间戳，重复、乱序、非有限值和越界记录拒绝。
- 最大年龄必须由调用者显式指定；恰好到期即unknown。真实片段验证使用0.3秒，仅是原型策略，不是安全阈值。
- 最近采样缺objects或lanes时unknown，不回退到更早的完整采样；完整空列表表示该次输出为空，不等于道路安全。
- 查询不累积状态，倒放/跳转不会带入后来见到的目标；输出深拷贝，调用者修改不会污染源结果。
- 返回status、reason、queryTime、sourceTime、ageSeconds和parentRunId，未知时frame为null。

这里解决的是**离线采集时间的前视问题**。尚未检查实时推理何时完成；未来接实时系统还需availableAt/完成时间约束。当前sourceSignature依赖原有视频大小/mtime和元数据哈希，不能代替内容SHA256，DATA-02仍保留。

## 验证

10项新增单测覆盖未来帧、精确采样、到期边界、完整空输出、倒放、覆盖范围、会话/源变化、缺字段、非法输入和防修改；与共享推理及标牌时序共16项测试通过。

真实20261022_073907综合结果使用341个查询点，包含10ms网格、13个真实采样时刻与边界外位置；选中的结果逐字段等于源帧，未来帧选择0次。再反向查询341次，结果完全相同。来源JSON哈希及逐点选择元数据见[verification.json](verification.json)。这证明选择规则，不证明感知准确率。

复现（adas-recorder目录，输出不得存在）：
```powershell
tools/replay/.venv/Scripts/python.exe tools/replay/verify_causal_scene.py reports/20261026_causal_frames/verification-repeat.json
```

## 下一步

将该接口用于前方关注目标的旁路分析。复用已有框底道路重叠数据，保留全部检测对象，单独附加关注证据；车道丢失、道路mask缺失或遮挡时保持未知，不通过删除目标制造“更稳定”的显示。暂不输出米制距离、碰撞判定或避让指令。
