// Declarations for the plain JavaScript agent core copied into lib/core.
declare module '*/core/agent.js' {
  export function createSession(options?: { model?: unknown; today?: string; store?: unknown }): unknown;
  export function send(session: unknown, text: string): Promise<unknown>;
  export const MAX_STEPS: number;
}
declare module '*/core/rule-model.js' {
  export class RuleModel { readonly label: string; next(messages: unknown[], tools: unknown[], ctx: unknown): Promise<unknown> }
}
declare module '*/core/llm-model.js' {
  export class OpenAICompatModel {
    constructor(options: { baseUrl?: string; apiKey?: string; model?: string; temperature?: number; fetchImpl?: typeof fetch });
    readonly label: string;
    next(messages: unknown[], tools: unknown[], ctx: unknown): Promise<unknown>;
  }
}
declare module '*/core/store.js' {
  export const PRODUCTS: unknown[];
  export const SERVICES: unknown[];
  export function localToday(): string;
  export function prettyDate(iso: string): string;
}
