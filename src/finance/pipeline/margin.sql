-- Finance pipeline: Finance's landing files and Distribution's published
-- interface -> silver -> gold month-end margin. ${landing} and
-- ${shipments_interface} are set in resources/finance.yml. Finance reads
-- Distribution only through ${shipments_interface} (shared.shipments_v1).

-- Raw (bronze) ---------------------------------------------------------------

CREATE OR REFRESH STREAMING TABLE raw.order_lines
COMMENT 'Order lines exactly as delivered, as text.'
AS SELECT *, _metadata.file_name AS source_file
FROM STREAM read_files(
  '${landing}/order_lines/',
  format => 'csv',
  header => true,
  schema => 'order_line_id STRING, order_id STRING, customer_id STRING, order_date STRING,
             sku STRING, qty_ordered STRING, unit_price STRING'
);

-- Silver ---------------------------------------------------------------------

-- Rule 5: normalise SKUs (trim and upper case).
CREATE OR REFRESH MATERIALIZED VIEW order_lines (
  CONSTRAINT order_date_parsed EXPECT (order_date IS NOT NULL) ON VIOLATION FAIL UPDATE,
  CONSTRAINT positive_quantity EXPECT (qty_ordered > 0) ON VIOLATION FAIL UPDATE,
  CONSTRAINT unit_price_parsed EXPECT (unit_price IS NOT NULL) ON VIOLATION FAIL UPDATE
)
COMMENT 'Cleaned order lines, one row per order_line_id.'
AS SELECT
  order_line_id,
  order_id,
  customer_id,
  to_date(order_date, 'yyyy-MM-dd') AS order_date,
  upper(trim(sku)) AS sku,
  CAST(qty_ordered AS INT) AS qty_ordered,
  CAST(unit_price AS DECIMAL(12, 2)) AS unit_price
FROM raw.order_lines;

CREATE OR REFRESH MATERIALIZED VIEW products
COMMENT 'Product reference data with the standard unit cost used for COGS.'
AS SELECT sku, product_name, category,
          CAST(list_price AS DECIMAL(12, 2)) AS list_price,
          CAST(standard_unit_cost AS DECIMAL(12, 2)) AS standard_unit_cost
FROM read_files('${landing}/reference/products.csv', format => 'csv', header => true,
  schema => 'sku STRING, product_name STRING, category STRING, list_price STRING,
             standard_unit_cost STRING');

CREATE OR REFRESH MATERIALIZED VIEW customers
COMMENT 'Customer reference data.'
AS SELECT * FROM read_files('${landing}/reference/customers.csv', format => 'csv', header => true,
  schema => 'customer_id STRING, customer_name STRING, segment STRING');

-- Gold -----------------------------------------------------------------------

-- One row per shipment line with its revenue, COGS, and freight. Every
-- published shipment must match an order line and a product: an unmatched
-- shipment fails the update instead of silently leaving the report.
CREATE OR REFRESH MATERIALIZED VIEW gold.shipment_margin_lines (
  CONSTRAINT order_line_matched EXPECT (unit_price IS NOT NULL) ON VIOLATION FAIL UPDATE,
  CONSTRAINT product_matched EXPECT (standard_unit_cost IS NOT NULL) ON VIOLATION FAIL UPDATE,
  CONSTRAINT freight_present EXPECT (freight IS NOT NULL) ON VIOLATION FAIL UPDATE
)
COMMENT 'Shipment lines with revenue, COGS, freight, and gross margin. Revenue is recognised at shipment.'
AS SELECT
  s.shipment_line_id,
  s.order_line_id,
  o.order_id,
  o.customer_id,
  c.customer_name,
  c.segment,
  s.sku,
  p.product_name,
  p.category,
  s.warehouse_id,
  s.region,
  s.ship_date,
  date_format(s.ship_date, 'yyyy-MM') AS month,
  s.qty_shipped,
  o.unit_price,
  p.standard_unit_cost,
  s.qty_shipped * o.unit_price AS revenue,
  s.qty_shipped * p.standard_unit_cost AS cogs,
  s.freight_cost AS freight,
  s.qty_shipped * o.unit_price - s.qty_shipped * p.standard_unit_cost - s.freight_cost
    AS gross_margin
FROM ${shipments_interface} AS s
LEFT JOIN order_lines AS o ON o.order_line_id = s.order_line_id
LEFT JOIN products AS p ON p.sku = o.sku
LEFT JOIN customers AS c ON c.customer_id = o.customer_id;

CREATE OR REFRESH MATERIALIZED VIEW gold.month_end_margin
COMMENT 'Month-end margin by ship month, shipping region, and product category. Gross margin = revenue - COGS - freight; margin_pct = gross margin / revenue.'
AS SELECT
  month,
  region,
  category,
  SUM(revenue) AS revenue,
  SUM(cogs) AS cogs,
  SUM(freight) AS freight,
  SUM(gross_margin) AS gross_margin,
  CAST(round(SUM(gross_margin) / SUM(revenue), 4) AS DECIMAL(9, 4)) AS margin_pct
FROM gold.shipment_margin_lines
GROUP BY month, region, category;
