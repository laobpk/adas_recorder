# 构建环境补齐与手机车道日志真机验证（2026-11-04）

## 构建环境是什么、缺了什么

Android 构建需要三样东西，其中只有第一样在项目目录里：

| 组件 | 用途 | 原来状态 |
|---|---|---|
| Gradle wrapper（`gradlew.bat` + `gradle-8.9-bin` 缓存） | 构建入口 | 在，已有缓存 |
| **JDK 17** | 编译 Java/Kotlin | **缺失**（`JAVA_HOME` 指向的 `%LOCALAPPDATA%\ADAS-DevTools` 已不存在） |
| **Android SDK**：platform 35、build-tools 35、platform-tools | 编译与打包 APK | SDK 目录只剩 `platform-tools` |

原始项目目录 `C:\Users\17998\Documents\ChatGPT\New project 2` 里的项目文件是完整的；缺的不是项目文件，而是装在用户目录、不属于仓库的工具链。所以换机器/换目录后必须重装。

## 本轮安装

- JDK：Microsoft OpenJDK 17.0.13 → `C:\Users\17998\ADAS-DevTools\jdk-17.0.13+11`
- Android SDK：`cmdline-tools` + `platforms;android-35` + `build-tools;35.0.0`，装在 `%LOCALAPPDATA%\Android`
- 注意：GitHub 直连被阻断（Adoptium 下载 0 字节），改用 Microsoft 与 Google 的 CDN；curl 需 `--ssl-no-revoke`，否则吊销检查离线会直接失败。

构建：`gradlew :app:assembleDebug` **成功（24 秒）**，产物 79,838,817 字节，SHA256 `BDBCC0ED8B10C48088B4C18516FD06002C70D6356EFD7A9AEF9124960A43562C`。

## 真机验证

- 设备 R5CX50KPHGM（外屏 748×720，display id 1；`input tap` 必须加 `-d 1`，否则点到主屏）。
- 安装、启动、录制流程通过：START 会弹出"确认本次录制配置"，确认后开始；本次测试会话 `20261104_233828`，14 条分析，`STOPPED` 正常收尾。
- `perception-config.json` 已出现 `laneLog` 字段；每条分析记录都有 `laneRows` 键。
- **但 `laneRows` 全为空数组**：这次是室内桌面测试，画面里没有车道线，符合预期，不能据此认为字段无效。

## 待确认

需要一段**室外**（有车道线）的短视频，确认 `laneRows` 出现非空连续段、记录体积增量（当前约 562 B/条，室内空数组时）以及是否影响 1 秒档耗时。下次正常通勤录一段即可，不需要专门安排。

## 证据

- 会话：工作区 `20261104_233828/`（室内工具测试，不是通勤数据）
- 构建日志：`adas-recorder/build-lane.log`
