| Result | Check | Detail |
|---|---|---|
| PASS | YAML parses (file as shipped) |  |
| PASS | Kibana 9.4.2 WorkflowSchema accepts file as shipped |  |
| PASS | [flat field names (alert_summary, application_code)] no FILL placeholder left except optional comments |  |
| PASS | [flat field names (alert_summary, application_code)] WorkflowSchema accepts filled workflow |  |
| PASS | [flat field names (alert_summary, application_code)] scheduled trigger interval valid (>=1m) |  |
| PASS | [flat field names (alert_summary, application_code)] concurrency settings kept (max 1, drop) |  |
| PASS | [flat field names (alert_summary, application_code)] step names unique |  |
| PASS | [flat field names (alert_summary, application_code)] ai.agent config (agent-id, connector-id) valid |  |
| PASS | [flat field names (alert_summary, application_code)] elasticsearch.search params valid vs ES 9.4.2 schema |  |
| PASS | [flat field names (alert_summary, application_code)] search targets alert-index |  |
| PASS | [flat field names (alert_summary, application_code)] search requests the 3 alert fields |  |
| PASS | [flat field names (alert_summary, application_code)] search sorts by timestamp field |  |
| PASS | [flat field names (alert_summary, application_code)] search skips already handled alerts |  |
| PASS | [flat field names (alert_summary, application_code)] foreach expression yields array of hits |  |
| PASS | [flat field names (alert_summary, application_code)] no new alerts -> empty array (loop skipped, run ends cleanly) |  |
| PASS | [flat field names (alert_summary, application_code)] alert a1: mark_in_progress params valid vs ES update schema |  |
| PASS | [flat field names (alert_summary, application_code)] alert a1: mark_in_progress targets the alert doc |  |
| PASS | [flat field names (alert_summary, application_code)] alert a1: started_at serialises to ISO date |  |
| PASS | [flat field names (alert_summary, application_code)] alert a1: tool call -> POST /api/agent_builder/tools/_execute |  |
| PASS | [flat field names (alert_summary, application_code)] alert a1: tool_id rendered |  |
| PASS | [flat field names (alert_summary, application_code)] alert a1: application code passed to tool unchanged |  |
| PASS | [flat field names (alert_summary, application_code)] alert a1: ai.agent input valid vs Agent Builder 9.4.2 schema |  |
| PASS | [flat field names (alert_summary, application_code)] alert a1: agent message contains alert summary |  |
| PASS | [flat field names (alert_summary, application_code)] alert a1: agent message contains application code |  |
| PASS | [flat field names (alert_summary, application_code)] alert a1: agent message contains alert time |  |
| PASS | [flat field names (alert_summary, application_code)] alert a1: agent message contains indices from tool |  |
| PASS | [flat field names (alert_summary, application_code)] alert a1: agent message contains context + format sections |  |
| PASS | [flat field names (alert_summary, application_code)] alert a1: agent message has no "undefined"/empty values |  |
| PASS | [flat field names (alert_summary, application_code)] alert a1: store_case params valid vs ES index schema |  |
| PASS | [flat field names (alert_summary, application_code)] alert a1: case written to case index with id CASE-<alert id> |  |
| PASS | [flat field names (alert_summary, application_code)] alert a1: case_number = CASE-<alert id> |  |
| PASS | [flat field names (alert_summary, application_code)] alert a1: created_at ISO date |  |
| PASS | [flat field names (alert_summary, application_code)] alert a1: alert.summary stored exactly (quotes/newlines/braces kept) |  |
| PASS | [flat field names (alert_summary, application_code)] alert a1: alert.application_code stored exactly |  |
| PASS | [flat field names (alert_summary, application_code)] alert a1: alert.timestamp ISO date |  |
| PASS | [flat field names (alert_summary, application_code)] alert a1: app_indices stored as JSON text |  |
| PASS | [flat field names (alert_summary, application_code)] alert a1: rca_report stored exactly as agent answer |  |
| PASS | [flat field names (alert_summary, application_code)] alert a1: agent_conversation_id stored |  |
| PASS | [flat field names (alert_summary, application_code)] alert a1: mark_processed valid + status processed + case number |  |
| PASS | [flat field names (alert_summary, application_code)] alert a1: failure fallback marks this alert "failed" |  |
| PASS | [flat field names (alert_summary, application_code)] alert a2: mark_in_progress params valid vs ES update schema |  |
| PASS | [flat field names (alert_summary, application_code)] alert a2: mark_in_progress targets the alert doc |  |
| PASS | [flat field names (alert_summary, application_code)] alert a2: started_at serialises to ISO date |  |
| PASS | [flat field names (alert_summary, application_code)] alert a2: tool call -> POST /api/agent_builder/tools/_execute |  |
| PASS | [flat field names (alert_summary, application_code)] alert a2: tool_id rendered |  |
| PASS | [flat field names (alert_summary, application_code)] alert a2: application code passed to tool unchanged |  |
| PASS | [flat field names (alert_summary, application_code)] alert a2: ai.agent input valid vs Agent Builder 9.4.2 schema |  |
| PASS | [flat field names (alert_summary, application_code)] alert a2: agent message contains alert summary |  |
| PASS | [flat field names (alert_summary, application_code)] alert a2: agent message contains application code |  |
| PASS | [flat field names (alert_summary, application_code)] alert a2: agent message contains alert time |  |
| PASS | [flat field names (alert_summary, application_code)] alert a2: agent message contains indices from tool |  |
| PASS | [flat field names (alert_summary, application_code)] alert a2: agent message contains context + format sections |  |
| PASS | [flat field names (alert_summary, application_code)] alert a2: agent message has no "undefined"/empty values |  |
| PASS | [flat field names (alert_summary, application_code)] alert a2: store_case params valid vs ES index schema |  |
| PASS | [flat field names (alert_summary, application_code)] alert a2: case written to case index with id CASE-<alert id> |  |
| PASS | [flat field names (alert_summary, application_code)] alert a2: case_number = CASE-<alert id> |  |
| PASS | [flat field names (alert_summary, application_code)] alert a2: created_at ISO date |  |
| PASS | [flat field names (alert_summary, application_code)] alert a2: alert.summary stored exactly (quotes/newlines/braces kept) |  |
| PASS | [flat field names (alert_summary, application_code)] alert a2: alert.application_code stored exactly |  |
| PASS | [flat field names (alert_summary, application_code)] alert a2: alert.timestamp ISO date |  |
| PASS | [flat field names (alert_summary, application_code)] alert a2: app_indices stored as JSON text |  |
| PASS | [flat field names (alert_summary, application_code)] alert a2: rca_report stored exactly as agent answer |  |
| PASS | [flat field names (alert_summary, application_code)] alert a2: agent_conversation_id stored |  |
| PASS | [flat field names (alert_summary, application_code)] alert a2: mark_processed valid + status processed + case number |  |
| PASS | [flat field names (alert_summary, application_code)] alert a2: failure fallback marks this alert "failed" |  |
| PASS | [flat field names (alert_summary, application_code)] every case-document field has an explicit mapping |  |
| PASS | [flat field names (alert_summary, application_code)] every rca_automation field written is mapped in alert-index |  |
| PASS | [nested field names (alert.summary, labels.app_code)] no FILL placeholder left except optional comments |  |
| PASS | [nested field names (alert.summary, labels.app_code)] WorkflowSchema accepts filled workflow |  |
| PASS | [nested field names (alert.summary, labels.app_code)] scheduled trigger interval valid (>=1m) |  |
| PASS | [nested field names (alert.summary, labels.app_code)] concurrency settings kept (max 1, drop) |  |
| PASS | [nested field names (alert.summary, labels.app_code)] step names unique |  |
| PASS | [nested field names (alert.summary, labels.app_code)] ai.agent config (agent-id, connector-id) valid |  |
| PASS | [nested field names (alert.summary, labels.app_code)] elasticsearch.search params valid vs ES 9.4.2 schema |  |
| PASS | [nested field names (alert.summary, labels.app_code)] search targets alert-index |  |
| PASS | [nested field names (alert.summary, labels.app_code)] search requests the 3 alert fields |  |
| PASS | [nested field names (alert.summary, labels.app_code)] search sorts by timestamp field |  |
| PASS | [nested field names (alert.summary, labels.app_code)] search skips already handled alerts |  |
| PASS | [nested field names (alert.summary, labels.app_code)] foreach expression yields array of hits |  |
| PASS | [nested field names (alert.summary, labels.app_code)] no new alerts -> empty array (loop skipped, run ends cleanly) |  |
| PASS | [nested field names (alert.summary, labels.app_code)] alert a1: mark_in_progress params valid vs ES update schema |  |
| PASS | [nested field names (alert.summary, labels.app_code)] alert a1: mark_in_progress targets the alert doc |  |
| PASS | [nested field names (alert.summary, labels.app_code)] alert a1: started_at serialises to ISO date |  |
| PASS | [nested field names (alert.summary, labels.app_code)] alert a1: tool call -> POST /api/agent_builder/tools/_execute |  |
| PASS | [nested field names (alert.summary, labels.app_code)] alert a1: tool_id rendered |  |
| PASS | [nested field names (alert.summary, labels.app_code)] alert a1: application code passed to tool unchanged |  |
| PASS | [nested field names (alert.summary, labels.app_code)] alert a1: ai.agent input valid vs Agent Builder 9.4.2 schema |  |
| PASS | [nested field names (alert.summary, labels.app_code)] alert a1: agent message contains alert summary |  |
| PASS | [nested field names (alert.summary, labels.app_code)] alert a1: agent message contains application code |  |
| PASS | [nested field names (alert.summary, labels.app_code)] alert a1: agent message contains alert time |  |
| PASS | [nested field names (alert.summary, labels.app_code)] alert a1: agent message contains indices from tool |  |
| PASS | [nested field names (alert.summary, labels.app_code)] alert a1: agent message contains context + format sections |  |
| PASS | [nested field names (alert.summary, labels.app_code)] alert a1: agent message has no "undefined"/empty values |  |
| PASS | [nested field names (alert.summary, labels.app_code)] alert a1: store_case params valid vs ES index schema |  |
| PASS | [nested field names (alert.summary, labels.app_code)] alert a1: case written to case index with id CASE-<alert id> |  |
| PASS | [nested field names (alert.summary, labels.app_code)] alert a1: case_number = CASE-<alert id> |  |
| PASS | [nested field names (alert.summary, labels.app_code)] alert a1: created_at ISO date |  |
| PASS | [nested field names (alert.summary, labels.app_code)] alert a1: alert.summary stored exactly (quotes/newlines/braces kept) |  |
| PASS | [nested field names (alert.summary, labels.app_code)] alert a1: alert.application_code stored exactly |  |
| PASS | [nested field names (alert.summary, labels.app_code)] alert a1: alert.timestamp ISO date |  |
| PASS | [nested field names (alert.summary, labels.app_code)] alert a1: app_indices stored as JSON text |  |
| PASS | [nested field names (alert.summary, labels.app_code)] alert a1: rca_report stored exactly as agent answer |  |
| PASS | [nested field names (alert.summary, labels.app_code)] alert a1: agent_conversation_id stored |  |
| PASS | [nested field names (alert.summary, labels.app_code)] alert a1: mark_processed valid + status processed + case number |  |
| PASS | [nested field names (alert.summary, labels.app_code)] alert a1: failure fallback marks this alert "failed" |  |
| PASS | [nested field names (alert.summary, labels.app_code)] alert a2: mark_in_progress params valid vs ES update schema |  |
| PASS | [nested field names (alert.summary, labels.app_code)] alert a2: mark_in_progress targets the alert doc |  |
| PASS | [nested field names (alert.summary, labels.app_code)] alert a2: started_at serialises to ISO date |  |
| PASS | [nested field names (alert.summary, labels.app_code)] alert a2: tool call -> POST /api/agent_builder/tools/_execute |  |
| PASS | [nested field names (alert.summary, labels.app_code)] alert a2: tool_id rendered |  |
| PASS | [nested field names (alert.summary, labels.app_code)] alert a2: application code passed to tool unchanged |  |
| PASS | [nested field names (alert.summary, labels.app_code)] alert a2: ai.agent input valid vs Agent Builder 9.4.2 schema |  |
| PASS | [nested field names (alert.summary, labels.app_code)] alert a2: agent message contains alert summary |  |
| PASS | [nested field names (alert.summary, labels.app_code)] alert a2: agent message contains application code |  |
| PASS | [nested field names (alert.summary, labels.app_code)] alert a2: agent message contains alert time |  |
| PASS | [nested field names (alert.summary, labels.app_code)] alert a2: agent message contains indices from tool |  |
| PASS | [nested field names (alert.summary, labels.app_code)] alert a2: agent message contains context + format sections |  |
| PASS | [nested field names (alert.summary, labels.app_code)] alert a2: agent message has no "undefined"/empty values |  |
| PASS | [nested field names (alert.summary, labels.app_code)] alert a2: store_case params valid vs ES index schema |  |
| PASS | [nested field names (alert.summary, labels.app_code)] alert a2: case written to case index with id CASE-<alert id> |  |
| PASS | [nested field names (alert.summary, labels.app_code)] alert a2: case_number = CASE-<alert id> |  |
| PASS | [nested field names (alert.summary, labels.app_code)] alert a2: created_at ISO date |  |
| PASS | [nested field names (alert.summary, labels.app_code)] alert a2: alert.summary stored exactly (quotes/newlines/braces kept) |  |
| PASS | [nested field names (alert.summary, labels.app_code)] alert a2: alert.application_code stored exactly |  |
| PASS | [nested field names (alert.summary, labels.app_code)] alert a2: alert.timestamp ISO date |  |
| PASS | [nested field names (alert.summary, labels.app_code)] alert a2: app_indices stored as JSON text |  |
| PASS | [nested field names (alert.summary, labels.app_code)] alert a2: rca_report stored exactly as agent answer |  |
| PASS | [nested field names (alert.summary, labels.app_code)] alert a2: agent_conversation_id stored |  |
| PASS | [nested field names (alert.summary, labels.app_code)] alert a2: mark_processed valid + status processed + case number |  |
| PASS | [nested field names (alert.summary, labels.app_code)] alert a2: failure fallback marks this alert "failed" |  |
| PASS | [nested field names (alert.summary, labels.app_code)] every case-document field has an explicit mapping |  |
| PASS | [nested field names (alert.summary, labels.app_code)] every rca_automation field written is mapped in alert-index |  |
| PASS | Dev Tools file: all 8 requests have valid JSON bodies |  |
| PASS | Negative test rejected: schedule below 1 minute ("30s") |  |
| PASS | on-failure block valid: iteration-on-failure |  |
| PASS | on-failure block valid: find_app_indices on-failure |  |
| PASS | on-failure block valid: run_rca_agent on-failure |  |
| PASS | Negative test rejected: invalid retry delay ("10 seconds") |  |
| PASS | Negative test rejected: missing steps |  |
| PASS | Negative test rejected: ai.agent with both connector-id and inference-id |  |
| PASS | Wrong field name renders empty (NOT an error) -> reason to verify field names with Dev Tools request 4 |  |

**141 passed, 0 failed** (total 141)
