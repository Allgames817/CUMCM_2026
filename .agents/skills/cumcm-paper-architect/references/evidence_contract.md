# Evidence-graph contract

## Claim registry

Required CSV columns: `claim_id,subproblem,claim_text,claim_type,importance,evidence_files,figure_ids,table_ids,model_ids,equation_ids,assumption_ids,decision_ids,source_code,status,human_review_status`.

Statuses are `tentative`, `supported`, `rejected`, or `superseded`. Core claims must be `supported` and human-reviewed before final.

## Figure registry

Required columns: `figure_id,subproblem,claim,source_script,source_data,caption,status`. Both source paths must exist for a final figure.

## Reference registry

Required columns: `reference_id,citation_key,title,doi_or_url,verified,verification_source,cited_in`. `verified` must be `yes` before final.

## JSON evidence graph

Keep the CSV columns above unchanged. Also maintain:

- `paper/artifact_registry.json`: reverse-dependency graph nodes (`id`, `kind`, `status`, `depends_on`, `files`, `hashes`, `metadata`)
- `paper/figures.json`: enriched figure records; IDs must match the CSV when both exist
- `paper/table_registry.json`: table ID, source result, script, and manuscript section
- `paper/number_registry.json`: displayed number, experiment/metric, and rounding tolerance
- `paper/notation_registry.json`: symbol ID, symbol, meaning, unit, and domain

A supported core claim must exist as a graph node after migration. Legacy CSV-only rows are valid during INIT and drafting; they block FINAL until migrated.

## Change impact

When any model, assumption, parameter, result, or dataset changes, run `python scripts/check_evidence.py --changed ID --invalidate`. Trace reverse edges and list affected experiments, results, figures, tables, claims, paragraphs, abstract values, conclusions, evaluation, and AI disclosure entries. Mark all affected artifacts stale until regenerated or reviewed.
