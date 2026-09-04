"""Build the JSON-compatible YAML model catalog.

The generated cards intentionally contain no literature claims.  ``references``
is empty until a team member adds and verifies a source.
"""
from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent

# family -> (model name, structure tags, minimum useful sample guidance,
#            interpretability, training cost)
FAMILIES = {
    "regression": [
        ("Linear Regression", ["linear", "continuous_target"], "Prefer n substantially larger than the number of estimated coefficients.", "high", "low"),
        ("Polynomial Regression", ["nonlinear", "continuous_target", "smooth"], "Enough coverage across the predictor range for every fitted term.", "medium", "low"),
        ("Ridge", ["linear", "continuous_target", "multicollinearity"], "Small-to-medium samples are possible with leakage-safe tuning.", "medium", "low"),
        ("Lasso", ["linear", "continuous_target", "sparse_features"], "Enough observations for stable feature selection; assess selection stability.", "high", "low"),
        ("Elastic Net", ["linear", "continuous_target", "sparse_correlated_features"], "Enough observations for two regularization parameters to be tuned.", "medium", "medium"),
        ("Logistic Regression", ["linear_boundary", "categorical_target", "probability"], "Adequate events per effective parameter and representation in every class.", "high", "low"),
        ("Generalized Linear Model", ["linear_predictor", "non_gaussian_target"], "Adequate observations for the selected response distribution and link.", "high", "low"),
        ("Robust Regression", ["continuous_target", "outliers", "linear"], "Enough uncontaminated observations to identify the central relationship.", "high", "medium"),
        ("Quantile Regression", ["continuous_target", "conditional_quantile"], "Larger samples are needed for extreme quantiles and many predictors.", "high", "medium"),
    ],
    "time_series": [
        ("Moving Average", ["time_ordered", "local_level"], "At least several windows; window length must be small relative to history.", "high", "low"),
        ("Exponential Smoothing", ["time_ordered", "level_trend_seasonality"], "Several trend/seasonal cycles when those components are estimated.", "high", "low"),
        ("ARIMA", ["time_ordered", "autocorrelation", "univariate"], "Enough ordered observations to estimate lags and backtest by horizon.", "medium", "medium"),
        ("SARIMA", ["time_ordered", "autocorrelation", "seasonal"], "Prefer multiple complete seasonal cycles.", "medium", "medium"),
        ("VAR", ["time_ordered", "multivariate", "lagged_interactions"], "Large relative to variables times lags; otherwise regularize or simplify.", "medium", "medium"),
        ("State Space", ["time_ordered", "latent_state", "dynamic"], "Enough time points to identify latent dynamics and observation noise.", "medium", "medium"),
        ("Kalman Filter", ["time_ordered", "latent_state", "online_update", "linear_gaussian"], "Enough observations or prior information to estimate system/noise matrices.", "medium", "low"),
        ("Prophet-style Decomposable Model", ["time_ordered", "trend_seasonality_events"], "Multiple cycles and defensible event/holiday information.", "medium", "medium"),
        ("Tree-based Forecasting", ["time_ordered", "nonlinear", "tabular_lags"], "Moderate-to-large history after lag construction and rolling validation.", "low", "medium"),
        ("Sequence Model", ["time_ordered", "nonlinear", "long_sequence"], "Large sequence data with a demonstrated advantage over simple temporal baselines.", "low", "high"),
    ],
    "machine_learning": [
        ("Decision Tree", ["tabular", "nonlinear", "supervised"], "Moderate sample; shallow trees may work with less data.", "high", "low"),
        ("Random Forest", ["tabular", "nonlinear", "supervised"], "Moderate sample with enough observations per leaf and class.", "medium", "medium"),
        ("Gradient Boosting (XGBoost-compatible)", ["tabular", "nonlinear", "supervised"], "Moderate-to-large sample with a separate tuning/validation budget.", "low", "high"),
        ("Support Vector Machine", ["supervised", "margin", "nonlinear_optional"], "Small-to-medium sample; kernel methods scale poorly with n.", "medium", "medium"),
        ("K-Nearest Neighbors", ["supervised", "local_similarity"], "Enough local neighbors after scaling; dimension must remain modest.", "medium", "low"),
        ("Simple Neural Network", ["supervised", "nonlinear", "high_data"], "Large representative sample relative to network capacity.", "low", "high"),
    ],
    "clustering": [
        ("K-means", ["unlabeled", "clustering", "compact_spherical_groups"], "Enough observations to estimate each centroid and assess stability.", "medium", "low"),
        ("Hierarchical Clustering", ["unlabeled", "clustering", "hierarchy"], "Small-to-medium n; distance matrix memory is often quadratic.", "high", "medium"),
        ("DBSCAN", ["unlabeled", "clustering", "density_noise"], "Enough density within groups and a meaningful distance scale.", "medium", "medium"),
        ("Gaussian Mixture", ["unlabeled", "clustering", "probabilistic_elliptical"], "Enough observations for each component covariance parameterization.", "medium", "medium"),
    ],
    "evaluation_mcda": [
        ("Principal Component Analysis", ["evaluation", "dimension_reduction", "correlated_numeric_indicators"], "Observations should comfortably exceed variables; assess loading stability.", "medium", "low"),
        ("Entropy Weight", ["evaluation", "objective_dispersion_weights"], "Enough comparable alternatives for dispersion estimates to be stable.", "high", "low"),
        ("TOPSIS", ["evaluation", "distance_to_ideal"], "Enough alternatives for meaningful comparison; no universal minimum.", "high", "low"),
        ("Analytic Hierarchy Process", ["evaluation", "elicited_preferences", "hierarchy"], "Requires knowledgeable judgments rather than a statistical sample size.", "high", "low"),
        ("CRITIC", ["evaluation", "contrast_correlation_weights"], "Enough alternatives to estimate variability and inter-indicator correlation.", "medium", "low"),
        ("Grey Relational Analysis", ["evaluation", "small_sample", "sequence_similarity"], "Can use small samples, but normalization and resolution sensitivity must be shown.", "medium", "low"),
        ("Fuzzy Comprehensive Evaluation", ["evaluation", "fuzzy_membership", "qualitative_quantitative"], "Requires defensible membership evidence and enough expert/data support.", "medium", "medium"),
    ],
    "optimization": [
        ("Linear Programming", ["optimization", "linear_objective", "continuous_decisions", "linear_constraints"], "Not sample-driven; all coefficients and constraints must be specified.", "high", "low"),
        ("Integer Programming", ["optimization", "linear_objective", "integer_decisions", "linear_constraints"], "Not sample-driven; tractability depends on decision count and formulation.", "high", "high"),
        ("Mixed Integer Programming", ["optimization", "linear_objective", "mixed_decisions", "linear_constraints"], "Not sample-driven; benchmark formulation scale and optimality gap.", "high", "high"),
        ("Nonlinear Programming", ["optimization", "nonlinear_objective_or_constraints", "continuous_decisions"], "Not sample-driven; parameter estimates still require adequate evidence.", "medium", "high"),
        ("Dynamic Programming", ["optimization", "sequential_decisions", "optimal_substructure"], "Not sample-driven; state/action space must be computationally manageable.", "high", "high"),
        ("Network Flow", ["optimization", "graph", "flow_conservation"], "Not sample-driven; requires defensible network capacities/costs.", "high", "medium"),
        ("Assignment", ["optimization", "bipartite_matching", "one_to_one"], "Not sample-driven; requires a complete feasible cost/benefit matrix.", "high", "low"),
        ("Scheduling", ["optimization", "time_resources", "precedence"], "Not sample-driven; requires complete durations, resources, and constraints.", "medium", "high"),
        ("Location Allocation", ["optimization", "facility_demand_distance"], "Demand/location estimates must cover the planning domain.", "medium", "high"),
        ("Knapsack", ["optimization", "binary_selection", "capacity"], "Not sample-driven; values, weights, and capacities must be known.", "high", "medium"),
        ("Genetic Algorithm", ["optimization", "black_box", "nonconvex", "heuristic"], "Not sample-driven; needs enough independent runs to characterize stochastic variability.", "low", "high"),
        ("Simulated Annealing", ["optimization", "black_box", "combinatorial", "heuristic"], "Not sample-driven; needs repeated runs and cooling-schedule sensitivity.", "low", "medium"),
        ("Particle Swarm Optimization", ["optimization", "black_box", "continuous", "heuristic"], "Not sample-driven; needs repeated runs and swarm-size sensitivity.", "low", "high"),
    ],
    "multiobjective": [
        ("Weighted Sum", ["optimization", "multiple_objectives", "preference_weights"], "Not sample-driven; objective scales and weights need evidence.", "high", "low"),
        ("Epsilon-constraint", ["optimization", "multiple_objectives", "constraints"], "Not sample-driven; epsilon grid must resolve relevant trade-offs.", "high", "medium"),
        ("Lexicographic Optimization", ["optimization", "multiple_objectives", "strict_priority"], "Not sample-driven; priority order must be justified.", "high", "medium"),
        ("Pareto Optimization", ["optimization", "multiple_objectives", "tradeoff_front"], "Not sample-driven; frontier resolution depends on solver budget.", "medium", "high"),
        ("NSGA-II", ["optimization", "multiple_objectives", "nonconvex", "heuristic"], "Not sample-driven; enough independent runs are required for stochastic convergence evidence.", "low", "high"),
    ],
    "graph": [
        ("Shortest Path", ["graph", "path", "additive_cost"], "Not sample-driven; graph and edge weights must be defined.", "high", "low"),
        ("Minimum Spanning Tree", ["graph", "connect_all_nodes", "minimum_edge_cost"], "Not sample-driven; requires an undirected connected weighted graph.", "high", "low"),
        ("Maximum Flow", ["graph", "source_sink", "capacity"], "Not sample-driven; capacities and conservation must be credible.", "high", "low"),
        ("Community Detection", ["graph", "clusters", "network_structure"], "Enough nodes/edges for communities to be distinguishable and stable.", "medium", "medium"),
        ("Centrality", ["graph", "importance", "network_structure"], "Enough meaningful topology; no statistical minimum by itself.", "high", "low"),
        ("Network Robustness", ["graph", "failure_perturbation", "connectivity"], "Enough scenarios or simulations to characterize uncertainty.", "medium", "high"),
    ],
    "mechanism": [
        ("Ordinary Differential Equation", ["mechanism", "continuous_time", "rates"], "Enough time/initial-condition information to identify proposed parameters.", "high", "medium"),
        ("Partial Differential Equation", ["mechanism", "continuous_space_time", "conservation"], "Enough spatial-temporal resolution and boundary data for the claimed detail.", "medium", "high"),
        ("Difference Equation", ["mechanism", "discrete_time", "recurrence"], "Enough ordered observations or mechanistic parameter evidence.", "high", "low"),
        ("Compartment Model", ["mechanism", "stocks_flows", "conservation"], "Enough transition/flow evidence to identify rates.", "high", "medium"),
        ("Population Model", ["mechanism", "population_dynamics", "rates"], "Enough longitudinal data to distinguish growth mechanisms.", "high", "medium"),
    ],
    "stochastic": [
        ("Markov Chain", ["stochastic", "states", "transitions", "memoryless"], "Enough transitions per state to estimate a stable transition matrix.", "high", "low"),
        ("Monte Carlo Simulation", ["stochastic", "uncertainty_propagation", "simulation"], "Enough draws for target Monte Carlo error; report convergence.", "medium", "high"),
        ("Queueing Model", ["stochastic", "arrivals", "service", "congestion"], "Enough arrival/service observations to test distribution and stability assumptions.", "high", "medium"),
        ("Poisson Process", ["stochastic", "event_counts", "independent_increments"], "Enough exposure and events to assess rate stability and dispersion.", "high", "low"),
        ("Reliability Model", ["stochastic", "failure_time", "survival"], "Enough failures/censoring information for the selected lifetime model.", "high", "medium"),
    ],
    "data_processing": [
        ("Interpolation", ["data_processing", "missing_locations", "inside_domain"], "Enough spatial/temporal coverage around requested points.", "high", "low"),
        ("Curve Fitting", ["data_processing", "functional_relationship", "continuous"], "Enough range coverage and degrees of freedom for the proposed curve.", "high", "low"),
        ("Missing Data Treatment", ["data_processing", "missing_values", "missingness_mechanism"], "Enough observed covariates/cases to support the imputation model.", "medium", "medium"),
        ("Outlier Detection", ["data_processing", "anomaly", "quality_control"], "Enough reference observations to define normal behavior.", "medium", "medium"),
        ("Dimensionality Reduction", ["data_processing", "high_dimension", "representation"], "Enough observations to estimate a stable low-dimensional representation.", "medium", "medium"),
        ("Normalization", ["data_processing", "scale_alignment", "features"], "No minimum, but scaling parameters must use training data only.", "high", "low"),
    ],
}

TASKS = {
    "regression": ["regression", "prediction"],
    "time_series": ["forecasting", "time_series"],
    "machine_learning": ["classification", "regression", "prediction"],
    "clustering": ["clustering", "exploration"],
    "evaluation_mcda": ["evaluation", "ranking"],
    "optimization": ["optimization", "decision"],
    "multiobjective": ["multiobjective_optimization", "decision"],
    "graph": ["network_analysis", "optimization"],
    "mechanism": ["mechanism_modeling", "simulation"],
    "stochastic": ["stochastic_modeling", "simulation"],
    "data_processing": ["data_processing", "preprocessing"],
}


def slug(text: str) -> str:
    result = "".join(ch.lower() if ch.isalnum() else "_" for ch in text)
    return "_".join(filter(None, result.split("_")))


def assumptions(family: str, tags: list[str]) -> dict:
    return {
        "mathematical": [f"The structure {', '.join(tags)} is an adequate abstraction."],
        "statistical": ["The observation/dependence assumptions used by estimation and validation are checked."],
        "data": ["Inputs exist, units are consistent, and leakage is excluded."],
        "domain": ["Variables, constraints, and boundary conditions have domain meaning."],
    }


def anti_patterns(name: str, family: str) -> list[str]:
    items = ["Selecting this model because it looks advanced rather than because its structure fits."]
    if name in {"Analytic Hierarchy Process", "Entropy Weight", "TOPSIS", "Principal Component Analysis"}:
        items.append("Mechanically stacking AHP + entropy weight + TOPSIS + grey relation without a mathematical need.")
    if name == "Analytic Hierarchy Process":
        items.append("Inventing pairwise judgments or ignoring the consistency ratio.")
    if name == "Entropy Weight":
        items.append("Calling dispersion-derived weights objective importance or policy preference.")
    if name == "TOPSIS":
        items.append("Reporting a ranking without normalization, direction, weight, and rank-sensitivity checks.")
    if name == "Principal Component Analysis":
        items.append("Treating maximum variance as importance or causal effect.")
    if name in {"Genetic Algorithm", "Particle Swarm Optimization", "Simulated Annealing", "NSGA-II"}:
        items.append("Using a stochastic heuristic before LP/MILP/convex or exact structure has been ruled out.")
        items.append("Claiming global optimality from one random run.")
    if name in {"Simple Neural Network", "Sequence Model"}:
        items.append("Using a neural model on a small sample without beating simple leakage-safe baselines.")
    return items


def when_not(name: str, tags: list[str]) -> list[str]:
    items = [
        f"Do not use when the required {', '.join(tags)} structure is absent or contradicted.",
        "Do not use when required inputs or validation data are unavailable.",
    ]
    if name in {"Genetic Algorithm", "Particle Swarm Optimization", "Simulated Annealing", "NSGA-II"}:
        items.append("Do not prioritize when an LP, MILP, convex, graph, or other exact formulation is available.")
    if name in {"Simple Neural Network", "Sequence Model"}:
        items.append("Do not use as first choice for small data, high interpretability needs, or low compute budgets.")
    return items


def make_model(family: str, spec: tuple) -> dict:
    name, tags, sample, interp, training = spec
    model_id = slug(name)
    stochastic = name in {"Genetic Algorithm", "Particle Swarm Optimization", "Simulated Annealing", "NSGA-II", "Monte Carlo Simulation", "Simple Neural Network", "Sequence Model"}
    optimization = "optimization" in tags
    return {
        "id": model_id,
        "name": name,
        "family": family,
        "task_types": TASKS[family],
        "problem_structure": tags,
        "required_inputs": ["problem specification", "typed variables with units", "data profile", "target or objective", "constraints when applicable"],
        "output_type": "candidate decisions and objective diagnostics" if optimization else "estimates, predictions, states, scores, or transformed data with diagnostics",
        "assumptions": assumptions(family, tags),
        "sample_size_requirements": sample,
        "strengths": [f"Directly represents the {', '.join(tags)} structure.", "Supports explicit validation against a simple baseline."],
        "weaknesses": ["Results are unreliable when structural assumptions are violated.", "Tuning or parameter uncertainty can change conclusions."],
        "interpretability": interp,
        "computational_cost": {"training": training, "inference": "low" if training != "high" else "medium", "memory": "low" if training == "low" else "medium"},
        "diagnostics": ["assumption checks", "residual/feasibility checks", "stability and boundary checks"],
        "validation_methods": ["compare with a simple baseline", "out-of-sample or scenario validation as applicable", "sensitivity and robustness analysis"],
        "recommended_metrics": ["task-appropriate error or objective value", "uncertainty/stability", "feasibility or assumption violations"],
        "sensitivity_analysis": ["vary key parameters and preprocessing choices", "report conclusion or ranking stability"],
        "failure_modes": ["structural mismatch", "unidentified or unstable parameters", "data leakage or invalid validation", "unreported infeasibility/non-convergence"],
        "anti_patterns": anti_patterns(name, family),
        "when_to_use": [f"Use when evidence supports {', '.join(tags)} and the required inputs are available."],
        "when_not_to_use": when_not(name, tags),
        "baseline_models": ["domain naive baseline", "simpler same-task model"],
        "alternative_models": ["another catalog model with weaker assumptions", "mechanism-based or exact alternative when structure permits"],
        "possible_extensions": ["uncertainty quantification", "regularization or decomposition", "scenario analysis"],
        "paper_story_value": "Explain the structure-to-model link, assumptions, baseline comparison, validation, and boundary of conclusions; complexity alone is not innovation.",
        "visualizations": ["input/data diagnostic", "fit/decision diagnostic", "sensitivity or uncertainty plot"],
        "implementation": {"python": ["standard library orchestration; use a verified numerical package if needed"], "matlab": ["Statistics and Machine Learning / Optimization tools as applicable"]},
        "references": [],
        "selection_tags": {"exact_solver_preferred": optimization and "heuristic" not in tags, "stochastic": stochastic},
    }


def build() -> None:
    entries = []
    for family, specs in FAMILIES.items():
        directory = ROOT / family
        directory.mkdir(parents=True, exist_ok=True)
        models = [make_model(family, spec) for spec in specs]
        path = directory / "models.yaml"
        path.write_text(json.dumps({"family": family, "models": models}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        entries.append({"family": family, "path": f"{family}/models.yaml", "model_count": len(models)})
    index = {
        "schema_version": 1,
        "format": "JSON-compatible YAML; loadable with Python json",
        "purpose": "Generate candidate models for human review and experimental comparison, never an automatic final choice.",
        "selection_dimensions": ["problem_structure", "data_profile", "target", "constraints", "sample_size", "interpretability", "compute_budget"],
        "families": entries,
        "model_count": sum(item["model_count"] for item in entries),
    }
    (ROOT / "index.yaml").write_text(json.dumps(index, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    build()
