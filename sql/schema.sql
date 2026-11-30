-- PostgreSQL and SQLite3 compatible relational schema for 50,000 purchase orders
-- spanning suppliers, freight carriers, and distribution center receiving docks.

CREATE TABLE IF NOT EXISTS suppliers (
    supplier_id     TEXT PRIMARY KEY,
    supplier_name   TEXT NOT NULL,
    profile         TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS carriers (
    carrier_id      TEXT PRIMARY KEY,
    carrier_name    TEXT NOT NULL,
    tier            TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS dcs (
    dc_id           TEXT PRIMARY KEY,
    region          TEXT NOT NULL,
    congestion_tier TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS purchase_orders (
    po_id                   TEXT PRIMARY KEY,
    supplier_id             TEXT NOT NULL REFERENCES suppliers(supplier_id),
    carrier_id              TEXT NOT NULL REFERENCES carriers(carrier_id),
    dc_id                   TEXT NOT NULL REFERENCES dcs(dc_id),
    po_value_usd            REAL NOT NULL CHECK (po_value_usd > 0),
    qty_ordered             INTEGER NOT NULL CHECK (qty_ordered > 0),
    qty_shipped             INTEGER NOT NULL CHECK (qty_shipped >= 0),
    qty_received            INTEGER NOT NULL CHECK (qty_received >= 0),
    dispatch_delay_hours    REAL NOT NULL,
    carrier_delay_hours     REAL NOT NULL,
    dock_delay_hours        REAL NOT NULL,
    total_delivery_delay_hr REAL NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_po_supplier ON purchase_orders (supplier_id);
CREATE INDEX IF NOT EXISTS idx_po_carrier ON purchase_orders (carrier_id);
CREATE INDEX IF NOT EXISTS idx_po_dc ON purchase_orders (dc_id);
