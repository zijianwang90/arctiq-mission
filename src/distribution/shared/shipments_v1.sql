-- Distribution's published interface, version 1. Finance reads only this.
-- Columns, types, and grain are fixed by contracts/distribution/shipments_v1.yaml.
-- An internal rename in silver is absorbed here by the projection.
--
-- {shared_schema} is shared when publishing and shared_candidate when the
-- contract gate builds a candidate; {silver_schema} is the schema the
-- Distribution pipeline wrote (silver, or silver_candidate for a pull request).
CREATE OR REPLACE VIEW {prefix}kestrel_distribution.{shared_schema}.shipments_v1
COMMENT 'Shipment lines published by Distribution, one row per shipment_line_id. Contract version 1.'
AS SELECT
  s.shipment_line_id,
  s.order_line_id,
  s.sku,
  s.warehouse_id,
  w.region,
  s.ship_date,
  s.qty_shipped,
  s.freight_cost_usd AS freight_cost
FROM {prefix}kestrel_distribution.{silver_schema}.shipments AS s
JOIN {prefix}kestrel_distribution.{silver_schema}.warehouses AS w
  ON w.warehouse_id = s.warehouse_id;
