// Typed entry point to the agent core. The core is shared with the plain JavaScript demo
// (scripts/sync-core.mjs copies it from ../src before every build).
import { createSession, send } from './core/agent.js';
import { OpenAICompatModel } from './core/llm-model.js';
import { RuleModel } from './core/rule-model.js';
import { PRODUCTS, SERVICES, localToday, prettyDate } from './core/store.js';
import type { AgentReply, ChatModel, LlmSettings, Mode, Product, Service, Session } from './types';

export const products = PRODUCTS as unknown as Product[];
export const services = SERVICES as unknown as Service[];
export const today: string = localToday();
export const formatDate = (iso: string): string => prettyDate(iso);

export function makeModel(mode: Mode, llm?: LlmSettings): ChatModel {
  if (mode === 'rule') return new RuleModel() as unknown as ChatModel;
  return new OpenAICompatModel({
    baseUrl: llm?.baseUrl || undefined,
    model: llm?.model || undefined,
    apiKey: llm?.apiKey,
  }) as unknown as ChatModel;
}

export function newSession(day: string = today): Session {
  return createSession({ model: new RuleModel(), today: day }) as unknown as Session;
}

/** Sends one customer message. If the model fails, the conversation is left as it was. */
export async function ask(session: Session, text: string, mode: Mode = 'rule', llm?: LlmSettings): Promise<AgentReply> {
  const before = session.messages.length;
  try {
    session.model = makeModel(mode, llm);
    return (await send(session, text)) as unknown as AgentReply;
  } catch (err) {
    session.messages.length = before;
    throw err;
  }
}

export function productName(sku: string): string {
  return products.find(p => p.sku === sku)?.name ?? sku;
}
