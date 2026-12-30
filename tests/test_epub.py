from pathlib import Path

from ebooklib import epub

from amazonepub.epub import build_epub, render_cover, slugify


def test_cover_and_epub_generation(tmp_path: Path) -> None:
    cover = render_cover(
        title="The Test Dragon",
        target_age="3-6",
        style="Storybook",
        output_path=tmp_path / "cover.jpg",
    )
    assert cover.exists()
    assert cover.stat().st_size > 0

    manuscript = """# The Test Dragon

## Chapter 1: A Small Flame

The dragon was small but brave.

## Chapter 2: A New Friend

The dragon met a friendly mouse.
"""
    output = build_epub(
        title="The Test Dragon",
        manuscript=manuscript,
        cover_path=cover,
        output_path=tmp_path / "test-dragon.epub",
    )

    assert output.exists()
    assert output.stat().st_size > 0
    book = epub.read_epub(str(output))
    assert book.title == "The Test Dragon"
    items = list(book.get_items())
    assert any(item.get_type() == 4 for item in items)
    chapters = [item for item in items if isinstance(item, epub.EpubHtml) and item.file_name.startswith("chapter_")]
    assert len(chapters) == 2


def test_slugify() -> None:
    assert slugify("Hello, World!") == "hello-world"
