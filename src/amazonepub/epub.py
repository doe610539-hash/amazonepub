import hashlib
import html
import re
import uuid
from pathlib import Path

from ebooklib import epub
from PIL import Image, ImageDraw, ImageFont

PALETTE = (
    ((31, 119, 180), (255, 223, 186)),
    ((230, 126, 34), (255, 244, 214)),
    ((44, 160, 44), (232, 245, 233)),
    ((148, 103, 189), (243, 234, 248)),
    ((21, 101, 192), (227, 242, 253)),
)


def slugify(value: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", value.casefold()).strip("-")
    return slug[:80] or "book"


def _font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    names = ["DejaVuSans-Bold.ttf" if bold else "DejaVuSans.ttf", "Arial.ttf"]
    for name in names:
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            continue
    return ImageFont.load_default()


def _wrapped_lines(draw: ImageDraw.ImageDraw, text: str, font: ImageFont.ImageFont, max_width: int) -> list[str]:
    words = text.split()
    lines: list[str] = []
    current = ""
    for word in words:
        candidate = f"{current} {word}".strip()
        if draw.textlength(candidate, font=font) <= max_width:
            current = candidate
        else:
            if current:
                lines.append(current)
            current = word
    if current:
        lines.append(current)
    return lines or [text]


def render_cover(title: str, target_age: str, style: str, output_path: str | Path) -> Path:
    output = Path(output_path)
    output.parent.mkdir(parents=True, exist_ok=True)
    seed = int.from_bytes(hashlib.sha256(title.encode("utf-8")).digest()[:4], "big")
    background, accent = PALETTE[seed % len(PALETTE)]

    image = Image.new("RGB", (1200, 1800), background)
    draw = ImageDraw.Draw(image)
    draw.rectangle((0, 0, 1200, 90), fill=accent)
    draw.rectangle((80, 180, 1120, 1420), outline=accent, width=8)

    title_size = 72 if len(title) < 45 else 56
    title_font = _font(title_size, bold=True)
    lines = _wrapped_lines(draw, title, title_font, 920)
    y = 300
    for line in lines[:6]:
        draw.text((140, y), line, font=title_font, fill=accent)
        y += title_size + 18

    detail_font = _font(38)
    draw.text((140, 1480), f"Ages {target_age}", font=detail_font, fill=accent)
    draw.text((140, 1540), style or "Children's storybook", font=detail_font, fill=accent)
    small_font = _font(28)
    draw.text((140, 1660), "Original cover created for this book", font=small_font, fill=accent)

    image.save(output, format="JPEG", quality=90)
    return output


def chapters_from_manuscript(title: str, manuscript: str) -> list[tuple[str, str]]:
    chapters: list[tuple[str, str]] = []
    current_title = title
    current_lines: list[str] = []

    for line in manuscript.splitlines():
        if line.startswith("## "):
            if current_lines or chapters:
                chapters.append((current_title, "\n".join(current_lines).strip()))
            current_title = line[3:].strip() or f"Chapter {len(chapters) + 1}"
            current_lines = []
        elif line.startswith("# "):
            continue
        else:
            current_lines.append(line)

    if current_lines or not chapters:
        chapters.append((current_title, "\n".join(current_lines).strip()))

    return [(heading, content) for heading, content in chapters if content]


def _chapter_html(title: str, content: str) -> str:
    blocks: list[str] = [f"<h1>{html.escape(title)}</h1>"]
    for paragraph in re.split(r"\n\s*\n", content.strip()):
        if not paragraph.strip():
            continue
        escaped = html.escape(paragraph.strip()).replace("\n", "<br/>")
        blocks.append(f"<p>{escaped}</p>")
    return "".join(blocks)


def build_epub(title: str, manuscript: str, cover_path: str | Path, output_path: str | Path) -> Path:
    cover = Path(cover_path)
    output = Path(output_path)
    output.parent.mkdir(parents=True, exist_ok=True)

    book = epub.EpubBook()
    identifier = uuid.uuid5(uuid.NAMESPACE_URL, f"amazonepub:{title}:{manuscript}")
    book.set_identifier(f"urn:uuid:{identifier}")
    book.set_title(title)
    book.set_language("en")
    book.add_author("Original AI-generated book")
    book.set_cover("images/cover.jpg", cover.read_bytes())

    cover_page = book.get_item_with_id("cover")
    if cover_page is not None:
        book.spine.append(cover_page)
        book.toc.append(cover_page)

    for index, (heading, content) in enumerate(chapters_from_manuscript(title, manuscript), start=1):
        chapter = epub.EpubHtml(
            uid=f"chapter_{index}",
            file_name=f"chapter_{index}.xhtml",
            title=heading,
            lang="en",
            content=_chapter_html(heading, content),
        )
        book.add_item(chapter)
        book.spine.append(chapter)
        book.toc.append(chapter)

    book.add_item(epub.EpubNcx())
    book.add_item(epub.EpubNav())
    book.spine.append("nav")
    epub.write_epub(str(output), book)
    return output
