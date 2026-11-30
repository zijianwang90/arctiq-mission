-- Platform structure for the new system. Idempotent: every statement can rerun.
-- {prefix} is the bundle variable catalog_prefix for the target.
-- Ownership and grants are applied separately by the grant reconciler (step 7).

-- Distribution domain
CREATE CATALOG IF NOT EXISTS {prefix}kestrel_distribution
  COMMENT 'Distribution domain: warehouses and shipments. Owned by Distribution.';
CREATE SCHEMA IF NOT EXISTS {prefix}kestrel_distribution.raw
  COMMENT 'Landing files as delivered. Internal to Distribution.';
CREATE VOLUME IF NOT EXISTS {prefix}kestrel_distribution.raw.landing
  COMMENT 'shipments/<arrival date>.jsonl and reference/warehouses.csv';
CREATE SCHEMA IF NOT EXISTS {prefix}kestrel_distribution.silver
  COMMENT 'Cleaned tables and quarantine. Internal to Distribution.';
CREATE SCHEMA IF NOT EXISTS {prefix}kestrel_distribution.shared
  COMMENT 'Published interface views. The only schema other domains may read.';
CREATE SCHEMA IF NOT EXISTS {prefix}kestrel_distribution.silver_candidate
  COMMENT 'Raw and silver tables built from a pull request by the contract gate. Internal to Distribution.';
CREATE SCHEMA IF NOT EXISTS {prefix}kestrel_distribution.shared_candidate
  COMMENT 'Candidate interface views built by the contract gate before publishing.';

-- Finance domain
CREATE CATALOG IF NOT EXISTS {prefix}kestrel_finance
  COMMENT 'Finance domain: customers, products, order lines, margin reporting. Owned by Finance.';
CREATE SCHEMA IF NOT EXISTS {prefix}kestrel_finance.raw
  COMMENT 'Landing files as delivered. Internal to Finance.';
CREATE VOLUME IF NOT EXISTS {prefix}kestrel_finance.raw.landing
  COMMENT 'order_lines/<order date>.csv and reference/customers.csv, products.csv';
CREATE SCHEMA IF NOT EXISTS {prefix}kestrel_finance.silver
  COMMENT 'Cleaned tables and quarantine. Internal to Finance.';
CREATE SCHEMA IF NOT EXISTS {prefix}kestrel_finance.gold
  COMMENT 'Month-end margin reporting. Read by Finance analysts and Genie.';
