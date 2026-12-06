# Demo Runbook

The presentation is one page, `web/serve.py`, that steps through Kestrel's business timeline: the legacy system up to the incident, the new platform's design, the migration, the same change on the new platform, Finance's questions, and the closing. Each frame has an anchor, so `http://127.0.0.1:8000/#denial` opens that frame. Arrow keys or space move between frames.

For rehearsal, press `N` (or the Notes button, or open `http://127.0.0.1:8000/?notes`) to show speaker notes under each frame: what to say, the live step to perform there, the next frame, and a timer. The notes are in `web/static/js/notes.js` and follow the sequence below.

## Before the presentation

Two Databricks CLI profiles are needed on the presenting laptop:

| Profile | Signs in as | Used for |
| --- | --- | --- |
| `arctiq-free` | The workspace administrator | Recording the timelines on `dev`, the Genie evaluation, live actions on `dev` |
| `arctiq-finance` | The Finance test user (member of `finance_analysts` and `finance_engineers`) | The live permission check and Genie question on `ci` |

`ci` itself is deployed only by GitHub Actions as the platform service principal. Its credentials are not on the laptop.

1. **Record the timelines** from a clean checkout of `main`. This takes about 25 minutes. Evidence from an uncommitted tree is marked `-dirty`, and the static export refuses it.

   ```bash
   uv run python scripts/record_legacy_timeline.py --target dev --profile arctiq-free
   ```

   This rebuilds `dev` from empty, then:
   - Checks the legacy report on November 30 and on December 2, 4, 6, 8, and 10, with loader v2.
   - Checks the new platform's report on November 30, December 10, and December 31.

   Each check writes `evidence/dev/report-*.json`.

2. **Record the Genie evaluation** if the space or the questions changed:

   ```bash
   uv run python scripts/genie_space.py --profile arctiq-free
   uv run python scripts/run_ai_eval.py --profile arctiq-free --repeat 2
   uv run python scripts/genie_space.py --profile arctiq-free --variant control
   uv run python scripts/run_ai_eval.py --profile arctiq-free --repeat 2 --variant control
   ```

3. **Check that `ci` is current.** The latest `Deploy the platform` run on `main` should have succeeded, and pull request #13 should still be open with `workspace contract gate` failing:

   ```bash
   gh run list --workflow deploy.yml --limit 3
   gh pr view 13 --json mergeStateStatus,statusCheckRollup
   ```

4. **Start the page:**

   ```bash
   uv run python web/serve.py --profile arctiq-free             # live: the Operator panel can run actions
   uv run python web/serve.py --read-only                       # replay only
   ```

5. **Build the fallback** in case the laptop or the network fails. It is a static copy with no API, which can be opened from any web server:

   ```bash
   uv run python scripts/export_static.py --target dev --out dist/site
   ```

6. Open in browser tabs:
   - Pull requests #12 and #13 on GitHub.
   - The last successful clean rebuild run of `deploy.yml`.
   - The `ci` Genie space, signed in as the Finance test user.

## Presentation sequence

| Act | Frames | What to show and say | Live step | Expected result |
| --- | --- | --- | --- | --- |
| Challenge | `#title`, `#challenge` | Kestrel's backlog and the incident: a renamed column broke Finance's month-end report and nobody noticed for nine days. | | |
| Legacy system | `#legacySystem`, `#stop-2025-11-30`, `#rename`, `#stop-2025-12-02` to `#stop-2025-12-10`, `#whySilent` | Both teams write to one schema. November matches the reference. Loader v2 renames the column on December 1. Every load succeeds while freight disappears from the report. On December 10, an invoice reconciliation exposes the gap. | Optional: the Operator panel's "Advance and check" for legacy. | Every December stop reports zero errors raised, and December freight is missing. |
| New platform | `#ownership`, `#dataModel`, `#identities`, `#flow`, `#controls`, `#permissions`, `#roles` | Each domain owns its schemas; the platform owns the catalogs, the published view, grants, the contract gate, and CI/CD. The only cross-domain join is `shipments_v1` to Finance's order lines on `order_line_id`. Each step runs as its own identity. The diagrams are computed from `grants.yaml`, the file the reconciler applies. | | |
| Migration | `#rebuild`, `#cleaning`, `#denial`, `#platform-2025-11-30` | The platform is rebuilt from the repository: one administrator step, then everything as the platform principal. Defects are recovered or quarantined. Finance reads `shared` and is denied Distribution's internals. The same history gives the same November close. | Show the clean rebuild run's "Check that ownership and grants match" step. Then run `uv run python scripts/check_permissions.py --target ci --profile arctiq-finance` (about 30 seconds). In live mode the `#rebuild` and `#denial` slides have buttons for both: one opens the run's grant check step, the other opens the check in a new Ghostty window. | `10 catalogs and schemas, 0 changes needed`. Eight `OK` lines: `shared` and Finance's schemas allowed, Distribution's internal schemas denied. |
| Same change, new system | `#pr-breaking`, `#pr-compatible`, `#platform-2025-12-10`, `#platform-2025-12-31` | The breaking rename cannot merge. The compatible internal rename merged with Finance's report unchanged. On December 10 the new platform matches the reference while the legacy report is overstated. December closes correctly. | Open pull request #13's checks on GitHub. | `workspace contract gate` failed with `freight_cost: missing from the view`, and the merge is blocked. |
| Finance questions | `#genieHow`, `#genie-results`, `#genie-control` | Answers count only if they match an independent reference. Guidance takes Genie from 15 of 20 to 20 of 20. Wrong answers are confident, not errors. | As the Finance test user, ask the `ci` Genie space "What was our total revenue in 2025?". Or run `check_permissions.py ... --genie`. | 56,879,101.56 USD. |
| AI and recommendations | `#ai`, `#limits`, `#recommendations`, `#evidence`, then backup `#determinism` | Where AI helped and where the workspace caught it. Free Edition limits, and the few minutes after a compatible rename when the published view cannot be read. What would change in production. Requirement-by-requirement evidence. The backup frame explains how the seeded generator produces the data and the reference answers; show it only if asked. | | |

## If something fails during the demo

- **The workspace or network is unavailable.** Restart the page with `--read-only`, or open `dist/site`. Every frame replays from recorded evidence.
- **The permission check fails after a group change.** Unity Catalog took about 13 minutes to apply a new group membership on December 1, 2026. Use the recorded results on `#denial`.
- **Genie answers differently.** Genie is not deterministic. The `#genie-control` frame shows a question that passed once and failed once. Say that and compare the answer with the reference on `#genie-results`.

## Rehearsal record

On December 1 and 2, 2026, on Databricks Free Edition with the synthetic seed 20251231:

| Step | Command or check | Result |
| --- | --- | --- |
| Timelines | `record_legacy_timeline.py --target dev --profile arctiq-free` from a clean worktree at commit `b5e9fc3`, as administrator | All 24 steps succeeded in 1,352 seconds. Legacy: November matched; each December stop differed in one month, and on December 10 gross margin was overstated by 39,308.06 USD with freight missing. Platform: 352 of 352 cells matched on November 30, and 384 of 384 on December 10 and 31. |
| Clean rebuilds of `ci` | `deploy.yml` with `clean=true`, runs 46689241899 and 46692731973, as the platform principal | Identical results; the grant check found 0 changes. |
| Permission check, live | `check_permissions.py --target ci --profile arctiq-finance --genie`, as the Finance test user | 8 of 8 probes matched `grants.yaml`, and the Genie revenue answer matched the reference, in 33 seconds. |
| Blocked change | `gh pr view 13` | `BLOCKED`; `workspace contract gate` failed and the other three checks passed. |
| Page | Every frame rendered in headless Chrome from `serve.py --read-only` | 32 frames with no missing recordings and no rendering errors. |
| Fallback | `export_static.py --target dev --out dist/site`, served by `python -m http.server` | The export used the page at `995e2db` and evidence at `b5e9fc3`, and contained no workspace addresses or email addresses. Frames rendered with their recorded data. |

The Genie evaluation shown on the page was recorded on November 30, 2026, on `dev` as the administrator ([Genie evaluation](ai-eval.md)). See [the architecture notes](architecture.md#free-edition-workspace-checks) for the evidence of each workspace run.
