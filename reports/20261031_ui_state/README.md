# 2026-10-31 测试清理与分析状态提示

检查设备发现录制IDLE，但诊断dumpInput=true仍残留。原因风险：phoneRegression在try内调用Instrumentation.finish后才依赖finally清理，不能保证进程结束前清理完成。修复为先完成finally再finish；诊断导出还增加单次消费及应用启动清理。普通录制不应持续导出原始YUV。

短时真机inputCheck录制正常停止，生成5条有效分析记录、0错误。测试后从设备读取dumpInput=false，分析enabled=true按测试前值恢复，没有擅自关闭用户当前设置。界面闲置时明确“当前未录制；分析设置：开启，下次录像生效”，录制期间分析开关禁用，方向设置仍仅影响显示。

已通过构建与lint，覆盖安装，UI层级确认状态文字出现。当前读取的是1080宽主屏窗口，不是748外屏验证，不宣称物理外屏/翻盖完成。本轮因发现诊断设置泄漏，优先修复并验证清理，没有追加新版120秒息屏测试。ORT1.23.2长期表现仍待复测，散热暂缓，400ms断档仍未结案。

测试数据本目录phone-smoke-true-1793406977934；安装包releases/20261031/ADASRecorder-phone-preview-experimental.apk已更新。下一项物理外屏实际布局与折叠恢复验证，可先不增加热负载。
