# Round 2 Repository Gap Analysis

审计日期：2026-09-04（Asia/Shanghai）

## 1. 审计范围与判定口径

本次只读审计覆盖 `AGENTS.md`、`.agents/skills/`、`workflow/`、`scripts/`、`tests/`、`logs/`、`references/`、`knowledge/`、`paper/`、`audit/`，并检查现有模型卡、工作流、状态机、最终门禁、实验记录、AI 使用记录、论文证据契约和故障注入测试。

状态含义：

- `EXISTS_AND_GOOD`：已有实现能满足 Round 2 的主要要求，可直接复用。
- `EXISTS_BUT_WEAK`：已有基础正确，但 schema、覆盖面、自动化或测试不足。
- `MISSING`：未发现对应实现。
- `CONFLICT`：现有实现或缓存与 Round 2/当前官方规则冲突。
- `UNKNOWN`：仅凭当前仓库或可访问证据不能可靠判定。

## 2. 现有能力

| 能力 | 状态 | 证据与结论 |
|---|---|---|
| 五个 CUMCM Agent Skills | `EXISTS_AND_GOOD` | `.agents/skills/` 下 problem framing、model design、paper architect、audit/debug、retrospective 职责清晰，均有输入、输出、gate 和回退规则。 |
| 状态机与阶段路由 | `EXISTS_AND_GOOD` | `workflow/WORKFLOW.md` 与 `workflow/state.json` 已实现从 `INIT` 到 `FINAL`/`RETROSPECTIVE` 的可审计状态机。 |
| 基础模型选择原则 | `EXISTS_AND_GOOD` | `cumcm-model-design/SKILL.md` 已要求从机制和数学结构出发，并比较 baseline/main/backup，明确禁止为外观堆叠模型。 |
| 模型知识卡 | `EXISTS_BUT_WEAK` | 已有 16 个 family-level Markdown 卡，但不是逐模型结构化 catalog，字段和覆盖粒度不足。 |
| 实验执行与复现日志 | `EXISTS_AND_GOOD` | `scripts/run_experiment.py` 记录 seed、输入哈希、命令、环境、指标、输出和 return code；`check_reproducibility.py` 可检查成功实验。 |
| 决策日志 | `EXISTS_AND_GOOD` | `logs/decision_log.md` 已存在，模型 Skill 要求记录选择、证据和备选。 |
| 论文证据链契约 | `EXISTS_BUT_WEAK` | `paper/claim_registry.csv`、`figure_registry.csv` 与 `evidence_contract.md` 已建立 claim-to-evidence 思路，但没有统一 JSON 图、结果节点和输入哈希闭环。 |
| AI 使用日志与人工复核阻断 | `EXISTS_BUT_WEAK` | 已有 `log_ai_usage.py`、`check_ai_review.py`、`generate_ai_disclosure.py`，但字段少于 Round 2 schema，分类和 UNKNOWN 模型处理不足。 |
| 最终门禁 | `EXISTS_BUT_WEAK` | `final_gate.py` 已安全阻断空项目，并检查 P0/P1、复现、AI pending、claim、figure、reference、文档和人工签核；尚未拆成七个命名 gate，未接入 paper/plot/evidence lint。 |
| 当前规则缓存 | `CONFLICT` | `references/cumcm_2026_rules.md` 与 `workflow/compliance_review.json` 仍指向 2025 AI 规定。官网已发布 2026 AI 规定，自 2026-09-01 起试行；旧 URL 当前返回 404。 |
| 基础测试 | `EXISTS_AND_GOOD` | `tests/test_infrastructure.py` 有 10 类基础设施/故障注入测试，但 Round 2 指定测试均缺失。 |
| 可视化规范 | `EXISTS_BUT_WEAK` | `references/visualization_guidelines.md` 原则正确，但没有统一配置、绘图 CLI、源数据自动保存和 lint。 |

## 3. Round 2 模块差距

| 模块 | 状态 | 缺口 |
|---|---|---|
| 1. Mathematical Model Knowledge Engine | `EXISTS_BUT_WEAK` | 缺 `knowledge/model_catalog/index.yaml`、逐模型完整 schema、结构化推荐器和候选报告。现有 16 张 family 卡应保留并作为解释性入口。 |
| 2. Internal Reviewer Rubric | `MISSING` | 缺明确标注为非官方的 100 分 rubric、hard veto、三 reviewer、三种 review mode、分歧检测。 |
| 3. 74-hour Scheduler | `EXISTS_BUT_WEAK` | 有 `start_competition.py` 负责题目注册，但没有 contest clock、checkpoint、rescue mode 和 dashboard。不能覆盖或改变其 source hashing 职责。 |
| 4. Scientific Visualization Engine | `EXISTS_BUT_WEAK` | 缺 `configs/plotting.yaml`、统一 `plot.py`、`plot_lint.py` 和扩展 figure registry schema。 |
| 5. Automatic Paper Linter | `MISSING` | 缺结构、数字、符号、引用、图表、语言和摘要自动检查；现有 final gate 只做 registry 存在性/人工签核。 |
| 6. 2026 AI Disclosure | `CONFLICT` | 基础能力存在，但依据过期；缺 2026 schema、固定声明位置/文案、prompt hash、provider/version、verification evidence、未采纳建议汇总和 UNKNOWN 确认。 |
| 7. Evidence Graph Upgrade | `EXISTS_BUT_WEAK` | 缺 `paper/evidence_graph.json` 和机器可验证的 Problem→…→Section 节点/边；`evidence_check.py` 不存在。 |
| 8. Experiment Value Control | `MISSING` | `run_experiment.py` 未要求 hypothesis、information gain、runtime、decision affected，也没有 T+48 和三次低收益停止规则。 |
| 9. Competition Dashboard | `MISSING` | 缺状态聚合、P0/P1、claims、figures、AI review 和 RED 三段行动建议。 |
| 10. Final Gate Upgrade | `EXISTS_BUT_WEAK` | 现有单层 checks 需要在保持 API 兼容的前提下归入七个 gate，并接入新增 linter。 |
| 11. Round 2 Tests | `MISSING` | 指定的 8 个测试文件均不存在。 |
| 12. Synthetic E2E Smoke Test | `MISSING` | 现有 `smoke_test.py` 只检查基础设施；没有合成问题的全链路执行与独立 artifacts。 |
| 13. Documentation | `EXISTS_BUT_WEAK` | README 只有基础 quick start；缺 practice/competition/review/final 模式和新增真实命令。 |
| 14. Upgrade Report | `MISSING` | 缺 `ROUND2_UPGRADE_REPORT.md`。 |

## 4. 重复能力与接口冲突

1. `scripts/start_competition.py` 已负责官方题目登记和哈希；新增 `init_contest.py` 只应初始化时钟并可选择调用/兼容 source registration，不应复制或取代其逻辑。
2. `scripts/check_ai_review.py` 已被 `final_gate.py` 导入；升级必须保留 `find_pending(path, include_all=False)` 的兼容接口。
3. `paper/claim_registry.csv` 当前 schema 与 Round 2 示例 schema 不同。不能删减已有 `claim_text`、`importance`、`evidence_files`、`human_review_status` 等字段，应采用向后兼容的超集。
4. `paper/figure_registry.csv` 当前使用 `claim/source_script/source_data`；Round 2 使用 `claim_id/script/input_data/output_file/...`。应保留旧列并增加新列，读取器同时接受别名。
5. `paper/ai_usage_statement.md` 已被 final gate 配置要求；Round 2 要求 `paper/ai_usage_declaration.md`。迁移期应同时生成两个文件，旧文件作为兼容副本，待人工确认后再决定是否弃用。
6. `audit/issues.json` 已是 P0/P1 的统一来源；reviewer 和 linter 应输出问题但不得静默覆盖现有审计记录。
7. `.agents/.../model_catalog/*.md` 是 Skill 的 progressive disclosure 资产；新 YAML catalog 应新增在 `knowledge/`，不能移动或删除旧卡。

## 5. Schema 迁移

| 文件 | 迁移动作 |
|---|---|
| `logs/ai_usage.jsonl` | 读取兼容旧字段；新记录写入 Round 2 完整字段。`adopted` 兼容 `yes/no/partial` 和布尔/`partial`。 |
| `logs/experiment_log.csv` | 在末尾增加 hypothesis/value-control 字段；读取器按列名兼容旧日志。 |
| `paper/claim_registry.csv` | 扩展为旧 schema 与 Round 2 provenance 字段的超集；不得丢失历史行。 |
| `paper/figure_registry.csv` | 扩展为旧列与 Round 2 metadata 的超集；lint 同时接受旧/新 source 列。 |
| `workflow/state.json` | 保持 schema_version 1 可读；dashboard 只读取，不手动推进状态。 |
| `workflow/final_gate_config.json` | 升级 schema，增加 gate/linter/submission archive 配置，同时保留原键。 |
| `workflow/compliance_review.json` | 更新为 2026 AI 官方 URL，并记录本次核验时间与仍需人工确认的本校/赛区要求。 |

## 6. Migration Plan

1. 先新增共享 schema/读取工具与结构化 model catalog，不改变五个 Skills 和现有状态机。
2. 实现结构驱动 model recommender，并用反例测试约束“深网优先”和“启发式优先”。
3. 新增内部 reviewer rubric、reviewer engine 和 hard veto；明确其非官方属性。
4. 在 `start_competition.py` 旁新增 contest clock/schedule/dashboard，保持题目登记入口可用。
5. 新增统一 plotting config/CLI/lint，扩展但不破坏 figure registry。
6. 新增 paper/result/evidence lint，共享结构化 issue schema；未知引用只能标记人工核验。
7. 原位升级 AI logger/disclosure/checker，生成新旧声明路径并更新 2026 合规缓存。
8. 扩展实验日志和价值控制，T+48 后默认拒绝低价值实验，但保留显式、可审计的 P0 修复通道。
9. 将现有 final gate checks 分组为七个 gate，保持 `check_project(root)` 与 `--promote` 兼容。
10. 增加指定单测和独立 synthetic smoke workspace；真实执行后记录准确结果。
11. 最后更新 README，并从实际文件和真实命令生成 `ROUND2_UPGRADE_REPORT.md`。

## 7. 官方证据与未决事项

- 已于 2026-09-04 访问并核对官网《参赛规则（2026年修订稿）》与《论文格式规范（2026年修订稿）》。
- 已定位并访问官网《人工智能工具使用规定（2026年试行）》：2026-08-03 发布，2026-09-01 起试行，取代不一致的旧规定。
- 官网首页明确赛题于 2026-09-10 18:00 发布；公开的 2026 第一次通知内容及高校通知一致给出结束时间 2026-09-13 20:00，即 74 小时。
- `UNKNOWN`：本校、赛区和最终提交系统可能有附加要求，必须由团队在赛前及赛题发布后人工复核。
- 本内部 reviewer rubric 不是、也不得表述为全国组委会官方统一评分标准。
