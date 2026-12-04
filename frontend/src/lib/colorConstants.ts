// Deck.gl uses [R, G, B] or [R, G, B, A] arrays

export const CATEGORY_COLORS: Record<string, [number, number, number]> = {
  pome:       [16,  185, 129],  // #10b981 emerald
  poultry:    [245, 158, 11],   // #f59e0b amber
  port:       [59,  130, 246],  // #3b82f6 blue
  master_hub: [99,  102, 241],  // indigo-500
  satellite:  [100, 116, 139],  // slate-500
};

export const FACILITY_COLORS: Record<string, [number, number, number, number]> = {
  master_hub: [99,  102, 241, 230],
  satellite:  [100, 116, 139, 200],
};

// Tailwind CSS class strings for UI components
export const COLORS_CSS: Record<string, string> = {
  pome:        'text-emerald-600 bg-emerald-50 border-emerald-200',
  poultry:     'text-amber-600 bg-amber-50 border-amber-200',
  port:        'text-blue-600 bg-blue-50 border-blue-200',
  master_hub:  'text-indigo-600 bg-indigo-50 border-indigo-200',
  satellite:   'text-slate-600 bg-slate-50 border-slate-200',
  PROCEED:     'text-emerald-700 bg-emerald-50 border-emerald-300',
  CONDITIONAL: 'text-amber-700 bg-amber-50 border-amber-300',
  HALT:        'text-red-700 bg-red-50 border-red-300',
  ok:          'text-emerald-700 bg-emerald-50 border-emerald-300',
  warning:     'text-amber-700 bg-amber-50 border-amber-300',
  critical:    'text-red-700 bg-red-50 border-red-300',
};
