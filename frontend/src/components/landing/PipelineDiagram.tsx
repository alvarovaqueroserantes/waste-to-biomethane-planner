'use client';

/**
 * INFINRG · Landing — Optimisation pipeline diagram
 *
 * Hand-crafted SVG showing the 7 backend stages translated to plain
 * English. Vertical cascade so it reads as a recipe; the operator sees
 * exactly what happens after they approve candidates.
 */
const STAGES: Array<{ label: string; sub: string; tone: 'light' | 'mid' | 'dark' }> = [
  { label: 'Map the network',       sub: 'Pull feedstock, roads, and ports inside your radius.',     tone: 'light' },
  { label: 'Compress the geography',sub: 'Reduce the network to a learnable feature space.',         tone: 'light' },
  { label: 'Find the structure',    sub: 'Detect persistent shapes that survive at every scale.',    tone: 'mid'   },
  { label: 'Score candidate hubs',  sub: 'A graph network ranks each node as a potential hub.',      tone: 'mid'   },
  { label: 'Plan the routes',       sub: 'Adaptive search picks hubs and assigns feedstock.',        tone: 'mid'   },
  { label: 'Build the business case',sub:'CAPEX, OPEX, revenue, payback under your assumptions.',    tone: 'dark'  },
  { label: 'Stress-test the numbers',sub:'A thousand simulations produce a P10 / P50 / P90 range.',  tone: 'dark'  },
];

const TONE = {
  light: { fill: '#F5FAEC', stroke: '#C8E6C9', text: '#1B5E20', sub: '#44403C' },
  mid:   { fill: '#E8F5E9', stroke: '#A5D6A7', text: '#1B5E20', sub: '#44403C' },
  dark:  { fill: '#4A7C2A', stroke: '#388E3C', text: '#FFFFFF', sub: '#EAF5D8' },
};

export function PipelineDiagram() {
  const W = 760;
  const rowH = 78;
  const padding = 28;
  const cardX = 80;
  const cardW = W - cardX - padding;
  const totalH = padding * 2 + STAGES.length * rowH;

  return (
    <div className="overflow-x-auto">
      <svg
        viewBox={`0 0 ${W} ${totalH}`}
        role="img"
        aria-label="The optimisation pipeline — seven plain-English stages"
        className="block w-full h-auto"
      >
        {/* spine connector */}
        <line
          x1={cardX / 2 + 12}
          y1={padding + 24}
          x2={cardX / 2 + 12}
          y2={totalH - padding - 24}
          stroke="#C8E6C9"
          strokeWidth={2}
          strokeDasharray="2 6"
        />

        {STAGES.map((s, i) => {
          const y = padding + i * rowH;
          const tone = TONE[s.tone];
          const isInput = s.tone === 'light';
          return (
            <g key={s.label}>
              {/* numbered node on the spine */}
              <circle
                cx={cardX / 2 + 12}
                cy={y + rowH / 2}
                r={14}
                fill={tone.fill}
                stroke={tone.stroke}
                strokeWidth={1.5}
              />
              <text
                x={cardX / 2 + 12}
                y={y + rowH / 2 + 4}
                textAnchor="middle"
                fontFamily="var(--font-humanist), 'Plus CityK Sans', system-ui, sans-serif"
                fontSize={11}
                fontWeight={600}
                fill={isInput ? '#388E3C' : '#1B5E20'}
              >
                {String(i + 1).padStart(2, '0')}
              </text>

              {/* card shadow */}
              <rect
                x={cardX + 1}
                y={y + 3}
                rx={12}
                ry={12}
                width={cardW}
                height={rowH - 12}
                fill="#000"
                opacity="0.04"
              />
              {/* card */}
              <rect
                x={cardX}
                y={y}
                rx={12}
                ry={12}
                width={cardW}
                height={rowH - 12}
                fill={tone.fill}
                stroke={tone.stroke}
                strokeWidth={1}
              />
              {/* label */}
              <text
                x={cardX + 18}
                y={y + 28}
                fontFamily="var(--font-serif), 'Lora', Georgia, serif"
                fontSize={18}
                fontWeight={500}
                fill={tone.text}
              >
                {s.label}
              </text>
              {/* sub */}
              <text
                x={cardX + 18}
                y={y + 48}
                fontFamily="var(--font-humanist), 'Plus CityK Sans', system-ui, sans-serif"
                fontSize={12.5}
                fill={tone.sub}
              >
                {s.sub}
              </text>
            </g>
          );
        })}
      </svg>
    </div>
  );
}
