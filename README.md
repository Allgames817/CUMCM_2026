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

## Quick Start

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
python -m unittest discover -s tests -v
```

运行实验时应固定随机种子，并记录输入哈希、参数、命令、环境、指标和输出：

```bash
python scripts/run_experiment.py --help
python scripts/hash_inputs.py --help
```

## Practice Mode

运行不含正式赛题的合成端到端演练：

```bash
python scripts/round2_smoke_test.py
```

产物写入 `tests/artifacts/round2_smoke_test/`，明确标记为 synthetic，不得作为正式结果引用。

## Competition Mode

比赛时钟固定为北京时间 2026-09-10 18:00 至 2026-09-13 20:00（74 小时）：

```bash
python scripts/init_contest.py
python scripts/contest_status.py
```

将正式题目和附件放入 `data/raw/` 后，继续使用第一轮入口登记并哈希原始文件：

```bash
python scripts/start_competition.py --problem-id 2026-A --problem-file data/raw/problem.pdf --actor team-member
```

模型推荐器读取包含 `problem_specification`、`data_profile`、`target`、`constraints`、`sample_size`、`interpretability_requirement` 和 `compute_budget` 的 JSON。输出只是候选，不能代替实验选择：

```bash
python scripts/recommend_models.py --input problem/model_request.json
```

实验仍通过统一入口执行；Round 2 增加 hypothesis、information gain、runtime 和 decision affected：

```bash
python scripts/run_experiment.py --help
```

统一绘图：

```bash
python scripts/plot.py --help
python scripts/plot_lint.py
```

## Review Mode

```bash
python scripts/reviewer.py --mode DEEP_REVIEW
python scripts/reviewer.py --mode FAST_SCREEN
python scripts/reviewer.py --mode RED_TEAM
python scripts/paper_lint.py
python scripts/result_consistency.py --paper paper/manuscript.md
python scripts/evidence_check.py
```

`knowledge/rubric/reviewer_rubric.yaml` 是内部自检量表，不是官方评分标准。

## AI Usage Disclosure

```bash
python scripts/log_ai_usage.py --help
python scripts/check_ai_review.py
python scripts/generate_ai_disclosure.py
```

生成器总会写 Markdown 和论文声明；只有本机真实 PDF 转换器成功运行时才会生成 `AI工具使用详情.pdf`。所有核心分析记录必须经人工逐项核验。

## Final Submission Mode

T+72h 后只允许导出、打包、打开文件测试、上传和提交检查。配置最终论文与支撑材料路径后执行：

```bash
python scripts/final_gate.py
python scripts/final_gate.py --promote
```

只有 `MODEL_GATE`、`RESULT_GATE`、`PAPER_GATE`、`REPRODUCIBILITY_GATE`、`AI_GATE`、`COMPLIANCE_GATE` 和 `SUBMISSION_GATE` 全部通过，工作流才能进入 `FINAL`。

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
