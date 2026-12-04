# Waste-to-Biomethane Planner

> Agentic spatial-planning platform that finds, stress-tests and ranks sites for waste-to-biomethane plants at regional scale.

![domain](https://img.shields.io/badge/domain-Energy-0A66C2)
![status](https://img.shields.io/badge/status-portfolio-555)
![license](https://img.shields.io/badge/license-MIT-blue)

**Domain:** Energy · Geospatial · Multi-agent systems  ·  **Topics:** `geospatial` `multi-agent` `biomethane` `energy-transition` `site-selection` `fastapi`

---

## 1. Problem

Siting a biomethane plant means combining feedstock availability, logistics, grid/gas injection points, land and economics across a whole region. Done manually it takes months of GIS and spreadsheet work and is hard to audit.

## 2. Approach

A phased workflow: **Phase 0** discovers candidate sites from spatial layers; heuristics and graph models score feedstock catchments and network topology; **Phase 2** runs an adversarial *tribunal* of LLM agents that argue for and against each site; a discounted-cash-flow business case closes the loop. Regions are plugged in as configuration packs.

## 3. Architecture

```mermaid
flowchart TB
  UI[Next.js operator console] --> BFF[BFF routes] --> API[FastAPI orchestration]
  API --> P0[Phase 0: spatial discovery]
  P0 --> H[Heuristics + spatial metrics]
  H --> T[Topology / graph models]
  T --> P2[Phase 2: adversarial agent tribunal]
  P2 --> BC[DCF business case]
  API --> DB[(PostgreSQL / PostGIS)]
  API --> MCP[MCP tool surface]
```

## 4. Key capabilities

- Region-agnostic country/region packs defined in YAML
- Feedstock catchment and logistics scoring with spatial metrics
- Graph/topology analysis of gas and road networks
- Multi-agent adversarial review with a learning loop (RLAIF)
- Per-region DCF financial model
- REST API + MCP server for use from AI assistants

## 5. Tech stack

Python · FastAPI · PostgreSQL/PostGIS · Alembic · Next.js · Docker · LLM agents · MCP

## 6. Quickstart

```bash
cp .env.example .env
docker compose up -d          # database + services
pip install -r requirements.txt
make test                     # run the test suite
uvicorn src.api.app:app --reload --port 8000
```

## 7. Project structure

| Path | Purpose |
|---|---|
| `src/` | Pipeline phases, agentic layer, heuristics, topology, business case, API |
| `frontend/` | Operator console |
| `config/` | Region packs, agent registry, feature flags, DCF defaults |
| `migrations/` | Database schema |
| `docs/` | Architecture, agents, API and operations |
| `tests/` | Unit and integration tests |

## 8. Design decisions

- Region knowledge lives in configuration, not code, so a new region is a data task.
- Adversarial agents instead of a single scorer to surface weak assumptions.
- Deterministic metrics first, LLM judgement second.

## 9. Status & data policy

Advanced prototype. Ships with example region configuration only; no real feedstock or site data.

This repository is **data-agnostic**: it contains no client data, personal data, credentials or proprietary
datasets. Inputs are supplied by the user at runtime; see `.env.example` and the docs for expected formats.

## 10. Author & license

Built by **[Álvaro Vaquero Serantes](https://github.com/alvarovaqueroserantes)** — physicist turned AI solutions
engineer (AI FDE · AI Engineer · AI Solutions Architect).

License: MIT. See [LICENSE](LICENSE). Detailed legacy documentation: [`docs/overview.md`](docs/overview.md).
