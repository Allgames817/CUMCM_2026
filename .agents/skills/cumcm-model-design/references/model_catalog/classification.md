# Classification
## Applicable problems
Predict a discrete label from labeled examples.
## Mathematical structure
Estimate decision boundaries or class probabilities under a defined loss/cost.
## Necessary assumptions
Labels are valid; deployment prevalence and misclassification costs are considered.
## Inputs
Features, labels, split/group structure, class frequencies, and cost matrix if relevant.
## Outputs
Labels/probabilities, confusion matrix, calibrated metrics, and error slices.
## Common methods
Logistic regression, discriminant analysis, trees/ensembles, SVM, and justified neural models.
## Selection conditions
Use sample size, separability, imbalance, interpretability, calibration, and deployment constraints.
## Validation
Stratified/group/time-aware validation, calibration, per-class metrics, and simple baselines.
## Common errors
Accuracy-only reporting, leakage, imbalance neglect, uncalibrated probabilities, and label noise denial.
## Do not use when
No credible labels exist or continuous/ranking outputs are required.
## Common CUMCM applications
Risk tiers, fault states, pattern recognition, and categorical condition prediction.
