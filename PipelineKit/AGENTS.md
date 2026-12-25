# AGENTS.md — C:\00Pipeline\CustomPipeLine\PipelineKit

本目录是本机全本地视频管线的**零显存、零第三方依赖**校验与后期辅助工具箱（吸收 OpenMontage 的工程化检查与产物契约思路，原创编写，不含 AGPL 代码、不依赖云服务）。

## 约定

1. **不要往本目录安装大模型权重、venv 或云 SDK**；本工具仅依赖系统 Python 3.12 + `ffmpeg`/`ffprobe`（`pk/_media.py` 会自动回退查找 `C:\00Pipeline\Hyperframes\toolchain\ffmpeg\bin`）+ 可选 Pillow。
2. **不要修改 `C:\00Pipeline\OpenMontage`**（该目录仅作只读参考库）。
3. 工程产物仍统一建在 `C:\00Pipeline\Project\YYYYMMDD-<english-slug>\`；创建新短片工程时可复制 `templates/short_film_template/` 到工程的 `inputs/prompts/` 和 `work/edit/`。
4. 工作流与门控详见 [specs/pipeline_workflow.md](specs/pipeline_workflow.md)。
5. 运行自测：
   ```powershell
   $env:PYTHONPATH = 'C:\00Pipeline\CustomPipeLine\PipelineKit'
   python -m unittest discover -s C:\00Pipeline\CustomPipeLine\PipelineKit\tests -v
   ```
