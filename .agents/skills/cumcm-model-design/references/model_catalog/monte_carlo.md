# Monte Carlo
## Applicable problems
Propagate uncertainty, estimate probabilities/integrals, or stress-test a model under random inputs.
## Mathematical structure
Define the target expectation/probability, joint input distribution, sampler, and estimator.
## Necessary assumptions
Distributions/dependencies are justified and samples represent the intended uncertainty.
## Inputs
Distribution parameters, correlations, sample count, seed, model, and convergence tolerance.
## Outputs
Estimate, standard error/interval, convergence trace, and sensitivity contributions.
## Common methods
Crude/stratified/importance sampling, Latin hypercube, quasi-Monte Carlo, bootstrap when appropriate.
## Selection conditions
Use dimension, rare-event frequency, model cost, smoothness, and required precision.
## Validation
Seeded repeatability, sample-size convergence, analytic toy cases, and distribution sensitivity.
## Common errors
Invented priors, ignored correlations, too few samples, and reporting random precision.
## Do not use when
Uncertainty is not defined or deterministic analysis is exact and sufficient.
## Common CUMCM applications
Risk, reliability, uncertainty bands, stochastic optimization, and robustness.
