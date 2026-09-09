"""Check dependency closure, hash freshness and registered manuscript bindings."""
import argparse
import json
import re
from decimal import Decimal, InvalidOperation
from project_lib import ROOT, load_json, write_json_atomic, sha256_file
from registry_lib import records, index, local, refs, csv_records, validate


def graph(root):
    nodes = records(root, "paper/artifact_registry.json")
    for node in nodes:
        validate("artifact", node)
    return index(nodes, "id")


def impact(nodes, changed):
    affected = set(changed)
    while True:
        added = {key for key, node in nodes.items() if set(node["depends_on"]) & affected}
        if added <= affected:
            return sorted(affected)
        affected |= added


def check(root, strict=False):
    errors = []
    nodes = graph(root)
    sources = index(records(root, "knowledge/sources/source_registry.json"), "source_id")
    decisions = index(records(root, "logs/decisions.json"), "decision_id")
    experiments = index(records(root, "experiments/registry.json"), "experiment_id")
    figures = index(records(root, "paper/figures.json"), "figure_id")
    claims = index(csv_records(root, "paper/claim_registry.csv"), "claim_id")
    legacy_figures = index(csv_records(root, "paper/figure_registry.csv"), "figure_id")
    references = index(csv_records(root, "paper/reference_registry.csv"), "reference_id")
    for key, node in nodes.items():
        for dep in node["depends_on"]:
            if dep not in nodes:
                errors.append(f"{key}: unresolved dependency {dep}")
        for path in node["files"]:
            if not local(root, path).is_file():
                errors.append(f"{key}: missing file {path}")
        for path, expected in node["hashes"].items():
            if not local(root, path).is_file() or sha256_file(local(root, path)) != expected:
                errors.append(f"{key}: stale hash {path}; affected={impact(nodes, [key])}")
        if node["status"] in {"final", "used", "supported"} or strict:
            if node["status"] == "stale":
                errors.append(f"{key}: stale artifact")
            if node["files"] and not set(node["files"]) <= set(node["hashes"]):
                errors.append(f"{key}: missing artifact hashes")
            if node["kind"] in {"result", "figure", "table", "claim", "number", "paragraph", "abstract", "conclusion", "equation"} and not node["depends_on"]:
                errors.append(f"{key}: missing evidence edges")
        if node["kind"] == "experiment" and key not in experiments:
            errors.append(f"{key}: experiment registry missing")
        if node["kind"] == "source" and key not in sources:
            errors.append(f"{key}: source registry missing")
        if node["kind"] == "decision" and key not in decisions:
            errors.append(f"{key}: decision registry missing")
        if node["kind"] == "result" and not any(nodes.get(d, {}).get("kind") == "experiment" for d in node["depends_on"]):
            errors.append(f"{key}: result lacks executed experiment")
        if node["kind"] == "table" and (strict or node["status"] in {"final", "used"}):
            if not any(key in n["depends_on"] and n["kind"] in {"claim", "paragraph", "abstract", "conclusion"} for n in nodes.values()):
                errors.append(f"{key}: unreferenced table")
        meta = node["metadata"]
        if node["kind"] == "equation":
            for symbol in meta.get("symbol_ids", []):
                if nodes.get(symbol, {}).get("kind") != "symbol":
                    errors.append(f"{key}: unregistered equation symbol {symbol}")
        if node["kind"] == "number":
            try:
                exp = experiments[meta["experiment_id"]]
                actual = Decimal(str(exp["metrics"][meta["metric"]]))
                displayed = Decimal(str(meta["value"]))
                tolerance = Decimal(str(meta.get("rounding_tolerance", "0")))
                if not actual.is_finite() or not displayed.is_finite() or tolerance < 0 or abs(actual-displayed) > tolerance:
                    errors.append(f"{key}: paper/result number mismatch")
                if exp["status"] != "succeeded":
                    errors.append(f"{key}: number from unsuccessful experiment")
            except (KeyError, InvalidOperation, TypeError):
                errors.append(f"{key}: incomplete numeric provenance")
    visiting, done = set(), set()
    def visit(key):
        if key in visiting:
            errors.append(f"dependency cycle: {key}")
            return
        if key in done or key not in nodes:
            return
        visiting.add(key)
        for dep in nodes[key]["depends_on"]:
            visit(dep)
        visiting.remove(key)
        done.add(key)
    for key in nodes:
        visit(key)
    for key, row in claims.items():
        for column, pool in (("figure_ids", set(figures) | set(legacy_figures)), ("table_ids", {k for k,n in nodes.items() if n["kind"] == "table"}), ("decision_ids", decisions), ("model_ids", nodes), ("equation_ids", nodes), ("assumption_ids", nodes)):
            for value in refs(row.get(column)):
                if value not in pool:
                    errors.append(f"{key}: unresolved {column} {value}")
        if row.get("status") == "supported":
            if not refs(row.get("evidence_files")):
                errors.append(f"{key}: supported claim without evidence")
            if key not in nodes:
                errors.append(f"{key}: missing graph node (migrate legacy claim)")
        for path in refs(row.get("evidence_files")) + refs(row.get("source_code")):
            if not local(root, path).is_file():
                errors.append(f"{key}: missing evidence {path}")
    for key, fig in figures.items():
        validate("figure", fig)
        for claim in fig["claim_ids"]:
            if claim not in claims:
                errors.append(f"{key}: unresolved claim {claim}")
        if fig["source_result"] not in nodes:
            errors.append(f"{key}: unresolved source_result")
        if fig["status"] in {"final", "used", "generated"}:
            for path in [fig["path"], fig["script"], *fig["source_data"]]:
                if not local(root, path).is_file():
                    errors.append(f"{key}: missing figure/script/data {path}")
            for path in [fig["script"], *fig["source_data"]]:
                if fig["source_hashes"].get(path) != (sha256_file(local(root,path)) if local(root,path).is_file() else None):
                    errors.append(f"{key}: stale figure source {path}")
            if key not in nodes:
                errors.append(f"{key}: missing figure evidence node")
        if fig["status"] in {"final", "used"} and (not fig["claim_ids"] or not fig["paper_section"]):
            errors.append(f"{key}: decorative final figure")
    for key, row in legacy_figures.items():
        if row.get("status") in {"final", "used"} and key not in figures:
            errors.append(f"{key}: legacy final figure needs enriched record")
        if key in figures and row.get("source_script") != figures[key]["script"]:
            errors.append(f"{key}: CSV/JSON figure mismatch")
    # Explicit tokens bind prose to registry IDs. Arbitrary prose/math still requires human audit.
    for path in (root / "paper").glob("**/*"):
        if path.suffix not in {".md", ".tex", ".txt"} or path.name.endswith("registry.md"):
            continue
        if path.name in {"ai_usage_statement.md"}:
            continue
        text = path.read_text(encoding="utf-8")
        for kind, key in re.findall(r"\[\[(claim|figure|table|number|citation|symbol):([^\]]+)\]\]", text):
            pool = references if kind == "citation" else nodes
            if key not in pool:
                errors.append(f"{path.name}: broken {kind} token {key}")
        for keys in re.findall(r"\\cite\w*\{([^}]+)\}", text):
            known = {r.get("citation_key") for r in references.values()}
            for key in keys.split(","):
                if key.strip() not in known:
                    errors.append(f"{path.name}: broken citation {key}")
        if strict and re.search(r"\b(TODO|FIXME|TBD|PLACEHOLDER)\b|占位|待补充", text, re.I):
            errors.append(f"{path.name}: unresolved placeholder")
    return errors


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--root", type=__import__('pathlib').Path, default=ROOT)
    p.add_argument("--strict", action="store_true")
    p.add_argument("--changed", action="append", default=[])
    p.add_argument("--invalidate", action="store_true")
    args = p.parse_args()
    nodes = graph(args.root)
    if any(key not in nodes for key in args.changed):
        p.error("Changed ID must exist")
    affected = impact(nodes, args.changed) if args.changed else []
    if args.invalidate:
        if not affected:
            p.error("--invalidate requires --changed")
        for key in affected:
            nodes[key]["status"] = "stale"
        write_json_atomic(args.root / "paper/artifact_registry.json", list(nodes.values()))
        state = load_json(args.root / "workflow/state.json", {})
        state["invalidated_artifacts"] = sorted(set(state.get("invalidated_artifacts", [])) | set(affected))
        write_json_atomic(args.root / "workflow/state.json", state)
    errors = check(args.root, args.strict)
    report = {"changed": args.changed, "affected": [{"id": key, "kind": nodes[key]["kind"]} for key in affected], "errors": errors,
              "limits": "Registered bindings only; human review must check unregistered prose, math and semantics."}
    write_json_atomic(args.root / "audit/evidence_report.json", report)
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return bool(errors)


if __name__ == "__main__":
    raise SystemExit(main())
