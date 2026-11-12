# 2026-10-20 YOLOX输入颜色对照与夜间序列

依用户要求，仅使用Oct16两段原视频及原有12张标注。Oct20录像留给用户观察远焦，不进入本轮识别实验。

## 结果

同一YOLOX-S模型、相同0.35检测门槛/0.45补充框门槛、相同裁剪区域，仅改变输入通道顺序。
RGB全图12帧逐框结果全部精确复现原基线，RGB融合评分也一致，作为适配器回归检查。

| 方法 | TP正确匹配 | FP未匹配预测 | FN漏检 | 精确率 | 召回率 |
| --- | ---: | ---: | ---: | ---: | ---: |
| 原RGB全图 | 32 | 10 | 26 | 76.2% | 55.2% |
| BGR全图 | 35 | 13 | 23 | 72.9% | 60.3% |
| 原RGB全图+局部补充 | 42 | 18 | 16 | 70.0% | 72.4% |
| BGR全图+局部补充 | 43 | 18 | 15 | 70.5% | 74.1% |

融合分项：白天从32/15/3变为31/14/4；夜间从10/3/13变为12/4/11。
night-03此前无正确匹配，现在检出卡车；night-05四个人工车辆框均成功匹配；其他夜间帧仍有漏检和偏差。
这是开发集上的轻微改善，同时有日间退步，未更换正式回放默认识别管线。

## 颜色与模型来源

现有模型来自固定版本OpenCV Zoo，其示例显式把BGR转为RGB。YOLOX官方当前ONNX示例读取BGR并传入不交换通道的预处理。
两种示例存在差异，因此单独做通道对照，不将此次结果宣称为已证实的原管线错误。

- [OpenCV固定版本示例](https://github.com/opencv/opencv_zoo/blob/47534e27c9851bb1128ccc0102f1145e27f23f98/models/object_detection_yolox/demo.py)
- [YOLOX ONNX官方示例](https://github.com/Megvii-BaseDetection/YOLOX/blob/main/demo/ONNXRuntime/onnx_inference.py)
- [YOLOX预处理](https://github.com/Megvii-BaseDetection/YOLOX/blob/main/yolox/data/data_augment.py)

尝试下载[官方YOLOX-M](https://github.com/Megvii-BaseDetection/YOLOX/releases/tag/0.1.1rc0)，预期101259744字节；网络中断/低速，未得到完整模型。
两次部分下载已移到本目录incomplete_downloads/并改为.partial，不放在可加载模型路径中。较大模型尚未评估，不能把BGR结果称为模型升级收益。
../20261020_detector_models/为下载未完时的中止实验目录，缺少完整scores.json；正式S模型颜色结果以本目录为准。

## 验证与耗时

- 同一12张图，输入图SHA-256、源视频签名已核对，标注快照与模型哈希保存在scores.json。
- 12张图的全图+裁剪共24次目标推理：RGB约1.66秒，BGR约1.59秒。均为CPU4线程，不含初始化、不含车道推理，不推断手机实时性能。
- 用原视频完整重跑夜间750–780秒的150个采样帧（5fps），全图11.69秒、裁剪11.23秒，包含视频读取/解码。完整候选在../20261020_bgr_night_sequence/。
- 该完整序列中的6张标注帧重新评分，与单图测试一致：夜间12/4/11。
- 150帧仅有6张人工真值，其他帧尚未逐帧标注；不能据此声称解决同车跟踪、身份切换或连续漏检。

## 查看产物

[night-03卡车对照](night-03-compare.jpg)、[night-05车辆对照](night-05-compare.jpg)：左侧原RGB候选，右侧BGR候选。绿框人工真值、蓝框成功匹配、红框未匹配预测。
scores.json保存逐帧/日夜分项、模型哈希、12帧精确复现结果与耗时；JSON候选文件只含明确标记的标注帧。
实验入口tools/replay/experiment_detector_models.py，当前完整模型可用--sizes s；完整夜间序列入口experiment_bgr_sequence.py。

下一步优先在其他Oct16清楚时段建立独立验证样本，再判断是否采用BGR候选；较大检测器对照待完整官方权重可取得后继续。
