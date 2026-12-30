from mistralai import agents

from .epub import build_epub, render_cover

ORIGINAL_CONTENT_RULE = (
    "Create original content for children. Do not copy, reproduce, or closely imitate any existing book, "
    "character, illustration, cover, or text. Use research only to understand trends and reader needs."
)


@agents.tool
async def render_cover_tool(title: str, target_age: str, style: str, output_path: str) -> str:
    """Render an original children's book cover as a JPEG at output_path."""
    render_cover(title=title, target_age=target_age, style=style, output_path=output_path)
    return output_path


@agents.tool
async def build_epub_tool(title: str, manuscript: str, cover_path: str, output_path: str) -> str:
    """Package a manuscript and cover into an EPUB at output_path."""
    build_epub(title=title, manuscript=manuscript, cover_path=cover_path, output_path=output_path)
    return output_path


research_agent = agents.Agent(
    model="mistral-large-latest",
    name="amazonepub-research",
    instructions=(
        "You research children's e-book markets. Given a book title and its CSV metadata, use web search "
        "to identify topic trends, writing style, and target-age expectations. Return only JSON with keys "
        "topic, style, target_age, summary, and sources. sources must be an array of URLs. " + ORIGINAL_CONTENT_RULE
    ),
    connectors=[agents.pattern.connector.WebSearch()],
)

writing_agent = agents.Agent(
    model="mistral-large-latest",
    name="amazonepub-writing",
    instructions=(
        "You write original children's books. Given an approved research brief, write a complete age-appropriate "
        "manuscript in Markdown. Start with the book title as a level-one heading and divide the manuscript into "
        "chapters with level-two headings. Keep language and themes suitable for the target age. "
        + ORIGINAL_CONTENT_RULE
    ),
)

cover_agent = agents.Agent(
    model="mistral-large-latest",
    name="amazonepub-cover",
    instructions=(
        "You design original children's book covers. Given a title, target age, style, and output path, call "
        "render_cover_tool to render the cover. Do not use or imitate existing cover artwork. " + ORIGINAL_CONTENT_RULE
    ),
    tools=[render_cover_tool],
    environment=agents.LocalDockerSandbox(),
)

epub_agent = agents.Agent(
    model="mistral-large-latest",
    name="amazonepub-epub",
    instructions=(
        "You format children's books for EPUB. Given a title, manuscript, cover path, and output path, call "
        "build_epub_tool to paginate and package the book. Preserve chapter structure and include the cover."
    ),
    tools=[build_epub_tool],
    environment=agents.LocalDockerSandbox(),
)
