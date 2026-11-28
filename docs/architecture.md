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

## Free Edition workspace checks

| Check | Workspace evidence |
| --- | --- |
| SQL execution and catalog discovery | The SQL Editor ran `SHOW CATALOGS` and returned `samples`, `system`, and `workspace` before the setup check. |
| Custom catalog, schema, and managed volume | The setup account ran `CREATE CATALOG IF NOT EXISTS arctiq_setup_check`, `CREATE SCHEMA IF NOT EXISTS arctiq_setup_check.smoke`, and `CREATE VOLUME IF NOT EXISTS arctiq_setup_check.smoke.incoming`. `SHOW VOLUMES IN arctiq_setup_check.smoke` returned `incoming` in the `smoke` schema. |
| Finance shared-view read | The operator reported a successful `SELECT * FROM arctiq_setup_check.shared.shipments_v1` in the Finance test session. Retain the query output during rehearsal. |
| Finance internal-table denial | The Finance test user ran `SELECT * FROM arctiq_setup_check.smoke.shipments_internal` in the SQL Editor. The screenshot identifies the Finance test principal and shows `INSUFFICIENT_PERMISSIONS` (`SQLSTATE 42501`) due to missing `USE SCHEMA` on `arctiq_setup_check.smoke`. |
| Local CLI authentication | Databricks CLI v1.28.0 was installed on macOS using Homebrew. `databricks auth login --profile arctiq-free` saved a workspace OAuth profile after browser authorization. With that profile, `databricks current-user me` returned the setup account in the `admins` group, `databricks warehouses list` returned `Serverless Starter Warehouse`, and `databricks catalogs list` returned `arctiq_setup_check`. These read-only commands verify connectivity to the same workspace. |
| Local bundle deployment and remote execution | With `--profile arctiq-free --target dev`, `databricks bundle validate` passed and `databricks bundle plan` proposed one job creation. `databricks bundle deploy` created `deployment_check` in the setup account's workspace folder. `databricks bundle run deployment_check` completed successfully on serverless compute and returned `Spark SQL returned the expected value: 1`. The follow-up plan showed one unchanged resource and zero changes. This check covers file sync, job deployment, and notebook execution. |
| GitHub Actions bundle deployment | The manually dispatched workflow on `main` validated and deployed the separate `ci` target as the non-admin `Arctiq GitHub Actions` service principal. Its serverless job terminated successfully and returned `Spark SQL returned the expected value: 1`. This verifies the runner-to-workspace path for the deployment check. Platform rebuild and domain deployment remain to be implemented. [GitHub Actions run](https://github.com/zijianwang90/arctiq-mission/actions/runs/46101018267) |

The setup check confirms one custom catalog. Additional custom catalogs and domain ownership still need verification.

### Deployment identity

The setup administrator provisioned the CI service principal through the workspace API and granted it `workspace-access`. The workspace service principal secrets API issued an OAuth client secret scoped to this identity. GitHub Actions stores it as an encrypted repository secret and uses OAuth machine-to-machine authentication. The initial secret expires on December 12, 2026 at 03:03 UTC. For a full workspace with account-level APIs, GitHub OIDC federation can replace the client secret.

## Open questions to verify

- Which principals, ownership assignments, and grants can the Free Edition workspace configure and test with separate users?
- Which job and deployment interfaces can rebuild the design on Free Edition, and which steps require manual setup?
- Is Genie available in the workspace, and what can it access as the intended Finance user? If unavailable, which alternative can demonstrate the same question-and-verification workflow?
- What are the exact shipment grain, join keys, cost allocation rule, and month-end cutoff for the demo?
