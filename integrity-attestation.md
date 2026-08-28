# Advanced Project 4 Integrity Attestation

**Intern code:** UBI-2026-0040 **Variant:** D1 **Evidence marker:** UBI-A8-F096E78918B7

I attest that I performed the submitted work on the assigned authorized artifacts or
lab. I have declared material assistance below and can reproduce the work during
recorded defense. I did not alter raw evidence, fabricate tool output, rewrite commit
history, share restricted artifacts, or cross scope.

**Assistance and tools used:**
Claude (Anthropic) was used as an AI coding/analysis assistant to design and write
`risk-model/` (the pinned Monte Carlo simulation, treatment optimizer, and
vulnerability-scan-to-risk-row translation) and `control-compiler/` (the
schema-driven hardening compiler, rollback engine, and full-lifecycle CLI),
`control-schema/controls.yaml`, all test suites, and this submission's
documentation (`README.md`, `continuity-record.md`, `decision-log.md`,
`evidence-index.csv`, this attestation).

Every claim in this submission was independently verified by actually running
the code against the real assigned archive (`grc-stage-8-shared-b2.tar.gz`,
hash-checked against the private overlay's declared SHA-256 before use)
rather than asserted from design alone:

- All 8 public risk fixtures matched exactly (selected treatments, total
  cost, and mean reduction) by running the real optimizer against
  `tests/public-fixtures.json`, not by hand-verifying the algorithm alone.
- The full required lifecycle (baseline -> apply -> second-run idempotence
  -> rollback -> reapply) was run against the real `portable_host.py`
  end-to-end, with the actual exit codes and check output captured as
  evidence, not simulated.
- Two real defects were caught by this process, not by design review alone,
  and are disclosed rather than silently fixed: an initial seeding
  implementation was corrected after re-reading the risk-model contract
  more literally (a single shared Generator across all risk rows, not one
  re-seeded per row -- decision-log.md D-001); and a JSON-formatting
  mismatch that broke byte-exact rollback verification was found only by
  actually running `portable_host.py verify-rollback`, not by reasoning
  about the rollback mechanism in advance (decision-log.md D-008).
- The false-positive disposition (VF-003) and the service-conflict
  parameterization (`modern-transport-parameterized`) are both documented
  judgment calls with a named, considered, and rejected alternative each
  (decision-log.md D-004 and D-007), not asserted as certainties.

The development session that produced this work experienced one
environment reset partway through, which discarded the in-progress build
(though not the source archive or any already-reasoned design decisions).
The affected components (risk model, control compiler, and their test
suites) were rebuilt from the same verified design and re-run against the
real archive and real `portable_host.py` a second time, producing
identical results to the first verified run -- this is disclosed here as a
process note, not because it changed any output.

**Signed name:** Francisca Umejesi Nkeiruka
**UTC date/time:** Fri Aug 28 15:00:33 UTC 2026
