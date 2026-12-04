'use client';

import { useState } from 'react';
import { useDashboardStore } from '@/store/useDashboardStore';
import { MetricCard } from './MetricCard';
import { ROIWaterfallChart } from './ROIWaterfallChart';
import { CIScoreGauge } from './CIScoreGauge';
import { NPVCurveChart } from './NPVCurveChart';
import { Separator } from '@/components/ui/separator';
import type { MapPoint } from '@/types/dashboard';

function fmt(n: number, decimals = 1) {
  return n.toLocaleString('en-US', { maximumFractionDigits: decimals });
}

function DeltaChip({ pct }: { pct: number }) {
  const positive = pct >= 0;
  return (
    <span
      className={`ml-1 text-[10px] font-mono font-semibold px-1.5 py-0.5 rounded ${
        positive ? 'bg-emerald-100 text-emerald-700' : 'bg-rose-100 text-rose-700'
      }`}
    >
      {positive ? '↑' : '↓'}{Math.abs(pct).toFixed(1)}%
    </span>
  );
}

function SkeletonCard() {
  return (
    <div className="rounded-lg border border-slate-100 bg-slate-50 px-3 py-2.5 animate-pulse">
      <div className="h-2.5 bg-slate-200 rounded w-2/3 mb-2" />
      <div className="h-4 bg-slate-200 rounded w-1/2" />
    </div>
  );
}

function SelectedNodeDetail({ point }: { point: MapPoint }) {
  return (
    <>
      <Separator />
      <section>
        <h2 className="text-[10px] font-semibold text-slate-400 uppercase tracking-widest mb-3">
          Selected Site
        </h2>
        <p className="text-sm font-semibold text-slate-800 mb-2 leading-snug">{point.name}</p>
        <div className="grid grid-cols-2 gap-2">
          <MetricCard
            label="Type"
            value={point.facilityType === 'master_hub' ? 'Master Hub' :
                   point.facilityType === 'satellite' ? 'Satellite' :
                   point.category.charAt(0).toUpperCase() + point.category.slice(1)}
          />
          {point.postTaxRoiPct != null && (
            <MetricCard label="Post-Tax ROI" value={`${fmt(point.postTaxRoiPct)}%`} highlight />
          )}
          {point.capturedPomeTons != null && (
            <MetricCard label="POME Captured" value={`${fmt(point.capturedPomeTons, 0)}`} unit="tons/yr" />
          )}
          {point.predictedBiomethaneNm3y != null && (
            <MetricCard
              label="Biomethane"
              value={`${fmt(point.predictedBiomethaneNm3y / 1000, 0)}k`}
              unit="Nm³/yr"
            />
          )}
          {point.isInsideSez != null && (
            <MetricCard label="SEZ Status" value={point.isInsideSez ? 'Inside SEZ' : 'Outside SEZ'} />
          )}
          {point.isTdaAnchor && (
            <MetricCard label="Role" value="TDA Anchor" highlight />
          )}
        </div>
      </section>
    </>
  );
}

export function ExecutiveSidebar() {
  const payload          = useDashboardStore((s) => s.payload);
  const sidebarOpen      = useDashboardStore((s) => s.sidebarOpen);
  const toggleSidebar    = useDashboardStore((s) => s.toggleSidebar);
  const selectedNodeId   = useDashboardStore((s) => s.selectedNodeId);
  const activePhaseIdx   = useDashboardStore((s) => s.activePhaseIdx);
  const temporalPhases   = useDashboardStore((s) => s.payload?.temporalPhases ?? []);
  const variantFinancial = useDashboardStore((s) => s.variantFinancial);
  const variantActive    = useDashboardStore((s) => s.variantActive);
  const clearVariant     = useDashboardStore((s) => s.clearVariant);
  const loading          = useDashboardStore((s) => s.loading);

  const [activeTab, setActiveTab] = useState<'overview' | 'financials' | 'technical'>('overview');

  const selectedPoint = payload?.mapPoints.find((p) => p.nodeId === selectedNodeId) ?? null;

  const financial = (variantActive && variantFinancial) ? variantFinancial : payload?.financial;
  const baseline  = payload?.financial;

  function roiDeltaPct() {
    if (!variantActive || !variantFinancial || !baseline) return null;
    return ((variantFinancial.postTaxRoiPct - baseline.postTaxRoiPct) / Math.abs(baseline.postTaxRoiPct)) * 100;
  }
  function revenueDeltaPct() {
    if (!variantActive || !variantFinancial || !baseline) return null;
    return ((variantFinancial.projectedRevenueEur - baseline.projectedRevenueEur) / Math.abs(baseline.projectedRevenueEur)) * 100;
  }

  const SIDEBAR_W = 384;

  return (
    <>
      {/* Toggle tab */}
      <button
        onClick={toggleSidebar}
        style={{ right: sidebarOpen ? SIDEBAR_W : 0 }}
        className="absolute top-4 z-30 transition-[right] duration-300
          bg-white/80 backdrop-blur-xl border border-white/60 border-r-0
          rounded-l-xl px-2 py-3.5 shadow-md hover:bg-white"
        aria-label="Toggle sidebar"
      >
        <span className="text-slate-400 text-xs select-none">
          {sidebarOpen ? '›' : '‹'}
        </span>
      </button>

      {/* Panel */}
      <aside
        style={{ width: SIDEBAR_W, right: sidebarOpen ? 0 : -SIDEBAR_W }}
        className="absolute top-0 bottom-0 z-20 transition-[right] duration-300
          overflow-y-auto bg-white/80 backdrop-blur-xl
          border-l border-white/60 shadow-2xl"
      >
        {payload && financial && (
          <div className="p-5 space-y-5">

            {/* Header */}
            <div className="flex items-start justify-between">
              <div>
                <p className="text-xs font-semibold text-indigo-600 tracking-widest uppercase mb-0.5">
                  Geospatial Cockpit
                </p>
                <h1 className="text-sm font-bold text-slate-800">
                  {payload.meta.cityName}
                </h1>
                <p className="text-xs text-slate-400 mt-0.5 font-mono">
                  Run · {payload.meta.runRef}
                </p>
              </div>
            </div>

            {/* Tab bar */}
            <div className="flex rounded-xl border border-slate-100 bg-slate-50 p-0.5 gap-0.5">
              {(['overview', 'financials', 'technical'] as const).map((tab) => (
                <button key={tab} onClick={() => setActiveTab(tab)}
                  className={`flex-1 py-1.5 rounded-lg text-xs font-semibold transition-all capitalize
                    ${activeTab === tab
                      ? 'bg-white text-slate-800 shadow-sm border border-slate-100'
                      : 'text-slate-400 hover:text-slate-600'
                    }`}>
                  {tab}
                </button>
              ))}
            </div>

            {/* Scenario chip — always visible */}
            {variantActive && (
              <span className="inline-block text-[10px] font-semibold px-2 py-1 rounded-full bg-sky-100 text-sky-700 border border-sky-200">
                Scenario Active
              </span>
            )}

            {/* OVERVIEW tab */}
            {activeTab === 'overview' && (
              <>
                {temporalPhases.length > 0 && activePhaseIdx < temporalPhases.length - 1 && (
                  <div className="bg-amber-50 border border-amber-200 rounded-xl px-3 py-2.5">
                    <p className="text-xs font-semibold text-amber-800">
                      {temporalPhases[activePhaseIdx]?.phase} —{' '}
                      {temporalPhases[activePhaseIdx]?.cumulativeNodeIds.length} of{' '}
                      {temporalPhases[temporalPhases.length - 1]?.cumulativeNodeIds.length} facilities
                    </p>
                    <p className="text-xs text-amber-600 mt-0.5">
                      Financials reflect full build-out. Select final phase for complete picture.
                    </p>
                  </div>
                )}

                <Separator />

                <section>
                  <div className="flex items-center justify-between mb-3">
                    <h2 className="text-xs font-semibold text-slate-500 uppercase tracking-wider">
                      Market Pricing
                    </h2>
                    {payload.pricing.ragAssisted && (
                      <span className="text-xs text-emerald-600 font-medium flex items-center gap-1">
                        <span className="w-1.5 h-1.5 rounded-full bg-emerald-500 inline-block" />
                        RAG-verified
                      </span>
                    )}
                  </div>
                  {loading ? (
                    <div className="grid grid-cols-2 gap-2">
                      {Array.from({ length: 4 }).map((_, i) => <SkeletonCard key={i} />)}
                    </div>
                  ) : (
                    <div className="grid grid-cols-2 gap-2">
                      <MetricCard
                        label="Electricity"
                        value={`€${fmt(payload.pricing.electricityPriceEurMwh, 0)}`}
                        unit="EUR/MWh"
                      />
                      <MetricCard
                        label="CO₂ Price"
                        value={`€${fmt(payload.pricing.co2PriceEurTon, 0)}`}
                        unit="EUR/ton"
                      />
                      <MetricCard
                        label="Corporate Tax"
                        value={`${fmt(payload.pricing.corporateTaxRatePct, 0)}%`}
                      />
                      <MetricCard
                        label="POME Gate Fee"
                        value={payload.pricing.pomeGateFeeEurTon != null
                          ? `€${fmt(payload.pricing.pomeGateFeeEurTon)}`
                          : '—'}
                        unit={payload.pricing.pomeGateFeeEurTon != null ? 'EUR/ton' : undefined}
                        muted={payload.pricing.pomeGateFeeEurTon == null}
                      />
                    </div>
                  )}
                </section>

                <Separator />

                <section>
                  <h2 className="text-xs font-semibold text-slate-500 uppercase tracking-wider mb-3">
                    Feedstock &amp; Output
                  </h2>
                  {loading ? (
                    <div className="grid grid-cols-2 gap-2">
                      {Array.from({ length: 4 }).map((_, i) => <SkeletonCard key={i} />)}
                    </div>
                  ) : (
                    <div className="grid grid-cols-2 gap-2">
                      <MetricCard
                        label="Total Biomass"
                        value={`${fmt(financial.totalBiomassTons / 1000, 1)}k`}
                        unit="tons/yr"
                      />
                      <MetricCard
                        label="Biomethane"
                        value={`${fmt(financial.predictedBiomethaneNm3y / 1000, 0)}k`}
                        unit="Nm³/yr"
                      />
                      <MetricCard
                        label="Facilities"
                        value={`${payload.meta.totalFacilities}`}
                        unit="sites"
                      />
                      <MetricCard
                        label="TDA Void Radius"
                        value={`${fmt(payload.meta.topologicalVoidRadiusKm, 1)}`}
                        unit="km"
                      />
                    </div>
                  )}
                </section>
              </>
            )}

            {/* FINANCIALS tab */}
            {activeTab === 'financials' && (
              <>
                <section>
                  <h2 className="text-xs font-semibold text-slate-500 uppercase tracking-wider mb-3">
                    Financial Performance
                    {variantActive && (
                      <span className="ml-2 text-[10px] font-normal text-sky-600">(scenario)</span>
                    )}
                  </h2>
                  {loading ? (
                    <div className="grid grid-cols-2 gap-2 mb-4">
                      {Array.from({ length: 4 }).map((_, i) => <SkeletonCard key={i} />)}
                    </div>
                  ) : (
                    <div className="grid grid-cols-2 gap-2 mb-4">
                      <MetricCard
                        label="CAPEX"
                        value={`€${fmt(financial.projectedCapexEur / 1e6, 1)}M`}
                        unit="total"
                        highlight
                        variant="large"
                      />
                      <MetricCard
                        label="OPEX"
                        value={`€${fmt(financial.projectedOpexEur / 1e6, 1)}M`}
                        unit="per year"
                        variant="large"
                      />
                      <div className="relative">
                        <MetricCard
                          label="Revenue"
                          value={`€${fmt(financial.projectedRevenueEur / 1e6, 1)}M`}
                          unit="per year"
                          variant="large"
                        />
                        {revenueDeltaPct() !== null && (
                          <div className="absolute top-1 right-1">
                            <DeltaChip pct={revenueDeltaPct()!} />
                          </div>
                        )}
                      </div>
                      <div className="relative">
                        <MetricCard
                          label="Post-Tax ROI"
                          value={`${fmt(financial.postTaxRoiPct)}%`}
                          unit="P50 expected"
                          highlight
                          variant="large"
                        />
                        {roiDeltaPct() !== null && (
                          <div className="absolute top-1 right-1">
                            <DeltaChip pct={roiDeltaPct()!} />
                          </div>
                        )}
                      </div>
                    </div>
                  )}
                  <ROIWaterfallChart stochastic={financial.stochasticRoi} />
                </section>

                <Separator />

                <section>
                  <h2 className="text-xs font-semibold text-slate-500 uppercase tracking-wider mb-3">
                    Carbon Intensity
                  </h2>
                  <CIScoreGauge
                    ciScore={financial.estimatedCiScoreGco2eMj}
                    band={financial.ciMarketabilityBand}
                  />
                </section>

                {(financial.irrPct != null || financial.npvEur != null) && (
                  <>
                    <Separator />
                    <section>
                      <h2 className="text-xs font-semibold text-slate-500 uppercase tracking-wider mb-3">
                        IRR &amp; NPV · 20-yr DCF
                      </h2>
                      <div className="grid grid-cols-2 gap-2 mb-3">
                        <MetricCard
                          label="IRR"
                          value={financial.irrPct != null ? `${fmt(financial.irrPct, 1)}%` : '—'}
                          highlight
                        />
                        <MetricCard
                          label="NPV @ 8%"
                          value={financial.npvEur != null ? `€${fmt(financial.npvEur / 1e6, 1)}M` : '—'}
                        />
                        {financial.paybackYears != null && (
                          <MetricCard
                            label="Payback"
                            value={`${fmt(financial.paybackYears, 1)} yrs`}
                          />
                        )}
                      </div>
                      {financial.cashFlowSeries && (
                        <NPVCurveChart
                          cashFlowSeries={financial.cashFlowSeries}
                          npv={financial.npvEur}
                          irr={financial.irrPct}
                          paybackYears={financial.paybackYears}
                        />
                      )}
                    </section>
                  </>
                )}

                {payload.devex && (
                  <>
                    <Separator />
                    <section>
                      <h2 className="text-xs font-semibold text-slate-500 uppercase tracking-wider mb-3">
                        Pre-Construction (DEVEX)
                      </h2>
                      <div className="grid grid-cols-2 gap-2 mb-3">
                        <MetricCard
                          label="Total DEVEX"
                          value={`€${fmt(payload.devex.totalDevexEur / 1e6, 2)}M`}
                          unit="years 0–2"
                          highlight
                        />
                        <MetricCard
                          label="Internal Cost"
                          value={`€${fmt(payload.devex.internalCostEur / 1e3, 0)}K`}
                        />
                        <MetricCard
                          label="External Cost"
                          value={`€${fmt(payload.devex.externalCostEur / 1e3, 0)}K`}
                        />
                        <MetricCard
                          label="Line Items"
                          value={`${payload.devex.items.length}`}
                          unit="activities"
                        />
                      </div>
                      {payload.devex.items.length > 0 && (
                        <div className="space-y-1 mb-3">
                          {payload.devex.items.slice(0, 5).map((item, i) => (
                            <div key={i} className="flex justify-between text-xs text-slate-600">
                              <span className="truncate flex-1 pr-2">{item.activity}</span>
                              <span className="font-medium text-slate-700 shrink-0">
                                €{fmt(item.costEur / 1e3, 0)}K
                              </span>
                            </div>
                          ))}
                          {payload.devex.items.length > 5 && (
                            <p className="text-[10px] text-slate-400">
                              +{payload.devex.items.length - 5} more activities
                            </p>
                          )}
                        </div>
                      )}
                      <div className="bg-amber-50 border border-amber-200 rounded-lg px-3 py-2">
                        <p className="text-xs text-amber-700">
                          DEVEX precedes CAPEX — add to total investment horizon for IRR calculation.
                        </p>
                      </div>
                    </section>
                  </>
                )}

                {payload.gasUpgrading && (
                  <>
                    <Separator />
                    <section>
                      <h2 className="text-xs font-semibold text-slate-500 uppercase tracking-wider mb-3">
                        Gas Treatment (H₂S)
                      </h2>
                      <div className="grid grid-cols-2 gap-2 mb-3">
                        <MetricCard
                          label="H₂S Limit"
                          value={`< ${payload.gasUpgrading.h2sThresholdPpm} ppm`}
                          unit="Gas CountryA spec"
                          highlight
                        />
                        <MetricCard
                          label="Upgrading CAPEX"
                          value={payload.gasUpgrading.upgradingCapexEur != null
                            ? `€${fmt(payload.gasUpgrading.upgradingCapexEur / 1e6, 2)}M`
                            : '—'}
                          muted={payload.gasUpgrading.upgradingCapexEur == null}
                        />
                        <MetricCard
                          label="Upgrading OPEX"
                          value={payload.gasUpgrading.upgradingOpexEurYearly != null
                            ? `€${fmt(payload.gasUpgrading.upgradingOpexEurYearly / 1e3, 0)}K`
                            : '—'}
                          unit={payload.gasUpgrading.upgradingOpexEurYearly != null ? 'per year' : undefined}
                          muted={payload.gasUpgrading.upgradingOpexEurYearly == null}
                        />
                        {payload.gasUpgrading.thiopaqEur != null && (
                          <MetricCard
                            label="Thiopaq Unit"
                            value={`€${fmt(payload.gasUpgrading.thiopaqEur / 1e3, 0)}K`}
                          />
                        )}
                      </div>
                      <div className="bg-amber-50 border border-amber-200 rounded-lg px-3 py-2">
                        <p className="text-xs text-amber-700">{payload.gasUpgrading.techNote}</p>
                      </div>
                      {payload.gasUpgrading.upgradingCapexEur != null && (
                        <div className="mt-2 bg-slate-50 border border-slate-200 rounded-lg px-3 py-2">
                          <p className="text-xs text-slate-600">
                            Upgrading costs may be included in total CAPEX. Verify line-item allocation before finalising investment model.
                          </p>
                        </div>
                      )}
                    </section>
                  </>
                )}
              </>
            )}

            {/* TECHNICAL tab */}
            {activeTab === 'technical' && (
              selectedPoint
                ? <SelectedNodeDetail point={selectedPoint} />
                : (
                  <div className="flex flex-col items-center justify-center py-8 text-center">
                    <p className="text-xs text-slate-400">
                      Select a node on the map to inspect site details.
                    </p>
                  </div>
                )
            )}

            {/* Footer — always visible */}
            <div className="pt-2 border-t border-slate-100 flex items-center justify-between">
              <span className="text-xs text-slate-300 font-mono">Biomethane Planner OS · v7</span>
              {variantActive && (
                <button
                  onClick={clearVariant}
                  className="text-xs text-sky-500 hover:text-sky-700 underline"
                >
                  Reset to baseline
                </button>
              )}
            </div>
          </div>
        )}
      </aside>
    </>
  );
}
