"""The process port seam: loading, fallbacks, and the service setting (TF-007 T-310)."""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from process_api_helpers import API, CANVAS, ROOT, STATE, imported
from tests.fakes.process_port import FakeProcessPort

from twinflow.application.process_port import (
    ModuleProcessPort,
    ProcessCaller,
    ProcessUnavailable,
    fallback_check,
    load_process_port,
)
from twinflow.service.app import create_app
from twinflow.service.settings import ServiceSettings


def test_load_process_port_takes_a_class_or_a_factory() -> None:
    assert isinstance(load_process_port(None), ModuleProcessPort)
    assert isinstance(
        load_process_port("tests.fakes.process_port:FakeProcessPort"), FakeProcessPort
    )
    assert isinstance(load_process_port("tests.fakes.process_port:build"), FakeProcessPort)
    with pytest.raises(ValueError, match="package.module:Name"):
        load_process_port("tests.fakes.process_port")


def test_the_setting_comes_from_the_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("TWINFLOW_PROCESS_PORT", "tests.fakes.process_port:FakeProcessPort")
    assert ServiceSettings.from_env().process_port == "tests.fakes.process_port:FakeProcessPort"


def test_the_app_loads_the_port_named_by_the_setting(tmp_path: Path) -> None:
    settings = ServiceSettings(process_port="tests.fakes.process_port:FakeProcessPort")
    app = create_app(ROOT / "examples", workspace_root=tmp_path, settings=settings)
    with TestClient(app) as client:
        project = imported(client)
        assert project["process_type"] == "Front office"


def test_fallback_check_reads_files_state_and_whatifs(tmp_path: Path) -> None:
    (tmp_path / "process.json").write_bytes(CANVAS)
    (tmp_path / "state.yaml").write_bytes(STATE)
    (tmp_path / "whatifs").mkdir()
    (tmp_path / "whatifs" / "rush.yaml").write_text("label: A rush week\ndoes: Twice the orders.\n")
    found = fallback_check(tmp_path)
    assert found["client"] == {"id": "acme", "label": "Acme"}
    assert found["unit"] == "order" and found["key_numbers"] == []
    assert found["file_facts"]["state.yaml"] == "As of 2026-12-01"
    assert found["file_facts"]["process.json"] == "19 steps · 7 lanes"
    assert found["whatifs"] == [
        {
            "id": "rush",
            "label": "A rush week",
            "does": "Twice the orders.",
            "kind": "mixed",
            "file": "whatifs/rush.yaml",
        }
    ]


def test_a_module_without_the_compiler_falls_back_or_says_so(tmp_path: Path) -> None:
    caller = ProcessCaller(ModuleProcessPort("twinflow.application"))
    (tmp_path / "process.json").write_bytes(CANVAS)
    assert caller.check_project(tmp_path)["unit"] == "order"
    assert caller.describe_setup(tmp_path)["groups"] == []
    issue = caller.apply_setup_changes(tmp_path, [{"path": "x", "value": 1}])[0]
    assert issue["words"] == "This build cannot change numbers from the form yet."
    assert not caller.offers("run_project")
    with pytest.raises(ProcessUnavailable, match="not installed"):
        caller.run_project(tmp_path, request="improve")


def test_live_meta_answers_501_without_a_live_builder(tmp_path: Path) -> None:
    class NoLive:
        def check_project(self, folder: Path) -> dict[str, object]:
            return FakeProcessPort().check_project(folder)

    app = create_app(ROOT / "examples", workspace_root=tmp_path, process_port=NoLive())
    with TestClient(app) as client:
        project = imported(client)
        assert client.get(f"{API}/projects/{project['id']}/live/meta").status_code == 501
