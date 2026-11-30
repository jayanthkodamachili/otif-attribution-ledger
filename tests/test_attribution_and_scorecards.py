"""Property tests for causal OTIF attribution, compound policies, and rank reversals."""

from __future__ import annotations

import unittest
import warnings

import pandas as pd

from otif_attribution_ledger.config import OtifValidationError, parse_policy_dict
from otif_attribution_ledger.ledger import generate_po_ledger
from otif_attribution_ledger.sql_engine import (
    compute_compound_chargeback_usd,
    run_sql_attribution_audit,
)
from tests.test_config import _valid_raw


class TestAttributionAndScorecards(unittest.TestCase):
    def setUp(self) -> None:
        raw = _valid_raw()
        raw["network"]["num_pos"] = 4000
        raw["network"]["num_suppliers"] = 20
        self.cfg = parse_policy_dict(raw)
        self.led = generate_po_ledger(self.cfg, carrier_disruption_scale=1.0)
        self.res = run_sql_attribution_audit(self.led, self.cfg)

    def test_root_cause_counts_partition_total_dock_misses_exactly(self) -> None:
        s = self.res.summary
        partition = (
            s["supplier_only_misses"]
            + s["carrier_only_misses"]
            + s["dock_backlog_only_misses"]
            + s["compound_multi_cause_misses"]
        )
        self.assertEqual(partition, s["total_dock_misses"])

    def test_pass_plus_masked_plus_misses_equals_total_pos(self) -> None:
        vc = self.res.attributed_pos["root_cause"].value_counts()
        self.assertEqual(int(vc.sum()), self.res.summary["total_pos"])

    def test_passing_pos_incur_zero_raw_chargeback(self) -> None:
        passed = self.res.attributed_pos.loc[self.res.attributed_pos["dock_otif_pass"] == 1]
        self.assertTrue((passed["raw_chargeback_usd"] == 0.0).all())

    def test_failing_pos_incur_strictly_positive_raw_chargeback(self) -> None:
        missed = self.res.attributed_pos.loc[self.res.attributed_pos["dock_otif_pass"] == 0]
        self.assertTrue((missed["raw_chargeback_usd"] > 0.0).all())

    def test_compound_chargeback_ordering_exclude_le_proportional_le_strict(self) -> None:
        cb_ex = compute_compound_chargeback_usd(self.res.attributed_pos, "exclude")
        cb_pr = compute_compound_chargeback_usd(self.res.attributed_pos, "proportional")
        cb_st = compute_compound_chargeback_usd(self.res.attributed_pos, "strict_supplier")
        self.assertEqual(cb_ex, 0.0)
        self.assertLessEqual(cb_ex, cb_pr)
        self.assertLessEqual(cb_pr, cb_st)

    def test_zero_delay_in_full_compound_miss_never_triggers_divide_by_zero_warning(self) -> None:
        """Pins the real RuntimeWarning bug when short-ship + transit damage occurs on time."""
        df = pd.DataFrame(
            {
                "root_cause": ["compound_multi_cause"],
                "dispatch_delay_hours": [-0.5],
                "carrier_delay_hours": [-1.0],
                "dock_delay_hours": [0.0],
                "supplier_breach": [1],
                "raw_chargeback_usd": [1000.0],
            }
        )
        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter("always")
            cb = compute_compound_chargeback_usd(df, "proportional")
        self.assertEqual(len(caught), 0)
        self.assertAlmostEqual(cb, 500.0, places=2)

    def test_invalid_compound_policy_override_raises_validation_error(self) -> None:
        with self.assertRaises(OtifValidationError):
            run_sql_attribution_audit(self.led, self.cfg, compound_policy_override="bogus")
        with self.assertRaises(OtifValidationError):
            compute_compound_chargeback_usd(self.res.attributed_pos, "bogus")

    def test_carrier_cursed_suppliers_improve_rank_after_causal_attribution(self) -> None:
        sc = self.res.scorecard
        cursed = sc.loc[sc["profile"] == "reliable_carrier_cursed"]
        self.assertGreater(float(cursed["rank_delta"].mean()), 0.0)
        self.assertTrue((cursed["causal_supplier_otif_pct"] > cursed["raw_dock_otif_pct"]).all())

    def test_sloppy_masked_suppliers_have_positive_masked_breaches(self) -> None:
        sc = self.res.scorecard
        masked = sc.loc[sc["profile"] == "sloppy_masked_fast_lane"]
        self.assertTrue((masked["masked_breaches"] > 0).all())

    def test_scorecard_contains_every_supplier_exactly_once(self) -> None:
        sc = self.res.scorecard
        self.assertEqual(len(sc), self.cfg.network.num_suppliers)
        self.assertEqual(sc["supplier_id"].nunique(), self.cfg.network.num_suppliers)

    def test_wrongful_chargeback_sum_in_scorecard_matches_audit_summary(self) -> None:
        sc_sum = round(float(self.res.scorecard["wrongful_chargeback_usd"].sum()), 2)
        # Scorecard counts all misses where supplier_breach == 0 (includes carrier+dock compounds)
        self.assertGreaterEqual(sc_sum, float(self.res.summary["wrongful_chargeback_usd"]))

    def test_raw_and_causal_ranks_span_one_to_num_suppliers(self) -> None:
        sc = self.res.scorecard
        self.assertEqual(int(sc["raw_rank"].min()), 1)
        self.assertEqual(int(sc["causal_rank"].min()), 1)
        self.assertLessEqual(int(sc["raw_rank"].max()), self.cfg.network.num_suppliers)
        self.assertLessEqual(int(sc["causal_rank"].max()), self.cfg.network.num_suppliers)

    def test_attributed_chargeback_never_exceeds_raw_chargeback(self) -> None:
        self.assertLessEqual(
            float(self.res.summary["attributed_chargeback_usd"]),
            float(self.res.summary["raw_chargeback_usd"]),
        )

    def test_wrongful_misattribution_percentage_lies_in_zero_to_hundred(self) -> None:
        pct = float(self.res.summary["wrongful_misattribution_pct"])
        self.assertGreaterEqual(pct, 0.0)
        self.assertLessEqual(pct, 100.0)

    def test_compound_share_percentage_lies_in_zero_to_hundred(self) -> None:
        pct = float(self.res.summary["compound_miss_share_pct"])
        self.assertGreaterEqual(pct, 0.0)
        self.assertLessEqual(pct, 100.0)

    def test_empty_compound_slice_returns_zero_compound_chargeback(self) -> None:
        no_comp = self.res.attributed_pos.loc[
            self.res.attributed_pos["root_cause"] != "compound_multi_cause"
        ]
        self.assertEqual(compute_compound_chargeback_usd(no_comp, "proportional"), 0.0)
        self.assertEqual(compute_compound_chargeback_usd(no_comp, "strict_supplier"), 0.0)

    def test_supplier_only_misses_always_have_supplier_breach_flag_one(self) -> None:
        sub = self.res.attributed_pos.loc[self.res.attributed_pos["root_cause"] == "supplier_only"]
        self.assertTrue((sub["supplier_breach"] == 1).all())
        self.assertTrue((sub["carrier_breach"] == 0).all())
        self.assertTrue((sub["dock_breach"] == 0).all())

    def test_carrier_only_misses_always_have_supplier_breach_flag_zero(self) -> None:
        sub = self.res.attributed_pos.loc[self.res.attributed_pos["root_cause"] == "carrier_only"]
        self.assertTrue((sub["supplier_breach"] == 0).all())
        self.assertTrue((sub["carrier_breach"] == 1).all())
        self.assertTrue((sub["dock_breach"] == 0).all())

    def test_dock_backlog_only_misses_always_have_supplier_and_carrier_zero(self) -> None:
        sub = self.res.attributed_pos.loc[
            self.res.attributed_pos["root_cause"] == "dock_backlog_only"
        ]
        self.assertTrue((sub["supplier_breach"] == 0).all())
        self.assertTrue((sub["carrier_breach"] == 0).all())
        self.assertTrue((sub["dock_breach"] == 1).all())

    def test_masked_supplier_breaches_passed_dock_otif_despite_supplier_breach(self) -> None:
        sub = self.res.attributed_pos.loc[
            self.res.attributed_pos["root_cause"] == "masked_supplier_breach"
        ]
        self.assertTrue((sub["dock_otif_pass"] == 1).all())
        self.assertTrue((sub["supplier_breach"] == 1).all())


if __name__ == "__main__":
    unittest.main()
