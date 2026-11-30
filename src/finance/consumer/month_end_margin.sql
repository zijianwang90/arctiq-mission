-- Finance's consumer test for Distribution's shipment interface.
--
-- The month-end margin report, computed the same way as gold.month_end_margin
-- in src/finance/pipeline/margin.sql, over whichever version of the interface
-- {shipments} names. The contract gate runs it against the candidate and the
-- published version and requires identical results, so a change in
-- Distribution cannot alter Finance's report without Finance noticing.
-- unmatched counts lines Finance's pipeline would reject (no order line or
-- product), which would fail its FAIL UPDATE expectations.
SELECT
  date_format(s.ship_date, 'yyyy-MM') AS month,
  s.region,
  p.category,
  count(*) AS lines,
  count_if(o.order_line_id IS NULL OR p.sku IS NULL) AS unmatched,
  SUM(s.qty_shipped * o.unit_price) AS revenue,
  SUM(s.qty_shipped * p.standard_unit_cost) AS cogs,
  SUM(s.freight_cost) AS freight,
  SUM(s.qty_shipped * o.unit_price - s.qty_shipped * p.standard_unit_cost - s.freight_cost)
    AS gross_margin
FROM {shipments} AS s
LEFT JOIN {prefix}kestrel_finance.silver.order_lines AS o ON o.order_line_id = s.order_line_id
LEFT JOIN {prefix}kestrel_finance.silver.products AS p ON p.sku = o.sku
GROUP BY date_format(s.ship_date, 'yyyy-MM'), s.region, p.category
