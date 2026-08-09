# CUMCM 2026

中国大学生数学建模竞赛（CUMCM）2026 项目工作区。

本仓库提供从题目解读、模型设计、实验复现、论文组织到提交前审计的可追溯工作流。当前仓库处于 `INIT` 阶段，尚未录入正式竞赛题目、实验结果或最终论文。

## 项目结构

```text
problem/             题目说明、附件与问题定义
data/raw/            原始数据（只读）
data/processed/      清洗和派生数据
models/              模型定义、假设与推导
src/                 可执行源代码
experiments/         实验配置与运行记录
results/             数值结果
figures/             生成的图表
paper/               论文草稿、证据链和引用登记
references/          经核验的参考资料
audit/               审计问题与检查报告
logs/                决策、实验和 AI 使用日志
workflow/            项目状态机与最终检查配置
scripts/             可复现性和流程管理脚本
tests/               自动化测试与故障注入测试
support_materials/   提交辅助材料
retrospective/       赛后复盘材料
knowledge/           可复用的模型、写作和代码知识
```

## 工作流

项目状态按以下顺序推进：

```text
INIT
  -> PROBLEM_FRAMED
  -> MODEL_DESIGNED
  -> BASELINE_RUNNING
  -> EXPERIMENTING
  -> RESULTS_STABLE
  -> PAPER_STRUCTURED
  -> PAPER_DRAFTED
  -> AUDITING
  -> REVISION
  -> FINAL
  -> RETROSPECTIVE
```

状态记录在 [`workflow/state.json`](workflow/state.json) 中。`FINAL` 状态必须通过最终检查脚本推进，不能直接手动修改状态文件。

## 快速开始

建议使用 Conda 环境：

```bash
conda env create -f environment.yml
conda activate cumcm-2026
```

或使用已有 Python 环境安装依赖：

```bash
pip install -r requirements.txt
```

运行基础检查：

```bash
python scripts/smoke_test.py
python scripts/check_reproducibility.py
```

运行实验时应固定随机种子，并记录输入哈希、参数、命令、环境、指标和输出：

```bash
python scripts/run_experiment.py --help
python scripts/hash_inputs.py --help
```

## 项目规范

- 不编造数据、参考文献、实验结果或验证结论。
- 区分题目事实、团队假设和 AI 建议。
- 原始输入放在 `data/raw/`，派生数据放在 `data/processed/`。
- 重要结果必须能够由代码和记录复现。
- 模型变化必须同步检查结果、图表、表格、结论和论文内容。
- AI 辅助的核心工作记录在 [`logs/ai_usage.jsonl`](logs/ai_usage.jsonl)，并在定稿前完成人工复核。
- 当前竞赛官方规则以竞赛官网最新发布内容为准，仓库中的缓存资料不构成最终合规依据。

## 相关文档

- [`AGENTS.md`](AGENTS.md)：仓库协作与合规规则
- [`workflow/WORKFLOW.md`](workflow/WORKFLOW.md)：状态机和阶段工作流
- [`DEPLOYMENT_REPORT.md`](DEPLOYMENT_REPORT.md)：项目基础设施部署报告
- [`scripts/final_gate.py`](scripts/final_gate.py)：提交前最终检查

## 许可证与使用说明

本仓库用于 CUMCM 2026 项目协作、研究记录和结果复现。正式提交前请由团队成员完成数学正确性、数据来源、实验结果、引用、AI 使用披露和竞赛合规性复核。
