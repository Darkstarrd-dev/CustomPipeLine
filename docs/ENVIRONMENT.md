# 本机全本地管线环境与端口约定

> 所有组件严守 **全本地运行（不外接云服务）**、**单卡 RTX 3080 Ti 隔离**、**多组件串行启停释放显存**。

## 1. 硬件约束

| 项目 | 规格 | 约束说明 |
|---|---|---|
| GPU 0 | Tesla P100-PCIE-16GB (`sm_60`) | **不可用**：新算子/引擎仅支持 `sm_75+` / `sm_86+`，必须隔离 |
| GPU 1 | NVIDIA GeForce RTX 3080 Ti (12 GB, `sm_86`) | **唯一目标卡**：统一设置 `CUDA_DEVICE_ORDER=PCI_BUS_ID` + `CUDA_VISIBLE_DEVICES=1` |
| CPU / RAM | Ryzen 9 5950X (16C/32T) / 96 GB RAM | 支持流式卸载与 CPU VAD |
| 精度偏好 | Ampere `sm_86` | 优先 **INT4 (W4A8)** / **INT8**；不用 Blackwell 专属 NVFP4 |

## 2. 组件清单（根目录 `C:\00Pipeline\`）

| 组件 | 路径 | 用途 | 关键入口 / 版本 |
|---|---|---|---|
| **Tela** | `C:\00Pipeline\Tela` | MiniMax-H3 本地视频/图像生成（FL2VA / Ref2VA / H3-Image）+ RelayVSR ×2 + ReFrame | `tela.exe` v0.5.26 (cu134) + Studio v0.5.8；入口 `启动Tela-仅3080Ti.bat` |
| **ACE-Music-V1-Flash** | `C:\00Pipeline\ACE-Music-V1-Flash` | 本地音乐/配乐/合唱生成（48 kHz 立体声 FLAC） | `acemusic.exe` v0.4.0（`lm-int8`+`dit`+`decoder`）；入口 `launcher.bat`，用完 `service stop` |
| **MOSS-SoundEffect v2** | `C:\00Pipeline\MOSS-SoundEffect` | 本地文生音效（48 kHz 单声道 WAV，Apache-2.0） | `audio.cpp` v0.2.1 (`sm_86` CUDA) + `q8_0` GGUF；入口 `launcher.bat` 或 `audiocpp_cli.exe` |
| **Speech** | `C:\00Pipeline\Speech` | 本地 TTS / ASR / VAD | `speech.cpp` 0.20.0 Vulkan（Qwen3-TTS 1.7B / Qwen3-ASR 1.7B / Cohere Transcribe 2.1B / Silero VAD） |
| **Hyperframes** | `C:\00Pipeline\Hyperframes` | HTML/CSS/GSAP → 视频渲染（离线便携 runtime） | `repo/` 跟踪上游（`v0.10.63+47`）；根目录放 `toolchain/`、`.runtime/`、`artifacts/` |
| **OpenMontage** | `C:\00Pipeline\OpenMontage` | 仅作只读参考库（AGPL-3.0） | 不装依赖、不改文件 |
| **CustomPipeLine** | `C:\00Pipeline\CustomPipeLine` | 本仓库：定制流程、脚本、启动器备份与 `PipelineKit` | MIT License，Public |

## 3. 固定端口表

| 端口 | 占用服务 | 说明 |
|---:|---|---|
| `8080` | 本地推理服务（Strata / basalt） | **永久保留，勿占** |
| `8083` | QQ | 已占用 |
| `8188` | ComfyUI | 按需启动 |
| `18083` | Tela Studio | 通过外部包装脚本 `TELA_PORT=18083` 固定（未改签名文件） |
| `23765` | ACE-Music-V1-Flash | WebUI + HTTP API，用完务必 `service stop` |
| `23770` | MOSS-SoundEffect v2 | `audiocpp_server.exe` 内置 WebUI + HTTP API |

## 4. 综合工程目录规范

统一建在 `C:\00Pipeline\Project\YYYYMMDD-<english-slug>\`：

- `inputs/` — 原始参考图、`DESIGN.md`、`project.json`、`scene_plan.json`、提示词脚本
- `work/` — 角色锚点图、逐镜视频、音乐 FLAC、音效 WAV、旁白 WAV、混音滤镜与 QC 拼图
- `outputs/` — 最终成片 MP4
