# Architecture guide

## One turn, end to end

```mermaid
sequenceDiagram
    actor Student
    participant Voice as voice/pipeline.py
    participant Agent as agent_loop/loop.py
    participant Router as agent_loop/router.py
    participant LLM as llm/nexus_client.py
    participant Exec as tools/executor.py
    participant Tools as tools/builtin.py
    participant Trace as logs/trace.py

    Student->>Voice: audio (optional)
    Voice->>Agent: transcript text
    Student->>Agent: or typed text
    Agent->>Router: classify (SPEC-10)
    Agent->>LLM: system prompt + history + tool schemas
    LLM-->>Agent: text, or tool calls
    Agent->>Exec: each tool call
    Exec->>Tools: validated arguments (SPEC-06)
    Tools-->>Exec: data or ToolError
    Exec-->>Agent: ToolResult
    Agent->>LLM: history + tool results (repeat)
    LLM-->>Agent: final answer
    Agent->>Trace: write JSON trace
    Agent-->>Student: reply (spoken via TTS if voice)
```

## Code map

```mermaid
flowchart TB
    CLI["cli.py / app.py<br/>wiring and commands"] --> Loop["agent_loop/loop.py<br/>reasoning-and-action loop"]
    Loop --> Router["agent_loop/router.py<br/>route + tool scoping"]
    Loop --> LLM["llm/<br/>Nexus API client,<br/>offline, scripted"]
    Loop --> Exec["tools/executor.py<br/>validation, timeouts, retries"]
    Exec --> Tools["tools/builtin.py<br/>the ten tools"]
    Tools --> Guard["guardrails/access.py<br/>own records only"]
    Tools --> Flow["workflows/eligibility.py<br/>deterministic rules"]
    Tools --> RAG["rag/<br/>chunker, embedder, BM25, retrievers"]
    Tools --> Data["campus_data.py<br/>data/*.json"]
    Loop --> Approval["guardrails/approval.py<br/>human-in-the-loop"]
    Loop --> Ground["guardrails/grounding.py<br/>citation checks"]
    Loop --> Mem["memory/<br/>session, SQLite store, context window"]
    Loop --> Trace["logs/trace.py<br/>JSON traces"]
    Voice["voice/<br/>STT, TTS, pipeline"] --> Loop
```

## Key ideas

**Provider-neutral history.** The loop stores messages in one shape
(`messages.py`). `llm/nexus_client.py` converts that shape to the Nexus Chat
Completions format. If the history is wrong (for example, a tool call without a
result), the API rejects it.

**Tools never raise into the loop.** Tools raise `ToolError` subclasses. The
executor turns every outcome into a `ToolResult`, which goes back to the model
as JSON: `{"ok": true, "data": ...}` or `{"ok": false, "error": {...}}`.

**Rules in code, not in prompts.** The system prompt asks the model to behave,
but privacy, approvals and eligibility are enforced in Python. A model can be
talked out of a prompt, not out of an `if` statement.

**Approvals pause the turn.** A state-changing tool call becomes a
`PendingAction` on the session, and the turn ends with `awaiting_approval`. The
student's next message is read as yes or no before anything else happens.

**Deterministic tests.** `llm/scripted.py` replays fixed model responses, so
the spec tests run offline and give the same result each time. The CLI uses
`llm/offline.py`, a keyword-based stand-in, so the agent runs without a key.

**Traces.** Each trace has an `llm` block (provider, model, endpoint) from
`llm_info()` in `llm/base.py`. `scripts/check_traces.py` checks that each
submitted trace shows its scenario.

## Tools

| Tool | Changes state | Notes |
|---|---|---|
| `search_policy` | No | Returns chunks with citation ids |
| `get_student_profile` | No | Own record only (SPEC-01) |
| `check_fee_status` | No | Own record only |
| `check_timetable` | No | Own record only |
| `check_lab_records` | No | Own record only |
| `check_exam_eligibility` | No | Workflow (SPEC-07) |
| `list_my_tickets` | No | |
| `create_ticket` | Yes | Needs approval |
| `request_leave` | Yes | Needs approval |
| `request_bonafide_certificate` | Yes | Needs approval |

## Starter status

| Area | Status | Spec |
|---|---|---|
| Prompts, CLI, LLM clients, traces | Working | |
| Record tools | Privacy defect | SPEC-01 |
| Chunker | Loses and mislabels text | SPEC-02 |
| Loop: several tool calls per step, step limit | Defect | SPEC-03 |
| Approval | Misreads replies, reuses approval | SPEC-04 |
| BM25, hybrid retrieval, grounding | Not implemented | SPEC-05 |
| Validation, timeouts, retries | Not implemented | SPEC-06 |
| Exam eligibility workflow | Not implemented | SPEC-07 |
| Context window management | Not implemented | SPEC-08 |
| Speakable replies, robust voice | Not implemented | SPEC-09 |
| Router, tool scoping, escalation | Not implemented | SPEC-10 |
