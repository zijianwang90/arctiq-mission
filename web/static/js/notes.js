// Speaker notes for rehearsing the presentation: what to say on each frame,
// and the live step to perform there, if any. Live steps follow
// docs/demo-runbook.md; figures come from the evidence recorded at b5e9fc3.

export const NOTES = {
  title: {
    say: [
      "I'm going to tell this as one business timeline at Kestrel Group.",
      "First the incident on today's setup, then the same change on the new platform.",
      "Everything you'll see ran on Databricks Free Edition, with synthetic data generated from a fixed seed, so I know the right answer for every day of the timeline.",
    ],
    do: [
      "Check the top bar: \"Live · dev\" (or \"Replay\" if running read-only).",
      "Tabs ready: pull requests #12 and #13, the last clean deploy.yml run, the ci Genie space as the Finance test user, a terminal in the repo.",
    ],
  },
  challenge: {
    say: [
      "Two asks pull against each other: units want to own their data, the CIO fears every unit doing it differently.",
      "The two domains here: Distribution produces shipments and freight; Finance needs freight for margin.",
      "Last quarter a column rename broke Finance's month-end report, and nobody noticed for nine days.",
      "Let's replay that incident first.",
    ],
  },
  legacySystem: {
    say: [
      "Today both teams write to one shared schema.",
      "In real life this could be any traditional database. For the demo I simulate it on Databricks too, in its own schema.",
      "Finance's report reads Distribution's table directly. There is no interface between them.",
      "Schema evolution is on, so new columns are simply added.",
    ],
  },
  "stop-2025-11-30": {
    say: [
      "The clock has run January to November on loader v1.",
      "November closes and the report matches the carrier invoices to the cent.",
      "Left card is what Finance sees. The other card is the reference answer, computed by the generator in plain Python, not on Databricks, so it's an independent check.",
    ],
    do: ["Optional: open the ledger to show all eleven months matching."],
  },
  rename: {
    say: [
      "December 1: Distribution ships loader v2. It renames freight_cost to freight_cost_usd.",
      "Their tests pass. Nobody tells Finance, because nothing Finance uses should depend on it.",
    ],
  },
  "stop-2025-12-02": {
    say: [
      "Day two. Every load succeeded, zero errors.",
      "But freight in Finance's report is empty. The invoices say about 9,400 dollars.",
      "The truth card is greyed out: nobody is checking yet.",
    ],
  },
  "stop-2025-12-10": {
    say: [
      "December 10: a carrier invoice reconciliation finds the gap.",
      "39,308 dollars of freight is missing, so gross margin is overstated by the same amount.",
      "Nine days, and not one error was raised.",
    ],
    do: [
      "Point at the chart: invoices climb, the report stays flat.",
      "Optional, live only: Operator → Legacy, 2025-12-10 → Check report only. The workspace gives the same result.",
    ],
  },
  whySilent: {
    say: [
      "Why nobody noticed: the old column is NULL for every new row, and SUM ignores NULL.",
      "So the report didn't fail. It returned wrong numbers without an error.",
      "Three failures: a breaking change shipped, nothing tested it against its consumer, and nothing compared the report to an independent source.",
      "The new platform answers each of these.",
    ],
  },
  ownership: {
    say: [
      "Two domains, each with its own catalog: Distribution and Finance.",
      "Colour shows the owner in Unity Catalog. Each domain's service principal owns its raw and silver; Finance also owns gold.",
      "Distribution publishes one view, shared.shipments_v1. That's the only thing Finance reads.",
      "The platform owns that view, both catalogs, the grants, the contract gate, and CI/CD. So a domain can't change its interface or its access on its own.",
    ],
  },
  dataModel: {
    say: [
      "The shared interface is one row per shipment line, keyed by shipment_line_id. Region comes from the shipping warehouse, so Finance has to use Distribution's data to report by region.",
      "Finance joins it to its order lines on order_line_id. That is the only join across the two domains, and it goes through the published view, never Distribution's silver.",
      "Revenue is quantity shipped times unit price, recognised on the UTC ship date. Cost is standard cost plus freight. One currency, USD.",
      "Freight is generated per shipment line, so summing it after the join cannot double-count, and no allocation rule is needed.",
      "The joins are left joins with expectations that fail the update if a shipment has no order line or product. An inner join would drop it silently: the same kind of error as the incident.",
      "Two gold tables: one row per shipment line for Genie's detail questions, and the month-end report by month, region, and category.",
    ],
  },
  identities: {
    say: [
      "Before the data flow: who runs it, and what each of them can touch.",
      "Three service principals run the jobs: one for the platform, one per domain. Nobody signs in as them.",
      "People are in three groups. They get access only through these groups, never one by one.",
      "Next, what each of these owns and reads. Then every step of the data flow runs as one of them.",
    ],
  },
  flow: {
    say: [
      "This is one real day, December 10: the day the legacy report was found wrong.",
      "101 shipment events and 86 order lines arrive. Distribution fixes 12 bad rows, drops 3 duplicates, quarantines 1, and adds 97 rows to silver.",
      "The gate passes, the view is published, and Finance's gold shows December freight of 39,308 dollars, matching the invoices.",
      "Each step runs as one identity, with only the access listed under it.",
      "Names on the cards are catalog.schema, with the kestrel_ prefix dropped: distribution and finance are the catalogs; raw, silver, shared, and gold are schemas.",
      "Source files land in a volume called landing inside each raw schema, for example kestrel_distribution.raw.landing.",
      "The gate sits between the domains. Nothing reaches Finance until it passes.",
    ],
  },
  controls: {
    say: [
      "A rename now has to get past four controls, in this order.",
      "One, explicit projection: the shared view names every public column instead of SELECT star. Silver renamed freight_cost to freight_cost_usd, and the view maps it back with an alias, so Finance still sees freight_cost. Silver itself can use SELECT star; only the shared view is the interface.",
      "If someone renames silver and forgets the view, the view still asks for freight_cost, which no longer exists. Databricks fails with UNRESOLVED_COLUMN. The gate builds the pull request's view before merge, so it fails there, on Distribution's side. Not as silent NULLs in Finance's report. With SELECT star, there'd be no error: the new name would just flow through to Finance.",
      "Two, contract check: on every pull request, CI compares the contract with main. A published column can't be removed, renamed, retyped, or made nullable. Editing the contract in the same pull request doesn't help, and CI runs main's copy of the check.",
      "Three, contract gate: it builds a candidate view and checks its columns and types against the contract, then unique keys and no nulls. Then it runs Finance's month-end query on the candidate and on the published view. One differing row fails it. That catches what a contract can't, like freight switched to cents under the same name.",
      "The gate runs twice: on the pull request, and again in the daily job right before publishing.",
      "Four, publish: a separate task that runs only if the gate passed. If it fails, nothing is replaced and Finance keeps the last version that passed. A real breaking change ships as shipments_v2, next to v1.",
    ],
  },
  permissions: {
    say: [
      "This table isn't drawn by hand. It's computed from grants.yaml, the file the reconciler applies on every deploy.",
      "Note the shared row: it's the only Distribution schema Finance can read.",
      "A repeat deploy finds nothing to change.",
    ],
  },
  roles: {
    say: [
      "Two kinds of Finance user. Engineers build Finance's data; analysts only read the reports.",
      "Access is only through groups. Neither group sees Distribution's internal tables.",
      "I checked this as the Finance test user, not as admin: 8 of 8 matched.",
      "One lesson: a new group membership took about 13 minutes to apply.",
      "Now the data flow, run by these identities with exactly this access.",
    ],
  },
  determinism: {
    say: [
      "Every number you've seen is checked against an answer I didn't compute on Databricks.",
      "A seeded generator builds the true data first, injects the defects on purpose, and computes the right answers in plain Python.",
      "The generated files are identical locally and on Databricks, byte for byte, so anyone can rerun it and get the same numbers.",
      "The reference is cut at each timeline date, so a mid-month report is compared with a mid-month answer.",
    ],
    do: ["Backup frame: show it only if asked how the data or the reference answers were produced."],
  },
  rebuild: {
    say: [
      "Migration. The platform is rebuilt from the repository, not configured by hand.",
      "One admin step per workspace. Everything else runs from GitHub Actions as the platform service principal.",
      "Two clean rebuilds gave identical results, and the grant check after them found zero changes.",
      "The first clean rebuild failed: the gate ran Finance's query before Finance's tables existed. PR #24 fixed it.",
    ],
    do: [
      "Switch to the clean deploy.yml run tab. Open the step \"Check that ownership and grants match\". Expect: 10 catalogs and schemas, 0 changes needed.",
      "Then start the permission check in the terminal now (takes ~30 s; result shown two frames later).",
    ],
  },
  cleaning: {
    say: [
      "The data is deliberately messy: about 11,500 injected defects.",
      "Each one is either recovered or quarantined, and silver is compared with the spec row by row.",
      "Example: a shipment at 9 pm on December 31 local time is January 1 in UTC. It belongs to January.",
    ],
  },
  denial: {
    say: [
      "The sharing boundary, run as the Finance test user with its own login.",
      "Finance reads the published view. Distribution's silver and raw are denied by Unity Catalog.",
    ],
    do: [
      "In the terminal: uv run python scripts/check_permissions.py --target ci --profile arctiq-finance",
      "Expect eight OK lines: shared and Finance's schemas allowed, Distribution's internals denied.",
      "If it fails or hangs: stay on this frame, it shows the recorded result.",
    ],
  },
  "platform-2025-11-30": {
    say: [
      "Same history, January to November, loaded into the new platform.",
      "Same November close as legacy: every month matches the reference.",
      "The migration changed the pipelines and permissions, not the numbers.",
    ],
  },
  "pr-breaking": {
    say: [
      "Now the same rename, as a pull request on the new platform.",
      "It renames the column in the published view itself.",
      "The gate builds the candidate view, sees it no longer matches its contract, and GitHub refuses to merge.",
    ],
    do: [
      "Switch to pull request #13 → Checks. Show \"workspace contract gate\" failed with \"freight_cost: missing from the view\", and the merge box says blocked.",
    ],
  },
  "pr-compatible": {
    say: [
      "The compatible version: rename the internal column, and the view projects it back to freight_cost.",
      "Finance's query ran on the candidate: 352 of 352 rows identical. It merged.",
      "Distribution can still change its internal tables.",
    ],
    do: ["Optional: show pull request #12, merged with all four checks green."],
  },
  "platform-2025-12-10": {
    say: [
      "December 10 again, the day legacy was found wrong.",
      "On the new platform December freight is there: 39,308 dollars, matching the invoices.",
      "Side by side, the legacy report is overstated by exactly that amount.",
      "And this answers the third failure: the report is now compared with an independent reference every day, so a gap would show up the same day, not nine days later.",
    ],
  },
  "platform-2025-12-31": {
    say: [
      "December closes on the new platform. Every month matches the reference.",
      "The same change that broke the legacy report is blocked or absorbed here.",
    ],
  },
  genieHow: {
    say: [
      "Finance also wants to ask questions in plain English, with Genie.",
      "An answer only counts if it matches an independent calculation from the ground truth.",
      "Ten questions, each asked twice in new conversations. We check the result table, not just the text.",
      "A control space without guidance shows what the instructions are worth.",
    ],
    do: [
      "Switch to the ci Genie space as the Finance test user. Ask: \"What was our total revenue in 2025?\" Expect 56,879,101.56 USD.",
      "Fallback: check_permissions.py --target ci --profile arctiq-finance --genie.",
    ],
  },
  "genie-results": {
    say: [
      "With the definitions in place, 20 of 20 answers match the reference.",
      "Each tick is one attempt. Genie's SQL is under each answer if anyone asks.",
    ],
    do: ["If the live answer differed: Genie isn't deterministic. Compare it with the reference column here."],
  },
  "genie-control": {
    say: [
      "Without definitions: 15 of 20.",
      "None of the wrong answers was an error. Each was stated confidently.",
      "One reported zero freight for a month with no data: the same silent error as the incident.",
    ],
  },
  ai: {
    say: [
      "AI wrote most of the code here, test first.",
      "What caught its mistakes was the real workspace and the independent reference answers.",
      "The workspace taught things no model predicted: account groups, pipeline owners, the 13-minute delay, a gate deadlock, emails leaking into evidence.",
      "So AI answers get the same control as the report: checked against an independent source.",
    ],
  },
  limits: {
    say: [
      "Everything ran on Free Edition. The limits I hit, and the workaround for each.",
      "Biggest one: a single workspace, so dev and ci are separated by catalog prefix, not by workspace.",
      "One limit is in the design, not Free Edition. The published view reads silver when it is queried. After a compatible rename merges, there are a few minutes between the pipeline renaming the silver column and the publish task replacing the view.",
      "In that window Finance's query fails with an error. That is loud, not silent, and the report never shows a wrong number. The gate sees it too and skips only the report comparison; the pull request's gate already ran it.",
      "To avoid the window, ship the rename as two pull requests: add the new column, then drop the old one. The full fix is to publish shipments_v1 as a table snapshot, so silver can change without touching what Finance reads.",
    ],
  },
  recommendations: {
    say: [
      "In production the model stays the same: each domain owns its schemas; the platform owns the catalogs, grants, contract gate, and CI/CD.",
      "What changes: separate workspaces with approvals, groups from the identity provider, OIDC instead of a secret.",
      "Most important: scheduled reconciliation against an independent source. That would have caught the incident on day one.",
    ],
  },
  evidence: {
    say: [
      "Every requirement has a command and a result behind it.",
      "All figures come from evidence files written by the scripts, at a recorded commit.",
      "Happy to rerun any of it. Questions?",
    ],
    do: ["Leave this frame up for Q&A."],
  },
};

const BY_KIND = {
  stop: (frame) => (frame.stop.date > "2025-11-30" ? {
    say: [
      "Another day of loader v2. Every load succeeded, zero errors.",
      "Freight in the report stays empty while the invoices keep growing.",
      "The gap in margin grows every day, and nobody is looking yet.",
    ],
  } : null),
  missing: (frame) => ({
    say: ["This part wasn't recorded on this copy of the page."],
    do: [`Record it before presenting: ${frame.body}`],
  }),
};

export function notesFor(frame) {
  if (!frame) return null;
  return NOTES[frame.id] ?? BY_KIND[frame.kind]?.(frame) ?? null;
}
