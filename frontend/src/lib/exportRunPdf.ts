import type { SiteDashboardResponse } from '@/lib/siteDashboardAdapter';

function fmt(value: number | null | undefined, prefix = '', suffix = ''): string {
  if (value == null || !Number.isFinite(value)) return '—';
  return `${prefix}${value.toLocaleString('en-US', { maximumFractionDigits: 1 })}${suffix}`;
}

export async function exportRunJson(dashboard: SiteDashboardResponse, runRef: string): Promise<void> {
  const blob = new Blob([JSON.stringify(dashboard, null, 2)], { type: 'application/json' });
  const url = URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = url;
  a.download = `wtb-run-${runRef}.json`;
  a.click();
  URL.revokeObjectURL(url);
}

export async function exportRunPdf(dashboard: SiteDashboardResponse, runRef: string): Promise<void> {
  const [{ jsPDF }, html2canvas] = await Promise.all([
    import('jspdf'),
    import('html2canvas').then((m) => m.default),
  ]);

  const doc = new jsPDF({ orientation: 'portrait', unit: 'mm', format: 'a4' });
  const W = 210;
  const MARGIN = 16;
  let y = MARGIN;

  const line = (text: string, size = 10, bold = false, color: [number, number, number] = [30, 30, 30]) => {
    doc.setFontSize(size);
    doc.setFont('helvetica', bold ? 'bold' : 'normal');
    doc.setTextColor(...color);
    doc.text(text, MARGIN, y);
    y += size * 0.45 + 2;
  };

  const rule = (r = 0, g = 0, b = 0) => {
    doc.setDrawColor(r, g, b);
    doc.setLineWidth(0.3);
    doc.line(MARGIN, y, W - MARGIN, y);
    y += 4;
  };

  // Header
  line('Biomethane Planner', 18, true, [15, 118, 110]);
  line(`Run Report — ${runRef}`, 11, false, [100, 116, 139]);
  line(`Generated ${new Date().toLocaleString('en-GB', { dateStyle: 'medium', timeStyle: 'short' })}`, 8, false, [148, 163, 184]);
  y += 3;
  rule(203, 213, 225);

  // Site
  const site = dashboard.site;
  if (site) {
    line('Site', 12, true, [15, 23, 42]);
    line(`Location  ${site.label ?? '—'}  ·  ${site.lat}, ${site.lon}`, 10);
    line(`Radius  ${fmt(site.searchRadiusKm)} km`, 10);
    y += 2;
  }

  // KPIs
  const biz = dashboard.businessCase?.summary as Record<string, unknown> | undefined;
  if (biz) {
    rule(203, 213, 225);
    line('Financial KPIs', 12, true, [15, 23, 42]);
    const s = (v: unknown): string => (typeof v === 'string' ? v : typeof v === 'number' ? String(v) : '—');
    const n = (v: unknown): number | null => (typeof v === 'number' ? v : null);
    const kpis: [string, string][] = [
      ['NPV', s(biz.npv_eur_fmt) !== '—' ? s(biz.npv_eur_fmt) : fmt(n(biz.npv_eur), '€')],
      ['IRR', s(biz.irr_pct_fmt) !== '—' ? s(biz.irr_pct_fmt) : (n(biz.irr_pct) != null ? `${(n(biz.irr_pct) as number).toFixed(1)}%` : '—')],
      ['Payback', s(biz.payback_years_fmt) !== '—' ? s(biz.payback_years_fmt) : fmt(n(biz.payback_years), '', ' yr')],
      ['CAPEX', s(biz.capex_eur_fmt) !== '—' ? s(biz.capex_eur_fmt) : fmt(n(biz.capex_eur), '€')],
    ];
    kpis.forEach(([label, value]) => {
      line(`${label.padEnd(12)}${value}`, 10);
    });
    y += 2;
  }

  // Tribunal
  const tribunal = dashboard.tribunal;
  if (tribunal?.recommendation || tribunal?.memo) {
    rule(203, 213, 225);
    line('AI Tribunal', 12, true, [15, 23, 42]);
    if (tribunal.recommendation) {
      const color: [number, number, number] = tribunal.recommendation === 'PROCEED'
        ? [5, 150, 105] : tribunal.recommendation === 'HALT' ? [220, 38, 38] : [217, 119, 6];
      line(`Verdict  ${tribunal.recommendation}`, 11, true, color);
    }
    if (tribunal.consensusReached != null) {
      line(`Consensus  ${tribunal.consensusReached ? 'Reached' : 'Not reached'}`, 10);
    }
    if (tribunal.memo) {
      y += 1;
      const memoLines = doc.splitTextToSize(tribunal.memo.slice(0, 800), W - MARGIN * 2) as string[];
      doc.setFontSize(9);
      doc.setFont('helvetica', 'normal');
      doc.setTextColor(71, 85, 105);
      memoLines.forEach((l: string) => {
        if (y > 270) { doc.addPage(); y = MARGIN; }
        doc.text(l, MARGIN, y);
        y += 4.5;
      });
    }
    y += 2;
  }

  // Candidates
  const candidates = dashboard.discovery?.candidates ?? [];
  const approved = candidates.filter((c) => c.approval_state === 'approved');
  rule(203, 213, 225);
  line('Candidates', 12, true, [15, 23, 42]);
  line(`Total discovered  ${candidates.length}   ·   Approved  ${approved.length}   ·   Pending  ${candidates.filter((c) => c.approval_state === 'pending_review').length}`, 10);
  y += 2;

  // Narrative
  const narrative = (dashboard as unknown as Record<string, unknown>).narrative as string | undefined;
  if (narrative) {
    if (y > 220) { doc.addPage(); y = MARGIN; }
    rule(203, 213, 225);
    line('Executive Summary', 12, true, [15, 23, 42]);
    const narLines = doc.splitTextToSize(narrative.slice(0, 1200), W - MARGIN * 2) as string[];
    doc.setFontSize(9);
    doc.setFont('helvetica', 'normal');
    doc.setTextColor(71, 85, 105);
    narLines.forEach((l: string) => {
      if (y > 270) { doc.addPage(); y = MARGIN; }
      doc.text(l, MARGIN, y);
      y += 4.5;
    });
  }

  // Footer
  const pageCount = doc.getNumberOfPages();
  for (let i = 1; i <= pageCount; i++) {
    doc.setPage(i);
    doc.setFontSize(7);
    doc.setTextColor(148, 163, 184);
    doc.text(`Biomethane Planner · Confidential · Page ${i} of ${pageCount}`, MARGIN, 292);
  }

  doc.save(`wtb-run-${runRef}.pdf`);
  void html2canvas; // imported but only needed for screenshot variant
}
