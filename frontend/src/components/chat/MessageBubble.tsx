'use client';

import { useState } from 'react';
import ReactMarkdown from 'react-markdown';
import remarkGfm from 'remark-gfm';

export interface ChatMessage {
  id: string;
  role: 'user' | 'assistant';
  content: string;
  streaming?: boolean;
}

interface Props {
  message: ChatMessage;
}

export function MessageBubble({ message }: Props) {
  const [copied, setCopied] = useState(false);

  const copyToClipboard = async () => {
    await navigator.clipboard.writeText(message.content);
    setCopied(true);
    setTimeout(() => setCopied(false), 2000);
  };

  if (message.role === 'user') {
    return (
      <div className="flex justify-end mb-4">
        <div className="max-w-[70%] bg-indigo-600 text-white rounded-2xl rounded-br-sm px-4 py-3 shadow-sm">
          <p className="text-sm leading-relaxed whitespace-pre-wrap">{message.content}</p>
        </div>
      </div>
    );
  }

  return (
    <div className="flex justify-start mb-4 group">
      <div className="max-w-[80%] relative">
        {/* Avatar */}
        <div className="absolute -left-8 top-0 w-6 h-6 rounded-full bg-indigo-100 flex items-center justify-center">
          <span className="text-indigo-600 text-[10px] font-black">W2</span>
        </div>
        <div className="bg-white border border-slate-200 rounded-2xl rounded-tl-sm px-5 py-4 shadow-sm border-l-4 border-l-indigo-500">
          {message.content ? (
            <div className="prose prose-sm prose-slate max-w-none
              prose-headings:font-bold prose-headings:text-slate-800
              prose-p:text-slate-600 prose-p:leading-relaxed
              prose-strong:text-slate-800
              prose-code:bg-slate-100 prose-code:text-indigo-700 prose-code:px-1 prose-code:rounded
              prose-ul:text-slate-600 prose-ol:text-slate-600
              prose-li:my-0.5
            ">
              <ReactMarkdown remarkPlugins={[remarkGfm]}>
                {message.content}
              </ReactMarkdown>
              {message.streaming && (
                <span className="inline-block w-1.5 h-4 bg-indigo-400 animate-pulse ml-0.5 align-middle rounded-sm" />
              )}
            </div>
          ) : (
            <span className="inline-block w-1.5 h-4 bg-indigo-400 animate-pulse align-middle rounded-sm" />
          )}
        </div>
        {/* Copy button */}
        {!message.streaming && message.content && (
          <button
            onClick={copyToClipboard}
            className="absolute -bottom-5 right-0 opacity-0 group-hover:opacity-100 transition-opacity
              text-[10px] text-slate-400 hover:text-slate-600 px-2 py-0.5 rounded hover:bg-slate-100"
          >
            {copied ? '✓ copied' : 'copy'}
          </button>
        )}
      </div>
    </div>
  );
}
