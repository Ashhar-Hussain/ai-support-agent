'use client';

import { useCallback, useRef, useState } from 'react';
import { Chat } from '@/components/Chat';
import { Settings } from '@/components/Settings';
import { StoreData } from '@/components/StoreData';
import { Trace } from '@/components/Trace';
import { useAgent } from '@/hooks/useAgent';
import { useSpeech } from '@/hooks/useSpeech';
import type { LlmSettings, Mode } from '@/lib/types';

type Tab = 'trace' | 'data';

export function SupportAgentApp() {
  const agent = useAgent();
  const [mode, setMode] = useState<Mode>('rule');
  const [llm, setLlm] = useState<LlmSettings>({ baseUrl: 'https://api.openai.com/v1', model: 'gpt-4o-mini', apiKey: '' });
  const [voiceLang, setVoiceLang] = useState('en-US');
  const [readAloud, setReadAloud] = useState(false);
  const [tab, setTab] = useState<Tab>('trace');

  const { send } = agent;
  const speakRef = useRef<(text: string) => void>(() => {});
  const ask = useCallback(
    async (text: string) => {
      const reply = await send(text, mode, llm);
      if (reply && readAloud) speakRef.current(reply);
    },
    [send, mode, llm, readAloud],
  );
  const speech = useSpeech(ask);
  speakRef.current = speech.speak;

  let voiceNote = '';
  if (!speech.canListen) voiceNote = 'Voice input needs Chrome or Edge.';
  else if (voiceLang === 'ur-PK' && mode === 'rule') voiceNote = 'Urdu needs your own LLM: the built-in planner understands English.';
  if (speech.error) voiceNote = speech.error;

  return (
    <div className="wrap">
      <header className="top">
        <div>
          <p className="eyebrow">Next.js · React · TypeScript</p>
          <h1>AI support agent with tools</h1>
          <p className="lede">
            Ask about orders, stock, returns or workshop bookings. Type or speak, and watch every tool call on the right. Guardrails live in the
            tool code: order details need the matching email, and nothing changes until the customer says yes.
          </p>
        </div>
        <nav className="links">
          <a href="https://github.com/Ashhar-Hussain/ai-support-agent/tree/main/web" target="_blank" rel="noopener">
            Source code
          </a>
          <a href="https://github.com/Ashhar-Hussain/ai-support-agent/tree/main/server" target="_blank" rel="noopener">
            Python backend
          </a>
          <button type="button" className="ghost" onClick={agent.reset}>
            New chat
          </button>
        </nav>
      </header>

      <Settings
        mode={mode}
        setMode={setMode}
        llm={llm}
        setLlm={setLlm}
        voiceLang={voiceLang}
        setVoiceLang={setVoiceLang}
        readAloud={readAloud}
        setReadAloud={v => {
          setReadAloud(v);
          if (!v) speech.stopSpeaking();
        }}
        canSpeak={speech.canSpeak}
        voiceNote={voiceNote}
      />

      <main className="grid">
        <Chat
          items={agent.items}
          busy={agent.busy}
          onSend={ask}
          voice={{ canListen: speech.canListen, listening: speech.listening, interim: speech.interim, onMic: () => speech.listen(voiceLang) }}
        />
        <aside className="side" aria-label="What the agent did">
          <div className="tabs" role="tablist">
            <button type="button" role="tab" aria-selected={tab === 'trace'} className={`tab${tab === 'trace' ? ' on' : ''}`} onClick={() => setTab('trace')}>
              Tool calls
            </button>
            <button type="button" role="tab" aria-selected={tab === 'data'} className={`tab${tab === 'data' ? ' on' : ''}`} onClick={() => setTab('data')}>
              Store data
            </button>
          </div>
          <div className="pane" role="tabpanel">
            {tab === 'trace' ? <Trace turns={agent.turns} /> : <StoreData store={agent.store} onAsk={ask} />}
          </div>
        </aside>
      </main>

      <footer className="foot">
        <p>
          Built by <a href="https://github.com/Ashhar-Hussain">Ashhar Hussain</a>. The same agent core runs in this Next.js app, in the{' '}
          <a href="https://support-agent-tools.netlify.app">plain JavaScript demo</a> and in Node. Summit Lark Outfitters, its orders and its
          customers are made up.
        </p>
      </footer>
    </div>
  );
}
