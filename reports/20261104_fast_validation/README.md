# 高频与输入一致性验证

2026-11-04。恢复上一轮测试时终端句柄42523已不存在，未重新启动同一测试；从手机拉取phone-smoke-true-1793716146436实际产物并检查。

60秒500ms配置/无预览：106条有效分析，0错误，实际完成频率1.750Hz；管线中位531.31ms，预处理52.71ms。MP4完整解码785帧、PTS跨度59.323秒、最大间隔399.93ms。相较15秒结果有连续性退化，不能升500ms为默认，也不能仅凭一次结果证明频率是唯一原因。原测试终端最终状态遗失，报告仅基于实际文件，不能补写instrumentation PASS。

输入一致性：新增5秒1秒档无预览dumpInput真机测试通过，保存原始YUV平面及RGB PNG。按照修改前相同BT601 limited浮点公式、原rowStride/pixelStride重建RGB，230400像素/691200通道值全部一致，最大差0。证明该真实输入样本像素未变，不代表所有stride/机型已覆盖。

当前设备实际偏好1000ms、renderPreview=false，观察开。最新真实会话IDLE，未修改用户会话。接着运行60秒1000ms/无预览对照，用于进一步区分高频负载影响；等待实际产物再作结论。

## 1秒档60秒对照完成

{"records": 58, "pipelineMedian": 534.7039580000001, "preprocessMedian": 256.9711715, "frames": 896, "span": 59.713055555555556, "maxGap": 0.1333111111111111, "gapsOver200ms": 0}

instrumentation通过，正常停止及配置恢复。与500ms测试日期/环境不是完全一致的受控AB；不能将差异全部归于采样间隔。

## 前处理分阶段与复用优化

新增输入准备、颜色转换、显示准备、当前线程CPU时间四项计时。
优化前15秒：前处理55.25ms（准备12.74、颜色42.44、显示0.053），线程CPU52.07ms，整次337.67ms。
实现YuvInputConverter：单推理线程复用4.9MB浮点输入和YUV数组，批量读平面，RGB归一化查表，保持BT601公式、letterbox、阈值及模型不变。六种确定性随机布局（色度pixelStride=1/2、行填充、末行无尾部填充、非零buffer position）所有RGB像素及完整tensor位级一致；重复调用及无预览路径通过。测试入口tools/YuvInputConverterCheck.java。
优化后1秒档60秒：58条无错误，前处理40.70ms（准备0.509、颜色40.14），线程CPU39.82ms，整次329.94ms；视频896帧，最大133.31ms，无>200ms间隔。instrumentation通过，build/lint通过，已安装手机。
这是顺序短测，不能承诺通勤持续收益，也未证明旧夜间224–320ms前处理波动根因；1秒仍为默认。原始日志与完整MP4位于timing-baseline/和optimized-one-second/，timing-summary.json可由tools/summarize_phone_smoke.py重算。

## 优化后500ms持续短测

60秒113条分析、0错误，完成频率1.858Hz；前处理33.04ms、推理及解码453.24ms、管线485.68ms。视频837帧、最大266.62ms，仍有2处>200ms间隔。instrumentation通过，但录像连续性不能据此验收。配置已回读恢复1000ms/renderPreview=false/enabled=true。继续保留500ms实验档，不默认升频。

## 输出选择与最后交付

单固定输入、同一ORT会话交替比较全部输出/仅det_out，3组预热、15组配对：288.15/287.36ms中位，检测张量所有值最大差0。收益不明显，不修改正式输出策略。完整数据output-selection.json。

优化后真实相机5秒开启显示路径通过，230400像素与原公式重建RGB完全一致（optimized-input/pixel-check.json）。这与六种合成布局张量检查互补，不宣称覆盖所有机型。

APK已安装并保存releases/20261104/ADASRecorder-headless-preprocess-debug.apk，SHA256 4426c48f4aa7378aab359bc3c2088d79789888dc0ccb0f69e25730371fb00d5a。测试后再次回读：enabled=true、intervalMs=1000、renderPreview=false、dumpInput=false。

后续优先比较不同推理线程数的完整录像负载；不以纯模型基准或完成Hz代替视频连续性验收。旧夜间前处理波动仍记录为未解决，下一次真实通勤新日志可直接定位时间花在何处。

## 推理线程数实验

新增ThreadCountBenchmark；同一固定输入，依次4/2/1/1/2/4线程，每块独立会话，3次预热＋8次计时，任一时刻只驻留一个模型，降低并存线程池干扰。1/2/4线程推理中位1092.95/575.80/336.66ms；原始检测张量相对第一份参考最大绝对差0.00048828125，不声称位级一致或全数据集等价。

减少线程显著变慢，本轮不进入低线程数录像测试，也不修改正式4线程配置。此为固定输入基准而非录像端到端成绩。原始记录thread-count.json，测试组件构建安装和运行完成，正式APK未变。
