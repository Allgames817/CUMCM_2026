"""Maintain/export the Round 2 JSON Schema contracts (no knowledge population)."""
from pathlib import Path
from project_lib import ROOT, write_json_atomic

S = {"type": "string", "minLength": 1}
L = {"type": "array", "items": S}
O = {"type": "object"}
B = {"type": "boolean"}
N = {"type": "number"}

def enum(*values):
    return {"enum": list(values)}


KNOWLEDGE_SCHEMA_VERSION = "2.5"
AUTHORITY = enum("official", "textbook", "peer_reviewed", "contest_paper", "software_docs", "internal", "UNKNOWN")
PATTERN_TYPES = enum(
    "abstract", "problem_analysis", "assumption", "notation", "preprocessing",
    "model_selection", "model_derivation", "algorithm_description", "experiment",
    "validation", "sensitivity", "robustness", "results", "figure", "table",
    "conclusion", "limitations", "transition", "evidence_chain",
)
LOCATOR_TYPES = enum("chapter", "section", "page_range", "equation", "figure", "table", "heading", "fragment")
USAGE = enum("PRODUCTION", "DEMO", "SYNTHETIC", "NOT_FOR_COMPETITION_USE")


def contract(name, fields, extra=None, optional=None):
    properties = {key: S for key in fields.split()}
    extra = extra or {}
    optional = optional or {}
    properties.update(extra)
    properties.update(optional)
    required = list(fields.split()) + list(extra)
    return {"$schema": "https://json-schema.org/draft/2020-12/schema",
            "title": name, "type": "object", "required": required,
            "properties": properties, "additionalProperties": True}


SOURCE_ANCHOR = {
    "type": "object",
    "required": ["source_id", "locator_type", "locator"],
    "properties": {
        "source_id": S,
        "locator_type": LOCATOR_TYPES,
        "locator": S,
        "note": S,
    },
    "additionalProperties": True,
}
SOURCE_ANCHORS = {"type": "array", "minItems": 1, "items": {"oneOf": [S, SOURCE_ANCHOR]}}
REVIEW = enum("pending", "verified", "rejected", "needs_revision", "UNKNOWN")
PROVENANCE = dict(
    source_ids={**L, "minItems": 1},
    source_anchors=SOURCE_ANCHORS,
    confidence=enum("low", "medium", "high", "UNKNOWN"),
    human_review_status=REVIEW,
)
KNOWLEDGE_OPTIONAL = {
    "schema_version": {"const": KNOWLEDGE_SCHEMA_VERSION},
    "usage": USAGE,
    "supporting_sources": L,
    "variant_notes": S,
    "canonical_card_id": S,
    "title": S,
    "notes": S,
}
SCHEMAS = {}
SCHEMAS["source"] = contract(
    "Source",
    "source_id title year publisher url_or_path competition problem award_level license_or_usage_note content_hash ingested_at verified_at",
    {
        "authors": {"oneOf": [L, {"const": "UNKNOWN"}]},
        "human_review_status": REVIEW,
        "authority_level": AUTHORITY,
        "source_type": enum(
            "official_rule", "official_rubric", "textbook", "academic_book", "academic_paper",
            "high_scoring_contest_paper", "organizer_guidance", "software_documentation",
            "retrospective_internal",
        ),
    },
    {"notes": S, "schema_version": {"const": KNOWLEDGE_SCHEMA_VERSION}},
)
SCHEMAS["theory_card"] = contract(
    "Theory Card",
    "card_id model_family problem_type mechanism when_to_use when_not_to_use derivation_summary parameter_estimation computational_complexity boundary_conditions common_misuse",
    {
        **{k: L for k in "assumptions variables core_equations solver_options diagnostics validation_methods sensitivity_methods robustness_methods failure_modes related_models".split()},
        **PROVENANCE,
    },
    {
        **KNOWLEDGE_OPTIONAL,
        "decision_question": S,
        "required_data": L,
        "baseline_options": L,
        "selection_signals": L,
        "rejection_signals": L,
        "problem_types": L,
        "central": B,
    },
)
SCHEMAS["paper_pattern"] = contract(
    "Paper Pattern",
    "card_id source_paper competition year problem award_level pattern evidence_location why_effective where_applies where_not_to_copy abstraction_level",
    {**PROVENANCE, "pattern_type": PATTERN_TYPES},
    {
        **KNOWLEDGE_OPTIONAL,
        "canonical_pattern_id": S,
        "pattern_id": S,
        "pattern_summary": S,
        "structure": S,
        "required_evidence": L,
        "paper_stage": S,
        "problem_types": L,
        "figure_roles": L,
        "table_roles": L,
        "common_bad_variant": S,
        "source_papers": L,
        "why_it_works": S,
        "when_to_use": S,
        "when_not_to_use": S,
        "context": S,
        "problem_being_solved": S,
    },
)
SCHEMAS["reviewer_case"] = contract(
    "Reviewer Case",
    "card_id criterion expected_evidence excellent_signal acceptable_signal weak_signal likely_penalty remediation",
    {
        **PROVENANCE,
        "red_flags": L,
        "severity": enum("P0", "P1", "P2"),
        "criterion_class": enum("OFFICIAL_CRITERION", "DERIVED_REVIEW_HEURISTIC", "INTERNAL_HEURISTIC"),
    },
    {
        **KNOWLEDGE_OPTIONAL,
        "criterion_type": enum("OFFICIAL_CRITERION", "DERIVED_REVIEW_HEURISTIC", "INTERNAL_HEURISTIC"),
        "context": S,
        "diagnostic_questions": L,
        "destination_skill": S,
        "verification_method": S,
        "likely_quality_impact": S,
    },
)
SCHEMAS["mistake"] = contract(
    "Mistake",
    "card_id symptom root_cause detection prevention reusable_test",
    {**PROVENANCE, "severity": enum("P0", "P1", "P2"), "occurrence_ids": {**L, "minItems": 1}},
    {
        **KNOWLEDGE_OPTIONAL,
        "mistake_id": S,
        "stage": S,
        "impact": S,
        "repair": S,
        "detection_method": S,
        "evidence_status": enum("EVIDENCE_BACKED", "HINDSIGHT_SPECULATION"),
        "speculation_note": S,
        "decision_ids": L,
        "experiment_ids": L,
        "audit_issue_ids": L,
        "affected_artifacts": L,
        "generalizable_lesson": S,
        "promoted_at": S,
        "source": S,
    },
)
KNOWLEDGE_ONLY = {
    "source_anchor": {
        "$schema": "https://json-schema.org/draft/2020-12/schema",
        "title": "Source Anchor",
        **SOURCE_ANCHOR,
    },
    "corpus_candidate": {
        "$schema": "https://json-schema.org/draft/2020-12/schema",
        "title": "Corpus Candidate",
        "type": "object",
        "required": ["source_id", "priority", "selection_status"],
        "properties": {
            "source_id": S,
            "priority": enum("P0", "P1", "P2"),
            "selection_status": enum("proposed", "approved", "rejected", "deferred", "DEMO", "NOT_FOR_COMPETITION_USE"),
            "why_authoritative": S,
            "target_chapters": L,
            "target_model_families": L,
            "expected_theory_cards": L,
            "competition": S,
            "year": S,
            "problem": S,
            "award_or_reliability_evidence": S,
            "why_selected": S,
            "expected_patterns": L,
            "distinctive_value": S,
            "duplication_risk": S,
            "authority": S,
            "what_criteria_it_supports": L,
            "official_or_derived": enum("official", "derived", "internal", "UNKNOWN"),
            "usage": USAGE,
            "notes": S,
        },
        "additionalProperties": True,
    },
    "retrieval_query": {
        "$schema": "https://json-schema.org/draft/2020-12/schema",
        "title": "Retrieval Query",
        "type": "object",
        "required": ["mechanism", "structure"],
        "properties": {
            "mechanism": S,
            "structure": S,
            "constraints": S,
            "data": S,
            "kind": enum("theory_card", "paper_pattern", "reviewer_case", "mistake"),
            "stage": S,
            "dimension": S,
            "problem_types": L,
        },
        "additionalProperties": True,
    },
}
SCHEMAS["experiment"] = contract("Experiment", "experiment_id question_id model_id hypothesis code_entrypoint started_at finished_at notes", {
    "config": O, "input_hashes": O, "random_seed": {"type": "integer"}, "environment": O,
    "status": enum("planned", "running", "succeeded", "failed", "unavailable"), "metrics": O,
    "result_files": L, "figure_candidates": L, "decision_ids": L, "command": L,
    "output_hashes": O, "code_hashes": O, "role": enum("baseline", "main", "backup", "validation", "sensitivity", "robustness", "ablation", "diagnostic"),
    "return_code": {"type": ["integer", "null"]}})
SCHEMAS["figure"] = contract("Figure", "figure_id question_answered source_result script chart_type x_definition y_definition caption paper_section", {
    "source_data": L, "units": O, "claim_ids": L, "status": enum("planned", "exploratory", "generated", "final", "used", "stale", "rejected"),
    "role": enum("exploratory", "validation", "diagnostic", "comparison", "sensitivity", "robustness", "optimization", "explanatory", "manuscript"),
    "path": S, "source_hashes": O})
SCHEMAS["artifact"] = contract("Evidence node", "id kind status", {
    "depends_on": L, "files": L, "hashes": O, "metadata": O})
SCHEMAS["decision"] = contract("Decision", "decision_id timestamp decision reason classification", {
    "classification": enum("FACT", "ASSUMPTION", "AI_SUGGESTION"), "evidence": L, "alternatives": L, "human_review_status": REVIEW})
SCHEMAS["human_review"] = contract("Human review", "review_id subject decision reviewer reviewed_at", {
    "decision": enum("approved", "rejected", "needs_changes"), "evidence_hashes": {**O, "minProperties": 1}, "notes": S})
SCHEMAS["ai_interaction"] = contract("AI interaction", "interaction_id timestamp stage skill task input_summary output_summary human_correction verification_method model_or_tool notes", {
    "files_affected": L, "decision_ids": L, "human_verified": B, "accepted_rejected_modified": enum("accepted", "rejected", "modified", "pending"),
    "human_review_status": REVIEW, "core_work": B})
SCHEMAS["review_finding"] = contract("Review finding", "finding_id dimension strength weakness expected_award_impact recommended_remediation destination_skill verification_method", {
    "evidence": {**L, "minItems": 1}, "severity": enum("P0", "P1", "P2"), "criterion_class": enum("OFFICIAL_CRITERION", "DERIVED_REVIEW_HEURISTIC", "INTERNAL_HEURISTIC"), "source_ids": L,
    "status": enum("open", "in_progress", "resolved", "accepted_risk")})
SCHEMAS["rule_snapshot"] = contract("Current official rule snapshot", "snapshot_id competition official_url snapshot_path content_hash retrieved_at verified_at verified_by", {
    "source_ids": {**L, "minItems": 1}, "human_review_status": REVIEW, "phase": enum("pre_contest", "post_release"),
    "requirements": {"type": "array", "minItems": 1, "items": contract("Requirement", "requirement_id anchor interpretation", {"artifact_paths": L})}})
SCHEMAS["stage_gate"] = contract("Stage gate", "state owner", {"required_files": L, "human_subjects": L, "checks": L})
SCHEMAS["task"] = contract("Task", "task_id description owner status", {"classification": enum("BLOCKING", "HIGH_VALUE", "OPTIONAL", "ABANDON"), "issue_ids": L,
    "expected_benefit": N, "risk": N, "estimated_hours": N, "speculative": B, "decision_ids": L})
SCHEMAS["data_contract"] = contract("Data inspection contract", "dataset", {"columns": O, "expected_rows": {"type": ["integer", "null"]}, "unique_key": L, "split_column": {"type": ["string", "null"]}, "entity_column": {"type": ["string", "null"]}, "dimension_checks": {"type": "array", "items": O}})


def main():
    for name, schema in SCHEMAS.items():
        write_json_atomic(ROOT / "schemas" / f"{name}.schema.json", schema)
    for name, schema in KNOWLEDGE_ONLY.items():
        write_json_atomic(ROOT / "knowledge" / "schemas" / f"{name}.schema.json", schema)
    print(f"Exported {len(SCHEMAS)} schemas and {len(KNOWLEDGE_ONLY)} knowledge contracts")


if __name__ == "__main__":
    main()
