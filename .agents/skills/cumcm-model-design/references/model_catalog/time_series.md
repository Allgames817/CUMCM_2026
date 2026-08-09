# Time series
## Applicable problems
Forecast or explain time-indexed observations with serial dependence.
## Mathematical structure
Decompose level/trend/seasonality or specify lag/state dynamics and innovation process.
## Necessary assumptions
Sampling frequency, stationarity or controlled nonstationarity, and forecast horizon are explicit.
## Inputs
Timestamped values, covariates available at forecast time, frequency, horizon, and missingness.
## Outputs
Point/interval forecasts, components, residuals, and horizon-specific errors.
## Common methods
Naive/seasonal naive, exponential smoothing, ARIMA, state-space, VAR, and justified nonlinear models.
## Selection conditions
Use data length, seasonality, structural breaks, covariate availability, and interpretability.
## Validation
Rolling-origin backtesting, residual autocorrelation, interval coverage, and naive baselines.
## Common errors
Random data splits, future leakage, ignoring breaks, over-differencing, and unavailable future covariates.
## Do not use when
Order carries no information or history is too short for the claimed structure.
## Common CUMCM applications
Demand, load, traffic, environmental, and population forecasting.
