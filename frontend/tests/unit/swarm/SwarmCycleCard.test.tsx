/**
 * SwarmCycleCard smoke tests — Autonomous Feedstock Swarm.
 *
 * Verifies the card renders cycle identity + KPIs and surfaces each desk's
 * feedstock and `action` (as a colored pill) in the desk table.
 */
import { describe, expect, it } from 'vitest';
import { render, screen } from '@testing-library/react';
import { SwarmCycleCard } from '@/components/swarm/monitor/SwarmCycleCard';
import type { SwarmCycleReport } from '@/lib/api/swarm';

const SAMPLE: SwarmCycleReport = {
  cycleId: 'swarm-20260604T120000Z',
  mode: 'shadow',
  enabled: false,
  startedAt: '2026-06-04T12:00:00Z',
  finishedAt: '2026-06-04T12:01:00Z',
  cellsTotal: 12,
  desksRun: 2,
  totalEstimatedCostUnits: 40,
  totalKgPriors: 7,
  budgetRemainingUnits: 960,
  lessonsIngested: 3,
  activeGatv2Version: 'v7',
  paused: false,
  spentUsdToday: 0,
  reports: [
    {
      feedstock: 'poultry',
      regionLabel: 'Region A',
      countryIso2: 'MY',
      mode: 'shadow',
      specialist: 'PoultrySpecialist',
      kgPriorCount: 4,
      kgPriorNames: ['Farm A', 'Farm B'],
      plannedQueryCount: 6,
      estimatedCostUnits: 20,
      spendAllowed: false,
      action: 'planned',
      jobId: null,
      notes: [],
      startedAt: '2026-06-04T12:00:10Z',
      finishedAt: '2026-06-04T12:00:30Z',
    },
    {
      feedstock: 'food_waste',
      regionLabel: 'Region B',
      countryIso2: 'MY',
      mode: 'shadow',
      specialist: 'FoodWasteSpecialist',
      kgPriorCount: 3,
      kgPriorNames: ['Plant X'],
      plannedQueryCount: 5,
      estimatedCostUnits: 20,
      spendAllowed: false,
      action: 'skipped_budget',
      jobId: null,
      notes: ['budget exhausted'],
      startedAt: '2026-06-04T12:00:31Z',
      finishedAt: '2026-06-04T12:00:50Z',
    },
  ],
};

describe('SwarmCycleCard', () => {
  it('renders the cycle id and per-desk feedstocks', () => {
    render(<SwarmCycleCard cycle={SAMPLE} />);
    expect(screen.getByText('swarm-20260604T120000Z')).toBeInTheDocument();
    expect(screen.getByText('poultry')).toBeInTheDocument();
    expect(screen.getByText('food_waste')).toBeInTheDocument();
  });

  it('renders each desk action as a labeled pill', () => {
    render(<SwarmCycleCard cycle={SAMPLE} />);
    expect(screen.getByText('planned')).toBeInTheDocument();
    expect(screen.getByText('skipped · budget')).toBeInTheDocument();
  });
});
