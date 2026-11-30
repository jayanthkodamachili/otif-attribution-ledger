"""Experiment 1: Causal misattribution and wrongful chargeback audit on 50,000 POs."""

from __future__ import annotations

import json
from pathlib import Path

from otif_attribution_ledger.cli import run_audit

REPO_ROOT = Path(__file__).resolve().parents[1]
OUT_PATH = REPO_ROOT / "docs" / "experiments" / "exp1_misattribution_audit.json"


def run_experiment(policy_path: Path | None = None) -> dict[str, object]:
    policy = policy_path or (REPO_ROOT / "config" / "default_policy.yaml")
    res, _ = run_audit(policy, carrier_disruption_scale=1.0)
    payload = {
        "experiment": "exp1_misattribution_audit",
        **res.summary,
    }
    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    OUT_PATH.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    return payload


if __name__ == "__main__":
    print(json.dumps(run_experiment(), indent=2))
