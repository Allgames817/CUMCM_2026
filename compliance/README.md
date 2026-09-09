# Compliance

Official rules are not stored as assumed 2026 facts.

| Path | Role |
|---|---|
| `rules/current.json` | Verified current official rule snapshot metadata |
| `source_snapshot/` | Authentic retrieved rule pages or files |
| `ai_usage/` | Generated disclosure draft and status |

Until `rules/current.json` exists and `human_review_status=verified`, AI disclosure status is `BLOCKED_PENDING_RULE_VERIFICATION`. Historical files under `references/` and `workflow/compliance_review.json` are caches, not current compliance.
