// The data model slide: the tables each domain owns, their grain, and the
// joins between them. Columns are the ones the report and the joins use;
// tests/js/model.test.js keeps them equal to the contract and the pipeline SQL.
// Owners follow src/platform/grants.yaml: the platform owns the published view.

const col = (name, role) => (role ? { name, role } : { name });

export const MODEL = {
  tables: [
    {
      name: "distribution.silver.shipments",
      owner: "distribution",
      grain: "shipment_line_id",
      note: "Cleaned shipment events, latest per line",
      columns: [col("shipment_line_id", "key"), col("order_line_id"), col("sku"), col("warehouse_id"),
        col("ship_date"), col("qty_shipped"), col("freight_cost_usd")],
    },
    {
      name: "distribution.silver.warehouses",
      owner: "distribution",
      grain: "warehouse_id",
      note: "Reference data",
      columns: [col("warehouse_id", "key"), col("region")],
    },
    {
      name: "distribution.shared.shipments_v1",
      owner: "platform",
      grain: "shipment_line_id",
      note: "Published view, fixed by the contract",
      columns: [col("shipment_line_id", "key"), col("order_line_id", "join"), col("sku"), col("warehouse_id"),
        col("region"), col("ship_date"), col("qty_shipped"), col("freight_cost")],
    },
    {
      name: "finance.silver.order_lines",
      owner: "finance",
      grain: "order_line_id",
      note: "Cleaned order lines",
      columns: [col("order_line_id", "key"), col("customer_id"), col("sku"), col("unit_price")],
    },
    {
      name: "finance.silver.products",
      owner: "finance",
      grain: "sku",
      note: "Reference data",
      columns: [col("sku", "key"), col("category"), col("standard_unit_cost")],
    },
    {
      name: "finance.silver.customers",
      owner: "finance",
      grain: "customer_id",
      note: "Reference data",
      columns: [col("customer_id", "key"), col("segment")],
    },
    {
      name: "finance.gold.shipment_margin_lines",
      owner: "finance",
      grain: "shipment_line_id",
      note: "One row per shipped line; Genie's detail table",
      columns: [col("shipment_line_id", "key"), col("month"), col("region"), col("category"), col("segment"),
        col("revenue"), col("cogs"), col("freight"), col("gross_margin")],
    },
    {
      name: "finance.gold.month_end_margin",
      owner: "finance",
      grain: "month, region, category",
      note: "The month-end report",
      columns: [col("month", "key"), col("region", "key"), col("category", "key"), col("revenue"), col("cogs"),
        col("freight"), col("gross_margin"), col("margin_pct")],
    },
  ],
  joins: [
    { from: { table: "distribution.silver.shipments", column: "warehouse_id" },
      to: { table: "distribution.silver.warehouses", column: "warehouse_id" }, note: "region of the shipping warehouse" },
    { from: { table: "distribution.shared.shipments_v1", column: "order_line_id" },
      to: { table: "finance.silver.order_lines", column: "order_line_id" }, note: "the only cross-domain join" },
    { from: { table: "finance.silver.order_lines", column: "sku" },
      to: { table: "finance.silver.products", column: "sku" }, note: "cost and category" },
    { from: { table: "finance.silver.order_lines", column: "customer_id" },
      to: { table: "finance.silver.customers", column: "customer_id" }, note: "segment" },
  ],
  rules: [
    ["Revenue", "qty_shipped × unit_price, recognised on ship_date (UTC)"],
    ["COGS", "qty_shipped × standard_unit_cost"],
    ["Freight", "per shipment line, so summing after the join cannot double-count"],
    ["Gross margin", "revenue − COGS − freight; margin_pct = Σ margin ÷ Σ revenue"],
  ],
};
