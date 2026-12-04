"""S4 — Bayesian capacity model (conjugate-normal mixture).

For countries with thin public data (most of Africa, parts of SE Asia
and Latin America), the H1/H2/H3 ladder often leaves a candidate with
only a Sentinel-2 footprint + OSM tag + transport-hub distance to go
on. This module turns those into a **posterior distribution** over
`t_per_month`, so downstream code (optimizer + report) can quote a
90 % CI rather than a point estimate.

Inputs (all optional — each contributes when present, gracefully
ignored when missing):

  1. **Sentinel-2 footprint area** in hectares (Tier 2.5 today).
     Mean = footprint × pack-specific yield. Variance scales with
     footprint uncertainty.
  2. **OSM industrial-building count** on the parcel.
  3. **Distance to nearest transport hub** in km — closer is bigger.
  4. **UNIDO INDSTAT country × ISIC benchmark** — country-level
     industry mean.
  5. **Parent-company prior** keyed by Wikidata Q-number (S2) — when
     the operator's KG record carries a QID and the parent has other
     plants persisted, their average is a strong prior.

Output: `BayesianVerdict(t_per_month_mean, p10, p50, p90, components, …)`.

Implementation: hand-rolled **inverse-variance-weighted** conjugate
normal combiner — each input contributes (μᵢ, σᵢ²), and the posterior
mean is Σ(μᵢ/σᵢ²) / Σ(1/σᵢ²) with variance 1 / Σ(1/σᵢ²). Per the open
question in the plan, we ship hand-rolled (no PyMC dependency) so the
container image stays slim.

Reference: standard normal-prior + normal-likelihood update (Gelman &
Hill 2007); the active-learning paper of Rodriguez & Wegner (2021)
that grounds our H3.A Sentinel-2 enricher.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any

from src.config.logger import get_logger

logger = get_logger("BayesianCapacityModel")


# ── Input + output dataclasses ──────────────────────────────────────────────


@dataclass(frozen=True)
class CapacitySignal:
    """One observed signal contributing to the posterior.

    Fields:
      label      — diagnostic name (e.g. "sentinel_footprint", "unido_benchmark")
      mean       — point estimate of t_per_month
      sigma      — standard deviation of the estimate (in t_per_month)
      weight     — optional multiplier on precision (1/σ²); defaults to 1
      provenance — short human-readable citation
    """
    label: str
    mean: float
    sigma: float
    weight: float = 1.0
    provenance: str | None = None

    @property
    def precision(self) -> float:
        """1 / σ², scaled by `weight`. Zero when σ is zero or negative."""
        if self.sigma <= 0:
            return 0.0
        return self.weight / (self.sigma ** 2)


@dataclass(frozen=True)
class BayesianVerdict:
    """Posterior summary."""
    t_per_month_mean: float
    t_per_month_std: float
    p10: float
    p50: float
    p90: float
    n_signals: int
    signals: tuple[CapacitySignal, ...] = field(default_factory=tuple)
    fallback_used: bool = False        # True when no signals → wide uniform prior
    warnings: tuple[str, ...] = field(default_factory=tuple)

    def to_audit_dict(self) -> dict[str, Any]:
        return {
            "t_per_month_mean": round(self.t_per_month_mean, 1),
            "t_per_month_std":  round(self.t_per_month_std, 1),
            "p10":              round(self.p10, 1),
            "p50":              round(self.p50, 1),
            "p90":              round(self.p90, 1),
            "n_signals":        self.n_signals,
            "signals": [
                {"label": s.label, "mean": s.mean, "sigma": s.sigma,
                 "weight": s.weight, "provenance": s.provenance}
                for s in self.signals
            ],
            "fallback_used":    self.fallback_used,
            "warnings":         list(self.warnings),
        }


# ── Standard normal quantiles ──────────────────────────────────────────────


# Approximate inverse-CDF via rational approximation (Beasley-Springer
# style — accurate to ~5 decimal places). Pre-computed for p=0.1/0.5/0.9.
_Z_P10 = -1.281551565544600
_Z_P50 = 0.0
_Z_P90 = 1.281551565544600


# ── Combiner ───────────────────────────────────────────────────────────────


def combine_signals(signals: list[CapacitySignal]) -> BayesianVerdict:
    """Inverse-variance-weighted combination of normal signals.

    Posterior mean = Σ(μᵢ × precᵢ) / Σ(precᵢ)
    Posterior var  = 1 / Σ(precᵢ)
    """
    valid = [s for s in signals if s.sigma > 0 and not math.isnan(s.mean)]
    if not valid:
        return BayesianVerdict(
            t_per_month_mean=0.0,
            t_per_month_std=float("inf"),
            p10=0.0, p50=0.0, p90=0.0,
            n_signals=0,
            signals=tuple(signals),
            fallback_used=True,
            warnings=("no_valid_signals",),
        )
    total_prec = sum(s.precision for s in valid)
    if total_prec <= 0:
        return BayesianVerdict(
            t_per_month_mean=0.0,
            t_per_month_std=float("inf"),
            p10=0.0, p50=0.0, p90=0.0,
            n_signals=len(valid),
            signals=tuple(valid),
            fallback_used=True,
            warnings=("zero_total_precision",),
        )

    posterior_mean = sum(s.mean * s.precision for s in valid) / total_prec
    posterior_var = 1.0 / total_prec
    posterior_std = math.sqrt(posterior_var)
    # Clip negative tails — t_per_month must be ≥ 0.
    p10 = max(0.0, posterior_mean + _Z_P10 * posterior_std)
    p50 = max(0.0, posterior_mean)
    p90 = max(0.0, posterior_mean + _Z_P90 * posterior_std)
    return BayesianVerdict(
        t_per_month_mean=posterior_mean,
        t_per_month_std=posterior_std,
        p10=p10, p50=p50, p90=p90,
        n_signals=len(valid),
        signals=tuple(valid),
        fallback_used=False,
    )


# ── Signal-building helpers ───────────────────────────────────────────────


def signal_from_sentinel_footprint(
    *,
    footprint_ha: float,
    ffb_t_per_hour_per_ha: float,
    operating_hours_per_month: float,
    pome_per_ffb: float,
    relative_uncertainty: float = 0.20,
) -> CapacitySignal | None:
    """Convert a Sentinel-2 footprint area into a (μ, σ) signal.

    σ scales with `relative_uncertainty` × μ (default 20 %, calibrated
    against Rodriguez & Wegner 2021's MAE band).
    """
    if footprint_ha is None or footprint_ha <= 0:
        return None
    ffb_per_hr = footprint_ha * ffb_t_per_hour_per_ha
    t_per_month = ffb_per_hr * operating_hours_per_month * pome_per_ffb
    sigma = max(1.0, t_per_month * relative_uncertainty)
    return CapacitySignal(
        label="sentinel_footprint",
        mean=t_per_month,
        sigma=sigma,
        provenance=(
            f"Sentinel-2 footprint {footprint_ha:.1f} ha "
            f"× {ffb_t_per_hour_per_ha} t FFB/hr/ha "
            f"× {operating_hours_per_month} hr/mo × {pome_per_ffb} POME/FFB"
        ),
    )


def signal_from_unido_benchmark(
    *,
    benchmark_t_per_month: float,
    relative_uncertainty: float = 0.40,
) -> CapacitySignal | None:
    """Country × ISIC mean from UNIDO INDSTAT. Wide σ because the country-
    level mean glosses over plant-level heterogeneity."""
    if benchmark_t_per_month is None or benchmark_t_per_month <= 0:
        return None
    sigma = max(1.0, benchmark_t_per_month * relative_uncertainty)
    return CapacitySignal(
        label="unido_benchmark",
        mean=benchmark_t_per_month,
        sigma=sigma,
        weight=0.5,    # half-weight — country mean is a weak prior
        provenance="UNIDO INDSTAT country × ISIC mean",
    )


def signal_from_parent_company_prior(
    *,
    parent_company_mean: float,
    parent_company_std: float | None = None,
    wikidata_qid: str | None = None,
    n_observations: int = 1,
) -> CapacitySignal | None:
    """When the KG holds other plants by the same parent (matched on
    Wikidata Q-number from S2), their mean is a strong prior."""
    if parent_company_mean is None or parent_company_mean <= 0:
        return None
    # Default σ scales with n_observations (more observations → tighter).
    if parent_company_std is None or parent_company_std <= 0:
        # Bigger n → smaller relative σ (with a floor).
        relative = max(0.10, 0.30 / math.sqrt(max(1, n_observations)))
        parent_company_std = parent_company_mean * relative
    return CapacitySignal(
        label="parent_company_prior",
        mean=parent_company_mean,
        sigma=parent_company_std,
        weight=1.5,    # full-weight — parent's other plants are the
                       # strongest non-direct signal we have.
        provenance=(
            f"Parent company KG prior (n={n_observations}"
            + (f", wikidata={wikidata_qid}" if wikidata_qid else "")
            + ")"
        ),
    )


def signal_from_osm_building_count(
    *,
    building_count: int,
    avg_t_per_month_per_building: float = 800.0,
    relative_uncertainty: float = 0.50,
) -> CapacitySignal | None:
    """OSM industrial-building count is a noisy proxy. The defaults are
    pack-overridable; a Brazilian sugarcane pack may declare 2500 t/mo
    per building while a Polish dairy pack uses 200."""
    if building_count is None or building_count <= 0:
        return None
    estimate = building_count * avg_t_per_month_per_building
    sigma = max(1.0, estimate * relative_uncertainty)
    return CapacitySignal(
        label="osm_building_count",
        mean=estimate,
        sigma=sigma,
        weight=0.5,    # noisy
        provenance=f"{building_count} OSM industrial buildings on site",
    )


def signal_from_transport_hub_distance(
    *,
    distance_km: float,
    reference_t_per_month: float,
    decay_km: float = 50.0,
) -> CapacitySignal | None:
    """Closer-to-hub bigger-mean heuristic. Exponential decay with a
    pack-tunable scale length (50 km default — half-life of the
    distance-to-port multiplier in CountryA palm-oil studies)."""
    if (
        distance_km is None or distance_km < 0
        or reference_t_per_month is None or reference_t_per_month <= 0
    ):
        return None
    multiplier = math.exp(-distance_km / max(1.0, decay_km))
    mean = reference_t_per_month * multiplier
    sigma = max(1.0, mean * 0.45)
    return CapacitySignal(
        label="transport_hub_distance",
        mean=mean,
        sigma=sigma,
        weight=0.35,
        provenance=(
            f"{distance_km:.1f} km to nearest transport hub "
            f"(reference {reference_t_per_month:.0f} × exp(-d/{decay_km}))"
        ),
    )


# ── Top-level helper ───────────────────────────────────────────────────────


def estimate_capacity(
    *,
    footprint_ha: float | None = None,
    ffb_t_per_hour_per_ha: float = 10.0,
    operating_hours_per_month: float = 352.0,
    pome_per_ffb: float = 0.65,
    unido_benchmark_t_per_month: float | None = None,
    parent_company_mean: float | None = None,
    parent_company_std: float | None = None,
    parent_company_n_observations: int = 1,
    wikidata_qid: str | None = None,
    osm_building_count: int | None = None,
    osm_t_per_month_per_building: float = 800.0,
    transport_hub_distance_km: float | None = None,
    reference_t_per_month: float | None = None,
    transport_decay_km: float = 50.0,
) -> BayesianVerdict:
    """Build the per-signal contributions and combine.

    Intended call site: the H3 ReAct loop (when every harder tier
    missed) or the country-bootstrap agent (when seeding a freshly
    discovered country pack). All parameters default to None / safe
    values so the caller passes only what it actually knows.
    """
    signals: list[CapacitySignal] = []
    s_sentinel = signal_from_sentinel_footprint(
        footprint_ha=footprint_ha or 0.0,
        ffb_t_per_hour_per_ha=ffb_t_per_hour_per_ha,
        operating_hours_per_month=operating_hours_per_month,
        pome_per_ffb=pome_per_ffb,
    )
    if s_sentinel:
        signals.append(s_sentinel)

    s_unido = signal_from_unido_benchmark(
        benchmark_t_per_month=unido_benchmark_t_per_month or 0.0,
    )
    if s_unido:
        signals.append(s_unido)

    if parent_company_mean is not None:
        s_parent = signal_from_parent_company_prior(
            parent_company_mean=parent_company_mean,
            parent_company_std=parent_company_std,
            wikidata_qid=wikidata_qid,
            n_observations=parent_company_n_observations,
        )
        if s_parent:
            signals.append(s_parent)

    s_osm = signal_from_osm_building_count(
        building_count=osm_building_count or 0,
        avg_t_per_month_per_building=osm_t_per_month_per_building,
    )
    if s_osm:
        signals.append(s_osm)

    if transport_hub_distance_km is not None and reference_t_per_month:
        s_hub = signal_from_transport_hub_distance(
            distance_km=transport_hub_distance_km,
            reference_t_per_month=reference_t_per_month,
            decay_km=transport_decay_km,
        )
        if s_hub:
            signals.append(s_hub)

    return combine_signals(signals)
