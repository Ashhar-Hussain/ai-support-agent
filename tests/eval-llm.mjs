// Run the scripted conversations against a real OpenAI-compatible model and score the tool calls
// and guardrail outcomes (reply wording is not checked, since every model words things its own way).
// Usage: LLM_API_KEY=... [LLM_BASE_URL=...] [LLM_MODEL=...] node tests/eval-llm.mjs
import fs from 'node:fs';
import { OpenAICompatModel } from '../src/llm-model.js';
import { runScenario } from './scenarios.test.mjs';

const key = process.env.LLM_API_KEY || process.env.OPENAI_API_KEY;
if (!key) { console.log('Set LLM_API_KEY (and optionally LLM_BASE_URL, LLM_MODEL) to run this evaluation.'); process.exit(0); }
const spec = JSON.parse(fs.readFileSync(new URL('./scenarios.json', import.meta.url)));
const opts = { apiKey: key, baseUrl: process.env.LLM_BASE_URL || 'https://api.openai.com/v1', model: process.env.LLM_MODEL || 'gpt-4o-mini' };
let ok = 0, turnsOk = 0, turns = 0;
const rows = [];
for (const sc of spec.scenarios) {
  const toolsOnly = { ...sc, turns: sc.turns.map(t => ({ user: t.user, tools: (t.tools || []).map(x => ({ name: x.name })) })) };
  const r = await runScenario(toolsOnly, new OpenAICompatModel(opts));
  ok += r.ok; turnsOk += r.turnsOk; turns += r.turns;
  rows.push({ name: sc.name, ok: r.ok, problems: r.problems });
  console.log(`${r.ok ? 'pass' : 'FAIL'}  ${sc.name}${r.ok ? '' : '\n      ' + r.problems.join('\n      ')}`);
}
const out = { model: opts.model, base_url: opts.baseUrl, scenarios_passed: ok, scenarios: spec.scenarios.length, turns_passed: turnsOk, turns, rows };
fs.writeFileSync(new URL(`./results_llm_${opts.model.replace(/[^\w.-]/g, '_')}.json`, import.meta.url), JSON.stringify(out, null, 1));
console.log(`\n${ok}/${spec.scenarios.length} conversations and ${turnsOk}/${turns} turns made the expected tool calls.`);
