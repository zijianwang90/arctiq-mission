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
- Five defect types across both domains (see below), quarantine tables, and reference answers.
- Grant reconciliation, the contract gate as a required check, and a Genie evaluation set.
- A legacy baseline that reproduces the incident before the new platform prevents it.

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
| Finance test user | User, member of `finance_analysts`, and of `finance_engineers` for the engineer check | Permission checks and Genie questions. |

Per-domain service principals make domain ownership real rather than nominal: Distribution's identity cannot alter Finance objects, and the reverse. **Verify** that Free Edition allows three service principals. The fallback is one deployer with documented limits.

### Unity Catalog layout

| Catalog | Schema | Owner | Contents |
| --- | --- | --- | --- |
| `kestrel_distribution` | `raw` | Distribution deployer | `landing` volume with delivered files, and `shipment_events`: every delivered event as text (bronze) |
| | `silver` | Distribution deployer | Cleaned internal tables and quarantine |
| | `shared` | Distribution deployer | Published interface views only (`shipments_v1`) |
| | `shared_candidate` | Distribution deployer | Candidate views built by the contract gate |
| `kestrel_finance` | `raw` | Finance deployer | `landing` volume, and `order_lines`: every delivered order line as text (bronze) |
| | `silver` | Finance deployer | Cleaned order lines, products, customers |
| | `gold` | Finance deployer | Month-end margin report, the Genie surface |

Grants: the Finance deployer, `finance_engineers`, and `finance_analysts` get `USE CATALOG` on `kestrel_distribution` and `USE SCHEMA` plus `SELECT` on `shared` only. The Finance deployer also gets read access to `shared_candidate` so the gate can run the Finance query. `finance_analysts` get `SELECT` on `kestrel_finance.gold` only. Nobody outside Distribution receives privileges on `raw` or `silver`.

Free Edition allows several custom catalogs when they are created with SQL on default storage ([evidence](architecture.md#free-edition-workspace-checks)). The catalogs API without a storage root fails, so platform setup creates catalogs in SQL. **Verify** that the platform service principal can be granted `CREATE CATALOG`; otherwise `bootstrap_admin.sh` creates the catalogs and transfers ownership.

### Data model and business rules

These rules are recorded as decisions in the [architecture notes](architecture.md#data-model-decisions).

- **Distribution owns** `warehouses` (5 rows, with `region`) and `shipments` (one row per shipment line).
- **Finance owns** `customers`, `products` (SKU, category, standard unit cost), and `order_lines` (with `unit_price`).
- **Shared interface `shipments_v1`**, one row per shipment line, key `shipment_line_id`: `order_line_id`, `sku`, `warehouse_id`, `region`, `ship_date`, `qty_shipped`, `freight_cost`. The public freight column keeps the legacy name, so the new platform's demo replays exactly the rename that caused the incident (`freight_cost` to `freight_cost_usd`).
- **Region** is the shipping warehouse's region, supplied by Distribution through the interface.
- **Freight** is generated at shipment-line grain, so summing it after the join cannot double-count.
- **Revenue** is recognised at shipment: `qty_shipped × unit_price`.
- **Cost** is `qty_shipped × standard_unit_cost` plus freight. No other allocation.
- **Month-end cutoff** uses `ship_date` in UTC. Single currency (USD).
- **Report** `gold.month_end_margin`: month × region × product category with revenue, COGS, freight, gross margin, and margin percentage.

Volume: 12 months, 200 SKUs, 500 customers, about 50,000 order lines.

### Synthetic data and defects

**Status: implemented.** The generator (`src/generator/`) reads `config.toml` (seed, date range, volumes, defect rates) and writes files to `data/generated/`. The rebuild uploads them to each domain's `raw` volume. It runs locally and in CI, so it is tested without Databricks.

```sh
uv run kestrel-generate     # writes data/generated/ in about one second
uv run pytest               # 15 tests
```

**Determinism.** The generator uses only the Python standard library. All randomness is built on `random.Random(seed).random()`, the one sequence Python guarantees across versions; `randint`, `choice`, and `shuffle` are not guaranteed, and NumPy's streams can change between releases. Amounts are integer cents and the code avoids `pow`, `exp`, and other platform math functions. Ground truth and defects draw from separate streams, so changing a defect rate does not change the truth or the reference answers. The manifest records a SHA-256 checksum for every file, and a test compares them with the committed `src/generator/expected_checksums.json`. The checksums matched on Python 3.11, 3.12, and 3.13.

**Ground truth and defects.** The generator first builds clean ground truth, then derives the raw files from it. Every defect is either recoverable, so cleaning must reproduce the true row, or an extra row that is not part of the truth, so cleaning must quarantine it. That keeps the report and the reference answers reconcilable to the cent.

| Domain | Defect | Kind | Cleaning outcome |
| --- | --- | --- | --- |
| Distribution | Replayed shipment events: exact copies, and stale earlier versions with the wrong quantity and freight | Extra rows | Keep one event per `shipment_line_id`, latest by `event_time` |
| Distribution | `ship_date` as `MM/DD/YYYY`, or as a local timestamp with an offset such as `2024-12-31T21:09:00-07:00` | Recoverable | Parse; convert timestamps to UTC before taking the date. Reading the local date gives the wrong day and, on the first of a month, the wrong month. |
| Distribution | Freight as strings like `"$1,234.50"` | Recoverable | Strip symbols and cast to decimal |
| Distribution | Extra events with zero or negative quantity | Extra rows | Quarantine with reason `non_positive_quantity` |
| Finance | Order-line SKU in lower case or padded with spaces | Recoverable | Trim and upper-case |

Deduplication runs before the quantity rule. `data/generated/defects.csv` lists every injected defect with its raw value, expected value, and expected outcome. `tests/generator/cleaning_spec.py` implements the cleaning rules in Python, and the tests prove that they reproduce the ground truth exactly and quarantine exactly the listed rows. The pipelines must match that specification.

With the default seed, the 56,337 true shipment lines become 59,187 raw events, and 11,553 defects are recorded. Annual revenue is 56,879,101.56 USD and gross margin 21,686,529.63 USD. Margin ranges from 23.6% for Power Tools to 45.6% for Fasteners.

**Reference answers** (`reference/month_end_margin.csv` by month, region, and category, and `reference/monthly_totals.csv`) are computed from the ground truth. That path shares the business rules with the pipelines but not their code, so it checks both the report and the Genie answers. It cannot catch a misunderstanding of the rules themselves; the rules are reviewed separately.

### Legacy baseline: reproducing the incident

The demo opens with Kestrel's current setup and reproduces the incident, then replays the same change on the new platform. Both run in the same Databricks workspace on the same generated data, so the contrast shows a difference in design, not in technology.

| Object | Legacy behaviour |
| --- | --- |
| `kestrel_legacy.shared_db` | One schema that both teams write to. Both groups have full privileges on it. |
| `shipments` | Distribution appends daily loads directly, with schema evolution enabled. There is no interface layer. |
| `order_lines`, `products` | Loaded by Finance into the same schema. |
| `month_end_report` | Finance's report query reads `shipments` directly and sums `freight_cost`. |

**The incident.** From a cutover date, Distribution's loader writes `freight_cost_usd` instead of `freight_cost`. Schema evolution adds the new column, the old column is `NULL` for every new row, and `SUM(freight_cost)` ignores `NULL` values. The report keeps running without an error, but freight after the cutover is missing and gross margin is overstated. With a December 1 cutover, December freight of 98,357.68 USD disappears from the report. The page shows the legacy report next to the reference answer so the gap is visible, and explains why no alert fired: nothing failed.

A rename that made the report fail would be noticed the same day. The silent version matches the brief's nine days and is the more realistic failure for an appending loader with schema evolution. **Verify** that `COPY INTO` with `mergeSchema` on Free Edition produces this behaviour.

The legacy objects are built by `src/legacy/` from the generator output, with `scripts/legacy_reset.sh` to restore the baseline and `scripts/legacy_rename.sh` to apply the cutover. They are demo scaffolding, not part of the platform, and the platform never reads them.

### Preventing the incident

The incident had three failures: a breaking change shipped, nothing checked it against consumers, and nobody was alerted. The prototype covers the first two and presents the third as a recommendation.

1. **Decouple internal and public names.** `shared.shipments_v1` is a view with an explicit column projection. Distribution can rename `silver.shipments.freight_cost` by updating the projection, and Finance sees no change.
2. **Published contracts are append-only.** `check_contract.py` compares the pull request's `shipments_v1.yaml` with the version on `main`. Removing, renaming, or retyping a column, or changing the grain key, fails regardless of what the new file says. Only nullable additions pass. Distribution therefore cannot make a breaking change by editing the contract in the same pull request.
3. **Check the candidate against the contract and the consumer.** The `workspace contract gate` CI job deploys the pull request to the `gate` target, rebuilds Distribution's silver tables into `silver_candidate`, builds the candidate view in `shared_candidate`, compares its `information_schema` columns with the contract, checks grain uniqueness and nulls, and runs Finance's month-end query against the candidate and the published view. Any difference fails the required check.
4. **Publish only after the gate.** On merge, the publish job replaces `shared.shipments_v1`. The published view, and the Finance report, never see a failed candidate.
5. **Breaking changes need a new version.** A genuine public change ships as `shipments_v2` alongside v1, and v1 is removed after Finance migrates. This is explained, not built.

In a multi-team repository, `CODEOWNERS` would also require Finance approval for contract changes. The demo uses one GitHub account, which cannot approve its own pull request, so the append-only rule in CI is the enforced control and `CODEOWNERS` is presented as a recommendation.

The demo shows two pull requests: a compatible internal rename that passes and merges, and a public rename that fails the required check while the report stays unchanged.

### Finance AI questions

- Genie space over `kestrel_finance.gold` only, with table descriptions, metric definitions in the instructions, and a few trusted example SQL queries. The Finance test user needs `CAN USE` on the SQL warehouse.
- `tests/ai_eval/questions.yaml` holds 8 to 10 questions, each with its reference value from the generator and a tolerance. Examples: "What was gross margin in March by region?", "Which product category had the lowest margin percentage in Q2?", and "How much did freight cost us last month?".
- `scripts/run_ai_eval.py` sends each question through the Genie Conversation API and reports pass or fail (**verify** API availability; otherwise record answers from the Genie UI in the same file).
- Report every result, including wrong or ambiguous answers. Do not tune questions to hide failures; they are the material for the "where AI didn't help" discussion.

### Repository layout

```
databricks.yml                 bundle definition, targets, catalog_prefix variable
resources/                     jobs and pipelines
src/platform/                  schema and volume SQL, grants.yaml
src/generator/                 synthetic data generator, config.toml, expected checksums
src/distribution/              pipeline SQL and shared view SQL
src/finance/                   pipeline SQL and report SQL
contracts/                     data contracts
scripts/                       bootstrap_admin.sh, rebuild, reconcile_grants, check_contract, run_ai_eval
tests/                         generator, cleaning, contract, report, AI eval
.github/workflows/             ci.yml (pull requests), deploy.yml (main)
docs/                          architecture, plans, runbook, AI log, diagrams
```

## Schedule

All steps are complete. See the [workspace evidence](architecture.md#free-edition-workspace-checks).

The data path comes first because the contract gate, the report, and Genie all depend on it. Identities and final permissions come later: grants target groups and ownership is a variable, so moving objects to service principals later is a single `ALTER ... OWNER TO` per object.

| Step | Work | Exit criterion | Status |
| --- | --- | --- | --- |
| 0 | Free Edition spike, GitHub repository, data model and business rules | Open checklist items below | Done |
| 1 | Generator with seed, defect records, checksums, and reference answers | Same seed gives identical files; tests pass | Done |
| 2 | `catalog_prefix` variable, catalog, schema, and volume SQL, `deliver_sources` job, `scripts/rebuild.py`, `scripts/advance_clock.py`, `scripts/check_report.py`, run as the administrator on `dev` | Files land in the raw volumes; a repeat run changes nothing | Done on `dev` |
| 2a | Legacy baseline: `kestrel_legacy.shared_db`, reset and rename scripts, legacy report query | Baseline report equals the reference answers; after the rename it runs without error and understates freight by the expected amount | Done on `dev` |
| 3 | Distribution pipeline (raw to silver), quarantine, publish job for `shared.shipments_v1` | Silver equals the cleaning specification; quarantine equals the injected invalid rows | Done on `dev` |
| 4 | Finance pipeline (raw to silver to gold) | Report equals the reference answers to the cent, checked automatically | Done on `dev` |
| 5 | Contract YAML, `check_contract.py`, `ci.yml`, `deploy.yml`, ruleset on `main`, two rename pull requests | Breaking rename cannot merge; compatible rename merges; report unchanged | Done: #12 merged, #13 blocked by the workspace gate |
| 6 | Genie space, instructions, trusted queries, evaluation set and runner | Results recorded, including failures | Done on `dev`: 20 of 20; on `ci` the Finance test user's question matched the reference |
| 7 | Groups, service principals, `bootstrap_admin.sh`, `grants.yaml`, `reconcile_grants.py`, ownership transfer, Finance test user checks | Repeat reconciliation reports zero changes; read and denial captured | Done on `ci`: reconciliation 0 changes; analyst and engineer checks 8 of 8 |
| 8 | Clean rebuild twice, diagrams (including a permissions diagram: who owns and who reads each catalog and schema), interactive presentation, rehearsal | Every runbook step has a real command and output | Done: two clean rebuilds of `ci` (runs 46689241899 and 46692731973); data flow, permissions, and role diagrams drawn from `grants.yaml`; all seven acts in the page; timelines recorded at `b5e9fc3`; rehearsal recorded in the runbook |
| 8a | Interactive page, first version: FastAPI backend with whitelisted actions and a read-only mode, front end without a build step, the legacy timeline recorder, slides for the challenge and the platform design | Legacy acts replay from recorded evidence; unit tests for the backend and front-end logic | Done: legacy and platform timelines, Genie results, static export |

The append-only rule in `check_contract.py` is pure logic and can be written and tested locally during steps 3 and 4. Step 7 has no dependency on steps 3 to 6 and can move earlier if useful. Record each step's commands and results as it completes.

### Remaining spike checklist

Record each result, and any fallback, in the architecture notes.

- [x] Grant `CREATE CATALOG` to the platform service principal and create a catalog as that principal.
- [x] Create groups and add the Finance test user to `finance_analysts`. Unity Catalog rejected workspace-local groups, so `bootstrap_admin.py` creates account groups.
- [x] Create two more service principals and give each domain's schemas to its deployer. The platform principal keeps the catalogs; only administrators may change a pipeline's owner, so the pipelines use `run_as`.
- [x] Save output for the Finance test user's successful read of a shared view (`check_permissions.py --target ci`, 8 of 8).
- [x] Run a Lakeflow Declarative Pipeline with expectations on serverless compute. See [workspace evidence](architecture.md#free-edition-workspace-checks).
- [x] Create a Genie space and call the Genie Conversation API.
- [x] Check compute quotas that could limit rehearsal. No quota limit was hit in two clean rebuilds of `ci` or the 24-step timeline recording (1,352 seconds); quotas were not measured directly.

Each result is recorded in the [workspace evidence](architecture.md#free-edition-workspace-checks).

## Risks and fallbacks

| Risk | Fallback |
| --- | --- |
| The platform principal cannot create catalogs | The administrator script creates the catalogs and transfers ownership to the domain principals. |
| Only one service principal is allowed | One deployer with domain ownership assigned to groups. Document that domain isolation then rests on group grants, not identities. |
| Genie API unavailable | Record answers from the Genie UI in the same evaluation file. |
| Serverless quota slows iteration | Keep data small; test the generator, contract check, and reference answers locally with pytest; save rehearsal outputs early. |
| CI client secret expires on March 6, 2027 at 15:18 UTC (rotated December 6, 2026) | Rotate with `databricks service-principal-secrets-proxy create` as administrator, update the repository secret, and delete the old secret after a deploy succeeds. |
| Time overrun | Keep the rebuild, permissions, gate failure, and one verified Genie answer. Cut the remaining evaluation questions and the compatible-rename pull request first. |

## Interactive presentation

The presentation is a web page that tells the story and runs the demo in the same place. It is built in step 8 on top of the scripts, not instead of them.

### Storyline: one timeline, two systems

The page follows Kestrel's calendar. A clock advances through the business days and the month-end report is checked against the reference answer at each stop. Slides sit between the acts and explain what was built and why.

| Act | Timeline | What the page shows |
| --- | --- | --- |
| 1. Before | January to November 2025 on the legacy baseline | Daily loads into the shared schema. Each month-end report matches the reference answer. |
| 2. Incident | December 1 to 10 | Distribution renames the freight column on December 1. The report keeps running without an error while the gap to the reference grows each day. On December 10, a carrier invoice reconciliation exposes it: nine days unnoticed. |
| Slides | | The problem, the ownership model, the architecture, the data model, and the decision behind each control. |
| 3. Migration | Back to November 30 | Rebuild the new platform from the repository and load the same history. Show ownership, the shared interface, the permission denial, and a cleaning outcome. |
| 4. Same change, new system | December 1 to 31 | The same rename arrives as a pull request and the required check blocks it. A compatible internal rename merges. The report matches the reference answer every day, and the December close is correct. |
| 5. Questions | December close | A Finance user asks Genie about the month and the page compares each answer with the reference. |
| Slides | | Where AI helped and where it did not, limits of Free Edition, and recommendations. |

Raw shipment events are uploaded as one file per arrival day, so advancing the clock means uploading the files up to that date and running the pipeline once. A jump of many days costs one pipeline run, not one per day. Each stop records the report and the reference figures for the page.

### Page mechanics

**Implemented (first version).** `web/serve.py` serves the page and a small API: `/api/timeline/legacy` reads the evidence files, and `/api/actions/<name>` runs `advance_clock` or `check_report` with validated parameters, one at a time. `--read-only` disables actions. The front end in `web/static/` has no build step; formatting, the frame sequence, and the chart are plain ES modules tested with `node --test`. `scripts/record_legacy_timeline.py` records the stops the page replays: the November 30 baseline and December 2, 4, 6, 8, and 10 on loader v2.


- **Local backend.** A small server in `web/` calls the existing scripts and CLIs with the operator's local Databricks profile and `gh` login. Credentials never reach the browser. If the page fails, the same scripts run the demo from a terminal.
- **Two modes per step.** Fast steps (contract check, a query, a Genie question) run live. Slow steps (rebuild, pipeline runs) show the saved output from the rehearsal, which is also the fallback for network or quota problems.
- **Links to the real systems.** Every result links to the Databricks job or pipeline run, the GitHub pull request, or the Actions run, so reviewers can see the evidence outside the page.
- **Correct identity.** The permission denial runs as the Finance test user or the Finance service principal, never as the administrator.
- **Read-only copy.** `scripts/export_static.py` builds a static copy with the recorded timeline and no API. It is not published for now: the demo runs from the operator's machine, and the copy is a fallback for review after the presentation. The page names the evidence commit and export date in its top bar. The export refuses evidence from an uncommitted tree and drops Databricks run links, which expose the workspace address and open only for its users. See the [hosting decision](architecture.md#initial-decisions).

**Convention from step 1 onward:** every script writes a machine-readable result (time, commit, key figures, links) next to its human-readable output. The generator's `manifest.json` is the first example. The page reads these files rather than parsing terminal output.

## Presentation outline

1. Kestrel's problem: backlog, ownership, the nine-day incident, reproduced live on the legacy baseline.
2. Architecture: central platform versus domain ownership, identities, the sharing boundary, and the catalog layout.
3. Data model and business rules, including the calls made where the brief was ambiguous.
4. Live demo from the interactive page, following the [demo runbook](demo-runbook.md).
5. Where AI helped and where it did not: the problems only the real workspace revealed, recorded in the [workspace evidence](architecture.md#free-edition-workspace-checks), and the [Genie evaluation](ai-eval.md).
6. Recommendations for a full workspace: account-level groups through SCIM, GitHub OIDC federation instead of client secrets, `CODEOWNERS` across teams, `shipments_v2`-style versioning, scheduled freshness and report checks with alerts, lineage in system tables for impact analysis, Lakehouse Monitoring, and Delta Sharing across workspaces.
