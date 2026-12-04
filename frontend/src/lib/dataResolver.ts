import path from 'path';
import fs from 'fs/promises';

const DATA_ROOT =
  process.env.DATA_ROOT ??
  path.resolve(process.cwd(), '..', 'data');

export interface RunPaths {
  runRef: string;
  cityName: string;
  citySlug: string;
  runDir: string;
  poiRegistry: string;
  businessContext: string;
  masterPlan: string;
  businessCaseProjection: string;
  sensitivityPareto: string;
  topologicalInsights: string;
  runManifest: string;
  runStatus: string;
  artifactManifest: string;
  agentReports: string;
  investmentVerdict: string;
  debateTranscript: string;
  finalMemo: string;
  mapsCandidateRegistry: string;
  // Static client-input paths (not run-specific)
  devexExcelPath: string;
  upgradingCsvPath: string;
}

export async function resolveRunPaths(citySlug: string, runRef?: string): Promise<RunPaths> {
  const manifestPath = path.join(DATA_ROOT, 'scenarios', citySlug, 'city_manifest.json');
  const manifest = JSON.parse(await fs.readFile(manifestPath, 'utf-8'));
  const resolvedRunRef: string = runRef ?? manifest.latest_successful_run_ref ?? manifest.active_run_ref;
  const runDir = path.join(DATA_ROOT, 'scenarios', citySlug, 'runs', resolvedRunRef);

  return {
    runRef: resolvedRunRef,
    cityName: manifest.city_name as string,
    citySlug: manifest.city_slug as string,
    runDir,
    poiRegistry:            path.join(runDir, '02_interim', 'poi_registry.json'),
    businessContext:        path.join(runDir, '02_interim', 'business_context_registry.json'),
    masterPlan:             path.join(runDir, '03_processed', 'site_selection_master_plan.json'),
    businessCaseProjection: path.join(runDir, '03_processed', 'business_case_projection.json'),
    sensitivityPareto:      path.join(runDir, '03_processed', 'sensitivity_pareto.json'),
    topologicalInsights:    path.join(runDir, '03_processed', 'topological_insights.json'),
    runManifest:            path.join(runDir, 'manifests', 'run_manifest.json'),
    runStatus:              path.join(runDir, 'manifests', 'run_status.json'),
    artifactManifest:       path.join(runDir, 'manifests', 'artifact_manifest.json'),
    agentReports:           path.join(runDir, '04_agentic', 'agent_reports.json'),
    investmentVerdict:      path.join(runDir, '04_agentic', 'investment_verdict.json'),
    debateTranscript:       path.join(runDir, '04_agentic', 'debate_transcript.json'),
    finalMemo:              path.join(runDir, '04_agentic', 'final_investment_memo.md'),
    mapsCandidateRegistry:  path.join(runDir, '04_agentic', 'maps_candidate_registry.json'),
    devexExcelPath: path.join(
      DATA_ROOT, '00_client_inputs', 'financials',
      'Development activities, deliverables and DEVEX biomethane project CountryC rev1.xlsx',
    ),
    upgradingCsvPath: path.join(
      DATA_ROOT, '00_client_inputs', 'financials',
      '0b. Upgrading BC001 rev4 Businesscase CountryC_JBu_JT_CAPEX_OPEX.csv',
    ),
  };
}

export async function readJson<T>(filePath: string): Promise<T | null> {
  try {
    const raw = await fs.readFile(filePath, 'utf-8');
    return JSON.parse(raw) as T;
  } catch {
    return null;
  }
}

export async function readText(filePath: string): Promise<string | null> {
  try {
    return await fs.readFile(filePath, 'utf-8');
  } catch {
    return null;
  }
}
