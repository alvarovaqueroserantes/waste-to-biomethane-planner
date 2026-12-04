/**
 * TD-007 — unit coverage for `transformFinancial`.
 *
 * The financial projection drives the CFO Agent, the DCF panel, the
 * sensitivity Pareto, and the verdict badge. If this transformer
 * silently produces zeros (the historical bug class), the entire
 * dashboard misleads the analyst. These tests pin the contract for
 * the fields the UI reads.
 */
import { describe, it, expect } from 'vitest';
import { transformFinancial } from '@/lib/transformers';

describe('transformFinancial', () => {
  it('extracts the base CAPEX / OPEX / revenue / ROI fields from the master plan', () => {
    const masterPlan = {
      financial_projection: {
        total_biomass_tons: 12000,
        projected_capex_eur: 35_800_000,
        projected_opex_eur: 4_500_000,
        projected_revenue_eur: 8_500_000,
        post_tax_roi_pct: 35.5,
        post_tax_profit_eur: 1_200_000,
        estimated_ci_score_gco2e_mj: -25.23,
        ci_marketability_band: 'low_carbon',
      },
    };
    const bcp = { thermo_projection: { predicted_biomethane_nm3_y: 14_500_000 } };
    const out = transformFinancial(masterPlan, bcp, null);

    expect(out.totalBiomassTons).toBe(12000);
    expect(out.projectedCapexEur).toBe(35_800_000);
    expect(out.projectedOpexEur).toBe(4_500_000);
    expect(out.projectedRevenueEur).toBe(8_500_000);
    expect(out.postTaxRoiPct).toBe(35.5);
    expect(out.estimatedCiScoreGco2eMj).toBe(-25.23);
    expect(out.predictedBiomethaneNm3y).toBe(14_500_000);
    expect(out.ciMarketabilityBand).toBe('low_carbon');
  });

  it('normalizes the marketability band to the documented union', () => {
    const fin = transformFinancial(
      { financial_projection: { ci_marketability_band: 'premium_low_carbon' } },
      {},
      null,
    );
    expect(fin.ciMarketabilityBand).toBe('premium');
  });

  it('falls back to standard band when the producer omits it', () => {
    const fin = transformFinancial({ financial_projection: {} }, {}, null);
    expect(fin.ciMarketabilityBand).toBe('standard');
  });

  it('reads stochastic ROI from the pareto frontier when available', () => {
    const pareto = {
      post_tax_roi_pct: {
        P10_pessimistic: 22.0,
        P50_expected: 35.5,
        P90_optimistic: 48.0,
      },
    };
    const fin = transformFinancial(
      { financial_projection: { post_tax_roi_pct: 35.5 } },
      {},
      pareto,
    );
    expect(fin.stochasticRoi.P10).toBe(22.0);
    expect(fin.stochasticRoi.P50).toBe(35.5);
    expect(fin.stochasticRoi.P90).toBe(48.0);
  });

  it('falls back to legacy stochastic_metrics when the pareto block is absent', () => {
    const fin = transformFinancial(
      {
        financial_projection: {
          post_tax_roi_pct: 35.5,
          stochastic_metrics: {
            post_tax_roi_P10: 18.0,
            post_tax_roi_P50: 32.0,
            post_tax_roi_P90: 44.0,
          },
        },
      },
      {},
      null,
    );
    expect(fin.stochasticRoi.P10).toBe(18.0);
    expect(fin.stochasticRoi.P50).toBe(32.0);
    expect(fin.stochasticRoi.P90).toBe(44.0);
  });

  it('produces a zero stochastic band when no source supplies it', () => {
    const fin = transformFinancial({ financial_projection: {} }, {}, null);
    expect(fin.stochasticRoi).toEqual({ P10: 0, P50: 0, P90: 0 });
    expect(fin.stochasticCapex).toEqual({ P10: 0, P50: 0, P90: 0 });
  });

  it('attaches DCF fields when the business case projection includes the block', () => {
    const fin = transformFinancial(
      { financial_projection: {} },
      {
        dcf_analysis: {
          irr_pct: 18.5,
          npv_eur: 12_500_000,
          payback_years: 6.4,
          stochastic_irr: { P10: 12, P50: 18.5, P90: 26 },
          stochastic_npv: { P10: 8e6, P50: 12.5e6, P90: 18e6 },
          cash_flow_series: [
            {
              year: 1,
              label: 'Year 1',
              phase: 'DEVEX',
              net_cf: -5_000_000,
              discounted_cf: -4_800_000,
              cumulative_pv: -4_800_000,
            },
          ],
        },
      },
      null,
    );
    expect(fin.irrPct).toBe(18.5);
    expect(fin.npvEur).toBe(12_500_000);
    expect(fin.paybackYears).toBe(6.4);
    expect(fin.stochasticIrr).toEqual({ P10: 12, P50: 18.5, P90: 26 });
    expect(fin.cashFlowSeries).toHaveLength(1);
    expect(fin.cashFlowSeries?.[0]).toMatchObject({
      year: 1,
      phase: 'DEVEX',
      netCf: -5_000_000,
    });
  });

  it('omits DCF fields when the projection lacks the dcf_analysis block', () => {
    const fin = transformFinancial({ financial_projection: {} }, {}, null);
    expect(fin.irrPct).toBeUndefined();
    expect(fin.npvEur).toBeUndefined();
    expect(fin.paybackYears).toBeUndefined();
    expect(fin.stochasticIrr).toBeUndefined();
    expect(fin.cashFlowSeries).toBeUndefined();
  });

  it('does not crash on a completely empty bundle', () => {
    const fin = transformFinancial({}, {}, null);
    expect(fin.totalBiomassTons).toBe(0);
    expect(fin.projectedCapexEur).toBe(0);
    expect(fin.postTaxRoiPct).toBe(0);
  });
});
