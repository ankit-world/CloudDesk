"""Reading the knowledge base files. Chunking and indexing join this module in Phase 5."""

import re
from dataclasses import dataclass
from pathlib import Path

import yaml

_FRONT_MATTER = re.compile(r"\A---\n(.*?)\n---\n(.*)\Z", re.S)


@dataclass(frozen=True)
class ArticleFile:
    slug: str  # The file name without .md.
    title: str
    category: str
    tags: list[str]
    summary: str
    body: str  # Markdown without the front matter.


def load_article_files(folder: Path) -> list[ArticleFile]:
    """Read every article in the folder, in file name order.

    Raises ValueError naming the file when its front matter is missing or incomplete.
    """
    return [_read_article(path) for path in sorted(folder.glob("*.md"))]


def _read_article(path: Path) -> ArticleFile:
    match = _FRONT_MATTER.match(path.read_text(encoding="utf-8"))
    if match is None:
        raise ValueError(f"{path.name} has no front matter")
    try:
        meta = yaml.safe_load(match[1])
        return ArticleFile(
            slug=path.stem,
            title=meta["title"],
            category=meta["category"],
            tags=meta["tags"],
            summary=meta["summary"],
            body=match[2].strip(),
        )
    except (yaml.YAMLError, KeyError, TypeError) as error:
        raise ValueError(f"{path.name} has invalid front matter: {error}") from error
