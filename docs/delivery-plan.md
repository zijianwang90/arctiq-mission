# Delivery Plan

The Mission allows one week. Start with Free Edition capability checks and an agreed cross-domain data contract so implementation can proceed in parallel. The candidate delivers the Mission alone, with coding agents taking packages as assigned. The [execution plan](execution-plan.md) holds the day-by-day sequence and scope.

| Package | Depends on | Owner | Status | Acceptance evidence |
| --- | --- | --- | --- | --- |
| Platform and permissions | Free Edition workspace access | Candidate | In progress: workspace spike and CI deployment verified | Rebuild steps and results from a clean target and a repeat run whose grant reconciliation reports zero changes. Finance can read the shared product and receives a permission denial on Distribution's internal data. Record any workspace constraints and the full-workspace approach. |
| Data model and synthetic inputs | Agreement on grain, joins, and business definitions | Candidate | Generator and tests done (`uv run pytest`); model diagram pending | Model diagram, repeatable generation command with matching file hashes, and representative malformed or duplicate records with documented cleaning outcomes. |
| Distribution and Finance transformations | Data model and shared contract | Unassigned | Pending | Versioned transformation code, deployment evidence, and a Finance report with reconciled totals. |
| Contract and incident demonstration | Distribution publishing and Finance report | Unassigned | Pending | A proposed incompatible rename fails a required check, including when the contract file is edited in the same pull request, and cannot merge. The existing Finance query still returns expected month-end results. |
| Finance AI questions | Curated Finance model and available AI tool | Unassigned | Pending | English questions with captured answers and independently checked expected results that can be rerun. |
| Presentation and repository handoff | Verified demo workflow | Unassigned | Pending | GitHub link shared before the presentation, supporting diagrams and artifacts, and a rehearsed demo covering design decisions, AI observations, and recommendations. |

The platform and data-model packages can proceed together once their shared needs are agreed. Keep the demo runbook current during implementation so each package contributes evidence as it becomes available. List the concrete limitation and what was verified whenever a Free Edition constraint blocks an acceptance check.
