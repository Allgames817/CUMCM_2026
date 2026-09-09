# Round 2 inspection (before implementation)

The initial tree was printed before edits. All five SKILL.md entrypoints, their
references and UI metadata, every existing Python script/test, workflow JSON,
CSV contracts, knowledge directories, README and global rules were inspected.
There were no formal machine-readable schemas; contracts were Markdown/CSV.

Preserve framing → design → paper evidence → independent audit → retrospective.
Add retrieval, execution, visualization, competitive review, disclosure and
orchestration as six specialists. No existing reference/catalog is removed.

Gaps and concrete conflicts:

- State transitions check adjacency, not artifact quality. Intermediate
  execution, review, compliance and freeze states are missing.
- Solver/experiment ownership is unnamed; paper architecture overlaps plotting;
  audit calls itself a reviewer, conflating quality with correctness.
- Experiment runner can report success despite missing outputs and can consume
  stale metrics; reproduction checks do not verify output hashes or environment.
- Empty/missing AI logs can produce disclosure. Cached rule booleans do not
  establish a current human-verified official snapshot. Old rule-specific file
  names/limits must become historical defaults, not asserted current rules.
- Knowledge folders contain only placeholders; legacy model catalog entries
  lack source provenance and are internal orientation notes, not Theory Cards.
- Claims/figures have CSV contracts, but no unified reverse dependency graph,
  table/number/symbol registries or impact propagation tool.
- No broken existing Markdown links were observed in inspected skill files.
  Backtick output paths refer mostly to future artifacts; these are contracts,
  not missing static reference files. Automated link checks will distinguish them.

Migration: keep original CSV columns, artifacts and state aliases. Add explicit
  migration validation for old records; never invent missing provenance. Block
  submission on incomplete migration while allowing INIT integrity checks.

Implementation note: the six missing specialist layers, JSON schemas, relative
clock, evidence-impact script and integrity tests were added on top of the
original five skills. No existing catalog file was removed. No textbook or
official-rule corpus was invented.
