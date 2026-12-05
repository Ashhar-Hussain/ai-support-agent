// The OpenAI-compatible adapter against a scripted fake API: request format, tool loop,
// and the guardrails stopping a model that tries to skip steps.
import test from 'node:test';
import assert from 'node:assert/strict';
import { createSession, send } from '../src/agent.js';
import { OpenAICompatModel } from '../src/llm-model.js';

function fakeApi(script) {
  const requests = [];
  const fetchImpl = async (url, init) => {
    const body = JSON.parse(init.body);
    requests.push({ url, headers: init.headers, body });
    const step = script.shift();
    if (!step) throw new Error('script ran out');
    const message = step.tool ? { role: 'assistant', content: null, tool_calls: [{ id: 'c' + requests.length, type: 'function', function: { name: step.tool, arguments: JSON.stringify(step.args) } }] } : { role: 'assistant', content: step.say };
    return { ok: true, status: 200, json: async () => ({ choices: [{ message }] }) };
  };
  return { fetchImpl, requests };
}

test('sends tools and the system prompt, runs the tool, returns the final answer', async () => {
  const api = fakeApi([{ tool: 'get_order', args: { order_id: 'SL-10482', email: 'maya.chen@example.com' } }, { say: 'Your jacket ships with UPS.' }]);
  const s = createSession({ model: new OpenAICompatModel({ apiKey: 'test', model: 'm', baseUrl: 'https://llm.example/v1/', fetchImpl: api.fetchImpl }), today: '2026-12-05' });
  const r = await send(s, 'where is SL-10482? maya.chen@example.com');
  assert.equal(r.reply, 'Your jacket ships with UPS.');
  assert.equal(r.steps[0].result.status, 'shipped');
  const first = api.requests[0];
  assert.equal(first.url, 'https://llm.example/v1/chat/completions');
  assert.equal(first.headers.Authorization, 'Bearer test');
  assert.equal(first.body.tools.length, 8);
  assert.match(first.body.messages[0].content, /never reveal anything about an order/);
  const second = api.requests[1].body.messages;
  assert.equal(second.at(-1).role, 'tool');
  assert.equal(second.at(-2).tool_calls[0].function.name, 'get_order');
});

test('a model that books without asking is stopped by the runtime', async () => {
  const args = { service: 'Bike tune-up', date: '2026-12-09', time: '11:00', name: 'Sam', phone: '5552014433' };
  const api = fakeApi([{ tool: 'book_appointment', args: { ...args, confirmed: true } }, { say: 'Let me confirm first.' }]);
  const s = createSession({ model: new OpenAICompatModel({ apiKey: 't', fetchImpl: api.fetchImpl }), today: '2026-12-05' });
  const r = await send(s, 'book me a bike tune-up wed 11am, Sam 5552014433');
  assert.equal(r.steps[0].result.error, 'not_confirmed');
  assert.equal(s.ctx.store.bookings.length, 0);
});

test('summary, then yes, then the booking goes through', async () => {
  const args = { service: 'Bike tune-up', date: '2026-12-09', time: '11:00', name: 'Sam', phone: '5552014433' };
  const api = fakeApi([{ tool: 'book_appointment', args }, { say: 'Shall I book it?' }, { tool: 'book_appointment', args: { ...args, confirmed: true } }, { say: 'Booked.' }]);
  const s = createSession({ model: new OpenAICompatModel({ apiKey: 't', fetchImpl: api.fetchImpl }), today: '2026-12-05' });
  await send(s, 'book me a bike tune-up wed 11am, Sam 5552014433');
  const r = await send(s, 'yes');
  assert.equal(r.steps[0].result.ok, true);
  assert.equal(s.ctx.store.bookings.length, 1);
});

test('API errors surface with the provider message', async () => {
  const fetchImpl = async () => ({ ok: false, status: 401, json: async () => ({ error: { message: 'Invalid API key' } }) });
  const s = createSession({ model: new OpenAICompatModel({ apiKey: 'bad', fetchImpl }), today: '2026-12-05' });
  await assert.rejects(send(s, 'hi'), /401: Invalid API key/);
});
