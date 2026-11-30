"""Run all three OTIF attribution experiments and print a compact summary."""

from __future__ import annotations

import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "src"))
sys.path.insert(0, str(REPO_ROOT))

from experiments import (  # noqa: E402
    exp1_misattribution_audit,
    exp2_scorecard_rank_reversals,
    exp3_compound_blame_sensitivity,
)


def main() -> int:
    e1 = exp1_misattribution_audit.run_experiment()
    e2 = exp2_scorecard_rank_reversals.run_experiment()
    e3 = exp3_compound_blame_sensitivity.run_experiment()
    print(
        f"Exp1: Wrongful Blame={e1['wrongful_misattribution_pct']}% | "
        f"Wrongful Chargebacks=${e1['wrongful_chargeback_usd']:,.2f} | "
        f"Compound={e1['compound_miss_share_pct']}%"
    )
    print(
        f"Exp2: Rank Changes={e2['suppliers_rank_changed']}/{e2['total_suppliers']} | "
        f"Probation Reversals={e2['wrongful_probation_escaped']} escaped"
    )
    print(f"Exp3: Compound Disputed Band=${e3['compound_disputed_band_usd']:,.2f}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
