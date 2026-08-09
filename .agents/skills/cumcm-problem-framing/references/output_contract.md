# Problem-framing output contract

## `problem_spec.md`

Record source files and hashes, a verbatim question map, and one section per subproblem with: `status` (`unanswered|partial|answered`), requested output, inputs, knowns, unknowns, parameters, constraints, objective, data, type, dependencies, facts, assumptions, ambiguities, and acceptance test.

## `variables.md`

Use columns: symbol, plain name, role, scalar/vector/matrix type, domain, unit, index set, definition/source, and related subproblems. Never reuse one symbol for two meanings.

## `subproblem_graph.md`

Provide a Mermaid DAG plus an edge list and explain every dependency. Cycles require an explicit iterative solution plan.

## `data_requirements.md`

Record field, source, unit, granularity, time/space coverage, required/optional status, availability, validation, missing-data risk, and affected subproblem.

## `risk_register.md`

Use risk ID, interpretation, source text, likelihood, impact, detection method, mitigation, owner, status, and affected artifacts.
