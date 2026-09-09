# CUMCM 2026 compliance cache

> Verification status: official pages checked on 2026-08-09 (Asia/Shanghai). This file is a **historical cache**, not a verified current official snapshot. Re-check immediately before the contest and after problem release. Load authentic pages into `compliance/source_snapshot/` and record `compliance/rules/current.json` before any compliance claim. **Official current rules override this cache.**


## Official sources

- [参赛规则（2026年修订稿）](https://www.mcm.edu.cn/html_cn/node/9d8e511fe7a1447b35f53a82c908e2e0.html), published 2026-03-03, effective on a trial basis from 2026-03-01.
- [论文格式规范（2026年修订稿）](https://www.mcm.edu.cn/html_cn/node/4cd596519c9eb9fbd866398f6df0caa3.html), published 2026-03-03.
- [人工智能工具使用规定（2025年试行）](https://www.mcm.edu.cn/html_cn/node/eebcfb6dc37fd2de9603dc16026fdf01.html), explicitly referenced by the 2026 participation rules and still the official AI page found at review time.
- [竞赛官网](https://www.mcm.edu.cn/) for later notices and problem-release/submission instructions.

## Verified requirements implemented by this repository

- Follow the charter, participation rules, paper-format specification, signed commitment, AI-tool rules, and subsequent official notices.
- The abstract special page is limited in principle to one page. The body begins after it, has no table of contents, and is limited to 30 pages; appendices follow and are not counted in that body limit.
- The electronic paper must match the required paper version, be a single PDF or Word file, normally no more than 20 MB, and must exclude the commitment and numbering pages so its first page is the abstract page.
- Supporting materials must contain all necessary runnable source code, independently sourced data, and large intermediate outputs that support models/results/conclusions. Their file list belongs in the appendix. The compressed supporting-material file is limited to 20 MB under the current specification.
- Paper and supporting files must not expose contestant, school, or competition-area identity except in official fields/pages where required.
- AI may be used transparently, but core modeling and analysis must be completed independently by the team. AI-generated content must be marked at the corresponding paper location; AI tools must be listed in references with tool/model, provider, and use date.
- When AI is used, supporting materials must contain a PDF named `AI工具使用详情` describing tools/versions, purposes/stages, key interactions, adoption, and human modifications. This repository also logs verification and review status as a stricter internal control.
- If no AI is used, include the official no-AI declaration after references; do not submit an empty or misleading AI log.
- Mismatch between supporting material and the paper, missing required disclosure, or violations may lead to loss of award eligibility.

## Mandatory live re-check checklist

Record the retrieval timestamp and official URLs in `workflow/compliance_review.json`, then verify: contest dates and deadlines; current AI rule/version; abstract/body page limits; margins and required pages; filename, format, archive type, and size; source/support requirements; anonymity; submission system; local competition-area additions; and any problem-specific instructions.

Do not mark the final gate passed if the live review is stale, incomplete, or contradicted by a later official notice.
