"""Property tests for OTIF SLA and chargeback policy validation."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

import yaml

from otif_attribution_ledger.config import OtifValidationError, load_policy, parse_policy_dict

DEFAULT_POLICY = Path(__file__).resolve().parents[1] / "config" / "default_policy.yaml"


def _valid_raw() -> dict:
    return {
        "seed": 101,
        "network": {
            "num_pos": 1500,
            "num_suppliers": 12,
            "num_carriers": 6,
            "num_dcs": 4,
            "start_date": "2025-01-01",
            "horizon_days": 180,
        },
        "sla": {
            "dispatch_grace_hours": 1.0,
            "carrier_grace_hours": 2.0,
            "dock_grace_hours": 2.0,
            "in_full_min_ratio": 0.98,
        },
        "chargeback": {
            "penalty_rate_pct": 3.0,
            "flat_fee_usd": 150.0,
            "compound_policy": "proportional",
        },
        "scorecard": {
            "probation_quartile": 0.25,
            "misattribution_alert_pct": 15.0,
        },
    }


class TestConfigValidation(unittest.TestCase):
    def test_default_policy_loads_with_50000_pos(self) -> None:
        cfg = load_policy(DEFAULT_POLICY)
        self.assertEqual(cfg.network.num_pos, 50000)
        self.assertEqual(cfg.network.num_suppliers, 24)

    def test_missing_policy_file_raises_validation_error(self) -> None:
        with self.assertRaises(OtifValidationError):
            load_policy("/nonexistent/otif.yaml")

    def test_non_mapping_root_raises_validation_error(self) -> None:
        with self.assertRaises(OtifValidationError):
            parse_policy_dict(["bad"])  # type: ignore[arg-type]

    def test_missing_required_section_raises_validation_error(self) -> None:
        raw = _valid_raw()
        del raw["sla"]
        with self.assertRaises(OtifValidationError):
            parse_policy_dict(raw)

    def test_fewer_than_four_suppliers_is_rejected(self) -> None:
        raw = _valid_raw()
        raw["network"]["num_suppliers"] = 3
        with self.assertRaises(OtifValidationError):
            parse_policy_dict(raw)

    def test_zero_num_pos_is_rejected(self) -> None:
        raw = _valid_raw()
        raw["network"]["num_pos"] = 0
        with self.assertRaises(OtifValidationError):
            parse_policy_dict(raw)

    def test_negative_dispatch_grace_hours_is_rejected(self) -> None:
        raw = _valid_raw()
        raw["sla"]["dispatch_grace_hours"] = -1.0
        with self.assertRaises(OtifValidationError):
            parse_policy_dict(raw)

    def test_negative_carrier_grace_hours_is_rejected(self) -> None:
        raw = _valid_raw()
        raw["sla"]["carrier_grace_hours"] = -0.5
        with self.assertRaises(OtifValidationError):
            parse_policy_dict(raw)

    def test_negative_dock_grace_hours_is_rejected(self) -> None:
        raw = _valid_raw()
        raw["sla"]["dock_grace_hours"] = -0.1
        with self.assertRaises(OtifValidationError):
            parse_policy_dict(raw)

    def test_in_full_ratio_outside_valid_range_is_rejected(self) -> None:
        raw = _valid_raw()
        raw["sla"]["in_full_min_ratio"] = 1.05
        with self.assertRaises(OtifValidationError):
            parse_policy_dict(raw)

    def test_unknown_compound_policy_is_rejected(self) -> None:
        raw = _valid_raw()
        raw["chargeback"]["compound_policy"] = "random_coin_flip"
        with self.assertRaises(OtifValidationError):
            parse_policy_dict(raw)

    def test_negative_penalty_rate_is_rejected(self) -> None:
        raw = _valid_raw()
        raw["chargeback"]["penalty_rate_pct"] = -2.0
        with self.assertRaises(OtifValidationError):
            parse_policy_dict(raw)

    def test_negative_flat_fee_is_rejected(self) -> None:
        raw = _valid_raw()
        raw["chargeback"]["flat_fee_usd"] = -10.0
        with self.assertRaises(OtifValidationError):
            parse_policy_dict(raw)

    def test_probation_quartile_out_of_bounds_is_rejected(self) -> None:
        raw = _valid_raw()
        raw["scorecard"]["probation_quartile"] = 0.6
        with self.assertRaises(OtifValidationError):
            parse_policy_dict(raw)

    def test_alert_threshold_above_100_is_rejected(self) -> None:
        raw = _valid_raw()
        raw["scorecard"]["misattribution_alert_pct"] = 120.0
        with self.assertRaises(OtifValidationError):
            parse_policy_dict(raw)

    def test_all_three_compound_policies_parse_cleanly(self) -> None:
        for pol in ("strict_supplier", "proportional", "exclude"):
            raw = _valid_raw()
            raw["chargeback"]["compound_policy"] = pol
            cfg = parse_policy_dict(raw)
            self.assertEqual(cfg.chargeback.compound_policy, pol)

    def test_load_policy_from_temp_yaml_succeeds(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "p.yaml"
            p.write_text(yaml.safe_dump(_valid_raw()), encoding="utf-8")
            cfg = load_policy(p)
            self.assertEqual(cfg.seed, 101)


if __name__ == "__main__":
    unittest.main()
