from __future__ import annotations

import sys
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "scripts"))

from recommend_models import load_catalog, recommend  # noqa: E402


class ModelRecommenderTests(unittest.TestCase):
    def test_catalog_has_complete_required_schema(self) -> None:
        required = {
            "id", "name", "family", "task_types", "problem_structure",
            "required_inputs", "output_type", "assumptions",
            "sample_size_requirements", "strengths", "weaknesses",
            "interpretability", "computational_cost", "diagnostics",
            "validation_methods", "recommended_metrics", "sensitivity_analysis",
            "failure_modes", "anti_patterns", "when_to_use", "when_not_to_use",
            "baseline_models", "alternative_models", "possible_extensions",
            "paper_story_value", "visualizations", "implementation", "references",
        }
        models = load_catalog()
        self.assertEqual(len(models), 76)
        for model in models:
            self.assertFalse(required - model.keys(), model["name"])
            self.assertEqual(
                set(model["assumptions"]),
                {"mathematical", "statistical", "data", "domain"},
                model["name"],
            )
            self.assertTrue(model["when_not_to_use"], model["name"])
            self.assertTrue(model["anti_patterns"], model["name"])

    def test_small_linear_sample_does_not_rank_neural_first(self) -> None:
        result = recommend({
            "problem_specification": {"structure": ["linear", "supervised"]},
            "problem_structure": ["regression", "linear", "continuous_target"],
            "data_profile": {"structure": ["tabular"], "sample_size": 32},
            "target": {"type": "continuous", "task": "regression"},
            "constraints": [],
            "sample_size": 32,
            "interpretability": "high",
            "compute_budget": "low",
        }, top_k=10)
        names = [item["model"]["name"] for item in result["candidates"]]
        self.assertEqual(names[0], "Linear Regression")
        self.assertNotEqual(names[0], "Simple Neural Network")
        self.assertIn(result["status"], {"CANDIDATES_ONLY"})

    def test_lp_or_milp_precedes_genetic_algorithm(self) -> None:
        result = recommend({
            "problem_specification": {"structure": ["optimization"]},
            "problem_structure": ["optimization", "linear_objective", "linear_constraints", "mixed_decisions"],
            "data_profile": {"structure": ["deterministic_coefficients"], "sample_size": 20},
            "target": {"type": "minimum_cost", "task": "optimization"},
            "constraints": {"types": ["linear_constraints", "mixed_decisions"]},
            "sample_size": 20,
            "interpretability_requirement": "high",
            "compute_budget": "medium",
        }, top_k=76)
        names = [item["model"]["name"] for item in result["candidates"]]
        self.assertEqual(names[0], "Mixed Integer Programming")
        self.assertLess(names.index("Mixed Integer Programming"), names.index("Genetic Algorithm"))


if __name__ == "__main__":
    unittest.main()
