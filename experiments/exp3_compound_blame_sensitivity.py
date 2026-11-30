"""Experiment 3: Sensitivity of attributed chargebacks to compound-blame policies."""

from __future__ import annotations

import json
from pathlib import Path

from otif_attribution_ledger.cli import run_audit

REPO_ROOT = Path(__file__).resolve().parents[1]
OUT_PATH = REPO_ROOT / "docs" / "experiments" / "exp3_compound_blame_sensitivity.json"


def run_experiment(policy_path: Path | None = None) -> dict[str, object]:
    policy = policy_path or (REPO_ROOT / "config" / "default_policy.yaml")
    rows: list[dict[str, object]] = []
    for cpol in ("exclude", "proportional", "strict_supplier"):
        res, _ = run_audit(policy, carrier_disruption_scale=1.0, compound_policy=cpol)
        rows.append(
            {
                "compound_policy": cpol,
                "raw_chargeback_usd": res.summary["raw_chargeback_usd"],
                "attributed_chargeback_usd": res.summary["attributed_chargeback_usd"],
                "chargeback_reduction_usd": round(
                    float(res.summary["raw_chargeback_usd"])
                    - float(res.summary["attributed_chargeback_usd"]),
                    2,
                ),
            }
        )

    ex_cb = float(rows[0]["attributed_chargeback_usd"])
    st_cb = float(rows[2]["attributed_chargeback_usd"])
    payload = {
        "experiment": "exp3_compound_blame_sensitivity",
        "compound_disputed_band_usd": round(st_cb - ex_cb, 2),
        "policies": rows,
    }
    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    OUT_PATH.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    return payload


if __name__ == "__main__":
    print(json.dumps(run_experiment(), indent=2))
