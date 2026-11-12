# Android锥桶解码验证

2026-11-04。新增纯Java ConeDecoder：固定10647×6输出，0.54分数门槛、0.5 NMS，恢复letterbox并输出归一化原图坐标。不会将候选当作通行判断。当前未接入实时相机流程。

电脑交叉验证：真实输入4框；随机宽/高/方形画幅104/104/139框；边界与重复框1框；空输出0框。与原OpenCV解码数量一致，最大坐标/分数差小于1.3e-7；NaN及错误形状明确拒绝。证据cross-language.json，复现tools/check_cone_decoder.py（先编译tools/ConeDecoderCheck.java及ConeDecoder）。

ZFlip5实际推理＋Java解码：固定真实施工帧预处理张量，输出4框，相对电脑最大差5.3644e-7，instrumentation PASS。证据device-result.json。此结果不包含实时相机YUV转换/缩放，也不是模型准确率验证；没有据此开启默认锥桶分析。

正式APK及测试组件构建、lint通过，安装完成。首次构建进程句柄已丢失，重新执行核验后Gradle报告成功且任务主要UP-TO-DATE。手机设置回读仍为1秒、显示关闭、分析开启。下一步实现并验证416输入前处理，再接可关闭的低频实验通道，保留现有车辆结果和候选范围说明。
