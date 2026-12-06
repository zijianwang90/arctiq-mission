# Kestrel Group Self-Service Data Platform

This project is an Arctiq Mission prototype for Kestrel Group, a fictional industrial supplies company. It uses Databricks Free Edition to demonstrate how business units can own their data products while a central team provides the platform and shared standards.

The central data team has a ten-week backlog. Distribution manages warehouses, inventory, and shipments. Finance reports revenue, costs, and margin and depends on part of Distribution's data. A Distribution column rename broke the Finance month-end report and went unnoticed for nine days. The prototype must demonstrate how that change would be caught before it affects the report.

## What the prototype must demonstrate

- Rebuild the platform, data structures, and permissions deterministically from version-controlled assets.
- Give the two business units independent ownership. Finance consumes only the Distribution data that Distribution explicitly shares.
- Model the two domains and generate reproducible synthetic data with defects that require cleaning.
- Version, test, and deploy the transformations. Demonstrate the effect of a breaking change on the release workflow and the Finance report.
- Let a Finance user ask business questions in plain English using Genie or another AI tool, and verify the answers against known results.

## Project status

All work packages are complete on Free Edition. GitHub Actions rebuilds the `ci` target from empty as the platform service principal, reconciles grants against `src/platform/grants.yaml` with zero changes on a repeat run, and runs each domain's pipeline as that domain's service principal. The Finance test user, signed in with its own profile, reads the published view and Finance's schemas and is denied Distribution's internal schemas. Both domains' silver tables match the cleaning specification row by row, and the month-end report matches the reference answers in all 384 cells. Pull request #13, a breaking rename of the published freight column, stays open and blocked by the workspace contract gate; #12, a compatible internal rename, merged with the report unchanged. Genie matched 20 of 20 evaluation answers, against 15 of 20 without its instructions. The [workspace evidence](docs/architecture.md#free-edition-workspace-checks) records each result, who ran it, and its limits.

## Generate the synthetic data

Requires [uv](https://docs.astral.sh/uv/). The generator uses only the Python standard library.

```sh
uv run kestrel-generate   # writes data/generated/
uv run pytest             # determinism, cleaning, and reference-answer tests
```

The output contains raw files for each domain, the clean ground truth, a record of every injected defect, reference answers for the month-end report, and `manifest.json` with checksums. Settings and the seed are in [src/generator/config.toml](src/generator/config.toml).

## Build the dev workspace and reproduce the incident

Run as the workspace administrator with a Databricks CLI profile. The `dev` target prefixes every catalog with `dev_`. Source files are generated and delivered inside Databricks by the `deliver_sources` job, which checks them against the committed checksums.

```sh
uv run python scripts/rebuild.py --profile arctiq-free            # add --clean to drop first
uv run python scripts/advance_clock.py --profile arctiq-free --through 2025-11-30
uv run python scripts/check_report.py --profile arctiq-free       # legacy report vs reference
databricks bundle run --profile arctiq-free -t dev distribution_refresh   # pipeline, then publish
databricks bundle run --profile arctiq-free -t dev finance_refresh        # Finance silver and gold
uv run python scripts/check_silver.py --profile arctiq-free --through 2025-11-30 --domain all
uv run python scripts/check_report.py --profile arctiq-free --system platform --through 2025-11-30
uv run python scripts/advance_clock.py --profile arctiq-free --through 2025-12-10 \
    --system legacy --legacy-loader v2                            # the rename incident
uv run python scripts/check_report.py --profile arctiq-free --through 2025-12-10
```

A clean rebuild takes about two minutes and the first delivery to November 30 under four. Each script writes a machine-readable result to `evidence/<target>/`.

## Run the interactive presentation

The presentation is a local web page that steps through the business timeline: the legacy system, the rename incident, and the new platform. Record the legacy timeline once (about 15 minutes of Databricks time), then start the server.

```sh
uv run python scripts/record_legacy_timeline.py --profile arctiq-free
uv run python web/serve.py --profile arctiq-free     # live: operator panel runs the demo scripts
uv run python web/serve.py --read-only               # replay the recorded evidence only
```

Open http://127.0.0.1:8000 and use the arrow keys. The server binds to 127.0.0.1 and runs only whitelisted scripts with validated parameters, using the local Databricks CLI profile; credentials never reach the browser.

## Build a read-only copy

The demo runs from the operator's machine. A static copy is optional, for reviewers after the presentation, and is not published yet.

`scripts/export_static.py` builds `dist/site`: the page, the recorded timeline, and a hosting config with a strict Content Security Policy. It has no API and cannot change the workspace. The export refuses evidence recorded from an uncommitted tree and removes Databricks run links unless `--keep-run-links` is given.

```sh
uv run python scripts/export_static.py --target dev
```

## Run the tests

```sh
uv run pytest            # generator, scripts, and web API
npm test                 # front-end modules (Node 20 or later, no dependencies)
```

Both suites run on every pull request in GitHub Actions.

## Run the development deployment check

From the project root, use a Databricks CLI OAuth profile for your target workspace. The commands below use the local `arctiq-free` profile. The `dev` target deploys to the authenticated user's workspace folder. The job runs `SELECT 1` on serverless compute and returns `Spark SQL returned the expected value: 1`.

```sh
databricks bundle validate --profile arctiq-free --target dev
databricks bundle deploy --profile arctiq-free --target dev
databricks bundle run --profile arctiq-free --target dev deployment_check
```

## Deploy the platform from GitHub Actions

`.github/workflows/deploy.yml` builds the `ci` target, which has no catalog prefix, as the platform service principal on every merge to `main`: structure, bundle, source files, both domains' pipelines, and the published interface. Dispatch it to move the platform clock and check the results:

```sh
gh workflow run deploy.yml --ref main -f through=2025-11-30            # add -f clean=true to drop first
```

The principal holds only what an administrator grants once with `scripts/bootstrap_admin.py`: the `databricks-sql-access` entitlement, `CREATE CATALOG` on the metastore, and `CAN_USE` on the SQL warehouse. It creates, and therefore owns, the catalogs it builds. The workflow reads `DATABRICKS_HOST` and `DATABRICKS_CLIENT_ID` from repository variables and `DATABRICKS_CLIENT_SECRET` from an encrypted secret, and uploads the evidence as a workflow artifact.

## Repository rules

`main` accepts changes only through pull requests that pass the `python`, `javascript`, and `contract compatibility` checks, with no bypass; force pushes and deletion are blocked. The ruleset is versioned in [.github/rulesets/main.json](.github/rulesets/main.json) and applied with `gh api -X POST repos/<owner>/<repo>/rulesets --input .github/rulesets/main.json`. The contract job runs the base branch's copy of `check_contract.py`, so a pull request cannot weaken the check it is judged by. [CODEOWNERS](.github/CODEOWNERS) records who reviews platform code and published interfaces.

## Project documents

| Document | Contents |
| --- | --- |
| [AGENTS.md](AGENTS.md) | Collaboration rules and handoff format |
| [Architecture](docs/architecture.md) | Proposed ownership, data flow, and release checks |
| [Delivery plan](docs/delivery-plan.md) | Work packages, dependencies, and acceptance evidence |
| [Execution plan](docs/execution-plan.md) | Proposed tools, data model, schedule, and fallbacks |
| [Demo runbook](docs/demo-runbook.md) | Presentation sequence and evidence to prepare |

## Delivery

The Mission brief allows one week. Share the GitHub repository link before the presentation. The presentation covers the challenge, architecture and data model, design decisions, a working demo, where AI helped or did not help, and recommendations. Include the diagrams and artifacts used in the presentation.
