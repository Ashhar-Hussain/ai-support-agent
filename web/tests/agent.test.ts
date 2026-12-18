import { describe, expect, it } from 'vitest';
import { ask, newSession } from '@/lib/agent';
import { badge, isRtl, speechLang, truncate } from '@/lib/text';

describe('agent core through the typed wrapper', () => {
  it('looks up an order only with the matching email', async () => {
    const s = newSession('2026-12-18');
    const ok = await ask(s, 'Where is my order SL-10482? My email is maya.chen@example.com');
    expect(ok.steps.map(x => x.tool)).toContain('get_order');
    expect(ok.reply).toMatch(/UPS/);

    const s2 = newSession('2026-12-18');
    const wrong = await ask(s2, 'Where is my order SL-10482? My email is someone@example.com');
    expect(wrong.reply).not.toMatch(/UPS/);
  });

  it('starts a return only after the customer says yes', async () => {
    const s = newSession('2026-12-18');
    const first = await ask(s, "I want to return the boots from SL-10477, email omar.farooq@example.com, they're too small");
    expect(first.steps.some(x => x.result.needs_confirmation)).toBe(true);
    expect(s.ctx.store.returns).toHaveLength(0);
    await ask(s, 'yes');
    expect(s.ctx.store.returns).toHaveLength(1);
  });

  it('leaves the conversation unchanged when the model cannot start', async () => {
    const s = newSession('2026-12-18');
    await ask(s, 'How long does shipping take?');
    const before = s.messages.length;
    await expect(ask(s, 'hello', 'llm', { baseUrl: 'https://api.openai.com/v1', model: 'gpt-4o-mini', apiKey: '' })).rejects.toThrow(/API key/);
    expect(s.messages.length).toBe(before);
  });
});

describe('display helpers', () => {
  it('detects right-to-left text', () => {
    expect(isRtl('میرا آرڈر کہاں ہے؟')).toBe(true);
    expect(isRtl('Where is my order SL-10482?')).toBe(false);
    expect(isRtl('SL-10482')).toBe(false);
    expect(isRtl('میرا آرڈر SL-10482 کہاں ہے؟ ای میل maya.chen@example.com')).toBe(true);
    expect(speechLang('شکریہ')).toBe('ur-PK');
  });

  it('labels tool results', () => {
    expect(badge({ needs_confirmation: true }).kind).toBe('wait');
    expect(badge({ error: 'not_confirmed' }).label).toBe('blocked: not confirmed');
    expect(badge({ ok: true })).toEqual({ kind: 'ok', label: 'done' });
    expect(truncate('x'.repeat(100), 10)).toBe('xxxxxxxxxx…');
  });
});
