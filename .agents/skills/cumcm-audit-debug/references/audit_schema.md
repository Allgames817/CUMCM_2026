# Audit issue schema

`audit/issues.json` is a JSON array. Each item contains:

```json
{
  "issue_id": "A-001",
  "severity": "P0",
  "category": "mathematics",
  "title": "Unit mismatch in objective",
  "evidence": ["models/q2_model.md", "results/q2.csv"],
  "source_stage": "MODEL_DESIGNED",
  "route_to": "cumcm-model-design",
  "recommended_fix": "Normalize both terms to dimensionless values.",
  "verification": "Re-run the dimensional check and q2 experiment.",
  "key_p1": false,
  "status": "open"
}
```

Allowed severities are `P0`, `P1`, `P2`; statuses are `open`, `in_progress`, `resolved`, `accepted_risk`. P0 cannot be accepted risk for final. A P1 is blocking when `key_p1` is true and status is not resolved.

Automated lint findings from `scripts/audit_lint.py` and evidence errors from `scripts/check_evidence.py` are inputs. They do not rewrite claims. Route each confirmed defect to the owning skill and re-audit after the fix.
