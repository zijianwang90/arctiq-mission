# Agent Collaboration

## Project context

Read [README.md](README.md) and [the delivery plan](docs/delivery-plan.md) before making changes. Consult [the architecture notes](docs/architecture.md) when work affects another domain or a shared interface. Write repository documentation and handoffs in English.

## Working in parallel

- Take a work package assigned by the coordinating agent or user. Confirm its deliverable, dependencies, and file ownership before editing. Keep the plan's assignment and status current as work changes hands.
- Use an isolated branch or worktree for independent work when available. In a shared checkout, inspect the working tree first and coordinate before touching files another agent owns. Preserve concurrent edits.
- Agree on table names, grain, keys, field types, and consumption privileges before parallel work relies on them. Raise interface changes with the affected agents and record the decision in the architecture notes.
- Coordinate writes to shared Databricks objects and CI or deployment configuration. Use separate test namespaces when available. Confirm the target namespace before any operation that drops or replaces data.
- Keep changes focused on the assigned work. The coordinating agent owns cross-package integration and verifies the combined workflow.

## Implementation and verification

- Use synthetic data only. Keep generation deterministic and record seeds and input parameters alongside the generator. Keep credentials and workspace tokens out of the repository.
- Keep transformations and setup steps version-controlled. Record manual workspace steps, the reason they are required, and what was verified on Free Edition.
- Check permissions using the intended principals when the workspace supports them. Record separately what ran as an administrator and what ran as a domain user.
- For each completed package, attach the command or workspace procedure used, the result, and any limits of the evidence. Record local and Databricks results separately.
- Record decisions that affect scope, interfaces, or verification in [docs/architecture.md](docs/architecture.md). Keep the [demo runbook](docs/demo-runbook.md) aligned with the verified workflow.

## Handoff

Include the package, branch or commit if available, changed paths, verification commands and results, interface changes, and any blocker with the next action. Mark an item complete once its acceptance evidence is available.
