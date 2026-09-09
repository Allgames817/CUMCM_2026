# Visualization guidelines

Every figure must answer a question, support a claim, or reveal a diagnostic. Register it in `paper/figure_registry.csv` and `paper/figures.json` with source script and source data. Final manuscript figures are owned by `cumcm-visualization`; the evidence graph remains with `cumcm-paper-architect`.


## Prefer

- raw-data distributions and missingness;
- key patterns and comparisons;
- fitted values together with observations;
- residuals and error slices;
- parameter sensitivity and robustness;
- scheme comparison with uncertainty;
- optimization convergence and feasibility;
- spatial distributions, networks, and Pareto frontiers when structurally relevant.

## Prohibit

- meaningless 3-D effects and excessive rainbow color;
- missing axes, units, uncertainty, or sample size where relevant;
- unreadably small type, clipped labels, or occluding legends;
- low-resolution screenshots when vector/direct export is possible;
- training-only performance without validation performance;
- manual figure values not traceable to `results/`;
- chart decoration that implies precision or causality unsupported by evidence.

Use colorblind-aware palettes, consistent encodings, descriptive captions, and export reproducibly from a script. Check dimensions at the intended paper size.
