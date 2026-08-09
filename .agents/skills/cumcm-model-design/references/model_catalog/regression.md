# Regression

## Applicable problems
Predict a continuous response or estimate conditional relationships from labeled observations.

## Mathematical structure
Model a response as a function of predictors plus error; define loss, regularization, and uncertainty explicitly.

## Necessary assumptions
Match the chosen linear/nonlinear/robust form; observations and residual structure must support the estimator.

## Inputs
Feature matrix, target, units, sampling scheme, split rules, and candidate confounders.

## Outputs
Predictions, coefficients/effects where meaningful, uncertainty, residuals, and out-of-sample metrics.

## Common methods
Linear/weighted/robust regression, GLM, splines, regularized regression, tree ensembles as justified comparators.

## Selection conditions
Choose by mechanism, sample size, nonlinearity, heteroscedasticity, interpretability, and extrapolation needs.

## Validation
Leakage-safe cross-validation, residual diagnostics, calibration/interval coverage, sensitivity, and baseline comparison.

## Common errors
Leakage, collinearity denial, unjustified causal language, training-only scores, extrapolation without checks, and unit loss.

## Do not use when
The target/label is unavailable, dependence violates the validation scheme, or the task is fundamentally mechanistic/optimization without a predictive layer.

## Common CUMCM applications
Continuous forecasting, factor-effect estimation, surrogate modeling, and response-surface construction.
