---
name: cumcm-visualization
description: Build and verify evidence-bearing CUMCM figures from registered results, with reproducible scripts, captions and manuscript roles.
---

# CUMCM Visualization

Follow question → evidence need → chart type → data → script → figure → caption
→ manuscript role. Read [references/figure_contract.md](references/figure_contract.md).
Use `src/plotting.py` for configurable export utilities, and register figures in
`paper/figures.json` plus evidence nodes. Existing figure CSV remains supported.

Distinguish exploratory, validation, diagnostic, comparison, sensitivity,
robustness, optimization, explanatory and manuscript figures. Reject decorative
figures; do not delete historical evidence. Final figures need clear questions,
units, data/script hashes, captions and linked claims. Never draw numeric values
from memory or copy an older problem's plots.

Return missing experiments to [data-experiment](../cumcm-data-experiment/SKILL.md).
Let [paper architecture](../cumcm-paper-architect/SKILL.md) own the manuscript
evidence graph. Inspect exported files at intended paper size before marking final.
