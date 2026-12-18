'use client';

import { useCallback, useEffect, useRef, useState } from 'react';
import { speechLang } from '@/lib/text';

const recognitionCtor = () =>
  typeof window === 'undefined' ? undefined : window.SpeechRecognition ?? window.webkitSpeechRecognition;

/** Speech input (where the browser has it) and spoken replies, both from the Web Speech API. */
export function useSpeech(onFinal: (text: string) => void) {
  const [canListen, setCanListen] = useState(false);
  const [canSpeak, setCanSpeak] = useState(false);
  const [listening, setListening] = useState(false);
  const [interim, setInterim] = useState('');
  const [error, setError] = useState('');
  const recRef = useRef<SpeechRecognition | null>(null);
  const onFinalRef = useRef(onFinal);
  onFinalRef.current = onFinal;

  useEffect(() => {
    setCanListen(Boolean(recognitionCtor()));
    setCanSpeak('speechSynthesis' in window);
    return () => recRef.current?.abort();
  }, []);

  const listen = useCallback((lang: string) => {
    if (recRef.current) {
      recRef.current.stop();
      return;
    }
    const Ctor = recognitionCtor();
    if (!Ctor) return;
    const rec = new Ctor();
    rec.lang = lang;
    rec.interimResults = true;
    rec.continuous = false;
    rec.onstart = () => {
      setError('');
      setListening(true);
    };
    rec.onresult = event => {
      let text = '';
      for (let i = event.resultIndex; i < event.results.length; i++) text += event.results[i][0].transcript;
      const last = event.results[event.results.length - 1];
      if (last?.isFinal) {
        setInterim('');
        onFinalRef.current(text.trim());
      } else {
        setInterim(text);
      }
    };
    rec.onerror = event => {
      if (event.error === 'not-allowed') setError('Microphone access is blocked. Allow it in the browser to talk to the assistant.');
      else if (event.error !== 'no-speech' && event.error !== 'aborted') setError(`Voice input stopped (${event.error}).`);
    };
    rec.onend = () => {
      recRef.current = null;
      setListening(false);
      setInterim('');
    };
    recRef.current = rec;
    rec.start();
  }, []);

  const speak = useCallback((text: string) => {
    if (!('speechSynthesis' in window)) return;
    const u = new SpeechSynthesisUtterance(text);
    u.lang = speechLang(text);
    const voice = speechSynthesis.getVoices().find(v => v.lang.replace('_', '-').toLowerCase().startsWith(u.lang.slice(0, 2)));
    if (voice) u.voice = voice;
    speechSynthesis.cancel();
    speechSynthesis.speak(u);
  }, []);

  const stopSpeaking = useCallback(() => {
    if ('speechSynthesis' in window) speechSynthesis.cancel();
  }, []);

  return { canListen, canSpeak, listening, interim, error, listen, speak, stopSpeaking };
}
