import type { ToolResult } from './types';

const RTL_SCRIPT = /[\u0590-\u08FF\uFB1D-\uFDFF\uFE70-\uFEFF]/;

/** True when the first letter is in a right-to-left script such as Urdu or Arabic (the rule dir="auto" uses). */
export function isRtl(text: string): boolean {
  const first = text.match(/\p{L}/u);
  return first !== null && RTL_SCRIPT.test(first[0]);
}

export function truncate(text: string, max = 90): string {
  return text.length > max ? `${text.slice(0, max)}…` : text;
}

export type BadgeKind = 'ok' | 'wait' | 'stop';

/** How a tool result is shown in the trace: done, waiting for the customer's yes, or stopped. */
export function badge(result: ToolResult): { kind: BadgeKind; label: string } {
  if (result.needs_confirmation) return { kind: 'wait', label: 'waiting for a yes' };
  if (result.error === 'not_confirmed' || result.error === 'not_verified') {
    return { kind: 'stop', label: `blocked: ${result.error.replace('_', ' ')}` };
  }
  if (result.error) return { kind: 'stop', label: result.error.replace(/_/g, ' ') };
  return { kind: 'ok', label: result.ok ? 'done' : 'ok' };
}

/** The language a reply should be read aloud in. */
export function speechLang(text: string): 'ur-PK' | 'en-US' {
  return isRtl(text) ? 'ur-PK' : 'en-US';
}
