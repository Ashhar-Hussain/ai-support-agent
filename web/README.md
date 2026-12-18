# Support agent: Next.js and TypeScript front end

**Live: [support-agent-next.netlify.app](https://support-agent-next.netlify.app)**

The same support agent as the [plain JavaScript demo](https://support-agent-tools.netlify.app), as a Next.js app written in React and TypeScript. The agent core in [`../src`](../src) is shared: `npm run sync-core` copies it into `lib/core` before every build, test and type check, and [`lib/agent.ts`](lib/agent.ts) gives it types.

- Chat with suggested questions, a typing indicator, and replies shown in the right direction for Urdu.
- A trace of every tool call: the arguments the agent chose, what the tool returned, and whether it is waiting for the customer's yes or was blocked.
- The demo store's orders, stock and anything created in the chat (returns, bookings, tickets).
- Speech input and spoken replies with the browser's Web Speech API (`hooks/useSpeech.ts`).
- The built-in planner (free) or any OpenAI-compatible model. The key stays in the tab's memory and goes only to the base URL you enter.
- A static export: the agent runs in the browser, so hosting needs no server.

```bash
npm ci
npm run dev          # http://localhost:3000
npm run typecheck    # strict TypeScript
npm test             # Vitest: agent behaviour through the typed wrapper, display helpers
npm run build        # static site in out/
```

```
app/          layout, page and styles
components/   Chat, Trace, StoreData, Settings, SupportAgentApp
hooks/        useAgent (conversation state), useSpeech (voice in and out)
lib/          typed wrapper around the shared agent core, text helpers, types
types/        Web Speech API and agent core declarations
tests/        Vitest tests
```
