# Final gate report

- Checked: 2026-09-04T22:33:50+08:00
- FINAL_GATE: **FAIL**

- MODEL_GATE: **FAIL**
- RESULT_GATE: **FAIL**
- PAPER_GATE: **FAIL**
- REPRODUCIBILITY_GATE: **FAIL**
- AI_GATE: **FAIL**
- COMPLIANCE_GATE: **FAIL**
- SUBMISSION_GATE: **FAIL**

| Gate | Status | Check | Message |
|---|---|---|---|
| MODEL_GATE | FAIL | `state.audit` | Current state is 'INIT'; FINAL promotion requires AUDITING. |
| MODEL_GATE | FAIL | `problem.coverage` | Registered subproblems: 0; all must have status='answered'. |
| PAPER_GATE | PASS | `audit.schema` | Loaded 0 audit issues. |
| PAPER_GATE | PASS | `audit.p0` | Unresolved P0: [] |
| PAPER_GATE | PASS | `audit.key_p1` | Unresolved key P1: [] |
| SUBMISSION_GATE | PASS | `artifact.audit/audit_report.md` | Required audit artifact: audit/audit_report.md |
| SUBMISSION_GATE | PASS | `artifact.audit/reproducibility_report.md` | Required audit artifact: audit/reproducibility_report.md |
| SUBMISSION_GATE | PASS | `artifact.audit/compliance_report.md` | Required audit artifact: audit/compliance_report.md |
| AI_GATE | PASS | `ai.log` | AI log errors: [] |
| AI_GATE | PASS | `ai.pending` | Pending core AI reviews: [] |
| AI_GATE | PASS | `ai.model_confirmation` | No unknown AI model/version confirmations detected. |
| RESULT_GATE | FAIL | `claims.present` | Core claims registered: 0 |
| RESULT_GATE | PASS | `claims.traceability` | Claim errors: [] |
| PAPER_GATE | PASS | `figures.sources` | Figure source errors: [] |
| PAPER_GATE | FAIL | `paper.lint` | Blocking paper-lint issues: ['PAPER_SOURCE_MISSING'] |
| PAPER_GATE | PASS | `paper.plot_lint` | Blocking plot-lint issues: [] |
| RESULT_GATE | PASS | `evidence.graph` | Evidence-graph issues: [] |
| PAPER_GATE | FAIL | `references.verified` | Reference errors: ['no references registered'] |
| REPRODUCIBILITY_GATE | FAIL | `reproducibility` | Successful experiments: 0; problems: ['no successful experiment is recorded'] |
| AI_GATE | PASS | `support.support_materials/AI工具使用详情.md` | Required support artifact: support_materials/AI工具使用详情.md |
| AI_GATE | FAIL | `support.support_materials/AI工具使用详情.pdf` | Required support artifact: support_materials/AI工具使用详情.pdf |
| SUBMISSION_GATE | PASS | `support.support_materials/manifest.md` | Required support artifact: support_materials/manifest.md |
| AI_GATE | PASS | `support.paper/ai_usage_statement.md` | Required support artifact: paper/ai_usage_statement.md |
| AI_GATE | PASS | `support.paper/ai_usage_declaration.md` | Required support artifact: paper/ai_usage_declaration.md |
| REPRODUCIBILITY_GATE | FAIL | `attestation.all_code_runnable` | Human attestation all_code_runnable must be true, signed, dated, and evidence-backed. |
| REPRODUCIBILITY_GATE | FAIL | `attestation.key_results_reproducible` | Human attestation key_results_reproducible must be true, signed, dated, and evidence-backed. |
| SUBMISSION_GATE | FAIL | `attestation.all_figures_sourced` | Human attestation all_figures_sourced must be true, signed, dated, and evidence-backed. |
| SUBMISSION_GATE | FAIL | `attestation.all_key_numbers_sourced` | Human attestation all_key_numbers_sourced must be true, signed, dated, and evidence-backed. |
| SUBMISSION_GATE | FAIL | `attestation.abstract_numbers_match_body` | Human attestation abstract_numbers_match_body must be true, signed, dated, and evidence-backed. |
| SUBMISSION_GATE | FAIL | `attestation.references_exist` | Human attestation references_exist must be true, signed, dated, and evidence-backed. |
| SUBMISSION_GATE | FAIL | `attestation.citations_match` | Human attestation citations_match must be true, signed, dated, and evidence-backed. |
| SUBMISSION_GATE | FAIL | `attestation.support_materials_complete` | Human attestation support_materials_complete must be true, signed, dated, and evidence-backed. |
| COMPLIANCE_GATE | FAIL | `attestation.identity_removed` | Human attestation identity_removed must be true, signed, dated, and evidence-backed. |
| COMPLIANCE_GATE | FAIL | `attestation.current_format_verified` | Human attestation current_format_verified must be true, signed, dated, and evidence-backed. |
| COMPLIANCE_GATE | PASS | `compliance.current` | Official rule review age in days: 0.014474740300925925 |
| SUBMISSION_GATE | FAIL | `documents.configured` | No final PDF/Word document is configured. |
| SUBMISSION_GATE | FAIL | `submission.archive_configured` | No support ZIP/RAR archive is configured. |
