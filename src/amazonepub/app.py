import json
import os
import re
import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import Annotated

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse, HTMLResponse
from mistralai.client import Mistral

app = FastAPI(title="Amazon EPUB")

DATA_DIR = Path(os.environ.get("AMAZONEPUB_DATA_DIR", "data"))
OUTPUT_DIR = Path(os.environ.get("AMAZONEPUB_OUTPUT_DIR", "outputs"))
TEMPLATE = Path(__file__).parent / "templates" / "index.html"


def _now() -> str:
    return datetime.now(UTC).isoformat()


def _record_path(run_id: str) -> Path:
    if not re.fullmatch(r"[a-zA-Z0-9_-]+", run_id):
        raise HTTPException(status_code=400, detail="Invalid run id")
    return DATA_DIR / f"{run_id}.json"


def _load_record(run_id: str) -> dict:
    path = _record_path(run_id)
    if not path.exists():
        raise HTTPException(status_code=404, detail="Run not found")
    return json.loads(path.read_text(encoding="utf-8"))


def _save_record(record: dict) -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    _record_path(record["run_id"]).write_text(json.dumps(record, indent=2, ensure_ascii=False), encoding="utf-8")


def _client() -> Mistral:
    api_key = os.environ.get("MISTRAL_API_KEY")
    if not api_key:
        raise HTTPException(status_code=503, detail="MISTRAL_API_KEY is required")
    return Mistral(api_key=api_key)


def _result_payload(result):
    if isinstance(result, dict) and "result" in result:
        return result["result"]
    return result


@app.get("/", response_class=HTMLResponse)
async def index() -> FileResponse:
    return FileResponse(TEMPLATE, media_type="text/html")


@app.post("/runs")
async def create_run(
    csv_file: Annotated[UploadFile, File()],
    top_n: Annotated[int, Form()] = 3,
) -> dict:
    if top_n < 1 or top_n > 10:
        raise HTTPException(status_code=422, detail="top_n must be between 1 and 10")

    content = await csv_file.read()
    csv_text = content.decode("utf-8-sig")
    run_id = uuid.uuid4().hex
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    (DATA_DIR / f"{run_id}.csv").write_text(csv_text, encoding="utf-8")

    record = {
        "run_id": run_id,
        "status": "starting",
        "execution_id": None,
        "top_n": top_n,
        "created_at": _now(),
    }
    _save_record(record)

    try:
        kwargs = {
            "workflow_identifier": "amazon-epub",
            "input": {"csv_text": csv_text, "run_id": run_id, "top_n": top_n},
            "wait_for_result": False,
        }
        deployment_name = os.environ.get("DEPLOYMENT_NAME")
        if deployment_name:
            kwargs["deployment_name"] = deployment_name
        response = await _client().workflows.execute_workflow_async(**kwargs)
    except HTTPException as exc:
        record["status"] = "failed"
        record["error"] = str(exc.detail)
        _save_record(record)
        raise
    except Exception as exc:
        record["status"] = "failed"
        record["error"] = str(exc)
        _save_record(record)
        raise HTTPException(status_code=502, detail=str(exc)) from exc

    record["execution_id"] = response.execution_id
    record["status"] = response.status or "running"
    _save_record(record)
    return record


@app.get("/runs")
async def list_runs() -> list[dict]:
    if not DATA_DIR.exists():
        return []
    records = []
    for path in DATA_DIR.glob("*.json"):
        records.append(json.loads(path.read_text(encoding="utf-8")))
    return sorted(records, key=lambda record: record.get("created_at", ""), reverse=True)


@app.get("/runs/{run_id}")
async def get_run(run_id: str) -> dict:
    record = _load_record(run_id)
    execution_id = record.get("execution_id")
    if not execution_id:
        return record

    try:
        client = _client()
        execution = await client.workflows.executions.get_workflow_execution_async(execution_id=execution_id)
        record["status"] = execution.status
        if execution.error:
            record["error"] = execution.error
        if execution.result is not None:
            record["result"] = _result_payload(execution.result)
        else:
            query = await client.workflows.executions.query_workflow_execution_async(
                execution_id=execution_id,
                name="get_state",
            )
            record["state"] = query.result
    except HTTPException:
        raise
    except Exception as exc:
        record["last_error"] = str(exc)

    _save_record(record)
    return record


@app.post("/runs/{run_id}/approve")
async def approve_run(run_id: str) -> dict:
    return await _signal_run(run_id, "approve")


@app.post("/runs/{run_id}/reject")
async def reject_run(run_id: str) -> dict:
    return await _signal_run(run_id, "reject")


async def _signal_run(run_id: str, signal: str) -> dict:
    record = _load_record(run_id)
    execution_id = record.get("execution_id")
    if not execution_id:
        raise HTTPException(status_code=409, detail="Run has no workflow execution")
    try:
        await _client().workflows.executions.signal_workflow_execution_async(
            execution_id=execution_id,
            name=signal,
        )
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    record["status"] = f"{signal}_requested"
    _save_record(record)
    return record


@app.get("/runs/{run_id}/download/{filename}")
async def download_file(run_id: str, filename: str) -> FileResponse:
    _load_record(run_id)
    if Path(filename).name != filename:
        raise HTTPException(status_code=400, detail="Invalid filename")
    path = OUTPUT_DIR / run_id / filename
    if not path.exists():
        raise HTTPException(status_code=404, detail="File not found")
    media_type = "application/epub+zip" if path.suffix == ".epub" else "image/jpeg"
    return FileResponse(path, media_type=media_type, filename=filename)
