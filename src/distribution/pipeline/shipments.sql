-- Distribution pipeline: landing files -> silver. Implements the rules in
-- src/generator/cleaning.py, which scripts/check_silver.py uses to verify it.
-- ${landing} and ${raw_schema} are set in resources/distribution.yml. The
-- pipeline never writes to the shared schema; the publish task does that. The
-- gate target writes raw and silver tables to silver_candidate instead.

-- Bronze: every delivered event, unchanged and as text, including replays.
-- It lives in the raw schema next to the landing volume; silver holds only
-- cleaned data.
CREATE OR REFRESH STREAMING TABLE ${raw_schema}.shipment_events
COMMENT 'Shipment events exactly as delivered, one row per event, including replays and defects.'
AS SELECT *, _metadata.file_name AS source_file
FROM STREAM read_files(
  '${landing}/shipments/',
  format => 'json',
  schema => 'event_id STRING, event_time STRING, shipment_line_id STRING, shipment_id STRING,
             order_line_id STRING, sku STRING, warehouse_id STRING, ship_date STRING,
             qty_shipped STRING, freight_cost STRING'
);

-- Rule 1: keep the latest event per shipment line (event_time, then event_id).
-- Rules 3 and 4: parse the ship date and freight.
CREATE TEMPORARY VIEW latest_shipment_events AS
SELECT
  shipment_line_id,
  shipment_id,
  order_line_id,
  sku,
  warehouse_id,
  CASE
    -- A timestamp with an offset: convert to UTC before taking the date.
    WHEN ship_date LIKE '%T%' THEN date_from_unix_date(
      CAST(floor(unix_timestamp(CAST(ship_date AS TIMESTAMP)) / 86400) AS INT))
    WHEN ship_date LIKE '%/%' THEN to_date(ship_date, 'MM/dd/yyyy')
    ELSE to_date(ship_date, 'yyyy-MM-dd')
  END AS ship_date,
  CAST(qty_shipped AS INT) AS qty_shipped,
  CAST(regexp_replace(freight_cost, '[$,]', '') AS DECIMAL(12, 2)) AS freight_cost_usd,
  CAST(event_time AS TIMESTAMP) AS event_time,
  event_id
FROM (
  SELECT *
  FROM ${raw_schema}.shipment_events
  QUALIFY row_number() OVER (PARTITION BY shipment_line_id
                             ORDER BY event_time DESC, event_id DESC) = 1
);

-- Rule 2: rows with a non-positive quantity go to quarantine, not silver.
CREATE OR REFRESH MATERIALIZED VIEW shipments (
  CONSTRAINT positive_quantity EXPECT (qty_shipped > 0) ON VIOLATION DROP ROW,
  CONSTRAINT ship_date_parsed EXPECT (ship_date IS NOT NULL) ON VIOLATION FAIL UPDATE,
  CONSTRAINT freight_parsed EXPECT (freight_cost_usd IS NOT NULL) ON VIOLATION FAIL UPDATE
)
COMMENT 'Cleaned shipment lines, one row per shipment_line_id. Internal to Distribution.'
AS SELECT * FROM latest_shipment_events;

CREATE OR REFRESH MATERIALIZED VIEW shipments_quarantine
COMMENT 'Latest shipment events rejected by the cleaning rules, with the reason.'
AS SELECT *, 'non_positive_quantity' AS reason
FROM latest_shipment_events
WHERE qty_shipped <= 0;

CREATE OR REFRESH MATERIALIZED VIEW warehouses
COMMENT 'Warehouse reference data.'
AS SELECT *
FROM read_files(
  '${landing}/reference/warehouses.csv',
  format => 'csv',
  header => true,
  schema => 'warehouse_id STRING, warehouse_name STRING, city STRING, state STRING, region STRING'
);
