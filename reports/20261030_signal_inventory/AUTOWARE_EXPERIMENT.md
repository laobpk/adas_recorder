# 专用灯色模型离线试跑 · 2026-10-30

采用AutowareFoundation/traffic_light_classifier固定修订527c4905afd8f1bfcc03253529a105f7fa5a6d36，MobileNetV2 batch1 ONNX，本地CPU运行。模型卡Apache-2.0；来源及SHA256保存在tools/replay/models/autoware-signal-experiment/source.json。官方模型卡：https://huggingface.co/AutowareFoundation/traffic_light_classifier 。预处理参考已保存，RGB归一化、右/下黑边224尺寸检查通过。

26个开发候选：4个侧面灯候选均unknown，#40正面绿灯green，#41红色候选red；16个标牌/显示牌仍有6个被赋予灯色，其中存在高分错误。不是独立真值准确率，不具备灯体身份/朝向确认。模型没有正面/侧面标签，不把unknown解释为侧面。

结果autoware_classifier.json与autoware_review.html。保留原始11类分数，不提升默认，不输出有效通行状态。下一项使用专用灯体检测与分类组合，并在10.23两个会话扩样；已确认视频可读取、保留会话清单reserved_sessions.json，尚未确认含灯画面。
