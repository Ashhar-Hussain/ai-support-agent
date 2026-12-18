'use client';

import { useCallback, useRef, useState } from 'react';
import { ask, newSession } from '@/lib/agent';
import type { LlmSettings, Mode, Session, StoreState, ToolStep } from '@/lib/types';

export interface ChatItem {
  id: number;
  role: 'user' | 'bot' | 'error';
  text: string;
  tools?: string[];
}

export interface Turn {
  n: number;
  user: string;
  model: string;
  steps: ToolStep[];
}

export const GREETING =
  "Hi! I'm the Summit Lark Outfitters assistant. I can track an order, check stock and sizes, start a return, " +
  'book a bike tune-up or ski boot fitting, and answer questions about shipping, returns and warranty. What can I do for you?';

/** One conversation with the agent: chat items for the transcript, tool-call turns for the trace. */
export function useAgent() {
  const sessionRef = useRef<Session | null>(null);
  if (sessionRef.current === null) sessionRef.current = newSession();
  const nextId = useRef(1);
  const busyRef = useRef(false);
  const [items, setItems] = useState<ChatItem[]>([{ id: 0, role: 'bot', text: GREETING }]);
  const [turns, setTurns] = useState<Turn[]>([]);
  const [busy, setBusy] = useState(false);
  const [store, setStore] = useState<StoreState>(() => ({ ...sessionRef.current!.ctx.store }));

  const add = (item: Omit<ChatItem, 'id'>) => setItems(xs => [...xs, { ...item, id: nextId.current++ }]);

  const send = useCallback(async (text: string, mode: Mode, llm: LlmSettings): Promise<string | null> => {
    const message = text.trim();
    if (!message || busyRef.current) return null;
    const session = sessionRef.current!;
    busyRef.current = true;
    setBusy(true);
    add({ role: 'user', text: message });
    try {
      const { reply, steps } = await ask(session, message, mode, llm);
      add({ role: 'bot', text: reply, tools: steps.map(s => s.tool) });
      setTurns(ts => [{ n: ts.length + 1, user: message, model: session.model.label, steps }, ...ts]);
      setStore({ ...session.ctx.store });
      return reply;
    } catch (err) {
      add({ role: 'error', text: `${(err as Error).message.replace(/\.$/, '')}. Check the model settings, or switch back to the built-in planner.` });
      return null;
    } finally {
      busyRef.current = false;
      setBusy(false);
    }
  }, []);

  const reset = useCallback(() => {
    sessionRef.current = newSession();
    nextId.current = 1;
    setItems([{ id: 0, role: 'bot', text: GREETING }]);
    setTurns([]);
    setStore({ ...sessionRef.current.ctx.store });
  }, []);

  return { items, turns, busy, store, send, reset };
}
