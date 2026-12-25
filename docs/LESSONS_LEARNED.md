# 本机实测踩坑与排错经验汇总

> 从真实短片与管线维护中沉淀，均已转化为 `PipelineKit` 规则或启动器默认值。

## 1. Tela / MiniMax-H3 视频生成

- **三视图参考图布局泄漏**：Ref2VA 使用人物三视图作 `--ref` 时，易在单人镜头中生成分身或把参考表画出来。
  - **对策**：提示词注入 `SINGLE PERSON ONLY — exactly one ...` 和 `NOT a character reference sheet`。
- **空镜误挂角色参考图必污染**：描述中不含角色的纯空镜若继续走 Ref2VA + 角色图，几乎必漏角色。
  - **对策**：空镜一律改用 **`FL2VA`（T2V 无参考）**。
- **黑场字幕底被参考图污染**：片尾黑场不要走 Ref2VA。
  - **对策**：直接用 `ffmpeg` `color=0x0A0E14` 生成纯黑视频片段。
- **Git Bash 直接调 `tela.exe` 会崩 (`0xC0000005`)**：MSYS 环境怪癖。
  - **对策**：一律在 **PowerShell** 下调用 `tela.exe`。
- **禁止修改 Tela Studio 已签名文件**：`studio/integrity_manifest.json` 校验包含 `run_tela.py`、`启动Tela创作中台.bat` 等；固定端口等环境变量只写在外层包装 `启动Tela-仅3080Ti.bat`。

## 2. 音频组件

- **ACE-Music 服务必须锁 RTX 3080 Ti**：否则 vLLM 默认命中 Tesla P100 (`sm_60`) 报 `compressed-tensors` 不支持；用完务必 `acemusic.exe service stop` 释放显存。
- **MOSS-SoundEffect v2 CLI 参数**：`negative_prompt`、`num_steps` 不是顶层 flag，需写成 `--request-option negative_prompt=... --request-option num_steps=100`。
- **旁白多段超长重叠**：分段 TTS 容易挤压下一句，渲染前用 `python -m pk validate-edit` 自动检测重叠并采纳 `recommended_atempo`（建议 `<= 1.35`）。
- **混音滤镜图不要在 PowerShell 里手拼字符串**：`[3$($i+1):a]` 在 `i=9` 时会误拼成 `310`，改用 `python -m pk mix-audio` 通过 `-filter_complex_script` 传 UTF-8 文件。

## 3. Windows / Git / 网络维护

- **`.bat` 编码铁律**：Windows `cmd.exe` 执行 `LF + UTF-8 中文` 的批处理会发生字节偏移截断；一律用 **纯 ASCII + CRLF (`\r\n`)**。
- **`.ps1` 中文编码**：Windows PowerShell 5.1 读取含中文的 `.ps1` 需带 **UTF-8 BOM**。
- **下载镜像**：本机直连 `files.pythonhosted.org` 易限速；PyPI 优先 **阿里云镜像**，模型优先 **ModelScope**。
- **Hyperframes `repo/` LFS 假脏文件**：上游 tests fixture 提交了真实内容但被 `.gitattributes` 标为 LFS，导致 `git pull` 阻塞；在本地 `repo/.git/info/attributes` 为这些测试路径追加 `-filter -diff -merge` 可持久解除。
