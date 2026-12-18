# Specifications

Each file in this folder is one task. A spec says **what** the system must do,
not how to build it. You decide the design, write it down, and prove it with the
tests.

Every spec is tested offline by its test file. No API key is needed.

SPEC-01 to SPEC-06 are the **core** and are required. SPEC-07 to SPEC-10 are
**stretch** specs for extra credit; each one is independent of the others.

| Spec | Type | Level | Area | Part | Suggested day |
|---|---|---|---|---|---|
| [SPEC-01](SPEC-01-student-data-isolation.md) | Bug | Medium | Guardrails | Core | 1 |
| [SPEC-02](SPEC-02-chunking.md) | Bug | Medium | RAG | Core | 1 |
| [SPEC-03](SPEC-03-agent-loop.md) | Bug | Hard | Agent loop | Core | 1 |
| [SPEC-04](SPEC-04-approval.md) | Bug | Hard | Human approval | Core | 1 |
| [SPEC-05](SPEC-05-hybrid-retrieval.md) | Feature | Hard | RAG and grounding | Core | 2 |
| [SPEC-06](SPEC-06-resilient-tools.md) | Feature | Hard | Failure recovery | Core | 2 |
| [SPEC-07](SPEC-07-eligibility-workflow.md) | Feature | Medium | Workflows | Stretch | 3 |
| [SPEC-08](SPEC-08-context-window.md) | Feature | Hard | Memory | Stretch | 3 |
| [SPEC-09](SPEC-09-voice-turn.md) | Feature | Medium | Voice | Stretch | 3 |
| [SPEC-10](SPEC-10-routing.md) | Feature | Medium | Prompting and routing | Stretch | 3 |

## How to work on a spec

1. **Read the spec and the code it points to.** Reproduce the problem before
   changing anything: run its test file, or try it in `python -m support_agent chat`.
2. **Plan in `DESIGN.md`.** For each spec, write three to five lines: the cause
   (for bugs) or your approach (for features), the files you will change, and the
   edge cases you will handle.
3. **Run the spec's tests** and watch them fail:
   `pytest tests/test_spec_05_hybrid_retrieval.py`
4. **Implement** until the spec's tests pass. Add your own tests for edge cases
   you found.
5. **Run everything** (`pytest` and `ruff check .`) so nothing else broke.
6. **Commit** with the spec id in the message, for example
   `SPEC-05: add BM25 and hybrid scoring`.

## Rules for every spec

- Do not edit or delete the provided tests. You may add tests.
- Keep the public names the tests import (functions, classes, constants).
- Return the exact error codes, statuses and strings the spec names.
- Write the core logic yourself. You may use an AI assistant to explain
  concepts, but in the viva you will change and debug this code without one.
- Specs can touch the same file (`agent_loop/loop.py` especially). Commit
  often and in small steps.

## Words used in the specs

- **Must**: required; checked by tests or in the viva.
- **Should**: expected unless you explain in `DESIGN.md` why you chose otherwise.
- **Tool result**: the JSON the executor returns, `{"ok": true, "data": ...}` or
  `{"ok": false, "error": {"code": ..., "message": ..., "retryable": ...}}`.
- **Trace event**: an entry added with `trace.event(type, **fields)`.
