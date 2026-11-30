"""Property tests for deterministic PO ledger generation and SQL schema integrity."""

from __future__ import annotations

import sqlite3
import unittest

import pandas as pd

from otif_attribution_ledger.config import OtifValidationError, parse_policy_dict
from otif_attribution_ledger.ledger import SUPPLIER_PROFILES, PoNetworkLedger, generate_po_ledger
from otif_attribution_ledger.sql_engine import _connect, _read_sql, run_sql_attribution_audit
from tests.test_config import _valid_raw


class TestLedgerAndSchema(unittest.TestCase):
    def setUp(self) -> None:
        self.cfg = parse_policy_dict(_valid_raw())

    def test_po_ledger_generation_is_bit_for_bit_deterministic(self) -> None:
        l1 = generate_po_ledger(self.cfg)
        l2 = generate_po_ledger(self.cfg)
        pd.testing.assert_frame_equal(l1.suppliers, l2.suppliers)
        pd.testing.assert_frame_equal(l1.purchase_orders, l2.purchase_orders)

    def test_negative_carrier_disruption_scale_is_rejected(self) -> None:
        with self.assertRaises(OtifValidationError):
            generate_po_ledger(self.cfg, carrier_disruption_scale=-0.1)

    def test_all_five_supplier_profiles_are_represented(self) -> None:
        led = generate_po_ledger(self.cfg)
        self.assertEqual(set(led.suppliers["profile"].unique()), set(SUPPLIER_PROFILES))

    def test_qty_received_never_exceeds_qty_shipped_and_shipped_never_exceeds_ordered(self) -> None:
        led = generate_po_ledger(self.cfg)
        po = led.purchase_orders
        self.assertTrue((po["qty_shipped"] <= po["qty_ordered"]).all())
        self.assertTrue((po["qty_received"] <= po["qty_shipped"]).all())

    def test_total_delivery_delay_equals_sum_of_three_hop_delays(self) -> None:
        led = generate_po_ledger(self.cfg)
        po = led.purchase_orders
        hop_sum = po["dispatch_delay_hours"] + po["carrier_delay_hours"] + po["dock_delay_hours"]
        self.assertTrue((po["total_delivery_delay_hr"] - hop_sum).abs().max() < 0.02)

    def test_carrier_cursed_suppliers_route_exclusively_to_congested_carriers(self) -> None:
        led = generate_po_ledger(self.cfg)
        cursed_ids = set(
            led.suppliers.loc[led.suppliers["profile"] == "reliable_carrier_cursed", "supplier_id"]
        )
        cong_car = set(led.carriers.loc[led.carriers["tier"] == "congested_ltl", "carrier_id"])
        sub = led.purchase_orders.loc[led.purchase_orders["supplier_id"].isin(cursed_ids)]
        self.assertTrue(set(sub["carrier_id"]).issubset(cong_car))

    def test_sloppy_masked_suppliers_route_exclusively_to_express_carriers(self) -> None:
        led = generate_po_ledger(self.cfg)
        masked_ids = set(
            led.suppliers.loc[led.suppliers["profile"] == "sloppy_masked_fast_lane", "supplier_id"]
        )
        exp_car = set(led.carriers.loc[led.carriers["tier"] == "express_dedicated", "carrier_id"])
        sub = led.purchase_orders.loc[led.purchase_orders["supplier_id"].isin(masked_ids)]
        self.assertTrue(set(sub["carrier_id"]).issubset(exp_car))

    def test_po_ids_are_unique_across_all_rows(self) -> None:
        led = generate_po_ledger(self.cfg)
        self.assertEqual(led.purchase_orders["po_id"].nunique(), self.cfg.network.num_pos)

    def test_sql_schema_enforces_foreign_key_on_supplier_id(self) -> None:
        conn = _connect(":memory:")
        try:
            conn.executescript(_read_sql("schema.sql"))
            conn.execute("INSERT INTO carriers VALUES ('C1', 'Car1', 'express')")
            conn.execute("INSERT INTO dcs VALUES ('D1', 'Reg1', 'fluid')")
            with self.assertRaises(sqlite3.IntegrityError):
                conn.execute(
                    "INSERT INTO purchase_orders VALUES "
                    "('PO-1', 'NO-SUP', 'C1', 'D1', 1000.0, 100, 100, 100, 0, 0, 0, 0)"
                )
        finally:
            conn.close()

    def test_sql_schema_rejects_non_positive_po_value(self) -> None:
        conn = _connect(":memory:")
        try:
            conn.executescript(_read_sql("schema.sql"))
            conn.execute("INSERT INTO suppliers VALUES ('S1', 'Sup1', 'core')")
            conn.execute("INSERT INTO carriers VALUES ('C1', 'Car1', 'express')")
            conn.execute("INSERT INTO dcs VALUES ('D1', 'Reg1', 'fluid')")
            with self.assertRaises(sqlite3.IntegrityError):
                conn.execute(
                    "INSERT INTO purchase_orders VALUES "
                    "('PO-1', 'S1', 'C1', 'D1', 0.0, 100, 100, 100, 0, 0, 0, 0)"
                )
        finally:
            conn.close()

    def test_empty_ledger_raises_validation_error_in_sql_engine(self) -> None:
        empty = PoNetworkLedger(
            suppliers=pd.DataFrame(),
            carriers=pd.DataFrame(),
            dcs=pd.DataFrame(),
            purchase_orders=pd.DataFrame(),
        )
        with self.assertRaises(OtifValidationError):
            run_sql_attribution_audit(empty, self.cfg)

    def test_missing_sql_file_raises_validation_error(self) -> None:
        with self.assertRaises(OtifValidationError):
            _read_sql("nonexistent.sql")

    def test_zero_carrier_disruption_eliminates_carrier_and_dock_only_misses(self) -> None:
        led = generate_po_ledger(self.cfg, carrier_disruption_scale=0.0)
        res = run_sql_attribution_audit(led, self.cfg)
        self.assertEqual(res.summary["carrier_only_misses"], 0)
        self.assertEqual(res.summary["dock_backlog_only_misses"], 0)
        self.assertEqual(res.summary["wrongful_chargeback_usd"], 0.0)

    def test_all_po_values_are_strictly_positive(self) -> None:
        led = generate_po_ledger(self.cfg)
        self.assertTrue((led.purchase_orders["po_value_usd"] > 0.0).all())

    def test_carrier_disruption_increases_total_dock_misses(self) -> None:
        r0 = run_sql_attribution_audit(
            generate_po_ledger(self.cfg, carrier_disruption_scale=0.0), self.cfg
        )
        r1 = run_sql_attribution_audit(
            generate_po_ledger(self.cfg, carrier_disruption_scale=1.0), self.cfg
        )
        self.assertGreater(r1.summary["total_dock_misses"], r0.summary["total_dock_misses"])


if __name__ == "__main__":
    unittest.main()
