-- Classify every purchase order's Dock OTIF pass/fail and isolate upstream hop
-- breaches into mutually exclusive causal categories:
--   pass, masked_supplier_breach, supplier_only, carrier_only,
--   dock_backlog_only, compound_multi_cause.

WITH hop_flags AS (
    SELECT
        po.po_id,
        po.supplier_id,
        po.carrier_id,
        po.dc_id,
        po.po_value_usd,
        po.qty_ordered,
        po.qty_shipped,
        po.qty_received,
        po.dispatch_delay_hours,
        po.carrier_delay_hours,
        po.dock_delay_hours,
        po.total_delivery_delay_hr,
        CASE
            WHEN po.total_delivery_delay_hr <= (:dispatch_grace + :carrier_grace + :dock_grace)
                 AND (CAST(po.qty_received AS REAL) / po.qty_ordered) >= :in_full_min_ratio
            THEN 1
            ELSE 0
        END AS dock_otif_pass,
        CASE
            WHEN po.dispatch_delay_hours > :dispatch_grace
                 OR (CAST(po.qty_shipped AS REAL) / po.qty_ordered) < :in_full_min_ratio
            THEN 1
            ELSE 0
        END AS supplier_breach,
        CASE
            WHEN po.carrier_delay_hours > :carrier_grace
                 OR (
                     po.qty_received < po.qty_shipped
                     AND (CAST(po.qty_received AS REAL) / po.qty_ordered) < :in_full_min_ratio
                 )
            THEN 1
            ELSE 0
        END AS carrier_breach,
        CASE
            WHEN po.dock_delay_hours > :dock_grace THEN 1
            ELSE 0
        END AS dock_breach
    FROM purchase_orders AS po
)
SELECT
    po_id,
    supplier_id,
    carrier_id,
    dc_id,
    po_value_usd,
    dispatch_delay_hours,
    carrier_delay_hours,
    dock_delay_hours,
    total_delivery_delay_hr,
    dock_otif_pass,
    supplier_breach,
    carrier_breach,
    dock_breach,
    CASE
        WHEN dock_otif_pass = 1 AND supplier_breach = 1 THEN 'masked_supplier_breach'
        WHEN dock_otif_pass = 1 THEN 'pass'
        WHEN supplier_breach = 1 AND carrier_breach = 0 AND dock_breach = 0 THEN 'supplier_only'
        WHEN supplier_breach = 0 AND carrier_breach = 1 AND dock_breach = 0 THEN 'carrier_only'
        WHEN supplier_breach = 0 AND carrier_breach = 0 AND dock_breach = 1 THEN 'dock_backlog_only'
        ELSE 'compound_multi_cause'
    END AS root_cause,
    ROUND(
        CASE
            WHEN dock_otif_pass = 0
            THEN (po_value_usd * (:penalty_rate_pct / 100.0)) + :flat_fee_usd
            ELSE 0.0
        END,
        2
    ) AS raw_chargeback_usd
FROM hop_flags;
