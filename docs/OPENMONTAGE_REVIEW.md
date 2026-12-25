# OpenMontage 对比评估与取舍记录（2026-12-25）

上游仓库：`https://github.com/OpenMontageInc/OpenMontage`（本地只读克隆于 `C:\00Pipeline\OpenMontage`，`main @ cdf36a0`，AGPL-3.0）。

## 核心结论

- OpenMontage 的强项是**指令驱动（Agent-First）编排规范、标准产物 Schema、前置质检与看板**。
- 其生成执行层以**付费云 API 聚合**为主，本地路线（ComfyUI WAN 2.2 / ACE-Step v1 / Diffusers Qwen Image 2.1 / Piper / Faster-Whisper）相比本机现有组件**重复、更慢或显存不足**。
- 因 AGPL-3.0 协议限制及本机全本地单卡原则，采取**轻量吸收**：原创重写零依赖本地工具箱放入 `PipelineKit/`，**不搬运源码、不安装 OpenMontage 依赖**。

## 分类取舍

### ✅ 已吸收思路（原创实现于 `PipelineKit/`）

| 能力 | 借鉴维度 | 本地实现 |
|---|---|---|
| 分镜质检与防 PPT 感 | `variation_checker` / `slideshow_risk` | `pk/variation_check.py`（新增 Tela 三视图/空镜/黑场专属规则） |
| 渲染前预检 | `composition_validator` | `pk/validate_comp.py`（新增多段旁白重叠检测与 `recommended_atempo`） |
| BGM 响度与切点 | `audio_energy`（`ebur128` 100ms） | `pk/audio_energy.py` |
| 多轨混音封装 | `audio_mixer`（ducking + loudnorm） | `pk/audio_mixer.py`（采用 `-filter_complex_script` 规避 PS5.1 转义坑） |
| 成片验收抽帧 | `visual_qa` | `pk/visual_qa.py`（新增真峰值/响度校验与 Pillow 接触表） |
| 阶段机与契约 | `pipeline_defs/` + `schemas/artifacts/` | `specs/pipeline_workflow.md` + 5 个精简 Schema |

### ⚠️ 未来按需参考

- `backlot/`（`4750` 端口）：零显存实时分镜/进度看板（若需可视化盯长片进度可单独接入）。
- `ink-theater/`：HTML/SVG/GSAP + CMU 动捕矢量小剧场，可直接丢进本机 Hyperframes 渲染。
- `styles/*.yaml` 与 `skills/creative/*.md`：创作风格与节奏方法论参考。

### ❌ 明确跳过

- 所有云端 API Provider（fal / MiniMax API / Kling / Seedance / Veo / Sora / Runway / HeyGen / ElevenLabs / Suno 等）。
- 重复或爆显存的本地模型栈（ComfyUI WAN 2.2 / ACE-Step v1 / Diffusers Qwen Image 2.1 `16 GB VRAM` / Piper / Faster-Whisper / Wav2Lip）。
- OpenMontage 自带的 vendored Hyperframes skills（停在 `v0.7.17`，旧于本机 `v0.10.63+47`）。
- `remotion-composer/`（本机已有更轻的离线 Hyperframes，不维护双渲染器）。
- 云端计费 `cost_tracker` / 强制联网 `web_search` 门槛。
