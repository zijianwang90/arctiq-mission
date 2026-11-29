-- Reference data, loaded once after the reference files are uploaded.
CREATE OR REPLACE TABLE {prefix}kestrel_legacy.shared_db.warehouses AS
SELECT warehouse_id, warehouse_name, city, state, region
FROM read_files('/Volumes/{prefix}kestrel_legacy/shared_db/landing/reference/warehouses.csv',
                format => 'csv', header => true, inferSchema => false);

CREATE OR REPLACE TABLE {prefix}kestrel_legacy.shared_db.products AS
SELECT sku, product_name, category,
       CAST(list_price AS DECIMAL(12, 2)) AS list_price,
       CAST(standard_unit_cost AS DECIMAL(12, 2)) AS standard_unit_cost
FROM read_files('/Volumes/{prefix}kestrel_legacy/shared_db/landing/reference/products.csv',
                format => 'csv', header => true, inferSchema => false);

CREATE OR REPLACE TABLE {prefix}kestrel_legacy.shared_db.customers AS
SELECT customer_id, customer_name, segment
FROM read_files('/Volumes/{prefix}kestrel_legacy/shared_db/landing/reference/customers.csv',
                format => 'csv', header => true, inferSchema => false);

-- Finance's month-end report reads Distribution's table directly.
-- SUM ignores NULL, so a freight column that stops being populated does not
-- raise an error: the report just understates freight.
CREATE OR REPLACE VIEW {prefix}kestrel_legacy.shared_db.month_end_report AS
WITH latest_shipments AS (
  SELECT shipment_line_id, order_line_id, warehouse_id, ship_date, qty_shipped, freight_cost
  FROM {prefix}kestrel_legacy.shared_db.shipments
  QUALIFY row_number() OVER (PARTITION BY shipment_line_id
                             ORDER BY event_time DESC, event_id DESC) = 1
)
SELECT date_format(s.ship_date, 'yyyy-MM') AS month,
       w.region,
       p.category,
       SUM(s.qty_shipped * o.unit_price) AS revenue,
       SUM(s.qty_shipped * p.standard_unit_cost) AS cogs,
       SUM(s.freight_cost) AS freight,
       SUM(s.qty_shipped * o.unit_price) - SUM(s.qty_shipped * p.standard_unit_cost)
         - COALESCE(SUM(s.freight_cost), 0) AS gross_margin
FROM latest_shipments s
JOIN {prefix}kestrel_legacy.shared_db.order_lines o ON o.order_line_id = s.order_line_id
JOIN {prefix}kestrel_legacy.shared_db.products p ON p.sku = o.sku
JOIN {prefix}kestrel_legacy.shared_db.warehouses w ON w.warehouse_id = s.warehouse_id
WHERE s.qty_shipped > 0
GROUP BY 1, 2, 3;
