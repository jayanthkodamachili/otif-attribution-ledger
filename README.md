<p align="center">
  <img src="docs/banner.svg" alt="otif-attribution-ledger banner" width="100%">
</p>

<p align="center">
  <a href="https://github.com/jayanthkodamachili/otif-attribution-ledger/actions/workflows/ci.yml"><img src="https://github.com/jayanthkodamachili/otif-attribution-ledger/actions/workflows/ci.yml/badge.svg" alt="CI"></a>
  <a href="https://jayanthkodamachili.github.io/otif-attribution-ledger/"><img src="https://img.shields.io/badge/Interactive_Explorer-GitHub_Pages-1f6feb" alt="Interactive Explorer"></a>
  <img src="https://img.shields.io/badge/python-3.11%2B-38bdf8" alt="Python 3.11+">
  <img src="https://img.shields.io/badge/tests-72%20passed-34d399" alt="Tests">
  <img src="https://img.shields.io/badge/coverage-98.65%25-34d399" alt="Coverage">
  <img src="https://img.shields.io/badge/license-MIT-94a3b8" alt="License: MIT">
</p>

<p align="center">
  <strong>Separating supplier late-dispatch failures from carrier dwell and DC receiving backlogs across 50,000 purchase orders with PostgreSQL-compatible ANSI SQL.</strong>
</p>

<p align="center">
  <a href="https://jayanthkodamachili.github.io/otif-attribution-ledger/">Interactive GitHub Pages Explorer</a> &middot;
  <a href="docs/adr/">Architecture ADRs</a> &middot;
  <a href="docs/metrics.json">Experiment Receipts</a>
</p>

## The Impossibility

**An On-Time In-Full (OTIF) pass/fail flag at the receiving dock is symmetric across upstream causes, so it cannot separate a supplier late-dispatch failure from a carrier transit delay or a warehouse receiving backlog.**

Three questions this repository answers that a composite dock OTIF scorecard cannot:

1. Across 50,000 purchase orders, what share of supplier-blamed OTIF chargebacks actually originated solely in freight carrier dwell or DC receiving backlogs?
2. Which "bottom-quartile probation" suppliers jump to top performers once carrier/DC delays are stripped out, and which "safe" suppliers are hiding behind express lanes?
3. What share of OTIF misses involve simultaneous multi-hop failures where no SQL query can assign blame without a negotiated commercial contract rule?

## The Uncomfortable Numbers

- **12.38% of misses (1,378 POs) are unresolvable compound multi-cause failures**, creating a **$663,865.58 disputed chargeback band** between `exclude` and `strict_supplier` policies that data engineering alone cannot settle.
- **1,811 supplier dispatch breaches passed Dock OTIF** because fast express carriers absorbed the delay, inflating sloppy suppliers' raw scorecards.
- **54.12% of all 11,131 Dock OTIF misses were wrongfully blamed on suppliers** (3,588 carrier-only + 2,436 DC-backlog-only), totaling **$2,949,354.42 in wrongful chargebacks**.
- **24 of 24 suppliers changed scorecard rank** (up to **21 spots**), and **5 of 6 bottom-quartile probation suppliers escaped probation** once causal SQL attribution was applied.

Every figure in this document is backed by **72 tests**, **98.65% line coverage**, and deterministic offline experiments verified directly against `README.md` by `make verify` in CI.

## Quickstart

Prerequisites: Python 3.11+ (`numpy`, `pandas`, `PyYAML`; zero database server or network required).

```bash
git clone https://github.com/jayanthkodamachili/otif-attribution-ledger.git
cd otif-attribution-ledger
python3 -m pip install -e .

# Run the 50,000-PO causal OTIF audit offline (returns exit code 2 when wrongful blame > 15%)
PYTHONPATH=src python3 -m otif_attribution_ledger.cli audit --policy config/default_policy.yaml

# Run full offline verification (hygiene + lint + 72 tests + receipts check)
make verify
```

## 1. Causal Partition of 11,131 Dock OTIF Misses

Executing `sql/otif_attribution.sql` across 50,000 purchase orders (24 suppliers, 8 carriers, 6 DCs; 77.74% raw Dock OTIF) partitions every miss into four mutually exclusive root-cause states.

| Root-Cause Category | PO Count | Share of Misses | Attribution Status |
| :--- | ---: | ---: | :--- |
| `supplier_only` | 3,729 | 33.50% | Legitimate supplier breach |
| `carrier_only` | 3,588 | 32.23% | Wrongfully billed to supplier |
| `dock_backlog_only` | 2,436 | 21.88% | Wrongfully billed to supplier |
| `compound_multi_cause` | 1,378 | 12.38% | Ambiguous: requires contract policy |
| **Total Dock OTIF Misses** | **11,131** | **100.00%** | **$2,949,354.42 wrongful chargebacks** |

In addition, 1,811 supplier dispatch breaches passed Dock OTIF (`masked_supplier_breach`) because express carriers delivered early enough to absorb supplier lateness. See [ADR-001](docs/adr/ADR-001-multi-hop-sla-attribution-and-compound-misses.md).

## 2. Vendor Scorecard Rank Reversals (`DENSE_RANK()`)

`sql/vendor_scorecard_ranks.sql` ranks all 24 suppliers under Raw Dock OTIF vs. Causally Attributed Supplier OTIF.

| Supplier Profile | Suppliers | Avg Raw OTIF | Avg Causal OTIF | Avg Rank Shift | Wrongful Chargebacks ($) | Masked Breaches |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: |
| `reliable_carrier_cursed` | 5 | 65.17% | 96.29% causal | +18.2 | $1,621,513.94 | 43 |
| `sloppy_masked_fast_lane` | 5 | 84.21% | 81.32% causal | -10.0 | $214,984.33 | 737 |
| `chronic_underperformer` | 4 | 67.77% | 69.06% causal | -5.0 | $359,505.55 | 619 |
| `reliable_clean_lane` | 5 | 89.05% | 95.60% causal | -4.2 | $407,512.62 | 138 |
| `average_core` | 5 | 80.76% | 89.65% causal | 0.0 | $588,183.76 | 274 |

Reliable vendors routed onto congested carriers jump from 65.17% raw Dock OTIF to 96.29% causal supplier OTIF (+18.2 ranks on average), while sloppy vendors on express lanes drop -10.0 ranks once their 737 masked dispatch breaches are exposed.

## 3. Compound-Blame Policy Sensitivity ($663,865.58 Disputed Band)

| Compound Policy | Raw Chargeback ($) | Attributed Chargeback ($) | Supplier Relief ($) |
| :--- | ---: | ---: | ---: |
| `exclude` (0% supplier share) | $5,439,823.21 | $1,826,603.21 | $3,613,220.00 |
| `proportional` (by positive delay hours) | $5,439,823.21 | $1,966,119.83 | $3,473,703.38 |
| `strict_supplier` (100% supplier share) | $5,439,823.21 | $2,490,468.79 | $2,949,354.42 |

## Bugs the Measurement Found

1. **Zero-delay In-Full compound divide-by-zero (`RuntimeWarning`):** On the first 50,000-PO run, `proportional` allocation emitted `invalid value encountered in divide`. Root cause: POs that arrived *on time* (`total_delay <= 0`) but suffered *both* supplier short-ship and carrier transit damage were classified as `compound_multi_cause` with `tot_h = 0.0`. Fixed with `np.divide(..., where=tot_h > 0.0)` and an explicit 50/50 split for on-time In-Full compound misses; pinned by `test_zero_delay_in_full_compound_miss_never_triggers_divide_by_zero_warning`.

## Architecture

<img src="docs/architecture.svg" alt="otif-attribution-ledger architecture diagram" width="100%" />

```mermaid-source
flowchart LR
    A[50,000-PO Network\n24 Suppliers, 8 Carriers, 6 DCs] --> B[Causal SQL Attribution\nsql/otif_attribution.sql]
    B --> C[Scorecard Window SQL\nsql/vendor_scorecard_ranks.sql]
    C --> D[Compound-Blame Policy\nexclude / proportional / strict]
    D --> E[Receipts & CI Gate\nREADME-strict Verification]
```

## Evidence

### Root-Cause Partition and Profile OTIF Shift Chart

Generated directly from `docs/metrics.json` and `docs/experiments/*.json` by `tools/render_diagrams.py`:

<img src="docs/screenshots/otif_overview.png" alt="OTIF root-cause partition and raw vs causal OTIF by profile" width="100%" />

### Terminal Replay

Captured from live CLI stdout by `tools/record_demo.py` (see [docs/video/manifest.json](docs/video/manifest.json) and [docs/video/demo.mp4](docs/video/demo.mp4)):

<img src="docs/video/demo.gif" alt="CLI terminal replay showing exit code 2 alert and exit code 0 clean regime" width="100%" />

## What This Cannot Measure

Per [ADR-003](docs/adr/ADR-003-measurement-boundaries-and-missing-edi-timestamps.md), this offline ledger cannot observe missing/spoofed EDI 214 carrier arrival scans, dock appointment missed-slot cascading delays, or contractual weather force-majeure exclusions.

## Layout, Exit Codes, and Reproduction

- `0` (`EXIT_CLEAN`): Wrongful carrier/dock blame is within the configured `misattribution_alert_pct` threshold.
- `2` (`EXIT_MISATTRIBUTION_ALERT`): Wrongful supplier-blamed OTIF misses exceed the policy threshold (default 15.0%).
- `1` (`EXIT_RUNTIME_ERROR`): Invalid policy configuration or schema constraint failure.

Run `make verify` to execute `hygiene`, `lint`, `test` (72 tests, 98.65% line coverage), and `receipts` (matching short anchor phrases directly against `README.md`).

## Tech Stack and ADRs

| Technology | Role | Why Chosen Here |
| :--- | :--- | :--- |
| **PostgreSQL-compatible ANSI SQL + SQLite3** | `sql/schema.sql`, `sql/otif_attribution.sql`, `sql/vendor_scorecard_ranks.sql` | Executes `DENSE_RANK()` window ranking and foreign-key checks offline with zero DB setup |
| **Python 3.11 + NumPy + Pandas** | Vectorized 50k-PO generator, compound policy engine, CLI | Reproduces 50,000 multi-hop POs and audits deterministically in under 2 seconds |
| **PyYAML + Docker + Bash + Makefile** | `config/default_policy.yaml`, `Dockerfile`, `scripts/run_otif_audit.sh` | Externalizes SLA grace windows and chargeback policies for reproducible runs |
| **GitHub Actions + GitHub Pages** | Multi-Python CI matrix and zero-CDN `docs/index.html` explorer | Re-verifies every figure on push and provides a filterable vendor rank-reversal table |

- [ADR-001: Multi-Hop SLA Attribution and Compound-Blame Allocation](docs/adr/ADR-001-multi-hop-sla-attribution-and-compound-misses.md)
- [ADR-002: ANSI SQL Window Ranking and Zero-Setup SQLite3 Execution](docs/adr/ADR-002-ansi-sql-window-ranking-and-offline-ledger.md)
- [ADR-003: Measurement Boundaries and Missing EDI Timestamp Telemetry](docs/adr/ADR-003-measurement-boundaries-and-missing-edi-timestamps.md)

## The Pivot and Future Work

**Intentionally out of scope (The Pivot):** Automated EDI 214 missing-scan imputation and weather force-majeure carve-outs are excluded from v1. Trigger condition: live TMS EDI 214 feeds showing > 5% missing gate-in timestamps.

Next steps for v2:
- **Appointment-slot cascade detection:** Flag when a minor carrier arrival slip (< 2 hours) causes a 24-hour dock reschedule so DC blame is not overstated.
- **First metric to watch:** Monthly ratio of disputed supplier chargebacks overturned to total billed chargebacks; if reversals exceed 15%, pause automated dock-OTIF deductions until EDI hop coverage is audited.
