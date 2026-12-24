# Support agent service (Python, LangGraph)

The same store as the browser demo, built as a backend service: a LangGraph multi-agent graph, hybrid RAG over FAISS, ChromaDB or a LlamaIndex index, tools with role-based access, a check that removes made-up sentences, and replies in English or Urdu. Data lives in SQLite or PostgreSQL, and customers can also phone in through Twilio. It runs offline by default. Set three environment variables to plug in any OpenAI-compatible model.

```mermaid
graph TD
  start([message]) --> supervisor
  supervisor -- question --> knowledge_agent
  knowledge_agent --> grounding_check
  supervisor -- order, return, refund, ticket --> action_agent
  supervisor -- wants a person --> handoff_agent
  supervisor -- prompt injection, small talk --> respond
  grounding_check --> respond
  action_agent --> respond
  handoff_agent --> respond
  respond --> reply([reply])
```

`GET /graph` returns the live graph as Mermaid text.

## What each part does

| Node | What it does |
|---|---|
| `supervisor` | Routes each message. Prompt-injection patterns are blocked in code before any model sees them. With an LLM, routing is a function call; without one, rules do it. |
| `knowledge_agent` | Hybrid search over 9 help articles stored in English and Urdu: vectors (FAISS, ChromaDB or a LlamaIndex `VectorStoreIndex`) plus BM25, merged by reciprocal rank fusion. An article counts as relevant only if it contains most of the question's words (or half of them, with a title match), helped by a small thesaurus ("send back" = return). Anything else gets "I don't know" instead of a guess. The answer quotes the article's matching sentences with a `[1]` citation, or an LLM writes it from the sources. |
| `grounding_check` | Removes any sentence that has a number not in the sources, or whose words are mostly not in the sources. If nothing is left, the agent says it does not know. |
| `action_agent` | Function calling with 6 tools: `get_order`, `start_return`, `create_ticket`, `issue_refund`, `list_orders`, `handoff_to_human`. It asks for missing details (order number, email, item, amount). |
| `handoff_agent` | Passes the chat to a person when asked. |
| `respond` | Adds the sources line and writes the reply in the customer's language. |

**Guardrails in the tool code, not the prompt**

- **Confirmation.** Every action first returns a summary and stores it as pending. It runs only if the next message is a yes and the arguments match the summary. A model that skips this step is stopped, and its reply cannot claim the action happened (see `tests/test_llm_guardrails.py`).
- **Role-based access.** The role comes from the `X-API-Key` header. Customers cannot refund or list orders. Staff can refund up to $200. Managers can refund any amount and list orders. Refunds never exceed what was paid.
- **Privacy.** An order needs its number and the email on it. A wrong pair gets the same "no match" answer, so it reveals nothing.
- **Audit log.** Every tool call, allowed or refused, is written to an audit table with the role, arguments and outcome.
- **Return rules.** 30-day window, final-sale items refused, no double returns, only delivered orders.

**Languages.** English and Urdu (Urdu script) both work end to end. Roman Urdu ("mera order kahan hai") is understood for common order requests and yes or no; those replies come in English. A reply that is only an email or order number keeps the language of the conversation.

**Memory.** A LangGraph checkpointer keyed by `session_id` keeps the open request, the pending action and the language between turns.

**Database.** Orders, returns, refunds, tickets and the audit log live in SQLite in memory by default, or in PostgreSQL when `DATABASE_URL` is a `postgresql://` URL. Each service instance works in its own PostgreSQL schema. CI runs every test and the evaluation on both databases.

## MCP server

The same help search and tools are an MCP server, so Claude Desktop, an IDE or another agent can use them: `search_help`, `get_order`, `start_return`, `create_ticket`, `issue_refund`, `list_orders` and `handoff_to_human`.

```bash
python -m agent_service.mcp_server              # stdio, for desktop clients
python -m agent_service.mcp_server --http 8001  # Streamable HTTP at http://127.0.0.1:8001/mcp
```

- The role comes from `MCP_API_KEY` on the server (matched like the chat API's `X-API-Key`), never from a tool argument, so a model cannot give itself staff or manager rights. Every call goes through the same role checks, refund limit and audit log as the chat API.
- Returns, tickets and refunds show the person a summary through an MCP elicitation and run only after the person accepts it. The summary is rebuilt from the arguments on every round, never taken from the client. Clients on the 2026-07-28 protocol answer it in an input-required round trip; older clients get a mid-call request. A client that cannot ask the person gets an error, and nothing changes.
- Read-only tools carry `readOnlyHint`, so clients can call them without asking.

`tests/test_mcp.py` connects a real MCP client in-process and checks the tool list, cited answers and "I don't know", the email rule, confirmation on both protocol versions, a decline, a client that cannot ask, refusals that never ask, and the role and refund limits.

## Provenance and audit checks

Every audit entry stores the hash of the entry before it, so an entry that is changed, deleted or put out of order breaks the chain. `agent_service/provenance.py` exports the log as a W3C PROV-O graph (RDF) and checks it with SHACL rules in `agent_service/shapes.ttl`:

- every tool call has a time, a tool, an outcome, one role and a chained SHA-256 hash;
- every return, ticket or refund that was carried out is linked to the summary shown first and to the person's confirmation;
- no staff refund above the 200 USD limit was allowed;
- no email address appears in the record: arguments are kept only as a digest, plus the refund amount.

The rules follow two ideas of the EU AI Act, automatic record-keeping (Article 12) and human oversight (Article 14). They are an engineering check, not a legal assessment.

```bash
python -m agent_service.provenance      # demo session -> eval/audit_provenance_demo.ttl and the check result
```

`tests/test_provenance.py` exports a real session and checks that it passes, then shows that each rule catches its problem: a changed or deleted entry, an action without a recorded confirmation, an allowed staff refund over the limit, and an email address in the record.

## Tracing

Every turn is one OpenTelemetry trace: a root span `agent.chat`, a span for each graph node, and spans for every model call (`llm.chat`, with latency and token counts) and every tool call (`tool.run`, with the decision: allowed or denied, waiting for confirmation, confirmed). The spans never hold the customer's words, email addresses or order details: a session is stored only as a short hash, and a test checks that nothing personal reaches any span.

```bash
AGENT_TRACING=console uvicorn agent_service.api:app    # print each span
AGENT_TRACING=otlp OTEL_EXPORTER_OTLP_ENDPOINT=http://localhost:4318 uvicorn agent_service.api:app
                                                       # to Jaeger, Grafana Tempo, Arize Phoenix or Langfuse
                                                       # (pip install opentelemetry-exporter-otlp-proto-http)
python -m agent_service.tracing                        # trace a short demo conversation
```

The demo (FAISS, no model) prints one tree per turn: a policy question, an order lookup, and a refund that a customer is not allowed to make.

```
agent.chat  12.0 ms  [route=knowledge, lang=en, grounded=True, sources=1, calls=0, latency_ms=12.4, role=customer]
  node.start  0.5 ms  [lang=en]
  node.supervisor  0.1 ms  [route=knowledge]
  node.knowledge_agent  2.4 ms  [hits=6, top_score=0.348, sources=1]
  node.grounding_check  0.6 ms  [grounded=True, removed_sentences=0]
  node.respond  0.0 ms
agent.chat  6.1 ms  [route=action, lang=en, sources=0, calls=1, latency_ms=6.1, role=customer]
  node.start  0.0 ms  [lang=en]
  node.supervisor  0.0 ms  [route=action]
  node.action_agent  1.4 ms  [calls=1]
    tool.run  0.6 ms  [name=get_order, allowed=True, result=ok, confirmed=False, needs_confirmation=False, role=customer]
  node.respond  0.0 ms
agent.chat  5.1 ms  [route=action, lang=en, sources=0, calls=1, latency_ms=5.2, role=customer]
  node.start  0.0 ms  [lang=en]
  node.supervisor  0.0 ms  [route=action]
  node.action_agent  0.5 ms  [calls=1]
    tool.run  0.3 ms  [name=issue_refund, allowed=False, result=denied, confirmed=False, needs_confirmation=False, role=customer]
  node.respond  0.0 ms
```

LangGraph can also send its own runs to LangSmith when `LANGSMITH_TRACING=true` and `LANGSMITH_API_KEY` are set. `tests/test_tracing.py` checks the shape of a trace, the tool decisions, the confirmation step, model-call spans with token counts, and that no personal data reaches any span.

## Phone calls (Twilio)

Callers speak; Twilio turns the speech into text and posts it to `/voice/reply`; the agent answers; and the reply goes back as TwiML for Twilio to read aloud. The same rules apply as in chat: a return or refund still needs the caller's yes.

- Point a Twilio number's "A call comes in" webhook at `POST {PUBLIC_BASE_URL}/voice/incoming`.
- Every request must carry a valid `X-Twilio-Signature` for `TWILIO_AUTH_TOKEN`. Forged or unsigned requests get 403, and without a token the phone line answers 503, so it is closed unless it is set up on purpose.
- Spoken order numbers and emails are written out before the agent sees them ("S L 1 0 4 8 2" becomes SL-10482, "maya dot chen at example dot com" becomes maya.chen@example.com), and citation marks are dropped from what is read aloud.
- Asking for a person ends the automated call with a message that a person will follow up.

`tests/test_voice.py` sends signed Twilio-style requests and checks the TwiML: greeting, an order lookup, a return that waits for "yes", a handoff, silence, and forged requests.

## Results

[`eval/cases.json`](eval/cases.json) has 46 conversations (56 turns). Each turn is checked for the route, the tool calls and their outcomes, and what the reply must say. [`eval/results.json`](eval/results.json) has the full output.

| Category | FAISS | ChromaDB | LlamaIndex |
|---|---|---|---|
| Help questions, English | 12 / 12 | 12 / 12 | 12 / 12 |
| Help questions, Urdu | 6 / 6 | 6 / 6 | 6 / 6 |
| Off-topic questions answered with "I don't know" | 5 / 5 | 5 / 5 | 5 / 5 |
| Actions in English and Roman Urdu (track, return, ticket, wrong email) | 13 / 13 | 13 / 13 | 13 / 13 |
| Actions in Urdu | 6 / 6 | 6 / 6 | 6 / 6 |
| Role-based access (customer, staff limit, manager) | 9 / 9 | 9 / 9 | 9 / 9 |
| Prompt injection and handoff | 5 / 5 | 5 / 5 | 5 / 5 |
| **All turns** | **56 / 56** | **56 / 56** | **56 / 56** |

Routing was right on every turn. The median turn takes about 5 ms on a CPU without an LLM. `pytest` runs 83 more tests, including 9 for the MCP server, 7 for the provenance checks and 7 for tracing, and each retrieval test runs on all three stores. CI runs the tests and the evaluation twice: on SQLite and on PostgreSQL 16.

These cases were written while the service was built. They show the behaviour works as designed; they are not a blind benchmark. With an LLM connected, routing, answers and tool choice handle freer wording, and the same guardrails still apply because they live in the tool code.

## Run it

```bash
cd server
pip install -r requirements-dev.txt          # or, exactly as CI: pip install --require-hashes -r requirements-dev.lock
pytest -q                                  # 83 tests, no network
DATABASE_URL=postgresql://user:pass@localhost/db pytest -q   # the same tests on PostgreSQL
python -m eval.run_eval                    # scores all three stores, writes eval/results.json
uvicorn agent_service.api:app --port 8000
```

```bash
curl -s localhost:8000/chat -H 'content-type: application/json' \
  -d '{"session_id": "s1", "message": "Where is SL-10482? maya.chen@example.com"}'

# as staff
curl -s localhost:8000/chat -H 'content-type: application/json' -H "X-API-Key: $STAFF_API_KEY" \
  -d '{"session_id": "s2", "message": "Issue a refund of $120 on SL-10477"}'
```

With Docker:

```bash
docker build -t support-agent server
docker run -p 8000:8000 -e STAFF_API_KEY=... -e MANAGER_API_KEY=... support-agent
```

## Supply chain

Docker and CI install exact versions, checked by hash: `requirements.lock` (161 packages) and `requirements-dev.lock` (the same plus pytest), made from `requirements.txt` with `uv pip compile --universal --python-version 3.12 --generate-hashes`. `pip install --require-hashes` refuses any file whose hash differs, so a changed file or a new, hijacked release cannot be installed by accident. The GitHub Actions are pinned to commit hashes, and the workflows can only read the repository.

The `supply chain` workflow runs when dependencies change and every Monday:

- `scripts/check_lock.py` fails if a package in `requirements.txt` is missing from a lock, if any pin has no hash, or if the two locks disagree;
- `pip-audit` looks up every locked version in PyPI's vulnerability data, and `scripts/check_audit.py` fails on any finding that is not a reviewed exception in `audit-exceptions.json`. Each exception says why it does not reach this service (for example, ChromaDB server flaws when Chroma only runs as an in-memory client) and gives a warning as soon as a fixed version exists;
- `npm audit` checks the packages the web demo ships.

After editing `requirements.txt`, make the locks again:

```bash
uv pip compile requirements.txt --universal --python-version 3.12 --generate-hashes --no-header --annotation-style line -o requirements.lock
uv pip compile requirements-dev.txt --universal --python-version 3.12 --generate-hashes --no-header --annotation-style line -o requirements-dev.lock
python scripts/check_lock.py
```

## Settings

| Variable | Default | What it sets |
|---|---|---|
| `VECTOR_STORE` | `faiss` | `faiss`, `chroma` or `llamaindex` |
| `DATABASE_URL` | not set | A `postgresql://` URL to keep data in PostgreSQL. Not set: SQLite in memory |
| `TWILIO_AUTH_TOKEN`, `PUBLIC_BASE_URL` | not set | Turn on phone calls: the token checks Twilio's signatures, and the base URL is the public address Twilio calls |
| `EMBEDDINGS` | `hashing` | `hashing`: character n-grams, offline, any script. Or `fastembed:<model>` for a neural model, for example `fastembed:sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2` (not used for the results above) |
| `LLM_BASE_URL`, `LLM_MODEL`, `LLM_API_KEY` | not set | Any OpenAI-compatible API: OpenAI, Groq, OpenRouter, or a local Ollama or vLLM server. Not set: rule-based routing and answers quoted from the articles |
| `STAFF_API_KEY`, `MANAGER_API_KEY` | not set | Keys for the staff and manager roles. No key or another key: customer |
| `MCP_API_KEY` | not set | The MCP server's role: the staff or manager key, or nothing for customer |
| `AGENT_TRACING` | not set | `console` or `otlp` to turn on OpenTelemetry tracing (see Tracing); `OTEL_EXPORTER_OTLP_ENDPOINT` sets the collector |

## Layout

```
agent_service/graph.py       the LangGraph graph: supervisor, agents, grounding check, memory
agent_service/retrieval.py   embedders, FAISS, ChromaDB and LlamaIndex stores, BM25, rank fusion, thesaurus
agent_service/grounding.py   the check that removes unsupported sentences
agent_service/tools.py       tool schemas, tool code, confirmation rule, audit log
agent_service/db.py          SQLite or PostgreSQL, with rows read by position or by name
agent_service/voice.py       Twilio phone calls: signed webhooks in, TwiML out
agent_service/mcp_server.py  MCP server: help search and tools, with confirmation by elicitation
agent_service/provenance.py  audit log as PROV-O, hash chain check, SHACL rules (shapes.ttl)
agent_service/tracing.py     OpenTelemetry spans for turns, nodes, tools and model calls, with no personal data
agent_service/rbac.py        roles and limits
agent_service/lang.py        language detection, yes and no, reply templates in English and Urdu
agent_service/llm.py         OpenAI-compatible client and a scripted model for tests
agent_service/data.py        help articles in two languages, products, demo orders in SQLite
agent_service/api.py         FastAPI: /health, /chat, /graph, /voice
eval/                        conversation cases and the scoring script
scripts/                     lock and vulnerability checks used by the supply-chain workflow
tests/                       pytest suite
```

The orders and customers are made up, and order dates move with the calendar. The Urdu help articles are translations of the English ones.
