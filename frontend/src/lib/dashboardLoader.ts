import {
  transformPois,
  transformFacilities,
  synthesizeArcs,
  transformFinancial,
  transformPricing,
  transformCognitive,
  transformMeta,
  transformTemporalRoadmap,
  transformRunStages,
  transformProvenance,
  transformSiteScout,
  transformCandidateRegistry,
  transformTribunalSummary,
  transformAnchoredSummary,
} from '@/lib/transformers';
import { parseDevexExcel } from '@/lib/devexParser';
import { parseUpgradingCsv } from '@/lib/upgradingParser';
import { fetchFastApiJson } from '@/lib/server/fastapi';
import { createEmptyDashboardPayload } from '@/lib/dashboardEmpty';
import type { RunPaths } from '@/lib/dataResolver';
import type { DashboardPayload } from '@/types/dashboard';
import type { LlmStatusPayload } from '@/lib/server/llmStatus';

interface DashboardSourceBundle {
  status?: string;
  message?: string;
  run_ref: string | null;
  city_name: string;
  city_slug: string;
  paths: RunPaths;
  poi_registry: unknown;
  business_context: unknown;
  master_plan: unknown;
  business_case_projection: unknown;
  sensitivity_pareto: unknown;
  topological_insights: unknown;
  run_manifest: unknown;
  run_status: unknown;
  artifact_manifest: unknown;
  agent_reports: unknown;
  investment_verdict: unknown;
  debate_transcript: unknown;
  maps_candidate_registry: unknown;
  final_memo: string | null;
  llm_status: LlmStatusPayload;
  devex_excel_base64: string | null;
  upgrading_csv_text: string | null;
}

export async function loadDashboardPayload(runRef?: string): Promise<DashboardPayload | null> {
  try {
    const query = runRef ? `?runRef=${encodeURIComponent(runRef)}` : '';
    const bundle = await fetchFastApiJson<DashboardSourceBundle>(`/api/v1/dashboard${query}`);

    if (bundle.status === 'empty') {
      return createEmptyDashboardPayload();
    }

    const poiRaw = bundle.poi_registry;
    const bcrRaw = bundle.business_context;
    const masterPlanRaw = bundle.master_plan;
    const bcpRaw = bundle.business_case_projection;
    const paretoRaw = bundle.sensitivity_pareto;
    const topoRaw = bundle.topological_insights;
    const runManifestRaw = bundle.run_manifest;
    const runStatusRaw = bundle.run_status;
    const agentRaw = bundle.agent_reports;
    const verdictRaw = bundle.investment_verdict;
    const transcriptRaw = bundle.debate_transcript;
    const candidateRegistryRaw = bundle.maps_candidate_registry;
    const finalMemo = bundle.final_memo;
    const llmStatus = bundle.llm_status;
    const paths = bundle.paths;

    if (!masterPlanRaw || !poiRaw || !bcpRaw) return createEmptyDashboardPayload();

    const feedstockPoints = transformPois(poiRaw);
    const facilityPoints = transformFacilities(masterPlanRaw);
    const allMapPoints = [...feedstockPoints, ...facilityPoints];

    const financial = transformFinancial(masterPlanRaw, bcpRaw, paretoRaw);
    const mapArcs = synthesizeArcs(feedstockPoints, facilityPoints, financial.totalBiomassTons);
    const pricing = transformPricing(bcrRaw, masterPlanRaw);
    const cognitive = transformCognitive(agentRaw, verdictRaw, transcriptRaw);
    const meta = transformMeta(bundle.city_name, bundle.city_slug, bundle.run_ref || 'none', masterPlanRaw, topoRaw);
    const temporalPhases = transformTemporalRoadmap(masterPlanRaw);
    const candidateRegistry = transformCandidateRegistry(candidateRegistryRaw);
    const siteScout = transformSiteScout(poiRaw, candidateRegistry, llmStatus);
    const tribunalSummary = transformTribunalSummary(agentRaw, verdictRaw, finalMemo);
    const provenance = transformProvenance(
      masterPlanRaw,
      runManifestRaw,
      runStatusRaw,
      poiRaw,
      candidateRegistry,
      llmStatus,
      paths,
    );
    const runStages = transformRunStages(runStatusRaw, siteScout, tribunalSummary, provenance);
    const anchoredSummary = transformAnchoredSummary(meta, financial, siteScout, tribunalSummary, provenance);

    const devex = (() => {
      try {
        if (!bundle.devex_excel_base64) return null;
        return parseDevexExcel(Buffer.from(bundle.devex_excel_base64, 'base64'));
      } catch {
        return null;
      }
    })();

    const gasUpgrading = (() => {
      try {
        if (!bundle.upgrading_csv_text) {
          return {
            upgradingCapexEur: null,
            upgradingOpexEurYearly: null,
            gasUpgradingEquipmentEur: null,
            thiopaqEur: null,
            h2sThresholdPpm: 4,
            techNote: 'Membrane / Amine scrubbing required — POME-heavy blends produce higher H2S',
          };
        }
        return parseUpgradingCsv(bundle.upgrading_csv_text);
      } catch {
        return {
          upgradingCapexEur: null,
          upgradingOpexEurYearly: null,
          gasUpgradingEquipmentEur: null,
          thiopaqEur: null,
          h2sThresholdPpm: 4,
          techNote: 'Membrane / Amine scrubbing required — POME-heavy blends produce higher H2S',
        };
      }
    })();

    return {
      meta,
      mapPoints: allMapPoints,
      mapArcs,
      pricing,
      financial,
      cognitive,
      temporalPhases,
      devex,
      gasUpgrading,
      runStages,
      provenance,
      anchoredSummary,
      siteScout,
      tribunalSummary,
      candidateRegistry,
      generatedAt: new Date().toISOString(),
    };
  } catch (e) {
    console.error('[loadDashboardPayload]', e);
    return null;
  }
}
