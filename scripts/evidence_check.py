from __future__ import annotations

import argparse
import csv
import hashlib
import json
import re
from collections import Counter, defaultdict, deque
from pathlib import Path
from typing import Any

from project_lib import ROOT


REQUIRED_ANCESTORS = {"result", "experiment", "script", "input"}


def issue(code: str, message: str, path: str = "paper/evidence_graph.json",
          severity: str = "ERROR") -> dict[str, str]:
    return {"code": code, "severity": severity, "status": "FAIL", "message": message, "path": path}


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _critical_registry_claims(root: Path) -> set[str]:
    path = root / "paper" / "claim_registry.csv"
    if not path.is_file():
        return set()
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        return {
            row.get("claim_id", "").strip()
            for row in csv.DictReader(handle)
            if row.get("importance", "").strip().lower() in {"core", "key", "critical"}
        }


def _ancestors(start: str, incoming: dict[str, set[str]], nodes: dict[str, dict[str, Any]]) -> set[str]:
    found: set[str] = set()
    queue = deque(incoming.get(start, set()))
    while queue:
        node_id = queue.popleft()
        if node_id in found:
            continue
        found.add(node_id)
        queue.extend(incoming.get(node_id, set()) - found)
    return {str(nodes[node_id].get("type", "")).lower() for node_id in found if node_id in nodes}


def check_evidence_graph(root: Path = ROOT, graph_path: Path | None = None) -> list[dict[str, str]]:
    root = root.resolve()
    graph_path = graph_path or root / "paper" / "evidence_graph.json"
    if not graph_path.is_file():
        return [issue("EVIDENCE_GRAPH_MISSING", "paper/evidence_graph.json does not exist.")]
    try:
        graph = json.loads(graph_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        return [issue("EVIDENCE_GRAPH_INVALID", f"Cannot read evidence graph: {exc}.")]
    raw_nodes, edges = graph.get("nodes"), graph.get("edges")
    if not isinstance(raw_nodes, list) or not isinstance(edges, list):
        return [issue("EVIDENCE_GRAPH_SCHEMA", "nodes and edges must both be arrays.")]

    issues: list[dict[str, str]] = []
    node_ids = [str(node.get("id", "")).strip() for node in raw_nodes if isinstance(node, dict)]
    for node_id, count in Counter(node_ids).items():
        if not node_id:
            issues.append(issue("EVIDENCE_NODE_ID_MISSING", "A node has no id."))
        elif count > 1:
            issues.append(issue("EVIDENCE_NODE_DUPLICATE", f"Node id {node_id!r} occurs {count} times."))
    nodes = {
        str(node.get("id")).strip(): node
        for node in raw_nodes if isinstance(node, dict) and str(node.get("id", "")).strip()
    }
    incoming: dict[str, set[str]] = defaultdict(set)
    for edge in edges:
        if not isinstance(edge, dict):
            issues.append(issue("EVIDENCE_EDGE_SCHEMA", "Every edge must be an object."))
            continue
        source, target = str(edge.get("from", "")).strip(), str(edge.get("to", "")).strip()
        if source not in nodes or target not in nodes:
            issues.append(issue("EVIDENCE_EDGE_DANGLING", f"Dangling edge {source!r} -> {target!r}."))
        else:
            incoming[target].add(source)

    for node_id, node in nodes.items():
        rel = str(node.get("path", "")).strip()
        if rel:
            artifact = root / rel
            if not artifact.is_file():
                issues.append(issue("EVIDENCE_ARTIFACT_MISSING", f"{node_id} path does not exist: {rel}.", rel))
            expected_hash = str(node.get("sha256", "")).strip().lower()
            if expected_hash:
                if not re.fullmatch(r"[0-9a-f]{64}", expected_hash):
                    issues.append(issue("EVIDENCE_HASH_INVALID", f"{node_id} has an invalid SHA-256 value.", rel))
                elif artifact.is_file() and _sha256(artifact) != expected_hash:
                    issues.append(issue("EVIDENCE_HASH_MISMATCH", f"{node_id} hash does not match {rel}.", rel))

    graph_claims = {
        node_id for node_id, node in nodes.items()
        if str(node.get("type", "")).lower() == "claim"
    }
    critical = _critical_registry_claims(root)
    critical.update(
        node_id for node_id in graph_claims
        if str(nodes[node_id].get("importance", "")).lower() in {"core", "key", "critical"}
        or nodes[node_id].get("critical") is True
    )
    for claim_id in sorted(critical):
        if claim_id not in graph_claims:
            issues.append(issue("CRITICAL_CLAIM_NOT_IN_GRAPH", f"Critical claim {claim_id} is absent from the graph."))
            continue
        ancestor_types = _ancestors(claim_id, incoming, nodes)
        missing = REQUIRED_ANCESTORS - ancestor_types
        if missing:
            issues.append(issue(
                "CRITICAL_CLAIM_PROVENANCE_INCOMPLETE",
                f"{claim_id} lacks upstream node types: {sorted(missing)}.",
            ))
        input_nodes = [
            node for node_id, node in nodes.items()
            if str(node.get("type", "")).lower() == "input"
            and node_id in _reachable_ids(claim_id, incoming)
        ]
        if input_nodes and any(not re.fullmatch(r"[0-9a-fA-F]{64}", str(node.get("sha256", ""))) for node in input_nodes):
            issues.append(issue("CRITICAL_CLAIM_INPUT_HASH_MISSING", f"{claim_id} has an unhashed upstream input."))
    return issues


def _reachable_ids(start: str, incoming: dict[str, set[str]]) -> set[str]:
    found: set[str] = set()
    queue = deque(incoming.get(start, set()))
    while queue:
        node_id = queue.popleft()
        if node_id not in found:
            found.add(node_id)
            queue.extend(incoming.get(node_id, set()) - found)
    return found


def main() -> int:
    parser = argparse.ArgumentParser(description="Validate critical claim provenance in evidence_graph.json.")
    parser.add_argument("--root", type=Path, default=ROOT)
    parser.add_argument("--graph", type=Path)
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    graph = args.graph if args.graph is None or args.graph.is_absolute() else args.root / args.graph
    issues = check_evidence_graph(args.root, graph)
    if args.json:
        print(json.dumps(issues, ensure_ascii=False, indent=2))
    else:
        for item in issues:
            print(f"{item['severity']} {item['code']}: {item['message']}")
        print(f"EVIDENCE_CHECK = {'PASS' if not issues else 'FAIL'}")
    return 1 if issues else 0


if __name__ == "__main__":
    raise SystemExit(main())
