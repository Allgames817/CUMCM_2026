from __future__ import annotations

import csv
import hashlib
import json
import math
import shutil
import subprocess
import sys
import zipfile
from datetime import datetime, timezone
from pathlib import Path

from final_gate import REQUIRED_ATTESTATIONS, check_project, write_report
from generate_ai_disclosure import generate as generate_ai_disclosure
from paper_lint import lint_paper
from plot import generate as generate_plot
from project_lib import ROOT, sha256_file
from recommend_models import recommend, write_reports
from reviewer import review_project


ARTIFACT = ROOT / "tests" / "artifacts" / "round2_smoke_test"


def write(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8", newline="\n")


def synthetic_data(path: Path) -> None:
    rows = [("hour", "demand", "capacity")]
    for hour in range(1, 25):
        demand = 20 + 3 * hour
        capacity = 100
        rows.append((str(hour), str(demand), str(capacity)))
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as handle:
        csv.writer(handle).writerows(rows)


def baseline_source() -> str:
    return """from __future__ import annotations
import csv, json, math
from pathlib import Path
root = Path(__file__).resolve().parents[1]
rows = list(csv.DictReader((root / "data/raw/synthetic.csv").open(encoding="utf-8")))
x = [float(row["hour"]) for row in rows]
y = [float(row["demand"]) for row in rows]
xm, ym = sum(x) / len(x), sum(y) / len(y)
slope = sum((a-xm)*(b-ym) for a,b in zip(x,y)) / sum((a-xm)**2 for a in x)
intercept = ym - slope*xm
pred = [intercept + slope*a for a in x]
rmse = math.sqrt(sum((a-b)**2 for a,b in zip(y,pred))/len(y))
(root / "results").mkdir(exist_ok=True)
with (root / "results/predictions.csv").open("w", encoding="utf-8", newline="") as f:
    w=csv.writer(f); w.writerow(["hour","actual","prediction"]); w.writerows(zip(x,y,pred))
with (root / "results/metrics.csv").open("w", encoding="utf-8", newline="") as f:
    w=csv.writer(f); w.writerow(["metric","value"]); w.writerow(["RMSE", f"{rmse:.6f}"])
json.dump({"slope": slope, "intercept": intercept, "rmse": rmse}, (root / "results/model.json").open("w", encoding="utf-8"), indent=2)
"""


def make_pdf(path: Path) -> None:
    import matplotlib.pyplot as plt

    path.parent.mkdir(parents=True, exist_ok=True)
    fig = plt.figure(figsize=(8.27, 11.69))
    fig.text(0.08, 0.94, "Round 2 Synthetic Smoke Paper", fontsize=16)
    fig.text(0.08, 0.89, "This PDF is a generated test artifact, not a competition submission.", fontsize=10)
    fig.savefig(path, format="pdf")
    plt.close(fig)


def run() -> dict[str, object]:
    shutil.rmtree(ARTIFACT, ignore_errors=True)
    for rel in ("problem", "data/raw", "models", "src", "results", "figures", "paper", "audit", "logs", "workflow", "support_materials"):
        (ARTIFACT / rel).mkdir(parents=True, exist_ok=True)

    write(
        ARTIFACT / "problem/problem_spec.md",
        "# Synthetic problem specification\n\n"
        "FACT: Forecast hourly linear traffic demand from a supplied synthetic table. "
        "Then allocate capacity subject to demand not exceeding the stated capacity. "
        "This is a practice fixture and is not a 2026 official problem.\n",
    )
    data_path = ARTIFACT / "data/raw/synthetic.csv"
    synthetic_data(data_path)

    request = {
        "problem_specification": {"structure": ["regression", "optimization"]},
        "problem_structure": ["linear", "continuous_target", "linear_objective", "linear_constraints"],
        "data_profile": {"structure": ["tabular"], "sample_size": 24},
        "target": {"type": "continuous", "task": "regression"},
        "constraints": {"types": ["linear_constraints"]},
        "sample_size": 24,
        "interpretability_requirement": "high",
        "compute_budget": "low",
    }
    recommendation = recommend(request, top_k=5)
    write_reports(recommendation, ARTIFACT / "models")

    source = ARTIFACT / "src/baseline.py"
    write(source, baseline_source())
    experiment_command = [
        sys.executable,
        str(ROOT / "scripts/run_experiment.py"),
        "--root", str(ARTIFACT),
        "--experiment-id", "EXP-001",
        "--problem-id", "SYNTHETIC-Q1",
        "--model", "Linear Regression",
        "--dataset", "data/raw/synthetic.csv",
        "--hypothesis", "A linear baseline recovers the deterministic demand relation.",
        "--information-gain", "high",
        "--estimated-runtime", "<1 minute",
        "--decision-affected", "baseline selection",
        "--experiment-type", "baseline",
        "--output", "results/predictions.csv",
        "--output", "results/metrics.csv",
        "--",
        sys.executable,
        "src/baseline.py",
    ]
    completed = subprocess.run(experiment_command, cwd=ARTIFACT, capture_output=True, text=True, check=False)
    if completed.returncode:
        raise RuntimeError(f"baseline experiment failed: {completed.stdout}\n{completed.stderr}")

    figure_header = (
        "figure_id,subproblem,claim,claim_id,experiment_id,script,source_script,input_data,"
        "source_data,output_file,title,x_variable,x_unit,y_variable,y_unit,caption,status\n"
    )
    write(ARTIFACT / "paper/figure_registry.csv", figure_header)
    generated = generate_plot(
        ARTIFACT,
        ARTIFACT / "results/predictions.csv",
        "F01",
        "prediction-vs-actual",
        "actual",
        "prediction",
        "Actual and predicted synthetic traffic demand; both axes use vehicles/hour.",
        "vehicles/hour",
        "vehicles/hour",
        title="Prediction versus actual",
        config_path=ROOT / "configs/plotting.yaml",
    )
    registry = ARTIFACT / "paper/figure_registry.csv"
    registry.write_text(registry.read_text(encoding="utf-8").replace(",draft\n", ",final\n"), encoding="utf-8")

    claim_header = (
        "claim_id,subproblem,claim_text,statement,claim_type,importance,value,unit,source_result,"
        "experiment_id,figure_id,table_id,evidence_files,figure_ids,table_ids,model_ids,equation_ids,"
        "assumption_ids,decision_ids,source_code,input_hash,status,human_review_status\n"
    )
    write(
        ARTIFACT / "paper/claim_registry.csv",
        claim_header
        + "C001,Q1,The linear baseline exactly fits the synthetic demand,The linear baseline exactly fits the synthetic demand,"
        "result,core,0.0,vehicles/hour,results/metrics.csv,EXP-001,F01,,results/metrics.csv,F01,,M-Q1-01,,"
        "A-Q1-01,D-001,src/baseline.py,"
        + sha256_file(data_path)
        + ",supported,verified\n",
    )
    write(
        ARTIFACT / "paper/reference_registry.csv",
        "reference_id,citation_key,title,doi_or_url,verified,verification_source,cited_in\n"
        "R1,cumcm2026,CUMCM paper format specification,https://www.mcm.edu.cn/html_cn/node/"
        "4cd596519c9eb9fbd866398f6df0caa3.html,yes,Official CUMCM website,References\n",
    )
    manuscript = """# 摘要
针对两个合成练习问题，我们建立可解释的线性基线并进行容量可行性检验。实验得到 RMSE 为 0.0 vehicles/hour；
预测与实际一致，边界检验通过。改进点是把预测结果直接连接到约束核验和证据图，而不是增加无必要复杂模型。
# 关键词
合成数据；线性回归；资源优化
# 问题重述
Q1 预测交通需求；Q2 在容量约束下检查资源是否充足。
# 问题分析
输入是小时与需求，输出是预测和容量可行性。
# 模型假设
合成关系在线性区间内成立；该假设只适用于本测试数据。
# 符号说明
x 表示小时；y 表示每小时车辆数。
# 模型建立
使用线性回归 baseline；资源约束为预测需求不超过容量。
# 模型求解
EXP-001 固定数据并执行最小二乘闭式估计。
# 结果
RMSE 为 0.0 vehicles/hour。图 F01 展示预测与实际。
# 验证与稳健性
检查残差、容量边界和输入哈希；本合成样本没有外推结论。
# 模型评价
优点是简单、可解释；缺点是不能代表非线性真实交通。
# 结论
Q1 与 Q2 均形成工作结果链；结论仅限合成测试。
# AI工具使用声明
本次脚本化 smoke run 未调用 AI；此处仅测试声明生成流程。
# 参考文献
格式规范见 \\cite{cumcm2026}。
# 附录
支撑材料包含源代码、数据、结果与 manifest。
"""
    write(ARTIFACT / "paper/manuscript.md", manuscript)

    graph = {
        "schema_version": 1,
        "nodes": [
            {"id": "Q1", "type": "problem"},
            {"id": "A-Q1-01", "type": "assumption"},
            {"id": "M-Q1-01", "type": "model"},
            {"id": "INPUT-001", "type": "input", "path": "data/raw/synthetic.csv", "sha256": sha256_file(data_path)},
            {"id": "SCRIPT-001", "type": "script", "path": "src/baseline.py"},
            {"id": "EXP-001", "type": "experiment", "path": "logs/experiment_log.csv"},
            {"id": "R-001-01", "type": "result", "path": "results/metrics.csv"},
            {"id": "F01", "type": "figure", "path": str(generated[0].relative_to(ARTIFACT)).replace("\\", "/")},
            {"id": "C001", "type": "claim", "importance": "core"},
            {"id": "SEC-RESULTS", "type": "paper_section", "path": "paper/manuscript.md"},
        ],
        "edges": [
            {"from": "Q1", "to": "A-Q1-01"},
            {"from": "A-Q1-01", "to": "M-Q1-01"},
            {"from": "INPUT-001", "to": "SCRIPT-001"},
            {"from": "SCRIPT-001", "to": "EXP-001"},
            {"from": "M-Q1-01", "to": "EXP-001"},
            {"from": "EXP-001", "to": "R-001-01"},
            {"from": "R-001-01", "to": "F01"},
            {"from": "R-001-01", "to": "C001"},
            {"from": "F01", "to": "C001"},
            {"from": "C001", "to": "SEC-RESULTS"},
            {"from": "INPUT-001", "to": "EXP-001"},
        ],
    }
    write(ARTIFACT / "paper/evidence_graph.json", json.dumps(graph, ensure_ascii=False, indent=2))
    write(ARTIFACT / "logs/ai_usage.jsonl", "")
    generate_ai_disclosure(ARTIFACT, Path("support_materials/AI工具使用详情.md"))

    review = review_project(ARTIFACT, "DEEP_REVIEW", ROOT / "knowledge/rubric/reviewer_rubric.yaml")
    paper_issues = lint_paper(ARTIFACT, ARTIFACT / "paper/manuscript.md")
    if any(item["severity"] == "ERROR" for item in paper_issues):
        raise RuntimeError(f"paper lint failed: {paper_issues}")

    write(ARTIFACT / "audit/issues.json", "[]\n")
    write(ARTIFACT / "audit/audit_report.md", "# Synthetic audit\n\nNo blocking issue found by the executed smoke checks.\n")
    write(ARTIFACT / "audit/reproducibility_report.md", "# Synthetic reproduction\n\nBaseline command executed successfully.\n")
    write(ARTIFACT / "audit/compliance_report.md", "# Synthetic compliance\n\nFixture only; not a submission.\n")
    write(ARTIFACT / "support_materials/manifest.md", "# Manifest\n\n- src/baseline.py\n- data/raw/synthetic.csv\n- results/\n")
    make_pdf(ARTIFACT / "paper/final.pdf")
    with zipfile.ZipFile(ARTIFACT / "support_materials/support.zip", "w", zipfile.ZIP_DEFLATED) as archive:
        for rel in ("src/baseline.py", "data/raw/synthetic.csv", "results/metrics.csv", "support_materials/manifest.md"):
            archive.write(ARTIFACT / rel, rel)

    now = datetime.now(timezone.utc).isoformat()
    write(
        ARTIFACT / "workflow/state.json",
        json.dumps({"state": "AUDITING", "subproblems": {"Q1": {"status": "answered"}, "Q2": {"status": "answered"}}, "history": []}),
    )
    write(
        ARTIFACT / "workflow/compliance_review.json",
        json.dumps({"official_rules_reviewed": True, "reviewed_at": now, "sources": ["https://www.mcm.edu.cn/html_cn/node/4cd596519c9eb9fbd866398f6df0caa3.html"]}),
    )
    attestations = {key: True for key in REQUIRED_ATTESTATIONS}
    attestations.update({"attested_by": "synthetic-smoke-test", "attested_at": now, "evidence": {key: "audit/audit_report.md" for key in REQUIRED_ATTESTATIONS}})
    write(ARTIFACT / "workflow/final_attestations.json", json.dumps(attestations))
    config = {
        "require_registered_subproblems": True,
        "allowed_subproblem_status": "answered",
        "require_core_claims": True,
        "official_review_max_age_days": 7,
        "required_support_files": [
            "support_materials/AI工具使用详情.md",
            "support_materials/manifest.md",
            "paper/ai_usage_statement.md",
            "paper/ai_usage_declaration.md",
        ],
        "final_documents": ["paper/final.pdf"],
        "max_final_document_bytes": 20971520,
        "support_archives": ["support_materials/support.zip"],
        "max_support_archive_bytes": 20971520,
        "round2_lints_required": True,
        "require_plot_lint": True,
        "require_evidence_graph": True,
    }
    write(ARTIFACT / "workflow/final_gate_config.json", json.dumps(config))

    gate_results = check_project(ARTIFACT)
    write_report(ARTIFACT, gate_results)
    gate_pass = all(item["status"] == "PASS" for item in gate_results)
    summary = {
        "status": "PASS" if gate_pass and not review["hard_veto"] else "FAIL",
        "synthetic_only": True,
        "baseline_return_code": completed.returncode,
        "review_hard_veto": review["hard_veto"],
        "paper_lint_errors": sum(item["severity"] == "ERROR" for item in paper_issues),
        "final_gate": "PASS" if gate_pass else "FAIL",
    }
    write(ARTIFACT / "smoke_summary.json", json.dumps(summary, ensure_ascii=False, indent=2))
    return summary


def main() -> int:
    try:
        result = run()
    except Exception as exc:
        print(f"ROUND2_SMOKE_TEST = FAIL: {exc}")
        return 1
    print(json.dumps(result, ensure_ascii=False, indent=2))
    print(f"ROUND2_SMOKE_TEST = {result['status']}")
    return 0 if result["status"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
