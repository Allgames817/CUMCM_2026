---
name: cumcm-data-experiment
description: Inspect data, implement approved mathematical models, run traceable experiments and register verified results for CUMCM papers.
---

# CUMCM Data and Experiments

Consume the framed question and model specification. Own data inspection →
preprocessing → implementation → execution → validation → result registry.
Mathematical choices remain with [model design](../cumcm-model-design/SKILL.md).

Read [references/execution_contract.md](references/execution_contract.md) before
running experiments. Use `scripts/inspect_data.py` and `scripts/run_experiment.py`.
Code that was not run successfully has unavailable results. A successful process
is not evidence that a model passed scientific validation.

Require immutable raw inputs, fixed seeds, environment/code/input/output hashes,
declared validation criteria and recorded failures. Python/NumPy/solver random
generators must explicitly consume `CUMCM_RANDOM_SEED`; setting an environment
variable alone does not seed every library.

Route mathematical defects to model design and interpretation defects to framing.
Send successful registered results to [visualization](../cumcm-visualization/SKILL.md)
and [paper architecture](../cumcm-paper-architect/SKILL.md). Human review is
required for material external data, ambiguous selection and headline results.
