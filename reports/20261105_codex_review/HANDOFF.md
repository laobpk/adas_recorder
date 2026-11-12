# 2026-11-05 Codex审查与交接

## 接手结论

采用新工作区 C:/Users/17998/Documents/deepseek-harness/adasrecorder，代码位于其 adas-recorder 子目录。旧 ChatGPT/New project 2 副本保持不动。DeepSeek新增的通勤审计、多数据集标注、锥桶独立场景及手机车道日志有实际代码和证据，值得延续。不是全项目安全/精度认证，也没有把探索脚本或样本内拟合升级为生产算法。

## 审查范围与发现

用旧副本对比 app/src 和 tools/replay 源文件，重点检查修改的PhonePerception、server、annotations及新增lane_check、phone_adas_presence、评估测试和交接材料。没有可用Git提交历史（根仓库无提交、项目未跟踪），不能可靠归属每行改动作者；依据文件对比而非假定全为DeepSeek独立更改。

1. 已修复：lane_check.asset原先直接拼接用户图片编号。Windows反斜杠及盘符可能绕过URL按斜杠分段；且可请求不属于数据集的PNG。现拒绝分隔符/盘符，要求样本白名单，resolve后验证位于图片目录内。
2. 已修复：手画边界坐标原使用isinstance(int,float)，会把true/false接受为数字；现严格数值类型。增加对应回归。
3. 已修复：固定回归缺少已实现的test_cone_quality，现纳入recording_quality组。
4. 文档纠正：两段贴线录像不能在无额外假设/测量验证下保证解出米制尺度。不要求日常驾驶刻意贴线；几何标定另行验证，不阻塞软件。用户已明确只处理软件，供电不作为本次前置条件。
5. 保留限制：98.5%是30帧开发样本的宽松存在性匹配，代码还允许底部点落框/IoU较低匹配，不等同完整检测精度、距离或驾驶安全。73.7%及宽度拟合也不是独立验收。未重新审定全部人工真值。
6. 手机laneRows提取仍挤在单行中，缺独立非空分割输入验证，室内空数组不足以证明坐标正确。建议下一步抽成纯Java解码器，用已知掩码验证行位置、段端点、最右边界、空行及非有限值；再验证PC读取。暂不把其解释为本车道。

## 验证证据

- 修改前固定回归116项运行，115通过、1跳过；具体跳过原因见checks/summary.json，未掩盖跳过。
- 修复后annotation 18 + recording_quality 19，共37项通过；含两项新增边界检查及5项锥桶检查。见post-fix/summary.json。
- 新工作区Gradle :app:assembleDebug :app:lintDebug 成功（31秒）；JDK显式使用 C:/Users/17998/ADAS-DevTools/jdk-17.0.13+11，SDK使用local.properties。未在本轮安装APK、操作手机录制或重新做道路验收。
- 本轮未切换或重启8765服务：它可能仍属于旧工作区，不能把当前网页当新源码的运行证明。下次应先核实监听进程命令行，再停已确认的旧服务并用新数据根启动。

## 本轮变更

lane_check.py（路径/数据集/坐标校验）、test_lane_check.py（两项回归）、run_core_checks.py（锥桶解析入固定回归）、HANDOVER.md（新交接入口与尺度承诺更正）、PROJECT_STATUS.md（接手进展）、本目录审查记录。源码哈希见changes.json。没有删除录像、改人工标注、替换模型或提交整个含视频的工作区。

## 后续顺序

1. 抽离并验证手机laneRows解码，补PC严格解析，优先复用已有真实输入，避免等待新路测。
2. 核实并迁移回放服务至新工作区，验证真实接口/非空车道回放。
3. 用现有独立场景继续评估候选，保留误报与低置信度的驾驶相关性说明。
4. 独立路测、长期负载与几何标定仍待完成；测试全绿不能替代这些证据。
