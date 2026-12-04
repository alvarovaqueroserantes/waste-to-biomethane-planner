import type { FinancialProjection, PricingContext } from '@/types/dashboard';

export interface RecalcParams {
  electricityPriceEurMwh?: number;
  co2PriceEurTon?: number;
  heatPriceEurMwh?: number;
  corporateTaxRatePct?: number;
  pomeGateFeeEurTon?: number;
}

export function recalculateFinancials(
  original: FinancialProjection,
  pricing: PricingContext,
  params: RecalcParams,
): FinancialProjection {
  const elec = params.electricityPriceEurMwh ?? pricing.electricityPriceEurMwh;
  const co2  = params.co2PriceEurTon         ?? pricing.co2PriceEurTon;
  const heat = params.heatPriceEurMwh         ?? pricing.heatPriceEurMwh;
  const tax  = params.corporateTaxRatePct     ?? pricing.corporateTaxRatePct;
  const pomeGate = params.pomeGateFeeEurTon   ?? (pricing.pomeGateFeeEurTon ?? 0);

  const elecFactor = elec  / pricing.electricityPriceEurMwh;
  const co2Factor  = co2   / (pricing.co2PriceEurTon || 1);
  const heatFactor = heat  / (pricing.heatPriceEurMwh || 1);

  // Revenue: biomethane energy sales dominate (85%), carbon credits (10%), heat (5%)
  const newRevenue =
    original.projectedRevenueEur * (0.85 * elecFactor + 0.10 * co2Factor + 0.05 * heatFactor) +
    (pomeGate - (pricing.pomeGateFeeEurTon ?? 0)) * original.totalBiomassTons * 0.70;

  // OPEX: upgrading electricity ~22% of total OPEX scales with electricity price, rest fixed
  const newOpex =
    original.projectedOpexEur * ((1 - 0.22) + 0.22 * elecFactor);

  const grossProfit   = newRevenue - newOpex;
  const postTaxProfit = grossProfit * (1 - tax / 100);
  const newRoi        = (postTaxProfit / original.projectedCapexEur) * 100;

  // Preserve stochastic spread relative to P50
  const origSpreadLow  = original.stochasticRoi.P50 - original.stochasticRoi.P10;
  const origSpreadHigh = original.stochasticRoi.P90 - original.stochasticRoi.P50;

  return {
    ...original,
    projectedRevenueEur: newRevenue,
    projectedOpexEur:    newOpex,
    postTaxProfitEur:    postTaxProfit,
    postTaxRoiPct:       newRoi,
    stochasticRoi: {
      P10: newRoi - origSpreadLow,
      P50: newRoi,
      P90: newRoi + origSpreadHigh,
    },
    stochasticCapex: original.stochasticCapex,
  };
}
