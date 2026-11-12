# 手机车辆后处理正确性对照 · 2026-10-31

修复：手机原先裁框后NMS，PC是原始模型坐标NMS后裁框。提取VehicleDecoder.java供实际Android链路复用，按原始框去重，再转换/裁剪，并拒绝非有限输出。阈值与OpenCV严格score过滤对齐。车道点显示ROI下边界从317改316（floor(360*0.88)）。

验证范围：用已有白天539.048711秒、夜间1800.065489秒、遮挡2125.460678秒的PC模型原始输出，分别交给同一Java解码器（桌面JVM）与PC Python/OpenCV解码。13/4/4个框，共21个，框数、顺序一致，归一化坐标最大差小于5e-7，主要为PC六位小数取整。输入输出记录decoder-validation.json与三份二进制原始输出。DecoderCheck.java可重复执行。额外edge.bin合成裁边反例验证保留两个原始低重叠框，旧裁边NMS会误合并。

不是Android完整推理对照：本次模型在PC执行，只验证共享Java后处理；未覆盖手机YUV色彩、全部分割掩码或不同硬件推理误差。相机BT601 limited颜色假设、时间域、画面方向仍待验证。车道手机为采样点而PC为轮廓，不能直接宣称图形完全相同。

assembleDebug、lintDebug通过；确认无录制服务后覆盖安装ZFlip5，更新releases/20261031/ADASRecorder-phone-preview-experimental.apk。未运行新录像，不改变热问题状态。下一步固定输入完整张量/掩码核对，随后验证真实YUV输入与外屏画面。
