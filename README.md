# 🌸 樱音 · 配乐管理器 (BGM & MV Manager)

> 构建by星汐&zejiew

一款采用 **白 + 浅粉** 简洁大方配色的 Python 桌面配乐与音乐视频管理工具，基于 `PySide6`（含 Chromium `QtWebEngine` 内核）、`yt-dlp` 与 `FFmpeg` 构建。

## 核心功能

- **内置 Chrome 音乐浏览器**：基于 Chromium (`QtWebEngineWidgets`) 打造的多标签页内置浏览器，预置 B站音乐、抖音、网易云音乐、QQ音乐、YouTube、爱给网配乐等快捷入口，支持聚合搜索配乐，并可 **一键将当前浏览页链接发送至内置 yt-dlp 下载器解析画质**。
- **BGM 与 MV 本地媒体库**：统一管理本地音频与视频，自动提取封面缩略图、时长、分辨率与码率，内置音频试听栏与 MV 视频预览窗。
- **内置 yt-dlp 视频下载器**：支持抖音、B站、YouTube、小红书等网站链接解析，自由选择下载画质（最佳画质 / 1080P / 720P / 480P 或解析后的精确画质流）、仅下载音频，支持读取浏览器 Cookies 与下载后自动提取音频入库。
- **一键视频转音频（无损 / 高音质）**：支持批量或单卡片一键转为 `MP3 320kbps`、`FLAC 真无损`、`WAV 无损`、`M4A/AAC`、`OGG` 或 `原音轨零损直出`。
- **视频压缩瘦身**：提供轻度 / 均衡 / 高压缩率档位与自定义 CRF、分辨率限制、H.264/H.265 编码器选择，实时显示压缩前后体积变化。
- **BGM 分类与情绪标签**：内置 `伤感`、`EMO`、`治愈`、`燃向`、`轻快`、`古风`、`日系`、`赛博`、`Lo-Fi` 等标签与多种配乐分类，支持自定义颜色与多维检索。

## 快速启动

```bash
pip install -r requirements.txt
python main.py
```

## 打包为 Windows EXE

```bash
pip install pyinstaller
pyinstaller --noconfirm --clean build_exe.spec
```

> 提示：程序依赖 `FFmpeg`（用于合并高清流、视频压缩及音频提取），请确保 `ffmpeg` 与 `ffprobe` 在系统 `PATH` 中，或放在 `.exe` 同级的 `bin/` 目录内。
