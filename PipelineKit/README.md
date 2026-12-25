# PipelineKit

零第三方依赖的本地视频管线工具箱（仅需 Python 3.10+、`ffmpeg`/`ffprobe`，`Pillow` 可选用于生成拼图接触表）。

设计参考了 OpenMontage 的“编排规范 / 产物契约 / 前置质检 / 混音封装 / 抽帧验收”思路，**全部为本地原创实现（无 AGPL 代码搬运、无云端 API、无计费逻辑）**，并针对单卡 **RTX 3080 Ti** + **Tela / ACE-Music / MOSS-SoundEffect / speech.cpp** 实战踩坑做了专属防呆规则。

## 模块一览

| CLI 子命令 | 对应模块 | 用途 |
|---|---|---|
| `check-scenes` | `pk/variation_check.py` | 检查景别多样性、连续同景别、静态占比、`hero_moment`、PPT 感，以及 **Tela 专属防坑**（空镜误用 Ref2VA、黑场带参考图、三视图漏单人锁） |
| `validate-edit` | `pk/validate_comp.py` | 渲染前预检：素材缺失、剪切时长、多段旁白重叠与超时长（自动给出 `recommended_atempo`）、BGM 覆盖不足 |
| `audio-energy` | `pk/audio_energy.py` | 基于 `ffmpeg ebur128`（100ms 窗口）测 LUFS/LRA/真峰值，推荐 BGM 切入偏移与是否需要循环 |
| `mix-audio` | `pk/audio_mixer.py` | 多轨混音（旁白延迟/变速 + BGM 裁剪/淡入淡出/sidechain ducking + SFX）+ `loudnorm -14 LUFS`；用 `-filter_complex_script` 写 UTF-8 临时脚本，规避 PowerShell 5.1 插值坑 |
| `qa` | `pk/visual_qa.py` | 校验成片规格（分辨率/帧率/时长/音轨/真峰值/响度），均匀抽帧并拼 `contact_sheet.png` |

## 常用命令（PowerShell）

```powershell
# 在 <00Pipeline> 根目录执行（可任意盘符）
$env:PYTHONPATH = (Resolve-Path '.\CustomPipeLine\PipelineKit').Path

# 1. 分镜质检 + Tela 防泄漏检查
python -m pk check-scenes .\inputs\prompts\scene_plan.json

# 2. BGM 响度与推荐切入点
python -m pk audio-energy .\work\music\bgm.flac --video-duration 24 --compact

# 3. 渲染前预检（查素材缺失、旁白重叠并给出 atempo 建议）
python -m pk validate-edit .\work\edit\edit_plan.json

# 4. 多轨混音（自动 ducking + loudnorm -14 LUFS，可选保存 filter 脚本）
python -m pk mix-audio .\work\edit\edit_plan.json -o .\work\edit\master_audio.wav --save-filter .\work\edit\filter.txt

# 5. 成片验收 + 抽帧接触表
python -m pk qa .\outputs\final.mp4 --expect-width 832 --expect-height 480 --expect-fps 24 --expect-audio --target-lufs -14 --frames-dir .\work\edit\qc -o .\work\edit\qc\qa_report.json
```

## 目录

- `pk/` — 5 个纯 Python 工具 + 统一 CLI（`__main__.py`）
- `specs/` — 本地 7 阶段串行工作流文档与 5 个精简 JSON Schema
- `templates/short_film_template/` — 新工程开箱模板（`project.json`、`scene_plan.json`、`edit_plan.json`）
- `tests/test_pipelinekit.py` — 端到端单元测试
