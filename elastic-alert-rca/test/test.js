/* Offline test of workflow-alert-rca.yaml against Kibana v9.4.2 source code
 * (real WorkflowSchema, real ES step param schemas, real ai.agent step schemas,
 *  real WorkflowTemplatingEngine with liquidjs 10.25.6 / zod 4.3.6). */
const fs = require('fs');
const path = require('path');
const YAML = require('yaml');
const k = require('./kibana_bundle.js');

const WF_PATH = process.argv[2];
const SETUP_PATH = process.argv[3];
const results = [];
let failures = 0;
const check = (name, cond, detail = '') => {
  results.push({ name, ok: !!cond, detail });
  if (!cond) failures++;
};

const raw = fs.readFileSync(WF_PATH, 'utf8');

// ---------------------------------------------------------------- 1. YAML + schema (as shipped, with FILL placeholders)
let doc;
try { doc = YAML.parse(raw); check('YAML parses (file as shipped)', true); }
catch (e) { check('YAML parses (file as shipped)', false, e.message); process.exit(1); }
let r = k.WorkflowSchema.safeParse(doc);
check('Kibana 9.4.2 WorkflowSchema accepts file as shipped', r.success, r.success ? '' : JSON.stringify(r.error.issues, null, 1));

// ---------------------------------------------------------------- 2. Fill placeholders with test values (two variants)
const fill = (text, v) => text
  .replace('>>> FILL: case/output index name, e.g. alert-rca-cases <<<', 'alert-rca-cases')
  .replace('>>> FILL: field holding the alert summary <<<', v.summary)
  .replace('>>> FILL: field holding the application code <<<', v.app)
  .replace('>>> FILL: alert timestamp field, e.g. @timestamp <<<', '@timestamp')
  .replace(">>> FILL: tool ID of 'agent finder' <<<", 'agent-finder')
  .replace(">>> FILL: ID of the Agent Builder agent you use in the agent chat <<<", 'rca-agent')
  .replace(">>> FILL: connector ID of 'stock API' (Stack Management > Connectors) <<<", 'stock-api-connector-id')
  .replace('>>> FILL: paste your investigation context here <<<', 'TEST CONTEXT')
  .replace('>>> FILL: paste your RCA + health check output format here <<<', 'TEST FORMAT');

const variants = [
  { label: 'flat field names (alert_summary, application_code)', summary: 'alert_summary', app: 'application_code' },
  { label: 'nested field names (alert.summary, labels.app_code)', summary: 'alert.summary', app: 'labels.app_code' },
];

for (const v of variants) {
  const filledText = fill(raw, v);
  const wf = YAML.parse(filledText);
  const P = `[${v.label}] `;
  check(P + 'no FILL placeholder left except optional comments', !/>>> FILL/.test(filledText.split('\n').filter(l => !l.trim().startsWith('#')).join('\n')));
  r = k.WorkflowSchema.safeParse(wf);
  check(P + 'WorkflowSchema accepts filled workflow', r.success, r.success ? '' : JSON.stringify(r.error.issues));
  const parsed = r.data;

  // triggers / settings
  check(P + 'scheduled trigger interval valid (>=1m)', /^(([6-9]\d|\d{3,})s|\d+[mhd])$/.test(wf.triggers[0].with.every));
  check(P + 'concurrency settings kept (max 1, drop)', parsed.settings?.concurrency?.max === 1 && parsed.settings.concurrency.strategy === 'drop');

  // step lookup
  const top = wf.steps;
  const loop = top.find(s => s.type === 'foreach');
  const inner = Object.fromEntries(loop.steps.map(s => [s.name, s]));
  const fallback = loop['iteration-on-failure'].fallback[0];
  const allNames = [...top.map(s => s.name), ...loop.steps.map(s => s.name), fallback.name];
  check(P + 'step names unique', new Set(allNames).size === allNames.length);

  // ai.agent step-level config + input schema
  const ag = inner.run_rca_agent;
  r = k.AgentConfigSchema.safeParse({ 'agent-id': ag['agent-id'], 'connector-id': ag['connector-id'], 'create-conversation': ag['create-conversation'] });
  check(P + 'ai.agent config (agent-id, connector-id) valid', r.success, r.success ? '' : JSON.stringify(r.error.issues));

  // ---------------------------------------------------------------- 3. Simulated execution with Kibana's templating engine
  const eng = new k.WorkflowTemplatingEngine();
  const startedAt = new Date('2026-12-06T10:00:00.000Z');
  const ctx = {
    consts: wf.consts, execution: { id: 'exec-123', isTestRun: false, startedAt, url: 'http://kibana/x' },
    workflow: { id: 'wf-1', name: wf.name, enabled: true, spaceId: 'default' }, kibanaUrl: 'http://kibana', now: startedAt, steps: {},
  };
  const nasty = 'CPU > 90% on "pay-api"\nline2 with \\ backslash & <html> {{ not_a_template }}';
  const alerts = [
    { _index: 'alert-index', _id: 'a1', fields: { [v.summary]: ['High error rate on checkout'], [v.app]: ['APP001'], '@timestamp': ['2026-12-06T09:58:00.000Z'] } },
    { _index: 'alert-index', _id: 'a2', fields: { [v.summary]: [nasty], [v.app]: ['APP-002'], '@timestamp': ['2026-12-06T09:59:00.000Z'] } },
  ];

  // step 1: search
  const searchParams = eng.render(top[0].with, ctx);
  r = k.SEARCH_CONTRACT.paramsSchema.safeParse(searchParams);
  check(P + 'elasticsearch.search params valid vs ES 9.4.2 schema', r.success, r.success ? '' : JSON.stringify(r.error.issues).slice(0, 500));
  check(P + 'search targets alert-index', searchParams.index === 'alert-index');
  check(P + 'search requests the 3 alert fields', JSON.stringify(searchParams.fields.map(f => f.field)) === JSON.stringify([v.summary, v.app, '@timestamp']));
  check(P + 'search sorts by timestamp field', searchParams.sort[0] === '@timestamp');
  check(P + 'search skips already handled alerts', searchParams.query.bool.must_not[0].exists.field === 'rca_automation.status');
  ctx.steps.get_new_alerts = { output: { hits: { hits: alerts } } };

  // foreach expression
  const items = eng.evaluateExpression(loop.foreach, ctx);
  check(P + 'foreach expression yields array of hits', Array.isArray(items) && items.length === 2);

  // empty result set
  const emptyItems = eng.evaluateExpression(loop.foreach, { ...ctx, steps: { get_new_alerts: { output: { hits: { hits: [] } } } } });
  check(P + 'no new alerts -> empty array (loop skipped, run ends cleanly)', Array.isArray(emptyItems) && emptyItems.length === 0);

  items.forEach((item, index) => {
    const Q = `${P}alert ${item._id}: `;
    const c = { ...ctx, steps: { ...ctx.steps }, foreach: { items, index, total: items.length, item } };
    const summary = item.fields[v.summary][0], app = item.fields[v.app][0];

    // mark_in_progress
    let p = eng.render(inner.mark_in_progress.with, c);
    r = k.UPDATE.UPDATE_CONTRACT.paramsSchema.safeParse(JSON.parse(JSON.stringify(p)));
    check(Q + 'mark_in_progress params valid vs ES update schema', r.success, r.success ? '' : JSON.stringify(r.error.issues).slice(0, 400));
    check(Q + 'mark_in_progress targets the alert doc', p.index === 'alert-index' && p.id === item._id);
    check(Q + 'started_at serialises to ISO date', JSON.parse(JSON.stringify(p)).doc.rca_automation.started_at === '2026-12-06T10:00:00.000Z');

    // find_app_indices
    p = eng.render(inner.find_app_indices.with, c);
    check(Q + 'tool call -> POST /api/agent_builder/tools/_execute', p.method === 'POST' && p.path === '/api/agent_builder/tools/_execute');
    check(Q + 'tool_id rendered', p.body.tool_id === 'agent-finder');
    check(Q + 'application code passed to tool unchanged', p.body.tool_params.application_code === app);
    const toolOut = { results: [{ type: 'other', data: { logs: `logs-${app}-*`, traces: `traces-apm-${app}`, metrics: `metrics-${app}-*` } }] };
    c.steps.find_app_indices = { output: toolOut };

    // run_rca_agent
    p = eng.render(inner.run_rca_agent.with, c);
    r = k.AgentInputSchema.safeParse(p);
    check(Q + 'ai.agent input valid vs Agent Builder 9.4.2 schema', r.success, r.success ? '' : JSON.stringify(r.error.issues));
    check(Q + 'agent message contains alert summary', p.message.includes(summary));
    check(Q + 'agent message contains application code', p.message.includes(`Application code: ${app}`));
    check(Q + 'agent message contains alert time', p.message.includes('Alert time: 2026-12-0'));
    check(Q + 'agent message contains indices from tool', p.message.includes(`logs-${app}-*`) && p.message.includes(`traces-apm-${app}`));
    check(Q + 'agent message contains context + format sections', p.message.includes('TEST CONTEXT') && p.message.includes('TEST FORMAT'));
    check(Q + 'agent message has no "undefined"/empty values', !/undefined|: \n/.test(p.message));
    const agentOut = { message: '## Root cause\nDB pool exhausted "quoted" \\ back\n## Health\nDEGRADED', conversation_id: 'conv-9' };
    r = k.AgentOutputSchema.safeParse(agentOut);
    c.steps.run_rca_agent = { output: agentOut };

    // store_case
    p = eng.render(inner.store_case.with, c);
    const sent = JSON.parse(JSON.stringify(p));
    r = k.INDEX_CONTRACT.paramsSchema.safeParse(sent);
    check(Q + 'store_case params valid vs ES index schema', r.success, r.success ? '' : JSON.stringify(r.error.issues).slice(0, 400));
    check(Q + 'case written to case index with id CASE-<alert id>', sent.index === 'alert-rca-cases' && sent.id === `CASE-${item._id}`);
    const d = sent.document;
    check(Q + 'case_number = CASE-<alert id>', d.case_number === `CASE-${item._id}`);
    check(Q + 'created_at ISO date', d.created_at === '2026-12-06T10:00:00.000Z');
    check(Q + 'alert.summary stored exactly (quotes/newlines/braces kept)', d.alert.summary === summary);
    check(Q + 'alert.application_code stored exactly', d.alert.application_code === app);
    check(Q + 'alert.timestamp ISO date', !isNaN(Date.parse(d.alert.timestamp)));
    check(Q + 'app_indices stored as JSON text', JSON.parse(d.app_indices)[0].data.logs === `logs-${app}-*`);
    check(Q + 'rca_report stored exactly as agent answer', d.rca_report === agentOut.message);
    check(Q + 'agent_conversation_id stored', d.agent_conversation_id === 'conv-9');
    c.caseDoc = d;

    // mark_processed
    p = eng.render(inner.mark_processed.with, c);
    r = k.UPDATE.UPDATE_CONTRACT.paramsSchema.safeParse(p);
    check(Q + 'mark_processed valid + status processed + case number', r.success && p.doc.rca_automation.status === 'processed' && p.doc.rca_automation.case_number === `CASE-${item._id}`);

    // failure fallback
    p = JSON.parse(JSON.stringify(eng.render(fallback.with, c)));
    r = k.UPDATE.UPDATE_CONTRACT.paramsSchema.safeParse(p);
    check(Q + 'failure fallback marks this alert "failed"', r.success && p.id === item._id && p.doc.rca_automation.status === 'failed' && p.doc.rca_automation.failed_at === '2026-12-06T10:00:00.000Z');
    ctx.lastCaseDoc = d;
  });

  // ---------------------------------------------------------------- 4. case document fields all covered by the mapping
  const setup = fs.readFileSync(SETUP_PATH, 'utf8');
  const caseMapping = JSON.parse(setup.match(/PUT <CASE_INDEX>\n(\{[\s\S]*?\n\})\n/)[1]);
  const mapped = new Set();
  const walk = (props, pre) => Object.entries(props).forEach(([kk, vv]) => vv.properties ? walk(vv.properties, pre + kk + '.') : mapped.add(pre + kk));
  walk(caseMapping.mappings.properties, '');
  const used = [];
  const walkDoc = (o, pre) => Object.entries(o).forEach(([kk, vv]) => vv && typeof vv === 'object' && !Array.isArray(vv) ? walkDoc(vv, pre + kk + '.') : used.push(pre + kk));
  walkDoc(ctx.lastCaseDoc, '');
  const unmapped = used.filter(f => !mapped.has(f));
  check(P + 'every case-document field has an explicit mapping', unmapped.length === 0, unmapped.join(', '));

  const alertMap = JSON.parse(setup.match(/PUT alert-index\/_mapping\n(\{[\s\S]*?\n\})\n/)[1]);
  const tracked = Object.keys(alertMap.properties.rca_automation.properties);
  const written = new Set();
  [inner.mark_in_progress, inner.mark_processed, fallback].forEach(s => Object.keys(s.with.doc.rca_automation).forEach(f => written.add(f)));
  check(P + 'every rca_automation field written is mapped in alert-index', [...written].every(f => tracked.includes(f)), [...written].filter(f => !tracked.includes(f)).join(','));
}

// ---------------------------------------------------------------- 5. Dev Tools file: every JSON body parses
const setup = fs.readFileSync(SETUP_PATH, 'utf8');
const reqs = setup.split(/\n(?=(?:GET|PUT|POST|DELETE) )/).filter(b => /^(GET|PUT|POST|DELETE) /.test(b.trim()));
let bad = [];
reqs.forEach(b => {
  const lines = b.trim().split('\n'); const line0 = lines[0];
  const body = lines.slice(1).filter(l => !l.trim().startsWith('#')).join('\n').trim();
  if (body) { try { JSON.parse(body); } catch (e) { bad.push(line0 + ': ' + e.message); } }
});
check(`Dev Tools file: all ${reqs.length} requests have valid JSON bodies`, bad.length === 0, bad.join('; '));

// ---------------------------------------------------------------- 6. Negative tests: schema catches mistakes
const neg = (label, mut) => { const w = YAML.parse(fill(raw, variants[0])); mut(w); const rr = k.WorkflowSchema.safeParse(w); check('Negative test rejected: ' + label, !rr.success); };
neg('schedule below 1 minute ("30s")', w => { w.triggers[0].with.every = '30s'; });
{
  const w = YAML.parse(fill(raw, variants[0]));
  const loopStep = w.steps.find(s => s.type === 'foreach');
  const blocks = [['iteration-on-failure', loopStep['iteration-on-failure']], ...loopStep.steps.filter(s => s['on-failure']).map(s => [s.name + ' on-failure', s['on-failure']])];
  blocks.forEach(([n, b]) => { const rr = k.WorkflowOnFailureSchema.safeParse(b); check(`on-failure block valid: ${n}`, rr.success, rr.success ? '' : JSON.stringify(rr.error.issues)); });
  const rr = k.WorkflowOnFailureSchema.safeParse({ retry: { 'max-attempts': 2, delay: '10 seconds' } });
  check('Negative test rejected: invalid retry delay ("10 seconds")', !rr.success);
}
neg('missing steps', w => { w.steps = []; });
{
  const rr = k.AgentConfigSchema.safeParse({ 'connector-id': 'a', 'inference-id': 'b' });
  check('Negative test rejected: ai.agent with both connector-id and inference-id', !rr.success);
}
{
  const eng = new k.WorkflowTemplatingEngine();
  const out = eng.render({ m: '{{ foreach.item.fields[consts.f][0] }}' }, { consts: { f: 'wrong_field' }, foreach: { item: { fields: {} } } });
  check('Wrong field name renders empty (NOT an error) -> reason to verify field names with Dev Tools request 4', out.m === '');
}

// ---------------------------------------------------------------- report
const lines = results.map(x => `| ${x.ok ? 'PASS' : '**FAIL**'} | ${x.name.replace(/\|/g, '\\|')} | ${x.detail ? x.detail.replace(/\|/g, '\\|').replace(/\n/g, ' ').slice(0, 300) : ''} |`);
const md = `| Result | Check | Detail |\n|---|---|---|\n${lines.join('\n')}\n\n**${results.length - failures} passed, ${failures} failed** (total ${results.length})\n`;
fs.writeFileSync(path.join(__dirname, 'results.md'), md);
console.log(md);
process.exit(failures ? 1 : 0);
