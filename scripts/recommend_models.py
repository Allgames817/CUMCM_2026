"""Structure-driven candidate model recommender.

Catalog files use JSON syntax, which is a controlled subset of YAML, so this
module has no third-party dependency.  Recommendations are hypotheses for
comparison, not final model selections.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_CATALOG = REPO_ROOT / "knowledge" / "model_catalog"

COST_LEVEL = {"low": 0, "medium": 1, "high": 2}
INTERP_LEVEL = {"low": 0, "medium": 1, "high": 2}


def _tokens(value: Any) -> set[str]:
    if value is None:
        return set()
    if isinstance(value, str):
        return {part.strip().lower().replace(" ", "_") for part in value.replace(";", ",").split(",") if part.strip()}
    if isinstance(value, dict):
        return {str(key).lower().replace(" ", "_") for key, enabled in value.items() if enabled}
    result: set[str] = set()
    for item in value:
        result |= _tokens(item)
    return result


def load_catalog(catalog_root: Path = DEFAULT_CATALOG) -> list[dict[str, Any]]:
    index = json.loads((catalog_root / "index.yaml").read_text(encoding="utf-8"))
    models: list[dict[str, Any]] = []
    for family in index["families"]:
        card = json.loads((catalog_root / family["path"]).read_text(encoding="utf-8"))
        models.extend(card["models"])
    if len(models) != index["model_count"]:
        raise ValueError("Catalog model_count does not match loaded entries")
    return models


def _sample_class(request: dict[str, Any]) -> str:
    profile = request.get("data_profile", {})
    raw = request.get("sample_size", profile.get("sample_size") if isinstance(profile, dict) else None)
    if isinstance(raw, str) and raw.lower() in {"small", "medium", "large"}:
        return raw.lower()
    try:
        n = int(raw)
    except (TypeError, ValueError):
        return "unknown"
    if n < 100:
        return "small"
    if n < 1000:
        return "medium"
    return "large"


def _request_features(request: dict[str, Any]) -> dict[str, Any]:
    data_profile = request.get("data_profile", {})
    data_tokens = _tokens(data_profile)
    if isinstance(data_profile, dict):
        data_tokens |= _tokens(data_profile.get("structure"))
        data_tokens |= _tokens(data_profile.get("properties"))
    target = request.get("target", {})
    target_tokens = _tokens(target)
    if isinstance(target, dict):
        target_tokens |= _tokens(target.get("type"))
        target_tokens |= _tokens(target.get("task"))
    constraints = request.get("constraints", {})
    constraint_tokens = _tokens(constraints)
    if isinstance(constraints, dict):
        constraint_tokens |= _tokens(constraints.get("types"))
    structure = _tokens(request.get("problem_structure"))
    structure |= _tokens(request.get("problem_specification", {}).get("structure") if isinstance(request.get("problem_specification"), dict) else None)
    return {
        "structure": structure,
        "data": data_tokens,
        "target": target_tokens,
        "constraints": constraint_tokens,
        "sample": _sample_class(request),
        "interpretability": str(request.get("interpretability", request.get("interpretability_requirement", "medium"))).lower(),
        "compute": str(request.get("compute_budget", "medium")).lower(),
    }


def _score(model: dict[str, Any], f: dict[str, Any]) -> tuple[float, list[str], list[str]]:
    tags = _tokens(model["problem_structure"])
    tasks = _tokens(model["task_types"])
    all_evidence = f["structure"] | f["data"] | f["target"] | f["constraints"]
    matched = tags & all_evidence
    score = 2.0 + 4.0 * len(matched)
    reasons = [f"结构匹配：{tag}" for tag in sorted(matched)]
    penalties: list[str] = []

    if model["family"] in f["structure"]:
        score += 4
        reasons.append(f"模型族匹配：{model['family']}")
    unmatched_specialization = tags - all_evidence
    if matched and unmatched_specialization:
        score -= min(3, len(unmatched_specialization))

    task_matches = tasks & (f["structure"] | f["target"])
    score += 3.0 * len(task_matches)
    reasons.extend(f"任务匹配：{tag}" for tag in sorted(task_matches))

    name = model["name"]
    exact_linear = bool({"linear_objective", "linear_constraints"} & all_evidence)
    integer = bool({"integer", "integer_decisions", "binary", "mixed_decisions"} & all_evidence)
    heuristic = "heuristic" in tags
    if "optimization" in all_evidence or "optimization" in f["structure"]:
        if exact_linear and name == "Linear Programming" and not integer:
            score += 18
            reasons.append("连续线性目标与约束支持精确 LP")
        if exact_linear and integer and name in {"Integer Programming", "Mixed Integer Programming"}:
            score += 20
            reasons.append("线性整数结构支持 IP/MILP")
        if exact_linear and heuristic:
            score -= 22
            penalties.append("存在可利用的 LP/MILP 精确结构，不应优先随机启发式")
        if model.get("selection_tags", {}).get("exact_solver_preferred") and matched:
            score += 3

    if f["sample"] == "small" and name in {"Simple Neural Network", "Sequence Model", "Gradient Boosting (XGBoost-compatible)"}:
        score -= 14 if "Neural" in name or name == "Sequence Model" else 5
        penalties.append("小样本不足以支持高容量模型作为首选")
    elif f["sample"] == "large" and ("high_data" in tags or name == "Sequence Model"):
        score += 3
        reasons.append("数据量可支持高容量候选的比较")

    required_interp = INTERP_LEVEL.get(f["interpretability"], 1)
    model_interp = INTERP_LEVEL.get(model["interpretability"], 1)
    if model_interp < required_interp:
        delta = required_interp - model_interp
        score -= 5 * delta
        penalties.append("可解释性低于需求")
    else:
        score += 1

    budget = COST_LEVEL.get(f["compute"], 1)
    training = COST_LEVEL.get(model["computational_cost"]["training"], 1)
    if training > budget:
        score -= 5 * (training - budget)
        penalties.append("训练成本超过计算预算")
    else:
        score += 1

    if not matched:
        score -= 2
        penalties.append("尚无直接结构证据")
    return score, reasons, penalties


def recommend(request: dict[str, Any], top_k: int = 5, catalog_root: Path = DEFAULT_CATALOG) -> dict[str, Any]:
    """Return ranked candidates while preserving uncertainty and alternatives."""
    if not isinstance(request, dict):
        raise TypeError("request must be a JSON object")
    features = _request_features(request)
    assumptions_status = request.get("assumptions", {})
    ranked = []
    for model in load_catalog(catalog_root):
        score, reasons, penalties = _score(model, features)
        required = [item for group in model["assumptions"].values() for item in group]
        satisfied = []
        unknown = list(required)
        if isinstance(assumptions_status, dict):
            confirmed = _tokens(assumptions_status.get("satisfied"))
            satisfied = [item for item in required if _tokens(item) & confirmed]
            unknown = [item for item in required if item not in satisfied]
        ranked.append((score, model, reasons, penalties, satisfied, unknown))
    ranked.sort(key=lambda item: (-item[0], item[1]["id"]))

    candidates = []
    for rank, (score, model, reasons, penalties, satisfied, unknown) in enumerate(ranked[:top_k], 1):
        candidates.append({
            "rank": rank,
            "model": {"id": model["id"], "name": model["name"], "family": model["family"]},
            "score": round(score, 2),
            "why_fit": reasons or ["当前输入不足；仅作为待核查的低置信候选"],
            "required_assumptions": [item for group in model["assumptions"].values() for item in group],
            "assumptions_satisfied": satisfied,
            "assumptions_unknown": unknown,
            "expected_advantage": model["strengths"],
            "main_risk": penalties + model["failure_modes"][:2],
            "validation_plan": model["validation_methods"] + model["diagnostics"][:1],
            "baseline": model["baseline_models"],
            "backup": model["alternative_models"],
        })
    return {
        "status": "CANDIDATES_ONLY",
        "disclaimer": "这些是待检验候选，不是最终模型；最终选择必须由假设检查、基线比较和真实实验决定。",
        "selection_dimensions_used": {
            "problem_structure": sorted(features["structure"]),
            "data_profile": sorted(features["data"]),
            "target": sorted(features["target"]),
            "constraints": sorted(features["constraints"]),
            "sample_size": features["sample"],
            "interpretability": features["interpretability"],
            "compute_budget": features["compute"],
        },
        "candidates": candidates,
    }


def write_reports(result: dict[str, Any], output_dir: Path) -> tuple[Path, Path]:
    output_dir.mkdir(parents=True, exist_ok=True)
    json_path = output_dir / "model_recommendation.json"
    md_path = output_dir / "model_recommendation.md"
    json_path.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    lines = ["# 模型候选建议", "", f"> {result['disclaimer']}", ""]
    for item in result["candidates"]:
        model = item["model"]
        lines.extend([
            f"## {item['rank']}. {model['name']} ({model['family']})",
            f"- 匹配分：{item['score']}",
            f"- 适配理由：{'；'.join(item['why_fit'])}",
            f"- 仍未知假设：{'；'.join(item['assumptions_unknown']) or '无（需人工复核确认）'}",
            f"- 主要风险：{'；'.join(item['main_risk'])}",
            f"- 验证计划：{'；'.join(item['validation_plan'])}",
            f"- Baseline：{'；'.join(item['baseline'])}",
            f"- Backup：{'；'.join(item['backup'])}",
            "",
        ])
    md_path.write_text("\n".join(lines), encoding="utf-8")
    return json_path, md_path


def main() -> int:
    parser = argparse.ArgumentParser(description="Generate structure-driven candidate model recommendations")
    parser.add_argument("--input", type=Path, required=True, help="JSON file containing the seven selection dimensions")
    parser.add_argument("--output-dir", type=Path, default=REPO_ROOT / "models")
    parser.add_argument("--top-k", type=int, default=5)
    parser.add_argument("--catalog", type=Path, default=DEFAULT_CATALOG)
    args = parser.parse_args()
    request = json.loads(args.input.read_text(encoding="utf-8"))
    result = recommend(request, max(1, args.top_k), args.catalog)
    json_path, md_path = write_reports(result, args.output_dir)
    print(f"Wrote candidate reports: {json_path} and {md_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
