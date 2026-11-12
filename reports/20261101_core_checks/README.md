# 固定软件回归入口

运行：

```powershell
.\tools\replay\.venv\Scripts\python.exe tools/replay/run_core_checks.py --output reports/core-checks
```

可用`--group vehicles`等只运行指定组（可重复），`--strict-skips`将跳过也视为非通过。失败、导入错误、空测试组返回非零；各组详细日志、跳过原因、Python源码SHA256保存于输出目录。

2026-11-01运行：车辆18、道路32、灯牌29、质量13项通过；HTTP组5项中4通过、1跳过（旧20261012_074045素材不存在）。合计96通过、1跳过、0失败。summary.json为passed_with_skips，未把缺素材测试当通过。

该入口选择19个测试模块，并非仓库全部测试。含模拟模型输出和合成图形，不重新运行真实模型精度评估；也不包含浏览器截图、Android构建、真机录制、散热或行车验收。它用于检查已实现的软件约定，不能代替这些验证。

下一项：检查跨轮服务进程存续与启动方式，解决用户偶尔无法打开回放的问题；暂不为等待新道路素材重复调门槛。
