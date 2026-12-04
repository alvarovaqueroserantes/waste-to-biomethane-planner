# Developer / CI convenience targets (Phase 1B). Mirrors .github/workflows/ci.yml.
.PHONY: install dev-install lint docs-check fmt type sec test test-core lock db-up db-down db-migrate db-import db-shell kg-neo4j-import preflight swarm-run run-live stop-live clean-demo cassette-help

install:
	pip install -r requirements.txt

dev-install:
	pip install -r requirements-dev.txt

lint:
	ruff check .

# Doc-reference gate: docs/ keeps only what it can verify (same command as the CI step).
docs-check:
	python scripts/check_doc_references.py

fmt:
	ruff check --fix .
	ruff format .

type:
	mypy src

sec:
	bandit -r src -q
	pip-audit || true

test-core:
	python -m pytest tests/test_auth_rbac.py tests/test_phase0_security_hardening.py tests/test_llm_telemetry.py tests/test_sentinel2_size_enricher.py tests/test_sitescout_react_agent.py tests/test_pipeline_python_resolution.py -q

test:
	python -m pytest tests/ -q --cov=src --cov-report=term-missing

# Generate a pinned lockfile (requires pip-tools: pip install pip-tools).
lock:
	pip-compile --output-file=requirements.lock requirements.txt

# Postgres-everywhere (Phase 1A) — see docs/operations/postgres-everywhere.md.
db-up:
	docker compose up -d db

db-down:
	docker compose down

db-migrate:
	alembic upgrade head

db-import:
	python scripts/migrate_state_to_postgres.py --apply

db-shell:
	docker compose exec db psql -U wtb -d wtb

# Migrate the JSON Knowledge Graph into Neo4j (B0). Dry-run by default;
# `make kg-neo4j-import APPLY=1` performs the write (reads NEO4J_* from env).
kg-neo4j-import:
	python scripts/migrate_kg_to_neo4j.py $(if $(APPLY),--apply,)

# Live pre-flight: smoke-test every API + Neo4j + DeepSeek + Geocoding (M7).
# `make preflight JSON=1` emits the machine-readable document.
preflight:
	python scripts/preflight_check.py $(if $(JSON),--json,)

# One-command swarm launcher (M7). Safe by default (SHADOW, zero budget).
# Live run: WTB_SWARM_ENABLED=1 WTB_SWARM_MODE=live WTB_SWARM_DAILY_USD_CEILING=25 make swarm-run ARGS=--daemon
swarm-run:
	bash scripts/run_swarm.sh $(ARGS)

# Unattended LIVE multi-hour run (no tmux): worker + daemon under nohup, with
# logs in logs/ + caffeinate so macOS stays awake. Stop with `make stop-live`.
run-live:
	bash scripts/run_live_12h.sh

stop-live:
	bash scripts/stop_live.sh

# Clean local demo/run artifacts before a fresh run (KEEPS the seed KG at
# cache/kg_store/). Deletes old pipeline runs + swarm telemetry/budget ledgers.
# These are gitignored local data — review before running.
clean-demo:
	@echo "Removing data/scenarios/* (old pipeline runs) and data/runtime/swarm/* (swarm ledgers)…"
	@echo "KEEPING cache/kg_store/ (the seed KG — migrate it into Neo4j instead)."
	rm -rf data/scenarios/* data/runtime/swarm/*
	@echo "Done. Run 'make kg-neo4j-import APPLY=1' to (re)load the KG into Neo4j."

# LLM cassettes (deterministic offline replay) — see docs/operations/llm-cassettes.md.
cassette-help:
	@echo "Record: WTB_LLM_CASSETTE_MODE=record WTB_LLM_CASSETTE=cassettes/agent.json <run>"
	@echo "Replay: WTB_LLM_CASSETTE_MODE=replay WTB_LLM_CASSETTE=cassettes/agent.json pytest ..."
