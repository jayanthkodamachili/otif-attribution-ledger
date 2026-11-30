-- Rank suppliers under Raw Dock OTIF vs. Causally Attributed Supplier OTIF
-- using ANSI DENSE_RANK() window functions to expose scorecard rank reversals.

WITH attributed AS (
    SELECT
        po.po_id,
        po.supplier_id,
        s.supplier_name,
        s.profile,
        po.po_value_usd,
        CASE
            WHEN po.total_delivery_delay_hr <= (:dispatch_grace + :carrier_grace + :dock_grace)
                 AND (CAST(po.qty_received AS REAL) / po.qty_ordered) >= :in_full_min_ratio
            THEN 1 ELSE 0
        END AS dock_otif_pass,
        CASE
            WHEN po.dispatch_delay_hours > :dispatch_grace
                 OR (CAST(po.qty_shipped AS REAL) / po.qty_ordered) < :in_full_min_ratio
            THEN 1 ELSE 0
        END AS supplier_breach,
        CASE
            WHEN po.carrier_delay_hours > :carrier_grace
                 OR (
                     po.qty_received < po.qty_shipped
                     AND (CAST(po.qty_received AS REAL) / po.qty_ordered) < :in_full_min_ratio
                 )
            THEN 1 ELSE 0
        END AS carrier_breach,
        CASE
            WHEN po.dock_delay_hours > :dock_grace THEN 1 ELSE 0
        END AS dock_breach
    FROM purchase_orders AS po
    INNER JOIN suppliers AS s
        ON s.supplier_id = po.supplier_id
),
supplier_agg AS (
    SELECT
        supplier_id,
        supplier_name,
        profile,
        COUNT(*) AS total_pos,
        SUM(dock_otif_pass) AS raw_pass_pos,
        SUM(CASE WHEN supplier_breach = 0 THEN 1 ELSE 0 END) AS true_supplier_pass_pos,
        SUM(CASE WHEN dock_otif_pass = 0 AND supplier_breach = 0 THEN 1 ELSE 0 END) AS wrongful_misses,
        SUM(CASE WHEN dock_otif_pass = 1 AND supplier_breach = 1 THEN 1 ELSE 0 END) AS masked_breaches,
        ROUND(
            SUM(
                CASE
                    WHEN dock_otif_pass = 0 AND supplier_breach = 0
                    THEN (po_value_usd * (:penalty_rate_pct / 100.0)) + :flat_fee_usd
                    ELSE 0.0
                END
            ),
            2
        ) AS wrongful_chargeback_usd
    FROM attributed
    GROUP BY supplier_id, supplier_name, profile
)
SELECT
    supplier_id,
    supplier_name,
    profile,
    total_pos,
    ROUND(100.0 * raw_pass_pos / total_pos, 2) AS raw_dock_otif_pct,
    ROUND(100.0 * true_supplier_pass_pos / total_pos, 2) AS causal_supplier_otif_pct,
    wrongful_misses,
    masked_breaches,
    wrongful_chargeback_usd,
    DENSE_RANK() OVER (
        ORDER BY (1.0 * raw_pass_pos / total_pos) DESC, supplier_id ASC
    ) AS raw_rank,
    DENSE_RANK() OVER (
        ORDER BY (1.0 * true_supplier_pass_pos / total_pos) DESC, supplier_id ASC
    ) AS causal_rank
FROM supplier_agg
ORDER BY raw_rank ASC;
