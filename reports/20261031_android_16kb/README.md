# Android 16KB兼容性修复 · 2026-10-31

用户截图显示ONNX Runtime 1.20.0原生库ELF LOAD对齐不符合16KB；两个应用共用该依赖。不是用户操作错误，debug模式只是让系统明确显示兼容警告，不应靠关闭警告或仅换release包掩盖。

app与benchmark同时固定升级onnxruntime-android 1.23.2；AGP已有8.7.3，无需改动。检查两个APK内全部so：所有PT_LOAD p_align均16384；SDK zipalign -c -P 16 -v 4均通过。记录elf-check.json。基准应用manifest曾写入非UTF-8文字，现统一UTF-8，名称为ADAS 性能测试。

两包已覆盖安装，未卸载、未删除录制数据。真机报告runtime=1.23.2，固定三帧全输出回归：车辆13/4/4框坐标一致，所有车道/道路有效区域二值像素零差异。四方向绘制/过期测试通过。重新启动ADAS Recorder并读取UI层级，未发现兼容弹窗。尚未逐一目视确认基准应用启动画面。

手机getconf PAGE_SIZE=4096，故这是4KB真机回归及16KB静态兼容检查，不冒充16KB系统全流程实测。旧性能耗时属于1.20.0，升级后的长期性能尚需重测；400ms录像问题不因库升级自动结案。

资料：https://developer.android.com/guide/practices/page-sizes 、 https://github.com/microsoft/onnxruntime/issues/26228 。安装包在releases/20261031，旧目录下1.20.0历史APK不可作为本次修复包。
