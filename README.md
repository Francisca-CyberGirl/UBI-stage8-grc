# Stage 8 -- Hardening Compiler and Quantified Risk

**Intern:** UBI-2026-0040 **Track:** GRC **Variant:** D1
**Evidence marker:** UBI-A8-F096E78918B7
**GitHub repository:** https://github.com/Francisca-CyberGirl/UBI-stage8-grc
**Assigned archive:** `grc-stage-8-shared-b2.tar.gz`, SHA-256
`d2d2e982b6a442a50ff989edab5e343b173eebd80414ca38e40b8b4864ffd332` (verified
against the private overlay's declared hash before extraction).

## Environment

- OS: Ubuntu 24.04 (container), portable route -- no VM/Vagrant/Docker/OpenSCAP required
- Python: 3.12.3 (system) running a `.venv` pinned to **NumPy 2.1.3** exactly,
  per `risk-model-contract.md`'s "NumPy 2.1.x" requirement
- Dependencies: `numpy==2.1.3`, `pyyaml` (control schema parsing)

## Reproduction order (exact)

```bash
# 1. Set up the pinned environment
python3 -m venv .venv --system-site-packages
.venv/bin/pip install "numpy==2.1.3" pyyaml

# 2. Risk model: run the full test suite (40 tests -- validation,
#    deterministic seeding, arithmetic, dependency handling, budget
#    boundaries, tie-breaking, plus all 8 public fixtures exactly)
cd risk-model/tests && ../../.venv/bin/python3 -m unittest discover -p "test_*.py" -v

# 3. Risk model: run the real portfolio decision against the actual
#    vulnerability-scan.csv and $45,000 budget
cd ../src && ../../.venv/bin/python3 run_risk_pipeline.py \
    ../../vulnerability-scan.csv ../../risk-register.csv \
    ../../evidence/risk-pipeline-output.json

# 4. Control compiler: run the compiler test suite (14 tests -- schema
#    validity, planning/idempotence, rollback/reapply, the modern_transport
#    service-conflict trap proven both ways)
cd ../../tests && ../.venv/bin/python3 -m unittest test_control_compiler -v

# 5. Control compiler: run the full unattended lifecycle once, producing
#    every evidence artifact (before/, after/, rollback/,
#    security-results.json, service-results.xml, idempotence.json)
cd ../control-compiler/src && ../../.venv/bin/python3 cli.py \
    --workdir /tmp/sandbox-run --outroot ../..

# 6. Verify the submission root
find . -type f ! -name manifest.sha256 -print0 | sort -z | xargs -0 sha256sum -c manifest.sha256
```

## What each stage proves

| Stage | What it proves |
|---|---|
| Risk model test suite | The simulation and optimizer are correct against every category the contract requires, not just the happy path. |
| Risk pipeline run | The actual funding decision (T-VF-004, T-VF-006, T-VF-011; $20,400 of $45,000; stable under +/-10% loss perturbation) is reproducible from the real scan data. |
| Compiler test suite | Schema validity, idempotence, and the planted service-conflict trap are all independently verified, not asserted. |
| CLI lifecycle run | The full required sequence -- baseline, apply, idempotence, rollback, reapply -- runs unattended against the real `portable_host.py` and ends in `final_state: PASS`. |

## Adding a fixture without editing core logic

`risk-model/tests/test_optimizer_public_fixtures.py` reads
`tests/public-fixtures.json` directly -- point a copy of that file with
additional cases at the same path (or adapt the test to read an environment
variable, following the same pattern used in Stage 7's `AUDIT_ENGINE_FIXTURES`)
and no source file needs to change to add a new public-style case.

## File map

| Path | What it is |
|---|---|
| `control-compiler/` | `src/state.py` (file I/O mirroring `portable_host.py`'s own parser), `src/compiler.py` (schema-driven planner/apply/rollback), `src/cli.py` (full-lifecycle runner), `src/portable_host.py` (the scored host, copied unmodified from the assigned archive). |
| `control-schema/controls.yaml` | 10 declarative controls across all 7 required reason-code categories (authentication, privilege, service_exposure, logging, file_permissions, kernel_network_policy, account_lifecycle). |
| `tests/test_control_compiler.py` | Compiler unit tests, including the modern_transport trap proven both ways (parameterized fix works; naive fix demonstrably breaks the service check). |
| `rollback/`, `before/`, `after/` | Evidence from the one full lifecycle run: baseline check + manifest, rollback log + byte-exact verification, final post-reapply check. |
| `security-results.json` | Per-stage security-check results (baseline/apply/after_rollback/reapply) plus a summary (10/10 deltas, zero unresolved service regressions). |
| `service-results.xml` | JUnit-style XML of the 3 service checks at apply and reapply stages. |
| `idempotence.json` | Second-run planning result: 0 steps, confirming zero-change idempotence. |
| `risk-model/` | `src/model.py` (pinned simulation), `src/optimizer.py` (treatment selection), `src/register_builder.py` (scan-to-risk-row translation, documented and general), `src/run_risk_pipeline.py` (ties them together against real data), `tests/` (40 tests total). |
| `risk-register.csv` | The real register: 12 findings, 3 funded, 1 false-positive disposition, 8 deferred. |
| `evidence/risk-pipeline-output.json` | Full machine-readable pipeline output: seed, portfolio, sensitivity test, every finding's simulation and treatment-effect numbers. |
| `investment-memo.pdf` | Business-facing writeup of the funding decision and every deferral's reasoning. |
| `decision-log.md` | 8 major judgment calls (D-001 through D-008), each with evidence used and the alternative considered and rejected. |
| `evidence-index.csv` | 10 material claims with raw artifact, exact locator, and confidence. |
| `video-url.txt` | Recorded defense video URL for the Stage 8 submission. |
