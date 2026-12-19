"""Deterministic, bounded Markdown chunks for administrator review."""

import re
from typing import List, Tuple


_HEADING = re.compile(r"^(#{1,6})\s+(.+?)\s*$")
_MAX_CHARS = 1000
_OVERLAP = 120


def split_markdown(content: str) -> List[Tuple[str, str]]:
    """Keep heading context while splitting long paragraphs with limited overlap."""
    if not isinstance(content, str) or not content.strip():
        raise ValueError("Markdown content is empty")
    headings = []  # type: List[str]
    sections = []  # type: List[Tuple[str, str]]
    paragraph = []  # type: List[str]

    def flush() -> None:
        if paragraph:
            body = "\n".join(paragraph).strip()
            if body:
                sections.append((" / ".join(headings), body))
            paragraph.clear()

    for line in content.replace("\r\n", "\n").split("\n"):
        match = _HEADING.match(line)
        if match:
            flush()
            level = len(match.group(1))
            headings[:] = headings[:level - 1]
            headings.append(match.group(2).strip())
        elif not line.strip():
            flush()
        else:
            paragraph.append(line)
    flush()

    chunks = []  # type: List[Tuple[str, str]]
    for heading, body in sections:
        start = 0
        while start < len(body):
            end = min(start + _MAX_CHARS, len(body))
            if end < len(body):
                space = body.rfind(" ", start + _MAX_CHARS // 2, end)
                if space > start:
                    end = space
            text = body[start:end].strip()
            if text:
                chunks.append((heading, text))
            if end == len(body):
                break
            start = max(start + 1, end - _OVERLAP)
    if not chunks:
        raise ValueError("Markdown contains no body text")
    return chunks
