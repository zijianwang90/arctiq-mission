# Execution Plan

This plan turns the [delivery plan](delivery-plan.md) into a day-by-day sequence for the one-week Mission. It proposes concrete tools, object names, and business rules. Items marked **verify** depend on Databricks Free Edition behaviour that has not yet been checked in the target workspace.

## What the reviewers are assessing

The brief scores judgement more than volume. Each requirement maps to one demo moment:

| Brief requirement | Demo moment | Evidence |
| --- | --- | --- |
| Deterministic rebuild of platform, structure, permissions | Teardown and `rebuild` from a clean target, then a repeat run with no diff | Command log, object and grant listing before and after |
| Independent ownership; Finance uses only what Distribution shares | Finance user reads `shared.shipments_v1` and is denied on `silver.shipments` | Query results as the Finance principal |
| Data model and messy synthetic data | One seed regenerates the data; defects land in quarantine with a reason | Model diagram, defect manifest, quarantine counts that match the manifest |
| Version, test, deploy transformations | Pull request runs tests and the contract gate; merge deploys the bundle | GitHub Actions runs, bundle deploy output |
| Prevent a repeat of the incident | A renamed public column fails the gate; the month-end report still returns the baseline totals | Failed CI run, unchanged report totals |
| Plain-English Finance questions with verified answers | Ask Genie a question and compare with the reference result | Rerunnable evaluation file and its results |

## Proposed design

### Tooling

| Concern | Choice | Reason |
| --- | --- | --- |
| Infrastructure and deployment | Databricks Asset Bundles (`databricks.yml`) with `dev` and `demo` targets | Native, declarative, and runs from the CLI and GitHub Actions. Terraform needs account-level APIs that Free Edition may not expose. |
| Catalog objects and grants | Idempotent SQL setup scripts run by a bundle job | Rerunnable `CREATE ... IF NOT EXISTS` and `GRANT` statements keep the rebuild repeatable. |
| Transformations | Lakeflow Declarative Pipelines in SQL, one pipeline per domain | Expectations give quarantine and data-quality metrics without extra tooling. |
| Contract gate | Contract YAML plus a Python check (`scripts/check_contract.py`) run in CI and as the first task of the publish job | Keeps the gate explicit and easy to explain. dbt model contracts were considered but would add a second transformation engine. |
| CI/CD | GitHub Actions: tests and contract gate on pull requests, `bundle deploy` and publish on merge to `main` | Version history and reviews live on GitHub.com as the brief requires. |
| AI interface | Genie space over the curated Finance tables | Brief names Genie. The fallback is an LLM over the same curated tables with the same evaluation set. |

### Unity Catalog layout

| Catalog | Schema | Owner group | Contents |
| --- | --- | --- | --- |
| `kestrel_distribution` | `raw` | `distribution_engineers` | Volume with generated files |
| | `silver` | `distribution_engineers` | Cleaned internal tables and quarantine |
| | `shared` | `distribution_engineers` | Published interface views only (`shipments_v1`) |
| `kestrel_finance` | `raw`, `silver` | `finance_engineers` | Finance inputs, cleaned tables, quarantine |
| | `gold` | `finance_engineers` | Month-end margin model and report tables, the Genie surface |
| `kestrel_platform` | `governance` | `platform_admins` | Contract registry, release log, freshness checks |

Grants: `finance_engineers` and `finance_analysts` get `USE CATALOG` on `kestrel_distribution` and `USE SCHEMA` plus `SELECT` on `shared` only. `finance_analysts` get `SELECT` on `kestrel_finance.gold` only. Nobody outside Distribution receives privileges on `raw` or `silver`. A `--prefix` setting namespaces every catalog so CI and rehearsal runs do not touch the demo objects (**verify** that Free Edition allows creating several catalogs; if not, use one catalog with domain-prefixed schemas).

### Data model and business rules

These rules resolve the open questions in the [architecture notes](architecture.md). Record them there once agreed.

- **Distribution owns** `warehouses` (about 5), `inventory_snapshots` (daily, warehouse × SKU), and `shipments` (one row per shipment line).
- **Finance owns** `customers`, `products` (SKU, category, list price, standard unit cost), and `order_lines`.
- **Shared interface `shipments_v1`**, grain one row per shipment line, key `shipment_line_id`: `order_line_id`, `sku`, `warehouse_id`, `region`, `ship_date`, `qty_shipped`, `freight_cost_usd`.
- **Revenue** is recognised at shipment: `qty_shipped × unit_price` from the order line.
- **Cost** is `qty_shipped × standard_unit_cost` (COGS) plus the shipment's freight cost. No other allocation.
- **Month-end cutoff** uses `ship_date` in UTC. Single currency (USD).
- **Report** `gold.month_end_margin`: month × region × product category with revenue, COGS, freight, gross margin, and margin percentage.

Volume: about 12 months, 200 SKUs, 500 customers, and 50,000 order lines, small enough for Free Edition serverless.

### Synthetic data and defects

A Python generator (`src/generator/`) reads `config.yaml` (seed, date range, volumes, defect rates) and writes CSV and JSON files to the `raw` volume. It also writes a **defect manifest** listing each injected defect, so the tests assert that cleaning outcomes match exactly.

| Defect | Cleaning outcome |
| --- | --- |
| Replayed shipment events (exact and late duplicates) | Keep the latest record per `shipment_line_id` |
| Mixed date formats and time zones | Parse to UTC dates; quarantine unparseable values |
| SKU casing and whitespace | Normalise; quarantine unknown SKUs |
| Freight as strings like `"$1,234.50"` | Cast to decimal |
| Negative or zero quantities | Quarantine with a reason |
| Missing warehouse IDs | Quarantine |
| Shipments referencing unknown order lines | Kept by Distribution; flagged as unmatched in Finance reconciliation |

The generator also computes **reference answers** (monthly revenue, COGS, freight, margin by region and category) directly from its clean ground truth in pandas. That path is independent of the Databricks pipelines, so it checks both the report and the Genie answers.

### Preventing the incident

The incident had three failures: a breaking change shipped, nothing checked it against consumers, and nobody was alerted. The design addresses each one.

1. **Decouple internal and public names.** `shared.shipments_v1` is a view with an explicit column projection. Distribution can rename `silver.shipments.freight_cost` freely by updating the projection, and Finance sees no change.
2. **Gate before publishing.** `contracts/distribution/shipments_v1.yaml` records columns, types, nullability, grain key, owner, and registered consumers. On every pull request, CI deploys the candidate view to a staging schema, compares its `information_schema` columns with the contract, and runs Finance's month-end query against the candidate. Any mismatch fails the check, and the published view is replaced only after the gate passes.
3. **Version breaking changes.** A genuine public change ships as `shipments_v2` alongside v1. Finance migrates, then v1 is removed after a deprecation window recorded in the contract.
4. **Detect anything that slips through.** A scheduled job in `kestrel_platform.governance` checks freshness, row counts, and the Finance report query daily, and the job fails with an email notification. Detection drops from nine days to one run.

The demo shows three scenarios: a compatible internal rename that passes, a public rename that fails the gate with v1 and the report unchanged, and the v2 path.

### Finance AI questions

- Genie space over `kestrel_finance.gold` only, with table and column descriptions, metric definitions in the instructions, and a few trusted example SQL queries.
- `tests/ai_eval/questions.yaml` holds 8 to 10 questions, each with its reference value from the generator and a tolerance. Examples: "What was gross margin in March by region?", "Which product category had the lowest margin percentage in Q2?", and "How much did freight cost us last month?".
- `scripts/run_ai_eval.py` sends each question through the Genie Conversation API, extracts the result, and reports pass or fail (**verify** API availability on Free Edition; otherwise capture answers manually with the same file).
- Include at least one question Genie gets wrong or answers ambiguously, and show how the evaluation catches it. This supports the "where AI didn't help" discussion.

### Repository layout

```
databricks.yml                 bundle definition and targets
resources/                     jobs and pipelines
src/platform/                  catalog, schema, and grant SQL
src/generator/                 synthetic data generator and config.yaml
src/distribution/              pipeline SQL and shared views
src/finance/                   pipeline SQL and report SQL
contracts/                     data contracts and consumer registry
scripts/                       rebuild, teardown, contract check, AI evaluation
tests/                         generator, cleaning, contract, report, AI eval
.github/workflows/             ci.yml (pull requests), deploy.yml (main)
docs/                          architecture, plans, runbook, AI log, diagrams
```

## Schedule

| Day | Work | Exit criterion |
| --- | --- | --- |
| 1 | **Free Edition spike** (see checklist below). Create the GitHub repository. Agree the data model, the contract for `shipments_v1`, and the business rules. Start `docs/ai-log.md`. | Open questions in the architecture notes answered or given a fallback |
| 2 | Generator with seed, defect manifest, and reference answers. Bundle skeleton, platform SQL, `rebuild` and `teardown` scripts. | `rebuild` creates catalogs, groups' grants, volumes, and raw data from a clean target |
| 3 | Distribution pipeline (raw to silver to `shared.shipments_v1`) and Finance pipeline (raw to silver to gold). Quarantine tables. | Report totals reconcile with the reference answers |
| 4 | Contract YAML, `check_contract.py`, CI workflow, deploy workflow, freshness job. Prepare the three rename scenarios as branches or pull requests. | Breaking-rename pull request fails; compatible one passes; report unchanged |
| 5 | Genie space, instructions, trusted queries, evaluation set and runner. | Evaluation results recorded, including any failures |
| 6 | Clean rebuild twice, permission tests as the Finance principal, architecture and data-model diagrams, slides, runbook commands. | Demo runbook filled with real commands and outputs |
| 7 | Full rehearsal, fix issues, record evidence, share the GitHub link. | Link shared; rehearsal evidence recorded |

Days 2 and 3 can run in parallel (platform versus generator and pipelines) once the Day 1 contract is fixed, as described in [AGENTS.md](../AGENTS.md).

### Day 1 spike checklist

Record each result, and any fallback, in the architecture notes.

- [ ] Create catalogs, schemas, and volumes. Check whether more than one catalog is allowed.
- [ ] Invite a second user (a separate email) and create workspace groups. Check whether a service principal can be created.
- [x] Run a query as the second user to confirm a `SELECT` denial is enforced. See [workspace evidence](architecture.md#free-edition-workspace-checks).
- [x] Authenticate the local Databricks CLI with OAuth and verify workspace access. See [workspace evidence](architecture.md#free-edition-workspace-checks).
- [x] Deploy and run a minimal serverless job from the local CLI. See [workspace evidence](architecture.md#free-edition-workspace-checks).
- [x] Deploy the bundle from GitHub Actions with a non-admin service principal. See [workspace evidence](architecture.md#free-edition-workspace-checks).
- [ ] Run a Lakeflow Declarative Pipeline with expectations on serverless compute.
- [ ] Create a Genie space and call the Genie Conversation API.
- [ ] Check job schedules, email notifications, and any compute quota that limits rehearsal.

## Risks and fallbacks

| Risk | Fallback |
| --- | --- |
| Only one user can be tested | Show grants through `SHOW GRANTS` and `information_schema`, test the denial with a second personal account if possible, and explain the full-workspace approach (account groups, SCIM, service principals per domain). |
| Only one catalog is allowed | One catalog with `distribution_*` and `finance_*` schemas, same grant model. |
| Genie API unavailable | Run the evaluation manually from the Genie UI and record the answers in the same file. |
| Serverless quota or daily limits slow iteration | Keep data small; unit-test generator and contract check locally with pytest; save rehearsal outputs early. |
| Time overrun | Cut the v2 migration scenario and the freshness job first. Keep the rebuild, permissions, gate failure, and one verified Genie answer. |

## Presentation outline

1. Kestrel's problem: backlog, ownership, the nine-day incident.
2. Architecture: central platform versus domain ownership, the sharing boundary, and the catalog layout.
3. Data model and business rules, including the decisions made where the brief was ambiguous.
4. Live demo following the [demo runbook](demo-runbook.md).
5. Where AI helped and where it did not, drawn from `docs/ai-log.md` and the Genie evaluation.
6. Recommendations for a full workspace: account-level groups through SCIM, service principals per domain, Delta Sharing or cross-workspace sharing, system tables and lineage for impact analysis, Lakehouse Monitoring, and a contract registry across all domains.
