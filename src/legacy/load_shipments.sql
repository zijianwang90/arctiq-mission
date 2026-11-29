-- Distribution's legacy loader. {freight_column} is freight_cost in loader v1
-- and freight_cost_usd in loader v2, the release that renamed the column.
-- mergeSchema lets a new column into the shared table without any check.
COPY INTO {prefix}kestrel_legacy.shared_db.shipments
FROM (
  SELECT
    event_id,
    CAST(event_time AS TIMESTAMP) AS event_time,
    shipment_line_id,
    shipment_id,
    order_line_id,
    sku,
    warehouse_id,
    CASE
      WHEN ship_date LIKE '%T%' THEN date_from_unix_date(
        CAST(floor(unix_timestamp(CAST(ship_date AS TIMESTAMP)) / 86400) AS INT))
      WHEN ship_date LIKE '%/%' THEN to_date(ship_date, 'MM/dd/yyyy')
      ELSE to_date(ship_date, 'yyyy-MM-dd')
    END AS ship_date,
    CAST(qty_shipped AS INT) AS qty_shipped,
    CAST(regexp_replace(freight_cost, '[$,]', '') AS DECIMAL(12, 2)) AS {freight_column},
    current_timestamp() AS loaded_at
  FROM '/Volumes/{prefix}kestrel_legacy/shared_db/landing/shipments/'
)
FILEFORMAT = JSON
FILES = ({files})
FORMAT_OPTIONS ('primitivesAsString' = 'true')
COPY_OPTIONS ('mergeSchema' = 'true');
