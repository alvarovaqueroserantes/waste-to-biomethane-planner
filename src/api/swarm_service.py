"""Cockpit-driven launch surface for the Autonomous Feedstock Swarm (Phase C).

Until now a swarm run could only be started from the CLI
(``scripts/run_live_12h.sh``). This service lets the cockpit start, stop, and
poll a country-scoped, model-chosen run with one click, reusing the exact
process plumbing the script uses:

  * ``service._spawn_process(detached=True)`` + ``service._shared_env()`` —
    the same detached-subprocess + key/UTF-8 envelope the pipeline uses.
  * ``runtime.swarm.profiles.load_profile`` — the curated ``se_asia_full``
    full-power bundle as the base env.
  * ``WTB_SWARM_COUNTRY_ALLOWLIST`` + ``WTB_SWARM_LAND_FILTER=google`` — the
    confirmed country-focus path (the allowlist needs the Google resolver).
  * ``WTB_SITESCOUT_LLM_PROVIDER`` — the Phase-B discovery-LLM switch.

The composed env is what the spawned daemon + worker read via
``SwarmConfig.from_env()`` / the provider factory, so the operator's UI choices
fully determine the run. PID files mirror the scripts
(``logs/swarm.pid`` + ``logs/worker.pids``) so ``stop`` and the CLI agree.
"""

from __future__ import annotations

import os
import signal
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from src.api.service import (
    PROJECT_ROOT,
    _shared_env,
    _spawn_process,
)
from src.config.logger import get_logger
from src.runtime.swarm.profiles import load_profile

logger = get_logger("api.swarm_service")

LOG_DIR = PROJECT_ROOT / "logs"
SWARM_PID_FILE = LOG_DIR / "swarm.pid"
WORKER_PIDS_FILE = LOG_DIR / "worker.pids"
REGIONS_DIR = PROJECT_ROOT / "data" / "runtime" / "swarm" / "regions"

DEFAULT_PROFILE = "se_asia_full"
_VALID_PROVIDERS = {"claude", "deepseek"}
_VALID_MODES = {"shadow", "live"}


# ── process helpers ─────────────────────────────────────────────────────────
def _pid_alive(pid: int) -> bool:
    """True if ``pid`` is a live process (signal 0 probes without killing)."""
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True  # exists but owned by another user
    except OSError:
        return False
    return True


def _read_pid(path: Path) -> int | None:
    try:
        return int(path.read_text(encoding="utf-8").strip())
    except (FileNotFoundError, ValueError):
        return None


def _read_pids(path: Path) -> list[int]:
    try:
        return [int(line.strip()) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
    except (FileNotFoundError, ValueError):
        return []


def _daemon_pid() -> int | None:
    pid = _read_pid(SWARM_PID_FILE)
    return pid if (pid is not None and _pid_alive(pid)) else None


def _worker_pids_alive() -> list[int]:
    return [pid for pid in _read_pids(WORKER_PIDS_FILE) if _pid_alive(pid)]


def is_running() -> bool:
    return _daemon_pid() is not None or bool(_worker_pids_alive())


# ── env composition ─────────────────────────────────────────────────────────
def _compose_env(
    *, countries: list[str], provider: str, mode: str, hours: float
) -> dict[str, str]:
    """Base = inherited keys/env (``_shared_env``); then the full-power profile
    wins over inherited swarm knobs; then the per-run UI choices win over the
    profile. The spawned daemon + worker read this via ``SwarmConfig.from_env``.
    """
    env: dict[str, str] = dict(_shared_env())
    env.update(load_profile(DEFAULT_PROFILE))  # profile > inherited swarm knobs
    overrides: dict[str, str] = {
        "WTB_SWARM_ENABLED": "1",
        "WTB_SWARM_MODE": mode,
        "WTB_SWARM_REGION_SOURCE": "global",
        # Country focus — the load-bearing business case. The allowlist needs the
        # Google reverse-geocoder for per-cell country, so force it on (otherwise
        # SwarmConfig.from_env raises).
        "WTB_SWARM_COUNTRY_ALLOWLIST": ",".join(countries),
        "WTB_SWARM_LAND_FILTER": "google",
        # Model choice (Phase B). Google Places / Brave are unaffected.
        "WTB_SITESCOUT_LLM_PROVIDER": provider,
        "WTB_SWARM_MAX_RUNTIME_HOURS": str(hours),
    }
    # Set the walk's continent order to the continents the chosen countries span,
    # so the daemon doesn't inherit the SE-Asia profile's `asia`-only order (which
    # would yield zero cells for, e.g., Australia). The conductor refines this
    # from the actually-generated cells, but setting it here keeps the daemon's
    # config honest and fixes the global-walk fallback for unknown codes.
    from src.runtime.swarm.country_geo import continents_for_codes

    continents = continents_for_codes(countries)
    if continents:
        overrides["WTB_SWARM_CONTINENT_ORDER"] = ",".join(continents)
    env.update(overrides)  # UI choices win over everything
    return env


def _reset_visited_regions() -> int:
    """Clear the durable region visited-set so the chosen countries are walked
    fresh. Returns the number of state files removed (0 if none)."""
    removed = 0
    if not REGIONS_DIR.is_dir():
        return 0
    for path in REGIONS_DIR.glob("regions_visited_res*.json"):
        try:
            path.unlink()
            removed += 1
        except OSError as exc:  # noqa: PERF203 — best-effort
            logger.warning("Could not reset region state %s: %s", path, exc)
    return removed


# ── public API ──────────────────────────────────────────────────────────────
def start_swarm_run(
    *,
    countries: list[str],
    provider: str = "claude",
    mode: str = "live",
    workers: int = 1,
    hours: float = 12.0,
    reset_regions: bool = True,
) -> dict[str, Any]:
    """Launch a country-scoped, model-chosen swarm run (daemon + worker(s)),
    detached so it outlives the API process. Raises ``ValueError`` on bad input
    or when a run is already active (the route maps it to 409/400)."""
    countries = [c.strip().upper() for c in countries if c and c.strip()]
    if not countries:
        raise ValueError("Select at least one country to focus the run.")
    provider = provider.strip().lower()
    if provider not in _VALID_PROVIDERS:
        raise ValueError(f"provider must be one of {sorted(_VALID_PROVIDERS)}; got {provider!r}.")
    mode = mode.strip().lower()
    if mode not in _VALID_MODES:
        raise ValueError(f"mode must be one of {sorted(_VALID_MODES)}; got {mode!r}.")
    workers = max(1, int(workers))
    if is_running():
        raise ValueError("A swarm run is already active — stop it before starting a new one.")

    env = _compose_env(countries=countries, provider=provider, mode=mode, hours=hours)
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    ts = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    regions_reset = _reset_visited_regions() if reset_regions else 0

    # 1) Academy worker(s) — execute the per-region pipelines + KG write-back.
    #    The local JSON bus has no atomic claim, so >1 worker needs Redis; we cap
    #    at 1 here (the worker spawns the per-job detached pipelines anyway).
    if workers > 1 and env.get("WTB_ACADEMY_BUS", "local") != "redis":
        logger.warning("workers=%d but bus!=redis — forcing 1 (no atomic claim).", workers)
        workers = 1
    worker_pids: list[int] = []
    WORKER_PIDS_FILE.write_text("", encoding="utf-8")
    for i in range(1, workers + 1):
        proc = _spawn_process(
            ["-m", "src.runtime.academy.worker", "--queue", "default"],
            env=env,
            log_path=LOG_DIR / f"worker{i}_{ts}.log",
            detached=True,
        )
        worker_pids.append(proc.pid)
    WORKER_PIDS_FILE.write_text("\n".join(str(p) for p in worker_pids) + "\n", encoding="utf-8")

    # 2) Swarm daemon — the autonomous loop (env carries every UI choice).
    daemon = _spawn_process(
        ["-m", "src.runtime.swarm", "--daemon", "--mode", mode, "--max-hours", str(hours)],
        env=env,
        log_path=LOG_DIR / f"swarm_{ts}.log",
        detached=True,
    )
    SWARM_PID_FILE.write_text(str(daemon.pid), encoding="utf-8")

    started_at = datetime.now(UTC).isoformat()
    # Bracket the run in the session ledger (Monitor · History). Best-effort —
    # a ledger hiccup must never fail the launch.
    try:
        from src.runtime.swarm.sessions import record_session_start

        record_session_start(
            ts,
            countries=countries,
            provider=provider,
            mode=mode,
            hours=hours,
            daemon_pid=daemon.pid,
            regions_reset=regions_reset,
            started_at=started_at,
        )
    except Exception as exc:  # noqa: BLE001
        logger.warning("Could not record swarm session start: %s", exc)
    logger.info(
        "Swarm run started — daemon=%d workers=%s countries=%s provider=%s mode=%s hours=%s",
        daemon.pid, worker_pids, countries, provider, mode, hours,
    )
    return {
        "started": True,
        "daemonPid": daemon.pid,
        "workerPids": worker_pids,
        "countries": countries,
        "provider": provider,
        "mode": mode,
        "maxHours": hours,
        "regionsReset": regions_reset,
        "startedAt": started_at,
    }


def stop_swarm_run() -> dict[str, Any]:
    """Stop the daemon + worker(s) by PID (SIGTERM) and clear the PID files.
    The budget ledger + KG persist, so a later run resumes cleanly."""
    stopped: list[int] = []
    daemon_pid = _read_pid(SWARM_PID_FILE)
    worker_pids = _read_pids(WORKER_PIDS_FILE)
    for pid in [p for p in [daemon_pid, *worker_pids] if p is not None]:
        try:
            os.kill(pid, signal.SIGTERM)
            stopped.append(pid)
        except ProcessLookupError:
            continue
        except OSError as exc:  # noqa: PERF203
            logger.warning("Could not stop PID %d: %s", pid, exc)
    SWARM_PID_FILE.unlink(missing_ok=True)
    WORKER_PIDS_FILE.unlink(missing_ok=True)
    stopped_at = datetime.now(UTC).isoformat()
    # Close the open session in the ledger (Monitor · History). Best-effort.
    try:
        from src.runtime.swarm.sessions import latest_open_session_id, record_session_stop

        sid = latest_open_session_id()
        if sid is not None:
            record_session_stop(sid, signalled_pids=stopped, stopped_at=stopped_at)
    except Exception as exc:  # noqa: BLE001
        logger.warning("Could not record swarm session stop: %s", exc)
    logger.info("Swarm run stopped — signalled PIDs %s", stopped)
    return {"stopped": True, "signalledPids": stopped, "stoppedAt": stopped_at}


def swarm_run_status() -> dict[str, Any]:
    """Whether a run is active (daemon + worker liveness) plus the latest cycle
    posture from the swarm telemetry sidecar. Always safe to call."""
    daemon_pid = _daemon_pid()
    worker_pids = _worker_pids_alive()
    posture: dict[str, Any] = {}
    try:
        from src.runtime.swarm.insights import swarm_insights

        insights = swarm_insights(limit=1)
        posture = insights.get("posture", {}) if isinstance(insights, dict) else {}
    except Exception as exc:  # noqa: BLE001 — status must never raise
        logger.debug("Swarm posture probe skipped: %s", exc)
    return {
        "running": daemon_pid is not None or bool(worker_pids),
        "daemonPid": daemon_pid,
        "workerPids": worker_pids,
        "posture": posture,
    }
