# 本地 Git 存档说明

这是 ADAS 记录器项目的本地 git 存档（2026-11-12 建立）。

## 存档范围

已纳入：

- 源码：`app/`（Android）、`tools/replay/`（Python 回放/感知/LDW/FCW/HUD/限速）、`tools/` 下其它脚本；
- 文档与结果：`reports/**/README.md`、`*.json`、`*.html`、`PROJECT_STATUS.md`、各模块 README；
- 标定：`calibration/`；
- 测试：`tools/replay/test_*.py`、`run_core_checks.py`；
- 构建配置：Gradle 脚本（不含构建产物）。

未纳入（体积大，保留在工作目录）：

| 内容 | 原因 | 如何恢复 |
|---|---|---|
| `*.onnx` 模型 | 合计约 300 MB | 按 `tools/replay/models/manifest.json` 下载/放置 |
| 会话录像 `20*/camera.mp4` | 每段约 1–3 GB | 在数据根目录保留，不入库 |
| `reports/**/*.png/jpg` | 约 800 MB 证据图 | 由 `build_*.py` 重新生成 |
| `*.jsonl` 逐帧日志 | 体积大 | 由手机/工具重新生成 |
| `.venv*`、`node_modules`、`app/build` | 可重建 | `pip install -r tools/replay/requirements*.txt`、`gradlew assembleDebug` |
| `releases/**/*.apk` | 可重建 | `gradlew assembleDebug` |

## 常用命令

```powershell
cd C:\Users\17998\Documents\deepseek-harness\adasrecorder\adas-recorder
git status
git log --oneline
git diff
```

## 注意

- 存档在 `adas-recorder/` 项目目录内；录像数据在上一级（数据根），刻意不入库。
- 如需把模型也纳入，可移除 `.gitignore` 里的 `*.onnx` 后提交（仓库会增大约 300 MB）。
