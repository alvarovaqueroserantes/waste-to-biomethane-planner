"""TD-011 — training-meta-tool + scheduler tests.

Coverage:

  • The default meta-tool registry exposes `train_marl_debater` and
    `train_gatv2_encoder` with `internal_training` permission scope.
  • The MARL handler validates `epochs` and surfaces failures as
    structured dicts.
  • The GATv2 handler validates `mode` and surfaces failures as
    structured dicts.
  • Successful runs delegate to the underlying training entry points.
  • The scheduler shim enqueues a well-formed `meta_tool` ``RunJob``
    that the Academy worker can execute.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any
from unittest.mock import patch

import pytest

from src.agentic_layer.meta_tools.bundles import build_default_registry
from src.agentic_layer.training import scheduler


# ---------------------------------------------------------------------------
# Registry surface
# ---------------------------------------------------------------------------


def test_registry_exposes_training_meta_tools() -> None:
    registry = build_default_registry()
    names = {entry["name"] for entry in registry.describe()}
    assert "train_marl_debater" in names
    assert "train_gatv2_encoder" in names


def test_training_meta_tools_carry_internal_training_permission() -> None:
    registry = build_default_registry()
    by_name = {entry["name"]: entry for entry in registry.describe()}
    assert by_name["train_marl_debater"]["permissions"] == ["internal_training"]
    assert by_name["train_gatv2_encoder"]["permissions"] == ["internal_training"]


# ---------------------------------------------------------------------------
# MARL handler
# ---------------------------------------------------------------------------


def test_marl_handler_rejects_non_integer_epochs() -> None:
    registry = build_default_registry()
    result = registry.run("train_marl_debater", {"epochs": "not a number"})
    inner = result["result"]
    assert inner["status"] == "failed"
    assert "epochs" in inner["error"]


def test_marl_handler_rejects_non_positive_epochs() -> None:
    registry = build_default_registry()
    result = registry.run("train_marl_debater", {"epochs": 0})
    inner = result["result"]
    assert inner["status"] == "failed"
    assert "epochs must be > 0" in inner["error"]


def test_marl_handler_invokes_run_marl_pipeline_with_epochs() -> None:
    registry = build_default_registry()
    fake_summary = {"epochs": 50, "accuracy": 0.82}
    with patch(
        "src.agentic_layer.training.marl_debater.run_marl_pipeline",
        return_value=fake_summary,
    ) as run_mock:
        result = registry.run("train_marl_debater", {"epochs": 50})
    inner = result["result"]
    run_mock.assert_called_once_with(epochs=50)
    assert inner["status"] == "completed"
    assert inner["epochs_requested"] == 50
    assert inner["summary"] == fake_summary


def test_marl_handler_returns_failure_on_trainer_exception() -> None:
    registry = build_default_registry()
    with patch(
        "src.agentic_layer.training.marl_debater.run_marl_pipeline",
        side_effect=RuntimeError("Anthropic credit balance too low"),
    ):
        result = registry.run("train_marl_debater", {"epochs": 10})
    inner = result["result"]
    assert inner["status"] == "failed"
    assert "credit balance" in inner["error"]
    assert inner["epochs_requested"] == 10


# ---------------------------------------------------------------------------
# GATv2 handler
# ---------------------------------------------------------------------------


def test_gatv2_handler_rejects_unknown_mode() -> None:
    registry = build_default_registry()
    result = registry.run("train_gatv2_encoder", {"mode": "magical_thinking"})
    inner = result["result"]
    assert inner["status"] == "failed"
    assert "magical_thinking" in inner["error"]


def test_gatv2_handler_skips_when_no_field_feedback_labels(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    """field_feedback mode + empty label set → status='skipped' with a
    clear reason, never a crash."""
    # Stub the heavy dependencies so we don't load PyTorch Geometric's
    # full dataset builder. We only need to prove the no-label branch.
    class _StubData:
        x = type("Tensor", (), {"shape": (2, 12)})()

    class _StubBuilder:
        def __init__(self, *_a, **_kw) -> None:
            pass

        def build_from_metric_graph(self) -> Any:
            return _StubData()

        def augment_view(self, *a, **kw):
            return _StubData()

    class _StubModel:
        def __init__(self, *_a, **_kw) -> None:
            pass

        def state_dict(self) -> dict[str, Any]:
            return {}

    class _StubRegistry:
        def __init__(self, *_a, **_kw) -> None:
            pass

        def load_into(self, *_a, **_kw):
            return None

        def latest_version(self):
            return None

        def save(self, *a, **kw):  # pragma: no cover - shouldn't be reached
            raise AssertionError("Save should not be called when labels empty.")

    monkeypatch.setattr(
        "src.neural_graphs.dataset_builder.GraphDatasetBuilder", _StubBuilder
    )
    monkeypatch.setattr(
        "src.neural_graphs.gat_encoder.PhysicsInformedGAT", _StubModel
    )
    monkeypatch.setattr(
        "src.neural_graphs.model_registry.GATv2ModelRegistry", _StubRegistry
    )
    monkeypatch.setattr(
        "src.neural_graphs.training.collect_field_feedback_labels",
        lambda **_kw: [],
    )

    registry = build_default_registry()
    result = registry.run("train_gatv2_encoder", {"mode": "field_feedback"})
    inner = result["result"]
    assert inner["status"] == "skipped"
    assert inner["reason"] == "no_usable_field_feedback_labels"


def test_gatv2_handler_returns_failure_on_dataset_error(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    class _ExplodingBuilder:
        def __init__(self, *_a, **_kw) -> None:
            pass

        def build_from_metric_graph(self):
            raise RuntimeError("missing metric topology")

    class _StubModel:
        def __init__(self, *_a, **_kw) -> None:
            pass

    monkeypatch.setattr(
        "src.neural_graphs.dataset_builder.GraphDatasetBuilder", _ExplodingBuilder
    )
    monkeypatch.setattr(
        "src.neural_graphs.gat_encoder.PhysicsInformedGAT", _StubModel
    )

    registry = build_default_registry()
    result = registry.run("train_gatv2_encoder", {"mode": "synthetic"})
    inner = result["result"]
    assert inner["status"] == "failed"
    assert "missing metric topology" in inner["error"]


# ---------------------------------------------------------------------------
# Academy executor wiring
# ---------------------------------------------------------------------------


def test_executor_routes_meta_tool_jobs_to_registry() -> None:
    """The Academy worker invokes the registry exactly the same way the
    FastAPI ``POST /api/v1/jobs`` path does. This guards the contract."""
    from src.runtime.academy.executor import execute_job
    from src.runtime.academy.schemas import RunJob

    fake_result = {"status": "completed", "epochs_requested": 1, "summary": {}}
    with patch(
        "src.agentic_layer.training.marl_debater.run_marl_pipeline",
        return_value={"epochs": 1, "accuracy": 1.0},
    ):
        job = RunJob(
            job_type="meta_tool",
            payload={"tool": "train_marl_debater", "input": {"epochs": 1}},
        )
        result = execute_job(job)
    assert result["tool"] == "train_marl_debater"
    assert result["result"]["status"] == "completed"


# ---------------------------------------------------------------------------
# Scheduler CLI
# ---------------------------------------------------------------------------


def _fake_bus():
    submitted: list[Any] = []

    class _StubBus:
        def submit(self, job):
            submitted.append(job)
            return job

    return _StubBus(), submitted


def test_scheduler_enqueue_meta_tool_emits_meta_tool_runjob(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    stub, submitted = _fake_bus()
    monkeypatch.setattr(scheduler, "build_job_bus", lambda **_kw: stub)
    job = scheduler.enqueue_meta_tool(
        tool_name="train_marl_debater",
        payload={"epochs": 25},
        priority="low",
        idempotency_key="marl:test-bucket",
    )
    assert submitted == [job]
    assert job.job_type == "meta_tool"
    assert job.payload["tool"] == "train_marl_debater"
    assert job.payload["input"] == {"epochs": 25}
    assert job.priority == "low"
    assert job.idempotency_key == "marl:test-bucket"


def test_scheduler_cli_enqueue_marl_prints_job_id(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    stub, submitted = _fake_bus()
    monkeypatch.setattr(scheduler, "build_job_bus", lambda **_kw: stub)

    rc = scheduler.main(["enqueue_marl", "--epochs", "10", "--bucket", "nightly"])
    assert rc == 0
    captured = capsys.readouterr().out
    payload = json.loads(captured)
    assert payload["queued"] is True
    assert payload["tool"] == "train_marl_debater"
    assert payload["epochs"] == 10
    assert payload["jobId"] == submitted[0].job_id
    assert payload["idempotencyKey"] == "marl:nightly"


def test_scheduler_cli_enqueue_gatv2_forwards_payload(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    stub, submitted = _fake_bus()
    monkeypatch.setattr(scheduler, "build_job_bus", lambda **_kw: stub)

    rc = scheduler.main([
        "enqueue_gatv2",
        "--mode", "field_feedback",
        "--epochs", "8",
        "--learning-rate", "0.0005",
        "--contrastive-warmup", "3",
        "--min-reward", "0.0",
        "--no-promote",
        "--bucket", "weekly-2026-05-14",
    ])
    assert rc == 0
    captured = capsys.readouterr().out
    payload = json.loads(captured)
    assert payload["tool"] == "train_gatv2_encoder"
    forwarded = payload["payload"]
    assert forwarded["mode"] == "field_feedback"
    assert forwarded["epochs"] == 8
    assert forwarded["learning_rate"] == 0.0005
    assert forwarded["contrastive_warmup"] == 3
    assert forwarded["min_reward"] == 0.0
    assert forwarded["promote_to_latest"] is False
    assert payload["idempotencyKey"] == "gatv2:field_feedback:weekly-2026-05-14"
    # Verify the bus saw an actual RunJob.
    assert len(submitted) == 1
    assert submitted[0].job_type == "meta_tool"


def test_scheduler_rejects_unknown_subcommand(
    capsys: pytest.CaptureFixture[str],
) -> None:
    with pytest.raises(SystemExit) as excinfo:
        scheduler.main(["enqueue_unicorn"])
    assert excinfo.value.code != 0
