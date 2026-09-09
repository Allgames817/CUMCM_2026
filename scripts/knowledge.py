"""Provenance-preserving knowledge curation, validation, and retrieval."""
from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

from project_lib import ROOT, load_json, now_iso, sha256_file, write_json_atomic
from registry_lib import index, local, records, validate

FOLDERS = {
    "theory_card": "models",
    "paper_pattern": "paper_patterns",
    "reviewer_case": "reviewer_cases",
    "mistake": "mistakes",
}
DEMO_USAGE = {"DEMO", "SYNTHETIC", "NOT_FOR_COMPETITION_USE"}
OFFICIAL_SOURCE_TYPES = {"official_rule", "official_rubric", "organizer_guidance"}
AUTHORITATIVE = {"official", "textbook", "peer_reviewed", "software_docs"}
LOCATOR_TYPES = {"chapter", "section", "page_range", "equation", "figure", "table", "heading", "fragment"}
SCHEMA_VERSION = "2.5"
CARD_ID_RE = re.compile(r"[A-Za-z0-9_-]+")
TAXONOMY_NAMES = (
    "problem_types", "model_families", "experiment_types",
    "figure_roles", "reviewer_dimensions",
)
CORPUS_FILES = (
    "knowledge/corpus/textbook_candidates.yaml",
    "knowledge/corpus/paper_candidates.yaml",
    "knowledge/corpus/reviewer_source_candidates.yaml",
)
TOKEN = re.compile(r"[a-z0-9_]+")
SCORE_WEIGHTS = {
    "mechanism_match": 0.22,
    "assumption_match": 0.12,
    "problem_type_match": 0.12,
    "data_match": 0.10,
    "validation_match": 0.08,
    "boundary_match": 0.08,
    "computational_match": 0.06,
    "source_authority": 0.10,
    "confidence": 0.06,
    "human_review_status": 0.04,
    "keyword_overlap": 0.02,
}


def tokens(text: object) -> set[str]:
    if isinstance(text, list):
        text = " ".join(str(item) for item in text)
    return set(TOKEN.findall(str(text or "").lower()))


def overlap(a: object, b: object) -> float:
    left, right = tokens(a), tokens(b)
    if not left or not right:
        return 0.0
    return len(left & right) / len(left)


def load_taxonomy(root: Path, name: str) -> dict[str, dict]:
    path = root / "knowledge" / "taxonomy" / f"{name}.yaml"
    if not path.is_file():
        raise ValueError(f"Missing taxonomy {name}")
    items: list[dict] = []
    current = None
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.split("#", 1)[0].rstrip()
        if not line.strip():
            continue
        stripped = line.strip()
        if stripped.startswith("- id:"):
            current = {"id": stripped.split(":", 1)[1].strip().strip("\"'")}
            items.append(current)
        elif current is not None and line.startswith("    ") and ":" in stripped:
            key, value = stripped.split(":", 1)
            current[key.strip()] = value.strip().strip("\"'")
    if not items:
        raise ValueError(f"Empty taxonomy {name}")
    result = {}
    for item in items:
        ident = item.get("id")
        if not ident or ident in result:
            raise ValueError(f"Missing/duplicate taxonomy id in {name}: {ident}")
        result[ident] = item
    return result


def load_taxonomies(root: Path) -> dict[str, set[str]]:
    return {name: set(load_taxonomy(root, name)) for name in TAXONOMY_NAMES}


def card_id_of(card: dict) -> str:
    return str(card.get("card_id") or card.get("pattern_id") or card.get("mistake_id") or "")


def criterion_class_of(card: dict) -> str | None:
    return card.get("criterion_class") or card.get("criterion_type")


def is_demo(card: dict) -> bool:
    return card.get("usage") in DEMO_USAGE


def normalize_card(card: dict) -> dict:
    card = dict(card)
    if not card.get("card_id"):
        alias = card.get("pattern_id") or card.get("mistake_id")
        if alias:
            card["card_id"] = alias
    if not card.get("criterion_class") and card.get("criterion_type"):
        card["criterion_class"] = card["criterion_type"]
    types = list(card.get("problem_types") or [])
    if card.get("problem_type") and card["problem_type"] not in types:
        types.append(card["problem_type"])
        card["problem_types"] = types
    return card


def iter_cards(root: Path):
    for kind, folder in FOLDERS.items():
        directory = root / "knowledge" / folder
        if not directory.is_dir():
            continue
        for path in directory.rglob("*.json"):
            yield kind, path, load_json(path, {}) or {}


def parse_anchor(anchor, card_source_ids: list[str]) -> dict:
    if isinstance(anchor, str):
        if not anchor.strip():
            raise ValueError("malformed anchor: empty string")
        return {"form": "string", "locator": anchor.strip(), "source_id": None}
    if not isinstance(anchor, dict):
        raise ValueError("malformed anchor: expected string or object")
    locator = str(anchor.get("locator") or "").strip()
    locator_type = anchor.get("locator_type")
    source_id = anchor.get("source_id")
    if not locator:
        raise ValueError("malformed anchor: empty locator")
    if locator_type not in LOCATOR_TYPES:
        raise ValueError(f"malformed anchor: illegal locator_type {locator_type}")
    if not source_id:
        raise ValueError("malformed anchor: missing source_id")
    if source_id not in card_source_ids:
        raise ValueError(f"unverifiable anchor: {source_id} is not among card source_ids")
    return {"form": "object", "locator": locator, "locator_type": locator_type, "source_id": source_id}


def check_source_hash(root: Path, source: dict) -> None:
    target = source.get("url_or_path") or ""
    digest = source.get("content_hash")
    if not target or target.startswith(("https://", "http://")):
        return
    path = local(root, target)
    if not path.is_file():
        raise ValueError(f"Source file missing: {target}")
    actual = sha256_file(path)
    if digest not in {None, "UNKNOWN", actual}:
        raise ValueError(f"source content hash drift: {source.get('source_id')}")


def check_source(root: Path, source: dict) -> None:
    validate("source", source, root)
    version = source.get("schema_version")
    if version not in {None, SCHEMA_VERSION}:
        raise ValueError(f"schema-version mismatch: {version}")
    if not CARD_ID_RE.fullmatch(str(source.get("source_id") or "")):
        raise ValueError(f"malformed source_id: {source.get('source_id')}")
    check_source_hash(root, source)


def problem_types_of(card: dict) -> list[str]:
    values = list(card.get("problem_types") or [])
    if card.get("problem_type") and card["problem_type"] not in values:
        values.append(card["problem_type"])
    return values


def check_taxonomy(kind: str, card: dict, taxonomies: dict[str, set[str]]) -> None:
    if kind == "theory_card":
        family = card.get("model_family")
        if family not in taxonomies["model_families"]:
            raise ValueError(f"invalid taxonomy value: model_family={family}")
        for item in problem_types_of(card):
            if item not in taxonomies["problem_types"]:
                raise ValueError(f"invalid taxonomy value: problem_type={item}")
    if kind == "paper_pattern":
        for item in card.get("problem_types") or []:
            if item not in taxonomies["problem_types"]:
                raise ValueError(f"invalid taxonomy value: problem_type={item}")
        for item in card.get("figure_roles") or []:
            if item not in taxonomies["figure_roles"]:
                raise ValueError(f"invalid taxonomy value: figure_role={item}")
        stage = card.get("paper_stage")
        if stage and stage not in taxonomies.get("figure_roles", set()) and stage not in {
            "abstract", "body", "results", "discussion", "appendix", "UNKNOWN", "NOT_APPLICABLE",
        } and stage not in {
            "abstract", "problem_analysis", "assumption", "notation", "preprocessing",
            "model_selection", "model_derivation", "algorithm_description", "experiment",
            "validation", "sensitivity", "robustness", "results", "figure", "table",
            "conclusion", "limitations", "transition", "evidence_chain",
        }:
            raise ValueError(f"invalid taxonomy value: paper_stage={stage}")
    dimension = card.get("dimension")
    if dimension and dimension not in taxonomies["reviewer_dimensions"]:
        raise ValueError(f"invalid taxonomy value: dimension={dimension}")


def official_sources(card: dict, sources: dict) -> list[dict]:
    return [
        sources[sid] for sid in card.get("source_ids", [])
        if sid in sources and sources[sid].get("source_type") in OFFICIAL_SOURCE_TYPES
    ]


def check_card(root: Path, kind: str, card: dict, catalog: dict | None = None,
               taxonomies: dict[str, set[str]] | None = None) -> dict:
    card = normalize_card(card)
    validate(kind, card, root)
    ident = card_id_of(card)
    if not CARD_ID_RE.fullmatch(ident):
        raise ValueError(f"malformed ID: {ident}")
    version = card.get("schema_version")
    if version not in {None, SCHEMA_VERSION}:
        raise ValueError(f"schema-version mismatch: {version}")
    if is_demo(card) and card.get("human_review_status") == "verified":
        raise ValueError("DEMO/SYNTHETIC card must not be verified")

    source_items = records(root, "knowledge/sources/source_registry.json") if (root / "knowledge/sources/source_registry.json").exists() else []
    sources = index(source_items, "source_id") if source_items else {}
    source_ids = list(card.get("source_ids") or [])
    if not source_ids:
        raise ValueError("empty provenance on production knowledge")
    for sid in source_ids:
        if sid not in sources:
            raise ValueError(f"Unresolved source {sid}")
        if card.get("human_review_status") == "verified" and sources[sid].get("human_review_status") != "verified":
            raise ValueError("Cannot promote a card with unverified sources")
        check_source_hash(root, sources[sid])

    anchors = card.get("source_anchors") or []
    if not anchors:
        raise ValueError("source anchor is missing where required")
    for anchor in anchors:
        parsed = parse_anchor(anchor, source_ids)
        if parsed["source_id"] and parsed["source_id"] not in sources:
            raise ValueError(f"nonexistent source in anchor: {parsed['source_id']}")

    supporting = list(card.get("supporting_sources") or [])
    for sid in supporting:
        if sid not in sources:
            raise ValueError(f"dangling supporting-source: {sid}")

    criterion = criterion_class_of(card)
    if criterion == "OFFICIAL_CRITERION":
        verified_official = [
            item for item in official_sources(card, sources)
            if item.get("human_review_status") == "verified"
        ]
        if not verified_official:
            raise ValueError("Official criterion needs a verified official source")
        if card.get("human_review_status") != "verified":
            raise ValueError("OFFICIAL_CRITERION requires verified human review")

    if kind == "mistake" and not any(sources[s].get("source_type") == "retrospective_internal" for s in source_ids if s in sources):
        raise ValueError("Mistakes require actual internal audit/retrospective provenance")
    if kind == "mistake" and card.get("confidence") == "high" and card.get("evidence_status") != "EVIDENCE_BACKED":
        raise ValueError("HIGH-confidence mistakes must be EVIDENCE_BACKED")
    if kind == "mistake" and card.get("human_review_status") == "verified" and card.get("evidence_status") == "HINDSIGHT_SPECULATION":
        raise ValueError("Hindsight speculation cannot be promoted")

    high_risk = (
        kind == "theory_card"
        or criterion == "OFFICIAL_CRITERION"
        or card.get("central") is True
        or (card.get("award_level") not in {None, "UNKNOWN", "NOT_APPLICABLE"})
    )
    if card.get("confidence") == "high" and high_risk and card.get("human_review_status") != "verified":
        raise ValueError("HIGH-confidence record lacks mandatory human review")
    if card.get("confidence") == "high":
        if any(sources[s].get("human_review_status") != "verified" for s in source_ids):
            raise ValueError("HIGH confidence requires verified sources")
        if kind != "mistake" and not any(sources[s].get("authority_level") in AUTHORITATIVE for s in source_ids):
            raise ValueError("HIGH confidence requires an authoritative source")

    if taxonomies is None and (root / "knowledge/taxonomy").is_dir():
        taxonomies = load_taxonomies(root)
    if taxonomies:
        check_taxonomy(kind, card, taxonomies)

    canonical = card.get("canonical_card_id") or card.get("canonical_pattern_id")
    if canonical:
        if canonical == ident:
            raise ValueError("canonical-card self-reference")
        if catalog is not None and canonical not in catalog:
            raise ValueError(f"invalid canonical-card reference: {canonical}")

    return card


def canonical_cycles(catalog: dict[str, dict]) -> list[str]:
    errors = []
    for ident, meta in catalog.items():
        seen = []
        current = ident
        while current:
            if current in seen:
                errors.append(f"circular canonical reference: {' -> '.join(seen + [current])}")
                break
            seen.append(current)
            node = catalog.get(current) or {}
            current = node.get("canonical_card_id") or node.get("canonical_pattern_id")
            if current and current not in catalog:
                errors.append(f"invalid canonical-card reference: {current}")
                break
    return errors


def corpus_errors(root: Path) -> list[str]:
    errors = []
    for rel in CORPUS_FILES:
        path = root / rel
        if not path.is_file():
            continue
        text = path.read_text(encoding="utf-8")
        in_demo = False
        pending_source = None
        for raw in text.splitlines():
            stripped = raw.split("#", 1)[0].rstrip()
            if not stripped.strip():
                continue
            if stripped.startswith("demo_candidates:"):
                in_demo = True
                continue
            if stripped.startswith("candidates:"):
                in_demo = False
                continue
            if stripped.strip().startswith("- source_id:") or stripped.strip().startswith("source_id:"):
                pending_source = stripped.split(":", 1)[1].strip()
            if pending_source and ("usage:" in stripped or "selection_status:" in stripped):
                value = stripped.split(":", 1)[1].strip()
                if not in_demo and value not in DEMO_USAGE:
                    errors.append(f"{rel}: unlabeled production candidate {pending_source}")
                pending_source = None
        if pending_source and not in_demo:
            errors.append(f"{rel}: unlabeled production candidate {pending_source}")
    return errors


def knowledge_errors(root: Path) -> list[str]:
    errors: list[str] = []
    source_file = root / "knowledge/sources/source_registry.json"
    sources = []
    if source_file.exists():
        try:
            sources = records(root, "knowledge/sources/source_registry.json")
            index(sources, "source_id")
            for source in sources:
                try:
                    check_source(root, source)
                except ValueError as exc:
                    errors.append(f"{source.get('source_id')}: {exc}")
        except ValueError as exc:
            errors.append(str(exc))

    taxonomies = None
    if (root / "knowledge/taxonomy").is_dir():
        try:
            taxonomies = load_taxonomies(root)
        except ValueError as exc:
            errors.append(str(exc))

    catalog: dict[str, dict] = {}
    seen: dict[str, str] = {}
    loaded = []
    for kind, path, raw in iter_cards(root):
        card = normalize_card(raw)
        ident = card_id_of(card)
        if not ident:
            errors.append(f"{path.name}: missing required card_id")
            continue
        if ident in seen:
            errors.append(f"duplicate knowledge ID {ident}")
        seen[ident] = str(path)
        catalog[ident] = card
        loaded.append((kind, path, card))

    if loaded and taxonomies is None:
        errors.append("knowledge cards exist but taxonomy/ is missing")

    for kind, path, card in loaded:
        try:
            check_card(root, kind, card, catalog=catalog, taxonomies=taxonomies)
        except ValueError as exc:
            errors.append(f"{path.name}: {exc}")

    errors.extend(canonical_cycles(catalog))
    if (root / "knowledge/corpus").is_dir():
        errors.extend(corpus_errors(root))
    return errors


def authority_score(card: dict, sources: dict) -> float:
    ranks = {"official": 1.0, "textbook": 0.9, "peer_reviewed": 0.8, "software_docs": 0.7,
             "contest_paper": 0.5, "internal": 0.4, "UNKNOWN": 0.2}
    values = [ranks.get(sources[sid].get("authority_level"), 0.2) for sid in card.get("source_ids", []) if sid in sources]
    return max(values) if values else 0.0


def score_card(kind: str, card: dict, query: dict, sources: dict) -> dict:
    mechanism_field = " ".join(filter(None, [card.get("mechanism"), card.get("decision_question"), card.get("pattern_summary"), card.get("criterion")]))
    assumption_field = " ".join(card.get("assumptions") or []) + " " + str(card.get("when_to_use") or "")
    data_field = " ".join(card.get("required_data") or []) + " " + " ".join(card.get("variables") or [])
    validation_field = " ".join(card.get("validation_methods") or []) + " " + str(card.get("expected_evidence") or "")
    query_types = set(query.get("problem_types") or tokens(query.get("structure")))
    card_types = set(problem_types_of(card))
    type_match = 1.0 if card_types and (query_types & card_types or any(item in tokens(query.get("structure")) for item in card_types)) else 0.0
    if query.get("dimension") and (card.get("dimension") == query["dimension"] or query["dimension"] in tokens(card.get("criterion"))):
        type_match = max(type_match, 0.8)
    if query.get("stage") and query["stage"] in {card.get("paper_stage"), card.get("pattern_type")}:
        type_match = max(type_match, 0.8)
    signals = {
        "mechanism_match": overlap(query.get("mechanism"), mechanism_field),
        "assumption_match": overlap(query.get("constraints") or query.get("mechanism"), assumption_field or card.get("when_not_to_use")),
        "problem_type_match": type_match,
        "data_match": overlap(query.get("data") or query.get("structure"), data_field or card.get("required_data")),
        "validation_match": overlap(query.get("structure"), validation_field or card.get("diagnostics")),
        "boundary_match": overlap((query.get("constraints") or "") + " " + (query.get("structure") or ""), card.get("boundary_conditions") or card.get("when_not_to_use")),
        "computational_match": overlap(query.get("structure"), card.get("computational_complexity") or card.get("solver_options")),
        "source_authority": authority_score(card, sources),
        "confidence": {"high": 1.0, "medium": 0.6, "low": 0.3, "UNKNOWN": 0.1}.get(card.get("confidence"), 0.1),
        "human_review_status": 1.0 if card.get("human_review_status") == "verified" else 0.0,
        "keyword_overlap": overlap(
            " ".join(filter(None, [query.get("mechanism"), query.get("structure"), query.get("constraints"), query.get("data")])),
            json.dumps(card, ensure_ascii=False),
        ),
    }
    structured = sum(signals[key] * SCORE_WEIGHTS[key] for key in SCORE_WEIGHTS if key != "keyword_overlap")
    if structured <= 0:
        return {"score": 0.0, "signals": signals, "eligible": False}
    score = structured + signals["keyword_overlap"] * SCORE_WEIGHTS["keyword_overlap"]
    return {"score": round(score, 4), "signals": signals, "eligible": True}


def production_index(root: Path, kind: str | None = None, include_pending: bool = False) -> list[dict]:
    taxonomies = load_taxonomies(root) if (root / "knowledge/taxonomy").is_dir() else None
    catalog = {card_id_of(normalize_card(card)): normalize_card(card) for _kind, _path, card in iter_cards(root)}
    items = []
    for card_kind, path, raw in iter_cards(root):
        if kind and card_kind != kind:
            continue
        card = normalize_card(raw)
        if is_demo(card):
            continue
        status = card.get("human_review_status")
        if status != "verified" and not (include_pending and status == "pending"):
            continue
        check_card(root, card_kind, card, catalog=catalog, taxonomies=taxonomies)
        items.append({"kind": card_kind, "path": path, "card": card})
    return items


def retrieve_candidates(root: Path, query: dict, include_pending: bool = False) -> list[dict]:
    source_items = records(root, "knowledge/sources/source_registry.json") if (root / "knowledge/sources/source_registry.json").exists() else []
    sources = index(source_items, "source_id") if source_items else {}
    matches = []
    for item in production_index(root, query.get("kind"), include_pending=include_pending):
        scored = score_card(item["kind"], item["card"], query, sources)
        if not scored["eligible"]:
            continue
        matches.append({
            "card_id": card_id_of(item["card"]),
            "kind": item["kind"],
            "path": str(item["path"]),
            "score": scored["score"],
            "signals": scored["signals"],
        })
    return sorted(matches, key=lambda row: -row["score"])


def ingest_source(root: Path, file: Path) -> None:
    source = load_json(file)
    check_source(root, source)
    existing = records(root, "knowledge/sources/source_registry.json")
    if source["source_id"] in {item.get("source_id") for item in existing}:
        raise ValueError("Duplicate source ID; explicitly review updates")
    if not source["url_or_path"].startswith(("https://", "http://")):
        path = local(root, source["url_or_path"])
        if not path.is_file():
            raise ValueError("Source file missing")
        actual = sha256_file(path)
        if source["content_hash"] not in {"UNKNOWN", actual}:
            raise ValueError("Source hash mismatch")
        source["content_hash"] = actual
    source["ingested_at"] = now_iso()
    write_json_atomic(root / "knowledge/sources/source_registry.json", existing + [source])


def ingest_card(root: Path, kind: str, file: Path) -> None:
    taxonomies = load_taxonomies(root) if (root / "knowledge/taxonomy").is_dir() else None
    catalog = {card_id_of(normalize_card(card)): normalize_card(card) for _kind, _path, card in iter_cards(root)}
    card = check_card(root, kind, load_json(file), catalog=catalog, taxonomies=taxonomies)
    ident = card_id_of(card)
    for _kind, path, existing in iter_cards(root):
        if card_id_of(normalize_card(existing)) == ident:
            raise ValueError("Duplicate card ID")
    destination = root / "knowledge" / FOLDERS[kind] / f"{ident}.json"
    write_json_atomic(destination, card)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=ROOT)
    sub = parser.add_subparsers(dest="action", required=True)
    source_cmd = sub.add_parser("ingest-source")
    source_cmd.add_argument("file", type=Path)
    card_cmd = sub.add_parser("ingest-card")
    card_cmd.add_argument("kind", choices=FOLDERS)
    card_cmd.add_argument("file", type=Path)
    retrieve_cmd = sub.add_parser("retrieve")
    retrieve_cmd.add_argument("--mechanism", required=True)
    retrieve_cmd.add_argument("--structure", required=True)
    retrieve_cmd.add_argument("--constraints", default="")
    retrieve_cmd.add_argument("--data", default="")
    retrieve_cmd.add_argument("--kind", choices=FOLDERS, default=None)
    retrieve_cmd.add_argument("--stage", default="")
    retrieve_cmd.add_argument("--dimension", default="")
    retrieve_cmd.add_argument("--problem-type", action="append", dest="problem_types")
    retrieve_cmd.add_argument(
        "--include-pending",
        action="store_true",
        help="CURATION evaluation only: include pending cards. Production retrieve stays verified-only.",
    )
    sub.add_parser("validate")
    args = parser.parse_args()
    try:
        if args.action == "ingest-source":
            ingest_source(args.root, args.file)
        elif args.action == "ingest-card":
            ingest_card(args.root, args.kind, args.file)
        elif args.action == "validate":
            errors = knowledge_errors(args.root)
            if errors:
                print("KNOWLEDGE = FAIL")
                for item in errors:
                    print(f"- {item}")
                return 1
            print("KNOWLEDGE = PASS")
        else:
            query = {
                "mechanism": args.mechanism,
                "structure": args.structure,
                "constraints": args.constraints,
                "data": args.data,
                "kind": args.kind,
                "stage": args.stage or None,
                "dimension": args.dimension or None,
                "problem_types": args.problem_types or [],
            }
            matches = retrieve_candidates(args.root, query, include_pending=args.include_pending)
            print(json.dumps({
                "mode": "RETRIEVAL_MODE",
                "candidates": matches,
                "selection": "NOT_PERFORMED; inspect mechanism, assumptions, data, boundaries, validation and compare experiments",
                "keyword_only": False,
            }, ensure_ascii=False, indent=2))
        return 0
    except (ValueError, OSError, TypeError, KeyError) as exc:
        print(f"FAIL: {exc}")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
