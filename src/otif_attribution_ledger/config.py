"""YAML policy loader and boundary validator for otif-attribution-ledger.

Exists so SLA grace windows, chargeback rates, compound-blame rules, and
scorecard probation thresholds are declared in YAML rather than buried in SQL
or Python logic.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml

VALID_COMPOUND_POLICIES = ("strict_supplier", "proportional", "exclude")


class OtifValidationError(ValueError):
    """Raised when policy configuration or PO ledger invariants are violated."""


@dataclass(frozen=True)
class NetworkConfig:
    num_pos: int
    num_suppliers: int
    num_carriers: int
    num_dcs: int
    start_date: str
    horizon_days: int


@dataclass(frozen=True)
class SlaConfig:
    dispatch_grace_hours: float
    carrier_grace_hours: float
    dock_grace_hours: float
    in_full_min_ratio: float


@dataclass(frozen=True)
class ChargebackConfig:
    penalty_rate_pct: float
    flat_fee_usd: float
    compound_policy: str


@dataclass(frozen=True)
class ScorecardConfig:
    probation_quartile: float
    misattribution_alert_pct: float


@dataclass(frozen=True)
class OtifConfig:
    seed: int
    network: NetworkConfig
    sla: SlaConfig
    chargeback: ChargebackConfig
    scorecard: ScorecardConfig


def _pos(name: str, val: float) -> None:
    if val <= 0.0:
        raise OtifValidationError(f"{name} must be strictly positive, got {val}")


def _nonneg(name: str, val: float) -> None:
    if val < 0.0:
        raise OtifValidationError(f"{name} must be >= 0, got {val}")


def parse_policy_dict(raw: dict[str, Any]) -> OtifConfig:
    """Validate raw policy mapping and return an immutable OtifConfig."""
    if not isinstance(raw, dict):
        raise OtifValidationError("Policy root must be a YAML mapping")
    for sec in ("seed", "network", "sla", "chargeback", "scorecard"):
        if sec not in raw:
            raise OtifValidationError(f"Missing required policy section: '{sec}'")

    net = raw["network"]
    n_pos = int(net["num_pos"])
    n_sup = int(net["num_suppliers"])
    n_car = int(net["num_carriers"])
    n_dcs = int(net["num_dcs"])
    h_days = int(net["horizon_days"])
    _pos("network.num_pos", n_pos)
    _pos("network.num_suppliers", n_sup)
    _pos("network.num_carriers", n_car)
    _pos("network.num_dcs", n_dcs)
    _pos("network.horizon_days", h_days)
    if n_sup < 4:
        raise OtifValidationError("network.num_suppliers must be >= 4 for quartile ranking")

    sla = raw["sla"]
    dg = float(sla["dispatch_grace_hours"])
    cg = float(sla["carrier_grace_hours"])
    dkg = float(sla["dock_grace_hours"])
    ifr = float(sla["in_full_min_ratio"])
    _nonneg("sla.dispatch_grace_hours", dg)
    _nonneg("sla.carrier_grace_hours", cg)
    _nonneg("sla.dock_grace_hours", dkg)
    if not (0.5 <= ifr <= 1.0):
        raise OtifValidationError(f"sla.in_full_min_ratio must be in [0.5, 1.0], got {ifr}")

    cb = raw["chargeback"]
    rate = float(cb["penalty_rate_pct"])
    flat = float(cb["flat_fee_usd"])
    c_pol = str(cb["compound_policy"])
    _nonneg("chargeback.penalty_rate_pct", rate)
    _nonneg("chargeback.flat_fee_usd", flat)
    if c_pol not in VALID_COMPOUND_POLICIES:
        raise OtifValidationError(
            f"chargeback.compound_policy must be one of {VALID_COMPOUND_POLICIES}, got '{c_pol}'"
        )

    sc = raw["scorecard"]
    pq = float(sc["probation_quartile"])
    alert = float(sc["misattribution_alert_pct"])
    if not (0.0 < pq < 0.5):
        raise OtifValidationError(f"scorecard.probation_quartile must be in (0, 0.5), got {pq}")
    if not (0.0 <= alert <= 100.0):
        raise OtifValidationError("scorecard.misattribution_alert_pct must be in [0, 100]")

    return OtifConfig(
        seed=int(raw["seed"]),
        network=NetworkConfig(
            num_pos=n_pos,
            num_suppliers=n_sup,
            num_carriers=n_car,
            num_dcs=n_dcs,
            start_date=str(net["start_date"]),
            horizon_days=h_days,
        ),
        sla=SlaConfig(
            dispatch_grace_hours=dg,
            carrier_grace_hours=cg,
            dock_grace_hours=dkg,
            in_full_min_ratio=ifr,
        ),
        chargeback=ChargebackConfig(
            penalty_rate_pct=rate,
            flat_fee_usd=flat,
            compound_policy=c_pol,
        ),
        scorecard=ScorecardConfig(
            probation_quartile=pq,
            misattribution_alert_pct=alert,
        ),
    )


def load_policy(path: str | Path) -> OtifConfig:
    """Load and validate OtifConfig from a YAML policy file."""
    p = Path(path)
    if not p.exists():
        raise OtifValidationError(f"Policy file not found: {p}")
    return parse_policy_dict(yaml.safe_load(p.read_text(encoding="utf-8")))
