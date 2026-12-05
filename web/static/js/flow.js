// The data flow, one stage per job task, with the identity each runs as on
// the ci target and what it does to each schema. tests/js/flow.test.js checks
// every claimed access against src/platform/grants.yaml.

export const FLOW = [
  {
    id: "deliver",
    title: "Deliver files",
    what: "Seeded files into landing volumes",
    runsAs: "platform",
    touches: [
      { schema: "kestrel_distribution.raw", access: "delivers" },
      { schema: "kestrel_finance.raw", access: "delivers" },
    ],
  },
  {
    id: "distribution",
    title: "Clean shipments",
    what: "Lakeflow: raw → silver, bad rows quarantined",
    runsAs: "distribution_deployer",
    touches: [
      { schema: "kestrel_distribution.raw", access: "owns" },
      { schema: "kestrel_distribution.silver", access: "owns" },
    ],
  },
  {
    id: "gate",
    title: "Contract gate",
    what: "Test the candidate view: contract, data, Finance's query",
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
    title: "Publish view",
    what: "Replace shared.shipments_v1",
    runsAs: "platform",
    touches: [
      { schema: "kestrel_distribution.shared", access: "owns" },
    ],
  },
  {
    id: "finance",
    title: "Build report",
    what: "Lakeflow: silver + shared → gold margin",
    runsAs: "finance_deployer",
    touches: [
      { schema: "kestrel_distribution.shared", access: "reads" },
      { schema: "kestrel_finance.silver", access: "owns" },
      { schema: "kestrel_finance.gold", access: "owns" },
    ],
  },
  {
    id: "genie",
    title: "Ask Genie",
    what: "Questions over gold only",
    runsAs: "finance_analysts",
    touches: [
      { schema: "kestrel_finance.gold", access: "reads" },
    ],
  },
];
