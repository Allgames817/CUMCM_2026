"""Small Corpus V1 retrieval tests — dual routes, no vector DB."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))

from corpus.retrieve import retrieve_modeling, retrieve_paper


def _assert_hits(hits, *, require_fields=("source_id", "page"), min_hits=1):
    assert len(hits) >= min_hits, f"expected >= {min_hits} hits, got {len(hits)}"
    for h in hits:
        for field in require_fields:
            assert getattr(h, field) is not None
        assert h.raw_path, "missing provenance raw_path"
        assert h.role in {"modeling_reference", "paper_reference"}
        assert h.excerpt


def test_manifest_exists():
    path = ROOT / "knowledge/corpus/registry/corpus_manifest.jsonl"
    assert path.exists()
    lines = [ln for ln in path.read_text(encoding="utf-8").splitlines() if ln.strip()]
    assert len(lines) >= 10


def test_modeling_multiobjective():
    hits = retrieve_modeling(
        "What methods can be used for multi-objective optimization?",
        root=ROOT,
        top_k=6,
    )
    _assert_hits(hits)
    assert all(h.role == "modeling_reference" for h in hits)
    assert all(h.source_type == "textbook" for h in hits)


def test_modeling_integer_programming():
    hits = retrieve_modeling(
        "When is integer programming appropriate?",
        root=ROOT,
        top_k=6,
    )
    _assert_hits(hits)
    # Prefer Hillier OR or related OR pages
    joined = " ".join(f"{h.source_id} {h.chapter or ''} {h.section or ''} {h.excerpt}" for h in hits).lower()
    assert any(
        key in joined
        for key in ("integer", "programming", "hillier", "branch", "linear programming", "optimization")
    ), joined[:500]


def test_modeling_forecasting_assumptions():
    hits = retrieve_modeling(
        "What assumptions are required by a forecasting model?",
        root=ROOT,
        top_k=6,
    )
    _assert_hits(hits)
    joined = " ".join(f"{h.source_id} {h.excerpt}" for h in hits).lower()
    assert any(k in joined for k in ("forecast", "fpp", "time series", "assumption", "residual"))


def test_modeling_network_formulation():
    hits = retrieve_modeling(
        "How should a network optimization problem be formulated?",
        root=ROOT,
        top_k=6,
    )
    _assert_hits(hits)


def test_paper_sensitivity():
    hits = retrieve_paper(
        "Find examples of sensitivity analysis in competition papers.",
        root=ROOT,
        top_k=6,
        section_filter="灵敏度",
    )
    # Fall back without section filter if heading detection missed
    if not hits:
        hits = retrieve_paper("灵敏度分析 敏感性分析 sensitivity", root=ROOT, top_k=6)
    _assert_hits(hits)
    assert all(h.role == "paper_reference" for h in hits)
    assert all(h.source_type == "paper" for h in hits)


def test_paper_comparison_tables():
    hits = retrieve_paper(
        "模型评价 对比 表 Table comparison evaluation",
        root=ROOT,
        top_k=8,
    )
    _assert_hits(hits)
    ok = False
    for h in hits:
        blob = f"{h.excerpt} {h.section or ''}".lower()
        if "表" in h.excerpt or "table" in blob:
            ok = True
        if h.elements and any(e.get("type") == "table" for e in h.elements):
            ok = True
    assert ok, "expected table-related evidence in paper hits"


def test_paper_assumptions_writing():
    hits = retrieve_paper(
        "模型假设 基本假设 assumptions",
        root=ROOT,
        top_k=6,
    )
    _assert_hits(hits)
    joined = " ".join(f"{h.section or ''} {h.excerpt}" for h in hits)
    assert any(k in joined for k in ("假设", "assumption", "Assumptions", "假定"))


def test_paper_result_visualization():
    hits = retrieve_paper(
        "Find examples of result visualization after optimization.",
        root=ROOT,
        top_k=6,
    )
    _assert_hits(hits)


def test_routes_are_separated():
    m = retrieve_modeling("integer programming linear programming", root=ROOT, top_k=5)
    p = retrieve_paper("灵敏度分析 模型假设", root=ROOT, top_k=5)
    if m:
        assert {h.source_type for h in m} == {"textbook"}
    if p:
        assert {h.source_type for h in p} == {"paper"}


def test_ocr_textbook_jiang_retrievable():
    """TB-JIANG is scanned; after OCR it should enter modeling retrieval."""
    report = ROOT / "knowledge/corpus/parsed/textbooks/TB-JIANG/parse_report.json"
    assert report.exists(), "TB-JIANG parse_report missing; run OCR parse first"
    data = __import__("json").loads(report.read_text(encoding="utf-8"))
    assert data.get("ocr_used") is True
    assert data.get("status") in {"success", "partial"}
    hits = retrieve_modeling("建立数学模型 假设 检验", root=ROOT, top_k=8)
    _assert_hits(hits)
    assert any(h.source_id == "TB-JIANG" for h in hits), [h.source_id for h in hits]


def test_ocr_paper_b060_retrievable():
    """PAPER-2025-B060 is scanned; after OCR it should enter paper retrieval."""
    report = ROOT / "knowledge/corpus/parsed/papers/PAPER-2025-B060/parse_report.json"
    assert report.exists(), "PAPER-2025-B060 parse_report missing; run OCR parse first"
    data = __import__("json").loads(report.read_text(encoding="utf-8"))
    assert data.get("ocr_used") is True
    assert data.get("status") in {"success", "partial"}
    hits = retrieve_paper("模型假设 碳化硅 外延层", root=ROOT, top_k=8)
    _assert_hits(hits)
    assert any(h.source_id == "PAPER-2025-B060" for h in hits), [h.source_id for h in hits]


if __name__ == "__main__":
    # Lightweight runner without pytest dependency
    tests = [
        test_manifest_exists,
        test_modeling_multiobjective,
        test_modeling_integer_programming,
        test_modeling_forecasting_assumptions,
        test_modeling_network_formulation,
        test_paper_sensitivity,
        test_paper_comparison_tables,
        test_paper_assumptions_writing,
        test_paper_result_visualization,
        test_routes_are_separated,
        test_ocr_textbook_jiang_retrievable,
        test_ocr_paper_b060_retrievable,
    ]
    failed = 0
    for fn in tests:
        try:
            fn()
            print(f"PASS {fn.__name__}")
        except Exception as exc:  # noqa: BLE001
            failed += 1
            print(f"FAIL {fn.__name__}: {exc}")
    print(f"Summary: {len(tests) - failed}/{len(tests)} passed")
    raise SystemExit(1 if failed else 0)
