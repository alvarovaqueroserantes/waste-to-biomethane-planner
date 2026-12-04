'use client';

import { useState, useRef, useEffect, useCallback } from 'react';
import { MessageBubble, type ChatMessage } from './MessageBubble';
import { SuggestedQuestions } from './SuggestedQuestions';
import { ToolExecutionCard } from './ToolExecutionCard';
import { ScenarioDeltaCard } from './ScenarioDeltaCard';
import type { FinancialProjection } from '@/types/dashboard';

const DELTA_RE = /__SCENARIO_DELTA__([\s\S]*?)__END__/;
const TOOL_RUNNING = '__TOOL_RUNNING__';

interface ScenarioDelta {
  original: FinancialProjection;
  revised: FinancialProjection;
  params: Record<string, number>;
}

interface DisplayMessage {
  id: string;
  type: 'chat' | 'tool' | 'delta';
  chatMsg?: ChatMessage;
  toolRunning?: boolean;
  toolParams?: Record<string, number>;
  delta?: ScenarioDelta;
}

function nanoid() {
  return Math.random().toString(36).slice(2, 10);
}

export function ChatInterface() {
  const [items, setItems]       = useState<DisplayMessage[]>([]);
  const [input, setInput]       = useState('');
  const [isStreaming, setIsStreaming] = useState(false);
  const [currentRun, setCurrentRun]  = useState<string | null>(null);

  const abortRef   = useRef<AbortController | null>(null);
  const bufRef     = useRef('');
  const scrollRef  = useRef<HTMLDivElement>(null);
  const inputRef   = useRef<HTMLTextAreaElement>(null);
  const assistantIdRef = useRef<string>('');

  // Load current run ref for context display
  useEffect(() => {
    fetch('/api/runs').then(r => r.json()).then(d => {
      const latest = d.runs?.[0];
      if (latest) setCurrentRun(latest.runRef);
    }).catch(() => {});
  }, []);

  const scrollToBottom = useCallback(() => {
    scrollRef.current?.scrollTo({ top: scrollRef.current.scrollHeight, behavior: 'smooth' });
  }, []);

  useEffect(() => { scrollToBottom(); }, [items, scrollToBottom]);

  function parseDelta(raw: string): [string, ScenarioDelta | null] {
    let found: ScenarioDelta | null = null;
    const cleaned = raw.replace(DELTA_RE, (_, json: string) => {
      try { found = JSON.parse(json) as ScenarioDelta; } catch { /* ignore */ }
      return '';
    }).replace(/__TOOL_RUNNING__/g, '');
    return [cleaned.trim(), found];
  }

  const updateAssistantText = useCallback((text: string) => {
    const id = assistantIdRef.current;
    setItems(prev => prev.map(item =>
      item.type === 'chat' && item.chatMsg?.id === id
        ? { ...item, chatMsg: { ...item.chatMsg!, content: text } }
        : item,
    ));
  }, []);

  const setToolRunning = useCallback((running: boolean, params?: Record<string, number>) => {
    setItems(prev => {
      const idx = prev.findIndex(i => i.type === 'tool');
      if (idx >= 0) {
        const updated = [...prev];
        updated[idx] = { ...updated[idx], toolRunning: running, toolParams: params ?? updated[idx].toolParams };
        return updated;
      }
      return [...prev, { id: nanoid(), type: 'tool', toolRunning: running, toolParams: params }];
    });
  }, []);

  async function sendMessage(q: string) {
    const question = q.trim();
    if (!question || isStreaming) return;

    abortRef.current?.abort();
    abortRef.current = new AbortController();

    const userMsg: DisplayMessage = {
      id: nanoid(),
      type: 'chat',
      chatMsg: { id: nanoid(), role: 'user', content: question },
    };

    const assistantId = nanoid();
    assistantIdRef.current = assistantId;
    const assistantMsg: DisplayMessage = {
      id: nanoid(),
      type: 'chat',
      chatMsg: { id: assistantId, role: 'assistant', content: '', streaming: true },
    };

    setItems(prev => [...prev, userMsg, assistantMsg]);
    setInput('');
    setIsStreaming(true);
    bufRef.current = '';

    try {
      const res = await fetch('/api/chat', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ question }),
        signal: abortRef.current.signal,
      });

      if (!res.ok || !res.body) {
        updateAssistantText('Error: Could not reach the analysis engine.');
        return;
      }

      const reader  = res.body.getReader();
      const decoder = new TextDecoder();

      while (true) {
        const { done, value } = await reader.read();
        if (done) break;
        bufRef.current += decoder.decode(value, { stream: true });

        if (bufRef.current.includes(TOOL_RUNNING)) {
          setToolRunning(true);
        }

        const [cleaned, found] = parseDelta(bufRef.current);

        if (found) {
          setToolRunning(false);
          setItems(prev => [...prev, { id: nanoid(), type: 'delta', delta: found }]);
        }

        updateAssistantText(cleaned);
      }

      // Mark assistant message as done (remove streaming cursor)
      setItems(prev => prev.map(item =>
        item.type === 'chat' && item.chatMsg?.id === assistantIdRef.current
          ? { ...item, chatMsg: { ...item.chatMsg!, streaming: false } }
          : item,
      ));

    } catch (err) {
      if ((err as Error).name !== 'AbortError') {
        updateAssistantText('Error: Analysis request failed.');
      }
    } finally {
      setIsStreaming(false);
      inputRef.current?.focus();
    }
  }

  const handleKeyDown = (e: React.KeyboardEvent<HTMLTextAreaElement>) => {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault();
      sendMessage(input);
    }
  };

  const isEmpty = items.length === 0;

  return (
    <div className="flex flex-col h-screen bg-slate-50">
      {/* Messages area — aria-live so screen readers announce streaming AI
          responses + tool/scenario updates as they arrive (WCAG 2.2 SC 4.1.3). */}
      <div
        ref={scrollRef}
        role="log"
        aria-live="polite"
        aria-relevant="additions text"
        aria-atomic="false"
        className="flex-1 overflow-y-auto"
      >
        {isEmpty ? (
          <SuggestedQuestions onSelect={(q) => sendMessage(q)} />
        ) : (
          <div className="max-w-3xl mx-auto px-10 py-6 space-y-0">
            {items.map(item => {
              if (item.type === 'chat' && item.chatMsg) {
                return <MessageBubble key={item.id} message={item.chatMsg} />;
              }
              if (item.type === 'tool') {
                return (
                  <ToolExecutionCard
                    key={item.id}
                    running={item.toolRunning ?? false}
                    params={item.toolParams}
                  />
                );
              }
              if (item.type === 'delta' && item.delta) {
                return <ScenarioDeltaCard key={item.id} delta={item.delta} />;
              }
              return null;
            })}
          </div>
        )}
      </div>

      {/* Input bar */}
      <div className="border-t border-slate-200 bg-white px-6 py-4">
        <div className="max-w-3xl mx-auto">
          {currentRun && (
            <p className="text-[10px] text-slate-400 mb-2 text-center">
              Context: run <span className="font-mono">{currentRun}</span> · Region A-CountryC Macro Region
            </p>
          )}
          <div className="flex gap-3 items-end">
            <textarea
              ref={inputRef}
              rows={1}
              value={input}
              onChange={e => setInput(e.target.value)}
              onKeyDown={handleKeyDown}
              placeholder="Ask anything about the Region A scenario — financials, risks, what-if analysis…"
              disabled={isStreaming}
              className="flex-1 resize-none rounded-2xl border border-slate-200 bg-slate-50
                px-4 py-3 text-sm text-slate-800 placeholder-slate-400
                focus:outline-none focus:ring-2 focus:ring-indigo-400 focus:border-transparent
                disabled:opacity-50 max-h-32 overflow-y-auto leading-relaxed"
              style={{ height: 'auto' }}
              onInput={e => {
                const t = e.currentTarget;
                t.style.height = 'auto';
                t.style.height = Math.min(t.scrollHeight, 128) + 'px';
              }}
            />
            <button
              onClick={() => sendMessage(input)}
              disabled={!input.trim() || isStreaming}
              className="w-10 h-10 rounded-xl bg-indigo-600 text-white flex items-center justify-center
                hover:bg-indigo-700 disabled:bg-slate-200 disabled:text-slate-400
                transition-all active:scale-95 shrink-0"
              title="Send (Enter)"
            >
              {isStreaming ? (
                <span className="w-4 h-4 border-2 border-white/30 border-t-white rounded-full animate-spin" />
              ) : (
                <svg width="16" height="16" viewBox="0 0 16 16" fill="currentColor">
                  <path d="M1.5 8L8 1.5m0 0L14.5 8M8 1.5V14.5" stroke="currentColor" strokeWidth="2" strokeLinecap="round" fill="none"/>
                </svg>
              )}
            </button>
          </div>
          <p className="text-[10px] text-slate-400 mt-2 text-center">
            Enter to send · Shift+Enter for new line · What-if analysis triggers live recalculation
          </p>
        </div>
      </div>
    </div>
  );
}
