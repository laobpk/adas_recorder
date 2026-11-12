# ZFlip5锥桶模型隔离推理短测

2026-11-03，无线ADB 192.168.240.58:37641，SM-F7310。测试前Recorder状态IDLE。仅覆盖安装androidTest测试组件，未安装正式Recorder APK，未修改偏好、默认模型或录制文件。实验模型与输入单独放在files/cone-benchmark目录；没有接入实时感知。

Coneslayer 416输入、ORT Android CPU四线程，固定施工画面2204秒附近的RGB输入。PC生成相同RGB/255、114填充张量，手机端模型和输入SHA256与本地预期一致。测试不调用摄像头，临时部分唤醒锁结束释放。

5次预热+30次计时，纯session.run中位46.475ms，最大48.525ms，模型初始化53.714ms。排除摄像头采集、预处理、后处理和YOLOP并行竞争。短测不代表长期热状态、整条流水线、1秒调度或录像连续性。

单张输入最高分原始候选PC/手机分数差4.77e-7，最高分行最大差2.02e-5，通过预设1e-4分数/0.01坐标容差。只核对一个最高分行，不能声称完整输出等价或准确率已验收。expected.json、device-result.json、comparison.json为证据。

测试组件新增ConeBenchmark，仅显式coneBench=true参数执行。执行命令：adb -s DEVICE shell am instrument -w -e coneBench true com.example.adasrecorder.test/com.example.adasrecorder.GpsThreadRegression。

下一步：使用更多固定真实输入与现有YOLOP顺序/并行负载测试，测量新增开销与输出正确性，再决定实验开关方案。当前不要求用户重录或处理供电。
