import type { GasUpgradingContext } from '@/types/dashboard';

// Regex to strip currency symbols, spaces, and thousand separators from numeric strings
const toNumber = (s: string): number | null => {
  const cleaned = s.replace(/[€$£\s,]/g, '').trim();
  const n = parseFloat(cleaned);
  return isFinite(n) ? n : null;
};

// Quote-aware CSV row splitter
function splitCsvRow(line: string): string[] {
  const fields: string[] = [];
  let cur = '';
  let inQuote = false;
  for (let i = 0; i < line.length; i++) {
    const ch = line[i];
    if (ch === '"') { inQuote = !inQuote; continue; }
    if (ch === ',' && !inQuote) { fields.push(cur.trim()); cur = ''; continue; }
    cur += ch;
  }
  fields.push(cur.trim());
  return fields;
}

export function parseUpgradingCsv(csv: string): GasUpgradingContext {
  const lines = csv.split(/\r?\n/).filter(l => l.trim());

  let upgradingCapexEur: number | null = null;
  let upgradingOpexEurYearly: number | null = null;
  let gasUpgradingEquipmentEur: number | null = null;
  let thiopaqEur: number | null = null;

  for (const line of lines) {
    const cols = splitCsvRow(line);
    const label = (cols[0] ?? '').toLowerCase();
    const rawVal = cols[1] ?? cols[2] ?? '';
    const val = toNumber(rawVal);

    if (label.includes('gas upgrading') && !label.includes('total')) {
      gasUpgradingEquipmentEur = val;
    } else if (label.includes('thiopaq')) {
      thiopaqEur = val;
    } else if (label.includes('total capex') || label.includes('total_capex')) {
      upgradingCapexEur = val;
    } else if (label.includes('total opex') || label.includes('total_opex')) {
      upgradingOpexEurYearly = val;
    }
  }

  return {
    upgradingCapexEur,
    upgradingOpexEurYearly,
    gasUpgradingEquipmentEur,
    thiopaqEur,
    h2sThresholdPpm: 4, // Gas CountryA spec — hardcoded regulatory limit
    techNote: 'Membrane / Amine scrubbing required — POME-heavy blends produce higher H₂S',
  };
}
