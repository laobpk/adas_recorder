# 关闭观察画面与提高频率：实现中

用户新要求：优先分析而非显示画面，评估提高手机分析频率。

已新增renderPreview持久选项（默认true保持已有行为），下次录像生效。关闭时不生成RGB显示像素数组、Bitmap、Canvas框和车道点，不发布ObservationFrame；保留YUV到模型输入、YOLOP计算、车辆解码、录像及perception.jsonl。dumpInput诊断仍可按需输出位图。配置和每条日志记录renderPreview，新增preprocessMs。

当前仍1/2/3秒采样，未提高默认频率，YOLOP模型仍计算车道输出，不能宣称关闭画面就减少所有分割计算。UI新增独立选项，录制期间禁用。assembleDebug与lintDebug通过，尚未安装新正式APK或进行真机关闭显示对照。

同时完成ZFlip5 USB固定输入配对测试：20对有效测量、5对预热，双模型均驻留内存、交替顺序测试YOLOP-only和YOLOP后顺序执行cone。前者中位291.124ms，后者349.885ms，锥桶阶段中位50.208ms。仅CPU推理，不含相机/预处理/解码绘制、不含长期热负载，因此不据此宣称2Hz稳定。原始证据../20261103_cone_phone/joint-result.json及joint-summary.json。

晚上会话20261103_211511完整解码完成：44分02秒会话，39612帧，2处>200ms间隔，2540条分析无错误，STOP约630ms。前10分钟分析中位约505ms，后续约625–632ms；实际负载明显高于纯推理短测，当前不能承诺2Hz，需先测关闭绘制的完整流水线。证据../20261103_evening/quality.json。

下一步：真机renderPreview开关对照、日志完整性和停止验证，再基于完整耗时分布开放更短分析间隔实验。默认锥桶尚未接入手机。

## 真机功能对照已完成

USB ZFlip5 IDLE后覆盖安装构建及测试组件成功。分析1秒，preview-on/off各15秒，均15条有效分析、MP4完整解码221帧、最大帧间隔133ms。测试在录制结束前断言显示开启发布ObservationFrame、关闭不发布，均通过；日志/config的renderPreview一致。原设置恢复。此为直接CameraRecorder短测，不是完整RecordingService长测。

on管线中位347.84ms（预处理68.43、推理解码278.42）；off中位397.68ms（预处理70.87、推理解码321.03）。先后短测没有证明关闭绘制更快，推理/调频波动占主导，不能报性能提升比例。不会用此结果强行保证2Hz。原始短会话和device-comparison.json保留。

当前正式APK已安装含显示开关版本，但仍保留设备原预览偏好与1秒分析间隔。下一步开放更短间隔实验时必须测实际完成频率、不过量排队及视频连续性，不只看配置数字。
