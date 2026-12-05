#!/usr/bin/env node
// Terminal chat with the agent. Free built-in planner by default; set LLM_API_KEY
// (and optionally LLM_BASE_URL, LLM_MODEL) to use any OpenAI-compatible model.
// Add --trace to print every tool call.
import readline from 'node:readline';
import { stdin, stdout, argv, env } from 'node:process';
import { createSession, send } from '../src/agent.js';
import { RuleModel } from '../src/rule-model.js';
import { OpenAICompatModel } from '../src/llm-model.js';

const key = env.LLM_API_KEY || env.OPENAI_API_KEY;
const model = key ? new OpenAICompatModel({ apiKey: key, baseUrl: env.LLM_BASE_URL || 'https://api.openai.com/v1', model: env.LLM_MODEL || 'gpt-4o-mini' }) : new RuleModel();
const trace = argv.includes('--trace');
const session = createSession({ model });
const rl = readline.createInterface({ input: stdin, output: stdout, terminal: stdin.isTTY });
console.log(`Summit Lark Outfitters support (${model.label}). Type "quit" to leave.\n`);
stdout.write('you> ');
for await (const line of rl) {
  const text = line.trim();
  if (/^(quit|exit)$/i.test(text)) break;
  if (text) {
    if (!stdin.isTTY) stdout.write(text + '\n');
    try {
      const { reply, steps } = await send(session, text);
      if (trace) for (const s of steps) console.log(`  \x1b[2m[${s.tool}] ${JSON.stringify(s.args)} -> ${JSON.stringify(s.result)}\x1b[0m`);
      console.log(`bot> ${reply}\n`);
    } catch (e) { console.log(`error> ${e.message}\n`); }
  }
  stdout.write('you> ');
}
rl.close();
