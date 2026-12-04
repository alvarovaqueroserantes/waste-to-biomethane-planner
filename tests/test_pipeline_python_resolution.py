"""API-triggered pipeline runs must find an interpreter inside the Docker image, not only on a laptop."""
from __future__ import annotations

import sys
from pathlib import Path

import src.api.service as service


def test_uses_the_repository_venv_when_it_exists(tmp_path, monkeypatch):
    venv_python = tmp_path / ".venv" / ("Scripts/python.exe" if sys.platform == "win32" else "bin/python")
    venv_python.parent.mkdir(parents=True)
    venv_python.write_text("", encoding="utf-8")
    monkeypatch.setattr(service, "PROJECT_ROOT", tmp_path)
    assert service.resolve_python_path() == venv_python


def test_falls_back_to_the_running_interpreter_without_a_repository_venv(tmp_path, monkeypatch):
    # The image installs into /opt/venv and .dockerignore excludes .venv: the old code raised
    # FileNotFoundError here and every API-triggered run failed to start.
    monkeypatch.setattr(service, "PROJECT_ROOT", tmp_path)
    assert service.resolve_python_path() == Path(sys.executable)
