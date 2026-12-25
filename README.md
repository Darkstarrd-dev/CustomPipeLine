# CustomPipeLine

本机全本地 AI 视频/图像/音乐/音效创作管线的**定制流程、脚本、启动器备份与经验文档仓库**。

设立目的：把本地定制工具、工作流规范、参数记录和踩坑经验收口到独立仓库，避免污染上游项目（如 `Hyperframes`、`Tela`、`OpenMontage`）。

## 许可证

- 仓库自有内容：[MIT License](LICENSE) — 可自由使用、修改与分发。
- `skills/` 下收录自 `NVlabs/nanolize` 的技能文件保留 **[Apache License 2.0](skills/THIRD_PARTY_LICENSE-nanolize-APACHE-2.0.txt)**（详见 [skills/NOTICE](skills/NOTICE)）。

## 目录结构

```text
CustomPipeLine/
├── PipelineKit/            # 零第三方依赖本地检查/混音/验收工具箱（Python stdlib + ffmpeg）
│   ├── pk/                 # check-scenes / validate-edit / audio-energy / mix-audio / qa
│   ├── specs/              # 7 阶段串行工作流文档与 5 个精简 JSON Schema
│   ├── templates/          # 新短片工程模板（project.json / scene_plan.json / edit_plan.json）
│   └── tests/              # 端到端合成音视频单元测试
├── skills/                 # 收录自 NVlabs/nanolize 的 Apache-2.0 技能（已做 Windows / U 盘便携适配）
│   ├── NOTICE              # 上游来源与修改说明（Apache-2.0 §4(b)）
│   ├── THIRD_PARTY_LICENSE-nanolize-APACHE-2.0.txt
│   ├── nano-coding/        # 通用精简编程规则 skill
│   └── nano-code2video/    # 代码生成视频 skill + Windows 便携 capture.cjs
├── launchers/              # 本机锁卡启动脚本快照（备份用途，原文件仍在各组件目录）
│   ├── tela-3080ti.bat
│   ├── acemusic-launcher.bat
│   └── moss-sfx-launcher.bat
└── docs/
    ├── ENVIRONMENT.md      # 本机硬件约束、全本地组件拓扑与端口约定
    ├── OPENMONTAGE_REVIEW.md # OpenMontage 对比评估与吸收取舍记录
    └── LESSONS_LEARNED.md  # 实测踩坑与排错经验汇总
```

## 快速使用 `PipelineKit`

```powershell
# 假设当前工作目录在 <00Pipeline> 下（例如 D:\00Pipeline 或 E:\00Pipeline）
$env:PYTHONPATH = (Resolve-Path '.\CustomPipeLine\PipelineKit').Path

# 1. 分镜多样性 + Tela 防泄漏检查
python -m pk check-scenes .\inputs\prompts\scene_plan.json

# 2. BGM 响度与推荐切入点
python -m pk audio-energy .\work\music\bgm.flac --video-duration 24 --compact

# 3. 渲染前预检（缺文件、旁白重叠与 atempo 建议）
python -m pk validate-edit .\work\edit\edit_plan.json

# 4. 多轨混音（自动 ducking + loudnorm -14 LUFS）
python -m pk mix-audio .\work\edit\edit_plan.json -o .\work\edit\master_audio.wav --save-filter .\work\edit\filter.txt

# 5. 成片验收 + 抽帧接触表
python -m pk qa .\outputs\final.mp4 --expect-width 832 --expect-height 480 --expect-fps 24 --expect-audio --target-lufs -14 --frames-dir .\work\edit\qc
```

## 运行单元测试

```powershell
$env:PYTHONPATH = (Resolve-Path '.\CustomPipeLine\PipelineKit').Path
python -m unittest discover -s '.\CustomPipeLine\PipelineKit\tests' -v
```

## 注意事项

- 本仓库**不存放**模型权重、API 秘钥、个人工程素材或生成成品（均已写入 `.gitignore`）。
- 仓库为 **Public**，提交前请确保脚本与文档不包含任何 token、隐私路径或他人版权受限代码（`OpenMontage` 为 AGPL-3.0，仅作思路参考，未搬运其源码）。
