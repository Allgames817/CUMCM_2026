---
name: cumcm-ai-disclosure
description: Construct CUMCM AI disclosure from actual interaction logs, human verification and a verified current official rule snapshot.
---

# CUMCM AI Disclosure

Follow actual logs → structured use → human verification → current-rule mapping
→ disclosure artifact. Never reconstruct unrecorded interactions from memory.
Read [references/disclosure_contract.md](references/disclosure_contract.md).

Run `scripts/generate_ai_disclosure.py` only after official snapshot verification.
Without it, status is `BLOCKED_PENDING_RULE_VERIFICATION`. No empty/nonexistent
logs may generate a disclosure or a no-AI declaration. Missing history is a gap
for humans to resolve with authentic records, never an invitation to fabricate.

Require human approval of rule interpretation and disclosure, tied to actual
artifact hashes. Output is a reviewable draft until approved. Formatting and
required exports follow loaded rules, not assumed 2026 requirements.

Send compliance failures to [audit-debug](../cumcm-audit-debug/SKILL.md) and state
blockers to [orchestrator](../cumcm-orchestrator/SKILL.md). Log this skill's own
material work truthfully; regeneration is needed after source log changes.
