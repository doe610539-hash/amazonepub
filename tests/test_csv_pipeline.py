from pathlib import Path

import pytest

from amazonepub.csv_pipeline import clean_and_rank_books

SAMPLE = Path(__file__).parents[1] / "examples" / "sample.csv"


def test_clean_and_rank_books() -> None:
    result = clean_and_rank_books(SAMPLE.read_text(encoding="utf-8"), top_n=3)

    assert [book.title for book in result.books] == [
        "My First Reader Brown Bear, Brown Bear, What Do You See?",
        "How to Catch® a Mermaid: A Magical Ocean Themed Adventure",
        "National Geographic Little Kids First Big Book of Why: Questions and Answers About the World for Curious Kids",
    ]
    assert result.books[0].revenue == pytest.approx(666972.0)
    assert result.books[1].revenue == pytest.approx(596844.0)
    assert result.books[2].revenue == pytest.approx(592848.0)
    assert result.stats.input_rows == 9
    assert result.stats.eligible_rows == 4
    assert result.stats.duplicates_removed == 1
    assert result.stats.unknown_age_removed == 1
    assert result.stats.adult_content_removed == 1
    assert result.stats.invalid_rows == 2
    assert {row.reason for row in result.rejected} == {
        "unknown_or_invalid_target_age",
        "adult_content",
        "invalid_price_or_sales",
        "negative_price_or_sales",
    }


def test_missing_required_columns() -> None:
    with pytest.raises(ValueError, match="Missing required CSV columns"):
        clean_and_rank_books("title,price\nBook,5.00\n")


def test_top_n_must_be_positive() -> None:
    with pytest.raises(ValueError, match="top_n"):
        clean_and_rank_books(SAMPLE.read_text(encoding="utf-8"), top_n=0)
