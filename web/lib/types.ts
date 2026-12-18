// Types for the agent core (plain JavaScript in ../src), used at the boundary in lib/agent.ts.

export interface ToolResult {
  ok?: boolean;
  error?: string;
  needs_confirmation?: boolean;
  message?: string;
  [key: string]: unknown;
}

export interface ToolStep {
  tool: string;
  args: Record<string, unknown>;
  result: ToolResult;
  ms: number;
}

export interface AgentReply {
  reply: string;
  steps: ToolStep[];
}

export interface ChatModel {
  readonly label: string;
  next(messages: unknown[], tools: unknown[], ctx: unknown): Promise<unknown>;
}

export interface OrderItem { sku: string; size: string; qty: number; price: number }
export interface Order { id: string; email: string; name: string; status: string; items: OrderItem[] }
export interface Product { sku: string; name: string; price: number; sizes: Record<string, number>; finalSale?: boolean }
export interface Service { id: string; name: string; price: number; minutes: number }

export interface StoreState {
  today: string;
  orders: Order[];
  returns: { id: string; item: string; order_id: string }[];
  bookings: { id: string; service: string; date: string; time: string }[];
  tickets: { id: string; topic: string }[];
  handoffs: { id: string }[];
}

export interface Session {
  model: ChatModel;
  messages: unknown[];
  ctx: { store: StoreState };
}

export type Mode = 'rule' | 'llm';

export interface LlmSettings {
  baseUrl: string;
  model: string;
  apiKey: string;
}
