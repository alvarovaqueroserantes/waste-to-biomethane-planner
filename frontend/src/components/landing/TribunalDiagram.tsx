'use client';

/**
 * INFINRG · Landing — AI Tribunal diagram
 *
 * Four specialists (CFO · Risk · Chemistry · Logistics) feed into the
 * Tribunal node which signs one of three verdicts. Hand-crafted SVG,
 * plain-English labels.
 */
const SPECIALISTS = [
  { label: 'CFO',       desc: 'Numbers' },
  { label: 'Risk',      desc: 'Failure modes' },
  { label: 'Chemistry', desc: 'Process fit' },
  { label: 'Logistics', desc: 'Supply chain' },
];

const VERDICTS = [
  { label: 'Proceed',     tone: 'good' as const, hint: 'sign the memo' },
  { label: 'Conditional', tone: 'warn' as const, hint: 'with caveats' },
  { label: 'Halt',        tone: 'stop' as const, hint: 'do not invest' },
];

export function TribunalDiagram() {
  const W = 760;
  const H = 360;

  const specBoxW = 132;
  const specBoxH = 60;
  const specY = 36;
  const specGap = (W - SPECIALISTS.length * specBoxW) / (SPECIALISTS.length + 1);

  const tribX = W / 2;
  const tribY = 188;
  const tribW = 180;
  const tribH = 64;

  const verdictBoxW = 158;
  const verdictBoxH = 62;
  const verdictY = H - verdictBoxH - 24;
  const verdictGap = (W - VERDICTS.length * verdictBoxW) / (VERDICTS.length + 1);

  return (
    <div className="overflow-x-auto">
      <svg
        viewBox={`0 0 ${W} ${H}`}
        role="img"
        aria-label="Four specialists feed the AI Tribunal which signs one of three verdicts"
        className="block w-full h-auto min-w-[520px]"
      >
        <defs>
          <marker id="trib-arrow" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse">
            <path d="M 0 0 L 10 5 L 0 10 z" fill="#A5D6A7" />
          </marker>
          <marker id="trib-arrow-dark" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse">
            <path d="M 0 0 L 10 5 L 0 10 z" fill="#388E3C" />
          </marker>
        </defs>

        {/* specialists row */}
        {SPECIALISTS.map((s, i) => {
          const x = specGap + i * (specBoxW + specGap);
          const cx = x + specBoxW / 2;
          const cy = specY + specBoxH;
          return (
            <g key={s.label}>
              <rect x={x + 1} y={specY + 3} rx={12} ry={12} width={specBoxW} height={specBoxH} fill="#000" opacity="0.04" />
              <rect
                x={x}
                y={specY}
                rx={12}
                ry={12}
                width={specBoxW}
                height={specBoxH}
                fill="#F5FAEC"
                stroke="#C8E6C9"
                strokeWidth={1}
              />
              <text
                x={cx}
                y={specY + 26}
                textAnchor="middle"
                fontFamily="var(--font-serif), 'Lora', Georgia, serif"
                fontSize={17}
                fontWeight={500}
                fill="#1B5E20"
              >
                {s.label}
              </text>
              <text
                x={cx}
                y={specY + 46}
                textAnchor="middle"
                fontFamily="var(--font-humanist), 'Plus CityK Sans', system-ui, sans-serif"
                fontSize={11.5}
                fill="#44403C"
              >
                {s.desc}
              </text>

              {/* connector to Tribunal */}
              <line
                x1={cx}
                y1={cy + 2}
                x2={tribX}
                y2={tribY - 4}
                stroke="#A5D6A7"
                strokeWidth={1.4}
                strokeDasharray="3 5"
                markerEnd="url(#trib-arrow)"
              />
            </g>
          );
        })}

        {/* Tribunal node */}
        <rect x={tribX - tribW / 2 + 1} y={tribY + 4} rx={16} ry={16} width={tribW} height={tribH} fill="#000" opacity="0.06" />
        <rect
          x={tribX - tribW / 2}
          y={tribY}
          rx={16}
          ry={16}
          width={tribW}
          height={tribH}
          fill="#4A7C2A"
          stroke="#388E3C"
          strokeWidth={1.5}
        />
        <text
          x={tribX}
          y={tribY + 28}
          textAnchor="middle"
          fontFamily="var(--font-serif), 'Lora', Georgia, serif"
          fontSize={20}
          fontWeight={500}
          fill="#FFFFFF"
        >
          AI Tribunal
        </text>
        <text
          x={tribX}
          y={tribY + 50}
          textAnchor="middle"
          fontFamily="var(--font-humanist), 'Plus CityK Sans', system-ui, sans-serif"
          fontSize={12}
          fill="#EAF5D8"
        >
          Records every dissent. Signs the verdict.
        </text>

        {/* Tribunal → verdicts */}
        {VERDICTS.map((v, i) => {
          const x = verdictGap + i * (verdictBoxW + verdictGap);
          const cx = x + verdictBoxW / 2;
          const cy = verdictY;
          // Color by tone
          const tone =
            v.tone === 'good' ? { fill: '#B8DD7E', stroke: '#76BC21', text: '#1B5E20' } :
            v.tone === 'warn' ? { fill: '#FEF3C7', stroke: '#F59E0B', text: '#7A4F00' } :
            { fill: '#FFE4E6', stroke: '#E11D48', text: '#9F1239' };
          return (
            <g key={v.label}>
              <line
                x1={tribX}
                y1={tribY + tribH + 2}
                x2={cx}
                y2={cy - 4}
                stroke="#388E3C"
                strokeWidth={1.6}
                markerEnd="url(#trib-arrow-dark)"
              />
              <rect x={x + 1} y={cy + 3} rx={12} ry={12} width={verdictBoxW} height={verdictBoxH} fill="#000" opacity="0.04" />
              <rect
                x={x}
                y={cy}
                rx={12}
                ry={12}
                width={verdictBoxW}
                height={verdictBoxH}
                fill={tone.fill}
                stroke={tone.stroke}
                strokeWidth={1.25}
              />
              <text
                x={cx}
                y={cy + 28}
                textAnchor="middle"
                fontFamily="var(--font-serif), 'Lora', Georgia, serif"
                fontSize={18}
                fontWeight={500}
                fill={tone.text}
              >
                {v.label}
              </text>
              <text
                x={cx}
                y={cy + 46}
                textAnchor="middle"
                fontFamily="var(--font-humanist), 'Plus CityK Sans', system-ui, sans-serif"
                fontSize={11.5}
                fill={tone.text}
                opacity={0.85}
              >
                {v.hint}
              </text>
            </g>
          );
        })}
      </svg>
    </div>
  );
}
