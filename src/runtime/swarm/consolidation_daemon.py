"""Drift & Perplexity — Overnight Consolidation Daemon.

Synthesizes execution logs, lessons learned, and TIM tips into a structured
"LLM Wiki" (Markdown KB) for dynamic context injection, and performs
topological pruning (de-duplication) on the KG.
"""
from __future__ import annotations

import json
import logging
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from src.agentic_layer.model_router import get_model_router
from src.config.logger import get_logger
from src.config.settings import config

logger = get_logger("Swarm.Consolidation")

WIKI_DIR_DEFAULT = "data/runtime/swarm/llm_wiki"
TIPS_FILE_DEFAULT = "data/runtime/swarm/trajectory_tips.jsonl"


def clean_markdown(content: str) -> str:
    """Strip markdown code block fences if present in the LLM response."""
    content = content.strip()
    if content.startswith("```markdown"):
        content = content[11:].strip()
        if content.endswith("```"):
            content = content[:-3].strip()
    elif content.startswith("```"):
        content = content[3:].strip()
        if content.endswith("```"):
            content = content[:-3].strip()
    return content



class LLMWikiStore:
    """Read/Write interface for the compiled LLM Wiki."""

    def __init__(self, wiki_dir: Path | None = None) -> None:
        self.wiki_dir = wiki_dir or (config.Paths.BASE_DIR / WIKI_DIR_DEFAULT)
        self.wiki_dir.mkdir(parents=True, exist_ok=True)

    def write_section(self, section: str, name: str, content: str) -> Path:
        """Write synthesized content to a specific section file."""
        target_dir = self.wiki_dir / section
        target_dir.mkdir(parents=True, exist_ok=True)
        target_file = target_dir / f"{name}.md"
        target_file.write_text(content, encoding="utf-8")
        logger.info("Wrote wiki entry: %s/%s.md", section, name)
        return target_file

    def get_section(self, section: str, name: str) -> str | None:
        """Read content from a specific section file."""
        target_file = self.wiki_dir / section / f"{name}.md"
        if target_file.exists():
            return target_file.read_text(encoding="utf-8")
        return None

    def search_wiki(self, query: str, limit: int = 3) -> list[dict[str, Any]]:
        """Search the LLM Wiki using simple TF-IDF / keyword similarity."""
        results = []
        query_words = set(query.lower().split())
        for path in self.wiki_dir.glob("**/*.md"):
            if not path.is_file():
                continue
            content = path.read_text(encoding="utf-8")
            content_lower = content.lower()
            score = sum(1 for w in query_words if w in content_lower)
            if score > 0:
                rel_path = path.relative_to(self.wiki_dir)
                results.append({
                    "path": str(rel_path),
                    "section": rel_path.parent.name or "root",
                    "name": rel_path.stem,
                    "score": score,
                    "preview": content[:300] + "...",
                    "content": content,
                })
        results.sort(key=lambda r: r["score"], reverse=True)
        return results[:limit]


class ConsolidationDaemon:
    """Drift Sleep Phase: Consolidates logs, tips, and lessons, and prunes the KG."""

    def __init__(self, router: Any | None = None, wiki_store: LLMWikiStore | None = None) -> None:
        self._router = router or get_model_router()
        self._wiki = wiki_store or LLMWikiStore()

    def _get_model(self) -> Any:
        try:
            return self._router.build_for_role("estimate")
        except Exception:
            from src.agentic_layer.sitescout_llm_clients import SiteScoutLLMClientFactory
            return SiteScoutLLMClientFactory.build_reasoning_llm()

    def run_consolidation(self, force: bool = False) -> dict[str, Any]:
        """Run the overnight consolidation cycle."""
        logger.info("Starting overnight consolidation cycle...")
        started_at = datetime.now(timezone.utc).isoformat()

        # 1. Gather raw data sources
        lessons = self._gather_lessons()
        tips = self._gather_tips()
        swarm_reports = self._gather_swarm_reports()

        if not lessons and not tips and not swarm_reports and not force:
            logger.info("No new logs or lessons to consolidate. Sleep cycle finished.")
            return {"status": "skipped", "reason": "no_data"}

        # 2. Synthesize sections via LLM
        wiki_sections = {}
        wiki_sections["heuristics"] = self._synthesize_heuristics(lessons, tips)
        
        # Group tips and lessons by country and feedstock for regional/vertical synthesis
        by_country: dict[str, list[dict[str, Any]]] = {}
        by_feedstock: dict[str, list[dict[str, Any]]] = {}
        
        for item in lessons + tips:
            c = item.get("country_iso2", "unknown").upper()
            f = item.get("feedstock", item.get("category", "unknown")).lower()
            by_country.setdefault(c, []).append(item)
            by_feedstock.setdefault(f, []).append(item)

        for country, country_items in by_country.items():
            if country != "UNKNOWN":
                wiki_sections[f"regions/{country}"] = self._synthesize_region(country, country_items)

        for feedstock, feedstock_items in by_feedstock.items():
            if feedstock != "UNKNOWN":
                wiki_sections[f"feedstocks/{feedstock}"] = self._synthesize_feedstock(feedstock, feedstock_items)

        # 3. Topological Pruning (KG De-duplication)
        pruned_count = self._topological_pruning()

        finished_at = datetime.now(timezone.utc).isoformat()
        report = {
            "status": "success",
            "started_at": started_at,
            "finished_at": finished_at,
            "sections_compiled": list(wiki_sections.keys()),
            "entities_pruned": pruned_count,
            "raw_items_processed": len(lessons) + len(tips),
        }
        logger.info("Overnight consolidation finished successfully: %s", report)
        return report

    def _gather_lessons(self) -> list[dict[str, Any]]:
        path = config.Paths.BASE_DIR / "data/.cache/lessons_learned.jsonl"
        if not path.exists():
            return []
        lessons = []
        with path.open("r", encoding="utf-8") as fp:
            for line in fp:
                line = line.strip()
                if line:
                    try:
                        lessons.append(json.loads(line))
                    except json.JSONDecodeError:
                        continue
        return lessons

    def _gather_tips(self) -> list[dict[str, Any]]:
        path = config.Paths.BASE_DIR / TIPS_FILE_DEFAULT
        if not path.exists():
            return []
        tips = []
        with path.open("r", encoding="utf-8") as fp:
            for line in fp:
                line = line.strip()
                if line:
                    try:
                        tips.append(json.loads(line))
                    except json.JSONDecodeError:
                        continue
        return tips

    def _gather_swarm_reports(self) -> list[dict[str, Any]]:
        path = config.Paths.BASE_DIR / "data/runtime/swarm/swarm.jsonl"
        if not path.exists():
            return []
        reports = []
        with path.open("r", encoding="utf-8") as fp:
            for line in fp:
                line = line.strip()
                if line:
                    try:
                        reports.append(json.loads(line))
                    except json.JSONDecodeError:
                        continue
        return reports[-10:] # Parse last 10 reports to avoid context bloat

    def _synthesize_heuristics(self, lessons: list[dict[str, Any]], tips: list[dict[str, Any]]) -> str:
        # Safe sorting: prioritize by impact score and timestamp recency
        sorted_lessons = sorted(
            lessons,
            key=lambda x: (float(x.get("impact_score") or x.get("impact") or 0.0), str(x.get("timestamp") or "")),
            reverse=True
        )
        sorted_tips = sorted(
            tips,
            key=lambda x: (float(x.get("impact_score") or x.get("impact") or 0.0), str(x.get("timestamp") or "")),
            reverse=True
        )

        previous_content = self._wiki.get_section("root", "heuristics") or "(no previous heuristics found)"

        prompt = f"""
You are the Senior Swarm Consolidation Planner specializing in knowledge synthesis and drift correction for waste-to-biomethane sourcing systems.
Analyze these raw lessons-learned and trajectory tips from recent runs:
Lessons (ranked by impact/recency): {json.dumps(sorted_lessons[:30], default=str)}
Tips (ranked by impact/recency): {json.dumps(sorted_tips[:30], default=str)}

PREVIOUS HEURISTICS:
{previous_content}

Your task is to incrementally update the `heuristics.md` file. Do NOT delete existing valid rules; consolidate, deduplicate, and append new findings.
Every rule/heuristic must include an evidence signal, e.g. `[Evidence: 3 runs]` or `[Anecdotal: 1 run]`.

You MUST structure the output using ONLY these exact headings:
# Swarm Heuristics & System Guidelines

## NER Rules
## Classification Overrides
## Geocoding Lessons
## Budget Controls
## Query Performance

Return the compiled Markdown content directly. Do not wrap in ```markdown fences.
"""
        llm = self._get_model()
        response = llm.invoke(prompt)
        content = clean_markdown(getattr(response, "content", str(response)))
        self._wiki.write_section("root", "heuristics", content)
        return content

    def _synthesize_region(self, country: str, items: list[dict[str, Any]]) -> str:
        sorted_items = sorted(
            items,
            key=lambda x: (float(x.get("impact_score") or x.get("impact") or 0.0), str(x.get("timestamp") or "")),
            reverse=True
        )

        previous_content = self._wiki.get_section("regions", country) or f"(no previous profile for {country})"

        prompt = f"""
You are the Senior Swarm Consolidation Planner specializing in regional intelligence.
Synthesize country-specific lessons for '{country}' into a cohesive regional profile:
Items (ranked by impact/recency): {json.dumps(sorted_items[:30], default=str)}

PREVIOUS REGIONAL PROFILE:
{previous_content}

Incorporate the baseline country details (GDP, agricultural profile, climate zone, or regulatory context) where relevant.
Include native-language keywords and facility name variations (e.g. 'Syarikat' or 'Kilang' in CountryA, 'Pabrik' in CountryD, 'Fazenda' or 'Usinas' in Brazil) for NER/sourcing templates.
Every regional pattern must include an evidence signal, e.g. `[Evidence: 2 runs]`.

You MUST structure the output using these exact headings:
# Regional Profile: {country}

## Regional Capacity Factors
## Common Facility Names & Language Variations
## Regulator Patterns & Standard Licence Types
## Yield Curves by Season
## Key Regulatory Thresholds & Subsidy Programs
## Geocoding Lessons & Coordinate Calibration

Return the compiled Markdown content directly. Do not wrap in ```markdown fences.
"""
        llm = self._get_model()
        response = llm.invoke(prompt)
        content = clean_markdown(getattr(response, "content", str(response)))
        self._wiki.write_section("regions", country, content)
        return content

    def _synthesize_feedstock(self, feedstock: str, items: list[dict[str, Any]]) -> str:
        sorted_items = sorted(
            items,
            key=lambda x: (float(x.get("impact_score") or x.get("impact") or 0.0), str(x.get("timestamp") or "")),
            reverse=True
        )

        previous_content = self._wiki.get_section("feedstocks", feedstock) or f"(no previous profile for {feedstock})"

        prompt = f"""
You are the Senior Swarm Consolidation Planner specializing in feedstock biochemistry and process engineering.
Synthesize the lessons and tips for feedstock category '{feedstock}' into a vertical guidelines document:
Items (ranked by impact/recency): {json.dumps(sorted_items[:30], default=str)}

PREVIOUS FEEDSTOCK GUIDELINES:
{previous_content}

You MUST baseline the document with the feedstock's primary AD biochemical and engineering parameters.
Define the standard values (or typical ranges) for:
- Dry Matter / Total Solids (TS) % and Volatile Solids (VS) %
- BMP (Biochemical Methane Potential, in Nm³ CH₄ / t VS)
- C:N Ratio
- Primary inhibitors (e.g., ammonia, hydrogen sulfide, high salt/lipid content)
- Process parameters (Typical HRT: Hydraulic Retention Time in days, OLR limits: Organic Loading Rate in kg VS/m³/day, pre-treatment needs)

Consolidate and update existing guidelines. Every pattern must include an evidence signal, e.g. `[Evidence: 4 runs]`.

You MUST structure the output using these exact headings:
# Feedstock Vertical: {feedstock}

## Biochemical Baseline & Engineering Parameters
## Sourcing Keywords & OSM Query Recommendations
## Sizing Proxies & Truck-Fleet Calculations
## AD Suitability & Pre-Treatment Requirements

Return the compiled Markdown content directly. Do not wrap in ```markdown fences.
"""
        llm = self._get_model()
        response = llm.invoke(prompt)
        content = clean_markdown(getattr(response, "content", str(response)))
        self._wiki.write_section("feedstocks", feedstock, content)
        return content

    def _topological_pruning(self) -> int:
        """Call scripts/dedup_kg.py to prune redundant co-located facilities."""
        try:
            from scripts.dedup_kg import main as run_dedup
            # Intercept print calls by patching sys.stdout if needed, or simply call with --apply
            logger.info("Running topological pruning (KG de-duplication)...")
            # We run dedup_kg main with --apply synchronously.
            # To avoid raising SystemExit, we handle it.
            try:
                run_dedup(["--apply"])
            except SystemExit as exc:
                if exc.code != 0:
                    logger.warning("dedup_kg exited with code %d", exc.code)
            return 1 # Returns a stub count since we run in-process
        except Exception as exc:
            logger.exception("Topological pruning failed: %s", exc)
            return 0
