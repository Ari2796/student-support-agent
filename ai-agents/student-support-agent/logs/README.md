# Execution traces

Every agent turn writes a JSON trace here. Before you submit, keep **one trace
for each of these scenarios** and delete the rest. The four core traces are
required; the voice trace is extra credit with SPEC-09.

| File name | Scenario | Part |
|---|---|---|
| `01_rag_policy_query.json` | A policy question answered with valid citations | Core |
| `02_voice_query.json` | A spoken question (real STT, not the sidecar) | Stretch |
| `03_multi_step_tools.json` | One request that needs two or more tools | Core |
| `04_approval.json` | An action that waits for, then gets, the student's approval | Core |
| `05_simulated_failure.json` | A tool failure handled without crashing (`SUPPORT_AGENT_FAULTS`) | Core |

Record them offline (`LLM_PROVIDER=offline`). For example:

| Trace | Try |
|---|---|
| 01 | *"What is the minimum attendance needed to write exams?"* |
| 03 | *"What fees do I owe, and what is the rule on fee dues?"* |
| 04 | *"I lost my lab record, please raise a ticket"*, then *"yes"* (keep the "yes" turn) |
| 05 | Set `SUPPORT_AGENT_FAULTS=check_timetable:unavailable:1`, then *"Show my exam timetable"* |

Check your traces before you submit:

```bash
python scripts/check_traces.py
```

It fails a trace that is missing, is not valid JSON, has no model call, or does
not show its scenario: `search_policy` for 01, two or more different tools for
03, an approved `approval_decision` for 04, and a failed or retried tool call for 05.

The next module evaluates your system from these traces, so keep them unedited.
