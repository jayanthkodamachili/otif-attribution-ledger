"""Command-line diagnostic interface for otif-attribution-ledger.

Exists to print a scannable OTIF misattribution and chargeback table offline
and return exit code 2 whenever wrongful carrier/dock blame exceeds the policy
alert threshold (separating a scorecard alert from a runtime failure).
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from otif_attribution_ledger.config import OtifValidationError, load_policy
from otif_attribution_ledger.ledger import generate_po_ledger
from otif_attribution_ledger.sql_engine import AttributionAuditResult, run_sql_attribution_audit

EXIT_CLEAN = 0
EXIT_RUNTIME_ERROR = 1
EXIT_MISATTRIBUTION_ALERT = 2


def run_audit(
    policy_path: str | Path,
    carrier_disruption_scale: float = 1.0,
    compound_policy: str | None = None,
) -> tuple[AttributionAuditResult, float]:
    cfg = load_policy(policy_path)
    ledger = generate_po_ledger(cfg, carrier_disruption_scale=carrier_disruption_scale)
    res = run_sql_attribution_audit(ledger, cfg, compound_policy_override=compound_policy)
    return res, cfg.scorecard.misattribution_alert_pct


def format_table(res: AttributionAuditResult, alert_pct: float) -> str:
    s = res.summary
    verdict = (
        "MISATTRIBUTION_ALERT"
        if float(s["wrongful_misattribution_pct"]) > alert_pct
        else "CLEAN"
    )
    lines = [
        "=== OTIF Causal Attribution Audit ===",
        (
            f"POs: {s['total_pos']:,} | Raw Dock OTIF: {s['raw_dock_otif_pct']:.2f}% | "
            f"Total Misses: {s['total_dock_misses']:,} | Policy: {s['compound_policy']}"
        ),
        "",
        f"{'Root-Cause Category':<30} {'PO Count':>12} {'Share of Misses':>18}",
        "-" * 64,
        (
            f"{'Supplier Only':<30} {s['supplier_only_misses']:>12,} "
            f"{100.0 * s['supplier_only_misses'] / max(1, s['total_dock_misses']):>17.2f}%"
        ),
        (
            f"{'Carrier Only (wrongful blame)':<30} {s['carrier_only_misses']:>12,} "
            f"{100.0 * s['carrier_only_misses'] / max(1, s['total_dock_misses']):>17.2f}%"
        ),
        (
            f"{'DC Dock Backlog (wrongful)':<30} {s['dock_backlog_only_misses']:>12,} "
            f"{100.0 * s['dock_backlog_only_misses'] / max(1, s['total_dock_misses']):>17.2f}%"
        ),
        (
            f"{'Compound Multi-Cause (ambig.)':<30} {s['compound_multi_cause_misses']:>12,} "
            f"{s['compound_miss_share_pct']:>17.2f}%"
        ),
        "-" * 64,
        f"Masked Supplier Breaches (passed Dock OTIF): {s['masked_supplier_breaches']:,}",
        f"Wrongful Supplier Chargebacks ($):           ${s['wrongful_chargeback_usd']:,.2f}",
        (
            f"Vendor Rank Changes:                         "
            f"{s['suppliers_rank_changed']}/{s['total_suppliers']} "
            f"(max shift: {s['max_rank_jump']} spots)"
        ),
        (
            f"Bottom-Quartile Probation Reversals:         "
            f"{s['wrongful_probation_escaped']} escaped, "
            f"{s['newly_exposed_probation']} newly exposed"
        ),
        (
            f"Verdict: {verdict} (Wrongful Blame: "
            f"{s['wrongful_misattribution_pct']:.2f}% vs. {alert_pct:.1f}% limit)"
        ),
    ]
    return "\n".join(lines)


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="otif-audit",
        description="Audit OTIF misses across supplier, carrier, and DC receiving hops.",
    )
    sub = p.add_subparsers(dest="command", required=True)
    aud = sub.add_parser("audit", help="Run causal OTIF attribution audit")
    aud.add_argument("--policy", default="config/default_policy.yaml", help="YAML policy path")
    aud.add_argument("--carrier-scale", type=float, default=1.0, help="Carrier/DC disruption scale")
    aud.add_argument("--compound-policy", default=None, help="Override compound blame policy")
    aud.add_argument("--json", action="store_true", help="Emit JSON summary")
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        if args.command == "audit":
            res, alert_pct = run_audit(
                args.policy,
                carrier_disruption_scale=args.carrier_scale,
                compound_policy=args.compound_policy,
            )
            if args.json:
                print(json.dumps(res.summary, indent=2))
            else:
                print(format_table(res, alert_pct))
            return (
                EXIT_MISATTRIBUTION_ALERT
                if float(res.summary["wrongful_misattribution_pct"]) > alert_pct
                else EXIT_CLEAN
            )
    except OtifValidationError as exc:
        print(f"Validation error: {exc}", file=sys.stderr)
        return EXIT_RUNTIME_ERROR
    except Exception as exc:  # pragma: no cover
        print(f"Unexpected error: {exc}", file=sys.stderr)
        return EXIT_RUNTIME_ERROR
    return EXIT_RUNTIME_ERROR


if __name__ == "__main__":
    raise SystemExit(main())
