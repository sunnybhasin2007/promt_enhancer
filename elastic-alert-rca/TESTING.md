# Testing

## 1. What was tested (offline, against Kibana 9.4.2 source code)

No Kibana or Elasticsearch instance was reachable from the build environment, so the workflow was
tested against the **actual Kibana v9.4.2 source code** (git tag `v9.4.2` of elastic/kibana), using
the exact library versions Kibana 9.4.2 ships (zod 4.3.6, liquidjs 10.25.6):

| Area | Tested with | Result |
|---|---|---|
| Workflow YAML structure, triggers, settings, consts | Kibana's own `WorkflowSchema` | pass |
| `elasticsearch.search` / `elasticsearch.index` / `elasticsearch.update` parameters | Kibana's generated ES 9.4.2 request schemas (step contracts) | pass |
| `ai.agent` step (agent-id, connector-id, message) | Agent Builder 9.4.2 step definition schemas | pass |
| `kibana.request` → `POST /api/agent_builder/tools/_execute` body (`tool_id`, `tool_params`) | Agent Builder 9.4.2 route definition | verified by source review |
| `on-failure` / `iteration-on-failure` blocks | Kibana's `WorkflowOnFailureSchema` | pass |
| Template rendering of every step (alert fields, tool output, agent answer, dates) | Kibana's real `WorkflowTemplatingEngine` with 2 simulated alerts | pass |
| Flat field names (`application_code`) **and** nested (`labels.app_code`) | both variants rendered | pass |
| Special characters in alert summary / agent answer (quotes, newlines, `\`, `<html>`, `{{ }}`) | stored byte-exact in case doc | pass |
| Dates (`created_at`, `started_at`, `failed_at`) | serialise to ISO-8601 (valid for `date` mapping) | pass |
| Empty result (no new alerts) | loop skipped, run ends cleanly | pass |
| Every case-document field has an explicit mapping; every tracking field is mapped | compared with `setup-dev-tools.txt` | pass |
| All Dev Tools request bodies are valid JSON | parsed | pass |
| Negative tests (schedule < 1m, bad retry delay, no steps, connector-id + inference-id) | must be rejected | rejected (pass) |

**Total: 141 checks, 141 passed, 0 failed.** Full table: `test/test-results.md`.

### Problems found and fixed during testing
1. `{{ execution.startedAt }}` renders as text like `Sun Dec 06 2026 …`, which a `date` field rejects
   → changed to `${{ execution.startedAt }}` (keeps the date type → ISO‑8601).
2. ES 9.4.2 search schema requires `fields` entries as objects → changed to `- field: "..."`.
3. Reading alert fields by name from `_source` fails for nested fields (e.g. `labels.app_code`)
   → the workflow now reads them through the search `fields` option, which works for flat and nested names.
4. Agent Builder tool IDs cannot contain spaces (`agent finder` is not a valid ID; the ID is e.g. `agent-finder`)
   → documented; fill in the exact ID from Agent Builder → Tools.
5. 9.4.2 has a native `ai.agent` step → used instead of calling the converse HTTP API (no HTTP timeout issues).

### Not testable offline (must be checked in your environment – section 2)
- Real execution in your Kibana (permissions, API key of the saving user, license).
- The real output of your "agent finder" tool and your agent's real answers/LLM ("stock API").
- Your real field names in `alert-index`.

Important: a **wrong field name does not cause an error** – the value is just empty. That's why
step 2.3 below checks the field names first.

## 2. Acceptance test in your environment (≈15 minutes)

1. **Setup done** – requests 1 and 2 of `setup-dev-tools.txt` ran without error; all `>>> FILL <<<` values filled.
2. **Disable the schedule while testing**: save the workflow, then toggle it **off** (manual runs still work).
3. **Field names correct** – run request 4 of `setup-dev-tools.txt` with your field names.
   Every hit must show all three fields under `fields`. If one is missing, the name is wrong.
4. **Tool works stand-alone** – in Dev Tools:
   ```
   POST kbn:/api/agent_builder/tools/_execute
   {
     "tool_id": "<your agent finder tool id>",
     "tool_params": { "<its parameter name>": "<a real application code>" }
   }
   ```
   Expect `200` and a `results` array listing the app's indices.
5. **Create a test alert** (use your real field names; keep the summary realistic so the agent can investigate):
   ```
   POST alert-index/_doc
   {
     "@timestamp": "<now, ISO-8601>",
     "<ALERT_SUMMARY_FIELD>": "<a real recent alert summary>",
     "<APPLICATION_CODE_FIELD>": "<a real application code>"
   }
   ```
   (or let your alert script create one).
6. **Run manually**: Workflows → `alert-rca-automation` → Run. Open the execution and check each step:

   | Step | Expected |
   |---|---|
   | get_new_alerts | `hits.hits` contains the test alert, `fields` filled |
   | mark_in_progress | `result: updated` |
   | find_app_indices | `results` with the app's indices (same as step 4) |
   | run_rca_agent | `message` = RCA + health check in your format |
   | store_case | `result: created`, `_id: CASE-<alert id>` |
   | mark_processed | `result: updated` |

7. **Verify data**:
   ```
   GET <CASE_INDEX>/_doc/CASE-<alert id>
   GET alert-index/_doc/<alert id>          → rca_automation.status = processed
   ```
8. **Exactly-once check**: run the workflow manually again → `get_new_alerts` must not return the test alert again.
9. **Failure path**: set `consts.index_finder_tool_id` to `does-not-exist`, create another test alert, run →
   that alert gets `rca_automation.status: failed`, the run completes. Restore the tool ID; re-run with request 7 → `processed`.
10. **Backlog decision**: if old alerts should not be investigated, run the "Backlog on first enable" request in `README.md`.
11. **Enable** the workflow. Create one more alert with your script and confirm a case appears within ~2 minutes + agent time.

## 3. Re-running the offline tests (optional)
`test/test.js` needs a sparse checkout of elastic/kibana at tag `v9.4.2` plus `zod@4.3.6`, `liquidjs@10.25.6`,
`yaml@2.8.3`, `ajv@8.18.0` and `esbuild` to bundle Kibana's schema files. It is included for transparency;
the acceptance test above is the one that matters for your environment.
