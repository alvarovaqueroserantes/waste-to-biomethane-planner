'use client';

interface Source { category: string; capacityTons: number; name: string }
interface Facility { name: string; role: string }

interface Props {
  sources?: Source[];
  facilities?: Facility[];
  biomassTons?: number | null;
  biomethaneNm3y?: number | null;
}

const CATEGORY_COLORS: Record<string, string> = {
  pome:    '#10b981',
  poultry: '#f59e0b',
  port:    '#6366f1',
};

function fmtTons(v: number): string {
  if (v >= 1000) return `${(v / 1000).toFixed(1)}Kt`;
  return `${Math.round(v)}t`;
}

export function WasteFlowSankey({ sources = [], facilities = [], biomassTons, biomethaneNm3y }: Props) {
  if (sources.length === 0) {
    return (
      <div className="flex h-28 items-center justify-center rounded-xl border border-dashed border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-slate-800 text-xs text-slate-400 dark:text-slate-500">
        Waste flow diagram available after discovery and optimisation.
      </div>
    );
  }

  const W = 400;
  const H = 140;
  const colX = [32, 170, 310];
  const nodeW = 80;
  const nodeH = 24;

  // Group sources by category
  const grouped = sources.reduce<Record<string, number>>((acc, s) => {
    acc[s.category] = (acc[s.category] ?? 0) + s.capacityTons;
    return acc;
  }, {});
  const cats = Object.entries(grouped).sort((a, b) => b[1] - a[1]);

  const totalSourceTons = cats.reduce((s, [, t]) => s + t, 0);
  const facilitySlice = facilities.slice(0, 2);

  // Column 1: source categories
  const col1Nodes = cats.slice(0, 4).map(([cat, tons], i) => ({
    label: cat.toUpperCase(),
    sub: fmtTons(tons),
    color: CATEGORY_COLORS[cat] ?? '#94a3b8',
    y: 16 + i * (nodeH + 8),
  }));

  // Column 2: biogas plants
  const col2Nodes = facilitySlice.length > 0
    ? facilitySlice.map((f, i) => ({ label: f.name.slice(0, 10), sub: f.role.replace(/_/g, ' '), color: '#6366f1', y: 24 + i * 40 }))
    : [{ label: 'Plant', sub: 'biogas', color: '#6366f1', y: 48 }];

  // Column 3: outputs
  const col3Nodes = [
    { label: 'Biogas', sub: biomethaneNm3y ? `${(biomethaneNm3y / 1e6).toFixed(1)}M Nm³/y` : '—', color: '#10b981', y: 24 },
    { label: 'Compost', sub: biomassTons ? `${fmtTons(totalSourceTons * 0.3)} / mo` : '—', color: '#f59e0b', y: 72 },
  ];

  return (
    <div className="overflow-x-auto">
      <p className="mb-2 text-[9px] font-black uppercase tracking-widest text-slate-400 dark:text-slate-500">Waste Flow</p>
      <svg viewBox={`0 0 ${W} ${H}`} width="100%" style={{ maxWidth: W }}>
        {/* Column labels */}
        {(['Feedstock Sources', 'Processing', 'Outputs'] as const).map((lbl, ci) => (
          <text key={lbl} x={colX[ci] + nodeW / 2} y={9} textAnchor="middle" fontSize={7} fill="#94a3b8" fontWeight="700">{lbl}</text>
        ))}

        {/* Flow arcs from col1 → col2 */}
        {col1Nodes.map((n1) =>
          col2Nodes.map((n2) => (
            <path
              key={`${n1.label}-${n2.label}`}
              d={`M ${colX[0] + nodeW} ${n1.y + nodeH / 2} C ${colX[1] - 20} ${n1.y + nodeH / 2}, ${colX[1] - 20} ${n2.y + nodeH / 2}, ${colX[1]} ${n2.y + nodeH / 2}`}
              fill="none"
              stroke={n1.color}
              strokeWidth={2}
              opacity={0.3}
            />
          ))
        )}

        {/* Flow arcs from col2 → col3 */}
        {col2Nodes.map((n2) =>
          col3Nodes.map((n3) => (
            <path
              key={`${n2.label}-${n3.label}`}
              d={`M ${colX[1] + nodeW} ${n2.y + nodeH / 2} C ${colX[2] - 20} ${n2.y + nodeH / 2}, ${colX[2] - 20} ${n3.y + nodeH / 2}, ${colX[2]} ${n3.y + nodeH / 2}`}
              fill="none"
              stroke={n3.color}
              strokeWidth={2}
              opacity={0.3}
            />
          ))
        )}

        {/* Nodes */}
        {col1Nodes.map((n) => (
          <g key={n.label}>
            <rect x={colX[0]} y={n.y} width={nodeW} height={nodeH} rx={5} fill={n.color} opacity={0.15} />
            <rect x={colX[0]} y={n.y} width={4} height={nodeH} rx={2} fill={n.color} />
            <text x={colX[0] + 10} y={n.y + 9} fontSize={7} fontWeight="700" fill={n.color}>{n.label}</text>
            <text x={colX[0] + 10} y={n.y + 18} fontSize={7} fill="#64748b">{n.sub}</text>
          </g>
        ))}
        {col2Nodes.map((n) => (
          <g key={n.label}>
            <rect x={colX[1]} y={n.y} width={nodeW} height={nodeH} rx={5} fill={n.color} opacity={0.15} />
            <rect x={colX[1]} y={n.y} width={4} height={nodeH} rx={2} fill={n.color} />
            <text x={colX[1] + 10} y={n.y + 9} fontSize={7} fontWeight="700" fill={n.color}>{n.label}</text>
            <text x={colX[1] + 10} y={n.y + 18} fontSize={7} fill="#64748b">{n.sub}</text>
          </g>
        ))}
        {col3Nodes.map((n) => (
          <g key={n.label}>
            <rect x={colX[2]} y={n.y} width={nodeW} height={nodeH} rx={5} fill={n.color} opacity={0.15} />
            <rect x={colX[2]} y={n.y} width={4} height={nodeH} rx={2} fill={n.color} />
            <text x={colX[2] + 10} y={n.y + 9} fontSize={7} fontWeight="700" fill={n.color}>{n.label}</text>
            <text x={colX[2] + 10} y={n.y + 18} fontSize={7} fill="#64748b">{n.sub}</text>
          </g>
        ))}
      </svg>
    </div>
  );
}
