# Disclosure contract

Use [AI schema](../../../../schemas/ai_interaction.schema.json),
[rule schema](../../../../schemas/rule_snapshot.schema.json),
[human review schema](../../../../schemas/human_review.schema.json).

`logs/ai_usage.jsonl` is append-only actual history. Old keys remain supported:
tool/model → model_or_tool, purpose → task, prompt_summary → input_summary,
files_modified → files_affected, human_modification → human_correction,
adopted → accepted_rejected_modified. Missing fields remain UNKNOWN; never mark
human verification true merely because code tests passed.

Store authentic snapshots under `compliance/source_snapshot/`, metadata under
`compliance/rules/current.json`. Check official host exactly (mcm.edu.cn or its
subdomains), local content hash, retrieval time, human reviewer, source IDs,
verification after retrieval and phase. Once a problem has been received require
post_release verification after source intake. Before contest and after release
are separate checks. Historical cache is not evidence of current compliance.

Map every loaded requirement to exact source anchor and required artifact paths.
Do not assume a named disclosure PDF, page/size limits or an official AI citation
format. The rule map determines those outputs; a human checks interpretation.
Generator records log hash, snapshot hash and interaction IDs so stale disclosure
is blocked. External PDF conversion/inspection must be recorded where required.
The no-AI route, if ever applicable in another repository, needs authentic human
attestation and current rule interpretation; this AI-assisted repository must not
infer no use from an empty file.
