# Markov models
## Applicable problems
State transitions drive future behavior and memory can be represented through the current state.
## Mathematical structure
Define states, transition probabilities/rates, rewards, and initial distribution.
## Necessary assumptions
State definition makes the Markov property approximately credible; transitions are identifiable.
## Inputs
State sequences/counts, covariates if allowed, time step, and censoring/missingness.
## Outputs
Transition matrix, state probabilities, hitting/return times, stationary behavior, or policy values.
## Common methods
Discrete/continuous-time chains, hidden Markov models, Markov reward/decision processes.
## Selection conditions
Use observability, time homogeneity, control, state count, and data volume.
## Validation
Row sums/nonnegativity, held-out transition likelihood, dwell times, simulation, and state sensitivity.
## Common errors
Arbitrary states, assumed homogeneity, sparse transitions, and confusing correlation with causality.
## Do not use when
Relevant history cannot be encoded in a manageable state.
## Common CUMCM applications
Condition degradation, customer states, weather regimes, reliability, and sequential decisions.
