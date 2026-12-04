"""Autonomous Feedstock Swarm (experimental, OFF by default).

A *conductor* + per-feedstock *desks* that turn the platform's existing
building blocks (specialists, cross-run KG, Academy bus, RLAIF writeback) into
a 24/7 self-supervised discovery loop. Each desk owns one feedstock vertical
(``poultry`` = chicken manure, ``food_waste``, ``pome``, …).

Phase 1 ships the conductor + the poultry desk in shadow mode: the loop runs
end-to-end, reads KG priors, and plans discovery, but spends nothing and
submits no jobs until an operator opts into live mode + a budget ceiling.

Gated by ``WTB_SWARM_ENABLED`` (default off) and ``WTB_SWARM_MODE`` (default
``shadow``). See docs/technical/autonomous-feedstock-swarm.md.
"""

from __future__ import annotations

from src.runtime.swarm.budget import BudgetGovernor
from src.runtime.swarm.conductor import SwarmConductor
from src.runtime.swarm.config import SwarmConfig, SwarmMode
from src.runtime.swarm.discovery import JobBusDiscovery
from src.runtime.swarm.feedstock_desk import FeedstockDesk
from src.runtime.swarm.region_sampler import Region, RegionSampler
from src.runtime.swarm.schemas import (
    DeskCycleReport,
    DiscoveryPlan,
    SwarmCycleReport,
    WatchlistCell,
)

__all__ = [
    "BudgetGovernor",
    "DeskCycleReport",
    "DiscoveryPlan",
    "FeedstockDesk",
    "JobBusDiscovery",
    "Region",
    "RegionSampler",
    "SwarmConductor",
    "SwarmConfig",
    "SwarmCycleReport",
    "SwarmMode",
    "WatchlistCell",
]
