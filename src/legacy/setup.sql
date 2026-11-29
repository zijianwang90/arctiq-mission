-- Kestrel's current system, reproduced for the demo: one shared schema that
-- Distribution and Finance both write to, with no interface layer between them.
-- This is demo scaffolding. The new platform never reads it.

CREATE CATALOG IF NOT EXISTS {prefix}kestrel_legacy
  COMMENT 'Legacy shared database, reproduced to demonstrate the month-end incident.';
CREATE SCHEMA IF NOT EXISTS {prefix}kestrel_legacy.shared_db
  COMMENT 'Single schema written by both Distribution and Finance.';
CREATE VOLUME IF NOT EXISTS {prefix}kestrel_legacy.shared_db.landing
  COMMENT 'Files delivered by both teams.';

-- Distribution appends shipment events here with schema evolution enabled.
CREATE TABLE IF NOT EXISTS {prefix}kestrel_legacy.shared_db.shipments (
  event_id STRING,
  event_time TIMESTAMP,
  shipment_line_id STRING,
  shipment_id STRING,
  order_line_id STRING,
  sku STRING,
  warehouse_id STRING,
  ship_date DATE,
  qty_shipped INT,
  freight_cost DECIMAL(12, 2),
  loaded_at TIMESTAMP
) COMMENT 'Shipment events, appended daily by the Distribution loader.';

-- Finance appends order lines here.
CREATE TABLE IF NOT EXISTS {prefix}kestrel_legacy.shared_db.order_lines (
  order_line_id STRING,
  order_id STRING,
  customer_id STRING,
  order_date DATE,
  sku STRING,
  qty_ordered INT,
  unit_price DECIMAL(12, 2),
  loaded_at TIMESTAMP
) COMMENT 'Order lines, appended daily by the Finance loader.';
