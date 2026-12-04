'use client';

/**
 * INFINRG · Landing — Four-phase flow diagram
 *
 * Hand-crafted SVG of the platform's core 4-step workflow:
 *   Source → Verify → Debate → Sign
 *
 * Plain-English labels, soft rounded rectangles, subtle arrows.
 * Light input · mid process · dark output color coding.
 */
import { Crosshair, ShieldCheck, MessagesSquare, FileCheck2 } from 'lucide-react';

const NODES: Array<{
  label: string;
  description: string;
  Icon: typeof Crosshair;
  fill: string;
  stroke: string;
  text: string;
}> = [
  {
    label: 'Source',
    description: 'Surface every plausible site inside your radius.',
    Icon: Crosshair,
    fill: '#F5FAEC', stroke: '#B8DD7E', text: '#1B5E20',
  },
  {
    label: 'Verify',
    description: 'Fact-check candidates on satellite and ground data.',
    Icon: ShieldCheck,
    fill: '#EAF5D8', stroke: '#A5D6A7', text: '#1B5E20',
  },
  {
    label: 'Debate',
    description: 'Specialists argue. The AI Tribunal resolves.',
    Icon: MessagesSquare,
    fill: '#B8DD7E', stroke: '#76BC21', text: '#FFFFFF',
  },
  {
    label: 'Sign',
    description: 'Memo, allocation, dossier — partnership ready.',
    Icon: FileCheck2,
    fill: '#4A7C2A', stroke: '#388E3C', text: '#FFFFFF',
  },
];

export function FourPhaseFlow() {
  // Layout knobs
  const W = 1180;
  const H = 280;
  const cardW = 240;
  const cardH = 168;
  const gap = (W - NODES.length * cardW) / (NODES.length + 1);
  const yCard = (H - cardH) / 2;

  return (
    <div className="overflow-x-auto">
      <svg
        viewBox={`0 0 ${W} ${H}`}
        role="img"
        aria-label="Source, Verify, Debate, Sign — the four-phase workflow"
        className="block min-w-[760px] w-full h-auto"
      >
        <defs>
          <marker
            id="four-arrow"
            viewBox="0 0 10 10"
            refX="9"
            refY="5"
            markerWidth="6"
            markerHeight="6"
            orient="auto-start-reverse"
          >
            <path d="M 0 0 L 10 5 L 0 10 z" fill="#A5D6A7" />
          </marker>
        </defs>

        {/* connector arrows */}
        {NODES.slice(0, -1).map((_, i) => {
          const x1 = gap + (i + 1) * cardW + i * gap - 2;
          const x2 = gap + (i + 1) * (cardW + gap) + 2;
          const y = H / 2;
          return (
            <line
              key={`arrow-${i}`}
              x1={x1}
              y1={y}
              x2={x2 - 10}
              y2={y}
              stroke="#A5D6A7"
              strokeWidth={1.5}
              strokeDasharray="4 6"
              markerEnd="url(#four-arrow)"
            />
          );
        })}

        {NODES.map((n, i) => {
          const x = gap + i * (cardW + gap);
          const number = String(i + 1).padStart(2, '0');
          return (
            <g key={n.label}>
              {/* subtle shadow under each card */}
              <rect
                x={x + 1}
                y={yCard + 3}
                rx={16}
                ry={16}
                width={cardW}
                height={cardH}
                fill="#000000"
                opacity="0.04"
              />
              <rect
                x={x}
                y={yCard}
                rx={16}
                ry={16}
                width={cardW}
                height={cardH}
                fill={n.fill}
                stroke={n.stroke}
                strokeWidth={1}
              />
              {/* numeric kicker */}
              <text
                x={x + 20}
                y={yCard + 30}
                fontFamily="var(--font-humanist), 'Plus CityK Sans', system-ui, sans-serif"
                fontSize={11}
                fontWeight={600}
                letterSpacing="0.16em"
                fill={n.text === '#FFFFFF' ? '#E8F5E9' : '#388E3C'}
              >
                {number}
              </text>
              {/* icon */}
              <foreignObject x={x + cardW - 56} y={yCard + 16} width={36} height={36}>
                <div
                  style={{
                    width: '100%',
                    height: '100%',
                    display: 'flex',
                    alignItems: 'center',
                    justifyContent: 'flex-end',
                    color: n.text === '#FFFFFF' ? '#E8F5E9' : '#388E3C',
                  }}
                >
                  <n.Icon size={20} strokeWidth={1.5} />
                </div>
              </foreignObject>
              {/* label */}
              <text
                x={x + 20}
                y={yCard + 70}
                fontFamily="var(--font-serif), 'Lora', Georgia, serif"
                fontSize={28}
                fontWeight={500}
                fill={n.text}
              >
                {n.label}
              </text>
              {/* description */}
              <foreignObject x={x + 20} y={yCard + 86} width={cardW - 40} height={cardH - 100}>
                <p
                  style={{
                    fontFamily: 'var(--font-humanist), "Plus CityK Sans", system-ui, sans-serif',
                    fontSize: 13.5,
                    lineHeight: 1.45,
                    color: n.text === '#FFFFFF' ? '#E8F5E9' : '#44403C',
                    margin: 0,
                  }}
                >
                  {n.description}
                </p>
              </foreignObject>
            </g>
          );
        })}
      </svg>
    </div>
  );
}
