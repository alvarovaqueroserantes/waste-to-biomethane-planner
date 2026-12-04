'use client';

const SUGGESTIONS = [
  'What is the IRR at current prices?',
  'What if electricity drops to €80/MWh?',
  'Summarise the investment verdict',
  'What are the main risk flags?',
  'How does Phase 3 affect NPV?',
  'What if CO₂ price rises to €120/ton?',
];

interface Props {
  onSelect: (q: string) => void;
}

export function SuggestedQuestions({ onSelect }: Props) {
  return (
    <div className="flex flex-col items-center gap-6 py-12 px-6">
      <div className="text-center">
        <div className="w-14 h-14 rounded-2xl bg-indigo-600 flex items-center justify-center mx-auto mb-4 shadow-lg">
          <span className="text-white text-2xl font-black">W2</span>
        </div>
        <h2 className="text-xl font-black text-slate-900 mb-1">Investment AI Analyst</h2>
        <p className="text-sm text-slate-400 max-w-sm">
          Ask anything about the Region A-CountryC biomethane scenario — financials, risks, sensitivity analysis.
        </p>
      </div>
      <div className="grid grid-cols-1 sm:grid-cols-2 gap-2 w-full max-w-xl">
        {SUGGESTIONS.map((q) => (
          <button
            key={q}
            onClick={() => onSelect(q)}
            className="text-left px-4 py-3 bg-white border border-slate-200 rounded-xl text-sm text-slate-600
              hover:border-indigo-300 hover:bg-indigo-50 hover:text-indigo-700
              transition-all duration-150 shadow-sm hover:shadow-md group"
          >
            <span className="text-indigo-400 group-hover:text-indigo-500 mr-2">→</span>
            {q}
          </button>
        ))}
      </div>
    </div>
  );
}
