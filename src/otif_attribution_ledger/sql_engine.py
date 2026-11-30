"""SQLite3 engine executing PostgreSQL-compatible OTIF attribution and ranking SQL.

Exists to run sql/otif_attribution.sql and sql/vendor_scorecard_ranks.sql
against the relational PO ledger and compute compound-blame chargeback policies
and bottom-quartile probation reversals.
"""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd

from otif_attribution_ledger.config import (
    VALID_COMPOUND_POLICIES,
    OtifConfig,
    OtifValidationError,
)
from otif_attribution_ledger.ledger import PoNetworkLedger

SQL_DIR = Path(__file__).resolve().parents[2] / "sql"


@dataclass(frozen=True)
class AttributionAuditResult:
    attributed_pos: pd.DataFrame
    scorecard: pd.DataFrame
    summary: dict[str, object]


def _connect(db_path: str | Path = ":memory:") -> sqlite3.Connection:
    conn = sqlite3.connect(str(db_path))
    conn.execute("PRAGMA foreign_keys = ON;")
    return conn


def _read_sql(filename: str) -> str:
    p = SQL_DIR / filename
    if not p.exists():
        raise OtifValidationError(f"Missing required SQL file: {p}")
    return p.read_text(encoding="utf-8")


def compute_compound_chargeback_usd(
    attributed_pos: pd.DataFrame,
    policy: str,
) -> float:
    """Compute supplier-owed chargebacks on compound misses under a declared policy."""
    if policy not in VALID_COMPOUND_POLICIES:
        raise OtifValidationError(f"Unknown compound policy: '{policy}'")
    comp = attributed_pos.loc[attributed_pos["root_cause"] == "compound_multi_cause"]
    if comp.empty or policy == "exclude":
        return 0.0
    if policy == "strict_supplier":
        return round(float(comp["raw_chargeback_usd"].sum()), 2)

    # Proportional: allocate compound chargeback by supplier share of positive delay hours
    sup_h = np.maximum(0.0, comp["dispatch_delay_hours"].to_numpy(dtype=np.float64))
    car_h = np.maximum(0.0, comp["carrier_delay_hours"].to_numpy(dtype=np.float64))
    dc_h = np.maximum(0.0, comp["dock_delay_hours"].to_numpy(dtype=np.float64))
    tot_h = sup_h + car_h + dc_h
    share = np.divide(sup_h, tot_h, out=np.zeros_like(sup_h), where=tot_h > 0.0)
    # On-time In-Full compound misses (short-ship + transit damage) split 50/50
    both_in_full = (tot_h <= 0.0) & (comp["supplier_breach"].to_numpy() == 1)
    share = np.where(both_in_full, 0.5, share)
    return round(float(np.sum(comp["raw_chargeback_usd"].to_numpy(dtype=np.float64) * share)), 2)


def run_sql_attribution_audit(
    ledger: PoNetworkLedger,
    config: OtifConfig,
    compound_policy_override: str | None = None,
    db_path: str | Path = ":memory:",
) -> AttributionAuditResult:
    """Load PO ledger into SQL, run attribution + ranking queries, and summarize."""
    if ledger.purchase_orders.empty or ledger.suppliers.empty:
        raise OtifValidationError("PoNetworkLedger must contain non-empty suppliers and POs")

    c_policy = compound_policy_override or config.chargeback.compound_policy
    if c_policy not in VALID_COMPOUND_POLICIES:
        raise OtifValidationError(f"Invalid compound policy: '{c_policy}'")

    params = {
        "dispatch_grace": config.sla.dispatch_grace_hours,
        "carrier_grace": config.sla.carrier_grace_hours,
        "dock_grace": config.sla.dock_grace_hours,
        "in_full_min_ratio": config.sla.in_full_min_ratio,
        "penalty_rate_pct": config.chargeback.penalty_rate_pct,
        "flat_fee_usd": config.chargeback.flat_fee_usd,
    }

    conn = _connect(db_path)
    try:
        conn.executescript(_read_sql("schema.sql"))
        ledger.suppliers.to_sql("suppliers", conn, if_exists="append", index=False)
        ledger.carriers.to_sql("carriers", conn, if_exists="append", index=False)
        ledger.dcs.to_sql("dcs", conn, if_exists="append", index=False)
        ledger.purchase_orders.to_sql("purchase_orders", conn, if_exists="append", index=False)

        attributed = pd.read_sql_query(_read_sql("otif_attribution.sql"), conn, params=params)
        scorecard = pd.read_sql_query(_read_sql("vendor_scorecard_ranks.sql"), conn, params=params)
    finally:
        conn.close()

    total_pos = int(len(attributed))
    misses = attributed.loc[attributed["dock_otif_pass"] == 0]
    total_misses = int(len(misses))
    counts = attributed["root_cause"].value_counts().to_dict()

    sup_only = int(counts.get("supplier_only", 0))
    car_only = int(counts.get("carrier_only", 0))
    dock_only = int(counts.get("dock_backlog_only", 0))
    compound = int(counts.get("compound_multi_cause", 0))
    masked = int(counts.get("masked_supplier_breach", 0))

    non_supplier_misses = car_only + dock_only
    misattribution_pct = (
        round(100.0 * non_supplier_misses / total_misses, 2) if total_misses > 0 else 0.0
    )
    compound_share_pct = round(100.0 * compound / total_misses, 2) if total_misses > 0 else 0.0

    raw_cb_total = round(float(misses["raw_chargeback_usd"].sum()), 2)
    wrongful_cb = round(
        float(
            misses.loc[
                misses["root_cause"].isin(["carrier_only", "dock_backlog_only"]),
                "raw_chargeback_usd",
            ].sum()
        ),
        2,
    )
    sup_only_cb = round(
        float(misses.loc[misses["root_cause"] == "supplier_only", "raw_chargeback_usd"].sum()), 2
    )
    comp_cb = compute_compound_chargeback_usd(attributed, c_policy)
    attributed_cb_total = round(sup_only_cb + comp_cb, 2)

    # Scorecard rank reversals and bottom-quartile probation flips
    scorecard["rank_delta"] = scorecard["raw_rank"] - scorecard["causal_rank"]
    n_sup = len(scorecard)
    probation_cutoff = int(round(n_sup * (1.0 - config.scorecard.probation_quartile)))
    raw_probation = set(scorecard.loc[scorecard["raw_rank"] > probation_cutoff, "supplier_id"])
    causal_probation = set(
        scorecard.loc[scorecard["causal_rank"] > probation_cutoff, "supplier_id"]
    )

    summary = {
        "total_pos": total_pos,
        "raw_dock_otif_pct": round(100.0 * float(attributed["dock_otif_pass"].mean()), 2),
        "total_dock_misses": total_misses,
        "supplier_only_misses": sup_only,
        "carrier_only_misses": car_only,
        "dock_backlog_only_misses": dock_only,
        "compound_multi_cause_misses": compound,
        "masked_supplier_breaches": masked,
        "wrongful_misattribution_pct": misattribution_pct,
        "compound_miss_share_pct": compound_share_pct,
        "raw_chargeback_usd": raw_cb_total,
        "wrongful_chargeback_usd": wrongful_cb,
        "attributed_chargeback_usd": attributed_cb_total,
        "compound_policy": c_policy,
        "suppliers_rank_changed": int((scorecard["rank_delta"] != 0).sum()),
        "max_rank_jump": int(scorecard["rank_delta"].abs().max()) if n_sup > 0 else 0,
        "wrongful_probation_escaped": int(len(raw_probation - causal_probation)),
        "newly_exposed_probation": int(len(causal_probation - raw_probation)),
        "total_suppliers": n_sup,
    }
    return AttributionAuditResult(attributed_pos=attributed, scorecard=scorecard, summary=summary)
