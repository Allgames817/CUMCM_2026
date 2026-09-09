# CUMCM 2026 使用手册：逐步 Prompt、产出与人工审核

编写日期：2026-09-10。适用仓库：`F:\CUMCM_2026`。本手册是操作说明，不代表比赛已经启动、模型已经验证或团队已经批准。

## 使用方式

下面的 Prompt 发给此仓库中的 Agent。将 `【……】` 替换成真实信息，每次发送当前一步即可。Agent 读取对应技能并执行，团队检查产物，再决定是否推进。代码块中标注为 Prompt 的是聊天指令；标注为 PowerShell 的才是终端命令。

建议由一名队员负责题意与数学、一名负责代码与实验、一名负责论文与证据；关键结论交叉复核。审核人必须是实际审核的队员，不需要每项都三人签字。比赛中的队外交流限制以官网规则为准。

本手册使用现有专业技能规定输出和审核边界。提到的路径均相对于仓库；标有“建议新增”的文件名是操作建议，并非已经存在。技能是执行说明，阶段脚本负责登记与有限检查；系统没有一个能自动保证全部解题正确的一键命令。

## 当前起点与官方信息

此前本会话核查时，状态为 `INIT`，正式赛题、模型、结果和正文为空。完整性检查和冒烟检查通过；完整 pytest 得到 25 通过、19 个临时目录权限失败，沙箱外复测未获授权，因此完整测试尚未确认通过。不要将这些测试结果解释成竞赛模型验证结果。

2026-09-10 查到的[官网公告](https://www.mcm.edu.cn/)写明赛题于 **2026-09-10 18:00（北京时间）**发布。实际开赛、截止、摘要/哈希提交、文件上传等节点应分别从最新通知与参赛系统确认，不能混用。

现行[AI 使用规定（2026年试行）](https://www.mcm.edu.cn/html_cn/node/fef94648f2836ab6cc81586f4c38512b.html)要求团队主导核心建模与分析，并逐项人工核实 AI 参与内容；AI 工具使用声明放在参考文献之前，使用详情 PDF 放入支撑材料。仓库旧缓存引用 2025 版，需按现行原文重新映射；浏览官网不等于仓库规则快照和人工复核已经完成。

## Step 0：让 Agent 接管流程记录

**Prompt**

```text
请使用 $cumcm-orchestrator 组织本仓库的比赛工作流。
先读取 AGENTS.md、workflow/state.json、workflow/stage_gates.json、任务板、
阻塞项、决策记录和比赛时钟，报告当前真实进度。
团队分工：【填写三名队员与职责】。
后续按专业技能执行，每一步交付文件、证据、实际运行结果、人工待审项和下一步。
所有 AI 核心工作写入 logs/ai_usage.jsonl，保留真实交互与失败记录。
阶段推进前检查技能质量门和脚本门禁；需人工确认的事项列出具体文件和问题。
审批必须来源于我们的明确反馈，并绑定当前文件哈希。普通执行步骤可连续完成。
现在先完成启动检查与任务安排，不开始没有正式输入的解题工作。
```

**产出：**更新 `logs/task_board.md`、`logs/blockers.md`，必要的决策与 AI 日志；保持符合事实的当前状态。

**人工审核：**分工是否可行、目录是否正确、是否有未保存工作、队员是否能运行环境与打开 PDF。将可工作的仓库版本做好备份；不要把赛中内容发布到公开交流平台。

**过关：**明确当前步骤、执行环境和阻塞项。若测试受权限限制，应明确记录并在团队有权限的环境复测，不能写成测试通过。

## Step 1：保存规则、核验要求与比赛时钟

**文件摆放：**

```text
compliance/source_snapshot/实际获取日期/
  participation_rules_2026.pdf
  ai_usage_rules_2026.pdf
  paper_format_2026.pdf
  competition_notice_2026.pdf
  problem_release_notice_2026.html
```

这些是建议文件名。保存真实下载文件或网页，保留网址与获取时间；地方赛区通知也保存，但不得将其误标为全国官网文件。

**Prompt**

```text
请使用 $cumcm-ai-disclosure 和 $cumcm-orchestrator 完成规则准备。
读取 compliance/source_snapshot/ 中的正式文件，并检查竞赛官网最新通知。
逐项提取参赛规则、AI 使用规定、论文格式、匿名、支撑材料和各提交时间节点，
给出原文位置、官方 URL、本地路径、获取时间及 SHA-256。
建立 compliance/rules/current.json 的待审元数据与要求映射；若多份来源，
用清单逐项记录并确保 current.json 的快照路径及哈希对应实际文件。
不要将人工状态设为 verified，先列出需我们核对的具体条款。
核实后按我们确认的带时区起止时间，使用 competition_clock.py configure 配置时钟。
将比赛结束、哈希提交、文件上传等不同截止时间分别记录在任务板。
```

**产出：**真实快照、`compliance/rules/current.json` 待审记录、`workflow/compliance_review.json`；时间确认后更新 `logs/competition_clock.json`。

**人工审核：**版本及适用日期是否正确；有没有漏掉赛区补充要求；时区与各截止时间；AI 声明位置、附件要求、匿名范围、页数和大小限制。

**过关：**人工审核真实完成后才记录 `official_rules` 批准，核验人/时间/哈希齐全。题目摄入后需进行 `post_release` 复核，时间应晚于题目摄入。本步骤不提前将整个工作流推进到 `COMPLIANCE_READY`。

## Step 2：比较题目、确认选题、登记原始输入

将官网赛题 PDF 和原始附件放入 `data/raw/`，保留原文件；清洗、转换结果后续放 `data/processed/`。题目比较可先读多个候选，正式摄入时绑定团队选定题号。

**Prompt**

```text
请使用 $cumcm-problem-framing 和 $cumcm-orchestrator 检查 data/raw/ 中的官方题目。
先核对附件完整性、可读性与来源。如果尚未选题，按题意清晰度、数据条件、
团队能力、可完成性和风险比较候选题，给出有题目依据的建议，等我们确定题号。
如果我们已确认题号，就使用 scripts/start_competition.py 登记题目和全部附件哈希，
再核对 source_manifest，并通过 update_state.py 进入 PROBLEM_RECEIVED。
随后复核赛题发布后的官方约束，按真实审核情况更新 post_release 规则记录。
暂不选定求解算法。
我们确认的题号：【题号；尚未确定则写待选】。
```

**产出：**原始文件、`problem/source_manifest.json`、摄入记录与 `PROBLEM_RECEIVED` 状态；选题比较可写入 `problem/problem_selection.md`（建议新增）。

**人工审核：**题号、本科/专科组适用性、PDF 页数、全部附件、来源与队员分工是否匹配。

**过关：**团队选题明确且所有必要文件可读；缺失附件不得假装已读取。`start_competition.py` 本身登记输入但不推进阶段，需要后续状态命令。

## Step 3：形成问题规格

**Prompt**

```text
请使用 $cumcm-problem-framing 读取已登记赛题、全部附件与现行约束。
逐问列出要求的答案形式、输入、已知量、未知量、参数、约束、目标及数据需求；
建立含类型、单位、取值域和来源的变量表，画出各问依赖关系。
明确区分 FACT、ASSUMPTION、AI_SUGGESTION，并给假设编号。
逐条对照原文检查覆盖，列出歧义、隐藏条件和不同解释的影响。
按技能输出五份问题规格文件，提交给我们审核，不在此阶段选算法或编写求解代码。
```

**产出：**`problem/problem_spec.md`、`variables.md`、`subproblem_graph.md`、`data_requirements.md`、`risk_register.md`。

**人工审核：**每问是否完整回答原要求；是否把建议误当事实；符号和单位；边界条件；上下游小问是否用到尚不存在的结果；高风险歧义应如何解释。

**过关：**覆盖完整、歧义明确处理，并记录 `problem_interpretation` 审核；通过门禁后进入 `PROBLEM_FRAMED`。这五份文件以后是建模依据，题意修改必须同步下游。

## Step 4：检查数据，检索有出处的知识

**Prompt**

```text
请先使用 $cumcm-data-experiment 对已批准题目所需数据做检查：
字段、单位、样本量、缺失、重复、异常、时间/个体边界和来源，输出问题清单。
再使用 $cumcm-knowledge-retrieval 的 RETRIEVAL_MODE，按问题机制、数学结构、
约束与实际数据检索教材、已审核卡片和适合的论文表达模式。
每条建议给出处、页码/章节、适用假设、失效条件和与本题的差异。
记录 knowledge/retrieval_record.json；无合格命中就明确记录缺口。
解析失败时回到原始 PDF 核查；未核验 OCR 公式不能直接当依据。
新增外部数据先列出来源、必要性、许可与口径，交团队审核。
```

**产出：**`knowledge/retrieval_record.json`；数据质量报告和数据字典（建议 `data/processed/data_profile.md`、`data_dictionary.md`）；必要来源登记。

**人工审核：**缺失值含义、异常是否应保留、时间/单位是否一致；检索来源是否支持结论；历史论文假设能否适用；外部数据是否必要且符合现行规则。涉及实质外部数据记录 `external_data` 审核。

**过关：**数据风险可解释，检索结论能回到原始出处。不额外推进状态；通常保持 `PROBLEM_FRAMED`。

## Step 5：设计 baseline、主模型与备选模型

**Prompt**

```text
请使用 $cumcm-model-design，基于已批准的问题规格、数据检查和检索结果建模。
每问比较 baseline、main、backup，解释保留或放弃的原因。
给出假设、公式推导、参数估计、约束、边界、求解方案、复杂度和局限性。
预先定义比较条件、评价指标、通过标准及适用的验证实验。
不适用的验证项目写明理由，不为凑模型数量堆叠方法。
输出各问模型文档、选择矩阵、实验计划，并记录关键决策。
提交假设和选模供人工审核，不把尚未执行的比较写成结果。
```

**产出：**`models/qN_model.md`、`models/model_selection_matrix.md`、`experiments/experiment_plan.md`、决策记录。

**人工审核：**关键方程能否自己解释/复推；维度一致；假设有无违背题目；参数是否可估计；baseline 是否公平；备选方案是否可落地；验证标准是否可测量。

**过关：**记录 `modeling_assumptions` 与 `model_selection` 审核，规格足够实施后进入 `MODEL_CANDIDATES_READY`。备选是退路，不要求全部实现。

## Step 6：跑通 baseline

**Prompt**

```text
请使用 $cumcm-data-experiment 实现已批准的 baseline。
源程序放 src/；预处理写明规则，保持 data/raw/ 原样。
先用边界和可手算小例子检查实现，再运行真实输入。
通过 scripts/run_experiment.py 记录运行：实验/题号、角色、假设、决策 ID、
代码、输入、参数、随机种子、环境、输出和实际指标。
随机库显式使用 CUMCM_RANDOM_SEED；每次运行使用新的输出路径。
登记结果及依赖；失败与部分输出如实保留，不当成成功证据。
```

**产出：**baseline 源代码、必要预处理脚本、`results/` 数值输出、`experiments/registry.json`、`logs/experiment_log.csv`、证据节点。

**人工审核：**手算样例与代码结果是否一致；读入行列是否正确；单位、符号方向、约束；各问至少是否有一个可解释的基础答案。

**过关：**baseline 实际成功执行且结果登记完整，进入 `BASELINE_READY`。

## Step 7：主模型与核心结果

**Prompt**

```text
请使用 $cumcm-data-experiment 实施已批准的主模型并登记真实运行，
通过合法阶段推进进入 MAIN_MODEL_RUNNING。
在可比数据、指标与合理计算预算下对照 baseline，报告收益、代价与失败情况。
优化问题检查约束残差、可行性、收敛及最优性证据；只得到可行解时如实表述。
如果主模型不稳定或时间不足，给出启用已批准 backup 的证据和影响。
形成各问核心结果汇总并提交人工核验；证据齐全后再进入 CORE_RESULTS_STABLE。
```

**产出：**主模型代码、运行记录、真实结果与对照；`results/core_results_summary.md`（建议新增），重要结果关联实验 ID。

**人工审核：**结果数量级与现实含义；目标有无算反；是否违反约束；是否真的优于 baseline；是否挑选有利运行；全部题目输出是否覆盖。

**过关：**核心结果稳定并有来源，记录 `headline_results` 审核。更改重要假设或模型选择时重新审查对应决定。

## Step 8：验证、敏感性、稳健性与误差分析

**Prompt**

```text
请使用 $cumcm-data-experiment 按预先批准的实验计划做科学验证。
按题型选择适用项目：预测的数据划分和泄漏检查、优化的可行性/残差、
数值模型的步长或网格稳定性，以及敏感性、稳健性和误差分析。
逐项报告事先标准、实际结果、通过/失败/不适用及原因。
失败时定位原因并路由修复，保留失败证据；标准修改要说明理由并重新审核。
把结果可支持和不能支持的结论写清楚，提交核验。
```

**产出：**验证实验及数值输出、更新的实验计划与注册表、`results/validation_summary.md`（建议新增）。

**人工审核：**验证是否真正挑战模型；训练/测试是否泄漏；扰动区间是否现实；结果不稳定的参数；结论是否超出数据范围。

**过关：**相关验证有证据，失败得到修复或明确收缩结论，不适用项有理由；进入 `VALIDATION_READY`。程序成功退出并不等于模型验证通过。

## Step 9：建立论文证据结构，制作图表

**Prompt**

```text
请先使用 $cumcm-paper-architect，为每个核心结论分配 claim ID，
将论断连接到结果、实验、代码、模型、假设和决策，制定论文大纲及图表计划。
再使用 $cumcm-visualization，从已登记结果生成有论证作用的图表，
保留绘图脚本、数据/脚本哈希、单位、图注和正文用途，并检查实际导出效果。
最后同步证据图、图表/数字/引用注册表，运行 check_evidence.py --strict。
缺少证据的论断退回补实验；摘要等核心数字必须可追溯。
```

**产出：**`paper/paper_outline.md`、`evidence_graph.md`、`claim_registry.csv`、`artifact_registry.json`、`figure_plan.md`、`table_plan.md`；`paper/figures.json` 等注册表；`figures/` 图件和 `src/` 绘图脚本。

**人工审核：**每图回答哪个问题；图轴、单位、图例、误差含义；缩到论文尺寸后是否清楚；图表与结果一致；摘要候选数字能否找到原始结果。

**过关：**核心论断可追溯且图表绑定当前结果，进入 `PAPER_ARCHITECTED`。探索图可以更早产生，最终证据图需稳定结果。

## Step 10：形成完整论文与可查看文档

**Prompt**

```text
请以 $cumcm-paper-architect 管理论文证据，按已批准大纲和现行格式要求形成完整初稿。
正文必须说明假设、模型推导、算法实现、结果、验证、局限及各问答案。
只引用已有证据与核实来源；核心结果稳定后撰写摘要。
维护数字、符号、引用和图表注册；创新表述必须给证据并单独提交审核。
使用团队选定的写作格式【Word 或 LaTeX】，调用适用文档工具生成可打开的 PDF，
逐页检查公式、分页、字体、图表、引用和匿名要求。
文稿与 AI 声明位置遵照 current.json 的已核验规则。
```

**产出：**论文源文件（如 `paper/main.tex` 或 `paper/manuscript.docx`）和 `paper/draft.pdf`，这些文件名为建议；更新证据注册表。

**人工审核：**逐问答案是否明确；推导能否解释；正文是否与代码一致；摘要数字与正文一致；引用真实且支持句子；局限是否坦诚；所有 AI 核心内容是否已人工核实。使用创新表述时记录 `innovation_claim` 审核。

**过关：**完整文稿及 PDF 实际生成、审阅并同步，进入 `DRAFT_READY`。只有大纲文件存在不意味着完整初稿完成。

## Step 11：质量评审与高价值改进

**Prompt**

```text
请使用 $cumcm-reviewer 评审当前完整稿、实验和证据注册表。
从题意、模型、论证、验证、结果价值与表达评估，给出有证据的优缺点。
只排最值得修的三项，说明依据、预期价值、成本、负责技能和验收方法。
区分官方标准与内部判断，不保证奖项、不编造官方评分。
正确性风险立即交 audit-debug。提交修复优先级，等团队确定后实施。
```

**产出：**`review/reviewer_report.md`、`review/scorecard.json`、`review/improvement_queue.md`。

**人工审核：**前三项是否值得剩余时间；是否会引入新风险；是否影响关键结论；哪些低价值修改应放弃。

**过关：**记录 `reviewer_priorities` 审核后进入 `REVIEWED`；实质修改完成后重新检查受影响结果、图表、摘要和评审结论。

## Step 12：正确性审计与实际复跑

**Prompt**

```text
请使用 $cumcm-audit-debug 审计当前版本，先记录被审计文件的哈希与 Git 状态。
核对题意、公式/单位、实现、数据处理、验证、引用与论文数值。
运行 audit_lint.py、check_evidence.py --strict 和 check_reproducibility.py。
另外在独立的新输出目录实际复跑关键实验，按事先数值容差对照结果，
记录命令、环境、输入哈希、耗时、实际差异与失败。
check_reproducibility.py 仅检查记录/文件，不可用其 PASS 代替实际复跑。
输出四份审计文件，逐条列明 P0/P1/P2、证据、负责技能和验证方法。
先运行检查脚本，再汇总最终复现报告，避免脚本覆盖实际复跑结论。
```

**产出：**`audit/audit_report.md`、`issues.json`、`reproducibility_report.md`、`compliance_report.md`，以及独立复跑输出。

**人工审核：**核心方程与代表结果交叉核算；复跑差异是否超容差；是否漏问；有没有未解释失败；是否把空问题表当成审计通过。

**过关：**不存在未解决 P0 才可进入 `AUDITED`；最终提交前关键 P1 也需解决、实际复跑成功。发现问题按下方“返工 Prompt”修复再审计。

## Step 13：最终 AI 披露与合规核对

**Prompt**

```text
请使用 $cumcm-ai-disclosure 核对真实 AI 日志、人工修正记录和 post_release 规则快照。
先检查日志缺失、未核验核心工作、规则/文件哈希过期等问题，逐项列出。
仅依据真实记录与当前规则生成 AI 工具使用声明、详情说明及要求的 PDF。
更新规则要求到交付物的映射，核对匿名、文件格式、附件代码和提交材料。
输出供人工审阅的最终披露版本；我们确认后才登记 ai_disclosure 审核。
如源日志或规则变化，重新生成并复核披露。
```

**产出：**`paper/ai_usage_statement.md`、`support_materials/AI工具使用详情.md` 与 `.pdf`、`compliance/ai_usage/` 状态，正文对应声明与支持清单。

**人工审核：**工具/型号/用途真实；核心推导与代码使用有无遗漏；人工修改与核验是否真实；声明位置正确；本次规则快照与人工复核未过期；旧规则要求有无残留。

**过关：**`official_rules`、`ai_disclosure` 审核对应当前版本，核心 AI 审核清零，进入 `COMPLIANCE_READY`。

## Step 14：预检、人工冻结批准与最终打包

**Prompt A：生成可审批的最终包**

```text
请使用 $cumcm-orchestrator 整理最终提交候选文件。
生成最终论文和支撑材料压缩包，清单列出文件名、大小、SHA-256 和用途。
支撑包只收录本次提交所需内容，按现行规则核对大小、完整性与匿名。
在 workflow/final_gate_config.json 配置实际 final_documents 和 required_support_files；
最终支撑压缩包也必须列入冻结所用文件清单，不能只冻结内部 Markdown。
运行 python scripts/final_gate.py --no-write 做预检并处理可修复问题。
向我们展示最终文件、实际复跑证据和 workflow/final_attestations.json 待确认项。
所有人工承诺只依据真实审核记录填写，提供清单供我们明确批准冻结。
```

**产出：**最终论文、支撑包、`support_materials/manifest.md`、完整最终配置和待确认承诺项。

**人工审核：**实际打开最终 PDF 和压缩包；检查题号、匿名、页数/大小、源码与结果匹配、摘要数字、参考文献、AI 披露；确认应上传哪个文件和每个提交时间节点。

**Prompt B：团队确实完成审核后再发送**

```text
审核人：【真实姓名】。我们已核对以下最终文件和 SHA-256：【列出】。
确认的最终承诺项：【逐项填写真实确认结果】。
同意冻结该版本。请记录 submission_freeze 人工审核及对应证据哈希，
运行 python scripts/final_gate.py --promote。
只有 PASS 才运行 scripts/freeze_submission.py --actor【真实审核人】进入 FROZEN。
最后复核 freeze_manifest 确实覆盖将上传的论文与支撑压缩包。
```

**产出：**`audit/final_gate_report.json/.md`、`FINAL` 状态，随后 `support_materials/freeze_manifest.json` 与 `FROZEN` 状态。

**过关：**P0 与关键 P1 已处理，实际复跑和人工审核完成，最终门禁 PASS，冻结哈希与交付文件一致。`freeze_submission.py` 只冻结配置中的文件，不会自动替你构建压缩包或上传。

## Step 15：由队员完成正式提交

**操作：**队员在正式参赛系统依最新要求提交论文/支撑材料及相关哈希，保存回执。提交前再次核对本地冻结文件与选中的上传文件。不能因为本地 `FROZEN` 就认定官网提交成功。

**Prompt**

```text
我们已在官方系统完成提交。请根据我们提供的真实回执【路径或实际信息】，
核对提交文件、时间与冻结清单，整理提交记录。
没有回执的步骤标为未确认，不自行推断成功；不修改冻结文件。
```

**产出：**提交回执、`logs/submission_record.md`（建议新增）。含身份的回执保存在内部记录中，不放进匿名提交包。

**人工审核：**系统显示成功、文件/队号/题号正确、时间符合要求；回执可找回。

## Step 16：赛后复盘

**Prompt**

```text
比赛已提交完成。请使用 $cumcm-retrospective，从真实记录复盘时间、选题、
模型选择、有效/失败实验、论文表达、AI 错误和人工修正。
先核验冻结清单，保持提交包原样。给出有证据的经验和下一次前三项改进，
抽取可复用代码/知识草稿，人工审核后再晋升到正式知识库。
```

**产出：**`retrospective/postmortem.md`、`timeline_analysis.md`、`mistake_library.md`、`reusable_assets.md`；审核后推广的知识资产。

**人工审核：**经验是否有真实证据；是否把事后猜测写成事实；复用内容是否移除了题目特有数据和身份信息。通过后推进 `RETROSPECTIVE`。

## 通用 Prompt：人工审核通过

仅在实际看完文件、完成相应检查后发送。不要只回复“继续”让 Agent 推断你已批准全部内容。

```text
审核人：【真实姓名】。
审核对象：【文件、实验 ID 或结论 ID】。
审核主题：【例如 problem_interpretation】。
审核结论：approved。
审核依据与实际核验：【具体内容】。
适用边界/保留意见：【具体内容或无】。
请计算当前相关文件哈希，将本次真实反馈按 schema 记录到
workflow/human_reviews.json；只记录以上范围。
检查本阶段技能质量门与脚本门禁，满足后通过合法脚本推进至【目标状态】。
如文件已在我审核后变化，应重新列出变化，不沿用旧批准。
```

常用主题：`problem_interpretation`、`modeling_assumptions`、`model_selection`、`external_data`、`headline_results`、`innovation_claim`、`reviewer_priorities`、`official_rules`、`ai_disclosure`、`submission_freeze`。

## 通用 Prompt：退回修改与影响传播

```text
本次审核 needs_changes。问题：【具体问题、证据、期望行为】。
请记录问题 ID 和审核反馈，交对应专业技能修复。
涉及模型/数据/结果变化时，先用 check_evidence.py --changed 实际节点ID --invalidate
标记影响范围，列出需要重跑的实验、重画图表、更新正文/摘要和重新审核的内容。
使用 update_state.py 支持的合法转移；如果当前路径不支持，报告具体阻塞，
不要手工改状态来绕过。
修复后重做相关验证并提交差异；确认完成后再清除失效标记。
```

## 通用 Prompt：中断后恢复或查看状态

```text
请使用 $cumcm-orchestrator 从仓库文件恢复进度。
读取 state、任务板、阻塞、决策、时钟、实验记录和人工审核。
报告已完成且有证据的工作、运行中/失败项、待人工审核项、剩余时间及下一步。
检查输出是否过期，然后从最近一个未完成步骤继续，不重复已完成工作。
```

## 时间安排建议

这是仓库按 72 小时给出的内部策略，按确认后的实际时长缩放；不代替官方各截止节点。

| 相对时间 | 重点 | 应有的可检查成果 |
|---|---|---|
| 0–4h | 选题、摄入、框定 | 附件齐全、题意人工确认 |
| 4–12h | 数据、检索、模型、baseline | 基线实际运行，各问有实施路线 |
| 12–30h | 主模型与核心计算 | 可追溯核心结果 |
| 30–42h | 验证与修复 | 可信范围、敏感性/稳健性证据 |
| 42–56h | 证据图、最终图表、完整稿 | 可阅读的完整论文 PDF |
| 56–64h | 评审与高价值修复 | 三项重点修复闭环 |
| 64–69h | 审计、实际复跑 | 关键结果重现、问题清单处理 |
| 69–71h | 最终合规、披露、包检查 | 可批准的提交候选文件 |
| 71–72h | 冻结与缓冲 | 冻结包，按官方时间完成提交 |

规则检查和 AI 日志从一开始持续进行；正文的题意、方法记录也应随工作积累。独立小问可以在团队内分工推进，但依赖的中间结果必须版本一致。任何官方提交节点早于内部计划时，以官方节点为准，提前留上传缓冲。

## 现有自动化的边界

- `update_state.py` 检查必需文件、指定非空注册表和部分人工审核。stage_gates 中描述的数学质量检查不是全部都由程序实现，Agent 与队员仍需逐项验证。
- `check_reproducibility.py` 核对日志、输入/输出存在及哈希，不执行完整模型重跑；实际复跑须另行实施和记录。
- `run_experiment.py` 执行并登记实验；随机库需要代码明确设置种子，输出路径应逐次新建。
- `final_gate.py` 有最终检查与人工承诺检查，但不替代数学审查、PDF 逐页阅读或正式平台提交。
- `freeze_submission.py` 只给配置中的文件计算哈希并推进状态；实际压缩包必须提前生成并包含在配置中。
- 人工审核记录中的内部姓名不应进入匿名提交材料。需要提交的日志或说明先按现行规则审阅。

执行步骤之前由 Agent 读取对应技能及其要求的契约；本手册不能覆盖后续技能更新或官方新通知。
