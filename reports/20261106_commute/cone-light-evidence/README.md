# 交通灯与锥桶同帧对照

运行命令（代码根目录）：`tools/replay/.venv/Scripts/python.exe tools/replay/audit_nov6_cone_lights.py`。

74帧、158个手机候选，阈值0.35的YOLOX COCO交通灯框与所有候选均无重叠。包括红灯窗口32个候选。本轮未形成可用的类别冲突规则，不改变默认输出。无重叠不表示锥桶真实存在。分组为片段上下文，并非逐框人工真值。图像哈希与上一轮道路分割证据逐帧一致。
