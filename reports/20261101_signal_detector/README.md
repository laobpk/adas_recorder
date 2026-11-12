# 专用交通灯检测模型接入准备 · 2026-11-01

选定Autoware全画面YOLOX-s交通灯检测器，模型名yolox_s_car_ped_tl_detector_960_960_batch_1.onnx。区别于此前MobileNet灯色分类器，此模型定位交通灯/行人灯，不依赖先把每个目标裁好；适合继续评估当前漏检和误检。

来源模型卡：https://huggingface.co/AutowareFoundation/tensorrt_yolox 。该卡列明Apache-2.0、全画面模型及原始托管路径。训练细节和跨域效果未公开，不能推断中国夜间道路准确率。

Hugging Face直连及已有代理路径均被连接重置，改用模型卡列出的官方原始托管目录https://awf.ml.dev.web.auto/perception/models/tl_detector_yolox_s/v1/ 下载成功。模型35794200字节，标签50字节；每文件完整URL及SHA256存于../../tools/replay/models/autoware-detector-experiment/acquisition.json。尚未与HF固定提交文件做跨源哈希核验，不伪称已固定HF版本。

ONNX Runtime CPU成功加载，输入images [1,3,960,960]，输出output [1,18900,8]。标签BACKGROUND/traffic_light/pedestrian_traffic_light。4线程全零输入单次前向约225ms，输出有限值；这只是兼容性冒烟测试，不是热性能基准、手机性能或识别准确率。

下一项核对上游预处理（颜色顺序、缩放填充、数值范围）及YOLOX解码是否已包含在图中，然后固定参数跑同78帧，并加入路灯/数字/标牌负例。不复用通用COCO标签解码，也不把加载成功当作检测成功。手机端和默认检测均未修改。

## 78帧实验更新
核对并保存上游tensorrt_yolox_detector.cpp、preprocess.cu、解码C++与参数：BGR8、norm=1、右下114补边、8/16/32网格、exp尺寸、objectness×每类分数，使用上游阈值0.35/NMS0.7。CPU使用OpenCV双线性缩放，未验证与CUDA逐像素等价；NMS浮点实现未复刻上游整数截断，不作严格官方复现声明。78帧得到215框、49帧有候选，目视240秒有数字/发光物混入、480秒红灯未检出。不能以数量增长判断改进，不替换默认。
