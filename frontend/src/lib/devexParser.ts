import * as XLSX from 'xlsx';
import type { DevexSchedule, DevexLineItem } from '@/types/dashboard';

export function parseDevexExcel(buffer: Buffer): DevexSchedule | null {
  try {
    const workbook = XLSX.read(buffer, { type: 'buffer' });

    let totalDevexEur = 0;
    let internalCostEur = 0;
    let externalCostEur = 0;
    const items: DevexLineItem[] = [];

    // — Sheet 1: "Development expense overview" — totals (rows 4-6 in plan)
    const overviewSheet = workbook.Sheets['Development expense overview'];
    if (overviewSheet) {
      const rows = XLSX.utils.sheet_to_json<unknown[]>(overviewSheet, { header: 1 }) as unknown[][];
      for (const row of rows) {
        if (!Array.isArray(row)) continue;
        const label = String(row[1] ?? '').trim().toLowerCase();
        const val = Number(row[2]);
        if (!isFinite(val) || val <= 0) continue;
        if (label === 'internal') internalCostEur = val;
        else if (label === 'external') externalCostEur = val;
        else if (label === 'total') totalDevexEur = val;
      }
    }

    // — Sheet 2: "Staircase charts" — line items (col[2]=activity, col[3]=cost)
    const staircaseSheet = workbook.Sheets['Staircase charts'];
    if (staircaseSheet) {
      const rows = XLSX.utils.sheet_to_json<unknown[]>(staircaseSheet, { header: 1 }) as unknown[][];
      for (const row of rows) {
        if (!Array.isArray(row)) continue;
        const activity = String(row[2] ?? '').trim();
        const cost = Number(row[3]);
        if (activity && isFinite(cost) && cost > 0) {
          items.push({ activity, costEur: cost });
        }
      }
    }

    // Fallback: if overview sheet didn't yield totals, derive from items
    if (totalDevexEur === 0 && items.length > 0) {
      totalDevexEur = items.reduce((s, i) => s + i.costEur, 0);
    }

    if (totalDevexEur === 0 && internalCostEur === 0 && items.length === 0) return null;

    return {
      totalDevexEur,
      internalCostEur,
      externalCostEur,
      items,
      source: 'xlsx',
    };
  } catch {
    return null;
  }
}
