# Continuity Record

## 1. Previous-stage commit and exact component reused

Stage 7 (GRC Advanced 3, "Hardening as Code" precursor -- ISO 27001 internal
audit engine) is the prior GRC-track component. Its final frozen commit was
`7b29dc5fccc369a6cfa9d6540916cb512ba60771` (see Stage 7's
`assessment-manifest.json`). What carries forward is the **typed
evidence-standard model**, not literal code: Stage 7's `evidence-index.csv`
schema (claim, artifact_path, exact_locator, proves, does_not_prove,
confidence, alternative_considered, disposition) is the exact schema this
submission's `evidence-index.csv` uses -- same column names, same
"one plausible alternative considered and the evidence that weakened it"
standard applied to every material claim (see e.g. C-004 and C-006 in this
submission's `evidence-index.csv`, both of which name a specific rejected
alternative, matching the pattern established across all of Stage 7's 20
evidence-index rows).

## 2. Interface consumed and backward-compatible extension

Stage 7's interface was a **rule-engine, first-match verdict model**
(`severity-rules.yaml` -> `evaluate(facts)` -> one of `conforms`/`minor_nc`/
`major_nc`/`not_tested`). Stage 8's brief uses a genuinely different grading
model -- percentile-ranked against a rubric, not verdict classification --
so there is no literal `severity-rules.yaml` analog to extend here. What
*is* extended: the **decision-log discipline** (Stage 7 built
`decision-log.md` only in a late correction round, after finding the
template already existed in the assigned archive and had gone unused; this
submission builds it from the start -- see `decision-log.md` D-001 through
D-008, all dated at initial build time, not added after the fact) and the
**"disclose the alternative, don't hide it" standard** applied throughout
(D-004's false-positive reasoning explicitly names and rejects two
plausible alternative candidates; D-001's seeding decision explicitly notes
there is no way to verify it against a known answer, rather than presenting
it with false confidence).

## 3. Evidence that prior raw-to-result provenance remains intact

Not directly checkable here -- Stage 7's raw evidence pack
(`evidence-pack.md`) and Stage 8's portable sandbox (`portable_host.py`)
are different data models with no shared raw artifacts. Provenance
continuity for THIS stage's own artifacts is maintained the same way Stage
7's was: every generated file's `manifest.sha256` entry ties it to the
exact commit and command that produced it (see `assessment-manifest.json`'s
`commands` block), and `evidence-index.csv` gives every material claim an
exact locator rather than a paraphrase.

## 4. Migration record for every incompatible change

**Incompatible change: verdict-based scoring (Stage 7) -> percentile/rubric
scoring (Stage 8).** Stage 7's engine existed to classify findings against
a fixed severity taxonomy; Stage 8's brief has no equivalent classification
requirement -- risk decisions are funded/deferred/false-positive, not
minor_nc/major_nc. This is a genuine model change, not a one-off
replacement of working logic: Stage 7's verdict model doesn't apply to a
hardening-compiler-plus-risk-optimizer project, and forcing an artificial
verdict layer onto risk-treatment decisions would misrepresent what this
stage's brief actually asks for. No raw evidence or working logic was
discarded to make room for this -- the two systems address structurally
different problems.

## 5. Component, schema, evidence, or decision record handed to Stage 9

- **`risk-register.csv`** (12 findings, 3 funded, 1 false-positive
  disposition, 8 deferred, each with owner/target_date/review_trigger) --
  the residual-risk state Stage 9 (breach governance, per
  `portfolio-continuity.md`'s GRC track description: "The typed control and
  evidence model flows through vendor assurance, audit, technical
  treatment, and breach governance") needs as its starting inventory of
  known, accepted, and deferred risk.
- **`decision-log.md`** -- every judgment call this stage made, so Stage 9
  doesn't have to re-derive why VF-003 wasn't funded or why the register's
  impact breakpoints are scaled the way they are.
- **The evidence-index schema itself**, now used identically across two
  consecutive GRC-track stages, available to extend into Stage 9 without
  further translation.
- **Accepted limitations**: VF-004/006/011 dominate the funded portfolio by
  sheer scale (920,000-record findings); the remaining 8 deferred findings
  received comparatively little differentiated treatment in this cycle's
  budget decision (all deferred, none partially funded, since exactly 3
  must be chosen) -- Stage 9 should not assume "deferred" means "low
  priority," only "not funded this cycle under this budget."
