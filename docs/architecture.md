# Architecture and Decisions

This is the initial design for review. Confirm Databricks Free Edition capabilities in the target workspace before treating this design as deployed.

## Ownership and data flow

| Owner | Proposed data products and responsibilities |
| --- | --- |
| Central platform team | Provision namespaces and permissions, define data contract and release standards, and provide a repeatable deployment workflow. |
| Distribution | Own warehouse, inventory, and shipment data. Publish a versioned interface with the shipment information Finance needs. |
| Finance | Own sales and cost data and the month-end margin model. Build reports using Finance-owned inputs and the published Distribution interface. |

Each domain ingests and cleans its own synthetic data. Finance joins its cleaned facts to the shared Distribution product and publishes curated reporting data for the AI question interface. Agree on row grain, join keys, units, and what counts as revenue and cost before implementing either side of the join. Keep those definitions with the model and test for duplicate keys and missing matches.

## Initial decisions

| Decision | Rationale and verification |
| --- | --- |
| Share a versioned Distribution interface with explicit column projections. | An internal rename can preserve the shared column through a compatible projection. A breaking public change requires a new version and a Finance migration. |
| Run contract checks against a candidate before publishing it. | Validate required column names and types and run a Finance integration query. Demonstrate that an incompatible candidate fails and the existing published version still serves the report. |
| Give the AI question interface a curated Finance reporting surface. | Stable metric definitions and a small set of trusted queries make answers easier to verify. Compare each demo answer with independently checked expected results. |
| Keep setup and transformation logic in the repository. | A fresh rebuild and a repeat invocation should produce equivalent structures, grants, and data. Document any Free Edition step that requires manual configuration and its full-workspace counterpart. |
| Published contracts are append-only. | `check_contract.py` compares a pull request's contract with the version on `main` and rejects removed, renamed, or retyped columns and grain changes. Without this rule, Distribution could edit the view and the contract in the same pull request and pass the gate. `CODEOWNERS` approval by Finance is the full-organization complement; one GitHub account cannot demonstrate it. |
| Publishing is separate from the pipeline. | Pipelines write `silver` and `gold` only. A publish job replaces `shared.shipments_v1` after the contract gate passes, so a pipeline update can never publish an unchecked interface. |
| The contract check is a required status check. | A ruleset on `main` requires it with no bypass. The repository is public so GitHub can enforce this on the free plan. |
| Grants are reconciled, not only granted. | `reconcile_grants.py` compares `SHOW GRANTS` with `grants.yaml`, revokes extras, and grants missing privileges. A repeat run that reports zero changes shows the permissions are deterministic. |
| Each domain deploys as its own service principal. | Distribution's identity cannot alter Finance objects, and the reverse. The existing CI principal becomes the platform deployer. Groups, memberships, and principals are created by a version-controlled administrator script because SQL and bundles cannot create them. |
| The demo reproduces the incident on a legacy baseline in the same workspace. | `kestrel_legacy.shared_db` is a single schema both teams write to. A rename with schema evolution leaves the old column `NULL`, so the report runs without error but understates freight. Using the same workspace and data as the new platform shows the fix is design, not technology. A second cloud was considered and rejected: it adds cost and setup without testing anything in the brief. |
| Source files are delivered by a job inside the workspace. | The `deliver_sources` job regenerates the data from the committed generator and refuses to deliver unless every checksum matches. Copying inside the workspace cut the first delivery from 17 minutes to under 4, and a web backend only needs to start a job and read its result. |
| The demo runs from the operator's machine; public hosting is deferred. | `web/serve.py` runs live actions with the local Databricks profile, so credentials never leave the operator's machine and no hosted backend is needed: every action that calls Databricks or GitHub is used only by the presenter during the demo. `scripts/export_static.py` can build a static, read-only copy for reviewers, with a strict CSP and no API. On November 29, 2026, Azure Static Web Apps could not be created: the Azure for Students policy allows only `belgiumcentral`, `mexicocentral`, `northcentralus`, `francecentral`, and `norwayeast`, none of which offer Static Web Apps, and the account's other subscription is disabled. If a public copy is needed, GitHub Pages or an Azure Storage static website in `northcentralus` can host the export; both need the CSP moved into a `<meta>` tag. |
| Pipelines stop at silver; a separate task publishes the shared view. | The `distribution_refresh` job runs the pipeline, then `src/platform/run_sql.py` creates `shared.shipments_v1` from a version-controlled SQL file. The contract gate will run between the two. The public freight column keeps the name `freight_cost`, so the replay uses the same rename as the incident. |
| Catalog names come from a bundle variable. | `catalog_prefix` separates `dev` and `ci` objects. Development mode prefixes job and pipeline names only. |

## Data model decisions

These close the business-rule question that was open in the initial design.

| Topic | Decision | Reason |
| --- | --- | --- |
| Shared interface grain and key | One row per shipment line, key `shipment_line_id`, joined to Finance on `order_line_id` | Matches how revenue is recognised. |
| Region | The shipping warehouse's region, supplied in `shipments_v1` | Region comes from Distribution's data, so the report exercises the shared interface. |
| Freight | Generated at shipment-line grain | Summing freight after the join cannot double-count, so no allocation rule is needed. |
| Revenue | `qty_shipped × unit_price`, recognised at shipment | Simple and testable. |
| Cost | `qty_shipped × standard_unit_cost` plus freight | No other allocation. |
| Month-end cutoff | `ship_date` in UTC; single currency (USD) | Removes time-zone and currency ambiguity. |
| Defects | Five types: replayed and stale shipment events, mixed ship-date formats including offset timestamps, freight as currency strings, and non-positive quantities in Distribution; badly formatted SKUs in Finance. Each is either recoverable or an extra row outside the ground truth | Cleaning can then reproduce the ground truth exactly, and the report reconciles with the reference answers to the cent. |
| Determinism | Standard library only, randomness built on `random.Random(seed).random()`, integer cents, separate streams for truth and defects, and per-file SHA-256 checksums compared with a committed expectation | `random()` is the only sequence Python guarantees across versions. Checksums matched on Python 3.11, 3.12, and 3.13. |
| Scope | No inventory snapshots, no `shipments_v2`, no scheduled freshness job | Finance does not need inventory; versioning and alerting are presented as recommendations. |

## Free Edition workspace checks

| Check | Workspace evidence |
| --- | --- |
| SQL execution and catalog discovery | The SQL Editor ran `SHOW CATALOGS` and returned `samples`, `system`, and `workspace` before the setup check. |
| Custom catalog, schema, and managed volume | The setup account ran `CREATE CATALOG IF NOT EXISTS arctiq_setup_check`, `CREATE SCHEMA IF NOT EXISTS arctiq_setup_check.smoke`, and `CREATE VOLUME IF NOT EXISTS arctiq_setup_check.smoke.incoming`. `SHOW VOLUMES IN arctiq_setup_check.smoke` returned `incoming` in the `smoke` schema. |
| Finance shared-view read | The operator reported a successful `SELECT * FROM arctiq_setup_check.shared.shipments_v1` in the Finance test session. No output or screenshot was saved, and the creation of the `shared` schema and its grants was not recorded. Treat this as unverified until the rebuild reproduces it with saved output. |
| Finance internal-table denial | The Finance test user ran `SELECT * FROM arctiq_setup_check.smoke.shipments_internal` in the SQL Editor. The screenshot identifies the Finance test principal and shows `INSUFFICIENT_PERMISSIONS` (`SQLSTATE 42501`) due to missing `USE SCHEMA` on `arctiq_setup_check.smoke`. |
| Local CLI authentication | Databricks CLI v1.28.0 was installed on macOS using Homebrew. `databricks auth login --profile arctiq-free` saved a workspace OAuth profile after browser authorization. With that profile, `databricks current-user me` returned the setup account in the `admins` group, `databricks warehouses list` returned `Serverless Starter Warehouse`, and `databricks catalogs list` returned `arctiq_setup_check`. These read-only commands verify connectivity to the same workspace. |
| Local bundle deployment and remote execution | With `--profile arctiq-free --target dev`, `databricks bundle validate` passed and `databricks bundle plan` proposed one job creation. `databricks bundle deploy` created `deployment_check` in the setup account's workspace folder. `databricks bundle run deployment_check` completed successfully on serverless compute and returned `Spark SQL returned the expected value: 1`. The follow-up plan showed one unchanged resource and zero changes. This check covers file sync, job deployment, and notebook execution. |
| GitHub Actions bundle deployment | The manually dispatched workflow on `main` validated and deployed the separate `ci` target as the non-admin `Arctiq GitHub Actions` service principal. Its serverless job terminated successfully and returned `Spark SQL returned the expected value: 1`. This verifies the runner-to-workspace path for the deployment check. Platform rebuild and domain deployment remain to be implemented. [GitHub Actions run](https://github.com/zijianwang90/arctiq-mission/actions/runs/46101018267) |
| Second custom catalog | On November 28, 2026, `databricks catalogs create kestrel_probe` failed with `Metastore storage root URL does not exist. Default Storage is enabled in your account.` The setup account then ran `CREATE CATALOG IF NOT EXISTS kestrel_probe` and `CREATE SCHEMA IF NOT EXISTS kestrel_probe.smoke` through the SQL Statement Execution API on the Serverless Starter Warehouse. Both succeeded, `SHOW CATALOGS` listed `kestrel_probe` beside `arctiq_setup_check`, and `DESCRIBE CATALOG EXTENDED` showed a regular catalog on default storage owned by the setup account. The probe was then removed with `DROP CATALOG kestrel_probe CASCADE`. Ran as administrator. |
| Rebuild and legacy incident on `dev` | On November 28, 2026, uploading the daily files from a laptop with `databricks fs cp` took 17 minutes for the first delivery, about one file per second. On November 29, the upload moved into the `deliver_sources` bundle job, which regenerates the data on serverless compute, compares all 731 files with `expected_checksums.json` (they matched on Python 3.12.3, as on 3.11 to 3.13 locally), and copies missing files into the landing volumes. As administrator, `scripts/rebuild.py --clean` dropped and rebuilt the three `dev_` catalogs in 105 seconds, and `scripts/advance_clock.py --through 2025-11-30` delivered 334 shipment and 334 order-line files to each system and loaded 56,172 legacy shipment rows in 221 seconds. A repeat `rebuild.py` listed the same 20 objects, and a repeat delivery to November 30 copied 0 files and loaded 0 rows. `scripts/check_report.py` matched the legacy report with the reference to the cent for January to November. After `advance_clock.py --through 2025-12-10 --system legacy --legacy-loader v2`, `COPY INTO` with `mergeSchema` added `freight_cost_usd`, the report ran without error, and only December differed: freight was `NULL` and gross margin was overstated by 39,308.06 USD, the true freight for December 1 to 10. Revenue and COGS still matched. |
| Distribution pipeline on `dev` | On November 29, 2026, as administrator, the `distribution_refresh` bundle job ran the serverless Lakeflow pipeline and then the publish task in 84 seconds. `scripts/check_silver.py --through 2025-11-30` compared the workspace with `generator.cleaning` applied to the events delivered by that date: `silver.shipments` had 53,455 rows and `silver.shipments_quarantine` 541, with no missing, unexpected, or different rows. The pipeline event log recorded 541 rows failing the `positive_quantity` expectation and none failing the date or freight parsing expectations. `shared.shipments_v1` returned 53,455 distinct shipment lines whose freight summed to 1,862,071.48 USD, the reference freight for January to November. After delivering the platform files through December 10 and refreshing again, the check matched 54,555 silver rows and 547 quarantined rows. |

Free Edition allows more than one custom catalog, so the layout uses separate domain catalogs. Catalogs must be created with SQL, which uses default storage; the catalogs API without a storage root fails. Whether the non-admin platform principal can be granted `CREATE CATALOG` is not yet verified. Before the probe, on November 27, 2026, `databricks catalogs list` returned only `arctiq_setup_check` besides the system catalogs, and `databricks groups list` returned only the built-in `users`, `admins`, and `account users` groups. Custom groups, more service principals, and domain ownership still need verification. The spike SQL was run manually in the SQL Editor; the platform scripts will replace it.

### Deployment identity

The setup administrator provisioned the CI service principal through the workspace API and granted it `workspace-access`. The workspace service principal secrets API issued an OAuth client secret scoped to this identity. GitHub Actions stores it as an encrypted repository secret and uses OAuth machine-to-machine authentication. The initial secret expires on December 12, 2026 at 03:03 UTC. For a full workspace with account-level APIs, GitHub OIDC federation can replace the client secret.

## Open questions to verify

- Can the platform service principal be granted `CREATE CATALOG` on the metastore? If not, the administrator script creates the catalogs and transfers ownership.
- Can the workspace create custom groups and two more service principals, and can catalog ownership be transferred to a service principal?
- Is Genie available to the Finance test user, and is the Genie Conversation API available? If not, record answers from the Genie UI.
- Do serverless quotas limit repeated rebuilds during rehearsal?
