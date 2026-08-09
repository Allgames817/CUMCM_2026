# Evidence-graph contract

## Claim registry

Required CSV columns: `claim_id,subproblem,claim_text,claim_type,importance,evidence_files,figure_ids,table_ids,model_ids,equation_ids,assumption_ids,decision_ids,source_code,status,human_review_status`.

Statuses are `tentative`, `supported`, `rejected`, or `superseded`. Core claims must be `supported` and human-reviewed before final.

## Figure registry

Required columns: `figure_id,subproblem,claim,source_script,source_data,caption,status`. Both source paths must exist for a final figure.

## Reference registry

Required columns: `reference_id,citation_key,title,doi_or_url,verified,verification_source,cited_in`. `verified` must be `yes` before final.

## Change impact

When any model, assumption, parameter, result, or dataset changes, trace reverse edges and list affected abstract values, claims, prose, tables, figures, conclusions, evaluation, and AI disclosure entries. Mark all affected artifacts stale until regenerated or reviewed.
