import json
import os
from datetime import timedelta
from pathlib import Path

from mistralai import agents, workflows

from .csv_pipeline import clean_and_rank_books
from .epub import build_epub, render_cover, slugify
from .models import (
    Book,
    CleaningStats,
    GeneratedBook,
    ResearchBrief,
    WorkflowInput,
    WorkflowOutput,
)


async def _run_agent(name: str, prompt: str) -> str:
    agent = agents.Agent.load_from(agent_name=name)
    result = await agent.run(prompt)
    return result.text or ""


def _output_directory() -> Path:
    return Path(os.environ.get("AMAZONEPUB_OUTPUT_DIR", "outputs"))


def _parse_brief(text: str, book: Book) -> ResearchBrief:
    try:
        data = json.loads(text)
    except json.JSONDecodeError:
        data = {}

    sources = data.get("sources", [])
    if not isinstance(sources, list):
        sources = []

    return ResearchBrief(
        title=book.title,
        topic=str(data.get("topic") or book.topics),
        style=str(data.get("style") or book.style),
        target_age=str(data.get("target_age") or book.target_age),
        summary=str(data.get("summary") or text),
        sources=[str(source) for source in sources],
    )


@workflows.activity()
async def clean_and_rank_activity(csv_text: str, top_n: int) -> dict:
    result = clean_and_rank_books(csv_text=csv_text, top_n=top_n)
    return result.model_dump()


@workflows.activity(start_to_close_timeout=timedelta(minutes=30))
async def research_activity(books: list[Book]) -> list[ResearchBrief]:
    briefs: list[ResearchBrief] = []
    for book in books:
        prompt = (
            "Research this children's e-book candidate and return only the requested JSON.\n"
            f"Title: {book.title}\nTopics: {book.topics}\nCSV style: {book.style}\n"
            f"CSV target age: {book.target_age}\nSales: {book.sales}\nPrice: {book.price}"
        )
        text = await _run_agent("amazonepub-research", prompt)
        briefs.append(_parse_brief(text, book))
    return briefs


@workflows.activity(start_to_close_timeout=timedelta(minutes=30))
async def writing_activity(briefs: list[ResearchBrief]) -> list[str]:
    manuscripts: list[str] = []
    for brief in briefs:
        prompt = (
            "Write the original children's book using this approved research brief.\n"
            f"Title: {brief.title}\nTopic: {brief.topic}\nStyle: {brief.style}\n"
            f"Target age: {brief.target_age}\nSummary: {brief.summary}\n"
            f"Sources: {json.dumps(brief.sources)}"
        )
        manuscripts.append(await _run_agent("amazonepub-writing", prompt))
    return manuscripts


@workflows.activity(start_to_close_timeout=timedelta(minutes=30))
async def cover_activity(books: list[Book], briefs: list[ResearchBrief], run_id: str) -> list[str]:
    covers: list[str] = []
    output_dir = _output_directory() / run_id
    for book, brief in zip(books, briefs, strict=True):
        slug = slugify(book.title)
        cover_path = output_dir / f"{slug}-cover.jpg"
        prompt = (
            "Create an original cover for this approved children's book and call render_cover_tool.\n"
            f"Title: {book.title}\nTarget age: {brief.target_age}\nStyle: {brief.style}\n"
            f"Output path: {cover_path}"
        )
        await _run_agent("amazonepub-cover", prompt)
        if not cover_path.exists():
            render_cover(
                title=book.title,
                target_age=brief.target_age,
                style=brief.style,
                output_path=cover_path,
            )
        covers.append(str(cover_path))
    return covers


@workflows.activity(start_to_close_timeout=timedelta(minutes=30))
async def epub_activity(
    books: list[Book], manuscripts: list[str], covers: list[str], run_id: str
) -> list[GeneratedBook]:
    files: list[GeneratedBook] = []
    output_dir = _output_directory() / run_id
    for book, manuscript, cover_path in zip(books, manuscripts, covers, strict=True):
        slug = slugify(book.title)
        epub_path = output_dir / f"{slug}.epub"
        prompt = (
            "Package this children's book as an EPUB and call build_epub_tool.\n"
            f"Title: {book.title}\nCover path: {cover_path}\nOutput path: {epub_path}\n"
            f"Manuscript:\n{manuscript}"
        )
        await _run_agent("amazonepub-epub", prompt)
        if not epub_path.exists():
            build_epub(
                title=book.title,
                manuscript=manuscript,
                cover_path=cover_path,
                output_path=epub_path,
            )
        files.append(
            GeneratedBook(
                title=book.title,
                epub_path=str(epub_path),
                cover_path=cover_path,
                revenue=book.revenue,
            )
        )
    return files


@workflows.workflow.define(name="amazon-epub", execution_timeout=timedelta(hours=2))
class AmazonEpubWorkflow:
    def __init__(self) -> None:
        self.status = "pending"
        self.candidates: list[Book] = []
        self.briefs: list[ResearchBrief] = []
        self.files: list[GeneratedBook] = []
        self.cleaning: CleaningStats | None = None
        self.error: str | None = None
        self.approved = False
        self.rejected = False

    @workflows.workflow.signal(name="approve")
    async def approve(self) -> None:
        self.approved = True

    @workflows.workflow.signal(name="reject")
    async def reject(self) -> None:
        self.rejected = True

    @workflows.workflow.query(name="get_state")
    def get_state(self) -> dict:
        return self._output().model_dump()

    def _output(self) -> WorkflowOutput:
        return WorkflowOutput(
            status=self.status,
            candidates=self.candidates,
            briefs=self.briefs,
            files=self.files,
            cleaning=self.cleaning,
            error=self.error,
        )

    @workflows.workflow.entrypoint
    async def run(self, input: WorkflowInput) -> WorkflowOutput:
        try:
            self.status = "ranking"
            ranked = await clean_and_rank_activity(input.csv_text, input.top_n)
            self.candidates = [Book.model_validate(book) for book in ranked["books"]]
            self.cleaning = CleaningStats.model_validate(ranked["stats"])

            if not self.candidates:
                self.status = "no_candidates"
                return self._output()

            self.status = "researching"
            self.briefs = await research_activity(self.candidates)
            self.status = "awaiting_approval"

            try:
                await workflows.workflow.wait_condition(
                    lambda: self.approved or self.rejected,
                    timeout=timedelta(hours=24),
                )
            except TimeoutError:
                self.status = "approval_timeout"
                self.error = "Timed out waiting for research approval"
                return self._output()

            if self.rejected:
                self.status = "rejected"
                return self._output()

            self.status = "writing"
            manuscripts = await writing_activity(self.briefs)

            self.status = "covering"
            covers = await cover_activity(self.candidates, self.briefs, input.run_id)

            self.status = "formatting"
            self.files = await epub_activity(self.candidates, manuscripts, covers, input.run_id)
            self.status = "completed"
            return self._output()
        except Exception as exc:
            self.status = "failed"
            self.error = str(exc)
            raise
