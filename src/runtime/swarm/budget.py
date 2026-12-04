"""Autonomous Feedstock Swarm — daily budget governor.

A 24/7 autonomous discovery loop is a money pump unless something bounds its
spend. ``BudgetGovernor`` enforces two complementary, per-UTC-day ceilings:

1. **Cost units** (the original gate) — the same currency the
   ``CostAwareRouter`` uses (google_places=2, brightdata=3-5, brave=1, free=0).
   :meth:`can_spend` / :meth:`record` pre-gate provider calls against
   ``daily_ceiling_units``.
2. **US dollars** (M2) — a real-money ledger fed by LLM telemetry
   (DeepSeek/Claude $) and provider $, with a **daily kill-switch**
   (:meth:`kill_switch_tripped`) that pauses the swarm when the day's spend
   crosses ``daily_usd_ceiling`` or any per-provider envelope.

State is a tiny per-day JSON file (``budget_<YYYY-MM-DD>.json``) written
atomically and shared by both ledgers. The governor is deliberately
conservative: any error reading the ledger is treated as "spend not
authorised" / "kill-switch tripped" rather than fail-open.

In SHADOW mode the ceilings are typically 0, so :meth:`can_spend` returns False
for every positive request and the kill-switch never matters — the loop runs
but never spends.
"""

from __future__ import annotations

import json
import os
import threading
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from src.config.logger import get_logger

logger = get_logger("Swarm.Budget")


def _utc_day() -> str:
    return datetime.now(UTC).strftime("%Y-%m-%d")


class BudgetGovernor:
    """Per-day cost-unit + USD ceilings with a durable ledger + kill-switch."""

    def __init__(
        self,
        *,
        daily_ceiling_units: float,
        state_dir: Path,
        daily_usd_ceiling: float = 0.0,
        provider_usd_ceilings: dict[str, float] | None = None,
        telemetry_path: Path | None = None,
    ) -> None:
        self._ceiling = max(0.0, float(daily_ceiling_units))
        self._state_dir = Path(state_dir)
        self._usd_ceiling = max(0.0, float(daily_usd_ceiling))
        self._provider_usd_ceilings = {
            str(k): max(0.0, float(v)) for k, v in (provider_usd_ceilings or {}).items()
        }
        self._telemetry_path = Path(telemetry_path) if telemetry_path else None
        # M3 — serialize read-modify-write spend recording under parallel fan-out.
        self._lock = threading.RLock()

    @property
    def ceiling_units(self) -> float:
        return self._ceiling

    @property
    def usd_ceiling(self) -> float:
        return self._usd_ceiling

    # ── Ledger I/O (shared by units + USD) ────────────────────────────

    def _ledger_path(self, day: str | None = None) -> Path:
        return self._state_dir / f"budget_{day or _utc_day()}.json"

    def _read_ledger(self) -> dict[str, Any]:
        path = self._ledger_path()
        if not path.exists():
            return {}
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            return data if isinstance(data, dict) else {}
        except Exception as exc:  # noqa: BLE001 — corrupt ledger handled by callers
            logger.warning("Could not read budget ledger %s: %s", path, exc)
            return {"__corrupt__": True}

    def _write_ledger(self, ledger: dict[str, Any]) -> None:
        self._state_dir.mkdir(parents=True, exist_ok=True)
        path = self._ledger_path()
        tmp = path.with_suffix(".json.tmp")
        ledger["day"] = _utc_day()
        ledger["ceiling_units"] = self._ceiling
        ledger["usd_ceiling"] = self._usd_ceiling
        ledger["updated_at"] = datetime.now(UTC).isoformat()
        tmp.write_text(json.dumps(ledger, indent=2), encoding="utf-8")
        os.replace(tmp, path)

    # ── Cost-unit ledger (original gate; behaviour preserved) ─────────

    def spent_today(self) -> float:
        ledger = self._read_ledger()
        if ledger.get("__corrupt__"):
            return self._ceiling  # conservative: report fully spent
        try:
            return max(0.0, float(ledger.get("spent_units", 0.0)))
        except (TypeError, ValueError):
            return self._ceiling

    def remaining(self) -> float:
        return max(0.0, self._ceiling - self.spent_today())

    def can_spend(self, units: float) -> bool:
        """True only if ``units`` (a positive request) fits under the ceiling."""
        request = float(units)
        if request <= 0:
            return False
        return self.remaining() >= request

    def record(self, units: float) -> float:
        """Persist ``units`` of spend for today and return the new total.

        Refuses to record a request that would exceed the ceiling (the caller
        should have gated with :meth:`can_spend` first); returns the unchanged
        total in that case so spend can never silently overrun."""
        request = float(units)
        if request <= 0:
            return self.spent_today()
        with self._lock:
            ledger = self._read_ledger()
            current = (
                0.0
                if ledger.get("__corrupt__")
                else max(0.0, float(ledger.get("spent_units", 0.0) or 0.0))
            )
            if current + request > self._ceiling:
                logger.warning(
                    "Refusing to record %.2f units — would breach daily ceiling "
                    "(%.2f spent / %.2f cap).",
                    request,
                    current,
                    self._ceiling,
                )
                return current
            new_total = current + request
            ledger.pop("__corrupt__", None)
            ledger["spent_units"] = round(new_total, 4)
            self._write_ledger(ledger)
            return new_total

    def try_spend(self, units: float) -> bool:
        """Atomically gate **and** record ``units`` of spend under one lock.

        Returns True iff the request fit under the daily ceiling and was
        recorded; False otherwise. ``can_spend`` followed by ``record`` leaves a
        check-then-act gap that lets two concurrent desks/regions both pass the
        gate and overspend (only one ``record`` would then succeed, but the
        loser has *already* issued its paid call). Routing the live spend through
        this single critical section closes that race — a desk that loses the
        race is told "no" *before* it spends, not after."""
        request = float(units)
        if request <= 0:
            return False
        with self._lock:
            ledger = self._read_ledger()
            current = (
                0.0
                if ledger.get("__corrupt__")
                else max(0.0, float(ledger.get("spent_units", 0.0) or 0.0))
            )
            if current + request > self._ceiling:
                return False
            ledger.pop("__corrupt__", None)
            ledger["spent_units"] = round(current + request, 4)
            self._write_ledger(ledger)
            return True

    # ── USD ledger (M2 — real money for the kill-switch) ──────────────

    def spent_usd_today(self) -> float:
        ledger = self._read_ledger()
        if ledger.get("__corrupt__"):
            return self._usd_ceiling or float("inf")  # conservative: trip the switch
        try:
            return max(0.0, float(ledger.get("spent_usd", 0.0) or 0.0))
        except (TypeError, ValueError):
            return self._usd_ceiling or float("inf")

    def spent_usd_by_provider(self) -> dict[str, float]:
        ledger = self._read_ledger()
        raw = ledger.get("usd_by_provider", {})
        if not isinstance(raw, dict):
            return {}
        out: dict[str, float] = {}
        for k, v in raw.items():
            try:
                out[str(k)] = float(v)
            except (TypeError, ValueError):
                continue
        return out

    def record_usd(self, usd: float, *, provider: str = "llm") -> float:
        """Add ``usd`` of real spend (from telemetry) under ``provider`` and
        return the new daily total. Unlike units, USD is *tracked* not
        pre-gated — the kill-switch is the gate."""
        amount = float(usd)
        if amount <= 0:
            return self.spent_usd_today()
        with self._lock:
            ledger = self._read_ledger()
            ledger.pop("__corrupt__", None)
            current = max(0.0, float(ledger.get("spent_usd", 0.0) or 0.0))
            by_provider = ledger.get("usd_by_provider")
            if not isinstance(by_provider, dict):
                by_provider = {}
            prov_current = max(0.0, float(by_provider.get(provider, 0.0) or 0.0))
            new_total = round(current + amount, 6)
            by_provider[provider] = round(prov_current + amount, 6)
            ledger["spent_usd"] = new_total
            ledger["usd_by_provider"] = by_provider
            self._write_ledger(ledger)
            return new_total

    def kill_switch_tripped(self) -> bool:
        """True when the day's USD spend has crossed the daily ceiling or any
        per-provider envelope — the swarm should pause. When no USD ceiling is
        configured (default 0), the kill-switch is inert (returns False)."""
        if self._usd_ceiling > 0 and self.spent_usd_today() >= self._usd_ceiling:
            logger.warning(
                "Daily USD kill-switch TRIPPED: %.4f spent / %.4f cap.",
                self.spent_usd_today(),
                self._usd_ceiling,
            )
            return True
        if self._provider_usd_ceilings:
            by_provider = self.spent_usd_by_provider()
            for provider, cap in self._provider_usd_ceilings.items():
                if cap > 0 and by_provider.get(provider, 0.0) >= cap:
                    logger.warning(
                        "Provider USD envelope TRIPPED for %s: %.4f spent / %.4f cap.",
                        provider,
                        by_provider.get(provider, 0.0),
                        cap,
                    )
                    return True
        return False

    # ── Telemetry bus (swarm_telemetry.jsonl) ─────────────────────────

    def emit_event(self, event: dict[str, Any]) -> None:
        """Append a structured telemetry event to the swarm telemetry bus
        (no-op when no telemetry_path is configured). Never raises."""
        if self._telemetry_path is None:
            return
        try:
            self._telemetry_path.parent.mkdir(parents=True, exist_ok=True)
            enriched = {"ts": datetime.now(UTC).isoformat(), **event}
            with self._telemetry_path.open("a", encoding="utf-8") as fh:
                fh.write(json.dumps(enriched) + "\n")
        except Exception as exc:  # noqa: BLE001 — telemetry must never break a run
            logger.debug("Swarm telemetry emit failed: %s", exc)
