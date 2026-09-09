# CUMCM 2026 Round 2 Upgrade Report

生成日期：2026-09-04（Asia/Shanghai）

## 1. Before / After Architecture

Before：第一轮已具备 5 个职责清晰的 Agent Skills、状态机、输入哈希、实验日志、基础证据登记、AI pending 阻断和安全默认失败的 Final Gate。

After：保留上述架构，并增加结构化模型知识引擎、内部三通道 Reviewer、74 小时竞赛时钟、统一绘图与 lint、论文/数字/证据自动审计、2026 AI 披露、实验价值控制和七段 Final Gate。

```text
Problem framing Skill
  -> structure-driven model candidates
  -> baseline/main/backup experiments
  -> result + figure + claim registries
  -> evidence graph
  -> paper lint + triple internal review
  -> seven submission gates

74-hour clock and rescue policy run as a time-risk overlay;
they do not bypass or mutate the artifact-maturity state machine.
```

## 2. Existing Components Reused

- 五个 `.agents/skills/cumcm-*` Skills 原位保留。
- `workflow/state.json` 与 `workflow/WORKFLOW.md` 状态机保留。
- `scripts/start_competition.py` 继续负责正式题目登记与哈希；`init_contest.py` 只负责时钟。
- `run_experiment.py`、`check_reproducibility.py`、决策日志、审计 issue schema 原位扩展。
- `claim_registry.csv` 与 `figure_registry.csv` 使用向后兼容超集 schema。
- `find_pending()`、`check_project()`、`final_gate.py --promote` 公共接口保持兼容。
- 原有 16 个 family-level 模型卡继续作为 model-design Skill 的 progressive disclosure 参考。

## 3. New Files

- `audit/round2_gap_analysis.md`
- `configs/contest_schedule.yaml`
- `configs/plotting.yaml`
- `knowledge/model_catalog/index.yaml`
- `knowledge/model_catalog/{regression,time_series,machine_learning,clustering,evaluation_mcda,optimization,multiobjective,graph,mechanism,stochastic,data_processing}/models.yaml`
- `knowledge/model_catalog/build_catalog.py`
- `knowledge/rubric/reviewer_rubric.yaml`
- `paper/ai_usage_declaration.md`
- `paper/evidence_graph.json`
- `scripts/{recommend_models,reviewer,init_contest,contest_status,plot,plot_lint,paper_lint,result_consistency,evidence_check,round2_smoke_test}.py`
- `tests/test_{model_recommender,reviewer,paper_lint,symbol_lint,plot_lint,ai_gate,schedule,evidence_graph}.py`
- `tests/artifacts/round2_smoke_test/`
- `workflow/rescue_plan.md`

## 4. Modified Files

- `README.md`
- `environment.yml`, `requirements.txt`
- `logs/experiment_log.csv`
- `paper/{claim_registry,figure_registry}.csv`
- `paper/ai_usage_statement.md`
- `references/cumcm_2026_rules.md`
- `scripts/{run_experiment,log_ai_usage,check_ai_review,generate_ai_disclosure,final_gate}.py`
- `workflow/{WORKFLOW,compliance_review,final_gate_config}.json/.md`
- `audit/final_gate_report.{md,json}`（主仓库实际 Final Gate 输出）

## 5. Model Library Coverage

结构化 catalog 共 76 个模型条目、11 个 family，覆盖回归、时间序列、机器学习、聚类、MCDA、优化、多目标、图、机理、随机和数据处理。每个条目均通过测试检查完整 schema、四类 assumptions、`anti_patterns` 和非空 `when_not_to_use`。

推荐器按问题结构、数据画像、目标、约束、样本量、可解释性和计算预算评分；输出 `CANDIDATES_ONLY`，不宣称最终模型。测试确认：

- 32 个线性小样本：Linear Regression 排第一，神经网络不排第一。
- 线性混合整数结构：MILP 排在 Genetic Algorithm 之前。
- AHP、Entropy Weight、TOPSIS、PCA 明确禁止无数学必要的机械堆叠。

## 6. Internal Reviewer Rubric

`reviewer_rubric.yaml` 明确标记 `INTERNAL`、`official=false`。A–J 分值严格为 8/10/20/12/15/10/10/7/4/4，共 100 分。

Reviewer A/B/C 分别为 Mathematical、Empirical、Competition 检查通道；支持 `FAST_SCREEN`、`DEEP_REVIEW`、`RED_TEAM`。P0 hard veto 不允许被总分抵消；consensus 输出 A/B/C 分数、中位数、方差、分歧、关键问题、创新候选和可能提问。三个通道是确定性检查视角，不伪装成三个具有真实独立推理的人格。

## 7. Contest Schedule

- 开始：2026-09-10 18:00，Asia/Shanghai。
- 72 小时 core end：2026-09-13 18:00。
- 截止：2026-09-13 20:00，共 74 小时。
- 配置包含 T+0/4/8/12/24/36/48/54/60/64/68/70/72/74 全部硬检查点。
- T+72–74 为 `SUBMISSION_FREEZE`，禁止修改数学模型。
- Dashboard 使用 GREEN/YELLOW/RED；RED 时输出 STOP DOING / KEEP DOING / MUST FINISH NEXT。

## 8. Visualization System

`plot.py` 统一读取 `configs/plotting.yaml`，支持要求的 20 类基础图形 dispatch，输出 300 dpi PNG、PDF 和 `figures/source/*.csv`，并登记 figure metadata。`plot_lint.py` 检查单位、caption、源数据、脚本、重复 ID、孤儿/未引用图、分辨率和文件名。

## 9. Paper Linter

- 语义结构：摘要、关键词、问题、假设、符号、模型、求解/结果、验证、模型评价、结论、AI 声明、参考文献、附录。
- 数字：论文标签数字与 CSV/JSON summary results 对账，避免把预测明细误判为 summary metric。
- 符号：同一符号多义检测。
- 引用：登记缺失与未核验引用；离线不能验证时只标 `NEEDS_MANUAL_VERIFICATION`。
- 图表：正文引用与 registry 对账。
- 语言：无 metric/baseline/confidence/experiment 支撑的空洞优越性表达标记为 `UNSUPPORTED_CLAIM`。
- 摘要：方法、数值、表现、创新和正文数字复现检查。

## 10. AI Disclosure System

已切换到官网《人工智能工具使用规定（2026年试行）》URL。新日志写入 ID、provider、model/version、类别、输入/输出文件、prompt excerpt/hash、采纳情况、人工修改、核验方法/证据、reviewer 和 notes，同时兼容旧记录。

`model_brainstorming`、`mathematical_derivation`、`data_analysis`、`algorithm_design`、`result_interpretation` 与兼容类别 `CORE_ANALYSIS` 均要求人工核验。UNKNOWN 模型/版本进入 `NEEDS_MANUAL_CONFIRMATION`，不伪造版本。

披露生成器输出 10 项详情、未采纳建议汇总、新旧声明兼容文件。只有 pandoc 真实成功并生成合法 PDF 时才保留 PDF。

## 11. Evidence Graph and Experiment Value Control

`paper/evidence_graph.json` 统一登记 Problem/Input/Assumption/Model/Script/Experiment/Result/Figure/Table/Claim/Section。关键 claim 必须具有 result、experiment、script、input 上游，并核验 input SHA-256。

实验新增 hypothesis、expected information gain、estimated runtime、decision affected、type、improvement 和 meaningful threshold。T+48 后默认阻断低价值实验；同一模型连续三次 tuning 改善低于阈值后停止，override 必须记录理由。

## 12. Tests Actually Executed

实际环境：Python 3.13.9；matplotlib 3.10.6。

执行记录：

1. `python -m unittest discover -s tests -v`：30/30 PASS。
2. `python -m compileall -q scripts tests`：PASS。
3. `python scripts/smoke_test.py`：PASS，第一轮基础设施与安全阻断未回归。
4. `python scripts/round2_smoke_test.py`：最终 PASS。
5. `python scripts/final_gate.py`（主仓库）：FAIL，符合 `INIT` 空项目的安全预期。

首次 Round 2 smoke 曾真实 FAIL：摘要标题布局无法识别，且数字一致性检查把多行 prediction table 当作 summary metrics。修复摘要 fixture 和 metric 读取规则后重新执行，最终 synthetic summary 为：

```text
baseline_return_code = 0
review_hard_veto = false
paper_lint_errors = 0
synthetic FINAL_GATE = PASS
```

## 13. PASS / FAIL

- Round 2 engineering upgrade tests：**PASS**。
- Synthetic end-to-end workflow：**PASS**，七个 gate 全部 PASS。
- 主仓库 submission readiness：**FAIL（预期且正确）**。当前仍为 `INIT`，没有正式题目、核心 claims、实验、论文、签核、最终文档和支撑 archive，不允许进入 `FINAL`。

## 14. Known Limitations

- Reviewer 是确定性内部检查器，不能替代数学专家人工审阅。
- Citation linter 不自动声称 DOI/title 已验证；当前离线检查必须人工补证。
- Paper linter 直接检查 Markdown/LaTeX/TXT source；PDF/DOCX 的语义、页数和视觉排版仍需人工/专用工具核验。
- Final Gate 依靠人工 attestation 确认正文从第四页开始、不超过 30 页和匿名等视觉规则。
- `check_reproducibility.py` 校验成功实验记录、输入哈希和输出存在性；完整 clean rerun 仍应在提交前单独执行。Round 2 synthetic smoke 已真实执行 baseline。
- 通用 plot dispatch 不代替 problem-specific GIS、复杂网络布局或专业统计图的人工审查。
- Catalog 是通用候选知识，不包含伪造引用；具体赛题仍需加入可核验理论/文献证据。

## 15. Dependencies

- Python 3.11–3.13。
- matplotlib >=3.8,<4（统一绘图；本次实测 3.10.6）。
- 其余核心检查使用标准库。
- pandoc 为可选依赖，仅用于真实生成 AI 详情 PDF；未安装或转换失败时不会伪造 PDF。

## 16. Manual Steps Still Required

1. 赛题发布后再次检查官网、本赛区、本校和提交系统通知。
2. 录入并哈希正式题目，完成 problem framing。
3. 由团队选择、修改、执行和验证候选模型；AI 不能代替最终判断。
4. 为真实 claims/results/figures/references 建立证据链。
5. 人工核对符号、数学推导、论文视觉排版、匿名、页数和附件。
6. 逐项复核 AI 核心工作，确认声明用途，并真实生成/打开 `AI工具使用详情.pdf`。
7. 配置最终论文与 ZIP/RAR 路径，签署有证据的 attestations。

## 17. Competition-day Command Sequence

```powershell
$env:PYTHONUTF8 = '1'
python scripts/smoke_test.py
python scripts/init_contest.py
python scripts/start_competition.py --problem-id 2026-A --problem-file data/raw/problem.pdf --actor team-member
python scripts/contest_status.py
python scripts/recommend_models.py --input problem/model_request.json
python scripts/run_experiment.py --help
python scripts/plot_lint.py
python scripts/reviewer.py --mode DEEP_REVIEW
python scripts/paper_lint.py
python scripts/result_consistency.py --paper paper/manuscript.md
python scripts/evidence_check.py
python scripts/check_ai_review.py
python scripts/generate_ai_disclosure.py
python scripts/final_gate.py
python scripts/final_gate.py --promote
```

## 18. Actual Repository Tree

以下为升级后实际项目树，省略 `.git/`、缓存、IDE 元数据和测试临时目录 `tests/.work/`；保留 synthetic artifacts：

```text
CUMCM_2026/
├─ .agents/skills/
│  ├─ cumcm-problem-framing/
│  ├─ cumcm-model-design/
│  │  └─ references/model_catalog/        # 原 16 张 family cards，保留
│  ├─ cumcm-paper-architect/
│  ├─ cumcm-audit-debug/
│  └─ cumcm-retrospective/
├─ audit/
│  ├─ round2_gap_analysis.md
│  ├─ audit_report.md
│  ├─ compliance_report.md
│  ├─ reproducibility_report.md
│  └─ final_gate_report.{md,json}
├─ configs/
│  ├─ contest_schedule.yaml
│  └─ plotting.yaml
├─ data/{raw,processed}/
├─ experiments/
├─ figures/
├─ knowledge/
│  ├─ model_catalog/
│  │  ├─ index.yaml
│  │  ├─ build_catalog.py
│  │  ├─ regression/models.yaml
│  │  ├─ time_series/models.yaml
│  │  ├─ machine_learning/models.yaml
│  │  ├─ clustering/models.yaml
│  │  ├─ evaluation_mcda/models.yaml
│  │  ├─ optimization/models.yaml
│  │  ├─ multiobjective/models.yaml
│  │  ├─ graph/models.yaml
│  │  ├─ mechanism/models.yaml
│  │  ├─ stochastic/models.yaml
│  │  └─ data_processing/models.yaml
│  └─ rubric/reviewer_rubric.yaml
├─ logs/
│  ├─ ai_usage.jsonl
│  ├─ decision_log.md
│  └─ experiment_log.csv
├─ models/
├─ paper/
│  ├─ ai_usage_declaration.md
│  ├─ ai_usage_statement.md
│  ├─ claim_registry.csv
│  ├─ evidence_graph.json
│  ├─ figure_registry.csv
│  └─ reference_registry.csv
├─ problem/
├─ references/
│  ├─ cumcm_2026_rules.md
│  ├─ model_catalog/index.md
│  └─ visualization_guidelines.md
├─ results/
├─ scripts/
│  ├─ check_ai_review.py
│  ├─ check_reproducibility.py
│  ├─ contest_status.py
│  ├─ evidence_check.py
│  ├─ final_gate.py
│  ├─ generate_ai_disclosure.py
│  ├─ hash_inputs.py
│  ├─ init_contest.py
│  ├─ log_ai_usage.py
│  ├─ paper_lint.py
│  ├─ plot.py
│  ├─ plot_lint.py
│  ├─ project_lib.py
│  ├─ recommend_models.py
│  ├─ result_consistency.py
│  ├─ reviewer.py
│  ├─ round2_smoke_test.py
│  ├─ run_experiment.py
│  ├─ smoke_test.py
│  ├─ start_competition.py
│  └─ update_state.py
├─ src/
├─ support_materials/
│  ├─ AI工具使用详情.md
│  └─ manifest.md
├─ tests/
│  ├─ artifacts/round2_smoke_test/
│  │  ├─ problem/ data/ models/ src/ results/
│  │  ├─ figures/{F01.png,F01.pdf,source/F01.csv}
│  │  ├─ paper/ audit/ logs/ workflow/ support_materials/
│  │  └─ smoke_summary.json
│  ├─ fixtures/
│  ├─ test_infrastructure.py
│  ├─ test_ai_gate.py
│  ├─ test_evidence_graph.py
│  ├─ test_model_recommender.py
│  ├─ test_paper_lint.py
│  ├─ test_plot_lint.py
│  ├─ test_reviewer.py
│  ├─ test_schedule.py
│  └─ test_symbol_lint.py
├─ workflow/
│  ├─ WORKFLOW.md
│  ├─ compliance_review.json
│  ├─ final_attestations.json
│  ├─ final_gate_config.json
│  ├─ rescue_plan.md
│  └─ state.json
├─ AGENTS.md
├─ README.md
├─ DEPLOYMENT_REPORT.md
├─ ROUND2_UPGRADE_REPORT.md
├─ environment.yml
└─ requirements.txt
```
