# Changelog

All notable engineering milestones, measured benchmarks, and bugs caught
during the build of `otif-attribution-ledger`.

## [1.0.0] - 2026-12-01
### Added
- Committed SVG hero banner (`docs/banner.svg`), light-background architecture
  diagram (`docs/architecture.svg`), 1280x640 social preview
  (`assets/social-preview.png`), OTIF attribution overview chart, terminal
  replay GIF/MP4 (`docs/video/demo.gif`, `docs/video/demo.mp4`), and zero-CDN
  interactive GitHub Pages explorer (`docs/index.html`).
- Three Architectural Decision Records (`docs/adr/ADR-001` through `ADR-003`).

### Verified
- Full offline verification (`make verify`) passing with 72 tests, 98.65% line
  coverage, and 14/14 anchored README metrics verified against `docs/metrics.json`.

## [0.3.0] - 2026-12-01
### Added
- README-strict receipts verification (`tools/collect_metrics.py`,
  `tools/check_numbers.py`, `tools/check_repo_hygiene.py`) and multi-Python CI
  workflow (`.github/workflows/ci.yml`).

## [0.2.0] - 2026-12-01
### Added
- 72 property tests achieving 98.65% line coverage.
- Three deterministic experiments on 50,000 purchase orders revealing 54.12%
  wrongful supplier blame ($2,949,354.42), 12.38% ambiguous compound misses
  ($663,865.58 disputed band), 1,811 masked supplier breaches, and 24/24
  vendor scorecard rank shifts (5 of 6 probation suppliers escaping).

## [0.1.0] - 2026-12-01
### Added
- Initial scaffold, `config/default_policy.yaml`, PostgreSQL/SQLite3 ANSI SQL
  attribution and `DENSE_RANK()` ranking queries, 50,000-PO multi-hop ledger,
  and diagnostic CLI.

### Fixed
- **Zero-delay In-Full compound division warning:** On-time POs suffering both
  supplier short-ship and carrier transit damage had `tot_h = 0.0`, triggering
  a `RuntimeWarning: invalid value encountered in divide` in proportional
  compound allocation. Replaced with `np.divide(..., where=tot_h > 0.0)` and
  an explicit 50/50 split for on-time In-Full compound misses, pinned by
  `test_zero_delay_in_full_compound_miss_never_triggers_divide_by_zero_warning`.
