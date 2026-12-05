// A2A Interop Lab — the estate, as facts. The ONLY file in estate3d/ that knows what
// the lab is: app.js draws whatever this exports. Hand-written on purpose (the tours
// are narration, which cannot be generated), and guarded mechanically:
//   tests/unit/test_estate3d.py  — every target:/scenario:/component: resolves, every
//                                  tour hands off to something real, nothing blocked is
//                                  drawn live, and no audience string leaks internals.
//   architecture-sweep 3D phase  — regions, statuses and captions vs plan/09 + plan/03.
//
// Reference fields (never rendered): target: a config/targets.yaml key; scenario: a
// config/scenarios.yaml key; component: a string present in plan/09's L6 table;
// evidence: where a tour caption's claim comes from. Audience fields (rendered, so they
// carry no ADR/workstream numbers, repo paths, env names or ids): name, title, sub, tag,
// note, facts, t, x, d, label, lines, cloud, code.
// Chips on tour steps follow the presentation-mode evidence contract:
// verified | unverified | waiting | limit | next.

const DOC = 'https://github.com/congmingwudi/a2a-lab/blob/main/plan/09-deployment-map.md';

export const PRODUCTS = {
  console: { name: 'Lab console', color: '#7dd3fc' },
  bridge: { name: 'Bridge (Agentforce outbound)', color: '#f97316' },
  faces: { name: 'Protocol faces (REST · MCP · A2A)', color: '#a78bfa' },
  agent: { name: 'Agent runtime', color: '#f472b6' },
  shim: { name: 'Shim / fan-out (Lambda)', color: '#facc15' },
  data: { name: 'Trace + observability store', color: '#22d3ee' },
  sched: { name: 'Scheduled job', color: '#94a3b8' },
  crm: { name: 'Agentforce + CRM', color: '#00a1e0' },
  memory: { name: 'Data 360', color: '#34d399' },
  vendor: { name: 'Vendor-managed agent', color: '#fbbf24' },
};

export const LINKS_KINDS = {
  rest: { name: 'REST', color: '#38bdf8', w: 0.9 },
  mcp: { name: 'MCP', color: '#a78bfa', w: 0.9 },
  a2a: { name: 'A2A', color: '#f472b6', w: 0.9 },
  agentapi: { name: 'Agentforce Agent API', color: '#00a1e0', w: 0.9 },
  session: { name: 'Vendor agent session', color: '#fbbf24', w: 0.9 },
  iam: { name: 'AgentCore invoke (IAM-signed)', color: '#fb923c', w: 0.9 },
  internal: { name: 'Inside the platform', color: '#cbd5e1', w: 0.5 },
  memory: { name: 'Agentic Memory read/write', color: '#34d399', w: 0.9 },
  data: { name: 'Zero Copy SQL (no ETL)', color: '#22d3ee', dashed: true },
  obs: { name: 'Log harvest', color: '#64748b', dashed: true },
  planned: { name: 'Planned', color: '#94a3b8', dashed: true },
};

// Districts: one per cloud or vendor. Title + one-line subtitle float over the district.
export const ENVS = [
  { id: 'salesforce', title: 'Salesforce', sub: 'the hub every platform consults · Frankfurt' },
  { id: 'aws', title: 'AWS — us-east-1', sub: "the lab's own infrastructure, plus three agents" },
  { id: 'gcp', title: 'Google Cloud — us-central1', sub: 'Vertex AI Agent Engine' },
  { id: 'azure', title: 'Microsoft Azure — East US', sub: 'AI Foundry' },
  { id: 'heroku', title: 'Heroku', sub: 'LangGraph on its own PaaS' },
  { id: 'vendors', short: 'Vendors', title: 'Vendor-hosted agents', sub: 'Anthropic · OpenAI run these themselves' },
  { id: 'mulesoft', short: 'MuleSoft', title: 'MuleSoft Agent Fabric', sub: 'on hold — gateway stopped' },
];

export const PLATFORMS = [
  {
    id: 'sf-org', env: 'salesforce', role: 'salesforce', tag: 'SALESFORCE · CORE ORG', name: 'Agentforce org',
    x: 0, z: -230, rg: 'rg-fra', color: '#00a1e0', doc: DOC,
    note: 'The hub of the lab. Every other platform consults Agentforce, and Agentforce consults every other platform.',
    facts: ['Inbound: the Agent API, plus MCP and A2A shims (Agentforce has no generally available MCP/A2A inbound)',
      'Outbound: REST only, through an Apex action to the lab bridge'],
    blocks: [
      { id: 'af-agents', name: 'Agentforce agents', p: 'crm', component: 'A2ALab_Supply_Orchestrator', rooms: [
        { id: 'af-research', name: 'Research assistant', target: 'agentforce-rest' },
        { id: 'af-openai-twin', name: 'OpenAI Agents API twin', target: 'agentforce-openai-api' },
        { id: 'af-memory', name: 'Customer memory agent', target: 'agentforce-memory-rest' },
        { id: 'af-orch', name: 'Supply orchestrator', target: 'agentforce-orchestrator-rest' },
        { id: 'af-native-a2a', name: 'Native A2A pilot', target: 'agentforce-a2a-native', s: 'onhold',
          d: 'Agentforce\'s own A2A pilot endpoint, next to the shim. Drawn on hold: the pilot work is blocked on the platform side.' },
      ] },
      { id: 'af-apex', name: 'Apex actions', p: 'crm', component: 'A2ALabInvokeRemoteAgent', rooms: [
        { id: 'apex-summary', name: 'Get account summary', scenario: 'agentforce-to-claude',
          d: 'Reads the account, open opportunities and open cases. CRM records never leave the org.' },
        { id: 'apex-invoke', name: 'Ask remote agent', component: 'A2ALabInvokeRemoteAgent',
          d: 'The only way out: one REST callout to the lab bridge. The bridge picks the agent and protocol.' },
        { id: 'apex-case', name: 'Create follow-up case', component: 'A2ALabCreateFollowUpCase' },
      ] },
      { id: 'af-api', name: 'Agent API', p: 'crm', target: 'agentforce-rest', rooms: [
        { id: 'af-agentapi', name: 'Session + message', target: 'agentforce-rest' },
        { id: 'sf-brief', name: 'Account brief records', scenario: 'account-brief-async' },
      ] },
    ],
  },
  {
    id: 'dc-tenant', env: 'salesforce', role: 'salesforce', tag: 'SALESFORCE · DATA 360', name: 'Data 360 tenant',
    x: 0, z: -390, rg: 'rg-fra', color: '#34d399', doc: DOC,
    note: 'In the same region as the org, the normal customer shape. It reaches the lab\'s store in the US by Zero Copy.',
    blocks: [
      { id: 'dc-mem', name: 'Agentic Memory', p: 'memory', component: 'A2ALab_Memory_Case', rooms: [
        { id: 'memory', name: 'Shared customer memory', component: 'A2ALab_Memory_Case',
          d: 'One memory that agents on different platforms read and write, per customer.' },
      ] },
      { id: 'dc-zcb', name: 'Zero Copy', p: 'memory', component: 'lab.trace_events_zc', rooms: [
        { id: 'dc-zc', name: 'Federated trace tables', component: 'lab.trace_events_zc' },
        { id: 'tableau', name: 'Tableau Next dashboard', component: 'Tableau Next', s: 'planned',
          d: 'The dashboard over the federated rows is not built yet.' },
      ] },
    ],
  },
  {
    id: 'aws', env: 'aws', role: 'cloud', tag: 'AWS · us-east-1', name: 'Lab infrastructure',
    x: 0, z: 110, rg: 'rg-use1', color: '#ff9900', maxW: 330, doc: DOC,
    note: 'Not a peer platform: AWS holds the lab\'s own machinery (console, bridge, faces, shims, store, schedules) as well as three agent twins.',
    blocks: [
      { id: 'console', name: 'Lab console', p: 'console', component: 'a2alab-console', rooms: [
        { id: 'console-run', name: 'Experiments', d: 'Every experiment is fired from here, and every hop\'s raw wire bytes come back here.', component: 'a2alab-console' },
        { id: 'console-obs', name: 'Observability', component: 'a2alab-console' },
        { id: 'console-arch', name: 'Architecture', component: 'a2alab-console' },
      ] },
      { id: 'bridge', name: 'Bridge', p: 'bridge', component: 'a2alab-bridge', rooms: [
        { id: 'bridge-in', name: 'From Apex', component: 'a2alab-bridge',
          d: 'Agentforce\'s one way out. Which agent and protocol it forwards to is config, not Salesforce metadata.' },
        { id: 'bridge-poll', name: 'Fire-then-poll', component: 'a2alab-bridge',
          d: 'Submits an A2A task and polls for the result on Apex\'s behalf, because Apex can\'t poll.' },
      ] },
      { id: 'faces', name: 'Protocol faces', p: 'faces', component: 'a2alab-faces', rooms: [
        { id: 'faces-claude', name: 'Claude', target: 'claude-rest-hosted' },
        { id: 'faces-openai', name: 'OpenAI', target: 'openai-rest-hosted' },
        { id: 'faces-strands', name: 'Strands', target: 'strands-rest-hosted' },
        { id: 'faces-guide', name: 'Lab Guide', target: 'guide-rest-hosted' },
      ] },
      { id: 'agentcore', name: 'AgentCore runtimes', p: 'agent', component: 'a2alab_claude', rooms: [
        { id: 'ac-claude', name: 'Claude (SDK)', target: 'claude-agentcore' },
        { id: 'ac-openai', name: 'OpenAI (SDK)', target: 'openai-agentcore' },
        { id: 'ac-strands', name: 'Strands', target: 'strands-agentcore' },
      ] },
      { id: 'shim', name: 'Agentforce shim', p: 'shim', component: 'a2alab-af-shim', rooms: [
        { id: 'shim-mcp', name: 'MCP in', target: 'agentforce-mcp-hosted' },
        { id: 'shim-a2a', name: 'A2A in', target: 'agentforce-a2a-hosted' },
      ] },
      { id: 'fanout-b', name: 'Fan-out server', p: 'shim', component: 'a2alab-fanout-mcp', rooms: [
        { id: 'fanout', name: 'One MCP tool per unit', component: 'a2alab-fanout-mcp' },
      ] },
      { id: 'aurora', name: 'Aurora Postgres', p: 'data', component: 'Aurora', rooms: [
        { id: 'aurora-traces', name: 'Wire traces', component: 'Aurora' },
        { id: 'aurora-obs', name: 'Platform logs', component: 'Aurora' },
        { id: 'aurora-zc', name: 'Zero Copy views', component: 'lab.trace_events_zc' },
      ] },
      { id: 'sched', name: 'Schedules', p: 'sched', component: 'a2alab-obs-harvest', rooms: [
        { id: 'obs-harvest', name: '6-hourly harvest', component: 'a2alab-obs-harvest' },
        { id: 'briefs', name: 'Brief watcher', component: 'a2alab-briefs' },
      ] },
    ],
  },
  {
    id: 'gcp', env: 'gcp', role: 'cloud', tag: 'GOOGLE CLOUD · us-central1', name: 'Vertex AI Agent Engine',
    x: -560, z: -400, rg: 'rg-usc1', color: '#4285f4', doc: DOC,
    note: 'Google ADK agents deployed on Agent Engine, speaking native A2A.',
    blocks: [
      { id: 'agent-engine', name: 'Agent Engine', p: 'agent', component: 'Agent Engine', rooms: [
        { id: 'adk-research', name: 'Researcher', target: 'google-adk-a2a' },
        { id: 'adk-logistics', name: 'Logistics', target: 'adk-logistics-a2a' },
        { id: 'adk-orch', name: 'Supply orchestrator', target: 'adk-orchestrator-a2a' },
      ] },
    ],
  },
  {
    id: 'azure', env: 'azure', role: 'cloud', tag: 'AZURE · East US', name: 'AI Foundry',
    x: -560, z: -60, rg: 'rg-eastus', color: '#0078d4', doc: DOC,
    note: 'Foundry prompt agents. Their inbound A2A endpoint is a second platform-native A2A server, Entra-only.',
    blocks: [
      { id: 'foundry', name: 'Foundry agents', p: 'agent', component: 'Foundry', rooms: [
        { id: 'foundry-research', name: 'Researcher', target: 'foundry-a2a' },
        { id: 'foundry-commercial', name: 'Commercial', target: 'foundry-commercial-a2a' },
      ] },
    ],
  },
  {
    id: 'heroku', env: 'heroku', role: 'cloud', tag: 'HEROKU', name: 'LangGraph app',
    x: -560, z: 300, rg: 'rg-use1', color: '#a78bfa', doc: DOC,
    note: 'The open-source framework on its own PaaS: one web dyno serving all three faces by path.',
    blocks: [
      { id: 'langgraph', name: 'LangGraph dyno', p: 'agent', component: 'a2a-lab-langgraph', rooms: [
        { id: 'hk-rest', name: 'REST', target: 'langgraph-rest-hosted' },
        { id: 'hk-mcp', name: 'MCP', target: 'langgraph-mcp-hosted' },
        { id: 'hk-a2a', name: 'A2A', target: 'langgraph-a2a-hosted' },
      ] },
    ],
  },
  {
    id: 'anthropic', env: 'vendors', role: 'vendor', tag: 'ANTHROPIC · MANAGED AGENTS', name: 'Claude Managed Agents',
    x: 560, z: -400, rg: 'rg-vendor', color: '#d97757', doc: DOC,
    note: 'Agents Anthropic hosts and runs: the lab sends messages and executes their custom tools on its own side.',
    blocks: [
      { id: 'cma', name: 'Managed Agents', p: 'vendor', component: 'Managed Agent', rooms: [
        { id: 'anth-research', name: 'Research agent', target: 'claude-rest' },
        { id: 'anth-orch', name: 'Fan-out orchestrator', component: 'a2alab-supply-orchestrator' },
        { id: 'anth-brief', name: 'Brief researcher', scenario: 'account-brief-async' },
        { id: 'anth-sentinel', name: 'Cost sentinel', component: 'A2ALab Cost Sentinel' },
      ] },
    ],
  },
  {
    id: 'openai', env: 'vendors', role: 'vendor', tag: 'OPENAI · AGENTS API', name: 'OpenAI Agents API',
    x: 560, z: -60, rg: 'rg-vendor', color: '#10a37f', doc: DOC,
    note: 'A saved agent OpenAI hosts, with provider-run sessions: the managed counterpart of the OpenAI agent the lab hosts on AgentCore.',
    blocks: [
      { id: 'oai-api', name: 'Agents API', p: 'vendor', target: 'openai-agents-api', rooms: [
        { id: 'oai-agent', name: 'Saved research agent', target: 'openai-agents-api' },
      ] },
    ],
  },
  {
    id: 'mulesoft', env: 'mulesoft', role: 'onhold', status: 'onhold', tag: 'MULESOFT · ON HOLD', name: 'Agent Fabric broker',
    x: 560, z: 300, rg: 'rg-use1', color: '#5c6a90', doc: DOC,
    note: 'A broker deployed on MuleSoft Agent Fabric. Its gateway is stopped, so nothing routes through it today.',
    blocks: [
      { id: 'mule', name: 'Agent Network', p: 'shim', component: 'agent-network', rooms: [
        { id: 'mule-broker', name: 'A2A broker', target: 'mule-broker-a2a', s: 'onhold' },
      ] },
    ],
  },
];

// [from, to, kind, label?] — every pair a tour lights must be one of these, in this direction.
export const LINKS = [
  // Path A — Salesforce reaches out
  ['af-research', 'apex-summary', 'internal'],
  ['af-research', 'apex-invoke', 'internal'],
  ['apex-invoke', 'bridge-in', 'rest', 'Apex callout'],
  ['bridge-in', 'faces-claude', 'rest'],
  ['faces-claude', 'anth-research', 'session'],
  // Path B — a platform consults Agentforce
  ['console-run', 'faces-claude', 'rest'],
  ['faces-claude', 'af-agentapi', 'agentapi', 'ask Agentforce'],
  ['af-agentapi', 'af-research', 'internal'],
  // fan-out
  ['console-run', 'anth-orch', 'session'],
  ['anth-orch', 'console-run', 'session', 'custom tool'],
  ['console-run', 'adk-logistics', 'a2a'],
  ['console-run', 'foundry-commercial', 'a2a'],
  ['console-run', 'ac-openai', 'iam'],
  ['anth-orch', 'fanout', 'mcp', 'remote MCP'],
  ['fanout', 'adk-logistics', 'a2a'],
  ['fanout', 'foundry-commercial', 'a2a'],
  ['fanout', 'ac-openai', 'iam'],
  // async brief + fire-then-poll
  ['briefs', 'anth-brief', 'session'],
  ['briefs', 'sf-brief', 'rest'],
  ['bridge-in', 'bridge-poll', 'internal'],
  ['bridge-poll', 'hk-a2a', 'a2a', 'submit + poll'],
  // memory
  ['faces-claude', 'memory', 'memory'],
  ['console-run', 'faces-openai', 'rest'],
  ['faces-openai', 'memory', 'memory'],
  ['faces-openai', 'af-agentapi', 'agentapi'],
  ['af-agentapi', 'af-memory', 'internal'],
  ['af-memory', 'bridge-in', 'rest'],
  ['bridge-in', 'memory', 'memory'],
  // OpenAI Agents API pair
  ['console-run', 'oai-agent', 'session'],
  ['oai-agent', 'console-run', 'session', 'required action'],
  ['console-run', 'af-agentapi', 'agentapi'],
  ['af-agentapi', 'af-openai-twin', 'internal'],
  ['af-openai-twin', 'apex-invoke', 'internal'],
  ['bridge-in', 'oai-agent', 'session'],
  // observability + Zero Copy
  ['obs-harvest', 'aurora-obs', 'obs', 'harvest'],
  ['console-run', 'aurora-traces', 'obs'],
  ['aurora-zc', 'dc-zc', 'data', 'Zero Copy'],
  ['dc-zc', 'tableau', 'planned'],
  // the faces' own back ends (context, not in a tour)
  ['faces-openai', 'ac-openai', 'internal'],
  ['shim-a2a', 'af-agentapi', 'agentapi'],
  ['console-run', 'hk-rest', 'rest'],
  ['console-run', 'adk-research', 'a2a'],
  ['console-run', 'foundry-research', 'a2a'],
];

const OPEN = 'This is a story about the real system. To see it happen, run the experiment itself.';

export const FLOWS = [
  {
    id: 'path-a', name: 'Agentforce reaches out', handoff: { scenario: 'agentforce-to-claude' },
    steps: [
      { f: 'af-research', chip: 'verified', t: 'A question lands in Salesforce',
        x: 'A visitor asks the Agentforce service agent about an account. This agent owns the whole answer, so the conversation starts and ends here, in the org in Frankfurt.',
        evidence: 'scenarios.yaml agentforce-to-claude flow step 1' },
      { f: 'apex-summary', chip: 'verified', t: 'First, its own data', l: [['af-research', 'apex-summary']],
        x: 'An Apex action reads the account, its open opportunities and its cases. The CRM records never leave the org.',
        evidence: 'agentforce-to-claude flow step 2' },
      { f: 'bridge-in', chip: 'limit', t: 'Then it reaches outside, over REST', l: [['af-research', 'apex-invoke'], ['apex-invoke', 'bridge-in']],
        x: 'Agentforce\'s only way out today is a REST callout. A second Apex action calls the lab bridge in AWS us-east-1, and the bridge decides which agent and protocol to use. Switching to MCP or A2A is a config change, not a Salesforce redeploy.',
        evidence: 'CLAUDE.md Path A; plan/09 L2' },
      { f: 'faces-claude', chip: 'verified', t: 'The bridge calls Claude', l: [['bridge-in', 'faces-claude']],
        x: 'The bridge forwards just the outside-in research question to the Claude research agent. The same agent answers over REST, MCP and A2A; this leg uses REST.',
        evidence: 'agentforce-to-claude flow step 4' },
      { f: 'anth-research', chip: 'verified', t: 'Claude researches in its own sandbox', l: [['faces-claude', 'anth-research']],
        x: 'The face drives an Anthropic Managed Agents session. Claude writes the market research and does not call Salesforce back: a delegation guard stops agent-to-agent chains from looping.',
        evidence: 'delegation guard (CLAUDE.md, depth 1); flow step 5' },
      { f: 'af-research', chip: 'verified', t: 'One answer, two sources', l: [['apex-invoke', 'bridge-in'], ['bridge-in', 'faces-claude']],
        x: 'The research comes back along the same path, and the Agentforce agent replies with both sections, each one attributed. Measured end to end: about 27 to 36 seconds per turn, inside the action\'s time budget.',
        evidence: 'plan/03-results.md line ~105: 27.0–35.9 s PASS' },
    ],
  },
  {
    id: 'path-b', name: 'Claude consults Agentforce', handoff: { scenario: 'claude-to-agentforce' },
    steps: [
      { f: 'faces-claude', chip: 'verified', t: 'This time, Claude goes first', l: [['console-run', 'faces-claude']],
        x: 'The visitor talks to the Claude research agent through its REST face in AWS.',
        evidence: 'claude-to-agentforce flow step 1' },
      { f: 'anth-research', chip: 'verified', t: 'A managed session starts', l: [['faces-claude', 'anth-research']],
        x: 'The face opens an Anthropic Managed Agents session. The API key stays with the lab; the sandbox holds no credentials.',
        evidence: 'flow step 2' },
      { f: 'af-agentapi', chip: 'verified', t: 'Mid-answer, Claude asks Salesforce', l: [['faces-claude', 'af-agentapi']],
        x: 'The model asks for its ask-Agentforce tool. The lab runs that tool on its own side, not in Claude\'s sandbox, so Salesforce credentials never enter it. The tool opens a session on the Agentforce Agent API.',
        evidence: 'flow step 3; CLAUDE.md Path B host-side tool' },
      { f: 'af-research', chip: 'verified', t: 'Agentforce answers from CRM', l: [['af-agentapi', 'af-research']],
        x: 'The service agent answers from the account\'s real records.',
        evidence: 'flow step 3' },
      { f: 'faces-claude', chip: 'verified', t: 'Claude folds it in', l: [['faces-claude', 'anth-research'], ['faces-claude', 'af-agentapi']],
        x: 'Only the tool\'s result goes back into the sandbox. Claude writes one answer that combines its own research with Agentforce\'s account facts.',
        evidence: 'flow step 3' },
    ],
  },
  {
    id: 'fanout', name: 'Supplier disruption fan-out', handoff: { scenario: 'supplier-disruption-cma' },
    steps: [
      { f: 'anth-orch', chip: 'verified', t: 'A port strike, and an hour to respond', l: [['console-run', 'anth-orch']],
        x: 'A Claude orchestrator on Anthropic Managed Agents gets the situation: which orders are exposed, what the contracts say, and what to tell customers. Three questions, owned by three functions, served by three different AI platforms.',
        evidence: 'supplier-disruption-cma description + flow step 1' },
      { f: 'console-run', chip: 'verified', t: 'The lab fans out', l: [['anth-orch', 'console-run']],
        x: 'The orchestrator has one tool, and the lab runs it. The lab calls all three units at once and owns the timeouts and what happens if one fails.',
        evidence: 'flow step 1 (custom tool = host executes)' },
      { f: 'adk-logistics', chip: 'limit', t: 'Logistics, on Google', l: [['console-run', 'adk-logistics']],
        x: 'A Gemini agent on Vertex AI Agent Engine in us-central1 assesses exposure, over A2A. It is the slowest leg: in recorded runs it has timed out, and the brief says so rather than hiding it.',
        evidence: 'plan/03-results.md 2026-10-06: logistics timed out 66.4 s, coverage 2/3' },
      { f: 'foundry-commercial', chip: 'verified', t: 'Contracts, on Microsoft', l: [['console-run', 'foundry-commercial']],
        x: 'A Foundry agent in Azure East US gives the contract and penalty position, over Foundry\'s own inbound A2A.',
        evidence: 'flow step 3; plan/03 2026-10-06 commercial ok 20.0 s' },
      { f: 'ac-openai', chip: 'verified', t: 'Customer comms, on OpenAI', l: [['console-run', 'ac-openai']],
        x: 'An OpenAI Agents SDK agent on Bedrock AgentCore, in AWS, drafts customer communication points. The lab invokes it with IAM signing.',
        evidence: 'flow step 4; plan/03 customer_comms ok 21.5 s' },
      { f: 'anth-orch', chip: 'verified', t: 'One brief, with its coverage', l: [['anth-orch', 'console-run'], ['console-run', 'adk-logistics'], ['console-run', 'foundry-commercial'], ['console-run', 'ac-openai']],
        x: 'The orchestrator writes one brief plus a coverage line naming which units answered. A partial answer is labelled, never passed off as complete.',
        evidence: 'flow step 5' },
      { f: 'fanout', chip: 'verified', t: 'The other topology', l: [['anth-orch', 'fanout'], ['fanout', 'adk-logistics'], ['fanout', 'foundry-commercial'], ['fanout', 'ac-openai']],
        x: 'The same agent can instead call one remote MCP tool per unit, through the fan-out server on Lambda. Then the model, not the lab, schedules the legs. Same agent, same prompt; the topology is the variable.',
        evidence: 'scenario summary; plan/03 cma-mcp measurement' },
    ],
  },
  {
    id: 'fire-poll', name: 'Fire now, collect later', handoff: { scenario: 'account-brief-async' },
    steps: [
      { f: 'anth-brief', chip: 'verified', t: 'A schedule fires it',
        x: 'Every day, Anthropic\'s own scheduler starts a long-running research session for an account. No lab server has to stay awake waiting for it.',
        evidence: 'account-brief-async flow step 1' },
      { f: 'anth-brief', chip: 'verified', t: 'Minutes of research',
        x: 'The agent searches and reads across news, competitors, regulation and geopolitics. This takes minutes, which no synchronous call would wait for. That is the point of the pattern.',
        evidence: 'flow step 2' },
      { f: 'briefs', chip: 'verified', t: 'The lab collects the result', l: [['briefs', 'anth-brief']],
        x: 'A small watcher in AWS picks up the finished session and runs the agent\'s save tool on the lab\'s side, so Salesforce credentials never enter the sandbox.',
        evidence: 'flow step 3' },
      { f: 'sf-brief', chip: 'verified', t: 'Delivered into Salesforce', l: [['briefs', 'sf-brief']],
        x: 'The brief lands as a record on the account, with an activity and an in-app alert linking to it.',
        evidence: 'flow steps 4-5' },
      { f: 'bridge-poll', chip: 'verified', t: 'The same idea, on the A2A wire', l: [['bridge-in', 'bridge-poll'], ['bridge-poll', 'hk-a2a']],
        x: 'When Agentforce delegates to the LangGraph agent on Heroku, the bridge submits an A2A task and polls for it on Apex\'s behalf, because Apex can\'t poll. Measured: a 45-second answer that came back without a timeout.',
        evidence: 'plan/03-results.md reverse agentforce-to-langgraph 45.1 s, zero H12' },
    ],
  },
  {
    id: 'memory', name: 'Customer memory across agents',
    handoffs: [
      { scenario: 'customer-memory-claude', label: '1 · Teach Claude' },
      { scenario: 'customer-memory-openai', label: '2 · OpenAI recalls' },
      { scenario: 'customer-memory-agentforce', label: '3 · Agentforce recalls' },
    ],
    close: 'Use the same customer in all three experiments: teach Claude, then ask OpenAI and Agentforce to recall it.',
    steps: [
      { f: 'faces-claude', chip: 'verified', t: 'Teach Claude', l: [['console-run', 'faces-claude']],
        x: 'Speaking as a demo customer, the visitor tells Claude a lasting preference.',
        evidence: 'customer-memory-claude flow step 1' },
      { f: 'memory', chip: 'verified', t: 'Saved to one shared memory', l: [['faces-claude', 'memory']],
        x: 'Claude reads that customer\'s context before answering, and writes the finished turn to Data 360 Agentic Memory afterwards, in the Salesforce tenant in Frankfurt.',
        evidence: 'flow step 2' },
      { f: 'faces-openai', chip: 'verified', t: 'Later, a different agent', l: [['console-run', 'faces-openai'], ['faces-openai', 'memory']],
        x: 'An OpenAI agent, on a different platform, reads the same customer\'s memory before it answers, and recalls what Claude was told.',
        evidence: 'customer-memory-openai flow; plan/03 cross-agent continuity passed' },
      { f: 'af-research', chip: 'verified', t: 'And it acts on it', l: [['faces-openai', 'af-agentapi'], ['af-agentapi', 'af-research']],
        x: 'OpenAI asks Agentforce to open a follow-up case, and reports the case number back.',
        evidence: 'customer-memory-openai flow step 3; plan/03 ~line 1979' },
      { f: 'af-memory', chip: 'verified', t: 'Agentforce recalls it too', l: [['console-run', 'af-agentapi'], ['af-agentapi', 'af-memory']],
        x: 'The customer memory agent starts its own turn for the same customer. Its memory hook runs before it answers.',
        evidence: 'customer-memory-agentforce flow steps 1-2; plan/03-results.md WS33 core hosted run' },
      { f: 'memory', chip: 'verified', t: 'The same shared memory', l: [['af-memory', 'bridge-in'], ['bridge-in', 'memory']],
        x: 'Agentforce reaches the shared Data 360 memory through an Apex callout and the lab bridge. It recalls the preference without creating or updating a CRM record.',
        evidence: 'customer-memory-agentforce flow steps 2-3; plan/03-results.md WS33 behavioral smokes' },
      { f: 'memory', chip: 'verified', t: 'Each customer, separately', l: [['faces-claude', 'memory'], ['faces-openai', 'memory'], ['bridge-in', 'memory']],
        x: 'A second customer\'s memory stays apart. The recorded run proved isolation as well as continuity.',
        evidence: 'plan/03 ~line 1945: isolation + positive continuity' },
    ],
  },
  {
    id: 'openai-agents-api', name: 'OpenAI managed agent + twin', handoff: { scenario: 'openai-agents-api-to-agentforce' },
    steps: [
      { f: 'oai-agent', chip: 'verified', t: 'A saved agent, hosted by OpenAI', l: [['console-run', 'oai-agent']],
        x: 'OpenAI owns this agent and its sessions; the lab only sends input. It is the managed counterpart of the OpenAI agent the lab hosts itself on AgentCore, the same split Claude shows.',
        evidence: 'plan/09 WS35 section; openai-agents-api-to-agentforce flow step 1' },
      { f: 'console-run', chip: 'verified', t: 'The session asks for a tool', l: [['oai-agent', 'console-run']],
        x: 'When it needs CRM facts, the session pauses on a required action. The lab runs that function on its own side.',
        evidence: 'flow step 2' },
      { f: 'af-openai-twin', chip: 'verified', t: 'A dedicated Agentforce twin', l: [['console-run', 'af-agentapi'], ['af-agentapi', 'af-openai-twin']],
        x: 'The lab calls an Agentforce twin built just for this pair. It reads accounts, and creates or updates cases only when explicitly asked.',
        evidence: 'flow step 3; live account + Case probes passed' },
      { f: 'bridge-in', chip: 'verified', t: 'And the other direction', l: [['af-openai-twin', 'apex-invoke'], ['apex-invoke', 'bridge-in'], ['bridge-in', 'oai-agent']],
        x: 'The twin can also call out. Its Apex action goes through the bridge to the saved OpenAI agent, and the lab polls the managed session for the answer.',
        evidence: 'agentforce-to-openai-agents-api flow' },
      { f: 'af-openai-twin', chip: 'verified', t: 'Measured', l: [['bridge-in', 'oai-agent']],
        x: 'One recorded reverse turn took 44.6 seconds, 31.8 of them in the external research, inside Agentforce\'s action time budget.',
        evidence: 'plan/03-results.md: 44.6 s total; remote action 31.8 s' },
    ],
  },
  {
    id: 'zero-copy', name: 'Zero Copy across the Atlantic', handoff: { level: 'L5.8' },
    steps: [
      { f: 'aurora-traces', chip: 'verified', t: 'Every hop, recorded', l: [['console-run', 'aurora-traces']],
        x: 'Every hop the lab drives lands, with its raw wire bytes, in one Postgres store in AWS us-east-1.',
        evidence: 'trace layer (CLAUDE.md); plan/09 L5' },
      { f: 'obs-harvest', chip: 'verified', t: 'Platform logs join them', l: [['obs-harvest', 'aurora-obs']],
        x: 'Every six hours a harvest pulls each platform\'s own execution logs into the same store, so the outside view and the inside view sit side by side.',
        evidence: 'plan/09 L5; harvest Lambda 6h' },
      { f: 'dc-zc', chip: 'verified', t: 'Salesforce reads it in place', l: [['aurora-zc', 'dc-zc']],
        x: 'Data 360, in Frankfurt, federates those tables by Zero Copy: live SQL across the Atlantic with no ETL and no copy. The rows never leave us-east-1.',
        evidence: 'plan/09 L5.8; plan/03 2026-08-08' },
      { f: 'dc-zc', chip: 'verified', t: 'Measured', l: [['aurora-zc', 'dc-zc']],
        x: 'Through Data 360, a full pull of about 3,000 rows took 7.4 seconds, and a five-row query came back in under a second.',
        evidence: 'plan/03-results.md 2026-08-08: 2,999 rows 7.4 s; 5-row sub-second' },
      { f: 'tableau', chip: 'next', t: 'Next: a dashboard on top', l: [['dc-zc', 'tableau']],
        x: 'A Tableau Next dashboard over these rows is the next build. Its render time will be measured, not modelled.',
        evidence: 'plan/09 L5.8 (record render time once the dashboard exists)' },
    ],
  },
];
// Every tour's closing card points at the real thing; a multi-experiment tour
// can explain the order in which to open its handoffs.
for (const f of FLOWS) f.close ||= OPEN;

// ---------------------------------------------------------------- the regions view
export const REGIONS = [
  { id: 'rg-use1', code: 'us-east-1', name: 'N. Virginia', lon: -77.5, lat: 39.0, radius: 16, lab: [26, -40], color: '#ff9900',
    countries: ['United States of America'], cloud: 'AWS · plus Heroku and MuleSoft',
    note: 'The lab\'s own infrastructure: console, bridge, faces, AgentCore runtimes, Lambdas, the Postgres store and the schedules.',
    lines: ['Everything the console runs is fired from here', 'The trace store every number comes from'], doc: DOC },
  { id: 'rg-eastus', code: 'East US', name: 'Virginia', lon: -80.5, lat: 34.6, radius: 8, lab: [6, 36], color: '#0078d4',
    cloud: 'Microsoft Azure', note: 'Foundry agents. Azure East US and AWS us-east-1 are both in Virginia, a few hundred kilometres apart.',
    lines: ['Researcher and commercial agents'], doc: DOC },
  { id: 'rg-usc1', code: 'us-central1', name: 'Iowa', lon: -95.9, lat: 41.3, radius: 11, lab: [-34, 26], color: '#4285f4',
    cloud: 'Google Cloud', note: 'Vertex AI Agent Engine: the Google ADK researcher, logistics and orchestrator agents.',
    lines: ['Native A2A'], doc: DOC },
  { id: 'rg-fra', code: 'EU · Frankfurt', name: 'Germany', lon: 8.7, lat: 50.1, radius: 14, color: '#00a1e0',
    countries: ['Germany'], cloud: 'Salesforce org + Data 360 tenant',
    note: 'The org and its Data 360 tenant are in the same region, the normal customer shape. Only the lab\'s store is across the Atlantic, and that hop is the real one worth measuring.',
    lines: ['Agentforce agents, Apex actions', 'Agentic Memory, Zero Copy connection'], doc: DOC },
  { id: 'rg-vendor', code: 'Vendor-hosted', name: 'region not published', lon: -42, lat: 28, radius: 13, color: '#d97757',
    cloud: 'Anthropic · OpenAI',
    note: 'Managed agents run in their vendor\'s own cloud, and the vendors don\'t say which region. They are drawn out at sea rather than placed on a guess.',
    lines: ['Claude Managed Agents', 'OpenAI Agents API'], doc: DOC },
];

export const SITES = [
  { id: 's-console', rg: 'rg-use1', at: [-6, -4], bars: [{ c: 'console', h: 14 }, { c: 'bridge', h: 12 }, { c: 'faces', h: 12 }],
    label: 'Console · bridge · faces', name: 'Console, bridge and protocol faces', refs: ['console', 'bridge', 'faces'],
    d: 'Container services behind one load balancer. Every experiment starts here.' },
  { id: 's-agentcore', rg: 'rg-use1', at: [7, -6], bars: [{ c: 'agent', h: 10 }, { c: 'agent', h: 10 }, { c: 'agent', h: 10 }],
    label: 'AgentCore', name: 'Bedrock AgentCore runtimes', refs: ['agentcore'], d: 'Claude, OpenAI and Strands agents, each in its own runtime.' },
  { id: 's-aurora', rg: 'rg-use1', at: [1, 6], bars: [{ c: 'data', h: 16 }], label: 'Aurora', name: 'Aurora Postgres store', refs: ['aurora'],
    d: 'Wire traces and harvested platform logs. Data 360 reads it in place.' },
  { id: 's-lambda', rg: 'rg-use1', at: [10, 5], bars: [{ c: 'shim', h: 8 }, { c: 'shim', h: 8 }, { c: 'sched', h: 6 }],
    label: 'Lambdas', name: 'Shim, fan-out and harvest functions', refs: ['shim', 'fanout-b', 'sched'] },
  { id: 's-heroku', rg: 'rg-use1', at: [-13, 9], bars: [{ c: 'agent', h: 9 }], label: 'Heroku · LangGraph', name: 'Heroku LangGraph app', refs: ['heroku'],
    d: 'Runs in Heroku\'s US Common Runtime, which is hosted in AWS us-east-1, next to the rest of the lab.', facts: ['Region: Heroku us (AWS us-east-1), confirmed 2026-12-03'] },
  { id: 's-mule', rg: 'rg-use1', at: [-14, -9], bars: [{ c: 'shim', h: 6 }], s: 'planned', label: 'MuleSoft (stopped)', name: 'MuleSoft Agent Fabric gateway', refs: ['mulesoft'],
    d: 'Deployed, then stopped. On hold.' },
  { id: 's-gcp', rg: 'rg-usc1', at: [0, 0], bars: [{ c: 'agent', h: 10 }, { c: 'agent', h: 10 }, { c: 'agent', h: 10 }], label: 'Agent Engine', name: 'Vertex AI Agent Engine', refs: ['gcp'] },
  { id: 's-azure', rg: 'rg-eastus', at: [0, 0], bars: [{ c: 'agent', h: 10 }, { c: 'agent', h: 10 }], label: 'Foundry', name: 'Azure AI Foundry', refs: ['azure'] },
  { id: 's-sforg', rg: 'rg-fra', at: [-6, 0], bars: [{ c: 'crm', h: 14 }, { c: 'crm', h: 10 }], label: 'Agentforce org', name: 'Salesforce core org', refs: ['sf-org'] },
  { id: 's-dc', rg: 'rg-fra', at: [7, 0], bars: [{ c: 'memory', h: 12 }, { c: 'memory', h: 9 }], label: 'Data 360', name: 'Data 360 tenant', refs: ['dc-tenant'] },
  { id: 's-anth', rg: 'rg-vendor', at: [-6, 0], bars: [{ c: 'vendor', h: 11 }], label: 'Anthropic', name: 'Claude Managed Agents', refs: ['anthropic'] },
  { id: 's-oai', rg: 'rg-vendor', at: [7, 0], bars: [{ c: 'vendor', h: 9 }], label: 'OpenAI', name: 'OpenAI Agents API', refs: ['openai'] },
];

export const HOPS = [
  { n: 1, a: 's-sforg', b: 's-console', kind: 'out', name: 'Agentforce calls the bridge', d: 'Path A: the Apex callout crosses from Frankfurt to Virginia.' },
  { n: 2, a: 's-console', b: 's-anth', kind: 'out', name: 'The bridge calls a managed agent', d: 'Into the vendor\'s own cloud.' },
  { n: 3, a: 's-console', b: 's-sforg', kind: 'back', name: 'The answer returns to the org', d: 'Back across the Atlantic, inside the action budget.' },
  { n: 4, a: 's-console', b: 's-gcp', kind: 'out', name: 'Fan-out: logistics leg', d: 'Virginia to Iowa, over A2A.' },
  { n: 5, a: 's-console', b: 's-azure', kind: 'stay', name: 'Fan-out: contracts leg', d: 'Virginia to Virginia, across two clouds.' },
  { n: 6, a: 's-console', b: 's-agentcore', kind: 'stay', name: 'Fan-out: comms leg', d: 'Inside AWS us-east-1.' },
  { n: 7, a: 's-dc', b: 's-aurora', kind: 'out', name: 'Zero Copy query', d: 'Data 360 in Frankfurt queries the store in Virginia, live.' },
  { n: 8, a: 's-aurora', b: 's-dc', kind: 'back', name: 'Rows stream back, no copy kept', d: 'Measured: about 3,000 rows in 7.4 seconds.' },
  { n: 9, a: 's-sforg', b: 's-dc', kind: 'stay', name: 'Org and tenant, together', d: 'Both in Frankfurt: the normal customer shape.' },
  { n: 10, a: 's-console', b: 's-heroku', kind: 'stay', name: 'The bridge polls LangGraph', d: 'Fire-then-poll over A2A.' },
];
