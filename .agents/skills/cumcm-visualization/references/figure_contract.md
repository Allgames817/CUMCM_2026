# Figure contract

Use [figure schema](../../../../schemas/figure.schema.json). Keep the legacy CSV
as an index if used; the same ID must agree across both formats.

Choose encodings from the question: comparisons need common scales and relevant
uncertainty; diagnostics need residual/constraint/convergence evidence; sensitivity
needs justified parameter ranges; robustness needs plausible perturbations;
explanatory diagrams need source mechanisms, not invented numeric evidence.
For a diagram, x/y can be NOT_APPLICABLE with the reason in units/caption, and
source_result may identify the model evidence node rather than a numeric result.

Typography, size, palette and export are configurable by paper context. Use
legible font sizes at final dimensions, explicit axes/units, meaningful legends,
accessible encodings and vector PDF/SVG where suitable. Raster export defaults
to 300 DPI. Name files FIG-ID_short-purpose.ext; scripts belong in src/.

Caption: what is shown, source/experiment, conditions, sample count and uncertainty
where relevant, the supported finding and its limitation. No causal claim from
mere correlation. Run `scripts/check_evidence.py`; inspect rendering manually.
Hash inputs and script when rendering. Any dependency drift makes a final figure
stale even if its image still exists.
