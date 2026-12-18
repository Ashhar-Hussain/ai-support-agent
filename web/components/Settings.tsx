'use client';

import type { LlmSettings, Mode } from '@/lib/types';

interface Props {
  mode: Mode;
  setMode: (m: Mode) => void;
  llm: LlmSettings;
  setLlm: (s: LlmSettings) => void;
  voiceLang: string;
  setVoiceLang: (l: string) => void;
  readAloud: boolean;
  setReadAloud: (v: boolean) => void;
  canSpeak: boolean;
  voiceNote: string;
}

export function Settings(p: Props) {
  return (
    <div className="settings">
      <fieldset className="mode">
        <legend className="sr-only">Who plans the tool calls</legend>
        <label>
          <input type="radio" name="mode" checked={p.mode === 'rule'} onChange={() => p.setMode('rule')} /> Built-in planner (free)
        </label>
        <label>
          <input type="radio" name="mode" checked={p.mode === 'llm'} onChange={() => p.setMode('llm')} /> Your own LLM
        </label>
      </fieldset>

      {p.mode === 'llm' && (
        <div className="llm-form">
          <label>
            Base URL
            <input value={p.llm.baseUrl} onChange={e => p.setLlm({ ...p.llm, baseUrl: e.target.value })} placeholder="https://api.openai.com/v1" />
          </label>
          <label>
            Model
            <input value={p.llm.model} onChange={e => p.setLlm({ ...p.llm, model: e.target.value })} placeholder="gpt-4o-mini" />
          </label>
          <label>
            API key
            <input type="password" autoComplete="off" value={p.llm.apiKey} onChange={e => p.setLlm({ ...p.llm, apiKey: e.target.value })} placeholder="sk-..." />
          </label>
          <p className="muted small">Your key stays in this tab's memory and goes only to the base URL you enter. The provider must allow browser requests.</p>
        </div>
      )}

      <div className="voice">
        <label>
          Voice{' '}
          <select value={p.voiceLang} onChange={e => p.setVoiceLang(e.target.value)} aria-label="Voice language">
            <option value="en-US">English</option>
            <option value="ur-PK">Urdu (with your own LLM)</option>
          </select>
        </label>
        <label>
          <input type="checkbox" checked={p.readAloud} onChange={e => p.setReadAloud(e.target.checked)} disabled={!p.canSpeak} /> Read replies aloud
        </label>
        {p.voiceNote && <span className="muted small">{p.voiceNote}</span>}
      </div>
    </div>
  );
}
