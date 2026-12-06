// The data flow, one stage per job task, with the identity each runs as on
// the ci target and what it does to each schema. tests/js/flow.test.js checks
// every claimed access against src/platform/grants.yaml.

// The ownership slide: each domain's catalog and the schemas in it, with each
// schema's owner as grants.yaml sets it (checked in tests/js/flow.test.js).
// The platform owns both catalogs and the published interface.
export const OWNERSHIP = {
  domains: [
    {
      catalog: "kestrel_distribution",
      label: "Distribution",
      schemas: [
        { schema: "raw", owner: "distribution_deployer" },
        { schema: "silver", owner: "distribution_deployer" },
        { schema: "shared", note: "shipments_v1", owner: "platform", published: true },
      ],
    },
    {
      catalog: "kestrel_finance",
      label: "Finance",
      schemas: [
        { schema: "raw", owner: "finance_deployer" },
        { schema: "silver", owner: "finance_deployer" },
        { schema: "gold", note: "month-end margin", owner: "finance_deployer" },
      ],
    },
  ],
  platform: ["Catalogs", "Grants (grants.yaml)", "Contract gate", "CI/CD (GitHub Actions)"],
};

// One day of the flow, December 10, 2025: the day the legacy report was found
// wrong. Counted from data/generated with seed 20251231 and from
// evidence/dev/report-platform-2025-12-10.json; tests/js/flow.test.js checks
// them when those files are present.
export const DAY = {
  date: "2025-12-10",
  shipmentEvents: 101,
  orderLines: 86,
  recovered: 12,
  removed: 3,
  quarantined: 1,
  silverAdded: 97,
  freight: "39308.06",
  grossMargin: "438757.74",
};

const usd = (value) => `$${Number(value).toLocaleString("en-US", { minimumFractionDigits: 2 })}`;

export const FLOW = [
  {
    id: "deliver",
    title: "Deliver files",
    what: `${DAY.shipmentEvents} shipment events and ${DAY.orderLines} order lines land in raw`,
    runsAs: "platform",
    touches: [
      { schema: "kestrel_distribution.raw", access: "delivers" },
      { schema: "kestrel_finance.raw", access: "delivers" },
    ],
  },
  {
    id: "distribution",
    title: "Clean shipments",
    what: `${DAY.recovered} fixed, ${DAY.removed} duplicates dropped, ${DAY.quarantined} quarantined: ${DAY.silverAdded} rows into silver`,
    runsAs: "distribution_deployer",
    touches: [
      { schema: "kestrel_distribution.raw", access: "owns" },
      { schema: "kestrel_distribution.silver", access: "owns" },
    ],
  },
  {
    id: "gate",
    title: "Contract gate",
    what: "Contract, data, and Finance's query pass on the candidate view",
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
    what: "shared.shipments_v1 updated",
    runsAs: "platform",
    touches: [
      { schema: "kestrel_distribution.shared", access: "owns" },
    ],
  },
  {
    id: "finance",
    title: "Build report",
    what: `December to date in gold: freight ${usd(DAY.freight)}, margin ${usd(DAY.grossMargin)}`,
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
    what: "Analysts ask questions over gold only",
    runsAs: "finance_analysts",
    touches: [
      { schema: "kestrel_finance.gold", access: "reads" },
    ],
  },
];

// The controls slide: the path a column rename takes from pull request to
// Finance, and what each control on that path stops.
export const CONTROLS = [
  {
    id: "projection",
    where: "In the code",
    title: "Explicit projection",
    what: "shared.shipments_v1 lists every public column, so silver can rename freight_cost and the view still shows freight_cost.",
    stops: "An internal rename reaching Finance",
  },
  {
    id: "contract",
    where: "CI, every pull request",
    title: "Contract check",
    what: "Published columns are append-only, compared with main even when the pull request edits the contract file.",
    stops: "Removing or renaming a published column",
  },
  {
    id: "gate",
    where: "Workspace, before publishing",
    title: "Contract gate",
    what: "The candidate view is built and Finance's month-end query runs against it.",
    stops: "A change that alters Finance's report",
    gate: true,
  },
  {
    id: "publish",
    where: "Separate job",
    title: "Publish",
    what: "Runs only after the gate passes. A breaking change ships as a new version, shipments_v2.",
    stops: "Publishing an unchecked view",
  },
];
