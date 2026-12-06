# Automated Alert RCA – Kibana Workflow (Kibana / Elasticsearch 9.4.2, on‑prem)

Automates what you do today by hand in the Agent Builder chat: every time a new alert
lands in `alert-index`, a Kibana Workflow sends it to your Agent Builder agent, the agent
performs the root cause + health check investigation, and the result is stored as a case
document in a separate Elasticsearch index. Everything runs inside Kibana/Elasticsearch.

## Package contents

| File | Purpose |
|---|---|
| `workflow-alert-rca.yaml` | The workflow. Paste it into Kibana → Workflows → Create workflow. |
| `setup-dev-tools.txt` | Dev Tools requests: create the case index, add tracking field to `alert-index`, check/monitor/re-run requests. |
| `TESTING.md` | What was tested, results, and the acceptance test to run in your environment. |
| `test/test-results.md` | Full result table of the offline test run (141 checks). |
| `test/test.js` | The test script that was used (for reference / re-running). |

## How it works

```
 your alert script ──writes──▶ alert-index
                                   │
        (every 2 min) Workflow "alert-rca-automation"
                                   │
 1 get_new_alerts      search alert-index for docs WITHOUT rca_automation.status (max 10, oldest first)
 2 mark_in_progress    alert doc  → rca_automation.status = in_progress
 3 find_app_indices    Agent Builder tool "agent finder" (POST /api/agent_builder/tools/_execute)
                       input: application code  → output: the app's log / trace / metric indices
 4 run_rca_agent       ai.agent step → your agent, LLM connector "stock API"
                       message = alert summary + app code + alert time + indices + CONTEXT + FORMAT
                       → the agent investigates (same as in the agent chat) and answers
 5 store_case          <case index>/_doc/CASE-<alert _id>  (case number, alert info, indices, RCA report)
 6 mark_processed      alert doc  → rca_automation.status = processed, case_number
    on any error       alert doc  → rca_automation.status = failed   (workflow continues with next alert)
```

### Why polling every 2 minutes (and not "on insert")
Kibana 9.4.2 Workflows offers exactly three trigger types: `manual`, `scheduled` and `alert`
(verified in the 9.4.2 source). There is no "document indexed" trigger. The workflow therefore
polls `alert-index`; the `rca_automation.status` marker written back to each alert guarantees
that every alert is processed exactly once and none is skipped. Minimum interval is `1m`.

### Safety built in
- **No double processing**: an alert is claimed (`in_progress`) before the agent is called, and
  `settings.concurrency: {max: 1, strategy: drop}` skips a scheduled run while the previous one
  is still busy (agent investigations can take minutes).
- **Retries**: the tool call retries 2× (10 s apart), the agent call 2× (30 s apart).
- **Failure isolation**: if one alert fails, it is marked `failed` and the next alert is processed.
  Re-run failed alerts with request 8 in `setup-dev-tools.txt`.
- **Idempotent case id**: case document `_id` = case number, so a re-run overwrites instead of duplicating.

## Prerequisites (check in your environment)

1. **License: Enterprise** (Workflows requires `enterprise` in 9.4.2; Agent Builder you already use).
2. **Workflows enabled**: Stack Management → Advanced Settings → `workflows:ui:enabled` = on (default on in 9.4.2).
3. **Security / API keys enabled**: scheduled runs execute with an API key Kibana creates for the
   **user who saves the workflow**. That user needs:
   - Workflows: all privileges (Kibana feature privilege)
   - Agent Builder: read/use, and access to the agent and to the "agent finder" tool
   - Actions & Connectors: read (to use the "stock API" connector)
   - Elasticsearch index privileges: `read` + `write` on `alert-index`, `create_index` + `write` + `read` on the case index,
     plus whatever the agent needs to read the application log/trace/metric indices (same as in your chat today).
4. `alert-index` is a **regular index, not a data stream** (the workflow updates alert docs by `_id`;
   updates by id are not possible on data streams). Check: `GET _data_stream/alert-index` must return 404.
5. Your alert script must **not overwrite** existing alert documents (that would remove the
   `rca_automation` marker and the alert would be investigated again).

## Setup – step by step

1. **Dev Tools** – open `setup-dev-tools.txt`:
   - Replace `<CASE_INDEX>` with your case index name (e.g. `alert-rca-cases`). Add mappings for any extra output fields.
   - Run request 1 (create case index) and request 2 (add tracking field to `alert-index`).
   - Run request 3 (`GET alert-index/_mapping`) to read the exact names of the summary, application-code and timestamp fields.
2. **Look up IDs**:
   - Agent ID: Agent Builder → Agents → your agent (the one you use in the chat).
   - Tool ID of "agent finder": Agent Builder → Tools → the tool → ID (lowercase, no spaces, e.g. `agent-finder`),
     and the name of its input parameter.
   - Connector ID of "stock API": Stack Management → Connectors → stock API → ID (from the URL / details).
3. **Edit `workflow-alert-rca.yaml`** – every place marked `>>> FILL <<<`:

   | Where | What |
   |---|---|
   | `consts.case_index` | case index name (same as `<CASE_INDEX>`) |
   | `consts.alert_summary_field` | e.g. `alert_summary` or `alert.summary` (nested names work as-is) |
   | `consts.application_code_field` | e.g. `application_code` or `labels.app_code` |
   | `consts.timestamp_field` | e.g. `@timestamp` |
   | `consts.index_finder_tool_id` | tool ID of "agent finder" |
   | `consts.case_prefix` | optional, default `CASE-` → case number `CASE-<alert _id>` |
   | step `find_app_indices` → `tool_params` | rename key `application_code` to the tool's input parameter name |
   | step `run_rca_agent` → `agent-id` | your agent ID |
   | step `run_rca_agent` → `connector-id` | ID of the "stock API" connector |
   | step `run_rca_agent` → `## Context` | paste your context |
   | step `run_rca_agent` → `## Required output format` | paste your output format |
   | step `store_case` → `document` | optional: extra output fields (map them in the case index too) |

   Keep the indentation of the pasted context/format (12 spaces, inside the `message: |` block).
4. **Create the workflow**: Kibana → Workflows → Create → paste the YAML → Save. The editor validates
   it; there must be no red errors.
5. **Test first** – run the acceptance test in `TESTING.md` (uses the manual trigger) before relying on the schedule.
6. Leave it **enabled**; it now runs every 2 minutes.

## Operating it

| Task | How |
|---|---|
| See runs and step outputs | Workflows → `alert-rca-automation` → Executions (each step's input/output is visible) |
| Read the results | Discover on the case index, or request 6 in `setup-dev-tools.txt` |
| Status overview | request 5 (count of `processed` / `in_progress` / `failed` / `not_processed_yet`) |
| Re-run one alert / all failed | requests 7 / 8 |
| Change interval | `triggers[0].with.every` (e.g. `1m`, `5m`) |
| Pause | toggle the workflow off in the Workflows list |
| Open the agent's conversation | `agent_conversation_id` in the case doc (Agent Builder conversation) |

### Alerts stuck in `in_progress`
If Kibana is restarted in the middle of a run, an alert can stay `in_progress`. Find them with
`GET alert-index/_search {"query":{"term":{"rca_automation.status":"in_progress"}}}` and re-run with request 7.

### Backlog on first enable
On first enable, **all** existing alerts in `alert-index` are unprocessed and will be investigated
(10 per run). If you only want new alerts, first mark the old ones as skipped:
```
POST alert-index/_update_by_query
{
  "query": { "bool": { "must_not": [ { "exists": { "field": "rca_automation.status" } } ] } },
  "script": "ctx._source.rca_automation = ['status': 'skipped_backlog']"
}
```

## Optional: structured output
If you want individual fields (e.g. `root_cause`, `health_status`, `severity`) instead of one text
report, the `ai.agent` step in 9.4.2 accepts a JSON `schema` under `with:`; the result is then in
`steps.run_rca_agent.output.structured_output` and can be stored field by field in `store_case`.
Share your output format and this can be added.
