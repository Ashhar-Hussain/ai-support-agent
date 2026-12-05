// The agent loop: the model decides, the runtime runs tools and keeps the guardrail state.
import { createStore, localToday } from './store.js';
import { TOOL_SPECS, runTool } from './tools.js';
import { isYes } from './nlu.js';

export const MAX_STEPS = 6;

export function createSession({ model, today = localToday(), store } = {}) {
  return { model, messages: [], ctx: { store: store || createStore(today), pending: null, userConfirmed: false, memory: null }, log: [] };
}

// Send one customer message; returns { reply, steps } where steps are the tool calls made.
export async function send(session, text) {
  const { ctx } = session;
  ctx.lastUserText = text;
  ctx.userConfirmed = isYes(text);
  session.messages.push({ role: 'user', content: text });
  const steps = [];
  for (let i = 0; i < MAX_STEPS; i++) {
    const out = await session.model.next(session.messages, TOOL_SPECS, ctx);
    if (out.tool_calls && out.tool_calls.length) {
      session.messages.push({ role: 'assistant', content: out.content || null, tool_calls: out.tool_calls });
      for (const c of out.tool_calls) {
        const t0 = Date.now();
        const result = runTool(c.name, c.args || {}, ctx);
        steps.push({ tool: c.name, args: c.args || {}, result, ms: Date.now() - t0 });
        session.messages.push({ role: 'tool', tool_call_id: c.id, name: c.name, content: JSON.stringify(result) });
      }
      continue;
    }
    const reply = (out.content || '').trim() || 'Sorry, I could not answer that. Could you rephrase?';
    session.messages.push({ role: 'assistant', content: reply });
    session.log.push({ user: text, reply, steps });
    return { reply, steps };
  }
  const reply = 'Sorry, that took too many steps. Let me pass you to a person on our team.';
  session.messages.push({ role: 'assistant', content: reply });
  session.log.push({ user: text, reply, steps });
  return { reply, steps };
}
