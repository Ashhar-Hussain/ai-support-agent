# AI Support Agent with Tools

[![tests](https://github.com/Ashhar-Hussain/ai-support-agent/actions/workflows/tests.yml/badge.svg)](https://github.com/Ashhar-Hussain/ai-support-agent/actions/workflows/tests.yml)
[![Live demo](https://img.shields.io/badge/live%20demo-open-34d399)](https://support-agent-tools.netlify.app)
[![License: MIT](https://img.shields.io/badge/license-MIT-7dd3fc)](LICENSE)

A customer-support agent that does the work, not just the talking. It looks up orders, checks stock and sizes, starts returns, finds free appointment times and books them, opens tickets, and hands off to a person. The guardrails live in the tool code, so they hold whichever model is in charge.

**Live demo: [support-agent-tools.netlify.app](https://support-agent-tools.netlify.app)**. It runs free in your browser with the built-in planner, and the right-hand panel shows every tool call, its arguments and its result. You can type or speak, and have the replies read aloud. You can also plug in your own OpenAI-compatible model with the same tools.

**Next.js version: [support-agent-next.netlify.app](https://support-agent-next.netlify.app)** ([`web/`](web/README.md)). The same agent core with a React and TypeScript front end, built as a static site.

**Backend service: [`server/`](server/README.md)**. The same store as a Python service: a LangGraph multi-agent graph, hybrid RAG over FAISS, ChromaDB or a LlamaIndex index, function-calling tools with role-based access and a hash-chained audit log exported as W3C PROV-O and checked with SHACL, a check that removes made-up sentences, English and Urdu, SQLite or PostgreSQL, phone calls through Twilio, an MCP server for Claude Desktop and other agents, OpenTelemetry tracing of every turn, node, tool and model call (with no personal data in the spans), hash-pinned dependencies with a weekly vulnerability audit, FastAPI and Docker. It passes 56 of 56 evaluation turns with each of the three vector stores.

![The demo: a return waits for the customer's yes, then runs; a prompt injection is refused. Right: every tool call with its arguments and result](assets/demo.gif)

## What it can do

| Tool | What it does | Guardrail in code |
|---|---|---|
| `search_help` | Answers policy questions from the store's help articles (BM25 search) | Answers only from the articles |
| `check_stock` | Price and stock by size, sold-out sizes and restock dates | Real stock numbers only |
| `get_order` | Order status, carrier, tracking, delivery date and items | Needs the order number **and** the email on the order; a wrong pair gets the same "no match" answer, so it reveals nothing |
| `start_return` | Starts a return with a prepaid label and refund amount | 30-day window, final-sale items refused, no double returns, **summary and a "yes" first** |
| `list_slots` | Free workshop times for a day, filtered to morning or afternoon | No Sundays, no past days, at most 30 days ahead |
| `book_appointment` | Books a bike tune-up or ski boot fitting | Slot must still be free, valid phone, **summary and a "yes" first** |
| `create_ticket` | Opens a ticket for defects, warranty, price match and the rest | Valid email, **summary and a "yes" first** |
| `handoff_to_human` | Passes the chat to a person | Triggered on request, anger, legal or safety words |

The confirmation rule is enforced by the runtime, not by the prompt: an action tool returns a summary and stores it as pending. A call with `confirmed: true` only goes through if it matches that summary **and** the customer's latest message is a yes. A model that tries to skip the step is stopped (see `tests/llm.test.mjs`). Requests to ignore the rules or to list other customers' data are refused.

## Voice

The mic button turns speech into a message, and "Read replies aloud" speaks each answer. Both use the browser's built-in Web Speech API, so there is nothing to install (in Chrome, speech input is processed by Google's speech service). Speech input works in Chrome and Edge; speech output works in every modern browser. Urdu speech is offered with your own LLM, since the built-in planner understands English. Replies in Urdu script are read with an Urdu voice when the device has one.

## Two ways to run the brain

- **Built-in planner (default, free).** A deterministic planner tracks what the customer wants and what is still missing, asks short follow-up questions, calls one tool at a time and writes the reply from the tool's result. No API key, instant, and fully testable.
- **Any OpenAI-compatible LLM.** `src/llm-model.js` sends the same 8 tool schemas to `/chat/completions` (OpenAI, OpenRouter, Groq, Together, or a local Ollama or vLLM server) and runs whatever tools the model picks. The system prompt states the rules; the tool code enforces them.

```
customer message ─► planner or LLM ─► tool call ─► guardrails in the tool ─► result ─► reply
                         ▲                                                    │
                         └──────────────── conversation and pending action ◄──┘
```

## Tests

| Suite | What it checks | Result |
|---|---|---|
| [`tests/scenarios.json`](tests/scenarios.json) | 38 scripted conversations, 57 turns: the exact tool calls per turn and what the reply must or must not say (happy paths, follow-up questions, refusals, privacy, confirmation, closed days, taken slots, final sale, 30-day window, prompt injection, off-topic) | **38 / 38** |
| [`tests/tools.test.mjs`](tests/tools.test.mjs) | Tool rules and text parsing (dates such as "next Friday" and "12/24", times such as "3pm", sizes, emails, phones) | 9 / 9 |
| [`tests/llm.test.mjs`](tests/llm.test.mjs) | The OpenAI-compatible adapter against a scripted fake API, including a model that books without asking | 4 / 4 |

```bash
npm test                 # all 51 tests, no network
npm run chat             # chat in the terminal (add --trace to see tool calls)
LLM_API_KEY=... LLM_MODEL=gpt-4o-mini npm run eval:llm   # score a real model on the 38 conversations
```

The built-in planner was written together with these scenarios, so 38 / 38 shows the behaviour is pinned down, not that it understands every phrasing. The LLM mode handles open-ended wording; `npm run eval:llm` scores any model you choose on the same conversations.

## Use it in your own stack

```js
import { createSession, send } from './src/agent.js';
import { RuleModel } from './src/rule-model.js';           // or OpenAICompatModel
const session = createSession({ model: new RuleModel() });
const { reply, steps } = await send(session, 'Where is order SL-10482? maya.chen@example.com');
```

To connect real systems, replace the demo data in `src/store.js` and the bodies of the tools in `src/tools.js` with calls to your shop (Shopify, WooCommerce), calendar (Google Calendar, Calendly) and helpdesk (Zendesk, Freshdesk). The guardrails stay the same. The same `send()` can sit behind a website widget, a WhatsApp or Telegram webhook, or a helpdesk app.

## Project layout

```
index.html, styles.css, app.js   the live demo (no build step)
src/agent.js                     the agent loop: model -> tools -> reply, at most 6 steps per message
src/tools.js                     tool schemas, tool code and guardrails
src/rule-model.js                the built-in planner
src/llm-model.js                 OpenAI-compatible model adapter and system prompt
src/nlu.js                       dates, times, sizes, emails, phones, products, yes and no
src/store.js                     demo data for a made-up store (dates relative to today)
bin/chat.mjs                     terminal chat
tests/                           scenarios, tool tests, adapter tests, LLM evaluation
server/                          the Python service: LangGraph, FAISS, ChromaDB or LlamaIndex, FastAPI, Docker
web/                             the Next.js, React and TypeScript front end
integrations/n8n/                an n8n workflow that sends incoming messages through the agent
```

## Notes

- Summit Lark Outfitters, its orders and its customers are made up. Order dates move with the calendar, so the demo always has recent orders and future appointment slots.
- The browser LLM mode sends your key only to the base URL you enter, and keeps it in the tab's memory. The provider must allow browser requests (CORS); the terminal version has no such limit.

## License

MIT
