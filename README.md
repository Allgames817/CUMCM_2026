# 微网储能与外部电网协同调度策略

2026 年全国大学生数学建模竞赛 C 题 · 广东赛区本科组一等奖

微网需要提前确定购电量，实际负荷、光伏发电和电价却会变化。这里用十分钟为一个时段，先制定购电与充放电计划，再逐时段模拟执行，最后按实际电价结算。**在固定电价场景中，加入日内三次修正后，334 天的购电费用从 1,403.86 万元降至 1,371.85 万元。** 两种策略的紧急购电量分别为 16.18 万和 2.96 万 kWh。

## 运行测试

在仓库根目录使用 Python 3.13。建议先激活独立的虚拟环境。依赖版本见 [requirements.txt](requirements.txt)。

```bash
python -m pip install -r requirements.txt
python -m unittest discover -s tests -q
```

测试使用合成数据，覆盖储能边界、能量守恒、购电合同修正、预报可用时间和优化器交叉检验。无需竞赛附件。

## 复现论文结果

自行准备 2026 年 C 题的五份原始工作簿，保留文件名和子目录。程序按 [输入清单](problem/source_manifest.json) 核对 SHA-256，重新保存过的工作簿可能无法通过校验。

```text
附件/
├── 附件1.xlsx
├── 附件2.xlsx
├── 附件3.xlsx
├── 附件4.xlsx
└── 附件5/
    └── result1.xlsx
```

先跑代表日，再跑全部模型。把示例路径换成自己的附件目录。如果已放在仓库的 `data/raw/C题/附件/`，可省略 `--attachments` 参数。

```bash
python reproduce.py --attachments "../附件" --case q1
python reproduce.py --attachments "../附件"
```

也可用 `--case q2`、`--case q3`、`--case q42` 或 `--case q43` 单独运行。默认串行，`--jobs 2` 可同时运行两组。每次都在 `outputs/` 下新建一个目录，保留日志、各模型的 `metrics.json` 和汇总文件 `comparison.json`。可用 `--output` 指定尚不存在的目录。

## 费用和购电量

问题一覆盖一个代表日，电量指全天购电量。其余四行使用 2025 年 1 月作预热或验证，统计 2 月至 12 月共 334 天，电量仅指紧急购电量。固定电价指每日使用同一张分时电价表。

| 模型 | 规划与执行策略 | 费用（元） | 电量（kWh） |
| --- | --- | ---: | ---: |
| Q1 | 代表日循环储能，线性规划与混合整数规划交叉校验 | 35,126.85 | 59,482.70 |
| Q2 | 固定电价，48 小时风险规划，按实际余电调整充电 | 14,038,563.52 | 161,785.73 |
| Q3 | 固定电价，每日 6、12、18 时修正未来六小时购电量 | 13,718,479.59 | 29,584.78 |
| Q4.2 | 沿用 Q2，用已完成时段的七日均价预测电价 | 14,774,299.91 | 159,325.72 |
| Q4.3 | 沿用日内修正，加入电价预测和晚间负荷偏差校正 | 14,397,205.28 | 17,965.20 |

[参考值](problem/reference.json) 来自参赛支撑材料。复现脚本按两位小数核对费用和电量，并检查统计区间。求解器或依赖版本变化可能引起数值差异。以上费用对应赛题给定数据和结算规则。

## 代码入口

- [reproduce.py](reproduce.py) 集中设置每组模型的参数与随机种子。Q3 固定为参赛方案选中的三个更新时间，跳过其余组合的重复计算。
- [data.py](src/microgrid/data.py) 校验并转换工作簿。[time_axis.py](src/microgrid/time_axis.py) 定义跨日时段。代表日的最后一行映射回当天零点，全年模拟则按原表顺序连续执行。
- [planner.py](src/microgrid/planner.py) 求解储能计划，[certificate.py](src/microgrid/certificate.py) 提供独立的混合整数规划校验。[physics.py](src/microgrid/physics.py) 按实际负荷和光伏执行计划。
- [q3_sequential.py](src/microgrid/q3_sequential.py) 生成日内修订计划，[q3_ledger.py](src/microgrid/q3_ledger.py) 核算修订费用，[q4_price.py](src/microgrid/q4_price.py) 区分预测价格与实际结算价格。

## 版本说明

本版从参赛源码提取求解和评估模块，补齐工作簿校验、测试和统一入口。保留五组模型的计算逻辑，去掉依赖特定桌面环境的导表与排版步骤。原始赛题、工作簿、论文和个人证件未随代码分发。竞赛期间曾用 Codex 和 Cursor 辅助代码编写、调试、图表制作及论文审校。
