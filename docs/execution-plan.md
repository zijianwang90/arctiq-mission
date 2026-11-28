# Execution Plan

This plan turns the [delivery plan](delivery-plan.md) into a sequence for the one-week Mission. Design decisions and their rationale live in the [architecture notes](architecture.md). Items marked **verify** depend on Free Edition behaviour that has not been checked in the target workspace.

The brief favours a small, well-designed platform over a large one. The scope below is the minimum that proves each requirement. Anything else is a recommendation for the presentation, not a deliverable.

## What the reviewers are assessing

| Brief requirement | Demo moment | Evidence |
| --- | --- | --- |
| Deterministic rebuild of platform, structure, permissions | Rebuild from a clean target, then a repeat run that reports zero changes, including grants | Command log, grant reconciliation report before and after |
| Independent ownership; Finance uses only what Distribution shares | Finance test user reads `shared.shipments_v1` and is denied on `silver.shipments` | Saved query output and screenshot as the Finance principal |
| Data model and messy synthetic data | One seed regenerates identical files; each defect lands in a cleaned row or in quarantine | Model diagram, defect manifest, quarantine counts that match the manifest |
| Version, test, deploy transformations | A pull request runs tests and the contract gate; a merge to `main` deploys | GitHub Actions runs, bundle deploy output |
| Prevent a repeat of the incident | A renamed public column fails the gate and the pull request cannot merge; the month-end report returns the baseline totals | Failed required check, unchanged report totals |
| Plain-English Finance questions with verified answers | Ask Genie a question and compare with the reference result | Rerunnable evaluation file and its results |

## Scope

**In scope**

- Distribution: `warehouses` and `shipments`, published through `shared.shipments_v1`.
- Finance: `customers`, `products`, `order_lines`, and the `gold.month_end_margin` report.
- Four defect types (see below), quarantine tables, and reference answers.
- Grant reconciliation, the contract gate as a required check, and a Genie evaluation set.

**Stretch or recommendation only**

- Inventory snapshots. Finance does not use them and they add nothing to the demo.
- A `shipments_v2` migration. Explain the versioning rule instead of building it.
- A scheduled freshness and report check with alerts. Present it as the detection layer for a full rollout.

## Proposed design

### Tooling

| Concern | Choice | Reason |
| --- | --- | --- |
| Deployment | Databricks Asset Bundles with the existing `dev` and `ci` targets | `dev` deploys to the operator's workspace folder for iteration. `ci` deploys as service principals and hosts the demo. A `catalog_prefix` bundle variable keeps the two apart, because development mode only prefixes job and pipeline names, not catalogs. |
| One-time administration | `scripts/bootstrap_admin.sh` using the Databricks CLI, run once by the workspace administrator | Groups, group membership, and service principals cannot be created with SQL or bundles. The script is version-controlled and idempotent, and its run is recorded as an administrator step. |
| Schemas, volumes, grants | `src/platform/*.sql` and `src/platform/grants.yaml`, applied by `scripts/reconcile_grants.py` | `GRANT` alone only adds privileges. The reconciler compares `SHOW GRANTS` with `grants.yaml`, revokes extras, grants missing privileges, and reports the changes. A second run reporting zero changes is the determinism evidence. |
| Transformations | Lakeflow Declarative Pipelines in SQL, one per domain | Expectations route bad rows to quarantine and record data-quality metrics. Pipelines stop at `silver` and `gold`. They never write to `shared`. |
| Publishing | A separate publish job that runs `CREATE OR REPLACE VIEW shared.shipments_v1` after the contract gate passes | If the pipeline created the shared view, every pipeline update would publish before any check ran. |
| Contract gate | `contracts/distribution/shipments_v1.yaml` and `scripts/check_contract.py` | See [Preventing the incident](#preventing-the-incident). |
| CI/CD | `.github/workflows/ci.yml` on pull requests, `.github/workflows/deploy.yml` on merge to `main`. A ruleset on `main` requires the contract check with no bypass. | The repository is public, so GitHub can enforce required checks. The current `databricks-deploy.yml` becomes `deploy.yml`. |
| AI interface | Genie space over `kestrel_finance.gold` | Brief names Genie. The fallback is an LLM over the same tables with the same evaluation set. |

### Identities

| Principal | Kind | Used for |
| --- | --- | --- |
| Workspace administrator | User | `bootstrap_admin.sh` only. Recorded separately from every other step. |
| `Arctiq GitHub Actions` (existing) | Service principal | Platform deployer: catalogs, schemas, volumes, grant reconciliation. |
| `kestrel-distribution-deployer` | Service principal | Owns Distribution objects, runs the Distribution pipeline and publish job. |
| `kestrel-finance-deployer` | Service principal | Owns Finance objects and runs the Finance pipeline. |
| Finance test user | User, member of `finance_analysts` | Permission checks and Genie questions. |

Per-domain service principals make domain ownership real rather than nominal: Distribution's identity cannot alter Finance objects, and the reverse. **Verify** that Free Edition allows three service principals. The fallback is one deployer with documented limits.

### Unity Catalog layout

| Catalog | Schema | Owner | Contents |
| --- | --- | --- | --- |
| `kestrel_distribution` | `raw` | Distribution deployer | Volume with generated files |
| | `silver` | Distribution deployer | Cleaned internal tables and quarantine |
| | `shared` | Distribution deployer | Published interface views only (`shipments_v1`) |
| | `shared_candidate` | Distribution deployer | Candidate views built by the contract gate |
| `kestrel_finance` | `raw`, `silver` | Finance deployer | Finance inputs, cleaned tables, quarantine |
| | `gold` | Finance deployer | Month-end margin report, the Genie surface |

Grants: the Finance deployer, `finance_engineers`, and `finance_analysts` get `USE CATALOG` on `kestrel_distribution` and `USE SCHEMA` plus `SELECT` on `shared` only. The Finance deployer also gets read access to `shared_candidate` so the gate can run the Finance query. `finance_analysts` get `SELECT` on `kestrel_finance.gold` only. Nobody outside Distribution receives privileges on `raw` or `silver`.

Free Edition allows several custom catalogs when they are created with SQL on default storage ([evidence](architecture.md#free-edition-workspace-checks)). The catalogs API without a storage root fails, so platform setup creates catalogs in SQL. **Verify** that the platform service principal can be granted `CREATE CATALOG`; otherwise `bootstrap_admin.sh` creates the catalogs and transfers ownership.

### Data model and business rules

These rules are recorded as decisions in the [architecture notes](architecture.md#data-model-decisions).

- **Distribution owns** `warehouses` (5 rows, with `region`) and `shipments` (one row per shipment line).
- **Finance owns** `customers`, `products` (SKU, category, standard unit cost), and `order_lines` (with `unit_price`).
- **Shared interface `shipments_v1`**, one row per shipment line, key `shipment_line_id`: `order_line_id`, `sku`, `warehouse_id`, `region`, `ship_date`, `qty_shipped`, `freight_cost_usd`.
- **Region** is the shipping warehouse's region, supplied by Distribution through the interface.
- **Freight** is generated at shipment-line grain, so summing it after the join cannot double-count.
- **Revenue** is recognised at shipment: `qty_shipped × unit_price`.
- **Cost** is `qty_shipped × standard_unit_cost` plus freight. No other allocation.
- **Month-end cutoff** uses `ship_date` in UTC. Single currency (USD).
- **Report** `gold.month_end_margin`: month × region × product category with revenue, COGS, freight, gross margin, and margin percentage.

Volume: 12 months, 200 SKUs, 500 customers, about 50,000 order lines.

### Synthetic data and defects

A Python generator (`src/generator/`) reads `config.yaml` (seed, date range, volumes, defect rates) and writes files locally. The rebuild uploads them to each domain's `raw` volume. It runs locally and in CI, so it can be unit-tested without Databricks.

**Determinism.** Dependencies are pinned, randomness comes only from `numpy.random.default_rng(seed)`, and the generator writes a SHA-256 hash for each output file into the manifest. A test regenerates the data and compares the hashes.

**Ground truth and defects.** The generator first builds clean ground truth, then derives the raw files from it. Every defect is either recoverable, so cleaning must reproduce the true row, or an extra row that is not part of the truth, so cleaning must quarantine it. That keeps the report and the reference answers reconcilable to the cent.

| Defect | Kind | Cleaning outcome |
| --- | --- | --- |
| Replayed shipment events (exact and late duplicates) | Extra rows | Keep one row per `shipment_line_id`, latest by event time |
| Mixed date formats | Recoverable | Parse to UTC dates |
| Freight as strings like `"$1,234.50"` | Recoverable | Cast to decimal |
| Zero or negative quantities | Extra rows | Quarantine with a reason |

The defect manifest lists each injected row. Tests assert that the quarantine table contains exactly the manifest's extra rows and that the cleaned tables equal the ground truth.

**Reference answers** (monthly revenue, COGS, freight, margin by region and category) are computed from the ground truth in pandas. That path shares the business rules with the pipelines but not their code, so it checks both the report and the Genie answers. It cannot catch a misunderstanding of the rules themselves; the rules are reviewed separately.

### Preventing the incident

The incident had three failures: a breaking change shipped, nothing checked it against consumers, and nobody was alerted. The prototype covers the first two and presents the third as a recommendation.

1. **Decouple internal and public names.** `shared.shipments_v1` is a view with an explicit column projection. Distribution can rename `silver.shipments.freight_cost` by updating the projection, and Finance sees no change.
2. **Published contracts are append-only.** `check_contract.py` compares the pull request's `shipments_v1.yaml` with the version on `main`. Removing, renaming, or retyping a column, or changing the grain key, fails regardless of what the new file says. Only nullable additions pass. Distribution therefore cannot make a breaking change by editing the contract in the same pull request.
3. **Check the candidate against the contract and the consumer.** CI builds the candidate view in `shared_candidate`, compares its `information_schema` columns with the contract, and runs Finance's month-end query against it. Any failure fails the required check.
4. **Publish only after the gate.** On merge, the publish job replaces `shared.shipments_v1`. The published view, and the Finance report, never see a failed candidate.
5. **Breaking changes need a new version.** A genuine public change ships as `shipments_v2` alongside v1, and v1 is removed after Finance migrates. This is explained, not built.

In a multi-team repository, `CODEOWNERS` would also require Finance approval for contract changes. The demo uses one GitHub account, which cannot approve its own pull request, so the append-only rule in CI is the enforced control and `CODEOWNERS` is presented as a recommendation.

The demo shows two pull requests: a compatible internal rename that passes and merges, and a public rename that fails the required check while the report stays unchanged.

### Finance AI questions

- Genie space over `kestrel_finance.gold` only, with table and column descriptions, metric definitions in the instructions, and a few trusted example SQL queries. The Finance test user needs `CAN USE` on the SQL warehouse.
- `tests/ai_eval/questions.yaml` holds 8 to 10 questions, each with its reference value from the generator and a tolerance. Examples: "What was gross margin in March by region?", "Which product category had the lowest margin percentage in Q2?", and "How much did freight cost us last month?".
- `scripts/run_ai_eval.py` sends each question through the Genie Conversation API and reports pass or fail (**verify** API availability; otherwise record answers from the Genie UI in the same file).
- Report every result, including wrong or ambiguous answers. Do not tune questions to hide failures; they are the material for the "where AI didn't help" discussion.

### Repository layout

```
databricks.yml                 bundle definition, targets, catalog_prefix variable
resources/                     jobs and pipelines
src/platform/                  schema and volume SQL, grants.yaml
src/generator/                 synthetic data generator and config.yaml
src/distribution/              pipeline SQL and shared view SQL
src/finance/                   pipeline SQL and report SQL
contracts/                     data contracts
scripts/                       bootstrap_admin.sh, rebuild, reconcile_grants, check_contract, run_ai_eval
tests/                         generator, cleaning, contract, report, AI eval
.github/workflows/             ci.yml (pull requests), deploy.yml (main)
docs/                          architecture, plans, runbook, AI log, diagrams
```

## Schedule

Day 1 is largely complete. See the [workspace evidence](architecture.md#free-edition-workspace-checks).

| Day | Work | Exit criterion |
| --- | --- | --- |
| 1 | Free Edition spike. GitHub repository. Data model and business rules. | Done except the open checklist items below |
| 2 | Finish the spike items. `bootstrap_admin.sh`, platform SQL, `grants.yaml`, `reconcile_grants.py`, `catalog_prefix` variable. Generator with seed, manifest, hashes, and reference answers. Start `docs/ai-log.md`. | Rebuild from a clean target; a second run reports zero changes; generator tests pass locally |
| 3 | Distribution pipeline (raw to silver), publish job, Finance pipeline (raw to silver to gold), quarantine tables. | Report totals equal the reference answers; quarantine matches the manifest |
| 4 | Contract YAML, `check_contract.py`, `ci.yml`, `deploy.yml`, ruleset on `main`. Two rename pull requests. | Breaking rename fails and cannot merge; compatible rename merges; report unchanged |
| 5 | Genie space, instructions, trusted queries, evaluation set and runner. | Evaluation results recorded, including failures |
| 6 | Clean rebuild twice, permission checks as the Finance test user, diagrams, slides, runbook commands. | Demo runbook filled with real commands and outputs |
| 7 | Full rehearsal, fixes, evidence. Confirm the GitHub link with the reviewers. | Rehearsal evidence recorded |

### Remaining spike checklist

Record each result, and any fallback, in the architecture notes.

- [ ] Grant `CREATE CATALOG` to the platform service principal and create a catalog as that principal.
- [ ] Create workspace groups and add the Finance test user to `finance_analysts`.
- [ ] Create two more service principals and transfer catalog ownership to one of them.
- [ ] Save output for the Finance test user's successful read of a shared view.
- [ ] Run a Lakeflow Declarative Pipeline with expectations on serverless compute.
- [ ] Create a Genie space and call the Genie Conversation API.
- [ ] Check compute quotas that could limit rehearsal.

Done so far: two custom catalogs (via SQL), schema, and volume; Finance test user denied on an internal schema; local CLI authentication; bundle deployment and serverless job from the CLI and from GitHub Actions as a non-admin service principal.

## Risks and fallbacks

| Risk | Fallback |
| --- | --- |
| The platform principal cannot create catalogs | The administrator script creates the catalogs and transfers ownership to the domain principals. |
| Only one service principal is allowed | One deployer with domain ownership assigned to groups. Document that domain isolation then rests on group grants, not identities. |
| Genie API unavailable | Record answers from the Genie UI in the same evaluation file. |
| Serverless quota slows iteration | Keep data small; test the generator, contract check, and reference answers locally with pytest; save rehearsal outputs early. |
| CI client secret expires on December 12, 2026 at 03:03 UTC | Rotate before the presentation if it falls after that date. |
| Time overrun | Keep the rebuild, permissions, gate failure, and one verified Genie answer. Cut the remaining evaluation questions and the compatible-rename pull request first. |

## Presentation outline

1. Kestrel's problem: backlog, ownership, the nine-day incident.
2. Architecture: central platform versus domain ownership, identities, the sharing boundary, and the catalog layout.
3. Data model and business rules, including the calls made where the brief was ambiguous.
4. Live demo following the [demo runbook](demo-runbook.md).
5. Where AI helped and where it did not, drawn from `docs/ai-log.md` and the Genie evaluation.
6. Recommendations for a full workspace: account-level groups through SCIM, GitHub OIDC federation instead of client secrets, `CODEOWNERS` across teams, `shipments_v2`-style versioning, scheduled freshness and report checks with alerts, lineage in system tables for impact analysis, Lakehouse Monitoring, and Delta Sharing across workspaces.
