# 钉子 · Window Pin Overlay

在 Windows 窗口标题栏加一枚图钉。点一下置顶，再点一下取消。一次管理一个窗口，任务栏和系统托盘都不留图标。

[下载 v2.0.0（Windows 64 位）](https://github.com/shizhan-zt/window-pin-overlay/releases/download/v2.0.0/window-pin-overlay-v2.0.0.zip) · [版本说明](https://github.com/shizhan-zt/window-pin-overlay/releases/tag/v2.0.0) · [使用说明](使用说明.md)

![浅色和深色标题栏上的未置顶、悬停与置顶效果示意](钉子插件_优化版/标题栏预览.png)

## 使用方法

1. 如果旧版正在运行，先右键图钉，选择「退出钉子」。
2. 解压下载的 ZIP，双击 `钉子插件.exe`，切换到需要置顶的窗口。
3. 单击标题栏右侧的空心图钉。蓝色实心图钉表示已置顶。
4. 右键图钉可调整弹窗行为或退出。已置顶窗口最小化后，请先还原它。

## 第二版更新

- 图钉按标题栏明暗调整颜色，悬停时显示底色。拖动时跟随窗口移动，收不到移动通知时定时校准。
- 遇到阻止主窗口操作的弹窗时，默认暂停置顶，关闭弹窗后恢复。取消勾选「弹窗时暂停置顶」可让两者一起置顶。
- 支持单独置顶可识别的从属弹窗。独立进程弹窗、自绘界面和全屏应用的表现可能不同。

程序在本机运行，不联网。切换到新标题栏时，会读取图钉旁一个像素的颜色来选择深浅色，不保存屏幕图像。

## 运行环境

- Windows 10 或 Windows 11 64 位
- 发布版无需安装 Python，程序未签名，Windows 可能提示安全警告。

## 从源码构建

第二版源码在 [钉子插件_优化版](钉子插件_优化版/)。根目录的同名 `.pyw` 保留为旧版。安装 Python 和 PyInstaller 后，在项目根目录运行

```powershell
python -B "钉子插件_优化版/test_windows.py"
.\build.bat
```

测试在隔离的 Windows 桌面中运行。构建结果为 `dist\钉子插件.exe`。

## 许可证

本项目采用 [MIT License](LICENSE)。
