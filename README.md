# CUMCM 2026

中国大学生数学建模竞赛（CUMCM）2026 项目工作区。

本仓库是可审计的建模操作系统，不是提示词合集。知识支持决策，决策产生实验，实验产生证据，证据产生论断，论断组成论文；评审挑战质量，审计挑战正确性，合规保护提交，复盘改进下一场。当前仓库处于 `INIT` 阶段，尚未录入正式竞赛题目、实验结果或最终论文。

## 架构

```text
Problem
  → Problem Framing
  → Knowledge Retrieval
  → Model Design
  → Data / Implementation / Experiments
  → Visualization
  → Paper Evidence Architecture
  → Reviewer Simulation
  → Audit & Debug
  → AI Disclosure / Compliance
  → Final Submission
  → Retrospective
```

全局编排器是 `cumcm-orchestrator`。它调度 11 个 specialist skill，不替代其中任何一个。

| Skill | 职责 |
|---|---|
| `cumcm-problem-framing` | 把题目变成可审计的数学规格 |
| `cumcm-knowledge-retrieval` | 按机制检索有出处的理论、结构和评审案例 |
| `cumcm-model-design` | 选择并推导 baseline / main / backup |
| `cumcm-data-experiment` | 数据检查、实现、实验与结果登记 |
| `cumcm-visualization` | 有证据角色的可复现配图 |
| `cumcm-paper-architect` | 论断-证据图与论文结构 |
| `cumcm-reviewer` | 竞赛质量与奖级差距（不是正确性审计） |
| `cumcm-audit-debug` | 独立正确性、复现与合规门禁 |
| `cumcm-ai-disclosure` | 由真实日志和已核验现行规则生成披露 |
| `cumcm-orchestrator` | 状态机、相对赛时、修复优先级 |
| `cumcm-retrospective` | 赛后把已核验资产写入知识库 |

**Reviewer 与 Audit 的区别：** audit 问“有没有错、能不能复现、会不会违规”；reviewer 问“作为竞赛论文有多强、差在哪一层奖”。前者阻断 `FINAL`，后者排出高价值修改。

## 项目结构

```text
.agents/skills/      11 个 specialist skill
problem/             题目说明、附件与问题定义
data/raw/            原始数据（只读）
data/processed/      清洗和派生数据
models/              模型定义、假设与推导
src/                 可执行源代码与绘图工具
experiments/         实验配置与 registry
results/             数值结果
figures/             生成的图表
paper/               论文、证据图、CSV/JSON 登记
review/              评审报告与改进队列
references/          经核验的参考资料与历史规则缓存
audit/               审计问题与检查报告
logs/                决策、实验、任务板、相对时钟、AI 日志
workflow/            状态机、阶段门禁、最终检查配置
compliance/          现行规则快照与披露草稿
knowledge/           有出处的 Theory Card / Pattern / Case
schemas/             机器可读契约
scripts/             复现、门禁、完整性检查
tests/               自动化测试
support_materials/   提交辅助材料
retrospective/       赛后复盘材料
```

## 状态机

```text
INIT
  -> PROBLEM_RECEIVED
  -> PROBLEM_FRAMED
  -> MODEL_CANDIDATES_READY
  -> BASELINE_READY
  -> MAIN_MODEL_RUNNING
  -> CORE_RESULTS_STABLE
  -> VALIDATION_READY
  -> PAPER_ARCHITECTED
  -> DRAFT_READY
  -> REVIEWED
  -> AUDITED
  -> COMPLIANCE_READY
  -> FINAL
  -> FROZEN
  -> RETROSPECTIVE
```

旧状态名仍可作为别名。状态记录在 [`workflow/state.json`](workflow/state.json)。`FINAL` 只能通过最终检查脚本推进。

相对 72 小时时钟由 [`scripts/competition_clock.py`](scripts/competition_clock.py) 计算，不假设官方开赛时间。紧急模式为 `NORMAL` / `TIME_PRESSURE` / `FINAL_LOCKDOWN`。

## 知识与证据

检索路径是：问题机制 → 数学结构 → Theory Cards → 候选模型族 → baseline/main/backup → 实验 → 有证据的选择。不要把模型目录当成关键词到算法的词典。

本轮不预填教材或高分论文。需要示例时必须标记 `DEMO` / `SYNTHETIC` / `NOT_FOR_COMPETITION_USE`。

证据图在 `paper/artifact_registry.json`。模型或结果变化后运行：

```bash
python scripts/check_evidence.py --changed NODE_ID --invalidate
```

## AI 披露与人工复核

披露只能来自真实 `logs/ai_usage.jsonl`。没有已核验的 `compliance/rules/current.json` 时，状态为 `BLOCKED_PENDING_RULE_VERIFICATION`。空日志不能生成“未使用 AI”声明。

高风险决定必须人工复核：题意、关键假设、证据不足时的模型选择、外部数据、头条结果、创新表述、评审优先级、现行规则解释、AI 披露、最终冻结。AI 建议不得默认为 FACT。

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
python scripts/check_integrity.py
python scripts/smoke_test.py
python scripts/check_reproducibility.py
python -m unittest discover -s tests -v
```

运行实验时应固定随机种子，并记录输入哈希、参数、命令、环境、指标和输出：

```bash
python scripts/run_experiment.py --help
python scripts/inspect_data.py --help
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

- [`AGENTS.md`](AGENTS.md)：全局不变量、路由和硬规则
- [`workflow/WORKFLOW.md`](workflow/WORKFLOW.md)：状态机、门禁和 72 小时策略
- [`knowledge/README.md`](knowledge/README.md)：知识库契约
- [`knowledge/ROUND_2_5_REPORT.md`](knowledge/ROUND_2_5_REPORT.md)：第 2.5 轮知识架构报告
- [`docs/round2_gap_analysis.md`](docs/round2_gap_analysis.md)：第二轮缺口分析
- [`docs/round2_upgrade_report.md`](docs/round2_upgrade_report.md)：第二轮升级报告
- [`scripts/final_gate.py`](scripts/final_gate.py)：提交前最终检查
- [`scripts/check_integrity.py`](scripts/check_integrity.py)：仓库完整性检查

## 许可证与使用说明

本仓库用于 CUMCM 2026 项目协作、研究记录和结果复现。正式提交前请由团队成员完成数学正确性、数据来源、实验结果、引用、AI 使用披露和竞赛合规性复核。
