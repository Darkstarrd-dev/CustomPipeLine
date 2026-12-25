# 本地短片 7 阶段串行工作流（RTX 3080 Ti 12 GB）

借鉴 OpenMontage 的阶段机与产物契约思路，移除云计费与强制联网环节，对齐本机全本地单卡串行纪律。

## 阶段总览与门控

| 阶段 | 核心产物 | 调用组件 | 关键门控 / 校验 | GPU 释放 |
|---|---|---|---|---|
| 1. `brief` | `inputs/prompts/project.json` + `DESIGN.md` | 无（人工/Agent） | 明确风格、画幅、时长、音轨架构（单旁白/纯音乐/对白） | — |
| 2. `scene_plan` | `inputs/prompts/scene_plan.json` | 无 | 跑 `python -m pk check-scenes`：无 `fail`（重点查空镜误用 Ref2VA、三视图无单人锁） | — |
| 3. `refs` | `work/chars/*.png` 等锚点图 | `Tela H3-Image INT4`（`18083`） | 视觉检查人物核心特征一致、无多头/畸变 | 用完停服务或切换模型 |
| 4. `visuals` | `work/clips/shot_XX.mp4` | `Tela Ref2VA/FL2VA INT4` + `ffmpeg` 纯黑底 | 空镜走 `fl2va` 无参考；黑场走 `ffmpeg color`；单镜/拼图抽查 | 结束后释放显存 |
| 5. `audio` | `work/music/*.flac`、`work/sfx/*.wav`、`work/narration/*.wav` | `ACE-Music`（`23765`）→ `MOSS-SoundEffect`（`23770`/CLI）→ `speech.cpp` | **严格串行**：`ACE-Music` 必设 `CUDA_VISIBLE_DEVICES=1`，用完 `service stop` | 每步完成释放显存 |
| 6. `edit_mix` | `work/edit/edit_plan.json` + `work/edit/master_audio.wav` | `python -m pk audio-energy` → `validate-edit` → `mix-audio` | `validate-edit` 零 error（无缺失资产、无旁白重叠或超片尾） | 零显存 |
| 7. `compose_qa` | `outputs/<name>.mp4` + `work/edit/qc/qa_report.json` | `ffmpeg` / `Hyperframes` → `python -m pk qa --frames-dir ...` | `qa` 全 `passed: true`（分辨率/帧率/时长/真峰值/响度）+ 人工或 `8080` 看 `contact_sheet.png` | 清理临时进程 |

## 工程目录约定

统一建在 `C:\00Pipeline\Project\YYYYMMDD-<english-slug>\`：

```text
├── inputs/
│   ├── images/      # 原始参考图
│   └── prompts/     # project.json, scene_plan.json, DESIGN.md, shots/*.txt
├── work/
│   ├── chars/       # H3-Image 角色三视图/场景锚点
│   ├── clips/       # 逐镜渲染视频（含 shot_XX_black.mp4）
│   ├── music/       # ACE-Music 输出 FLAC
│   ├── sfx/         # MOSS-SoundEffect 输出 WAV
│   ├── narration/   # speech.cpp Qwen3-TTS 输出 WAV
│   └── edit/        # edit_plan.json, master_audio.wav, filter.txt, qc/
└── outputs/         # 最终成片 MP4
```

## 返工准则

- **单镜泄漏/畸变**：只重渲该镜（换 seed 或补 `SINGLE PERSON ONLY`），空镜切 `fl2va` 无参考。
- **旁白重叠**：优先采纳 `validate-edit` 给出的 `recommended_atempo`（建议 `≤ 1.35`）；超过 `1.35` 时缩减台词或顺延起始时间。
- **响度超标**：`mix-audio` 默认 `loudnorm=I=-14.0:TP=-1.5:LRA=11.0`，若 `qa` 报真峰值 > `-0.2 dBFS`，改低 `true_peak_db` 至 `-2.0`。
