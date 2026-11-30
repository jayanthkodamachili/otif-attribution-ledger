"""Seeded deterministic 50,000-PO multi-hop supply chain ledger generator.

Exists to model realistic supplier dispatch, carrier transit, and DC receiving
dock interactions, including awkward edge cases: reliable suppliers assigned to
congested regional carriers, sloppy suppliers masked by fast lanes, and
compound multi-hop delays where blame cannot be cleanly assigned to one party.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from otif_attribution_ledger.config import OtifConfig, OtifValidationError

SUPPLIER_PROFILES = (
    "reliable_carrier_cursed",
    "reliable_clean_lane",
    "average_core",
    "sloppy_masked_fast_lane",
    "chronic_underperformer",
)


@dataclass(frozen=True)
class PoNetworkLedger:
    suppliers: pd.DataFrame
    carriers: pd.DataFrame
    dcs: pd.DataFrame
    purchase_orders: pd.DataFrame


def generate_po_ledger(
    config: OtifConfig,
    carrier_disruption_scale: float = 1.0,
) -> PoNetworkLedger:
    """Generate deterministic suppliers, carriers, DCs, and purchase orders."""
    if carrier_disruption_scale < 0.0:
        raise OtifValidationError(
            f"carrier_disruption_scale must be >= 0.0, got {carrier_disruption_scale}"
        )

    rng = np.random.default_rng(config.seed)
    n_sup = config.network.num_suppliers
    n_car = config.network.num_carriers
    n_dcs = config.network.num_dcs
    n_pos = config.network.num_pos

    # Assign supplier profiles cyclically with intentional awkward cohorts
    sup_rows = []
    for i in range(n_sup):
        prof = SUPPLIER_PROFILES[i % len(SUPPLIER_PROFILES)]
        sup_rows.append(
            {
                "supplier_id": f"SUP-{i + 1:02d}",
                "supplier_name": f"Vendor_{i + 1:02d}",
                "profile": prof,
            }
        )
    sup_df = pd.DataFrame(sup_rows)

    car_rows = []
    for j in range(n_car):
        tier = "congested_ltl" if j < max(2, n_car // 3) else "express_dedicated"
        car_rows.append(
            {
                "carrier_id": f"CAR-{j + 1:02d}",
                "carrier_name": f"FreightLine_{j + 1:02d}",
                "tier": tier,
            }
        )
    car_df = pd.DataFrame(car_rows)

    dc_rows = []
    for k in range(n_dcs):
        ctier = "backlogged_hub" if k < max(2, n_dcs // 3) else "fluid_dc"
        dc_rows.append(
            {
                "dc_id": f"DC-{k + 1:02d}",
                "region": f"Region_{(k % 4) + 1}",
                "congestion_tier": ctier,
            }
        )
    dc_df = pd.DataFrame(dc_rows)

    # Vectorized generation of 50,000 purchase orders
    sup_idx = rng.integers(0, n_sup, size=n_pos)
    sup_ids = sup_df["supplier_id"].to_numpy()[sup_idx]
    sup_profs = sup_df["profile"].to_numpy()[sup_idx]

    congested_car_ids = car_df.loc[car_df["tier"] == "congested_ltl", "carrier_id"].to_numpy()
    express_car_ids = car_df.loc[car_df["tier"] == "express_dedicated", "carrier_id"].to_numpy()
    all_car_ids = car_df["carrier_id"].to_numpy()

    backlogged_dc_ids = dc_df.loc[dc_df["congestion_tier"] == "backlogged_hub", "dc_id"].to_numpy()
    fluid_dc_ids = dc_df.loc[dc_df["congestion_tier"] == "fluid_dc", "dc_id"].to_numpy()
    all_dc_ids = dc_df["dc_id"].to_numpy()

    # Route carrier_cursed suppliers heavily onto congested carriers/DCs,
    # and sloppy_masked_fast_lane onto express carriers/fluid DCs.
    car_ids = all_car_ids[rng.integers(0, len(all_car_ids), size=n_pos)].copy()
    dc_ids = all_dc_ids[rng.integers(0, len(all_dc_ids), size=n_pos)].copy()

    cursed = sup_profs == "reliable_carrier_cursed"
    masked = sup_profs == "sloppy_masked_fast_lane"
    clean = sup_profs == "reliable_clean_lane"

    car_ids[cursed] = congested_car_ids[
        rng.integers(0, len(congested_car_ids), size=int(cursed.sum()))
    ]
    dc_ids[cursed] = backlogged_dc_ids[
        rng.integers(0, len(backlogged_dc_ids), size=int(cursed.sum()))
    ]
    car_ids[masked] = express_car_ids[
        rng.integers(0, len(express_car_ids), size=int(masked.sum()))
    ]
    dc_ids[masked] = fluid_dc_ids[
        rng.integers(0, len(fluid_dc_ids), size=int(masked.sum()))
    ]
    car_ids[clean] = express_car_ids[
        rng.integers(0, len(express_car_ids), size=int(clean.sum()))
    ]

    # Supplier dispatch delay and short-ship probability by profile
    sup_late_prob = np.select(
        [
            sup_profs == "reliable_carrier_cursed",
            sup_profs == "reliable_clean_lane",
            sup_profs == "average_core",
            sup_profs == "sloppy_masked_fast_lane",
            sup_profs == "chronic_underperformer",
        ],
        [0.03, 0.035, 0.08, 0.17, 0.24],
        default=0.08,
    )
    sup_short_prob = np.select(
        [
            sup_profs == "reliable_carrier_cursed",
            sup_profs == "reliable_clean_lane",
            sup_profs == "average_core",
            sup_profs == "sloppy_masked_fast_lane",
            sup_profs == "chronic_underperformer",
        ],
        [0.01, 0.01, 0.025, 0.02, 0.09],
        default=0.02,
    )

    is_sup_late = rng.random(n_pos) < sup_late_prob
    dispatch_delay = np.where(
        is_sup_late,
        rng.uniform(2.0, 14.0, size=n_pos),
        rng.uniform(-2.0, 0.6, size=n_pos),
    )

    # Carrier transit delay (express lanes can run early and mask mild supplier lateness)
    is_congested_car = np.isin(car_ids, congested_car_ids)
    car_late_prob = np.where(is_congested_car, 0.22, 0.035) * carrier_disruption_scale
    car_late_prob = np.clip(car_late_prob, 0.0, 0.90)
    is_car_late = rng.random(n_pos) < car_late_prob
    carrier_delay = np.where(
        is_car_late,
        rng.uniform(4.0, 26.0, size=n_pos),
        np.where(
            is_congested_car,
            rng.uniform(-1.0, 1.5, size=n_pos),
            rng.uniform(-5.5, 0.5, size=n_pos),
        ),
    )

    # DC receiving dock backlog delay
    is_backlogged_dc = np.isin(dc_ids, backlogged_dc_ids)
    dc_late_prob = np.where(is_backlogged_dc, 0.16, 0.025) * carrier_disruption_scale
    dc_late_prob = np.clip(dc_late_prob, 0.0, 0.90)
    is_dc_late = rng.random(n_pos) < dc_late_prob
    dock_delay = np.where(
        is_dc_late,
        rng.uniform(3.5, 18.0, size=n_pos),
        rng.uniform(-1.0, 1.2, size=n_pos),
    )

    total_delay = dispatch_delay + carrier_delay + dock_delay

    qty_ordered = rng.integers(50, 800, size=n_pos)
    is_short_ship = rng.random(n_pos) < sup_short_prob
    short_ratio = rng.uniform(0.75, 0.95, size=n_pos)
    qty_shipped = np.where(
        is_short_ship, np.floor(qty_ordered * short_ratio).astype(np.int64), qty_ordered
    )

    # Carrier transit damage/shortage
    car_dmg_prob = np.where(is_congested_car, 0.015, 0.004) * carrier_disruption_scale
    is_car_dmg = rng.random(n_pos) < np.clip(car_dmg_prob, 0.0, 0.5)
    dmg_ratio = rng.uniform(0.85, 0.96, size=n_pos)
    qty_received = np.where(
        is_car_dmg, np.floor(qty_shipped * dmg_ratio).astype(np.int64), qty_shipped
    )

    unit_val = rng.uniform(8.0, 45.0, size=n_pos)
    po_value = np.round(qty_ordered * unit_val, 2)

    po_df = pd.DataFrame(
        {
            "po_id": [f"PO-{i + 1:06d}" for i in range(n_pos)],
            "supplier_id": sup_ids,
            "carrier_id": car_ids,
            "dc_id": dc_ids,
            "po_value_usd": po_value,
            "qty_ordered": qty_ordered,
            "qty_shipped": qty_shipped,
            "qty_received": qty_received,
            "dispatch_delay_hours": np.round(dispatch_delay, 2),
            "carrier_delay_hours": np.round(carrier_delay, 2),
            "dock_delay_hours": np.round(dock_delay, 2),
            "total_delivery_delay_hr": np.round(total_delay, 2),
        }
    )
    return PoNetworkLedger(
        suppliers=sup_df,
        carriers=car_df,
        dcs=dc_df,
        purchase_orders=po_df,
    )
