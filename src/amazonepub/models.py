from pydantic import BaseModel, Field


class Book(BaseModel):
    title: str
    price: float
    topics: str
    sales: int
    target_age: str
    style: str
    revenue: float


class CleaningStats(BaseModel):
    input_rows: int = 0
    eligible_rows: int = 0
    duplicates_removed: int = 0
    unknown_age_removed: int = 0
    adult_content_removed: int = 0
    invalid_rows: int = 0


class RejectedRow(BaseModel):
    title: str
    reason: str


class CleaningResult(BaseModel):
    books: list[Book]
    stats: CleaningStats
    rejected: list[RejectedRow]


class ResearchBrief(BaseModel):
    title: str
    topic: str
    style: str
    target_age: str
    summary: str
    sources: list[str] = Field(default_factory=list)


class GeneratedBook(BaseModel):
    title: str
    epub_path: str
    cover_path: str
    revenue: float


class WorkflowInput(BaseModel):
    csv_text: str
    run_id: str
    top_n: int = Field(default=3, ge=1, le=10)


class WorkflowOutput(BaseModel):
    status: str
    candidates: list[Book] = Field(default_factory=list)
    briefs: list[ResearchBrief] = Field(default_factory=list)
    files: list[GeneratedBook] = Field(default_factory=list)
    cleaning: CleaningStats | None = None
    error: str | None = None
