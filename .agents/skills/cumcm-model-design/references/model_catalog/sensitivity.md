# Sensitivity analysis
## Applicable problems
Determine how outputs or decisions change with uncertain inputs, assumptions, or parameters.
## Mathematical structure
Define response, parameter domain/distribution, perturbation design, and sensitivity measure.
## Necessary assumptions
Ranges and dependencies reflect plausible uncertainty, not arbitrary percentages.
## Inputs
Validated model, baseline parameters, ranges/distributions, dependencies, and scenarios.
## Outputs
Local/global sensitivities, response curves, rank stability, thresholds, and interactions.
## Common methods
One-at-a-time, derivatives/elasticities, factorial design, Morris, Sobol, and scenario analysis.
## Selection conditions
Use nonlinearity, interactions, parameter count, computation budget, and decision purpose.
## Validation
Range justification, convergence, repeated designs, monotonicity checks, and dependent-input handling.
## Common errors
Implausible ranges, one-at-a-time despite interactions, and sensitivity presented as parameter importance proof.
## Do not use when
The base model has not been verified or parameter uncertainty is undefined.
## Common CUMCM applications
Robustness claims, weight/parameter stability, threshold discovery, and experiment prioritization.
