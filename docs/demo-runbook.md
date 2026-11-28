# Demo Runbook

This is the planned presentation sequence. Add the exact commands, workspace objects, and expected outputs after the workflow is verified.

## Before the presentation

- Share the GitHub repository link with Arctiq and confirm the intended reviewers can access it.
- Rehearse once with the same workspace, principals, and synthetic seed planned for the demo. Capture rebuild, deployment, permissions, and contract-check results alongside the repository revision.
- Prepare a diagram showing ownership and the shared interface, a data model showing the cross-domain join, and Finance questions with independently checked answers.

## Presentation sequence

1. Explain Kestrel's backlog and the month-end incident. Walk through ownership, the data model, and the sharing boundary.
2. Show the rebuild procedure and its settings, then a repeat run whose grant reconciliation reports zero changes. Separate the one-time administrator step from what the service principals run. Demonstrate at least one synthetic data defect and the resulting clean record or quarantine outcome.
3. Show Finance reading the published Distribution product and being denied access to an internal object using the intended principal. Present the exact workspace limitation if it prevents that check.
4. Show a baseline month-end report. Open a pull request that renames a public column and edits the contract to match. Show the required check failing on the append-only rule and the merge being blocked, then rerun the report against the published interface to confirm the totals are unchanged. Contrast it with a compatible internal rename that passes.
5. Ask a Finance question in plain English. Compare the answer with the reference calculation and explain how discrepancies would be identified.
6. Discuss where AI helped during development or analysis, where human review was needed, and which changes you would make in a full Databricks workspace.

## Evidence to record after rehearsal

Record the repository revision, workspace edition, synthetic seed, test identities or account limitation, baseline report totals, failed contract check, and AI answer comparisons. Attach screenshots or saved results where they help explain the workflow.
