# audited-agent

A production-grade ReAct-style LLM agent with an **immutable, tamper-evident audit trail**. Every reasoning step, tool call, and observation is cryptographically chained to the previous entry in SQLite — making any post-hoc modification detectable.

[![CI](https://github.com/vvvaibhaverma-123459876/audited-agent/actions/workflows/ci.yml/badge.svg)](https://github.com/vvvaibhaverma-123459876/audited-agent/actions/workflows/ci.yml)

---

## Architecture

```
┌─────────────────────────────────────────────────┐
│                   Client                        │
│   CLI / FastAPI POST /run                       │
└──────────────────────┬──────────────────────────┘
                       │
           ┌───────────▼───────────┐
           │      ReactAgent       │
           │  (react_loop.py)      │
           │                       │
           │  for each step:       │
           │  1. LLM.complete()    │
           │  2. parse output      │
           │  3. call tool         │
           │  4. log to audit      │
           └──────┬────────┬───────┘
                  │        │
        ┌─────────▼─┐  ┌───▼──────────┐
        │    LLM    │  │    Tools     │
        │  OpenAI / │  │  calculator  │
        │  MockLLM  │  │  python_repl │
        └───────────┘  │  wikipedia   │
                       │  search      │
                       └──────────────┘
                  │
        ┌─────────▼─────────────┐
        │     AuditLogger       │
        │  append-only SQLite   │
        │  SHA-256 hash chain   │
        └───────────────────────┘
```

### Hash Chain

Each audit entry stores:
- `prev_hash`: SHA-256 of the previous entry (or `000...0` for the first)
- `entry_hash`: SHA-256 of `(prev_hash + run_id + seq + step_type + content + tool_* + timestamp)`

`verify_chain(session, run_id)` re-computes every hash and checks linkage. Any tampering — content edits, row deletion, reordering — is detected.

### ReAct Loop

```
User Query
    │
    ▼
[LLM] → Thought: ...
         Action: calculator
         Action Input: 2**32
    │
    ▼
[Tool: calculator] → 4294967296
    │
    ▼
Observation: 4294967296
    │
    ▼
[LLM] → Thought: I have the answer.
         Final Answer: 2^32 = 4,294,967,296
```

---

## Installation

```bash
git clone https://github.com/vvvaibhaverma-123459876/audited-agent.git
cd audited-agent
pip install -e ".[dev]"
```

---

## Usage

### CLI

```bash
# Run the agent (uses mock LLM if OPENAI_API_KEY is not set)
export OPENAI_API_KEY=sk-...
python -m audited_agent run "What is 2^32 and what year was Python created?"

# List all runs
python -m audited_agent list

# Print full audit trail as JSON
python -m audited_agent audit 1

# Verify hash chain integrity
python -m audited_agent verify 1

# Start FastAPI server
python -m audited_agent serve --port 8000
```

### Example Run Output

```
============================================================
Query: What is 2^32 and what year was Python created?
============================================================

Step 0 [THOUGHT] THOUGHT
  I need to calculate 2^32 and find when Python was created.

Step 1 [ACTION] ACTION
  Calling tool: calculator
  Tool: calculator
  Input: 2**32
  Tokens: 312

Step 2 [OBS] OBSERVATION
  Observation from calculator
  Tool: calculator
  Output: 4294967296

Step 3 [THOUGHT] THOUGHT
  Now I need to look up when Python was first released.

Step 4 [ACTION] ACTION
  Calling tool: wikipedia
  Tool: wikipedia
  Input: Python programming language history
  Tokens: 401

Step 5 [OBS] OBSERVATION
  Observation from wikipedia
  Tool: wikipedia
  Output: **Python (programming language)**
  Python is a high-level, general-purpose programming language...
  first released in 1991 by Guido van Rossum...

Step 6 [THOUGHT] THOUGHT
  I have all the information needed.

Step 7 [ANSWER] ANSWER
  2^32 = 4,294,967,296. Python was first released in 1991 by Guido van Rossum.

============================================================
Run ID: 1
Steps:  4
Status: SUCCESS

Answer: 2^32 = 4,294,967,296. Python was first released in 1991 by Guido van Rossum.
============================================================

Audit chain: Chain valid: 8 entries verified.
```

---

## API

### `POST /run`

Run the agent on a query.

```bash
curl -X POST http://localhost:8000/run \
  -H "Content-Type: application/json" \
  -d '{"query": "What is the square root of 144?"}'
```

Response:
```json
{
  "run_id": 1,
  "query": "What is the square root of 144?",
  "answer": "The square root of 144 is 12.",
  "steps": 3,
  "success": true
}
```

### `GET /runs`

List all agent runs.

```bash
curl http://localhost:8000/runs
```

### `GET /runs/{id}/audit`

Get full audit trail with chain verification for a run.

```bash
curl http://localhost:8000/runs/1/audit
```

Response includes:
- `run`: Run metadata
- `chain_valid`: `true` / `false`
- `chain_message`: Human-readable verification result
- `entries`: Ordered list of all audit entries with hashes

### `GET /runs/{id}/verify`

Verify chain integrity only (lightweight).

---

## Tools

| Tool | Name | Description |
|------|------|-------------|
| Calculator | `calculator` | Safe AST-based arithmetic. Supports `+`, `-`, `*`, `/`, `**`, `sqrt`, `log`, trig, etc. |
| Python REPL | `python_repl` | Restricted `exec` sandbox. Only `math` and `json` importable. No filesystem. |
| Wikipedia | `wikipedia` | Wikipedia REST API summary lookup. |
| DuckDuckGo | `search` | DuckDuckGo Instant Answer API. |

---

## Tests

```bash
python -m pytest tests/ -v
```

Tests run without an API key using `MockLLM`.

---

## Environment Variables

| Variable | Default | Description |
|----------|---------|-------------|
| `OPENAI_API_KEY` | _(none)_ | OpenAI API key. Falls back to mock LLM if unset. |
| `DATABASE_URL` | `sqlite:///./audited_agent.db` | SQLAlchemy database URL. |

---

## License

MIT
