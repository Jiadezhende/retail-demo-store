# 2026-12-20 D｜T06 录屏 v2：裁掉开头桌面 + 1.5× 倍速

- 成片：`docs/presentation/assets/demo/demo-recording.mp4` 更新为 **4:53 · 1920×1080 · 6.73 MB · 12 fps · H.264**（原 7:21 / 7.98 MB）；封面 `demo-cover.png` 重新取帧（成片 ~02:45 冲突段）。
- 处理：raw `course/.evidence/demo-video-20261220/raw.mp4`（460 s）从 **1.30 s** 起（抽帧确认 0–1.0 s 仍桌面、1.25 s 起为 T06 全屏面板）裁到 441.0 s；`setpts=PTS/1.5` **1.5× 加速**；缩放 1080p（lanczos）；首 0.35 s 淡入、末 1.45 s 淡出；`-r 12`、crf 26、faststart。画面内日志/进度计时保持真实实验时间（未重写 UI），文档标注倍速与换算后章节（±2 s）。
- 校验：duration 4:53.25；开头抽帧为淡入 T06 面板（无桌面）；结尾为汇总面板淡出（无桌面尾巴）；内容与原录屏一致（26/26 窗、2340 发出、2337 成功、1 timeout+2 connectError、冲突 5 周期、carts 1→2→3→2→1、catalog 1→2→3→4→3→2→1）。
- 文档：`README.md`、`演示脚本.md`（时长/大小/1.5×/裁剪说明/新章节表）已更新；`T06-demo-package.zip` 重打（含新视频与封面）；`T06-presentation.*` 未变（无时长硬编码）。
- 章节（成片时间）：00:00 淡入+标题/check/status；00:11 baseline；00:30 step；00:40 两服务 1→2；01:30 ramp；02:00 catalog→3；02:10 carts→3；02:30–03:10 冲突 5 周期；02:41 carts 3→2；02:50 catalog→4；03:12 recover；03:50 首批回落；04:00/04:10 catalog→2/→1；04:34 汇总；04:51 淡出至 04:53。
