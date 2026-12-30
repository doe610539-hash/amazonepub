import csv
import io
import re
from decimal import Decimal, InvalidOperation

from .models import Book, CleaningResult, CleaningStats, RejectedRow

ADULT_PATTERNS = (
    "adult children",
    "emotionally immature parents",
    "jack reacher",
    "reacher novel",
    "billionaire",
    "marriage in crisis",
    "psychological thriller",
    "domestic psychological thrillers",
    "fbi mystery",
    "true wartime events",
)

HEADER_ALIASES = {
    "number_of_sales": "numbers_of_sales",
    "sales": "numbers_of_sales",
}

REQUIRED_COLUMNS = {"title", "price", "numbers_of_sales", "target_age"}


def _normalize_header(value: str) -> str:
    normalized = re.sub(r"[^a-z0-9]+", "_", value.strip().lower()).strip("_")
    return HEADER_ALIASES.get(normalized, normalized)


def _normalize_title(value: str) -> str:
    return re.sub(r"\s+", " ", value).strip()


def _valid_target_age(value: str) -> bool:
    normalized = re.sub(r"[\u2010-\u2015]", "-", value.strip())
    match = re.fullmatch(r"(\d{1,2})\s*-\s*(\d{1,2})", normalized)
    if not match:
        return False
    return int(match.group(1)) <= int(match.group(2))


def _has_adult_content(title: str) -> bool:
    normalized = title.casefold()
    return any(pattern in normalized for pattern in ADULT_PATTERNS)


def clean_and_rank_books(csv_text: str, top_n: int = 3) -> CleaningResult:
    if top_n < 1:
        raise ValueError("top_n must be at least 1")

    reader = csv.DictReader(io.StringIO(csv_text))
    if not reader.fieldnames:
        raise ValueError("CSV must include a header row")

    fieldnames = {_normalize_header(name) for name in reader.fieldnames if name}
    missing = sorted(REQUIRED_COLUMNS - fieldnames)
    if missing:
        raise ValueError(f"Missing required CSV columns: {', '.join(missing)}")

    stats = CleaningStats(input_rows=0)
    rejected: list[RejectedRow] = []
    seen_titles: set[str] = set()
    eligible: list[Book] = []

    for raw_row in reader:
        stats.input_rows += 1
        row = {_normalize_header(key): (value or "").strip() for key, value in raw_row.items() if key}
        title = _normalize_title(row.get("title", ""))
        if not title:
            stats.invalid_rows += 1
            rejected.append(RejectedRow(title="", reason="missing_title"))
            continue

        title_key = title.casefold()
        if title_key in seen_titles:
            stats.duplicates_removed += 1
            continue
        seen_titles.add(title_key)

        if _has_adult_content(title):
            stats.adult_content_removed += 1
            rejected.append(RejectedRow(title=title, reason="adult_content"))
            continue

        target_age = re.sub(r"[\u2010-\u2015]", "-", row.get("target_age", "")).strip()
        if not _valid_target_age(target_age):
            stats.unknown_age_removed += 1
            rejected.append(RejectedRow(title=title, reason="unknown_or_invalid_target_age"))
            continue

        try:
            price = Decimal(row["price"])
            sales = int(row["numbers_of_sales"])
        except (InvalidOperation, KeyError, ValueError):
            stats.invalid_rows += 1
            rejected.append(RejectedRow(title=title, reason="invalid_price_or_sales"))
            continue

        if price < 0 or sales < 0:
            stats.invalid_rows += 1
            rejected.append(RejectedRow(title=title, reason="negative_price_or_sales"))
            continue

        revenue = (price * sales).quantize(Decimal("0.01"))
        eligible.append(
            Book(
                title=title,
                price=float(price),
                topics=row.get("topics", ""),
                sales=sales,
                target_age=target_age,
                style=row.get("style", ""),
                revenue=float(revenue),
            )
        )

    stats.eligible_rows = len(eligible)
    eligible.sort(key=lambda book: (-book.revenue, book.title.casefold()))
    return CleaningResult(books=eligible[:top_n], stats=stats, rejected=rejected)
