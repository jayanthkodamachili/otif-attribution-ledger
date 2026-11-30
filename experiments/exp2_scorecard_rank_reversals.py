"""Experiment 2: Vendor scorecard rank reversals and bottom-quartile probation flips."""

from __future__ import annotations

import json
from pathlib import Path

from otif_attribution_ledger.cli import run_audit

REPO_ROOT = Path(__file__).resolve().parents[1]
OUT_PATH = REPO_ROOT / "docs" / "experiments" / "exp2_scorecard_rank_reversals.json"


def run_experiment(policy_path: Path | None = None) -> dict[str, object]:
    policy = policy_path or (REPO_ROOT / "config" / "default_policy.yaml")
    res, _ = run_audit(policy, carrier_disruption_scale=1.0)
    sc = res.scorecard.copy()

    by_profile: list[dict[str, object]] = []
    for prof, grp in sc.groupby("profile", sort=True):
        by_profile.append(
            {
                "profile": str(prof),
                "suppliers": int(len(grp)),
                "avg_raw_otif_pct": round(float(grp["raw_dock_otif_pct"].mean()), 2),
                "avg_causal_otif_pct": round(float(grp["causal_supplier_otif_pct"].mean()), 2),
                "avg_rank_shift": round(float(grp["rank_delta"].mean()), 2),
                "total_wrongful_chargeback_usd": round(
                    float(grp["wrongful_chargeback_usd"].sum()), 2
                ),
                "total_masked_breaches": int(grp["masked_breaches"].sum()),
            }
        )

    payload = {
        "experiment": "exp2_scorecard_rank_reversals",
        "total_suppliers": res.summary["total_suppliers"],
        "suppliers_rank_changed": res.summary["suppliers_rank_changed"],
        "max_rank_jump": res.summary["max_rank_jump"],
        "wrongful_probation_escaped": res.summary["wrongful_probation_escaped"],
        "newly_exposed_probation": res.summary["newly_exposed_probation"],
        "by_profile": by_profile,
        "scorecard": sc.to_dict(orient="records"),
    }
    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    OUT_PATH.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    return payload


if __name__ == "__main__":
    out = run_experiment()
    print(json.dumps({k: v for k, v in out.items() if k != "scorecard"}, indent=2))
