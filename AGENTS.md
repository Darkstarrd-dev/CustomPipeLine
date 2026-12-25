# AGENTS.md — CustomPipeLine

本仓库位于 `<00Pipeline>/CustomPipeLine`（默认相对 `00Pipeline` 根目录定位，可直接随 U 盘迁移），是本机全本地创作管线的**定制流程、工具与经验记录唯一真源**。

## 使用原则

1. **避免污染上游仓库**：定制脚本、流程规范、模板、验收工具与踩坑记录统一提交到本仓库，不要写入 `Hyperframes/repo/`、`Tela/` 签名文件或 `OpenMontage/`。
2. **严守全本地与单卡约束**：不引入付费云 API 或外接视频扩展；所有 GPU 组件必须锁 **RTX 3080 Ti**（`CUDA_DEVICE_ORDER=PCI_BUS_ID`、`CUDA_VISIBLE_DEVICES=1`，避开 `Tesla P100` `sm_60`）并**串行启停释放显存**。
3. **Public 仓库卫生**：严禁提交 API Key、`.env`、本地个人工程输出、模型权重或 AGPL 传染性源码；新增 `.bat` 一律纯 ASCII + CRLF。
4. **文档导航**：
   - 环境、端口与组件清单：[docs/ENVIRONMENT.md](docs/ENVIRONMENT.md)
   - OpenMontage 评估结论：[docs/OPENMONTAGE_REVIEW.md](docs/OPENMONTAGE_REVIEW.md)
   - 实测踩坑经验：[docs/LESSONS_LEARNED.md](docs/LESSONS_LEARNED.md)
   - 7 阶段串行工作流：[PipelineKit/specs/pipeline_workflow.md](PipelineKit/specs/pipeline_workflow.md)
   - 工具箱说明：[PipelineKit/README.md](PipelineKit/README.md)
   - 第三方技能来源与修改记录：[skills/NOTICE](skills/NOTICE)（Apache-2.0）
