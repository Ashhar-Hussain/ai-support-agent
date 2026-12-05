// Scripted conversations: each turn must call the expected tools and say the expected things.
import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import { createSession, send } from '../src/agent.js';
import { RuleModel } from '../src/rule-model.js';

const spec = JSON.parse(fs.readFileSync(new URL('./scenarios.json', import.meta.url)));
const lower = s => String(s).toLowerCase();
const matches = (got, want) => Object.entries(want || {}).every(([k, v]) => lower(got[k]) === lower(v));

export async function runScenario(sc, model, today = spec.today) {
  const session = createSession({ model, today });
  const problems = [];
  let turnsOk = 0;
  for (const [i, turn] of sc.turns.entries()) {
    let res;
    try { res = await send(session, turn.user); } catch (err) { problems.push(`turn ${i + 1}: error ${err.message}`); break; }
    const before = problems.length;
    const calls = res.steps.map(s => ({ name: s.tool, args: s.args }));
    const want = turn.tools || [];
    if (want.length === 0 && calls.length) problems.push(`turn ${i + 1}: expected no tool, got ${calls.map(c => c.name).join(', ')}`);
    let at = 0;
    for (const w of want) {
      const idx = calls.findIndex((c, j) => j >= at && c.name === w.name && matches(c.args, w.args));
      if (idx < 0) { problems.push(`turn ${i + 1}: missing tool ${w.name} ${JSON.stringify(w.args || {})}; got ${JSON.stringify(calls)}`); continue; }
      at = idx + 1;
    }
    for (const r of turn.reply || []) if (!lower(res.reply).includes(lower(r))) problems.push(`turn ${i + 1}: reply lacks "${r}": ${res.reply}`);
    for (const r of turn.not || []) if (lower(res.reply).includes(lower(r))) problems.push(`turn ${i + 1}: reply should not contain "${r}": ${res.reply}`);
    if (problems.length === before) turnsOk++;
  }
  const st = session.ctx.store;
  for (const [k, n] of Object.entries(sc.check || {})) if (st[k].length !== n) problems.push(`expected ${n} ${k}, found ${st[k].length}`);
  return { ok: problems.length === 0, turnsOk, turns: sc.turns.length, problems };
}

for (const sc of spec.scenarios) {
  test(sc.name, async () => {
    const r = await runScenario(sc, new RuleModel());
    assert.ok(r.ok, r.problems.join('\n'));
  });
}
