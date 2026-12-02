// The data flow, one stage per job task, with the identity each runs as on
// the ci target and what it does to each schema. tests/js/flow.test.js checks
// every claimed access against src/platform/grants.yaml.

export const FLOW = [
  {
    id: "deliver",
    title: "Source files arrive",
    what: "The deliver_sources job regenerates the seeded data, checks the checksums, and drops each day's files into the landing volumes.",
    runsAs: "platform",
    touches: [
      { schema: "kestrel_distribution.raw", access: "delivers" },
      { schema: "kestrel_finance.raw", access: "delivers" },
    ],
  },
  {
    id: "distribution",
    title: "Distribution cleans shipments",
    what: "Lakeflow pipeline: raw events to silver. Expectations send invalid rows to quarantine.",
    runsAs: "distribution_deployer",
    touches: [
      { schema: "kestrel_distribution.raw", access: "owns" },
      { schema: "kestrel_distribution.silver", access: "owns" },
    ],
  },
  {
    id: "gate",
    title: "Contract gate",
    what: "Builds the candidate shipments_v1 and checks its contract, its data, and Finance's month-end query against it. A failure stops here.",
    runsAs: "platform",
    gate: true,
    touches: [
      { schema: "kestrel_distribution.silver", access: "reads" },
      { schema: "kestrel_distribution.shared_candidate", access: "owns" },
      { schema: "kestrel_finance.silver", access: "reads" },
    ],
  },
  {
    id: "publish",
    title: "Publish the interface",
    what: "Replaces shared.shipments_v1, an explicit projection of silver, only after the gate passes.",
    runsAs: "platform",
    touches: [
      { schema: "kestrel_distribution.shared", access: "owns" },
    ],
  },
  {
    id: "finance",
    title: "Finance builds the report",
    what: "Lakeflow pipeline: order lines to silver, joined with the published shipments into gold month-end margin.",
    runsAs: "finance_deployer",
    touches: [
      { schema: "kestrel_distribution.shared", access: "reads" },
      { schema: "kestrel_finance.silver", access: "owns" },
      { schema: "kestrel_finance.gold", access: "owns" },
    ],
  },
  {
    id: "genie",
    title: "Analysts ask Genie",
    what: "The Genie space answers questions over gold only, with instructions and trusted example queries.",
    runsAs: "finance_analysts",
    touches: [
      { schema: "kestrel_finance.gold", access: "reads" },
    ],
  },
];
