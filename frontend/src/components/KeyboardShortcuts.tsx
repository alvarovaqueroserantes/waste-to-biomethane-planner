'use client';

import { useEffect, useState } from 'react';
import { useDashboardStore } from '@/store/useDashboardStore';

const SHORTCUTS = [
  { key: 's', description: 'Toggle sidebar' },
  { key: 'c', description: 'Toggle cognitive board' },
  { key: 't', description: 'Toggle 3D terrain' },
  { key: 'A', description: 'Approve focused candidate' },
  { key: 'R', description: 'Reject focused candidate' },
  { key: '→ / ←', description: 'Next / previous candidate' },
  { key: 'Space', description: 'Open candidate comparison' },
  { key: 'Esc', description: 'Deselect node / close overlay' },
  { key: '?', description: 'Show / hide shortcuts' },
];

interface KeyboardShortcutsProps {
  candidates?: Array<{ candidate_id: string; approval_state?: string | null }>;
  onApproveCandidate?: (id: string) => void;
  onRejectCandidate?: (id: string) => void;
  onOpenComparison?: () => void;
}

export function KeyboardShortcuts({ candidates = [], onApproveCandidate, onRejectCandidate, onOpenComparison }: KeyboardShortcutsProps) {
  const toggleSidebar       = useDashboardStore((s) => s.toggleSidebar);
  const toggleCognitiveBoard = useDashboardStore((s) => s.toggleCognitiveBoard);
  const toggleTerrain3D     = useDashboardStore((s) => s.toggleTerrain3D);
  const selectNode          = useDashboardStore((s) => s.selectNode);
  const selectedNodeId      = useDashboardStore((s) => s.selectedNodeId);

  const [overlayOpen, setOverlayOpen] = useState(false);

  useEffect(() => {
    const handler = (e: KeyboardEvent) => {
      const target = e.target as HTMLElement;
      if (
        target.tagName === 'INPUT' ||
        target.tagName === 'TEXTAREA' ||
        target.tagName === 'SELECT' ||
        target.isContentEditable
      ) return;

      // Candidate navigation (requires candidates to be wired)
      const candidateIds = candidates.map((c) => c.candidate_id);
      const currentIdx = selectedNodeId ? candidateIds.indexOf(selectedNodeId) : -1;

      switch (e.key) {
        case 's': toggleSidebar(); break;
        case 'c': toggleCognitiveBoard(); break;
        case 't': toggleTerrain3D(); break;
        case 'A':
          if (selectedNodeId && onApproveCandidate) { e.preventDefault(); onApproveCandidate(selectedNodeId); }
          break;
        case 'R':
          if (selectedNodeId && onRejectCandidate) { e.preventDefault(); onRejectCandidate(selectedNodeId); }
          break;
        case 'ArrowRight':
          if (candidates.length > 0) {
            e.preventDefault();
            const next = currentIdx < candidates.length - 1 ? currentIdx + 1 : 0;
            selectNode(candidateIds[next]);
          }
          break;
        case 'ArrowLeft':
          if (candidates.length > 0) {
            e.preventDefault();
            const prev = currentIdx > 0 ? currentIdx - 1 : candidates.length - 1;
            selectNode(candidateIds[prev]);
          }
          break;
        case ' ':
          if (onOpenComparison) { e.preventDefault(); onOpenComparison(); }
          break;
        case 'Escape':
          selectNode(null);
          setOverlayOpen(false);
          break;
        case '?':
          e.preventDefault();
          setOverlayOpen((v) => !v);
          break;
      }
    };
    window.addEventListener('keydown', handler);
    return () => window.removeEventListener('keydown', handler);
  }, [toggleSidebar, toggleCognitiveBoard, toggleTerrain3D, selectNode, selectedNodeId, candidates, onApproveCandidate, onRejectCandidate, onOpenComparison]);

  if (!overlayOpen) return null;

  return (
    <div
      className="fixed inset-0 z-[70] flex items-center justify-center bg-black/40 backdrop-blur-sm"
      onClick={() => setOverlayOpen(false)}
    >
      <div
        className="bg-white rounded-2xl shadow-2xl border border-slate-200 p-6 min-w-[300px]"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="flex items-center justify-between mb-4">
          <h2 className="text-sm font-bold text-slate-800">Keyboard Shortcuts</h2>
          <button
            onClick={() => setOverlayOpen(false)}
            className="text-slate-400 hover:text-slate-600 text-xs"
          >
            ✕
          </button>
        </div>
        <div className="space-y-2">
          {SHORTCUTS.map(({ key, description }) => (
            <div key={key} className="flex items-center justify-between gap-6">
              <span className="text-xs text-slate-500">{description}</span>
              <kbd className="px-2 py-0.5 rounded bg-slate-100 border border-slate-200 text-xs font-mono text-slate-700 whitespace-nowrap">
                {key}
              </kbd>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}
