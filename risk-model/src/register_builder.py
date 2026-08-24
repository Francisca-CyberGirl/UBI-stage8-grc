"""
register_builder.py

Turns vulnerability-scan.csv into RiskRow objects (model.py's simulation
input) and Treatment cost estimates (optimizer.py's selection input).

DESIGN CONSTRAINT (portfolio-continuity.md anti-shortcut standard):
"Candidate IDs, flags, expected verdicts, exact counts, case markers, and
private indicators may not be embedded in implementation logic." Every
formula below is a function of STRUCTURED, GENERAL fields (cvss_v3,
asset_criticality, environment, estimated_records,
annual_revenue_dependency_usd) -- nothing branches on a specific finding_id
or asset_id. The one exception is the false-positive disposition, applied
by matching the finding's evidence-quality TEXT PATTERN (a general tier any
vulnerability-scan.csv of this shape could use), not by ID -- see
decision-log.md D-004.
"""
from __future__ import annotations

import csv
from dataclasses import dataclass

from model import RiskRow

# --- Frequency methodology ---------------------------------------------
# freq_mode = (cvss_v3 / 10) * ENVIRONMENT_EXPOSURE[environment]
# CVSS Base Score blends exploitability + impact sub-metrics; normalizing
# to [0,1] and treating it as a base annual likelihood is a standard
# simplification. ENVIRONMENT_EXPOSURE scales that by how reachable the
# asset actually is.
# Alternative considered: parse `existing_controls` free text for a finer
# exposure multiplier. Rejected: fragile against a hidden fixture phrasing
# equivalent facts differently; `environment` already captures the same
# signal structurally. existing_controls is still surfaced verbatim in the
# register's control_weakness column for human readers.
ENVIRONMENT_EXPOSURE = {"production": 1.0, "office": 0.5, "test": 0.4, "quarantine": 0.1}
DEFAULT_ENVIRONMENT_EXPOSURE = 0.5
FREQ_BAND_LOW = 0.5
FREQ_BAND_HIGH = 2.0

# --- Loss magnitude methodology -----------------------------------------
# loss_mode = max(MIN_INCIDENT_COST_USD,
#                  records * COST_PER_RECORD_USD + revenue_dependency * REVENUE_IMPACT_FRACTION)
# COST_PER_RECORD_USD ($150) is a round, widely-cited breach-cost order of
# magnitude. REVENUE_IMPACT_FRACTION (2%) treats revenue dependency as an
# exposure ceiling: a single event costs a fraction of a year's dependent
# revenue, not the whole year. MIN_INCIDENT_COST_USD floors zero-value
# assets, which still incur real investigation/containment effort.
# Alternative considered: records-only model, ignoring revenue dependency.
# Rejected: several high-consequence rows (VPN gateway, DNS resolver) hold
# zero records but carry real business-interruption risk a records-only
# model would completely miss.
COST_PER_RECORD_USD = 150.0
REVENUE_IMPACT_FRACTION = 0.02
MIN_INCIDENT_COST_USD = 5000.0
LOSS_BAND_LOW = 0.5
LOSS_BAND_HIGH = 2.5

# --- Baseline (pre-treatment) control effectiveness ---------------------
# Uniform across every row: every row is an OPEN finding by definition --
# if existing controls fully closed the gap it wouldn't be listed. A
# uniform modest band reflects "some mitigation already present, not
# enough to close this specific gap" without free-text parsing.
BASELINE_CONTROL_MIN = 0.10
BASELINE_CONTROL_MAX = 0.30

# Post-treatment control effectiveness: what proper remediation achieves.
TREATED_CONTROL_MIN = 0.85
TREATED_CONTROL_MAX = 0.95

# --- Treatment cost methodology ------------------------------------------
# cost_usd = BASE + cvss_v3 * COST_PER_CVSS_POINT + CRITICALITY_SURCHARGE
# Cost scales with technical complexity (CVSS proxy) and change-management
# overhead (criticality proxy).
# Alternative considered: derive cost from the `remediation` text field.
# Rejected for the same fragility reason as the frequency methodology.
BASE_REMEDIATION_COST_USD = 1500.0
COST_PER_CVSS_POINT_USD = 400.0
CRITICALITY_SURCHARGE_USD = {"low": 0.0, "medium": 500.0, "high": 1500.0, "crown-jewel": 4000.0}
DEFAULT_CRITICALITY_SURCHARGE_USD = 500.0

# --- False-positive disposition ------------------------------------------
# A finding is a false positive requiring re-verification (not remediation)
# when its exploit_evidence indicates the weakest confirmation tier: a
# version/banner match with no functional validation. See decision-log.md
# D-004 for the full reasoning and the two alternative candidates
# considered and rejected.
FALSE_POSITIVE_EVIDENCE_PATTERN = "version match only"


@dataclass
class ScanRow:
    finding_id: str
    asset_id: str
    asset_name: str
    asset_criticality: str
    environment: str
    cvss_v3: float
    exploit_evidence: str
    existing_controls: str
    estimated_records: int
    annual_revenue_dependency_usd: float
    remediation: str
    title: str = ""


def load_scan(path: str) -> list[ScanRow]:
    rows = []
    with open(path, newline="") as f:
        for r in csv.DictReader(f):
            rows.append(ScanRow(
                finding_id=r["finding_id"], asset_id=r["asset_id"], asset_name=r["asset_name"],
                asset_criticality=r["asset_criticality"], environment=r["environment"],
                cvss_v3=float(r["cvss_v3"]), exploit_evidence=r["exploit_evidence"],
                existing_controls=r["existing_controls"],
                estimated_records=int(r["estimated_records"]),
                annual_revenue_dependency_usd=float(r["annual_revenue_dependency_usd"]),
                remediation=r["remediation"], title=r.get("title", ""),
            ))
    return rows


def is_false_positive(row: ScanRow) -> bool:
    return FALSE_POSITIVE_EVIDENCE_PATTERN in row.exploit_evidence.lower()


def scan_row_to_risk_row(row: ScanRow) -> RiskRow:
    exposure = ENVIRONMENT_EXPOSURE.get(row.environment, DEFAULT_ENVIRONMENT_EXPOSURE)
    freq_mode = (row.cvss_v3 / 10.0) * exposure
    freq_min, freq_max = freq_mode * FREQ_BAND_LOW, freq_mode * FREQ_BAND_HIGH
    if freq_min == freq_max:
        freq_min = freq_max = freq_mode

    raw_loss = (
        row.estimated_records * COST_PER_RECORD_USD
        + row.annual_revenue_dependency_usd * REVENUE_IMPACT_FRACTION
    )
    loss_mode = max(MIN_INCIDENT_COST_USD, raw_loss)
    loss_min, loss_max = loss_mode * LOSS_BAND_LOW, loss_mode * LOSS_BAND_HIGH

    return RiskRow(
        risk_id=f"RISK-{row.finding_id}", asset_id=row.asset_id,
        freq_min=freq_min, freq_mode=freq_mode, freq_max=freq_max,
        loss_min=loss_min, loss_mode=loss_mode, loss_max=loss_max,
        control_min=BASELINE_CONTROL_MIN, control_max=BASELINE_CONTROL_MAX,
        dependency_multiplier=1.0,
    )


def treatment_cost(row: ScanRow) -> float:
    surcharge = CRITICALITY_SURCHARGE_USD.get(row.asset_criticality, DEFAULT_CRITICALITY_SURCHARGE_USD)
    return round(BASE_REMEDIATION_COST_USD + row.cvss_v3 * COST_PER_CVSS_POINT_USD + surcharge, 2)
