-- Distribution's published interface, version 1. Finance reads only this.
-- Columns, types, and grain are fixed by contracts/distribution/shipments_v1.yaml
-- (step 5). An internal rename in silver is absorbed here by the projection.
CREATE OR REPLACE VIEW {prefix}kestrel_distribution.shared.shipments_v1
COMMENT 'Shipment lines published by Distribution, one row per shipment_line_id. Contract version 1.'
AS SELECT
  s.shipment_line_id,
  s.order_line_id,
  s.sku,
  s.warehouse_id,
  w.region,
  s.ship_date,
  s.qty_shipped,
  s.freight_cost
FROM {prefix}kestrel_distribution.silver.shipments AS s
JOIN {prefix}kestrel_distribution.silver.warehouses AS w
  ON w.warehouse_id = s.warehouse_id;
