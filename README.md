# Amazon EPUB

Self-hosted workflows and agents for ranking children's Amazon e-book CSV data and producing original EPUB books.

## How it works

1. Upload a CSV with `title`, `price`, `topics`, `numbers of sales`, `target age`, and `Style` columns.
2. The workflow removes exact duplicate titles, excludes unknown/invalid target ages and obvious adult content, and ranks eligible books by `numbers of sales × price`.
3. A research agent creates a sourced brief for each selected book.
4. The web interface pauses the workflow for research approval.
5. After approval, writing, cover, and EPUB agents produce three original books with covers.

The ranking metric is gross revenue, not net profit. Amazon fees, advertising, royalties, and production costs are not included.

## Development

```bash
uv sync --extra dev
uv run pytest -q
uv run ruff check src tests worker.py main.py
```

## Self-hosted run

Set `MISTRAL_API_KEY` to a workspace API key with Workflows access and set `DEPLOYMENT_NAME` for the workflow worker.

Start the workflow worker:

```bash
DEPLOYMENT_NAME=amazonepub uv run python worker.py
```

Start each agent worker in a separate terminal:

```bash
AGENT_KIND=research uv run agents serve . --name amazonepub-research
AGENT_KIND=writing uv run agents serve . --name amazonepub-writing
AGENT_KIND=cover uv run agents serve . --name amazonepub-cover
AGENT_KIND=epub uv run agents serve . --name amazonepub-epub
```

Start the web interface:

```bash
uv run uvicorn amazonepub.app:app
```

Open `http://127.0.0.1:8000`, upload a CSV, review the research briefs, and download the EPUBs.

Uploaded CSVs and run metadata are stored in `data/`; generated covers and EPUBs are stored in `outputs/`. The single-worker setup uses local disk. Multi-worker production needs shared storage.

All generated manuscripts and covers must be original. Research is for trend and audience analysis only.
