# n8n workflow: support message triage

[`support-triage.json`](support-triage.json) connects any inbox, form or chat tool to the support agent through n8n:

```
Incoming message (webhook) -> Prepare request (code) -> Ask the support agent (HTTP) -> Reply or hand to a person (code) -> Respond
```

1. **Incoming message**: a webhook at `POST /webhook/support-message` takes `{"from", "subject", "text"}`. In place of it, use a Gmail, Outlook, form or chat trigger.
2. **Prepare request**: builds the agent request. The sender's email is the session, so a later message from the same person continues the same conversation, and a "yes" can confirm a return.
3. **Ask the support agent**: `POST /chat` on the [Python service](../../server/README.md). The agent's own guardrails apply: order details only with the matching email, and no change without a yes.
4. **Reply or hand to a person**: marks the message for a person when the agent handed off or opened a ticket, and keeps the ticket number.
5. **Respond**: returns `{to, reply, route, tools, needs_person, ticket_id}`, ready for a "send email" node or a team chat alert.

## Use it

In n8n: **Import from File** → `support-triage.json`, set `AGENT_URL` in the first code node to where the service runs, then publish the workflow.

## Tested in CI

[`test-workflow.sh`](test-workflow.sh) runs the workflow in the official n8n Docker image against the service's Docker image, on every push:

- it imports and publishes the workflow with the n8n CLI and starts n8n
- an order question gets the tracking answer with `needs_person: false`
- a request for a person gets `needs_person: true`
