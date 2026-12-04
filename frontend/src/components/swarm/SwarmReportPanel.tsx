'use client';

/**
 * /swarm → "Report" tab.
 *
 * A region-selectable, exportable table of every candidate in the cross-run KG.
 * Reuses the shipped `useSwarmCandidates` hook (Neo4j-backed GeoJSON) + the
 * `ui-v2/DataTable` primitive, and exports the current view to CSV via
 * `lib/exportCsv`. Filters cascade Country → Region → Feedstock; the export
 * scopes to the selected rows when any are checked, else the filtered view.
 */
import { type Key, useMemo, useState } from 'react';
import { Download, FileText, RefreshCcw } from 'lucide-react';
import { Button } from '@/components/ui-v2/Button';
import { Card } from '@/components/ui-v2/Card';
import { DataTable, type DataTableColumn } from '@/components/ui-v2/DataTable';
import { EmptyState } from '@/components/ui-v2/EmptyState';
import { IconButton } from '@/components/ui-v2/IconButton';
import { useSwarmCandidates } from '@/hooks/useSwarmCandidates';
import { type SwarmCandidateProperties, swarmGoogleMapsUrl } from '@/lib/api/swarm';
import { downloadCsv, type CsvColumn } from '@/lib/exportCsv';

type Row = SwarmCandidateProperties;

// Local feedstock palette (kept off the map module to avoid bundling maplibre).
const FEEDSTOCK_COLOR: Record<string, string> = {
  pome: '#76BC21',
  poultry: '#F59E0B',
  food_waste: '#5B6CFF',
  other_waste: '#E11D48',
};
const FEEDSTOCK_FALLBACK = '#78716C';

const ALL = '__all__';

function fmtNum(v: number | null, suffix = ''): string {
  if (v == null || !Number.isFinite(v)) return '—';
  return `${Math.round(v).toLocaleString('en-US')}${suffix}`;
}
function fmtPct(v: number | null): string {
  return v == null || !Number.isFinite(v) ? '—' : `${Math.round(v * 100)}%`;
}
function fmtCoords(p: Row): string {
  return p.latitude != null && p.longitude != null
    ? `${p.latitude.toFixed(5)}, ${p.longitude.toFixed(5)}`
    : '';
}

function uniqueSorted(values: (string | null)[]): string[] {
  return Array.from(new Set(values.filter((v): v is string => !!v))).sort((a, b) =>
    a.localeCompare(b),
  );
}

const CSV_COLUMNS: CsvColumn<Row>[] = [
  { header: 'Name', value: (r) => r.name },
  { header: 'Feedstock', value: (r) => r.feedstock },
  { header: 'Country', value: (r) => r.countryIso2 },
  { header: 'Region', value: (r) => r.region },
  { header: 'Locality', value: (r) => r.locality },
  { header: 'Address', value: (r) => r.formattedAddress },
  { header: 'Latitude', value: (r) => r.latitude },
  { header: 'Longitude', value: (r) => r.longitude },
  { header: 'Capacity (t/month)', value: (r) => r.estimatedTPerMonth },
  { header: 'Tonnage citation', value: (r) => r.tonnageCitation },
  { header: 'Relevance', value: (r) => r.wasteRelevanceScore },
  { header: 'Confidence', value: (r) => r.confidenceScore },
  { header: 'Industry', value: (r) => r.industryLabel },
  { header: 'Website', value: (r) => r.website },
  { header: 'Phone', value: (r) => r.phone },
  { header: 'Rating', value: (r) => r.rating },
  { header: 'Reviews', value: (r) => r.reviewsCount },
  { header: 'Assessment', value: (r) => r.assessmentSummary },
  { header: 'Evidence URL', value: (r) => r.evidenceUrl },
  { header: 'Google Maps', value: (r) => swarmGoogleMapsUrl(r) },
  { header: 'First seen', value: (r) => r.firstSeenRun },
  { header: 'Last seen', value: (r) => r.lastSeenRun },
];

export function SwarmReportPanel() {
  const { data, loading, error, refresh } = useSwarmCandidates({ limit: 20000 });
  const [country, setCountry] = useState<string>(ALL);
  const [region, setRegion] = useState<string>(ALL);
  const [feedstock, setFeedstock] = useState<string>(ALL);
  const [selectedKeys, setSelectedKeys] = useState<Key[]>([]);
  const [expandedKeys, setExpandedKeys] = useState<Key[]>([]);

  const keyOf = (r: Row): Key => r.entityId ?? `${r.name}:${r.latitude},${r.longitude}`;

  const allRows = useMemo<Row[]>(
    () => (data?.features ?? []).map((f) => f.properties),
    [data],
  );

  const countries = useMemo(() => uniqueSorted(allRows.map((r) => r.countryIso2)), [allRows]);
  const feedstocks = useMemo(() => uniqueSorted(allRows.map((r) => r.feedstock)), [allRows]);
  const regions = useMemo(
    () =>
      uniqueSorted(
        allRows
          .filter((r) => country === ALL || r.countryIso2 === country)
          .map((r) => r.region),
      ),
    [allRows, country],
  );

  const rows = useMemo(
    () =>
      allRows.filter(
        (r) =>
          (country === ALL || r.countryIso2 === country) &&
          (region === ALL || r.region === region) &&
          (feedstock === ALL || r.feedstock === feedstock),
      ),
    [allRows, country, region, feedstock],
  );

  const columns = useMemo<DataTableColumn<Row>[]>(
    () => [
      {
        id: 'name',
        header: 'Name',
        cell: (r) => {
          const url = swarmGoogleMapsUrl(r);
          return url ? (
            <a
              href={url}
              target="_blank"
              rel="noopener noreferrer"
              className="font-medium text-brand-green-700 underline-offset-2 hover:underline"
            >
              {r.name ?? '—'}
            </a>
          ) : (
            <span className="font-medium text-text-primary">{r.name ?? '—'}</span>
          );
        },
        sortBy: (a, b) => (a.name ?? '').localeCompare(b.name ?? ''),
      },
      {
        id: 'feedstock',
        header: 'Feedstock',
        cell: (r) => (
          <span className="inline-flex items-center gap-1.5">
            <span
              aria-hidden="true"
              className="inline-block h-2 w-2 rounded-full"
              style={{ backgroundColor: FEEDSTOCK_COLOR[r.feedstock ?? ''] ?? FEEDSTOCK_FALLBACK }}
            />
            {r.feedstock ?? '—'}
          </span>
        ),
        sortBy: (a, b) => (a.feedstock ?? '').localeCompare(b.feedstock ?? ''),
      },
      {
        id: 'country',
        header: 'Country',
        cell: (r) => r.countryIso2 ?? '—',
        sortBy: (a, b) => (a.countryIso2 ?? '').localeCompare(b.countryIso2 ?? ''),
        width: 88,
      },
      {
        id: 'region',
        header: 'Region',
        cell: (r) => r.region ?? '—',
        sortBy: (a, b) => (a.region ?? '').localeCompare(b.region ?? ''),
      },
      {
        id: 'locality',
        header: 'Locality',
        cell: (r) => r.locality ?? '—',
        sortBy: (a, b) => (a.locality ?? '').localeCompare(b.locality ?? ''),
      },
      {
        id: 'coords',
        header: 'Coordinates',
        cell: (r) => <span className="tabular-nums-strict">{fmtCoords(r) || '—'}</span>,
        width: 160,
      },
      {
        id: 'capacity',
        header: 'Capacity',
        align: 'right',
        cell: (r) => <span className="tabular-nums-strict">{fmtNum(r.estimatedTPerMonth, ' t/mo')}</span>,
        sortBy: (a, b) => (a.estimatedTPerMonth ?? -1) - (b.estimatedTPerMonth ?? -1),
        width: 120,
      },
      {
        id: 'relevance',
        header: 'Relevance',
        align: 'right',
        cell: (r) => <span className="tabular-nums-strict">{fmtPct(r.wasteRelevanceScore)}</span>,
        sortBy: (a, b) => (a.wasteRelevanceScore ?? -1) - (b.wasteRelevanceScore ?? -1),
        width: 100,
      },
      {
        id: 'confidence',
        header: 'Confidence',
        align: 'right',
        cell: (r) => <span className="tabular-nums-strict">{fmtPct(r.confidenceScore)}</span>,
        sortBy: (a, b) => (a.confidenceScore ?? -1) - (b.confidenceScore ?? -1),
        width: 100,
      },
    ],
    [],
  );

  const exportRows = useMemo(
    () =>
      selectedKeys.length > 0
        ? rows.filter((r) => r.entityId != null && selectedKeys.includes(r.entityId))
        : rows,
    [rows, selectedKeys],
  );

  const handleExport = () => {
    const scope = country === ALL ? 'all' : region === ALL ? country : `${country}-${region}`;
    const date = new Date().toISOString().slice(0, 10);
    downloadCsv(exportRows, CSV_COLUMNS, `swarm-candidates-${scope}-${date}.csv`);
  };

  return (
    <Card variant="flat" padding="none" className="overflow-hidden">
      <header className="flex flex-wrap items-center justify-between gap-3 px-4 py-3">
        <div className="flex items-center gap-2">
          <FileText size={16} strokeWidth={1.5} className="text-brand-green-700" aria-hidden="true" />
          <p className="text-body-sm font-medium text-text-primary">Report</p>
          <span className="text-caption-sm text-text-muted">
            {loading
              ? 'loading…'
              : `${rows.length.toLocaleString('en-US')} candidates · ${rows.filter((r) => r.assessmentSummary).length} with AI assessment · click a row for detail`}
            {selectedKeys.length > 0 ? ` · ${selectedKeys.length} selected` : ''}
          </span>
        </div>
        <div className="flex items-center gap-2">
          <Button
            variant="secondary"
            size="sm"
            onClick={handleExport}
            disabled={exportRows.length === 0}
            className="gap-1.5"
          >
            <Download size={14} strokeWidth={1.5} aria-hidden="true" />
            Export CSV
          </Button>
          <IconButton
            aria-label="Refresh"
            variant="ghost"
            size="sm"
            onClick={() => void refresh()}
          >
            <RefreshCcw
              size={14}
              strokeWidth={1.5}
              className={loading ? 'motion-safe:animate-spin' : ''}
              aria-hidden="true"
            />
          </IconButton>
        </div>
      </header>

      {/* Filters — cascading Country → Region → Feedstock. */}
      <div className="flex flex-wrap items-center gap-2 border-t border-border-subtle px-4 py-2.5">
        <FilterSelect
          label="Country"
          value={country}
          options={countries}
          onChange={(v) => {
            setCountry(v);
            setRegion(ALL);
          }}
        />
        <FilterSelect label="Region" value={region} options={regions} onChange={setRegion} />
        <FilterSelect
          label="Feedstock"
          value={feedstock}
          options={feedstocks}
          onChange={setFeedstock}
        />
      </div>

      <div className="border-t border-border-subtle">
        <DataTable<Row>
          rows={rows}
          columns={columns}
          rowKey={keyOf}
          defaultSortId="capacity"
          defaultSortDir="desc"
          selection="multi"
          selectedKeys={selectedKeys}
          onSelectionChange={setSelectedKeys}
          onRowClick={(r) => {
            const k = keyOf(r);
            setExpandedKeys((prev) =>
              prev.includes(k) ? prev.filter((x) => x !== k) : [...prev, k],
            );
          }}
          loading={loading}
          // Render as a normal contained <table> (StaticBody) rather than the
          // virtualized path, whose absolute-positioned rows escape the card +
          // misalign columns. The SE-Asia dataset (a few thousand rows, usually
          // filtered down) renders fine statically; server-side paging is the
          // path if the global KG ever dwarfs this.
          virtualizeAt={1_000_000}
          maxHeight="calc(100vh - 320px)"
          ariaLabel="Discovered candidates"
          error={error ? `Failed to load candidates: ${error}` : undefined}
          emptyState={
            <EmptyState
              icon={<FileText size={18} strokeWidth={1.5} aria-hidden="true" />}
              title="No candidates match these filters"
              description="Adjust the Country / Region / Feedstock filters, or run a discovery cycle."
            />
          }
          renderExpanded={(r) => (
            <div className="space-y-1.5 bg-surface-sheet px-4 py-3 text-caption-sm text-text-secondary">
              {!r.assessmentSummary && !r.tonnageCitation ? (
                <p className="italic text-text-muted">
                  No AI assessment captured for this candidate (discovered before rich
                  capture, or not re-discovered since).
                </p>
              ) : null}
              {r.formattedAddress ? (
                <p>
                  <span className="font-medium text-text-primary">Address:</span> {r.formattedAddress}
                </p>
              ) : null}
              {r.assessmentSummary ? (
                <p>
                  <span className="font-medium text-text-primary">Assessment:</span>{' '}
                  {r.assessmentSummary}
                </p>
              ) : null}
              {r.tonnageCitation ? (
                <p>
                  <span className="font-medium text-text-primary">Capacity evidence:</span>{' '}
                  {r.tonnageCitation}
                </p>
              ) : null}
              <p className="flex flex-wrap gap-x-4 gap-y-1">
                {r.industryLabel ? <span>Industry: {r.industryLabel}</span> : null}
                {r.rating != null ? (
                  <span>
                    Rating: {r.rating} ({r.reviewsCount ?? 0})
                  </span>
                ) : null}
                {r.website ? (
                  <a
                    href={r.website}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="text-brand-green-700 hover:underline"
                  >
                    Website
                  </a>
                ) : null}
                {r.phone ? <span>{r.phone}</span> : null}
                {r.evidenceUrl ? (
                  <a
                    href={r.evidenceUrl}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="text-brand-green-700 hover:underline"
                  >
                    Evidence
                  </a>
                ) : null}
              </p>
            </div>
          )}
          expandedKeys={expandedKeys}
        />
      </div>
    </Card>
  );
}

function FilterSelect({
  label,
  value,
  options,
  onChange,
}: {
  label: string;
  value: string;
  options: string[];
  onChange: (value: string) => void;
}) {
  const id = `swarm-report-${label.toLowerCase()}`;
  return (
    <div className="flex items-center gap-1.5">
      <label
        htmlFor={id}
        className="text-caption-xs font-medium uppercase tracking-[0.1em] text-text-muted"
      >
        {label}
      </label>
      <select
        id={id}
        value={value}
        onChange={(e) => onChange(e.target.value)}
        className="rounded-md border border-border-subtle bg-surface-canvas px-2 py-1 text-caption-sm text-text-primary focus:border-border-focus focus:outline-none"
      >
        <option value={ALL}>All</option>
        {options.map((opt) => (
          <option key={opt} value={opt}>
            {opt}
          </option>
        ))}
      </select>
    </div>
  );
}
