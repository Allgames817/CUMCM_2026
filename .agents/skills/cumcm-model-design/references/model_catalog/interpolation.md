# Interpolation
## Applicable problems
Estimate values between sampled points without claiming broad causal/predictive structure.
## Mathematical structure
Construct a function/surface honoring or smoothing observations under continuity assumptions.
## Necessary assumptions
Sampling covers the domain and the chosen smoothness/locality is plausible.
## Inputs
Locations/indices, observed values, units, domain, noise estimate, and boundaries.
## Outputs
Interpolated values/surface, errors or uncertainty, and coverage warnings.
## Common methods
Linear/spline, polynomial with caution, radial basis, inverse-distance, and kriging.
## Selection conditions
Use dimension, sampling geometry, smoothness, noise, extrapolation risk, and uncertainty needs.
## Validation
Leave-one-out/spatial holdout, synthetic functions, boundary checks, and method comparison.
## Common errors
Extrapolation labeled interpolation, high-degree oscillation, ignored geometry, and no uncertainty.
## Do not use when
The target lies outside supported domain or discontinuities dominate without modeled boundaries.
## Common CUMCM applications
Missing spatial/temporal measurements, contour maps, and gridded inputs.
