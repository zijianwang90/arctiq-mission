-- Finance's legacy loader.
COPY INTO {prefix}kestrel_legacy.shared_db.order_lines
FROM (
  SELECT
    order_line_id,
    order_id,
    customer_id,
    CAST(order_date AS DATE) AS order_date,
    upper(trim(sku)) AS sku,
    CAST(qty_ordered AS INT) AS qty_ordered,
    CAST(unit_price AS DECIMAL(12, 2)) AS unit_price,
    current_timestamp() AS loaded_at
  FROM '/Volumes/{prefix}kestrel_legacy/shared_db/landing/order_lines/'
)
FILEFORMAT = CSV
FILES = ({files})
FORMAT_OPTIONS ('header' = 'true', 'inferSchema' = 'false');
