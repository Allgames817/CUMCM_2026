from __future__ import annotations

import argparse
import csv
import json
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from check_ai_review import find_manual_confirmations, find_pending
from check_reproducibility import check as check_reproducibility
from evidence_check import check_evidence_graph
from generate_ai_disclosure import snapshot_ok
from paper_lint import lint_paper
from plot_lint import lint_figures
from project_lib import ROOT, load_json, now_iso, read_jsonl, write_json_atomic
from update_state import PRE_FINAL, canonicalize


REQUIRED_ATTESTATIONS = (
    "all_code_runnable",
    "key_results_reproducible",
    "all_figures_sourced",
    "all_key_numbers_sourced",
    "abstract_numbers_match_body",
    "references_exist",
    "citations_match",
    "support_materials_complete",
    "identity_removed",
    "current_format_verified",
)

GATES = (
    "MODEL_GATE",
    "RESULT_GATE",
    "PAPER_GATE",
    "REPRODUCIBILITY_GATE",
    "AI_GATE",
    "COMPLIANCE_GATE",
    "SUBMISSION_GATE",
)


def gate_for(check_id: str) -> str:
    if check_id.startswith(("problem.", "state.")):
        return "MODEL_GATE"
    if check_id.startswith(("claims.", "evidence.")):
        return "RESULT_GATE"
    if check_id.startswith(("paper.", "figures.", "references.", "audit.")):
        return "PAPER_GATE"
    if check_id.startswith(("reproducibility", "attestation.all_code", "attestation.key_results")):
        return "REPRODUCIBILITY_GATE"
    if check_id.startswith(("ai.", "support.paper/ai_usage", "support.support_materials/AI")):
        return "AI_GATE"
    if check_id.startswith(("compliance.", "attestation.identity", "attestation.current_format")):
        return "COMPLIANCE_GATE"
    return "SUBMISSION_GATE"


def add(results: list[dict[str, Any]], check_id: str, passed: bool, message: str, evidence: str | None = None, gate: str | None = None) -> None:
    results.append({
        "gate": gate or gate_for(check_id),
        "check_id": check_id,
        "status": "PASS" if passed else "FAIL",
        "message": message,
        "evidence": evidence,
    })


def parse_paths(value: str | None) -> list[str]:
    return [item.strip() for item in (value or "").split(";") if item.strip()]


def read_csv(path: Path) -> list[dict[str, str]]:
    if not path.is_file():
        return []
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle))


def valid_document(path: Path) -> tuple[bool, str]:
    if not path.is_file():
        return False, "missing"
    try:
        if path.suffix.lower() == ".pdf":
            return (path.read_bytes()[:5] == b"%PDF-", "PDF signature")
        if path.suffix.lower() == ".docx":
            with zipfile.ZipFile(path) as archive:
                return ("word/document.xml" in archive.namelist(), "DOCX package")
        return False, "extension must be .pdf or .docx"
    except (OSError, zipfile.BadZipFile) as exc:
        return False, str(exc)


def check_project(root: Path) -> list[dict[str, Any]]:
    root = root.resolve()
    results: list[dict[str, Any]] = []
    config = load_json(root / "workflow" / "final_gate_config.json", {}) or {}
    state = load_json(root / "workflow" / "state.json", {}) or {}
    add(results, "state.audit", canonicalize(state.get("state")) in PRE_FINAL, f"Current state is {state.get('state')!r}; FINAL promotion requires AUDITED or COMPLIANCE_READY.", "workflow/state.json")
    add(results, "state.stale", not state.get("invalidated_artifacts"), f"Invalidated artifacts: {state.get('invalidated_artifacts')}", "workflow/state.json")

    subproblems = state.get("subproblems", {})
    if config.get("require_registered_subproblems", True):
        expected = config.get("allowed_subproblem_status", "answered")
        passed = bool(subproblems) and all(isinstance(value, dict) and value.get("status") == expected for value in subproblems.values())
        add(results, "problem.coverage", passed, f"Registered subproblems: {len(subproblems)}; all must have status={expected!r}.", "workflow/state.json")

    issues = load_json(root / "audit" / "issues.json", None)
    if not isinstance(issues, list):
        add(results, "audit.schema", False, "audit/issues.json must be a JSON array.", "audit/issues.json")
        issues = []
    else:
        add(results, "audit.schema", True, f"Loaded {len(issues)} audit issues.", "audit/issues.json")
    open_p0 = [item.get("issue_id", "UNKNOWN") for item in issues if item.get("severity") == "P0" and item.get("status") != "resolved"]
    blocking_p1 = [item.get("issue_id", "UNKNOWN") for item in issues if item.get("severity") == "P1" and item.get("key_p1") is True and item.get("status") != "resolved"]
    add(results, "audit.p0", not open_p0, f"Unresolved P0: {open_p0}", "audit/issues.json")
    add(results, "audit.key_p1", not blocking_p1, f"Unresolved key P1: {blocking_p1}", "audit/issues.json")
    for required in ("audit/audit_report.md", "audit/reproducibility_report.md", "audit/compliance_report.md"):
        path = root / required
        add(results, f"artifact.{required}", path.is_file() and path.stat().st_size > 0, f"Required audit artifact: {required}", required)

    pending, ai_errors = find_pending(root / "logs" / "ai_usage.jsonl")
    add(results, "ai.log", not ai_errors, f"AI log errors: {ai_errors}", "logs/ai_usage.jsonl")
    add(results, "ai.pending", not pending, f"Pending core AI reviews: {pending}", "logs/ai_usage.jsonl")
    confirmations = find_manual_confirmations(root / "logs" / "ai_usage.jsonl")
    add(
        results,
        "ai.model_confirmation",
        True,
        f"NEEDS_MANUAL_CONFIRMATION: {confirmations}" if confirmations else "No unknown AI model/version confirmations detected.",
        "logs/ai_usage.jsonl",
        "AI_GATE",
    )

    claims = read_csv(root / "paper" / "claim_registry.csv")
    core_claims = [row for row in claims if row.get("importance", "").lower() in {"core", "key", "critical"}]
    if config.get("require_core_claims", True):
        add(results, "claims.present", bool(core_claims), f"Core claims registered: {len(core_claims)}", "paper/claim_registry.csv")
    claim_errors: list[str] = []
    for row in core_claims:
        claim_id = row.get("claim_id", "UNKNOWN")
        if row.get("status") != "supported" or row.get("human_review_status") != "verified":
            claim_errors.append(f"{claim_id}: unsupported or not human-verified")
        for rel in parse_paths(row.get("evidence_files")) + parse_paths(row.get("source_code")):
            if not (root / rel).exists():
                claim_errors.append(f"{claim_id}: missing {rel}")
    add(results, "claims.traceability", not claim_errors, f"Claim errors: {claim_errors}", "paper/claim_registry.csv")

    figure_errors: list[str] = []
    for row in read_csv(root / "paper" / "figure_registry.csv"):
        if row.get("status") not in {"final", "used"}:
            continue
        for column in ("source_script", "source_data"):
            rel = row.get(column, "").strip()
            if not rel or not (root / rel).is_file():
                figure_errors.append(f"{row.get('figure_id', 'UNKNOWN')}: invalid {column}={rel!r}")
    add(results, "figures.sources", not figure_errors, f"Figure source errors: {figure_errors}", "paper/figure_registry.csv")

    if config.get("round2_lints_required", False):
        paper_issues = lint_paper(root)
        paper_blocking = [item for item in paper_issues if item.get("severity") == "ERROR"]
        add(
            results,
            "paper.lint",
            not paper_blocking,
            f"Blocking paper-lint issues: {[item.get('code') for item in paper_blocking]}",
            "scripts/paper_lint.py",
            "PAPER_GATE",
        )
        if config.get("require_plot_lint", True):
            plot_issues = lint_figures(root)
            plot_blocking = [item for item in plot_issues if item.get("severity") == "ERROR"]
            add(
                results,
                "paper.plot_lint",
                not plot_blocking,
                f"Blocking plot-lint issues: {[item.get('code') for item in plot_blocking]}",
                "scripts/plot_lint.py",
                "PAPER_GATE",
            )
        if config.get("require_evidence_graph", True):
            evidence_issues = check_evidence_graph(root)
            add(
                results,
                "evidence.graph",
                not evidence_issues,
                f"Evidence-graph issues: {[item.get('code') for item in evidence_issues]}",
                "paper/evidence_graph.json",
                "RESULT_GATE",
            )

    references = read_csv(root / "paper" / "reference_registry.csv")
    reference_errors: list[str] = []
    if not references:
        reference_errors.append("no references registered")
    for row in references:
        ref_id = row.get("reference_id", "UNKNOWN")
        if row.get("verified", "").lower() != "yes":
            reference_errors.append(f"{ref_id}: not verified")
        if not row.get("doi_or_url", "").strip() or not row.get("verification_source", "").strip() or not row.get("cited_in", "").strip():
            reference_errors.append(f"{ref_id}: missing identifier, verification source, or citation location")
    add(results, "references.verified", not reference_errors, f"Reference errors: {reference_errors}", "paper/reference_registry.csv")

    repro_problems, successful = check_reproducibility(root)
    add(results, "reproducibility", not repro_problems, f"Successful experiments: {successful}; problems: {repro_problems}", "logs/experiment_log.csv")

    for rel in config.get("required_support_files", []):
        path = root / rel
        passed = path.is_file() and path.stat().st_size > 0
        if path.suffix.lower() == ".pdf" and passed:
            passed = path.read_bytes()[:5] == b"%PDF-"
        add(results, f"support.{rel}", passed, f"Required support artifact: {rel}", rel)

    attestations = load_json(root / "workflow" / "final_attestations.json", {}) or {}
    for key in REQUIRED_ATTESTATIONS:
        evidence = attestations.get("evidence", {}).get(key) if isinstance(attestations.get("evidence"), dict) else None
        add(results, f"attestation.{key}", attestations.get(key) is True and bool(attestations.get("attested_by")) and bool(attestations.get("attested_at")), f"Human attestation {key} must be true, signed, dated, and evidence-backed.", evidence)

    review = load_json(root / "workflow" / "compliance_review.json", {}) or {}
    review_ok = review.get("official_rules_reviewed") is True and bool(review.get("sources")) and all("mcm.edu.cn" in str(url) for url in review.get("sources", []))
    try:
        reviewed_at = datetime.fromisoformat(review.get("reviewed_at"))
        if reviewed_at.tzinfo is None:
            reviewed_at = reviewed_at.replace(tzinfo=timezone.utc)
        age_days = (datetime.now(timezone.utc) - reviewed_at.astimezone(timezone.utc)).total_seconds() / 86400
        review_ok = review_ok and age_days <= float(config.get("official_review_max_age_days", 7))
    except (TypeError, ValueError):
        age_days = None
        review_ok = False
    snapshot_valid, snapshot_message, snapshot = snapshot_ok(root)
    add(results, "compliance.snapshot", snapshot_valid, snapshot_message, "compliance/rules/current.json")
    add(results, "compliance.current", review_ok and snapshot_valid, f"Official rule review age in days: {age_days}; snapshot={snapshot_message}", "workflow/compliance_review.json")
    log_path = root / "logs" / "ai_usage.jsonl"
    has_logs = log_path.is_file() and any(True for _ in read_jsonl(log_path))
    disclosure = root / "support_materials" / "AI工具使用详情.md"
    disclosure_ok = has_logs or not disclosure.is_file() or "占位" in disclosure.read_text(encoding="utf-8")
    add(results, "disclosure.authentic", disclosure_ok, "Disclosure must come from actual AI logs, not an empty or missing log.", "logs/ai_usage.jsonl")
    if snapshot is not None:
        add(results, "compliance.requirements", bool(snapshot.get("requirements")), "Verified snapshot must map at least one requirement to artifact paths.", "compliance/rules/current.json")

    documents = config.get("final_documents", [])
    if not documents:
        add(results, "documents.configured", False, "No final PDF/Word document is configured.", "workflow/final_gate_config.json")
    for rel in documents:
        path = root / rel
        valid, detail = valid_document(path)
        within_size = path.is_file() and path.stat().st_size <= int(config.get("max_final_document_bytes", 20971520))
        add(results, f"document.{rel}", valid and within_size, f"{detail}; within size limit={within_size}", rel)
    archives = config.get("support_archives")
    if archives is not None and not archives:
        add(results, "submission.archive_configured", False, "No support ZIP/RAR archive is configured.", "workflow/final_gate_config.json")
    for rel in archives or []:
        path = root / rel
        suffix_ok = path.suffix.lower() in {".zip", ".rar"}
        within_size = path.is_file() and path.stat().st_size <= int(config.get("max_support_archive_bytes", 20971520))
        archive_ok = path.is_file() and suffix_ok
        if archive_ok and path.suffix.lower() == ".zip":
            try:
                with zipfile.ZipFile(path) as archive:
                    archive_ok = archive.testzip() is None
            except (OSError, zipfile.BadZipFile):
                archive_ok = False
        add(results, f"submission.archive.{rel}", archive_ok and within_size, f"archive readable={archive_ok}; within size limit={within_size}", rel)
    return results


def write_report(root: Path, results: list[dict[str, Any]]) -> None:
    passed = all(item["status"] == "PASS" for item in results)
    gate_status = {
        gate: ("PASS" if all(item["status"] == "PASS" for item in results if item["gate"] == gate) else "FAIL")
        for gate in GATES
    }
    payload = {"checked_at": now_iso(), "final_gate": "PASS" if passed else "FAIL", "gates": gate_status, "checks": results}
    write_json_atomic(root / "audit" / "final_gate_report.json", payload)
    lines = ["# Final gate report", "", f"- Checked: {payload['checked_at']}", f"- FINAL_GATE: **{payload['final_gate']}**", ""]
    lines.extend(f"- {gate}: **{status}**" for gate, status in gate_status.items())
    lines.extend(["", "| Gate | Status | Check | Message |", "|---|---|---|---|"])
    for item in results:
        message = str(item["message"]).replace("|", "\\|").replace("\n", " ")
        lines.append(f"| {item['gate']} | {item['status']} | `{item['check_id']}` | {message} |")
    (root / "audit").mkdir(parents=True, exist_ok=True)
    (root / "audit" / "final_gate_report.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser(description="Block FINAL unless every CUMCM submission gate passes.")
    parser.add_argument("--root", type=Path, default=ROOT)
    parser.add_argument("--promote", action="store_true", help="Set workflow state to FINAL only on PASS")
    parser.add_argument("--no-write", action="store_true", help="Do not emit audit reports")
    args = parser.parse_args()
    root = args.root.resolve()
    results = check_project(root)
    passed = all(item["status"] == "PASS" for item in results)
    if not args.no_write:
        write_report(root, results)
    print(f"FINAL_GATE = {'PASS' if passed else 'FAIL'}")
    for item in results:
        if item["status"] == "FAIL":
            print(f"FAIL {item['check_id']}: {item['message']}")
    if passed and args.promote:
        state_path = root / "workflow" / "state.json"
        state = load_json(state_path, {})
        timestamp = now_iso()
        state.setdefault("history", []).append({"from": state.get("state"), "to": "FINAL", "timestamp": timestamp, "actor": "scripts/final_gate.py", "reason": "All automated checks and signed human attestations passed.", "issue_ids": []})
        state.update({"state": "FINAL", "updated_at": timestamp, "updated_by": "scripts/final_gate.py", "reason": "FINAL gate passed."})
        write_json_atomic(state_path, state)
        print("Workflow promoted to FINAL")
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
