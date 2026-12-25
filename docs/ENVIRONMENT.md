# 本机全本地管线环境与端口约定

> 所有组件严守 **全本地运行（不外接云服务）**、**单卡 RTX 3080 Ti 隔离**、**多组件串行启停释放显存**。

## 1. 硬件约束

| 项目 | 规格 | 约束说明 |
|---|---|---|
| GPU 0 | Tesla P100-PCIE-16GB (`sm_60`) | **不可用**：新算子/引擎仅支持 `sm_75+` / `sm_86+`，必须隔离 |
| GPU 1 | NVIDIA GeForce RTX 3080 Ti (12 GB, `sm_86`) | **唯一目标卡**：统一设置 `CUDA_DEVICE_ORDER=PCI_BUS_ID` + `CUDA_VISIBLE_DEVICES=1` |
| CPU / RAM | Ryzen 9 5950X (16C/32T) / 96 GB RAM | 支持流式卸载与 CPU VAD |
| 精度偏好 | Ampere `sm_86` | 优先 **INT4 (W4A8)** / **INT8**；不用 Blackwell 专属 NVFP4 |

## 2. 组件清单（相对根目录 `<00Pipeline>/`）

所有脚本、工具与配置均以 `<00Pipeline>` 为相对根目录（通过 `%~dp0` 或 `Path(__file__).resolve()` 自动推导），可直接随整个 `00Pipeline` 目录复制到 U 盘在任意盘符运行。

| 组件 | 相对路径 | 用途 | 关键入口 / 版本 |
|---|---|---|---|
| **Tela** | `./Tela` | MiniMax-H3 本地视频/图像生成（FL2VA / Ref2VA / H3-Image）+ RelayVSR ×2 + ReFrame | `tela.exe` v0.5.26 (cu134) + Studio v0.5.8；入口 `启动Tela-仅3080Ti.bat`（`TELA_MODELS=%~dp0models`） |
| **ACE-Music-V1-Flash** | `./ACE-Music-V1-Flash` | 本地音乐/配乐/合唱生成（48 kHz 立体声 FLAC） | `acemusic.exe` v0.4.0（`lm-int8`+`dit`+`decoder`）；入口 `launcher.bat`（`%~dp0` 定位模型），用完 `service stop` |
| **MOSS-SoundEffect v2** | `./MOSS-SoundEffect` | 本地文生音效（48 kHz 单声道 WAV，Apache-2.0） | `audio.cpp` v0.2.1 (`sm_86` CUDA) + `q8_0` GGUF；入口 `launcher.bat`（`%~dp0`）或 `audiocpp_cli.exe` |
| **Speech** | `./Speech` | 本地 TTS / ASR / VAD | `speech.cpp` 0.20.0 Vulkan（Qwen3-TTS 1.7B / Qwen3-ASR 1.7B / Cohere Transcribe 2.1B / Silero VAD） |
| **Hyperframes** | `./Hyperframes` | HTML/CSS/GSAP → 视频渲染（离线便携 runtime） | `repo/` 跟踪上游（`v0.10.63+47`）；`hyperframes.cmd`/`.sh` 全 `%~dp0` 便携 |
| **OpenMontage** | `./OpenMontage` | 仅作只读参考库（AGPL-3.0） | 不装依赖、不改文件 |
| **nanolize** | `./nanolize` | 仅作只读参考库（Apache-2.0；`nano-coding` / `nano-code2video` 已收录至 `CustomPipeLine/skills/`） | Windows 不跑 Slurm harness |
| **CustomPipeLine** | `./CustomPipeLine` | 本仓库：定制流程、脚本、启动器备份、`PipelineKit` 与 Apache-2.0 `skills/` | MIT License（第三方 skill 保留 Apache-2.0），Public |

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

统一建在 `<00Pipeline>/Project/YYYYMMDD-<english-slug>/`：

- `inputs/` — 原始参考图、`DESIGN.md`、`project.json`、`scene_plan.json`、提示词脚本
- `work/` — 角色锚点图、逐镜视频、音乐 FLAC、音效 WAV、旁白 WAV、混音滤镜与 QC 拼图
- `outputs/` — 最终成片 MP4

## 5. U 盘迁移 / 跨电脑运行检查清单

1. **已完全便携（复制整个 `00Pipeline` 目录即可用）**：
   - `Hyperframes`（`hyperframes.cmd` / `hyperframes.sh` 自带 Node + FFmpeg + Chrome headless）
   - `Tela`（`启动Tela-仅3080Ti.bat` 使用 `%~dp0models`，`studio_config.json` 已移除硬编码 `models_dir`）
   - `MOSS-SoundEffect`（`launcher.bat` 使用 `%~dp0`）
   - `CustomPipeLine/PipelineKit`（`pk/_media.py` 通过 `Path(__file__).resolve().parents[3]` 自动推导 `<00Pipeline>`，回退查找 `<00Pipeline>/Hyperframes/toolchain/ffmpeg/bin`）
2. **换到新电脑时需确认的两处机器级安装 / 显卡编号**：
   - `ACE-Music-V1-Flash` 的 `acemusic.exe`（`%USERPROFILE%\.local\bin\`）与推理 venv（`%LOCALAPPDATA%\acemusic\runtime\`）默认不在 `00Pipeline` 内，换机需重装运行环境（模型目录 `models/` 已随 U 盘携带）。
   - `Speech` 的 `speech.exe`（`%LOCALAPPDATA%\Programs\speech.cpp\current\`）默认不在 `00Pipeline` 内，换机需装对应预编译包（`models/` 已随 U 盘携带）。
   - 若新电脑只有**单张 NVIDIA 显卡**，请把各启动器里的 `CUDA_VISIBLE_DEVICES=1` 改为 `0`（或移除）。
