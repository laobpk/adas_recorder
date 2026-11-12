# 锥桶输入处理对照

新增ConeInputConverter：纯Java半像素双线性RGB缩放、416方形letterbox、114补边、RGB/255 NCHW，复用张量；当前尚未接入实时相机。

五组验证：真实道路1280×720、降采样640×360、旋转竖幅、随机641×359及7×3小图。与OpenCV补边完全相同，所有通道像素差最大1级；不是逐位一致。复用同一实例切换为1×1纯红输入验证没有残留。

同一真实施工帧，分别使用1280和640源画面输入推理：Java输入与原OpenCV输入均得到4框；按水平中心排序配对，最大归一化坐标差0.0002223/0.0002614，最大置信度差0.00233/0.00378。当前样本变化小，但不能推广为所有场景等价；接近0.54阈值目标可能发生跨阈值变化。未调阈值，也未宣称提升准确率。

证据comparison.json与inference-comparison.json；脚本tools/check_cone_input.py及tools/check_cone_input_inference.py。编译Java辅助工具需包含ConeInputConverter和tools/ConeInputCheck.java。

下一步：真机执行RGB输入处理＋推理＋解码，再接默认关闭的低频实验数据通道；明确缺模型/异常时不影响录像与原车辆分析。当前手机APK未在本轮更新，仍为上一轮解码准备版。

## 真机RGB链路验证完成

1280×720与640×360两个真实RGB输入均在ZFlip5执行缩放、补边、推理、NMS。Java生成张量与桌面同算法逐位一致，均输出4框且与桌面同输入推理最大差低于1e-5，instrumentation PASS。原始记录device-rgb-result.json。此处与桌面Java算法比较，不撤销前述相对OpenCV最多1级像素差异。两次单样本耗时不是持续性能基准。

已构建并安装包含输入处理类的APK，实时锥桶入口尚未接入；下一步接默认关闭的低频实验日志通道，并验证失败隔离和录像连续性。
