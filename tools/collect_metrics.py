"""Collect test, coverage, and OTIF experiment metrics into docs/metrics.json."""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
EXP_DIR = REPO_ROOT / "docs" / "experiments"
OUT_PATH = REPO_ROOT / "docs" / "metrics.json"


def _read_junit(path: Path) -> int:
    root = ET.parse(path).getroot()
    if root.tag == "testsuite":
        return int(root.attrib["tests"])
    return sum(int(ts.attrib.get("tests", 0)) for ts in root.findall("testsuite"))


def _read_cov(path: Path) -> float:
    data = json.loads(path.read_text(encoding="utf-8"))
    return round(float(data["totals"]["percent_covered"]), 2)


def _load(name: str) -> dict:
    return json.loads((EXP_DIR / name).read_text(encoding="utf-8"))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Collect metrics into docs/metrics.json")
    parser.add_argument("--skip-tests", action="store_true")
    parser.add_argument("--run-experiments", action="store_true")
    args = parser.parse_args(argv)

    if not args.skip_tests:
        subprocess.run([sys.executable, str(REPO_ROOT / "tools" / "run_tests.py")], check=True)

    req = [
        "exp1_misattribution_audit.json",
        "exp2_scorecard_rank_reversals.json",
        "exp3_compound_blame_sensitivity.json",
    ]
    if args.run_experiments or any(not (EXP_DIR / f).exists() for f in req):
        subprocess.run([sys.executable, str(REPO_ROOT / "experiments" / "run_all.py")], check=True)

    tests_total = _read_junit(REPO_ROOT / "junit.xml")
    coverage_pct = _read_cov(REPO_ROOT / "coverage.json")

    e1 = _load("exp1_misattribution_audit.json")
    e2 = _load("exp2_scorecard_rank_reversals.json")
    e3 = _load("exp3_compound_blame_sensitivity.json")

    cursed = next(r for r in e2["by_profile"] if r["profile"] == "reliable_carrier_cursed")
    sloppy = next(r for r in e2["by_profile"] if r["profile"] == "sloppy_masked_fast_lane")

    metrics = {
        "tests_total": tests_total,
        "coverage_line_pct": coverage_pct,
        "total_pos": e1["total_pos"],
        "raw_dock_otif_pct": e1["raw_dock_otif_pct"],
        "total_dock_misses": e1["total_dock_misses"],
        "supplier_only_misses": e1["supplier_only_misses"],
        "carrier_only_misses": e1["carrier_only_misses"],
        "dock_backlog_only_misses": e1["dock_backlog_only_misses"],
        "compound_multi_cause_misses": e1["compound_multi_cause_misses"],
        "masked_supplier_breaches": e1["masked_supplier_breaches"],
        "wrongful_misattribution_pct": e1["wrongful_misattribution_pct"],
        "compound_miss_share_pct": e1["compound_miss_share_pct"],
        "raw_chargeback_usd": e1["raw_chargeback_usd"],
        "wrongful_chargeback_usd": e1["wrongful_chargeback_usd"],
        "attributed_chargeback_usd": e1["attributed_chargeback_usd"],
        "suppliers_rank_changed": e1["suppliers_rank_changed"],
        "total_suppliers": e1["total_suppliers"],
        "max_rank_jump": e1["max_rank_jump"],
        "wrongful_probation_escaped": e1["wrongful_probation_escaped"],
        "compound_disputed_band_usd": e3["compound_disputed_band_usd"],
        "cursed_raw_otif_pct": cursed["avg_raw_otif_pct"],
        "cursed_causal_otif_pct": cursed["avg_causal_otif_pct"],
        "sloppy_masked_breaches": sloppy["total_masked_breaches"],
    }

    anchors = {
        "tests_total": ["{} tests", "{} property tests"],
        "coverage_line_pct": ["{}% line coverage", "{}% coverage"],
        "total_pos": ["{:,} purchase orders", "{:,}-PO"],
        "total_dock_misses": ["{:,} Dock OTIF misses", "{:,} misses"],
        "wrongful_misattribution_pct": ["{}% of all", "{}% wrongful"],
        "compound_miss_share_pct": ["{}% of misses", "{}% compound"],
        "compound_multi_cause_misses": ["{:,} POs"],
        "masked_supplier_breaches": ["{:,} supplier dispatch breaches", "{:,} masked"],
        "wrongful_chargeback_usd": ["${:,.2f} in wrongful", "${:,.2f}"],
        "compound_disputed_band_usd": ["${:,.2f} disputed", "${:,.2f}"],
        "suppliers_rank_changed": ["{} of 24 suppliers", "{}/24"],
        "max_rank_jump": ["{} spots"],
        "wrongful_probation_escaped": ["{} of 6 bottom-quartile", "{} escaped"],
        "cursed_causal_otif_pct": ["{}% causal"],
    }

    checked_docs = [
        "README.md",
        "CHANGELOG.md",
        "docs/adr/ADR-001-multi-hop-sla-attribution-and-compound-misses.md",
        "docs/adr/ADR-002-ansi-sql-window-ranking-and-offline-ledger.md",
        "docs/adr/ADR-003-measurement-boundaries-and-missing-edi-timestamps.md",
    ]

    payload = {
        "metrics": metrics,
        "anchors": anchors,
        "checked_documents": checked_docs,
        "note": "Every value is produced by running the test suite and deterministic experiments.",
    }
    OUT_PATH.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    print(f"[collect_metrics] Wrote {len(metrics)} verified metrics to {OUT_PATH.name}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
