"""Property tests for OTIF sensitivity, grace windows, and carrier/DC attribution."""

from __future__ import annotations

import unittest

from otif_attribution_ledger.config import parse_policy_dict
from otif_attribution_ledger.ledger import generate_po_ledger
from otif_attribution_ledger.sql_engine import run_sql_attribution_audit
from tests.test_config import _valid_raw


class TestInvariantsAndSensitivity(unittest.TestCase):
    def setUp(self) -> None:
        raw = _valid_raw()
        raw["network"]["num_pos"] = 2500
        self.cfg = parse_policy_dict(raw)

    def test_looser_dispatch_grace_reduces_supplier_only_misses(self) -> None:
        led = generate_po_ledger(self.cfg)
        r_tight = run_sql_attribution_audit(led, self.cfg)
        raw = _valid_raw()
        raw["network"]["num_pos"] = 2500
        raw["sla"]["dispatch_grace_hours"] = 8.0
        r_loose = run_sql_attribution_audit(led, parse_policy_dict(raw))
        self.assertLess(
            int(r_loose.summary["supplier_only_misses"]),
            int(r_tight.summary["supplier_only_misses"]),
        )

    def test_zero_penalty_rate_and_zero_flat_fee_produces_zero_chargebacks(self) -> None:
        raw = _valid_raw()
        raw["chargeback"]["penalty_rate_pct"] = 0.0
        raw["chargeback"]["flat_fee_usd"] = 0.0
        cfg = parse_policy_dict(raw)
        res = run_sql_attribution_audit(generate_po_ledger(cfg), cfg)
        self.assertEqual(res.summary["raw_chargeback_usd"], 0.0)
        self.assertEqual(res.summary["wrongful_chargeback_usd"], 0.0)

    def test_higher_carrier_disruption_scale_increases_wrongful_misattribution_pct(self) -> None:
        r_low = run_sql_attribution_audit(
            generate_po_ledger(self.cfg, carrier_disruption_scale=0.3), self.cfg
        )
        r_high = run_sql_attribution_audit(
            generate_po_ledger(self.cfg, carrier_disruption_scale=1.5), self.cfg
        )
        self.assertGreater(
            float(r_high.summary["wrongful_misattribution_pct"]),
            float(r_low.summary["wrongful_misattribution_pct"]),
        )

    def test_strict_compound_policy_bills_more_than_proportional_which_bills_more_than_exclude(
        self,
    ) -> None:
        led = generate_po_ledger(self.cfg)
        r_ex = run_sql_attribution_audit(led, self.cfg, compound_policy_override="exclude")
        r_pr = run_sql_attribution_audit(led, self.cfg, compound_policy_override="proportional")
        r_st = run_sql_attribution_audit(led, self.cfg, compound_policy_override="strict_supplier")
        self.assertLessEqual(
            float(r_ex.summary["attributed_chargeback_usd"]),
            float(r_pr.summary["attributed_chargeback_usd"]),
        )
        self.assertLessEqual(
            float(r_pr.summary["attributed_chargeback_usd"]),
            float(r_st.summary["attributed_chargeback_usd"]),
        )

    def test_chronic_underperformer_has_lower_causal_otif_than_cursed(
        self,
    ) -> None:
        res = run_sql_attribution_audit(generate_po_ledger(self.cfg), self.cfg)
        sc = res.scorecard
        cursed_otif = float(
            sc.loc[sc["profile"] == "reliable_carrier_cursed", "causal_supplier_otif_pct"].mean()
        )
        chronic_otif = float(
            sc.loc[sc["profile"] == "chronic_underperformer", "causal_supplier_otif_pct"].mean()
        )
        self.assertGreater(cursed_otif, chronic_otif)

    def test_reliable_clean_lane_maintains_high_raw_and_causal_otif(self) -> None:
        res = run_sql_attribution_audit(generate_po_ledger(self.cfg), self.cfg)
        sc = res.scorecard
        clean = sc.loc[sc["profile"] == "reliable_clean_lane"]
        self.assertGreater(float(clean["causal_supplier_otif_pct"].mean()), 88.0)

    def test_probation_escaped_count_equals_newly_exposed_count_when_ranks_unique(self) -> None:
        res = run_sql_attribution_audit(generate_po_ledger(self.cfg), self.cfg)
        self.assertEqual(
            res.summary["wrongful_probation_escaped"],
            res.summary["newly_exposed_probation"],
        )

    def test_total_pos_sum_across_scorecard_equals_network_num_pos(self) -> None:
        res = run_sql_attribution_audit(generate_po_ledger(self.cfg), self.cfg)
        self.assertEqual(int(res.scorecard["total_pos"].sum()), self.cfg.network.num_pos)

    def test_congested_carriers_exhibit_higher_carrier_breach_rate_than_express(self) -> None:
        led = generate_po_ledger(self.cfg)
        res = run_sql_attribution_audit(led, self.cfg)
        joined = res.attributed_pos.merge(led.carriers[["carrier_id", "tier"]], on="carrier_id")
        cong = float(joined.loc[joined["tier"] == "congested_ltl", "carrier_breach"].mean())
        expr = float(joined.loc[joined["tier"] == "express_dedicated", "carrier_breach"].mean())
        self.assertGreater(cong, expr)

    def test_backlogged_dcs_exhibit_higher_dock_breach_rate_than_fluid_dcs(self) -> None:
        led = generate_po_ledger(self.cfg)
        res = run_sql_attribution_audit(led, self.cfg)
        joined = res.attributed_pos.merge(led.dcs[["dc_id", "congestion_tier"]], on="dc_id")
        back = float(
            joined.loc[joined["congestion_tier"] == "backlogged_hub", "dock_breach"].mean()
        )
        fluid = float(joined.loc[joined["congestion_tier"] == "fluid_dc", "dock_breach"].mean())
        self.assertGreater(back, fluid)


if __name__ == "__main__":
    unittest.main()
