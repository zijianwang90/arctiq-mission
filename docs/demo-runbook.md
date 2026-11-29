# Demo Runbook

This is the planned presentation sequence. Add the exact commands, workspace objects, and expected outputs after the workflow is verified.

## Before the presentation

- Record the legacy timeline with `uv run python scripts/record_legacy_timeline.py --profile <profile>` and start the page with `uv run python web/serve.py --profile <profile>`. Use `--read-only` if the workspace may be unavailable.

- Share the GitHub repository link with Arctiq and confirm the intended reviewers can access it.
- Rehearse once with the same workspace, principals, and synthetic seed planned for the demo. Capture rebuild, deployment, permissions, and contract-check results alongside the repository revision.
- Prepare a diagram showing ownership and the shared interface, a data model showing the cross-domain join, and Finance questions with independently checked answers.

## Presentation sequence

The interactive page presents these steps as one timeline: the legacy system up to the incident, slides, the migration, and the same change on the new platform. See [the execution plan](execution-plan.md#storyline-one-timeline-two-systems).

1. Explain Kestrel's backlog and the month-end incident.
2. Reproduce the incident on the legacy baseline. Show the shared schema both teams write to and the month-end report matching the reference answer. Apply Distribution's rename, rerun the report, and show that it completes without an error while December freight is missing and margin is overstated. Explain that no alert fired because nothing failed.
3. Walk through the new platform: ownership, the data model, and the sharing boundary.
4. Show the rebuild procedure and its settings, then a repeat run whose grant reconciliation reports zero changes. Separate the one-time administrator step from what the service principals run. Demonstrate at least one synthetic data defect and the resulting clean record or quarantine outcome.
5. Show Finance reading the published Distribution product and being denied access to an internal object using the intended principal. Present the exact workspace limitation if it prevents that check.
6. Replay the same rename on the new platform. Show the baseline month-end report, then open a pull request that renames the public column and edits the contract to match. Show the required check failing on the append-only rule and the merge being blocked, then rerun the report against the published interface to confirm the totals are unchanged. Contrast it with a compatible internal rename that passes.
7. Ask a Finance question in plain English. Compare the answer with the reference calculation and explain how discrepancies would be identified.
8. Discuss where AI helped during development or analysis, where human review was needed, and which changes you would make in a full Databricks workspace.

## Evidence to record after rehearsal

Record the repository revision, workspace edition, synthetic seed, test identities or account limitation, baseline report totals, failed contract check, and AI answer comparisons. Attach screenshots or saved results where they help explain the workflow.
