# 2026-12-20 D｜T06 演示录屏视频（7:21，真实 CLI 运行）

- 产出：`docs/presentation/assets/demo/demo-recording.mp4`（7:21、1920×1080、7.98 MB、H.264 High、10 fps、faststart）＋封面 `demo-cover.png`；原始录像 `course/.evidence/demo-video-20261220/raw.mp4`（2560×1440@8fps，24.7 MB，未入库）；面板与录制脚本在 `.local`（不入库）。
- 制作方式：自建全屏演示面板（`demo_ui.py`/`demo_worker.py`/`demo_player.py`）真实执行 `cli check` → `cli status` → `cli observe --duration 460` → `cli load run --plan docs/presentation/assets/demo-live.json`；`ffmpeg gdigrab` 录桌面 460 s，裁剪到 441 s 并缩放 1080p（fade 0.8/1.6s）。
- 起始/收尾：录制前数据已 restore 清空、`deploy autoscaler`（controller ready=1、catalog/carts 1/1）；录制后 `cli restore` 成功（fixed、数据清空）。
- 本次实测（13:40 录屏，短计划 demo-live）：load 00:17–06:53；26/26 窗有效、2340 发出、2337 成功、1 timeout + 2 connectError（缩容瞬态）、0 unissued、orders 221；scaling：carts 1→2→3→2→1、catalog 1→2→3→4→3→2→1；冲突 5 周期（36–40，03:45–04:45）；player exit 0（439.7 s）。
- 文档同步：`README.md`/`演示脚本.md` 加入视频、章节时间线（±1 s）与两次 live 实测口径；PPT 第 17 页 live 数据改为“两次实测 2337–2339 成功、5–10 周期”并重导出 PDF；`T06-demo-package.zip` 重打包含视频与封面；提交视频/封面/文档。
- 说明：短计划仅演示用（不是正式 E01 数据）；演示与 E01 的差异（冲突 5 vs 11 周期、carts 2↔3 往返、早期 QPS 尖峰）已在 PPT 第 14 页说明。
