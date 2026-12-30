from pathlib import Path
from types import SimpleNamespace

from fastapi.testclient import TestClient

import amazonepub.app as app_module

SAMPLE = Path(__file__).parents[1] / "examples" / "sample.csv"


def _client(tmp_path: Path, monkeypatch) -> TestClient:
    monkeypatch.setattr(app_module, "DATA_DIR", tmp_path / "data")
    monkeypatch.setattr(app_module, "OUTPUT_DIR", tmp_path / "outputs")
    return TestClient(app_module.app)


def test_index(tmp_path: Path, monkeypatch) -> None:
    client = _client(tmp_path, monkeypatch)
    response = client.get("/")
    assert response.status_code == 200
    assert "Amazon EPUB" in response.text


def test_create_run_requires_api_key(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.delenv("MISTRAL_API_KEY", raising=False)
    client = _client(tmp_path, monkeypatch)
    response = client.post(
        "/runs",
        files={"csv_file": ("books.csv", SAMPLE.read_bytes(), "text/csv")},
        data={"top_n": "3"},
    )
    assert response.status_code == 503
    records = client.get("/runs").json()
    assert records[0]["status"] == "failed"


def test_create_and_approve_run_with_fake_client(tmp_path: Path, monkeypatch) -> None:
    signals = []

    class FakeExecutions:
        async def signal_workflow_execution_async(self, *, execution_id: str, name: str):
            signals.append((execution_id, name))

    class FakeWorkflows:
        def __init__(self) -> None:
            self.executions = FakeExecutions()

        async def execute_workflow_async(self, **kwargs):
            return SimpleNamespace(execution_id="execution-1", status="RUNNING")

    fake_client = SimpleNamespace(workflows=FakeWorkflows())
    monkeypatch.setattr(app_module, "_client", lambda: fake_client)
    client = _client(tmp_path, monkeypatch)

    response = client.post(
        "/runs",
        files={"csv_file": ("books.csv", SAMPLE.read_bytes(), "text/csv")},
        data={"top_n": "3"},
    )
    assert response.status_code == 200
    record = response.json()
    assert record["execution_id"] == "execution-1"

    approved = client.post(f"/runs/{record['run_id']}/approve")
    assert approved.status_code == 200
    assert approved.json()["status"] == "approve_requested"
    assert signals == [("execution-1", "approve")]
